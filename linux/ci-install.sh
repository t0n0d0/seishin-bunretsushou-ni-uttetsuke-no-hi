#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════
# ci-install.sh — 깨끗한 우분투 24.04 에서 .deb 를 깔고 · 판을 올리고 · 지워 본다. 컨테이너 안에서 root 로 돌린다.
#
#   docker run --rm -v "$PWD/linux:/linux:ro" ubuntu:24.04 bash /linux/ci-install.sh /linux/out/hanishiki_4.0.59_amd64.deb
#
#   보는 것: Depends 만으로(권장 꾸러미 없이) 모든 실행 파일이 라이브러리를 찾는가 · 도구가 실제로 뜨는가 ·
#           AppArmor 가 없는 곳에서도 설치가 실패하지 않는가 · 옛 판 위에 깔면 옛 파일이 사라지는가 · 지우면 아무것도 남지 않는가.
#   화면이 필요한 것(앱을 띄우는 것)은 여기서 보지 않는다 — ci-session.sh.
# ═══════════════════════════════════════════════════════════════════════════
set -euo pipefail
export LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive
export PYTHONDONTWRITEBYTECODE=1        # 앱도 늘 이렇게 띄운다(main.cpp)

DEB="$(readlink -f "${1:?.deb 의 자리를 주십시오}")"
[ "$(id -u)" = 0 ] && [ -f "$DEB" ] || { echo "root 로, 있는 .deb 를 주어 돌리십시오: $DEB" >&2; exit 2; }
APT=(apt-get -y -q -o APT::Install-Recommends=false -o Dpkg::Use-Pty=0)
FAIL=0
step() { printf '\n\033[1m▶ %s\033[0m\n' "$*"; }
ok()   { printf '  ✔ %s\n' "$*"; }
bad()  { printf '  ❌ %s\n' "$*"; FAIL=1; }
state() { dpkg-query -W -f='${Status} ${Version}' hanishiki 2>/dev/null || true; }

VER="$(dpkg-deb -f "$DEB" Version)"
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT

step "옛 판을 먼저 깐다(이름만 같은 작은 꾸러미 · 4.0.1)"
"${APT[@]}" update >/dev/null
mkdir -p "$W/old/opt/hanishiki/Resources" "$W/old/etc/apparmor.d" "$W/ctl"
dpkg-deb -e "$DEB" "$W/ctl"
mkdir -p "$W/old/DEBIAN"; cp "$W/ctl/postinst" "$W/ctl/prerm" "$W/ctl/postrm" "$W/old/DEBIAN/"
printf 'Package: hanishiki\nVersion: 4.0.1\nArchitecture: amd64\nMaintainer: test <test@example.invalid>\nDescription: old\n' > "$W/old/DEBIAN/control"
echo "옛 판에만 있던 파일" > "$W/old/opt/hanishiki/Resources/old-only.txt"
echo "# old" > "$W/old/etc/apparmor.d/hanishiki"
echo /etc/apparmor.d/hanishiki > "$W/old/DEBIAN/conffiles"
dpkg-deb --root-owner-group -Znone --build "$W/old" "$W/old.deb" >/dev/null
"${APT[@]}" install "$W/old.deb" >"$W/log" 2>&1 || { cat "$W/log"; exit 1; }
[ "$(state)" = "install ok installed 4.0.1" ] && ok "옛 판 설치" || bad "옛 판이 깔리지 않았습니다: $(state)"

step "새 판을 그 위에 — apt-get install $(basename "$DEB")"
if ! "${APT[@]}" install "$DEB" >"$W/log" 2>&1; then tail -n 60 "$W/log"; exit 1; fi
grep -E '^(hanishiki:|W:|E:)|경고|warning' "$W/log" || true
[ "$(state)" = "install ok installed $VER" ] && ok "$VER 로 올라감" || bad "판이 다릅니다: $(state)"
[ ! -e /opt/hanishiki/Resources/old-only.txt ] && ok "옛 판에만 있던 파일이 사라짐" || bad "옛 파일이 남았습니다"
grep -q 'profile hanishiki-chrome' /etc/apparmor.d/hanishiki && ok "AppArmor 프로필이 새것" || bad "AppArmor 프로필이 옛것입니다"
dpkg --verify hanishiki >"$W/verify" 2>&1 || true
[ ! -s "$W/verify" ] && ok "깔린 파일이 md5sums 와 같음" || { bad "깔린 파일이 다릅니다"; head -n 20 "$W/verify"; }
printf '  함께 깔린 꾸러미 %s개, /opt/hanishiki %s\n' "$(grep -c '^Setting up' "$W/log" || true)" "$(du -sh /opt/hanishiki | cut -f1)"

step "라이브러리 — 모든 ELF 에 ldd"
n=0; miss=0
while IFS= read -r -d '' f; do
    [ "$(head -c 4 "$f" | tail -c 3)" = ELF ] || continue
    n=$((n + 1))
    # 바로 옆에 있는 것(ffmpeg 의 한 벌)은 실행 파일이 먼저 불러 둔다. 정적으로 지은 것에는 ldd 가 실패를 돌려준다 — 모자란 것이 아니다
    lack="$({ ldd "$f" 2>/dev/null || true; } | awk '/not found/{print $1}' | sort -u | while IFS= read -r l; do
        [ -e "$(dirname "$f")/$l" ] || printf '%s ' "$l"; done)" || true
    [ -z "$lack" ] || { miss=$((miss + 1)); bad "${f#/opt/hanishiki/} → $lack"; }
done < <(find /opt/hanishiki -type f \( -name '*.so' -o -name '*.so.*' -o -perm -100 \) -print0)
[ "$miss" = 0 ] && ok "ELF ${n}개가 라이브러리를 모두 찾음"

step "도구가 뜨는가"
try() {   # try <이름> <명령 …> — 첫 줄을 보인다
    local name="$1"; shift
    if "$@" >"$W/out" 2>&1 </dev/null; then ok "$name — $(sed -n 1p "$W/out" | cut -c1-120)"; else bad "$name"; head -n 20 "$W/out"; fi
}
A=/opt/hanishiki; R=$A/Resources
try ffmpeg   $A/bin/ffmpeg -hide_banner -version
try ffprobe  $A/bin/ffprobe -hide_banner -version
try "ffmpeg 으로 영상 만들기" $A/bin/ffmpeg -hide_banner -v error -y -f lavfi -i testsrc=d=1:s=64x64 -c:v libx264 -pix_fmt yuv420p "$W/t.mp4"
try deno     $A/bin/deno --version
try rclone   $R/tools/rclone version
try exiftool $R/tools/exiftool/exiftool -ver
try "exiftool 로 읽기" $R/tools/exiftool/exiftool -s3 -FileType "$W/t.mp4"
try yt-dlp   env HOME="$W" HANISHIKI_PYTHON=$R/python_env/bin/python3 $R/tools/yt-dlp --version
try "yt-dlp(실행 스크립트)" env HOME="$W" $R/python_env/bin/yt-dlp --version
try "파이썬 꾸러미" env HOME="$W" $R/python_env/bin/python3 -c 'import twikit, httpx, atproto, openpyxl, PIL.Image, lxml.etree, yt_dlp, browser_cookie3, cryptography, websockets, discord, ssl, sqlite3; print("모두 불러옴 ·", ssl.OPENSSL_VERSION)'
try "캡처용 Chrome" $R/chromium/chrome-linux64/chrome --version
for f in $R/tools/*.py; do
    "$R/python_env/bin/python3" -c 'import ast, sys; ast.parse(open(sys.argv[1], encoding="utf-8").read())' "$f" || bad "$(basename "$f") 가 파이썬으로 읽히지 않습니다"
done
[ "$(cat $R/VERSION)" = "$(echo "$VER" | sed -E 's/[^0-9.].*$//')" ] && ok "Resources/VERSION = $(cat $R/VERSION)" || bad "Resources/VERSION 이 꾸러미의 판과 다릅니다"
# 여기서는 root 라 쓸 수 있지만 실제로는 못 쓴다 — 쓰려 드는 도구가 있으면 그 기능이 실제 컴퓨터에서 조용히 빠진다
wrote="$(find /opt/hanishiki -newer "$W/verify" -type f 2>/dev/null || true)"
[ -z "$wrote" ] && ok "도구를 돌려도 /opt/hanishiki 에 아무것도 쓰지 않음" || printf '  (참고) 도구가 /opt/hanishiki 에 쓴 파일 %s개, 예: %s\n' "$(wc -l <<<"$wrote")" "$(sed -n 1p <<<"$wrote")"

step "지우기"
if ! "${APT[@]}" remove hanishiki >"$W/log" 2>&1; then tail -n 40 "$W/log"; bad "지우지 못했습니다"; fi
case "$(state)" in "install ok installed"*) bad "아직 깔려 있습니다" ;; esac
places=(/opt/hanishiki /usr/bin /usr/share/applications /usr/share/icons /usr/share/doc /var/cache/apparmor)
left="$(find "${places[@]}" -iname '*hanishiki*' 2>/dev/null || true)"
[ -z "$left" ] && ok "파일이 남지 않음(설정 파일 /etc/apparmor.d/hanishiki 는 purge 까지 남는다 — 데비안의 규칙)" || bad "남은 것: $left"
if ! "${APT[@]}" purge hanishiki >"$W/log" 2>&1; then tail -n 40 "$W/log"; bad "purge 가 실패했습니다"; fi
left="$(find "${places[@]}" /etc /var/lib/dpkg/info -iname '*hanishiki*' 2>/dev/null || true)"
[ -z "$left" ] && ok "purge 뒤 설정 파일도 dpkg 의 기록도 없음" || bad "purge 뒤에 남은 것: $left"

if [ "$FAIL" = 0 ]; then printf '\n\033[1m✔ 설치 · 판올림 · 삭제가 모두 깨끗합니다(%s)\033[0m\n' "$VER"; fi
exit "$FAIL"
