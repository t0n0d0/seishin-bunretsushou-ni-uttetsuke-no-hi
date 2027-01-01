#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""앱이 스스로 묻는 수집기들 — 가짜 인터넷(fake_web.py)에 대고: 다 받는가 · 도중에 끊기면 '오류' 인가 · 장부가 줄지 않는가. 격리 사본.

    python3 akashi/tests/collectors.py                   # 모두
    python3 akashi/tests/collectors.py --part discord    # 고른 것만(쉼표로)

트위터 · 블루스카이는 도우미(파이썬)가 받으므로 여기 없다(early_stop · bluesky_check · unit_bluesky).

  discord  디스코드
    1 서버의 '전체' — 채널마다 메시지는 한 번, 고정 메시지는 따로 쪽을 넘겨 모두. 볼 수 없는 채널은 이름을 알리고 판은 '완료'.
      ★ 예전에는 고정 메시지 자리에서 보통 메시지를 또 받고 고정 메시지는 한 번도 받지 않았다
    2 다시 받으면 장부가 늘지도 줄지도 않는다 · 겹친 그림을 다시 받지 않는다
    3 쪽을 넘기다 끊기면 '오류' — 받은 것은 저장하고, 전에 받은 줄도 그대로
    4 고정 메시지의 새 길을 모르는 서버에서는 옛 길로 · 429 는 쉬었다 다시
    5 토큰이 거절되면 '오류' — 색인도 장부도 건드리지 않는다
    6 전에 만든 엑셀이 깨져 있으면 옆 이름으로 옮기고 새로 만든다 · 옮길 수도 없으면 '오류'
    7 그림을 못 받은 까닭마다 · 같은 초의 같은 이름
    8 사라진 사이트의 미리보기는 판을 '오류' 로 만들지 않는다 · 대소문자만 다른 이름 · 긴 이름 · 움직이는 스티커 · _complete 에 빠진 사본
  tumblr · spinspin · asked · pixiv · fanbox
    다 받으면 '완료' · 도중에 끊기거나 읽을 수 없는 답이 오면 '오류' · 어느 쪽이든 전에 받은 줄이 줄지 않는다 · 받아 둔 그림을 또 받지 않는다 · 깨진 장부는 옆으로

네트워크 · 진짜 계정 없음. 모든 자료는 지어낸 것이다. 실패하면 collectors_<갈래>_page.log 를 본다(AKASHI_TEST_DIR).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _common as C  # noqa: E402
import early_stop as T  # noqa: E402  (xlsx_ids · xlsx_rows)
import fake_web as FW  # noqa: E402
import run_flags as RF  # noqa: E402  (Tab · until · now_ms)
import two_windows as W  # noqa: E402  (open_window)

until, now_ms = RF.until, RF.now_ms


class Run:
    """판 하나를 시작 단추로 돌리고 끝까지 기다린 결과"""

    def __init__(self, tab, web, secs: float = 60.0):
        self.tab, self.at = tab, now_ms()
        t0 = time.time()
        self.pressed = tab.press("start")
        until(lambda: tab.over(self.at), secs, 0.2)
        self.took = time.time() - t0
        time.sleep(0.8)                       # 끝 신호 · 기록은 0.3초씩 모아 온다
        st = tab.stat()
        self.over, self.status, self.posts, self.media = tab.overs(self.at), st.get("status"), st.get("posts"), st.get("media")
        self.log, self.reqs = tab.log(self.at), web.asked(since=t0)

    @property
    def ok(self) -> bool:
        """'완료' 로 끝났다 — 수집기가 '완료' 를 말한 뒤 끝 처리가 'Done' 을 한 번 더 적는다"""
        return self.status in ("완료", "Done")

    def said(self, text: str) -> bool:
        return any(text in x for x in self.log)

    def info(self, n: int = 6) -> dict:
        return {"끝": self.over, "상태": self.status, "글": self.posts, "미디어": self.media, "걸린 시간": "%.0f초" % self.took, "요청": len(self.reqs),
                "기록": " | ".join(x[:110] for x in self.log[-n:])}


def feature(p, plat: str, title: str):
    """제 창으로만 열리는 플랫폼 — (그 창, 화면 도우미)"""
    pg = W.open_window(p, plat, title)
    if pg is None:
        raise RuntimeError("%s 창이 열리지 않았다" % title)
    return pg, RF.Tab(pg, plat, main=p)


def account(p, plat: str, acc: dict, web) -> None:
    """그 플랫폼의 계정 하나 — 가짜 인터넷으로 나가는 프록시를 건다. 동시 개수는 '자동'"""
    p.eval("""(function(prof, plat, acc){ backend.setProxyProfiles(JSON.stringify([prof])); onMaxConcurrentChange(0);
                acc.proxy = prof.name; accounts[plat] = [acc]; renderAccounts(plat); platformTargets[plat] = []; renderPlatformTargetList(plat); saveConfig(); return true; })(%s, %s, %s)"""
           % (json.dumps(web.profile("akashi-web")), json.dumps(plat), json.dumps(acc)))


def row_ids(path: Path) -> list:
    """장부의 첫 칸을 줄 차례대로 — 같은 것이 두 줄이면 두 번 나온다(T.xlsx_ids · T.xlsx_rows 는 하나로 뭉친다)"""
    code = ("import openpyxl,sys,json;ws=openpyxl.load_workbook(sys.argv[1],read_only=True).worksheets[0];"
            "print(json.dumps([str(r[0]) for r in ws.iter_rows(min_row=2,max_col=1,values_only=True) if r and r[0] is not None]))")
    return json.loads(subprocess.run([str(T.PY), "-I", "-B", "-c", code, str(path)], capture_output=True, text=True).stdout or "[]")


def walk_marks(folder: Path) -> list:
    """'끝까지 보았다' 는 표시 — 있으면 다음 판이 일찍 멈춘다"""
    return sorted(x.name for x in folder.glob(".hanishiki_walk_*"))


def broken(path: Path) -> bytes:
    """장부를 깨뜨린다(쓰다 끊긴 파일) — 그 내용"""
    cut = path.read_bytes()[:600]
    path.write_bytes(cut)
    return cut


# ── 디스코드 ──────────────────────────────────────────────────────────────
GIF = bytes.fromhex("47494638396101000100800000000000ffffff21f90401000000002c00000000010001000002024401003b")


class Discord:
    """서버 1001: 보통 글 채널 2001(메시지 130 · 고정 60) · 볼 수 없는 채널 2002 · 음성 2003 · 공지 2004(메시지 3)"""
    EPOCH = 1420070400000

    def __init__(self):
        self.users = [{"id": "9%02d" % i, "username": "사람%d" % i, "global_name": "사람 %d" % i, "avatar": None} for i in range(3)]
        base = 1790000000000
        self.msgs = {"2001": [self.msg("2001", base + i * 3600000, i) for i in range(130)], "2004": [self.msg("2004", base + i * 86400000, i) for i in range(3)]}
        self.msgs["2001"][-1]["attachments"] = [{"id": "1", "filename": "image.png", "url": "https://cdn.discordapp.com/attachments/1/image.png", "content_type": "image/png"},
                                                {"id": "2", "filename": "image.png", "url": "https://cdn.discordapp.com/attachments/2/image.png", "content_type": "image/png"}]
        self.msgs["2001"][-2]["content"] = "https://example.com 오늘의 글\n=1+1"
        self.pins = {"2001": self.msgs["2001"][:60], "2004": []}
        self.cut_after = None                 # 이 채널의 메시지는 첫 쪽만 주고 끊는다
        self.old_pins = False                 # 고정 메시지의 새 길을 모르는 서버
        self.limit_once = 0                   # 이만큼 429 로 답한다
        self.refuse = False                   # 토큰이 거절된다
        self.no_files = 0                     # 첨부의 서버가 이 답으로 거절한다
        # 따로 부르는 그림방 2005 — 글 없이 그림만(이름이 모두 image.png). 앞의 둘은 같은 초에 올라왔다
        self.msgs["2005"] = [self.pic(base + ms, i) for i, ms in enumerate((100, 600, 3600000, 7200000, 10800000, 14400000))]
        self.pins["2005"] = []
        # 게시판 2006 — 대소문자만 다른 이름 둘 · 사라진 사이트의 미리보기 · 디스코드가 떠 둔 사본만 남은 미리보기 · 긴 이름 · 움직이는 스티커 둘
        peek = lambda name: [{"type": "article", "url": "https://gone.example.com/" + name, "thumbnail": {"url": "https://gone.example.com/%s.jpg" % name,
                              "proxy_url": "https://images-ext-1.discordapp.net/external/%s.jpg" % name}}]
        file = lambda i, name: {"id": str(i), "filename": name, "content_type": "image/png", "url": "https://cdn.discordapp.com/attachments/6/%d/%s" % (i, "x.png")}
        more = ({"attachments": [file(61, "1.JPG"), file(62, "1.jpg")]}, {"embeds": peek("dead")}, {"embeds": peek("alive")}, {"attachments": [file(63, "가" * 120 + ".png")]},
                {"sticker_items": [{"id": "71", "name": "a", "format_type": 3}, {"id": "72", "name": "b", "format_type": 4}]})
        self.msgs["2006"] = [{**self.msg("2006", base + i * 3600000, i), **x} for i, x in enumerate(more)]
        self.pins["2006"] = []

    def pic(self, ms: int, i: int) -> dict:
        return {**self.msg("2005", ms, i), "content": "", "attachments": [{"id": "5%d" % i, "filename": "image.png", "content_type": "image/png",
                                                                          "url": "https://cdn.discordapp.com/attachments/5/%d/image.png" % i}]}

    def msg(self, ch: str, ms: int, i: int) -> dict:
        return {"id": str(((ms - self.EPOCH) << 22) + int(ch)), "type": 0, "channel_id": ch, "content": "글 %d" % i, "author": self.users[i % 3], "attachments": [], "embeds": [],
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(ms / 1000)) + ".000000+00:00", "edited_timestamp": None}

    def answer(self, r):
        if r.host == "gone.example.com":
            return 404, ""
        if r.host == "images-ext-1.discordapp.net":
            return FW.PNG if "alive" in r.path else (404, "")
        if r.path.startswith("/stickers/"):           # 꼴마다 주소가 다르다 — 로티는 cdn 의 .json, GIF 는 media 의 .gif
            return {("cdn.discordapp.com", "/stickers/71.json"): {"v": "5.5.7", "layers": []}, ("media.discordapp.net", "/stickers/72.gif"): GIF}.get((r.host, r.path), (415, ""))
        if r.host == "cdn.discordapp.com":
            return (self.no_files, "") if self.no_files else FW.PNG
        if r.host != "discord.com" or not r.path.startswith("/api/v10/"):
            return None
        if self.refuse or r.headers.get("authorization") != "akashi-fake-token":
            return 401, {"message": "401: Unauthorized", "code": 0}
        if self.limit_once > 0 and "/messages" in r.path:
            self.limit_once -= 1
            return 429, {"message": "You are being rate limited.", "retry_after": 1.2, "global": False}
        path = r.path[len("/api/v10/"):]
        if path == "guilds/1001":
            return {"id": "1001", "name": "가짜 서버"}
        if path == "guilds/1001/channels":
            return [{"id": "10", "type": 4, "name": "모음", "position": 0}, {"id": "2001", "type": 0, "name": "general", "parent_id": "10", "position": 0},
                    {"id": "2002", "type": 0, "name": "비밀", "parent_id": "10", "position": 1}, {"id": "2003", "type": 2, "name": "음성", "position": 2},
                    {"id": "2004", "type": 5, "name": "공지", "parent_id": "10", "position": 3}]
        m = re.match(r"users/(\d+)$", path)
        if m:
            return {**next(u for u in self.users if u["id"] == m[1]), "banner": None}
        m = re.match(r"channels/(\d+)(/.*)?$", path)
        if not m or m[1] not in ("2001", "2002", "2004", "2005", "2006"):
            return 404, {"message": "Unknown Channel", "code": 10003}
        ch, rest = m[1], m[2] or ""
        if ch == "2002":
            return 403, {"message": "Missing Access", "code": 50001}
        if not rest:
            return {"id": ch, "type": 0, "name": {"2001": "general", "2004": "공지", "2005": "그림방", "2006": "게시판"}[ch], "guild_id": "1001"}
        if rest == "/messages/pins":
            if self.old_pins:
                return 404, {"message": "404: Not Found", "code": 0}
            items = [{"pinned_at": "2026-11-%02dT00:%02d:00.000000+00:00" % (1 + i // 30, i % 30), "message": x} for i, x in enumerate(self.pins[ch])][::-1]
            if r.q.get("before"):
                items = [x for x in items if x["pinned_at"] < r.q["before"]]
            n = min(50, int(r.q.get("limit", 50)))
            return {"items": items[:n], "has_more": len(items) > n}
        if rest == "/pins":
            return self.pins[ch][::-1][:50]
        if rest == "/messages":
            rows = self.msgs[ch][::-1]
            if r.q.get("before"):
                if self.cut_after == ch:
                    return 500, ""
                rows = [x for x in rows if int(x["id"]) < int(r.q["before"])]
            return rows[:min(100, int(r.q.get("limit", 50)))]
        return None


def part_discord(check, p) -> None:
    site = Discord()
    web = FW.FakeWeb(C.work_dir("web"), site.answer)
    save = C.saves() / "discord"
    try:
        tab = RF.Tab(p, "discord")
        p.eval("switchTab('discord'); true")
        account(p, "discord", {"name": "dc", "token": "akashi-fake-token"}, web)
        tab.form(discord_method="api", discord_path=str(save), discord_server="1001", discord_channel="", discord_type="all", discord_media=True, discord_excel=True,
                 discord_profiles=False, discord_count="0")
        time.sleep(0.6)
        server = save / "discord" / "가짜 서버"
        book = lambda ch, kind: server / ch / "excel" / ("%s_%s.xlsx" % (ch.rsplit("_", 1)[0], kind))
        gen, news = "general_2001", "공지_2004"
        ids = lambda rows: {x["id"] for x in rows}
        real = lambda path: {x for x in T.xlsx_ids(path) if x.isdigit()}

        # ── 1 ──
        a = Run(tab, web)
        paths = [r.path.split("/channels/")[-1] for r in a.reqs if "/channels/" in r.path]
        n_msg, n_pin = paths.count("2001/messages"), paths.count("2001/messages/pins")
        check("1 서버의 '전체' — '완료' 로 끝난다", a.pressed and a.over == ["끝"] and a.ok, a.info())
        check("1 메시지 130개는 세 쪽(100 · 30 · 빈 쪽)에 한 번만 · 고정 메시지 60개는 두 쪽", n_msg == 3 and n_pin == 2, {"메시지 물음": n_msg, "고정 물음": n_pin})
        check("1 장부 — 메시지 130 · 고정 60 · 공지 3", real(book(gen, "messages")) == ids(site.msgs["2001"]) and real(book(gen, "pins")) == ids(site.pins["2001"])
              and real(book(news, "messages")) == ids(site.msgs["2004"]),
              [len(real(book(gen, "messages"))), len(real(book(gen, "pins"))), len(real(book(news, "messages")))])
        check("1 화면의 수 — 글 193(메시지 133 + 고정 60)", a.posts == 193, {"글": a.posts, "미디어": a.media})
        check("1 볼 수 없는 채널은 이름을 알리고, 판의 실패로 세지 않는다", a.said("볼 수 없는 채널 1개: #비밀") and not a.said("받지 못한 것이 있습니다"), a.info(12))
        rows = T.xlsx_rows(book(gen, "messages"))
        told = rows.get(site.msgs["2001"][-2]["id"], {}).get("Content")
        check("1 주소와 '=' 이 든 글이 적은 그대로 장부에", told == site.msgs["2001"][-2]["content"], told)
        got = [x for x in (server / gen / "messages").glob("[!.]*") if x.is_file()]
        pics = sorted(x.name for x in got)
        kinds = [json.loads((server / gen / x).read_text(encoding="utf-8")).get("collection_type") for x in ("index.json", "index_pins.json") if (server / gen / x).exists()]
        check("1 고정 메시지의 색인이 메시지의 색인을 덮지 않는다", kinds == ["messages", "pins"], kinds)
        check("1 한 메시지의 같은 이름 그림 둘이 모두 남는다", len(pics) == 2 and all(x.stat().st_size >= len(FW.PNG) for x in got), pics)

        # ── 2 ──
        before = {k: real(book(*k)) for k in ((gen, "messages"), (gen, "pins"), (news, "messages"))}
        b = Run(tab, web)
        check("2 다시 받아도 장부의 글이 그대로다", b.ok and all(real(book(*k)) == v for k, v in before.items()), b.info())
        check("2 받아 둔 그림은 다시 받지 않는다", not [r for r in b.reqs if r.host == "cdn.discordapp.com"], [repr(r) for r in b.reqs if r.host != "discord.com"][:3])

        # ── 3 ──
        site.cut_after = "2001"
        site.msgs["2001"].append(site.msg("2001", 1790000000000 + 200 * 3600000, 200))
        tab.form(discord_channel="2001", discord_type="messages")
        time.sleep(0.5)
        c = Run(tab, web)
        check("3 쪽을 넘기다 끊기면 '오류'", c.over == ["끝"] and c.status == "오류" and c.said("까지 받고 끊겼습니다"), c.info())
        check("3 받은 것은 저장하고 전에 받은 줄도 그대로 — 131", real(book(gen, "messages")) == ids(site.msgs["2001"]), len(real(book(gen, "messages"))))
        site.cut_after = None

        # ── 4 ──
        site.old_pins, site.limit_once = True, 1
        tab.form(discord_channel="2001", discord_type="pins")
        time.sleep(0.5)
        d = Run(tab, web)
        ways = [r.path.rsplit("/", 1)[-1] for r in d.reqs if r.path.endswith("pins")]
        check("4 새 길을 모르는 서버 — 옛 길로 받고 '완료'", d.ok and d.posts == 50 and [r.path for r in d.reqs if r.path.endswith("2001/pins")], {"길": ways, **d.info()})
        check("4 429 는 쉬었다 다시 묻는다", d.said("Rate Limit") and [r.status for r in d.reqs if r.path.endswith("pins")][:2] == [429, 404], [repr(r) for r in d.reqs][-4:])
        check("4 고정 메시지 장부 — 전에 받은 60개가 그대로", real(book(gen, "pins")) == ids(site.pins["2001"]), len(real(book(gen, "pins"))))
        site.old_pins = False

        # ── 5 ──
        site.refuse = True
        index = server / gen / "index.json"
        was = (index.read_bytes(), book(gen, "messages").read_bytes(), sorted(x.name for x in save.rglob("[!.]*")))
        for channel, name in (("", "서버"), ("2001", "채널 하나")):
            tab.form(discord_channel=channel, discord_type="all")
            time.sleep(0.5)
            e = Run(tab, web)
            check("5 토큰이 거절되면 '오류' — 색인 · 장부 · 폴더가 그대로(%s)" % name, e.over == ["끝"] and e.status == "오류"
                  and (index.read_bytes(), book(gen, "messages").read_bytes(), sorted(x.name for x in save.rglob("[!.]*"))) == was, e.info())
        site.refuse = False

        # ── 6 ──
        cut = broken(book(news, "messages"))
        tab.form(discord_channel="2004", discord_type="messages")
        time.sleep(0.5)
        f = Run(tab, web)
        aside = list(book(news, "messages").parent.glob("*읽지 못한 표*.xlsx"))
        check("6 깨진 엑셀은 옆 이름으로 옮기고 새로 만든다", f.ok and len(aside) == 1 and aside[0].read_bytes() == cut
              and real(book(news, "messages")) == ids(site.msgs["2004"]), {"옮긴 것": [x.name for x in aside], **f.info()})
        cut = broken(book(news, "messages"))
        folder = book(news, "messages").parent
        folder.chmod(0o500)
        if os.access(folder, os.W_OK):         # 권한이 없는 디스크(exFAT)에서는 이렇게 막을 수 없다
            print("   (권한을 걸 수 없는 디스크라 '옮길 수 없는 장부' 는 건너뜀)", flush=True)
        else:
            try:
                g = Run(tab, web)
            finally:
                folder.chmod(0o700)
            check("6 옮길 수도 없으면 그 이름에 쓰지 않고 '오류'", g.status == "오류" and book(news, "messages").read_bytes() == cut and g.said("덮어쓰지 않습니다"), g.info())

        # ── 7 ── 그림 — 서버가 모두 거절 · 하나만 거절 · 같은 초의 같은 이름 · 쓸 수 없는 폴더
        room = server / "그림방_2005" / "messages"
        shots = lambda: [x for x in room.glob("[!.]*.png") if x.stat().st_size >= len(FW.PNG)]
        site.no_files = 404
        tab.form(discord_channel="2005", discord_type="messages")
        time.sleep(0.5)
        a = Run(tab, web)
        check("7 그림을 하나도 받지 못한 판은 '오류' — 까닭과 수를 말하고 글은 저장한다", a.status == "오류" and a.said("그림 · 영상 6개를 받지 못했습니다") and a.said("서버가 주지 않음 6")
              and real(book("그림방_2005", "messages")) == ids(site.msgs["2005"]) and not shots(), a.info())
        site.no_files = 0
        a = Run(tab, web)
        check("7 같은 초에 올라온 같은 이름의 그림도 모두 남는다(6)", a.ok and len(shots()) == 6 and a.media == 6, {"그림": sorted(x.name for x in shots())[:3], **a.info()})
        site.no_files = 404
        site.msgs["2005"].append(site.pic(1790000000000 + 30 * 3600000, 6))
        a = Run(tab, web)
        check("7 하나만 거절되면 알리기만 하고 '완료'", a.ok and a.said("그림 · 영상 1개를 받지 못했습니다") and len(shots()) == 6
              and len([r for r in a.reqs if r.host == "cdn.discordapp.com"]) <= 3, a.info())
        site.no_files = 0
        room.chmod(0o500)
        if os.access(room, os.W_OK):
            print("   (권한을 걸 수 없는 디스크라 '쓸 수 없는 폴더' 는 건너뜀)", flush=True)
        else:
            try:
                a = Run(tab, web)
            finally:
                room.chmod(0o700)
            check("7 이 컴퓨터에 쓰지 못하면 하나라도 '오류'", a.status == "오류" and a.said("이 컴퓨터에 쓰지 못함 1"), a.info())
        room.chmod(0o700)

        # ── 8 ── 사라진 미리보기 · 대소문자만 다른 이름 · 긴 이름 · 스티커 · _complete 에 빠진 사본
        tab.form(discord_channel="2006", discord_type="messages")
        time.sleep(0.5)
        a = Run(tab, web)
        wall, whole = server / "게시판_2006" / "messages", server / "게시판_2006" / "_complete"
        names = lambda d: sorted(x.name for x in d.glob("[!.]*") if x.is_file())
        have = names(wall)
        check("8 사라진 사이트의 미리보기는 세어 알리기만 하고 '완료'", a.ok and a.said("링크 미리보기 그림 1개는 받지 못했습니다") and not a.said("그림 · 영상"), a.info(8))
        check("8 대소문자만 다른 이름의 첨부 둘이 모두 남는다(맥의 디스크는 둘을 같은 이름으로 본다)", len([x for x in have if x.lower().endswith(".jpg") and "(1" in x]) == 2
              and len({x.lower() for x in have}) == len(have), have)
        check("8 원래 자리가 주지 않는 미리보기는 디스코드가 떠 둔 사본을 받는다", len([x for x in have if "embed" in x]) == 1, have)
        check("8 이름이 길어도 번호와 확장자가 남는다", [x[-5:] for x in have if "가가" in x] == [").png"] and all(len(x.encode()) <= 255 for x in have), have)
        check("8 움직이는 스티커 — 꼴에 맞는 주소로 묻는다", [x.rpartition(".")[2] for x in have if "sticker" in x] == ["json", "gif"], have)
        lost = names(whole)[:2]
        for x in lost:
            (whole / x).unlink()
        b = Run(tab, web)
        check("8 _complete 에 빠진 사본은 다음 판이 메운다 — 다시 받지 않고", b.ok and len(lost) == 2 and names(whole) == names(wall) == have
              and not [r for r in b.reqs if r.host in ("cdn.discordapp.com", "media.discordapp.net")], {"_complete": names(whole), **b.info()})
        tab.calm()
    finally:
        web.close()
    check("디스코드 — 시험의 답이 모두 제대로 만들어졌다", not web.errors, web.errors[:3])


# ── 텀블러 ────────────────────────────────────────────────────────────────
class Tumblr:
    """블로그 akashi-blog — 글 45개(다섯에 하나는 그림). 열쇠 key-a · key-b"""

    def __init__(self):
        self.posts = [self.post(i) for i in range(45)]
        self.cut_at = None                    # 이만큼 지난 쪽부터 500
        self.limited = ""                     # 이 열쇠는 429
        self.no_pics = False                  # 그림의 서버가 모두 거절한다

    @staticmethod
    def post(i: int) -> dict:
        n, pic = 700000000000000000 + i, i % 5 == 0
        block = {"type": "image", "media": [{"url": "https://64.media.tumblr.com/a%d_1280.png" % i, "width": 1280}]} if pic else {"type": "text", "text": "글 %d" % i}
        return {"id": n, "timestamp": 1790000000 + i * 7200, "date": "", "type": "photo" if pic else "text", "slug": "s%d" % i, "summary": "글 %d" % i, "tags": ["표"],
                "note_count": i, "post_url": "https://akashi-blog.tumblr.com/post/%d" % n, "content": [block], "trail": []}

    def answer(self, r):
        if r.host.endswith("media.tumblr.com") or r.path.endswith("/avatar/512"):
            return (403, "") if self.no_pics and "media." in r.host else FW.PNG
        m = re.match(r"/v2/blog/([^/]+)\.tumblr\.com/(info|posts)(?:/(\w+))?$", r.path)
        if r.host != "api.tumblr.com" or not m:
            return None
        if r.q.get("api_key") not in ("key-a", "key-b"):
            return 401, {"meta": {"status": 401, "msg": "Unauthorized"}}
        if m[1] == "akashi-empty":            # 글이 없는 블로그 — 답에는 프로필 그림의 목록이 들어 있다
            blog = {"name": "akashi-empty", "title": "빈 블로그", "total_posts": 0, "url": "https://akashi-empty.tumblr.com/", "avatar": [{"width": 512, "url": "https://64.media.tumblr.com/me.png"}]}
            return {"response": {"blog": blog, **({} if m[2] == "info" else {"posts": [], "total_posts": 0})}}
        if m[1] != "akashi-blog":
            return 404, {"meta": {"status": 404, "msg": "Not Found"}, "errors": [{"title": "Not Found", "code": 0}]}
        if m[2] == "info":
            return {"response": {"blog": {"name": "akashi-blog", "title": "시험 블로그", "total_posts": len(self.posts), "url": "https://akashi-blog.tumblr.com/", "avatar": []}}}
        if r.q["api_key"] == self.limited:
            return 429, {"meta": {"status": 429, "msg": "Limit Exceeded"}}
        at, n = int(r.q.get("offset", 0)), int(r.q.get("limit", 20))
        if self.cut_at is not None and at >= self.cut_at:
            return 500, ""
        rows = [x for x in self.posts[::-1] if not m[3] or x["type"] == m[3]]
        return {"response": {"blog": {}, "posts": rows[at:at + n], "total_posts": len(rows)}}


def part_tumblr(check, p) -> None:
    site = Tumblr()
    web = FW.FakeWeb(C.work_dir("web"), site.answer)
    save = C.saves() / "tumblr"
    ids = lambda rows: {str(x["id"]) for x in rows}
    try:
        p, tab = feature(p, "tumblr", "Tumblr")
        account(p, "tumblr", {"name": "tb", "apiKey": "key-a"}, web)
        p.eval("accounts.tumblr.push(Object.assign({}, accounts.tumblr[0], { name: 'tb2', apiKey: 'key-b' })); saveConfig(); true")
        tab.form(tumblr_target="akashi-blog", tumblr_path=str(save), tumblr_method="api", tumblr_type="all", tumblr_media=True, tumblr_excel=True, tumblr_exif=False,
                 tumblr_real_capture=False, tumblr_count="0")
        time.sleep(0.6)
        blog = save / "tumblr" / "akashi-blog"
        book = lambda kind="complete": blog / "excel" / ("akashi-blog_%s.xlsx" % kind)
        pics = lambda: sorted(x.name for x in blog.rglob("*_P0).png") if "_complete" not in str(x))

        a = Run(tab, web)
        check("1 블로그 전체 — '완료', 장부에 45", a.over == ["끝"] and a.ok and T.xlsx_ids(book()) == ids(site.posts), a.info())
        check("1 유형마다의 장부 — 사진 9 · 글 36", len(T.xlsx_ids(book("photo"))) == 9 and len(T.xlsx_ids(book("text"))) == 36, [len(T.xlsx_ids(book(k))) for k in ("photo", "text")])
        check("1 그림 9장 · 화면의 수 45 / 9", len(pics()) == 9 and (a.posts, a.media) == (45, 9), {"그림": len(pics()), "글": a.posts, "미디어": a.media})
        check("1 끝까지 본 판은 표시를 남긴다", len(walk_marks(blog)) == 1, walk_marks(blog))
        tab.form(tumblr_target="https://www.tumblr.com/akashi-blog/700000000000000001/s1?source=share")
        time.sleep(0.5)
        a = Run(tab, web)
        check("1 주소를 넣어도 그 블로그다 — 폴더가 늘지 않고 아무것도 또 받지 않는다", a.ok and [x.name for x in (save / "tumblr").iterdir() if x.is_dir()] == ["akashi-blog"]
              and T.xlsx_ids(book()) == ids(site.posts) and not [r for r in a.reqs if "media.tumblr" in r.host], a.info())
        tab.form(tumblr_target="akashi-blog")
        time.sleep(0.5)

        site.posts.append(Tumblr.post(45))
        site.cut_at = 20
        b = Run(tab, web)
        check("2 둘째 쪽에서 끊기면 '오류' — 새 글까지 적고, 전에 받은 줄은 그대로(46)", b.status == "오류" and b.said("글 목록") and T.xlsx_ids(book()) == ids(site.posts), b.info())
        check("2 받아 둔 그림은 다시 받지 않는다(새 그림 하나만)", len([r for r in b.reqs if "media.tumblr" in r.host]) == 1 and len(pics()) == 10, [repr(r) for r in b.reqs if "media" in r.host][:4])
        site.cut_at = None

        site.limited = "key-a"
        c = Run(tab, web)
        check("3 한 열쇠가 막히면(429) 다른 열쇠로 이어서 '완료'", c.ok and c.said("API Key 전환") and {r.q.get("api_key") for r in c.reqs if "/posts" in r.path and r.status == 200} == {"key-b"}, c.info())
        site.limited = ""

        tab.form(tumblr_target="akashi-nobody")
        time.sleep(0.5)
        d = Run(tab, web)
        # 오류가 아니라 '없음' 이다(r58) — 다시 해도 소용없으므로 '오류 난 것만 다시' 에 들지 않게, 까닭만 말하고 조용히 끝난다
        check("4 없는 블로그 — 까닭을 말하고, 오류로 세지 않고, 전에 받은 장부를 건드리지 않는다", d.over == ["끝"] and d.status != "오류" and d.said("없는 블로그")
              and not d.said("수집 완료") and T.xlsx_ids(book()) == ids(site.posts), d.info())
        tab.form(tumblr_target="akashi-blog", tumblr_type="quote")
        time.sleep(0.5)
        e = Run(tab, web)
        check("5 그 유형의 글이 없는 블로그는 실패가 아니다", e.ok and e.said("유형의 글이 없습니다") and T.xlsx_ids(book()) == ids(site.posts), e.info())

        cut = broken(book())
        tab.form(tumblr_type="all")
        time.sleep(0.5)
        f = Run(tab, web)
        aside = list(book().parent.glob("akashi-blog_complete (읽지 못한 표*.xlsx"))
        check("6 깨진 엑셀은 옆 이름으로 옮기고 새로 만든다", f.ok and len(aside) == 1 and aside[0].read_bytes() == cut and T.xlsx_ids(book()) == ids(site.posts), f.info())

        # ── 7 ── 바깥의 영상 · 빈 블로그 · 모두 거절된 그림
        own, out = Tumblr.post(46), Tumblr.post(47)
        own.update(type="video", content=[{"type": "video", "media": {"url": "https://va.media.tumblr.com/own.mp4"}}])
        out.update(type="video", content=[{"type": "video", "provider": "youtube", "url": "https://www.youtube.com/watch?v=akashi"},
                                          {"type": "audio", "provider": "spotify", "url": "https://open.spotify.com/track/akashi"}])
        site.posts += [own, out]
        a = Run(tab, web)
        clips = sorted(x.name for x in blog.rglob("*") if x.suffix in (".mp4", ".mp3") and "_complete" not in str(x))
        check("7 바깥의 영상 · 노래는 주소만 남기고 웹 쪽을 영상인 듯 받지 않는다", a.ok and len(clips) == 1 and sum("주소만 남깁니다" in x for x in a.log) == 2
              and not [r for r in a.reqs if "youtube" in r.host or "spotify" in r.host], {"받은 영상": clips, **a.info()})
        tab.form(tumblr_target="akashi-empty")
        time.sleep(0.5)
        a = Run(tab, web)
        made = [x.name for x in (save / "tumblr" / "akashi-empty").rglob("*.xlsx")]
        check("7 글이 없는 블로그는 '완료' — 없는 글을 장부에 지어내지 않는다", a.over == ["끝"] and a.ok and a.said("이 블로그에는 글이 없습니다") and not a.posts
              and all(not T.xlsx_ids(x) for x in (save / "tumblr" / "akashi-empty").rglob("*.xlsx")), {"엑셀": made, **a.info()})
        site.no_pics = True
        tab.form(tumblr_target="akashi-blog", tumblr_path=str(save / "둘째"))
        time.sleep(0.5)
        a = Run(tab, web)
        again = save / "둘째" / "tumblr" / "akashi-blog"
        check("7 그림을 하나도 받지 못한 판은 '오류' — 글은 저장한다", a.status == "오류" and a.said("서버가 주지 않음") and T.xlsx_ids(again / "excel" / "akashi-blog_complete.xlsx") == ids(site.posts), a.info())
        check("7 그런 판은 '끝까지 보았다' 는 표시를 남기지 않는다(다음 판이 일찍 멈추면 그 그림들을 영영 받지 않는다)", not walk_marks(again), walk_marks(again))
        site.no_pics = False
        a = Run(tab, web)
        check("7 다음 판이 그 그림들을 채운다(10)", a.ok and len([x for x in again.rglob("*_P0).png") if "_complete" not in str(x)]) == 10, a.info())
        tab.calm()
    finally:
        web.close()
    check("텀블러 — 시험의 답이 모두 제대로 만들어졌다", not web.errors, web.errors[:3])


# ── SpinSpin ──────────────────────────────────────────────────────────────
class SpinSpin:
    """상자 box1(akashi) — 답장이 달린 편지 25통, 열 통씩"""

    def __init__(self):
        self.letters = [self.letter(i) for i in range(25)]
        self.mode = ""                        # cut = 둘째 쪽부터 500 · blur = 점검 쪽(HTML) · loop = 끝 쪽을 되풀이 · no = 둘째 쪽을 200 으로 거절

    @staticmethod
    def letter(i: int) -> dict:
        return {"_id": "letter%06d" % i, "text": "물음 %d<br>둘째 줄" % i, "image": "https://cdn.spin-spin.com/q%d.png" % i if i % 5 == 0 else "",
                "reply": [{"_id": "r%d" % i, "text": "답 %d" % i, "imageList": ["https://cdn.spin-spin.com/r%d.png" % i] if i % 10 == 0 else [],
                           "createdAt": "2026-11-%02dT01:02:03.000Z" % (1 + i)}]}

    def answer(self, r):
        if r.host == "cdn.spin-spin.com":
            return FW.PNG
        if r.host == "spin-spin.com":         # 편지마다의 쪽(captures/)
            return "<html><body>q</body></html>"
        if r.host != "web-api.spin-spin.com":
            return None
        if self.mode == "blur":
            return "<html>점검 중</html>"
        if r.path.endswith("/getBoxInfo"):
            return {"success": True, "boxInfo": [{"_id": "box1", "nickname": "시험", "boxName": "시험 상자", "profileImg": "", "backImage": ""}] if r.q.get("handle") == "akashi" else []}
        if r.path.endswith("/getRepliedLetters"):
            n = int(r.q.get("page", 0))
            if n and self.mode == "cut":
                return 500, ""
            if n and self.mode == "no":
                return {"success": False, "message": "점검 중입니다"}
            rows = self.letters[::-1]
            if self.mode == "loop":
                return {"success": True, "replyInfo": rows[min(n, 2) * 10:min(n, 2) * 10 + 10], "isLast": False}
            return {"success": True, "replyInfo": rows[n * 10:n * 10 + 10], "isLast": (n + 1) * 10 >= len(rows)}
        return None


def part_spinspin(check, p) -> None:
    site = SpinSpin()
    web = FW.FakeWeb(C.work_dir("web"), site.answer)
    save = C.saves() / "spinspin"
    ids = lambda: {x["_id"] for x in site.letters}
    try:
        p, tab = feature(p, "spinspin", "SpinSpin")
        account(p, "spinspin", {"name": "ss", "cookie": "akashi=1"}, web)
        tab.form(spinspin_target="akashi", spinspin_path=str(save), spinspin_method="api", spinspin_media=True, spinspin_excel=True, spinspin_exif=False, spinspin_real_capture=False)
        time.sleep(0.6)
        box = save / "spinspin" / "akashi"
        book, raw = box / "excel" / "akashi_replies.xlsx", box / "replies_raw.json"
        kept = lambda: {x["_id"] for x in json.loads(raw.read_text(encoding="utf-8"))}

        a = Run(tab, web)
        rows = T.xlsx_rows(book)
        check("1 편지 25통 — '완료', 장부와 원본 목록에 모두", a.over == ["끝"] and a.ok and set(rows) == ids() and kept() == ids(), a.info())
        check("1 그림 — 편지의 것 5 · 답의 것 3, 화면의 수 25 / 8", (a.posts, a.media) == (25, 8), {"글": a.posts, "미디어": a.media})
        check("1 줄바꿈이 든 물음이 그대로", rows.get("letter000003", {}).get("letter_text") == "물음 3\n둘째 줄", rows.get("letter000003"))

        site.letters.append(SpinSpin.letter(25))
        site.mode = "cut"
        b = Run(tab, web)
        check("2 둘째 쪽에서 끊기면 '오류' — 새 편지까지 적고 전에 받은 것은 그대로(26)", b.status == "오류" and set(T.xlsx_rows(book)) == ids() and kept() == ids(), b.info())
        site.mode = "blur"
        was = (book.read_bytes(), raw.read_bytes())
        c = Run(tab, web)
        check("3 점검 쪽이 오면 '오류' — 아무것도 건드리지 않는다", c.status == "오류" and (book.read_bytes(), raw.read_bytes()) == was, c.info())
        site.mode = ""

        cut, half = broken(book), raw.read_bytes()[:200]
        raw.write_bytes(half)
        d = Run(tab, web)
        aside = list(book.parent.glob("*읽지 못한 표*.xlsx"))
        check("4 깨진 엑셀은 옆 이름으로 옮기고 새로 만든다", d.ok and len(aside) == 1 and aside[0].read_bytes() == cut and set(T.xlsx_rows(book)) == ids(), d.info())
        old = [x for x in box.glob("replies_raw*") if x != raw]
        check("4 깨진 원본 목록도", len(old) == 1 and old[0].read_bytes() == half and kept() == ids(), [x.name for x in old])
        site.mode = "loop"
        e = Run(tab, web)
        pages = len([r for r in e.reqs if r.path.endswith("/getRepliedLetters")])
        check("5 끝을 말하지 않고 같은 쪽을 되풀이해도 끝난다 — 같은 편지를 두 번 세지 않는다", e.ok and pages == 4 and e.posts == 26 and set(T.xlsx_rows(book)) == ids(), {"쪽": pages, **e.info()})
        site.mode = "no"
        e = Run(tab, web)
        check("5 200 으로 거절한 쪽은 '편지가 없다' 가 아니라 '오류' — 받은 것은 그대로", e.status == "오류" and e.said("점검 중입니다") and set(T.xlsx_rows(book)) == ids() and kept() == ids(), e.info())
        site.mode = ""
        tab.calm()
    finally:
        web.close()
    check("SpinSpin — 시험의 답이 모두 제대로 만들어졌다", not web.errors, web.errors[:3])


# ── Asked ─────────────────────────────────────────────────────────────────
class Asked:
    """asked.kr/akashi — 쪽 안의 __NUXT__ 에 글 12개"""

    def __init__(self):
        self.posts = [self.post(i) for i in range(12)]
        self.mode = ""                        # bare = 글 목록이 없는 쪽 · wall = Cloudflare · down = 500 · api = 글은 API 로만(?page= 를 모른다) · half = 그 둘째 쪽이 500

    @staticmethod
    def post(i: int) -> dict:
        return {"id": "a%03d" % i, "question": "물음 %d" % i, "answer": "답 %d" % i, "askerName": "익명", "createdAt": "2026-11-%02d" % (1 + i), "likes": i,
                "images": ["https://cdn.asked.kr/p%d.png" % i] if i % 4 == 0 else []}

    def answer(self, r):
        if r.host == "cdn.asked.kr":
            return FW.PNG
        if r.host == "asked.kr" and r.path == "/api/user/akashi/answers" and self.mode in ("api", "half"):
            return (500, "") if self.mode == "half" and r.q.get("page") else {"answers": self.posts[::-1]}
        if r.host != "asked.kr" or r.path != "/akashi":
            return None
        if self.mode == "down":
            return 500, ""
        if self.mode == "wall":
            return "<html><title>Just a moment...</title></html>"
        if self.mode in ("bare", "api", "half"):
            return "<html><body>새 모양</body></html>"
        state = {"state": {"user": {"nickname": "시험", "username": "akashi", "bio": "소개", "avatar": "https://cdn.asked.kr/me.png"}, "answers": self.posts[::-1]}}
        return "<html><body><script>window.__NUXT__=%s;</script></body></html>" % json.dumps(state, ensure_ascii=False)


def part_asked(check, p) -> None:
    site = Asked()
    web = FW.FakeWeb(C.work_dir("web"), site.answer)
    save = C.saves() / "asked"
    try:
        p, tab = feature(p, "asked", "Asked")
        account(p, "asked", {"name": "as", "cookie": "akashi=1"}, web)
        tab.form(asked_target="akashi", asked_path=str(save), asked_method="api", asked_media=True, asked_excel=True, asked_exif=False, asked_real_capture=False)
        time.sleep(0.6)
        me = save / "asked" / "akashi"
        books = [me / "excel" / ("akashi_%s.xlsx" % k) for k in ("posts", "answers")]
        have = lambda: [T.xlsx_ids(b) for b in books]
        pics = lambda: len(list((me / "media").glob("*.png")))

        a = Run(tab, web)
        every = {x["id"] for x in site.posts}
        check("1 글 12개 — '완료', 두 장부에 모두 · 그림 3장", a.over == ["끝"] and a.ok and have() == [every, every] and pics() == 3 and a.posts == 12, {"그림": pics(), **a.info()})
        del site.posts[2:5]
        site.posts.append(Asked.post(12))
        every |= {"a012"}
        b = Run(tab, web)
        check("2 다시 받으면 지워진 글의 줄은 남고 새 글이 더해진다(13) · 같은 그림을 두 벌 받지 않는다(새것 하나)", b.ok and have() == [every, every] and pics() == 4, {"그림": pics(), **b.info()})
        was = [x.read_bytes() for x in books]
        for mode, name in (("bare", "글 목록이 없는 쪽"), ("wall", "Cloudflare"), ("down", "500")):
            site.mode = mode
            c = Run(tab, web)
            check("3 %s — '오류', 장부는 그대로" % name, c.over == ["끝"] and c.status == "오류" and [x.read_bytes() for x in books] == was, c.info())
        # 글을 API 로만 주는 모양 — 쪽 번호를 모르는 곳은 같은 쪽을 되풀이해 준다
        site.posts[0]["answer"] = "첫 줄\r\n둘째 줄"        # 엑셀은 줄바꿈을 \n 하나로 적는다
        site.mode = "api"
        for turn in ("처음", "다시"):
            c = Run(tab, web)
            rows = [[x for x in T.xlsx_rows(b)] for b in books]
            check("3 글을 API 로 주는 모양(%s) — 같은 쪽을 되풀이해도 글마다 한 줄(13)" % turn, c.ok and have() == [every, every] and [len(x) for x in rows] == [13, 13]
                  and len([r for r in c.reqs if r.q.get("page")]) == 1, {"줄": [len(x) for x in rows], **c.info()})
        site.mode = "half"
        c = Run(tab, web)
        check("3 둘째 쪽에서 서버가 고장 나면 '오류' — 장부는 줄지 않는다", c.status == "오류" and c.said("글 목록 2쪽") and have() == [every, every], c.info())
        site.posts[0]["answer"] = "답 0"
        site.mode = ""
        cuts = [broken(x) for x in books]
        d = Run(tab, web)
        aside = sorted((me / "excel").glob("*읽지 못한 표*.xlsx"))
        check("4 깨진 엑셀은 옆 이름으로 옮기고 새로 만든다", d.ok and sorted(x.read_bytes() for x in aside) == sorted(cuts) and have() == [{x["id"] for x in site.posts}] * 2, d.info())
        tab.calm()
    finally:
        web.close()
    check("Asked — 시험의 답이 모두 제대로 만들어졌다", not web.errors, web.errors[:3])


# ── 픽시브 ────────────────────────────────────────────────────────────────
class Pixiv:
    """작가 9001 — 작품 6(하나는 세 쪽짜리 만화) · 소설 1, 북마크한 작품 6(세 개씩 두 쪽)"""

    def __init__(self):
        self.works = list(range(500001, 500007))
        self.marks = list(range(600001, 600007))
        self.novels = [700001]
        self.fail: set = set()                # 이 번호는 500(작품은 쪽 목록에서, 소설은 본문에서)
        self.cut = False                      # 북마크 목록의 둘째 쪽에서 500
        self.refuse = False                   # 작품 목록을 거절한다
        self.denied = False                   # 북마크를 200 으로 거절한다
        self.no_pics = False                  # 그림의 서버가 모두 거절한다
        self.text = "본문"
        self.shift = False                    # 북마크의 쪽을 넘기는 사이에 하나가 늘었다 — 앞 쪽의 마지막이 또 온다
        self.odd = False                      # 북마크를 200 으로, 모르는 꼴로 준다

    def answer(self, r):
        if r.host == "i.pximg.net":
            return (403, "") if self.no_pics else FW.PNG
        if r.host != "www.pixiv.net" or not r.path.startswith("/ajax/"):
            return None
        path, ok = r.path[len("/ajax/"):], lambda b: {"error": False, "message": "", "body": b}
        if path == "user/9001":
            return ok({"userId": "9001", "name": "그림쟁이", "comment": "", "imageBig": "https://i.pximg.net/me.png", "background": None})
        if path == "user/9001/profile/all":
            if self.refuse:
                return 403, {"error": True, "message": "refused", "body": []}
            return ok({"illusts": {str(x): None for x in self.works[:-1]}, "manga": {str(self.works[-1]): None}, "novels": {str(x): None for x in self.novels}})
        if path == "user/9003":               # 올린 것이 없는 계정 — 픽시브는 빈 목록을 [] 로 준다
            return ok({"userId": "9003", "name": "구경꾼", "comment": "", "imageBig": "", "background": None})
        if path == "user/9003/profile/all":
            return ok({"illusts": [], "manga": [], "novels": [], "pickup": []})
        if path == "user/9001/illusts/bookmarks":
            at = int(r.q["offset"])
            if self.denied:
                return {"error": True, "message": "비공개입니다", "body": []}
            if at and self.cut:
                return 500, ""
            if self.odd:
                return ok({"total": len(self.marks), "extraData": {}})
            rows = ([0] if self.shift and at else []) + self.marks[::-1]
            return ok({"works": [{"id": str(x)} for x in rows[at:at + 3]], "total": len(rows)})
        if path == "user/9001/novels/bookmarks":
            return ok({"works": [], "total": 0})
        m = re.match(r"illust/(\d+)(/pages)?$", path)
        if m:
            n, many = int(m[1]), int(m[1]) == self.works[-1]
            if m[2]:
                return (500, "") if n in self.fail else ok([{"urls": {"original": "https://i.pximg.net/img/%d_p%d.png" % (n, i)}} for i in range(3 if many else 1)])
            return ok({"illustId": str(n), "title": "작품 %d" % n, "userId": "9001" if n < 600000 else "9002", "userName": "그림쟁이" if n < 600000 else "남", "illustType": 1 if many else 0,
                       "createDate": "2026-11-%02dT03:04:00+00:00" % (n % 100), "pageCount": 3 if many else 1, "description": "", "tags": {"tags": [{"tag": "표"}]}, "urls": {"original": ""}})
        m = re.match(r"novel/(\d+)$", path)
        if m:
            return (500, "") if int(m[1]) in self.fail else ok({"id": m[1], "title": "소설", "userId": "9001", "userName": "그림쟁이", "content": self.text, "createDate": "2026-11-01T00:00:00+00:00",
                                                               "textEmbeddedImages": {"77": {"novelImageId": "77", "urls": {"original": "https://i.pximg.net/novel/77.png"}}} if "77]" in self.text else None,
                                                               "coverUrl": "", "tags": {"tags": []}})
        return None


def part_pixiv(check, p) -> None:
    site = Pixiv()
    web = FW.FakeWeb(C.work_dir("web"), site.answer)
    save = C.saves() / "pixiv"
    try:
        tab = RF.Tab(p, "pixiv")
        p.eval("switchTab('pixiv'); true")
        account(p, "pixiv", {"name": "px", "sessionId": "akashi-session"}, web)
        tab.form(pixiv_target="9001", pixiv_path=str(save), pixiv_method="api", pixiv_type="user", pixiv_excel=True, pixiv_real_capture=False, pixiv_count="0", pixiv_delay="0.5")
        time.sleep(0.6)
        book, marks = save / "pixiv" / "9001_complete.xlsx", save / "pixiv" / "9001_bookmarks_complete.xlsx"
        ids = lambda rows: {str(x) for x in rows}
        real = lambda path: {x for x in T.xlsx_ids(path) if x.isdigit()}
        pics = lambda: len([x for x in (save / "pixiv").rglob("illusts/*.png")])

        a = Run(tab, web)
        check("1 작가의 작품 6 · 소설 1 — '완료', 장부에 모두 · 그림 8장(만화는 세 쪽)", a.over == ["끝"] and a.ok and real(book) == ids(site.works) and pics() == 8, {"그림": pics(), **a.info()})
        site.works.insert(0, 500007)
        site.fail = {500007}
        b = Run(tab, web)
        check("2 한 작품의 그림만 실패 — 까닭을 적고 장부는 줄지 않는다", b.over == ["끝"] and b.said("페이지 정보 실패: 500007") and real(book) == ids(site.works) and pics() == 8, b.info())
        site.fail = set()
        c = Run(tab, web)
        check("2 다음 판이 그 그림을 받는다 — 장부의 줄은 하나씩뿐", c.ok and pics() == 9 and real(book) == ids(site.works)
              and len([x for x in T.xlsx_rows(book) if x.isdigit()]) == 7, {"그림": pics(), **c.info()})

        tab.form(pixiv_type="bookmarks")
        time.sleep(0.5)
        d = Run(tab, web)
        check("3 북마크 6 — 두 쪽을 넘겨 모두", d.ok and real(marks) == ids(site.marks), d.info())
        site.cut = True
        site.marks.append(600007)
        tab.form(pixiv_type="all")
        time.sleep(0.5)
        e = Run(tab, web)
        check("4 '전체' 에서 북마크 목록이 끊기면 '오류' — 이름을 대고, 받은 것은 저장(새 북마크까지)", e.over == ["끝"] and e.status == "오류" and e.said("북마크") and e.said("받지 못한 것이 있습니다")
              and real(marks) == ids(site.marks) and real(book) == ids(site.works), e.info(10))
        site.cut = False

        site.fail = set(site.novels)
        tab.form(pixiv_type="novels")
        time.sleep(0.5)
        f = Run(tab, web)
        check("5 소설만 — 하나도 받지 못하면 '오류'", f.status == "오류" and f.said("소설(하나도 받지 못함)"), f.info())
        site.fail, site.refuse = set(), True
        was = book.read_bytes()
        tab.form(pixiv_type="user")
        time.sleep(0.5)
        g = Run(tab, web)
        check("6 작품 목록이 거절되면 '오류' — 장부는 그대로", g.over == ["끝"] and g.status == "오류" and book.read_bytes() == was, g.info())
        site.refuse = False
        cut = broken(book)
        h = Run(tab, web)
        aside = list(book.parent.glob("*읽지 못한 표*.xlsx"))
        check("7 깨진 엑셀은 옆 이름으로 옮기고 새로 만든다", h.ok and len(aside) == 1 and aside[0].read_bytes() == cut and real(book) == ids(site.works), h.info())

        # ── 8 ── 잘린 소설 · 고쳐 쓴 소설
        tab.form(pixiv_type="novels")
        time.sleep(0.5)
        book_of = lambda ext: next((x for x in (save / "pixiv").rglob("*소설*.%s" % ext) if "_complete" not in str(x)), None)
        txt, web_page = book_of("txt"), book_of("html")
        if check("8 소설이 글과 쪽으로 저장돼 있다", txt is not None and web_page is not None, [x.name for x in (save / "pixiv").rglob("*소설*")][:4]):
            whole = (txt.read_bytes(), web_page.read_bytes())
            txt.write_bytes(whole[0][:-3])
            web_page.write_bytes(whole[1][:200])
            a = Run(tab, web)
            check("8 쓰다 끊긴 소설은 다음 판이 온전히 채운다", a.ok and (txt.read_bytes(), web_page.read_bytes()) == whole, {"글": txt.stat().st_size, "쪽": web_page.stat().st_size, **a.info()})
            site.text = "고쳐 쓴 글"
            a = Run(tab, web)
            check("8 글쓴이가 고쳐 쓴 소설은 받아 둔 것을 지킨다", a.ok and (txt.read_bytes(), web_page.read_bytes()) == whole, a.info())
            site.text = "본문"
        # ── 9 ── 올린 것이 없는 계정 · 200 으로 거절된 북마크 · 모두 거절된 그림
        tab.form(pixiv_target="9003", pixiv_type="user")
        time.sleep(0.5)
        a = Run(tab, web)
        check("9 올린 것이 없는 계정은 '오류' 가 아니다", a.over == ["끝"] and a.ok and a.said("공개된 작품이 없는 계정입니다"), a.info())
        site.denied, was = True, marks.read_bytes()
        tab.form(pixiv_target="9001", pixiv_type="bookmarks")
        time.sleep(0.5)
        a = Run(tab, web)
        check("9 북마크를 200 으로 거절하면 '오류' — 장부는 그대로", a.status == "오류" and a.said("비공개입니다") and marks.read_bytes() == was, a.info())
        site.denied, site.no_pics = False, True
        tab.form(pixiv_type="user", pixiv_path=str(save / "둘째"))
        time.sleep(0.5)
        a = Run(tab, web)
        check("9 그림을 하나도 받지 못한 판은 '완료' 가 아니다", a.status == "오류" and not [x for x in (save / "둘째").rglob("*.png")], a.info())
        check("9 그런 판은 '끝까지 보았다' 는 표시를 남기지 않는다", not walk_marks(save / "둘째" / "pixiv"), walk_marks(save / "둘째" / "pixiv"))

        # ── 10 ── 소설의 그림이 나중에 왔다 · 작품을 거의 잃은 판 · 쪽을 넘기는 사이에 늘어난 북마크 · 모르는 꼴의 북마크
        third = save / "셋째"
        site.text = "앞\n[uploadedimage:77]\n뒤"
        tab.form(pixiv_type="novels", pixiv_path=str(third))
        time.sleep(0.5)
        a = Run(tab, web)
        novel = next((x for x in third.rglob("*소설*.html") if "_complete" not in str(x)), None)
        first = novel.read_bytes() if novel else b""
        site.no_pics = False
        b = Run(tab, web)
        now = novel.read_bytes() if novel else b""
        check("10 소설의 그림을 받지 못했으면 말하고, 다음 판이 받아 쪽에 넣는다", a.said("의 그림 1개를 받지 못했습니다") and b"</html>" in first and b"data:image/png" not in first
              and b.ok and b"data:image/png;base64," in now and "앞".encode() in now and "뒤".encode() in now, {"처음": len(first), "다음": len(now), **b.info()})
        c = Run(tab, web)
        check("10 다 갖춘 소설은 건드리지 않는다", c.ok and novel is not None and novel.read_bytes() == now and not [r for r in c.reqs if r.host == "i.pximg.net" and "novel" in r.path], c.info())
        site.text, site.fail = "본문", set(site.works[:5])
        tab.form(pixiv_type="user")
        time.sleep(0.5)
        a = Run(tab, web)
        check("10 작품을 거의 받지 못한 판은 '완료' 가 아니다 — 수를 말한다", a.status == "오류" and a.said("작품 · 소설 5개를 받지 못했습니다") and a.said("서버가 잠시 주지 않음 5"), a.info(8))
        site.fail, site.shift = set(), True
        tab.form(pixiv_type="bookmarks")
        time.sleep(0.5)
        a = Run(tab, web)
        rows = [x for x in row_ids(third / "pixiv" / "9001_bookmarks_complete.xlsx") if x.isdigit()]
        check("10 쪽을 넘기는 사이에 북마크가 늘어도 한 작품은 한 줄", a.ok and sorted(rows) == sorted(ids(site.marks)), {"줄": sorted(rows), **a.info()})
        site.shift, site.odd, was = False, True, marks.read_bytes()
        tab.form(pixiv_path=str(save))
        time.sleep(0.5)
        a = Run(tab, web)
        check("10 북마크를 모르는 꼴로 주면 '없음' 이 아니라 '오류' — 장부는 그대로", a.status == "오류" and a.said("다른 꼴로 답했습니다") and marks.read_bytes() == was, a.info())
        site.odd = False
        tab.calm()
    finally:
        web.close()
    check("픽시브 — 시험의 답이 모두 제대로 만들어졌다", not web.errors, web.errors[:3])


# ── 팬박스 ────────────────────────────────────────────────────────────────
class Fanbox:
    """만든이 akashi — 글 8개(넷씩 두 쪽, 하나는 잠겼다). 그림은 curl 이 받는다"""
    PIC = FW.PNG + bytes(400)

    def __init__(self):
        self.posts = [str(800001 + i) for i in range(8)]
        self.locked = {"800004"}
        self.cut = self.refuse = False
        self.broken: set = set()              # 이 글의 그림은 500
        self.packs: dict = {}                 # 글 번호 → 첨부 [(번호, 이름, 꼴, 내용)]
        self.lies: set = set()                # 이 글의 첨부는 크기를 틀리게 알려 준다

    def answer(self, r):
        if r.host == "downloads.fanbox.cc" and r.path.startswith("/files/"):
            return next(x[3] for x in self.packs[r.path.split("/")[2]] if x[0] == r.path.split("/")[3])
        if r.host == "downloads.fanbox.cc":
            return (500, "") if r.path.split("/")[2] in self.broken else self.PIC
        if r.host != "api.fanbox.cc":
            return None
        if self.refuse:
            return 401, {"error": "general_error"}
        rows = self.posts[::-1]
        if r.path in ("/post.paginateCreator", "/post.listCreator") and r.q.get("creatorId") == "akashi-empty":
            return {"body": {"pageUrls": ["https://api.fanbox.cc/post.listCreator?creatorId=akashi-empty&limit=4"]} if "paginate" in r.path else {"posts": []}}
        if r.path == "/post.paginateCreator":
            return {"body": {"pageUrls": ["https://api.fanbox.cc/post.listCreator?creatorId=akashi&limit=4&at=%d" % i for i in range(0, len(rows), 4)]}}
        if r.path == "/post.listCreator":
            at = int(r.q.get("at", 0))
            if at and self.cut:
                return 500, ""
            return {"body": {"posts": [{"id": x, "title": "글 " + x, "feeRequired": 500 if x in self.locked else 0, "isRestricted": x in self.locked, "type": "image",
                                        "publishedDatetime": "2026-11-%02dT12:00:00+09:00" % (int(x) % 100), "likeCount": 1, "commentCount": 0} for x in rows[at:at + 4]]}}
        if r.path == "/post.info":
            n = r.q["postId"]
            files = [{"id": k, "name": name, "extension": ext, "size": len(data) + (7 if n in self.lies else 0), "url": "https://downloads.fanbox.cc/files/%s/%s" % (n, k)} for k, name, ext, data in self.packs.get(n, [])]
            return {"body": {"post": {"id": n, "title": "글 " + n, "body": {"text": "", "files": files,
                                                                          "images": [{"id": "pic" + n, "extension": "png", "originalUrl": "https://downloads.fanbox.cc/images/%s/a.png" % n}]}}}}
        return None


def part_fanbox(check, p) -> None:
    site = Fanbox()
    web = FW.FakeWeb(C.work_dir("web"), site.answer)
    save = C.saves() / "fanbox"
    try:
        tab = RF.Tab(p, "fanbox")
        p.eval("switchTab('fanbox'); true")
        # 팬박스는 계정 목록이 없어 화면에서 프록시를 고를 수 없다 — 앱에 보내는 시작에 이 시험의 프록시를 넣는다
        p.eval("""(function(prof){ backend.setProxyProfiles(JSON.stringify([prof])); onMaxConcurrentChange(0); const go = backend.startCollection;
                    backend.startCollection = function (c) { const o = JSON.parse(c); if (o.platform === 'fanbox') o.accounts[0].proxy = prof.name; return go.call(backend, JSON.stringify(o)); }; return true; })(%s)"""
               % json.dumps(web.profile("akashi-web")))
        tab.form(fanbox_target="akashi", fanbox_path=str(save), fanbox_session="akashi-session", fanbox_cookie="", fanbox_media=True, fanbox_files=True, fanbox_excel=True,
                 fanbox_real_capture=False, fanbox_count="0", fanbox_delay="0.5")
        time.sleep(0.6)
        me = save / "fanbox" / "akashi"
        book = me / "akashi_fanbox.xlsx"
        seen = lambda: {x for x in site.posts if x not in site.locked}
        pics = lambda: {x.parent.name for x in (me / "media").rglob("*.png") if x.read_bytes() == site.PIC}

        site.broken = {"800008"}
        a = Run(tab, web)
        check("1 두 쪽의 글 — 잠긴 글 하나만 빼고 장부에 7, 그림은 막힌 하나를 빼고 6", a.over == ["끝"] and a.ok and T.xlsx_ids(book) == seen() and pics() == seen() - {"800008"},
              {"그림": len(pics()), **a.info()})
        check("1 그림은 곧바로가 아니라 고른 프록시로 나간다", len([r for r in a.reqs if r.host == "downloads.fanbox.cc"]) >= 7, len([r for r in a.reqs if r.host == "downloads.fanbox.cc"]))
        site.broken = set()
        site.posts.append("800009")
        site.cut = True
        b = Run(tab, web)
        check("2 둘째 쪽에서 끊기면 '오류' — 새 글까지 적고 전에 받은 줄은 그대로(8), 못 받은 그림도 채운다", b.status == "오류" and b.said("글 목록(2쪽부터)") and T.xlsx_ids(book) == seen() and pics() == seen(),
              {"그림": len(pics()), **b.info()})
        site.cut, site.refuse = False, True
        was = book.read_bytes()
        c = Run(tab, web)
        check("3 로그인이 풀리면 '오류' — 장부는 그대로", c.over == ["끝"] and c.status == "오류" and book.read_bytes() == was, c.info())
        site.refuse = False
        cut = broken(book)
        d = Run(tab, web)
        aside = list(me.glob("*읽지 못한 표*.xlsx"))
        check("4 깨진 엑셀은 옆 이름으로 옮기고 새로 만든다", d.ok and len(aside) == 1 and aside[0].read_bytes() == cut and T.xlsx_ids(book) == seen(), d.info())

        # ── 5 ── 첨부 — 같은 이름 둘 · 몇 글자짜리 · 글이 없는 만든이 · 모두 거절된 그림
        site.posts.append("800010")
        site.packs["800010"] = [("f1", "pack", "zip", b"PK1" + bytes(300)), ("f2", "pack", "zip", b"PK2" + bytes(500)), ("f3", "pw", "txt", b"pass: akashi")]
        a = Run(tab, web)
        have = sorted(x.read_bytes() for x in (me / "media" / "800010").iterdir() if x.suffix in (".zip", ".txt"))
        check("5 한 글의 같은 이름 첨부 둘과 몇 글자짜리 첨부가 모두 남는다", a.ok and have == sorted(x[3] for x in site.packs["800010"]),
              {"파일": sorted(x.name for x in (me / "media" / "800010").iterdir()), **a.info()})
        tab.form(fanbox_target="https://akashi.fanbox.cc/posts/800010")
        time.sleep(0.5)
        b = Run(tab, web)
        check("5 다시 받지 않는다 — 주소를 넣어도 같은 만든이다(폴더가 늘지 않는다)", b.ok and not [r for r in b.reqs if r.path.startswith("/files/")]
              and [x.name for x in (save / "fanbox").iterdir() if x.is_dir()] == ["akashi"], [repr(r) for r in b.reqs if r.path.startswith("/files/")][:3])

        # ── 6 ── 글쓴이가 첨부를 같은 이름으로 바꿔 올렸다 · 하나 더 올렸다 · 이름이 길다 · 알려 준 크기가 틀리다
        was, name = list(site.packs["800010"]), "가나다라마바사 " * 30
        site.packs["800010"] = [("f9", "pack", "zip", b"PK9" + bytes(700)), *was[1:], ("g1", name, "zip", b"PKa" + bytes(90)), ("g2", name + "끝", "zip", b"PKb" + bytes(95))]
        c = Run(tab, web)
        box = me / "media" / "800010"
        have = {x.name: x.read_bytes() for x in box.iterdir() if x.suffix in (".zip", ".txt")}
        want = sorted(x[3] for x in site.packs["800010"] + was[:1])
        check("6 같은 이름으로 바꿔 올린 첨부를 새로 받고, 받아 둔 것은 그대로 둔다 · 긴 이름 둘도 확장자를 지키며 따로 남는다", c.ok and sorted(have.values()) == want
              and have.get("pack.zip") == was[0][3] and c.said("번호를 붙였습니다"), {"파일": [(k[-24:], len(v)) for k, v in have.items()], **c.info()})
        d = Run(tab, web)
        check("6 다시 받지 않는다", d.ok and not [r for r in d.reqs if r.path.startswith("/files/")] and len([x for x in box.iterdir() if x.suffix in (".zip", ".txt")]) == len(have),
              [repr(r) for r in d.reqs if r.path.startswith("/files/")][:3])
        site.posts.append("800011")
        site.packs["800011"], site.lies = [("h1", "doc", "pdf", b"%PDF" + bytes(60))], {"800011"}
        for turn in ("처음", "다시"):
            e = Run(tab, web)
            docs = {x.name: x.read_bytes() for x in (me / "media" / "800011").iterdir() if x.suffix == ".pdf"}
            check("6 알려 준 크기가 틀려도 두 벌이 되지 않는다(%s)" % turn, e.ok and docs == {"doc.pdf": site.packs["800011"][0][3]}, {"파일": list(docs), **e.info()})
        tab.form(fanbox_target="akashi-empty")
        time.sleep(0.5)
        a = Run(tab, web)
        check("5 글이 없는 만든이는 '오류' 가 아니다 — 그렇게 말한다", a.over == ["끝"] and a.ok and a.said("글이 없는 작가입니다"), a.info())
        site.broken = set(site.posts)
        tab.form(fanbox_target="akashi", fanbox_path=str(save / "둘째"), fanbox_files=False)
        time.sleep(0.5)
        a = Run(tab, web)
        again = save / "둘째" / "fanbox" / "akashi"
        check("5 그림을 하나도 받지 못한 판은 '오류' — 글은 저장한다", a.status == "오류" and a.said("서버가 잠시 주지 않음") and T.xlsx_ids(again / "akashi_fanbox.xlsx") == seen(), a.info())
        check("5 그런 판은 '끝까지 보았다' 는 표시를 남기지 않는다", not walk_marks(again), walk_marks(again))
        site.broken = set()
        a = Run(tab, web)
        check("5 다음 판이 그 그림들을 채운다", a.ok and {x.parent.name for x in (again / "media").rglob("*.png") if x.read_bytes() == site.PIC} == seen() and len(walk_marks(again)) == 1,
              {"표시": walk_marks(again), **a.info()})
        tab.calm()
    finally:
        web.close()
    check("팬박스 — 시험의 답이 모두 제대로 만들어졌다", not web.errors, web.errors[:3])


PARTS = {"discord": ("디스코드", part_discord), "tumblr": ("텀블러", part_tumblr), "spinspin": ("SpinSpin", part_spinspin), "asked": ("Asked", part_asked),
         "pixiv": ("픽시브", part_pixiv), "fanbox": ("팬박스", part_fanbox)}


def main() -> int:
    ap = argparse.ArgumentParser(description="앱이 스스로 묻는 수집기들 — 가짜 인터넷에 대고")
    ap.add_argument("--part", default=",".join(PARTS), help="고른 것만(쉼표로) — " + " · ".join(PARTS))
    want = [x.strip() for x in ap.parse_args().part.split(",") if x.strip()]
    if not want or set(want) - set(PARTS):
        ap.error("--part 는 " + " · ".join(PARTS) + " 가운데서")
    check = C.Checks()
    shutil.rmtree(C.work_dir("web"), ignore_errors=True)
    first = FW.FakeWeb(C.work_dir("web"), lambda r: None)      # 인증서만 — 사본은 켤 때 한 번 읽는다
    first.close()
    if not C.iso_start(*first.args()):
        return 2
    first.curlrc(C.ISO / "home")               # 앱이 부르는 curl(프록시 확인 · 팬박스의 파일)도 이 시험의 인증서를 믿게
    try:
        for name in want:
            print("── %s" % PARTS[name][0], flush=True)
            t0 = time.time()
            with C.page(main=True) as p:
                try:
                    time.sleep(1.0)
                    PARTS[name][1](check, p)
                    errs = [e for t in {id(t.p): t.p for t in RF.TABS}.values() for e in C.page_errors(t)]
                    check("%s — 화면 JS 오류 없음 · 앱이 살아 있다" % PARTS[name][0], not errs and C.iso_alive(), errs[:3])
                finally:
                    try:
                        text = "\n\n".join(t.dump() for t in RF.TABS)
                    except Exception as e:
                        text = "읽지 못함 — %s: %s" % (type(e).__name__, e)
                    RF.TABS.clear()
                    (C.work_dir() / ("collectors_%s_page.log" % name)).write_text(text + "\n", encoding="utf-8")
            print("   %.0f초" % (time.time() - t0), flush=True)
    finally:
        C.keep_log("collectors_app.log")
        C.iso_stop()
    return check.summary()


if __name__ == "__main__":
    sys.exit(main())
