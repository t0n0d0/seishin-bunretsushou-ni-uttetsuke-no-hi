#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""트위터 [새트윗확인] — 화면의 단추를 눌러서(검토 15회차 14 · 15 · 16 · 18 · 21 · 25), 그리고 판의 끝 상태 · '전체'(검토 16회차).
격리 사본 + 가짜 X + 가짜 미디어 서버, 네트워크 없음.

    python3 akashi/tests/twitter_check.py        # 혼자(약 10분)

단추는 첫 판부터 쓸 수 없었다 — 수집이 도는 동안에만 켜져서 눌러도 늘 '이미 실행 중입니다' 였다. 살피는 것:
  1 시작 단추로 받는 동안은 꺼져 있고, 끝나면 켜지며 제목이 그 계정을 말한다
  2 누르면 새 글의 미디어를 받는다 · 도는 동안 시작 단추는 잠기고 중지 단추가 켜진다 · 엑셀은 다음 수집의 몫이라 그대로다
  3 여러 쪽에 걸친 새 글을 모두 — 답글은 media/replies, 리트윗은 media/reposts(다음 수집이 또 받지 않게 같은 폴더)
  4 도중에 중지하면 '중단됨' · 다시 누르면 남은 글부터(예전엔 남은 글을 영영 건너뛰었다)
  5 X 가 거절하면(429) '완료' 가 아니라 '오류' 와 까닭 · 다음 확인이 그 글을 찾는다
  6 받지 못한 미디어는 다음 확인이 다시 받는다
  7 확인이 도는 사이의 수집 시작은 거절된다(예전엔 같은 수집기를 지워 앱이 죽을 수 있었다) · '보이는 것만 받기' 로 시작한 줄은 확인이 끝나도 계속 돈다
  8 '그 뒤의 새 글' 이 없는 판(좋아요) 뒤에는 꺼진다
  9 기간 지정으로 받은 뒤의 확인은 그 판 뒤의 글만 — 그 사이 몇 년치를 '새 트윗' 으로 세지 않는다
 10 内閣会 감시가 다른 계정을 받은 뒤에는 꺼진다(사용자가 받은 계정이 아닌 것을 확인하지 않게) — 맨 끝에 돈다
 11 결과 없이 끝난 판은 '오류' 와 고칠 것 — 잘못 넣은 주소 · 죽은 로그인(예전엔 '아이디를 확인해주세요' 라고 했다) · 없는 계정(목록의 줄에서는 '없음')
 12 '전체' — 끝은 하나다(예전엔 하위 판마다 '완료' 가 먼저 떴다). 한 종류가 실패하면 나머지를 받고 그 이름을 대며 '오류', 늘 거절되는 것은 '완료'
 13 확인이 볼 자리 — 최대 수로 두 번 받은 뒤 · 새 글 사이에서 끊긴 뒤 · 검색이 막힌 계정이 새것 없는 판을 돈 뒤에도 받아 둔 글은 세지 않고 못 받은 글은 찾는다
모든 자료는 지어낸 것이다.
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import early_stop as T  # noqa: E402  (World · xlsx_ids · sf · NOW · HOUR · C)
import fake_x_daemon as FX  # noqa: E402  (serve_media 만 쓴다)

C = T.C
DAY = 24 * T.HOUR
DONE = ("완료", "오류", "중단됨", "중지됨", "Error", "Done", "Stopped")
BTN = "(function(){ const b = document.getElementById('twitter-checknew-btn'); return [!b.disabled, b.title]; })()"
KEYS = "[document.getElementById('twitter-start-btn').disabled, document.getElementById('twitter-stop-btn').disabled]"


def main() -> int:
    check = C.Checks()
    srv = None
    if not C.iso_start():
        return 2
    try:
        home = C.ISO / "home"
        ov = C.paths.data_dir(home) / "script_overrides"
        ov.mkdir(parents=True, exist_ok=True)
        shutil.copy(HERE / "fake_x_daemon.py", ov / "twitter_daemon.py")
        w = T.World(home)
        slow: dict = {}
        medialog = w.fx / "media.jsonl"
        srv, port = FX.serve_media(log_path=str(medialog), slow=slow)
        w.st["media_base"] = "http://127.0.0.1:%d" % port
        save = C.ISO / "tmp" / "tw-check"
        shutil.rmtree(save, ignore_errors=True)
        save.mkdir(parents=True)
        udir = save / "twitter" / "tgt"
        seq = [0]
        made = [int(time.time() * 1000)]

        def fresh(key=None, reply_to=None):
            """방금 올라온 글 하나 — 앞의 것보다 늘 새것"""
            seq[0] += 1
            made[0] = max(made[0] + 1000, int(time.time() * 1000))
            t = {"id": T.sf(made[0], 200 + seq[0]), "ms": made[0], "text": "새 글 %d" % seq[0], "reply_to": reply_to}
            t["photos"] = [{"key": key}] if key else []
            w.st["own"].append(t)
            return t["id"]

        def files(key: str) -> list:
            return sorted(str(x.relative_to(udir / "media")) for x in (udir / "media").rglob("*(%s).*" % key) if "_complete" not in x.parts)

        def log(p) -> str:
            return p.eval("(document.getElementById('twitter-log')||{}).innerText||''", retry=True) or ""

        def stats(p) -> dict:
            return C.platform_stats(p, "twitter")

        def finish(p, secs=600) -> str:
            t0 = time.time()
            while time.time() - t0 < secs:
                st = stats(p).get("status")
                if st in DONE and p.eval("document.getElementById('twitter-stop-btn').disabled", retry=True) is True:
                    time.sleep(0.6)
                    return st
                time.sleep(0.2)
            return "시간 초과: %s" % stats(p)

        def start(p, **form) -> None:
            w.save()
            w.clear_requests()
            p.eval("""(function(v){ for (const k in v) { const e = document.getElementById(k); if (e.type === 'checkbox') e.checked = v[k]; else e.value = v[k]; }
                       document.getElementById('twitter-start-btn').click(); return true; })(%s)""" % json.dumps(form))

        def press(p, wait=True):
            w.save()
            w.clear_requests()
            p.eval("(function(){ const e = document.getElementById('twitter-log'); if (e) e.innerHTML = ''; platformStats.twitter = {status:'akashi-wait'};"
                   " document.getElementById('twitter-checknew-btn').click(); return true; })()")
            return finish(p, 180) if wait else None

        def until(f, secs=60.0, step=0.1):
            t0 = time.time()
            v = f()
            while not v and time.time() - t0 < secs:
                time.sleep(step)
                v = f()
            return v

        def go(p, js: str, secs=300) -> tuple:
            """기록과 상태를 비우고 js 로 시작해 끝까지 — (화면이 받은 끝 상태들, 기록). 앞 판의 끝을 이 판의 것으로 읽지 않는다"""
            w.save()
            w.clear_requests()
            p.eval(T.TAP)
            p.eval("(function(){ const e = document.getElementById('twitter-log'); if (e) e.innerHTML = ''; platformStats.twitter = {status:'akashi-wait'}; "
                   + js + "; return true; })()")
            finish(p, secs)
            return T.ends(T.passed(p, "twitter")), log(p)

        def form(**v) -> str:
            """화면의 칸(twitter-…)을 채우고 시작 단추를 누른다"""
            return ("(function(v){ for (const k in v) document.getElementById('twitter-' + k).value = v[k]; document.getElementById('twitter-start-btn').click(); })(%s)"
                    % json.dumps(dict({"type": "tweets", "mode": "all", "count": "0"}, **v)))

        def direct(kind, who, **more) -> str:
            """화면의 칸을 거치지 않고 시작한다"""
            return "backend.startCollection(%s)" % json.dumps(json.dumps(dict({
                "platform": "twitter", "target": who, "type": kind, "path": str(save), "mode": "all", "count": 0, "excel": True, "downloadMedia": False,
                "realCapture": False, "realCaptureMode": "off",
                "accounts": [{"name": "akashi", "auth_token": "akashi-test-token", "ct0": "akashi-test-ct0"}]}, **more)))

        CHECK = "document.getElementById('twitter-checknew-btn').click()"
        DEAD = "X 가 로그인을 받아 주지 않습니다(HTTP 401): 계정 'akashi'"      # 계정의 이름은 앱에 적힌 것

        for i in range(24):
            w.add_tweet(T.NOW - 12 * DAY + i * 6 * T.HOUR)
        for t in w.st["own"]:
            t["photos"] = []        # 옛 글에는 그림이 없다
        w.save()

        with C.page() as p:
            time.sleep(1.5)
            p.eval("""(function(path){ switchTab('twitter'); accounts.twitter = [{name:'akashi', auth_token:'akashi-test-token', ct0:'akashi-test-ct0'}];
                       renderAccounts('twitter'); saveConfig();
                       const set = (id, v) => { const e = document.getElementById(id); if (e.type === 'checkbox') e.checked = v; else e.value = v; };
                       set('twitter-path', path); set('twitter-media', true); set('twitter-real-capture', false); set('twitter-excel', true);
                       set('twitter-progress', false); _doSaveForm(); return true; })(%s)""" % json.dumps(str(save)))
            time.sleep(0.6)
            # ── 1 ──
            first = p.eval(BTN)
            start(p, **{"twitter-target": "tgt", "twitter-type": "tweets", "twitter-mode": "all", "twitter-count": "0"})
            until(lambda: len(w.requests()) > 0)
            mid = p.eval(BTN)
            st = finish(p)
            b = p.eval(BTN)
            book = T.xlsx_ids(udir / "tgt_complete.xlsx")
            check("1 받기 전 · 받는 동안은 꺼져 있고, 끝나면 켜진다(제목이 그 계정)", first[0] is False and mid[0] is False and st in ("완료", "Done")
                  and b[0] is True and b[1].startswith("@tgt — ") and len(book) == 24, (first[0], mid[0], st, b, len(book)))

            # ── 2 ──
            slow["one"] = 1.5
            fresh("one")
            press(p, wait=False)
            until(lambda: any("one" in x for x in (medialog.read_text() if medialog.exists() else "").splitlines()), 40)
            mid, keys = p.eval(BTN), p.eval(KEYS)
            st = finish(p, 60)
            txt = log(p)
            check("2 새 글의 그림을 받는다", st == "완료" and "새 트윗 1개 발견" in txt and files("one") == ["tweets/" + x.split("/", 1)[-1] for x in files("one")]
                  and len(files("one")) == 1, (st, files("one"), txt[-300:]))
            check("2 도는 동안 시작은 잠기고 중지가 켜진다 · 끝나면 되돌아온다", mid[0] is False and keys == [True, False] and p.eval(KEYS) == [False, True]
                  and p.eval(BTN) == b, (mid, keys, p.eval(KEYS)))
            check("2 화면의 수 — 새 글 1 · 미디어 1", (stats(p).get("posts"), stats(p).get("media")) == (1, 1), stats(p))
            check("2 엑셀은 그대로다(다음 수집이 담는다)", T.xlsx_ids(udir / "tgt_complete.xlsx") == book)
            st = press(p)
            check("2 다시 누르면 새 트윗 없음(물음 한 쪽)", st == "완료" and "새 트윗 없음" in log(p)
                  and len([r for r in w.requests() if r["action"] == "user_tweets"]) == 1, (st, log(p)[-200:], w.requests()))

            # ── 3 ── 한 쪽 10개, 새 글 33 + 답글 묶음 + 리트윗
            w.st["page"] = 10
            for i in range(33):
                fresh("many%02dx" % i)
            root = fresh("rootx")
            reply = fresh("replyx", reply_to="tgt")
            w.st["timeline_extra"].append({"kind": "module", "ids": [root, reply]})
            made[0] += 1000
            w.st["timeline_extra"].append({"kind": "rt", "id": T.sf(made[0], 999), "orig_id": T.sf(T.NOW - 30 * DAY, 5), "ms": made[0],
                                           "orig_fx": {"photos": [{"key": "rtx"}]}})
            st = press(p)
            txt = log(p)
            got = [files("many%02dx" % i) for i in range(33)]
            pages = len([r for r in w.requests() if r["action"] == "user_tweets"])
            check("3 여러 쪽에 걸친 새 글을 모두 받는다", st == "완료" and all(len(g) == 1 and g[0].startswith("tweets/") for g in got) and pages >= 4
                  and "새 트윗 36개 발견" in txt, (st, sum(1 for g in got if g), pages, txt[-300:]))
            check("3 스레드의 둘째 글은 replies · 리트윗은 reposts 폴더에", [x.split("/")[0] for x in files("replyx") + files("rtx") + files("rootx")]
                  == ["replies", "reposts", "tweets"], (files("replyx"), files("rtx"), files("rootx")))

            # ── 4 ──
            slow["halt"] = 0.7
            for i in range(9):
                fresh("halt%02dx" % i)
            press(p, wait=False)
            until(lambda: (stats(p).get("posts") or 0) >= 3 if isinstance(stats(p).get("posts"), int) else False, 60)
            p.eval("document.getElementById('twitter-stop-btn').click()")
            st = finish(p, 60)
            txt = log(p)
            have = [i for i in range(9) if files("halt%02dx" % i)]
            check("4 도중에 중지 — '중단됨' · 옛 글부터 몇 개만 받았다", st in ("중단됨", "중지됨") and "멈췄습니다" in txt and 0 < len(have) < 9
                  and have == list(range(len(have))), (st, have, txt[-250:]))
            slow.pop("halt")
            st = press(p)
            txt = log(p)
            left = next((int(x.split("새 트윗 ")[1].split("개 발견")[0]) for x in txt.splitlines() if "개 발견" in x), -1)
            check("4 다시 누르면 남은 글부터 — 마친 글은 다시 세지 않는다", st == "완료" and all(len(files("halt%02dx" % i)) == 1 for i in range(9))
                  and 9 - len(have) <= left <= 9 - len(have) + 1, (st, left, len(have), txt[-250:]))

            # ── 5 ──
            fresh("limitx")
            w.st["rate_limit_once"] = "user_tweets"
            st = press(p)
            txt = log(p)
            w.st.pop("rate_limit_once", None)
            check("5 X 의 요청 한도 — '오류' 와 까닭(새 트윗 없음이라고 하지 않는다)", st == "오류" and "요청 한도" in txt and "새 트윗 없음" not in txt
                  and p.eval(BTN) == b, (st, txt[-250:]))
            st = press(p)
            check("5 다음 확인이 그 글을 찾는다", st == "완료" and "새 트윗 1개 발견" in log(p) and len(files("limitx")) == 1, (st, log(p)[-200:]))

            # ── 6 ──
            fresh("flakyx")
            srv.fail_once.add("flakyx")
            st = press(p)
            t1 = log(p)
            miss = files("flakyx")
            st2 = press(p)
            t2 = log(p)
            check("6 받지 못한 미디어를 다음 확인이 다시 받는다", not miss and "다 받지 못한 글이 1개" in t1 and "지난번에 미디어를 다 받지 못한 1개" in t2
                  and len(files("flakyx")) == 1, (st, st2, miss, t1[-200:], t2[-200:]))
            press(p)
            check("6 그 뒤에는 새 트윗 없음", "새 트윗 없음" in log(p), log(p)[-150:])

            # ── 7 ──
            slow["busy"] = 6.0
            fresh("busyx")
            press(p, wait=False)
            until(lambda: "busyx" in medialog.read_text(), 40)
            n0 = len(w.requests())
            p.eval("backend.startCollection(%s)" % json.dumps(json.dumps({
                "platform": "twitter", "target": "tgt", "type": "tweets", "path": str(save), "mode": "all", "count": 0, "excel": True,
                "downloadMedia": False, "realCapture": False, "accounts": [{"auth_token": "akashi-test-token", "ct0": "akashi-test-ct0"}]})))
            time.sleep(1.5)
            refused = "이미 수집 중입니다" in log(p) and len(w.requests()) == n0
            # 대상 목록의 '보이는 것만 받기' 는 확인과 나란히 돈다 — 확인이 끝나도 그 줄의 깃발 · 단추는 남는다
            p.eval("""(function(){ platformTargets.twitter = [{target:'row', enabled:true, accountIdx:'all', options:{downloadMedia:false}}];
                       renderPlatformTargetList('twitter'); startPlatformMulti('twitter', platformTargets.twitter, '시험'); return true; })()""")
            until(lambda: "새 트윗 1개 (RT포함)" in log(p), 40)
            time.sleep(0.5)
            both = p.eval("[(_multis.twitter.states||{})['twitter#0'], document.getElementById('twitter-stop-btn').disabled]")
            row = until(lambda: p.eval("(_multis.twitter.states||{})['twitter#0']", retry=True) in ("done", "error", "stopped"), 300, 0.5)
            end = p.eval("(_multis.twitter.states||{})['twitter#0']")
            check("7 확인이 도는 사이의 수집 시작은 거절된다 · 확인은 끝까지 받는다", refused and len(files("busyx")) == 1 and C.iso_alive(), (refused, files("busyx"), log(p)[-300:]))
            check("7 나란히 시작한 줄은 확인이 끝나도 멈추지 않는다", both[0] != "running" or both[1] is False, both)
            check("7 그 줄은 제 결과로 끝난다", bool(row) and end == "done", end)
            until(lambda: p.eval(KEYS) == [False, True], 20)
            p.eval("(function(){ platformTargets.twitter = []; renderPlatformTargetList('twitter'); saveConfig(); delete _multis.twitter; return true; })()")

            # ── 8 ── 좋아요 뒤에는 꺼진다
            w.add_like(T.NOW - 5 * DAY)
            start(p, **{"twitter-type": "likes"})
            until(lambda: len(w.requests()) > 0)
            st = finish(p)
            check("8 좋아요만 받은 판 뒤에는 꺼진다", p.eval(BTN)[0] is False, (st, p.eval(BTN)))

            # ── 9 ── 기간 판(열흘 전의 이틀)
            day = lambda ago: time.strftime("%Y-%m-%d", time.gmtime(time.time() + 9 * 3600 - ago * 86400))
            start(p, **{"twitter-type": "tweets", "twitter-mode": "period", "twitter-since": day(11), "twitter-until": day(9)})
            until(lambda: len(w.requests()) > 0)
            st = finish(p)
            on = p.eval(BTN)
            fresh("afterx")
            # 확인이 볼 자리는 그 판을 시작한 때의 5분 앞 — 그보다 옛 글(이 시험이 몇 분 앞에 올린 것)은 새 트윗이 아니다
            for t in w.st["own"][:-1]:
                if t["ms"] > T.NOW - 2 * DAY:
                    t["ms"] -= 2 * DAY
                    t["id"] = T.sf(t["ms"], int(t["id"]) & 0xFFF)
            w.st["timeline_extra"] = []
            st2 = press(p)
            txt = log(p)
            check("9 기간으로 받은 뒤의 확인은 그 판 뒤의 글 하나만", on[0] is True and st2 == "완료" and "새 트윗 1개 발견" in txt and len(files("afterx")) == 1,
                  (st, on, st2, txt[-250:]))

            # ── 11 ── 결과 없이 끝난 판 (10 은 맨 끝에 — 폴링이 띄운 일꾼이 다음 판을 기다리게 한다)
            for kind, who, want in (("thread", "not-a-post", "스레드의 글 주소(x.com/이름/status/번호)나 글 번호를 넣으십시오"),
                                    ("list", "not-a-number", "리스트 주소(x.com/i/lists/번호)나 번호를 넣으십시오"),
                                    ("community", "not-a-number", "커뮤니티 주소(x.com/i/communities/번호)나 번호를 넣으십시오"),
                                    ("retweeters", "not-a-number", "글 주소(x.com/이름/status/번호)나 글 번호를 넣으십시오"),
                                    ("list", "123", "리스트 123 을(를) 볼 수 없습니다")):
                end, txt = go(p, direct(kind, who), 60)
                check("11 %s '%s' — '오류' 와 무엇을 고칠지" % (kind, who), end == ["오류"] and want in txt, (end, txt[-200:]))
            w.st["dead_tokens"] = ["akashi-test-token"]
            end, txt = go(p, form(target="tgt"), 120)
            w.st.pop("dead_tokens")
            check("11 죽은 로그인 — '오류' · 그 계정의 이름과 할 일을 적고, 대상의 아이디를 의심하게 하지 않는다", end == ["오류"] and DEAD in txt
                  and "대상 @tgt 의 문제가 아닙니다" in txt and "다시 로그인" in txt and "사용자를 찾을 수 없습니다" not in txt and "아이디를 확인" not in txt, (end, txt[-300:]))
            end, txt = go(p, form(target="gone_deleted_z"), 120)
            check("11 없는 계정 — '오류' 이고 로그인 탓이라고 하지 않는다", end == ["오류"] and "없는 계정입니다: @gone_deleted_z" in txt
                  and "로그인을 받아 주지 않습니다" not in txt, (end, txt[-300:]))
            w.save()
            p.eval("""(function(){ platformTargets.twitter = [{target:'gone_susp_z', enabled:true, accountIdx:'all', options:{downloadMedia:false}}];
                       renderPlatformTargetList('twitter'); startPlatformMulti('twitter', platformTargets.twitter, '시험'); return true; })()""")
            until(lambda: p.eval("(platformTargets.twitter[0].gone||{}).reason", retry=True), 60, 0.3)
            row = p.eval("(function(){ const t = platformTargets.twitter[0], l = t.last || {}; return [_multis.twitter.states['twitter#0'], l.status, l.errors, (t.gone||{}).reason]; })()")
            check("11 목록의 줄이면 실패가 아니라 '없음' 이다(오류 난 것만 다시에 들지 않는다)", row == ["done", "gone", 0, "suspended"], row)
            until(lambda: p.eval(KEYS) == [False, True], 20)
            p.eval("(function(){ platformTargets.twitter = []; renderPlatformTargetList('twitter'); saveConfig(); delete _multis.twitter; return true; })()")

            # ── 12 ── '전체' — 트윗 5 · 답글 2 · 리트윗 1 · 팔로워 3 · 팔로잉 2
            whole = C.ISO / "tmp" / "tw-whole"
            shutil.rmtree(whole, ignore_errors=True)
            whole.mkdir(parents=True)
            w.st.update(own=[], timeline_extra=[], likes=[], page=20, fail=["likes"], followers=[{"id": "5%d" % i, "sn": "fan%d" % i} for i in range(3)],
                        following=[{"id": "6%d" % i, "sn": "pal%d" % i} for i in range(2)])
            for i in range(7):
                w.add_tweet(T.NOW - (30 - 4 * i) * T.HOUR, reply_to="friend" if i % 3 == 2 else None)
            w.add_rt(T.NOW - 3 * T.HOUR)
            end, txt = go(p, direct("all", "tgt", path=str(whole)), 400)
            nums = [x[0] for x in T.passed(p, "twitter")]
            asked = [r["action"] for r in w.requests()]
            check("12 좋아요가 실패한 '전체' — 끝은 맨 끝의 '오류' 하나", end == ["오류"], end)
            check("12 받지 못한 것의 이름만 댄다", "전체 수집에서 받지 못한 것: 좋아요 — 위의 오류를 본 뒤 다시 시작하십시오" in txt and "전체 수집 완료" not in txt, txt[-300:])
            check("12 나머지는 모두 받았다 — 좋아요 뒤의 팔로워 · 팔로잉도", len(T.xlsx_ids(whole / "twitter" / "tgt" / "tgt_complete.xlsx")) == 8
                  and "likes" in asked and "followers" in asked[asked.index("likes"):] and "following" in asked, asked[-12:])
            check("12 화면의 수는 도중에 줄지 않고, 글만 센다 — 장부 8 + 리포스트 1", nums == sorted(nums) and nums[-1:] == [9], nums[-12:])
            w.st.pop("fail")
            w.st["suspended_tokens"] = ["akashi-test-token"]
            end, txt = go(p, direct("all", "tgt", path=str(whole)), 400)
            w.st.pop("suspended_tokens")
            check("12 늘 거절되는 것(정지된 계정의 검색 · 남의 좋아요)은 까닭만 적고 '완료' 다", end == ["완료"] and "═══ 전체 수집 완료! ═══" in txt
                  and "답글: 검색이 막힌 계정이라 이번 '전체' 에서는 받지 못합니다" in txt and "좋아요를 본인 것만" in txt, (end, txt[-400:]))

            # ── 13 ── 확인이 볼 자리(검토 16회차 5)
            def book_of(who):
                return T.xlsx_ids(save / "twitter" / who / (who + "_complete.xlsx"))

            w.st.update(own=[], timeline_extra=[], likes=[])
            for i in range(45):
                w.add_tweet(T.NOW - 23 * T.HOUR + i * T.HOUR // 2)
            end, txt = go(p, form(target="aaa", count="20"))
            end2, txt = go(p, form(target="aaa", count="20"))       # 맨 위 20개는 받아 둔 것이라, 그 아래의 옛 글 20개를 받는다
            end3, txt = go(p, CHECK)
            check("13 최대 수로 두 번 받은 뒤의 확인 — 맨 위의 받아 둔 글을 새 트윗이라고 하지 않는다", (end, end2, end3) == (["완료"],) * 3 and len(book_of("aaa")) == 40
                  and "새 트윗 없음" in txt, (end, end2, end3, len(book_of("aaa")), txt[-250:]))

            w.st.update(own=[], timeline_extra=[])
            for i in range(12):
                w.add_tweet(T.NOW - 25 * T.HOUR + i * 2 * T.HOUR)
            top = w.st["own"][-1]["id"]
            end, txt = go(p, form(target="bbb"))
            new = {fresh() for _ in range(25)}
            end2, txt = go(p, form(target="bbb", count="10"))
            got = len(new & book_of("bbb"))
            end3, txt = go(p, CHECK)
            check("13 새 글 25개 가운데 위의 10개만 받고 끊긴 판 — 확인이 그 아래의 15개를 찾는다", (end, end2, end3) == (["완료"],) * 3 and got == 10
                  and "새 트윗 15개 발견" in txt, (end, end2, end3, got, txt[-250:]))
            # 검색이 막힌 계정 — 글은 타임라인으로 다 받지만 진행 기록은 옛 자리에 머문다. 새것이 없는 판이 확인을 그 자리로 되돌리면 받아 둔 글을 또 센다
            w.st["suspended_tokens"] = ["akashi-test-token"]
            end, txt = go(p, form(target="bbb"))
            end2, txt = go(p, form(target="bbb"))
            on = p.eval(BTN)
            mark = json.loads((save / "twitter" / "bbb" / ".progress_tweets.json").read_text()).get("newestId")
            end3, txt = go(p, CHECK)
            check("13 검색이 막힌 계정이 새것 없는 판을 돌았다 — 단추는 켜져 있고 새 트윗은 없다", (end, end2, end3) == (["완료"],) * 3 and new <= book_of("bbb") and mark == top
                  and on[0] is True and on[1].startswith("@bbb — ") and "새 트윗 없음" in txt, (end, end2, end3, len(new - book_of("bbb")), mark == top, on, txt[-250:]))
            fresh()
            end, txt = go(p, CHECK)
            check("13 그 뒤에 올라온 글은 찾는다", end == ["완료"] and "새 트윗 1개 발견" in txt, (end, txt[-250:]))
            w.st.pop("suspended_tokens")
            w.st["dead_tokens"] = ["akashi-test-token"]
            end, txt = go(p, CHECK)
            w.st.pop("dead_tokens")
            end2, txt2 = go(p, CHECK)
            check("13 확인도 죽은 로그인을 그렇게 적는다 · 되살아나면 그 자리에서 잇는다", end == ["오류"] and "새 트윗을 확인하지 못했습니다 — " + DEAD in txt
                  and "새 트윗 없음" not in txt and end2 == ["완료"] and "새 트윗 없음" in txt2, (end, txt[-250:], end2, txt2[-150:]))

            # ── 14 ── 좋아요한 유저 · 리트윗한 유저 — 끝까지 받지 못한 판이 앞서 받은 명단을 줄이지 않는다(검토 18회차)
            def crowd(a, b):
                return [{"id": str(7000 + i), "sn": "fan%d" % i} for i in range(a, b)]

            def fans(kind):
                return T.xlsx_ids(save / "twitter" / (kind + "_4242") / ("%s_4242_%s_4242.xlsx" % (kind, kind)))

            nums = lambda users: {u["id"] for u in users}
            w.st["favoriters"] = crowd(5, 50)                  # 45명 — 한 쪽 20명
            end, txt = go(p, direct("favoriters", "https://x.com/tgt/status/4242"), 60)
            whole_list = fans("favoriters")
            w.st["favoriters"] = crowd(0, 50)                  # 새로 다섯 명이 맨 위에
            end2, txt = go(p, direct("favoriters", "4242", count=20), 60)
            check("14 좋아요한 유저 — 최대 20명으로 다시 받아도 앞서 받은 45명이 남고 새 5명이 더해진다", (end, end2) == (["완료"],) * 2 and whole_list == nums(crowd(5, 50))
                  and fans("favoriters") == nums(crowd(0, 50)) and "기존 엑셀의 30명은 그대로 두고" in txt, (end, end2, len(whole_list), len(fans("favoriters")), txt[-250:]))
            w.st["favoriters"] = crowd(0, 30)                  # 스무 명이 좋아요를 거두었다
            end, txt = go(p, direct("favoriters", "4242"), 60)
            check("14 끝까지 받은 판은 지금의 명단이다 — 거둔 사람은 빠진다", end == ["완료"] and fans("favoriters") == nums(crowd(0, 30)), (end, len(fans("favoriters")), txt[-200:]))
            w.st["retweeters"] = crowd(0, 45)
            end, txt = go(p, direct("retweeters", "4242"), 60)
            w.st["retweeters_fail_from_page"] = 2              # 둘째 쪽부터 늘 500 — 다섯 번 물어 본 뒤 그친다
            end2, txt = go(p, direct("retweeters", "4242"), 90)
            check("14 리트윗한 유저 — 둘째 쪽에서 끊긴 판은 '오류' 이고 앞서 받은 45명이 그대로다", end == ["완료"] and end2 == ["오류"] and fans("retweeters") == nums(crowd(0, 45))
                  and "기존 엑셀의 25명은 그대로 두고" in txt, (end, end2, len(fans("retweeters")), txt[-300:]))
            w.st.pop("retweeters_fail_from_page")

            # ── 10 ── 内閣会 폴링
            p.eval("""(function(path){ document.getElementById('twitter-mode').value = 'all'; _doSaveForm();
                       naikakukaiWatches = [{platform:'twitter', target:'watched', path:path}]; saveConfig(); renderNaikakukaiList(); startNaikakukai(); return true; })(%s)"""
                   % json.dumps(str(save)))
            until(lambda: p.eval(BTN)[0] is False, 45, 0.3)
            polled = until(lambda: "폴링 → twitter / watched" in (p.eval("(document.getElementById('naikakukai-log')||{}).innerText||''") or ""), 10)   # 기록은 0.3초씩 모아 온다
            check("10 内閣会가 다른 계정을 받기 시작하면 꺼진다", p.eval(BTN)[0] is False and polled, (p.eval(BTN), polled))
            p.eval("stopNaikakukai()")
            time.sleep(1)
            check("앱이 살아 있다", C.iso_alive())
            errs = C.page_errors(p)
            check("화면 JS 오류 없음", not errs, errs[:3])
    finally:
        if srv:
            srv.shutdown()
        C.keep_log("twitter_check_app.log")
        C.iso_stop()
    return check.summary()


if __name__ == "__main__":
    sys.exit(main())
