#!/usr/bin/env python3
"""데스크톱과 맞물리는 것 — GNOME 셸의 가상 마우스 · 글쇠로 깔린 앱을 사람처럼 다룬다. linux/ci-session.sh 가 띄운 세션에서 돌린다.

    linux/ci-session.sh --size 2560x1600 --scale 2 -- /opt/hanishiki/Resources/python_env/bin/python3 -B linux/ci-desktop.py [묶음 …]

  window   위 띠를 끌면 옮겨진다 · 두 번 누르면 최대화 · 모서리로 크기 · 단추 셋(최소화는 두 번 잇달아도) · 앱 메뉴 · 휠 · 손가락 밀기 1:1
  keys     영문 · 한글(ibus) — QT_IM_MODULE 이 없을 때와 ibus 일 때(우분투가 거는 값) · Ctrl+Q
  again    두 번 켜면 켜진 창이 앞으로 · --stop · --quit 의 물음 · 받는 중에 닫으면 뒤에서 계속 · 일이 끝나면 앱도 끝 · SIGTERM
  crash    화면을 그리는 프로세스가 죽으면 다시 읽는다 · 켜자마자 두 번 꺼도 '그래픽 카드 없이 그리기' 로 바뀌지 않는다
  frames   HANISHIKI_SYSTEM_FRAME=1 · HANISHIKI_SOFTWARE_RENDER=1
  disks    빠진 디스크로는 받지 않고 그 자리에 폴더도 만들지 않는다 · 꽂은 exFAT · FAT 디스크에 받는다
  keyring  잠긴 로그인 열쇠고리 — 데스크톱의 물음을 취소하면 까닭을 말하고, 비밀번호를 넣으면 Chrome 의 열쇠를 읽는다

받는 곳은 이 컴퓨터 안의 시험 사이트뿐이다. 계정 · 진짜 사이트는 쓰지 않는다. 사진은 <세션 폴더>/shots. 끝값 0 통과 · 1 실패.
"""
import glob
import importlib.util
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("ci_app", HERE / "ci-app.py")
A = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(A)            # shell · shot · gone · scheme 은 켜 보기 시험의 것을 그대로 쓴다
C = A.C
import fixtures  # noqa: E402  (akashi/tests — ci-app 이 길을 더해 두었다)

ok = A.ok
LAUNCH = "/usr/bin/hanishiki"
TOOLS = "/opt/hanishiki/Resources/tools"
if not os.path.isdir(TOOLS):
    TOOLS = next(iter(glob.glob("/opt/hanishiki/**/twitter_daemon.py", recursive=True)), "/x/x").rpartition("/")[0]

# ── 가상 마우스 · 글쇠 ────────────────────────────────────────────────────────────────────────────
DEVICES = """(() => { const C = imports.gi.Clutter, G = imports.gi.GLib, h = global._hsDev ??= {};
  const seat = C.get_default_backend().get_default_seat();
  h.p ??= seat.create_virtual_device(C.InputDeviceType.POINTER_DEVICE);
  h.k ??= seat.create_virtual_device(C.InputDeviceType.KEYBOARD_DEVICE);
  let t = G.get_monotonic_time();
  for (const [op, a, b] of %s) { t += 4000;
    if (op === 'move') h.p.notify_absolute_motion(t, a, b);
    else if (op === 'down' || op === 'up') h.p.notify_button(t, a, op === 'down' ? C.ButtonState.PRESSED : C.ButtonState.RELEASED);
    else if (op === 'wait') t += a * 1000;
    else if (op === 'wheel') h.p.notify_discrete_scroll(t, a > 0 ? C.ScrollDirection.DOWN : C.ScrollDirection.UP, C.ScrollSource.WHEEL);
    else if (op === 'finger') h.p.notify_scroll_continuous(t, 0, a, C.ScrollSource.FINGER, C.ScrollFinishFlags.NONE);
    else if (op === 'fingerup') h.p.notify_scroll_continuous(t, 0, 0, C.ScrollSource.FINGER, C.ScrollFinishFlags.VERTICAL);
    else if (op === 'keydown' || op === 'keyup') h.k.notify_key(t, a, op === 'keydown' ? C.KeyState.PRESSED : C.KeyState.RELEASED);
  }
  return true; })()"""
LEFT, RIGHT = 1, 3
KEY = {"esc": 1, "tab": 15, "enter": 28, "ctrl": 29, "space": 57, "back": 14, "up": 103, "left": 105, "right": 106, "down": 108}      # 리눅스의 글쇠 번호(evdev)
KEY.update({c: n for row, n0 in (("qwertyuiop", 16), ("asdfghjkl", 30), ("zxcvbnm", 44)) for n, c in enumerate(row, n0)})


def do(*ops) -> None:
    A.shell(DEVICES % json.dumps([list(o) for o in ops]))


def tap(*names, gap: float = 0.06) -> None:
    """글쇠를 차례로 — 'ctrl+a' 처럼 묶을 수 있다"""
    for name in names:
        ks = [KEY[k] for k in name.split("+")]
        do(*[("keydown", k) for k in ks], ("wait", 20), *[("keyup", k) for k in reversed(ks)])
        time.sleep(gap)


def click(x, y, button: int = LEFT, times: int = 1) -> None:
    do(("move", x, y))
    time.sleep(0.25)
    do(*[o for i in range(times) for o in (("down", button), ("wait", 40), ("up", button), ("wait", 70))])
    time.sleep(0.5)


def drag(x, y, dx, dy) -> None:
    """누르고 조금 움직여 앱이 데스크톱에 맡길 틈을 준 뒤 나머지를 끈다"""
    do(("move", x, y))
    time.sleep(0.3)
    do(("down", LEFT))
    time.sleep(0.15)
    for i in range(1, 7):
        do(("move", x + 5 * i * (1 if dx >= 0 else -1), y + 2 * i * (1 if dy >= 0 else -1)))
    time.sleep(0.6)
    for i in range(1, 6):
        do(("move", x + dx * i // 5, y + dy * i // 5))
        time.sleep(0.05)
    time.sleep(0.3)
    do(("up", LEFT))
    time.sleep(0.8)


# ── 창 ───────────────────────────────────────────────────────────────────────────────────────
WINS = """global.get_window_actors().map(a => a.meta_window).filter(w => w.get_pid() === %d).map(w => { const r = w.get_frame_rect();
  return {id: w.get_id(), type: w.get_window_type(), title: w.get_title() || '', min: w.minimized, focus: w.has_focus(),
          hid: w.is_hidden(), att: w.demands_attention,
          max: w.maximized_horizontally && w.maximized_vertically, rect: [r.x, r.y, r.width, r.height]}; })"""


def pid() -> int:
    return int(C.iso_state().get("pid") or 0)


def wins() -> list:
    return A.shell(WINS % pid()) or []


def top() -> dict:
    """본 창 — 없으면 빈 것. 기록 창의 제목도 'ハンイシキ — …' 로 시작한다: 본 창은 ' — ' 가 하나뿐인 것"""
    return next((w for w in wins() if w["type"] == 0 and w["title"].startswith("ハンイシキ — ") and w["title"].count(" — ") == 1), {})


def shown() -> bool:
    """본 창이 화면에 나와 앞에 있나 — 한 번만 묻고 그 답을 본다(새로 올라오는 사이에는 창이 없을 때가 있다)"""
    w = top()
    return bool(w) and not w["min"] and w["focus"]


def asked() -> dict:
    """앱의 물음 — 제목이 앱 이름뿐인 창. 창의 수로 세지 않는다: 독의 '끝내기' 는 기록 창도 닫아 하나 늘고 하나 준다"""
    return next((w for w in wins() if w["title"] == "ハンイシキ"), {})


def until(fn, secs: float, step: float = 0.3):
    """fn 이 참이 될 때까지 — 마지막 답을 돌려준다"""
    end = time.time() + secs
    while True:
        r = fn()
        if r or time.time() > end:
            return r
        time.sleep(step)


def raise_it() -> None:
    A.shell("global.get_window_actors().map(a => a.meta_window).filter(w => w.get_id() === %d).forEach(w => Main.activateWindow(w))" % top().get("id", 0))
    time.sleep(0.6)


def js(p, code):
    return p.eval(code)


def jj(p, code):
    r = p.eval("JSON.stringify(%s)" % code)
    return json.loads(r) if r else None


def to_stage(p, x, y) -> tuple:
    """화면(CSS px)의 자리를 데스크톱의 자리로"""
    g, w = jj(p, "{d: devicePixelRatio, w: innerWidth, h: innerHeight}"), top()
    r = w["rect"]
    return round(r[0] + (r[2] - g["w"] * g["d"]) / 2 + x * g["d"]), round(r[1] + (r[3] - g["h"] * g["d"]) / 2 + y * g["d"])


def center(p, sel: str):
    """그 요소의 가운데 — 다른 것이 덮고 있으면 None"""
    c = jj(p, """(() => { const e = document.querySelector(%s); if (!e) return null; const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2,
        h = document.elementFromPoint(x, y); return r.width && h && (h === e || e.contains(h) || h.contains(e)) ? [x, y] : null; })()""" % json.dumps(sel))
    return to_stage(p, *c) if c else None


def press(p, sel: str, button: int = LEFT) -> bool:
    c = center(p, sel)
    if c:
        click(*c, button=button)
    return c is not None


HOLE = "button, input, select, textarea, a, [onclick], [contenteditable], .nav-item, label, #hx-lights, #hx-menu, #sidebar-toggle"


def bare(p, where: str, low: int = 0, high: int = 10000, self_only: bool = False):
    """where 안에서 둘레까지 비어 있는 자리(CSS px) 하나 — 위에서 low~high 사이"""
    return jj(p, """(() => { const hole = %s, where = %s, own = %s, out = [];
      const free = (x, y) => { const e = document.elementFromPoint(x, y); return !!e && !e.closest(hole) && (own ? e.matches(where) : !!e.closest(where)); };
      for (const r of [...document.querySelectorAll(where)].map(e => e.getBoundingClientRect()).filter(r => r.width > 0 && r.height > 0))
        for (let y = Math.max(r.top, %d) + 8; y < Math.min(r.bottom, %d, innerHeight) - 6; y += 5)
          for (let x = Math.max(r.left, 0) + 14; x < Math.min(r.right, innerWidth) - 22; x += 7)
            if (free(x, y) && free(x + 8, y) && free(x - 8, y) && free(x, y + 5) && free(x, y - 5)) out.push([x, y]);
      return out[out.length >> 1] || null; })()""" % (json.dumps(HOLE), json.dumps(where), "true" if self_only else "false", low, high))


def near(a, b, by) -> bool:
    return abs(a - b) <= by


# ── 시험 ─────────────────────────────────────────────────────────────────────────────────────
def window() -> None:
    if not ok("창 — 사본이 뜬다", C.iso_start()):
        return
    with C.page() as p:
        do()                                  # 장치를 먼저 만든다 — 앱이 '마우스가 생겼다' 는 말을 들을 틈
        time.sleep(1.5)
        raise_it()
        tries = [f for f in glob.glob(str(C.ISO / "home/.local/share/**/start_tries"), recursive=True)]
        ok("창 — 화면이 뜨고 나면 '못 뜬 판' 세기를 지운다", until(lambda: not any(os.path.exists(f) for f in tries), 8), tries)

        def strip():
            return bare(p, ".toolbar, .sidebar-header", 0, 52)

        def moves(what, at, dx, dy):
            if not ok("창 — 끌 자리가 있다(%s)" % what, at is not None):
                return
            a = top()["rect"]
            drag(*to_stage(p, *at), dx, dy)
            b = top()["rect"]
            ok("창 — 끌면 따라 옮겨진다(%s)" % what, near(b[0] - a[0], dx, 40) and near(b[1] - a[1], dy, 40) and b[2:] == a[2:], "%s → %s" % (a, b))

        moves("핸드폰 폭 · 위 띠", strip(), 260, 110)

        # 모서리 — 오른쪽 아래를 끌어 넓힌다
        a = top()["rect"]
        want = [min(2300 - a[0], 2000), 1300]
        drag(a[0] + a[2] - 4, a[1] + a[3] - 4, want[0] - a[2], want[1] - a[3])
        b = top()["rect"]
        ok("창 — 모서리를 끌면 크기가 바뀐다", near(b[2], want[0], 40) and near(b[3], want[1], 40) and b[:2] == a[:2], "%s → %s (바란 것 %s)" % (a, b, want))
        time.sleep(1)
        A.shot("창-넓게")

        # 두 번 누르기 — 최대화 · 되돌리기
        at = strip()
        if ok("창 — 넓은 폭에도 끌 자리가 있다", at is not None):
            click(*to_stage(p, *at), times=2)
            up = until(lambda: top().get("max"), 4)
            ok("창 — 위 띠를 두 번 누르면 최대화", up, top())
            time.sleep(0.8)
            A.shot("창-최대화")
            at = strip()
            click(*to_stage(p, *at), times=2)
            until(lambda: not top().get("max"), 4)
            time.sleep(0.8)
            c = top()
            ok("창 — 다시 두 번 누르면 원래 크기로", not c["max"] and near(c["rect"][2], b[2], 4) and near(c["rect"][3], b[3], 4), "%s → %s" % (b, c["rect"]))
            moves("넓은 폭 · 위 띠", strip(), -240, -90)

        # 본문의 빈 바탕 — 화면이 정해 알려 온다
        body = bare(p, ".scroll-area, .tab-content, .main, .app, .settings-board, .sg, .fx-board", 60, self_only=True)
        if body:
            js(p, "window._mv = []; document.addEventListener('mousemove', e => window._mv.push(e.buttons), true); 0")
            moves("본문의 빈 바탕", body, 180, 70)
            at = strip()
            do(("move", *to_stage(p, *at)))
            time.sleep(0.3)
            do(("move", *to_stage(p, at[0] + 5, at[1])))
            time.sleep(0.5)
            mv = jj(p, "window._mv")
            ok("창 — 끌고 난 뒤 화면이 누른 채로 남지 않는다", bool(mv) and mv[-1] == 0, mv[-6:])
        else:
            print("   (본문에 빈 바탕이 없어 그쪽 끌기는 건너뜀)", flush=True)

        # 진짜 누름이 단추에 닿는다 — 끄는 자리가 먹지 않는가
        seen = "([...document.querySelectorAll('.tab-content')].find(e => e.offsetParent !== null) || {}).id"
        was = js(p, seen)
        goal = jj(p, """[...document.querySelectorAll('.nav-item')].filter(e => e.offsetParent && /switchTab\\('/.test(e.getAttribute('onclick') || ''))
            .map(e => [e.getAttribute('onclick').match(/switchTab\\('([a-z_]+)'/)[1], e.getBoundingClientRect().top]).filter(a => a[1] > 60 && a[1] < innerHeight - 40 && 'tab-' + a[0] !== %s)[0]""" % seen)
        if goal:
            press(p, ".nav-item[onclick*=\"switchTab('%s'\"]" % goal[0])
            ok("창 — 메뉴를 누르면 그 탭이 열린다", until(lambda: js(p, seen) == "tab-" + goal[0], 4), "%s → %s (누른 것 %s)" % (was, js(p, seen), goal[0]))

        # 휠 · 손가락
        js(p, "switchTab('settings'); 0")
        time.sleep(1)
        box = """(() => { const s = [...document.querySelectorAll('.scroll-area, .tab-content, .main, .settings-board')].filter(e => e.offsetParent && e.scrollHeight > e.clientHeight + 400 &&
            /auto|scroll/.test(getComputedStyle(e).overflowY)).sort((a, b) => b.clientHeight - a.clientHeight)[0]; window._sb = s; if (!s) return null;
            const r = s.getBoundingClientRect(); s.scrollTop = 0; return [r.left + r.width / 2, r.top + r.height / 2]; })()"""
        at = jj(p, box)
        if ok("창 — 밀 것이 있는 화면", at is not None):
            do(("move", *to_stage(p, *at)))
            time.sleep(0.4)
            for _ in range(3):
                do(("wheel", 1))
                time.sleep(0.15)
            time.sleep(0.8)
            w3 = js(p, "window._sb.scrollTop")
            ok("창 — 휠로 밀린다", w3 and w3 > 60, w3)
            js(p, "window._sb.scrollTop = 0; 0")
            time.sleep(0.3)
            z = js(p, "devicePixelRatio") / 2
            for _ in range(10):
                do(("finger", 8))
                time.sleep(0.03)
            do(("fingerup",))
            time.sleep(1.2)
            f = js(p, "window._sb.scrollTop") * z
            ok("창 — 손가락과 화면이 1:1 로(GNOME 의 앱과 같은 2.5배 자리)", near(f, 200, 30), "%.0fpx (바란 것 200, 휠 셋은 %s)" % (f, w3))

        # 단추 셋
        for i in (1, 2):
            press(p, "#hx-lights button:nth-child(2)")
            ok("창 — 최소화 %d번째" % i, until(lambda: top().get("min"), 4), top())
            raise_it()
            ok("창 — 다시 꺼내면 보인다 %d번째" % i, not top().get("min"), top())
        press(p, "#hx-lights button:nth-child(3)")
        ok("창 — 초록 단추로 최대화", until(lambda: top().get("max"), 4), top())
        time.sleep(0.8)
        press(p, "#hx-lights button:nth-child(3)")
        ok("창 — 다시 누르면 원래 크기로", until(lambda: not top().get("max"), 4), top())
        time.sleep(0.8)

        # 앱 메뉴 — ⋯ 와, 위 띠를 오른쪽으로 눌러도
        for what in ("⋯", "오른쪽 누름"):
            n = len(wins())
            if what == "⋯":
                press(p, "#hx-menu")
            else:
                click(*to_stage(p, *strip()), button=RIGHT)
            more = until(lambda: len(wins()) > n, 4)
            ok("창 — 앱 메뉴가 열린다(%s)" % what, more, [w["rect"] for w in wins()])
            A.shot("메뉴-" + ("단추" if what == "⋯" else "오른쪽누름"))
            tap("esc")
            ok("창 — Esc 로 닫힌다(%s)" % what, until(lambda: len(wins()) == n, 4), [w["rect"] for w in wins()])

        errs = C.page_errors(p)
        ok("창 — 화면 오류 없음", not errs, str(errs)[:400])
        press(p, "#hx-lights button:nth-child(1)")
    left = A.gone(30)
    ok("창 — 빨간 단추로 닫으면 앱도 끝난다(할 일이 없을 때)", not left, left)


SOURCES = "[('xkb', 'us'), ('ibus', 'hangul')]"


def source(i: int) -> bool:
    return bool(A.shell("""(() => { const m = Main.panel.statusArea.keyboard?._inputSourceManager; const s = m && m.inputSources[%d]; if (!s) return false;
        s.activate(true); return true; })()""" % i))


def keys() -> None:
    subprocess.run(["gsettings", "set", "org.freedesktop.ibus.engine.hangul", "initial-input-mode", "hangul"], check=False)
    subprocess.run(["gsettings", "set", "org.gnome.desktop.input-sources", "sources", SOURCES], check=False)
    two = until(lambda: A.shell("Object.keys(Main.panel.statusArea.keyboard?._inputSourceManager?.inputSources ?? {}).length") == 2, 20)
    ok("글쇠 — 한글(ibus-hangul)이 데스크톱에 올라왔다", two)
    bus = sorted(glob.glob(os.environ["XDG_CONFIG_HOME"] + "/ibus/bus/*"), key=os.path.getmtime)
    for how, env in (("Wayland 의 길", []), ("QT_IM_MODULE=ibus", ["--env", "QT_IM_MODULE=ibus"] + (["--env", "IBUS_ADDRESS_FILE=" + bus[-1]] if bus else []))):
        if not ok("글쇠 — 사본이 뜬다(%s)" % how, C.iso_start(*env)):
            continue
        with C.page() as p:
            do()
            time.sleep(1.5)
            raise_it()
            js(p, "switchTab('twitter'); 0")
            time.sleep(1)
            spot = jj(p, """(() => { const e = [...document.querySelectorAll('#tab-twitter input')].find(e => e.offsetParent && /^(text|search|)$/.test(e.getAttribute('type') || '') && !e.readOnly);
                if (!e) return null; e.scrollIntoView({block: 'center'}); e.value = ''; window._in = e; const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()""")
            if not ok("글쇠 — 글칸이 있다(%s)" % how, spot is not None):
                continue
            source(0)
            time.sleep(0.5)
            click(*to_stage(p, *spot))
            ok("글쇠 — 누른 글칸에 초점이 간다(%s)" % how, js(p, "document.activeElement === window._in"))
            tap("a", "b", "c")
            time.sleep(0.5)
            ok("글쇠 — 영문이 들어간다(%s)" % how, js(p, "window._in.value") == "abc", js(p, "window._in.value"))
            tap("ctrl+a", "back")
            time.sleep(0.4)
            ok("글쇠 — Ctrl+A · 지우기(%s)" % how, js(p, "window._in.value") == "", js(p, "window._in.value"))
            if two and source(1):
                time.sleep(1.2)
                tap(*"gksrmf", gap=0.12)
                time.sleep(0.6)
                A.shot("한글-" + ("wayland" if not env else "ibus"))
                tap("space")
                time.sleep(0.8)
                got = js(p, "window._in.value")
                ok("글쇠 — 한글이 들어간다(%s)" % how, got.strip() == "한글", repr(got))
                source(0)
                time.sleep(0.5)
            if env:      # 마지막 판은 글쇠로 끝낸다
                tap("ctrl+q")
                left = A.gone(25)
                ok("글쇠 — 할 일이 없으면 Ctrl+Q 로 바로 끝난다", not left, left)
        C.iso_stop()
    subprocess.run(["gsettings", "reset", "org.gnome.desktop.input-sources", "sources"], check=False)


def crawl(p, url: str, out, depth: int, pages: int, delay: float) -> None:
    js(p, """(function(){var g=function(i){return document.getElementById(i)};
      g('crawl-url').value=%s; g('crawl-depth').value=%d; g('crawl-maxpages').value=%d; g('crawl-delay').value=%s; g('crawl-path').value=%s; g('crawl-same-domain').checked=true;
      ['crawl-deep-scroll','crawl-security','crawl-exif','crawl-wait-login'].forEach(function(i){var e=g(i); if(e) e.checked=false});
      var m=g('crawl-method'); if(m) m.value=''; var rc=g('crawl-real-chrome'); if(rc) rc.checked=false; startCrawl();})()"""
       % (json.dumps(url), depth, pages, json.dumps(str(delay)), json.dumps(str(out))))


ENDED = ("Done", "완료", "중단됨", "중지됨", "Stopped", "Error", "오류")


def running(p) -> bool:
    return str(C.platform_stats(p, "crawl").get("status")) in ("크롤링 중", "로딩 중")


def app_log() -> str:
    try:
        return (C.ISO / "app.log").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def second(*args, secs: int = 25) -> int:
    """터미널에서 한 번 더 — 끝값(시간을 넘기면 -1)"""
    try:
        return subprocess.run([LAUNCH, *args], timeout=secs, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
    except subprocess.TimeoutExpired:
        return -1


def from_list() -> None:
    """독 · 앱 목록에서 한 번 더 누른 것처럼 — 데스크톱이 '앞으로 나와도 된다' 는 표를 함께 준다.
    ★ 누른 때를 적어 준다: 여기(Eval)에는 '지금 처리하는 누름' 이 없어 open_new_window 의 표는 때가 0 이고, 데스크톱이 낡은 표로 본다"""
    A.shell("(() => { const S = imports.gi.Shell; S.AppSystem.get_default().lookup_app('%s.desktop')"
            ".launch(global.display.get_current_time_roundtrip(), -1, S.AppLaunchGpu.APP_PREF); return true; })()" % A.APP_ID)


def again() -> None:
    srv, port = fixtures.serve(fixtures.build_site(C.work_dir("desktop_site")))
    url = "http://127.0.0.1:%d/index.html" % port
    try:
        if not ok("다시 — 사본이 뜬다", C.iso_start()):
            return
        out = C.ISO / "tmp" / "out"
        with C.page() as p:
            do()
            time.sleep(1.5)
            raise_it()
            press(p, "#hx-lights button:nth-child(2)")
            ok("다시 — 최소화된다", until(lambda: top().get("min"), 4), top())
            from_list()
            ok("다시 — 또 켜면 켜진 창이 앞으로 나온다", until(shown, 20), top())
            ok("다시 — 창은 하나뿐이다", len([w for w in wins() if w["type"] == 0]) == 1, wins())
            # 터미널에서는 표가 없다 — 데스크톱은 알림만 띄우므로 앱이 스스로 돌아와야 한다
            time.sleep(0.8)
            press(p, "#hx-lights button:nth-child(2)")
            ok("다시 — 한 번 더 최소화된다", until(lambda: top().get("min"), 4), top())
            ok("다시 — 터미널에서 켜도 곧 끝난다(끝값 0)", second() == 0)
            ok("다시 — 표 없이 켜도 최소화한 창이 돌아온다", until(shown, 20), top())

            crawl(p, url, out, 3, 60, 3.0)
            ok("다시 — 시험 수집이 돈다", until(lambda: running(p), 30), C.platform_stats(p, "crawl"))
            rc = second("--stop")
            st, dt = C.wait_status(p, "crawl", ("중단됨", "중지됨", "Stopped"), 40)
            ok("다시 — --stop 이 켜진 앱의 수집을 멈춘다", rc == 0 and dt is not None and C.iso_alive(), "끝값 %s · %s" % (rc, st))

            time.sleep(2)
            crawl(p, url, out, 3, 60, 10.0)       # 쪽이 여섯뿐이다 — 3초씩이면 물음을 다 보기 전에 끝난다
            until(lambda: running(p), 30)
            second("--quit")
            ok("다시 — 받는 중의 --quit 는 묻는다", until(asked, 8), [w["title"] for w in wins()])
            second("--quit")                      # 독의 '끝내기' 를 또 골랐다 — 물음이 두 겹이 되면 안 된다
            time.sleep(1)
            ok("다시 — 또 끝내려 해도 물음은 하나뿐이다", len([w for w in wins() if w["title"] == "ハンイシキ"]) == 1, [w["title"] for w in wins()])
            time.sleep(0.5)
            A.shot("끝내기-물음")
            tap("esc")
            ok("다시 — Esc 면 그대로 받는다", until(lambda: not asked(), 5) and C.iso_alive() and running(p), C.platform_stats(p, "crawl"))

            # 최소화한 채로 독의 '끝내기'(데스크톱이 모든 창을 닫으라고 한다) — 물음이 보이지 않으면 앱이 멎은 것과 같다
            raise_it()                            # 기록 창이 위에 있으면 단추가 눌리지 않는다
            press(p, "#hx-lights button:nth-child(2)")
            ok("다시 — 받는 중에도 최소화된다", until(lambda: top().get("min"), 4), top())
            A.shell("imports.gi.Shell.AppSystem.get_default().lookup_app('%s.desktop').request_quit()" % A.APP_ID)
            until(asked, 8)
            time.sleep(0.5)
            q = asked()
            ok("다시 — 최소화한 채로 독에서 끝내도 물음이 앞에 보인다", bool(q) and q["focus"] and not q["min"], wins())
            A.shot("독에서-끝내기-물음")
            tap("esc")
            ok("다시 — Esc 면 그대로 받는다(최소화)", until(lambda: not asked(), 5) and C.iso_alive() and running(p), wins())
            from_list()
            ok("다시 — 받는 중에도 창이 돌아온다", until(shown, 10), top())
            time.sleep(0.8)

            press(p, "#hx-lights button:nth-child(1)")
            ok("다시 — 받는 중에 닫으면 묻는다", until(asked, 8), [w["title"] for w in wins()])
            time.sleep(0.5)
            A.shot("닫기-물음")
            tap("esc")
            ok("다시 — Esc 면 창이 그대로", until(lambda: not asked(), 5) and bool(top()), wins())
            press(p, "#hx-lights button:nth-child(1)")
            until(asked, 8)
            time.sleep(0.5)
            tap("enter")
            ok("다시 — Enter(창만 닫기)면 창만 사라진다", until(lambda: not top(), 8) and C.iso_alive(), wins())
            time.sleep(3)
            ok("다시 — 창이 없어도 계속 받는다", C.iso_alive() and running(p), C.platform_stats(p, "crawl"))
            from_list()
            ok("다시 — 또 켜면 그 창이 다시 나온다", until(shown, 20) and js(p, "1+1") == 2, wins())
            p0 = pid()
            os.kill(p0, signal.SIGTERM)
        left = A.gone(40)
        ok("다시 — 받는 중의 종료 신호는 묻지 않고 끝난다", not left, left)
        ok("다시 — 제대로 끝났다고 적는다", "[exit] 정상 종료" in app_log(), app_log()[-300:])
        C.keep_log("ci-desktop_again.log")
        C.iso_stop()

        if not ok("다시 — 둘째 사본이 뜬다", C.iso_start()):
            return
        with C.page() as p:
            do()
            time.sleep(1)
            raise_it()
            crawl(p, url, C.ISO / "tmp" / "out", 1, 4, 3.0)
            until(lambda: running(p), 30)
            press(p, "#hx-lights button:nth-child(1)")
            until(asked, 8)
            time.sleep(0.4)
            tap("enter")
            until(lambda: not top(), 8)
        left = A.gone(120)
        ok("다시 — 뒤에서 하던 일이 끝나면 앱도 스스로 끝난다", not left and "[exit] 정상 종료" in app_log(), left or app_log()[-300:])
        C.keep_log("ci-desktop_behind.log")
    finally:
        C.iso_stop()
        srv.shutdown()


def crash() -> None:
    if ok("되살리기 — 사본이 뜬다", C.iso_start()):
        kids = [q for q, exe in A.ours().items() if "QtWebEngineProcess" in exe and b"--type=renderer" in Path("/proc/%d/cmdline" % q).read_bytes()]
        for q in kids:
            os.kill(q, signal.SIGKILL)
        ok("되살리기 — 화면을 그리는 프로세스를 죽였다", bool(kids), kids)
        time.sleep(6)
        with C.page() as p:
            live = until(lambda: js(p, "!!(window.backend && document.querySelector('.nav-item') && typeof platformStats !== 'undefined')"), 20)
            ok("되살리기 — 화면이 다시 뜨고 앱과 이어진다", live and C.iso_alive())
            ok("되살리기 — 기록에 남긴다", "화면 프로세스가 끝났다" in app_log())
            A.shot("되살린-화면")
    C.iso_stop()

    home = C.work_dir("quick_home")
    env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"), XDG_DATA_HOME=str(home / ".local/share"), XDG_CACHE_HOME=str(home / ".cache"),
               XDG_STATE_HOME=str(home / ".local/state"), HANISHIKI_NO_NOTIFICATION="1")
    for secs in (1.2, 1.2, 9):
        log = open(C.work_dir() / "quick.log", "ab")
        q = subprocess.Popen([LAUNCH], env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        time.sleep(secs)
        q.send_signal(signal.SIGTERM)
        try:
            q.wait(30)
        except subprocess.TimeoutExpired:
            q.kill()
            ok("되살리기 — 켜자마자 꺼도 끝난다", False, secs)
        A.gone(15)
    flag = glob.glob(str(home / ".local/share/**/software_render"), recursive=True)
    ok("되살리기 — 켜자마자 두 번 꺼도 그래픽 카드를 계속 쓴다", not flag and "화면을 띄우지 못함" not in (C.work_dir() / "quick.log").read_text(errors="replace"), flag)


def frames() -> None:
    for env, what in (("HANISHIKI_SYSTEM_FRAME=1", "보통 제목 줄"), ("HANISHIKI_SOFTWARE_RENDER=1", "그래픽 카드 없이")):
        if not ok("창틀 — 사본이 뜬다(%s)" % what, C.iso_start("--env", env)):
            C.iso_stop()
            continue
        with C.page() as p:
            time.sleep(1.5)
            raise_it()
            if "FRAME" in env:
                ok("창틀 — 화면이 그리는 단추 셋이 없다", js(p, "document.getElementById('hx-lights').hidden"))
            else:
                ok("창틀 — 그래픽 카드 없이 그린다고 적는다", "GPU 없이 그리기 켜짐" in app_log())
            ok("창틀 — 화면이 그려진다(%s)" % what, js(p, "document.body.innerText.length > 200"))
            A.shot("창틀-" + what.replace(" ", ""))
            errs = C.page_errors(p)
            ok("창틀 — 화면 오류 없음(%s)" % what, not errs, str(errs)[:300])
        C.iso_stop()


def mounted(d: str) -> str:
    r = subprocess.run(["findmnt", "-n", "-o", "FSTYPE", d], capture_output=True, text=True)
    return r.stdout.strip()


def disks() -> None:
    srv, port = fixtures.serve(fixtures.build_site(C.work_dir("desktop_site2")))
    url, base = "http://127.0.0.1:%d/index.html" % port, "/media/" + os.environ.get("USER", "illusion")
    try:
        if not ok("디스크 — 사본이 뜬다", C.iso_start()):
            return
        with C.page() as p:
            gone = base + "/빠진 디스크"
            crawl(p, url, gone + "/받은것", 1, 3, 0.2)
            time.sleep(8)
            said = js(p, "(document.getElementById('crawl-log')||{}).innerText||''")
            ok("디스크 — 빠진 디스크로는 받지 않고 까닭을 말한다", "연결되어 있지" in said and not running(p), said[-300:])
            ok("디스크 — 그 자리에 폴더를 만들지 않는다", not os.path.exists(gone))
            for d in sorted(glob.glob(base + "/*")):
                fs = mounted(d)
                if not fs:
                    continue
                out = d + "/받은 것"
                crawl(p, url, out, 2, 10, 0.2)
                time.sleep(1)
                st, dt = C.wait_status(p, "crawl", ENDED, 120)
                got = glob.glob(out + "/**/*.html", recursive=True)
                ok("디스크 — %s 에 받는다" % fs, dt is not None and str(st.get("status")) in ("Done", "완료") and len(got) >= 3, "%s · html %d" % (st, len(got)))
                half = [f for f in glob.glob(out + "/**/*", recursive=True) if f.endswith((".part", ".tmp"))]
                ok("디스크 — %s 에 반쪽이 남지 않는다" % fs, not half, half[:3])
            errs = C.page_errors(p)
            ok("디스크 — 화면 오류 없음", not errs, str(errs)[:300])
    finally:
        C.keep_log("ci-desktop_disks.log")
        C.iso_stop()
        srv.shutdown()


def behind() -> None:
    """창 메뉴의 크기 · 물음이 떠 있는 사이 끝난 일 · 창 없이 지켜보는 内閣会 · 한국어 우분투의 받은 파일 폴더"""
    srv, port = fixtures.serve(fixtures.build_site(C.work_dir("desktop_site3")))
    url, home = "http://127.0.0.1:%d/index.html" % port, C.ISO / "home"
    try:
        if not ok("뒤에서 — 사본이 뜬다", C.iso_start()):
            return
        with C.page() as p:
            do()
            time.sleep(1.5)
            raise_it()
            # 앱 메뉴 → 창 → 핸드폰 크기로 · 넓게. 최대화한 창에서 골라도 그 크기가 된다
            for what, steps, want, big in (("핸드폰 크기로", 3, (750, 1360), True), ("넓게", 4, (2360, 1360), False), ("핸드폰 크기로", 3, (750, 1360), False)):
                if big:
                    press(p, "#hx-lights button:nth-child(3)")
                    until(lambda: top().get("max"), 4)
                    time.sleep(0.8)
                n = len(wins())
                press(p, "#hx-menu")
                until(lambda: len(wins()) > n, 4)
                tap("down", "down", "right", gap=0.3)
                tap(*["down"] * steps, gap=0.2)
                if big:
                    A.shot("메뉴-창")
                tap("enter", gap=0.3)
                good = until(lambda: top() and not top()["max"] and near(top()["rect"][2], want[0], 8) and near(top()["rect"][3], want[1], 40), 6)
                ok("뒤에서 — 메뉴의 '%s'%s" % (what, "(최대화한 창에서)" if big else ""), good, "%s (바란 것 %s)" % (top(), want))
                if not good:
                    tap("esc", "esc", "esc")

            # 물음이 떠 있는 사이 하던 일이 끝난다 — 그 뒤 '창만 닫기' 를 누르면 앱도 스스로 끝난다(보이지 않게 남지 않는다)
            crawl(p, url, C.ISO / "tmp" / "out", 1, 3, 0.5)
            until(lambda: running(p), 30)
            n = len(wins())
            press(p, "#hx-lights button:nth-child(1)")
            asked = until(lambda: len(wins()) > n, 8)
            done = until(lambda: not running(p), 60)
            time.sleep(1.5)
            ok("뒤에서 — 물음이 떠 있는 사이에도 하던 일은 이어지고 끝난다", bool(asked) and bool(done), C.platform_stats(p, "crawl"))
            tap("enter")
        left = A.gone(40)
        ok("뒤에서 — 그 뒤 창만 닫으면 앱도 스스로 끝난다", not left and "[exit] 정상 종료" in app_log(), left or app_log()[-300:])
        C.keep_log("ci-desktop_behind1.log")

        # 한국어 우분투 — 받은 파일 폴더의 이름이 '다운로드' 다
        C.iso_stop(wipe=False)
        (home / ".config").mkdir(parents=True, exist_ok=True)
        (home / ".config/user-dirs.dirs").write_text('XDG_DOWNLOAD_DIR="$HOME/다운로드"\nXDG_DOCUMENTS_DIR="$HOME/문서"\n', encoding="utf-8")
        (home / "다운로드").mkdir(exist_ok=True)
        if not ok("뒤에서 — 둘째 사본이 뜬다", C.iso_start(wipe_first=False)):
            return
        with C.page() as p:
            do()
            time.sleep(1.5)
            raise_it()
            crawl(p, url, "~/Downloads/시험", 1, 3, 0.2)
            time.sleep(1)
            C.wait_status(p, "crawl", ENDED, 60)
            got = [str(x.relative_to(home)) for x in home.glob("*/시험/**/*.html")]
            ok("뒤에서 — 화면의 '~/Downloads' 는 그 컴퓨터의 받은 파일 폴더다", bool(got) and all(x.startswith("다운로드/") for x in got) and not (home / "Downloads").exists(), got[:3])

            # 内閣会 가 켜져 있으면 — 닫아도 묻지 않고 뒤에서 지켜본다. 다시 켜면 그 창이 나오고, 끄고 닫으면 끝난다
            js(p, """(function(){ naikakukaiWatches = [{platform:'tumblr', target:'akashi', path:%s}]; renderNaikakukaiList(); saveConfig(); startNaikakukai(); return true; })()""" % json.dumps(str(C.ISO / "tmp" / "nk")))
            on = until(lambda: js(p, "document.getElementById('naikakukai-start-btn').disabled"), 10)
            n = len(wins())
            press(p, "#hx-lights button:nth-child(1)")
            hid = until(lambda: not wins(), 8)
            time.sleep(6)
            ok("뒤에서 — 内閣会 가 켜져 있으면 닫아도 묻지 않고 뒤에 남는다", bool(on) and bool(hid) and C.iso_alive() and not wins(), {"켜졌나": on, "창": wins(), "앞의 창 수": n})
            from_list()
            ok("뒤에서 — 또 켜면 그 창이 다시 나온다", until(lambda: top() and not top()["min"], 20) and js(p, "document.getElementById('naikakukai-start-btn').disabled") is True, wins())
            js(p, "stopNaikakukai(); true")
            until(lambda: js(p, "!document.getElementById('naikakukai-start-btn').disabled"), 20)
            press(p, "#hx-lights button:nth-child(1)")
        left = A.gone(40)
        ok("뒤에서 — 内閣会 를 끄고 닫으면 앱도 끝난다", not left and "[exit] 정상 종료" in app_log(), left or app_log()[-300:])
        C.keep_log("ci-desktop_behind2.log")
    finally:
        C.iso_stop()
        srv.shutdown()


def modules() -> None:
    """설정 → 모듈 업데이트 — 진짜 PyPI 에서. 꾸러미 안(/opt)이 아니라 사용자의 자료 폴더에 들어가고, 도우미가 그것으로 돈다"""
    if not ok("모듈 — 사본이 뜬다", C.iso_start()):
        return
    with C.page() as p:
        time.sleep(1.5)
        text = "(document.getElementById('settings-log')||{}).innerText||''"
        js(p, "backend.updateModules(); true")
        said = until(lambda: "모듈 업데이트 완료" in (js(p, text) or ""), 420, 1.0)
        log = js(p, text) or ""
        ok("모듈 — 갱신이 실패 없이 끝난다", bool(said) and "실패: 0)" in log, log[-500:])
        over = glob.glob(str(C.ISO / "home/.local/share/**/pypkgs_linux"), recursive=True)
        ok("모듈 — 새 모듈은 자료 폴더에 들어간다", bool(over) and len(os.listdir(over[0])) > 3, [over, sorted(os.listdir(over[0]))[:12] if over else ""])
        errs = C.page_errors(p)
        ok("모듈 — 화면 오류 없음", not errs, str(errs)[:300])
    env = dict(os.environ, HOME=str(C.ISO / "home"), XDG_DATA_HOME=str(C.ISO / "home/.local/share"))
    r = subprocess.run([TOOLS + "/yt-dlp", "--version"], env=env, capture_output=True, text=True, timeout=90)
    ok("모듈 — 갱신한 뒤에도 영상 받는 도구가 돈다", r.returncode == 0 and r.stdout.strip()[:2] == "20", (r.stdout + r.stderr)[-200:])
    C.keep_log("ci-desktop_modules.log")
    C.iso_stop()


READ_KEY = "import sys; sys.path.insert(0, %r); import twitter_daemon as d; print(repr(d._linux_keyring_password(60)))" % TOOLS


def keyring() -> None:
    """시험 세션에만 있는 열쇠고리를 지어 쓴다 — 비밀번호도 여기서 지은 것이다"""
    if not all(subprocess.run(["which", c], capture_output=True).returncode == 0 for c in ("gnome-keyring-daemon", "secret-tool")):
        print("   (gnome-keyring · libsecret-tools 가 없어 건너뜀)", flush=True)
        return
    daemon = subprocess.Popen(["gnome-keyring-daemon", "--replace", "--foreground", "--unlock", "--components=secrets"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    daemon.stdin.write(b"abcd")
    daemon.stdin.close()
    time.sleep(2)
    try:
        for label, app, secret in (("Something Else", "other", b"no"), ("Chrome Safe Storage", "chrome", b"hs-test-key")):
            subprocess.run(["secret-tool", "store", "--label=" + label, "xdg:schema", "chrome_libsecret_os_crypt_password_v2", "application", app], input=secret, check=False, timeout=20)
        first = subprocess.run([sys.executable, "-B", "-c", READ_KEY], capture_output=True, text=True, timeout=90)
        ok("열쇠고리 — 열려 있으면 묻지 않고 읽는다", "hs-test-key" in first.stdout, (first.stdout + first.stderr)[-300:])
        subprocess.run(["gdbus", "call", "--session", "--dest", "org.freedesktop.secrets", "--object-path", "/org/freedesktop/secrets",
                        "--method", "org.freedesktop.Secret.Service.Lock", "[objectpath '/org/freedesktop/secrets/collection/login']"], capture_output=True, timeout=20)
        for what, keys_, want in (("취소", ("esc",), None), ("비밀번호", ("a", "b", "c", "d", "enter"), "hs-test-key")):
            q = subprocess.Popen([sys.executable, "-B", "-c", READ_KEY], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            asked = until(lambda: A.shell("Main.modalCount > 0"), 25)
            time.sleep(1)
            A.shot("열쇠고리-" + what)
            if asked:
                tap(*keys_, gap=0.15)
            try:
                said = q.communicate(timeout=75)[0]
            except subprocess.TimeoutExpired:
                q.kill()
                said = "답이 없음"
            good = want in said if want else said.startswith("(None, ") and len(said) > 14
            ok("열쇠고리 — 잠겨 있으면 데스크톱이 묻고, %s" % ("취소하면 까닭을 말한다" if want is None else "비밀번호를 넣으면 읽는다"), bool(asked) and good, said[-300:])
    finally:
        daemon.terminate()


ALL = {"window": window, "keys": keys, "again": again, "behind": behind, "crash": crash, "frames": frames, "disks": disks, "keyring": keyring, "modules": modules}


def main() -> int:
    for name in sys.argv[1:] or ALL:
        print("\n▶ " + name, flush=True)
        try:
            ALL[name]()
        except Exception as e:  # noqa: BLE001 — 한 묶음이 넘어져도 나머지는 본다
            import traceback
            traceback.print_exc()
            ok("%s — 시험 도중 오류 없음" % name, False, "%s: %s" % (type(e).__name__, e))
            try:
                A.shot("넘어짐-" + name)
                C.keep_log("ci-desktop_%s.log" % name)
            except Exception:  # noqa: BLE001
                pass
        finally:
            C.iso_stop()
            A.gone(15)
    return ok.summary()


if __name__ == "__main__":
    sys.exit(main())
