#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""핸드폰 폭 화면의 동작(검토 15회차 24 · 26 · 27 · 28) — 격리 사본, 네트워크 없음. 배치 · 글자 대비는 inspect_all.py 가 본다.

    python3 akashi/tests/phone_ui.py             # 혼자(약 1분)

  1 다른 탭에 있는 동안 끝난 수집의 '완료' 점은 그 결과를 보면 없어진다 — 설정 쪽만 봤을 때는 남는다
  2 낮은 창(높이 480~640)에서도 대화 상자의 단추를 모두 누를 수 있다(예전엔 아래 단추가 창 밖으로 나가 닿지 않았다) —
    자가진단 알림 띠를 일부러 띄운 채 잰다(그 띠가 대화 상자 위에 떠 [적용] 을 덮던 것을 이 시험이 찾았다)
  3 적던 '정리할 곳' 은 뒤에서 정리가 시작돼도 남는다
  4 일괄 다운로드 — 계정을 모두 고를 수 있고(넷이 넘어도), 고른 계정으로 받는다 · 지금 탭의 플랫폼으로 열린다 ·
    넣어 둔 대상이 있으면 그 플랫폼 그대로이고 그 사이에 더한 계정도 고를 수 있다
계정 · 대상은 지어낸 것이고, 수집은 시작하지 않는다(화면이 앱에 넘기는 말만 받아 본다).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _common as C  # noqa: E402
from check_adapt import JS_NOTICE_OFF, JS_NOTICE_ON  # noqa: E402  (_common 이 akashi 를 길에 넣는다)
from lib.windows import WINDOWS  # noqa: E402

NAV = "document.querySelector('.nav-item[onclick*=\"switchTab(\\'%s\\')\"]').click()"
# 대화 상자 안의 보이는 단추 가운데, 굴려도 닿지 않거나 다른 것이 덮은 것. 잠긴 단추(disabled)는 누름을 받지 않아 '덮였나' 를 물을 수 없다 — 창 안에 드는지만
STUCK = """(function(sel){
  const box = document.querySelector(sel), bad = [], seen = [];
  box.querySelectorAll('button, .btn').forEach(function(b){
    if (!b.offsetParent || !b.getClientRects().length) return;
    b.scrollIntoView({ block: 'nearest' });
    const r = b.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    const at = (x > 0 && y > 0 && x < innerWidth && y < innerHeight) ? document.elementFromPoint(x, y) : null;
    seen.push(b.textContent.trim().slice(0, 12));
    if (at && (b.disabled ? box.contains(at) : (b === at || b.contains(at)))) return;
    bad.push([b.textContent.trim().slice(0, 16), Math.round(x), Math.round(y), at ? at.tagName + '#' + at.id + '.' + at.className : '창 밖']);
  });
  return [seen.length, bad];
})(%s)"""


def main() -> int:
    check = C.Checks()
    if not C.iso_start():
        return 2
    try:
        with C.page() as p:
            time.sleep(1.5)
            p.size(375, 812)
            done = lambda t: p.eval("document.getElementById('tab-%s').classList.contains('fx-done')" % t)
            view = lambda t: p.eval("document.getElementById('tab-%s').dataset.fxview" % t)

            def nav(t):
                p.eval(NAV % t)
                time.sleep(0.4)

            # ── 1. '완료' 점 ──
            nav("twitter")
            p.eval("fxRunState('twitter', true)")
            time.sleep(0.2)
            v = view("twitter")
            nav("bluesky")
            p.eval("fxRunState('twitter', false)")
            time.sleep(0.2)
            marked = done("twitter")
            nav("twitter")
            check("1 다른 탭에 있는 동안 끝나면 점이 붙고, 결과를 보러 가면 없어진다", v == "run" and marked and view("twitter") == "run" and not done("twitter"),
                  (v, marked, view("twitter"), done("twitter")))
            p.eval("fxSetView(document.getElementById('tab-twitter'), 'set')")
            check("1 그 뒤 설정으로 돌아와도 점이 되살아나지 않는다", not done("twitter"))
            p.eval("fxRunState('twitter', true)")
            nav("bluesky")
            p.eval("fxSetView(document.getElementById('tab-twitter'), 'set'); fxRunState('twitter', false)")
            nav("twitter")
            kept = done("twitter")
            p.eval("fxSetView(document.getElementById('tab-twitter'), 'run')")
            check("1 설정 쪽만 봤을 때는 남아 있다가 결과를 보면 없어진다", kept and not done("twitter"), (kept, done("twitter")))
            p.eval("fxSetView(document.getElementById('tab-twitter'), 'set')")

            # ── 2. 낮은 창의 대화 상자 ──
            wide = [w for w in WINDOWS if w[1].endswith("-modal") and w[1].startswith(("#tl-", "#nk-"))]
            res = {}
            notice = p.eval("(function(){ %s })()" % JS_NOTICE_ON)
            for h in (480, 560, 640, 812):
                p.size(375, h, 0.4)
                for name, sel, opener, closer in wide:
                    p.eval("(function(){ %s })()" % opener)
                    time.sleep(0.15)
                    n, bad = p.eval(STUCK % json.dumps(sel))
                    if bad or not n:
                        res["%s 높이 %d" % (name, h)] = bad or "단추 없음"
                    p.eval("(function(){ %s })()" % closer)
            p.eval("(function(){ %s })()" % JS_NOTICE_OFF)
            check("2 대화 상자 %d개 × 높이 넷 — 알림 띠가 떠 있어도 굴려서 모든 단추를 누를 수 있다" % len(wide), notice and len(wide) == 4 and not res, res)
            p.size(375, 812)

            # ── 3. 적던 '정리할 곳' ──
            nav("organize")
            p.eval("organizeSetRoot('/tmp/akashi-old'); fxSetView(document.getElementById('tab-organize'), 'set');"
                   " (function(){ const r = document.getElementById('org-root'); r.focus(); r.select(); })()")
            p.cmd("Input.insertText", {"text": "/tmp/akashi-typed"})
            time.sleep(0.2)
            typed = p.eval("[document.activeElement.id, document.getElementById('org-root').value, organizeConf.root]")
            p.eval("_orgSetRunning(true)")
            time.sleep(0.2)
            now = p.eval("[document.getElementById('org-root').value, organizeConf.root, document.getElementById('tab-organize').dataset.fxview]")
            p.eval("_orgSetRunning(false)")
            check("3 정리가 뒤에서 시작돼도 적던 '정리할 곳' 이 저장된다", typed == ["org-root", "/tmp/akashi-typed", "/tmp/akashi-old"]
                  and now == ["/tmp/akashi-typed", "/tmp/akashi-typed", "run"], (typed, now))
            p.eval("organizeSetRoot(''); fxSetView(document.getElementById('tab-organize'), 'set')")

            # ── 4. 일괄 다운로드 ──
            p.eval("""(function(){ accounts.bluesky = [1,2,3,4,5,6].map(i => ({ name: '표본 ' + i, handle: 'sample' + i + '.example', password: 'akashi-test' }));
                       renderAccounts('bluesky'); document.getElementById('bsky-path').value = '/tmp/akashi-batch'; return true; })()""")
            nav("bluesky")
            p.eval("openBatchModal()")
            plat = p.eval("document.getElementById('batch-platform').value")
            p.eval("document.getElementById('batch-input').value = '@one\\ntwo'; addBatchTargets()")
            opts = "Array.from(document.querySelectorAll('#batch-targets-list select')).map(s => Array.from(s.options).map(o => o.textContent))"
            o = p.eval(opts)
            check("4 지금 탭의 플랫폼으로 열리고, 계정 여섯을 모두 고를 수 있다", plat == "bluesky" and len(o) == 2 and len(o[0]) == 7 and o[0][0] == "전체 (6)"
                  and o[0][6] == "6. 표본 6", (plat, o))
            p.eval("closeBatchModal()")
            p.eval("accounts.bluesky.push({ name: '표본 7', handle: 'sample7.example', password: 'akashi-test' })")
            nav("twitter")
            p.eval("openBatchModal()")
            o = p.eval(opts)
            plat = p.eval("document.getElementById('batch-platform').value")
            check("4 넣어 둔 대상이 있으면 그 플랫폼 그대로 — 그 사이에 더한 계정도 고를 수 있다", plat == "bluesky" and len(o) == 2 and o[0][-1] == "7. 표본 7", (plat, o))
            p.eval("""(function(){ window._akSent = []; window._akReal = backend.startCollection; backend.startCollection = j => { _akSent.push(JSON.parse(j)); };
                       const s = document.querySelectorAll('#batch-targets-list select')[0]; s.value = '5'; s.dispatchEvent(new Event('change', { bubbles: true }));
                       startBatch(); return true; })()""")
            time.sleep(0.4)
            sent = p.eval("_akSent.map(c => [c.platform, c.target, (c.accounts || []).map(a => a.name), c.handle, c.path])")
            check("4 고른 계정으로 받는다", sent == [["bluesky", "one", ["표본 6"], "sample6.example", "/tmp/akashi-batch"]], sent)
            p.eval("stopBatch(); backend.startCollection = window._akReal; clearBatchTargets(); closeBatchModal(); accounts.bluesky = []; renderAccounts('bluesky')")
            p.clear_size()
            errs = C.page_errors(p)
            check("화면 JS 오류 없음", not errs, errs[:3])
    finally:
        C.keep_log("phone_ui_app.log")
        C.iso_stop()
    return check.summary()


if __name__ == "__main__":
    sys.exit(main())
