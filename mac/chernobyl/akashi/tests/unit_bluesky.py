#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""블루스카이 도우미(bluesky_daemon.py)의 단위 시험 — 진짜 도우미를 그대로 띄우고 atproto 만 가짜로 바꾼다(앱 · 네트워크 없음, 1분 안).

    python3 akashi/tests/unit_bluesky.py                    # 모두(부분마다 따로, 둘씩 나란히)
    python3 akashi/tests/unit_bluesky.py --only media,cuts  # 고른 부분만(walks · media · ledgers · cuts · likes · logins)

walks    검토 15회차 22 · 23: 확인은 '받아 둔 글이 이어지면 끝' 만 믿었는데 그 규칙은 끝까지 본 판 뒤에만 켜져서, 기간 지정 · 최대 수로 받은 뒤의 확인이
         목록을 처음부터 다 받았다. 이제 글 · 답글은 지난 수집이 시작한 때 뒤의 것만, 때가 없는 좋아요는 맨 위부터 이어 받아 둔 데까지만 본다.
         끊긴 확인 뒤의 확인이 아래쪽 새 글을 건너뛰지 않는가, 걸음 표시(.hanishiki_walk_*)를 함부로 적지 않는가도 본다.
media    검토 16회차 0: 영상 · 인용+영상 · 갤러리를 받지 않고 장부에 '미디어 없음' 으로 적었다. 남이 지은 글 · 이름 · 주소가 프로그램 · 경로 · 화면으로
         들어가는 자리(osascript 의 인자 · file:// 그림 · ffmpeg 의 주소 · '..' 가 든 핸들 · 기록의 줄)도 여기서 본다.
ledgers  검토 16회차 1 · 6 · 7 · 8: 제어 문자 하나에 엑셀이 영영 저장되지 않으면서 '저장됨' 이라고 했다 · '=' 로 시작하는 글이 수식이 되었다 · 줄이 언어 순이었다.
         팔로워처럼 매번 새로 쓰는 명단을 끊긴 판이 일부로 덮던 것도.
cuts     검토 16회차 3: 요청 제한 · 오류로 끝난 판이 다 받은 판과 같은 결과를 냈다.
likes    검토 16회차 12: 몇 개만 받아 둔 좋아요에서 하나를 취소하면 다음 확인이 목록을 처음부터 다 받았다.
"""
from __future__ import annotations

import argparse
import http.server
import itertools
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
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _common as C  # noqa: E402

CHERNOBYL = HERE.parent.parent
BUNDLED_PY = C.paths.resources(CHERNOBYL / "build" / "ハンイシキ.app" if not C.paths.LINUX else C.test_app() or CHERNOBYL) / "python_env" / "bin" / "python3"
MIN = 60 * 1000
BASE = 1_766_000_000_000      # 2025-12-17 — 지난 수집이 시작한 때(일본 시간 12-18 04:33)
MARK = ".hanishiki_walk_"
E = "app.bsky.embed."
# 저장할 수 없는 글자가 든 글 — 거르고 나면 'abc'. 수식 · 오류 값처럼 생긴 글은 글자 그대로 남아야 한다
BAD = "a\x0bb\x0c\uffff\ufffe" + chr(0xD800) + "c"
PEOPLE = {"followers": "followers", "following": "follows", "blocks": "blocks", "mutes": "mutes"}      # 명령 → 가짜 서버의 목록 이름


class Web(http.server.ThreadingHTTPServer):
    """그림을 주는 서버 — 이 컴퓨터 안(127.0.0.1). none… 은 404 · slow… 는 머리만 주고 멈춤 · watch/… 는 재생목록(watch/moved/… 는 다른 자리로 넘긴다).
    hook(주소) — 그 주소를 물은 순간에 부른다."""
    daemon_threads = True
    # 가장 작은 JPEG(머리 · JFIF · 끝) — EXIF 를 쓰는 쪽이 진짜로 다시 쓴다
    JPG = b"\xff\xd8\xff\xe0" + struct.pack(">H", 16) + b"JFIF\0\x01\x01\0\0\x01\0\x01\0\0" + b"\xff\xda\x00\x02" + b"\0" * 40 + b"\xff\xd9"

    def __init__(self):
        self.got, self.over, self.hook = [], threading.Event(), None
        web = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                web.got.append(self.path)
                if web.hook:
                    web.hook(self.path)
                name = self.path.split("/")[-1]
                if "/watch/moved/" in self.path:      # 재생목록만 먼 자리로 넘긴다 — 조각은 거기에만 있다
                    self.send_response(302 if ".m3u8" in name else 404)
                    self.send_header("Location", "/watch/far/deep/er/x.m3u8")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                body = web.clip(self.path) if "/watch/" in self.path else web.JPG if ".jpg" in name else b"data of " + name.encode()
                self.send_response(404 if name.startswith("none") else 200)
                self.send_header("Content-Length", str(len(body) * (3 if name.startswith("cut") else 1)))      # cut… 은 적어 둔 길이보다 모자라게 준다
                self.end_headers()
                if name.startswith("slow"):
                    self.wfile.flush()
                    web.over.wait(40)
                    return
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        super().__init__(("127.0.0.1", 0), H)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @staticmethod
    def clip(path) -> bytes:
        """영상의 재생목록과 조각 — /watch/<꼴>/… 꼴마다 조각 하나가 다르다"""
        kind, _, name = path.partition("/watch/")[2].partition("?")[0].partition("/")
        name = name.rpartition("/")[2] if name.endswith((".ts", ".m4s", ".mp4")) else name or kind
        if name == "sorry.ts":
            return b"<html>busy</html>"           # 200 으로 온 오류 쪽
        if name.endswith((".ts", ".m4s", ".mp4")):
            return (b"G" if name.endswith(".ts") else b"") + b"<" + name.encode() + b">"
        if kind == "v" and name == "playlist.m3u8":
            return (b"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=300000,RESOLUTION=640x360\n360p/video.m3u8?session=1\n"
                    b"#EXT-X-STREAM-INF:BANDWIDTH=900000,RESOLUTION=1280x720\n720p/video.m3u8?session=1\n")
        mid = {"broken": "none.ts", "short": "cut.ts", "evil": "file:///etc/hosts", "page": "sorry.ts", "hang": "slow.ts"}.get(kind, "1.ts")
        head = {"key": '#EXT-X-KEY:METHOD=AES-128,URI="k"\n', "map": '#EXT-X-MAP:URI="head.mp4"\n'}.get(kind, "")
        lines = ["0.ts", mid, "2.ts"] if kind != "map" else ["0.m4s", "1.m4s"]
        return ("#EXTM3U\n#EXT-X-VERSION:3\n" + head + "".join("#EXTINF:6.0,\n%s\n" % x for x in lines) + ("" if kind == "live" else "#EXT-X-ENDLIST\n")).encode()

    def __call__(self, name) -> str:
        return "http://127.0.0.1:%d/%s" % (self.server_address[1], name)

    def handle_error(self, request, client_address):
        pass

    def stop(self):
        self.over.set()
        self.shutdown()
        self.server_close()


class Socks:
    """SOCKS5 프록시 흉내 — 앱의 중계기처럼 인증 없이 CONNECT 만. 지나간 연결을 센다."""

    def __init__(self):
        self.n = 0
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.url = "socks5://127.0.0.1:%d" % self.srv.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    def _serve(self, c):
        try:
            if c.recv(1) != b"\x05":
                c.close()
                return
            c.recv(c.recv(1)[0])
            c.sendall(b"\x05\x00")
            kind = c.recv(4)[3]
            host = socket.inet_ntoa(c.recv(4)) if kind == 1 else c.recv(c.recv(1)[0]).decode()
            up = socket.create_connection((host, struct.unpack("!H", c.recv(2))[0]))
            c.sendall(b"\x05\x00\x00\x01" + b"\0" * 6)
            self.n += 1
            threading.Thread(target=self._pump, args=(c, up), daemon=True).start()
            self._pump(up, c)
        except (OSError, IndexError):
            c.close()

    @staticmethod
    def _pump(a, b):
        try:
            while d := a.recv(65536):
                b.sendall(d)
            b.shutdown(socket.SHUT_WR)
        except OSError:
            pass


class World:
    """가짜 블루스카이 하나와 저장 폴더 하나."""

    def __init__(self, root: Path):
        self.root = root
        self.save_to, self.fake = root / "save", root / "fake"
        self.save_to.mkdir(parents=True)
        self.fake.mkdir()
        (root / "bin").mkdir()
        # 도우미는 받은 파일마다 Finder 에 메모를 적게 하고(osascript) 영상을 ffmpeg 로 잇는다 — 시험에서는 받은 인자만 적어 두는 것으로
        note = '#!/bin/sh\n{ printf "%s\\0" "$#"; [ $# -gt 0 ] && printf "%s\\0" "$@"; } >> "$0.log"\n'
        self._program("osascript", note + "exit 0\n")
        self._program("ffmpeg", note + 'for a in "$@"; do [ "$p" = -i ] && src="$a"; p="$a"; out="$a"; done\n'
                      '{ printf "mp4 made by the stub"; [ -f "$src" ] && printf " from " && cat "$src"; } > "$out.x"; mv "$out.x" "$out"\n')
        self.st = {"page": 10, "feed": [], "likes": []}
        self.out = []

    def _program(self, name, text):
        p = self.root / "bin" / name
        p.write_text(text)
        p.chmod(0o755)

    def called(self, name) -> list:
        """그 프로그램이 불린 때마다의 인자들."""
        p = self.root / "bin" / (name + ".log")
        words = p.read_bytes().decode("utf-8", "replace").split("\0")[:-1] if p.exists() else []
        out = []
        while words:
            n = int(words[0])
            out.append(words[1:1 + n])
            words = words[1 + n:]
        return out

    def posts(self, count: int, newest: int, step=60 * MIN, head="p", **k) -> list:
        """새것부터 count 개 — 가장 새것이 newest(ms), 그 뒤로 step 씩 옛것."""
        return [dict(id="%s%d" % (head, count - i), at=newest - i * step, **k) for i in range(count)]

    def feed_of(self, action: str):
        """답글을 받는 판이면 피드의 글을 모두 답글로, 아니면 모두 글로 — 댓글을 받는 판은 답글을 뺀 피드를 묻는다."""
        self.st["feed"] = [dict(x, kind="reply" if action == "replies" else "post") for x in self.st["feed"]]

    def people(self, count: int, head="f", **k) -> list:
        return [dict(did="did:%s%d" % (head, i + 1), handle="%s%d.bsky.social" % (head, i + 1), name="이름 %s%d" % (head, i + 1), **k) for i in range(count)]

    def ask(self, action: str, hang_up=False, accounts=None, env=None, then=(), kept=None, **k) -> dict:
        """명령 하나를 새 도우미에게(앱처럼 판마다 새로 띄운다). 답이 없으면(죽음) {'dead': True}.
        then — 같은 도우미에게 이어서 시킬 명령들('전체' 로 받을 때처럼). 마지막 답을 준다. kept — {계정: 앞 판의 로그인}(앱이 기억해 둔 것)."""
        (self.fake / "state.json").write_text(json.dumps(self.st), encoding="utf-8")
        (self.fake / "requests.jsonl").write_text("")
        (self.fake / "logins.jsonl").write_text("")
        proxies = {"http_proxy", "https_proxy", "all_proxy", "no_proxy"}
        env = dict({n: v for n, v in os.environ.items() if n.lower() not in proxies}, PYTHONPATH=str(HERE / "unit" / "fake_atproto"), FAKE_BSKY=str(self.fake),
                   PYTHONDONTWRITEBYTECODE="1", PATH=str(self.root / "bin") + ":" + os.environ.get("PATH", ""), **(env or {}))
        cmd = {"action": action, "target": "tgt", "save_path": str(self.save_to), "download_media": False, "exif": False, "rl_mode": "stop",
               "stop_after_known": 10, "query": "q", **k}
        who = {"accounts": [{"handle": a, "password": "akashi-test", **({"session": kept[a]} if a in (kept or {}) else {})} for a in accounts]} if accounts \
            else {"handle": "me", "password": "akashi-test"}
        err = open(self.root / "stderr.txt", "w+")
        p = subprocess.Popen([sys.executable, "-B", str(CHERNOBYL / "resources" / "tools" / "bluesky_daemon.py"), "--stdin-args"], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=err, text=True, env=env)
        self.p = p
        guard = threading.Timer(30, p.kill)       # 멈춰 버린 도우미를 남기지 않는다
        guard.start()
        self.out, res, more = [], {"dead": True}, [{**cmd, "action": a} for a in then]
        try:
            p.stdin.write(json.dumps(who) + "\n" + json.dumps(cmd) + "\n")
            p.stdin.flush()
            if hang_up:                           # 앱이 죽었다 — 통로가 닫힌다
                p.stdin.close()
            for ln in p.stdout:                   # ★ 답이 올 때까지 통로를 열어 둔다. 도우미는 닫힌 통로를 '앱이 죽었다' 로 본다
                x = json.loads(ln) if ln.startswith("{") else {"log": ln}
                self.out.append(x)
                if "log" not in x and "progress" not in x and "session" not in x and x.get("status") != "ready":
                    res = x
                    if not more:
                        break
                    p.stdin.write(json.dumps(more.pop(0)) + "\n")
                    p.stdin.flush()
            if not hang_up:
                p.stdin.close()
            self.code = p.wait(timeout=30)
        finally:
            guard.cancel()
            p.kill()
            p.wait()
            p.stdout.close()
            err.seek(0)
            self.err = err.read()[-600:]
            err.close()
        return res

    def check(self, action: str, since=BASE - 5 * MIN, **k) -> dict:
        return self.ask(action, check_new=True, check_since=since, **k)

    def logs(self) -> str:
        return "\n".join(x["log"] for x in self.out if "log" in x)

    def last_progress(self) -> dict:
        return [x["progress"] for x in self.out if "progress" in x][-1]

    def requests(self) -> list:
        return [json.loads(x) for x in (self.fake / "requests.jsonl").read_text().splitlines()]

    def asked(self) -> int:
        return len(self.requests())

    def logins(self) -> list:
        """로그인 — "계정 password"(비밀번호로) · "계정 session"(앞 판의 로그인으로)."""
        return [" ".join(json.loads(x)) for x in (self.fake / "logins.jsonl").read_text().splitlines()]

    def kept(self) -> dict:
        """도우미가 앱에 넘긴 로그인 — {계정: 글}."""
        return {x["session"]["handle"]: x["session"]["text"] for x in self.out if "session" in x}

    def path(self, action: str) -> Path:
        """그 명령이 쓰는 엑셀."""
        if action in ("blocks", "mutes", "notifications", "messages"):
            return self.save_to / "bluesky" / ("_" + action) / "excel" / (action + ".xlsx")
        return self.save_to / "bluesky" / "_search_q" / "excel" / "search_q.xlsx" if action == "search" else self.excel / ("tgt_%s.xlsx" % action)

    def raw(self, action: str) -> bytes:
        p = self.path(action)
        return p.read_bytes() if p.is_file() else b""

    def rows(self, action: str) -> list:
        """엑셀의 줄들 — [{열 이름: 값}]. '글자가 아닌 글자 칸'(수식 · 오류 값)은 값 앞에 종류를 붙여 드러낸다."""
        if not self.path(action).is_file():
            return []
        import openpyxl
        ws = openpyxl.load_workbook(self.path(action)).active
        head = [c.value for c in ws[1]]
        return [{h: ("<%s>%s" % (c.data_type, c.value) if isinstance(c.value, str) and c.data_type != "s" else c.value) for h, c in zip(head, r)} for r in ws.iter_rows(min_row=2)]

    def book(self, kind: str) -> set:
        ids = [r["uri"].split("/")[-1] for r in self.rows(kind)]
        assert len(ids) == len(set(ids)), ids
        return set(ids)

    @property
    def excel(self) -> Path:
        return self.save_to / "bluesky" / "tgt" / "excel"

    def marks(self) -> list:
        return sorted(p.name[len(MARK):-5] for p in self.excel.glob(MARK + "*.json")) if self.excel.is_dir() else []

    def mark(self, kind: str, **new) -> dict:
        """걸음 표시의 내용 — new 를 주면 고쳐 적는다(None 은 뺀다)."""
        p = self.excel / (MARK + kind + ".json")
        o = json.loads(p.read_text(encoding="utf-8"))
        if new:
            o = {k: v for k, v in {**o, **new}.items() if v is not None}
            p.write_text(json.dumps(o), encoding="utf-8")
        return o

    def files(self, sub="media") -> list:
        top = self.save_to / "bluesky" / "tgt" / sub
        return sorted(str(p.relative_to(top)) for p in top.rglob("*") if p.is_file()) if top.is_dir() else []


def ids(rows) -> set:
    return {x["id"] for x in rows}


def broken(results: dict, good) -> list:
    """{이름: 결과} 가운데 good 이 아닌 것 — 여러 종류를 한 줄로 판정할 때."""
    return [(k, v) for k, v in results.items() if not good(v)]


def walks(world, check, web):
    """어디서 멈추고 무엇을 적어 두나 — 새글확인 · 기간 · 표시."""
    POSTS = "bs_posts_m0_p1_r1"
    # ── 글 ──────────────────────────────────────────────────────────────────────────
    w = world()
    old = w.posts(60, BASE - 60 * MIN)
    w.st["feed"] = old
    r = w.ask("posts", max_count=5)
    check("글 — 최대 수로 받은 판은 '끝까지 봤다' 표시를 적지 않는다", r.get("posts") == 5 and w.marks() == [], (r, w.marks(), w.err))
    new = w.posts(3, BASE + 90 * MIN, head="n", step=30 * MIN)
    w.st["feed"] = new + old
    r = w.check("posts")
    check("글 — 최대 수로 받은 뒤의 확인은 새 글 셋만 받고 옛 글에서 멈춘다(물음 한 번)", r.get("new_count") == 3 and r.get("whole") is True and w.asked() == 1
          and w.book("posts") == ids(new) | ids(old[:5]), (r, w.asked(), len(w.book("posts"))))
    check("글 — 진행 수는 새 글의 수 · 무엇을 보는지 기록에 적는다", w.last_progress()["count"] == 3 and "뒤에 올라온 것만 봅니다" in w.logs() and "새 글 3개" in w.logs(), w.logs()[-300:])
    check("글 — 끝까지 본 적 없는 목록의 확인은 표시를 적지 않는다(다음 보통 수집이 끝까지 본다)", w.marks() == [], w.marks())
    r = w.check("posts", since=BASE + 85 * MIN)
    check("글 — 새 글이 없으면 0 · 다 보았다", r.get("new_count") == 0 and r.get("whole") is True and w.asked() == 1, r)

    w = world()
    old = w.posts(35, BASE - 60 * MIN)
    w.st["feed"] = old
    r = w.ask("posts")
    check("글 — 끝까지 본 판은 표시를 적는다", r.get("posts") == 35 and w.marks() == [POSTS] and r.get("whole") is True, (r, w.marks()))
    new = w.posts(4, BASE + 90 * MIN, head="n", step=20 * MIN)
    w.st["feed"] = new + old
    r = w.check("posts")
    check("글 — 그 뒤의 확인은 표시를 물려준다(다음 보통 수집도 일찍 멈춘다)", r.get("new_count") == 4 and w.marks() == [POSTS] and w.asked() == 1, (r, w.marks()))
    more = w.posts(25, BASE + 600 * MIN, head="m", step=10 * MIN)
    w.st["feed"] = more + new + old
    w.st["kill_feed_page"] = 2
    r = w.check("posts", since=BASE + 95 * MIN)
    check("글 — 확인하다 죽으면(중지) 표시가 남지 않는다", r.get("dead") and w.marks() == [], (r, w.marks()))
    w.st.pop("kill_feed_page")
    w.st["fail_feed"] = {"page": 3, "msg": "429 rate limit"}
    r = w.check("posts", since=BASE + 95 * MIN)
    got = w.book("posts")
    check("글 — 요금 제한에 걸린 확인은 '다 보았다' 고 하지 않는다 · 거기까지는 저장", r.get("whole") is False and w.marks() == [] and len(got & ids(more)) == 20, (r, len(got & ids(more))))
    w.st.pop("fail_feed")
    r = w.check("posts", since=BASE + 95 * MIN)
    check("글 — 다음 확인은 위쪽에 받아 둔 글이 20개 이어져도 멈추지 않고 나머지를 받는다", r.get("new_count") == 5 and r.get("whole") is True
          and ids(more) <= w.book("posts"), (r, len(w.book("posts") & ids(more))))
    w.st["fail_feed"] = {"page": 1, "msg": "연결이 끊김"}
    r = w.check("posts", since=BASE + 95 * MIN)
    check("글 — 연결 오류는 오류로 알린다(다 보지 못함)", r.get("whole") is False and "끊김" in str(r.get("api_error")), r)

    w = world()
    old = w.posts(40, BASE - 60 * MIN)
    w.st["feed"] = old
    r = w.ask("posts", mode="period", since="2025-12-15", until="2025-12-17")
    check("글 — 기간으로 받은 판", r.get("posts", 0) > 5 and w.marks() == [], r)
    w.st["feed"] = [dict(id="lateclock", at=BASE + 50 * MIN, wrote=BASE - 9 * 24 * 60 * MIN), dict(id="rt", at=BASE + 40 * MIN, wrote=BASE - 400 * 24 * 60 * MIN, kind="repost")] + old
    r = w.check("posts")
    check("글 — 기간으로 받은 뒤의 확인도 새것만(물음 한 번) · 시계가 늦은 기기의 글과 방금 한 리포스트도 새것이다",
          r.get("new_count") == 2 and w.asked() == 1 and {"lateclock", "rt"} <= w.book("posts"), (r, w.asked()))
    w.st["feed"] = w.posts(200, BASE - 60 * MIN, kind="repost") + w.posts(3, BASE - 30 * 24 * 60 * MIN, head="z")
    r = w.check("posts", include_reposts=False)
    check("글 — 리포스트를 빼는 확인도, 리포스트만 하는 계정을 끝까지 훑지 않는다", r.get("new_count") == 0 and r.get("whole") is True and w.asked() == 1, (r, w.asked()))

    # 미디어 — 받지 못한 글이 있으면 다 받은 것이 아니다. 두 번 잇따라 실패하면(지워진 미디어) 더 붙잡지 않는다
    w = world()
    w.st["feed"] = [dict(id="bad", at=BASE + 20 * MIN, img=web("none.jpg")), dict(id="good", at=BASE + 10 * MIN, img=web("a.jpg"))] + w.posts(12, BASE - 60 * MIN)
    r = w.check("posts", download_media=True)
    check("미디어 — 하나를 받지 못한 확인은 '다 보았다' 고 하지 않는다", r.get("whole") is False and r.get("new_count") == 2 and r.get("media") == 1, (r, w.logs()[-300:]))
    r = w.check("posts", download_media=True)
    check("미디어 — 같은 글이 잇따라 실패하면 그것으로 더 붙잡지 않는다", r.get("whole") is True, (r, w.logs()[-300:]))
    # 장부 — 엑셀을 쓰지 못하면 다 받은 것이 아니다(다음 확인이 다시 본다)
    w = world()
    w.st["feed"] = w.posts(3, BASE + 20 * MIN, step=MIN)
    (w.excel / "tgt_posts.xlsx.part").mkdir(parents=True)
    r = w.check("posts")
    check("장부 — 엑셀을 쓰지 못한 확인은 '다 보았다' 고 하지 않는다", r.get("whole") is False and r.get("new_count") == 3 and "Excel save error" in w.logs(), (r, w.logs()[-200:]))
    # 빈 계정 · 바뀐 모양
    w = world()
    r = w.check("posts")
    check("글이 하나도 없는 계정 — 모양이 바뀌었다고 하지 않는다", r.get("whole") is True and "모양바뀜" not in w.logs(), (r, w.logs()[-200:]))
    w.st.update(shape="timeline", feed=w.posts(3, BASE + 20 * MIN))
    r = w.check("posts")
    check("응답의 모양이 바뀌면 알리고 '다 보았다' 고 하지 않는다", r.get("whole") is False and "모양바뀜" in w.logs() and w.marks() == [], (r, w.logs()[-200:]))

    # 앱이 죽으면(통로가 닫히면) 도우미도 끝난다 — 예전엔 닫힌 통로를 읽으려 영영 헛돌았다
    w = world()
    w.st["feed"] = w.posts(300, BASE)
    t0 = time.time()
    r = w.ask("posts", hang_up=True)
    check("앱이 죽으면 도우미도 곧 끝난다(300개를 다 훑지 않고)", w.code == 0 and time.time() - t0 < 20 and w.asked() <= 1, (r, w.code, w.asked(), round(time.time() - t0, 1)))

    # ── 답글 ────────────────────────────────────────────────────────────────────────
    w = world()
    old = w.posts(300, BASE - 60 * MIN)
    w.st["feed"] = [dict(id="r1", at=BASE + 30 * MIN, kind="reply"), dict(id="notreply", at=BASE + 20 * MIN)] + old
    r = w.check("replies")
    check("답글 — 새 답글만 받는다 · 답글이 드문 계정의 글 300개를 끝까지 훑지 않는다(물음 한 번)", r.get("new_count") == 1 and r.get("whole") is True and w.asked() == 1
          and w.book("replies") == {"r1"}, (r, w.asked()))
    w.st["feed"] = [dict(x, kind="reply") for x in w.posts(14, BASE + 900 * MIN, head="q", step=10 * MIN)] + w.st["feed"]
    w.st["fail_feed"] = {"page": 2, "msg": "429"}
    r = w.check("replies")
    w.st.pop("fail_feed")
    r2 = w.check("replies")
    check("답글 — 끊긴 확인 뒤의 확인이 나머지를 받는다", r.get("whole") is False and r2.get("whole") is True and len(w.book("replies")) == 15, (r, r2, len(w.book("replies"))))

    # ── 좋아요 — 누른 때를 알 수 없다 ───────────────────────────────────────────────
    LIKES, TOP = "bs_likes_m0", "bs_likes_top_m0"
    w = world()
    old = w.posts(80, BASE - 60 * MIN, head="k", by=1)
    w.st["likes"] = old
    r = w.ask("likes", max_count=5)
    check("좋아요 — 최대 수로 받은 판은 '맨 위부터 이어 받았다' 만 적는다", r.get("count") == 5 and w.marks() == [TOP], (r, w.marks()))
    new = [dict(x, at=BASE - 10**10) for x in w.posts(3, BASE, head="new", by=1)]      # 옛 글을 방금 좋아했다 — 때로는 가릴 수 없다
    w.st["likes"] = new + old
    r = w.check("likes")
    check("좋아요 — 5개만 받아 둔 뒤의 확인도 새 좋아요 셋만 받고 그 5개에서 멈춘다", r.get("new_count") == 3 and r.get("whole") is True and w.asked() == 1
          and w.book("likes") == ids(new) | ids(old[:5]), (r, w.asked(), len(w.book("likes"))))
    check("좋아요 — 끝까지 본 적이 없으니 '끝까지 봤다' 는 적지 않는다", w.marks() == [TOP] and "끝까지 봅니다" not in w.logs(), w.marks())
    more = w.posts(25, BASE, head="more", by=1)
    w.st["likes"] = more + new + old
    w.st["fail_likes"] = {"page": 2, "msg": "429"}
    was = w.mark(TOP)
    r = w.check("likes")
    check("좋아요 — 끊긴 확인은 앞의 표시를 그대로 둔다(위쪽만 받아 둔 채 — 새로 적지 않는다)", r.get("whole") is False and w.marks() == [TOP] and w.mark(TOP) == was
          and len(w.book("likes") & ids(more)) == 10, (r, w.marks()))
    w.st.pop("fail_likes")
    r = w.check("likes")
    check("좋아요 — 그 다음 확인은 그 표시까지 보아 빠진 열다섯을 받는다(끝까지 훑지 않는다)", r.get("new_count") == 15 and ids(more) <= w.book("likes") and "끝까지 봅니다" not in w.logs()
          and r.get("whole") is True and w.marks() == [TOP] and w.mark(TOP) != was, (r, w.marks(), len(w.book("likes") & ids(more))))
    (w.excel / (MARK + TOP + ".json")).unlink()
    r = w.check("likes")
    check("좋아요 — 표시가 없으면 목록을 끝까지 보고, 까닭을 적는다", "끝까지 봅니다" in w.logs() and r.get("whole") is True and w.book("likes") == ids(more + new + old)
          and w.marks() == sorted([LIKES, TOP]), (r, w.marks(), len(w.book("likes"))))
    w.st["likes"] = w.posts(2, BASE, head="last", by=1) + w.st["likes"]
    r = w.check("likes")
    check("좋아요 — 끝까지 본 뒤의 확인은 다시 짧다 · 두 표시를 물려준다", r.get("new_count") == 2 and w.asked() == 2 and w.marks() == sorted([LIKES, TOP]), (r, w.asked(), w.marks()))
    was = w.mark(TOP)
    r = w.ask("likes", mode="period", since="2025-12-01", until="2025-12-17")
    check("좋아요 — 기간으로 고른 판은 어디까지 받았는지 알 수 없어 '끝까지 봤다' 를 지우고, 앞의 윗부분 표시는 그대로 둔다", w.marks() == [TOP] and w.mark(TOP) == was, (r, w.marks()))
    w.st["me"] = "did:someone-else"
    r = w.check("likes")
    check("좋아요 — 남의 계정이면 묻지 않고 '건너뜀' 으로 알린다", r.get("skipped") is True and w.asked() == 0, (r, w.asked()))

    # ── 보통 수집은 예전 그대로 ───────────────────────────────────────────────────────
    w = world()
    w.st["feed"] = w.posts(35, BASE)
    a = w.ask("posts")
    w.st["feed"] = w.posts(2, BASE + 60 * MIN, head="n", step=MIN) + w.st["feed"]
    b = w.ask("posts")
    check("보통 수집 — 끝까지 본 뒤에는 받아 둔 글 10개에서 멈춘다(물음 두 번) · 진행 수는 본 글의 수", a.get("posts") == 35 and b.get("new_count") == 2 and b.get("stopped_known") == 10
          and w.asked() == 2 and w.last_progress()["count"] == b.get("posts") == 12, (a, b, w.asked()))


def embeds(web) -> dict:
    """진짜 응답의 모양(app.bsky.embed.*#view) 그대로 — {글 id: (첨부, [받을 이름의 꼬리 …])}."""
    def pic(name, **k):
        return {"$type": E + "images#viewImage", "fullsize": web("full/" + name), "thumb": web("thumb/" + name), "alt": "", **k}

    def tile(name):
        return {"$type": E + "gallery#viewImage", "fullsize": web("full/" + name), "thumbnail": web("thumb/" + name), "alt": ""}

    def images(*names):
        return {"$type": E + "images#view", "images": [pic(n) for n in names]}

    def gallery(n):
        return {"$type": E + "gallery#view", "items": [tile("g%d.jpg" % i) for i in range(n)]}

    def video(path="watch/v/playlist.m3u8?session=1&x=2"):
        return {"$type": E + "video#view", "cid": "c", "playlist": web(path), "thumbnail": web("thumb/v.jpg")}

    quote = {"$type": E + "record#view", "record": {"$type": E + "record#viewRecord", "uri": "at://did:other/app.bsky.feed.post/q", "cid": "c"}}

    def quoting(media):
        return {"$type": E + "recordWithMedia#view", "media": media, "record": quote}

    def card(**k):
        return {"$type": E + "external#view", "external": {"$type": E + "external#viewExternal", "uri": "https://example.invalid/", "title": "t", "description": "", **k}}
    return {"video": (video(), ["_video).mp4"]), "quotevideo": (quoting(video()), ["_video).mp4"]),
            "gallery": (gallery(6), ["_%d).jpg" % i for i in range(6)]), "quotegallery": (quoting(gallery(5)), ["_qm%d).jpg" % i for i in range(5)]),
            "one": (images("a.jpg"), [").jpg"]), "png": (images("a.png"), [").png"]), "two": (images("a.gif", "b.webp"), ["_0).gif", "_1).webp"]),
            "quoteone": (quoting(images("a.webp")), ["_qm0).jpg"]), "quotetwo": (quoting(images("a.png", "b.jpg")), ["_qm0).png", "_qm1).jpg"]),
            "card": (card(thumb=web("full/c.jpg")), ["_thumb).jpg"]), "quotecard": (quoting(card(thumb=web("full/d.jpg"))), ["_thumb).jpg"]),
            "barecard": (card(), []), "quote": (quote, []),
            "odd1": ({"$type": E + "audio#view", "clip": web("full/x.mp3")}, []), "odd2": ({"$type": E + "audio#view", "clip": web("full/y.mp3")}, [])}


def media(world, check, web):
    """글에 붙은 것을 빠짐없이 받나 · 남이 지은 글자가 프로그램 · 경로 · 주소로 새지 않나."""
    kinds = embeds(web)

    def tails(w, sub="tgt/posts"):
        """받은 파일 → {글 id: [이름의 꼬리 …]}."""
        out = {}
        for f in w.files("media/" + sub):
            pid, _, tail = f.rpartition(" (")[2].rpartition(")")[0].partition("_")
            out.setdefault(pid, []).append(("_" + tail if tail else "") + ")" + f.rpartition(")")[2])
        return out

    w = world()
    w.st.update(page=100, feed=[dict(id=k, at=BASE - i * MIN, embed=e) for i, (k, (e, _)) in enumerate(kinds.items())])
    r = w.ask("posts", download_media=True)
    want = {k: t for k, (_, t) in kinds.items() if t}
    got = tails(w)
    check("미디어 — 영상 · 갤러리(그림 여섯) · 인용에 붙은 영상과 갤러리까지 다 받는다", {k: got.get(k) for k in ("video", "quotevideo", "gallery", "quotegallery")}
          == {k: want[k] for k in ("video", "quotevideo", "gallery", "quotegallery")}, (r, got, w.logs()[-300:]))
    check("미디어 — 그림 하나 · 여럿 · 인용 그림 · 링크 카드의 이름은 예전 그대로다(이름이 바뀌면 한 번 더 받는다)",
          {k: got.get(k) for k in ("one", "png", "two", "quoteone", "quotetwo", "card")} == {k: want[k] for k in ("one", "png", "two", "quoteone", "quotetwo", "card")}
          and "20251218_0429_https___bsky.app_profile_tgt.bsky.social (one).jpg" in w.files("media/tgt/posts"), (got, w.files("media/tgt/posts")[:20]))
    check("미디어 — 원본을 받는다 · posts 와 _complete 에 같은 것이 있다", all("/full/" in p or "/watch/" in p for p in web.got) and w.files("media/tgt/posts") == w.files("media/tgt/_complete"),
          (web.got[-5:], len(w.files("media/tgt/_complete"))))
    rows = {x["uri"].split("/")[-1]: x for x in w.rows("posts")}
    wrong = {k: (rows[k]["has_media"], rows[k]["media_count"], rows[k]["media_urls"]) for k, (_, t) in kinds.items()
             if (rows[k]["has_media"], rows[k]["media_count"], len((rows[k]["media_urls"] or "").split())) != ("Yes" if t else "No", len(t), len(t))}
    check("장부 — has_media · media_count · media_urls 가 받은 것과 같다", not wrong and r.get("media") == sum(map(len, want.values())), (wrong, r))
    check("미디어 — 모르는 종류의 첨부는 종류마다 한 번 알린다 · 인용만 한 글과 그림 없는 카드는 탈이 아니다",
          w.logs().count("[모양바뀜]") == 1 and "첨부 app.bsky.embed.audio#view" in w.logs(), w.logs()[-400:])

    # 글 말고도 미디어를 받는 종류는 모두 — 따로 만든 것이 하나라도 있으면 여기서 갈린다
    bad = []
    for action in ("replies", "likes", "search", "comments"):
        w = world()
        x = dict(id="v", at=BASE, embed=kinds["quotevideo"][0], kind="reply" if action == "replies" else "post")
        w.st.update({"likes": [x], "search": [x]} if action in ("likes", "search") else {"feed": [x]} if action == "replies"
                    else {"feed": [dict(id="p", at=BASE, n=1)], "threads": {"p": [x]}})
        r = w.ask(action, download_media=True)
        row = (w.rows(action) or [{}])[0]
        names = [str(p.name) for p in w.save_to.rglob("*).mp4")]
        if (r.get("media"), row.get("has_media"), row.get("media_count"), len(names)) != (1, "Yes", 1, 2):
            bad.append((action, r, row.get("has_media"), names))
    check("미디어 — 답글 · 좋아요 · 검색 · 댓글의 영상도 같다", not bad, bad)

    # 옛 수집기가 '미디어 없음' 으로 적고 끝까지 봤다고 적어 둔 계정
    w = world()
    old = w.posts(40, BASE - 60 * MIN)
    w.st["feed"] = old
    w.ask("posts", download_media=True)
    kind = "bs_posts_m1_p1_r1"
    before = {x["uri"].split("/")[-1]: x["has_media"] for x in w.rows("posts")}
    w.mark(kind, v=1)
    w.st["feed"] = old[:37] + [dict(old[37], embed=kinds["video"][0]), dict(old[38], embed=kinds["gallery"][0])] + old[39:]
    r = w.ask("posts", download_media=True)
    row = {x["uri"].split("/")[-1]: x for x in w.rows("posts")}
    check("미디어 — 옛 수집기가 '미디어 없음' 으로 적은 글도 다음 판이 끝까지 보며 받는다 · 장부의 그 줄을 바로잡는다", set(before.values()) == {"No"} and r.get("media") == 7
          and [(row[x["id"]]["has_media"], row[x["id"]]["media_count"]) for x in old[37:39]] == [("Yes", 1), ("Yes", 6)] and len(row) == 40, (r, w.asked()))
    r = w.ask("posts", download_media=True)
    check("미디어 — 그 뒤로는 다시 일찍 멈추고 같은 것을 두 번 받지 않는다", r.get("stopped_known") == 10 and r.get("media") == 0 and w.asked() == 1, (r, w.asked()))

    # ── 남이 지은 글자 ───────────────────────────────────────────────────────────────
    w = world()
    texts = {"quote": '" & (do shell script "touch X") & "', "slash": '\\" & (do shell script "touch X") & \\"', "lines": 'a\n" & (do shell script "touch X")\r\nb',
             "dash": '-e do shell script "touch X"', "nul": "a\0b"}
    w.st["feed"] = [dict(id=k, at=BASE - i * MIN, text=t, name='" & x & "', img=web("a.jpg")) for i, (k, t) in enumerate(texts.items())]
    w.ask("posts", download_media=True)
    calls = w.called("osascript")
    if sys.platform.startswith("linux"):      # 메모는 확장 속성에 — 부르는 명령이 없다. 아래의 두 판정이 보게 맥의 모양으로 맞춘다
        check("메모 — 우분투에서는 아무 명령도 부르지 않는다", calls == [], calls[:2])
        notes = [(str(p), os.getxattr(p, "user.xdg.comment").decode()) for p in sorted(w.save_to.rglob("*")) if p.is_file() and "user.xdg.comment" in os.listxattr(p)]
        calls = [["-e", "", p, t] for p, t in notes]
    seen = {a[3].rpartition("/")[2]: a[3] for a in calls if len(a) == 4}
    # 줄바꿈은 그 앞에서 빈칸이 된다(장부의 글과 같다) · NUL 은 인자로 줄 수 없어 뺀다
    want = {k: "@tgt.bsky.social: %s\nhttps://bsky.app/profile/tgt.bsky.social/post/%s" % (t.replace("\n", " ").replace("\r", "").replace("\0", ""), k) for k, t in texts.items()}
    check("Finder 메모 — 꾸민 글(따옴표 · 역빗금 · 줄바꿈 · -e)도 스크립트 뒤의 인자 하나로 그대로 간다", len(calls) == 2 * len(texts) and seen == want
          and all(os.path.isabs(a[2]) and os.path.exists(a[2]) for a in calls), (len(calls), calls[:2], w.logs()[-200:]))
    check("Finder 메모 — 스크립트에는 글이 한 글자도 섞이지 않는다", len({tuple(a[:2]) for a in calls}) == 1 and calls[0][0] == "-e"
          and not any(s in calls[0][1] for s in ("touch", "tgt", "bsky", "do shell")), calls[:1])

    w = world()
    tricks = ["<b/onmouseover=a()>x</b>", "a <3 b < c", "<!--", "</span><a/href=&#106;avascript:a()>x"]
    w.st["feed"] = [dict(id="t%d" % i, at=BASE - i * MIN, text=t, name=t, n=1) for i, t in enumerate(tricks)]
    w.st["followers"] = [dict(did="did:f", handle="f.example", name=tricks[0])]
    said = []
    for a in ("replies", "likes", "followers", "posts"):
        w.feed_of(a)
        w.st["likes"] = w.st["feed"]
        w.ask(a)
        said += [x["log"] for x in w.out if "log" in x]
    w.st["fail_feed"] = dict(page=1, msg="input_value='<b/onmouseover=a()>'")
    r = w.ask("posts")
    tag = re.compile(r"<[A-Za-z/!?]")
    check("화면 — 남이 쓴 글과 이름은 기록의 줄에서 태그로 읽히지 않는다(앱은 그 줄을 HTML 로 넣는다) · 장부에는 쓴 그대로", not [x for x in said if tag.search(x)]
          and any("a <3 b < c" in x for x in said) and sum("onmouseover" in x for x in said) == 4 and "onmouseover" in str(r.get("api_error")) and not tag.search(r["api_error"])
          and [x["text"] for x in w.rows("posts")] == tricks, ([x for x in said if tag.search(x)][:3], r))

    w = world()
    secret = w.root / "secret.txt"
    secret.write_text("this computer's own file")
    urls = {"file": secret.as_uri(), "ftp": "ftp://127.0.0.1/a.jpg", "plain": "http://example.invalid/a.jpg", "data": "data:image/png;base64,AAAA", "space": "https://example.invalid/a b.jpg"}
    clips = {"dash": "-i", "vfile": secret.as_uri() + ".m3u8", "concat": "concat:/etc/hosts|x.m3u8", "vplain": "http://example.invalid/x.m3u8", "line": "https://example.invalid/x.m3u8\n-y"}
    w.st.update(profile={"avatar": secret.as_uri(), "banner": secret.as_uri()},
                feed=[dict(id=k, at=BASE - i * MIN, img=u) for i, (k, u) in enumerate(urls.items())]
                + [dict(id=k, at=BASE - (9 + i) * MIN, embed={"$type": E + "video#view", "cid": "c", "playlist": u}) for i, (k, u) in enumerate(clips.items())])
    r = w.ask("posts", download_media=True)
    copied = [str(p.name) for p in w.save_to.rglob("*") if p.is_file() and p.suffix != ".xlsx" and not p.name.startswith(MARK[:-5])]
    check("주소 — https 가 아니면 받지 않는다(file:// 이면 이 컴퓨터의 파일이 보관 폴더에 담긴다)", copied == [] and r.get("posts") == 10 and r.get("media") == 0
          and w.logs().count("https 주소가 아니라") >= len(urls), (copied, r, w.logs()[-500:]))
    check("주소 — '-' 로 시작하거나 https 가 아닌 영상 주소는 ffmpeg 에 주지 않는다", w.called("ffmpeg") == [] and w.logs().count("https 주소가 아니라") >= len(urls) + len(clips), w.called("ffmpeg"))
    check("주소 — 받지 못한 프로필 그림은 말한다", "프로필 그림 2개를 받지 못했습니다" in w.logs(), w.logs()[:400])

    # 영상 — 조각을 모두 스스로 받아 잇는다. ffmpeg 에 재생목록을 맡기면 못 받은 조각을 말없이 건너뛰어 몇 초가 빠진 영상이 남았다(검토 18회차)
    def clip(name):
        return {"$type": E + "video#view", "cid": "c", "playlist": web("watch/" + name)}

    w = world()
    w.st["feed"] = [dict(id="a", at=BASE, embed=kinds["video"][0]), dict(id="b", at=BASE - MIN, embed=clip("noext")), dict(id="m", at=BASE - 2 * MIN, embed=clip("map/x.m3u8"))]
    r = w.ask("posts", download_media=True)
    ff = w.called("ffmpeg")
    opts = [(a[a.index("-protocol_whitelist") + 1], a[a.index("-f") + 1]) for a in ff]
    made = {p.stem.rpartition("(")[2][0]: p.read_bytes().partition(b" from ")[2] for p in w.save_to.rglob("*.mp4") if "_complete" not in str(p)}
    check("영상 — 조각을 차례로 다 받아 이어서 ffmpeg 에 준다(머리가 따로 있는 꼴도)", r.get("media") == 3
          and made == {"a": b"G<0.ts>G<1.ts>G<2.ts>", "b": b"G<0.ts>G<1.ts>G<2.ts>", "m": b"<head.mp4><0.m4s><1.m4s>"}, (made, r))
    check("영상 — ffmpeg 에는 받아 둔 파일만 열어 준다(바깥 주소를 주지 않는다)", opts == [("file", "mpegts"), ("file", "mpegts"), ("file", "mov")] and not any("://" in x for a in ff for x in a), ff)
    check("영상 — 화질이 여럿이면 가장 좋은 것", any("/720p/video.m3u8" in g for g in web.got) and not any("/360p/" in g for g in web.got), web.got[-12:])
    check("영상 — 조각을 잇던 파일이 남지 않는다", not [f for f in w.files() if ".part" in f], w.files())

    w = world()
    w.st["feed"] = [dict(id=k, at=BASE - i * MIN, embed=clip(k + "/x.m3u8")) for i, k in enumerate(("broken", "short", "evil", "page"))]
    r = w.ask("posts", download_media=True)
    check("영상 — 조각 하나를 못 받거나(404) 모자라게 오거나 딴것(오류 쪽)이 오면 그 영상은 받지 않은 것이다 · 이 컴퓨터의 파일을 끼워 넣지 못한다", r.get("media") == 0 and w.called("ffmpeg") == []
          and not list(w.save_to.rglob("*.mp4")) and not [f for f in w.files() if ".part" in f] and w.logs().count("Download failed") == 4, (r, w.files(), w.logs()[-400:]))
    w = world()
    w.st["feed"] = [dict(id="a", at=BASE, embed=clip("moved/x.m3u8"))]
    r = w.ask("posts", download_media=True)
    check("영상 — 재생목록이 다른 자리로 넘겨지면 조각도 그 자리에서 받는다", r.get("media") == 1 and len([g for g in web.got if g.startswith("/watch/far/deep/er/") and g.endswith(".ts")]) == 3, (r, web.got[-6:]))
    # 중지하면 도우미가 통째로 죽어 치우는 코드가 돌지 못한다 — 남은 것의 이름이 영상처럼 보이면 정리하기 · 합치기가 반쪽 영상을 진짜로 알고 옮긴다
    w = world()
    w.st["feed"] = [dict(id="a", at=BASE, embed=clip("hang/x.m3u8"))]
    web.hook = lambda path: path.endswith("/slow.ts") and (time.sleep(0.3), os.kill(w.p.pid, 9))
    r = w.ask("posts", download_media=True)
    web.hook = None
    left = [f for f in w.files() if not f.endswith(".xlsx")]
    w.st["feed"] = [dict(id="a", at=BASE, embed=clip("noext"))]
    r2 = w.ask("posts", download_media=True)
    check("영상 — 받다가 죽어도 남는 것은 모두 '.part' 로 끝난다 · 다음 판이 치우고 다시 받는다", r == {"dead": True} and len(left) >= 1 and all(f.endswith(".part") for f in left)
          and r2.get("media") == 1 and not [f for f in w.files() if ".part" in f], (r, left, r2, w.files()))
    w = world()
    w.st["feed"] = [dict(id="a", at=BASE, img=web("cut.jpg")), dict(id="b", at=BASE - MIN, img=web("a.jpg"))]
    r = w.ask("posts", download_media=True)
    check("그림 — 도중에 끊겨 짧게 온 것은 받은 것이 아니다", r.get("media") == 1 and "받다가 끊겼습니다" in w.logs(), (r, w.logs()[-300:]))
    w = world()
    w.st["feed"] = [dict(id=k, at=BASE - i * MIN, embed=clip(k + "/x.m3u8")) for i, k in enumerate(("live", "key"))]
    r = w.ask("posts", download_media=True)
    ff = w.called("ffmpeg")
    opts = ["https,tls,tcp,crypto,http,httpproxy" == (a[a.index("-protocol_whitelist") + 1] if "-protocol_whitelist" in a[:a.index("-i")] else "") for a in ff if "-i" in a]
    check("영상 — 손으로 이을 수 없는 꼴은 ffmpeg 에 맡기되 웹에서 받는 길만 열어 준다", opts == [True, True] and ff[0][ff[0].index("-i") + 1] == web("watch/live/x.m3u8") and r.get("media") == 2, (ff, r))

    w = world()
    far = "../../../../../out"
    w.st.update(feed=[dict(id="..", at=BASE, img=web("a.jpg"), handle=far, did="did:x"), dict(id="-rf", at=BASE - MIN, img=web("a.jpg"), handle="-x", did="did:y"),
                      dict(id="n" * 300, at=BASE - 2 * MIN, handle="long.example", did="did:z", embed=kinds["two"][0])],
                followers=[dict(did="did:f", handle=far + "/f", name="f", avatar=web("a.jpg"), banner=web("a.jpg"))])
    r = w.ask("posts", download_media=True)
    r2 = w.ask("followers")
    stray = [str(p) for p in w.root.rglob("*") if p.is_file() and p.relative_to(w.root).parts[0] not in ("save", "fake", "bin", "stderr.txt")]
    tops = sorted(p.name for p in (w.save_to / "bluesky" / "tgt" / "media").iterdir())
    check("경로 — 핸들에 '/' 나 '..' 이 들어도 보관 폴더 안에 받는다", not stray and not (w.root.parent / "out").exists() and r.get("media") == 4 and len(tops) == 3
          and not any(t.startswith((".", "-")) or "/" in t for t in tops), (stray, tops, r))
    check("경로 — 팔로워의 그림도", r2.get("count") == 1 and len(w.files("profiles")) >= 2 and all("out" not in f.split("/")[:-1] for f in w.files("profiles")), (r2, w.files("profiles")))
    w.st["followers"] = [dict(did="did:%d" % i, handle="handle.invalid", name="f", avatar=web("%d.jpg" % i)) for i in range(3)]
    w.ask("followers")
    check("경로 — 핸들이 끊긴 사람들(모두 handle.invalid)의 그림도 사람마다 남는다", len([f for f in w.files("profiles") if "did" in f]) == 3, w.files("profiles"))
    names = w.files("media/long.example/posts")
    check("경로 — 글 번호가 터무니없이 길어도 그림마다 이름이 다르고 확장자가 남는다", [f.rpartition("_")[2] for f in names] == ["0).gif", "1).webp"], names)
    odd = {t: w.ask("posts", target=t) for t in ("..", "../x", "", "a/b")}
    check("경로 — 폴더 이름이 될 수 없는 대상은 시작하지 않는다", not broken(odd, lambda r: "대상 이름" in str(r.get("error"))) and not (w.save_to / "x").exists()
          and not (w.save_to / "excel").exists() and not (w.save_to / "bluesky" / "excel").exists(), odd)

    # ── 받는 일 ─────────────────────────────────────────────────────────────────────
    w = world()
    w.st["feed"] = [dict(id="j", at=BASE, img=web("a.jpg")), dict(id="p", at=BASE - MIN, img=web("a.png"))]
    w.ask("posts", download_media=True)
    bad = []
    for p in (w.save_to / "bluesky" / "tgt" / "media").rglob("*"):
        if p.is_file():
            pid = p.stem.rpartition("(")[2].rstrip(")")
            when = {"j": BASE, "p": BASE - MIN}[pid] / 1000
            link = C.source_url(p).encode()
            if abs(p.stat().st_mtime - when) > 1 or ("/post/" + pid).encode() not in link:
                bad.append((p.parent.name, p.name, p.stat().st_mtime - when, len(link)))
    jpg = next((w.save_to / "bluesky" / "tgt" / "media").rglob("*.jpg")).read_bytes()
    check("파일 — JPG 도 글의 날짜와 받은 곳을 지닌다(EXIF 는 그보다 먼저 쓴다)", not bad and b"Exif\0\0" in jpg and "글 j".encode() in jpg, bad)

    w = world()
    w.st.update(fetch_timeout=1, feed=[dict(id="s", at=BASE, img=web("slow.jpg"))] + w.posts(3, BASE - 60 * MIN))
    t0 = time.time()
    r = w.ask("posts", download_media=True)
    check("파일 — 받다가 멈춘 연결은 끊고 다음 글로 간다(판 전체를 붙잡지 않는다)", r.get("posts") == 4 and "Download failed" in w.logs() and time.time() - t0 < 15
          and not [f for f in w.files() if f.endswith(".part")], (r, round(time.time() - t0, 1)))
    w = world()
    w.st["feed"] = [dict(id="a", at=BASE, img=web("a.jpg"), handle="blocked.example", did="did:b"), dict(id="b", at=BASE - MIN, img=web("a.jpg"))]
    (w.save_to / "bluesky" / "tgt" / "media").mkdir(parents=True)
    (w.save_to / "bluesky" / "tgt" / "media" / "blocked.example").write_text("폴더가 아니라 파일")
    r = w.ask("posts", download_media=True)
    check("파일 — 글 하나의 폴더를 못 만들어도 판은 이어진다 · 그때까지의 장부가 남는다", r.get("status") == "ok" and r.get("media") == 1 and w.book("posts") == {"a", "b"} and r.get("whole") is False, r)
    s, w = Socks(), world()
    w.st.update(profile={"avatar": web("me.jpg")}, feed=[dict(id="a", at=BASE, img=web("a.jpg")), dict(id="v", at=BASE - MIN, embed=kinds["video"][0])])
    r = w.ask("posts", download_media=True, env={k: s.url for k in ("http_proxy", "https_proxy", "ALL_PROXY")})
    check("프록시 — SOCKS 를 걸어도 그림과 영상을 받는다 · 그 길로만 받는다", r.get("media") == 2 and s.n == 7 and any(f.endswith("tgt_avatar.jpg") for f in w.files("profiles"))
          and len(w.called("ffmpeg")) == 1 and not any("://" in x for x in w.called("ffmpeg")[0]), (r, s.n, w.logs()[-300:]))
    w = world()
    w.st["feed"] = [dict(id="v", at=BASE, embed=clip("live/x.m3u8"))]
    w.ask("posts", download_media=True, env={k: s.url for k in ("http_proxy", "https_proxy", "ALL_PROXY")})
    check("프록시 — SOCKS 를 모르는 ffmpeg 에 바깥 주소를 주지 않는다(이 컴퓨터의 회선으로 새지 않게)", w.called("ffmpeg") == [] and "프록시가 HTTP 가 아니라" in w.logs(), w.called("ffmpeg"))


def ledgers(world, check, web):
    """장부에 무엇이 어떻게 남나 — 저장할 수 없는 글자 · 실패한 저장 · 수식 · 줄의 차례 · 끊긴 판의 명단."""
    import openpyxl
    ALL = ("posts", "replies", "likes", "search", "comments", "followers", "following", "blocks", "mutes", "notifications", "messages")

    def fill(w, texts):
        """목록마다 그 글들이 하나씩 든 줄 — 글이든 이름이든 소개든 남이 지은 것."""
        def post(i, t, **k):
            return dict(id="t%d" % i, at=BASE - i * MIN, text=t, name=t, **k)
        w.st.update(feed=[post(i, t, kind="reply") for i, t in enumerate(texts)] + [dict(id="top", at=BASE - 99 * MIN, n=3)],
                    likes=[post(i, t) for i, t in enumerate(texts)], search=[post(i, t) for i, t in enumerate(texts)], threads={"top": [post(i, t) for i, t in enumerate(texts)]},
                    profile={"display_name": texts[0], "description": texts[-1]}, notifications=[dict(uri="at://n%d" % i, name=t, text=t) for i, t in enumerate(texts)],
                    convos=[dict(id="c%d" % i, members=["aaa.example", "bbb.example"], name=t, text=t) for i, t in enumerate(texts)],
                    **{k: [dict(did="did:%d" % i, handle="aaa%d.example" % i, name=t, desc=t) for i, t in enumerate(texts)] for k in PEOPLE.values()})
        return {"posts": "text", "replies": "text", "likes": "text", "search": "text", "comments": "text", "notifications": "Text", "messages": "Last Message",
                **{a: "Description" for a in PEOPLE}}

    # ── 저장할 수 없는 글자 — 하나가 그 엑셀을 영영 못 쓰게 했다. lxml 이 있고 없고에 따라 터지는 곳이 달라 둘 다 본다 ──
    texts = [BAD, "=1+1", "#N/A", "-1", "맨 끝"]
    want = ["abc", "=1+1", "#N/A", "-1", "맨 끝"]
    for lxml in ("True", "False"):
        w = world()
        cols = fill(w, texts)
        bad = []
        for a in ALL:
            r = w.ask(a, env={"OPENPYXL_LXML": lxml})
            got = [x[cols[a]] for x in w.rows(a)]
            if got[:len(want)] != want or r.get("status") != "ok" or "ledger_error" in r or "Excel saved" not in w.logs():
                bad.append((a, r, got))
        check("장부 — 제어 문자 · U+FFFF · 짝 없는 서로게이트가 든 글도 종류마다 저장된다(lxml %s)" % ("있음" if lxml == "True" else "없음"), not bad, bad)
    prof = {x["Item"]: x["Value"] for x in w.rows("profile")} if w.ask("profile").get("status") == "ok" else {}
    check("장부 — 프로필도 · '=' 로 시작하는 글과 '#N/A' 는 글자다(수식이나 오류 값이 아니다)", prof.get("Display Name") == "abc" and prof.get("Description") == "맨 끝" and prof.get("Posts") == "1", prof)
    w.st["profile"] = {"display_name": "=LOVE", "description": "#N/A"}
    w.ask("profile")
    prof = {x["Item"]: x["Value"] for x in w.rows("profile")}
    check("장부 — 프로필의 이름이 '=LOVE' 여도 글자다", (prof.get("Display Name"), prof.get("Description")) == ("=LOVE", "#N/A"), prof)
    w = world()
    w.st["feed"] = [dict(id="emoji", at=BASE, text="😀" * 20000), dict(id="long", at=BASE - MIN, text="가" * 40000)]
    r = w.ask("posts")
    size = {x["uri"].split("/")[-1]: len((x["text"] or "").encode("utf-16-le")) // 2 for x in w.rows("posts")}
    check("장부 — 한 칸에 들어가지 않는 글은 엑셀이 받는 데까지(그림 글자는 두 자로 센다)", size == {"emoji": 32766, "long": 32767}, (size, r))

    # 옛 장부의 수식 칸 — 다시 읽어 쓸 때 글로 돌아온다. 작성 시각이 빈 줄이 있어도 줄을 세운다
    w = world()
    w.st["feed"] = [dict(id="new", at=BASE, lang="ja", text="=IMPORTANT")]
    head = ["type", "uri", "post_url", "text", "language", "created_at", "author_handle", "author_name", "likes", "reposts", "replies", "has_media", "media_count", "media_urls",
            "repost_time", "나의 메모"]
    wb = openpyxl.Workbook()
    wb.active.append(head)
    for i, (t, lang, when) in enumerate([("=HYPERLINK(\"x\")", "zz", "2025/12/01 00:00:00"), ("때 없음", "aa", None), ("=SUM(1", "ko", "2025/12/02 00:00:00")]):
        wb.active.append(["Post", "at://did:tgt/app.bsky.feed.post/o%d" % i, "", t, lang, when, "tgt.bsky.social", "대상", 1, 0, 0, "No", 0, "", "", "메모%d" % i])
    w.excel.mkdir(parents=True)
    wb.save(w.path("posts"))
    r = w.ask("posts")
    rows = w.rows("posts")
    check("장부 — 옛 엑셀의 수식 칸은 글로 돌아온다 · 옛 줄과 내가 더한 열은 그대로", [(x["text"], x["나의 메모"]) for x in rows]
          == [("=IMPORTANT", None), ("=SUM(1", "메모2"), ("=HYPERLINK(\"x\")", "메모0"), ("때 없음", "메모1")], (r, rows))
    check("장부 — 새 글이 맨 위다(언어 순이 아니다) · 작성 시각이 빈 줄은 맨 아래", [x["uri"].split("/")[-1] for x in rows] == ["new", "o2", "o0", "o1"], [x["uri"] for x in rows])
    order = {}
    langs = ["ja", "en", "zz", "ko", "aa"]
    w = world()
    items = [dict(id="s%d" % i, at=BASE - i * MIN, lang=lang, text=t, n=1) for i, (lang, t) in enumerate(zip(langs, "다나하가라"))]
    w.st.update(feed=items, likes=items[2:] + items[:2], search=items[3:] + items[:3], threads={"s4": items[1:3], "s0": items[3:4] + items[:1]},
                notifications=[dict(uri="at://n%d" % i, name=t) for i, t in enumerate("다나하가라")], blocks=[dict(p, avatar=a) for p, a in zip(w.people(5), "cbeda")])
    for a in ("posts", "replies", "likes", "search", "comments"):
        w.feed_of(a)
        w.ask(a)
        order[a] = [x["uri"].split("/")[-1] for x in w.rows(a)]
    check("장부 — 답글 · 좋아요 · 검색 · 댓글도 새 글부터", not broken(order, lambda v: v == sorted(v) and len(v) >= 4), order)
    w.ask("notifications")
    w.ask("blocks")
    check("장부 — 작성 시각이 없는 명단은 받은 차례 그대로", [x["Author Name"] for x in w.rows("notifications")] == list("다나하가라") and [x["DID"] for x in w.rows("blocks")]
          == ["did:f%d" % i for i in range(1, 6)], (w.rows("notifications")[:2], w.rows("blocks")[:2]))

    # ── 저장이 실패하면 — 실패라고 말하고, 옛 엑셀은 그대로, 적은 글 파일을 알려 준다 ──────────────────
    w, bad = world(), []
    fill(w, ["가", "나", "다"])
    for a in ALL:
        w.ask(a)
    fill(w, ["라", "마", "바"])
    for k in ("feed", "likes", "search"):
        w.st[k] = [dict(x, id="n" + x["id"]) for x in w.st[k]]
    w.st["threads"] = {"ntop": [dict(x, id="n" + x["id"]) for x in w.st["threads"]["top"]]}
    was = w.mark("bs_likes_top_m0")
    for a in ALL:
        old = w.raw(a)
        w.st["no_space"] = {"file": w.path(a).name}
        r = w.ask(a, stop_after_known=0)
        txt = w.path(a).with_suffix(".txt")
        why = "%s: 디스크에 빈 자리가 없습니다" % w.path(a).name
        if (r.get("ledger_error") != why or "Excel saved" in w.logs() or "Complete!" in w.logs() or txt.name not in w.logs() or not txt.is_file() or "라" not in txt.read_text(encoding="utf-8")
                or not old or w.raw(a) != old or list(w.path(a).parent.glob("*.part")) or r.get("whole") or r.get("status") != "ok"):
            bad.append((a, r, w.logs()[-300:]))
    check("장부 — 저장하지 못하면 종류마다 그렇게 말한다(ledger_error · 'Excel saved' 없음 · 글 파일의 이름 · 옛 엑셀 그대로 · 조각 없음)", not bad, bad)
    check("장부 — 저장하지 못한 판은 걸음 표시를 하나도 적지 않는다(좋아요의 윗부분 표시는 앞의 것 그대로 — 옛 엑셀에 맞는 말이다)", w.marks() == ["bs_likes_top_m0"]
          and w.mark("bs_likes_top_m0") == was, w.marks())
    old = w.raw("profile")
    w.st["no_space"] = {"file": "tgt_profile"}
    w.st["profile"] = {"display_name": "새 이름"}
    r, r2 = w.ask("profile"), w.ask("posts", stop_after_known=0)
    check("장부 — 프로필을 저장하지 못한 것도 알린다(글을 받는 판에서도)", all("tgt_profile.xlsx" in str(x.get("ledger_error")) for x in (r, r2)) and w.raw("profile") == old
          and "Profile saved" not in w.logs(), (r, r2))
    del w.st["no_space"]
    r = w.ask("posts", stop_after_known=0)
    check("장부 — 다음 판이 저장하면 ledger_error 가 없다", "ledger_error" not in r and r.get("whole") is True and {"nt0", "t0"} <= w.book("posts"), r)

    # 1000개를 넘는 판 — 중간 저장은 되고 마지막 저장에서 디스크가 찼다
    for action, kind, src in (("posts", "bs_posts_m0_p1_r1", "feed"), ("replies", "bs_replies_m0", "feed"), ("likes", "bs_likes_m0", "likes")):
        w = world()
        w.st.update({"page": 100, src: w.posts(1100, BASE, step=MIN, kind="reply")}, no_space={"file": "tgt_" + action, "from": 2})
        r = w.ask(action)
        half, marks = len(w.book(action)), w.marks()
        del w.st["no_space"]
        r2 = w.ask(action)
        check("장부 — %s: 마지막 저장이 실패하면 표시를 적지 않아, 다음 판이 빠진 줄을 채운다" % action, half == 1000 and marks == [] and r.get("whole") is False and "ledger_error" in r
              and len(w.book(action)) == 1100 and w.marks()[:1] == [kind], (r, half, marks, r2, w.marks()))
    w = world()
    w.st.update({"page": 100, "feed": w.posts(1100, BASE, step=MIN)}, no_space={"file": "tgt_posts", "to": 1})
    r = w.ask("posts")
    check("장부 — 중간 저장이 실패했어도 마지막에 저장되면 실패가 아니다 · 그때 적은 글 파일은 치운다", "ledger_error" not in r and r.get("whole") is True and len(w.book("posts")) == 1100
          and not list(w.excel.glob("*.txt")), (r, sorted(p.name for p in w.excel.iterdir())))

    # ── 읽을 수 없는 옛 엑셀 ─────────────────────────────────────────────────────────
    w = world()
    w.excel.mkdir(parents=True)
    w.path("posts").write_bytes(b"PK not a workbook")
    w.path("followers").write_bytes(b"PK not a workbook")
    w.st.update(feed=w.posts(3, BASE), followers=w.people(30), fail_followers={"page": 2, "msg": "429"})
    r = w.ask("posts")
    kept = [p for p in w.excel.glob("*") if ".unreadable_" in p.name]
    check("장부 — 읽을 수 없는 옛 엑셀은 옆에 남기고, 그 판은 '다 받아 두었다' 고 적지 않는다", len(kept) == 1 and kept[0].read_bytes() == b"PK not a workbook" and len(w.book("posts")) == 3
          and w.marks() == [], (r, [p.name for p in kept], w.marks()))
    r = w.ask("followers")
    check("명단 — 읽을 수 없는 옛 명단을, 일부만 받은 명단으로 덮지 않는다", w.raw("followers") == b"PK not a workbook" and "tgt_followers.xlsx" in str(r.get("ledger_error"))
          and (w.excel / "tgt_followers.txt").is_file(), r)
    del w.st["fail_followers"]
    r = w.ask("followers")
    check("명단 — 끝까지 받은 판은 새로 쓴다", len(w.rows("followers")) == 30 and "ledger_error" not in r, r)

    # ── 매번 새로 쓰는 명단 — 끊긴 판이 온전한 명단을 일부로 덮지 않는다 ─────────────────────────────
    lists = {**{a: (src, "DID") for a, src in PEOPLE.items()}, "notifications": ("notifications", "URI"), "messages": ("convos", "Convo ID")}

    def listed(w, src, n, head):
        return w.people(n, head) if src in PEOPLE.values() else [dict(uri="at://%s%d" % (head, i + 1)) for i in range(n)] if src == "notifications" \
            else [dict(id="%s%d" % (head, i + 1), members=["aaa.example"]) for i in range(n)]
    key = {"notifications": "uri", "convos": "id"}
    cuts = {"요청 제한": ({"page": 2, "msg": "429"}, {}), "오류": ({"from": 2, "code": 500, "msg": "x"}, {}), "최대 수": (None, {"max_count": 4}), "중지": (None, {})}
    bad = []
    for a, (src, col) in lists.items():
        w = world()
        w.st[src] = listed(w, src, 25, "f")
        w.ask(a)
        first = {x[col] for x in w.rows(a)}
        for name, (fail, more) in cuts.items():
            w.st[src] = listed(w, src, 2, "n") + w.st[src][3:]           # 새 사람 둘 · 셋은 떠났다
            w.st.pop("quit_%s_page" % src, None)
            if fail:
                w.st["fail_" + src] = fail
            if name == "중지":
                w.st["quit_%s_page" % src] = 1
            r = w.ask(a, **more)
            w.st.pop("fail_" + src, None)
            now = [x[col] for x in w.rows(a)]
            if not first <= set(now) or len(now) != len(set(now)) or not {x[key.get(src, "did")] for x in w.st[src][:2]} <= set(now) or "ledger_error" in r:
                bad.append((a, name, r, len(first), len(now)))
        w.st.pop("quit_%s_page" % src, None)
        r = w.ask(a)
        now = {x[col] for x in w.rows(a)}
        if now != {x[key.get(src, "did")] for x in w.st[src]}:
            bad.append((a, "끝까지", r, len(now), len(w.st[src])))
    check("명단 — 끊긴 판(제한 · 오류 · 최대 수 · 중지)은 보지 못한 줄을 옛 명단에서 지킨다 · 끝까지 받은 판은 떠난 사람을 뺀다", not bad, bad)
    w = world()
    w.st["followers"] = [dict(p, name="옛 이름") for p in w.people(12)]
    w.ask("followers")
    w.st["followers"] = [dict(did="", handle="nodid.example", name="did 없음"), dict(did="did:f1", handle="moved.example", name="새 이름")] + w.st["followers"][1:]
    w.st["fail_followers"] = {"page": 2, "msg": "429"}
    r = w.ask("followers")
    rows = {x["DID"] or x["Handle"]: x for x in w.rows("followers")}
    check("명단 — 핸들이 바뀐 사람은 DID 로 알아보고 새로 읽은 것이 이긴다", len(w.rows("followers")) == 13 and rows["did:f1"]["Name"] == "새 이름" and rows["did:f12"]["Name"] == "옛 이름"
          and "nodid.example" in rows, (r, len(w.rows("followers"))))


def cuts(world, check, web):
    """판이 왜 끝났는지를 결과가 말하나 — cut(요청 제한) · api_error(오류) · 둘 다 없음(다 봤거나, 스스로 멈췄거나, 사용자가 멈췄다)."""
    # 명령 → 가짜 서버의 목록 이름(댓글은 글마다 대화를 하나씩 묻는다)
    WALKS = {"posts": "feed", "media": "feed", "replies": "feed", "likes": "likes", **PEOPLE, "search": "search", "notifications": "notifications", "messages": "convos",
             "comments": "thread"}
    book = {"media": "posts"}

    def full(n=35):
        w = world()
        posts = w.posts(n, BASE, n=1)
        w.st.update(feed=posts, likes=posts, search=posts, **{src: w.people(n) for src in PEOPLE.values()}, notifications=[dict(uri="at://n%d" % i) for i in range(n)],
                    convos=[dict(id="c%d" % i, members=["aaa.example"]) for i in range(n)], threads={x["id"]: [dict(id="re-" + x["id"], at=x["at"], by=1)] for x in posts})
        return w

    def run(fail=None, **k):
        """모든 명령을 한 번씩 — {명령: (결과, 남은 줄 수)}."""
        w, out = full(), {}
        for a, src in WALKS.items():
            if fail:
                w.st["fail_" + src] = fail
            w.feed_of(a)
            r = w.ask(a, **k)
            out[a] = (r, len(w.rows(book.get(a, a))), "Complete!" in w.logs())
            w.st.pop("fail_" + src, None)
        return w, out
    limit = dict(code=429, error="RateLimitExceeded", msg="Rate Limit Exceeded")
    w, out = run(dict(limit, page=2))
    # 한 쪽 10개(댓글은 글 하나에 하나씩이라 하나)를 받은 뒤 걸렸다
    check("제한 — 어느 종류든 요청 제한으로 끝나면 cut 이 있고, 거기까지는 저장한다", not broken(out, lambda v: v[0].get("status") == "ok" and v[0].get("cut") == "rate_limit"
          and "api_error" not in v[0] and v[1] in (10, 1)), out)
    check("제한 — 그 판을 '다 받았다' 고 하지 않는다(whole · Complete! · 걸음 표시 · 좋아요의 윗부분 표시)", w.marks() == [] and not broken(out, lambda v: not v[0].get("whole") and not v[2]),
          (w.marks(), out))
    w, out = run(dict(limit, page=1))
    check("제한 — 첫 물음부터 막혀도", not broken(out, lambda v: v[0].get("cut") == "rate_limit" and v[1] == 0), out)
    w, out = run(dict(limit, page=2), rl_mode="wait", rl_wait_mins=1)
    check("제한 — '기다리기' 면 기다렸다가 이어서 끝까지 받는다(cut 없음)", not broken(out, lambda v: "cut" not in v[0] and "api_error" not in v[0] and v[1] == 35), out)
    w = full()
    w.st["fail_feed"] = dict(limit, page=0)
    r = w.ask("posts", rl_mode="wait", rl_wait_mins=1)
    check("제한 — 기다릴 만큼 기다려도 막히면 cut", r.get("cut") == "rate_limit" and w.asked() == 21 and "소진" in w.logs(), (r, w.asked()))
    r = w.ask("posts", rl_mode="wait", rl_wait_mins=1, accounts=["me", "second"])
    check("제한 — 계정이 둘이어도 끝없이 기다리지 않는다", r.get("cut") == "rate_limit" and w.asked() == 21, (r, w.asked()))
    w.st["fail_feed"] = dict(limit, page=list(range(2, 60, 2)))
    w.st["feed"] = w.posts(300, BASE)
    r = w.ask("posts", rl_mode="wait", rl_wait_mins=1)
    counts = [x["progress"]["count"] for x in w.out if "progress" in x]
    check("제한 — 사이사이 답을 받으면 몇 번을 기다려도 이어 간다 · 기다리는 동안 화면의 수가 0 으로 떨어지지 않는다", "cut" not in r and len(w.book("posts")) == 300
          and counts == sorted(counts) and w.logs().count("대기 완료") == 29, (r, w.asked()))
    w = full()
    w.st.update(quit_feed_page=2, fail_feed=dict(limit, page=2))
    r = w.ask("posts", rl_mode="wait", rl_wait_mins=1)
    check("제한 — 기다리는 동안 사용자가 멈춘 것은 cut 이 아니다 · 받은 것은 저장했다", "cut" not in r and r.get("whole") is False and len(w.book("posts")) == 10 and "사용자에 의해 중지됨" in w.logs(), r)
    w = full()
    w.st["fail_feed"] = dict(limit, page=2)
    r = w.ask("posts", rl_mode="wait", rl_wait_mins=1, accounts=["me", "second"])
    check("제한 — 계정이 둘이면 다음 계정으로 이어 받는다", "cut" not in r and len(w.book("posts")) == 35 and [x["who"] for x in w.requests()] == ["me", "me", "second", "second", "second"],
          (r, w.requests()))
    w.st["bad_login"] = {"gone": 1}
    r = w.ask("posts", rl_mode="wait", rl_wait_mins=1, accounts=["gone", "second", "third"], stop_after_known=0)
    check("제한 — 로그인하지 못한 계정이 앞에 있어도 남은 계정끼리 차례로 돈다", "cut" not in r and [x["who"] for x in w.requests()] == ["second", "second", "third", "third", "third"],
          (r, w.requests()))
    w.st.update(bad_login={"me": 2}, dids={"second": "did:second"})
    r = w.ask("posts", rl_mode="wait", rl_wait_mins=1, accounts=["second", "me"], then=["likes", "blocks"], stop_after_known=0)
    done = [x for x in w.out if "status" in x and x["status"] != "ready"]
    check("제한 — 다시 로그인하지 못하면 전의 로그인을 그대로 쓴다(뒤의 '좋아요' 가 제 계정을 알아본다) · 앞 명령의 탈이 다음 명령에 남지 않는다", len(done) == 3 and "계정 전환 실패" in w.logs()
          and [x["who"] for x in w.requests() if x["what"] == "feed"] == ["second", "second", "me", "me", "me"] and not any("cut" in x or "api_error" in x or "skipped" in x for x in done)
          and [x.get("count", x.get("posts")) for x in done] == [35, 35, 35], (done, w.logs()[-300:]))
    w.st.pop("bad_login")
    # 자기 명단은 처음부터 끝까지 한 계정의 것이어야 한다
    w.st["fail_blocks"] = dict(limit, page=2)
    r = w.ask("blocks", rl_mode="wait", rl_wait_mins=1, accounts=["me", "second"])
    check("제한 — 차단 목록은 기다린 뒤에도 같은 계정에 묻는다(다른 계정의 목록과 섞지 않는다)", {x["who"] for x in w.requests()} == {"me"} and len(w.rows("blocks")) == 35, (r, w.requests()))

    # ── 제한이 아닌 끝 ───────────────────────────────────────────────────────────────
    w, out = run(max_count=4)
    # media 는 posts 와 같은 장부 — 받아 둔 넷을 지나 새로 넷을 더 받는다
    check("최대 수 — cut 도 오류도 아니다", not broken(out, lambda v: "cut" not in v[0] and "api_error" not in v[0] and v[1] == (8 if v is out["media"] else 4)), out)
    w = full()
    w.ask("posts")
    ends = {"일찍 멈춤": w.ask("posts"), "기간의 시작": w.ask("posts", mode="period", since="2025-12-18", until="2025-12-19"), "확인": w.check("posts", since=BASE - 100 * MIN)}
    w.st["quit_feed_page"] = 1
    ends["중지"] = w.ask("posts")
    check("일찍 멈춤 · 기간의 시작 · 확인 · 사용자의 중지 — cut 도 오류도 아니다", not broken(ends, lambda r: r.get("status") == "ok" and "cut" not in r and "api_error" not in r)
          and ends["일찍 멈춤"].get("stopped_known") == 10 and ends["중지"].get("whole") is False, ends)
    # 서버의 답에는 어느 오류에나 ratelimit-… 머리가 붙는다 — 0.0.71 은 그것까지 오류 글에 담는다
    down = dict(code=502, error="UpstreamFailure", msg="Upstream Failure")
    w, out = run({"from": 2, **down})
    check("오류 — 서버의 탈은 제한이 아니라 api_error 다(종류마다) · 받은 데까지는 저장한다", not broken(out, lambda v: "cut" not in v[0] and "502 UpstreamFailure" in str(v[0].get("api_error"))
          and v[1] in (10, 1)), out)
    w, out = run({"from": 2, "blank": True})
    check("오류 — 시간 초과는 글이 비어 있어도 api_error 에 남는다", not broken(out, lambda v: "시간 초과" in str(v[0].get("api_error"))) and out["posts"][0].get("whole") is False and w.marks() == [], out)
    for name, f in (("서버의 5xx", dict(down, page=2)), ("시간 초과", dict(page=[2, 3], blank=True))):
        w, out = run(f)
        check("오류 — 잠깐의 탈(%s)이면 조금 쉬었다 다시 물어 끝까지 받는다" % name, not broken(out, lambda v: "cut" not in v[0] and "api_error" not in v[0] and v[1] == 35), out)
    w = full()
    w.st.update(quit_feed_page=2, fail_feed={"from": 2, **down})
    r = w.ask("posts")
    check("오류 — 다시 묻기를 기다리는 동안에도 중지가 듣는다", "api_error" not in r and "cut" not in r and w.asked() == 2 and len(w.book("posts")) == 10, (r, w.asked()))
    w.st["fail_followers"] = {"from": 1, "blank": True}
    r = w.ask("followers")
    check("오류 — 처음부터 닿지 않으면 한 번만 더 묻고 알린다(대상마다 1분씩 붙잡지 않게)", "시간 초과" in str(r.get("api_error")) and w.asked() == 2, (r, w.asked()))
    w.st.update(fail_followers=dict(down, page=1), fail_profile=dict(down, page=1))
    w.st.pop("quit_feed_page")
    w.st.pop("fail_feed")
    ends = {a: w.ask(a, stop_after_known=0) for a in ("followers", "posts", "likes")}
    check("오류 — 첫 물음에서 한 번 기침한 것으로는 그 대상을 잃지 않는다(프로필 조회도)", not broken(ends, lambda r: "error" not in r and "api_error" not in r
          and r.get("count", r.get("posts")) == 35), ends)

    # ── 프로필 조회 ─────────────────────────────────────────────────────────────────
    ask = {}
    for name, f in (("제한", dict(limit, page=0)), ("없음", dict(page=0, code=400, error="InvalidRequest", msg="Profile not found")), ("시간", dict(page=0, blank=True))):
        w = full()
        w.st["fail_profile"] = f
        ask[name] = [w.ask(a) for a in ("posts", "likes", "profile")]
    check("프로필 — 제한에 걸린 것은 cut 도 함께", all(r.get("cut") == "rate_limit" and "429" in str(r.get("error")) for r in ask["제한"]), ask["제한"])
    check("프로필 — 없는 계정은 gone, 시간 초과는 오류일 뿐이다", all(r.get("gone") == "deleted" and "Profile not found" in r.get("error", "") and "cut" not in r for r in ask["없음"])
          and all("시간 초과" in str(r.get("error")) and "gone" not in r and "cut" not in r for r in ask["시간"]), (ask["없음"], ask["시간"]))

    # ── 걸음 표시 — 막힌 판이 아무것도 바꾸지 않았으면 그대로 둔다 ─────────────────────────────────
    w = full()
    for a in ("posts", "replies", "likes"):
        w.ask(a)
    first = {m: w.mark(m) for m in w.marks()}
    for f in (dict(limit, page=1), {"from": 1, "blank": True}):
        w.st.update(fail_feed=f, fail_likes=f)
        for a in ("posts", "replies", "likes"):
            w.ask(a)
    w.st["fail_profile"] = f
    w.ask("posts")
    w.ask("likes")
    check("표시 — 첫 물음부터 막힌 판은 지난 표시를 그대로 둔다(다음 판이 까닭 없이 끝까지 보지 않는다)", len(first) == 4 and {m: w.mark(m) for m in w.marks()} == first, (sorted(first), w.marks()))
    for k in ("fail_feed", "fail_likes", "fail_profile"):
        w.st.pop(k)
    w.st["feed"] = w.posts(12, BASE + 90 * MIN, head="n", step=MIN, kind="reply") + w.st["feed"]
    w.st["fail_feed"] = dict(limit, page=2)
    r = w.ask("posts")
    check("표시 — 새것을 조금이라도 받고 끊긴 판은 표시를 지운다(그 아래가 비었다)", r.get("new_count") == 10 and w.marks() == ["bs_likes_m0", "bs_likes_top_m0", "bs_replies_m0"], (r, w.marks()))

    # ── 목록을 걷는 법 ──────────────────────────────────────────────────────────────
    w, out = full(), {}
    for a, src in WALKS.items():
        if a in ("media", "comments"):       # media 는 글과 같은 장부 · 댓글은 목록이 아니라 대화를 묻는다
            continue
        w.st["blank_" + src] = [2, 3]
        w.feed_of(a)
        out[a] = (w.ask(a), len(w.rows(a)))
    check("쪽 — 걸러진 글만 든 빈 쪽이 끼어도 커서가 있으면 그 아래까지 본다", not broken(out, lambda v: v[1] == 35 and "api_error" not in v[0]), out)
    w.st["blank_feed"] = list(range(1, 400))
    w.st["feed"] = w.posts(35, BASE + 900 * MIN, head="z")
    r = w.ask("posts")
    check("쪽 — 빈 쪽만 끝없이 오면 그만두고 그렇게 말한다", "빈 쪽만" in str(r.get("api_error")) and r.get("whole") is False and w.asked() == 50, (r, w.asked()))
    w.st["blank_likes"] = list(range(3, 400))
    r = w.ask("likes", stop_after_known=0)
    check("쪽 — 좋아요는 끝에서 빈 쪽이 셋 이어지면 끝으로 본다", "api_error" not in r and r.get("whole") is True and r.get("count") == 20 and w.asked() == 5, (r, w.asked()))
    shapes = {}
    for a in ("posts", "replies", "likes", "comments"):
        w = full()
        w.st["shape"] = "timeline"
        shapes[a] = w.ask(a)
    check("모양 — 목록을 읽을 수 없는 모양이면 api_error 로 말한다('0개 · 완료' 가 아니다)", not broken(shapes, lambda r: "모양이 바뀌어" in str(r.get("api_error"))), shapes)

    # ── 댓글 ───────────────────────────────────────────────────────────────────────
    w = full(12)
    w.st["fail_thread"] = dict(id="p7", code=500, error="InternalServerError", msg="x")
    r = w.ask("comments")
    check("댓글 — 대화 하나를 못 읽어도 나머지는 받고, 못 읽은 것을 말한다", r.get("count") == 11 and "대화 1개를 읽지 못했습니다" in str(r.get("api_error"))
          and w.book("comments") == {"re-p%d" % i for i in range(1, 13) if i != 7}, (r, w.asked()))
    w.st["fail_thread"] = dict(page=0, code=500, error="InternalServerError", msg="x")
    r = w.ask("comments")
    check("댓글 — 잇따라 다섯을 못 읽으면 그만둔다", r.get("count") == 0 and "대화 5개" in str(r.get("api_error")) and len({x.get("uri") for x in w.requests()}) == 6
          and len(w.rows("comments")) == 11, (r, w.asked()))
    w.st["fail_thread"] = dict(page=2, code=400, error="NotFound", msg="Post not found")
    r = w.ask("comments")
    check("댓글 — 그사이 지워진 글은 오류가 아니다", r.get("count") == 11 and "api_error" not in r, r)
    w.st["fail_feed"] = dict(limit, page=2)
    r = w.ask("comments")
    check("댓글 — 글 목록에서 막히면 대화를 더 묻지 않는다", r.get("cut") == "rate_limit" and {x["what"] for x in w.requests()} == {"feed"}, (r, w.requests()))
    w = world()
    w.st.update(feed=[dict(id="a", at=BASE, n=1), dict(id="b", at=BASE - MIN, n=1), dict(id="a", at=BASE - 2 * MIN, n=1)], threads={"b": [dict(id="other", at=BASE, by=1)]}, deep={"a": 1500})
    r = w.ask("comments")
    rows = w.rows("comments")
    check("댓글 — 천 단이 넘게 이어진 대화도 다 받는다", r.get("count") == 1501 and len(rows) == 1501 and max(x["reply_depth"] for x in rows) == 1499, (r, len(rows), w.err[-200:]))
    check("댓글 — 같은 글이 목록에 두 번 나와도 한 번만 묻는다", [x["uri"].split("/")[-1] for x in w.requests() if x["what"] == "thread"] == ["a", "b"], w.requests())


def likes(world, check, web):
    """좋아요의 [새글확인] — 누른 때가 없어, 지난번에 맨 위부터 이어 본 주소들(top 표시)을 지나면 멈춘다."""
    import openpyxl
    TOP = "bs_likes_top_m0"

    def capped(n, total=200, **k):
        """좋아요가 total 개인 계정을 n 개까지만 받아 둔 세계."""
        w = world()
        w.st.update(page=10, likes=w.posts(total, BASE, head="k", by=1, **k))
        w.ask("likes", max_count=n)
        return w

    def without(w, *gone):
        return [x for x in w.st["likes"] if x["id"] not in gone]

    w = capped(5)
    old = w.st["likes"]
    check("좋아요 — 몇 개만 받은 판은 받은 주소와, 보았지만 받지 않은 주소를 표시에 적는다", [u.split("/")[-1] for u in w.mark(TOP).get("uris", [])] == ["k200", "k199", "k198", "k197", "k196"]
          and [u.split("/")[-1] for u in w.mark(TOP).get("below", [])] == ["k195", "k194", "k193", "k192", "k191"], w.mark(TOP))
    w.st["likes"] = without(w, "k198")
    r = w.check("likes")
    check("좋아요 — 받아 둔 5개에서 하나를 취소해도 그 자리에서 멈춘다(옛 좋아요를 새것으로 받지 않는다)", r.get("new_count") == 0 and r.get("whole") is True and w.asked() == 1
          and w.book("likes") == ids(old[:5]) and w.marks() == [TOP], (r, w.asked(), len(w.book("likes"))))
    w.st["likes"] = w.posts(3, BASE, head="n", by=1) + without(w, "k200", "k197")
    r = w.check("likes")
    check("좋아요 — 그 표시를 물려받은 다음 확인도(새것 셋 · 또 둘을 취소)", r.get("new_count") == 3 and r.get("whole") is True and w.asked() == 1
          and w.book("likes") == ids(old[:5]) | {"n1", "n2", "n3"}, (r, w.asked(), sorted(w.book("likes"))))
    check("좋아요 — 취소한 것은 표시에서 빠지고 새것이 맨 위에 온다", [u.split("/")[-1] for u in w.mark(TOP).get("uris", [])] == ["n3", "n2", "n1", "k199", "k196"], w.mark(TOP))

    out = {}
    for gone in (["k200"], ["k200", "k199", "k198"], ["k%d" % i for i in range(196, 201)]):      # 하나만 받아 두고 그 하나를, 셋 · 다섯을 …
        for n in (1, 5):
            w = capped(n)
            w.st["likes"] = w.posts(1, BASE, head="n", by=1) + without(w, *gone)
            r = w.check("likes")
            out[(n, len(gone))] = (r.get("new_count"), r.get("whole"), w.asked())
    check("좋아요 — 받아 둔 것을 다 취소해도 그 아래에 있던 것을 알아보고 멈춘다(새것 하나만)", not broken(out, lambda v: v == (1, True, 1)), out)

    w = capped(5)
    w.st["likes"] = [x for x in w.st["likes"] if x["id"] == "k193"] + without(w, "k193")
    r = w.check("likes")
    check("좋아요 — 받지 않았던 것을 취소했다 다시 누르면(맨 위로 온다) 새것으로 받는다", r.get("new_count") == 1 and "k193" in w.book("likes") and w.asked() == 1 and r.get("whole") is True, (r, w.asked()))
    w = capped(5)
    w.st["likes"] = [x for x in w.st["likes"] if x["id"] == "k197"] + w.posts(4, BASE, head="n", by=1) + without(w, "k197")
    r = w.check("likes")
    check("좋아요 — 받아 둔 것을 다시 눌러 위로 올라와도, 그 아래의 새것을 건너뛰지 않는다", r.get("new_count") == 4 and {"n1", "n4"} <= w.book("likes") and w.asked() <= 2, (r, w.asked()))

    # 몇 개 없는 목록에서 절반을 다시 눌렀다 — 올라온 둘이 순서대로라, 그 둘만 보면 이미 지나간 것처럼 보인다
    w = capped(0, total=3)
    a, b, c = w.st["likes"]
    w.st["likes"] = [b, c] + w.posts(1, BASE, head="n", by=1) + [a]
    r = w.check("likes")
    check("좋아요 — 셋뿐인 목록에서 둘을 다시 눌러 올렸어도, 그 아래의 새것을 받는다", r.get("new_count") == 1 and "n1" in w.book("likes") and r.get("whole") is True, (r, w.asked()))

    # 엑셀을 지웠다 · 줄 하나를 지웠다 — 표시만 믿으면 '새것 없음' 이고 엑셀은 빈 채로 남는다
    w = capped(5)
    os.remove(w.path("likes"))
    r = w.check("likes")
    check("좋아요 — 엑셀을 지운 뒤의 확인은 표시를 믿지 않고 다시 받는다", len(w.book("likes")) == 200 and r.get("new_count") == 200, r)
    w = capped(5)
    book = openpyxl.load_workbook(w.path("likes"))
    book.active.delete_rows(3)
    book.save(w.path("likes"))
    r = w.check("likes")
    check("좋아요 — 받아 둔 줄 하나가 사라졌으면 그것만 다시 받는다", r.get("new_count") == 1 and w.book("likes") == ids(old[:5]) and w.asked() == 1, (r, w.asked()))

    w = capped(30)
    w.st["likes"] = w.posts(25, BASE, head="n", by=1) + w.st["likes"]
    r = w.check("likes")
    r2 = w.check("likes")
    check("좋아요 — 새것이 여러 쪽이어도 다 받고, 이어진 확인은 한 쪽에서 끝난다", r.get("new_count") == 25 and r.get("whole") is True and len(w.book("likes")) == 55
          and r2.get("new_count") == 0 and w.asked() == 1, (r, r2, w.asked()))

    # 옛 표시 — 주소가 없고 형식 번호도 옛것
    w = capped(5)
    m = w.mark(TOP)
    w.mark(TOP, uris=None, below=None, v=1, rows=5)
    w.st["likes"] = without(w, "k198")
    r = w.check("likes")
    check("좋아요 — 줄 수만 적힌 옛 표시도 통한다(하나를 취소했어도)", r.get("new_count") == 0 and r.get("whole") is True and w.asked() == 1 and w.mark(TOP).get("uris"), (m, r, w.asked()))
    w = capped(5)
    w.mark(TOP, uris=None, below=None, v=1)
    r = w.check("likes")
    check("좋아요 — 아무것도 적히지 않은 표시로는 다섯에서 멈출 수 없다(탈 없이 끝까지 간다)", r.get("status") == "ok" and r.get("whole") is True and len(w.book("likes")) == 200, r)

    # 제한에 걸린 판
    w = world()
    w.st.update(likes=w.posts(60, BASE, head="k", by=1), fail_likes={"page": 3, "msg": "429"})
    r = w.ask("likes")
    a = w.marks()
    del w.st["fail_likes"]
    r2 = w.check("likes")
    check("좋아요 — 보통 판이 제한에 걸리면 '맨 위부터 이어 받았다' 도 적지 않아, 다음 확인이 그 아래를 받는다", r.get("cut") == "rate_limit" and a == [] and r2.get("new_count") == 40
          and len(w.book("likes")) == 60, (r, a, r2))

    # 미디어를 받지 못한 좋아요
    w = world()
    w.st["likes"] = [dict(id="ok", at=BASE, img=web("a.jpg"), by=1)] + w.posts(40, BASE - MIN, head="k", by=1)
    w.st["likes"][7]["img"] = web("none.jpg")
    w.ask("likes", max_count=9, download_media=True)
    n = web.got.count("/none.jpg")
    r = w.check("likes", download_media=True)
    check("좋아요 — 지난번에 미디어를 못 받은 것까지는 내려가 다시 받아 본다", web.got.count("/none.jpg") == n + 1 and r.get("new_count") == 0 and w.asked() == 1, (r, w.asked(), web.got.count("/none.jpg") - n))
    r = w.check("likes", download_media=True)
    check("좋아요 — 같은 것이 또 실패해도 거기서 멈추고, 다 본 것으로 친다", r.get("whole") is True and w.asked() == 1 and w.marks() == ["bs_likes_top_m1"], (r, w.asked(), w.marks()))
    w = world()
    w.st["likes"] = w.posts(80, BASE - MIN, head="k", by=1)
    w.st["likes"][25]["img"] = web("none.jpg")
    w.ask("likes", max_count=40, download_media=True)
    n = web.got.count("/none.jpg")
    r = w.check("likes", download_media=True)
    check("좋아요 — 못 받은 것이 이어진 10개보다 아래에 있어도 거기까지 간다", web.got.count("/none.jpg") == n + 1 and r.get("new_count") == 0 and w.asked() == 3, (r, w.asked()))
    w = world()                    # 그 사이에 확인 하나를 멈췄다 — 못 받은 것의 목록까지 잃으면 영영 다시 받지 않는다(검토 19회차)
    w.st["likes"] = w.posts(80, BASE - MIN, head="k", by=1)
    w.st["likes"][25]["img"] = web("none.jpg")
    w.ask("likes", max_count=40, download_media=True)
    w.st["kill_likes_page"] = 1
    dead = w.check("likes", download_media=True)
    del w.st["kill_likes_page"]
    n = web.got.count("/none.jpg")
    r = w.check("likes", download_media=True)
    check("좋아요 — 확인 하나가 도중에 멈춰도, 다음 확인은 못 받은 것까지 내려가 다시 받아 본다", dead == {"dead": True} and web.got.count("/none.jpg") == n + 1
          and r.get("new_count") == 0 and w.asked() == 3, (dead, r, w.asked(), web.got.count("/none.jpg") - n))


    # 표시는 그 뒤의 판이 새로 적지 못하고 끝나도 남는다 — 잃으면 다음 확인이 옛 좋아요 수백 건을 새것이라고 알린다
    def period(w):
        return w.ask("likes", mode="period", since="2001-01-01", until="2001-01-31", max_count=0)

    def killed(w):
        w.st["kill_likes_page"] = 1
        r = w.check("likes")
        del w.st["kill_likes_page"]
        return r

    def quit_check(w):
        w.st["quit_likes_page"] = 1
        r = w.check("likes")
        del w.st["quit_likes_page"]
        return r

    def limited(w):
        w.st["fail_likes"] = {"page": 1, "msg": "429"}
        r = w.ask("likes")
        del w.st["fail_likes"]
        return r
    out = {}
    for name, between in (("기간 수집", period), ("확인하다 죽음", killed), ("확인하다 중지", quit_check), ("보통 판이 제한에 걸림", limited)):
        w = capped(5)
        r1 = between(w)
        kept = w.marks()
        w.st["likes"] = w.posts(3, BASE, head="n", by=1) + [x for x in w.st["likes"] if not x["id"].startswith("n")]
        r = w.check("likes")
        out[name] = (kept, r.get("new_count"), r.get("whole"), w.asked(), r1)
    check("좋아요 — 몇 개만 받은 뒤의 기간 수집 · 멈춘 확인 · 제한에 걸린 판을 지나도, 다음 확인은 새것 셋만 알린다",
          not broken(out, lambda v: v[0] == [TOP] and v[1:4] == (3, True, 1)), out)


def logins(world, check, web):
    """로그인 나눠 쓰기 — 앱이 앞 판의 로그인을 기억했다 넘겨준다(계정마다 5분에 30번 · 하루 300번의 한도)."""
    w = world()
    w.st["feed"] = w.posts(3, BASE)
    r = w.ask("posts", accounts=["me", "second"])
    kept = w.kept()
    check("로그인 — 비밀번호로 한 로그인을 계정마다 앱에 넘긴다", r.get("status") == "ok" and sorted(w.logins()) == ["me password", "second password"]
          and sorted(kept) == ["me", "second"], (r, w.logins(), sorted(kept)))
    check("로그인 — 넘긴 로그인은 기록(log)에 적지 않는다", not [t for t in kept.values() if t in w.logs() or t in w.err])
    r = w.ask("posts", accounts=["me", "second"], kept=kept)
    check("로그인 — 기억한 로그인을 받으면 비밀번호로 로그인하지 않는다", r.get("status") == "ok" and sorted(w.logins()) == ["me session", "second session"] and not w.kept(),
          (r, w.logins()))
    w.st["dead_session"] = 401
    r = w.ask("posts", accounts=["me"], kept=kept)
    check("로그인 — 기억한 로그인이 만료됐으면 비밀번호로 다시 하고 새것을 넘긴다", r.get("status") == "ok" and w.logins() == ["me session", "me password"] and "me" in w.kept(),
          (r, w.logins()))
    w.st["dead_session"] = 503
    r = w.ask("posts", accounts=["me"], kept=kept)
    check("로그인 — 서버가 바쁜 것이면 비밀번호로 또 두드리지 않는다", w.logins() == ["me session"] and "error" in r, (r, w.logins()))


PARTS = {f.__name__: f for f in (walks, media, ledgers, cuts, likes, logins)}


def main() -> int:
    if subprocess.run([sys.executable, "-c", "import openpyxl"], capture_output=True).returncode:
        if not BUNDLED_PY.exists() or Path(sys.executable).resolve() == BUNDLED_PY.resolve():
            print("openpyxl 이 있는 파이썬이 없습니다 — 빌드한 뒤 다시")
            return 2
        os.execv(BUNDLED_PY, [str(BUNDLED_PY), "-B", *sys.argv])
    ap = argparse.ArgumentParser(description="블루스카이 도우미의 단위 시험")
    ap.add_argument("--only", help="쉼표로 나눈 부분 이름만 — " + " · ".join(PARTS))
    only = ap.parse_args().only
    if only is None:
        # 부분마다 제 프로세스로, 둘씩 나란히 — 오래 걸리는 것부터(하나씩 돌리면 1분 40초)
        with ThreadPoolExecutor(2) as pool:
            jobs = {n: pool.submit(subprocess.run, [sys.executable, "-B", str(HERE / "unit_bluesky.py"), "--only", n], capture_output=True, text=True)
                    for n in ("cuts", "ledgers", "media", "likes", "walks", "logins")}
            done = {n: jobs[n].result() for n in PARTS}
        for r in done.values():
            print((r.stdout + r.stderr).rstrip(), flush=True)
        bad = [n for n, r in done.items() if r.returncode]
        print("통과" if not bad else "실패")
        return 1 if bad else 0
    want = [x.strip() for x in only.split(",") if x.strip()]
    if not want or set(want) - set(PARTS):
        print("그런 부분은 없습니다: %s (있는 것: %s)" % (", ".join(sorted(set(want) - set(PARTS))), " · ".join(PARTS)))
        return 2
    check, web = C.Checks(), Web()
    try:
        for name in want:
            work = C.work_dir("unit_bluesky/" + name)      # 부분마다 제 폴더 — 나란히 돌려도 섞이지 않는다
            shutil.rmtree(work, ignore_errors=True)
            seq = itertools.count(1)
            print("[%s] %s" % (name, PARTS[name].__doc__.splitlines()[0]), flush=True)
            PARTS[name](lambda: World(work / ("w%02d" % next(seq))), check, web)
    finally:
        web.stop()
    return check.summary()


if __name__ == "__main__":
    sys.exit(main())
