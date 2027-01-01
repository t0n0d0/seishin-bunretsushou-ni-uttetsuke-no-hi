#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""기능 시험 — 격리 사본으로 기능을 실제로 돌려 보는 시험들을 차례로 돌리고 표로 알린다.

    python3 akashi/tests/run_all.py                         # 모두(오래 걸린다)
    python3 akashi/tests/run_all.py --only crawl,viewer     # 고른 것만
    python3 akashi/tests/run_all.py --app <다른 판.app>     # build/ 대신 그 앱으로(옛 판과 견줄 때)
    python3 akashi/tests/run_all.py -v                      # 시험마다 전체 출력
    python3 akashi/tests/run_all.py --intel                 # 인텔판(build-x86_64/)을 로제타 사본으로 — 포트 9354 · 재료 akashi-tests-x86_64

시험(차례대로):
  capture_cleanup  캡처 Chrome 정리가 이 앱 데이터 폴더의 것만 끄는가(앱 시작 · 좀비 정리 단추 · 진단 수)
  quit_during_hotfix  고침 꾸러미 확인이 도는 사이 꺼도 깨끗이 끝나는가(정상 종료 줄 · 충돌 보고서 없음 · TLS 미리 준비)
  quit_collecting     받는 중에 끄기 — 곧 끝나고, 받던 것이 장부에 남고, 다음 판이 빠진 것을 마저 받는가(가짜 X · 가짜 디스코드)
  window_size      창 크기 기억 — 처음 한 번은 핸드폰 크기 · 끈 크기 그대로 · 다른 화면에서 저장한 것 · 화면보다 큰 것
  two_windows      창 두 개(본 창 + 따로 여는 기능 창) — 설정 · 계정 · 대상이 서로 지워지지 않는가 · 새 창이 켜짐 설정을 건드리지 않는가
  phone_ui         핸드폰 폭 — 완료 점 · 낮은 창의 대화 상자 · 적던 칸 · 일괄 다운로드의 계정
  viewer           '옛 트위터로 보기' — 계정 목록 · 계정별 화면 · 다시 누르면 바뀐 것만 · 번들에 .pyc 없음
  resume           이어받기 — 유튜브 오디오/동영상 장부 · 받는 도중 죽어도 잘린 파일 없음
  youtube_layout   유튜브 · 니코동 '저장 방식' — 채널별 폴더 / 폴더 없이 바로(파일 이름 · _complete · 엑셀)
  youtube_complete 유튜브 · 니코동 '끝나면 _complete 만 남기기' — 받은 폴더 비우기 · 자막/댓글 옮기기 · 장부 · 엑셀 줄 잇기
  crawl            크롤러 — 끝까지 · 중간에 멈춤 · 그림 받는 도중 멈춤 세 번
  unit_xweb        X 웹규격 — 서명 부트스트랩이 /i/jf/ 로 물러섬 · x-web 감지 · 로그아웃 · 낡은 해시 교체(앱 없이 · 가짜 httpx)
  unit_daemon      데몬 단위 — GraphQL GET→POST 되묻기와 기억 · ReplaceEntry 커서 · 정지 계정 · 레이트 리밋 머리 · 해시 캐시(앱 없이)
  unit_intel_build 인텔 빌드 — 인텔판 요구사항 사본(cryptography 48.0.1) · 판 게이트 · pip 표지 맞춤 · DMG 고르기(앱 없이)
  unit_intel_src   인텔 소스 — objc_msgSend_stret 가드 · 런타임 내려받기 arch · pip 제약(앱 없이)
  unit_arch        판 게이트 — 번들의 모든 Mach-O 가 고른 arch 를 담고 minos 가 바닥 아래인지(앱 없이)
  unit_organize    정리 단위 — 수집기마다 저장 모양(트위터 · 블루스카이 · 디스코드 · 픽시브 · 팬박스 · 인스타)을 찾는가 · 까닭(why)(앱 없이)
  unit_linux       우분투 단위 — Chrome 쿠키와 열쇠고리 · 꽂은 디스크 · 휴지통 · 확장 속성이 없는 디스크(앱 없이 · 맥에서도 흉내로)
  unit_consolidate 합치기 단위 — 분류(새것 · 같음 · 겹침 · 장부 · 표시) · 덮지 않음 · 장부 줄 합치기 · 옮기기 확인 · 이어 하기 · 되돌리기(앱 없이)
  unit_settings_sync 설정 맞추기 — 창마다 다른 설정을 저장할 때 바뀐 것만 합치는 화면 쪽 셈(앱 없이 · jsc)
  unit_run_state   판의 상태 — 한 플랫폼의 판들(하나씩 · 줄 · 새 글 확인 · 内閣会)이 단추 · 숫자 · 끝 상태를 서로 건드리지 않는가(화면만 · jsc)
  unit_bluesky     블루스카이 단위 — 진짜 도우미 + 가짜 atproto: 어디서 멈추나 · 기간 · 새 것만 · 표시 · 미디어 · 장부 · 끊긴 판 · 좋아요 · 앱이 죽으면 끝나는가(앱 없이)
  consolidate      합치기 탭 — 앱이 아는 곳 불러오기 · 미리 보기 숫자 · 복사 · 장부 합침 · 다시 하면 0 · 옮기기(확인 뒤 휴지통) · 되돌리기 · 수집 중 거절
  early_stop       일찍 멈춤 · 엑셀 칸 — 트위터 수집기를 가짜 X 에 대고(표시 · top · 두 줄 · 대화 묶음 · 최대 수 · 좋아요 · 북마크)
  twitter_check    새트윗확인 단추 — 켜지고 꺼지는 때 · 여러 쪽 · 중지 · 429 · 못 받은 미디어 · 겹친 시작 · 기간 · 内閣会(가짜 X)
  bluesky_check    새글확인 단추 — 기간 판 뒤 · 중지 · 오류 · 전체 · 저장 경로를 바꿈(진짜 도우미 + 가짜 atproto)
  run_flags        수집 깃발 — 나란히 도는 판끼리 멈추거나 되살리지 않는가 · 미뤄진 시작과 차례를 기다리는 줄의 중지 · 스스로 끝나는가 · 끝의 상태와 숫자(가짜 X · 가짜 프록시)
  collectors       수집기 — 디스코드(고정 메시지) · 텀블러 · 스핀스핀 · asked · 픽시브 · 팬박스: 끝까지 · 도중에 끊김 · 거절 · 읽지 못하는 장부(가짜 사이트)
  real_chrome      실제 Chrome 으로 받기(수집 방식 chrome · web) — 페이지 · 그림 · 수 · 끝 상태 · 멈춤 · 프록시(이 맥 안의 페이지)
  period_walk      기간 수집 — 한 달을 빠짐없이(바쁜 날 · 기간 안의 공백 · 리포스트) · 새 글만 · 정지 계정(가짜 X)
  media_coverage   글 갈래 — 대체 글 · 카드 · 아티클 · 인용 안 그림 · HLS 영상 · 실패한 그림 다시 받기 · 팔로워 목록 보존(가짜 X)
  naikakukai       内閣会 '받을 때 옵션' — 화면에서 고른 옵션 · 대상별 옵션대로 받는가 · 설정에 남는가(가짜 X)
  singlefile       SingleFile 캡처 — 오류 화면 저장 안 함 · 지연 그림 · 다른 출처 · CSP

우분투 — /opt/hanishiki(없으면 linux/out/stage)를 화면 세션 안에서 돌린다(linux/ci-session.sh). 번들 파이썬으로 부른다:
    /opt/hanishiki/Resources/python_env/bin/python3 -B akashi/tests/run_all.py

종료 코드: 0 모두 통과 · 1 실패한 시험이 있음 · 2 돌릴 수 없음(빌드 없음 · 사본이 안 뜸 · 옛 판인데 사용자 앱이 수집 중)

★ inspect_all.py 와 무엇이 다른가
  inspect_all 은 화면을 대 보는 정기 점검(약 3분)이고, 이쪽은 기능을 실제로 돌린다 — 시험 사이트를 크롤하고, 실제 Chrome 으로
  캡처하고, 받는 도중 앱을 죽인다. 시험마다 사본을 새로 띄우고(--wipe) 끝나면 지운다. 그래서 이미 떠 있는 사본(같은 포트)은
  꺼진다 — 다른 일에 쓰던 사본이 있으면 끝낸 뒤에 돌리거나 AKASHI_PORT 로 포트를 달리한다.
★ 재료는 어디에
  시험 사이트 · 가짜 보관 폴더 · 실패했을 때 볼 사본 기록(*_app.log)은 $TMPDIR/akashi-tests(AKASHI_TEST_DIR)에 매번 새로 만든다.
  저장소에는 시험 코드만 둔다.
★ --intel — 인텔판은 사용자 앱과 번들 ID 가 같아 이 맥에 설치하지 않고 격리 사본으로만(로제타) 돌린다. 애플 실리콘판 시험과
  같이 돌아도 부딪히지 않게 포트(AKASHI_PORT 9354 · 캡처 Chrome 19623~)와 재료 폴더(AKASHI_TEST_DIR)를 따로 쓴다.
  로제타 아래에서도 arm64 를 담은 자식은 네이티브로 뜨니, 이 시험이 통과해도 Ventura 에서 도는지는 arch_gate.py 가 본다.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _common as C  # noqa: E402
from lib import arch, paths  # noqa: E402

TESTS = ["unit_common", "unit_daemon", "unit_xweb", "unit_organize", "unit_consolidate", "unit_linux", "unit_settings_sync", "unit_run_state", "unit_bluesky", "unit_intel_build", "unit_intel_src", "unit_arch", "cookie_refresh", "capture_cleanup", "quit_during_hotfix", "quit_collecting", "window_size", "two_windows", "phone_ui", "viewer", "resume", "youtube_layout", "youtube_complete", "crawl", "crawl_record", "organize", "consolidate", "holds", "targets", "early_stop", "twitter_check", "bluesky_check", "run_flags", "collectors", "real_chrome", "deep_walk", "period_walk", "media_coverage", "naikakukai", "proxy_exit", "jst_time", "python_swap", "singlefile"]
# ★ 우분투판에서 뜻이 없는 것 — 인텔 맥 빌드 · Mach-O · 번들을 스스로 고치는 일(/opt 는 앱이 쓰지 못한다).
NOT_LINUX = {"unit_intel_build", "unit_intel_src", "unit_arch", "python_swap"}
if paths.LINUX and not (os.environ.get("AKASHI_BUILD") or (paths.REPO / "linux" / "out" / "build").is_dir()):
    NOT_LINUX.add("unit_common")           # 컴파일한 오브젝트로 짓는 시험 — 깔린 앱만 있는 컴퓨터에서는 못 돈다(러너는 빌드 쪽에서 돌린다)
if paths.LINUX:
    ALL, TESTS = TESTS, [n for n in TESTS if n not in NOT_LINUX]
else:
    ALL = TESTS
LABEL = {"unit_common": "공통 단위", "unit_daemon": "데몬 단위", "unit_xweb": "X 웹규격", "unit_organize": "정리 단위", "unit_consolidate": "합치기 단위", "unit_linux": "우분투 단위", "unit_settings_sync": "설정 맞추기", "unit_run_state": "판의 상태", "unit_bluesky": "블루스카이 단위", "unit_intel_build": "인텔 빌드", "unit_intel_src": "인텔 소스", "unit_arch": "판 게이트", "cookie_refresh": "쿠키 갱신", "capture_cleanup": "캡처 정리", "quit_during_hotfix": "끄기", "quit_collecting": "받는 중에 끄기", "window_size": "창 크기", "two_windows": "창 두 개", "phone_ui": "핸드폰 폭", "viewer": "옛 트위터", "resume": "이어받기", "youtube_layout": "저장 방식", "youtube_complete": "_complete 만", "crawl": "크롤러", "crawl_record": "끝까지 기록", "organize": "정리하기", "consolidate": "합치기", "holds": "합치기 뒤 보류", "targets": "대상 목록", "early_stop": "일찍 멈춤", "twitter_check": "새트윗확인", "bluesky_check": "새글확인", "run_flags": "수집 깃발", "collectors": "수집기", "real_chrome": "실제 Chrome 받기", "deep_walk": "창립일까지", "period_walk": "기간 수집", "media_coverage": "글 갈래", "naikakukai": "内閣会 옵션", "proxy_exit": "프록시 출구", "jst_time": "일본 시간", "python_swap": "파이썬 교체", "singlefile": "SingleFile"}


# 나누어 돌릴 때(--shard)의 시간(초 — GitHub 의 우분투 러너에서 잰 것) — 적지 않은 것은 60. 고르게 나누는 데만 쓴다
COST = {"early_stop": 637, "period_walk": 533, "deep_walk": 436, "twitter_check": 394, "naikakukai": 293, "media_coverage": 282, "proxy_exit": 273, "singlefile": 265,
        "run_flags": 235, "holds": 235, "real_chrome": 232, "two_windows": 201, "collectors": 188, "youtube_complete": 114, "jst_time": 99, "crawl": 97,
        "unit_consolidate": 90, "crawl_record": 81, "window_size": 79, "bluesky_check": 64, "consolidate": 60, "quit_collecting": 150, "quit_during_hotfix": 55, "youtube_layout": 54,
        "resume": 45, "targets": 44, "capture_cleanup": 42, "unit_bluesky": 41, "phone_ui": 37, "viewer": 36, "organize": 34}


def shard(names: list, k: int, n: int) -> list:
    """names 를 n 몫으로 고르게 나눈 것 가운데 k 번째(1부터) — 늘 같게 나뉘고, 몫 안의 차례는 그대로"""
    parts = [[] for _ in range(n)]
    for name in sorted(names, key=lambda x: (-COST.get(x, 60), x)):
        min(parts, key=lambda p: sum(COST.get(x, 60) for x in p)).append(name)
    return [x for x in names if x in parts[k - 1]]


def run(name: str, verbose: bool, env: dict, timeout: int = 1200):
    t0 = time.time()
    log = C.work_dir() / (name + ".log")
    try:
        r = subprocess.run([sys.executable, str(HERE / (name + ".py"))], capture_output=True, text=True, timeout=timeout, env=env)
        out, code = (r.stdout or "") + (r.stderr or ""), r.returncode
    except subprocess.TimeoutExpired as e:
        out, code = ((e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")) \
            + "\n시간 초과(%ds)" % timeout, 1
        subprocess.run([sys.executable, str(C.AKASHI / "iso.py"), "--port", env.get("AKASHI_PORT") or str(C.PORT), "stop", "--wipe"],
                       capture_output=True)
    log.write_text(out, encoding="utf-8")
    lines = [ln for ln in out.splitlines() if ln.strip()]
    passed = sum(1 for ln in lines if ln.lstrip().startswith("✔"))
    failed = [ln.strip() for ln in lines if ln.lstrip().startswith("✘")]
    drops = [ln.strip() for ln in lines if ln.lstrip().startswith("⚠ CDP")]   # 통과했어도 — 다시 붙어 이어 간 일(_common.page)
    if verbose:
        print("\n".join("    │ " + ln for ln in lines))
    elif failed or code not in (0, 1):
        print("\n".join("    │ " + ln for ln in (failed or lines[-6:]) + drops))
    elif drops:
        print("\n".join("    │ " + ln for ln in drops))
    verdict = next((ln.strip() for ln in reversed(lines) if ln.strip() in ("통과", "실패")), "")
    last = failed[0] if failed else (verdict or (lines[-1].strip() if lines else ""))
    return code, passed, len(failed), last, time.time() - t0


def main() -> int:
    ap = argparse.ArgumentParser(description="기능 시험 — 격리 사본으로 기능을 실제로 돌려 본다")
    ap.add_argument("--only", help="고른 시험만(쉼표로) — " + ",".join(TESTS))
    ap.add_argument("--shard", metavar="K/N", help="전체를 N 몫으로 나누어 K 번째만 — 여러 컴퓨터에서 함께 돌릴 때(한 컴퓨터에서는 포트와 재료 폴더도 따로 주어야 한다)")
    ap.add_argument("--app", help="build/ 대신 이 앱으로(.app)")
    ap.add_argument("--intel", action="store_true", help="인텔판(build-x86_64/ 의 앱)을 로제타 사본으로 · 포트 9354 · 재료 폴더 따로")
    ap.add_argument("-v", "--verbose", action="store_true", help="시험마다 전체 출력")
    a = ap.parse_args()

    names = TESTS
    if a.only:
        names = [n.strip() for n in a.only.replace(" ", ",").split(",") if n.strip()]
        bad = [n for n in names if n not in ALL]
        if bad:
            print("모르는 시험: %s (있는 것: %s)" % (", ".join(bad), ", ".join(ALL)))
            return 2
    if a.shard:
        k, _, n = a.shard.partition("/")
        if not (k.isdigit() and n.isdigit() and 1 <= int(k) <= int(n)):
            print("--shard 는 2/4 처럼 적습니다")
            return 2
        names = shard(names, int(k), int(n))
    port = C.PORT
    if a.intel:
        # ★ 포트 · 재료 폴더를 애플 실리콘판 시험과 따로 — 사람이 AKASHI_PORT · AKASHI_TEST_DIR 을 주었으면 그것
        if not os.environ.get("AKASHI_PORT"):
            port = 9354                                              # iso.INTEL_PORT
        if not os.environ.get("AKASHI_TEST_DIR"):
            os.environ["AKASHI_TEST_DIR"] = str(Path(tempfile.gettempdir()) / "akashi-tests-x86_64")
    env = dict(os.environ, AKASHI_PORT=str(port))
    if a.app or a.intel:
        app = Path(a.app).resolve() if a.app else paths.find_build_app("x86_64")
        if app is None:
            print("인텔판 빌드가 없습니다 — mac/chernobyl 에서 ./build-x86_64.sh 부터")
            return 2
        if not paths.is_our_app(app):
            print("한이시키 번들이 아닙니다: " + paths.short(app))
            return 2
        env["AKASHI_TEST_APP"] = str(app)
        env["AKASHI_ISO_APP"] = str(app)      # ★ 시험이 iso.py start 를 바로 부를 때도(--app 없이) 같은 번들로
        if arch.edition(app) == "x86_64" and not arch.rosetta_ok():
            print("인텔판인데 이 맥에 로제타가 없습니다 — 돌릴 수 없음")
            return 2
    app = Path(env["AKASHI_TEST_APP"]) if (a.app or a.intel) else paths.find_build_app()
    if app is None:
        print("깔린 앱도 모은 것도 없습니다 — linux/build-deb.sh 부터" if paths.LINUX else "빌드가 없습니다 — mac/chernobyl 에서 ./build.sh 부터")
        return 2
    print("시험할 앱: %s  %s · 재료: %s%s" % (paths.short(app), paths.version_of(app), paths.short(C.work_dir()),
          (" · 인텔판 · 포트 %d" % port) if arch.edition(app) == "x86_64" else ""), flush=True)
    warn = C.env_warning()                 # 덮개 닫힘 · DarkWake — 시험마다 다시 찍히지만 맨 위에 한 번 더(_common 의 ★ 왜 덮개를 보나)
    if warn:
        print(warn, flush=True)

    rows = []
    try:
        for n in names:
            print("… %s (%s.py)" % (LABEL[n], n), flush=True)
            rows.append((n,) + run(n, a.verbose, env))
    except KeyboardInterrupt:
        subprocess.run([sys.executable, str(C.AKASHI / "iso.py"), "--port", str(port), "stop", "--wipe"], capture_output=True)
        rows.append(("(멈춤)", 2, 0, 0, "사용자가 멈춤(Ctrl-C)", 0))

    print("\n  %-11s %-6s %5s %5s  %s" % ("시험", "결과", "판정", "초", "마지막 줄 / 첫 실패"))
    for n, code, passed, failed, last, secs in rows:
        mark = {0: "통과", 1: "실패", 2: "못 돎"}.get(code, "실패(%d)" % code)
        print("  %-11s %-6s %5s %5.0f  %s" % (LABEL.get(n, n), mark, "%d/%d" % (passed, passed + failed), secs, last[:100]))
    bad = [r for r in rows if r[1] != 0]
    print(("\n통과 — 기능 시험 %d가지 모두" % len(rows)) if not bad else
          "\n문제 %d건 — %s (기록: %s/<이름>.log)" % (len(bad), ", ".join(LABEL.get(r[0], r[0]) for r in bad), paths.short(C.work_dir())))
    return 0 if not bad else (2 if all(r[1] == 2 for r in bad) else 1)


if __name__ == "__main__":
    sys.exit(main())
