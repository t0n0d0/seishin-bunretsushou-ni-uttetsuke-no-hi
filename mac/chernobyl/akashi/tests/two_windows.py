#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""창이 둘일 때 — 본 창과 별도 창(텀블러 · 스핀스핀)이 설정을 따로 들고도 서로의 것을 지우거나 되돌리지 않는가(검토 15회차).

    python3 akashi/tests/two_windows.py        # 혼자(약 2분)

별도 창은 앱 메뉴 '기능' 과 같은 길(backend.openFeatureWindow → MainWindow::openFeatureWindow)로 진짜로 연다.

  1 여는 것만으로 바뀌던 것 — 본 창의 '이어서 수집' · 대상마다의 '이어서' · NAS 백업 스위치가 그대로다. 켤 때의 정비(시작 기록 · 토큰
    새로고침)는 되풀이하지 않는다
  2 계정 · 대상 — 텀블러 창에서 넣은 것과 본 창에서 넣은 것이 설정 파일과 두 창에 모두 남는다. 한쪽에서 지우면 다른 쪽의 다음 저장이
    되살리지 않는다(예전엔 나중에 저장한 창이 제 것 모두를 보내 남의 것을 지웠다)
  3 폼 칸 — 별도 창에서 고친 칸이 본 창에도, 그 뒤 본 창의 저장이 되돌리지 않는다
  4 여럿 받기 — 도는 사이에 별도 창을 열어도 모든 대상의 결과가 목록과 설정 파일에 적힌다. 새 창의 시작 · 중지 단추가 도는 판과 같다
  5 [새트윗확인] 의 대상을 나중에 연 창도 안다
  6 없어진 계정 표시(_nkGone) — 저장은 한 번뿐이고 두 창 모두에 보인다
  7 껐다 켜면 '이어서' 와 NAS 백업은 꺼진 채로(안전장치) · 나머지 설정은 그대로
네트워크 · 진짜 계정 없음(가짜 X). 모든 자료는 지어낸 것이다.
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import early_stop as T  # noqa: E402  (World · NOW · HOUR · C)

C = T.C
sys.path.insert(0, str(HERE.parent))
from lib import paths  # noqa: E402
from lib.cdp import Page, page_targets  # noqa: E402

READY = "typeof _configLoaded !== 'undefined' && !!_configLoaded && typeof _formLoaded !== 'undefined' && !!_formLoaded && !!window.backend"


def cfg() -> dict:
    """설정 파일 — 앱이 막 바꿔 쓰는 순간과 겹치면 다시"""
    p = paths.data_dir(C.ISO / "home") / paths.CONFIG_NAME
    for _ in range(20):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            time.sleep(0.1)
    return {}


def until(f, secs: float = 8.0, step: float = 0.2):
    """f() 가 참이 될 때까지 — 마지막 값"""
    t0 = time.time()
    v = f()
    while not v and time.time() - t0 < secs:
        time.sleep(step)
        v = f()
    return v


def open_window(p, tab: str, title: str, secs: float = 60.0):
    """별도 창을 열고 그 화면에 붙는다(설정과 폼을 받을 때까지 기다림). 못 열면 None"""
    p.eval("backend.openFeatureWindow(%s, %s)" % (json.dumps(tab), json.dumps(title)))
    t = until(lambda: next((x for x in page_targets(C.PORT) if "window=" + tab in x.get("url", "")), None), secs)
    if not t:
        return None
    pg = Page(t["webSocketDebuggerUrl"], reconnect=True)
    C.watch_errors(pg)
    if not until(lambda: pg.eval(READY, retry=True), secs):
        return None
    pg.mark()
    return pg


def main() -> int:
    check = C.Checks()
    if not C.iso_start():
        return 2
    home = C.ISO / "home"
    ov = C.paths.data_dir(home) / "script_overrides"
    ov.mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / "fake_x_daemon.py", ov / "twitter_daemon.py")
    base = C.ISO / "tmp" / "two-windows"
    shutil.rmtree(base, ignore_errors=True)
    save, bk = base / "save", base / "backup"
    for d in (save, bk):
        d.mkdir(parents=True)
    w = T.World(home)
    for i in range(40):
        w.add_tweet(T.NOW - 20 * 24 * T.HOUR + i * 6 * T.HOUR)
    w.save()
    extra = []   # 연 별도 창들
    try:
        with C.page() as p:
            time.sleep(1.5)
            # ── 준비 ── 화면에서 하는 것과 같은 함수로
            p.eval("""(function(save, bk){
                accounts.twitter = [{name:'akashi', auth_token:'akashi-test-token', ct0:'akashi-test-ct0'}];
                platformTargets.twitter = [{target:'tgt', enabled:true, accountIdx:'all', options:{saveProgress:true}},
                                           {target:'second', enabled:true, accountIdx:'all', options:{}}];
                renderAccounts('twitter'); renderPlatformTargetList('twitter'); saveConfig();
                const set = (id, v) => { const e = document.getElementById(id); if (e.type === 'checkbox') e.checked = v; else e.value = v; };
                set('twitter-path', save); set('twitter-progress', true); set('twitter-media', false); set('twitter-real-capture', false);
                set('twitter-type', 'tweets'); set('twitter-mode', 'all');
                _doSaveForm();
                set('backup-path', bk); set('backup-enabled', true); onBackupToggle(document.getElementById('backup-enabled'));
                return true; })(%s, %s)""" % (json.dumps(str(save)), json.dumps(str(bk))))
            until(lambda: cfg().get("backupEnabled") is True and cfg().get("formData", {}).get("twitter-progress") is True)
            c0 = cfg()
            check("준비 — 이어서 · 대상의 이어서 · NAS 백업을 켠 설정이 저장됐다", c0.get("backupEnabled") is True
                  and c0["formData"].get("twitter-progress") is True
                  and c0["platformTargets"]["twitter"][0]["options"] == {"saveProgress": True}, c0.get("platformTargets"))
            syslog = C.ISO / "tmp" / "work" / "system.log"        # 임시 저장 폴더(iso.py 가 정한 tempDir) 바로 아래 — 켤 때마다 새로 쓴다
            until(syslog.is_file)
            stamp = syslog.stat().st_mtime_ns if syslog.is_file() else None
            starts = "((document.getElementById('settings-log')||{}).innerText||'').split('자동 추출 불가').length - 1"
            n0 = p.eval(starts)

            # ── 1. 열기만 해도 바뀌던 것 ──
            tb = open_window(p, "tumblr", "Tumblr")
            if not check("1 별도 창(텀블러)이 열리고 설정을 받았다", tb is not None):
                return check.summary()
            extra.append(tb)
            time.sleep(3)          # 예전 앱은 1초 뒤 토큰을 다시 읽었다
            state = """({resume: document.getElementById('twitter-progress').checked, bk: document.getElementById('backup-enabled').checked,
                         opt: (platformTargets.twitter[0].options||{}).saveProgress, win: window._winId})"""
            a, b, c1 = p.eval(state), tb.eval(state), cfg()
            check("1 본 창의 '이어서 수집' · 대상의 이어서 · NAS 백업이 그대로", a["resume"] is True and a["bk"] is True and a["opt"] is True, a)
            check("1 새 창에도 같은 값으로 보인다 · 두 창의 이름표는 다르다", b["resume"] is True and b["bk"] is True and b["opt"] is True
                  and a["win"] != b["win"], b)
            check("1 설정 파일도 그대로(백업 · 이어서)", c1.get("backupEnabled") is True and c1["formData"].get("twitter-progress") is True
                  and c1["platformTargets"]["twitter"][0]["options"] == {"saveProgress": True}, c1.get("platformTargets"))
            check("1 켤 때의 정비를 되풀이하지 않는다(시작 기록 · 토큰 새로고침)", stamp is not None and syslog.stat().st_mtime_ns == stamp
                  and p.eval(starts) == n0, (n0, p.eval(starts)))

            # ── 2. 계정 · 대상 ──
            tb.eval("""(function(){ accounts.tumblr = [{name:'tb-acct', cookie:'akashi-fake'}]; renderAccounts('tumblr'); saveConfig();
                       document.getElementById('tumblr-target').value = 'tb-one'; addPlatformTarget('tumblr');
                       document.getElementById('tumblr-target').value = 'tb-two'; addPlatformTarget('tumblr'); return true; })()""")
            names = "(platformTargets.%s||[]).map(e => e.target)"
            until(lambda: p.eval(names % "tumblr") == ["tb-one", "tb-two"])
            check("2 텀블러 창에서 넣은 계정 · 대상이 본 창에도", p.eval(names % "tumblr") == ["tb-one", "tb-two"]
                  and p.eval("(accounts.tumblr||[]).length") == 1, p.eval(names % "tumblr"))
            p.eval("(function(){ document.getElementById('twitter-target').value = 'third'; addPlatformTarget('twitter');"
                   " document.getElementById('twitter-target').value = ''; return true; })()")
            until(lambda: "third" in tb.eval(names % "twitter"))
            c2 = cfg()
            got = {k: [e["target"] for e in v] for k, v in c2.get("platformTargets", {}).items() if v}
            check("2 그 뒤 본 창이 저장해도 설정 파일에 모두 남는다", got == {"twitter": ["tgt", "second", "third"], "tumblr": ["tb-one", "tb-two"]}
                  and len(c2["accounts"].get("tumblr", [])) == 1 and len(c2["accounts"].get("twitter", [])) == 1, got)
            check("2 본 창에서 넣은 대상이 텀블러 창에도", tb.eval(names % "twitter") == ["tgt", "second", "third"], tb.eval(names % "twitter"))
            # 한쪽에서 지운 것을 다른 쪽의 다음 저장이 되살리지 않는다
            tb.eval("(function(){ window.confirm = () => true; platformTargets.tumblr.splice(0, 1); renderPlatformTargetList('tumblr'); saveConfig(); return true; })()")
            until(lambda: p.eval(names % "tumblr") == ["tb-two"])
            p.eval("(function(){ platformTargets.twitter.pop(); renderPlatformTargetList('twitter'); saveConfig(); return true; })()")
            until(lambda: len(cfg()["platformTargets"].get("twitter", [])) == 2)
            time.sleep(0.6)
            c3 = cfg()
            check("2 텀블러 창에서 지운 대상을 본 창의 저장이 되살리지 않는다", [e["target"] for e in c3["platformTargets"].get("tumblr", [])] == ["tb-two"]
                  and p.eval(names % "tumblr") == ["tb-two"], c3["platformTargets"].get("tumblr"))

            # ── 3. 폼 칸 ──
            tb.eval("(function(){ document.getElementById('tumblr-path').value = '~/Downloads/akashi-tb'; _doSaveForm(); return true; })()")
            until(lambda: p.eval("document.getElementById('tumblr-path').value") == "~/Downloads/akashi-tb")
            p.eval("(function(){ document.getElementById('twitter-count').value = '0'; _doSaveForm(); return true; })()")
            time.sleep(0.6)
            check("3 별도 창에서 고친 저장 경로가 본 창 · 설정 파일에 남는다", p.eval("document.getElementById('tumblr-path').value") == "~/Downloads/akashi-tb"
                  and cfg()["formData"].get("tumblr-path") == "~/Downloads/akashi-tb", cfg()["formData"].get("tumblr-path"))

            # ── 4. 여럿 받기 ── 두 대상을 받는 사이에 다른 별도 창을 연다. 가짜 X 가 답을 늦추지 않으므로 많은 글로 시간을 번다
            for i in range(200):
                w.add_tweet(T.NOW - 100 * 24 * T.HOUR + i * 5 * T.HOUR)
            w.st["page"] = 10
            w.save()
            w.clear_requests()
            p.eval("(function(){ platformTargets.twitter.forEach(e => { delete e.last; e.options = {}; }); document.getElementById('twitter-progress').checked = false;"
                   " _doSaveForm(); saveConfig(); switchTab('twitter'); startTwitter(); return true; })()")
            running = until(lambda: len(w.requests()) > 2, 60, 0.05)
            keep = p.eval("window._akEntry = platformTargets.twitter[0], _multis.twitter && _multis.twitter.queue[0] === platformTargets.twitter[0]")
            sp = open_window(p, "spinspin", "SpinSpin")
            if sp:
                extra.append(sp)
            busy = p.eval("Object.values((_multis.twitter||{}).states||{}).some(s => s === 'running')")
            check("4 받는 사이에 별도 창(스핀스핀)이 열렸다", bool(running) and sp is not None and busy is True, (running, sp is not None, busy))
            btn = "[document.getElementById('twitter-start-btn').disabled, document.getElementById('twitter-stop-btn').disabled]"
            if sp:
                check("4 나중에 연 창의 시작 · 중지 단추가 도는 판과 같다", sp.eval(btn) == [True, False], sp.eval(btn))
            check("4 대기열이 쥔 대상은 목록의 그 물건 그대로다(결과가 적힐 자리)", keep is True
                  and p.eval("platformTargets.twitter[0] === window._akEntry") is True, keep)
            done = until(lambda: p.eval("Object.values(_multis.twitter.states).every(s => s === 'done' || s === 'error')", retry=True), 420, 1.0)
            until(lambda: all((e.get("last") or {}).get("status") for e in cfg()["platformTargets"]["twitter"]), 15)
            res = [(e["target"], (e.get("last") or {}).get("status")) for e in cfg()["platformTargets"]["twitter"]]
            check("4 두 대상의 결과가 모두 목록과 설정 파일에 적힌다", done is True and res == [("tgt", "done"), ("second", "done")]
                  and p.eval("platformTargets.twitter.map(e => (e.last||{}).status)") == ["done", "done"], res)
            until(lambda: tb.eval(btn) == [False, True], 20)
            check("4 끝나면 모든 창의 단추가 되돌아온다", p.eval(btn) == [False, True] and tb.eval(btn) == [False, True]
                  and (sp is None or sp.eval(btn) == [False, True]), (p.eval(btn), tb.eval(btn)))

            # ── 5. 새트윗확인의 대상 ── 하나씩 받은 뒤, 창을 닫았다 다시 열어도 안다
            w.st["own"] = w.st["own"][:20]
            w.save()
            p.eval("(function(){ const t = document.getElementById('twitter-target'); t.value = 'tgt'; startTwitter(); t.value = ''; return true; })()")
            until(lambda: p.eval("_checkNewRuns.twitter === 'tgt' && !document.getElementById('twitter-checknew-btn').disabled", retry=True), 240, 0.5)
            if sp:
                sp.cmd("Runtime.evaluate", {"expression": "setTimeout(() => window.close(), 50)"})
                until(lambda: not any("window=spinspin" in x.get("url", "") for x in page_targets(C.PORT)), 10)
            pg2 = next((x for x in page_targets(C.PORT) if "window=spinspin" in x.get("url", "")), None)
            tail = tb.eval("[_checkNewRuns.twitter, document.getElementById('twitter-checknew-btn').disabled]")
            check("5 열려 있던 별도 창도 볼 대상을 안다", tail == ["tgt", False], tail)
            if pg2 is None:      # 정말 닫혔을 때만 — 스크립트로 닫히지 않는 판이면 이 줄은 건너뛴다(아래 6번이 새 창을 연다)
                sp = open_window(p, "spinspin", "SpinSpin")
                if sp:
                    extra.append(sp)
                    v = sp.eval("[_checkNewRuns.twitter, document.getElementById('twitter-checknew-btn').disabled]")
                    check("5 나중에 연 창도 볼 대상을 안다", v == ["tgt", False], v)
            else:
                late = open_window(p, "asked", "Asked")
                if late:
                    extra.append(late)
                    v = late.eval("[_checkNewRuns.twitter, document.getElementById('twitter-checknew-btn').disabled]")
                    check("5 나중에 연 창도 볼 대상을 안다", v == ["tgt", False], v)

            # ── 6. 없어진 계정 표시 ── 백엔드가 부르는 것과 같은 함수로. 저장은 본 창만, 한 번
            p.eval("""(function(){ naikakukaiWatches.push({platform:'twitter', target:'goneone', path:%s}); saveConfig(); renderNaikakukaiList(); return true; })()"""
                   % json.dumps(str(save)))
            until(lambda: tb.eval("(naikakukaiWatches||[]).length") == 1)
            hook = "(function(){ window._akSaves = 0; const o = window.applyConfigPatch; window.applyConfigPatch = function(f, k, b){ if (k.indexOf('naikakukaiWatches') >= 0) window._akSaves++; return o(f, k, b); }; return true; })()"
            tb.eval(hook)
            p.eval(hook)
            p.eval("_nkGone('twitter', 'goneone', {reason:'deleted', at: %d, checks: 1})" % int(time.time() * 1000))
            until(lambda: tb.eval("!!(naikakukaiWatches[0]||{}).gone"))
            time.sleep(0.8)
            n = [p.eval("window._akSaves"), tb.eval("window._akSaves")]
            check("6 없어진 계정 표시 — 저장은 한 번 · 두 창 모두에 보인다", n == [1, 1] and tb.eval("naikakukaiWatches[0].gone.reason") == "deleted"
                  and (cfg().get("naikakukaiWatches") or [{}])[0].get("gone", {}).get("reason") == "deleted", n)

            # ── 7. 껐다 켜기 ── 이어서 · 백업을 다시 켜 둔 채
            p.eval("""(function(){ const e = document.getElementById('twitter-progress'); e.checked = true; _doSaveForm();
                       platformTargets.twitter[0].options = {saveProgress:true, count:3}; saveConfig(); return true; })()""")
            until(lambda: cfg()["formData"].get("twitter-progress") is True
                  and cfg()["platformTargets"]["twitter"][0].get("options", {}).get("count") == 3)
            errs = C.page_errors(p) + [e for x in extra[:1] for e in C.page_errors(x)]
            check("화면 JS 오류 없음(두 창)", not errs, errs[:3])
            before = cfg()
        C.iso_stop(wipe=False)
        if not check("7 앱을 다시 켰다", C.iso_start(wipe_first=False)):
            return check.summary()
        with C.page() as p:
            until(lambda: p.eval(READY, retry=True), 30)
            time.sleep(1.0)
            v = p.eval("""({resume: document.getElementById('twitter-progress').checked, bk: document.getElementById('backup-enabled').checked,
                            opt: platformTargets.twitter[0].options, tb: (platformTargets.tumblr||[]).map(e => e.target),
                            acc: [(accounts.twitter||[]).length, (accounts.tumblr||[]).length], w: naikakukaiWatches.length})""")
            now = cfg()
            check("7 '이어서' · 대상의 이어서 · NAS 백업은 꺼진 채로 시작한다(다른 옵션은 그대로)", v["resume"] is False and v["bk"] is False
                  and v["opt"] == {"count": 3} and now.get("backupEnabled") is not True and now["formData"].get("twitter-progress") is False, v)
            check("7 나머지 설정은 그대로 — 계정 · 대상 · 감시", v["tb"] == ["tb-two"] and v["acc"] == [1, 1] and v["w"] == 1
                  and [e["target"] for e in now["platformTargets"]["twitter"]] == [e["target"] for e in before["platformTargets"]["twitter"]], v)
    finally:
        for x in extra:
            try:
                x.close()
            except OSError:
                pass
        C.keep_log("two_windows_app.log")
        C.iso_stop()
    return check.summary()


if __name__ == "__main__":
    sys.exit(main())
