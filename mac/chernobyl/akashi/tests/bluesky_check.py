#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""블루스카이 [새글확인] — 화면의 단추부터 장부까지(검토 15회차 22 · 23), 그리고 판의 끝 상태 · '전체' · 갤러리(검토 16회차).
앱과 진짜 도우미(bluesky_daemon.py)를 그대로 돌리고 atproto 만 가짜로 바꾼다.

    python3 akashi/tests/bluesky_check.py        # 혼자(약 3분)

도우미 하나의 규칙(어디서 멈추나 · 표시)은 unit_bluesky.py 가 본다. 여기서는 앱이 무엇을 기억해 무엇을 시키는지 본다:
  1 하나씩 받은 판 뒤에 단추가 켜지고 제목이 그 계정을 말한다 · 도는 동안은 꺼져 있다
  2 기간 지정으로 받은 뒤의 확인도 그 판이 시작한 뒤의 글만 받는다(예전엔 목록을 처음부터 다 받았다) · 장부에 들어간다
  3 중지 · 오류로 끝난 확인은 때를 옮기지 않는다 — 다음 확인이 나머지를 받는다. 제한에 걸려 끝난 보통 수집도 그렇다(검토 16회차) · 끊겼다고 적는다
  4 '새 것만' 이 없는 판(프로필) · 거절된 판은 앞의 대상을 그대로 둔다
  5 '전체' 로 받은 뒤의 확인은 글 · 답글 · 좋아요만 본다(댓글 · 팔로워는 '새 것만' 이 없다)
  6 저장 경로를 바꾸면 단추가 꺼진다(옛 폴더에 처음부터 다시 받지 않게) — 맨 끝에 돈다
  7 결과 없이 끝난 판은 '오류' 와 까닭 — 하나도 못 받음 · 엑셀을 저장하지 못함(받은 글은 다음 확인이 장부에 넣는다) · 없는 종류 · 로그인
  8 '전체' — 끝은 하나다. 한 종류가 실패하면 나머지를 받고 그 이름을 대며 '오류', 남의 좋아요는 '완료' · 사람의 수는 글의 수에 넣지 않는다
  10 대상 목록의 줄도 탭의 기간을 지킨다 — 기간 밖의 옛 글은 받지도 훑지도 않는다(검토 18회차 — 날짜가 가지 않아 모두 받았다)
  9 갤러리 — 파일 이름에 든 남의 글이 태그 · 속성 · 스크립트가 되지 않고, '#' · '?' · '%' 가 든 이름도 열린다
네트워크 · 진짜 계정 없음. 모든 자료는 지어낸 것이다.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import early_stop as T  # noqa: E402  (PY · C)

C = T.C
MIN = 60 * 1000
DONE = ("완료", "오류", "중단됨", "중지됨", "Error", "Done", "Stopped")
FINE = ("완료", "Done")      # 수집기가 '완료' 를 보내고, 곧 판 끝 정리가 'Done' 을 보낸다 — 어느 쪽을 보게 될지는 때에 달렸다
CHECK = "새 글 확인 — @tgt"   # 확인을 시작할 때 앱이 적는 줄
POSTS = {"bsky-type": "posts", "bsky-mode": "all", "bsky-target": "tgt"}
ALL = {**POSTS, "bsky-type": "all"}


class Sky:
    """가짜 블루스카이 — 진짜 도우미를 감싼 것을 script_overrides 에 넣는다(번들은 건드리지 않는다)."""

    def __init__(self, home: Path, base: Path):
        self.fake, self.save_to = base / "fake", base / "save"
        self.fake.mkdir(parents=True)
        self.save_to.mkdir()
        (base / "bin").mkdir()
        sh = base / "bin" / "osascript"       # 도우미는 받은 파일마다 Finder 에 메모를 적게 한다 — 시험에서는 아무것도 하지 않는 것으로
        sh.write_text("#!/bin/sh\nexit 0\n")
        sh.chmod(0o755)
        tools = C.paths.resources(C.test_app()) / "tools"
        ov = C.paths.data_dir(home) / "script_overrides"
        ov.mkdir(parents=True, exist_ok=True)
        (ov / "bluesky_daemon.py").write_text(
            "# -*- coding: utf-8 -*-\n# 시험용 — 진짜 도우미를 가짜 atproto 로 돌린다(bluesky_check.py)\nimport os, runpy, sys\n"
            "os.environ['FAKE_BSKY'] = %r\nos.environ['PATH'] = %r + os.pathsep + os.environ.get('PATH', '')\n"
            "sys.path[:0] = [%r, %r]\nsys.dont_write_bytecode = True\nsys.argv[0] = %r\nrunpy.run_path(sys.argv[0], run_name='__main__')\n"
            % (str(self.fake), str(base / "bin"), str(HERE / "unit" / "fake_atproto"), str(tools), str(tools / "bluesky_daemon.py")), encoding="utf-8")
        self.st = {"page": 10, "feed": [], "likes": []}
        self.save()

    def save(self):
        t = self.fake / "state.tmp"
        t.write_text(json.dumps(self.st), encoding="utf-8")
        t.replace(self.fake / "state.json")          # 도우미가 반쪽을 읽지 않게

    def posts(self, n: int, newest: int, step=60 * MIN, head="p", **k) -> list:
        return [dict(id="%s%d" % (head, n - i), at=newest - i * step, **k) for i in range(n)]

    def asked(self) -> list:
        p = self.fake / "requests.jsonl"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []

    def forget_asked(self):
        (self.fake / "requests.jsonl").write_text("")

    def book(self, kind: str, who: str = "tgt") -> set:
        p = self.save_to / "bluesky" / who / "excel" / ("%s_%s.xlsx" % (who, kind))
        if not p.is_file():
            return set()
        code = ("import openpyxl,json,sys\nws=openpyxl.load_workbook(sys.argv[1],read_only=True).active\nr=list(ws.iter_rows(values_only=True))\n"
                "i=r[0].index('uri')\nprint(json.dumps([x[i].split('/')[-1] for x in r[1:]]))")
        return set(json.loads(subprocess.run([str(T.PY), "-I", "-B", "-c", code, str(p)], capture_output=True, text=True, check=True).stdout))


class Tags(HTMLParser):
    """그 HTML 의 여는 태그들 [(이름, 속성)] — 브라우저가 읽는 대로"""

    def __init__(self, html: str):
        super().__init__()
        self.all = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.all.append((tag, dict(attrs)))


def ids(rows) -> set:
    return {x["id"] for x in rows}


def now() -> int:
    return int(time.time() * 1000)


def main() -> int:
    check = C.Checks()
    if not C.iso_start():
        return 2
    base = C.ISO / "tmp" / "bsky-check"
    shutil.rmtree(base, ignore_errors=True)
    s = Sky(C.ISO / "home", base)
    BTN = "(function(){ const b = document.getElementById('bluesky-checknew-btn'); return [!b.disabled, b.title]; })()"
    IDLE = "document.getElementById('bluesky-stop-btn').disabled"
    odd = []       # 화면이 받은 끝 상태가 하나가 아니던 판

    def ended(p) -> list:
        """이번 판에서 화면이 받은 끝 상태들"""
        return T.ends(T.passed(p, "bluesky"))

    def log(p) -> str:
        return p.eval("(document.getElementById('bluesky-log')||{}).innerText||''", retry=True) or ""

    def last_check(p) -> str:
        """마지막 확인의 기록만 — 앞 판('전체' 의 '[3/7]' · '팔로워' …)의 줄을 그 확인의 것으로 읽지 않게."""
        return log(p).rpartition(CHECK)[2]

    def wait_log(p, *want, read=log, secs=8.0) -> str:
        """그 글들이 기록에 다 나올 때까지 기다린다 → 그때의 기록(끝내 안 나와도 그대로 준다 — 판정은 부르는 쪽이 한다).
        ★ 기록은 0.3초쯤씩 모여 화면에 온다. 판이 끝난 그 자리에서 읽으면 마지막 줄들이 아직 없다."""
        t0 = time.time()
        while True:
            txt = read(p)
            if all(x in txt for x in want) or time.time() - t0 > secs:
                return txt
            time.sleep(0.1)

    def finish(p, secs=90) -> str:
        """끝날 때까지 — 끝 상태"""
        t0 = time.time()
        while time.time() - t0 < secs:
            st = C.platform_stats(p, "bluesky").get("status")
            if st in DONE and p.eval(IDLE, retry=True) is True:
                time.sleep(0.5)
                if len(ended(p)) != 1:
                    odd.append((ended(p), log(p)[-150:]))
                return st
            time.sleep(0.2)
        return "시간 초과: " + str(C.platform_stats(p, "bluesky"))

    def start(p, **form) -> str:
        s.forget_asked()
        p.eval(T.TAP)
        p.eval("""(function(v){ for (const k in v) { const e = document.getElementById(k); if (e.type === 'checkbox') e.checked = v[k]; else e.value = v[k]; }
                   startBluesky(); return true; })(%s)""" % json.dumps(form))
        return finish(p)

    def direct(p, **cfg) -> str:
        """화면의 칸을 거치지 않고 시작한다 — 화면이 보내지 않을 설정을 시험한다"""
        s.forget_asked()
        p.eval(T.TAP)
        p.eval("(function(c){ clearLog('bluesky'); platformStats.bluesky = {status:'akashi-wait'}; backend.startCollection(JSON.stringify(c)); return true; })(%s)"
               % json.dumps(dict({"platform": "bluesky", "target": "tgt", "type": "posts", "path": str(s.save_to), "media": False, "realCapture": False,
                                  "accounts": [{"name": "me", "handle": "tgt.bsky.social", "password": "akashi-test"}]}, **cfg)))
        return finish(p)

    def press(p, wait=True):
        s.forget_asked()
        p.eval(T.TAP)
        # ★ 앞 판의 상태와 기록을 치우고 누른다 — '수집 중' 은 백엔드를 돌아 조금 뒤에 온다. 그대로 두면 앞 판의 'Done' 을 이 확인의 끝으로 읽는다
        p.eval("(function(){ clearLog('bluesky'); platformStats.bluesky = {status:'akashi-wait'}; document.getElementById('bluesky-checknew-btn').click(); return true; })()")
        return finish(p) if wait else None

    try:
        with C.page() as p:
            time.sleep(1.5)
            p.eval("""(function(path){ switchTab('bluesky'); accounts.bluesky = [{name:'me', handle:'tgt.bsky.social', password:'akashi-test'}];
                       renderAccounts('bluesky'); saveConfig();
                       const set = (id, v) => { const e = document.getElementById(id); if (e.type === 'checkbox') e.checked = v; else e.value = v; };
                       set('bsky-path', path); set('bsky-media', false); set('bsky-real-capture', false); _doSaveForm(); return true; })(%s)"""
                   % json.dumps(str(s.save_to)))
            time.sleep(0.6)
            check("1 아직 받은 것이 없으면 단추는 꺼져 있다", p.eval(BTN)[0] is False, p.eval(BTN))

            # ── 1 · 2. 기간 지정으로 받은 뒤의 확인 ──
            old = s.posts(120, now() - 40 * 24 * 60 * MIN)            # 40일 전부터 옛 글 120개
            recent = s.posts(3, now() - 60 * MIN, head="r", step=24 * 60 * MIN)
            s.st["feed"] = recent + old
            s.save()
            day = lambda ago: time.strftime("%Y-%m-%d", time.gmtime(time.time() + 9 * 3600 - ago * 86400))
            st = start(p, **{"bsky-target": "tgt", "bsky-type": "posts", "bsky-mode": "period", "bsky-since": day(7), "bsky-until": day(0), "bsky-count": "0"})
            b = p.eval(BTN)
            check("1 기간으로 받은 판이 끝나면 단추가 켜지고 제목이 그 계정을 말한다", st in FINE and s.book("posts") == ids(recent) and b[0] is True
                  and b[1].startswith("@tgt — "), (st, sorted(s.book("posts")), b, log(p)[-300:]))
            new = s.posts(2, now(), head="n", step=1000)
            s.st["feed"] = new + s.st["feed"]
            s.save()
            st = press(p)
            txt = wait_log(p, "새 글 2개", read=last_check)
            check("2 확인은 그 판 뒤의 글 둘만 받는다 — 40일 전의 옛 글을 훑지 않는다(물음 한 번)", st in FINE and s.book("posts") == ids(recent) | ids(new)
                  and len(s.asked()) == 1 and "새 글 2개" in txt, (st, sorted(s.book("posts")), len(s.asked()), txt[-300:]))
            check("2 화면의 수는 새 글의 수다 · 단추는 그대로 켜져 있다", str(C.platform_stats(p, "bluesky").get("posts")) == "2" and p.eval(BTN) == b,
                  (C.platform_stats(p, "bluesky"), p.eval(BTN)))
            st = press(p)
            txt = wait_log(p, "새 글 없음", read=last_check)
            check("2 새 글이 없으면 그렇게 말한다", st in FINE and "새 글 없음" in txt and len(s.asked()) == 1, (st, len(s.asked()), txt[-200:]))

            # ── 3. 중지 · 오류 ── 새 글 25개(세 쪽)의 둘째 쪽에서 멈춘다
            more = s.posts(25, now(), head="m", step=100)
            s.st["feed"] = more + s.st["feed"]
            s.st["hold_feed_page"] = 2
            s.save()
            press(p, wait=False)
            t0 = time.time()
            while len(s.asked()) < 2 and time.time() - t0 < 40:
                time.sleep(0.1)
            mid = p.eval(BTN)
            p.eval("stopBluesky()")
            st = finish(p)
            t0 = time.time()
            while not p.eval(BTN)[0] and time.time() - t0 < 10:      # '중단됨' 은 누른 때에 오고, 단추는 도우미가 꺼지고 정말 끝난 때에 돌아온다
                time.sleep(0.1)
            check("3 도는 동안 단추는 꺼져 있다 · 중지하면 멈춘다", len(s.asked()) == 2 and mid[0] is False and st in ("중단됨", "중지됨"), (len(s.asked()), mid, st))
            check("3 중지한 확인 뒤에도 앞의 대상 그대로 켜져 있다", p.eval(BTN) == b, p.eval(BTN))
            s.st.pop("hold_feed_page")
            s.st["fail_feed"] = {"page": 2, "msg": "429 rate limit"}
            s.save()
            st = press(p)
            check("3 요금 제한에 걸린 확인도 때를 옮기지 않는다(단추는 그대로)", p.eval(BTN) == b and not ids(more) <= s.book("posts"), (st, len(s.book("posts")), log(p)[-300:]))
            CUT = "포스트: 도중에 끊겨 끝까지 받지 못했습니다 — 요청 제한(Rate Limit)에 걸렸습니다. 받은 것은 저장했고, 조금 뒤에 다시 시작하면 나머지를 받습니다"
            txt = wait_log(p, CUT, read=last_check)
            check("3 끊긴 확인은 끊겼다고 적는다 — '새 글 없음' 도 다 받았다고도 하지 않는다", ended(p) == ["완료"] and CUT in txt and "새 글 없음" not in txt
                  and "포스트 완료" not in txt, (ended(p), txt[-300:]))
            s.st.pop("fail_feed")
            s.save()
            st = press(p)
            check("3 다음 확인이 나머지를 모두 받는다 — 옛 글은 훑지 않는다", st in FINE and s.book("posts") == ids(recent) | ids(new) | ids(more)
                  and len(s.asked()) <= 4, (st, len(s.book("posts")), len(s.asked()), log(p)[-300:]))
            # 보통 수집이 제한에 걸려 끝났다 — 그 판의 때를 새 출발점으로 삼으면 그 아래의 못 받은 글을 영영 건너뛴다(도우미가 cut 으로 알린다)
            late = s.posts(25, now(), head="u", step=10)
            s.st["feed"] = late + s.st["feed"]
            s.st["fail_feed"] = {"page": 2, "msg": "429 rate limit"}
            s.save()
            st = start(p, **POSTS)
            txt = wait_log(p, CUT)
            check("3 제한에 걸려 끝난 보통 수집도 그렇게 적는다", ended(p) == ["완료"] and CUT in txt and "포스트 완료" not in txt, (ended(p), txt[-300:]))
            half = len(s.book("posts") & ids(late))
            s.st.pop("fail_feed")
            s.save()
            st2 = press(p)
            check("3 제한에 걸려 끝난 보통 수집 뒤의 확인도 못 받은 아래쪽을 받는다", half == 10 and st2 in FINE and ids(late) <= s.book("posts"),
                  (st, half, st2, len(s.book("posts") & ids(late)), log(p)[-300:]))

            # ── 4. '새 것만' 이 없는 판 · 거절된 판 ──
            st = start(p, **{"bsky-type": "profile", "bsky-mode": "all", "bsky-target": "someone"})
            check("4 프로필만 받은 판은 앞의 대상을 그대로 둔다", st in (*FINE, "오류", "Error") and p.eval(BTN) == b, (st, p.eval(BTN)))
            direct(p, accounts=[])
            check("4 계정 없이 부른 판(받지 못함)은 '오류' 이고, 앞의 대상을 그대로 둔다", ended(p) == ["오류"] and p.eval(BTN) == b, (ended(p), p.eval(BTN), log(p)[-200:]))

            # ── 5. '전체' ──
            s.st["likes"] = s.posts(4, now() - 3 * 24 * 60 * MIN, head="k", by=1)
            s.save()
            st = start(p, **ALL)
            check("5 '전체' 로 받은 뒤 — 글 · 좋아요가 장부에", ids(s.st["likes"]) <= s.book("likes") and p.eval(BTN)[0] is True, (st, sorted(s.book("likes")), log(p)[-400:]))
            s.st["likes"] = s.posts(1, now(), head="j", by=1) + s.st["likes"]
            s.st["feed"] = [dict(id="re1", at=now(), kind="reply"), dict(id="po1", at=now() - 10)] + s.st["feed"]
            s.save()
            st = press(p)
            txt = wait_log(p, "[3/3]", "좋아요 완료", read=last_check)
            check("5 그 뒤의 확인 — 새 글 · 새 답글 · 새 좋아요를 하나씩", st in FINE and "po1" in s.book("posts") and "re1" in s.book("replies") and "j1" in s.book("likes"),
                  (st, "po1" in s.book("posts"), sorted(s.book("replies"))[-3:], sorted(s.book("likes"))[-3:]))
            check("5 글 · 답글 · 좋아요만 본다(세 단계) — 댓글 · 팔로워는 묻지 않는다", "[3/3]" in txt and "[4/" not in txt and "팔로워" not in txt
                  and "followers" not in txt and "comments" not in txt and "댓글" not in txt, txt[-500:])

            # ── 7. 결과 없이 끝난 판 ──
            b = p.eval(BTN)
            s.st["fail_feed"] = {"page": 0, "code": 500, "msg": "akashi"}
            s.save()
            start(p, **POSTS)
            txt = wait_log(p, "포스트: 받지 못했습니다")
            check("7 하나도 받지 못한 판 — '오류' 와 까닭", ended(p) == ["오류"] and "포스트: 받지 못했습니다 — 500 InternalServerError" in txt and p.eval(BTN) == b,
                  (ended(p), p.eval(BTN), txt[-300:]))
            s.st.pop("fail_feed")
            late = s.posts(2, now(), head="x", step=1000)
            s.st["feed"] = late + s.st["feed"]
            s.st["no_space"] = {"file": "tgt_posts"}
            s.save()
            start(p, **POSTS)
            txt = wait_log(p, "엑셀을 저장하지 못했습니다")
            kept = ids(late) & s.book("posts")
            check("7 엑셀을 저장하지 못한 판 — '오류' 와 파일 · 까닭 · 할 일(예전엔 '저장됨')", ended(p) == ["오류"] and not kept and p.eval(BTN) == b
                  and "포스트: 엑셀을 저장하지 못했습니다(tgt_posts.xlsx: 디스크에 빈 자리가 없습니다)" in txt, (ended(p), kept, p.eval(BTN), txt[-300:]))
            s.st.pop("no_space")
            s.save()
            press(p)
            check("7 자리가 나면 [새글확인] 이 그 글들을 장부에 넣는다", ended(p) == ["완료"] and ids(late) <= s.book("posts"), (ended(p), ids(late) & s.book("posts"), log(p)[-300:]))
            b = p.eval(BTN)
            direct(p, type="lists")
            txt = wait_log(p, "받을 수 없는 종류입니다")
            check("7 화면이 더는 내놓지 않는 종류 — 로그인하기 전에 거절한다", ended(p) == ["오류"] and "블루스카이의 '리스트' 은(는) 받을 수 없는 종류입니다" in txt
                  and "로그인 중" not in txt and not s.asked(), (ended(p), len(s.asked()), txt[-300:]))
            direct(p, accounts=[{"name": "me", "handle": "tgt.bsky.social", "password": ""}])
            txt = wait_log(p, "앱 비밀번호가 없습니다")
            check("7 앱 비밀번호가 빈 계정 — '오류' 와 할 일", ended(p) == ["오류"] and "첫 계정에 핸들이나 앱 비밀번호가 없습니다" in txt, (ended(p), txt[-300:]))
            s.st["bad_login"] = {"tgt.bsky.social": 1}
            s.save()
            start(p, **POSTS)
            txt = wait_log(p, "로그인하지 못했습니다")
            s.st.pop("bad_login")
            check("7 로그인이 거절된 판 — '오류' 와 할 일, 단추는 그대로", ended(p) == ["오류"] and "블루스카이에 로그인하지 못했습니다" in txt and p.eval(BTN) == b,
                  (ended(p), p.eval(BTN), txt[-300:]))

            # ── 8. '전체' 의 한 종류 ──
            def people(n):
                return [dict(did="did:f%d" % i, handle="f%d.bsky.social" % i, name="가") for i in range(n)]

            s.st.update(followers=people(3), follows=people(2), fail_followers={"page": 0, "code": 500, "msg": "akashi"})
            s.save()
            start(p, **ALL)
            LOST = "전체 수집에서 받지 못한 것: 팔로워 — 위의 오류를 본 뒤 다시 시작하십시오"
            txt = wait_log(p, LOST)
            nums = [x[0] for x in T.passed(p, "bluesky")]
            got = {k: int(n) for k, n in re.findall(r"(\S+) 완료: (\d+)건", txt)}
            check("8 팔로워가 실패한 '전체' — 나머지를 다 받고, 끝은 맨 끝의 '오류' 하나", ended(p) == ["오류"] and LOST in txt and "[7/7]" in txt and got.get("팔로잉") == 2
                  and "전체 수집 완료" not in txt, (ended(p), got, txt[-300:]))
            check("8 화면의 수는 도중에 줄지 않고, 글만 센다", nums == sorted(nums) and nums[-1] == sum(got.get(k, -999) for k in ("포스트", "답글", "좋아요", "댓글")),
                  (nums[-8:], got))
            s.st.pop("fail_followers")
            s.st["me"] = "did:else"
            s.save()
            start(p, **ALL)
            txt = wait_log(p, "전체 수집 완료")
            s.st.pop("me")
            check("8 남의 좋아요는 까닭만 적고 '완료' 다", ended(p) == ["완료"] and "블루스카이는 본인의 좋아요만 보여 줍니다" in txt and "═══ 전체 수집 완료! 합계: " in txt,
                  (ended(p), txt[-300:]))

            # ── 9. 갤러리 ── 파일 이름에는 남이 쓴 글이 들어간다
            home = s.save_to / "bluesky" / "tgt"
            NAMES = {"plain.jpg", "a' onmouseover='x1=1' b='.jpg", 'q" onmouseover="x2=1" b=".png', "hash#tag?x=1&y=2 100%20 %2 %1.gif", "한글 とけ が.webp", "clip#1 'v'.mp4",
                     "line\nbreak.jpg", "a<img src=x onerror=x3=1>.jpg", "<b>&amp;.jpeg", "%2F%2e%2e.jpg"}
            shutil.rmtree(home / "media", ignore_errors=True)
            (home / "media" / "a<").mkdir(parents=True)
            for n in NAMES:
                (home / "media" / n).write_bytes(b"akashi")
            (home / "media" / "a<" / "script><img src=x onerror=x4=1>.jpg").write_bytes(b"akashi")      # 경로로 '</script>' 가 된다
            s.save()
            start(p, **POSTS)
            html = (home / "gallery.html").read_text(encoding="utf-8")
            pics = {str(x.relative_to(home)) for x in (home / "media").rglob("*") if x.is_file()}

            def opens(u) -> str:      # 브라우저처럼 — '#' 과 '?' 에서 끊고 퍼센트를 푼다
                return unquote(re.split(r"[?#]", u or "")[0])

            tags = Tags(html).all
            known = {"div": {"class", "id", "data-name", "onclick"}, "img": {"loading", "src", "alt"}, "video": {"preload", "muted", "src"}, "span": {"class"},
                     "meta": {"charset", "name", "content"}, "input": {"type", "id", "placeholder", "oninput"}}
            odd_tags = [(t, a) for t, a in tags if set(a) - known.get(t, set()) or (t in ("img", "video") and opens(a.get("src")) not in pics)]
            shown = {opens(a.get("src")) for t, a in tags if t in ("img", "video")}
            check("9 이름이 태그 · 속성이 되지 않는다 · 모든 파일이 열린다", len(pics) == len(NAMES) + 1 and shown == pics and not odd_tags, (len(pics), sorted(pics - shown)[:3], odd_tags[:3]))
            items = "".join(re.findall(r"const items\s*=\s*(\[.*?\]);\n", html, re.S)[:1])
            try:
                listed = {opens(x["path"]) for x in json.loads(items)}
            except (ValueError, KeyError) as e:
                listed = repr(e)
            check("9 크게 보기의 목록은 JSON 이고, 스크립트를 끊는 글이 없다", listed == pics and "</" not in items, str(listed)[:300])

            # ── 10. 대상 목록의 줄과 기간 ──
            s.st["feed"] = recent + old                # 이레 안의 글 셋과, 40일 전부터의 옛 글 120개
            s.save()
            s.forget_asked()
            p.eval("""(function(v){ for (const k in v) document.getElementById(k).value = v[k]; _doSaveForm();
                       platformTargets.bluesky = [{target:'rowt', enabled:true, accountIdx:'all', options:{}}]; renderPlatformTargetList('bluesky');
                       startPlatformMulti('bluesky', platformTargets.bluesky, '시험'); return true; })(%s)"""
                   % json.dumps({"bsky-type": "posts", "bsky-mode": "period", "bsky-since": day(7), "bsky-until": day(0), "bsky-count": "0"}))
            t0, state = time.time(), None
            while state in (None, "pending", "running") and time.time() - t0 < 60:
                time.sleep(0.3)
                state = p.eval("(_multis.bluesky||{states:{}}).states['bluesky#0']", retry=True)
            time.sleep(0.6)
            check("10 목록의 줄도 탭의 기간을 지킨다 — 이레 안의 글 셋만, 옛 글은 훑지 않는다", state == "done" and s.book("posts", "rowt") == ids(recent) and 1 <= len(s.asked()) <= 2,
                  (state, sorted(s.book("posts", "rowt"))[:6], len(s.asked()), log(p)[-250:]))
            p.eval("(function(){ platformTargets.bluesky = []; renderPlatformTargetList('bluesky'); document.getElementById('bsky-mode').value = 'all'; saveConfig(); delete _multis.bluesky; return true; })()")

            # ── 6. 저장 경로 ──
            p.eval("(function(v){ document.getElementById('bsky-path').value = v; _doSaveForm(); return true; })(%s)" % json.dumps(str(base / "other")))
            t0 = time.time()
            while p.eval(BTN)[0] and time.time() - t0 < 8:
                time.sleep(0.2)
            txt = wait_log(p, "버렸습니다")
            check("6 저장 경로를 바꾸면 단추가 꺼진다 · 까닭을 적는다", p.eval(BTN)[0] is False and "버렸습니다" in txt, (p.eval(BTN), txt[-200:]))
            s.forget_asked()
            p.eval("backend.checkNewPosts('bluesky')")
            txt = wait_log(p, "아직 받은 글이 없습니다")
            time.sleep(1.0)          # 그래도 물으러 가지는 않는가
            check("6 그 뒤에 불러도 묻지 않고 다시 받으라고 한다", not s.asked() and "아직 받은 글이 없습니다" in txt and not (base / "other").exists(), txt[-200:])
            check("어느 판이나 화면이 받은 끝 상태는 하나다", not odd, odd[:4])
            errs = C.page_errors(p)
            check("화면 JS 오류 없음", not errs, errs[:3])
    finally:
        C.keep_log("bluesky_check_app.log")
        C.iso_stop()
    return check.summary()


if __name__ == "__main__":
    sys.exit(main())
