#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""창 사이의 설정 맞추기 단위 시험 — index.html 의 '── Config ──' 조각을 창마다 하나씩 띄워 jsc 로 돌린다(앱 · 네트워크 없음, 몇 초).

    python3 akashi/tests/unit_settings_sync.py [다른 index.html — 옛 판에서 실패하는지 볼 때]

창(본 창 · 텀블러 창 …)이 저마다 계정 · 대상 목록을 들고, 저장소(백엔드의 흉내)는 온 플랫폼만 합쳐 모든 창에 알린다. 한 창에서 넣은 것을
다른 창의 저장이 지우지 않는가, 저장이 오가는 중에 되돌리지 않는가, 도는 여럿 받기의 결과가 남는가를 본다. 진짜 백엔드 · 진짜 두 창은 two_windows.py.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _common as C  # noqa: E402

CHERNOBYL = HERE.parent.parent

# 창 하나 = 함수 하나 — 그 안의 let/const 가 그 창의 상태다. run(글) 이 그 안에서 돈다. 대상별 메뉴(TARGET_OPTIONS_SCHEMA) · 内閣会의 옵션(NK_OPTION_SCHEMA)도 페이지의
# 것을 그대로 쓴다
PRELUDE = r"""
function sorted(v) {
    if (Array.isArray(v)) return v.map(sorted);
    if (v && typeof v === 'object') { const o = {}; Object.keys(v).sort().forEach(k => { o[k] = sorted(v[k]); }); return o; }
    return v;
}
const B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
function btoa(s) {
    let o = '';
    for (let i = 0; i < s.length; i += 3) {
        const a = s.charCodeAt(i), b = s.charCodeAt(i + 1), c = s.charCodeAt(i + 2), n = (a << 16) | ((b || 0) << 8) | (c || 0);
        o += B64[n >> 18] + B64[(n >> 12) & 63] + (i + 1 < s.length ? B64[(n >> 6) & 63] : '=') + (i + 2 < s.length ? B64[n & 63] : '=');
    }
    return o;
}
function atob(s) {
    let o = '', n = 0, bits = 0;
    for (const c of s.replace(/=+$/, '')) { n = ((n << 6) | B64.indexOf(c)) & 0xffffff; bits += 6; if (bits >= 8) { bits -= 8; o += String.fromCharCode((n >> bits) & 255); } }
    return o;
}
// 백엔드의 흉내(HanishikiBackend::saveConfig · Config::toJson) — 온 플랫폼만 바꾸고, 빈 목록은 적지 않고, 열쇠는 차례대로, 모든 창에 알린다
function makeStore(data) {
    const st = { data: data, saves: [], wins: [], queue: [] };
    const BY = ['accounts', 'platformTargets', 'targetGroups'], ONE = ['debugLogs', 'secondaryPath', 'naikakukaiWatches', 'naikakukaiOptions', 'naikakukaiInterval', 'knownStop', 'quietSkip'];
    const empty = v => v === undefined || v === '' || (v && typeof v === 'object' && !Object.keys(v).length);
    st.json = () => { const o = {}; Object.keys(st.data).forEach(k => { if (!empty(st.data[k]) || k === 'accounts') o[k] = st.data[k]; }); return sorted(JSON.parse(JSON.stringify(o))); };
    st.push = (win, f) => { st.wins.filter(w => !win || w === win).forEach(w => st.queue.push([w, f])); };
    st.save = j => {
        const p = JSON.parse(j), from = p._from;
        st.saves.push(p);
        const keys = [], out = {};
        BY.forEach(k => { if (p[k]) { st.data[k] = Object.assign({}, st.data[k], p[k]); out[k] = {}; Object.keys(p[k]).sort().forEach(q => { keys.push(k + '/' + q); out[k][q] = p[k][q]; }); } });
        ONE.forEach(k => { if (k in p) { st.data[k] = p[k]; keys.push(k); out[k] = p[k]; } });
        st.data = sorted(st.data);
        const b = btoa(unescape(encodeURIComponent(JSON.stringify(sorted(out)))));
        st.push(null, w => w.window.applyConfigPatch(from, keys.slice(), b));
    };
    st.load = win => { const j = JSON.stringify(st.json()); st.push(win, w => w.run('setConfig')(j)); };
    st.deliver = (win, n) => { for (let i = 0; i < st.queue.length && n > 0;) { if (st.queue[i][0] === win) { const x = st.queue.splice(i, 1)[0]; x[1](x[0]); n--; } else i++; } };
    st.flush = () => { let n = 0; while (st.queue.length) { if (++n > 5000) throw new Error('끝없이 주고받는다'); const x = st.queue.shift(); x[1](x[0]); } };
    st.open = (id, loaded) => { const w = makeWindow(id, st); st.wins.push(w); if (loaded !== false) { st.load(w); st.flush(); } return w; };
    return st;
}
function makeWindow(_id, _store) {
    const window = { _winId: _id, _debugLogsEnabled: false, _secondaryPath: '' };
    const api = { id: _id, window: window, drawn: new Set(), drawnOrg: 0, warns: [], blurred: 0 };
    const _timers = [], setTimeout = f => _timers.push(f);
    api.tick = () => { while (_timers.length) _timers.shift()(); };
    const _els = {}, body = {};
    const mk = id => ({ id: id, value: '', checked: false, style: {}, options: [], innerHTML: '', add(o) { this.options.push(o); }, appendChild() {}, contains(x) { return !!x && x._in === id; } });
    const el = id => _els[id] || (_els[id] = mk(id));
    el('naikakukai-interval').value = '30';
    const document = { body: body, activeElement: body, getElementById: id => id ? el(id) : null, createElement: () => mk('c') };
    const console = { warn: (...a) => { api.warns.push(a.map(String).join(' ')); } };
    function Option(t, v) { this.text = t; this.value = v; }
    let backend = { saveConfig: j => _store.save(j) }, currentTab = 'twitter', renderThrows = false;
    let accounts = { twitter: [], bluesky: [], tumblr: [] }, platformTargets = { twitter: [], bluesky: [], tumblr: [] }, targetGroups = {}, naikakukaiWatches = [], naikakukaiOptions = {};
    const _collectPrefs = { knownStop: 0, quietSkip: false }, _TARGET_DOM_KEY = { bluesky: 'bsky' };
    const _draw = k => { if (renderThrows) throw new Error('그리기 실패'); api.drawn.add(k); };
    const renderPlatformTargetList = p => _draw('targets:' + p), refreshTargetAccountPickers = () => _draw('pickers'), renderNaikakukaiList = () => _draw('nk'),
          renderNaikakukaiOptions = () => _draw('nkopt'), consolidateHoldsRefresh = () => _draw('holds'), renderOrganizeAccounts = () => { api.drawnOrg++; _draw('org'); },
          updateSecondaryInfo = () => _draw('sec'), organizeRestoreAll = () => {}, consolidateRestore = () => {}, _esc = s => String(s);
/*OPTIONS*/
/*SECTION*/
    { const real = renderAccounts; renderAccounts = p => { _draw('accounts:' + p); real(p); }; }
    api.run = s => eval(s);
    api.el = el;
    api.focusIn = (box, onBlur) => {
        document.activeElement = { _in: box, closest: () => null, blur() { api.blurred++; document.activeElement = body; eval(onBlur); } };
    };
    // 표 안의 글 칸에 적는 중 — leave() 는 그 칸을 떠난다, away() 는 창만 놓는다(칸은 그대로 지금 칸이다)
    api.typeIn = box => {
        const on = [];
        const a = { _in: box, tagName: 'INPUT', type: 'text', closest: () => null, addEventListener(t, f) { if (t === 'blur') on.push(f); },
                    blur() { api.blurred++; a.leave(); }, leave() { document.activeElement = body; a.away(); }, away() { on.splice(0).forEach(f => f()); api.tick(); } };
        return document.activeElement = a;
    };
    return api;
}
"""


def main() -> int:
    check = C.Checks()
    if not C.js_shell():
        print("  ⚠ jsc(우분투는 node)가 없어 돌리지 못합니다", flush=True)
        return 2
    html = Path(sys.argv[1] if len(sys.argv) > 1 else CHERNOBYL / "resources" / "html" / "index.html").read_text(encoding="utf-8")
    a = html.index("        const TARGET_OPTIONS_SCHEMA = {")
    opts = html[a:html.index("        // 해당 옵션의 전역 기본값 읽기", a)]
    a = html.index("        const NK_OPTION_SCHEMA = {")
    opts += html[a:html.index("        function _nkShow(", a)]
    a = html.index("        // ── Config ──")
    b = html.index("        // ── 디버그 로그 토글 (설정창에서) ──", a)
    # var · function 은 그대로 그 함수 안에 갇힌다. renderAccounts 를 감싸려고 let 으로 선언을 바꾼다
    sec = re.sub(r"\n        function renderAccounts\(platform\) \{", "\n        var renderAccounts = function(platform) {", html[a:b], count=1)
    work = C.work_dir("unit_settings_sync")
    work.mkdir(parents=True, exist_ok=True)
    js = work / "ut_settings_sync.run.js"
    js.write_text(PRELUDE.replace("/*OPTIONS*/", opts).replace("/*SECTION*/", sec) + "\n" + (HERE / "unit" / "ut_settings_sync.js").read_text(encoding="utf-8"), encoding="utf-8")
    # ★ jsc 는 ASCII 가 아닌 경로를 열지 못한다 — 그 폴더에서 이름만 넘긴다
    r = subprocess.run(C.js_shell() + [js.name], cwd=str(work), capture_output=True, text=True, timeout=60)
    n = 0
    for ln in r.stdout.splitlines():
        t = ln.strip()
        if t.startswith(("✔", "✘")):
            name, _sep, det = t[1:].strip().partition("  — ")
            check(name, t.startswith("✔"), det)
            n += 1
    ok = r.returncode == 0 and "END" in r.stdout and n >= 30
    check("시험이 끝까지 돌았다(jsc)", ok, "" if ok else (r.returncode, n, (r.stderr or r.stdout)[-900:]))
    return check.summary()


if __name__ == "__main__":
    sys.exit(main())
