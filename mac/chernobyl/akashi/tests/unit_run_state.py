#!/usr/bin/env python3
"""판 하나 = 깃발 하나 — 화면 쪽 단위 시험(앱 · 네트워크 없음, 몇 초).

    python3 akashi/tests/unit_run_state.py [다른 index.html — 옛 판에서 실패하는지 볼 때]

★ 왜 있나 — 한 플랫폼의 판들(하나씩 받기 · 여럿 받기의 줄 · 새 글 확인 · 内閣会 폴링)이 깃발 · 셈 · 끝 신호를 함께 써서, 줄 하나가 끝나면 곁에서 아직
  받는 판의 [중지] 가 잠기고, 실패한 판이 'Done' 으로 덮여 성공으로 보였다(2026-12-24). 앱으로 보는 시험(run_flags.py)은 한 차례에 몇 분이 걸려 일의 차례를
  모두 볼 수 없다 — 여기서는 시험이 백엔드 노릇을 하며 신호를 정해진 차례 그대로 보낸다.
★ 조각을 떼지 않고 화면의 <script> 를 모두 돌린다. 시작 · 중지 · 목록 · 일괄 창 · 정리하기가 파일 곳곳에 흩어져 있어, 떼면 이름 하나만 바뀌어도 시험이 깨지고
  서로 이어지는 자리(일괄 창이 상태를 가로채는 것 등)를 놓친다. 그래서 PRELUDE 가 작은 가짜 화면(태그 나무 · 사건 · 시계)을 만든다.
  창 하나 = jsc 의 realm 하나라 앱의 창들처럼 서로의 상태를 보지 못한다. 모양(배치 · 색)은 보지 않는다 — check_layout.py · check_adapt.py 의 일이다.
  무엇을 보는지는 unit/ut_run_state.js 의 첫머리.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _common as C  # noqa: E402

CHERNOBYL = HERE.parent.parent
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

# 가짜 화면 — 창(realm)마다 맨 먼저 돈다. TREE(페이지의 태그 나무) · HASH(별도 창이면 '#window=<탭>') 가 먼저 있어야 한다
PRELUDE = r"""
var window = globalThis, parent = window, NOW = 1.7e12, ERRORS = [], CALLS = [];
// ── 시계 — pass(ms) 가 그만큼 보내며 그 사이의 타이머 · 화면 그리기를 차례대로 부른다
var _RealDate = Date, _tid = 0, _timers = new Map(), _frames = [];
Date = class extends _RealDate { constructor(...a) { if (a.length) super(...a); else super(NOW); } static now() { return NOW; } };
var setTimeout = (f, ms, ...a) => { _timers.set(++_tid, { at: NOW + (+ms || 0), f: () => f(...a) }); return _tid; };
var setInterval = (f, ms, ...a) => { _timers.set(++_tid, { at: NOW + (+ms || 0), f: () => f(...a), every: +ms || 1 }); return _tid; };
var clearTimeout = id => { _timers.delete(id); }, clearInterval = clearTimeout;
var requestAnimationFrame = f => _frames.push(f), cancelAnimationFrame = () => {}, performance = { now: () => NOW };
function _safe(f, ...a) { try { return f(...a); } catch (e) { ERRORS.push(String(e) + ' @ ' + String(e.stack || '').split('\n').slice(0, 3).join(' < ')); } }
function pass(ms) {
    const end = NOW + ms;
    for (;;) {
        _frames.splice(0).forEach(f => _safe(f, NOW));
        let id = 0;
        _timers.forEach((t, k) => { if (t.at <= end && (!id || t.at < _timers.get(id).at)) id = k; });
        if (!id) break;
        const t = _timers.get(id);
        NOW = Math.max(NOW, t.at);
        if (t.every) t.at = NOW + t.every; else _timers.delete(id);
        _safe(t.f);
    }
    NOW = end;
}
// ── 사건 — 위에서 아래로(capture) · 그 칸 · 아래에서 위로
class Event {
    constructor(type, o) { this.type = type; Object.assign(this, { bubbles: false }, o); this.target = null; }
    preventDefault() { this.defaultPrevented = true; }
    stopPropagation() { this._stop = true; }
    stopImmediatePropagation() { this._stop = true; }
}
var CustomEvent = Event, KeyboardEvent = Event, MouseEvent = Event;
class Node {
    constructor() { this._on = []; this.parentNode = null; this.childNodes = []; }
    addEventListener(t, f, o) { this._on.push({ t, f, cap: o === true || !!(o && o.capture), once: !!(o && o.once) }); }
    removeEventListener(t, f) { this._on = this._on.filter(h => h.t !== t || h.f !== f); }
    _fire(e, cap) {
        this._on.slice().forEach(h => {
            if (h.t !== e.type || (cap !== undefined && h.cap !== cap)) return;
            if (h.once) this._on = this._on.filter(x => x !== h);
            _safe(h.f.bind(this), e);
        });
    }
    dispatchEvent(e) {
        const up = [];
        for (let n = this.parentNode; n; n = n.parentNode) up.push(n);
        e.target = this;
        up.slice().reverse().forEach(n => { if (!e._stop) n._fire(e, true); });
        this._fire(e);
        if (typeof this['on' + e.type] === 'function') _safe(this['on' + e.type].bind(this), e);
        else if (this.attrs && this.attrs['on' + e.type]) _safe(new Function('event', this.attrs['on' + e.type]).bind(this), e);
        if (e.bubbles) up.forEach(n => { if (!e._stop) n._fire(e, false); });
        return !e.defaultPrevented;
    }
}
var _win = new Node();
var addEventListener = _win.addEventListener.bind(_win), removeEventListener = _win.removeEventListener.bind(_win), dispatchEvent = e => { _win._fire(e); return true; };
// ── 태그
const _VOID = /^(?:area|base|br|col|embed|hr|img|input|link|meta|source|track|wbr)$/, _ids = {};
const _camel = s => s.replace(/-([a-z])/g, (m, c) => c.toUpperCase()), _dash = s => s.replace(/[A-Z]/g, c => '-' + c.toLowerCase());
const _plain = s => s.replace(/&(?:(amp|lt|gt|quot|nbsp|times)|#(\d+)|#x([\da-f]+));?/gi, (m, n, d, x) => n ? { amp: '&', lt: '<', gt: '>', quot: '"', nbsp: '\u00a0', times: '×' }[n.toLowerCase()] : String.fromCodePoint(d ? +d : parseInt(x, 16)));
const _enc = s => s.replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
class Text extends Node { constructor(s) { super(); this.data = String(s); } get textContent() { return this.data; } get innerHTML() { return _enc(this.data); } remove() { if (this.parentNode) this.parentNode.removeChild(this); } }
class Style { setProperty(k, v) { this[_camel(k)] = String(v); } getPropertyValue(k) { return this[_camel(k)] || ''; } removeProperty(k) { delete this[_camel(k)]; } }
const _ctx = new Proxy({}, { get: () => () => _ctx, set: () => true });   // canvas — 그리는 시늉만
class El extends Node {
    constructor(tag) {
        super();
        this.tagName = tag.toUpperCase();
        Object.assign(this, { attrs: {}, dataset: {}, style: new Style(), checked: false, disabled: false, hidden: false, title: '', placeholder: '', selectedIndex: -1, _value: '', _dirty: false, _id: '', _cls: new Set(),
                              scrollTop: 0, scrollHeight: 0, clientHeight: 0, clientWidth: 0, offsetHeight: 0, offsetWidth: 0 });
        const cls = this._cls;
        this.classList = { add: (...a) => a.forEach(c => cls.add(c)), remove: (...a) => a.forEach(c => cls.delete(c)), contains: c => cls.has(c),
                           toggle(c, on) { on = on === undefined ? !cls.has(c) : !!on; if (on) cls.add(c); else cls.delete(c); return on; } };
    }
    get id() { return this._id; }
    set id(v) { this._id = String(v); _ids[this._id] = this; }
    get className() { return Array.from(this._cls).join(' '); }
    set className(v) { this._cls.clear(); String(v).split(/\s+/).forEach(c => c && this._cls.add(c)); }
    get type() { return (this.attrs.type || { INPUT: 'text', TEXTAREA: 'textarea', SELECT: 'select-one', BUTTON: 'submit' }[this.tagName] || '').toLowerCase(); }
    set type(v) { this.attrs.type = String(v); }
    get options() { return this.tagName === 'SELECT' ? this.querySelectorAll('option') : undefined; }
    get value() {
        if (this.tagName === 'SELECT') { const o = this.options[this.selectedIndex]; return o ? o.value : ''; }
        if (this.tagName === 'OPTION') return 'value' in this.attrs ? this.attrs.value : this.textContent.trim();
        return this._value;
    }
    set value(v) {
        v = v == null ? '' : String(v);
        if (this.tagName === 'SELECT') this.selectedIndex = this.options.findIndex(o => o.value === v);
        else if (this.tagName === 'OPTION') this.attrs.value = v;
        else this._value = v;
    }
    get children() { return this.childNodes.filter(n => n instanceof El); }
    get childElementCount() { return this.children.length; }
    get parentElement() { return this.parentNode instanceof El ? this.parentNode : null; }
    get firstChild() { return this.childNodes[0] || null; }
    get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
    get firstElementChild() { return this.children[0] || null; }
    get lastElementChild() { return this.children.slice(-1)[0] || null; }
    _beside(d, all) { const p = this.parentNode, s = p ? (all ? p.childNodes : p.children) : []; return s[s.indexOf(this) + d] || null; }
    get nextSibling() { return this._beside(1, true); }
    get nextElementSibling() { return this._beside(1); }
    get previousElementSibling() { return this._beside(-1); }
    get offsetParent() { return this.parentElement; }
    get isConnected() { return document.contains(this); }
    get textContent() { return this.childNodes.map(n => n.textContent).join(''); }
    set textContent(v) { this.replaceChildren(...(v == null || v === '' ? [] : [new Text(v)])); }
    get innerText() { return this.textContent; }
    set innerText(v) { this.textContent = v; }
    get text() { return this.textContent; }
    get innerHTML() {
        return this.childNodes.map(n => n instanceof Text ? n.innerHTML : '<' + n.tagName.toLowerCase() + Object.keys(n.attrs).map(k => ' ' + k + '="' + _enc(n.attrs[k]).replace(/"/g, '&quot;') + '"').join('') + '>'
            + (_VOID.test(n.tagName.toLowerCase()) ? '' : n.innerHTML + '</' + n.tagName.toLowerCase() + '>')).join('');
    }
    set innerHTML(v) { this.replaceChildren(...Array.from(_parse(String(v)).childNodes)); this._pick(); }
    _pick() { [this].concat(this.querySelectorAll('select')).forEach(s => { if (s.tagName === 'SELECT') { const o = s.options; s.selectedIndex = o.length ? Math.max(0, o.findIndex(x => 'selected' in x.attrs)) : -1; } }); }
    setAttribute(k, v) {
        v = String(v);
        this.attrs[k] = v;
        if (k === 'id' || k === 'title' || k === 'placeholder') this[k] = v;
        else if (k === 'class') this.className = v;
        else if (k === 'value' && !/^(?:SELECT|OPTION)$/.test(this.tagName)) this._value = v;
        else if (k === 'checked' || k === 'disabled' || k === 'hidden') this[k] = true;
        else if (/^data-/.test(k)) this.dataset[_camel(k.slice(5))] = v;
        else if (k === 'style') v.split(';').forEach(d => { const i = d.indexOf(':'); if (i > 0) this.style.setProperty(d.slice(0, i).trim(), d.slice(i + 1).trim()); });
    }
    getAttribute(k) {
        if (k === 'class') return this._cls.size ? this.className : null;
        if (/^data-/.test(k)) { const d = this.dataset[_camel(k.slice(5))]; return d === undefined ? null : String(d); }
        return k in this.attrs ? this.attrs[k] : k === 'id' && this._id ? this._id : null;
    }
    hasAttribute(k) { return this.getAttribute(k) !== null; }
    removeAttribute(k) { delete this.attrs[k]; if (/^data-/.test(k)) delete this.dataset[_camel(k.slice(5))]; else if (k in this && typeof this[k] === 'boolean') this[k] = false; }
    toggleAttribute(k, on) { if (on === undefined ? !this.hasAttribute(k) : on) this.setAttribute(k, ''); else this.removeAttribute(k); }
    insertBefore(n, ref) {
        if (n instanceof Frag) { Array.from(n.childNodes).forEach(c => this.insertBefore(c, ref)); return n; }
        if (n.parentNode) n.parentNode.removeChild(n);
        const i = ref ? this.childNodes.indexOf(ref) : -1;
        this.childNodes.splice(i < 0 ? this.childNodes.length : i, 0, n);
        n.parentNode = this;
        return n;
    }
    appendChild(n) { return this.insertBefore(n, null); }
    append(...a) { a.forEach(n => this.appendChild(n instanceof Node ? n : new Text(n))); }
    prepend(n) { this.insertBefore(n, this.firstChild); }
    removeChild(n) { const i = this.childNodes.indexOf(n); if (i >= 0) { this.childNodes.splice(i, 1); n.parentNode = null; if (n.contains && n.contains(document.activeElement)) document.activeElement = document.body; } return n; }
    replaceChildren(...a) { Array.from(this.childNodes).forEach(n => this.removeChild(n)); this.append(...a); }
    remove() { if (this.parentNode) this.parentNode.removeChild(this); }
    add(o, i) { this.insertBefore(o, typeof i === 'number' ? this.options[i] || null : null); if (this.selectedIndex < 0) this.selectedIndex = 0; }
    insertAdjacentHTML(w, s) { Array.from(_parse(s).childNodes).forEach(n => this.insertAdjacentElement(w, n)); }
    insertAdjacentElement(w, n) { if (w === 'beforeend') this.appendChild(n); else if (w === 'afterbegin') this.prepend(n); else this.parentNode.insertBefore(n, w === 'beforebegin' ? this : this.nextSibling); return n; }
    contains(n) { for (; n; n = n.parentNode) if (n === this) return true; return false; }
    matches(sel) { return _sel(sel).some(p => _match(this, p, p.length - 1)); }
    closest(sel) { for (let n = this; n instanceof El; n = n.parentNode) if (n.matches(sel)) return n; return null; }
    querySelectorAll(sel) {
        const ps = _sel(sel, this), out = [], walk = n => n.children.forEach(c => { if (ps.some(p => _match(c, p, p.length - 1, this))) out.push(c); walk(c); });
        walk(this);
        return out;
    }
    querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
    getBoundingClientRect() { return { left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0, x: 0, y: 0 }; }
    getContext() { return _ctx; }
    scrollIntoView() {} scrollTo() {} setPointerCapture() {} select() {} setSelectionRange() {}
    click() { if (!this.disabled) this.dispatchEvent(new Event('click', { bubbles: true })); }
    focus() { if (document.activeElement === this) return; if (document.activeElement.blur) document.activeElement.blur(); document.activeElement = this; this.dispatchEvent(new Event('focus')); }
    blur() {   // 고친 칸이면 change 가 먼저다
        if (document.activeElement !== this || this === document.body) return;
        if (this._dirty) { this._dirty = false; this.dispatchEvent(new Event('change', { bubbles: true })); }
        document.activeElement = document.body;
        this.dispatchEvent(new Event('blur'));
    }
    key(s) { this.focus(); this.value = s; this._dirty = true; this.dispatchEvent(new Event('input', { bubbles: true })); }   // 사람이 친 것
}
class Frag extends El { constructor() { super('#fragment'); } }
// 글 → 태그. 망가진 모양(<b/onmouseover=…>)도 브라우저가 읽는 대로 — 속성이 살아나는지 보려고
function _parse(s) {
    const root = new Frag(), re = /<!--[\s\S]*?-->|<\/([a-z][^\s\/>]*)[^>]*>|<([a-z][^\s\/>]*)((?:"[^"]*"|'[^']*'|[^>"'])*)>|[^<]+|</gi;
    let at = root;
    for (let m; (m = re.exec(s));) {
        if (m[1]) { for (let n = at; n !== root; n = n.parentNode) if (n.tagName === m[1].toUpperCase()) { at = n.parentNode; break; } } else if (m[2]) {
            const e = new El(m[2]);
            for (const a of m[3].matchAll(/([^\s\/=>"']+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g)) e.setAttribute(a[1].toLowerCase(), _plain(a[2] || a[3] || a[4] || ''));
            at.appendChild(e);
            if (!_VOID.test(m[2].toLowerCase())) at = e;
        } else if (!m[0].startsWith('<!--')) at.appendChild(new Text(_plain(m[0])));
    }
    return root;
}
// 고르기 — 화면이 쓰는 만큼(태그 · #id · .class · [속성] · :not · :checked · :scope · 자손 · 자식)
const _PART = /#[\w-]+|\.[\w-]+|\[[^\]]+\]|:not\([^)]*\)|:[\w-]+/g;
function _sel(sel) { return (String(sel).match(/(?:\[[^\]]*\]|[^,\[])+/g) || []).map(s => s.trim().replace(/\s*>\s*(?![^\[]*\])/g, ' > ').match(/(?:\[[^\]]*\]|[^\s\[])+/g) || []); }
function _one(n, c, scope) {
    const m = /^([a-z][\w-]*|\*)?((?:#[\w-]+|\.[\w-]+|\[[^\]]+\]|:not\([^)]*\)|:[\w-]+)*)$/i.exec(c);
    if (!m) throw new Error('시험의 가짜 화면이 모르는 고르기: ' + c);
    if (m[1] && m[1] !== '*' && n.tagName !== m[1].toUpperCase()) return false;
    return (m[2].match(_PART) || []).every(x => {
        if (x[0] === '#') return n._id === x.slice(1);
        if (x[0] === '.') return n._cls.has(x.slice(1));
        if (x.startsWith(':not(')) return !_one(n, x.slice(5, -1), scope);
        if (x[0] === ':') return x === ':checked' ? n.checked : x === ':scope' ? n === scope : x === ':disabled' ? n.disabled : false;
        const a = /^\[([\w-]+)(?:([\^$*]?)=["']?(.*?)["']?)?\]$/.exec(x), v = n.getAttribute(a[1]);
        if (v === null || a[3] === undefined) return v !== null;
        return a[2] === '^' ? v.startsWith(a[3]) : a[2] === '$' ? v.endsWith(a[3]) : a[2] === '*' ? v.includes(a[3]) : v === a[3];
    });
}
function _match(n, p, i, scope) {
    if (!(n instanceof El) || !_one(n, p[i], scope)) return false;
    if (i === 0) return true;
    if (p[i - 1] === '>') return _match(n.parentNode, p, i - 2, scope);
    for (let q = n.parentNode; q; q = q.parentNode) if (_match(q, p, i - 1, scope)) return true;
    return false;
}
var Option = function (text, value) { const o = new El('option'); o.textContent = text; if (value !== undefined) o.value = value; return o; };
// ── 문서
var document = Object.assign(new El('#document'), { readyState: 'loading', visibilityState: 'visible', title: '' });
Object.assign(document, { createElement: t => new El(t), createElementNS: (n, t) => new El(t), createDocumentFragment: () => new Frag(), createTextNode: s => new Text(s), getElementById: id => _ids[id] && document.contains(_ids[id]) ? _ids[id] : null,
    getElementsByClassName: c => document.querySelectorAll('.' + c), elementFromPoint: () => null, hasFocus: () => true, execCommand: () => true });
document.parentNode = _win;   // 문서의 위는 창이다(사건이 거기까지 간다)
function _build(t) {   // [태그, {속성}, [자식 태그 · 글]]
    const e = new El(t[0]);
    Object.keys(t[1]).forEach(k => e.setAttribute(k, t[1][k]));
    t[2].forEach(c => e.appendChild(typeof c === 'string' ? new Text(c) : _build(c)));
    if (t[0] === 'textarea') e.value = e.textContent;
    return e;
}
document.documentElement = document.appendChild(_build(TREE));
document._pick();
document.body = document.activeElement = document.querySelector('body');
document.head = document.querySelector('head');
var innerWidth = 1280, innerHeight = 900, devicePixelRatio = 1, screen = { width: 1600, height: 900 }, location = { hash: HASH, search: '', href: 'qrc:/html/index.html' + HASH },
    navigator = { userAgent: 'jsc', platform: 'MacIntel', language: 'ko', clipboard: { writeText: () => Promise.resolve() } };
var getComputedStyle = e => Object.assign(new Style(), { gridTemplateColumns: 'none' }, e && e.style), matchMedia = () => ({ matches: false, addEventListener() {} });
var localStorage = (m => ({ getItem: k => k in m ? m[k] : null, setItem(k, v) { m[k] = String(v); }, removeItem(k) { delete m[k]; } }))({});
class ResizeObserver { observe() {} unobserve() {} disconnect() {} }
class URLSearchParams { get() { return null; } has() { return false; } }
var IntersectionObserver = ResizeObserver, MutationObserver = ResizeObserver, CSS = { escape: s => String(s).replace(/["\\\]]/g, '\\$&') };
var alert = m => { CALLS.push(['alert', m]); }, confirm = () => true, prompt = () => null, open = () => null, getSelection = () => ({ toString: () => '', removeAllRanges() {} });
var console = { log() {}, info() {}, debug() {}, warn(...a) { ERRORS.push('warn ' + a.map(String).join(' ')); }, error(...a) { ERRORS.push('error ' + a.map(String).join(' ')); } };
// ── 백엔드 — 부른 것을 CALLS 에 적기만 한다. 답은 시험(ut_run_state.js)이 보낸다
var _backend = new Proxy({}, { get: (o, k) => typeof k !== 'string' || k === 'then' ? undefined : o[k] || (o[k] = Object.assign((...a) => { CALLS.push([k, ...a]); }, { connect() {}, disconnect() {} })) });
var qt = { webChannelTransport: {} }, _onChannel = [];
class QWebChannel { constructor(t, cb) { _onChannel.push(cb); } }
function pageReady() {   // 다 읽었다 — 백엔드가 붙고, 켜질 때 미뤄 둔 일들이 끝날 때까지
    document.readyState = 'complete';
    document.dispatchEvent(new Event('DOMContentLoaded', { bubbles: true }));
    _win._fire(new Event('load'));
    _onChannel.forEach(cb => _safe(cb, { objects: { backend: _backend } }));
    pass(5000);
    CALLS.length = 0;
}
"""


class PageTree(HTMLParser):
    """페이지의 태그 나무 [태그, {속성}, [자식 태그 · 글]] 와 <script> 들(파일에서 부르는 것은 뺀다)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = ["html", {}, []]
        self.at = [self.root]
        self.scripts = []
        self.within = ""     # 'script' · 'style'(글을 버린다)

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "html":
            self.root[1].update(a)
        elif tag in ("script", "style"):
            self.within = "script" if tag == "script" and "src" not in a else "style"
            if self.within == "script":
                self.scripts.append("")
        else:
            self.at[-1][2].append([tag, a, []])
            if tag not in VOID:
                self.at.append(self.at[-1][2][-1])

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.within = ""
            return
        for i in range(len(self.at) - 1, 0, -1):
            if self.at[i][0] == tag:
                del self.at[i:]
                return

    def handle_data(self, data):
        if self.within == "script":
            self.scripts[-1] += data
        elif not self.within and data.strip():
            self.at[-1][2].append(data)


def main() -> int:
    check = C.Checks()
    if not C.js_shell():
        print("  ⚠ jsc(우분투는 node)가 없어 화면 조각 시험을 돌리지 못합니다", flush=True)
        return 2
    page = PageTree()
    page.feed(Path(sys.argv[1] if len(sys.argv) > 1 else CHERNOBYL / "resources" / "html" / "index.html").read_text(encoding="utf-8"))
    page.close()
    work = C.work_dir("unit_run_state")
    (work / "page.json").write_text(json.dumps({"tree": page.root, "scripts": page.scripts, "targets": json.loads((HERE / "fixtures" / "targets.json").read_text("utf-8"))}), encoding="utf-8")
    (work / "prelude.js").write_text(PRELUDE, encoding="utf-8")
    js = work / "ut_run_state.run.js"
    js.write_text((HERE / "unit" / "ut_run_state.js").read_text(encoding="utf-8"), encoding="utf-8")
    # ★ jsc 는 ASCII 가 아닌 경로를 열지 못한다(디스크 이름이 일본어 · 한글이면) — 그 폴더에서 이름만 넘긴다
    r = subprocess.run(C.js_shell() + [js.name], cwd=str(work), capture_output=True, text=True, timeout=120)
    n = 0
    for ln in r.stdout.splitlines():
        t = ln.strip()
        if t.startswith(("✔", "✘")):
            name, _sep, det = t[1:].strip().partition("  — ")
            check(name, t.startswith("✔"), det)
            n += 1
    want = int((re.findall(r"^END (\d+)$", r.stdout, re.M) or [0])[-1])
    check("시험이 끝까지 돌았다(jsc)", r.returncode == 0 and n == want and n >= 60, (r.returncode, n, want, (r.stderr or r.stdout)[-800:]) if r.returncode or n != want else "")
    return check.summary()


if __name__ == "__main__":
    sys.exit(main())
