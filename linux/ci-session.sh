#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════
# ci-session.sh — 모니터 없는 GNOME(Wayland) 세션을 띄우고, 그 안에서 명령을 돌리며 화면을 찍는다.
#
#   linux/ci-session.sh [옵션] -- <명령 …>
#     --out <폴더>      기록과 화면(기본 linux/out/session) — shots/*.png · gnome-shell.log · command.log
#     --size 1440x900   가상 모니터의 크기
#     --scale 2         배율(정수). 실제 컴퓨터와 같게 보려면 --size 2560x1600 --scale 2
#     --dark            어두운 스타일로
#     --every 20        명령이 도는 동안 이 초마다 한 장(0 이면 처음과 끝만). 앞 장과 같으면 버린다
#     --limit 3000      명령을 이 초까지만 기다린다
#     --xvfb            둘째 길 — GNOME 대신 Xvfb(X11). GNOME 이 뜨지 않는 곳에서만
#   linux/ci-session.sh --shot <이름>       세션 안에서 도는 명령이 '지금' 한 장 찍을 때
#
#   끝값은 명령의 끝값이다. 세션이 뜨지 않으면 90.
#
#   왜 이렇게 하나(GNOME 46 에서 확인한 것)
#     · gnome-shell --headless --virtual-monitor 는 그래픽 카드도 로그인도 없이 뜬다(소프트웨어 렌더링).
#     · org.gnome.Shell.Screenshot 은 정해진 프로그램에만 열려 있다. --unsafe-mode 로 띄운 세션에서는 누구나 부를 수 있다 — 시험용
#       세션에만 쓴다. 같은 까닭으로 org.gnome.Shell.Eval 도 열려, X11 화면 번호를 묻고 처음에 뜨는 개요를 닫는 데 쓴다.
#     · 세션을 컴퓨터의 것과 갈라 놓는다: 제 XDG_RUNTIME_DIR(소켓 경로가 108자를 넘으면 안 되므로 짧게) · 제 홈 · 제 D-Bus.
# ═══════════════════════════════════════════════════════════════════════════
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SELF="$HERE/$(basename "${BASH_SOURCE[0]}")"
note() { printf '[세션] %s\n' "$*" >&2; }

# ── 한 장 찍기 ──
gnome_eval() { gdbus call --session --timeout 15 --dest org.gnome.Shell --object-path /org/gnome/Shell --method org.gnome.Shell.Eval "$1" 2>/dev/null; }
shot() {   # shot <이름> → $HS_OUT/shots/<이름>.png
    local f="$HS_OUT/shots/$1.png"
    if [ "${HS_KIND:-}" = xvfb ]; then
        import -silent -window root "$f" 2>>"$HS_OUT/shots.log"
    else
        gdbus call --session --timeout 30 --dest org.gnome.Shell.Screenshot --object-path /org/gnome/Shell/Screenshot \
            --method org.gnome.Shell.Screenshot.Screenshot false false "$f" >/dev/null 2>>"$HS_OUT/shots.log"
    fi
    [ -s "$f" ]
}
if [ "${1:-}" = --shot ]; then
    [ -n "${HS_OUT:-}" ] || { note "세션 안에서만 찍을 수 있습니다"; exit 2; }
    shot "${2:?이름을 주십시오}"; exit $?
fi

# ═════════════ 세션 안쪽 — 아래의 바깥쪽이 dbus-run-session 으로 다시 부른다 ═════════════
if [ "${HS_INNER:-}" = 1 ]; then
    unset HS_INNER
    export HS_OUT HS_KIND
    SHELL_PID= ; LOOP_PID=
    finish() {
        [ -z "$LOOP_PID" ] || kill "$LOOP_PID" 2>/dev/null
        # 세션이 낳은 것(ibus · Xwayland · 포털 …)은 저마다 제 세션으로 갈라져 나간다 — 우리 실행 폴더를 물려받은 것만 거둔다
        local p
        for p in $(grep -lsz "^XDG_RUNTIME_DIR=$XDG_RUNTIME_DIR$" /proc/[0-9]*/environ 2>/dev/null | cut -d/ -f3); do
            [ "$p" = "$$" ] || [ "$p" = "$PPID" ] || kill "$p" 2>/dev/null
        done
        [ -z "$SHELL_PID" ] || { sleep 1; kill -9 "$SHELL_PID" 2>/dev/null; }
    }
    trap finish EXIT
    mkdir -p "$HOME" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_CACHE_HOME" "$XDG_STATE_HOME"

    if [ "$HS_KIND" = xvfb ]; then
        Xvfb -displayfd 3 -screen 0 "${HS_SIZE}x24" -nolisten tcp 3>"$XDG_RUNTIME_DIR/xnum" >"$HS_OUT/xvfb.log" 2>&1 &
        SHELL_PID=$!
        for _ in $(seq 50); do [ -s "$XDG_RUNTIME_DIR/xnum" ] && break; sleep 0.2; done
        [ -s "$XDG_RUNTIME_DIR/xnum" ] || { note "Xvfb 가 뜨지 않았습니다"; tail -n 20 "$HS_OUT/xvfb.log" >&2; exit 90; }
        DISPLAY=":$(tr -d '[:space:]' < "$XDG_RUNTIME_DIR/xnum")"; export DISPLAY XDG_SESSION_TYPE=x11
        unset WAYLAND_DISPLAY
        note "Xvfb $DISPLAY ($HS_SIZE)"
    else
        # 시험을 흔드는 것들을 끈다: 처음 인사 창 · 화면 꺼짐 · 잠금 · 움직임. 창 단추는 실제 컴퓨터처럼 왼쪽
        gsettings set org.gnome.shell welcome-dialog-last-shown-version '9999'
        gsettings set org.gnome.desktop.session idle-delay 0
        gsettings set org.gnome.desktop.screensaver lock-enabled false
        gsettings set org.gnome.desktop.interface enable-animations false
        gsettings set org.gnome.desktop.notifications show-banners false      # 세션의 알림 띠가 사진을 가린다 — 알림은 그대로 쌓인다
        gsettings set org.gnome.desktop.wm.preferences button-layout 'close,minimize,maximize:'
        [ "$HS_DARK" = 0 ]  || gsettings set org.gnome.desktop.interface color-scheme prefer-dark
        [ "$HS_SCALE" = 1 ] || gsettings set org.gnome.desktop.interface scaling-factor "$HS_SCALE"

        # 어느 포털을 쓰는지 적은 것은 진짜 데스크톱의 세션 꾸러미에 들어 있다. 여기에는 없고, 없으면 포털이 '설정'(밝게 · 어둡게)을 아예 내놓지 않는다
        if ! ls /usr/share/xdg-desktop-portal/*portals.conf >/dev/null 2>&1; then
            mkdir -p "$XDG_CONFIG_HOME/xdg-desktop-portal"
            printf '[preferred]\ndefault=gnome;gtk;\norg.freedesktop.impl.portal.Secret=gnome-keyring;\n' > "$XDG_CONFIG_HOME/xdg-desktop-portal/portals.conf"
        fi
        # 셸이 뜨자마자 ibus 가 포털을 부른다 — 그때 화면의 이름을 모르면 포털의 속(gtk · gnome)이 'cannot open display' 로 죽고, 그 세션
        #   내내 설정(밝게 · 어둡게) · 파일 고르기가 없다. 실제 컴퓨터에서는 gnome-session 이 먼저 알려 둔다. 소켓 이름은 우리가 정하므로 미리 적는다.
        dbus-update-activation-environment WAYLAND_DISPLAY=wayland-hs XDG_CURRENT_DESKTOP XDG_SESSION_TYPE XDG_RUNTIME_DIR
        gnome-shell --headless --unsafe-mode --virtual-monitor "$HS_SIZE" --wayland-display wayland-hs >"$HS_OUT/gnome-shell.log" 2>&1 &
        SHELL_PID=$!
        up=0
        for _ in $(seq 120); do
            kill -0 "$SHELL_PID" 2>/dev/null || break
            if [ -S "$XDG_RUNTIME_DIR/wayland-hs" ] && [ "$(gnome_eval '1+1')" = "(true, '2')" ]; then up=1; break; fi
            sleep 0.5
        done
        [ "$up" = 1 ] || { note "GNOME 이 뜨지 않았습니다"; tail -n 60 "$HS_OUT/gnome-shell.log" >&2; exit 90; }
        export WAYLAND_DISPLAY=wayland-hs
        # X11(XWayland)로 물러서는 길도 시험할 수 있게 — 화면 번호와 열쇠는 셸의 환경에만 있다
        for v in DISPLAY XAUTHORITY; do
            x="$(gnome_eval "GLib.getenv('$v')" | sed -nE "s/^\(true, '\"(.*)\"'\)$/\1/p")"
            [ -z "$x" ] || export "$v=$x"
        done
        # 뜨는 중에 연 창은 개요 속에 남는다 — 셸이 다 뜰 때까지 기다렸다가 개요를 닫는다(없는 이름이면 그냥 지나간다)
        for _ in $(seq 40); do [ "$(gnome_eval 'Main.layoutManager._startingUp')" = "(true, 'true')" ] || break; sleep 0.25; done
        gnome_eval 'Main.overview.hide()' >/dev/null
        dbus-update-activation-environment WAYLAND_DISPLAY ${DISPLAY:+DISPLAY} ${XAUTHORITY:+XAUTHORITY} XDG_CURRENT_DESKTOP XDG_SESSION_TYPE XDG_RUNTIME_DIR 2>/dev/null
        note "$(gnome-shell --version 2>/dev/null) · $HS_SIZE · 배율 $(gnome_eval 'global.display.get_monitor_scale(0)' | sed -nE "s/^\(true, '(.*)'\)$/\1/p") · WAYLAND_DISPLAY=$WAYLAND_DISPLAY DISPLAY=${DISPLAY:-(없음)}"
    fi

    shot 000-시작 || note "화면을 찍지 못했습니다(shots.log)"
    if [ "$HS_EVERY" -gt 0 ]; then
        (   last="$HS_OUT/shots/000-시작.png"; i=1
            while sleep "$HS_EVERY"; do
                n="$(printf '%03d-%s' "$i" "$(date +%H%M%S)")"
                shot "$n" || continue
                if cmp -s "$last" "$HS_OUT/shots/$n.png"; then rm -f "$HS_OUT/shots/$n.png"; else last="$HS_OUT/shots/$n.png"; i=$((i + 1)); fi
            done ) &
        LOOP_PID=$!
    fi

    timeout --foreground --kill-after=30 "$HS_LIMIT" "$@" 2>&1 | tee "$HS_OUT/command.log"
    rc="${PIPESTATUS[0]}"
    [ "$rc" != 124 ] || note "$HS_LIMIT 초가 지나 명령을 멈췄습니다"
    [ -z "$LOOP_PID" ] || { kill "$LOOP_PID" 2>/dev/null; LOOP_PID=; }
    shot 999-끝 || true
    if [ "$HS_KIND" = gnome ] && ! kill -0 "$SHELL_PID" 2>/dev/null; then note "명령이 도는 중에 GNOME 이 죽었습니다"; tail -n 40 "$HS_OUT/gnome-shell.log" >&2; fi
    exit "$rc"
fi

# ═════════════ 바깥쪽 ═════════════
HS_OUT="$HERE/out/session"; HS_KIND=gnome; HS_SIZE=1440x900; HS_SCALE=1; HS_EVERY=20; HS_LIMIT=3000; HS_DARK=0
while [ $# -gt 0 ]; do
    case "$1" in
        --out)   HS_OUT="$2"; shift 2 ;;
        --size)  HS_SIZE="$2"; shift 2 ;;
        --scale) HS_SCALE="$2"; shift 2 ;;
        --every) HS_EVERY="$2"; shift 2 ;;
        --limit) HS_LIMIT="$2"; shift 2 ;;
        --dark)  HS_DARK=1; shift ;;
        --xvfb)  HS_KIND=xvfb; shift ;;
        --)      shift; break ;;
        *)       sed -n '2,24p' "$SELF" | sed 's/^# \{0,1\}//'; exit 2 ;;
    esac
done
[ $# -gt 0 ] || { note "돌릴 명령이 없습니다( … -- <명령>)"; exit 2; }
need=(dbus-run-session gdbus timeout); [ "$HS_KIND" = xvfb ] && need+=(Xvfb import) || need+=(gnome-shell gsettings)
for c in "${need[@]}"; do
    command -v "$c" >/dev/null 2>&1 || { note "없는 명령: $c   (sudo apt-get install gnome-shell xwayland dbus-daemon libglib2.0-bin dconf-gsettings-backend · --xvfb 는 xvfb imagemagick)"; exit 90; }
done
case "$HS_OUT" in /*) ;; *) HS_OUT="$PWD/$HS_OUT" ;; esac
rm -rf "$HS_OUT/shots"; mkdir -p "$HS_OUT/shots"

BASE="$(mktemp -d /tmp/hs.XXXXXX)"
trap 'rm -rf "$BASE"' EXIT
mkdir -m 0700 "$BASE/run"; mkdir -p "$BASE/home"

# 이 컴퓨터의 세션을 물려주지 않는다. XDG_SESSION_ID 는 없는 번호로 — 비워 두면 GNOME 이 진짜 로그인 세션을 찾아 붙는다
env -u DISPLAY -u WAYLAND_DISPLAY -u XAUTHORITY -u DBUS_SESSION_BUS_ADDRESS -u SESSION_MANAGER \
    HS_INNER=1 HS_OUT="$HS_OUT" HS_KIND="$HS_KIND" HS_SIZE="$HS_SIZE" HS_SCALE="$HS_SCALE" HS_EVERY="$HS_EVERY" HS_LIMIT="$HS_LIMIT" HS_DARK="$HS_DARK" \
    HOME="$BASE/home" XDG_RUNTIME_DIR="$BASE/run" XDG_CONFIG_HOME="$BASE/home/.config" XDG_DATA_HOME="$BASE/home/.local/share" \
    XDG_CACHE_HOME="$BASE/home/.cache" XDG_STATE_HOME="$BASE/home/.local/state" \
    XDG_SESSION_TYPE=wayland XDG_CURRENT_DESKTOP=ubuntu:GNOME XDG_SESSION_DESKTOP=ubuntu XDG_SESSION_ID=hanishiki-test \
    LIBGL_ALWAYS_SOFTWARE=1 NO_AT_BRIDGE=1 GVFS_DISABLE_FUSE=1 LANG="${HS_LANG:-ko_KR.UTF-8}" \
    dbus-run-session -- bash "$SELF" "$@"
rc=$?
note "화면 $(find "$HS_OUT/shots" -name '*.png' | wc -l)장 — $HS_OUT"
exit "$rc"
