#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""가짜 인터넷 — 격리 사본이 바깥 사이트에 거는 https 를 모두 이 맥 안에서 받아 답한다(시험의 부품. 혼자 돌리지 않는다).

    web = FakeWeb(work, answer)                 # answer(요청) → 답
    C.iso_start(*web.args())                    # 사본이 이 시험의 인증서를 믿게(HANISHIKI_TEST_CA — 사본만 듣는다)
    web.curlrc(C.ISO / "home")                  # 앱이 부르는 curl 도
    backend.setProxyProfiles([web.profile("akashi-web")])  → 계정의 프록시로 고른다

앱은 계정에 프록시를 걸면 그 플랫폼의 요청을 모두 그리로 낸다. 그래서 앱의 주소를 하나도 바꾸지 않고 진짜 이름(discord.com …)에 대한 답을 여기서 준다.
★ 왜 이렇게까지 — 수집기의 갈래 대부분(쪽 넘김 · 도중에 끊김 · 막힌 답)은 진짜 사이트에서 뜻대로 일으킬 수 없고, 진짜 계정으로 해 볼 일도 아니다.

answer 가 돌려주는 것
  dict · list          200 JSON
  bytes · str          200 그대로(그림이면 종류를 맞춘다)
  (상태, 몸[, 머리])    그대로
  None                 404
  "drop"               답하지 않고 끊는다
  "hang"               앱이 놓을 때까지 답하지 않는다
"""
from __future__ import annotations

import json
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import proxy_exit as PX  # noqa: E402  (FakeProxy)

HOSTS = ["discord.com", "*.discord.com", "*.discordapp.com", "*.discordapp.net", "tumblr.com", "*.tumblr.com", "*.media.tumblr.com", "pixiv.net", "*.pixiv.net",
         "*.pximg.net", "instagram.com", "*.instagram.com", "*.cdninstagram.com", "*.fbcdn.net", "spin-spin.com", "*.spin-spin.com", "asked.kr", "*.asked.kr",
         "fanbox.cc", "*.fanbox.cc", "x.com", "*.x.com", "bsky.app", "*.bsky.app", "*.google.com", "*.gstatic.com", "www.cloudflare.com", "api.ipify.org",
         "example.com", "*.example.com"]
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d4944415478da63381fc0ff1f0005"
                    "4e022e6cca01370000000049454e44ae426082")      # 1×1 — exiftool 이 CRC 까지 본다
MARKS = ((b"\x89PNG", "image/png"), (b"\xff\xd8", "image/jpeg"), (b"GIF8", "image/gif"), (b"<", "text/html; charset=utf-8"), (b"{", "application/json"),
         (b"[", "application/json"))


class Req:
    """받은 요청 하나"""

    def __init__(self, method: str, target: str, headers: dict, body: bytes):
        u = urlsplit(target)
        self.method, self.path, self.raw_query = method, unquote(u.path), u.query
        self.q = dict(parse_qsl(u.query, keep_blank_values=True))
        self.headers, self.body = headers, body
        self.host = headers.get("host", "").split(":")[0]
        self.at = time.time()
        self.status = 0

    def json(self):
        try:
            return json.loads(self.body or b"null")
        except ValueError:
            return None

    def __repr__(self):
        return "%s %s%s%s → %s" % (self.method, self.host, self.path, "?" + self.raw_query if self.raw_query else "", self.status)


class FakeWeb:
    def __init__(self, work: Path, answer):
        work.mkdir(parents=True, exist_ok=True)
        self.answer = answer
        self.seen: list[Req] = []
        self.errors: list[str] = []           # 답을 만들다 난 파이썬 오류 — 시험의 잘못이므로 끝에 본다
        self.ca, crt, key = self._certs(work)
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ctx.load_cert_chain(str(crt), str(key))
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(64)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._loop, daemon=True).start()
        self.proxy = PX.FakeProxy(("127.0.0.1", self.port))

    # ── 사본에 넘기는 것 ──
    def args(self) -> list:
        return ["--env", "HANISHIKI_TEST_CA=%s" % self.ca]

    def curlrc(self, home: Path) -> None:
        (home / ".curlrc").write_text('cacert = "%s"\n' % self.ca, encoding="utf-8")

    def profile(self, name: str) -> dict:
        return {"provider": "custom", "name": name, "type": "http", "host": "127.0.0.1", "port": self.proxy.port, "user": "", "pass": ""}

    # ── 본 것 ──
    def asked(self, host: str = "", path: str = "", since: float = 0.0) -> list:
        return [r for r in list(self.seen) if host in r.host and path in r.path and r.at >= since]

    def close(self) -> None:
        self.proxy.close()
        self.sock.close()

    # ── 속 ──
    @staticmethod
    def _certs(work: Path):
        """믿을 뿌리(root.pem)와 그것이 서명한 서버 인증서 — 이 시험 폴더에만 있고 며칠이면 끝난다"""
        ca, crt, key = work / "root.pem", work / "site.pem", work / "site.key"
        if ca.exists() and crt.exists() and time.time() - ca.stat().st_mtime < 5 * 86400:
            return ca, crt, key
        # ★ 둘의 이름(CN)이 같으면 OpenSSL 3 은 서버 인증서를 '스스로 서명한 것' 으로 보고 거절한다(애플의 openssl 은 통과시킨다) — 설정을 따로 둔다.
        #   설정에 이름이 적혀 있으면 명령줄의 -subj 를 듣지 않는 판도 있다.
        conf, root = work / "site.cnf", work / "root.cnf"
        root.write_text("[req]\ndistinguished_name = dn\nprompt = no\n[dn]\nCN = akashi test root\n[ca]\nbasicConstraints = critical,CA:TRUE\n"
                        "keyUsage = critical,keyCertSign,cRLSign\nsubjectKeyIdentifier = hash\n", encoding="utf-8")
        conf.write_text("[req]\ndistinguished_name = dn\nprompt = no\n[dn]\nCN = akashi fake web\n[leaf]\nbasicConstraints = CA:FALSE\n"
                        "keyUsage = critical,digitalSignature,keyEncipherment\nextendedKeyUsage = serverAuth\nsubjectKeyIdentifier = hash\nauthorityKeyIdentifier = keyid\n"
                        "subjectAltName = %s\n" % ",".join("DNS:" + h for h in HOSTS), encoding="utf-8")
        tool = "/usr/bin/openssl" if Path("/usr/bin/openssl").exists() else shutil.which("openssl")
        run = lambda *a: subprocess.run([tool, *map(str, a)], check=True, capture_output=True)
        new = ("-newkey", "rsa:2048", "-nodes", "-sha256")
        run("req", "-x509", "-new", *new, "-days", "10", "-config", root, "-extensions", "ca", "-keyout", work / "root.key", "-out", ca)
        run("req", "-new", *new, "-config", conf, "-keyout", key, "-out", work / "site.csr")
        run("x509", "-req", "-in", work / "site.csr", "-CA", ca, "-CAkey", work / "root.key", "-CAcreateserial", "-days", "10", "-sha256",
            "-extfile", conf, "-extensions", "leaf", "-out", crt)
        return ca, crt, key

    def _loop(self) -> None:
        while True:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._one, args=(c,), daemon=True).start()

    def _one(self, c) -> None:
        try:
            c.settimeout(20)
            s = self.ctx.wrap_socket(c, server_side=True)
            s.settimeout(120)
            buf = b""
            while True:                       # 이어 쓰는 연결 하나에서 요청을 차례로
                while b"\r\n\r\n" not in buf:
                    d = s.recv(65536)
                    if not d:
                        return
                    buf += d
                head, buf = buf.split(b"\r\n\r\n", 1)
                lines = head.decode("latin-1").split("\r\n")
                method, target, _ = (lines[0].split(" ") + ["", ""])[:3]
                headers = {k.strip().lower(): v.strip() for k, v in (x.split(":", 1) for x in lines[1:] if ":" in x)}
                n = int(headers.get("content-length") or 0)
                while len(buf) < n:
                    d = s.recv(65536)
                    if not d:
                        return
                    buf += d
                body, buf = buf[:n], buf[n:]
                r = Req(method, target, headers, body)
                self.seen.append(r)
                if not self._reply(s, r):
                    return
        except (OSError, ssl.SSLError, ValueError):
            pass
        finally:
            try:
                c.close()
            except OSError:
                pass

    def _reply(self, s, r: Req) -> bool:
        try:
            a = "ok" if r.host.endswith("ipify.org") else self.answer(r)
        except Exception as e:                # 시험의 답 만들기가 틀렸다 — 앱에는 서버 고장으로 보이고, 시험은 끝에 이것을 말한다
            self.errors.append("%r: %s: %s" % (r, type(e).__name__, e))
            a = (500, "")
        if a == "drop":
            return False
        if a == "hang":
            s.settimeout(None)
            while s.recv(4096):
                pass
            return False
        status, body, more = 200, a, {}
        if isinstance(a, tuple):
            status, body, more = a[0], a[1], (a[2] if len(a) > 2 else {})
        elif a is None:
            status, body = 404, ""
        if isinstance(body, (dict, list)):
            data, kind = json.dumps(body, ensure_ascii=False).encode(), "application/json"
        else:
            data = body.encode() if isinstance(body, str) else body
            kind = next((k for m, k in MARKS if data.startswith(m)), "text/plain; charset=utf-8")
        r.status = status
        out = {"Content-Type": kind, "Content-Length": str(len(data)), "Connection": "keep-alive", **more}
        s.sendall(("HTTP/1.1 %d %s\r\n" % (status, "OK" if status < 400 else "Error") + "".join("%s: %s\r\n" % kv for kv in out.items()) + "\r\n").encode()
                  + (b"" if r.method == "HEAD" else data))
        return True
