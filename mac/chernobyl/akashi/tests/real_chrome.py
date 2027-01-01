#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""실제 Chrome 으로 받기(수집 방식 'chrome' · 'web') — 이 맥 안의 페이지를 진짜 Chrome 으로 열어 페이지 · 그림 · 수 · 끝 상태 · 멈춤 · 프록시를 본다. 격리 사본.

    python3 akashi/tests/real_chrome.py              # 세 갈래 모두(약 6분 — Chrome 을 열한 번쯤 띄운다. 창은 최소화된다)
    python3 akashi/tests/real_chrome.py --part A,C   # 고른 갈래만

대상 칸에 'http://127.0.0.1:…/asked.kr/a' 처럼 주소를 통째로 넣으면 그 주소를 연다 — 시험이 이 맥 안의 페이지에 닿는 길이다.

  A Asked(별도 창) — 하나씩 받는 판
    1 'chrome' — 스크립트가 그린 페이지가 captures/ 에, 그림이 media/ 에(이름이 같은 다른 그림 · 내려야 불러오는 그림도), 늦게 오는 JSON 응답까지.
      수는 페이지 1 · 그림 7, 도는 동안 '스크롤 n/m' · '다운로드 n/m', 끝은 '완료' 한 번. 끝나면 Chrome 이 남지 않는다
    2 'web' 도 같다 — 맥에서는 같은 일이다. 한 번 더 받으면 있는 그림은 건너뛴다. ★ 예전에는 없는 내장 브라우저를 찾다가 늘 실패했다
    3 없는 페이지(404) · 꺼진 서버는 '오류' 로 끝나고 아무것도 남기지 않는다. ★ 예전에는 404 화면을 저장하고 '완료' 라 했다
  B 대상 목록의 줄 · 멈춤
    4 줄 둘을 함께 시작하면 하나씩 차례로 — 둘 다 끝까지, 저마다 제 수로. ★ 예전에는 뒤의 줄이 앞의 Chrome 을 지웠다
    5 스크롤하는 도중 [중지] — 거기까지의 페이지는 저장되고 '중단됨', Chrome 은 20초 안에 사라진다
    6 차례를 기다리는 줄을 ⏹ 하면 곧 끝나고 페이지를 열지 않는다 · 도는 줄의 ⏹ 는 그 줄을 멈춘다(예전에는 듣지 않았다)
  C 다른 플랫폼 · 프록시
    7 블루스카이(본 창) · SpinSpin(별도 창)
    8 계정에 프록시가 있으면 페이지도 그림도 그리로만 나간다(세상에 없는 이름이라, 직접 나가면 열리지 않는다)
    9 그 프록시가 죽어 있으면 '오류' — Chrome 을 띄우지 않고, 아무것도 직접 받지 않는다

네트워크 · 진짜 계정 없음. 모든 자료는 지어낸 것이다. 9 에서 앱이 macOS 알림을 한 번 띄운다.
★ Chrome 은 HANISHIKI_MOCK_KEYCHAIN=1 로 띄운다 — 격리 사본의 홈에는 키체인이 없어, 그대로 두면 열쇠 둘 곳을 물으며 서 있고 꺼지지도 않았다.
실패하면 — 화면이 받은 기록 · 상태를 시각과 함께 모두 남긴 real_chrome_<갈래>_page.log 를 본다(AKASHI_TEST_DIR).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import traceback
import types
import unicodedata
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_flags as R  # noqa: E402  (Tab · until · now_ms · gates · one_at_a_time — 화면을 사람처럼 누르고 읽는 것)
import two_windows as W  # noqa: E402  (open_window)

C = R.C
TITLE = {"A": "Asked — 하나씩 받는 판", "B": "대상 목록의 줄 · 멈춤", "C": "블루스카이 · SpinSpin · 프록시"}
RUN = 80        # 한 판을 기다리는 한도(초) — 보통 25초쯤
NOWHERE = "akashi-asked.test"      # 세상에 없는 이름(.test 는 쓰이지 않기로 정해진 끝이름) — 프록시만 안다


# ── 이 맥 안의 페이지 ─────────────────────────────────────────────────────
def png(seed: str, side: int = 160) -> bytes:
    """주소마다 다른 그림 한 장"""
    rgb = hashlib.sha1(seed.encode()).digest()[:3]
    part = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))      # noqa: E731
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0))
            + part(b"IDAT", zlib.compress((b"\0" + rgb * side) * side)) + part(b"IEND", b""))


FULL = """<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>aaa</title></head><body><h1>이름 aaa</h1><div id="made"></div>
<img src="/img/one.png"><img src="img/two.png?x=1"><img src="/img/tiny.png">
<img src="/img/a/photo.png"><img src="/img/b/photo.png"><img src="/pic?id=1"><img src="/pic?id=2">
<div style="height:1800px">가운데</div><div id="low" style="height:300px"></div>
<script>
 document.getElementById('made').textContent = '스크립트가 그린 글';
 fetch('/api/quick.json').then(r => r.json()); fetch('/api/slow.json').then(r => r.json());
 new IntersectionObserver((es, o) => { if (!es.some(e => e.isIntersecting)) return; o.disconnect();
   const im = new Image(); im.src = '/img/late.png'; document.getElementById('low').append(im); }).observe(document.getElementById('low'));
</script></body></html>"""
FULL_MEDIA = 7      # one · two · photo 둘 · pic 둘 · late — 작은 tiny 는 받지 않는다
SMALL = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>bbb</title></head><body><h1>이름 bbb</h1><p>짧은 글</p>
<img src="/img/b1.png"><img src="/img/b2.png"></body></html>"""
ENDLESS = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>long</title></head><body><h1>끝없는 글</h1><div id="f"></div><script>
 let n = 0; const add = () => { for (let i = 0; i < 6; i++) { const d = document.createElement('div'); d.style.height = '400px';
   d.innerHTML = '글 ' + (++n) + ' <img src="/img/feed' + n + '.png">'; document.getElementById('f').append(d); } };
 add(); addEventListener('scroll', () => { if (innerHeight + scrollY > document.documentElement.scrollHeight - 600) add(); });
</script></body></html>"""
PAGES = {"a": FULL, "b": SMALL, "long": ENDLESS, "longer": ENDLESS}


class Site(BaseHTTPRequestHandler):
    """페이지 서버 — 계정의 프록시 노릇도 한다('http://이름/…' 로 온 물음에도 같은 페이지로 답한다). 물음마다 {at, host, path, referer, chrome}"""
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def send(self, body, kind: str = "text/html; charset=utf-8", code: int = 200) -> None:
        body = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        m = re.match(r"http://([^/]+)(/.*)", self.path)
        host, path = (m[1], m[2]) if m else ("", self.path)
        self.server.seen.append({"at": time.time(), "host": host, "path": path, "referer": self.headers.get("Referer") or ""})
        name = path.split("?")[0]
        try:
            if name.startswith(("/asked.kr/", "/spin-spin.com/", "/bsky.app/")) and "/img/" not in name:
                page = PAGES.get(name.rsplit("/", 1)[-1])
                self.send(page or "<!DOCTYPE html><h1>그런 이름은 없습니다</h1><p>없는 페이지</p>", code=200 if page else 404)
            elif name == "/api/quick.json":
                self.send('{"which": "quick"}', "application/json")
            elif name == "/api/slow.json":                # 머리말이 먼저, 본문은 1.5초 뒤에
                body = b'{"which": "slow", "pad": "' + b"p" * 2000 + b'"}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body[:9])
                self.wfile.flush()
                time.sleep(1.5)
                self.wfile.write(body[9:])
            elif "/img/" in name or name == "/pic":
                self.send(png(path, 16 if "tiny" in name else 160), "image/png")
            else:
                self.send("", code=404)
        except OSError:                                   # 멈춘 판이 끊은 연결
            pass

    def do_CONNECT(self):
        """앱의 '프록시 미리 확인'(curl)만 이 맥의 TLS 서버로 잇는다. Chrome 이 저 혼자 부르는 곳들은 거절한다"""
        tls = self.server.tls
        if not tls or "curl/" not in (self.headers.get("User-Agent") or ""):
            self.send("", code=502)
            return
        self.close_connection = True
        try:
            up = socket.create_connection(("127.0.0.1", tls.port), timeout=15)
            self.connection.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            threading.Thread(target=R.PX.FakeProxy._pipe, args=(up, self.connection), daemon=True).start()
            R.PX.FakeProxy._pipe(self.connection, up)
        except OSError:
            pass


def serve(tls=None) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    srv.daemon_threads = True
    srv.handle_error = lambda *a: None       # 앱이 멈추며 끊은 연결
    srv.seen, srv.tls = [], tls
    srv.port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


# ── 사본의 Chrome · 저장된 것 ─────────────────────────────────────────────
def chromes() -> list:
    """이 사본이 띄운 수집 Chrome 의 프로세스(어느 프로필이든). ★ 로캘을 정해야 ps 가 한글 · 일본어 경로를 그대로 적고, 같은 글자도 짜임이 다를 수 있어 맞춘다"""
    out = subprocess.run(["/bin/ps", "-axww", "-o", "pid=,command="], capture_output=True, env=dict(os.environ, LC_ALL="en_US.UTF-8")).stdout
    same = lambda s: unicodedata.normalize("NFC", s)      # noqa: E731
    homes = {same(str(C.ISO)), same(str(C.ISO.resolve()))}
    got = []
    for line in same(out.decode("utf-8", "replace")).splitlines():
        pid, _, cmd = line.strip().partition(" ")
        at = cmd.find("--user-data-dir=")
        if at >= 0 and "/chrome_capture_profile" in cmd[at:at + 1024] and any(h in cmd[at:at + 1024] for h in homes):
            got.append(int(pid))
    return got


def fresh(name: str) -> Path:
    d = C.ISO / "tmp" / ("chrome-" + name)
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    return d


def saved(d: Path) -> dict:
    """저장 폴더에 남은 것 — 페이지의 글 · 그림의 이름과 서로 다른 그림 수 · JSON 응답"""
    pics = [f for f in d.rglob("media/*") if f.is_file()]
    return {"pages": [f.read_text(encoding="utf-8", errors="replace") for f in sorted(d.rglob("captures/*.html"))],
            "media": sorted(f.name for f in pics), "kinds": len({f.read_bytes() for f in pics}),
            "json": sorted(json.loads(f.read_text(encoding="utf-8")).get("body", {}).get("which", "?") for f in d.rglob("api_responses/*.json"))}


def brief(got: dict) -> dict:
    return dict(got, pages=[len(x) for x in got["pages"]])


def at(srv, page: str) -> str:
    return "http://127.0.0.1:%d/%s" % (srv.port, page)


def words(tab, since: int, key: str | None = None) -> list:
    """그 뒤로 지나간 상태의 글 — 이어서 같은 것은 하나로"""
    out: list = []
    for _, _, s in tab.passed(since, key):
        if not out or out[-1] != s:
            out.append(s)
    return out


def one_end(seq: list, kinds: tuple) -> bool:
    """끝 상태는 맨 끝에만 오고, 그 가운데 처음 것이 kinds 의 하나인가"""
    first = next((i for i, s in enumerate(seq) if s in R.ENDED), None)
    return first is not None and seq[first] in kinds and all(s in R.ENDED for s in seq[first:])


class Desk(R.Tab):
    """한 플랫폼의 화면 — 폼의 이름 앞머리만 다르다"""

    def __init__(self, p, plat: str, main=None, pre: str | None = None):
        super().__init__(p, plat, main)
        self.pre = pre or plat

    def fill(self, **kv) -> None:
        self.form(**{"%s_%s" % (self.pre, k): v for k, v in kv.items()})

    def single(self, target: str, save: Path, method: str = "chrome", secs: float = RUN) -> int:
        """하나씩 받는 판을 시작해 정말 끝날 때까지 — 누른 때를 돌려준다"""
        m = self.begin(target, save, method)
        R.until(lambda: self.over(m), secs, 0.3)
        time.sleep(0.8)                                   # 끝의 상태 · 기록은 0.3초씩 모아 온다
        return m

    def begin(self, target: str, save: Path, method: str = "chrome") -> int:
        self.fill(target=target, path=str(save), method=method)
        time.sleep(0.6)
        m = R.now_ms()
        if not self.press("start"):
            print("   (시작 단추가 잠겨 있다 — %s · %s)" % (self.stat(), self.tail(0, 3)), flush=True)
        return m

    def sum(self) -> tuple:
        st = self.stat()
        return st.get("posts"), st.get("media"), st.get("status")


def desk(p, plat: str, title: str) -> Desk | None:
    """별도 창의 플랫폼(Asked · SpinSpin)"""
    pg = W.open_window(p, plat, title)
    if pg is None:
        return None
    tab = Desk(pg, plat, main=p)
    pg.eval("(function(){ const q = %s; accounts[q] = []; renderAccounts(q); platformTargets[q] = []; renderPlatformTargetList(q); saveConfig(); return true; })()" % json.dumps(plat))
    tab.fill(media=True, excel=False, exif=False, real_capture=False, target="")
    return tab


def calm(p) -> None:
    """창을 최소화해 두고 받게 — 처음 값이지만, 화면을 가리지 않는 것이 이 시험의 전제다"""
    p.eval("backend.saveConfig(JSON.stringify({captureChromeMinimize: true})); true")
    time.sleep(1.0)


def no_chrome(check, name: str, secs: float = 20) -> None:
    t0 = time.time()
    gone = R.until(lambda: not chromes(), secs, 0.3)
    check("%s Chrome 이 남지 않는다" % name, gone, "%.1f초" % (time.time() - t0) if gone else chromes())


# ── A ─────────────────────────────────────────────────────────────────────
def part_a(check, p, srv, windows) -> None:
    tab = desk(p, "asked", "Asked")
    if not check("A Asked 창이 열렸다", tab is not None):
        return
    windows.append(tab.p)

    # ── 1 ──
    save = fresh("a1")
    m = tab.single(at(srv, "asked.kr/a"), save)
    got, seq = saved(save), words(tab, m)
    html = got["pages"][0] if got["pages"] else ""
    check("1 스크립트가 그린 페이지가 저장된다(문서 형식 · 온 곳도)", len(got["pages"]) == 1 and html.startswith("<!DOCTYPE html>") and "스크립트가 그린 글" in html
          and "<!-- source: %s -->" % at(srv, "asked.kr/a") in html, {"페이지": brief(got), "기록": tab.tail(m, 5)})
    names = got["media"]
    split = [n for n in names if re.fullmatch(r"(photo|pic)_[0-9a-f]{8}\.(png|jpg)", n)]
    check("1 그림 %d장 — 이름이 같은 다른 그림도, 내려야 불러오는 그림도(작은 것은 빼고)" % FULL_MEDIA, len(names) == FULL_MEDIA == got["kinds"] and len(split) == 2
          and {"one.png", "two.png", "late.png", "photo.png", "pic.jpg"} <= set(names), names)
    check("1 JSON 응답도 — 본문이 늦게 오는 것까지, 스크립트 파일은 빼고", got["json"] == ["quick", "slow"], got["json"])
    check("1 수는 받은 만큼이고 끝은 '완료' 다", tab.sum()[:2] == (1, FULL_MEDIA) and tab.sum()[2] in R.DONE and tab.over(m) == "끝", {"화면": tab.sum(), "끝": tab.overs(m)})
    check("1 도는 동안 '스크롤' · '다운로드' 가 보이고, 끝 상태는 맨 끝에만 온다", any(re.fullmatch(r"스크롤 \d+/\d+", s) for s in seq)
          and any(re.fullmatch(r"다운로드 \d+/\d+", s) for s in seq) and one_end(seq, R.DONE), seq)
    own = "http://127.0.0.1:%d/" % srv.port
    refs = {r["referer"] for r in srv.seen if r["path"] == "/img/one.png"}
    check("1 그림은 그 사이트에서 온 것으로 묻는다(Referer)", own in refs, refs)
    check("1 이 방식이 무엇을 저장하는지 말한다", tab.said("장부(엑셀)는 'API' 방식이", m) == 1, tab.tail(m, 3))
    no_chrome(check, "1")
    tab.calm()

    # ── 2 ──
    n0 = len(srv.seen)
    m = tab.single(at(srv, "asked.kr/a"), save, "web")
    again, asked = saved(save), [r["path"] for r in srv.seen[n0:]]
    check("2 'web' 도 실제 Chrome 으로 끝까지 받는다", tab.sum()[0] == 1 and tab.sum()[2] in R.DONE and tab.over(m) == "끝" and len(again["pages"]) == 1
          and "/asked.kr/a" in asked and tab.said("실제 Chrome 으로 받습니다", m) == 1, {"화면": tab.sum(), "기록": tab.tail(m, 5)})
    check("2 있는 그림은 다시 받지 않는다", again["media"] == names and tab.sum()[1] == 0, {"그림": again["media"], "화면": tab.sum(), "기록": tab.tail(m, 3)})
    tab.calm()

    # ── 3 ──
    save = fresh("a3")
    m = tab.single(at(srv, "asked.kr/none"), save)
    check("3 없는 페이지(404)는 '오류' 다", tab.sum() == (0, 0, "오류"), {"화면": tab.sum(), "기록": tab.tail(m, 4)})
    check("3 까닭을 말하고, 끝 상태는 '오류' 하나로 온다", tab.said("HTTP 404", m) == 1 and one_end(words(tab, m), ("오류", "Error")), {"지나간 상태": words(tab, m), "기록": tab.tail(m, 4)})
    check("3 단추가 풀린다", tab.keys() == [True, False], tab.keys())
    tab.calm()
    dead = C.free_port()
    m = tab.single("http://127.0.0.1:%d/asked.kr/a" % dead, save)
    check("3 꺼진 서버도 '오류' 다", tab.sum() == (0, 0, "오류") and tab.said("페이지 이동 실패", m) == 1, {"화면": tab.sum(), "기록": tab.tail(m, 4)})
    left = saved(save)
    check("3 아무것도 남기지 않는다(오류 화면을 페이지로 저장하지 않는다)", not left["pages"] and not left["media"], brief(left))
    no_chrome(check, "3")
    tab.calm()


# ── B ─────────────────────────────────────────────────────────────────────
def part_b(check, p, srv, windows) -> None:
    tab = desk(p, "asked", "Asked")
    if not check("B Asked 창이 열렸다", tab is not None):
        return
    windows.append(tab.p)

    def rows(save: Path, *pages) -> int:
        tab.p.eval("""(function(list){ platformTargets.asked = list.map(t => ({ target: t, enabled: true, accountIdx: 'all', options: {} }));
                      renderPlatformTargetList('asked'); saveConfig(); return true; })(%s)""" % json.dumps([at(srv, "asked.kr/" + x) for x in pages]))
        return tab.begin("", save)

    def opened(page: str) -> list:
        return [r["at"] for r in srv.seen if r["path"] == "/asked.kr/" + page]

    # ── 4 ──
    save = fresh("b4")
    m = rows(save, "a", "b")
    waited = R.until(lambda: any(R.WAITING in tab.row(i).get("line", "") for i in (0, 1)), 15)
    busy = R.until(lambda: len(chromes()) > 0, 15)
    R.until(lambda: tab.ended(0, m) and tab.ended(1, m), 2 * RUN, 0.3)
    ends = [tab.ended(i, m) or {} for i in (0, 1)]
    check("4 한 줄이 도는 동안 다른 줄은 '%s' 이다" % R.WAITING, bool(waited) and bool(busy), {"줄": [tab.row(i) for i in (0, 1)]})
    check("4 둘 다 끝까지 받고, 저마다 제 수를 갖는다", [(e.get("posts"), e.get("media"), e.get("failed")) for e in ends] == [(1, FULL_MEDIA, False), (1, 2, False)]
          and [tab.row(i).get("state") for i in (0, 1)] == ["done", "done"], {"끝": ends, "기록": tab.tail(m, 5)})
    got = saved(save)
    check("4 두 페이지가 따로 저장된다", len(got["pages"]) == 2 and any("이름 aaa" in x for x in got["pages"]) and any("이름 bbb" in x for x in got["pages"])
          and len(got["media"]) == FULL_MEDIA + 2, brief(got))
    mine = {"a": lambda s: s.startswith(("/asked.kr/a", "/api/", "/pic", "/asked.kr/img/")) or (s.startswith("/img/") and "/b1" not in s and "/b2" not in s),
            "b": lambda s: s in ("/asked.kr/b", "/img/b1.png", "/img/b2.png")}
    when = {k: [r["at"] for r in srv.seen if r["at"] * 1000 >= m and f(r["path"])] for k, f in mine.items()}
    order = when["a"] and when["b"] and (max(when["a"]) <= min(when["b"]) or max(when["b"]) <= min(when["a"]))
    check("4 겹치지 않는다 — 한 줄의 물음이 모두 끝난 뒤에 다른 줄이 연다", bool(order), {k: "%d번 · %.1f초" % (len(v), max(v) - min(v)) if v else "없음" for k, v in when.items()})
    no_chrome(check, "4")
    tab.calm()
    tab.p.eval("platformTargets.asked = []; renderPlatformTargetList('asked'); saveConfig(); true")

    # ── 5 ──
    save = fresh("b5")
    m = tab.begin(at(srv, "asked.kr/long"), save)
    ran = R.until(lambda: any(s.startswith("스크롤 2/") for s in words(tab, m)), RUN, 0.2)
    t0 = time.time()
    hit = tab.press("stop")
    R.until(lambda: tab.over(m), 25)
    took = time.time() - t0
    time.sleep(0.8)
    got = saved(save)
    check("5 스크롤하는 도중 [중지] — 판이 15초쯤 안에 끝난다", bool(ran) and hit and tab.over(m) == "중단" and took < 18, {"스크롤했나": bool(ran), "걸린 시간": "%.1f초" % took, "끝": tab.overs(m)})
    check("5 거기까지의 페이지가 저장된다(그림은 받지 않는다)", len(got["pages"]) == 1 and "끝없는 글" in got["pages"][0] and not got["media"], brief(got))
    check("5 끝 상태는 '중단됨' 이다('완료' 라 하지 않는다)", tab.stat().get("status") in R.STOPPED and not set(words(tab, m)) & set(R.DONE), {"화면": tab.sum(), "지나간 상태": words(tab, m)})
    no_chrome(check, "5", max(1.0, 20 - took))
    tab.calm()

    # ── 6 ──
    save = fresh("b6")
    pages = ("long", "longer")                            # 둘 다 끝없는 페이지 — 어느 줄이 먼저 자리를 얻어도 도는 줄은 멈출 때까지 돈다
    before = [len(opened(x)) for x in pages]
    m = rows(save, *pages)
    ran = R.until(lambda: any(s.startswith("스크롤 1/") for s in words(tab, m, "asked#0") + words(tab, m, "asked#1")), RUN, 0.2)
    run = 0 if any(s.startswith("스크롤") for s in words(tab, m, "asked#0")) else 1
    wait = 1 - run
    if not check("6 한 줄이 스크롤하고 다른 줄은 기다린다", bool(ran) and R.WAITING in tab.row(wait).get("line", ""), [tab.row(i) for i in (0, 1)]):
        tab.press("stop")
        return
    t0 = time.time()
    hit = tab.knob(wait)
    end = R.until(lambda: tab.ended(wait, m), 6)
    check("6 기다리는 줄을 ⏹ 하면 곧 끝난다", hit and bool(end) and end.get("stopped") is True, {"끝": end, "걸린 시간": "%.1f초" % (time.time() - t0)})
    check("6 돌던 줄은 그대로다", tab.row(run).get("state") == "running" and not tab.ended(run, m), tab.row(run))
    t0 = time.time()
    hit = tab.knob(run)
    end = R.until(lambda: tab.ended(run, m), 25) or {}
    check("6 도는 줄을 ⏹ 하면 그 줄이 멈추고 거기까지의 페이지가 저장된다", hit and end.get("stopped") is True and end.get("posts") == 1 and len(saved(save)["pages"]) == 1,
          {"끝": end, "걸린 시간": "%.1f초" % (time.time() - t0), "저장": brief(saved(save))})
    no_chrome(check, "6")
    after = [len(opened(x)) for x in pages]
    check("6 기다리던 줄은 끝까지 페이지를 열지 않는다", after[wait] == before[wait] and after[run] == before[run] + 1, {"앞": before, "뒤": after})
    tab.calm()
    tab.p.eval("platformTargets.asked = []; renderPlatformTargetList('asked'); saveConfig(); true")


# ── C ─────────────────────────────────────────────────────────────────────
def part_c(check, p, srv, windows) -> None:
    # ── 7 ──
    p.eval("""(function(){ switchTab('bluesky'); accounts.bluesky = [{ name: 'bs', handle: 'aaa.bsky.test', password: 'akashi-fake' }]; renderAccounts('bluesky');
              platformTargets.bluesky = []; renderPlatformTargetList('bluesky'); saveConfig(); return true; })()""")
    tab = Desk(p, "bluesky", pre="bsky")
    tab.fill(type="posts", media=True, excel=False, real_capture=False)
    save = fresh("c7b")
    m = tab.single(at(srv, "bsky.app/b"), save)
    got = saved(save)
    check("7 블루스카이도 이 방식으로 받는다", tab.sum()[:2] == (1, 2) and tab.sum()[2] in R.DONE and len(got["pages"]) == 1 and got["media"] == ["b1.png", "b2.png"],
          {"화면": tab.sum(), "저장": brief(got), "기록": tab.tail(m, 5)})
    tab.calm()
    p.eval("accounts.bluesky = []; renderAccounts('bluesky'); saveConfig(); true")

    spin = desk(p, "spinspin", "SpinSpin")
    if check("7 SpinSpin 창이 열렸다", spin is not None):
        windows.append(spin.p)
        save = fresh("c7s")
        m = spin.single(at(srv, "spin-spin.com/b"), save, "web")
        got = saved(save)
        check("7 SpinSpin 도 이 방식으로 받는다", spin.sum()[:2] == (1, 2) and spin.sum()[2] in R.DONE and len(got["pages"]) == 1 and got["media"] == ["b1.png", "b2.png"],
              {"화면": spin.sum(), "저장": brief(got), "기록": spin.tail(m, 5)})
        spin.calm()

    tab = desk(p, "asked", "Asked")
    if not check("C Asked 창이 열렸다", tab is not None):
        return
    windows.append(tab.p)
    tls, _ = R.gates(0, hang=False)
    door = serve(tls)
    try:
        R.one_at_a_time(tab.p, "asked", [door, types.SimpleNamespace(port=C.free_port())], on=False)       # 'akashi-asked-0' 은 산 것, '-1' 은 죽은 것

        def account(i: int) -> None:
            tab.p.eval("(function(i){ accounts.asked = [{ name: 'as', cookie: 'sid=akashi-fake', proxy: 'akashi-asked-' + i }]; renderAccounts('asked'); saveConfig(); return true; })(%d)" % i)
            time.sleep(0.6)

        # ── 8 ──
        account(0)
        save, n0 = fresh("c8"), len(srv.seen)
        m = tab.single("http://%s/asked.kr/a" % NOWHERE, save)
        got = saved(save)
        hosts = {r["host"] for r in door.seen if r["path"].startswith(("/asked.kr", "/img", "/pic", "/api"))}
        check("8 계정의 프록시로 페이지도 그림도 받는다", tab.sum()[:2] == (1, FULL_MEDIA) and tab.sum()[2] in R.DONE and len(got["pages"]) == 1 and len(got["media"]) == FULL_MEDIA,
              {"화면": tab.sum(), "저장": brief(got), "기록": tab.tail(m, 5)})
        twice = [r["path"] for r in door.seen].count("/img/one.png")
        check("8 Chrome 의 물음도, 앱의 내려받기도 그 프록시로 갔다", hosts == {NOWHERE} and twice >= 2 and len(srv.seen) == n0, {"이름": hosts, "같은 그림을 물은 횟수": twice})
        no_chrome(check, "8")
        tab.calm()

        # ── 9 ── 이 맥 안의 주소로 — 프록시를 보지 않고 Chrome 을 띄웠다면 그대로 닿는다
        account(1)
        save, n0 = fresh("c9"), len(srv.seen)
        ghosts: list = []
        halt = threading.Event()
        spy = threading.Thread(target=lambda: [ghosts.extend(chromes()) or halt.wait(0.5) for _ in iter(halt.is_set, True)], daemon=True)
        spy.start()
        m = tab.single(at(srv, "asked.kr/a"), save, secs=45)
        halt.set()
        spy.join(5)
        check("9 프록시가 죽어 있으면 '오류' 다", tab.sum()[2] == "오류" and tab.said("프록시", m) >= 1, {"화면": tab.sum(), "기록": tab.tail(m, 4)})
        check("9 아무것도 직접 받지 않고 Chrome 도 뜨지 않는다", len(srv.seen) == n0 and not ghosts and not saved(save)["pages"], {"물음": len(srv.seen) - n0, "Chrome": ghosts[:3]})
        tab.calm()
        tab.p.eval("accounts.asked = []; renderAccounts('asked'); saveConfig(); true")
        R.one_at_a_time(tab.p, "asked", [], on=False)
    finally:
        door.shutdown()
        tls.close()


PART = {"A": part_a, "B": part_b, "C": part_c}


def run_part(check, part: str) -> None:
    """갈래 하나 — 도중에 무너져도 까닭을 판정 줄로 남기고, 화면이 받은 기록을 파일로 남긴다"""
    srv, windows = serve(), []
    try:
        with C.page(main=True) as p:
            time.sleep(1.0)
            calm(p)
            try:
                PART[part](check, p, srv, windows)
                errs = [e for pg in [p] + windows for e in C.page_errors(pg)]
                check("%s 화면 JS 오류 없음 · 앱이 살아 있다" % part, not errs and C.iso_alive(), errs[:3])
            finally:
                try:
                    text = "\n\n".join(t.dump() for t in R.TABS)
                except Exception as e:  # noqa: BLE001
                    text = "읽지 못함 — %s: %s" % (type(e).__name__, e)
                R.TABS.clear()
                (C.work_dir() / ("real_chrome_%s_page.log" % part)).write_text(text + "\n", encoding="utf-8")
                for pg in windows:            # 다음 갈래는 새 창에서
                    try:
                        pg.cmd("Runtime.evaluate", {"expression": "setTimeout(() => window.close(), 50)"})
                    except Exception:  # noqa: BLE001
                        pass
                R.until(lambda: not any("window=" in x.get("url", "") for x in R.page_targets(C.PORT)), 5)
    except Exception as e:  # noqa: BLE001
        at_ = traceback.extract_tb(e.__traceback__)
        mine = [f for f in at_ if f.filename == __file__] or at_
        check("%s 갈래가 끝까지 돈다" % part, False, "%s: %s (%d번째 줄 · 앱은 %s)" % (type(e).__name__, str(e)[:300], mine[-1].lineno, "살아 있다" if C.iso_alive() else "꺼졌다"))
    finally:
        srv.shutdown()


def main() -> int:
    ap = argparse.ArgumentParser(description="실제 Chrome 으로 받기 — 페이지 · 그림 · 줄 · 멈춤 · 프록시")
    ap.add_argument("--part", default="A,B,C", help="고른 갈래만(쉼표로) — A 하나씩 · B 줄과 멈춤 · C 다른 플랫폼과 프록시")
    a = ap.parse_args()
    want = [x.strip().upper() for x in a.part.split(",") if x.strip()]
    if not want or set(want) - set(PART):
        ap.error("--part 는 A · B · C 가운데서")
    check = C.Checks()
    user_chrome = C.listen_pids(C.USER_CAPTURE_PORT)
    up = False
    try:
        for part in (x for x in PART if x in want):
            if not up:
                if not C.iso_start("--env", "HANISHIKI_MOCK_KEYCHAIN=1"):
                    return 2
                up = True
            print("── %s · %s" % (part, TITLE[part]), flush=True)
            t0 = time.time()
            run_part(check, part)
            print("   %s 갈래 %.0f초" % (part, time.time() - t0), flush=True)
            if not C.iso_alive():             # 꺼진 사본은 버린다 — 다음 갈래는 새 사본에서
                C.keep_log("real_chrome_%s_app.log" % part)
                C.iso_stop()
                up = False
    finally:
        if up:
            C.keep_log("real_chrome_app.log")
            C.iso_stop()
        left = chromes()                      # 사본을 끈 뒤에도 남은 Chrome — 이 사본의 프로필을 쓰는 것만
        for pid in left:
            try:
                os.kill(pid, 9)
            except OSError:
                pass
    check("사본을 끈 뒤에 남은 Chrome 이 없다", not left, left)
    check("사용자 앱의 Chrome(%d)은 그대로" % C.USER_CAPTURE_PORT, C.listen_pids(C.USER_CAPTURE_PORT) == user_chrome, C.listen_pids(C.USER_CAPTURE_PORT))
    return check.summary()


if __name__ == "__main__":
    sys.exit(main())
