#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""공통 코드 단위 시험 — 빌드의 오브젝트(Common · FileHelper · HttpClient)에 unit/ut_common.cpp 를 묶어 돌린다(앱 · 네트워크 없음, 약 30초).

    python3 akashi/tests/unit_common.py

표시 기록부(걸음마다 따로 · 막힌 걸음 · 되돌리기 · 옛 기록 · 믿지 않는 표시), 이름의 대소문자, 무결성 검사(디코더 없는 형식),
만든 날짜(시간대와 무관 — 일부러 TZ 를 뉴욕으로), UA(여러 스레드 · 기본값 · 힌트),
캡쳐 배달(r56 — 튼튼한 복사 · 저장 디스크 판정 · 합성 카드의 미디어 표시),
합치기가 쓴 장부를 QXlsx(수집기)로 읽기(검토 10회차 — 시트 크기 · 트위터 수집기의 다음 저장이 22~38칸을 지키나).
"""
from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _common as C  # noqa: E402

CHERNOBYL = HERE.parent.parent
MOC = "/opt/homebrew/share/qt/libexec/moc"
BUNDLED_PY = CHERNOBYL / "build" / "ハンイシキ.app" / "Contents" / "Resources" / "python_env" / "bin" / "python3"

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
    import shutil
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


def main() -> int:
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
    env = dict(os.environ, TZ="America/New_York", HOME=str(work), QT_LOGGING_RULES="*.info=false",
               UT_CONS_DIM=make_cons_ledgers(work) or str(work / "cons_dim_missing"))
    r = subprocess.run([str(exe)], cwd=str(work), env=env, capture_output=True, text=True, timeout=120)
    print(r.stdout, end="")
    if r.returncode not in (0, 1):
        print((r.stderr or "")[-800:])
        print("실패")
        return 1
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
