#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""수집 깃발 — 같은 플랫폼에서 나란히 도는 판들이 서로를 멈추거나 되살리지 않는가 · 멈춘 판은 끝나는가 · 끝의 상태가 사실대로인가(검토 16회차). 격리 사본.

    python3 akashi/tests/run_flags.py                # 네 갈래 모두(약 5분 — 서 버린 판을 기다리게 되면 1분 반쯤 더)
    python3 akashi/tests/run_flags.py --part A,C     # 고른 갈래만

판마다 제 멈춤 깃발이 있다 — 하나씩 받는 판 · [새트윗확인] · 内閣会 폴링은 'twitter', 대상 목록의 줄은 'twitter#0' · 'twitter#1' …. ★ 예전엔 줄이 끝날 때 '남은 줄이
없으면 플랫폼의 깃발도' 내렸다. 그 깃발이 곧 하나씩 받는 판의 것이라, 그 판이 도중에 끊기고도 'Done' 으로 끝났다. 줄이 시작할 때는 그 깃발을 올려 방금 멈춘 판을 되살렸다.

  A 트위터(가짜 X)
    1 하나씩 받는 판 옆에서 '보이는 것만 받기' 로 시작한 줄이 먼저 끝나도 그 판은 끝까지 받는다(뒤의 쪽 · 장부 · [중지] 단추)
    2 거꾸로 그 판이 먼저 끝나면 — 줄이 도는 동안 [중지] 를 누를 수 있고, 누르면 줄이 멈춘다
    3 [새트윗확인] 도 1 과 같다('중단됨' 이 아니라 끝까지)
    4 끝난 뒤의 숫자는 받은 만큼이다(0 / 0 도, 앞 판의 숫자도 아니다) · 실패한 판은 '오류' 로 남고 'Done' 이 덮지 않는다 · 실패한 줄도 · 일괄은 그 뒤에도 다음 대상으로
    5 [중지] → 시작(옛 판이 마무리하는 사이라 미뤄진다) → [중지] 면 아무것도 시작하지 않는다 · 시작을 두 번 누르면 나중에 누른 한 판만
      대상 목록의 줄도 — ⏹ → ▶ → ⏹ 면 아무것도, ⏹ → ▶ 면 한 번 시작한다(예전엔 '이미 수집 중입니다' 로 거절했다)
    6 [중지] 하고 바로 다른 줄을 시작해도 멈춘 판은 '중단됨' 으로 끝난다(되살아나지 않는다)
   11 같은 대상이 두 줄(nina · @nina)이면 나중 줄은 앞줄이 끝나기를 기다린다 — 나란히 받으면 같은 장부를 서로 덮었다
  B 텀블러(별도 창 · 동시 1개 · API 연결을 받아 놓고 답하지 않는 프록시)
    7 차례를 기다리는 줄은 '차례 기다리는 중' 으로 보인다 · ⏹ 하면 곧 끝나고 시작하지 않는다 · 먼저 돌던 줄은 그대로
    8 도는 줄을 ⏹ 하면 그 연결이 곧 닫히고 기다리던 줄이 시작한다
  C 디스코드(API 를 502 로 거절하는 프록시)
    9 '전체' 는 제 하위 판을 부른다 — 하나뿐인 자리를 쥔 채 한 자리를 더 기다리느라 영영 끝나지 않았다. 1분 안에 '오류' 로 끝나야 한다
      아무 설정도 바꾸지 않아도 — 줄 셋이 자리 셋을 하나씩 쥐면 똑같이 섰다. 도는 동안에는 [중지] 를 누를 수 있어야 한다(첫 하위 판이 끝나면 잠겼다)
    4 물음이 모두 거절된 판은 '오류' 로 끝난다(채널 번호를 준 판은 '전체 수집 완료!' 로 끝났다)
  D 内閣会
   10 끄면 돌던 폴링만 멈추고 사용자가 시작한 줄은 이어진다 · 줄이 끝나도 폴링은 이어진다

갈래마다 딴 프로세스로 돌리고 시간을 잰다 — 한 갈래가 굳어도(C 의 옛 고장) 사본을 끄고 다음 갈래를 새 사본에서 이어 간다.
네트워크 · 진짜 계정 없음. 모든 자료는 지어낸 것이다. 4 의 프록시가 거절한 판과 D 의 폴링에서 앱이 macOS 알림을 두어 번 띄운다.
실패하면 — 화면이 받은 기록 · 상태를 시각과 함께 모두 남긴 run_flags_<갈래>_page.log 를 본다(AKASHI_TEST_DIR).
"""
from __future__ import annotations

import argparse
import contextlib
import json
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import early_stop as T  # noqa: E402  (World · xlsx_ids · sf · NOW · HOUR · C)
import fake_x_daemon as FX  # noqa: E402  (serve_media 만 쓴다)
import proxy_exit as PX  # noqa: E402  (FakeProxy · TlsOk)
import two_windows as W  # noqa: E402  (open_window)
from lib import paths  # noqa: E402
from lib.cdp import page_targets  # noqa: E402

C = T.C
DAY = 24 * T.HOUR
DONE = ("완료", "Done")
STOPPED = ("중단됨", "중지됨", "Stopped")
ENDED = DONE + STOPPED + ("오류", "Error")
WAITING = "차례 기다리는 중"
MANY = 20       # 판마다 받을 글의 수 — ★ 끝까지 걷게 두면 빈 쪽까지 스무 번을 물어 한 판이 52초였다(이 맥 실측)

TITLE = {"A": "트위터 — 하나씩 받는 판과 대상 목록의 줄", "B": "텀블러 — 차례를 기다리는 줄", "D": "内閣会 폴링과 사용자의 줄", "C": "디스코드 '전체' — 자리를 쥔 채 자리를 기다린다"}
LIMIT = {"A": 360, "B": 120, "D": 150, "C": 200}       # 갈래마다의 시간 한도(초) — 넘으면 그 갈래를 버리고 사본을 끈다
# ★ C 는 맨 끝에 — 옛 판에서는 디스코드 일꾼이 영영 끝나지 않아, 그 사본을 이어 쓸 수 없다


# 화면이 받은 것을 모두 적어 둔다 — 기록 칸은 줄을 시작할 때 비워지고(clearLog), 상태는 끝의 것만 남는다. sent 는 화면이 앱에 보낸 시작
TAP = r"""(function(){
  if (window.__ak) return true;
  const ak = window.__ak = { log: [], stats: [], ends: [], sent: [] };
  const tap = (name, f) => { const o = window[name]; if (typeof o !== 'function') return;
    window[name] = function () { try { f.apply(null, arguments); } catch (e) {} return o.apply(this, arguments); }; };
  tap('appendLog', (m, t, p) => ak.log.push([Date.now(), p || '', String(m)]));
  tap('updateStats', (a, b, s, p) => ak.stats.push([Date.now(), p || '', a, b, String(s)]));
  tap('_tlTrackEnd', (k, m) => ak.ends.push([Date.now(), String(k), m || {}]));
  ak.line = (plat, i) => {                                  // 진행 칸에서 그 줄 — 화면이 꺼진 맥은 그리는 차례(rAF)가 오지 않으니 지금 그리게 한다
    try { _updateMultiProgressNow(plat); } catch (e) {}
    const box = document.getElementById(plat + '-multi-progress');
    const head = box && Array.from(box.querySelectorAll('span')).find(e => new RegExp('^\\S+ ' + (i + 1) + '\\. ').test(e.textContent));
    return head ? head.parentElement : null; };
  const go = backend.startCollection;
  backend.startCollection = function (c) { ak.sent.push([Date.now(), String(c)]); return go.apply(this, arguments); };
  return true; })()"""

ROW = r"""(function(plat, i){
  const m = _multis[plat], k = plat + '#' + i;
  if (!m) return {};
  const line = __ak.line(plat, i), s = (m.statsByKey || {})[k] || {}, q = m.queue[i] || {};
  return { state: m.states[k], status: String(s.status || ''), posts: s.posts, media: s.media, last: (q.last || {}).status,
           line: line ? line.textContent.replace(/\s+/g, ' ').trim() : '' };
})(%s, %d)"""


def now_ms() -> int:
    return int(time.time() * 1000)


def until(f, secs: float, step: float = 0.1):
    """f() 가 참이 될 때까지 — 마지막 값"""
    end = time.time() + secs
    v = f()
    while not v and time.time() < end:
        time.sleep(step)
        v = f()
    return v


TABS: list = []      # 이 갈래가 쓴 화면 — 끝에 받은 것을 모두 파일로 남긴다(inner)


class Tab:
    """사본의 화면 하나에서 플랫폼 하나를 — 사람처럼 단추를 누르고, 화면에 보이는 것과 지나간 것을 읽는다."""

    def __init__(self, p, plat: str, main=None):
        self.p, self.plat, self.main = p, plat, main or p      # main = 본 창(별도 창의 플랫폼이면 따로 준다)
        p.eval(TAP)
        TABS.append(self)

    def js(self, expr):
        return self.p.eval(expr, retry=True)

    def form(self, **kv) -> None:
        self.p.eval("""(function(v){ for (const k in v) { const e = document.getElementById(k); if (e.type === 'checkbox') e.checked = v[k]; else e.value = v[k]; }
                       _doSaveForm(); return true; })(%s)""" % json.dumps({k.replace("_", "-"): v for k, v in kv.items()}))

    def press(self, which: str) -> bool:
        """시작 · 중지 · 새트윗확인 단추 — 잠겨 있으면 사람처럼 아무 일도 없다. 누를 수 있었나를 돌려준다"""
        return self.p.eval("""(function(plat, which){ const b = document.getElementById(plat + '-' + which + '-btn'), on = !b.disabled;
                                __ak.log.push([Date.now(), '시험', '▷ ' + which + (on ? '' : ' (잠겨 있다)')]); b.click(); return on; })(%s, %s)"""
                           % (json.dumps(self.plat), json.dumps(which)))

    def again(self, who: str) -> None:
        """방금 보낸 시작을 대상만 바꿔 한 번 더 앱에 보낸다 — 이 창의 시작 단추는 누르면 잠기지만, 따로 연 창에서는 또 누를 수 있다"""
        self.p.eval("""(function(who){ const c = JSON.parse(__ak.sent[__ak.sent.length - 1][1]); c.target = who;
                         __ak.log.push([Date.now(), '시험', '▷ start(다른 창에서처럼) ' + who]); backend.startCollection(JSON.stringify(c)); return true; })(%s)""" % json.dumps(who))

    def keys(self) -> list:
        """[시작을 누를 수 있나, 중지를 누를 수 있나]"""
        return self.js("['start', 'stop'].map(k => !document.getElementById(%s + '-' + k + '-btn').disabled)" % json.dumps(self.plat))

    def rows(self, rows: list) -> bool:
        """대상 목록에 줄을 놓고 '보이는 것만 받기' 를 누른다 — 하나씩 받는 판이 도는 동안에도 누를 수 있는 단추다(시작 단추는 잠긴다)"""
        return self.p.eval("""(function(plat, rows){
            platformTargets[plat] = rows.map(r => Object.assign({ enabled: true, accountIdx: 'all', options: {}, group: 'side' }, r))
                .concat([{ target: 'notnow', enabled: true, accountIdx: 'all', options: {} }]);
            renderPlatformTargetList(plat); _tlSetFilter(plat, 'group:side');
            const b = document.querySelector('#' + plat + '-target-list [data-act="runvis"]'), on = !b.disabled;
            b.click(); return on; })(%s, %s)""" % (json.dumps(self.plat), json.dumps(rows)))

    def row(self, i: int = 0) -> dict:
        return self.js(ROW % (json.dumps(self.plat), i)) or {}

    def knob(self, i: int, mark: str = "⏹") -> int:
        """그 줄의 단추(⏹ · ▶)를 누른다 — 누른 때. 그런 단추가 없으면 0"""
        return self.p.eval("""(function(plat, i, mark){ const line = __ak.line(plat, i), t = Date.now();
                                const b = line && Array.from(line.querySelectorAll('button')).find(e => e.textContent.trim() === mark);
                                __ak.log.push([t, '시험', '▷ ' + mark + ' ' + (i + 1) + (b ? '' : ' (단추가 없다)')]); if (b) b.click(); return b ? t : 0; })(%s, %d, %s)"""
                           % (json.dumps(self.plat), i, json.dumps(mark)))

    def stat(self) -> dict:
        return C.platform_stats(self.p, self.plat)

    def log(self, since: int = 0, plat: str | None = None) -> list:
        return self.js("__ak.log.filter(x => x[0] >= %d && x[1] === %s).map(x => x[2])" % (since, json.dumps(plat or self.plat)))

    def said(self, text: str, since: int = 0, plat: str | None = None) -> int:
        return sum(text in x for x in self.log(since, plat))

    def passed(self, since: int, key: str | None = None) -> list:
        """그 뒤로 지나간 상태들 — [글, 미디어, 상태]"""
        return self.js("__ak.stats.filter(x => x[0] >= %d && x[1] === %s).map(x => x.slice(2))" % (since, json.dumps(key or self.plat)))

    def ended(self, i: int, since: int):
        """그 줄의 일꾼이 정말 끝났나 — 앱이 끝에 보내는 결과. 줄의 '⏹' 표시는 누르는 순간 화면이 먼저 바꾼다"""
        got = self.js("__ak.ends.filter(x => x[0] >= %d && x[1] === %s).map(x => x[2])" % (since, json.dumps("%s#%d" % (self.plat, i))))
        return got[-1] if got else None

    def overs(self, since: int) -> list:
        """그 뒤로 일꾼이 끝난 하나씩 받는 판들 — '끝' · '중단'. 단추와 상태는 [중지] 를 누르는 순간 먼저 바뀌므로 앱의 마지막 줄을 본다"""
        got = (re.search(r"(Complete|끝났|중단되었)[^()]*\(%s\)$" % self.plat, x.strip()) for x in self.log(since))
        return ["중단" if m[1] == "중단되었" else "끝" for m in got if m]

    def over(self, since: int) -> str:
        """그 가운데 처음 것 — 아직이면 ''"""
        return (self.overs(since) or [""])[0]

    def tail(self, since: int = 0, n: int = 6) -> str:
        return " | ".join(x[:90] for x in self.log(since)[-n:])

    def dump(self) -> str:
        """지나간 것 모두 — 실패한 까닭을 나중에 본다"""
        a = self.js("[__ak.log.map(x => [x[0], x[1], x[2]]), __ak.stats.map(x => [x[0], x[1], '  상태 ' + x.slice(2).join(' / ')]),"
                    " __ak.ends.map(x => [x[0], x[1], '  줄의 끝 ' + JSON.stringify(x[2])])].flat()")
        return "\n".join("%s.%03d [%s] %s" % (time.strftime("%H:%M:%S", time.localtime(t / 1000)), t % 1000, k, x)
                         for t, k, x in sorted(a, key=lambda x: x[0]))

    def calm(self, secs: float = 30.0) -> None:
        """다음 것을 보기 전에 — 남은 판을 모두 멈추고 일꾼이 하나도 없을 때까지(앱의 진단이 세어 준다. 그 답은 본 창에만 온다)"""
        self.p.eval("backend.stopCollection(%s)" % json.dumps(self.plat))
        end, said = time.time() + secs, ""
        while time.time() < end:
            said = str(self.main.eval("""new Promise(r => { const o = window.onDiagInfo; let t = 0;
                const back = x => { clearTimeout(t); window.onDiagInfo = o; r(x); }; window.onDiagInfo = back; t = setTimeout(() => back(''), 4000); backend.getDiagnosticInfo(); })""", retry=True))
            n = re.search(r"collection thread: (\d+)", said)
            if n and n[1] == "0":
                break
            time.sleep(0.5)
        else:
            print("   (%s — 일꾼이 %.0f초가 지나도 남아 있다: %s)" % (self.plat, secs, " · ".join(x for x in said.split("\n") if "thread" in x) or "답 없음"), flush=True)
        time.sleep(0.6)                       # 끝 신호 · 기록은 0.3초씩 모아 온다


def keep(part: str) -> None:
    """화면이 받은 기록 · 상태를 파일로(run_flags_<갈래>_page.log). 화면이 이미 사라졌으면 그 까닭만"""
    if not TABS:
        return
    try:
        text = "\n\n".join(t.dump() for t in TABS)
    except Exception as e:
        text = "읽지 못함 — %s: %s" % (type(e).__name__, e)
    TABS.clear()
    (C.work_dir() / ("run_flags_%s_page.log" % part)).write_text(text + "\n", encoding="utf-8")


@contextlib.contextmanager
def main_page(part: str):
    """본 창에 붙는다 — 갈래가 어떻게 끝나든(도중에 무너져도) 그 화면이 받은 기록을 남긴다"""
    with C.page(main=True) as p:
        try:
            yield p
        finally:
            keep(part)


def twitter(p, sub: str):
    """가짜 X 와 빈 저장 폴더 · 계정 — 글 24개(엿새치, 하나씩 받는 판은 최근 MANY 개까지만 받게 해 몇 초에 끝낸다)"""
    home = C.ISO / "home"
    ov = paths.data_dir(home) / "script_overrides"
    ov.mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / "fake_x_daemon.py", ov / "twitter_daemon.py")
    w = T.World(home)
    w.st["who"] = True                        # 요청마다 누구의 판인지 — 나란히 도는 판을 가린다
    for i in range(24):
        w.add_tweet(T.NOW - 12 * DAY + i * 6 * T.HOUR)
    for i, t in enumerate(w.st["own"][-3:]):
        t["photos"] = [{"key": "old%d" % i}]
    save = C.ISO / "tmp" / sub
    shutil.rmtree(save, ignore_errors=True)
    save.mkdir(parents=True)
    w.save()
    w.clear_requests()
    tab = Tab(p, "twitter")
    p.eval("""(function(){ switchTab('twitter'); accounts.twitter = [{name:'akashi', auth_token:'akashi-test-token', ct0:'akashi-test-ct0'}];
              renderAccounts('twitter'); saveConfig(); return true; })()""")
    tab.form(twitter_path=str(save), twitter_media=False, twitter_real_capture=False, twitter_excel=True, twitter_progress=False,
             twitter_type="tweets", twitter_mode="all", twitter_count=str(MANY), twitter_target="")
    time.sleep(0.6)
    return tab, w, save


def asked(w, who: str, action: str | None = None) -> list:
    """그 대상의 판이 X 에 물은 것(답을 미룬다는 표시는 빼고)"""
    return [r for r in w.requests() if r.get("who") == who and "hold" not in r and (action is None or r["action"] == action)]


def held(w, who: str) -> bool:
    return any(r.get("who") == who and "hold" in r for r in w.requests())


def book(save: Path, who: str) -> set:
    return T.xlsx_ids(save / "twitter" / who / ("%s_complete.xlsx" % who))


def newest(w) -> set:
    return {t["id"] for t in w.st["own"][-MANY:]}


QUICK = {"type": "profile", "downloadMedia": False}                    # 한 번 묻고 끝나는 줄
LONG = {"type": "tweets", "downloadMedia": False, "count": MANY}       # 쪽마다 2초쯤 걸리는 줄(한 쪽에 4개면 다섯 쪽)


# ── A ─────────────────────────────────────────────────────────────────────
def part_a(check) -> None:
    slow: dict = {}
    srv, port = FX.serve_media(slow=slow, log_path=None)
    srv.handle_error = lambda *a: None       # 앱이 멈추며 끊은 연결 — 까닭을 아는 일이라 찍지 않는다
    gate = PX.FakeProxy()                    # 무엇을 물어도 502
    try:
        with main_page("A") as p:
            time.sleep(1.0)
            tab, w, save = twitter(p, "flags-a")
            w.st["media_base"] = "http://127.0.0.1:%d" % port
            every = newest(w)
            pics = sum(1 for t in w.st["own"][-MANY:] if t.get("photos") or int(t["id"][-3:]) % 4 == 0)      # 가짜 X 는 번호가 4의 배수인 글에도 그림을 단다

            def single(who: str, **form) -> int:
                """하나씩 받는 판을 시작한다 — 누른 때를 돌려준다"""
                w.save()
                tab.form(twitter_target=who, **form)
                m = now_ms()
                if not tab.press("start"):
                    print("   (시작 단추가 잠겨 있다 — %s · %s)" % (tab.stat(), tab.tail(0, 3)), flush=True)
                return m

            def linger(who: str) -> int:
                """받던 판을 [중지] 하되 그 일꾼이 몇 초 더 마무리하게 — 누른 때를 돌려준다. 받기 시작하지 못했으면 0"""
                w.st["hold"] = [{"action": "search", "who": who, "secs": 5}]
                m = single(who, twitter_type="tweets")
                ok = until(lambda: held(w, who) and tab.said("수집 시작 (twitter)", m), 40)      # 기록은 모아 오니, 이 판의 시작 줄이 온 뒤에 멈춘다
                w.st.pop("hold")
                w.save()
                m = now_ms()
                tab.press("stop")
                until(lambda: tab.keys() == [True, False], 3)
                return m if ok else 0

            # ── 4 · 숫자 ──
            m = single("tgt", twitter_media=True)
            until(lambda: tab.over(m), 90)
            until(lambda: tab.keys() == [True, False], 10)
            time.sleep(0.6)
            st, shown = tab.stat(), tab.js("['posts', 'media', 'status'].map(k => document.getElementById('stat-' + k).textContent)")
            check("4 끝난 판의 숫자는 받은 만큼이다(글 %d · 미디어 %d)" % (MANY, pics), (st.get("posts"), st.get("media")) == (MANY, pics) and shown[:2] == [str(MANY), str(pics)]
                  and st.get("status") in DONE and book(save, "tgt") == every, {"화면": shown, "지나간 상태": tab.passed(m)[-3:], "장부": len(book(save, "tgt"))})

            # ── 3 ── 새 글 셋(그림마다 3초, 하나씩 받는다) — 확인이 도는 사이에 줄 하나가 시작하고 끝난다
            for i in range(3):
                slow["fresh%d" % i] = 3.0
                ms = now_ms() + i * 1000
                w.st["own"].append({"id": T.sf(ms, 200 + i), "ms": ms, "text": "새 글 %d" % i, "reply_to": None, "photos": [{"key": "fresh%d" % i}]})
            w.save()
            m = now_ms()
            on = tab.press("checknew")
            until(lambda: asked(w, "tgt", "user_tweets") and tab.said("새 트윗 3개 발견", m), 30)
            tab.rows([{"target": "carol", "options": QUICK}])
            end = until(lambda: tab.ended(0, m), 30)
            still = tab.stat().get("status")
            time.sleep(0.8)
            keys = tab.keys()
            until(lambda: tab.stat().get("status") in ENDED, 40)
            time.sleep(0.6)
            st, idle = tab.stat(), tab.keys()
            got = {x.name for x in (save / "twitter" / "tgt" / "media").rglob("*(fresh*.*")}      # 같은 이름이 _complete 에도 있다
            check("3 줄이 끝나도 [새트윗확인] 은 끝까지 받는다('중단됨' 이 아니다)", on and end and still not in DONE and st.get("status") == "완료"
                  and st.get("posts") == 3 and st.get("media") == 3 and len(got) == 3 and idle == [True, False],
                  {"줄이 끝났을 때": still, "끝": st, "받은 그림": len(got), "[시작, 중지]": idle, "기록": tab.tail(m, 3)})
            check("3 줄이 끝난 뒤에도 그 확인의 [중지] 를 누를 수 있다", still not in ENDED and keys == [False, True], {"줄이 끝났을 때": still, "[시작, 중지] 를 누를 수 있나": keys})
            w.st["own"] = w.st["own"][:24]
            tab.calm()

            # ── 1 ── 다섯 쪽짜리 판 옆에서 줄 하나가 먼저 끝난다
            w.st["page"] = 4
            m = single("longone", twitter_media=False)
            until(lambda: asked(w, "longone", "search"), 40)
            pressed = tab.rows([{"target": "carol", "options": QUICK}])
            end = until(lambda: tab.ended(0, m), 30)
            n0, before = len(asked(w, "longone")), tab.over(m)
            time.sleep(0.8)
            keys, row = tab.keys(), tab.row()
            until(lambda: tab.over(m), 90)
            until(lambda: tab.keys() == [True, False], 10)
            later, ids, st = len(asked(w, "longone")) - n0, book(save, "longone"), tab.stat()
            check("1 줄이 먼저 끝나도 하나씩 받는 판은 이어진다 — 뒤의 쪽까지 받고 장부에 모두", pressed and end and not before and later and ids == every
                  and st.get("status") in DONE and tab.keys() == [True, False],
                  {"줄이 끝난 뒤의 요청": later, "장부": "%d / %d" % (len(ids), len(every)), "끝의 상태": st.get("status"), "[시작, 중지]": tab.keys(),
                   "끝": tab.over(m), "기록": tab.tail(m, 3)})
            check("1 줄이 끝난 뒤에도 그 판의 [중지] 를 누를 수 있다", not before and keys == [False, True], {"[시작, 중지] 를 누를 수 있나": keys})
            check("4 끝난 줄의 숫자도 남는다(프로필 1)", row.get("state") == "done" and row.get("posts") == 1, row)
            tab.calm()

            # ── 2 ── 하나씩 받는 판이 먼저 끝난다(대상을 찾는 답을 3초 미뤄, 그 사이에 줄을 시작한다)
            w.st["hold"] = [{"action": "user_by_screen_name", "who": "shorty", "secs": 3}]
            m = single("shorty", twitter_type="profile")
            until(lambda: held(w, "shorty"), 30)
            tab.rows([{"target": "dave", "options": LONG}])
            until(lambda: asked(w, "dave", "search"), 30)
            until(lambda: tab.over(m), 30)
            time.sleep(0.8)
            keys, row = tab.keys(), tab.row()
            w.st.pop("hold")
            w.save()
            check("2 하나씩 받는 판이 먼저 끝나도 줄이 도는 동안 [중지] 를 누를 수 있다", tab.over(m) == "끝" and row.get("state") == "running" and keys[1] is True,
                  {"[시작, 중지] 를 누를 수 있나": keys, "줄": row})
            hit = tab.press("stop")
            end = until(lambda: tab.ended(0, m), 12 if hit else 1)
            n0 = len(asked(w, "dave"))
            time.sleep(3)
            check("2 그 [중지] 가 줄을 멈춘다", hit and bool(end) and end.get("stopped") is True and tab.row().get("state") == "stopped" and len(asked(w, "dave")) == n0
                  and tab.keys() == [True, False], {"누를 수 있었나": hit, "줄의 끝": end, "그 뒤의 요청": len(asked(w, "dave")) - n0, "줄": tab.row(), "[시작, 중지]": tab.keys()})
            tab.calm()

            # ── 5 ── 미뤄진 시작을 거둔다
            m0 = linger("linger")
            m = now_ms()
            early = tab.over(m0)
            tab.press("start")
            told = until(lambda: tab.said("자동 재시작 (twitter)", m), 2)
            runs = len(starts(w))
            tab.press("stop")
            until(lambda: tab.over(m0), 25)
            time.sleep(4)
            began = tab.said("수집 시작 (twitter)", m)
            check("5 [중지] → 시작 → [중지] — 아무것도 시작하지 않는다", m0 and not early and tab.over(m0) == "중단" and not began and len(starts(w)) == runs
                  and tab.keys() == [True, False] and tab.stat().get("status") in STOPPED,
                  {"옛 판이 마무리 중이었나": bool(m0) and not early, "미룬다는 줄": told, "그 뒤에 시작한 판": began, "새로 뜬 도우미": len(starts(w)) - runs,
                   "[시작, 중지]": tab.keys(), "상태": tab.stat().get("status")})
            tab.calm()

            # 두 번 누르기 — 이 창의 시작 단추는 한 번 누르면 잠긴다. 둘째는 따로 연 창에서 누른 것처럼
            m0 = linger("lingertwo")
            m, n0 = now_ms(), len(w.requests())
            early = tab.over(m0)
            tab.form(twitter_target="erin", twitter_type="profile")
            tab.press("start")
            tab.again("frank")
            until(lambda: len(tab.overs(m)) >= 2, 40)                 # 멈춘 판과 새 판
            time.sleep(2.5)
            began = tab.said("수집 시작 (twitter)", m)
            names = [r["screen_name"] for r in w.requests()[n0:] if r["action"] == "user_by_screen_name"]
            st = tab.stat()
            what = {"옛 판이 마무리 중이었나": bool(m0) and not early, "시작한 판": began, "찾은 대상": names, "거절": tab.said("이미 수집 중입니다", m), "끝": st}
            check("5 시작을 두 번 눌러도 한 판만 시작한다", m0 and not early and began == 1 and len(names) == 1, what)
            check("5 시작하는 것은 나중에 누른 것이고, 끝은 그 판의 것이다", names == ["frank"] and st.get("status") in DONE and st.get("posts") == 1, what)
            tab.calm()

            # 대상 목록의 줄도 — 줄은 제 열쇠(twitter#0)로 기다린다. 줄의 단추를 받던 도중에 차례로 누른다
            def knobs(who: str, marks: str):
                w.st["hold"] = [{"action": "search", "who": who, "secs": 5}]
                w.save()
                m = now_ms()
                tab.rows([{"target": who, "options": LONG}])
                ok = until(lambda: held(w, who) and tab.said("수집 시작 (twitter#0)", m), 40)
                w.st.pop("hold")
                w.save()
                m, early, runs = now_ms(), tab.ended(0, m), len(starts(w))
                hits = [bool(tab.knob(0, x)) for x in marks]
                end = until(lambda: tab.ended(0, m), 25)
                until(lambda: tab.said("수집 시작 (twitter#0)", m), 3)
                return (ok and not early and all(hits) and bool(end), tab.said("수집 시작 (twitter#0)", m), len(starts(w)) - runs,
                        {"옛 판이 마무리 중이었나": bool(ok) and not early, "단추": hits, "미룬다는 줄": tab.said("자동 재시작 (twitter#0)", m),
                         "거절": tab.said("이미 수집 중입니다", m), "그 뒤에 시작한 판": tab.said("수집 시작 (twitter#0)", m), "줄": tab.row()}, tab.passed(m, "twitter#0"))

            ready, began, fresh, what, seen = knobs("olga", "⏹▶⏹")
            check("5 대상 목록의 줄도 같다 — ⏹ → ▶ → ⏹ 뒤에 아무것도 시작하지 않는다", ready and not began and not fresh and what["줄"].get("state") == "stopped", what)
            check("4 ⏹ 한 줄의 숫자는 그 판의 것이다(앞 판의 숫자가 아니다)", seen and all(x[0] <= 4 for x in seen), {"받은 글": "한 쪽(4개)도 채 못 받았다", "지나간 상태": seen})
            tab.calm()
            ready, began, fresh, what, seen = knobs("pia", "⏹▶")
            shown = until(lambda: tab.row().get("line", "").startswith("⏵"), 3 if began else 0)
            check("5 줄을 ⏹ 하고 ▶ 하면 앞의 일꾼이 끝난 뒤 저절로 한 번 시작하고, 도는 것으로 보인다", ready and began == 1 and shown, dict(what, 줄=tab.row()))
            tab.calm()

            # ── 6 ── 멈춘 판이 마무리하는 사이에 줄을 시작한다
            m0 = linger("lingerthree")
            m = now_ms()
            early = tab.over(m0)
            tab.rows([{"target": "dave", "options": LONG}])
            until(lambda: tab.over(m0) or len(asked(w, "lingerthree", "search")) >= 3, 30)
            row_end = until(lambda: tab.ended(0, m), 40)
            time.sleep(1)
            more = len(asked(w, "lingerthree", "search")) + len(asked(w, "lingerthree", "user_tweets")) - 1      # 멈출 때 답을 기다리던 물음 하나는 뺀다
            check("6 [중지] 뒤에 줄을 시작해도 멈춘 판은 되살아나지 않는다 — '중단됨' 으로 끝난다", m0 and not early and tab.over(m0) == "중단" and more <= 0
                  and (tab.passed(m0) or [[0, 0, ""]])[-1][2] in STOPPED,
                  {"옛 판이 마무리 중이었나": bool(m0) and not early, "끝": tab.over(m0) or "아직 돈다", "멈춘 뒤에 더 물은 쪽": more, "지나간 상태": tab.passed(m0)[-4:]})
            check("6 그 줄은 제 결과로 끝난다", bool(row_end) and not row_end.get("stopped") and tab.row().get("state") == "done", (row_end, tab.row()))
            tab.calm()

            # ── 11 ── 같은 대상이 두 줄 — 나란히 받으면 같은 장부를 서로 덮는다(검토 18회차). 나중 줄은 앞줄이 끝나기를 기다린다
            w.st["hold"] = [{"action": "search", "who": "nina", "secs": 3}]
            w.save()
            w.clear_requests()
            m = now_ms()
            tab.rows([{"target": "nina", "options": LONG}, {"target": "@nina", "options": LONG}])
            until(lambda: held(w, "nina"), 30)
            shown = until(lambda: [i for i in (0, 1) if WAITING in tab.row(i).get("line", "")], 5) or []
            n = len([r for r in w.requests() if r.get("who") == "nina" and "hold" in r])
            w.st.pop("hold")
            w.save()
            ends = until(lambda: tab.ended(0, m) and tab.ended(1, m) and [tab.ended(0, m), tab.ended(1, m)], 60)
            time.sleep(0.6)
            rows, have = [tab.row(i) for i in (0, 1)], book(save, "nina")
            check("11 같은 대상이 두 줄이면 하나씩 — 나중 줄은 기다리고, 둘 다 끝나고, 장부는 그대로", len(shown) == 1 and n == 1 and bool(ends)
                  and [r.get("state") for r in rows] == ["done", "done"] and have == newest(w) and tab.said("같은 대상을 다른 판이 받고 있습니다", m) == 1,
                  {"기다린 줄": shown, "한꺼번에 물은 판": n, "줄": [r.get("state") for r in rows], "장부": len(have), "기록": tab.tail(m, 4)})
            tab.calm()

            # ── 4 · 실패 ──
            w.st["dead_tokens"] = ["akashi-dead-token"]
            p.eval("accounts.twitter = [{name:'dead', auth_token:'akashi-dead-token', ct0:'akashi-test-ct0'}]; renderAccounts('twitter'); saveConfig(); true")
            m = single("grace", twitter_type="tweets")
            until(lambda: tab.over(m), 40)
            time.sleep(0.6)
            check("4 로그인이 죽은 계정 — 판은 '오류' 로 끝난다", tab.stat().get("status") == "오류" and not tab.stat().get("posts") and tab.keys() == [True, False],
                  {"지나간 상태": tab.passed(m), "기록": tab.tail(m, 4)})
            m = now_ms()
            tab.rows([{"target": "carol", "options": QUICK}])
            end = until(lambda: tab.ended(0, m), 30)
            time.sleep(0.4)
            row = tab.row()
            check("4 로그인이 죽은 계정의 줄도 실패로 끝나고 숫자는 0 이다", bool(end) and row.get("state") == "error" and not row.get("posts"),
                  {"줄": row, "지나간 상태": tab.passed(m, "twitter#0")})
            # 502 로 거절하는 프록시 — 일괄 다운로드의 첫 대상으로. ★ 일괄은 판 끝의 'Done' 을 보고 넘어간다 — 'Done' 을 보내지 않게 고치면 여기서 멎는다
            w.st.pop("dead_tokens")
            w.save()
            p.eval("""(function(port){ backend.setProxyProfiles(JSON.stringify([{provider:'custom', name:'akashi-502', type:'http', host:'127.0.0.1', port:port, user:'', pass:''}]));
                       accounts.twitter = [{name:'gate', auth_token:'akashi-test-token', ct0:'akashi-test-ct0', proxy:'akashi-502'},
                                           {name:'akashi', auth_token:'akashi-test-token', ct0:'akashi-test-ct0'}];
                       renderAccounts('twitter'); saveConfig(); return true; })(%d)""" % gate.port)
            tab.form(twitter_target="", twitter_type="profile")
            time.sleep(0.6)
            m = now_ms()
            p.eval("""(function(){ const g = id => document.getElementById(id); openBatchModal(); clearBatchTargets(); g('batch-platform').value = 'twitter';
                       g('batch-input').value = 'grace\\nheidi'; addBatchTargets(); setBatchTargetAccount(0, '0'); setBatchTargetAccount(1, '1'); startBatch(); return true; })()""")
            lock = "document.getElementById('batch-platform').disabled"
            locked = tab.js(lock)
            until(lambda: tab.over(m), 40)
            time.sleep(0.5)                    # 일괄은 2초 뒤에 다음 대상을 시작한다 — 그 앞에 본다
            # 도는 사이에 칸의 값이 바뀌어도(다른 길로 바뀐 값) 다음 대상은 처음 고른 플랫폼으로 받는다
            p.eval("document.getElementById('batch-platform').value = 'bluesky'; true")
            st, keys = tab.stat().get("status"), tab.keys()
            check("4 프록시가 502 로 거절한 판 — '오류' 로 남고 'Done' 이 덮지 않는다", gate.lines and st == "오류" and keys == [True, False],
                  {"상태": st, "지나간 상태": tab.passed(m)[:3], "프록시가 거절한 연결": len(gate.lines), "[시작, 중지]": keys})
            txt = "(document.getElementById('batch-log').innerText || '')"
            until(lambda: "종료" in tab.js(txt), 30)
            log = tab.js(txt)
            check("4 일괄 다운로드는 그 대상을 '오류' 로 적고 다음 대상으로 넘어간다", "grace — 오류" in log and "heidi — 완료" in log and asked(w, "heidi"), log.replace("\n", " | ")[-300:])
            check("4 일괄이 도는 동안 플랫폼 칸은 잠기고, 값이 바뀌어도 처음 고른 플랫폼으로 이어 간다", locked is True and tab.js(lock) is False and "heidi — 완료" in log,
                  {"도는 동안 잠겼나": locked, "끝난 뒤 잠겨 있나": tab.js(lock)})
            p.eval("clearBatchTargets(); closeBatchModal(); true")
            m = now_ms()
            tab.rows([{"target": "carol", "options": QUICK, "accountIdx": "0"}])
            end = until(lambda: tab.ended(0, m), 30)
            time.sleep(0.4)
            row = tab.row()
            check("4 프록시가 거절한 줄도 실패로 남는다", bool(end) and row.get("state") == "error" and row.get("last") == "error" and row.get("line", "").startswith("✗"),
                  {"줄": row, "지나간 상태": tab.passed(m, "twitter#0")})
            p.eval("platformTargets.twitter = []; renderPlatformTargetList('twitter'); accounts.twitter = []; renderAccounts('twitter'); saveConfig(); true")
            bye(check, "A", p)
    finally:
        gate.close()
        srv.shutdown()


def starts(w) -> list:
    """데몬(X 도우미)이 뜬 횟수만큼의 줄 — 판 하나에 하나"""
    f = w.fx / "init.jsonl"
    return f.read_text(encoding="utf-8").splitlines() if f.exists() else []


def bye(check, part: str, *pages) -> None:
    errs = [e for pg in pages for e in C.page_errors(pg)]
    check("%s 화면 JS 오류 없음 · 앱이 살아 있다" % part, not errs and C.iso_alive(), errs[:3])


# ── B · C 의 프록시 ───────────────────────────────────────────────────────
class Gate(PX.FakeProxy):
    """앱의 '프록시 미리 확인'(curl)은 이 맥 안의 TLS 서버로 이어 통과시키고, 앱 자신의 연결은 hang 이면 받아 놓고 답하지 않는다(아니면 wait 초 뒤에 502).
    api 에 앱의 연결마다 {host, at, closed} 를 적는다 — closed 는 앱이 그 연결을 놓은 때."""

    def __init__(self, tls_port: int, hang: bool):
        self.api: list[dict] = []
        self.hang = hang
        self.wait = 0.0
        super().__init__(tunnel=("127.0.0.1", tls_port))

    def _one(self, c):
        rec = {}
        try:
            c.settimeout(15)
            buf = b""
            while b"\r\n\r\n" not in buf:
                d = c.recv(4096)
                if not d:
                    return
                buf += d
            head = buf.decode("latin-1")
            self.lines.append(head.split("\r\n", 1)[0])
            if "user-agent: curl/" in head.lower():
                u = socket.create_connection(self.tunnel, timeout=15)
                c.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
                threading.Thread(target=self._pipe, args=(u, c), daemon=True).start()
                self._pipe(c, u)
                return
            rec.update(host=head.split(" ")[1], at=time.time(), closed=None)
            self.api.append(rec)
            if self.hang:
                c.settimeout(None)
                while c.recv(4096):
                    pass
            else:
                time.sleep(self.wait)
                c.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        except OSError:                       # 앱이 끊은 것(RST)도 '놓았다' 다
            pass
        finally:
            if rec:
                rec["closed"] = time.time()
            try:
                c.close()
            except OSError:
                pass


def gates(n: int, hang: bool):
    """프록시 n개와 그것이 이어 줄 TLS 서버 — 격리 홈의 curl 만 그 자체 서명 인증서를 받아들이게 한다"""
    work = C.ISO / "tmp" / "flags-tls"
    work.mkdir(parents=True, exist_ok=True)
    (C.ISO / "home" / ".curlrc").write_text("--insecure\n", encoding="utf-8")
    tls = PX.TlsOk(work)
    return tls, [Gate(tls.port, hang) for _ in range(n)]


def one_at_a_time(p, plat: str, profiles: list, on: bool = True) -> None:
    """동시 다운로드 1개(끝나면 '자동' 으로 되돌린다) · 프록시 프로필"""
    p.eval("""(function(prof, n){ backend.setProxyProfiles(JSON.stringify(prof)); onMaxConcurrentChange(n); return true; })(%s, %d)"""
           % (json.dumps([{"provider": "custom", "name": "akashi-%s-%d" % (plat, i), "type": "http", "host": "127.0.0.1", "port": g.port, "user": "", "pass": ""}
                          for i, g in enumerate(profiles)]), 1 if on else 0))


# ── B ─────────────────────────────────────────────────────────────────────
def part_b(check) -> None:
    tls, two = gates(2, hang=True)
    save = C.ISO / "tmp" / "flags-b"
    save.mkdir(parents=True, exist_ok=True)
    try:
        with main_page("B") as p:
            time.sleep(1.0)
            tb = W.open_window(p, "tumblr", "Tumblr")
            if not check("B 텀블러 창이 열렸다", tb is not None):
                return
            tab = Tab(tb, "tumblr", main=p)
            one_at_a_time(tb, "tumblr", two)
            tb.eval("""(function(){ accounts.tumblr = [0, 1].map(i => ({ name: 'tb' + i, apiKey: 'akashi-fake-key', proxy: 'akashi-tumblr-' + i })); renderAccounts('tumblr');
                       platformTargets.tumblr = [0, 1].map(i => ({ target: 'blog' + i, enabled: true, accountIdx: String(i), options: {} }));
                       renderPlatformTargetList('tumblr'); saveConfig(); return true; })()""")
            tab.form(tumblr_target="", tumblr_path=str(save), tumblr_method="api", tumblr_media=False, tumblr_real_capture=False, tumblr_excel=False)
            time.sleep(0.8)

            def begin():
                """두 줄을 시작하고 자리를 얻은 줄이 API 에 닿을 때까지 — (누른 때, 도는 줄, 기다리는 줄). 닿지 못하면 도는 줄은 None"""
                seen = [len(g.api) for g in two]
                m = now_ms()
                tab.press("start")
                until(lambda: any(len(g.api) > n for g, n in zip(two, seen)), 30)
                first = next((i for i, (g, n) in enumerate(zip(two, seen)) if len(g.api) > n), None)
                return m, first, (None if first is None else 1 - first)

            # ── 7 ──
            m, run, wait = begin()
            if not check("B 동시 1개 — 한 줄만 API 에 닿고 다른 줄은 기다린다", run is not None and not two[wait].api, [len(g.api) for g in two] + [tab.tail(m, 4)]):
                return
            shown = until(lambda: WAITING in tab.row(wait).get("line", ""), 5)
            check("7 차례를 기다리는 줄은 '%s' 으로 보인다" % WAITING, bool(shown), {"기다리는 줄": tab.row(wait), "도는 줄": tab.row(run)})
            hit = tab.knob(wait)
            t0 = time.time()
            end = until(lambda: tab.ended(wait, m), 5)
            took = time.time() - t0
            check("7 기다리는 줄을 ⏹ 하면 몇 초 안에 끝난다", hit and bool(end) and end.get("stopped") is True,
                  {"⏹ 단추": bool(hit), "끝": end, "기다린 시간": "%.1f초" % took, "기록": tab.tail(hit or m, 3)})
            time.sleep(1.5)
            conn, st = two[run].api[-1], tab.row(run).get("state")
            still = conn["closed"] is None and st == "running"
            tab.press("stop")
            tab.calm(40)
            check("7 그 줄은 끝까지 시작하지 않고(제 프록시로 나간 API 연결 없음) 먼저 돌던 줄은 그대로다", bool(end) and still and not two[wait].api
                  and not tab.said("수집 시작: blog%d" % wait, hit), {"5초 안에 끝났나": bool(end), "기다리던 줄의 API 연결": len(two[wait].api), "먼저 돌던 줄": st,
                  "그 줄의 연결은 열려 있었나": still, "그 뒤의 '수집 시작: blog%d'" % wait: tab.said("수집 시작: blog%d" % wait, hit)})

            # ── 8 ── 새로 — 앞의 연결은 30초(요청의 시간 한도)가 지나면 저절로 닫히므로 이어서 재지 않는다
            m, run, wait = begin()
            if run is None:
                check("8 두 줄을 다시 시작했다", False, tab.tail(m, 6))
                return
            time.sleep(1.0)
            n0, conn = len(two[wait].api), two[run].api[-1]
            t0 = time.time()
            hit = tab.knob(run)
            until(lambda: conn["closed"], 6)
            check("8 도는 줄을 ⏹ 하면 그 연결이 몇 초 안에 닫힌다", hit and conn["closed"] is not None,
                  "%.1f초" % (conn["closed"] - t0) if conn["closed"] else "6초 넘게 열려 있다 · 기록: " + tab.tail(int(t0 * 1000), 3))
            until(lambda: len(two[wait].api) > n0, 6)
            check("8 이어서 기다리던 줄이 시작한다", conn["closed"] is not None and len(two[wait].api) > n0,
                  {"기다리던 줄의 새 API 연결": len(two[wait].api) - n0, "그 줄": tab.row(wait)})
            tab.press("stop")
            tab.calm(40)
            tb.eval("platformTargets.tumblr = []; renderPlatformTargetList('tumblr'); accounts.tumblr = []; renderAccounts('tumblr'); saveConfig(); true")
            one_at_a_time(tb, "tumblr", [], on=False)
            time.sleep(0.6)
            bye(check, "B", p, tb)
            keep("B")                       # 창을 닫기 앞에
            tb.cmd("Runtime.evaluate", {"expression": "setTimeout(() => window.close(), 50)"})
            until(lambda: not any("window=" in x.get("url", "") for x in page_targets(C.PORT)), 5)
    finally:
        for g in two:
            g.close()
        tls.close()


# ── C ─────────────────────────────────────────────────────────────────────
def part_c(check) -> None:
    tls, (gate,) = gates(1, hang=False)
    save = C.ISO / "tmp" / "flags-c"
    save.mkdir(parents=True, exist_ok=True)
    try:
        with main_page("C") as p:
            time.sleep(1.0)
            tab = Tab(p, "discord")
            one_at_a_time(p, "discord", [gate], on=False)
            p.eval("""(function(){ switchTab('discord'); accounts.discord = [{ name: 'dc', token: 'akashi-fake-token', proxy: 'akashi-discord-0' }];
                      renderAccounts('discord'); platformTargets.discord = []; saveConfig(); return true; })()""")
            tab.form(discord_method="api", discord_path=str(save), discord_media=False)

            def run(secs: float, channel: str, kind: str) -> dict:
                """하나씩 받는 판을 끝까지(길어야 secs초)"""
                tab.form(discord_server="1001", discord_channel=channel, discord_type=kind)
                time.sleep(0.6)
                n0, m = len(gate.api), now_ms()
                tab.press("start")
                until(lambda: tab.over(m), secs, 0.3)
                took = (now_ms() - m) / 1000
                time.sleep(0.6)
                return {"끝났나": bool(tab.over(m)), "끝의 상태": tab.stat().get("status"), "걸린 시간": "%.0f초" % took, "거절된 연결": len(gate.api) - n0,
                        "지나간 상태": tab.passed(m), "[시작, 중지]": tab.keys(), "기록": tab.tail(m, 4)}

            got = run(30, "", "all")
            check("C 대조 — 동시 개수가 '자동' 이면 '전체' 가 끝난다(API 는 모두 거절된다)", got["끝났나"] and got["거절된 연결"], got)
            check("4 서버의 '전체' 가 모두 거절되면 '오류' 로 남는다", got["끝났나"] and got["끝의 상태"] == "오류", got)
            tab.calm()
            # ★ 채널 번호를 준 판은 서버만 준 판과 길이 다르다 — 물음이 모두 거절됐는데 '전체 수집 완료!' 로 끝났다(실패를 세지 않는다)
            for kind, name in (("messages", "메시지"), ("all", "전체")):
                got = run(30, "2002", kind)
                check("4 채널 하나를 받는 판(%s)도 모두 거절되면 '오류' 로 끝난다" % name, got["끝났나"] and got["거절된 연결"] and got["끝의 상태"] == "오류", got)
                tab.calm()

            # ── 9 ──
            # ★ 자리를 놓을 때마다 화면에 '끝' 을 알린다 — 하위 판도 자리를 잡으면, 첫 하위 판이 끝나는 순간 아직 도는 판의 [중지] 가 잠겼다
            gate.wait = 1.2
            tab.form(discord_server="1001", discord_channel="2002", discord_type="all")
            time.sleep(0.6)
            m = now_ms()
            tab.press("start")
            until(lambda: tab.said("[2/2]", m) or tab.over(m), 30)
            keys, over = tab.keys(), tab.over(m)
            check("9 '전체' 의 둘째 하위 판이 도는 동안에도 [중지] 를 누를 수 있다", not over and keys == [False, True], {"아직 도나": not over, "[시작, 중지] 를 누를 수 있나": keys, "기록": tab.tail(m, 3)})
            until(lambda: tab.over(m), 30)
            tab.calm()
            gate.wait = 0.0
            one_at_a_time(p, "discord", [gate])
            got = run(60, "", "all")
            check("9 동시 1개 — '전체' 가 1분 안에 스스로 끝난다", got["끝났나"], got)
            check("9 끝의 상태는 '오류' 다", got["끝났나"] and got["끝의 상태"] == "오류" and got["[시작, 중지]"] == [True, False], got)
            if got["끝났나"]:
                tab.calm()
            else:                             # 옛 판 — 서 있는 판은 자리가 셋으로 돌아가면(아래) 풀린다
                tab.press("stop")
                time.sleep(1)

            # 아무 설정도 바꾸지 않은 '자동'(디스코드는 셋)에서 줄 넷 — 바깥 셋이 자리를 하나씩 쥐면 안쪽이 들어갈 자리가 없다. 거절을 늦춰 줄들이 겹치게 한다
            one_at_a_time(p, "discord", [gate], on=False)
            gate.wait = 0.5
            tab.form(discord_server="", discord_channel="", discord_type="all")
            p.eval("""(function(){ platformTargets.discord = [1, 2, 3, 4].map(i => ({ target: '100' + i + '/200' + i, enabled: true, accountIdx: 'all', options: {} }));
                      renderPlatformTargetList('discord'); saveConfig(); return true; })()""")
            time.sleep(0.6)
            n0, m = len(gate.api), now_ms()
            tab.press("start")
            ends = lambda: [bool(tab.ended(i, m)) for i in range(4)]
            until(lambda: all(ends()), 25, 0.3)
            fresh = gate.api[n0:]
            check("9 '자동' 에서도 — '전체' 줄 넷이 서로의 자리를 기다리며 서지 않는다", all(ends()) and fresh,
                  {"끝난 줄": ends(), "거절된 연결": len(fresh), "마지막 연결": "%.0f초 전" % (time.time() - fresh[-1]["at"]) if fresh else "없음",
                   "줄": [tab.row(i).get("state") for i in range(4)], "기록": tab.tail(m, 4)})
            bye(check, "C", p)
    finally:
        gate.close()
        tls.close()


# ── D ─────────────────────────────────────────────────────────────────────
def part_d(check) -> None:
    with main_page("D") as p:
        time.sleep(1.0)
        tab, w, save = twitter(p, "flags-d")
        w.st["page"] = 4
        w.save()
        every = newest(w)

        def watch(who: str) -> bool:
            """内閣会를 켜고(감시 하나) 그 폴링이 X 에 묻기 시작할 때까지"""
            p.eval("""(function(who, path){ naikakukaiWatches = [{ platform: 'twitter', target: who, path: path }];
                      naikakukaiOptions = { twitter: { type: 'tweets', excel: true, downloadMedia: false, realCaptureMode: 'off' } };
                      renderNaikakukaiList(); saveConfig(); startNaikakukai(); return true; })(%s, %s)""" % (json.dumps(who), json.dumps(str(save))))
            return bool(until(lambda: asked(w, who, "search"), 30))

        # ── 10 ── 끄면 폴링만
        m = now_ms()
        polled = watch("watched")
        tab.rows([{"target": "carol", "options": LONG}])
        both = until(lambda: asked(w, "carol", "search"), 30)
        n0 = len(asked(w, "watched"))
        p.eval("stopNaikakukai()")
        time.sleep(5)
        more, seen, keys, row = len(asked(w, "watched")) - n0, len(asked(w, "carol")), tab.keys(), tab.row()
        check("10 内閣会를 끄면 돌던 폴링이 멈춘다", polled and both and more <= 1 and tab.said("内閣会 중지됨", m, "naikakukai"),
              {"폴링이 돌았나": polled, "끈 뒤의 요청": more, "기록": " | ".join(tab.log(m, "naikakukai")[-3:])})
        check("10 그동안 사용자의 줄은 돌고 그 [중지] 를 누를 수 있다", row.get("state") == "running" and keys[1] is True, {"줄": row, "[시작, 중지] 를 누를 수 있나": keys})
        end = until(lambda: tab.ended(0, m), 60, 0.3)
        time.sleep(0.6)
        ids = book(save, "carol")
        check("10 사용자가 시작한 줄은 이어진다 — 끝까지 받고 장부에 모두", bool(end) and not end.get("stopped") and tab.row().get("state") == "done" and ids == every
              and tab.keys() == [True, False], {"줄의 끝": end, "줄": tab.row(), "장부": "%d / %d" % (len(ids), len(every)), "끄고 5초까지의 요청": seen, "[시작, 중지]": tab.keys()})
        tab.calm()

        # 거꾸로 — 줄이 끝나도 폴링은 이어진다(1 과 같은 까닭: 폴링의 깃발도 'twitter' 다)
        m = now_ms()
        polled = watch("watchedtwo")
        tab.rows([{"target": "carol", "options": QUICK}])
        end = until(lambda: tab.ended(0, m), 30)
        n0 = len(asked(w, "watchedtwo"))
        until(lambda: len(asked(w, "watchedtwo")) >= n0 + 3, 12)
        more = len(asked(w, "watchedtwo")) - n0
        check("10 줄이 끝나도 内閣会의 폴링은 이어진다", polled and bool(end) and more >= 3, {"폴링이 돌았나": polled, "줄의 끝": end, "그 뒤의 요청": more})
        p.eval("stopNaikakukai(); naikakukaiWatches = []; naikakukaiOptions = {}; renderNaikakukaiList(); platformTargets.twitter = [];"
               " renderPlatformTargetList('twitter'); saveConfig(); true")
        tab.calm()
        bye(check, "D", p)


PART = {"A": part_a, "B": part_b, "D": part_d, "C": part_c}


def inner(part: str) -> int:
    """갈래 하나를 떠 있는 사본에서 — 도중에 무너져도 까닭을 판정 줄로 남긴다"""
    check = C.Checks()
    try:
        PART[part](check)
    except Exception as e:
        at = traceback.extract_tb(e.__traceback__)
        mine = [f for f in at if f.filename == __file__] or at
        check("%s 갈래가 끝까지 돈다" % part, False, "%s: %s (%d번째 줄 · 앱은 %s)" % (type(e).__name__, str(e)[:300], mine[-1].lineno,
                                                                          "살아 있다" if C.iso_alive() else "꺼졌다"))
    return 0 if check.ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="수집 깃발 — 나란히 도는 판 · 멈춤 · 끝의 상태")
    ap.add_argument("--part", default="A,B,C,D", help="고른 갈래만(쉼표로) — A 트위터 · B 텀블러 · C 디스코드 · D 内閣会")
    ap.add_argument("--inner", choices=sorted(PART), help=argparse.SUPPRESS)      # 이 파일이 스스로 부른다(갈래 하나를 떠 있는 사본에서)
    a = ap.parse_args()
    if a.inner:
        return inner(a.inner)
    want = [x.strip().upper() for x in a.part.split(",") if x.strip()]
    if not want or set(want) - set(PART):
        ap.error("--part 는 A · B · C · D 가운데서")
    check = C.Checks()
    up = False
    try:
        for part in (x for x in PART if x in want):
            if not up:
                if not C.iso_start():
                    return 2
                up = True
            print("── %s · %s" % (part, TITLE[part]), flush=True)
            t0 = time.time()
            child = subprocess.Popen([sys.executable, "-B", str(Path(__file__).resolve()), "--inner", part])
            try:
                code = child.wait(LIMIT[part])
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
                code = None
            if code is None:
                check("%s 갈래가 %d초 안에 끝난다" % (part, LIMIT[part]), False, "굳었다 — 사본을 끄고 다음 갈래로")
            elif code:
                check.ok = False
            print("   %s 갈래 %.0f초" % (part, time.time() - t0), flush=True)
            if code is None or not C.iso_alive():      # 굳었거나 꺼진 사본은 버린다 — 다음 갈래는 새 사본에서
                C.keep_log("run_flags_%s_app.log" % part)
                C.iso_stop()
                up = False
    finally:
        if up:
            C.keep_log("run_flags_app.log")
            C.iso_stop()
    return check.summary()


if __name__ == "__main__":
    sys.exit(main())
