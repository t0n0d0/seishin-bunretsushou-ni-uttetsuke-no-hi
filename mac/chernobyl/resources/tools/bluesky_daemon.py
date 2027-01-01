#!/usr/bin/env python3
# HANISHIKI-LINUX — 우분투에서도 도는 판(고침 꾸러미로 받은 도우미를 우분투판이 가려 쓰는 표시 · Common.cpp setHotfixTools)
"""Bluesky collection daemon for ハンイシキ - based on AINU (ainu_smart.py).

Usage: python3 bluesky_daemon.py '{"handle":"...","password":"..."}'
Then send JSON commands on stdin, receive JSON responses on stdout.

Commands:
  {"action":"posts","target":"handle","save_path":"/path","download_media":true,"exif":true}
  {"action":"likes","target":"handle","save_path":"/path","download_media":true}
  {"action":"media","target":"handle","save_path":"/path"}
  {"action":"followers","target":"handle","save_path":"/path"}
  {"action":"following","target":"handle","save_path":"/path"}
  {"action":"blocks","save_path":"/path"}
  {"action":"mutes","save_path":"/path"}
  {"action":"replies","target":"handle","save_path":"/path","download_media":true}
  {"action":"comments","target":"handle","save_path":"/path","download_media":true}
  {"action":"notifications","save_path":"/path"}
  {"action":"messages","save_path":"/path"}
  {"action":"search","query":"keyword","save_path":"/path","download_media":true}
  {"action":"profile","target":"handle","save_path":"/path"}
  {"action":"ping"}
  {"action":"quit"}

마지막 결과 줄 — 앱(BlueskyCollector.cpp)이 읽는다. "status":"ok" 또는 "error":<까닭> 에 더해:
  api_error     도중에 오류로 끝났다(까닭 한 줄). 받은 데까지는 저장했다
  cut           "rate_limit" — 요청 제한에 걸려 거기서 끝났다. 최대 수 · 일찍 멈춤 · 기간의 시작 · 사용자의 중지는 여기 들지 않는다
  ledger_error  엑셀을 쓰지 못했다("<파일>: <까닭>"). 예전 엑셀은 그대로 있다
"""

import os, sys, json, time, asyncio, re, subprocess, shutil, errno, hashlib, socket, urllib.parse, urllib.request
from datetime import date, datetime, timezone, timedelta
from pathlib import Path


def _jst_now():
    """파일 · 폴더에 적는 날짜는 일본 시간 — 컴퓨터의 시간대와 무관하게(앱의 다른 수집기와 같다)"""
    return datetime.now(timezone(timedelta(hours=9)))


class PeriodWindow:
    """화면의 '기간 지정' — 일본 시간의 하루 단위(시작 날 00:00 ~ 끝 날 23:59:59.999)로 거른다.
    ★ 예전엔 앱이 기간을 넘기지 않아(그리고 여기서 읽지도 않아) 기간을 골라도 전부 받았다(검토).
    새 글부터 오는 목록(ordered)이면 시작 날보다 옛 글이 셋 이어질 때 멈춘다 — 맨 위 고정 글이 옛것일 수 있다.
    좋아요처럼 날짜 순이 아닌 목록은 거르기만 한다.
    ★ [새글확인](check_new · check_since, 검토 15회차)도 이 창으로 본다 — 지난 판이 시작한 때(ms) 뒤에 올라온 글만. 예전엔 '받아 둔 글이
    이어지면 끝' 하나만 믿었는데, 그 규칙은 끝까지 본 판 뒤에만 켜져서 기간 지정 · 최대 수로 받은 뒤의 확인이 목록을 처음부터 다 받았다."""

    def __init__(self, args, ordered=True):
        jst = timezone(timedelta(hours=9))

        def day(val, end):
            val = str(val or "").strip()[:10]
            if not val:
                return None
            try:
                d0 = datetime.strptime(val, "%Y-%m-%d").replace(tzinfo=jst)
            except Exception:
                return None
            return d0 + timedelta(days=1) - timedelta(microseconds=1) if end else d0

        self.since = day(args.get("since"), False)
        self.until = day(args.get("until"), True)
        self.on = args.get("mode") == "period" and (self.since is not None or self.until is not None)
        self.check = False
        if ordered and args.get("check_new"):
            try:
                ms = float(args.get("check_since") or 0)
                if ms > 0:
                    self.since, self.until = datetime.fromtimestamp(ms / 1000, tz=timezone.utc), None
                    self.on = self.check = True
            except (TypeError, ValueError, OverflowError, OSError):
                pass
        self.ordered = ordered
        self.older = 0
        self.stopped = False

    def note(self, args):
        """무엇을 볼지 한 줄로 적는다."""
        if self.check:
            log(f"{_jst_text(self.since.isoformat())}(일본 시간) 뒤에 올라온 것만 봅니다")
        elif self.on:
            log(f"기간: {args.get('since') or '처음'} ~ {args.get('until') or '끝'} (일본 시간의 하루 단위)")

    @staticmethod
    def when(post, item=None, latest=False):
        """글이 목록에 오른 때 — 리포스트면 리포스트한 때, 아니면 쓴 때. 못 읽으면 None.
        latest — 쓴 때와 서버가 받은 때 가운데 나중 것([새글확인]: 시계가 늦은 기기에서 쓴 글을 옛 글로 보지 않게)."""
        def read(val):
            try:
                dt = datetime.fromisoformat(str(val).replace('Z', '+00:00'))
                return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            except Exception:
                return None
        reason = getattr(item, 'reason', None) if item is not None else None
        if reason is not None:
            val = getattr(reason, 'indexed_at', '') or getattr(reason, 'created_at', '')
            if val:
                return read(val)
        rec = getattr(post, 'record', None)
        wrote = getattr(rec, 'created_at', '') if rec is not None else ''
        got = getattr(post, 'indexed_at', '')
        if latest:
            both = [t for t in (read(wrote), read(got)) if t is not None]
            return max(both) if both else None
        return read(wrote or got)

    def keep(self, post, item=None):
        """이 글을 받을지. 기간 밖이면 False — 멈출 때가 됐는지는 self.stopped."""
        if not self.on:
            return True
        t = self.when(post, item, latest=self.check)
        if t is None:
            return True
        if self.until is not None and t > self.until:
            return False
        if self.since is not None and t < self.since:
            if self.ordered:
                self.older += 1
                if self.older >= 3:
                    self.stopped = True
            return False
        self.older = 0
        return True


def _jst_text(val):
    """AT 프로토콜의 시각(UTC) → 엑셀에 적는 일본 시간. 비었거나 읽지 못하면 받은 그대로."""
    if not val:
        return ''
    try:
        dt = datetime.fromisoformat(str(val).replace('Z', '+00:00'))
        return dt.astimezone(timezone(timedelta(hours=9))).strftime('%Y/%m/%d %H:%M:%S')
    except Exception:
        return str(val)


TAG_OPEN = re.compile(r'<(?=[A-Za-z/!?])')


def shown(s):
    """앱의 화면에 보일 글 — 태그로 읽힐 '<' 만 모양이 같은 글자로 바꾼다('<3' 은 그대로).
    ★ 앱은 기록의 줄을 HTML 로 화면에 넣는다. 글과 이름은 남이 쓴 것인데, 화면의 거르는 규칙은 '<b/onmouseover=…>' 처럼 빈칸 없이 쓴 것을 놓친다 —
      꾸민 글 한 줄이 앱 안에서 스크립트로 돌 수 있었다(검토 16회차). 도우미가 적는 줄에는 태그가 없으니 모두 바꿔도 된다."""
    return TAG_OPEN.sub('＜', str(s))


def log(msg):
    print(json.dumps({"log": shown(msg)}), flush=True)

# -- 응답 모양이 바뀌어도 버티는 읽기 --------------------------------------
#   atproto SDK 도 lexicon 도 이름을 바꾼다. 이름 하나만 믿고 getattr 하면
#   바뀐 날 빈 목록을 읽고 조용히 0개로 끝난다 -- 팬박스가 그렇게 여덟 달을
#   비어 있었다(2026-09-24). 이름을 여러 개 대고, 못 찾으면 소리를 낸다.
def pick(obj, names, default=None):
    """여러 이름 중 먼저 '있고 비어 있지 않은' 것을 준다. dict 도 객체도 받는다."""
    for n in names:
        v = obj.get(n) if isinstance(obj, dict) else getattr(obj, n, None)
        if v is not None and v != [] and v != "":
            return v
    return default

_shape_warned = set()
def pick_list(obj, names, what):
    """목록을 꺼낸다. 비었으면 [](끝에 닿았다), 읽을 수 없는 모양이면 None. 경고는 한 번만 한다(매 쪽마다 떠들지 않게).
    ★ 예전엔 둘 다 [] 였다 — 부르는 쪽이 '모양이 바뀐 것' 을 '목록의 끝' 으로 알았다."""
    v = pick(obj, names)
    if isinstance(v, list):
        return v
    # 이름은 있는데 빈 목록이면 끝에 닿은 것이다(pick 은 빈 것을 '없음' 으로 준다) — 예전엔 글이 없는 계정에도 모양이 바뀌었다고 적었다
    #   모르는 종류(DotDict)는 무슨 이름을 물어도 '있다' 고 하므로 in 으로 본다
    look = isinstance(obj, dict) or hasattr(type(obj), '__contains__')
    if v is None and any((n in obj) if look else hasattr(obj, n) for n in names):
        return []
    if what not in _shape_warned:
        _shape_warned.add(what)
        have = list(obj.keys())[:14] if isinstance(obj, dict) else [k for k in dir(obj) if not k.startswith('_')][:14]
        log("[모양바뀜] " + what + ": 아는 이름(" + "/".join(names) + ")의 목록이 없습니다. 받은 칸: " + str(have))
    return None


def err_text(e):
    """오류를 한 줄로 — 서버가 준 답이면 '번호 이름: 까닭'.
    ★ 시간 초과 · 끊긴 연결은 str(e) 가 빈 글이다. 예전엔 그 빈 글을 그대로 api_error 에 담아 '오류 없음' 이 되었고, 도중에 끊긴 판이 다 받은 판으로
      적혔다(검토 16회차)."""
    resp = getattr(e, 'response', None)
    code = getattr(resp, 'status_code', None)
    if code is not None:
        body = getattr(resp, 'content', None)
        said = [str(getattr(body, k, '') or '') for k in ('error', 'message')]
        return f"{code} {': '.join(x for x in said if x)}" if any(said) else f"HTTP {code}"
    text = str(e).strip()
    if text:
        return text
    name = type(e).__name__
    why = str(e.__cause__ or '').strip() or name
    if 'timeout' in name.lower():
        return f"시간 초과({why})"
    return f"연결할 수 없습니다({why})" if 'network' in name.lower() else why


def rate_limited(e):
    """요청 제한(429)인가.
    ★ 예전엔 오류 글에 'rate' 가 있는지로 보았다. SDK 0.0.71 의 오류 글에는 응답 머리(ratelimit-limit …)가 통째로 들어 있어 400 · 500 · 502 도 모두
      제한으로 읽혔다 — 서버가 잠깐 탈이 나도 15분씩 기다리거나, 까닭 없이 '제한' 으로 끝났다."""
    code = getattr(getattr(e, 'response', None), 'status_code', None)
    if code is not None:
        return code == 429
    err = str(e).lower()
    return '429' in err or 'rate limit' in err or 'ratelimit' in err


RETRY_AFTER = (3, 10, 40)     # 초 — 잠깐의 탈이면 이만큼씩 쉬었다 다시 묻는다


def passing_fault(e):
    """잠깐의 탈인가 — 서버의 5xx · 시간 초과 · 끊긴 연결.
    ★ 위의 rate_limited 를 바로잡기 전에는 이런 오류도 '제한' 으로 잘못 읽혀 기다렸다 다시 물었다. 그냥 오류로 끝내면 몇만 개를 받던 판이 서버가 한 번
      기침한 데서 끊긴다."""
    code = getattr(getattr(e, 'response', None), 'status_code', None)
    if code is not None:
        return code >= 500 and code != 501      # 501 은 그런 물음이 없다는 답이다
    name = type(e).__name__.lower()
    return 'timeout' in name or 'network' in name


class Walk:
    """목록 하나를 걷는 일이 어떻게 끝났나.
    clean      볼 데까지 다 봤다(목록의 끝 · 받아 둔 데 · 지난 수집의 때)
    cut        'rate_limit' — 요청 제한에 걸려 거기서 끝났다(기다리지 않기로 했거나, 기다릴 만큼 기다렸다)
    api_error  그 밖의 오류로 끝났다
    ★ 예전엔 제한에 걸려 끝난 판이 다 받은 판과 똑같은 결과를 냈다 — 앱이 그 판의 때를 새 출발점으로 삼아, 그 아래의 못 받은 글을 두고
      [새글확인] 이 '새 글 없음' 이라고 했다(검토 16회차)."""

    def __init__(self):
        self.clean = False
        self.cut = ''
        self.api_error = ''
        self.error = None      # 마지막 오류 그대로(profile_gone 이 읽는다)
        self.answered = False  # 한 번이라도 답을 받았나

    def broken(self):
        return bool(self.cut or self.api_error)

    def fields(self):
        """결과 줄에 붙일 칸."""
        d = {}
        if self.api_error:
            d["api_error"] = self.api_error   # 앱이 오류로 적는다(오류 난 것만 다시) — 받은 데까지는 그대로 낸다
        if self.cut:
            d["cut"] = self.cut
        return d


# -- 남이 지은 글자가 경로 · 주소 · 엑셀로 들어가는 자리 ------------------------------------
#   글 · 이름 · 핸들 · 주소는 모두 남이 정한다. 서버가 거르더라도 파일을 쓰고 프로그램을 부르는 자리에서 한 번 더 본다.
WEB_URL = re.compile(r'https://[^\s\x00-\x1f\x7f]+')   # 받아도 되는 주소
FETCH_TIMEOUT = 60       # 초 — 이만큼 아무것도 오지 않으면 그만둔다. 예전엔 끝이 없어, 멈춘 연결 하나가 판 전체를 붙잡았다
PROXY_KEYS = ('http_proxy', 'HTTP_PROXY', 'https_proxy', 'HTTPS_PROXY', 'all_proxy', 'ALL_PROXY')


def need_web_url(url):
    """https 주소가 아니면 여기서 막는다.
    ★ urlretrieve 는 file:// 도 연다 — 그런 주소가 오면 이 컴퓨터의 파일이 보관 폴더에 복사된다. ffmpeg 는 '-' 로 시작하는 주소를 옵션으로 읽는다."""
    if not isinstance(url, str) or not WEB_URL.fullmatch(url):
        raise ValueError('https 주소가 아니라 받지 않습니다: ' + str(url)[:80])


def fetch(url, part):
    """주소 하나를 파일로 받는다 → 실제로 답한 주소(다른 서버로 넘겨졌으면 그 주소). 못 받으면 예외.
    ★ 앱이 SOCKS 프록시를 걸어 두면 urllib 은 그 말을 몰라 그림을 하나도 받지 못했다 — 그때는 httpx 로 받는다(SDK 가 서버와 말할 때 쓰는 그것)."""
    need_web_url(url)
    if any(os.environ.get(k, '').lower().startswith('socks') for k in PROXY_KEYS):
        import httpx
        with httpx.stream('GET', url, follow_redirects=True, timeout=FETCH_TIMEOUT) as r:
            r.raise_for_status()
            with open(part, 'wb') as f:
                for chunk in r.iter_bytes():
                    f.write(chunk)
            return str(r.url)
    old = socket.getdefaulttimeout()
    socket.setdefaulttimeout(FETCH_TIMEOUT)
    try:
        with urllib.request.urlopen(url) as r, open(part, 'wb') as f:
            shutil.copyfileobj(r, f)
            want, last = r.headers.get('Content-Length') or '', r.geturl()
    finally:
        socket.setdefaulttimeout(old)
    if want.isdigit() and os.path.getsize(part) < int(want):       # 도중에 끊겨도 urllib 은 말없이 짧은 것을 준다
        raise RuntimeError('받다가 끊겼습니다(%d / %s 바이트)' % (os.path.getsize(part), want))
    return last


# ── 영상(HLS) ── 재생목록에 적힌 몇 초짜리 조각들을 하나씩 받아 이어 붙인다.
#   ★ ffmpeg 에 재생목록을 맡기면 받지 못한 조각을 말없이 건너뛴다(끝값 0, -loglevel error 로는 글자 하나 없다) — 몇 초가 빠진 영상이 다 받은 것으로
#     남아 다시 받지도 않았다(검토 18회차에서 재현: 200장 가운데 160장). 여기서 받으면 길이가 모자란 조각을 알아채고, 그림과 같은 길(프록시)로 나간다.
def _hls_attrs(line):
    """#EXT-X-…:BANDWIDTH=1,URI="a,b" → 사전"""
    return {k: v.strip('"') for k, v in re.findall(r'([A-Z0-9-]+)=("[^"]*"|[^,]*)', line.partition(':')[2])}


def _hls_lines(url, tmp):
    """(재생목록의 줄들, 실제로 답한 주소) — 목록 안의 주소는 답한 주소에 잇는다. ★ 물은 주소에 이으면 목록이 다른 자리로 넘겨질 때 조각이 모두 404 다"""
    need_web_url(url)
    try:
        url = fetch(url, tmp) or url
        if os.path.getsize(tmp) > 8 * 1024 * 1024:
            raise RuntimeError('재생목록이 너무 큽니다')
        with open(tmp, encoding='utf-8-sig', errors='replace') as f:
            lines = [x.strip() for x in f if x.strip()]
    finally:
        _gone(tmp)
    if not lines or not lines[0].startswith('#EXTM3U'):
        raise RuntimeError('재생목록이 아닌 것이 왔습니다')
    return lines, url


def _gone(path):
    try:
        os.remove(path)
    except OSError:
        pass


def hls_pieces(url, tmp):
    """(조각 주소들, 담긴 꼴) — 화질이 여럿이면 가장 좋은 것. 이어 붙여서는 안 되는 꼴(암호 · 따로 있는 소리 · 파일의 일부 · 도중에 바뀜 · 아직 끝나지
    않은 방송)이면 (None, '') — 그때만 ffmpeg 에 재생목록을 맡긴다."""
    lines, url = _hls_lines(url, tmp)
    best = None
    sounds = {a.get('GROUP-ID') for a in map(_hls_attrs, (x for x in lines if x.startswith('#EXT-X-MEDIA:'))) if a.get('TYPE') == 'AUDIO' and a.get('URI')}
    for i, line in enumerate(lines):
        if not line.startswith('#EXT-X-STREAM-INF:'):
            continue
        a = _hls_attrs(line)
        uri = next((x for x in lines[i + 1:] if not x.startswith('#')), '')
        rate = int(a['BANDWIDTH']) if a.get('BANDWIDTH', '').isdigit() else 0
        if uri and (best is None or rate > best[0]):
            best = (rate, urllib.parse.urljoin(url, uri), a.get('AUDIO') in sounds)
    if best:
        if best[2]:
            return None, ''
        lines, url = _hls_lines(best[1], tmp)
    if '#EXT-X-ENDLIST' not in lines:
        return None, ''
    out, kind = [], 'mpegts'
    for line in lines:
        if line.startswith('#EXT-X-MAP:'):       # fMP4 — 머리 하나 뒤에 조각들
            a = _hls_attrs(line)
            if out or not a.get('URI') or 'BYTERANGE' in a:
                return None, ''
            out.append(urllib.parse.urljoin(url, a['URI']))
            kind = 'mov'
        elif line == '#EXT-X-DISCONTINUITY' or line.startswith('#EXT-X-BYTERANGE:') or (line.startswith('#EXT-X-KEY:') and _hls_attrs(line).get('METHOD') != 'NONE'):
            return None, ''
        elif not line.startswith('#'):
            out.append(urllib.parse.urljoin(url, line))
    for u in out:
        need_web_url(u)          # 재생목록 안의 줄도 남이 정한 주소다 — file: 로 이 컴퓨터의 파일을 끼워 넣지 못하게
    return (out, kind) if len(out) > (kind == 'mov') else (None, '')


def fetch_pieces(urls, kind, joined):
    """조각들을 차례로 받아 한 파일로 — 하나라도 못 받으면 예외(빠진 채로 잇지 않는다). 잠깐 막힌 것은 두 번 더 묻는다."""
    one = joined.removesuffix('.part') + '.1.part'
    try:
        with open(joined, 'wb') as out:
            for i, u in enumerate(urls):
                for wait in (1, 4, 0):
                    try:
                        fetch(u, one)
                        break
                    except Exception:
                        if not wait:
                            raise
                        time.sleep(wait)
                with open(one, 'rb') as f:
                    if kind == 'mpegts' and f.read(1) != b'G':      # TS 는 조각마다 0x47 로 시작한다 — 다른 것(200 으로 온 오류 쪽 · 글)이 왔다
                        raise RuntimeError('영상 조각이 아닌 것이 왔습니다')
                    f.seek(0)
                    shutil.copyfileobj(f, out)
    finally:
        _gone(one)


def safe_name(s):
    """서버가 준 핸들을 폴더 · 파일 이름 한 칸으로. 보통의 핸들은 그대로다('/' · '..' · 맨 앞의 '-' 나 '.' 만 달라진다)."""
    s = re.sub(r'[^A-Za-z0-9._-]', '_', str(s or ''))[:230]
    if s[:1] in ('.', '-'):
        s = '_' + s[1:]
    return s.rstrip('.') or '_'


# 엑셀(XML)이 받지 않는 글자 — openpyxl 이 거절하는 것에 U+FFFE · U+FFFF · 짝 없는 서로게이트를 더한 것(이 셋은 저장하다 터지거나 깨진 파일이 된다)
CELL_BAD = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]')
CELL_MAX = 32767         # 엑셀 한 칸에 드는 글자 수 — UTF-16 으로 센다(그림 글자는 둘)


def clean_text(s):
    """엑셀 칸에 넣을 수 있는 글자로. ★ 예전엔 거르지 않아, 글이나 이름 하나에 제어 문자가 들면 그 엑셀이 그 뒤로 영영 저장되지 않았다(검토 16회차)."""
    s = CELL_BAD.sub('', s)
    if len(s) > CELL_MAX // 2:
        b = s.encode('utf-16-le')
        if len(b) > CELL_MAX * 2:
            s = b[:CELL_MAX * 2].decode('utf-16-le', 'ignore')   # 반쪽 난 그림 글자는 버린다
    return s


def cell_value(v):
    """엑셀 한 칸의 값 — 글자는 깨끗이, 수와 날짜는 그대로, 그 밖의 것은 글자로."""
    if v is None or isinstance(v, (bool, int, float, date, timedelta)):      # datetime 도 date 다
        return v
    if not isinstance(v, str):
        v = getattr(v, 'text', None) or str(v)      # 옛 파일의 배열 수식은 글이 .text 에 있다
    return clean_text(str(v))


def save_reason(e):
    """저장하지 못한 까닭을 짧게."""
    no = getattr(e, 'errno', None)
    if no in (errno.ENOSPC, errno.EDQUOT):
        return '디스크에 빈 자리가 없습니다'
    if no in (errno.EACCES, errno.EPERM, errno.EROFS):
        return '그 폴더에 쓸 수 없습니다'
    if no == errno.ENOENT:
        return '저장할 폴더가 없습니다'
    return (getattr(e, 'strerror', None) or str(e).strip() or type(e).__name__)[:200]


def row_keys(headers, ids):
    """줄 하나가 무엇인지 알아보는 함수 — ids 는 열 이름의 묶음들, 앞의 것부터(앞의 것이 비면 다음 것). 묶음의 마지막 열이 비면 없는 것으로 친다."""
    at = [[headers.index(c) for c in cols] for cols in ids if all(c in headers for c in cols)]

    def keys(r):
        out = []
        for n, pos in enumerate(at):
            vals = tuple('' if p >= len(r) or r[p] is None else str(r[p]) for p in pos)
            if vals[-1]:
                out.append((n, *vals))
        return out
    return keys


# -- 글에 붙은 미디어 읽기 --------------------------------------------------------------------
def field(obj, name):
    """칸 하나 — 사전도 SDK 의 모델도 모르는 종류(DotDict)도. 없으면 None.
    ★ 모르는 종류의 .items 는 칸이 아니라 사전의 메서드다 — 부를 수 있는 것이 나오면 [] 로 다시 읽는다."""
    if obj is None:
        return None
    v = obj.get(name) if isinstance(obj, dict) else getattr(obj, name, None)
    if callable(v):
        try:
            v = obj[name]
        except Exception:
            v = None
    return None if callable(v) else v


def field_url(obj, names):
    """여러 이름 가운데 먼저 나오는 주소(글자). 없으면 ''."""
    return next((v for v in (field(obj, n) for n in names) if isinstance(v, str) and v), '')


def embed_kind(obj):
    """'app.bsky.embed.video#view' 같은 종류 이름."""
    return str(field(obj, 'py_type') or field(obj, '$type') or type(obj).__name__)


def embed_media(embed, missed, quote=False):
    """글에 붙은 것(embed) → 그 안의 미디어 [(종류, 주소, 이름 꼬리, 확장자)]. 미디어가 있을 텐데 읽지 못한 것은 종류 이름을 missed 에 더한다.
    ★ 장부와 받기가 이것 하나만 쓴다. 예전엔 둘이 따로 embed.video · embed.images 를 읽었는데, 서버가 주는 영상은 embed 자신에 playlist 가 있고
      갤러리는 items 에 있어 — 영상 · 인용+영상 · 갤러리 · 인용+갤러리를 하나도 받지 않으면서 장부에는 '미디어 없음' 으로 적었다(검토 16회차).
    ★ 꼬리와 확장자의 규칙은 바꾸지 않는다 — 바뀌면 받아 둔 파일을 다른 이름으로 한 번 더 받는다.
      그림 하나 '' · 여럿 0, 1 … · 인용에 붙은 그림 qm0, qm1 … (확장자는 .png 와 .jpg 만) · 영상 video · 링크 카드의 그림 thumb."""
    if embed is None:
        return []
    out = []
    pics = field(embed, 'images') or field(embed, 'items')      # items — 갤러리(네 장이 넘는 그림)
    pics = pics if isinstance(pics, (list, tuple)) else []
    for i, one in enumerate(pics):
        tail = f'qm{i}' if quote else str(i) if len(pics) > 1 else ''
        clip = field_url(one, ['playlist'])                     # 갤러리에 영상이 섞이는 날을 위해
        url = clip or field_url(one, ['fullsize', 'thumb', 'url', 'image'])
        if clip:
            out.append(('video', url, tail, '.mp4'))
        elif url:
            out.append(('image', url, tail, next((e for e in (('.png',) if quote else ('.png', '.gif', '.webp')) if e in url), '.jpg')))
        else:
            missed.append(embed_kind(one))
    clip = field_url(embed, ['playlist']) or field_url(field(embed, 'video'), ['playlist', 'url'])
    if clip:
        out.append(('video', clip, 'video', '.mp4'))
    inner = field(embed, 'media')                               # 인용 + 미디어
    if inner is not None:
        out += embed_media(inner, missed, quote=True)
    thumb = field_url(field(embed, 'external'), ['thumb'])
    if thumb:
        out.append(('image', thumb, 'thumb', '.jpg'))
    if not out and not missed and inner is None:
        kind = embed_kind(embed)
        if kind.split('#')[0] not in ('app.bsky.embed.record', 'app.bsky.embed.external'):   # 인용만 한 글 · 그림 없는 링크 카드는 받을 것이 없는 것이 맞다
            missed.append(kind)
    return out


_embed_warned = set()
def media_of(post):
    """글 하나의 미디어 목록. 읽지 못한 첨부는 종류마다 한 번만 알린다."""
    missed = []
    found = embed_media(field(post, 'embed'), missed)
    for kind in missed:
        if kind not in _embed_warned:
            _embed_warned.add(kind)
            log(f"[모양바뀜] 첨부 {kind}: 미디어를 읽지 못했습니다 — 이런 글의 미디어는 받지 못합니다")
    return found


_shown = [0, 0]   # 마지막으로 알린 (글, 미디어) 수 — 제한이 풀리길 기다리는 동안에도 그대로 보인다(예전엔 0 으로 떨어졌다)


def progress(count, media_count=0, status="수집 중...", fresh=None, newest=None):
    _shown[:] = count, media_count
    p = {"count": count, "media": media_count, "status": status}
    # ★ 이번 판의 '새 글' 수와 가장 새 제 글 시각도 함께 싣는다 — 중지 · 데몬이 죽어 마지막 결과 줄이
    #   오지 않아도 앱이 그때까지 센 값을 대상 목록에 남길 수 있게(sendCommand 가 마지막 값을 쥐고 있다).
    if fresh is not None:
        p["fresh"] = fresh
    if newest:
        p["newest"] = newest
    print(json.dumps({"progress": p}), flush=True)


# -- 다 받은 곳에서 일찍 멈추기 (사용자 2026-10-24 — 대상이 수백 개일 때) --------------------
#   gallery-dl 의 abort:N 과 같다. 다시 받을 때 '이미 받은 글' 이 N개 이어 나오면 그 대상(그 종류)은
#   거기서 멈춘다 — 매 판 몇 년 치 피드를 끝까지 훑지 않게. N = 0 이면 예전처럼 끝까지 간다.
#   '이미 받은' 은 이번 판을 시작하기 '전' 의 엑셀에 있던 글만이다. 중간 저장(500·1000개마다, 요금 제한 때)이
#   같은 파일에 이번 판 글을 써 넣으므로, 파일을 그때그때 읽으면 이번 판에 처음 받은 글까지 '이미 받은' 이
#   되어 겹치는 쪽에서 너무 일찍 멈춘다. 그래서 시작할 때 한 번 찍어 둔다.
def snapshot_known(filename):
    """save_xlsx 가 쓴 엑셀의 uri 열을 읽는다 → (set((type, uri)), set(uri), type 열이 있나).
    save_xlsx 가 합칠 때 쓰는 열쇠와 같다 — 포스트는 (type, uri)(제 글을 제가 리포스트하면 같은 uri 로
    Post·Repost 두 줄), 좋아요·답글·댓글은 uri. 파일이 없거나 못 읽으면 빈 집합 — 모두 새 글로 보고 끝까지 간다."""
    keys, uris, has_type = set(), set(), False
    if not filename or not os.path.exists(filename):
        return keys, uris, has_type
    try:
        import openpyxl
        wb = openpyxl.load_workbook(filename, read_only=True)
        try:
            rows = wb.active.iter_rows(values_only=True)
            head = [str(h) if h is not None else '' for h in (next(rows, None) or ())]
            if 'uri' not in head:
                return keys, uris, has_type
            ui = head.index('uri')
            ti = head.index('type') if 'type' in head else -1
            has_type = ti >= 0
            for r in rows:
                if not r or ui >= len(r) or r[ui] is None:
                    continue
                u = str(r[ui])
                if not u:
                    continue
                uris.add(u)
                if has_type:
                    t = r[ti] if ti < len(r) else None
                    keys.add(('' if t is None else str(t), u))
        finally:
            wb.close()
    except Exception as e:
        log(f"이미 받은 글 목록(엑셀)을 읽지 못해 이번 판은 끝까지 봅니다: {e}")
        return set(), set(), False
    return keys, uris, has_type


WALK_MARK_FORMAT = 2   # 수집기를 고쳐 옛 글에서 놓친 것을 다시 받아야 하면 올린다 — 모든 목록이 한 번 끝까지 본다
                       #   2(검토 16회차) — 영상 · 인용+영상 · 갤러리를 '미디어 없음' 으로 적고 지나갔다
_walk_taken = {}       # 이번 명령이 읽고 지운 믿을 만한 표시 {경로: 내용} — '끝까지 본 때' 와 좋아요의 윗부분을 여기서 물려받는다


def _walk_period_days(path):
    """끝까지 다시 볼 때까지의 날 수 — 28~35일, 대상 · 목록마다 달리(같은 날 처음 받은 것들이 한날에 몰리지 않게)."""
    h = 2166136261
    for ch in path.encode("utf-8"):
        h ^= ch
        h = (h * 16777619) & 0xFFFFFFFF
    return 28 + h % 8


def _take_walk_file(path):
    try:
        with open(path, encoding="utf-8") as f:
            o = json.load(f)
    except Exception:
        o = {}
    try:
        os.remove(path)
    except OSError:
        pass
    ok = False
    try:
        full = datetime.fromisoformat(str(o.get("full", "")).replace("Z", "+00:00"))
        if full.tzinfo is None:
            full = full.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        v = int(o.get("v", 0))
        # 좋아요의 top 표시는 '맨 위부터 이어 받았다' 는 말뿐이라 형식이 올라가도 그대로 맞다 — 버리면 몇 개만 받아 둔 좋아요의 다음 확인이 목록을 처음부터 다 받는다
        fits = v == WALK_MARK_FORMAT or ("_likes_top_" in os.path.basename(path) and 1 <= v < WALK_MARK_FORMAT)
        ok = fits and full <= now + timedelta(hours=1) and (now - full).days < _walk_period_days(path)
    except Exception:
        ok = False
    if ok:
        _walk_taken[path] = o
    else:
        _walk_taken.pop(path, None)
    return ok


def take_walk_marks(d, prefix):
    """지난번에 그 목록을 끊김 없이 다 봤나(<d>/.hanishiki_walk_<kind>.json) — 같은 엑셀을 쓰는 범위(미디어 켬/끔 ·
    답글 · 리포스트)의 표시를 모두 읽고 지운다(믿을 만한 kind 들을 돌려준다). 없으면(첫 판 · 중지 · 최대 수 · 요금 제한 ·
    API 오류로 끊긴 판 뒤) 이번 판은 일찍 멈추지 않고 끝까지 보아 사이를 메운다 — 끊긴 판이 새 글의 위쪽만 받아 두면,
    다음 판이 그 위에서 멈춰 아래쪽 새 글을 영영 놓쳤다(검토).
    한 범위의 걸음이 그 엑셀에 줄을 넣으면 다른 범위의 표시는 그 줄을 보지 않은 채 남아, 다음 판을 그 범위가
    본 적 없는 줄에서 일찍 멈추게 했다(검토 — 미디어 끔 판 뒤의 미디어 켬 판이 미디어를 영영 안 받음).
    ★ 표시가 있어도 그 목록을 마지막으로 끝까지 본 지 4~5주가 지났거나 형식 번호가 다르면 없는 것으로 본다 — 어떤 까닭으로든
    사이가 생겨도 한 달 안에 한 번은 끝까지 보아 메운다(앱의 Common::takeCleanWalkMark 와 같다)."""
    out = set()
    head = f".hanishiki_walk_{prefix}"
    for k in [k for k in _walk_taken if os.path.dirname(k) == d and os.path.basename(k).startswith(head)]:
        _walk_taken.pop(k, None)
    try:
        names = os.listdir(d)
    except OSError:
        return out
    for n in names:
        if n.startswith(head) and n.endswith(".json"):
            if _take_walk_file(os.path.join(d, n)):
                out.add(n[len(".hanishiki_walk_"):-len(".json")])
    return out


def _write_walk_file(path, o):
    tmp = path + ".part"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(o, f)
        os.replace(tmp, path)
    except OSError:
        pass


def put_walk_mark(d, kind, fresh=False, **more):
    path = os.path.join(d, f".hanishiki_walk_{kind}.json")
    now = datetime.now(timezone.utc).isoformat()
    full = (None if fresh else _walk_taken.get(path, {}).get("full")) or now   # 믿을 만한 표시로 시작한 판은 앞 표시의 때를, 끝까지 본 판은 지금을
    _write_walk_file(path, {"at": now, "full": full, "v": WALK_MARK_FORMAT, **more})


def give_back_walk_marks(d, prefix):
    """새로 담은 것 없이 끊긴 판(첫 물음부터 막혔다)이면 표시를 있던 그대로 돌려놓는다 — 장부가 그대로라 표시도 그대로 맞다.
    ★ 예전엔 한 번 막히면 표시가 사라져, 몇 개만 받아 둔 좋아요의 다음 확인이 목록을 처음부터 다 받았다."""
    head = f".hanishiki_walk_{prefix}"
    for path, o in _walk_taken.items():
        if os.path.dirname(path) == d and os.path.basename(path).startswith(head):
            _write_walk_file(path, o)


TOP_KEEP = 100   # top 표시에 적어 두는 주소의 수 — 멈출 때 보는 것은 많아야 열이라 넉넉하다


class TopPart:
    """좋아요 목록의 윗부분 — 지난번에 맨 위부터 이어서 본 주소들. [새글확인] 이 여기를 지나면 그 아래는 새것이 아니다.
    uris 받아 둔 것 · below 그 바로 아래에 있었지만 최대 수에 걸려 받지 않은 것.
    ★ 예전엔 받아 둔 수만큼 '이어지면' 멈췄다. 5개만 받아 둔 뒤 하나를 취소하면 넷만 이어져 멈추지 못하고, 받지 않은 옛 좋아요를 모두 새것으로
      받았다(검토 16회차 — 물음 20번 · 196개). 이제 아는 주소의 절반이 순서대로 나오면 지나간 것으로 본다. 취소했다 다시 누른 것은 위로 올라와
      순서가 어긋나므로 거기서 다시 센다(risen — 그 쪽의 아래에 더 앞선 것이 남아 있으면 지나온 것은 올라온 것이다).
    옛 표시에는 주소가 없고 줄 수(rows)만 있다 — 그때는 이어진 수로 보되(KnownStreak) 역시 절반이면 된다."""

    def __init__(self, mark, limit, retry=()):
        def urls(name):
            v = mark.get(name)
            return [u for u in v if isinstance(u, str) and u] if isinstance(v, list) else []
        self.uris, self.below = urls("uris"), urls("below")
        self.at = {}
        for u in self.uris + self.below:
            self.at.setdefault(u, len(self.at))
        rows = mark.get("rows")
        n = len(self.at) or (rows if isinstance(rows, int) else 0)
        self.need = min(limit, max(1, (n + 1) // 2)) if n else limit
        self.far = max((self.at[u] for u in retry if u in self.at), default=-1)   # 지난 판에 미디어를 받지 못한 글까지는 간다(다시 받게)
        self.run, self.last = 0, -1

    def see(self, uri):
        """목록에 나온 주소 하나 — 모르는 것이면 None, 순서대로면 True, 순서가 어긋나면 False."""
        i = self.at.get(uri)
        if i is None:
            return None
        ok = i > self.last
        self.run = self.run + 1 if ok else 1
        self.last = i
        return ok

    def risen(self, rest):
        return any(self.at.get(u, self.last) < self.last for u in rest)

    def enough(self, rest):
        """윗부분에 들어섰나 — rest 는 같은 쪽에서 이 아래에 남은 주소."""
        return bool(self.at) and self.run >= self.need and not self.risen(rest)

    def passed(self, rest):
        return self.last >= self.far and self.enough(rest)


def top_mark(got, rest, top=None):
    """top 표시에 적을 윗부분 — got 이번 판이 맨 위부터 받은 주소 · rest 보았지만 받지 않은 주소(최대 수에 걸린 것).
    윗부분에 닿아 멈춘 확인이면 아직 지나지 않은 그 아래를 지난 표시(top)에서 물려받는다. 지나온 자리에 없던 것은 취소한 좋아요라 뺀다."""
    uris, below = list(got), list(rest)
    if top is not None:
        uris += [u for u in top.uris if top.at[u] > top.last]
        below += [u for u in top.below if top.at[u] > top.last]
    uris = list(dict.fromkeys(u for u in uris if u))[:TOP_KEEP]
    have = set(uris)
    return {"uris": uris, "below": [u for u in dict.fromkeys(below) if u and u not in have][:TOP_KEEP - len(uris)]}


def take_walk_failures(d, kind):
    """지난 판에 미디어를 받지 못한 글(<d>/.hanishiki_walkfail_<kind>.json) — 읽고 지운다."""
    path = os.path.join(d, f".hanishiki_walkfail_{kind}.json")
    try:
        with open(path, encoding="utf-8") as f:
            ids = {str(x) for x in (json.load(f).get("ids") or []) if x}
    except Exception:
        ids = set()
    try:
        os.remove(path)
    except OSError:
        pass
    return ids


def put_walk_failures(d, kind, ids):
    path = os.path.join(d, f".hanishiki_walkfail_{kind}.json")
    if not ids:
        try:
            os.remove(path)
        except OSError:
            pass
        return
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"at": datetime.now(timezone.utc).isoformat(), "ids": sorted(ids)}, f)
    except OSError:
        pass


def profile_gone(e):
    """프로필 조회 실패가 '그 계정이 없다' 는 확실한 답인가(r58) — 'deleted' · 'deactivated' · 'takedown' 또는 None.

    atproto 는 XRPC 400 을 BadRequestError 로 던지고, 응답 본문의 error · message 로 까닭을 알린다:
      InvalidRequest + 'Profile not found'(지워짐 · 없는 핸들) · AccountDeactivated · AccountTakedown.
    네트워크 · 시간 초과 · 로그인(401) · 서버 오류(5xx)는 '없음' 이 아니다 — None.
    """
    resp = getattr(e, 'response', None)
    content = getattr(resp, 'content', None)
    code = getattr(resp, 'status_code', None)
    err = str(getattr(content, 'error', '') or '')
    msg = str(getattr(content, 'message', '') or '')
    if code not in (None, 400):
        return None
    if err == 'AccountTakedown':
        return 'takedown'
    if err == 'AccountDeactivated':
        return 'deactivated'
    if err == 'InvalidRequest' and 'profile not found' in msg.lower():
        return 'deleted'
    return None


def iso_to_ms(s):
    """'2024-05-01T12:34:56.789Z' → 1970 부터의 밀리초(UTC). 못 읽으면 0."""
    if not s:
        return 0
    try:
        dt = datetime.fromisoformat(str(s).replace('Z', '+00:00'))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)   # 시간대 없는 값은 UTC 로 본다(createdAt 은 UTC 가 규격)
        return int(dt.timestamp() * 1000)
    except Exception:
        return 0


def linux_xattr(path, name, value):
    """우분투 — 받은 곳 · 메모를 확장 속성에 적는다(C++ 의 LinuxDesktop::setFileOrigin 과 같은 자리).
    속성을 못 받는 디스크(exFAT · FAT)에는 남지 않는다 — 같은 내용이 엑셀에 있으므로 수집을 멈추거나 파일마다 알리지 않는다."""
    try:
        os.setxattr(path, name, value.encode('utf-8', 'replace'))
    except (OSError, AttributeError):
        pass


# 파일의 Finder 메모를 다는 스크립트 — 경로와 메모는 인자(argv)로 받는다. 남이 쓴 글을 여기에 끼워 넣지 않는다.
FINDER_COMMENT_SCRIPT = (
    'on run argv\n'
    '  set p to item 1 of argv\n'
    '  set c to item 2 of argv\n'
    '  tell application "Finder" to set comment of (POSIX file p as alias) to c\n'
    'end run')


class KnownStreak:
    """한 종류(포스트 · 답글 · 좋아요) 한 판의 '이미 받은 글' 연속 수를 센다.
    - 이미 받은 글 → 연속 +1 (받던 방식은 그대로 — 엑셀에 다시 담고 미디어도 예전처럼 확인한다)
    - 정말 새 글  → 연속 0, 새 글 +1
    - 이번 판에 이미 본 글(쪽이 겹쳐 두 번 온 것) · 거른 글(리포스트 빼기 · 답글 아닌 글)은 세지 않는다(중립)"""

    def __init__(self, filename, stop_after=0):
        self.keys, self.uris, self.has_type = snapshot_known(filename)
        try:
            self.stop_after = max(0, int(stop_after or 0))
        except (TypeError, ValueError):
            self.stop_after = 0
        self.streak = 0
        self.new = 0
        self.stopped = 0      # 멈췄으면 그때의 연속 수
        self.newest = 0       # 이번 판에 본 그 계정의 '제 글' 가운데 가장 새 것(ms, UTC)
        self._seen = set()

    def is_known(self, ptype, uri):
        if self.has_type:
            return (ptype or '', uri) in self.keys
        return uri in self.uris

    def see(self, ptype, uri):
        """받은 글 하나를 센다. True 면 여기서 멈춘다."""
        if not uri:
            return False
        k = (ptype or '', uri)
        if k in self._seen:
            return False
        self._seen.add(k)
        if self.is_known(ptype, uri):
            self.streak += 1
            if self.stop_after > 0 and self.streak >= self.stop_after:
                self.stopped = self.streak
                return True
        else:
            self.streak = 0
            self.new += 1
        return False

    def own(self, post, target_did=''):
        """그 계정의 제 글이면 작성 시각(record.createdAt)을 '가장 새 글' 후보로 둔다.
        리포스트는 부르지 않는다 — 남의 옛 글이라 그 계정이 얼마나 자주 쓰는지와 상관이 없다."""
        author = getattr(post, 'author', None)
        if target_did and author is not None and getattr(author, 'did', '') not in ('', target_did):
            return
        record = getattr(post, 'record', None)
        ms = iso_to_ms(getattr(record, 'created_at', '') if record else '')
        # 앞날(시계가 틀린 글 · 손으로 지어낸 createdAt)은 버린다 — 하나라도 가장 큰 값이 되면 앱이 통째로 버린다
        if ms > self.newest and ms <= (time.time() + 86400) * 1000:
            self.newest = ms

    def fields(self):
        """결과 줄에 붙일 칸 — new_count(이번 판 새 글) · stopped_known(멈춘 연속 수, 0 = 안 멈춤) · newest(ms)."""
        d = {"new_count": self.new, "stopped_known": self.stopped}
        if self.newest:
            d["newest"] = self.newest
        return d


def _read_init_line():
    """첫 줄만 원시 fd 에서 읽는다.
    ★ sys.stdin.readline() 을 쓰면 안 된다. 파이썬의 버퍼가 줄 너머까지 미리 읽어
      버려서, 그 뒤 명령 루프(asyncio 는 fd 0 을 직접 붙인다)가 첫 명령을 잃는다.
      한 줄은 수백 바이트뿐이라 한 글자씩 읽어도 비용이 없다."""
    buf = b""
    while True:
        ch = os.read(0, 1)
        if not ch or ch == b"\n":
            break
        buf += ch
    return buf.decode("utf-8", "replace")


def _load_init_args(usage):
    """자격증명을 받는다.
    ★ 예전에는 JSON 을 argv 로 받았다. macOS 에서 명령줄은 ps 로 같은 기계의 아무
      프로세스나 읽을 수 있어서, 앱 비밀번호와 세션 토큰이 그대로 노출됐다
      (실제로 ps 출력에 찍히는 것을 확인했다).
      이제 stdin 첫 줄로 받는다. 뒤이은 명령 통로는 그대로다.
      argv 경로는 손으로 시험할 때를 위해 남겨 두되, 그 쓰임은 노출된다."""
    if len(sys.argv) >= 2 and sys.argv[1] == "--stdin-args":
        line = _read_init_line()
        if not line.strip():
            print(json.dumps({"error": "init args not received on stdin"}), flush=True)
            sys.exit(1)
        return json.loads(line)
    if len(sys.argv) >= 2:
        return json.loads(sys.argv[1])
    print(json.dumps({"error": usage}), flush=True)
    sys.exit(1)


def main():
    init_args = _load_init_args("Usage: bluesky_daemon.py --stdin-args  (init JSON on first stdin line)")

    # Support multiple accounts: {"accounts":[{"handle":"...","password":"..."},...]}
    # or single account: {"handle":"...","password":"..."}
    accounts = init_args.get("accounts", [])
    if not accounts:
        accounts = [{"handle": init_args["handle"], "password": init_args["password"]}]

    # Import dependencies
    try:
        from atproto import Client as ATProtoClient
    except ImportError:
        print(json.dumps({"error": "atproto not installed. pip install atproto"}), flush=True)
        sys.exit(1)

    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill
    except ImportError:
        print(json.dumps({"error": "openpyxl not installed"}), flush=True)
        sys.exit(1)

    def sign_in(acct):
        # ★ 앞 판이 한 로그인을 먼저 쓴다(앱이 기억에만 두고 넘겨준다). 대상마다 · 감시 차례마다 도우미가 새로 떠서 로그인하면 블루스카이의
        #   로그인 한도(계정마다 5분에 30번 · 하루 300번)에 걸려, 대상이 많은 목록과 내각회가 어느 때부터 모두 실패했다(검토 18회차)
        if acct.get("session"):
            try:
                c = ATProtoClient()
                c.login(session_string=acct["session"])
                return c
            except Exception as e:
                code = getattr(getattr(e, "response", None), "status_code", None)
                if code is not None and code not in (400, 401, 403):
                    raise          # 서버가 바쁘거나 막았다 — 비밀번호로 또 로그인해도 같다
                acct.pop("session", None)   # 만료 · 비밀번호 바뀜 — 비밀번호로
        c = ATProtoClient()
        c.login(acct["handle"], acct["password"])
        try:   # 앱에 넘긴다 — 기록(log)이 아니다: 이 줄은 화면에도 파일에도 적히지 않는다
            acct["session"] = str(c.export_session_string())
            print(json.dumps({"session": {"handle": acct["handle"], "text": acct["session"]}}), flush=True)
        except Exception:
            acct.pop("session", None)
        return c

    # Login with first account
    current_account_idx = 0
    clients, ready = [], []
    for i, acct in enumerate(accounts):
        try:
            clients.append(sign_in(acct))
            ready.append(acct)
            log(f"Account {i+1} logged in: {acct['handle']}")
        except Exception as e:
            log(f"Account {i+1} login failed: {acct['handle']} - {err_text(e)}")
    # ★ 로그인한 계정만 남긴다 — clients 와 번호가 맞아야 한다. 예전엔 첫 계정이 로그인에 실패하면 그 뒤로 다시 로그인할 때마다 엉뚱한 계정을 썼다
    accounts = ready

    if not clients:
        print(json.dumps({"error": f"Login failed: all accounts failed"}), flush=True)
        sys.exit(1)

    client = clients[0]

    def rotate_account():
        """Rate limit 시 다음 계정으로 순환"""
        nonlocal client, current_account_idx
        if len(clients) <= 1:
            return False
        current_account_idx = (current_account_idx + 1) % len(clients)
        client = clients[current_account_idx]
        log(f"🔄 계정 전환: {accounts[current_account_idx]['handle']} ({current_account_idx+1}/{len(clients)})")
        return True

    rate_limit_count = 0
    # ★ 답을 받으면 다시 0 부터 센다. 예전엔 계정이 하나면 도우미가 뜬 뒤의 대기를 모두 더해 잘 이어 가던 긴 수집을 스무 번째에서 끊었고,
    #   둘 이상이면 아예 세지 않아 다 막혀 있으면 끝없이 기다렸다
    waits_in_a_row = 0
    MAX_WAITS = 20  # 잇따라 이만큼 기다려도 막혀 있으면 그만둔다
    adaptive_delay = 1.0  # 아이누 방식: 기본 1초 고정

    def get_delay():
        """아이누 방식: 고정 딜레이 (기본 1초, RL 후 일시 증가)"""
        return adaptive_delay

    def decay_delay():
        """아이누 방식: RL 후 증가한 딜레이를 원래대로"""
        nonlocal adaptive_delay
        adaptive_delay = 1.0  # 아이누: 항상 1초로 리셋

    # Flag for graceful shutdown during rate limit waits
    stop_requested = False

    def check_stdin_for_quit():
        """Non-blocking stdin check for quit command during rate limit waits.
        POSIX uses select(); Windows can't select() on a file object (raises
        OSError WinError 10093) → short-circuit so the collection loop never crashes.
        On Windows the Stop button still works via QProcess kill from C++."""
        nonlocal stop_requested
        if sys.platform == 'win32':
            return False
        try:
            import select
            while select.select([sys.stdin], [], [], 0)[0]:
                raw = sys.stdin.readline()
                if not raw:   # 통로가 닫혔다 = 앱이 죽었다. 닫힌 통로는 늘 '읽을 것이 있다' 라, 예전엔 여기서 영영 헛돌며 CPU 를 썼다(검토 15회차)
                    stop_requested = True
                    return True
                line = raw.strip()
                if not line:
                    continue
                cmd = json.loads(line)
                if cmd.get("action") == "quit":
                    stop_requested = True
                    return True
        except Exception:
            return False
        return False

    # Rate limit mode: "wait" = 대기 후 재시도, "stop" = 즉시 중지
    rl_mode = "wait"  # default
    rl_wait_secs = 900  # default 15분

    def set_rate_limit_mode(mode, wait_mins=15):
        nonlocal rl_mode, rl_wait_secs
        rl_mode = mode  # "wait" or "stop"
        rl_wait_secs = max(60, min(3600, wait_mins * 60))

    def handle_rate_limit():
        """AINU 방식 Rate limit: 대기 → 중간 저장 → 다음 계정 전환"""
        nonlocal rate_limit_count, waits_in_a_row, client, adaptive_delay, stop_requested
        rate_limit_count += 1

        # "stop" 모드면 즉시 중지
        if rl_mode == "stop":
            log("⚠️ Rate Limit 발생 → 수집 중지 (설정: 중지 모드)")
            return False
        if waits_in_a_row >= MAX_WAITS:
            log("❌ Rate Limit 소진. 나중에 다시 시도해주세요.")
            return False
        waits_in_a_row += 1

        wait_secs = rl_wait_secs
        wait_mins = wait_secs // 60
        log("⚠️ Rate Limit 발생")
        log(f"⏰ {wait_mins}분 대기... (중지하려면 앱에서 중지 버튼을 누르세요)")

        # 대기 — 1초마다 stdin 체크해서 중지 가능하게
        for i in range(wait_secs):
            if stop_requested or check_stdin_for_quit():
                log("⏹️ 사용자에 의해 중지됨")
                return False
            remaining = wait_secs - i
            if remaining % 10 == 0:
                mins = remaining // 60
                secs = remaining % 60
                progress(*_shown, f"Rate Limit 대기... {mins}분 {secs}초")
            time.sleep(1)

        adaptive_delay = 1.0  # 대기 완료 → 딜레이 리셋
        log("✅ 대기 완료! 다음 계정으로 전환...")

        # 다음 계정으로 전환 (AINU 방식) — 계정이 하나면 그 계정으로 다시 로그인
        rotated = rotate_account()
        try:
            # ★ 로그인이 된 뒤에만 바꾼다. 예전엔 먼저 바꿔 두어, 실패하면 로그인하지 않은 것이 남았다 — 뒤의 '좋아요' 가 제 계정을 못 알아보고 건너뛰었다
            client = clients[current_account_idx] = sign_in(accounts[current_account_idx])
            log(f"🔄 계정 전환: {accounts[current_account_idx]['handle']}" if rotated else "✅ 재로그인 성공! 수집 재개...")
        except Exception as e:
            log(f"⚠️ 계정 전환 실패: {err_text(e)}" if rotated else f"⚠️ 재로그인 실패: {err_text(e)}, 그래도 계속 시도...")
        return True

    print(json.dumps({"status": "ready"}), flush=True)

    # Helper: normalize handle
    def norm_handle(h):
        h = h.strip().lstrip('@')
        short = h.replace('.bsky.social', '')
        api = h if '.' in h else h + '.bsky.social'
        return short, api

    # Helper: process a post into a data row
    def process_post(post):
        """Extract data from a Bluesky post. Returns list of 13 fields (POST_COLS)."""
        uri = ''
        try:
            uri = getattr(post, 'uri', '') or ''
            author = getattr(post, 'author', None)
            record = getattr(post, 'record', None)

            author_handle = (getattr(author, 'handle', '') if author else '') or ''
            author_name = (getattr(author, 'display_name', '') if author else '') or ''

            text = str((getattr(record, 'text', '') if record else '') or '')   # 모르는 모양의 글은 text 가 None 이다
            text = text.replace('\n', ' ').replace('\r', '')
            lang_list = getattr(record, 'langs', []) if record else []
            language = lang_list[0] if lang_list else ''

            created_at = _jst_text(getattr(record, 'created_at', '') if record else '')

            like_count = getattr(post, 'like_count', 0) or 0
            repost_count = getattr(post, 'repost_count', 0) or 0
            reply_count = (pick(post, ['reply_count', 'replyCount', 'replies_count'], 0) or 0)

            # Media — 받기와 같은 목록을 센다(embed_media)
            media_urls = [m[1] for m in media_of(post)]

            # Post URL
            post_id = uri.split('/')[-1] if uri else ''
            post_url = f"https://bsky.app/profile/{author_handle}/post/{post_id}" if author_handle and post_id else ''

            return [uri, post_url, text, language, created_at,
                    author_handle, author_name,
                    like_count, repost_count, reply_count,
                    'Yes' if media_urls else 'No', len(media_urls),
                    '\n'.join(media_urls)]
        except Exception as e:
            # ★ 예전엔 말없이 건너뛰었다 — 장부에 없는 글이 있는데도 '다 받았다' 였다
            log(f"글 하나를 읽지 못해 건너뜁니다({uri}): {err_text(e)}")
            dl_failed.add(str(uri))
            return None

    # Helper: download media files
    # 이번 명령에서 미디어를 받지 못한 글 — 처음 실패한 글이 있으면 그 목록을 '끊김 없이 다 봄' 으로 적지 않는다(다음 판이 끝까지 보며 다시 받는다)
    dl_failed = set()   # 그 글의 uri — 두 판 잇따라 같은 글이 실패하면(지워진 미디어) 영영 안 되는 것으로 보아 표시를 더는 막지 않는다

    def finish_failures(excel_dir, walk_kind, prev_failed, ks, sak):
        """처음 실패한 글이 있으면 True(표시를 막는다 — 다음 판이 끝까지 보며 다시 받는다). 이번 판의 실패를 적어 둔다
        (이번 판에 보지 못한 글의 지난 기록은 그대로 둔다). uri 를 모르는 실패는 가릴 수 없어 늘 막는다."""
        named = {u for u in dl_failed if u}
        new = named - prev_failed
        gave = named & prev_failed
        if sak > 0 and new:   # 일찍 멈춤을 안 쓰면 판마다 끝까지 보며 다시 받는다 — 안내할 것이 없다
            log(f"미디어를 받지 못한 글 {len(new)}개 — 다음 판은 끝까지 보며 다시 받습니다")
        if sak > 0 and gave:
            log(f"두 판 잇따라 미디어를 받지 못한 글 {len(gave)}개는 일찍 멈춤을 더는 막지 않습니다(지워졌거나 막힌 듯 — 4~5주마다 끝까지 볼 때 다시 받아 봅니다)")
        seen = {u for _, u in ks._seen}
        put_walk_failures(excel_dir, walk_kind, named | (prev_failed - seen))
        return bool(new) or ('' in dl_failed)

    def fetch_video(url, part):
        """영상 하나를 mp4 로. 블루스카이 영상은 HLS 다 — 재생목록을 저장하지 않고, 조각을 모두 받은 뒤 ffmpeg 로 한 파일에 담는다."""
        need_web_url(url)
        if '.m3u8' not in url:
            fetch(url, part)
            with open(part, 'rb') as f:
                if f.read(7) != b'#EXTM3U':
                    return
            os.remove(part)      # 주소에 m3u8 이 없어도 재생목록이었다 — 글자 몇백 바이트를 .mp4 로 남기지 않는다
        ff = shutil.which('ffmpeg')
        if not ff:
            raise RuntimeError('ffmpeg 를 찾지 못해 HLS 영상을 받을 수 없습니다')
        # ★ 이름은 늘 '.part' 로 끝낸다 — 중지하면 데몬이 통째로 죽어 아래의 치우기가 돌지 못한다. '….mp4.part.ts' 로 남던 반쪽 영상을
        #   정리하기 · 합치기가 진짜 영상으로 알고 옮겼다(검토 19회차)
        joined = part.removesuffix('.part') + '.ts.part'
        try:
            pieces, kind = hls_pieces(url, part)
            if pieces:
                fetch_pieces(pieces, kind, joined)
                src = ['-protocol_whitelist', 'file', '-f', kind, '-i', joined]
            else:
                # ★ ffmpeg 는 http:// 프록시(http_proxy)만 쓰고 SOCKS 는 모른다. 앱이 socks5:// 를 걸어 둔 채로
                #   부르면 프록시를 건너뛰고 이 컴퓨터 회선으로 직접 나간다(앱의 '닫힌 길' socks5://127.0.0.1:9 도
                #   무시된다). 그때는 받지 않는다 — 실패로 남겨 다음 판(프록시를 바꾼 뒤)에 다시 본다.
                if any(os.environ.get(k) for k in PROXY_KEYS) and not os.environ.get('http_proxy', '').lower().startswith('http://'):
                    raise RuntimeError('프록시가 HTTP 가 아니라 이 꼴의 영상은 받지 않습니다'
                                       '(ffmpeg 는 SOCKS 를 몰라 직접 연결로 샙니다)')
                # ★ 재생목록 안의 줄도 남이 정한 주소다 — 웹에서 받는 길만 열어 둔다(file: 로 이 컴퓨터의 파일을 끼워 넣지 못하게)
                src = ['-protocol_whitelist', 'https,tls,tcp,crypto,http,httpproxy', '-f', 'hls', '-seg_max_retry', '3', '-i', url]
            r = subprocess.run([ff, '-nostdin', '-hide_banner', '-loglevel', 'warning', '-y', *src, '-c', 'copy', '-f', 'mp4', part],
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=1800)
            said = (r.stderr or b'').decode('utf-8', 'replace')
            lost = not pieces and re.search('too many times, skipping|ends prematurely', said)      # 맡긴 것에서 조각이 빠졌다
            if r.returncode != 0 or lost or not os.path.exists(part) or os.path.getsize(part) == 0:
                raise RuntimeError('ffmpeg 실패: ' + said[-300:])
        finally:
            _gone(joined)

    def set_where_from(path, post_url, url):
        """macOS xattr: kMDItemWhereFroms (소스 URL 메타데이터)"""
        if post_url and sys.platform == 'linux':
            linux_xattr(path, 'user.xdg.origin.url', post_url)      # 다른 수집기처럼 글의 주소 — 그림 주소로는 글을 찾아갈 수 없다
            return
        if not post_url or sys.platform != 'darwin':
            return
        try:
            import plistlib, ctypes, ctypes.util
            plist_data = plistlib.dumps([post_url, url], fmt=plistlib.FMT_XML)
            libc = ctypes.CDLL(ctypes.util.find_library('c'))
            libc.setxattr(path.encode('utf-8'), b'com.apple.metadata:kMDItemWhereFroms', plist_data, len(plist_data), 0, 0)
        except Exception:
            pass

    def download_media_files(post, media_dir, post_data, action_type="posts"):
        """글 하나의 미디어를 받는다 → 새로 받은 파일의 수.
        ★ 글 하나의 탈로 판을 끝내지 않는다 — 예전엔 폴더 하나를 못 만들어도 판이 통째로 끝나, 그때까지 받은 줄이 엑셀에 담기지 못했다."""
        try:
            return _download_media(post, media_dir, post_data, action_type)
        except Exception as e:
            log(f"Download failed: {err_text(e)}")
            dl_failed.add(str(getattr(post, 'uri', '') or ''))
            return 0

    def _download_media(post, media_dir, post_data, action_type):
        """Download media from a post. Returns count of new files.
        action_type: posts / likes / search — per-type subfolder + _complete mirror."""
        found = media_of(post)
        if not found:
            return 0

        uri = getattr(post, 'uri', '') or ''
        # 글 번호도 남이 정한다 — 파일 이름에 쓸 수 있는 글자만 남긴다(보통의 번호는 그대로다)
        post_id = re.sub(r'[^A-Za-z0-9._:~-]', '_', uri.split('/')[-1]) if uri else 'unknown'
        count = 0

        # Author username subfolder
        author = getattr(post, 'author', None)
        author_handle = getattr(author, 'handle', '') if author else ''
        if author_handle:
            media_dir = os.path.join(media_dir, safe_name(author_handle.replace('.bsky.social', '')))

        # Per-type subfolder (posts/, likes/, search/)
        type_dir = os.path.join(media_dir, action_type)
        os.makedirs(type_dir, exist_ok=True)
        # _complete mirror folder
        complete_dir = os.path.join(media_dir, "_complete")
        os.makedirs(complete_dir, exist_ok=True)
        # Override media_dir to type subfolder
        media_dir = type_dir

        # 파일명 생성: 게시물텍스트 (post_id_날짜).확장자
        def make_filename(suffix, ext):
            text = ''
            if post_data and len(post_data) > 1:
                text = str(post_data[1])[:40].strip().replace('\n', ' ')
            text = re.sub(r'[/\\:*?"<>|\x00-\x1f]', '_', text)
            if not text:
                text = post_id
            date_str = ''
            if post_data and len(post_data) > 4 and post_data[4]:
                try:
                    dt = datetime.strptime(post_data[4], '%Y/%m/%d %H:%M:%S')
                    date_str = dt.strftime('%Y%m%d_%H%M')
                except Exception:
                    pass
            # 업로드 시각 prefix → OS 기본 정렬로 업로드 순 배치
            order_prefix = f"{date_str}_" if date_str else ""
            tail = (f"_{suffix}" if suffix else '') + f"){ext}"
            name = f"{order_prefix}{text} ({post_id}{tail}"
            if len(name) <= 200:
                return name
            # ★ 글 번호가 터무니없이 길다. 예전엔 200자에서 잘라 꼬리와 확장자까지 사라졌다 — 한 글의 그림들이 같은 이름이 되어 하나만 남았다
            return f"{order_prefix}{text[:40]} ({post_id[:60]}~{hashlib.sha1(post_id.encode()).hexdigest()[:12]}{tail}"

        def dl(kind, url, filename):
            nonlocal count
            filepath = os.path.join(media_dir, filename)
            if os.path.exists(filepath):
                # ★ 예전 판은 영상의 HLS 재생목록(m3u8 텍스트, 수백 바이트)을 .mp4 이름으로 저장했다.
                #   그것은 '받아 둔 영상' 이 아니다 — 지우고 다시 받는다. 진짜 파일은 그대로 건너뛴다.
                #   (0 바이트와 작은 .mp4 만 연다 — 매 판 수천 장의 사진을 NAS 에서 하나씩 열지 않게)
                try:
                    _sz = os.path.getsize(filepath)
                    _bad = _sz == 0
                    if not _bad and _sz < 65536 and filepath.lower().endswith('.mp4'):
                        with open(filepath, 'rb') as _f:
                            _bad = _f.read(7) == b'#EXTM3U'
                except OSError:
                    _bad = False
                if not _bad:
                    return filepath
                try:
                    os.remove(filepath)
                except OSError:
                    return filepath
            # ★ 받는 동안은 .part 에 쓰고 다 받은 뒤에만 진짜 이름으로 바꾼다 — 중간에 죽어도 잘린
            #   파일이 진짜 이름으로 남아 위 exists() 검사에 영원히 걸리는 일이 없다.
            part = filepath + '.part'
            try:
                try:
                    # 앞 판(중지 = 데몬 SIGKILL)이 남긴 조각. 그 판의 ffmpeg 는 고아로 아직 쓰고 있을 수 있다 —
                    #   먼저 지워 두면 그 쓰기는 이름 없는 옛 파일로 가고 새 파일과 섞이지 않는다.
                    os.remove(part)
                except OSError:
                    pass
                try:
                    if kind == 'video':
                        fetch_video(url, part)
                    else:
                        fetch(url, part)
                    os.replace(part, filepath)
                except BaseException:
                    try:
                        os.remove(part)
                    except OSError:
                        pass
                    raise
                count += 1
                # EXIF metadata (for JPG)
                # ★ 날짜와 주소보다 먼저 쓴다 — EXIF 는 새 파일을 써서 바꿔치므로, 뒤에 쓰던 때는 JPG 만 글의 날짜와 받은 곳(WhereFroms)을 잃었다
                if filepath.lower().endswith(('.jpg', '.jpeg')):
                    try:
                        add_exif(filepath, post_data)
                    except Exception:
                        pass
                # Set file date
                if post_data and len(post_data) > 4 and post_data[4]:
                    try:
                        dt = datetime.strptime(post_data[4], '%Y/%m/%d %H:%M:%S')
                        dt = dt.replace(tzinfo=timezone(timedelta(hours=9)))
                        ts = dt.timestamp()
                        # 수정 날짜 · 맥의 만든 날짜를 함께 맞춘다 — 맥은 수정 날짜를 만든 날짜보다 앞으로 놓으면 만든 날짜도 따라온다(실측).
                        #   예전의 SetFile 은 일본 시간 글자를 그 맥의 현지 시각으로 읽어 다른 시간대에서 틀렸고, 파일마다 프로세스를 띄웠다.
                        os.utime(filepath, (ts, ts))
                    except Exception:
                        pass
                post_url_for_xattr = ''
                if post_data and len(post_data) > 1:
                    post_url_for_xattr = str(post_data[1]) if post_data[1] else ''
                if not post_url_for_xattr and uri:
                    # fallback: construct from URI
                    post_url_for_xattr = f"https://bsky.app/profile/{author_handle}/post/{post_id}" if author_handle else ''
                set_where_from(filepath, post_url_for_xattr, url)
                # Finder comment (all files including JPG)
                add_finder_comment(filepath, post_data)
                # Mirror to _complete folder
                try:
                    complete_path = os.path.join(complete_dir, filename)
                    # 크기가 다르면(예전의 m3u8 텍스트 .mp4 같은 망가진 사본) 새로 받은 것으로 바꾼다
                    if not os.path.exists(complete_path) or os.path.getsize(complete_path) != os.path.getsize(filepath):
                        # 다 베낀 뒤에 이름을 준다 — 베끼다 멈추면 잘린 사본이 남고, 본 파일은 '이미 있음' 이라 다시 베끼지도 않았다(검토 18회차)
                        try:
                            shutil.copy2(filepath, complete_path + '.part')
                            os.replace(complete_path + '.part', complete_path)
                        except BaseException:
                            _gone(complete_path + '.part')
                            raise
                        # Apply Finder comment + xattr to _complete copy
                        add_finder_comment(complete_path, post_data)
                        set_where_from(complete_path, post_url_for_xattr, url)
                except Exception as e:
                    log(f"_complete 에 베끼지 못했습니다({filename}): {err_text(e)}")
                return filepath
            except Exception as e:
                log(f"Download failed: {err_text(e)}")
                dl_failed.add(str(getattr(post, 'uri', '') or ''))
                return None

        for kind, url, suffix, ext in found:
            dl(kind, url, make_filename(suffix, ext))
        return count

    # 프로필 그림 — 받지 못해도 판은 이어 간다(예전엔 말도 없이 지나갔다)
    pic_failed = []

    def save_picture(url, path):
        """프로필 그림 하나. 오늘 것이 이미 있으면 그대로 둔다."""
        if not url or os.path.exists(path):
            return
        part = path + '.part'    # 진짜 이름으로 바로 받으면, 끊긴 반쪽 그림이 '이미 있음' 으로 남는다
        try:
            fetch(url, part)
            os.replace(part, path)
        except Exception as e:
            pic_failed.append(err_text(e))
            try:
                os.remove(part)
            except OSError:
                pass

    def save_profile_pictures(user_dir, profile, short_handle):
        """그 계정의 프로필 그림과 배너를 날짜 폴더에."""
        try:
            day_dir = os.path.join(user_dir, "profiles", _jst_now().strftime("%Y-%m-%d"))
            os.makedirs(day_dir, exist_ok=True)
        except OSError as e:
            pic_failed.append(err_text(e))
        else:
            save_picture(getattr(profile, 'avatar', ''), os.path.join(day_dir, f"{short_handle}_avatar.jpg"))
            save_picture(getattr(profile, 'banner', ''), os.path.join(day_dir, f"{short_handle}_banner.jpg"))
        say_pictures()

    def say_pictures():
        if pic_failed:
            log(f"프로필 그림 {len(pic_failed)}개를 받지 못했습니다: {pic_failed[0]}")
        pic_failed.clear()

    # EXIF metadata
    def add_exif(filepath, post_data):
        # ★ 예전엔 piexif 를 썼다. 최신 배포가 2019-07 로 7년째 멈춰 있는데,
        #   우리가 쓰는 것은 태그 여섯 개뿐이었다. EXIF 는 바깥 서비스가 아니라
        #   1998년에 굳은 파일 규격이라 따라다닐 일이 없다 — 직접 쓴다.
        #   (tools/exif_tags.py · exiftool 로 되읽어 검증했다)
        try:
            import exif_tags

            author = post_data[5] if len(post_data) > 5 else ''
            text = (post_data[2] if len(post_data) > 2 else '')[:200]
            url = post_data[1] if len(post_data) > 1 else ''
            date_str = post_data[4] if len(post_data) > 4 else ''

            kw = {
                "artist": f"@{author}",
                "description": text,
                "copyright": f"Bluesky @{author}",
            }
            if date_str:
                exif_date = date_str.replace('/', ':')[:19]
                kw["datetime"] = exif_date
                kw["datetime_original"] = exif_date
            if url:
                kw["user_comment"] = url

            with open(filepath, 'rb') as f:
                raw = f.read()
            out = exif_tags.set_tags(raw, **kw)
            # ★ 원본을 곧바로 덮지 않는다. 쓰다 실패하면 사진이 깨진 채로 남는다.
            tmp = filepath + '.exif_tmp'
            with open(tmp, 'wb') as f:
                f.write(out)
            os.replace(tmp, filepath)
        except ImportError:
            # Fallback: Finder comment
            add_finder_comment(filepath, post_data)
        except Exception:
            try:
                if os.path.exists(filepath + '.exif_tmp'):
                    os.remove(filepath + '.exif_tmp')
            except Exception:
                pass

    # Finder comment (macOS)
    def add_finder_comment(filepath, post_data):
        """받은 파일의 Finder 메모에 글쓴이 · 글 · 주소를 단다.
        ★ 값은 스크립트에 끼워 넣지 않고 osascript 의 인자로 준다 — 예전엔 글을 그대로 끼워 넣어, 따옴표가 든 글이면 메모가 빠졌고
          일부러 꾸민 글이면 그 안의 명령이 이 맥에서 돌 수 있었다(2026-12-24, 실제로 도는 것을 확인했다)."""
        if sys.platform not in ('darwin', 'linux'):
            return
        try:
            author = post_data[5] if len(post_data) > 5 else ''
            text = str(post_data[2] if len(post_data) > 2 and post_data[2] else '')[:100]
            url = post_data[1] if len(post_data) > 1 else ''
            if sys.platform == 'linux':   # Finder 메모가 없는 곳 — 같은 글을 확장 속성에
                linux_xattr(filepath, 'user.xdg.comment', clean_text(f"@{author}: {text}\n{url}"))
                return
            # clean_text — 글에 NUL 이 들면 프로그램의 인자로 줄 수 없어 메모가 통째로 빠졌다
            subprocess.run(['osascript', '-e', FINDER_COMMENT_SCRIPT, os.path.abspath(filepath), clean_text(f"@{author}: {text}\n{url}")],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
        except Exception:
            pass

    # ═══ 장부(엑셀) ═══
    # 열의 순서와 이름은 그대로 둔다 — 앱의 화면 캡처와 '합치기' 가 이름으로 읽는다
    POST_COLS = ["uri", "post_url", "text", "language", "created_at",
                 "author_handle", "author_name", "likes", "reposts", "replies",
                 "has_media", "media_count", "media_urls"]
    POSTS_HEAD = ["type", *POST_COLS, "repost_time"]      # 중간 저장도 이것으로 — 예전엔 중간 저장의 첫 줄에만 repost_time 이 빠져 있었다
    LIKES_HEAD = SEARCH_HEAD = [*POST_COLS, "repost_time"]
    REPLIES_HEAD = ["reply_to_url", *POST_COLS]
    COMMENTS_HEAD = ["parent_post_url", "reply_depth", *POST_COLS]
    PEOPLE_HEAD = ["DID", "Handle", "Name", "Description", "Followers", "Following", "Posts", "Avatar URL", "Banner URL"]
    PEOPLE_IDS = [("DID",), ("Handle",)]                  # 같은 사람인가 — DID 로, 없으면 핸들로

    ledger_errors = {}    # 이번 명령에서 쓰지 못한 엑셀 {경로: 까닭} — 뒤에 다시 써지면 지운다. 결과 줄의 ledger_error 로 나간다
    ledger_lost = set()   # 옛 엑셀을 읽지 못해 합치지 못한 것 — 이번 판의 줄만 들어 있으니 '다 받아 두었다' 고 믿을 수 없다
    txt_made = set()      # 엑셀 대신 이번 명령이 적어 둔 글 파일

    def read_book(filename):
        """엑셀을 읽는다 → (첫 줄의 이름들, 나머지 줄들). 수식 칸은 '=…' 글 그대로 나온다."""
        wb = openpyxl.load_workbook(filename, read_only=True)
        try:
            rows = list(wb.active.iter_rows(values_only=True))
        finally:
            wb.close()
        return [str(h) if h is not None else '' for h in (rows[0] if rows else ())], [r for r in rows[1:] if r]

    def write_book(filename, title, headers, rows, widths=None):
        """엑셀 한 장을 쓴다. 못 쓰면 예외 — 기존 파일은 그대로다."""
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = title
        for col, width in (widths or {}).items():
            ws.column_dimensions[col].width = width

        def put(row, col, val):
            cell = ws.cell(row=row, column=col)
            cell.value = val = cell_value(val)
            # ★ 글자는 늘 글자로 — 그냥 두면 openpyxl 이 '=' 로 시작하는 글을 수식으로 적는다('=LOVE' 같은 이름이 빈 칸이나 #NAME? 으로 보였다)
            if isinstance(val, str):
                cell.data_type = 's'
            return cell

        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="0085FF", end_color="0085FF", fill_type="solid")
        for col, h in enumerate(headers, 1):
            cell = put(1, col, h)
            cell.font = header_font
            cell.fill = header_fill
        for row_idx, row_data in enumerate(rows, 2):
            for col_idx, val in enumerate(row_data, 1):
                put(row_idx, col_idx, val)

        # 옆 이름에 다 쓴 뒤 한 번에 바꾼다 — 쓰는 도중 죽어도 기존 파일은 멀쩡하다.
        tmp = filename + '.part'
        try:
            wb.save(tmp)
            os.replace(tmp, filename)
        except BaseException:
            try:
                os.remove(tmp)      # 쓰다 만 조각을 남기지 않는다
            except OSError:
                pass
            raise

    def ledger_failed(filename, headers, rows, why):
        """엑셀을 쓰지 못했다 — 까닭을 적어 두고 줄들은 글 파일로 남긴다. 늘 False.
        ★ 예전엔 글 파일을 썼으면 '저장됨' 으로 알렸다. 기록에는 'Excel saved' 가 남고 엑셀은 옛것 그대로였다(검토 16회차)."""
        ledger_errors[filename] = why
        txt = os.path.splitext(filename)[0] + '.txt'
        try:
            with open(txt, 'w', encoding='utf-8') as f:
                for row in [headers, *rows]:
                    f.write('\t'.join('' if v is None else re.sub(r'[\t\r\n]+', ' ', clean_text(str(v))) for v in row) + '\n')
            txt_made.add(txt)
            kept = f"내용은 {os.path.basename(txt)} 에 글로 적어 두었습니다"
        except Exception:
            kept = "글 파일로도 적지 못했습니다"
            try:
                os.remove(txt)
            except OSError:
                pass
        log(f"⚠️ {os.path.basename(filename)} 을 저장하지 못했습니다({why}) — {kept}"
            + (". 예전 엑셀은 그대로입니다" if os.path.exists(filename) else ""))
        return False

    def ledger_ok(filename):
        """이번 명령에서 그 엑셀이 제대로 써졌나(쓸 것이 없었던 것도) — 걸음 표시를 적어도 되나."""
        return filename not in ledger_errors and filename not in ledger_lost

    # Save Excel
    def save_xlsx(filename, data, headers, ids=(), keep_old=False):
        """장부를 쓴다. 썼으면 True, 못 썼으면 False(까닭은 ledger_errors).
        ★ uri 열이 있는 장부는 기존 파일과 합친다(uri 열 기준, type 열이 있으면 (type, uri) — 제 글을 제가 리포스트하면 같은 uri 로
          Post·Repost 두 줄이 된다). 예전엔 이번 판 행만으로 새로 써서, 중지·'최대 수집 수'·内閣会 폴링(count=10)
          판이 몇 천 행짜리 엑셀을 몇 행으로 덮어썼다. 옛 행은 '열 이름' 으로 맞춰 옮긴다(옛 판 파일의 열 순서가 달라도 섞이지 않게).
          같은 글이면 이번에 읽은 줄이 이긴다 — 좋아요 수도, 예전에 '미디어 없음' 으로 잘못 적힌 것도 이때 바로잡힌다.
        ★ uri 열이 없는 '그때의 명단'(팔로워 · 팔로잉 · 차단 · 뮤트 …)은 끝까지 받은 판이면 새로 쓴다. 도중에 끊긴 판(keep_old)이면 이번에 보지
          못한 줄을 옛 명단에서 그대로 둔다(ids 로 알아본다) — 예전엔 제한에 걸려 100명만 받은 판이 몇만 명의 명단을 100명으로 덮었다.
        부르는 쪽 목록·헤더는 건드리지 않는다."""
        headers = list(headers)
        by_uri = 'uri' in headers
        if by_uri:
            ids = [("type", "uri")] if 'type' in headers else [("uri",)]
        keys = row_keys(headers, ids)
        seen, rows = set(), []
        for r in data:
            k = keys(r)
            if k and k[0] in seen:
                continue            # 쪽이 겹쳐 두 번 온 것
            seen.update(k)
            rows.append(list(r))
        if (by_uri or keep_old) and os.path.exists(filename):
            try:
                old_head, old = read_book(filename)
                if old and not any(all(c in old_head for c in cols) for cols in ids):
                    raise ValueError("알아볼 열이 없습니다")
            except Exception as e:
                if keep_old:        # 일부만 받은 명단으로, 읽지 못하는 온전한 명단을 덮지 않는다
                    return ledger_failed(filename, headers, rows, "기존 엑셀을 읽지 못해, 일부만 받은 명단으로 덮지 않았습니다")
                # 못 읽는 옛 파일은 지우지 않고 옆에 남긴다
                try:
                    shutil.copy2(filename, filename + f'.unreadable_{int(time.time())}')
                except Exception:   # ★ 남기지 못했으면 덮지 않는다 — 예전엔 사본이 실패해도 그대로 덮어 옛 줄이 사라졌다
                    return ledger_failed(filename, headers, rows, "기존 엑셀을 읽지도, 옆에 남기지도 못해 덮지 않았습니다")
                ledger_lost.add(filename)
                log(f"기존 Excel 을 읽지 못해 합치지 못했습니다(원본은 .unreadable_* 로 남김): {e}")
            else:
                # 옛 파일에만 있는 열은 뒤에 붙여 지킨다
                headers += [h for h in dict.fromkeys(old_head) if h and h not in headers]
                pos = [(old_head.index(h) if h in old_head else -1) for h in headers]
                fresh = len(rows)
                for o in old:
                    r = [(o[p] if 0 <= p < len(o) else None) for p in pos]
                    k = keys(r)
                    if not k or k[0] in seen:
                        continue
                    seen.add(k[0])
                    rows.append(r)
                if keep_old and len(rows) > fresh:
                    log(f"목록을 끝까지 받지 못했습니다 — 기존 엑셀의 {len(rows) - fresh}줄은 그대로 두고 이번에 받은 {fresh}줄을 합칩니다")

        # 새 글부터. ★ 열은 이름으로 찾는다 — 예전엔 늘 다섯째 칸으로 줄을 세워, 앞에 한 칸(type · reply_to_url)이 더 있는 글 · 답글은
        #   언어 순으로, 댓글은 글의 내용 순으로 섞였다. 이 열이 없는 명단은 받은 차례 그대로 둔다.
        if 'created_at' in headers:
            at = headers.index('created_at')
            rows.sort(key=lambda r: str(r[at] or '') if at < len(r) else '', reverse=True)
        try:
            write_book(filename, "Posts", headers, rows)
        except Exception as e:
            log(f"Excel save error: {e}")
            return ledger_failed(filename, headers, rows, save_reason(e))
        ledger_errors.pop(filename, None)
        txt = os.path.splitext(filename)[0] + '.txt'
        if txt in txt_made:      # 조금 전 중간 저장이 실패해 적어 둔 것 — 이제 엑셀에 다 있다
            txt_made.discard(txt)
            try:
                os.remove(txt)
            except OSError:
                pass
        return True

    def save_and_say(filename, data, headers, what, **k):
        """마지막 저장. 저장됐을 때만 저장됐다고 적는다."""
        if data and save_xlsx(filename, data, headers, **k):
            log(f"Excel saved: {len(data)} {what}")

    # ═══ 목록 걷기 ═══

    # ★ 최대 수집 수(화면의 '최대 수집 수', 0 = 전체). 명령마다 max_count 로 온다.
    #   예전엔 C++ 이 이 값을 넘기지 않아 5 를 넣어도 전체 모드 7종을 끝까지 받았다
    #   (실측 2026-09-15: 10분에 465파일). 목록마다 '이번에 담은 개수' 로 센다.
    cap_limit = 0
    def over_cap(n):
        return cap_limit > 0 and n >= cap_limit

    def apply_rl_settings(args):
        """커맨드에서 rate limit 설정 적용"""
        mode = args.get("rl_mode", "wait")
        mins = args.get("rl_wait_mins", 15)
        set_rate_limit_mode(mode, mins)

    def known_limit(args):
        """이미 받은 글이 몇 개 이어지면 멈추나(0 = 끝까지)."""
        try:
            return max(0, int(args.get("stop_after_known", 0) or 0))
        except (TypeError, ValueError):
            return 0

    def rest(secs):
        """쉬되 1초마다 중지를 본다 — 멈추라고 했으면 False."""
        for _ in range(secs):
            if stop_requested or check_stdin_for_quit():
                return False
            time.sleep(1)
        return True

    def ask(walk, call, before_wait=None, say=True):
        """서버에 한 번 묻는다 → 답. 요청 제한이면 기다렸다가, 잠깐의 탈이면 조금 쉬었다가 다시 묻고, 더 못 가면 까닭을 walk 에 적고
        None(중지면 까닭 없이 None).
        before_wait — 기다리기 전에 할 일(중간 저장: 기다리다 꺼도 받은 것이 남게)."""
        nonlocal waits_in_a_row
        again = 0
        while True:
            try:
                resp = call()
                walk.answered = True
                waits_in_a_row = 0
                return resp
            except Exception as e:
                walk.error = e
                if not rate_limited(e):
                    # 방금까지 답하던 서버면 세 번까지, 첫 물음부터 안 되면 한 번만 — 서버나 인터넷이 죽어 있을 때 대상마다 1분씩 붙잡지 않는다
                    most = len(RETRY_AFTER) if walk.answered else 1
                    if passing_fault(e) and again < most:
                        secs = RETRY_AFTER[again]
                        again += 1
                        log(f"서버가 잠시 답하지 않아 {secs}초 뒤에 다시 묻습니다({again}/{most}): {err_text(e)}")
                        if rest(secs):
                            continue
                        return None
                    walk.api_error = err_text(e)
                    if say:
                        log(f"API error: {walk.api_error}")
                    return None
            if before_wait is not None and rl_mode != "stop":
                before_wait()
            if not handle_rate_limit():
                if not stop_requested:
                    walk.cut = 'rate_limit'
                return None

    FEED = ['feed', 'posts', 'items']

    def pages(walk, label, call, names, what, full=None, gap=2, before_wait=None, blank_end=0, most=0):
        """목록을 한 쪽씩 낸다 — 어디서 왜 끝났는지는 walk 에 남는다. call(cursor) 가 한 쪽을 묻는다.
        ★ 목록마다 따로 적어 두었던 것을 하나로 모았다(검토 16회차). 검색 · 차단 · 뮤트 · 알림은 요청 제한을 몰라 그 자리에서 끝났고, 팔로워 · 댓글 ·
          검색은 오류를 기록에만 적고 결과에 싣지 않아, 절반만 받고도 앱이 '완료' 라고 했다.
        full 최대 수에 닿았나 · gap 쪽 사이에 쉬는 초 · most 볼 쪽 수의 끝(0 = 끝까지)
        blank_end 빈 쪽이 이만큼 이어지면 끝으로 본다 — 끝에서도 커서를 계속 줄지 모르는 목록"""
        cursor, n, blank = None, 0, 0
        while True:
            if stop_requested or check_stdin_for_quit():
                log(f"⛔ 중지 요청 감지 — {label} 수집 중단")
                return
            if most and n >= most:
                log(f"{label}: {most}쪽까지만 봅니다")
                return
            resp = ask(walk, lambda: call(cursor), before_wait)
            if resp is None:
                if stop_requested:
                    log(f"⛔ 중지 요청 감지 — {label} 수집 중단")
                return
            n += 1
            rows = pick_list(resp, names, what)
            if rows is None:         # 응답의 모양이 바뀌어 못 읽은 것은 끝이 아니다
                walk.api_error = f"응답의 모양이 바뀌어 목록({what})을 읽지 못했습니다"
                return
            # ★ 걸러진 글만 든 쪽(지워진 글 · 막힌 계정)은 비어서 온다 — 커서가 있으면 그 아래가 더 있다. 예전엔 여기서 '끝' 으로 보고 아래를 통째로 놓쳤다
            blank = 0 if rows else blank + 1
            if rows:
                yield rows
                if full is not None and full():      # 끝인지보다 먼저 본다 — 마지막 쪽의 가운데서 멈춘 것을 '다 봤다' 고 하지 않게
                    log(f"최대 수집 수 {cap_limit}개에 닿아 멈춤")
                    return
            nxt = pick(resp, ['cursor', 'next_cursor', 'nextCursor'])
            if not nxt or nxt == cursor or (blank_end and blank >= blank_end):
                walk.clean = True    # 목록의 끝
                return
            if blank >= 50:
                walk.api_error = f"빈 쪽만 {blank}번 이어져 멈췄습니다"
                log(f"API error: {walk.api_error}")
                return
            cursor = nxt
            time.sleep(gap)

    def read_profile(walk, api_handle):
        """그 계정의 프로필 → (프로필, None), 못 받았으면 (None, 결과 줄)."""
        profile = ask(walk, lambda: client.get_profile(actor=api_handle), say=False)
        if profile is not None:
            return profile, None
        if stop_requested:
            return None, {"error": "Stopped by user"}
        res = {"error": err_text(walk.error)}
        log(f"Profile error: {res['error']}")
        if walk.cut:
            res["cut"] = walk.cut
        g = profile_gone(walk.error)
        if g:
            res["gone"] = g
        return None, res

    def resting(n, before, save_now, total_media):
        """쪽 사이 — 1000개를 넘을 때마다 중간 저장하고 조금 더 쉰다.
        ★ 예전엔 딱 1000의 배수일 때만 했다. 한 쪽이 늘 100개는 아니라서(걸러진 글이 빠진다) 거의 걸리지 않았다."""
        if n // 1000 > before // 1000:
            save_now()
            time.sleep(4)
        elif n // 500 > before // 500:
            log(f"📊 진행: {n}개, 미디어 {total_media}개")
            time.sleep(1)

    def say_end(fine, text):
        log(f"Complete! {text}" if fine else f"여기까지만 받았습니다 — {text}")

    # ═══ Collection handlers ═══

    def collect_posts(args):
        apply_rl_settings(args)
        target = args.get("target", "")
        save_path = args.get("save_path", ".")
        do_media = args.get("download_media", True)
        # ★ 화면의 '답글 포함'·'리포스트 포함'. 없으면 예전처럼 다 받는다.
        inc_replies = args.get("include_replies", True)
        inc_reposts = args.get("include_reposts", True)

        short_handle, api_handle = norm_handle(target)
        user_dir = os.path.join(save_path, "bluesky", short_handle)
        media_dir = os.path.join(user_dir, "media")
        excel_dir = os.path.join(user_dir, "excel")
        os.makedirs(media_dir, exist_ok=True)
        os.makedirs(excel_dir, exist_ok=True)
        book = os.path.join(excel_dir, f"{short_handle}_posts.xlsx")

        log(f"Target: @{short_handle}")
        log(f"Save: {user_dir}")
        # 표시 이름에 범위를 넣는다 — 미디어를 끄고 다 본 것이 미디어를 켠 판을 '다 봤다' 로 만들지 않게(검토)
        walk_kind = f"bs_posts_m{int(bool(do_media))}_p{int(bool(inc_replies))}_r{int(bool(inc_reposts))}"
        walk = Walk()

        # Get profile info
        profile, failed = read_profile(walk, api_handle)
        if failed:
            return failed
        target_did = getattr(profile, 'did', '') or ''
        posts_count = getattr(profile, 'posts_count', 0) or 0
        followers_count = getattr(profile, 'followers_count', 0) or 0
        follows_count = getattr(profile, 'follows_count', 0) or 0
        log(f"Posts: {posts_count} | Followers: {followers_count} | Following: {follows_count}")
        save_profile(user_dir, profile, short_handle)
        save_profile_pictures(user_dir, profile, short_handle)

        # 프로필을 받은 뒤에 — 받지 못하고 돌아가면 표시만 지워 다음 판이 괜히 끝까지 보았다
        armed = walk_kind in take_walk_marks(excel_dir, "bs_posts_")   # 다른 범위의 표시도 함께 지운다
        sak = known_limit(args)
        # 이미 받은 글은 이번 판을 시작하기 '전' 의 엑셀로 정한다(중간 저장이 같은 파일에 쓰므로 지금 찍어 둔다)
        ks = KnownStreak(book, sak if armed else 0)
        dl_failed.clear()
        prev_failed = take_walk_failures(excel_dir, walk_kind)
        pw = PeriodWindow(args)
        pw.note(args)
        def hit():   # 최대 수 — 일찍 멈춤을 쓰면 새로 받은 것만 센다(받아 둔 것까지 세면 늘 최대 수에서 끊겨 표시가 영영 안 적혔다 — 검토)
            return over_cap(ks.new if sak > 0 else len(all_data))

        # Collect all posts
        all_data = []
        total_media = 0
        before = 0

        def save_now():   # 중간 저장 (AINU 방식)
            if all_data and save_xlsx(book, all_data, POSTS_HEAD):
                log(f"💾 중간 저장: {len(all_data)}건")

        def feed_page(cur):
            return client.get_author_feed(
                actor=api_handle, limit=100, cursor=cur,
                # 답글을 빼면 서버에서 걸러 온다 — 받아서 버리는 것보다 빠르고
                # 최대 수집 수도 '실제로 받은 것' 기준으로 맞는다.
                filter=('posts_and_author_threads' if inc_replies else 'posts_no_replies'))

        for feed in pages(walk, "포스트", feed_page, FEED, 'feed', full=hit, gap=1, before_wait=save_now):
            for item in feed:
                if hit(): break
                post = pick(item, ['post', 'value', 'record'])
                if not post:
                    continue

                # Check if repost
                is_repost = hasattr(item, 'reason') and item.reason is not None
                # 때를 먼저 본다 — 목록은 거르기 전의 모든 글이 때 순이다. 거른 뒤에 보면, 리포스트만 하는 계정은 옛것에 닿고도 끝까지 훑었다
                if not pw.keep(post, item):
                    if pw.stopped:
                        break
                    continue
                # 리포스트를 빼기로 했으면 여기서 건너뛴다(서버 필터로는 못 뺀다).
                if is_repost and not inc_reposts:
                    continue

                data = process_post(post)
                if not data:
                    continue

                if is_repost:
                    data.insert(0, 'Repost')
                    # repost_time: when the repost happened (from reason.indexed_at)
                    reason = item.reason
                    data.append(_jst_text(getattr(reason, 'indexed_at', '') or getattr(reason, 'created_at', '')))
                else:
                    data.insert(0, 'Post')
                    data.append('')  # no repost_time for original posts

                all_data.append(data)

                # Log each post like Twitter does
                media_tag = f" 📎{data[12]}" if data[12] else ""
                rt_tag = f" ♻️@{data[6]}" if is_repost else ""
                log(f"[{len(all_data)}] {data[5]} ❤{data[8]}{media_tag}{rt_tag} {data[3][:80]}")

                if do_media:
                    total_media += download_media_files(post, media_dir, data[1:], action_type="posts")  # skip type column

                if not is_repost:
                    ks.own(post, target_did)   # 그 계정이 마지막으로 쓴 때 — 뜸한 계정 판정
                if ks.see(data[0], data[1]):
                    break

            progress(ks.new if pw.check else len(all_data), total_media, fresh=ks.new, newest=ks.newest)
            if pw.stopped and pw.check:
                log(f"지난 수집 뒤에 올라온 글을 다 보았습니다 — 새 글 {ks.new}개")
                walk.clean = True
                break
            if pw.stopped:
                log("기간의 시작 날보다 옛 글에 닿아 여기서 멈춥니다")
                break
            if ks.stopped:
                log(f"이미 받은 글이 {ks.stopped}개 이어져 여기서 멈춥니다 — 새 글 {ks.new}개")
                walk.clean = True
                break
            resting(len(all_data), before, save_now, total_media)
            before = len(all_data)

        # Final save
        save_and_say(book, all_data, POSTS_HEAD, "posts")
        fine = not walk.broken() and not stop_requested and book not in ledger_errors
        say_end(fine, f"Posts: {len(all_data)}, Media: {total_media}")
        progress(ks.new if pw.check else len(all_data), total_media, "완료" if fine else "수집 중...", fresh=ks.new, newest=ks.newest)
        dl_blocked = finish_failures(excel_dir, walk_kind, prev_failed, ks, sak)
        # 기간 판은 목록 전체를 본 것이 아니다. [새글확인] 도 그렇지만, 앞 판이 끝까지 본 것(armed)이면 그 뒤를 이었으니 표시를 물려준다
        # ★ 엑셀을 쓰지 못한 판은 적지 않는다 — 적어 두면 다음 판들이 그 위에서 일찍 멈춰, 빠진 줄을 4~5주 동안 다시 받지 않았다(검토 16회차)
        if walk.clean and not walk.broken() and not hit() and not dl_blocked and ledger_ok(book) and (not pw.on or (pw.check and armed)):
            put_walk_mark(excel_dir, walk_kind)
        elif (walk.broken() or stop_requested) and not ks.new and not dl_failed and ledger_ok(book):
            give_back_walk_marks(excel_dir, "bs_posts_")
        return {"status": "ok", "posts": len(all_data), "media": total_media, **ks.fields(),
                "whole": bool(walk.clean and not walk.broken() and not dl_blocked and book not in ledger_errors),   # 볼 데까지 다 보고 다 받았나([새글확인])
                **walk.fields()}

    def collect_likes(args):
        apply_rl_settings(args)
        target = args.get("target", "")
        save_path = args.get("save_path", ".")
        do_media = args.get("download_media", True)

        short_handle, api_handle = norm_handle(target)
        user_dir = os.path.join(save_path, "bluesky", short_handle)
        media_dir = os.path.join(user_dir, "media")
        excel_dir = os.path.join(user_dir, "excel")
        os.makedirs(media_dir, exist_ok=True)
        os.makedirs(excel_dir, exist_ok=True)
        book = os.path.join(excel_dir, f"{short_handle}_likes.xlsx")

        log(f"Collecting likes for @{short_handle}")
        walk_kind = f"bs_likes_m{int(bool(do_media))}"
        walk = Walk()

        profile, failed = read_profile(walk, api_handle)
        if failed:
            return failed
        user_did = getattr(profile, 'did', '') or ''
        # ★ 좋아요는 그 계정 자신만 볼 수 있다(getActorLikes 는 actor 가 묻는 계정이어야 한다). 남의 계정이면 묻지 않고 넘어간다 —
        #   묻던 때는 늘 거절당해, '전체' 로 받는 대상 목록이 블루스카이 대상을 모두 ✕ 로 적었다(검토). 로그인한 계정이 여럿이면
        #   그 대상 자신으로 로그인한 계정으로 묻는다. 계정 정보(me)를 모르는 옛 꾸러미면 예전처럼 지금 계정으로 묻는다.
        my_dids = [getattr(getattr(c, 'me', None), 'did', '') or '' for c in clients]
        likes_client = client
        if any(my_dids):
            if user_did not in my_dids:
                log("좋아요는 로그인한 그 계정 것만 볼 수 있어 건너뜁니다")
                return {"status": "ok", "count": 0, "media": 0, "skipped": True}
            likes_client = clients[my_dids.index(user_did)]
        marks = take_walk_marks(excel_dir, "bs_likes_")
        armed = walk_kind in marks
        sak = known_limit(args)
        dl_failed.clear()
        prev_failed = take_walk_failures(excel_dir, walk_kind)
        # ★ 이 판이 도중에 끊겨도 남긴다(끝나면 finish_failures 가 새로 적는다) — 위쪽 표시는 남고 이것만 사라져, 멈춘 확인 뒤로는 받지 못한
        #   미디어를 영영 다시 받지 않았다(검토 19회차)
        put_walk_failures(excel_dir, walk_kind, prev_failed)
        # ★ [새글확인](검토 15회차) — 좋아요에는 누른 때가 없어 '지난 수집 뒤의 것' 을 시각으로 가릴 수 없다. 받아 둔 것이 이어지는 데서 멈추되, 앞 판이
        #   맨 위부터 빈틈없이 받아 둔 때(top 표시 — 최대 수로 끊긴 판도 위쪽은 이어져 있다)만 믿는다. 끊긴 확인 뒤에는 표시가 없어 끝까지 본다 —
        #   위쪽만 받아 둔 데서 멈추면 그 아래의 새 좋아요를 영영 건너뛴다.
        check_new = bool(args.get("check_new"))
        top_kind = f"bs_likes_top_m{int(bool(do_media))}"
        ks = KnownStreak(book)
        top = None
        top_path = os.path.join(excel_dir, f".hanishiki_walk_{top_kind}.json")
        if top_kind in marks and _walk_taken[top_path].get("uris"):
            # ★ 이 판이 새로 적지 못하고 끝나도(중지 · 기간 · 끊김) 남긴다 — 멈출 데를 장부의 줄이 아니라 적힌 주소로 정하므로 그대로 맞다.
            #   예전엔 기간 수집이나 멈춘 확인 한 번에 표시가 사라져, 다음 확인이 옛 좋아요 수백 건을 새것이라고 알렸다(검토 18회차)
            _write_walk_file(top_path, _walk_taken[top_path])
        if check_new and not armed and sak > 0 and top_kind in marks:
            top = TopPart(_walk_taken[top_path], sak, prev_failed)
            if top.uris and ks.uris.isdisjoint(top.uris):
                top = None      # 엑셀을 지웠거나 옮겼다 — 받아 둔 것이 없으니 그 표시로 멈추면 아무것도 받지 않는다
        if check_new and not armed and top is None:
            log("지난번에 좋아요를 맨 위부터 이어 받지 못해, 이번에는 좋아요 목록을 끝까지 봅니다")
        # 주소가 적힌 표시면 TopPart 가 멈출 데를 정하고, 줄 수만 적힌 옛 표시면 이어진 수로 정한다
        ks.stop_after = sak if armed else top.need if top is not None and not top.at else 0
        pw = PeriodWindow(args, ordered=False)   # 좋아한 순서라 글의 날짜 순이 아니다 — 거르기만 한다
        pw.note(args)
        def hit():   # 최대 수 — 일찍 멈춤을 쓰면 새로 받은 것만 센다(받아 둔 것까지 세면 늘 최대 수에서 끊겨 표시가 영영 안 적혔다 — 검토)
            return over_cap(ks.new if sak > 0 else len(all_data))

        all_data = []
        total_media = 0
        before = 0
        held = []   # 지난번에도 있었지만 최대 수에 걸려 안 받은 것 — 지나간 것으로 드러나면 두고 가고, 다시 눌러 위로 올라온 것이면 새것으로 받는다
        rest = []   # 이번에 최대 수에 걸려 같은 쪽에서 받지 않은 것 — 다음 확인이 알아보게 표시에 적는다

        def save_now():
            if all_data and save_xlsx(book, all_data, LIKES_HEAD):
                log(f"💾 중간 저장: {len(all_data)}건")

        def take(post):
            nonlocal total_media
            data = process_post(post)
            if not data:
                return
            all_data.append(data)
            # Log each liked post
            media_tag = f" 📎{data[11]}" if data[11] else ""
            log(f"[{len(all_data)}] {data[4]} @{data[5]} ❤{data[7]}{media_tag} {data[2][:80]}")
            if do_media:
                total_media += download_media_files(post, media_dir, data, action_type="likes")
            ks.see(None, data[0])   # 받을 것은 받은 뒤에 센다(멈추는 좋아요의 미디어도 확인)

        def take_held():
            for h in held:
                take(h)
            held.clear()

        def likes_page(cur):
            return likes_client.app.bsky.feed.get_actor_likes({'actor': user_did, 'limit': 100, **({'cursor': cur} if cur else {})})

        def post_of(item):
            return pick(item, ['post', 'value', 'record'])

        def uris_of(items):
            return [str(getattr(post_of(x), 'uri', '') or '') for x in items]

        passed = False
        for feed in pages(walk, "좋아요", likes_page, FEED, 'feed', full=hit, before_wait=save_now, blank_end=3):
            for i, item in enumerate(feed):
                if hit():
                    rest = uris_of(feed[i:])
                    break
                post = post_of(item)
                if not post or not pw.keep(post):   # 기간은 그 글을 쓴 때로
                    continue
                if top is None or not top.at:
                    take(post)
                else:
                    uri = getattr(post, 'uri', '') or ''
                    place = top.see(uri)
                    if place is None and top.enough(uris_of(feed[i:])):
                        passed = True       # 윗부분을 지나 모르는 것이 나왔다 — 그 아래의 안 받은 옛것이다
                        break
                    if not place:           # 모르는 것이 나왔거나 순서가 어긋났다 — 들고 있던 것은 위로 올라온 것이다
                        take_held()
                    if place is not None and uri in top.below and not ks.is_known(None, uri):
                        held.append(post)
                    else:
                        take(post)
                    under = uris_of(feed[i + 1:])
                    passed = top.passed(under)
                    if top.last < top.far or top.risen(under):
                        ks.stopped = 0      # 지난번에 미디어를 받지 못한 것까지는, 또 다시 눌러 올라온 것들에서는 이어진 수로도 멈추지 않는다
                if passed or ks.stopped:
                    break

            progress(ks.new if check_new else len(all_data), total_media, fresh=ks.new)
            if passed:
                log(f"지난번에 이어 본 윗부분을 지나 여기서 멈춥니다 — 새로 {ks.new}개")
                ks.stopped = ks.stopped or top.run
            elif ks.stopped:
                log(f"이미 받은 좋아요가 {ks.stopped}개 이어져 여기서 멈춥니다 — 새로 {ks.new}개")
            if ks.stopped:
                walk.clean = True
                break
            resting(len(all_data), before, save_now, total_media)
            before = len(all_data)

        save_and_say(book, all_data, LIKES_HEAD, "likes")

        dl_blocked = finish_failures(excel_dir, walk_kind, prev_failed, ks, sak)
        # 기간 판은 목록 전체를 본 것이 아니다. 표시 없이 받아 둔 데서 멈춘 확인도(그 아래를 끝까지 본 적이 없다)
        if walk.clean and not walk.broken() and not hit() and not dl_blocked and not pw.on and ledger_ok(book) and (armed or not ks.stopped) and not held:
            put_walk_mark(excel_dir, walk_kind)
        # 맨 위부터 이어 받았다 — 보통 판은 최대 수에서 끊겨도 그렇다. 확인은 다 본 것만(끊기면 그 아래 새 좋아요가 남는다)
        # ★ 요청 제한 · 오류 · 중지로 끊긴 판은 보통 판도 적지 않는다. 예전엔 제한에 걸린 판이 적어서, 그 아래에 못 받은 새 좋아요를 두고
        #   다음 확인이 '새것 없음' 이라고 했다(검토 16회차). 미디어 하나를 못 받은 것은 상관없다 — 그 글까지는 다음 확인이 다시 간다(TopPart.far)
        if not pw.on and not walk.broken() and not stop_requested and ledger_ok(book) and (walk.clean or not check_new):
            put_walk_mark(excel_dir, top_kind, fresh=True,
                          **top_mark([r[0] for r in all_data], rest + [str(getattr(h, 'uri', '') or '') for h in held], top if ks.stopped else None))
        elif (walk.broken() or stop_requested) and not ks.new and not dl_failed and ledger_ok(book):
            give_back_walk_marks(excel_dir, "bs_likes_")
        res = {"status": "ok", "count": len(all_data), "media": total_media, **ks.fields(),
               "whole": bool(walk.clean and not walk.broken() and not dl_blocked and book not in ledger_errors), **walk.fields()}
        res.pop("newest", None)   # 남의 글 — 그 계정이 얼마나 자주 쓰는지와 상관없다
        return res

    def collect_people(args, what, label, names, call):
        """팔로워 · 팔로잉 — 하는 일이 같아 하나로 모았다(따로 있던 때는 고칠 때마다 한쪽을 빠뜨리기 쉬웠다)."""
        apply_rl_settings(args)
        target = args.get("target", "")
        save_path = args.get("save_path", ".")

        short_handle, api_handle = norm_handle(target)
        user_dir = os.path.join(save_path, "bluesky", short_handle)
        excel_dir = os.path.join(user_dir, "excel")
        date_dir = os.path.join(user_dir, "profiles", _jst_now().strftime("%Y-%m-%d"))
        os.makedirs(date_dir, exist_ok=True)
        os.makedirs(excel_dir, exist_ok=True)
        book = os.path.join(excel_dir, f"{short_handle}_{what}.xlsx")

        log(f"Collecting {what} for @{short_handle}")
        walk = Walk()
        all_data = []

        def full():
            return over_cap(len(all_data))

        def save_now():
            if all_data and save_xlsx(book, all_data, PEOPLE_HEAD, ids=PEOPLE_IDS, keep_old=True):
                log(f"💾 중간 저장: {len(all_data)}명")

        for people in pages(walk, label, lambda cur: call(api_handle, cur), names, what, full=full, before_wait=save_now):
            for f in people:
                if full(): break
                fhandle = getattr(f, 'handle', '')
                name = getattr(f, 'display_name', '')
                desc = getattr(f, 'description', '') or ''
                fc = getattr(f, 'followers_count', 0) or 0
                fwc = getattr(f, 'follows_count', 0) or 0
                pc = getattr(f, 'posts_count', 0) or 0
                avatar = getattr(f, 'avatar', '') or ''
                banner = getattr(f, 'banner', '') or ''

                all_data.append([getattr(f, 'did', ''), fhandle, name, desc[:300], fc, fwc, pc, avatar, banner])
                log(f"[{len(all_data)}] @{fhandle} ({name}) 팔로워:{fc} 팔로잉:{fwc} 포스트:{pc}")

                # Download profile pic & banner (date-based folder)
                # ★ 핸들이 끊긴 계정은 모두 'handle.invalid' 로 온다 — 그 이름으로 적으면 첫 사람의 그림만 남는다
                who = safe_name(getattr(f, 'did', '') if fhandle == 'handle.invalid' else fhandle)
                save_picture(avatar, os.path.join(date_dir, f"{who}_avatar.jpg"))
                save_picture(banner, os.path.join(date_dir, f"{who}_banner.jpg"))

            progress(len(all_data), 0)

        say_pictures()
        save_and_say(book, all_data, PEOPLE_HEAD, what, ids=PEOPLE_IDS, keep_old=not walk.clean)
        return {"status": "ok", "count": len(all_data), **walk.fields()}

    def collect_followers(args):
        return collect_people(args, "followers", "팔로워", ['followers', 'subjects', 'items'],
                              lambda actor, cur: client.get_followers(actor=actor, limit=100, cursor=cur))

    def collect_following(args):
        return collect_people(args, "following", "팔로잉", ['follows', 'subjects', 'items'],
                              lambda actor, cur: client.get_follows(actor=actor, limit=100, cursor=cur))

    def collect_mine(args, name, label, names, call, headers, ids, to_row, most=0):
        """로그인한 계정 자신의 목록(차단 · 뮤트 · 알림 · 쪽지).
        ★ 처음부터 끝까지 첫 계정으로 묻는다 — 요청 제한 때 계정을 바꾸면 남은 쪽이 다른 계정의 목록이 된다."""
        apply_rl_settings(args)
        excel_dir = os.path.join(args.get("save_path", "."), "bluesky", f"_{name}", "excel")
        os.makedirs(excel_dir, exist_ok=True)
        book = os.path.join(excel_dir, f"{name}.xlsx")
        mine = clients[0]
        walk = Walk()
        all_data = []

        def full():
            return over_cap(len(all_data))

        for rows in pages(walk, label, lambda cur: call(mine, {'limit': 100, **({'cursor': cur} if cur else {})}), names, name,
                          full=full, blank_end=3, most=most):
            for x in rows:
                if full(): break
                all_data.append(to_row(x))
            progress(len(all_data), 0)

        save_and_say(book, all_data, headers, name, ids=ids, keep_old=not walk.clean)
        return {"status": "ok", "count": len(all_data), **walk.fields()}

    def person_row(p):
        return [getattr(p, 'did', ''), getattr(p, 'handle', ''), getattr(p, 'display_name', ''),
                (getattr(p, 'description', '') or '')[:300], getattr(p, 'avatar', '') or '']

    def collect_blocks(args):
        return collect_mine(args, "blocks", "차단 목록", ['blocks'], lambda c, p: c.app.bsky.graph.get_blocks(p),
                            ["DID", "Handle", "Name", "Description", "Avatar"], PEOPLE_IDS, person_row)

    def collect_mutes(args):
        return collect_mine(args, "mutes", "뮤트 목록", ['mutes'], lambda c, p: c.app.bsky.graph.get_mutes(p),
                            ["DID", "Handle", "Name", "Description", "Avatar"], PEOPLE_IDS, person_row)

    def collect_notifications(args):
        def row(n):
            author = getattr(n, 'author', None)
            record = getattr(n, 'record', None)
            return [getattr(n, 'uri', ''), getattr(n, 'reason', ''), str(getattr(n, 'is_read', '')),
                    getattr(author, 'handle', '') if author else '',
                    getattr(author, 'display_name', '') if author else '',
                    ((getattr(record, 'text', '') if record else '') or '')[:100],
                    getattr(n, 'indexed_at', '')]
        return collect_mine(args, "notifications", "알림", ['notifications'], lambda c, p: c.app.bsky.notification.list_notifications(p),
                            ["URI", "Reason", "Read", "Author Handle", "Author Name", "Text", "Date"], [("Reason", "URI")], row,
                            most=50)

    def collect_messages(args):
        def ask_chat(c, p):
            # ★ 쪽지는 채팅 서버가 따로 있다 — SDK 의 안내대로 그리로 보낸다. 그냥 물으면 계정 서버가 모르는 물음이라며 거절한다
            chat = c.with_bsky_chat_proxy() if hasattr(c, 'with_bsky_chat_proxy') else c
            return chat.chat.bsky.convo.list_convos(p)

        def row(c):
            members = getattr(c, 'members', None) or []
            last = getattr(c, 'last_message', None)
            return [getattr(c, 'id', ''),
                    ', '.join(getattr(m, 'handle', '') or '' for m in members),
                    ', '.join(getattr(m, 'display_name', '') or '' for m in members),
                    ((getattr(last, 'text', '') if last else '') or '')[:100],
                    getattr(c, 'updated_at', '') or '']
        return collect_mine(args, "messages", "쪽지", ['convos'], ask_chat,
                            ["Convo ID", "Members", "Names", "Last Message", "Updated At"], [("Convo ID",)], row)

    def collect_search(args):
        apply_rl_settings(args)
        query = args.get("query", "")
        save_path = args.get("save_path", ".")
        do_media = args.get("download_media", True)

        # 끝의 공백을 뗀다 — 윈도우는 \\?\ 경로로 만들면 끝에 공백 든 폴더가 그대로 생겨 탐색기로 열지도 지우지도 못한다(두 판 이름도 같게)
        safe_query = re.sub(r'[^\w\s-]', '', query)[:30].strip()
        user_dir = os.path.join(save_path, "bluesky", f"_search_{safe_query}")
        media_dir = os.path.join(user_dir, "media")
        excel_dir = os.path.join(user_dir, "excel")
        os.makedirs(media_dir, exist_ok=True)
        os.makedirs(excel_dir, exist_ok=True)
        book = os.path.join(excel_dir, f"search_{safe_query}.xlsx")

        log(f"Searching: {query}")
        walk = Walk()
        all_data = []
        total_media = 0

        def full():
            return over_cap(len(all_data))

        def save_now():
            if all_data and save_xlsx(book, all_data, SEARCH_HEAD):
                log(f"💾 중간 저장: {len(all_data)}건")

        def search_page(cur):
            return client.app.bsky.feed.search_posts({'q': query, 'limit': 100, **({'cursor': cur} if cur else {})})

        for posts in pages(walk, "검색", search_page, ['posts', 'feed', 'items'], 'searchPosts', full=full, before_wait=save_now,
                           blank_end=3, most=100):
            for post in posts:
                if full(): break
                data = process_post(post)
                if data:
                    all_data.append(data)
                    if do_media:
                        total_media += download_media_files(post, media_dir, data, action_type="search")
            progress(len(all_data), total_media)

        save_and_say(book, all_data, SEARCH_HEAD, "posts")
        return {"status": "ok", "count": len(all_data), "media": total_media, **walk.fields()}

    def collect_profile(args):
        apply_rl_settings(args)
        target = args.get("target", "")
        save_path = args.get("save_path", ".")

        short_handle, api_handle = norm_handle(target)
        user_dir = os.path.join(save_path, "bluesky", short_handle)
        os.makedirs(user_dir, exist_ok=True)

        profile, failed = read_profile(Walk(), api_handle)
        if failed:
            return failed
        saved = save_profile(user_dir, profile, short_handle)
        save_profile_pictures(user_dir, profile, short_handle)
        if saved:
            log(f"Profile saved for @{short_handle}")
        return {"status": "ok"}

    def save_profile(user_dir, profile, short_handle):
        """프로필을 엑셀 한 장으로. 썼으면 True."""
        # ★ excel_dir을 user_dir에서 파생 — 호출 컨텍스트의 클로저에 의존하지 않음
        #   (이전: collect_profile/collect_posts 등에 정의된 excel_dir을 참조하려 했는데
        #    save_profile은 동일 스코프 함수라 그 변수가 안 보여서 NameError 발생)
        excel_dir = os.path.join(user_dir, "excel")
        book = os.path.join(excel_dir, f"{short_handle}_profile.xlsx")
        items = [
            ("Handle", getattr(profile, 'handle', '')),
            ("Display Name", getattr(profile, 'display_name', '')),
            ("Description", getattr(profile, 'description', '')),
            ("DID", getattr(profile, 'did', '')),
            ("Followers", getattr(profile, 'followers_count', 0)),
            ("Following", getattr(profile, 'follows_count', 0)),
            ("Posts", getattr(profile, 'posts_count', 0)),
            ("Avatar URL", getattr(profile, 'avatar', '')),
            ("Banner URL", getattr(profile, 'banner', '')),
            ("Created At", _jst_text(getattr(profile, 'created_at', ''))),
            ("Indexed At", _jst_text(getattr(profile, 'indexed_at', ''))),
        ]
        try:
            os.makedirs(excel_dir, exist_ok=True)
            write_book(book, "Profile", ["Item", "Value"], [(k, str(v) if v else '') for k, v in items], {'A': 20, 'B': 60})
        except Exception as e:
            log(f"Profile save error: {e}")
            ledger_errors[book] = save_reason(e)
            return False
        return True

    def collect_replies(args):
        """Collect all replies the user posted to other people's posts."""
        apply_rl_settings(args)
        target = args.get("target", "")
        save_path = args.get("save_path", ".")
        do_media = args.get("download_media", True)

        short_handle, api_handle = norm_handle(target)
        user_dir = os.path.join(save_path, "bluesky", short_handle)
        media_dir = os.path.join(user_dir, "media")
        excel_dir = os.path.join(user_dir, "excel")
        os.makedirs(media_dir, exist_ok=True)
        os.makedirs(excel_dir, exist_ok=True)
        book = os.path.join(excel_dir, f"{short_handle}_replies.xlsx")

        log(f"Collecting replies by @{short_handle}")
        walk_kind = f"bs_replies_m{int(bool(do_media))}"
        armed = walk_kind in take_walk_marks(excel_dir, "bs_replies_")
        sak = known_limit(args)
        ks = KnownStreak(book, sak if armed else 0)
        dl_failed.clear()
        prev_failed = take_walk_failures(excel_dir, walk_kind)
        pw = PeriodWindow(args)
        pw.note(args)
        def hit():   # 최대 수 — 일찍 멈춤을 쓰면 새로 받은 것만 센다(받아 둔 것까지 세면 늘 최대 수에서 끊겨 표시가 영영 안 적혔다 — 검토)
            return over_cap(ks.new if sak > 0 else len(all_data))

        walk = Walk()
        all_data = []
        total_media = 0
        before = 0

        def save_now():
            if all_data and save_xlsx(book, all_data, REPLIES_HEAD):
                log(f"💾 중간 저장: {len(all_data)}건")

        def feed_page(cur):   # posts_with_replies: 포스트 + 답글 포함
            return client.get_author_feed(actor=api_handle, limit=100, cursor=cur, filter='posts_with_replies')

        for feed in pages(walk, "답글", feed_page, FEED, 'feed', full=hit, gap=1, before_wait=save_now):
            for item in feed:
                if hit(): break
                post = pick(item, ['post', 'value', 'record'])
                if not post:
                    continue

                # 답글만 필터링 (reply가 있는 것)
                reply_info = getattr(item, 'reply', None)
                record = getattr(post, 'record', None)
                reply_ref = getattr(record, 'reply', None) if record else None

                if not pw.keep(post, item):   # 때를 먼저 — 답글이 없는 계정도 옛것에 닿으면 멈춘다(글과 같다)
                    if pw.stopped:
                        break
                    continue
                if not reply_info and not reply_ref:
                    continue  # 원본 포스트는 스킵, 답글만

                data = process_post(post)
                if not data:
                    continue

                # 답글 대상 포스트 URL 추출
                reply_to_url = ''
                if reply_info:
                    parent = getattr(reply_info, 'parent', None)
                    if parent:
                        p_author = getattr(parent, 'author', None)
                        p_handle = getattr(p_author, 'handle', '') if p_author else ''
                        p_uri = getattr(parent, 'uri', '') or ''
                        p_id = p_uri.split('/')[-1] if p_uri else ''
                        if p_handle and p_id:
                            reply_to_url = f"https://bsky.app/profile/{p_handle}/post/{p_id}"

                all_data.append([reply_to_url] + data)

                # Log
                media_tag = f" 📎{data[11]}" if data[11] else ""
                log(f"[{len(all_data)}] {data[4]} ❤{data[7]}{media_tag} ↩️ {data[2][:80]}")

                if do_media:
                    total_media += download_media_files(post, media_dir, data, action_type="replies")

                if getattr(item, 'reason', None) is None:   # 리포스트(남의 답글)는 그 계정의 활동 시각이 아니다
                    ks.own(post)
                if ks.see(None, data[0]):
                    break

            progress(ks.new if pw.check else len(all_data), total_media, fresh=ks.new, newest=ks.newest)
            if pw.stopped and pw.check:
                log(f"지난 수집 뒤에 올라온 답글을 다 보았습니다 — 새로 {ks.new}개")
                walk.clean = True
                break
            if pw.stopped:
                log("기간의 시작 날보다 옛 글에 닿아 여기서 멈춥니다")
                break
            if ks.stopped:
                log(f"이미 받은 답글이 {ks.stopped}개 이어져 여기서 멈춥니다 — 새로 {ks.new}개")
                walk.clean = True
                break
            resting(len(all_data), before, save_now, total_media)
            before = len(all_data)

        save_and_say(book, all_data, REPLIES_HEAD, "replies")
        fine = not walk.broken() and not stop_requested and book not in ledger_errors
        say_end(fine, f"Replies: {len(all_data)}, Media: {total_media}")
        progress(ks.new if pw.check else len(all_data), total_media, "완료" if fine else "수집 중...", fresh=ks.new, newest=ks.newest)
        dl_blocked = finish_failures(excel_dir, walk_kind, prev_failed, ks, sak)
        # 표시를 적는 조건은 글(collect_posts)과 같다
        if walk.clean and not walk.broken() and not hit() and not dl_blocked and ledger_ok(book) and (not pw.on or (pw.check and armed)):
            put_walk_mark(excel_dir, walk_kind)
        elif (walk.broken() or stop_requested) and not ks.new and not dl_failed and ledger_ok(book):
            give_back_walk_marks(excel_dir, "bs_replies_")
        return {"status": "ok", "count": len(all_data), "media": total_media, **ks.fields(),
                "whole": bool(walk.clean and not walk.broken() and not dl_blocked and book not in ledger_errors), **walk.fields()}

    def collect_comments(args):
        """Collect all replies/comments on a user's posts using getPostThread."""
        apply_rl_settings(args)
        target = args.get("target", "")
        save_path = args.get("save_path", ".")
        do_media = args.get("download_media", True)

        short_handle, api_handle = norm_handle(target)
        user_dir = os.path.join(save_path, "bluesky", short_handle)
        media_dir = os.path.join(user_dir, "media")
        excel_dir = os.path.join(user_dir, "excel")
        os.makedirs(media_dir, exist_ok=True)
        os.makedirs(excel_dir, exist_ok=True)
        book = os.path.join(excel_dir, f"{short_handle}_comments.xlsx")

        log(f"Collecting comments on @{short_handle}'s posts")
        walk = Walk()

        def all_replies(thread):
            """글 하나에 달린 답글을 모두 → (깊이, 글), 화면에 보이는 차례로.
            ★ 되부르기(재귀)로 하지 않는다 — 천 단 가까이 이어진 대화에서 파이썬이 멈춰, 그때까지 모은 댓글을 모두 잃었다."""
            stack = [(0, r) for r in reversed(getattr(thread, 'replies', None) or [])]
            while stack:
                depth, node = stack.pop()
                post = getattr(node, 'post', None)
                if not post:
                    continue
                yield depth, post
                stack += [(depth + 1, r) for r in reversed(getattr(node, 'replies', None) or [])]

        # Step 1: Get all posts from the user
        log("Phase 1: Fetching user's posts...")
        post_uris = {}   # 주소 → 답글 수. 같은 글이 두 번 나와도(제 글을 제가 리포스트) 한 번만 묻는다
        for feed in pages(walk, "댓글", lambda cur: client.get_author_feed(actor=api_handle, limit=100, cursor=cur, filter='posts_no_replies'),
                          FEED, 'feed'):
            for item in feed:
                post = pick(item, ['post', 'value', 'record'])
                if not post:
                    continue
                uri = getattr(post, 'uri', '')
                reply_count = (pick(post, ['reply_count', 'replyCount', 'replies_count'], 0) or 0)
                if uri and reply_count > 0:
                    post_uris.setdefault(uri, reply_count)

        log(f"Found {len(post_uris)} posts with replies (total reply indicators: {sum(post_uris.values())})")

        # Step 2: For each post with replies, fetch the full thread
        log("Phase 2: Fetching reply threads...")
        all_comments = []
        total_media = 0
        before = 0
        unread, in_a_row = 0, 0   # 읽지 못한 대화의 수 · 잇따라 못 읽은 수

        def save_now():
            if all_comments and save_xlsx(book, all_comments, COMMENTS_HEAD):
                log(f"💾 중간 저장: {len(all_comments)}건")

        for idx, uri in enumerate(post_uris):
            if walk.cut:
                break        # 글 목록에서 이미 제한에 걸려 끝났다 — 더 물어도 막힌다
            if stop_requested or check_stdin_for_quit():
                log("⛔ 중지 요청 감지 — 댓글 수집 중단")
                break
            if over_cap(len(all_comments)):
                log(f"최대 수집 수 {cap_limit}개에 닿아 멈춤")
                break
            # depth=1000 to get as many nested replies as possible
            # The API typically returns up to ~1000 replies per thread
            # ★ 제한에 걸리면 다른 목록과 같이 기다린다. 예전엔 여기서만 60초를 쉬고 한 번 더 물어 보고는, 안 되면 말없이 다음 글로 넘어갔다
            one = Walk()
            one.answered = walk.answered
            resp = ask(one, lambda: client.app.bsky.feed.get_post_thread({'uri': uri, 'depth': 1000, 'parentHeight': 0}), save_now, say=False)
            if resp is None:
                if one.cut or stop_requested:
                    walk.cut = one.cut
                    break
                if 'NotFound' in one.api_error or 'not found' in one.api_error:
                    continue     # 그사이 지워진 글
                unread += 1
                in_a_row += 1
                log(f"API error: {one.api_error} ({uri})")
                walk.api_error = f"대화 {unread}개를 읽지 못했습니다: {one.api_error}"
                if in_a_row >= 5:
                    log("대화를 잇따라 5개 읽지 못해 여기서 멈춥니다")
                    break
                continue
            in_a_row = 0

            thread = pick(resp, ['thread', 'post', 'value'])
            if not thread:
                continue

            # Get parent post info for context
            parent_post = getattr(thread, 'post', None)
            parent_url = ''
            if parent_post:
                p_uri = getattr(parent_post, 'uri', '') or ''
                p_author = getattr(parent_post, 'author', None)
                p_handle = getattr(p_author, 'handle', '') if p_author else ''
                p_id = p_uri.split('/')[-1] if p_uri else ''
                parent_url = f"https://bsky.app/profile/{p_handle}/post/{p_id}"

            for depth, post in all_replies(thread):
                if over_cap(len(all_comments)):   # 대화 하나에서 넘친 것은 미디어도 받지 않는다
                    break
                data = process_post(post)
                if not data:
                    continue
                all_comments.append([parent_url, depth] + data)
                if do_media:
                    total_media += download_media_files(post, media_dir, data, action_type="comments")

            if (idx + 1) % 10 == 0 or idx == len(post_uris) - 1:
                progress(len(all_comments), total_media, f"댓글 수집 중... ({idx+1}/{len(post_uris)} posts)")
                log(f"Progress: {idx+1}/{len(post_uris)} posts → {len(all_comments)} comments")

            # Rate limit: be gentle
            time.sleep(0.5)

            # Intermediate save every 1000 comments
            if len(all_comments) // 1000 > before // 1000:
                save_now()
            before = len(all_comments)

        # Final save
        save_and_say(book, all_comments, COMMENTS_HEAD, "comments")
        fine = not walk.broken() and not stop_requested and book not in ledger_errors
        say_end(fine, f"Comments: {len(all_comments)}, Media: {total_media}")
        progress(len(all_comments), total_media, "완료" if fine else "수집 중...")
        return {"status": "ok", "count": len(all_comments), "media": total_media, **walk.fields()}

    # ═══ Command loop ═══
    handlers = {
        "posts": collect_posts,
        "likes": collect_likes,
        "replies": collect_replies,
        "media": lambda a: collect_posts({**a, "download_media": True}),
        "followers": collect_followers,
        "following": collect_following,
        "blocks": collect_blocks,
        "mutes": collect_mutes,
        "search": collect_search,
        "notifications": collect_notifications,
        "messages": collect_messages,
        "profile": collect_profile,
        "comments": collect_comments,
    }
    no_target = {"blocks", "mutes", "search", "notifications", "messages"}

    def bad_target(target):
        """대상 이름이 폴더 이름 하나가 될 수 없으면 True — '..' 나 '/' 가 들면 저장 폴더 밖이나 엉뚱한 곳에 쓴다."""
        short = norm_handle(str(target or ""))[0]
        return short in ("", ".", "..") or any(ch in short for ch in "/\\\x00")

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        try:
            args = json.loads(line)
        except json.JSONDecodeError as e:
            print(json.dumps({"error": f"Invalid JSON: {e}"}), flush=True)
            continue

        action = args.get("action", "")

        if action == "quit":
            print(json.dumps({"status": "bye"}), flush=True)
            break

        if action == "ping":
            print(json.dumps({"status": "pong"}), flush=True)
            continue

        handler = handlers.get(action)
        if handler:
            rate_limit_count = 0  # reset per action
            adaptive_delay = 1.0  # reset adaptive delay per action
            stop_requested = False  # reset stop flag per action
            ledger_errors.clear()
            ledger_lost.clear()
            txt_made.clear()
            dl_failed.clear()
            _shown[:] = 0, 0
            try:
                cap_limit = max(0, int(args.get("max_count", 0) or 0))
            except (TypeError, ValueError):
                cap_limit = 0
            try:
                if action not in no_target and bad_target(args.get("target")):
                    result = {"error": f"대상 이름을 읽을 수 없습니다({str(args.get('target') or '')[:60]}) — 핸들만 적어 주십시오"}
                else:
                    result = handler(args)
            except Exception as e:
                result = {"error": err_text(e)}
            if ledger_errors:   # 어느 종류든 여기서 한 번에 싣는다 — 종류마다 적으면 하나는 빠뜨린다
                result["ledger_error"] = "; ".join(f"{os.path.basename(p)}: {why}" for p, why in ledger_errors.items())
            # 오류 글에도 서버가 준 글이 섞인다 — 앱이 기록에 적으므로 로그 줄과 같이 다룬다
            print(json.dumps({k: shown(v) if isinstance(v, str) else v for k, v in result.items()}), flush=True)
        else:
            print(json.dumps({"error": f"Unknown action: {action}"}), flush=True)

if __name__ == "__main__":
    main()
