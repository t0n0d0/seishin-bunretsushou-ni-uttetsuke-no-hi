#!/usr/bin/env python3
"""합치기 뒤 보류와 '새 트윗 확인' — 격리 사본 + 가짜 X(fake_x_daemon.py). 네트워크 · 진짜 계정 없음(검토 14회차).

  A  '새 트윗 확인' 은 마지막 수집이 실제로 저장한 곳과 견준다 — 설정(twitter-path)과 다른 곳에 저장했어도(1번 디스크가 모자라 보조 경로로
     넘어간 판 · 제 경로로 받는 内閣会 감시와 같은 상태) 거절하지 않는다. 설정과 견주던 때는 다시 수집해도 늘 거절했다
  B  저장 경로를 바꾸면 옛 계정 폴더를 버린다 · 수집이 도는 사이에 바꿨으면 끝난 뒤 거절한다(10회차 규칙은 그대로)
  C  보류 — 링크 철자로 같은 곳을 받는 감시는 쉰다. 경로는 화면 스레드가 아니라 뒤에서 재고, 답이 오면 다음 틱(15초)을 기다리지 않고
     바로 이어 보류가 아닌 감시를 돌린다
"""
import json, os, shutil, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import early_stop as T  # noqa: E402  (World · xlsx_ids · NOW · HOUR · C)

C = T.C
DONE = ("완료", "오류", "중지됨", "Error", "Done", "Stopped")


def log_text(p, plat="twitter"):
    return p.eval("(document.getElementById('%s-log')||{}).innerText||''" % plat, retry=True) or ""


def wait_log(p, want, secs, plat="twitter"):
    """기록에 want(하나라도) 가 나올 때까지 — 걸린 초와 그때의 기록"""
    t0 = time.time()
    while time.time() - t0 < secs:
        txt = log_text(p, plat)
        if any(x in txt for x in want):
            time.sleep(0.6)
            return time.time() - t0, log_text(p, plat)
        time.sleep(0.25)
    return None, log_text(p, plat)


def main() -> int:
    check = C.Checks()
    if not C.iso_start():
        return 2
    home = C.ISO / "home"
    data = C.paths.data_dir(home)
    ov = data / "script_overrides"
    ov.mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / "fake_x_daemon.py", ov / "twitter_daemon.py")
    base = C.ISO / "tmp" / "holds-e2e"
    shutil.rmtree(base, ignore_errors=True)
    form, save, moved, late = base / "form", base / "saved", base / "moved", base / "late"
    for d in (form, save, moved, late):
        d.mkdir(parents=True)
    w = T.World(home)
    for i in range(30):
        w.add_tweet(T.NOW - 12 * 24 * T.HOUR + i * 6 * T.HOUR)
    w.save()

    def set_path(p, d):
        p.eval("(function(v){document.getElementById('twitter-path').value=v; backend.saveFormData(JSON.stringify({'twitter-path': v})); return 1})(%s)"
               % json.dumps(str(d)))
        time.sleep(0.8)

    def clear(p):
        p.eval("(function(){var e=document.getElementById('twitter-log'); if(e) e.innerHTML=''; return true;})()")

    def idle(p):
        return p.eval("(function(){var b=document.getElementById('twitter-stop-btn');return !b||b.disabled;})()", retry=True) is True

    def start(p, **extra):
        cfg = {"platform": "twitter", "target": "tgt", "type": "tweets", "path": str(save),
               "accounts": [{"auth_token": "akashi-test-token", "ct0": "akashi-test-ct0"}], "stopAfterKnown": 5,
               "realCapture": False, "downloadMedia": False, "excel": True, "mode": "all", "resumeMode": "both",
               "saveProgress": False, "count": 0}
        cfg.update(extra)
        w.clear_requests()
        clear(p)
        p.eval("(typeof platformStats!=='undefined') && (platformStats.twitter = {status: 'akashi-wait'}) && true")
        p.eval("backend.startCollection(%s)" % json.dumps(json.dumps(cfg)))

    def finish(p):
        t0 = time.time()
        while time.time() - t0 < 60 and C.platform_stats(p, "twitter").get("status") == "akashi-wait":
            time.sleep(0.3)
        st, _ = C.wait_status(p, "twitter", DONE, 600, step=0.5)
        t0 = time.time()
        while not idle(p) and time.time() - t0 < 120:
            time.sleep(0.5)
        time.sleep(3)   # 끝자락(표시 되돌리기 · 엑셀)
        return st

    with C.page() as p:
        # 확인은 계정을 지금 설정에서 가져온다(검토 16회차) — 목록에 없는 계정으로 받은 뒤에는 거절하는 것이 맞다
        p.eval("(function(){ accounts.twitter = [{name:'akashi', auth_token:'akashi-test-token', ct0:'akashi-test-ct0'}]; saveConfig(); return true; })()")
        time.sleep(0.8)
        # ── A. 설정과 다른 곳에 저장한 수집 뒤의 '새 트윗 확인' ──
        set_path(p, form)
        start(p)
        st = finish(p)
        got = T.xlsx_ids(save / "twitter" / "tgt" / "tgt_complete.xlsx")
        check("A 설정(form)과 다른 곳(saved)에 저장한 수집이 끝났다", (st or {}).get("status") in ("완료", "Done") and len(got) == 30, (st, len(got)))
        w.add_tweet(T.NOW - T.HOUR)
        w.save()
        w.clear_requests()
        clear(p)
        p.eval("checkNewTwitter()")
        _, txt = wait_log(p, ("새 트윗 1개 (RT포함)", "밖입니다", "안에 없습니다", "새 트윗 없음", "계정 폴더가 없습니다", "실패"), 60)
        check("A 거절하지 않고 새 글 하나를 찾는다 — 마지막 수집이 저장한 곳과 견준다", "새 트윗 1개 발견" in txt and "기억한 계정 폴더" not in txt, txt[-260:])
        check("A 그 수집이 저장한 폴더에서 이어 본다 · 설정의 폴더에는 만들지 않는다", (save / "twitter" / "tgt" / "media").is_dir()
              and not (form / "twitter").exists(), sorted(x.name for x in form.iterdir()))
        # ── B. 저장 경로를 바꾸면 ──
        time.sleep(1.5)
        set_path(p, moved)
        w.clear_requests()
        txt0 = log_text(p)
        clear(p)
        p.eval("checkNewTwitter()")
        _, txt = wait_log(p, ("아직 수집된 트윗이 없습니다", "밖입니다", "새 트윗 없음", "발견"), 30)
        check("B 저장 경로를 바꾼 뒤 — 기억한 옛 계정 폴더를 버렸다(요청도 없음)", "버렸습니다" in txt0 and "아직 수집된 트윗이 없습니다" in txt
              and not w.requests(), (txt0[-120:], txt[-160:]))
        # 수집이 도는 사이에 바꿈 — 수집기의 기억은 건드리지 못하지만 '마지막 경로' 가 지금 설정이 되어, 끝난 뒤 거절한다
        for i in range(60):
            w.add_tweet(T.NOW - 400 * 24 * T.HOUR + i * 48 * T.HOUR)
        w.save()
        start(p, stopAfterKnown=0)
        t0 = time.time()
        while not w.requests() and time.time() - t0 < 60:
            time.sleep(0.1)
        set_path(p, late)
        mid = C.platform_stats(p, "twitter").get("status")
        still = mid not in DONE and not idle(p)
        finish(p)
        w.clear_requests()
        clear(p)
        p.eval("checkNewTwitter()")
        _, txt = wait_log(p, ("밖입니다", "아직 수집된 트윗이 없습니다", "새 트윗 없음", "발견"), 30)
        check("B 수집이 도는 사이에 경로를 바꿨으면 — 끝난 뒤 옛 폴더에 받지 않고 다시 수집하라고 한다", still and "밖입니다" in txt and not w.requests(),
              (mid, still, txt[-200:]))

    # ── C. 보류 ── 앱이 꺼진 사이에 보류 하나를 적어 둔다(옮기기가 끝나고 저장 경로를 아직 바꾸지 않은 상태)
    C.iso_stop(wipe=False)
    src, link, live = base / "src", base / "src-link", base / "live"
    (src / "twitter" / "heldlink").mkdir(parents=True)
    live.mkdir()
    os.symlink(src, link)
    s = os.stat(src)
    (data / "consolidate_holds.json").write_text(json.dumps([{
        "runId": "akashi-hold", "kind": "move", "roots": [str(src)], "ids": ["%d:%d" % (s.st_dev, s.st_ino)], "platforms": ["twitter"],
        "released": [], "at": "2026-12-23T00:00:00"}]), encoding="utf-8")
    if not check("C 앱을 다시 켰다(보류 하나를 적어 둔 채)", C.iso_start(wipe_first=False)):
        return check.summary()
    with C.page() as p:
        time.sleep(1.5)
        # 링크 철자의 감시를 먼저 — 보류를 몰라보면 이것부터 돈다
        p.eval("""(function(a, b){ accounts.twitter = [{name:'akashi', auth_token:'akashi-test-token', ct0:'akashi-test-ct0'}];
                  naikakukaiWatches = [{platform:'twitter', target:'heldlink', path:a}, {platform:'twitter', target:'tgt', path:b}];
                  saveConfig(); renderNaikakukaiList(); switchTab('naikakukai'); consolidateHoldsRefresh(); return true; })(%s, %s)"""
               % (json.dumps(str(link)), json.dumps(str(live))))
        t0 = time.time()
        while time.time() - t0 < 8 and not p.eval("consolidateWatchHeld(naikakukaiWatches[0])"):
            time.sleep(0.1)
        check("C 화면 — 링크 철자의 감시만 '보류' 로 보인다(경로를 뒤에서 잰 뒤)", p.eval("consolidateWatchHeld(naikakukaiWatches[0])") is True
              and p.eval("consolidateWatchHeld(naikakukaiWatches[1])") is False, "%.1fs" % (time.time() - t0))
        time.sleep(11)      # 재어 둔 정체가 묵게(10초) — 틱이 '모름' 에서 시작한다
        w.clear_requests()
        p.eval("startNaikakukai()")      # 기록 칸을 비우지 않는다 — 보류의 까닭은 화면이 그 감시를 처음 보류로 그릴 때 한 번만 적힌다
        took, txt = wait_log(p, ("폴링 → twitter / ",), 40, "naikakukai")
        check("C 보류가 아닌 감시가 다음 틱(15초)을 기다리지 않고 바로 돈다", took is not None and took < 9 and "폴링 → twitter / tgt" in txt,
              (None if took is None else round(took, 1), txt[-300:]))
        time.sleep(17)      # 틱 하나 더
        txt = log_text(p, "naikakukai")
        check("C 링크 철자로 옮긴 곳을 받는 감시는 돌지 않는다 · 까닭이 기록에 있다", "폴링 → twitter / heldlink" not in txt
              and "heldlink — 합치기로 옮긴 곳(" in txt and txt.count("heldlink — 합치기로 옮긴 곳(") == 1, txt[-400:])
        asked = [r for r in w.requests() if "heldlink" in json.dumps(r)]
        check("C 그 대상에게는 요청도 없다", not asked, asked[:3])
        p.eval("stopNaikakukai()")
        errs = C.page_errors(p)
        check("화면 JS 오류 없음", not errs, errs[:3])
    C.keep_log("holds_app.log")
    C.iso_stop()
    return check.summary()


if __name__ == "__main__":
    sys.exit(main())
