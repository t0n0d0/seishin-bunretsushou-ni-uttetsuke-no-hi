#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════
# build-deb.sh — 우분투판(.deb)을 만든다. 우분투 24.04 x86_64 에서 돌린다(GitHub 러너 · 실제 컴퓨터 · 컨테이너).
#
#   linux/build-deb.sh              전부(fetch → build → stage → deb)
#   linux/build-deb.sh fetch        부품을 받아 확인값과 대 보고 Qt 를 푼다(parts.txt)
#   linux/build-deb.sh fetch-qt     그 가운데 컴파일에 드는 것만(Qt · QXlsx) — 러너는 큰 부품을 받기 전에 컴파일부터 한다
#   linux/build-deb.sh fetch-rest   나머지(Chrome · ffmpeg · 파이썬 …)
#   linux/build-deb.sh build        실행 파일을 빌드한다
#   linux/build-deb.sh stage        /opt/hanishiki 모양으로 모은다(linux/out/stage) — 부품과 실행 파일이 있어야 한다
#   linux/build-deb.sh deb          stage 를 .deb 로 묶는다
#   linux/build-deb.sh version      판 번호만 찍는다
#   linux/build-deb.sh apt          빌드에 필요한 우분투 꾸러미의 이름만 찍는다
#
#   환경 변수
#     HANISHIKI_DEB_VERSION=4.0.59   판 번호를 손으로 정한다. 비우면 맥의 build.sh 와 같은 규칙(VERSION + 릴리스 태그)
#     HANISHIKI_BIN=<파일>           stage 가 쓸 실행 파일(기본 linux/out/build/Hanishiki)
#     OUT=<폴더>                     작업 자리(기본 linux/out)
#     JOBS=<수>                      컴파일을 몇 개씩(기본 코어 수)
#     DEB_LEVEL=<1~19>               묶는 세기(기본 19 — 내놓는 것). 시험 빌드는 6 이면 몇 분을 아낀다. 담긴 것은 같다
#
#   빌드에 필요한 우분투 꾸러미는 아래 NEED_APT · RUN_APT.
# ═══════════════════════════════════════════════════════════════════════════
set -euo pipefail
export LC_ALL=C.UTF-8
umask 022

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
SRC="$REPO/mac/chernobyl"
OUT="${OUT:-$HERE/out}"
case "$OUT" in /*) ;; *) OUT="$PWD/$OUT" ;; esac
PARTS="$OUT/parts"            # 받은 그대로
QT="$OUT/qt/gcc_64"           # 푼 Qt
BUILD="$OUT/build"
STAGE="$OUT/stage"            # .deb 의 뿌리
APP="$STAGE/opt/hanishiki"
RES="$APP/Resources"

NEED_APT="build-essential cmake ninja-build ccache 7zip unzip xz-utils zstd curl git dpkg-dev binutils file perl desktop-file-utils
          libgl-dev libopengl-dev libegl-dev libxkbcommon-dev libssl-dev"
# .deb 에 담는 것들이 링크하는 우분투 라이브러리 — dpkg-shlibdeps 가 Depends 를 셈하려면 이 컴퓨터에 깔려 있어야 한다.
RUN_APT="libasound2t64 libatk-bridge2.0-0t64 libatk1.0-0t64 libatspi2.0-0t64 libcairo2 libcups2t64 libdbus-1-3 libdrm2 libegl1 libexpat1
         libfontconfig1 libfreetype6 libgbm1 libgl1 libglib2.0-0t64 libgssapi-krb5-2 libgtk-3-0t64 libnspr4 libnss3 libopengl0 libpango-1.0-0
         libudev1 libvulkan1 libwayland-client0 libwayland-cursor0 libwayland-egl1 libx11-xcb1 libxcb-cursor0 libxcb-glx0 libxcb-icccm4
         libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-shm0 libxcb-sync1 libxcb-util1 libxcb-xfixes0
         libxcb-xinerama0 libxcb-xkb1 libxcomposite1 libxdamage1 libxkbcommon-x11-0 libxkbcommon0 libxkbfile1 libxrandr2 libxshmfence1 libxtst6"

step() { printf '\n\033[1m▶ %s\033[0m\n' "$*"; }
say()  { printf '  %s\n' "$*"; }
# 러너에서는 실행 결과 맨 위에도 뜨게 한다(::warning:: · ::error::). 표준 출력은 값을 돌려주는 함수가 쓰므로 모두 표준 오류로.
warn() { printf '  ⚠ %s\n' "$*" >&2; [ -z "${GITHUB_ACTIONS:-}" ] || printf '::warning::%s\n' "$*" >&2; }
die()  { printf '\n❌ %s\n' "$*" >&2; [ -z "${GITHUB_ACTIONS:-}" ] || printf '::error::%s\n' "$*" >&2; exit 1; }

check_host() {
    [ "$(uname -s)" = Linux ] && [ "$(uname -m)" = x86_64 ] || die "우분투(x86_64)에서 돌려 주십시오 — 이 컴퓨터는 $(uname -s) $(uname -m) 입니다."
    local c lack=()
    for c in cmake ninja c++ 7z unzip xz zstd curl git python3 dpkg-deb dpkg-shlibdeps readelf strip file perl; do
        command -v "$c" >/dev/null 2>&1 || lack+=("$c")
    done
    [ ${#lack[@]} -eq 0 ] || die "필요한 명령이 없습니다: ${lack[*]}
   sudo apt-get install $(echo $NEED_APT $RUN_APT)"
    case "$REPO$OUT" in *[[:space:]]*) die "경로에 빈칸이 있으면 컴파일 옵션이 갈라집니다 — 빈칸 없는 폴더에서 돌려 주십시오: $REPO" ;; esac
    mkdir -p "$OUT"
}

# ── 판 번호 ────────────────────────────────────────────────────────────────
#   맥의 build.sh 와 같은 규칙 — VERSION 의 앞 두 자리 + 릴리스 번호(태그 mac-<VERSION>-rN). 고침 꾸러미(minApp · maxApp)가
#   이 번호로 판을 가르므로 두 판이 같은 수를 써야 한다. 지금 커밋이 릴리스 태그면 그 N, 아니면 다음 번호(N+1).
deb_version() {
    if [ -n "${HANISHIKI_DEB_VERSION:-}" ]; then printf '%s\n' "$HANISHIKI_DEB_VERSION"; return; fi
    local ver at last
    ver="$(tr -d '[:space:]' < "$REPO/VERSION")"
    at="$(git -C "$REPO" tag --points-at HEAD -l "mac-$ver-r*" 2>/dev/null | sed -nE 's/^mac-.*-r([0-9]+)$/\1/p' | sort -n | tail -n 1)"
    last="$(git -C "$REPO" tag -l "mac-$ver-r*" 2>/dev/null | sed -nE 's/^mac-.*-r([0-9]+)$/\1/p' | sort -n | tail -n 1)"
    if   [ -n "$at" ];   then printf '%s.%s\n' "$(echo "$ver" | cut -d. -f1-2)" "$at"
    elif [ -n "$last" ]; then printf '%s.%s\n' "$(echo "$ver" | cut -d. -f1-2)" "$((last + 1))"
    else
        warn "릴리스 태그(mac-$ver-rN)가 없어 판 번호를 $ver 로 둡니다 — git fetch --tags 뒤에 다시 하십시오."
        printf '%s\n' "$ver"
    fi
}

# ── 1. 부품 ────────────────────────────────────────────────────────────────
part_lines() { grep -vE '^[[:space:]]*(#|$)' "$HERE/parts.txt"; }
part_file()  { part_lines | awk -F'|' -v n="$1" '$1 == n {print $2; f = 1} END {exit !f}' || die "parts.txt 에 $1 이 없습니다"; }

sum_ok() {   # sum_ok <파일> <확인값>
    local want="$2" got
    case "$want" in
        sha256:*) got="$(sha256sum "$1" | cut -d' ' -f1)"; [ "$got" = "${want#sha256:}" ] ;;
        md5:*)    want="${want#md5:}"
                  got="$(md5sum "$1" | cut -d' ' -f1):$(stat -c %s "$1")"; [ "$got" = "$want" ] ;;
        *)        die "모르는 확인값 모양입니다: $want" ;;
    esac
}

download() {   # download <주소> <둘 자리> — 받기만 한다. 맞는지는 부른 쪽이 본다
    local url="$1" to="$2" u urls=("$1")
    # Qt 의 본 서버는 가끔 몇 분씩 답이 없다 — 확인값이 박혀 있으므로 공식 거울에서 받아도 같은 파일이다
    case "$url" in
        https://download.qt.io/*)
            urls+=("https://qt.mirror.constant.com/${url#https://download.qt.io/}"
                   "https://ftp.jaist.ac.jp/pub/qtproject/${url#https://download.qt.io/}") ;;
    esac
    for u in "${urls[@]}"; do
        curl -fL --retry 4 --retry-delay 5 --retry-all-errors --connect-timeout 30 --speed-limit 1000 --speed-time 60 -sS -o "$to" "$u" && return 0
        warn "받지 못함: $u"
    done
    return 1
}

fetch_parts() {   # fetch_parts [qt|rest] — 비우면 전부
    step "부품 받기 — $PARTS"
    mkdir -p "$PARTS"
    local name file want url to commit only="${1:-}" kind
    while IFS='|' read -r name file want url; do
        case "$name" in qt-*|qxlsx) kind=qt ;; *) kind=rest ;; esac
        [ -z "$only" ] || [ "$only" = "$kind" ] || continue
        to="$PARTS/$file"
        case "$want" in
            git:*)
                commit="${want#git:}"
                if ! git -C "$to" cat-file -e "$commit^{tree}" 2>/dev/null; then
                    rm -rf "$to"; git init -q --bare "$to"
                    git -C "$to" fetch -q --depth 1 "$url" "$commit" || die "$name 을 받지 못했습니다: $url ($commit)"
                fi
                [ "$(git -C "$to" rev-parse --verify "$commit^{commit}")" = "$commit" ] || die "$name 의 커밋이 다릅니다"
                say "✔ $name  $commit" ;;
            *)
                if [ -f "$to" ] && sum_ok "$to" "$want"; then say "✔ $name  (받아 둔 것)"; continue; fi
                rm -f "$to" "$to.part"
                download "$url" "$to.part" || die "$name 을 받지 못했습니다: $url"
                sum_ok "$to.part" "$want" \
                    || die "$name 의 확인값이 다릅니다 — 받다가 깨졌거나 배포처의 파일이 바뀌었습니다(크기 $(stat -c %s "$to.part"), sha256 $(sha256sum "$to.part" | cut -d' ' -f1))"
                mv -f "$to.part" "$to"
                say "✔ $name  $(du -h "$to" | cut -f1)"
                case "$want" in md5:*) say "   ↳ 받은 파일의 sha256 = $(sha256sum "$to" | cut -d' ' -f1)  (parts.txt 에 옮겨 적으면 다음부터 이 값으로 봅니다)" ;; esac ;;
        esac
    done < <(part_lines)
}

git_part() {   # git_part <이름> <풀 자리> [그 안의 경로 …] — 받아 둔 커밋의 파일만 꺼낸다
    local name="$1" to="$2" file commit; shift 2
    file="$(part_file "$name")"
    commit="$(part_lines | awk -F'|' -v n="$name" '$1 == n {sub(/^git:/, "", $3); print $3}')"
    mkdir -p "$to"
    git -C "$PARTS/$file" archive --format=tar "$commit" "$@" | tar -x -C "$to"
}

# Qt 의 7z 는 풀리는 자리가 판마다 다르다(6.11.3/gcc_64/… 가 안에 들어 있기도, 그 아래부터이기도 하다. icu 는 .so 만 있다)
unpack_qt() {
    local stamp="$OUT/qt/.다풀림" sum tmp root f
    sum="$(part_lines | grep '^qt-' | sha256sum | cut -d' ' -f1)"
    if [ "$(cat "$stamp" 2>/dev/null || true)" = "$sum" ]; then say "✔ Qt 는 이미 풀려 있음"; return; fi
    step "Qt 풀기 — $QT"
    rm -rf "$OUT/qt"; mkdir -p "$QT/lib"
    for f in $(part_lines | awk -F'|' '/^qt-/{print $2}'); do
        tmp="$OUT/qt/tmp"; rm -rf "$tmp"; mkdir -p "$tmp"
        7z x -y -bso0 -bsp0 -o"$tmp" "$PARTS/$f" || die "$f 를 풀지 못했습니다"
        root="$(find "$tmp" -maxdepth 3 -type d -name gcc_64 | sed -n 1p)"
        root="${root:-$tmp}"
        if compgen -G "$root/libicu*" >/dev/null; then cp -a "$root"/libicu* "$QT/lib/"      # icu
        else cp -a "$root/." "$QT/"; fi
        rm -rf "$tmp"
    done
    for f in lib/libQt6Core.so.6 lib/libQt6WebEngineCore.so.6 libexec/QtWebEngineProcess libexec/moc lib/cmake/Qt6/Qt6Config.cmake; do
        [ -e "$QT/$f" ] || die "Qt 를 풀었는데 $f 가 없습니다 — 꾸러미의 모양이 바뀐 것 같습니다(unpack_qt)."
    done
    compgen -G "$QT/lib/libicui18n.so*" >/dev/null || die "Qt 를 풀었는데 ICU(libicui18n)가 없습니다."
    printf '%s\n' "$sum" > "$stamp"
}

# ── 2. 실행 파일 ───────────────────────────────────────────────────────────
build_bin() {
    step "빌드 — $BUILD"
    [ -e "$QT/lib/cmake/Qt6/Qt6Config.cmake" ] || die "Qt 가 없습니다 — 먼저 linux/build-deb.sh fetch"
    local qx="$OUT/qxlsx" launcher=()
    [ -e "$qx/QXlsx/CMakeLists.txt" ] || { rm -rf "$qx"; git_part qxlsx "$qx"; }
    if command -v ccache >/dev/null 2>&1; then launcher=(-DCMAKE_CXX_COMPILER_LAUNCHER=ccache); fi
    # ★ file-prefix-map — 소스 · 빌드 폴더의 자리(사용자 이름이 든 경로)가 실행 파일에 남지 않게
    cmake -S "$SRC" -B "$BUILD" -G Ninja \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_PREFIX_PATH="$QT" \
        -DFETCHCONTENT_SOURCE_DIR_QXLSX="$qx" \
        -DCMAKE_CXX_FLAGS="-ffile-prefix-map=$REPO=/hanishiki -ffile-prefix-map=$OUT=/hanishiki-build" \
        "${launcher[@]}"
    # -k 0 — 한 파일이 막혀도 나머지를 끝까지 컴파일한다(고칠 것이 한 번에 다 보인다)
    cmake --build "$BUILD" --parallel "${JOBS:-$(nproc)}" -- -k 0
    [ -x "$BUILD/Hanishiki" ] || die "빌드는 끝났는데 실행 파일이 없습니다: $BUILD/Hanishiki"
    say "실행 파일 $(du -h "$BUILD/Hanishiki" | cut -f1)"
}

# ── 3. /opt/hanishiki 모양으로 ─────────────────────────────────────────────
needed() { readelf -d "$1" 2>/dev/null | sed -n 's/.*(NEEDED).*\[\(.*\)\].*/\1/p'; }
elf_files() { find "$1" -type f \( -name '*.so' -o -name '*.so.*' -o -perm -100 \) -exec sh -c 'for f; do [ "$(head -c 4 "$f" | tail -c 3)" = ELF ] && printf "%s\n" "$f"; done' _ {} + ; }

copy_qt_libs() {   # copy_qt_libs <ELF …> — 거기서 쓰는 Qt 라이브러리를, 그 라이브러리가 쓰는 것까지. 시스템 것은 손대지 않는다(Depends)
    local todo=("$@") f n
    while [ ${#todo[@]} -gt 0 ]; do
        f="${todo[0]}"; todo=("${todo[@]:1}")
        while IFS= read -r n; do
            if [ -e "$QT/lib/$n" ] && [ ! -e "$APP/qt/lib/$n" ]; then
                cp -L "$QT/lib/$n" "$APP/qt/lib/$n"
                todo+=("$APP/qt/lib/$n")
            fi
        done < <(needed "$f")
    done
}

stage_qt() {
    step "Qt — 쓰는 것만"
    local p f n=0
    mkdir -p "$APP/qt/lib" "$APP/qt/libexec" "$APP/qt/resources" "$APP/qt/translations/qtwebengine_locales"
    # 앞에 ! 가 붙은 것은 없으면 멈춘다 — 빠진 채 나가면 창이 안 뜨거나(platforms) 한글 입력(ibus) · HTTPS(tls) · 사진 검사(webp · tiff)가 말없이 죽는다
    for p in '!platforms/libqwayland*.so' '!platforms/libqxcb.so' 'platforms/libqoffscreen.so' \
             '!wayland-shell-integration/*xdg-shell*.so' '!wayland-decoration-client/*.so' '!wayland-graphics-integration-client/*wayland-egl*.so' \
             '!xcbglintegrations/*.so' \
             '!platforminputcontexts/*ibus*.so' '!platforminputcontexts/*compose*.so' \
             '!platformthemes/libqgtk3.so' 'platformthemes/libqxdgdesktopportal.so' \
             '!tls/libqopensslbackend.so' 'tls/libqcertonlybackend.so' 'networkinformation/*.so' \
             '!imageformats/libqjpeg.so' '!imageformats/libqgif.so' '!imageformats/libqico.so' '!imageformats/libqsvg.so' \
             '!imageformats/libqwebp.so' '!imageformats/libqtiff.so' '!iconengines/libqsvgicon.so'; do
        n=0
        for f in "$QT/plugins/"${p#!}; do
            [ -e "$f" ] || continue
            mkdir -p "$APP/qt/plugins/$(basename "$(dirname "$f")")"
            cp -L "$f" "$APP/qt/plugins/$(basename "$(dirname "$f")")/"; n=$((n + 1))
        done
        if [ "$n" -eq 0 ]; then
            case "$p" in
                '!'*) die "Qt 플러그인이 없습니다: ${p#!}  (있는 것: $(cd "$QT/plugins" && ls "$(dirname "${p#!}")" 2>/dev/null | tr '\n' ' '))" ;;
                *)    say "(없음, 넘어감: $p)" ;;
            esac
        fi
    done
    cp -L "$QT/libexec/QtWebEngineProcess" "$APP/qt/libexec/"
    # 웹 엔진의 자원 — 디버그용(*.debug.*)은 뺀다
    for f in "$QT/resources/"*; do case "$f" in *.debug.*) ;; *) cp -L "$f" "$APP/qt/resources/" ;; esac; done
    [ -s "$APP/qt/resources/icudtl.dat" ] && [ -s "$APP/qt/resources/qtwebengine_resources.pak" ] || die "웹 엔진의 자원(icudtl.dat · qtwebengine_resources.pak)이 없습니다"
    for f in ko ja en-US; do cp -L "$QT/translations/qtwebengine_locales/$f.pak" "$APP/qt/translations/qtwebengine_locales/"; done
    # Qt 자신의 글(저장 창 · 오른쪽 단추 메뉴) — 앱이 qtbase_ko 를 올린다
    for f in qtbase_ko qtbase_ja qt_ko qt_ja qtwebengine_ko qtwebengine_ja; do
        if [ -e "$QT/translations/$f.qm" ]; then cp -L "$QT/translations/$f.qm" "$APP/qt/translations/"; fi
    done
    mapfile -t _elfs < <(elf_files "$APP/qt")
    copy_qt_libs "$APP/bin/Hanishiki" "${_elfs[@]}"
    # 자리 — 실행 파일 옆의 qt.conf 가 ../qt 를 가리킨다. 웹 엔진의 딸린 프로세스는 libexec 에서 뜨므로 거기에도 둔다.
    printf '[Paths]\nPrefix=../qt\n' > "$APP/bin/qt.conf"
    printf '[Paths]\nPrefix=..\n'    > "$APP/qt/libexec/qt.conf"
    # 기호표를 떼어 낸다(우리가 지은 것과 Qt 만 — Chrome · deno · rclone · ffmpeg · 파이썬 꾸러미는 배포처가 준 그대로 둔다)
    mapfile -t _elfs < <(elf_files "$APP/qt")
    strip --strip-unneeded "$APP/bin/Hanishiki" "${_elfs[@]}"
    chmod 0644 "$APP/qt/lib/"* && find "$APP/qt/plugins" -type f -exec chmod 0644 {} +
    chmod 0755 "$APP/qt/libexec/QtWebEngineProcess"
    say "Qt $(du -sh "$APP/qt" | cut -f1) — 라이브러리 $(ls "$APP/qt/lib" | wc -l)개, 플러그인 $(find "$APP/qt/plugins" -type f | wc -l)개"
}

stage_tools() {
    step "도구"
    local t f
    # ffmpeg — 라이브러리와 한 벌이라 제 폴더에 두고 bin 에는 링크만(실행 파일이 제 자리의 ../lib 를 찾는다)
    t="$OUT/tmp-ffmpeg"; rm -rf "$t"; mkdir -p "$t" "$APP/ffmpeg/bin" "$APP/ffmpeg/lib"
    tar -xJf "$PARTS/$(part_file ffmpeg)" -C "$t" --strip-components=1
    cp "$t/bin/ffmpeg" "$t/bin/ffprobe" "$APP/ffmpeg/bin/"
    for f in "$t/lib/"*.so.*; do
        [ ! -L "$f" ] || continue
        cp "$f" "$APP/ffmpeg/lib/$(readelf -d "$f" | sed -n 's/.*(SONAME).*\[\(.*\)\].*/\1/p')"
    done
    cp "$t/LICENSE.txt" "$APP/ffmpeg/"
    ln -s ../ffmpeg/bin/ffmpeg "$APP/bin/ffmpeg"; ln -s ../ffmpeg/bin/ffprobe "$APP/bin/ffprobe"
    rm -rf "$t"
    unzip -qo "$PARTS/$(part_file deno)" -d "$APP/bin"
    chmod 0755 "$APP/bin/deno"
    t="$OUT/tmp-rclone"; rm -rf "$t"; mkdir -p "$t"
    unzip -qo "$PARTS/$(part_file rclone)" -d "$t"
    install -m 0755 "$t"/rclone-*/rclone "$RES/tools/rclone"; rm -rf "$t"
    git_part exiftool "$RES/tools/exiftool" exiftool lib        # 펄은 우분투의 것(Depends: perl)
    chmod 0755 "$RES/tools/exiftool/exiftool"
    # 캡처용 Chrome — setuid 도우미(chrome_sandbox)와 기본 브라우저 등록 스크립트는 쓰지 않는다. 샌드박스는 AppArmor 프로필이 연다.
    unzip -qo "$PARTS/$(part_file chrome)" -d "$RES/chromium"
    t="$RES/chromium/chrome-linux64"
    [ -x "$t/chrome" ] || die "Chrome 꾸러미의 모양이 다릅니다(chrome-linux64/chrome 없음)"
    rm -f "$t/chrome_sandbox" "$t/chrome-wrapper" "$t/xdg-mime" "$t/xdg-settings"
    find "$t/locales" -type f ! -name 'ko.pak' ! -name 'ja.pak' ! -name 'en-US.pak' -delete
}

stage_resources() {
    step "앱의 자원 — 맥 번들의 Contents/Resources 와 같은 이름으로"
    local f
    cp -R "$SRC/resources/html" "$RES/html"
    cp "$SRC/resources/fonts/"*.ttf "$RES/fonts/"
    cp "$REPO/requirements.txt" "$RES/"
    install -m 0755 "$SRC/resources/tools/yt-dlp" "$RES/tools/yt-dlp"
    cp "$SRC/resources/tools/"*.py "$RES/tools/"
    cp -R "$SRC/resources/tools/singlefile_extension" "$RES/tools/"
    for f in archive_index.py archive_verify.py archive_ask.py archive_bot.py archive_cog.py README_archive.md; do
        cp "$REPO/scripts/$f" "$RES/tools/archive/"
    done
    # 이 판의 번호 — 맥판의 Info.plist(CFBundleVersion) 자리. 앱(Common::appBuildVersion)과 공작함이 읽는다. 숫자와 점만 적는다.
    deb_version | sed -E 's/[^0-9.].*$//' > "$RES/VERSION"
    find "$RES" -name .DS_Store -delete
}

# 번들 파이썬 — mac/chernobyl/scripts/bundle_python.sh 와 같은 판 · 같은 requirements.txt · 같은 뒷정리
stage_python() {
    step "번들 파이썬"
    local env="$RES/python_env" py lib f
    mkdir -p "$env"
    tar -xzf "$PARTS/$(part_file python)" -C "$env" --strip-components=1
    py="$env/bin/python3"; lib="$env/lib/python3.14"
    say "$("$py" --version)"
    # ★ 잠금 파일(linux/python-lock.txt)이 있으면 전이 의존성까지 해시로 대 보고 깐다. 없으면 requirements.txt 의 직접 의존성만 고정이다
    #   — 깔린 그대로의 잠금 파일을 linux/out/python-lock.txt 로 남기니, 시험을 통과한 것을 linux/ 로 옮겨 커밋하면 된다.
    #   linux/requirements.txt — 우분투판에만 드는 것(맥에서는 키체인이 하는 일).
    local how=(-r "$REPO/requirements.txt" -r "$HERE/requirements.txt")
    if [ -f "$HERE/python-lock.txt" ]; then how=(--require-hashes -r "$HERE/python-lock.txt"); say "잠금 파일로 설치"; fi
    env -u PYTHONPATH -u PYTHONHOME PIP_CONFIG_FILE=/dev/null "$py" -m pip install --quiet --no-cache-dir --no-compile --disable-pip-version-check \
        --no-warn-script-location --report "$OUT/pip-report.json" "${how[@]}"
    "$py" - "$OUT/pip-report.json" "$REPO/requirements.txt" "$HERE/requirements.txt" > "$OUT/python-lock.txt" <<'PY'
import json, re, sys
norm = lambda n: re.sub(r"[-_.]+", "-", n).lower()
rows = {}
for it in json.load(open(sys.argv[1], encoding="utf-8"))["install"]:
    rows[norm(it["metadata"]["name"])] = (it["metadata"]["version"], it["download_info"]["archive_info"]["hashes"]["sha256"])
print("# linux/build-deb.sh 가 실제로 깐 것 — 이름 · 판 · 받은 파일의 해시(파이썬 3.14 · x86_64 리눅스)")
for n in sorted(rows):
    print("%s==%s --hash=sha256:%s" % (n, rows[n][0], rows[n][1]))
# 직접 의존성이 requirements.txt 의 판 그대로 깔렸나(잠금 파일이 낡으면 여기서 걸린다)
for f in sys.argv[2:]:
    for ln in open(f, encoding="utf-8"):
        m = re.match(r"^([A-Za-z0-9_.-]+)==(\S+)", ln)
        if m and rows.get(norm(m[1]), ("?",))[0] != m[2]:
            sys.exit("%s 는 %s==%s 인데 깔린 것은 %s" % (f, m[1], m[2], rows.get(norm(m[1]), ("없음",))[0]))
PY
    say "꾸러미 $(grep -c == "$OUT/python-lock.txt")개"

    # 줄이기 — 맥판과 같은 목록(ensurepip · pip · *.dist-info 는 남긴다) + 창 도구(tkinter)가 쓰던 Tcl/Tk
    find "$env" -type d \( -name tests -o -name test \) -prune -exec rm -rf {} +
    rm -rf "$env/include" "$env/share" "$lib/lib2to3" "$lib/idlelib" "$lib/tkinter" "$lib/turtledemo" "$lib/pydoc_data" "$lib/distutils" \
           "$lib/site-packages/setuptools" "$lib/site-packages/"setuptools-* "$lib/site-packages/_distutils_hack"
    rm -rf "$env/lib/"tcl* "$env/lib/"tk* "$env/lib/"libtcl* "$env/lib/"libtk* "$env/lib/"itcl* "$env/lib/"thread* "$lib/lib-dynload/"_tkinter*
    # libpython*.so 는 파이썬을 '품는' 프로그램을 위한 것이다(실행 파일 bin/python3.14 에는 파이썬이 통째로 들어 있다). 우리 것 가운데 쓰는 것이
    #   없는지 보고 뺀다 — libpython3.so 는 필요한 라이브러리를 '$ORIGIN/…' 경로로 적어 두어 dpkg-shlibdeps 도 찾지 못한다(러너에서 확인).
    if elf_files "$env" | grep -v '/lib/libpython3' | tr '\n' '\0' | xargs -0 readelf -d 2>/dev/null | grep -q 'NEEDED.*libpython3'; then
        warn "libpython 을 링크하는 것이 있어 libpython3.so 만 뺍니다"; rm -f "$env/lib/libpython3.so"
    else
        rm -f "$env/lib/"libpython3*.so*
    fi
    find "$env" -type d -name __pycache__ -prune -exec rm -rf {} +
    find "$lib/site-packages" -type f \( -iname '*.dll' -o -iname '*.exe' -o -iname '*.dylib' \) -delete    # discord.py 가 싣고 오는 윈도우용 opus 따위

    # 실행 스크립트(yt-dlp · httpx …)의 첫 줄은 지금 이 폴더의 절대 경로다 — 제 옆의 파이썬을 찾게 바꾼다.
    #   경로가 길면(러너) pip 이 '#!/bin/sh + '''exec' 세 줄로 적으므로 두 모양을 다 고친다.
    "$py" - "$env/bin" <<'PY'
import os, re, sys
head = b"#!/bin/sh\n'''exec' \"$(dirname -- \"$0\")/python3\" \"$0\" \"$@\"\n' '''\n"
n = 0
for name in sorted(os.listdir(sys.argv[1])):
    p = os.path.join(sys.argv[1], name)
    if os.path.islink(p) or not os.path.isfile(p): continue
    b = open(p, "rb").read()
    m = re.match(rb"#!/[^\n]*/python_env/bin/python[^\n]*\n", b) \
        or re.match(rb"#!/bin/sh\n'''exec' \"?/[^\n]*/python_env/bin/python[^\n]*\n' '''\n", b)
    if not m: continue
    with open(p, "r+b") as f: f.write(head + b[m.end():]); f.truncate()
    n += 1
print("  실행 스크립트 머리 %d개를 옮겨도 되는 꼴로" % n)
PY
    # ★ 미리 컴파일해 담는다. /opt 는 앱이 쓸 수 없고 앱은 바이트코드를 남기지 않으므로(PYTHONDONTWRITEBYTECODE), 여기서 하지 않으면
    #   도우미를 띄울 때마다 수천 개(atproto)를 새로 컴파일한다 — 2014년 노트북에서는 몇 초씩이다. 파일에 적히는 경로는 설치될 자리로.
    #   ★ -f 와 PYTHONDONTWRITEBYTECODE — 컴파일하는 파이썬 자신이 불러 쓰는 것(re · pathlib · argparse …)은 뜨면서 지금 폴더의 경로로 먼저
    #     적히고, compileall 은 그것을 '이미 된 것' 으로 보아 건너뛴다(첫 러너 빌드에서 확인).
    PYTHONDONTWRITEBYTECODE=1 "$py" -m compileall -q -f -j 0 --invalidation-mode unchecked-hash -s "$STAGE" -p / "$env/lib" "$RES/tools" \
        || warn "컴파일하지 못한 파이썬 파일이 있습니다(위의 목록) — 그 파일만 쓸 때마다 새로 컴파일합니다"
    say "파이썬 $(du -sh "$env" | cut -f1)"
    (cd / && env -i PATH=/usr/bin:/bin HOME=/nonexistent PYTHONDONTWRITEBYTECODE=1 "$py" -c '
import twikit, httpx, atproto, openpyxl, PIL.Image, bs4, lxml.etree, yt_dlp, yt_dlp_ejs, m3u8, browser_cookie3, cryptography, websockets, discord, x_client_transaction, secretstorage, jeepney
print("  꾸러미를 모두 불러왔습니다 — yt-dlp", yt_dlp.version.__version__, "· twikit", twikit.__version__)') || die "번들 파이썬이 꾸러미를 불러오지 못합니다"
}

stage_system() {
    step "시스템에 두는 것 — 실행 · 앱 목록 · 아이콘 · AppArmor"
    install -D -m 0755 "$HERE/hanishiki" "$STAGE/usr/bin/hanishiki"
    install -D -m 0644 "$HERE/com.hanishiki.app.desktop" "$STAGE/usr/share/applications/com.hanishiki.app.desktop"
    install -D -m 0644 "$HERE/com.hanishiki.capture.desktop" "$STAGE/usr/share/applications/com.hanishiki.capture.desktop"
    install -D -m 0644 "$HERE/apparmor/hanishiki" "$STAGE/etc/apparmor.d/hanishiki"
    install -D -m 0644 "$HERE/debian/copyright" "$STAGE/usr/share/doc/hanishiki/copyright"
    install -D -m 0644 "$HERE/icons/com.hanishiki.app.svg" "$STAGE/usr/share/icons/hicolor/scalable/apps/com.hanishiki.app.svg"
    PYTHONDONTWRITEBYTECODE=1 "$RES/python_env/bin/python3" "$HERE/make_icons.py" "$SRC/resources/app_icon_source.png" "$STAGE/usr/share/icons/hicolor"
    if command -v desktop-file-validate >/dev/null 2>&1; then desktop-file-validate "$STAGE"/usr/share/applications/*.desktop; fi
}

check_stage() {
    step "모은 것 확인"
    local f bad n=0
    for f in bin/Hanishiki bin/qt.conf bin/ffmpeg bin/ffprobe bin/deno qt/libexec/QtWebEngineProcess Resources/html/index.html Resources/VERSION \
             Resources/requirements.txt Resources/tools/{yt-dlp,rclone,exiftool/exiftool,x_session.py,twitter_daemon.py,bluesky_daemon.py,organize.py,consolidate.py} \
             Resources/tools/singlefile_extension/manifest.json Resources/tools/archive/archive_index.py Resources/fonts/NanumGothic-Regular.ttf \
             Resources/python_env/bin/python3 Resources/chromium/chrome-linux64/chrome; do
        [ -s "$APP/$f" ] || die "빠진 것이 있습니다: /opt/hanishiki/$f"
    done
    # 맥 · 다른 아키텍처의 실행 파일이 섞여 들지 않았나 / 빌드한 기계의 경로가 남지 않았나
    bad="$(find "$APP" -type f -perm -100 -exec file -b --mime-type {} + | grep -c 'x-mach-binary' || true)"
    [ "$bad" = 0 ] || die "맥용 실행 파일이 $bad개 섞였습니다"
    local pat=(-e "$REPO" -e "$OUT")
    case "$HOME" in /root|/home/runner|/|'') ;; *) pat+=(-e "$HOME/") ;; esac
    bad="$(grep -rlF "${pat[@]}" "$STAGE" 2>/dev/null | head -n 20 || true)"
    [ -z "$bad" ] || die "빌드한 자리의 경로가 남은 파일이 있습니다:
$bad"
    # 이 컴퓨터에서 라이브러리를 다 찾는가(깨끗한 우분투에서는 ci-install.sh 가 다시 본다)
    while IFS= read -r f; do
        n=$((n + 1))
        bad="$(ldd "$f" 2>/dev/null | sed -n 's/^[[:space:]]*\(.*\) => not found$/\1/p' | while IFS= read -r l; do
            [ -e "$(dirname "$f")/$l" ] || printf '%s\n' "$l"      # 바로 옆에 있는 것은 실행 파일이 먼저 불러 둔다(ffmpeg 의 한 벌)
        done || true)"
        [ -z "$bad" ] || warn "라이브러리를 못 찾음 — ${f#"$STAGE"}: $(echo "$bad" | tr -s '[:space:]' ' ')"
    done < <(elf_files "$APP")
    "$APP/bin/ffmpeg" -hide_banner -version | sed -n '1s/^/  /p'
    "$APP/bin/ffprobe" -hide_banner -version >/dev/null
    say "$("$APP/bin/deno" --version | sed -n 1p)"
    say "$("$RES/tools/rclone" version | sed -n 1p)"
    say "exiftool $("$RES/tools/exiftool/exiftool" -ver)"
    say "ELF ${n}개 · 모두 $(du -sh "$APP" | cut -f1)"
}

make_stage() {
    local bin="${HANISHIKI_BIN:-$BUILD/Hanishiki}"
    [ -s "$bin" ] || die "실행 파일이 없습니다($bin) — 먼저 linux/build-deb.sh build"
    rm -rf "$STAGE"
    mkdir -p "$APP/bin" "$RES/tools/archive" "$RES/chromium" "$RES/fonts"
    install -m 0755 "$bin" "$APP/bin/Hanishiki"
    stage_qt; stage_tools; stage_resources; stage_python; stage_system
    chmod -R u=rwX,go=rX "$STAGE"
    check_stage
}

# ── 4. .deb ────────────────────────────────────────────────────────────────
#   Depends = 링크된 라이브러리에서 셈한 것(dpkg-shlibdeps) + 도는 중에 부르는 것(debian/control.in 의 목록)
depends() {
    local work="$OUT/shlibs" elfs=() dirs=() d auto name base="$1" all
    rm -rf "$work"; mkdir -p "$work/debian" "$STAGE/DEBIAN"
    printf 'Source: hanishiki\n\nPackage: hanishiki\nArchitecture: amd64\nDescription: x\n' > "$work/debian/control"
    mapfile -t elfs < <(elf_files "$APP")
    for d in "$APP/qt/lib" "$APP/ffmpeg/lib" "$RES/chromium/chrome-linux64" "$RES/python_env/lib"; do dirs+=("-l$d"); done
    # ★ 여기서 못 셈하면 멈춘다 — 빠진 Depends 는 깨끗한 컴퓨터에서 '눌러도 아무 일이 없는 앱' 으로만 드러난다
    if ! (cd "$work" && dpkg-shlibdeps -O --ignore-missing-info "-S$STAGE" "${dirs[@]}" "${elfs[@]}") > "$work/out" 2> "$work/log"; then
        grep -E 'error|cannot find' "$work/log" | sort -u | head -n 30 >&2
        die "라이브러리에서 의존 꾸러미를 셈하지 못했습니다(기록: $work/log). 이 컴퓨터에 없는 라이브러리면 깔고 다시 하십시오:
   sudo apt-get install $(echo $RUN_APT)"
    fi
    auto="$(sed -n 's/^shlibs:Depends=//p' "$work/out")"
    [ -n "$auto" ] || die "의존 꾸러미를 셈했는데 비어 있습니다(기록: $work/log)"
    all="$auto"
    while IFS= read -r name; do
        [ -n "$name" ] || continue
        case ", $auto," in *", ${name%% *} "*|*", ${name%% *},"*) ;; *) all="${all:+$all, }$name" ;; esac
    done < <(printf '%s\n' "$base" | tr ',' '\n' | sed 's/^ *//; s/ *$//')
    printf '%s\n' "$all"
}

make_deb() {
    local ver deb base deps size f
    ver="$(deb_version)"
    deb="$OUT/hanishiki_${ver}_amd64.deb"
    step ".deb 묶기 — $(basename "$deb")"
    [ -x "$APP/bin/Hanishiki" ] || die "모은 것이 없습니다 — 먼저 linux/build-deb.sh stage"
    rm -rf "$STAGE/DEBIAN"; mkdir -p "$STAGE/DEBIAN"
    base="$(sed -n 's/^Depends: *@SHLIBS@, *//p' "$HERE/debian/control.in")"
    [ -n "$base" ] || die "debian/control.in 의 Depends 줄을 읽지 못했습니다"
    deps="$(depends "$base")"
    size="$(du -sk --apparent-size --exclude=DEBIAN "$STAGE" | cut -f1)"
    VER="$ver" SIZE="$size" DEPS="$deps" python3 - "$HERE/debian/control.in" "$STAGE/DEBIAN/control" <<'PY'
import os, re, sys
s = open(sys.argv[1], encoding="utf-8").read()
s = "\n".join(l for l in s.split("\n") if not l.startswith("#"))
s = re.sub(r"(?m)^Depends:.*$", lambda m: "Depends: " + os.environ["DEPS"], s)
s = s.replace("@VERSION@", os.environ["VER"]).replace("@SIZE@", os.environ["SIZE"])
open(sys.argv[2], "w", encoding="utf-8").write(s.strip("\n") + "\n")
PY
    for f in postinst prerm postrm; do install -m 0755 "$HERE/debian/$f" "$STAGE/DEBIAN/$f"; done
    # /etc 의 것은 설정 파일이다 — 사용자가 고쳐 두었으면 판을 올릴 때 dpkg 가 말없이 덮지 않는다(그래서 md5sums 에도 넣지 않는다)
    (cd "$STAGE" && find etc -type f -printf '/%p\n' | sort) > "$STAGE/DEBIAN/conffiles"
    (cd "$STAGE" && find . \( -path ./DEBIAN -o -path ./etc \) -prune -o -type f -printf '%P\0' | sort -z | xargs -0 md5sum) > "$STAGE/DEBIAN/md5sums"
    chmod 0644 "$STAGE/DEBIAN/md5sums" "$STAGE/DEBIAN/control" "$STAGE/DEBIAN/conffiles"
    # zstd 19 — xz 보다 1할쯤 크지만 푸는 데 걸리는 시간이 몇 분의 1이다(느린 노트북에서 까는 시간). FAT32 USB(4GB) · GitHub(2GB) 한도에 넉넉하다.
    rm -f "$OUT"/hanishiki_*_amd64.deb "$OUT"/hanishiki_*_amd64.deb.sha256
    dpkg-deb --root-owner-group -Zzstd "-z${DEB_LEVEL:-19}" --build "$STAGE" "$deb"
    (cd "$OUT" && sha256sum "$(basename "$deb")" > "$(basename "$deb").sha256")
    sed 's/^/  /' "$STAGE/DEBIAN/control"
    say "크기 $(du -h "$deb" | cut -f1) (풀면 $((size / 1024)) MB) — $deb"
    [ "$(stat -c %s "$deb")" -lt 2000000000 ] || die ".deb 가 2GB 를 넘었습니다 — GitHub 에 올릴 수 없습니다"
}

case "${1:-all}" in
    all)     check_host; fetch_parts; unpack_qt; build_bin; make_stage; make_deb ;;
    fetch)   check_host; fetch_parts; unpack_qt ;;
    fetch-qt)   check_host; fetch_parts qt; unpack_qt ;;
    fetch-rest) check_host; fetch_parts rest ;;
    apt)     echo $NEED_APT $RUN_APT ;;
    build)   check_host; unpack_qt; build_bin ;;
    stage)   check_host; unpack_qt; make_stage ;;
    deb)     check_host; make_deb ;;
    version) deb_version ;;
    *)       sed -n '2,23p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
