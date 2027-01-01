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
  tumblr · spinspin · asked · pixiv · fanbox
    다 받으면 '완료' · 도중에 끊기거나 읽을 수 없는 답이 오면 '오류' · 어느 쪽이든 전에 받은 줄이 줄지 않는다 · 받아 둔 그림을 또 받지 않는다 · 깨진 장부는 옆으로

네트워크 · 진짜 계정 없음. 모든 자료는 지어낸 것이다. 실패하면 collectors_<갈래>_page.log 를 본다(AKASHI_TEST_DIR).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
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


def broken(path: Path) -> bytes:
    """장부를 깨뜨린다(쓰다 끊긴 파일) — 그 내용"""
    cut = path.read_bytes()[:600]
    path.write_bytes(cut)
    return cut


# ── 디스코드 ──────────────────────────────────────────────────────────────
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

    def msg(self, ch: str, ms: int, i: int) -> dict:
        return {"id": str(((ms - self.EPOCH) << 22) + int(ch)), "type": 0, "channel_id": ch, "content": "글 %d" % i, "author": self.users[i % 3], "attachments": [], "embeds": [],
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(ms / 1000)) + ".000000+00:00", "edited_timestamp": None}

    def answer(self, r):
        if r.host == "cdn.discordapp.com":
            return FW.PNG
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
        if not m or m[1] not in ("2001", "2002", "2004"):
            return 404, {"message": "Unknown Channel", "code": 10003}
        ch, rest = m[1], m[2] or ""
        if ch == "2002":
            return 403, {"message": "Missing Access", "code": 50001}
        if not rest:
            return {"id": ch, "type": 0, "name": {"2001": "general", "2004": "공지"}[ch], "guild_id": "1001"}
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
    save = C.ISO / "tmp" / "discord"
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
        try:
            g = Run(tab, web)
        finally:
            folder.chmod(0o700)
        check("6 옮길 수도 없으면 그 이름에 쓰지 않고 '오류'", g.status == "오류" and book(news, "messages").read_bytes() == cut and g.said("덮어쓰지 않습니다"), g.info())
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

    @staticmethod
    def post(i: int) -> dict:
        n, pic = 700000000000000000 + i, i % 5 == 0
        block = {"type": "image", "media": [{"url": "https://64.media.tumblr.com/a%d_1280.png" % i, "width": 1280}]} if pic else {"type": "text", "text": "글 %d" % i}
        return {"id": n, "timestamp": 1790000000 + i * 7200, "date": "", "type": "photo" if pic else "text", "slug": "s%d" % i, "summary": "글 %d" % i, "tags": ["표"],
                "note_count": i, "post_url": "https://akashi-blog.tumblr.com/post/%d" % n, "content": [block], "trail": []}

    def answer(self, r):
        if r.host.endswith("media.tumblr.com") or r.path.endswith("/avatar/512"):
            return FW.PNG
        m = re.match(r"/v2/blog/([^/]+)\.tumblr\.com/(info|posts)(?:/(\w+))?$", r.path)
        if r.host != "api.tumblr.com" or not m:
            return None
        if r.q.get("api_key") not in ("key-a", "key-b"):
            return 401, {"meta": {"status": 401, "msg": "Unauthorized"}}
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
    save = C.ISO / "tmp" / "tumblr"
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
        tab.calm()
    finally:
        web.close()
    check("텀블러 — 시험의 답이 모두 제대로 만들어졌다", not web.errors, web.errors[:3])


# ── SpinSpin ──────────────────────────────────────────────────────────────
class SpinSpin:
    """상자 box1(akashi) — 답장이 달린 편지 25통, 열 통씩"""

    def __init__(self):
        self.letters = [self.letter(i) for i in range(25)]
        self.mode = ""                        # cut = 둘째 쪽부터 500 · blur = 점검 쪽(HTML)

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
            rows = self.letters[::-1]
            return {"success": True, "replyInfo": rows[n * 10:n * 10 + 10], "isLast": (n + 1) * 10 >= len(rows)}
        return None


def part_spinspin(check, p) -> None:
    site = SpinSpin()
    web = FW.FakeWeb(C.work_dir("web"), site.answer)
    save = C.ISO / "tmp" / "spinspin"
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
        tab.calm()
    finally:
        web.close()
    check("SpinSpin — 시험의 답이 모두 제대로 만들어졌다", not web.errors, web.errors[:3])


# ── Asked ─────────────────────────────────────────────────────────────────
class Asked:
    """asked.kr/akashi — 쪽 안의 __NUXT__ 에 글 12개"""

    def __init__(self):
        self.posts = [self.post(i) for i in range(12)]
        self.mode = ""                        # bare = 글 목록이 없는 쪽 · wall = Cloudflare · down = 500

    @staticmethod
    def post(i: int) -> dict:
        return {"id": "a%03d" % i, "question": "물음 %d" % i, "answer": "답 %d" % i, "askerName": "익명", "createdAt": "2026-11-%02d" % (1 + i), "likes": i,
                "images": ["https://cdn.asked.kr/p%d.png" % i] if i % 4 == 0 else []}

    def answer(self, r):
        if r.host == "cdn.asked.kr":
            return FW.PNG
        if r.host != "asked.kr" or r.path != "/akashi":
            return None
        if self.mode == "down":
            return 500, ""
        if self.mode == "wall":
            return "<html><title>Just a moment...</title></html>"
        if self.mode == "bare":
            return "<html><body>새 모양</body></html>"
        state = {"state": {"user": {"nickname": "시험", "username": "akashi", "bio": "소개", "avatar": "https://cdn.asked.kr/me.png"}, "answers": self.posts[::-1]}}
        return "<html><body><script>window.__NUXT__=%s;</script></body></html>" % json.dumps(state, ensure_ascii=False)


def part_asked(check, p) -> None:
    site = Asked()
    web = FW.FakeWeb(C.work_dir("web"), site.answer)
    save = C.ISO / "tmp" / "asked"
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

    def answer(self, r):
        if r.host == "i.pximg.net":
            return FW.PNG
        if r.host != "www.pixiv.net" or not r.path.startswith("/ajax/"):
            return None
        path, ok = r.path[len("/ajax/"):], lambda b: {"error": False, "message": "", "body": b}
        if path == "user/9001":
            return ok({"userId": "9001", "name": "그림쟁이", "comment": "", "imageBig": "https://i.pximg.net/me.png", "background": None})
        if path == "user/9001/profile/all":
            if self.refuse:
                return 403, {"error": True, "message": "refused", "body": []}
            return ok({"illusts": {str(x): None for x in self.works[:-1]}, "manga": {str(self.works[-1]): None}, "novels": {str(x): None for x in self.novels}})
        if path == "user/9001/illusts/bookmarks":
            at = int(r.q["offset"])
            if at and self.cut:
                return 500, ""
            return ok({"works": [{"id": str(x)} for x in self.marks[::-1][at:at + 3]], "total": len(self.marks)})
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
            return (500, "") if int(m[1]) in self.fail else ok({"id": m[1], "title": "소설", "userId": "9001", "userName": "그림쟁이", "content": "본문", "createDate": "2026-11-01T00:00:00+00:00",
                                                               "coverUrl": "", "tags": {"tags": []}})
        return None


def part_pixiv(check, p) -> None:
    site = Pixiv()
    web = FW.FakeWeb(C.work_dir("web"), site.answer)
    save = C.ISO / "tmp" / "pixiv"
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

    def answer(self, r):
        if r.host == "downloads.fanbox.cc":
            return (500, "") if r.path.split("/")[2] in self.broken else self.PIC
        if r.host != "api.fanbox.cc":
            return None
        if self.refuse:
            return 401, {"error": "general_error"}
        rows = self.posts[::-1]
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
            return {"body": {"post": {"id": n, "title": "글 " + n, "body": {"text": "", "images": [{"id": "pic" + n, "extension": "png", "originalUrl": "https://downloads.fanbox.cc/images/%s/a.png" % n}]}}}}
        return None


def part_fanbox(check, p) -> None:
    site = Fanbox()
    web = FW.FakeWeb(C.work_dir("web"), site.answer)
    save = C.ISO / "tmp" / "fanbox"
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
