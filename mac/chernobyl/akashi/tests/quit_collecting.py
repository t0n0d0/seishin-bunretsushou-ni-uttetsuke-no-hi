#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""받는 중에 끄기 — 받던 것을 잃지 않는가 · 곧 끝나는가 · 다음 판이 빠진 것을 마저 받는가. 격리 사본 + 가짜 X + 가짜 인터넷.

    python3 akashi/tests/quit_collecting.py          # 혼자(약 3분)

  1 트위터(가짜 X — 다섯 쪽, 쪽마다 2초쯤)와 디스코드(가짜 서버 — 첫 쪽 100개를 준 뒤 둘째 쪽은 답하지 않고 붙든다)가 나란히 도는 사이 끈다(SIGTERM).
     강제로 끄지 않고 12초 안에 '[exit] 정상 종료' 로 끝난다 · 남은 프로세스도, 쓰다 만 조각 파일도 없다 · 그때까지 받은 글은 장부에 있다
  2 다시 켠다 — 켜지고, 도는 판이 없다(끊긴 판이 '수집 중' 으로 남지 않는다)
  3 두 판을 다시 돌리면 장부가 온전해진다 — 끊긴 판이 '여기까지 다 받았다' 는 표시를 남겨 그보다 옛 글을 건너뛰지 않는다(일찍 멈춤을 켜고 본다)

★ 왜 — 예전엔 끌 때 수집 스레드를 기다리지 않았다. 마무리(엑셀 저장)가 도는 사이 앱이 끝나 그 판에서 받은 것이 장부에 남지 않았고, 치워지는 Qt 를
  건드려 죽기도 했다. 이제 깃발을 내리고 열 초까지 기다린다(main.cpp 의 aboutToQuit · HanishikiBackend).
네트워크 · 진짜 계정 없음. 모든 자료는 지어낸 것이다. 실패하면 quit_collecting_app*.log · quit_collecting_page.log 를 본다(AKASHI_TEST_DIR).
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _common as C  # noqa: E402
import collectors as CO  # noqa: E402  (Discord · account)
import early_stop as T  # noqa: E402
import fake_web as FW  # noqa: E402
import run_flags as RF  # noqa: E402

until, now_ms = RF.until, RF.now_ms
ROW = [{"target": "leaver", "options": {**RF.LONG, "knownStop": 3}}]       # 받아 둔 글이 셋 이어지면 멈춘다 — 끊긴 판 뒤에는 멈추면 안 된다


class Site(CO.Discord):
    """가짜 디스코드 — stuck 이면 메시지의 둘째 쪽부터 답하지 않고 붙든다"""
    stuck = True

    def answer(self, r):
        if self.stuck and r.q.get("before") and r.path.endswith("/messages"):
            time.sleep(20)
            return 500, ""
        return super().answer(r)


def leftovers() -> list:
    """사본이 남긴 프로세스 — 명령(맥)이나 환경(우분투)에 사본의 자리가 든 것"""
    mark = str(C.ISO)
    if sys.platform.startswith("linux"):
        out = []
        for d in Path("/proc").glob("[0-9]*"):
            try:
                if mark.encode() in (d / "environ").read_bytes():
                    out.append((d / "cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")[:120])
            except OSError:
                continue
        return out
    ps = subprocess.run(["/bin/ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout
    return [x.strip()[:120] for x in ps.splitlines() if mark in x and "iso.py" not in x]


def main() -> int:
    check = C.Checks()
    site = Site()
    web = FW.FakeWeb(C.work_dir("web_quit"), site.answer)
    dump = []
    try:
        if not C.iso_start(*web.args()):
            return 2
        save = C.ISO / "tmp" / "quit-dc"
        book = save / "discord" / "가짜 서버" / "general_2001" / "excel" / "general_messages.xlsx"
        real = lambda: {x for x in T.xlsx_ids(book) if x.isdigit()}
        with C.page(main=True) as p:
            time.sleep(1.0)
            tw, w, home = RF.twitter(p, "quit-tw")
            w.st["page"] = 4
            w.save()
            every = RF.newest(w)
            dc = RF.Tab(p, "discord")
            CO.account(p, "discord", {"name": "dc", "token": "akashi-fake-token"}, web)
            dc.form(discord_method="api", discord_path=str(save), discord_server="1001", discord_channel="2001", discord_type="messages", discord_media=False,
                    discord_excel=True, discord_profiles=False, discord_count="0")
            time.sleep(0.6)
            on = [dc.press("start"), tw.rows(ROW)]
            got = until(lambda: len(RF.asked(w, "leaver", "search")) >= 2 and len(web.asked("discord.com", "/messages")) >= 2, 60)
            check("1 두 판이 나란히 돌고 있다 — 트위터는 둘째 쪽, 디스코드는 붙들린 둘째 쪽", all(on) and bool(got) and dc.keys()[1] and tw.keys()[1],
                  {"트위터의 물음": len(RF.asked(w, "leaver", "search")), "디스코드의 물음": len(web.asked("discord.com", "/messages"))})
            dump += [tw.dump(), dc.dump()]
            RF.TABS.clear()

        # ── 1 ── 끈다
        t0 = time.time()
        r = C._iso("stop")
        took = time.time() - t0
        out = (r.stdout or "") + (r.stderr or "")
        log = (C.ISO / "app.log").read_text(encoding="utf-8", errors="replace")
        C.keep_log("quit_collecting_app1.log")
        check("1 강제로 끄지 않고 12초 안에 제대로 끝난다", "SIGKILL" not in out and took < 15 and "[exit] 정상 종료" in log, {"걸린 시간": "%.1f초" % took, "끝": out.strip()[-100:]})
        time.sleep(1.0)
        left = leftovers()
        check("1 남은 프로세스가 없다(도우미 · 브라우저)", not left, left)
        tids, dids = RF.book(home, "leaver"), real()
        check("1 그때까지 받은 글은 장부에 있다 — 트위터", bool(tids) and tids <= every, "%d / %d" % (len(tids), len(every)))
        check("1 그때까지 받은 글은 장부에 있다 — 디스코드의 첫 쪽 100", len(dids) == 100, len(dids))
        half = [str(x.relative_to(C.ISO)) for d in (save, home) for x in d.rglob("*") if x.name.startswith((".xlsx_", ".dl_")) or x.name.endswith((".part", ".tmp"))]
        check("1 쓰다 만 조각 파일이 없다", not half, half[:4])

        # ── 2 ── 다시 켠다
        site.stuck = False
        if not check("2 다시 켜진다", C.iso_start(*web.args(), wipe_first=False)):
            return check.summary()
        with C.page(main=True) as p:
            time.sleep(1.5)
            p.eval("switchTab('twitter'); true")
            tw, dc = RF.Tab(p, "twitter"), RF.Tab(p, "discord")
            check("2 끊긴 판이 도는 것처럼 보이지 않는다", tw.keys() == [True, False] and dc.keys() == [True, False], {"트위터": tw.keys(), "디스코드": dc.keys()})
            # ── 3 ── 일찍 멈춤을 켜고 마저 받는다
            m = now_ms()
            on = [dc.press("start"), tw.rows(ROW)]
            until(lambda: dc.over(m) and tw.ended(0, m), 90)
            time.sleep(0.8)
            check("3 다음 판이 빠진 글을 마저 받는다 — 트위터 20", on[1] and tw.row().get("state") == "done" and RF.book(home, "leaver") == every,
                  {"장부": len(RF.book(home, "leaver")), "줄": tw.row(), "기록": tw.tail(m, 3)})
            check("3 다음 판이 빠진 글을 마저 받는다 — 디스코드 130", on[0] and dc.stat().get("status") in RF.DONE and len(real()) == 130,
                  {"장부": len(real()), "상태": dc.stat().get("status"), "기록": dc.tail(m, 3)})
            errs = C.page_errors(p)
            check("화면 JS 오류 없음", not errs, errs[:3])
            dump += [tw.dump(), dc.dump()]
            RF.TABS.clear()
    except Exception as e:  # noqa: BLE001
        check("시험 진행 중 오류 없음", False, "%s: %s" % (type(e).__name__, e))
    finally:
        (C.work_dir() / "quit_collecting_page.log").write_text("\n\n".join(dump) + "\n", encoding="utf-8")
        C.keep_log("quit_collecting_app2.log")
        C.iso_stop()
        web.close()
        shutil.rmtree(C.work_dir("web_quit"), ignore_errors=True)
    return check.summary()


if __name__ == "__main__":
    sys.exit(main())
