#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""글자 대비 점검 — 화면에 실제로 그려진 글자의 색과 그 밑의 바탕색을 재서, 읽기 어려운 곳을 찾는다.

    python3 akashi/iso.py start                              # 먼저 격리 사본을 띄운다
    python3 akashi/check_contrast.py                         # 모든 탭 × 밝음 · 어두움 × 375 · 1180px
    python3 akashi/check_contrast.py --tabs twitter,settings --widths 375 --themes light
    python3 akashi/check_contrast.py --json
    python3 akashi/iso.py stop

재는 법
  · 보이는 글자마다 글자색(투명도까지)과, 조상들의 배경을 겹쳐 얻은 진짜 바탕색의 밝기 비(WCAG 2.1).
    기준은 4.5:1, 큰 글자(24px 이상, 굵으면 18.66px 이상)는 3:1. 입력 칸의 흐린 안내 글(placeholder)과
    ::before · ::after 로 넣은 글(빈 기록판의 안내)도 잰다. 꺼진 단추 · 칸은 기준에 들지 않아 뺀다.
  · 평소엔 안 보이는 상태(오류 배지 · 기록 등급색 · 완료 점 옆 글 …)는 표본을 잠시 그려 재고 곧 지운다.
  · 떠 있는 창 여덟(lib/windows.py)도 하나씩 열어 재고 닫는다 — 본 화면 밖에 있어 예전엔 빠졌고, 고른 설명 글이 4.17:1 인데 통과였다.
  · 결과에는 요소 이름과 색만 적는다 — 화면의 글은 적지 않는다(설정을 복사한 사본엔 계정 이름이 있다).
  색은 #darkroom-graft 층의 토큰에서만 정한다. 여기서 걸리면 그 층을 고친다(면이 다르면 그 면의 규칙을).

종료 코드: 0 모두 기준 이상 · 1 모자란 곳 있음(또는 되돌리기 못 함) · 2 돌릴 수 없음
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_adapt import guard, scrub  # noqa: E402  격리 사본에만 붙는 문지기를 함께 쓴다
from lib import cdp as cdplib  # noqa: E402
from lib.windows import WINDOWS  # noqa: E402
from lib.cdp import CdpError, Page  # noqa: E402
from lib.ws import WsError  # noqa: E402

THEMES = ("light", "dark")
WIDTHS = (375, 1180)

# 평소 화면에 없는 상태들 — 진짜 클래스 이름으로 잠시 그려 잰다. {} 자리가 글자
SAMPLES = """
<div class="akashi-sample section">
  <div class="section-label">표본</div>
  <span class="badge badge-ready">가</span><span class="badge badge-active">가</span><span class="badge badge-error">가</span><span class="badge badge-warning">가</span>
  <span class="metric-chip">1</span><span class="metric-chip accent">1</span><span class="metric-chip ok">1</span><span class="metric-chip err">1</span>
  <span class="org-badge">가</span><span class="org-acc-st org-st-run">가</span><span class="tl-group">가</span>
  <span class="tl-status tl-done">가</span><span class="tl-status tl-error">가</span><span class="tl-status tl-stopped">가</span><span class="tl-status tl-done tl-rest">가</span><span class="tl-status tl-gone">가</span>
  <span class="nk-own">가</span><div class="manifest-summary ok">가</div><div class="manifest-summary err">가</div>
  <button class="btn btn-primary">가</button><button class="btn btn-secondary">가</button><button class="btn btn-ghost">가</button><button class="btn btn-danger">가</button>
  <button class="multi-btn" style="background:var(--danger-bg);color:var(--danger);">가</button><button class="multi-btn" style="background:var(--success-bg);color:var(--success);">가</button>
  <div class="select-option">가</div><div class="select-option selected">가</div>
  <div class="cons-src"><div class="cons-src-main"><div class="cons-src-label">가</div><div class="cons-src-note">가</div></div><div class="cons-src-st cons-bad">가</div><div class="cons-src-st">가</div></div>
  <table class="cons-table"><tr><th>가</th></tr><tr class="cons-plat"><td>가</td></tr></table><div class="cons-warn">가</div><div class="cons-note">가</div><div class="cons-eta">가</div>
  <div class="log-box"><div><span class="log-time">0</span><span class="log-info">가</span></div><div class="log-success">가</div><div class="log-error">가</div><div class="log-warning">가</div></div>
</div>
"""

JS = r"""
(function (A) {
  function parse(c) { var m = /rgba?\(([^)]+)\)/.exec(c || ''); if (m) { var p = m[1].split(/[ ,\/]+/).filter(Boolean).map(parseFloat); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; }
    m = /color\(srgb ([^)]+)\)/.exec(c || ''); if (m) { var q = m[1].split(/[ \/]+/).filter(Boolean).map(parseFloat); return [q[0] * 255, q[1] * 255, q[2] * 255, q.length > 3 ? q[3] : 1]; } return null; }
  function over(f, b) { var a = f[3]; return [f[0] * a + b[0] * (1 - a), f[1] * a + b[1] * (1 - a), f[2] * a + b[2] * (1 - a), 1]; }
  function lum(c) { var f = [c[0], c[1], c[2]].map(function (x) { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); }); return 0.2126 * f[0] + 0.7152 * f[1] + 0.0722 * f[2]; }
  function ratio(a, b) { var x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }
  function hex(c) { return '#' + [c[0], c[1], c[2]].map(function (x) { return ('0' + Math.round(x).toString(16)).slice(-2); }).join('').toUpperCase(); }
  function name(e) { var s = e.tagName.toLowerCase(), c = typeof e.className === 'string' ? e.className.trim().split(/\s+/).filter(Boolean).slice(0, 2).join('.') : '';
    return s + (e.id ? '#' + e.id : '') + (c ? '.' + c : ''); }
  // 보이나 · 얼마나 비치나 · 그 밑 바탕은
  function ground(e) {
    var chain = [], op = 1;
    for (var x = e; x && x.nodeType === 1; x = x.parentElement) {
      var cs = getComputedStyle(x);
      if (cs.display === 'none') return null;
      op *= parseFloat(cs.opacity);
      if (cs.backgroundImage && /gradient/.test(cs.backgroundImage) && !/data:image/.test(cs.backgroundImage)) return { skip: 1 };
      var b = parse(cs.backgroundColor); if (b && b[3] > 0) chain.push(b);
      if (cs.position === 'fixed') { var root = parse(getComputedStyle(document.body).backgroundColor); if (root && root[3] > 0) chain.push(root); break; }
    }
    var g = [255, 255, 255, 1]; for (var i = chain.length - 1; i >= 0; i--) g = over(chain[i], g);
    return { bg: g, op: op };
  }
  var out = {}, n = 0, low = 99;
  function judge(e, color, cs, kind) {
    var g = ground(e); if (!g || g.skip) return;
    if (g.op < 0.06) return;
    var f = parse(color); if (!f || f[3] === 0) return;
    f = [f[0], f[1], f[2], f[3] * g.op]; var c = over(f, g.bg), r = ratio(c, g.bg);
    var px = parseFloat(cs.fontSize), wt = parseInt(cs.fontWeight, 10) || 400, need = (px >= 24 || (px >= 18.66 && wt >= 700)) ? 3 : 4.5;
    n++; if (need === 4.5 && r < low) low = r;
    if (r + 0.005 >= need) return;
    var k = [name(e) + (kind || ''), hex(c), hex(g.bg)].join('|');
    if (!out[k]) out[k] = { el: name(e) + (kind || ''), fg: hex(c), bg: hex(g.bg), r: Math.round(r * 100) / 100, need: need, px: px, n: 0,
      at: (function () { for (var x = e; x; x = x.parentElement) if (x.id && x !== e) return '#' + x.id; return ''; })() };
    out[k].n++;
  }
  function seen(e) { var cs = getComputedStyle(e); if (cs.visibility === 'hidden' || cs.display === 'none') return false;
    var b = e.getBoundingClientRect(); return b.width > 1 && b.height > 1; }
  var roots = (A.roots || ['.app', '#we-dock']).map(function (q) { return document.querySelector(q); }).filter(Boolean);
  roots.forEach(function (root) {
    var w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), t;
    while ((t = w.nextNode())) {
      if (!/[\p{L}\p{N}]/u.test(t.nodeValue)) continue;            // 기호 · 빈칸만 있는 것은 글이 아니다
      var e = t.parentElement; if (!e || /^(SCRIPT|STYLE|OPTION)$/.test(e.tagName) || e.closest(':disabled, [aria-disabled="true"]')) continue;
      if (!seen(e)) continue;
      var cs = getComputedStyle(e); if (parseFloat(cs.fontSize) < 1) continue;
      judge(e, cs.color, cs, '');
    }
    [].slice.call(root.querySelectorAll('input, textarea, select')).forEach(function (e) {
      if (e.disabled || /^(checkbox|radio|range|color|file|hidden)$/.test(e.type) || !seen(e)) return;
      if (e.tagName !== 'SELECT' && !e.value) { if (e.placeholder) { var ps = getComputedStyle(e, '::placeholder'); judge(e, ps.color, ps, '::placeholder'); } }
      else { var c2 = getComputedStyle(e); judge(e, c2.color, c2, ''); }
    });
    [].slice.call(root.querySelectorAll('*')).forEach(function (e) {
      ['::before', '::after'].forEach(function (p) {
        var cs = getComputedStyle(e, p), c = cs.content;
        if (!c || c === 'none' || c === 'normal' || !/[\p{L}\p{N}]/u.test(c.replace(/^url.*$/, '')) || cs.display === 'none') return;
        if (e.closest(':disabled') || !seen(e)) return;
        judge(e, cs.color, cs, p);
      });
    });
  });
  return { n: n, low: Math.round(low * 100) / 100, bad: Object.keys(out).map(function (k) { return out[k]; }) };
})(%s)
"""


def main() -> int:
    ap = argparse.ArgumentParser(description="글자 대비 점검 — 격리 사본에 그려진 글자마다 바탕과의 밝기 비를 잰다")
    ap.add_argument("--port", type=int, default=int(os.environ.get("AKASHI_PORT") or 9334))
    ap.add_argument("--tabs", help="쉼표로 나눈 탭 이름(기본 전부 — 떠 있는 창까지)")
    ap.add_argument("--windows", action="store_true", help="--tabs 로 좁혔을 때도 떠 있는 창을 잰다")
    ap.add_argument("--widths", type=int, nargs="+", default=list(WIDTHS))
    ap.add_argument("--themes", default=",".join(THEMES))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    def stop(msg: str) -> int:
        print(json.dumps({"tool": "check_contrast", "error": msg, "exit": 2}, ensure_ascii=False) if a.json else "돌릴 수 없음 — " + msg)
        return 2
    err, st = guard(a.port)
    if err:
        return stop(err)
    try:
        ts = [t for t in cdplib.page_targets(a.port) if "window=" not in t.get("url", "")]
        if not ts:
            return stop("포트 %d 에 본 창 화면이 없습니다" % a.port)
        p = Page(ts[0]["webSocketDebuggerUrl"], timeout=30)
    except (OSError, ValueError, WsError, KeyError) as e:
        return stop("화면에 붙지 못했습니다 (%s)" % scrub(e))
    found, total, lows, code, note = {}, 0, {}, 0, ""

    def keep(r: dict, theme: str, where: str) -> None:
        nonlocal total
        total += r["n"]
        for b in r["bad"]:
            found.setdefault((theme, b["el"], b["fg"], b["bg"]), dict(b, theme=theme, places=set()))["places"].add(where)

    with p:
        orig = p.eval("({tab: String(currentTab||''), theme: document.documentElement.getAttribute('data-theme')})")
        tabs = [t.strip() for t in a.tabs.split(",")] if a.tabs else p.eval(
            "[].slice.call(document.querySelectorAll('.tab-content')).map(function(t){return t.id.replace(/^tab-/,'')})")
        views = p.eval("(function(){var o={};document.querySelectorAll('.tab-content.fx').forEach(function(t){o[t.id.replace(/^tab-/,'')]=t.dataset.fxview||'set'});return o})()")
        group = p.eval("(function(){var c=document.querySelector('#tab-settings .sf-chip.active');return c?c.getAttribute('data-group'):''})()")
        gkey = p.eval("(function(){try{return localStorage.getItem('hanishiki.settingsGroup')}catch(e){return null}})()")
        try:
            # 전환 효과가 도는 중의 색을 재지 않게 — 재는 동안만
            p.eval("(function(){var s=document.createElement('style');s.id='akashi-still';s.textContent='*,*::before,*::after{transition:none!important;animation:none!important}';document.head.appendChild(s);return 1})()")
            for width in a.widths:
                p.size(width, 812 if width < 600 else 820, settle=0.6)
                for theme in [t.strip() for t in a.themes.split(",")]:
                    p.eval("document.documentElement.setAttribute('data-theme', %s)" % json.dumps(theme))
                    low = 99.0
                    for tab in tabs:
                        p.eval("switchTab(%s); if (%s === 'settings' && window.setSettingsGroup) setSettingsGroup('all'); 1" % (json.dumps(tab), json.dumps(tab)))
                        for view in (("set", "run") if tab in views and width < 700 else ("",)):
                            if view:
                                p.eval("fxSetView(document.getElementById('tab-%s'), '%s'); 1" % (tab, view))
                            if view != "run":
                                p.eval("(function(h){var t=document.querySelector('.tab-content.active');var b=t.querySelector('.fx-board')||t;b.insertAdjacentHTML('beforeend',h);return 1})(%s)" % json.dumps(SAMPLES))
                            time.sleep(0.12)
                            r = p.eval(JS % "{}")
                            p.eval("document.querySelectorAll('.akashi-sample').forEach(function(e){e.remove()}); 1")
                            keep(r, theme, "%s%s@%d" % (tab, "·실행" if view == "run" else "", width))
                            low = min(low, r["low"])
                    for name, sel, opening, closing in () if a.tabs and not a.windows else WINDOWS:
                        p.eval(opening + " 1")
                        try:
                            time.sleep(0.12)
                            r = p.eval(JS % json.dumps({"roots": [sel]}))
                        finally:
                            p.eval(closing + " 1")
                        if not r["n"]:
                            code, note = 1, "창 「%s」 이 열리지 않아 재지 못함" % name
                        keep(r, theme, "창 %s@%d" % (name, width))
                        low = min(low, r["low"])
                    lows["%s %d" % (theme, width)] = low
        except (CdpError, WsError, OSError) as e:
            code, note = 1, "도중에 멈춤 — " + scrub(e)
        finally:
            try:
                p.eval("document.querySelectorAll('.akashi-sample, #akashi-still').forEach(function(e){e.remove()});"
                       "(function(v){Object.keys(v).forEach(function(k){var t=document.getElementById('tab-'+k);if(t)fxSetView(t,v[k])})})(%s);" % json.dumps(views)
                       + "if(%s&&window.setSettingsGroup)setSettingsGroup(%s);" % (json.dumps(bool(group)), json.dumps(group or "all"))
                       + "(function(g){try{if(g===null)localStorage.removeItem('hanishiki.settingsGroup');else localStorage.setItem('hanishiki.settingsGroup',g)}catch(e){}})(%s);" % json.dumps(gkey)
                       + "(function(t){if(t===null)document.documentElement.removeAttribute('data-theme');else document.documentElement.setAttribute('data-theme',t)})(%s);" % json.dumps(orig.get("theme"))
                       + "if(%s)switchTab(%s); 1" % (json.dumps(orig.get("tab")), json.dumps(orig.get("tab"))))
                p.clear_size()
            except (CdpError, WsError, OSError) as e:
                code, note = 1, (note + " · " if note else "") + "되돌리기 못 함 — " + scrub(e)
    rows = sorted(found.values(), key=lambda f: (f["theme"], f["r"]))
    if rows:
        code = 1
    if a.json:
        print(json.dumps({"tool": "check_contrast", "measured": total, "lowest": lows, "note": note, "exit": code,
                          "bad": [dict(r, places=sorted(r["places"])) for r in rows]}, ensure_ascii=False, indent=1))
        return code
    print("글자 대비 점검 — 포트 %d · 앱 %s · 글자 %d곳" % (a.port, st.get("version") or "?", total))
    print("  가장 낮은 비(작은 글자): " + " · ".join("%s %.2f" % (k, v) for k, v in lows.items()))
    for r in rows:
        pl = sorted(r["places"])
        print("  %-5s %4.2f(<%.1f) %s on %s  %s %s  %.1fpx ×%d  — %s%s" % (
            r["theme"], r["r"], r["need"], r["fg"], r["bg"], r["el"], r["at"], r["px"], r["n"], ", ".join(pl[:4]), " 외 %d곳" % (len(pl) - 4) if len(pl) > 4 else ""))
    if note:
        print("  " + note)
    print("통과 — 글자 %d곳 모두 기준 이상 · 원래대로 되돌림" % total if code == 0 else "문제 %d건 — %s" % (max(1, len(rows)), note or "대비가 모자란 글자"))
    return code


if __name__ == "__main__":
    sys.exit(main())
