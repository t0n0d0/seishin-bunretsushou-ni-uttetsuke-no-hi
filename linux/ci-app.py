#!/usr/bin/env python3
"""화면 세션 안에서 깔린 앱을 사용자처럼 켜 보고 사진을 찍는다 — linux/ci-session.sh 가 띄운 세션에서 돌린다.

    linux/ci-session.sh --size 2560x1600 --scale 2 -- /opt/hanishiki/Resources/python_env/bin/python3 -B linux/ci-app.py

  1  Dock 에서 누른 것처럼(앱 목록의 com.hanishiki.app) 켠다 — 창이 뜨는가 · Wayland 인가 · Dock 이 제 아이콘과 짝지어 아는가 · 닫으면 다 끝나는가
  2  격리 사본(akashi/iso.py)을 켜 밝은 화면 · 어두운 화면을 찍고 배율 · 화면 오류를 본다. 끄고 남은 프로세스를 본다
사진은 <세션 폴더>/shots, 사본의 기록은 <세션 폴더>/app.log. 끝값 0 통과 · 1 실패.
"""
import ast
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
AKASHI = HERE.parent / "mac" / "chernobyl" / "akashi"
sys.path.insert(0, str(AKASHI / "tests"))
import _common as C  # noqa: E402

APP_ID = "com.hanishiki.app"
OUT = Path(os.environ.get("HS_OUT") or C.work_dir("ci-app"))
GNOME = os.environ.get("HS_KIND") == "gnome"
ok = C.Checks()

WINDOWS_JS = """(() => { const t = imports.gi.Shell.WindowTracker.get_default();
  return global.get_window_actors().map(a => a.meta_window).filter(w => w.get_window_type() === 0).map(w => {
    const app = t.get_window_app(w), r = w.get_frame_rect(), ic = app ? app.get_icon() : null;
    return { app: app ? app.get_id() : '', icon: ic ? ic.to_string() : '', cls: w.get_wm_class(), wayland: w.get_client_type() === 0,
             pid: w.get_pid(), title: w.get_title(), rect: [r.x, r.y, r.width, r.height], decorated: w.decorated }; }); })()"""


def shell(js: str):
    """GNOME 셸에게 묻는다(시험 세션은 --unsafe-mode 라 열려 있다). 못 물으면 None."""
    r = subprocess.run(["gdbus", "call", "--session", "--timeout", "20", "--dest", "org.gnome.Shell", "--object-path", "/org/gnome/Shell",
                        "--method", "org.gnome.Shell.Eval", js], capture_output=True, text=True)
    t = r.stdout.strip()
    if not t.startswith("(true, "):
        print("   (셸의 답: %s)" % (t or r.stderr.strip())[:300], flush=True)
        return None
    body = ast.literal_eval(t[len("(true, "):-1])
    return json.loads(body) if body else ""


def ours() -> dict:
    """이 사용자의 프로세스 가운데 실행 파일이 /opt/hanishiki 아래인 것(이 시험을 돌리는 파이썬과 그 조상은 뺀다)."""
    skip, p = set(), os.getpid()
    while p > 1:
        skip.add(p)
        p = int(Path("/proc/%d/stat" % p).read_text().rpartition(")")[2].split()[1])
    found = {}
    for d in Path("/proc").glob("[0-9]*"):
        try:
            exe = os.readlink(d / "exe")
            if exe.startswith("/opt/hanishiki/") and int(d.name) not in skip and ") Z " not in (d / "stat").read_text():
                found[int(d.name)] = exe
        except OSError:
            continue
    return found


def gone(secs: float) -> dict:
    end = time.time() + secs
    while time.time() < end and ours():
        time.sleep(0.5)
    return ours()


def shot(name: str) -> None:
    r = subprocess.run(["bash", str(HERE / "ci-session.sh"), "--shot", name])
    ok("사진 — " + name, r.returncode == 0)


def main_window(secs: float):
    end = time.time() + secs
    while time.time() < end:
        w = next((w for w in shell(WINDOWS_JS) or [] if "hanishiki" in (w["cls"] or "").lower() or w["app"].startswith(APP_ID)), None)
        if w:
            return w
        time.sleep(1)
    return None


def from_dock() -> None:
    print("\n▶ Dock 에서 켜기", flush=True)
    found = shell("(() => { const a = imports.gi.Shell.AppSystem.get_default().lookup_app('%s.desktop'); if (!a) return false; a.activate(); return a.get_name(); })()" % APP_ID)
    if not ok("앱 목록에 있다", bool(found), found):
        return
    w = main_window(90)
    if not ok("창이 뜬다", w is not None, w or ours()):
        shot("dock-실패")
        return
    time.sleep(8)                      # 화면이 다 그려질 때까지
    w = main_window(5) or w
    ok("Wayland 로 떴다(XWayland 아님)", w["wayland"], w)
    ok("Dock 이 창을 제 앱으로 안다", w["app"] == APP_ID + ".desktop", w["app"])
    ok("아이콘 이름", APP_ID in w["icon"], w["icon"])
    ok("시스템 제목 줄이 없다", not w["decorated"], w["rect"])
    shot("dock-첫실행")
    shell("global.get_window_actors().map(a => a.meta_window).filter(w => w.get_pid() === %d).forEach(w => w.delete(global.get_current_time()))" % w["pid"])
    left = gone(30)
    ok("창을 닫으면 앱도 도우미도 끝난다", not left, left)
    if left:
        shot("dock-닫은뒤")
        for pid in left:
            C.iso.proc.terminate(pid, grace=5)


def portal_says() -> str:
    """데스크톱 포털이 말하는 밝게 · 어둡게 — 1 이 어둡게"""
    r = subprocess.run(["gdbus", "call", "--session", "--timeout", "10", "--dest", "org.freedesktop.portal.Desktop", "--object-path", "/org/freedesktop/portal/desktop",
                        "--method", "org.freedesktop.portal.Settings.Read", "org.freedesktop.appearance", "color-scheme"], capture_output=True, text=True)
    return (r.stdout.strip() or r.stderr.strip())[:200]


def scheme(v: str) -> None:
    subprocess.run(["gsettings", "set", "org.gnome.desktop.interface", "color-scheme", v], check=False)
    time.sleep(3)


# Qt 가 포털의 말을 들었는지는 이 기록에서만 보인다
THEME_LOG = ("--env", "QT_LOGGING_RULES=qt.qpa.theme*=true;qt.qpa.qgtk3*=true;qt.qpa.gtk*=true")


def style_lines() -> list:
    """사본의 기록에서 스타일 이야기만 — 앱의 [테마] 줄 · Qt 가 읽은 GTK 테마 · 포털을 못 읽은 까닭"""
    try:
        log = (C.ISO / "app.log").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return [x[:200] for x in log.splitlines() if "[테마]" in x or "GTK theme " in x or "qt.qpa.theme.gnome" in x]


def who_differs(pg) -> None:
    """스타일이 어긋났을 때 — 화면 · 포털 · Qt 가운데 누가 다르게 아는지"""
    print("   화면: %s" % pg.eval("JSON.stringify({dark: matchMedia('(prefers-color-scheme: dark)').matches, "
                                  "theme: document.documentElement.getAttribute('data-theme'), saved: localStorage.getItem('ntTheme')})"))
    print("   포털의 답: %s" % portal_says())
    print("   앱의 기록:\n      " + "\n      ".join(style_lines()[-12:] or ["(없음)"]), flush=True)


def isolated_copy() -> None:
    print("\n▶ 격리 사본 — 밝게 · 어둡게", flush=True)
    if not ok("사본이 뜬다", C.iso_start(*THEME_LOG)):
        shot("사본-실패")
        C.keep_log("ci-app_app.log")
        return
    try:
        with C.page() as pg:
            info = json.loads(pg.eval("JSON.stringify({dpr: devicePixelRatio, w: innerWidth, h: innerHeight, cls: document.documentElement.className + ' ' + document.body.className, lang: navigator.language})"))
            print("   화면: %s" % json.dumps(info, ensure_ascii=False), flush=True)
            want = float(os.environ.get("HS_SCALE") or 1)
            ok("배율 %g 로 또렷하게 그린다" % want, abs(info["dpr"] - want) < 0.01, info["dpr"])
            dark = "matchMedia('(prefers-color-scheme: dark)').matches"
            painted = "document.documentElement.getAttribute('data-theme')"      # 화면의 '자동' 이 정한 것 — 이것이 색을 고른다
            if GNOME:
                scheme("prefer-light")
                ok("밝은 스타일을 따른다", pg.eval(dark) is False and pg.eval(painted) == "light", pg.eval(painted))
                shot("밝게")
                heard = subprocess.Popen(["gdbus", "monitor", "--session", "--dest", "org.freedesktop.portal.Desktop"], stdout=subprocess.PIPE, text=True)
                time.sleep(0.5)
                scheme("prefer-dark")
                if not ok("어두운 스타일로 바꾸면 켜진 채로 따라간다", pg.eval(dark) is True and pg.eval(painted) == "dark", pg.eval(painted)):
                    heard.terminate()
                    print("   포털의 답: %s" % portal_says())
                    print("   포털의 알림: %s" % heard.communicate()[0].strip()[-600:])
                    print("   셸이 쓰는 값: %s" % shell("imports.gi.St.Settings.get().color_scheme"), flush=True)
                heard.terminate()
                shot("어둡게")
                scheme("prefer-light")
                ok("다시 밝게 바꾸면 밝아진다", pg.eval(dark) is False and pg.eval(painted) == "light", pg.eval(painted))
            else:
                shot("x11")
            errs = C.page_errors(pg)
            ok("화면에 오류가 없다", not errs, str(errs)[:600])
    finally:
        log = C.ISO / "app.log"
        if log.exists():
            (OUT / "app.log").write_bytes(log.read_bytes())
        C.iso_stop()
    left = gone(20)
    ok("끄면 남는 프로세스가 없다", not left, left)
    if GNOME:
        scheme("prefer-dark")
        try:
            if ok("어두운 스타일에서 켠다", C.iso_start(*THEME_LOG)):
                with C.page() as pg:
                    # 어두워지기를 기다려 주지 않는다 — iso_start 가 자가진단까지 기다려 켠 지 이미 여러 초다. 그 사이에 뒤집힌 것도 고장이다:
                    #   화면은 Qt 가 알릴 때만 바뀌고 그때마다 '바뀌었다' 가 적히므로, 그 줄 없이 어두우면 첫 그림부터 어두웠던 것이다
                    flips = [x for x in style_lines() if "바뀌었다" in x]
                    if not ok("어두운 스타일에서 켜면 처음부터 어둡다", pg.eval(painted) == "dark" and pg.eval(dark) is True and not flips, pg.eval(painted)):
                        who_differs(pg)
                    shot("어두운-첫화면")
                    # 켤 때 잡아 둔 스타일을 Qt 에 돌려준 뒤 — 나중에 여는 창도 어둡고, 스타일을 바꾸면 따라간다
                    end = time.time() + 10
                    while time.time() < end and not any("돌려주었다" in x for x in style_lines()):
                        time.sleep(0.5)
                    pg.eval("backend.openFeatureWindow('tumblr', 'Tumblr')")
                    end, sub = time.time() + 30, None
                    while time.time() < end and not sub:
                        time.sleep(0.5)
                        sub = next((x for x in C.page_targets(C.PORT) if "window=" in x.get("url", "")), None)
                    if ok("기능 창이 열린다", sub):
                        with C.Page(sub["webSocketDebuggerUrl"]) as w:
                            w.wait_for(painted, 30)
                            ok("나중에 연 창도 어둡다", w.eval(painted) == "dark", w.eval(painted))
                    scheme("default")      # GNOME 의 '어두운 스타일' 단추가 끌 때 쓰는 값 — prefer-light 가 아니다
                    if not ok("어둡게 켠 뒤에도 스타일을 따라간다", pg.eval(painted) == "light" and pg.eval(dark) is False, pg.eval(painted)):
                        who_differs(pg)
        finally:
            log = C.ISO / "app.log"
            if log.exists():
                (OUT / "app-dark.log").write_bytes(log.read_bytes())
            C.iso_stop()
            scheme("prefer-light")


def main() -> int:
    if GNOME:
        from_dock()
    isolated_copy()
    return ok.summary()


if __name__ == "__main__":
    sys.exit(main())
