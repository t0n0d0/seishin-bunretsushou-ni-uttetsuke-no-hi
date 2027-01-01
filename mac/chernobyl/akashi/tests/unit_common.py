#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""공통 코드 단위 시험 — 빌드의 오브젝트(Common · FileHelper · HttpClient)에 unit/ut_common.cpp 를 묶어 돌린다(앱 · 네트워크 없음, 약 30초).

    python3 akashi/tests/unit_common.py

표시 기록부(걸음마다 따로 · 막힌 걸음 · 되돌리기 · 옛 기록 · 믿지 않는 표시), 이름의 대소문자, 무결성 검사(디코더 없는 형식),
만든 날짜(시간대와 무관 — 일부러 TZ 를 뉴욕으로), UA(여러 스레드 · 기본값 · 힌트),
캡쳐 배달(r56 — 튼튼한 복사 · 저장 디스크 판정 · 합성 카드의 미디어 표시),
합치기가 쓴 장부를 QXlsx(수집기)로 읽기(검토 10회차 — 시트 크기 · 트위터 수집기의 다음 저장이 22~38칸을 지키나),
대상 칸의 글 → 이름과 '한 자리 한 판'(core/TargetName.h — 표는 fixtures/targets.json, 화면 쪽은 unit_run_state.py), 긴 이름 줄이기, 받지 못한 까닭,
합치기 보류가 디스크를 알아보기(검토 15회차 — 작은 디스크 이미지 둘을 갈아 꽂는다. 장치 번호는 다음 디스크가 물려받는다),
판의 셈(core/RunTally.h — 하위 판의 묶음 · 도는 동안 줄지 않는 수 · 끝 판정 · 깃발 겹치기 · 스레드 둘).
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _common as C  # noqa: E402

CHERNOBYL = HERE.parent.parent
MOC = "/opt/homebrew/share/qt/libexec/moc"
BUNDLED_PY = C.paths.resources(CHERNOBYL / "build" / "ハンイシキ.app" if not C.paths.LINUX else C.test_app() or CHERNOBYL) / "python_env" / "bin" / "python3"

# ★ 합치기 도우미(consolidate.py)로 장부를 합쳐 둔다 — 흘려 쓰기 · 통째로 쓰기 × 트위터 38칸 · 블루스카이. ut_common 이 QXlsx 로 연다.
CONS_DIM_CHILD = r'''
import importlib.util, json, os, sys
tools, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, tools)
spec = importlib.util.spec_from_file_location('c', os.path.join(tools, 'consolidate.py'))
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
import openpyxl
TW = list(c.TWEET_COLUMNS)
BS = ['type', 'uri', 'post_url', 'text', 'language', 'created_at', 'like_count', 'repost_count', 'reply_count', 'has_media',
      'media_urls', 'alt_text', 'embed_url', 'labels']

def ledger(p, header, ids, styled_rows=False):
    wb = openpyxl.Workbook(); ws = wb.active; ws.append(header)
    for i in ids:
        row = []
        for h in header:
            if h == 'id': v = str(1000 + i)
            elif h == 'created_at': v = '2025-01-%02d 00:00:00' % i
            elif h in ('tweet_url', 'post_url'): v = 'https://example.invalid/p/%d' % i
            elif h == 'type': v = 'post'
            elif h == 'uri': v = 'at://did:plc:fake/app.bsky.feed.post/%d' % i
            else: v = '%s-%d' % (h, i)
            row.append(v)
        ws.append(row)
    for c_ in ws[2]:
        if isinstance(c_.value, str) and c_.value.startswith('https://'): c_.hyperlink = c_.value
    ws.freeze_panes = 'A2'
    if styled_rows: ws.row_dimensions[2].height = 30   # 줄 꾸밈 — 흘려 쓰지 않고 통째로 쓰는 길
    os.makedirs(os.path.dirname(p), exist_ok=True); wb.save(p)

man = []
for kind, header in (('twitter', TW), ('bluesky', BS)):
    for way in ('stream', 'full'):
        d = os.path.join(out, kind + '_' + way)
        t, s = os.path.join(d, 'T.xlsx'), os.path.join(d, 'S.xlsx')
        ledger(t, header, [9, 7, 5], styled_rows=(way == 'full'))
        ledger(s, header, [8, 6, 4, 2])
        res = c.merge_rows(s, t)
        job, added, want = res[0], res[1], res[-1]
        meta = c._sheet_meta(t, job.spath) if job.single else None
        m = os.path.join(out, '%s_%s_merged.xlsx' % (kind, way))
        job.save(m)
        bad, gaps = c.coverage(s, m, want, check=True)
        wb = openpyxl.load_workbook(m); ws = wb.active
        man.append(dict(file=m, kind=kind, way=way, took=('stream' if meta is not None else 'full'), rows=ws.max_row,
                        cols=ws.max_column, added=added, verify=bad, gaps=len(gaps)))
json.dump(man, open(os.path.join(out, 'manifest.json'), 'w'))
print('OK', len(man))
'''


def make_cons_ledgers(work: Path) -> str:
    """합친 장부들을 work/cons_dim 에 — openpyxl 이 있는 파이썬(이 파이썬 · 번들 파이썬)으로. 못 하면 ''(C++ 쪽이 실패로 센다)."""
    out = work / "cons_dim"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for py in (sys.executable, str(BUNDLED_PY)):
        if not py or not os.path.exists(py):
            continue
        r = subprocess.run([py, "-B", "-c", CONS_DIM_CHILD, str(CHERNOBYL / "resources" / "tools"), str(out)],
                           capture_output=True, text=True, timeout=300)
        if r.returncode == 0 and "OK" in r.stdout:
            return str(out)
        last = (r.stderr or r.stdout)[-600:]
    print("합친 장부를 만들지 못했습니다:\n" + locals().get("last", "openpyxl 이 있는 파이썬이 없습니다"))
    return ""


OBJS = ("src/core/Common.cpp.o", "src/utils/FileHelper.cpp.o", "src/utils/HttpClient.cpp.o", "src/utils/ExcelWriter.cpp.o")


def swap_disks(exe: Path) -> int:
    """디스크 A 를 옮긴 보류가 있을 때 A 를 빼고 B 를 꽂는다 — B 의 감시는 쉬지 않고, 다른 이름으로 다시 붙은 A 는 쉰다. 실패한 수를 준다.
    ★ 이미지는 맥의 임시 폴더에 — 외장 디스크에 둔 이미지는 맥이 붙여 주지 않는다. 만들지 못하면 건너뛴다."""
    tmp = Path(tempfile.mkdtemp(prefix="akashi-ut-disk-"))
    hd = lambda *a: subprocess.run(["hdiutil", *map(str, a)], check=True, timeout=90, capture_output=True)      # noqa: E731
    img, on = {}, []

    def attach(k: str, at: str) -> Path:
        m = tmp / at
        m.mkdir(exist_ok=True)
        hd("attach", "-quiet", "-nobrowse", "-noverify", "-mountpoint", m, img[k])
        on.append(m)
        return m

    def detach(m: Path) -> None:
        hd("detach", "-quiet", "-force", m)
        on.remove(m)

    def probe(root: Path, stored: str, watch: Path) -> dict:
        r = subprocess.run([str(exe), "--hold", str(root), stored, str(watch)], capture_output=True, text=True, timeout=60)
        return json.loads(r.stdout or "{}")

    bad = 0

    def check(name: str, ok: bool, detail="") -> None:
        nonlocal bad
        bad += not ok
        print(("  ✔ " if ok else "  ✘ ") + name + ("" if ok else "  — %s" % (detail,)))
    try:
        try:
            for k in "AB":
                img[k] = tmp / (k + ".sparseimage")
                hd("create", "-quiet", "-size", "24m", "-fs", "APFS", "-volname", "akashi_ut_" + k, "-type", "SPARSE", img[k])
            a = attach("A", "mA")
            first = probe(a, "", a)
            detach(a)
            b = attach("B", "mB")
        except (OSError, subprocess.SubprocessError) as e:
            print("  - 디스크 갈아 꽂기 시험 건너뜀 — 디스크 이미지를 만들지 못했습니다(%s)" % type(e).__name__)
            return 0
        now = probe(a, first["stable"], b)
        print("    (A 를 뺀 자리에 꽂은 B 의 장치 번호: %s)" % ("A 와 같음" if now["now"] == first["now"] else "A 와 다름"))
        check("디스크 갈아 꽂기 — A 를 옮긴 보류가 있어도 그 자리에 꽂은 B 의 감시 · 배달은 막지 않는다", now["watch"] is False and now["delivery"] is False
              and now["stable"] not in ("", first["stable"]), (first, now))
        old = probe(a, first["now"], b)
        check("디스크 갈아 꽂기 — 옛 판이 장치 번호로 적은 보류여도 막지 않는다", old["watch"] is False and old["delivery"] is False, old)
        a2 = attach("A", "mA-again")
        back = probe(a, first["stable"], a2)
        check("디스크 갈아 꽂기 — 다른 이름으로 다시 붙은 A 는 알아보고 쉰다(배달도)", back["watch"] is True and back["delivery"] is True
              and back["stable"] == first["stable"], (first, back))
        return bad
    finally:
        for m in list(on):
            try:
                detach(m)
            except (OSError, subprocess.SubprocessError):
                pass
        if not on:
            shutil.rmtree(tmp, ignore_errors=True)


def linux_exe(work: Path):
    """우분투 — linux/build-deb.sh 의 빌드(linux/out/build · 닌자)에 남은 오브젝트로 시험 프로그램을 짓는다. 못 지으면 None."""
    out = C.paths.REPO / "linux" / "out"
    b, qt = Path(os.environ.get("AKASHI_BUILD") or out / "build"), Path(os.environ.get("AKASHI_QT") or out / "qt" / "gcc_64")
    objs = [b / "CMakeFiles" / "Hanishiki.dir" / o for o in OBJS]
    if not all(o.exists() for o in objs):
        print("빌드 오브젝트가 없습니다 — linux/build-deb.sh fetch-qt · build 부터")
        return None
    db = json.loads(subprocess.run(["ninja", "-C", str(b), "-t", "compdb"], capture_output=True, text=True, check=True).stdout)
    line = shlex.split(next(e["command"] for e in db if e["file"].endswith("src/utils/FileHelper.cpp") and " -c " in e["command"]))
    defs, incs, i = [a for a in line if a.startswith("-D")], [], 0
    while i < len(line):
        if line[i] == "-isystem":
            incs += line[i:i + 2]
            i += 1
        elif line[i].startswith("-I"):
            incs.append(line[i])
        i += 1
    exe, ut = work / "ut_common", work / "ut_common.o"
    # 앱을 잇는 명령 그대로, main.cpp 의 오브젝트만 시험의 것으로 바꾼다 — 리눅스의 링커는 비워 둔 자리를 맥(-undefined dynamic_lookup)처럼
    #   두지 못한다(ignore 로 두면 켜질 때 'unexpected PLT reloc type 0x00' 으로 죽는다 — 러너에서 확인).
    link = subprocess.run(["ninja", "-C", str(b), "-t", "commands", "Hanishiki"], capture_output=True, text=True, check=True).stdout.splitlines()[-1]
    main_o = "CMakeFiles/Hanishiki.dir/src/main.cpp.o"
    if main_o not in link or " -o Hanishiki " not in link:
        print("앱을 잇는 명령의 모양이 다릅니다:\n" + link[:1500])
        return None
    link = link.replace(main_o, shlex.quote(str(ut)), 1).replace(" -o Hanishiki ", " -o %s -Wl,-rpath,%s " % (shlex.quote(str(exe)), shlex.quote(str(qt / "lib"))), 1)
    r = subprocess.run(["g++", "-std=gnu++17", "-O1", "-fPIC", "-c"] + defs + incs + [str(HERE / "unit" / "ut_common.cpp"), "-o", str(ut)],
                       cwd=str(b), capture_output=True, text=True)
    if r.returncode == 0:
        r = subprocess.run(["bash", "-c", link], cwd=str(b), capture_output=True, text=True)
    if r.returncode != 0:
        print("빌드 실패:\n" + (r.stderr or r.stdout)[-3000:])
        return None
    return exe


def main() -> int:
    if C.paths.LINUX:
        work = C.work_dir("unit_common")
        exe = linux_exe(work)
        return run_exe(exe, work) if exe else 1
    b = CHERNOBYL / "build" / "CMakeFiles" / "Hanishiki.dir"
    flags = b / "flags.make"
    if not flags.exists() or not all((b / o).exists() for o in OBJS):
        print("빌드 오브젝트가 없습니다 — mac/chernobyl 에서 ./build.sh 부터")
        return 2
    vals = {}
    for line in flags.read_text(encoding="utf-8").splitlines():
        if " = " in line and not line.startswith("#"):
            k, _, v = line.partition(" = ")
            vals[k] = v
    defs = shlex.split(vals.get("CXX_DEFINES", ""))
    incs = shlex.split(vals.get("CXX_INCLUDES", ""))
    work = C.work_dir("unit_common")
    moc_cpp = work / "moc_HttpClient.cpp"
    subprocess.run([MOC] + defs + [i for i in incs if i.startswith("-I")] + [str(CHERNOBYL / "src/utils/HttpClient.h"), "-o", str(moc_cpp)], check=True, cwd=str(CHERNOBYL))
    exe = work / "ut_common"
    cmd = ["clang++", "-std=gnu++17", "-O1", "-arch", "arm64"] + defs + incs + ["-F/opt/homebrew/lib",
           str(HERE / "unit" / "ut_common.cpp"), str(moc_cpp)] + [str(b / o) for o in OBJS] + [
           str(CHERNOBYL / "build" / "_deps" / "qxlsx-build" / "libQXlsxQt6.a"),   # ExcelWriter 가 쓰는 QXlsx
          
           "-F/opt/homebrew/lib", "-framework", "QtCore", "-framework", "QtNetwork", "-framework", "QtGui",
           "-framework", "CoreFoundation", "-framework", "CoreServices", "-framework", "Foundation", "-framework", "AppKit", "-o", str(exe)]
    r = subprocess.run(cmd, cwd=str(CHERNOBYL), capture_output=True, text=True)
    if r.returncode != 0:
        print("빌드 실패:\n" + (r.stderr or r.stdout)[-1500:])
        print("실패")
        return 1
    return run_exe(exe, work)


def run_exe(exe: Path, work: Path) -> int:
    # ★ HOME 은 늘 내장 디스크의 임시 폴더 — '끊긴 NAS 연결'(홈의 Mountain Duck 자리) 판정은 홈이 내장 디스크에 있다고 본다.
    #   재료 폴더(AKASHI_TEST_DIR)를 외장 디스크에 두면 그 디스크가 꼭대기로 잡혀 거짓 실패가 났다(2026-12-23).
    home = tempfile.mkdtemp(prefix="akashi-ut-home-")
    try:
        env = dict(os.environ, TZ="America/New_York", HOME=home, QT_LOGGING_RULES="*.info=false", UT_TARGETS=str(HERE / "fixtures" / "targets.json"),
                   UT_CONS_DIM=make_cons_ledgers(work) or str(work / "cons_dim_missing"))
        r = subprocess.run([str(exe)], cwd=str(work), env=env, capture_output=True, text=True, timeout=120)
    finally:
        shutil.rmtree(home, ignore_errors=True)
    out = r.stdout.rstrip("\n").split("\n")
    print("\n".join(out[:-1]))
    if r.returncode not in (0, 1):
        print((r.stderr or "")[-800:])
        print("실패")
        return 1
    rc = 1 if (not C.paths.LINUX and swap_disks(exe)) or r.returncode else 0
    print("실패" if rc else "통과")
    return rc


if __name__ == "__main__":
    sys.exit(main())
