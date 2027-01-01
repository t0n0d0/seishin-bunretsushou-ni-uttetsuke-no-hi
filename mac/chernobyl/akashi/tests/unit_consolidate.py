#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""합치기 도우미 단위 시험 — resources/tools/consolidate.py 를 불러, 여러 곳에 나눠 받은 가짜 저장 폴더(받은 곳 셋)를 한 곳으로
모으며 미리 보기 갈래 · 복사 · 옮기기 · 장부 합치기 · 이어 하기 · 되돌리기 · 안전장치를 본다(앱 · 네트워크 없음, 몇 초).

    python3 -B akashi/tests/unit_consolidate.py

★ 왜 받은 곳이 셋인가 — 사용자(2026-12-10)는 '습관적으로 여러 곳에 나눠' 받는다. 같은 계정이 셋 모두에 있고(twitter/alice ·
  옛 이름 x/alice), 블루스카이는 bluesky/bob 과 옛 이름 bsky/bob, pixiv 는 <ID>_<이름>, 유튜브는 플랫폼 폴더의 yt-dlp 장부.
  같은 파일 · 같은 이름에 다른 내용 · NFC/NFD 이름 · 링크 · 임시 파일 · 걸음 표시 · 다시 받을 목록 · 엑셀 장부를 섞어 둔다.
★ openpyxl — 엑셀 합치기는 openpyxl 을 쓴다(번들 파이썬에 있음). 이 파이썬에 없으면 번들 파이썬으로 다시 띄우고, 그것도 없으면
  엑셀 갈래만 건너뛴다고 알리고 나머지를 본다.
모든 자료는 지어낸 것이다.
"""
from __future__ import annotations

import contextlib
import errno
import importlib.util
import json
import os
import shutil
import sys
import time
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHERNOBYL = HERE.parent.parent
sys.path.insert(0, str(HERE))
import _common as C  # noqa: E402  (아래 BUNDLED_PY 가 쓴다)

BUNDLED_PY = C.paths.resources(CHERNOBYL / 'build' / 'ハンイシキ.app' if not C.paths.LINUX else C.test_app() or CHERNOBYL) / 'python_env' / 'bin' / 'python3'
try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    XL = True
except ImportError:
    if BUNDLED_PY.exists() and not os.environ.get('UNIT_CONSOLIDATE_REEXEC'):
        os.environ['UNIT_CONSOLIDATE_REEXEC'] = '1'
        os.execv(str(BUNDLED_PY), [str(BUNDLED_PY), '-B', str(Path(__file__).resolve())])
    XL = False

TOOLS = CHERNOBYL / 'resources' / 'tools'
sys.path.insert(0, str(TOOLS))   # 앱처럼 — consolidate 가 옆의 organize 를 불러 쓴다
spec = importlib.util.spec_from_file_location('consolidate_tool', str(TOOLS / 'consolidate.py'))
cons = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cons)
org = cons.org

def trash_in(d: Path) -> Path:
    """시험용 휴지통 — 우분투의 휴지통은 files(파일)와 info(원래 자리를 적은 쪽지)가 한 벌이라, 그 모양이어야 도우미가 받아들인다"""
    return Path(d) / 'Trash' / 'files' if cons.LINUX else Path(d) / 'trash'


EVENTS: list = []
cons.emit = org.emit = lambda ev, **kw: EVENTS.append(dict(kw, ev=ev))   # 줄마다 JSON 을 stdout 에 쓰는 대신 모은다

NFC_GA = unicodedata.normalize('NFC', 'ガ.jpg')
NFD_GA = unicodedata.normalize('NFD', 'ガ.jpg')
TW_HDR = ['id', 'tweet_url', 'text', 'bookmark_count', 'created_at']
BS_HDR = ['type', 'uri', 'post_url', 'text', 'language', 'created_at']


def mk(p: Path, data: bytes = b'x') -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def wb_write(p: Path, header: list, rows: list, fill: str = '0070C0') -> Path:
    """앱의 장부 꼴 — 머리 줄은 굵게 · 색, 칸 너비. '=' 로 시작하는 글은 QXlsx 처럼 수식으로 들어간다(append 가 그렇게 한다)."""
    p.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(header)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill('solid', fgColor=fill)
    for r in rows:
        ws.append(r)
    ws.column_dimensions['C'].width = 55
    wb.save(p)
    return p


def wb_rows(p: Path) -> list:
    wb = openpyxl.load_workbook(p)
    ws = wb.active
    out = [[(c.value, c.data_type) for c in row] for row in ws.iter_rows(min_row=2)]
    return out


def snap(d: Path) -> dict:
    """폴더의 모든 것 — 파일(내용 · 시각) · 폴더 · 링크. 모을 곳의 .hanishiki_consolidate(기록)는 뺀다."""
    out = {}
    if not d.exists():
        return out
    for dirpath, dirnames, filenames in os.walk(d):
        dirnames[:] = [x for x in dirnames if x != cons.WORK_DIR]
        for x in dirnames + filenames:
            p = Path(dirpath) / x
            rel = unicodedata.normalize('NFC', str(p.relative_to(d)))
            if p.is_symlink():
                out[rel] = ('L', os.readlink(p))
            elif p.is_dir():
                out[rel] = 'D'
            else:
                out[rel] = (p.read_bytes(), p.stat().st_mtime_ns)
    return out


def files(d: Path) -> list:
    """파일들 — 합치기의 잠금 파일(<플랫폼>/.hanishiki_consolidate.lock)은 뺀다."""
    return sorted(k for k, v in snap(d).items() if v != 'D' and not k.endswith(cons.LOCK_NAME))


def temps(d: Path) -> list:
    return [str(p) for p in d.rglob('.cons-*')]


def go(cmd: str, sources, target, **kw) -> tuple:
    EVENTS.clear()
    raw = dict(cmd=cmd, target=str(target), sources=[{'path': str(p), 'label': lab} for p, lab in sources], **kw)
    done = cons.handle(raw)
    plan = next((e for e in EVENTS if e['ev'] == 'plan'), None)
    return done, plan


def logs(level=None) -> list:
    return [e['msg'] for e in EVENTS if e.get('ev') == 'log' and (level is None or e.get('level') == level)]


def build3(W: Path):
    """받은 곳 셋(A · B · C) + 이미 무엇이 있는 모을 곳 T."""
    A, B, Cc, T = W / 'A', W / 'B', W / 'C', W / 'T'
    out = W / 'outside'
    mk(out / 'secret.jpg', b'OUTSIDE')
    # A — twitter/alice · bluesky/bob · pixiv/123_Name · youtube 장부 · 모르는 폴더 · 링크 · 임시
    tw = A / 'twitter' / 'alice'
    mk(tw / 'media' / 'tweets' / '20251103_1420_hi-1(k1).jpg', b'TW-1')
    mk(tw / 'media' / 'tweets' / '20251104_0000_conf-2(k2).jpg', b'TW-2-A')
    mk(tw / 'media' / 'tweets' / '20251105_0000_x.jpg.part', b'PARTIAL')
    mk(tw / 'media' / '.DS_Store', b'DS')
    mk(tw / '.hanishiki_walk_tw_complete_tweets_m0.json', b'{"top": "A"}')
    mk(tw / '.hanishiki_media_retry_alice_complete.json', json.dumps({'10': {'tries': 1}}).encode())
    os.symlink(out / 'secret.jpg', tw / 'media' / 'tweets' / 'link.jpg')
    os.symlink(out, tw / 'linkdir')
    mk(A / 'bluesky' / 'bob' / 'media' / 'bob' / 'posts' / '20251103_1200_a (r1).jpg', b'BS-1')
    mk(A / 'pixiv' / '123_Name' / 'illusts' / '20250101_0000_(Name)t (1001).jpg', b'PX-1001')
    mk(A / 'youtube' / '.yt_archive.txt', b'youtube aaa\nyoutube bbb\n')
    mk(A / 'misc' / 'note.txt', b'MISC')
    # B — 옛 이름 x · bsky
    tb = B / 'x' / 'alice'
    mk(tb / 'media' / 'tweets' / '20251103_1420_hi-1(k1).jpg', b'TW-1')          # A 와 같은 바이트
    mk(tb / 'media' / 'tweets' / '20251104_0000_conf-2(k2).jpg', b'TW-2-B')      # 같은 이름 · 다른 내용
    mk(tb / 'media' / 'tweets' / NFD_GA, b'GA')
    mk(tb / '.hanishiki_walk_tw_complete_tweets_m0.json', b'{"top": "B"}')
    mk(tb / '.hanishiki_media_retry_alice_complete.json', json.dumps({'20': {'tries': 2}, '10': {'tries': 9}}).encode())
    mk(B / 'bsky' / 'bob' / 'media' / 'bob' / 'posts' / '20251104_1200_b (r2).jpg', b'BS-2')
    mk(B / 'pixiv' / '123_Name' / 'illusts' / '20250102_0000_(Name)t (1002).jpg', b'PX-1002')
    mk(B / 'youtube' / '.yt_archive.txt', b'youtube bbb\nyoutube ccc\n')
    # C — NFC 이름(B 의 NFD 와 같은 파일) · 깨진 엑셀 · 블루스카이 장부
    mk(Cc / 'twitter' / 'alice' / 'media' / 'tweets' / NFC_GA, b'GA')
    # T — 모을 곳에 이미 있는 것
    tt = T / 'twitter' / 'alice'
    mk(tt / '.hanishiki_walk_tw_complete_tweets_m0.json', b'{"top": "T"}')
    mk(T / 'youtube' / '.yt_archive.txt', b'youtube zzz\n')
    mk(T / 'bluesky' / 'bob' / 'media' / 'bob' / 'posts' / '20251101_0000_old (r0).jpg', b'BS-0')
    if XL:
        wb_write(tt / 'alice_complete.xlsx', TW_HDR, [['1', 'https://x.com/a/status/1', 'hello', '0', '2025/11/03 14:20']])
        wb_write(tw / 'alice_complete.xlsx', TW_HDR, [['1', 'https://x.com/a/status/1', 'hello-A', '3', '2025/11/03 14:20'],
                                                     ['2', 'https://x.com/a/status/2', '', '5', '2025/11/04 00:00']])
        wb_write(tb / 'alice_complete.xlsx', TW_HDR, [['2', 'https://x.com/a/status/2', 'text-two-B', '7', '2025/11/04 00:00'],
                                                     ['3', 'https://x.com/a/status/3', '=1+1', '0', '2025/11/05 09:00']])
        wb_write(A / 'pixiv' / '123_complete.xlsx', ['ID', 'Title'], [['1001', 't']], '0096FA')
        wb_write(tt / 'alice_likes.xlsx', ['id', 'tweet_url'], [['9', 'u9']])
        mk(Cc / 'twitter' / 'alice' / 'alice_likes.xlsx', b'PK\x03\x04 broken')
        wb_write(T / 'bluesky' / 'bob' / 'excel' / 'bob_posts.xlsx', BS_HDR, [['post', 'at://b/1', 'u1', 't1', 'ja', '2025-11-03']], '0085FF')
        wb_write(Cc / 'bluesky' / 'bob' / 'excel' / 'bob_posts.xlsx', BS_HDR,
                 [['post', 'at://b/1', 'u1', 'other', 'ja', '2025-11-03'], ['post', 'at://b/2', 'u2', 't2', 'ja', '2025-11-04'],
                  ['like', 'at://b/1', 'u1', '', 'ja', '2025-11-05']], '0085FF')
    return A, B, Cc, T


def regressions(check, work: Path) -> None:
    """검토(2026-12-11)의 여덟 가지 — 고친 뒤 다시 생기지 않는지."""
    R = work / 'regr'
    shutil.rmtree(R, ignore_errors=True)
    rtrash = trash_in(R)
    cons.trash_dir_for = lambda p: str(rtrash)

    def trashed():
        return sorted(os.listdir(rtrash)) if rtrash.exists() else []

    # ── 1. 모을 곳 안의 폴더가 받은 곳을 가리키는 링크 — 옮기기가 유일한 사본을 휴지통으로 보냈다
    for name, link_at, link_to in (
            ('plat', ('twitter',), ('twitter',)),
            ('acc', ('twitter', 'alice'), ('twitter', 'alice')),
            ('deep', ('twitter', 'alice', 'media'), ('twitter', 'alice', 'media')),
            ('alias', ('x',), ('twitter',))):
        L = R / ('link_' + name)
        A, T = L / 'A', L / 'T'
        mk(A / 'twitter' / 'alice' / 'media' / '1.jpg', b'ONLY')
        lp = T.joinpath(*link_at)
        lp.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(A.joinpath(*link_to), lp)
        done, plan = go('run', [(A, 'A')], T, mode='move')
        check('1 링크(%s) — 모을 곳 안의 폴더가 받은 곳을 가리키면 하지 않는다 · 파일 그대로' % name,
              not done['ok'] and done.get('why') == cons.OVERLAP_LINK and (A / 'twitter' / 'alice' / 'media' / '1.jpg').read_bytes() == b'ONLY'
              and not trashed() and any(o['why'] == cons.OVERLAP_LINK for o in plan['flags']['overlap']), (done.get('why'), plan['flags']['overlap'][:2]))
    # 링크가 받은 곳 밖을 가리켜도(다른 디스크로 옮겨 둔 폴더) 따라가지 않는다
    L = R / 'link_out'
    mk(L / 'A' / 'pixiv' / '1_n' / 'a.jpg', b'PA')
    mk(L / 'elsewhere' / 'a.jpg', b'X')
    (L / 'T' / 'pixiv').mkdir(parents=True)
    os.symlink(L / 'elsewhere', L / 'T' / 'pixiv' / '1_n')
    done, _p = go('plan', [(L / 'A', 'A')], L / 'T')
    check('1 링크 — 받은 곳 밖을 가리키는 계정 폴더 링크도 거절', not done['ok'] and done.get('why') == cons.OVERLAP_LINK, done.get('why'))
    # 미리 보기의 막이를 건너뛰어도(그 사이 생긴 링크) 실행이 같은 파일을 휴지통으로 보내지 않는다
    L = R / 'link_run'
    A, T = L / 'A', L / 'T'
    mk(A / 'twitter' / 'bob' / '1.jpg', b'ONLY')
    mk(A / 'twitter' / 'bob' / '.notes', b'N')
    T.mkdir(parents=True)
    os.symlink(A / 'twitter', T / 'twitter')
    real_ct = cons.Plan.check_tdir
    cons.Plan.check_tdir = lambda self, tdir, deep: None
    try:
        done, _p = go('run', [(A, 'A')], T, mode='move')
    finally:
        cons.Plan.check_tdir = real_ct
    check('1 실행의 막이 — 같은 파일(inode)이면 휴지통으로 보내지 않고 받은 곳에 둔다',
          (A / 'twitter' / 'bob' / '1.jpg').read_bytes() == b'ONLY' and (A / 'twitter' / 'bob' / '.notes').exists()
          and not trashed() and done['counts']['trashed'] == 0 and done['counts']['kept_source'] >= 2, (done['counts'], trashed()))
    check('1 same_file — 링크 · 하드 링크는 같은 파일, 다른 파일은 아님',
          cons.same_file(str(T / 'twitter' / 'bob' / '1.jpg'), str(A / 'twitter' / 'bob' / '1.jpg'))
          and not cons.same_file(str(A / 'twitter' / 'bob' / '1.jpg'), str(A / 'twitter' / 'bob' / '.notes')))

    # ── 2. 복사의 되돌리기 — 받은 곳 원본이 없어졌으면 사본을 지우지 않는다(지울 때도 휴지통으로)
    U = R / 'undo_copy'
    A, T = U / 'A', U / 'T'
    mk(A / 'twitter' / 'alice' / '1.jpg', b'PHOTO')
    mk(A / 'twitter' / 'alice' / '2.jpg', b'PHOTO2')
    done, _p = go('run', [(A, 'A')], T)
    shutil.rmtree(A / 'twitter' / 'alice')          # 합친 뒤 받은 곳을 지웠다
    mk(A / 'twitter' / 'alice' / '2.jpg', b'PHOTO2')  # 하나는 그대로 있다
    done, _p = go('undo', [], T)
    check('2 받은 곳 원본이 없어진 사본은 되돌리기가 두고 알린다',
          (T / 'twitter' / 'alice' / '1.jpg').read_bytes() == b'PHOTO' and done['counts']['conflicts'] == 1 and not done['ok'], done)
    check('2 원본이 그대로인 사본은 치우되 휴지통으로(지우지 않음)', not (T / 'twitter' / 'alice' / '2.jpg').exists()
          and '2.jpg' in trashed() and done['counts']['removed'] == 1, (trashed(), done['counts']))
    mk(A / 'twitter' / 'alice' / '3.jpg', b'ORIG')
    done, _p = go('run', [(A, 'A')], T)
    (A / 'twitter' / 'alice' / '3.jpg').write_bytes(b'EDITED')
    done, _p = go('undo', [], T)
    check('2 받은 곳 원본이 바뀐 사본도 두고 알린다', (T / 'twitter' / 'alice' / '3.jpg').read_bytes() == b'ORIG' and done['counts']['conflicts'] >= 1, done)
    # 모든 unlink 살펴보기 — 되돌리기는 무엇이 쓰인 잠금 파일을 지우지 않고, 이어 하기는 기록이 가리키는 '.cons-' 임시 파일이라도
    #   모을 곳 밖이면 지우지 않는다(기록이 망가지거나 손댄 경우)
    K = R / 'unlink_audit'
    A, T = K / 'A', K / 'T'
    mk(A / 'asked' / 'q' / '1.txt', b'Q1')
    d1, _p = go('run', [(A, 'A')], T)
    lockp = T / 'asked' / cons.LOCK_NAME
    lockp.write_bytes(b'someone wrote here')
    d2, _p = go('undo', [], T, runId=d1['runId'])
    check('2 되돌리기 — 이 판이 만든 잠금 파일이라도 무엇이 쓰였으면 지우지 않는다', d2['ok'] and lockp.read_bytes() == b'someone wrote here'
          and not (T / 'asked' / 'q' / '1.txt').exists(), (d2, files(T)))
    outside = mk(K / 'elsewhere' / '.cons-victim.part', b'NOT OURS')
    mk(A / 'asked' / 'q' / '2.txt', b'Q2')
    jp = T / cons.WORK_DIR / '20261211_000000_feed01.jsonl'
    jp.parent.mkdir(parents=True, exist_ok=True)
    jp.write_text(json.dumps({'op': 'run', 'state': 'start', 'run': jp.stem, 't': 1.0,
                              'cfg': {'sources': [{'path': str(A), 'label': 'A'}], 'target': str(T), 'platforms': ['asked'], 'mode': 'copy'}}) + '\n'
                  + json.dumps({'seq': 1, 'op': 'copy', 'state': 'start', 'src': str(A / 'asked' / 'q' / '2.txt'),
                                'dst': str(T / 'asked' / 'q' / '2.txt'), 'hash': 'x', 'tmp': str(outside)}) + '\n', encoding='utf-8')
    d3, _p = go('resume', [], T, runId=jp.stem)
    check('2 이어 하기 — 모을 곳 밖의 임시 이름 파일은 지우지 않는다 · 나머지는 마저 한다', outside.read_bytes() == b'NOT OURS'
          and d3['ok'] and (T / 'asked' / 'q' / '2.txt').read_bytes() == b'Q2', (d3, outside.exists()))
    if XL:
        X = R / 'undo_merge'
        wb_write(X / 'A' / 'tumblr' / 'b' / 'b.xlsx', ['ID', 'text'], [['2', 'two']])
        wb_write(X / 'T' / 'tumblr' / 'b' / 'b.xlsx', ['ID', 'text'], [['1', 'one']])
        done, _p = go('run', [(X / 'A', 'A')], X / 'T')
        os.unlink(X / 'A' / 'tumblr' / 'b' / 'b.xlsx')
        done, _p = go('undo', [], X / 'T')
        ids = sorted(r[0][0] for r in wb_rows(X / 'T' / 'tumblr' / 'b' / 'b.xlsx'))
        check('2 받은 곳 장부가 없어지면 합친 장부를 되돌리지 않는다(그 줄의 유일한 사본)', ids == ['1', '2'] and done['counts']['conflicts'] == 1, (ids, done))

    # ── 3+4. 장부 — 받은 곳에만 있는 칸 · 다른 시트 · ID 없는 줄
    if XL:
        X = R / 'xl_cols'
        wb_write(X / 'A' / 'tumblr' / 'bob' / 'bob.xlsx', ['id', 'text', 'note'], [['1', 'a', 'SRC NOTE'], ['2', 'b', 'KEEP ME']])
        wb_write(X / 'T' / 'tumblr' / 'bob' / 'bob.xlsx', ['id', 'text'], [['1', 'a']])
        done, _p = go('run', [(X / 'A', 'A')], X / 'T', mode='move')
        wb = openpyxl.load_workbook(X / 'T' / 'tumblr' / 'bob' / 'bob.xlsx')
        rows = [[c.value for c in r] for r in wb.active.iter_rows()]
        check('3 받은 곳에만 있는 칸(note)은 모을 곳 머리 끝에 붙이고 값을 옮긴다', rows == [['id', 'text', 'note'], ['1', 'a', 'SRC NOTE'], ['2', 'b', 'KEEP ME']], rows)
        check('3 모두 담았으면 옮기기는 받은 곳 장부를 휴지통으로', done['ok'] and 'bob.xlsx' in trashed()
              and not (X / 'A' / 'tumblr' / 'bob' / 'bob.xlsx').exists(), (done['counts'], trashed()))
        # 트위터 — r56 전의 30칸 장부에 38칸 장부를 합친다(칸 번호로 읽으므로 tweetColumns 자리에)
        old, new = list(cons.TWEET_COLUMNS[:30]), list(cons.TWEET_COLUMNS)

        def trow(i, extra=None):
            r = {c: '' for c in new}
            r.update(id=str(i), tweet_url='u%d' % i, text='t%d' % i, created_at='2025/11/0%d 00:00' % i)
            r.update(extra or {})
            return r
        X = R / 'xl_tw'
        wb_write(X / 'T' / 'twitter' / 'al' / 'al_complete.xlsx', old, [[trow(1)[c] for c in old]])
        wb_write(X / 'A' / 'twitter' / 'al' / 'al_complete.xlsx', new,
                 [[trow(2, {'alt_text': 'ALT2', 'article_text': 'ARTICLE2'})[c] for c in new],
                  [trow(1, {'alt_text': 'ALT1'})[c] for c in new]])
        done, _p = go('run', [(X / 'A', 'A')], X / 'T', mode='move')
        wb = openpyxl.load_workbook(X / 'T' / 'twitter' / 'al' / 'al_complete.xlsx')
        ws = wb.active
        hdr = [c.value for c in ws[1]]
        byid = {str(r[0]): r for r in ws.iter_rows(min_row=2, values_only=True)}
        check('4 트위터 30칸 장부 — 새 칸 8개를 tweetColumns 차례로 붙이고 ALT · ARTICLE 값을 담는다',
              hdr == new and byid['2'][new.index('alt_text')] == 'ALT2' and byid['2'][new.index('article_text')] == 'ARTICLE2'
              and byid['1'][new.index('alt_text')] == 'ALT1', (hdr[28:], byid.get('2')))
        check('4 모두 담겼으니 받은 곳 장부는 휴지통으로', 'al_complete.xlsx' in trashed() and done['counts']['kept_source'] == 0, done['counts'])
        # 트위터 — 칸 차례가 수집기와 다른 장부에는 칸을 붙이지 않는다 → 받은 곳 장부를 두고 옆에도
        X = R / 'xl_tw_odd'
        odd = ['id', 'text', 'tweet_url', 'created_at', 'bookmark_count']
        wb_write(X / 'T' / 'twitter' / 'q' / 'q_complete.xlsx', odd, [['1', 't', 'u', '2025/11/01 00:00', '0']])
        wb_write(X / 'A' / 'twitter' / 'q' / 'q_complete.xlsx', odd + ['alt_text'], [['2', 't2', 'u2', '2025/11/02 00:00', '0', 'ALT']])
        done, _p = go('run', [(X / 'A', 'A')], X / 'T', mode='move')
        check('4 칸을 붙이지 못하면 받은 곳 장부는 그대로 · 모을 곳 옆에 (from A)', (X / 'A' / 'twitter' / 'q' / 'q_complete.xlsx').exists()
              and (X / 'T' / 'twitter' / 'q' / 'q_complete (from A).xlsx').exists() and done['counts']['kept_source'] == 1
              and 'q_complete.xlsx' not in trashed(), (done['counts'], files(X / 'T')))
        # 다른 시트 · ID 없는 줄
        for name, build_src, why in (('sheet', 'sheet', '다른 시트'), ('nokey', 'nokey', 'ID 가 빈 줄')):
            X = R / ('xl_' + name)
            src = X / 'A' / 'tumblr' / 'c' / 'c.xlsx'
            wb_write(X / 'T' / 'tumblr' / 'c' / 'c.xlsx', ['ID', 'text'], [['1', 'one']])
            wb_write(src, ['ID', 'text'], [['2', 'two']] + ([['', 'NO KEY ROW']] if build_src == 'nokey' else []))
            if build_src == 'sheet':
                wb = openpyxl.load_workbook(src)
                wb.create_sheet('media').append(['m9', 'media row'])
                wb.save(src)
            EVENTS.clear()
            done, _p = go('run', [(X / 'A', 'A')], X / 'T', mode='move')
            ids = sorted(r[0][0] for r in wb_rows(X / 'T' / 'tumblr' / 'c' / 'c.xlsx'))
            ev = [e for e in EVENTS if e['ev'] == 'xlsx' and e.get('kept_as')]
            check('3 %s — 합칠 수 있는 줄은 합치고, 받은 곳 장부는 휴지통으로 보내지 않고 옆에도 둔다(까닭 알림)' % why,
                  ids == ['1', '2'] and src.exists() and 'c.xlsx' not in trashed()
                  and (X / 'T' / 'tumblr' / 'c' / 'c (from A).xlsx').read_bytes() == src.read_bytes()
                  and ev and why in ev[0].get('why', ''), (ids, done['counts'], [e.get('why') for e in ev]))
        X = R / 'xl_cov'
        wb_write(X / 's.xlsx', ['id', 'text', 'x'], [['1', 'a', 'X1']])
        wb_write(X / 't.xlsx', ['id', 'text'], [['1', 'a']])
        gaps = cons.coverage(str(X / 's.xlsx'), str(X / 't.xlsx'), {'sheet': 'Sheet', 'hrow': 1, 'kcols': [0]})
        check('3 coverage — 담기지 않은 칸을 찾는다', gaps and 'x' in gaps[0], gaps)

    # ── 5. 'start' — 기록을 만든 바로 뒤에 runId 를 알린다 · runId 없이 이어 하기 · 되돌리기는 가장 새 판을 고른다
    S = R / 'start'
    A, T = S / 'A', S / 'T'
    mk(A / 'instagram' / 'u' / 'a.jpg', b'RUN-A')
    done_a, _p = go('run', [(A, 'A')], T)
    st = [e for e in EVENTS if e['ev'] == 'start']
    check("5 'start' 가 'done' 보다 먼저 · 같은 runId · 그 기록이 있다", st and EVENTS.index(st[0]) < EVENTS.index(next(e for e in EVENTS if e['ev'] == 'done'))
          and st[0]['runId'] == done_a['runId'] and st[0]['cmd'] == 'run' and (T / cons.WORK_DIR / (done_a['runId'] + '.jsonl')).exists(), st)
    for i in range(4):
        mk(A / 'instagram' / 'u' / ('b%d.jpg' % i), b'RUN-B%d' % i)
    real_run_op = cons.Runner.run_op
    n = []

    def kill_after(self, op):   # 앱이 끝나며 도우미를 내린 것처럼 — 'done' 없이 끊긴다
        real_run_op(self, op)
        n.append(1)
        if len(n) == 2:
            raise KeyboardInterrupt
    cons.Runner.run_op = kill_after
    EVENTS.clear()
    try:
        cons.handle(dict(cmd='run', target=str(T), sources=[{'path': str(A), 'label': 'A'}]))
    except KeyboardInterrupt:
        pass
    finally:
        cons.Runner.run_op = real_run_op
    st_b = [e for e in EVENTS if e['ev'] == 'start']
    check("5 끊긴 판도 'start' 로 runId 를 알렸다('done' 없음)", st_b and not any(e['ev'] == 'done' for e in EVENTS), EVENTS[-3:])
    done, _p = go('undo', [], T)
    check('5 runId 없이 되돌리기 — 끊긴 판(B)을 되돌리고 앞 판(A)의 사본은 둔다', st_b and done.get('runId') == st_b[0]['runId']
          and (T / 'instagram' / 'u' / 'a.jpg').exists() and not list((T / 'instagram' / 'u').glob('b*.jpg')), (done, files(T)))

    # ── 6. 한 일이 없는 판 — runId 를 돌려주지 않는다(지운 기록) · 앞 판의 되돌리기가 그대로 된다
    E = R / 'empty'
    mk(E / 'A' / 'fanbox' / 'c' / '1.jpg', b'E1')
    d1, _p = go('run', [(E / 'A', 'A')], E / 'T')
    d2, _p = go('run', [(E / 'A', 'A')], E / 'T')
    check('6 다시 돌림(한 일 없음) — empty · runId 없음 · 기록 하나', d2.get('empty') is True and 'runId' not in d2
          and len(cons.journals(E / 'T')) == 1, d2)
    d3, _p = go('undo', [], E / 'T', runId=d1['runId'])
    check('6 앞 판의 runId 로 되돌리기가 된다', d3['ok'] and not (E / 'T' / 'fanbox' / 'c' / '1.jpg').exists(), d3)

    # ── 7. 플랫폼을 하나도 고르지 않음 — '모두' 가 아니라 거절. 칸이 없을 때만 모두
    P = R / 'plats'
    mk(P / 'A' / 'twitter' / 'a' / '1.jpg', b'1')
    mk(P / 'A' / 'pixiv' / 'p' / '1.jpg', b'2')
    d, plan = go('plan', [(P / 'A', 'A')], P / 'T', platforms=[], mode='move')
    check("7 빈 플랫폼 목록은 거절(모두가 아님)", not d['ok'] and d.get('why') == cons.NO_PLATFORM and plan['totals']['new'] == 0, d)
    d, _p = go('run', [(P / 'A', 'A')], P / 'T', platforms=[], mode='move')
    check('7 빈 목록으로 실행도 거절 · 아무것도 옮기지 않는다', not d['ok'] and d.get('why') == cons.NO_PLATFORM
          and (P / 'A' / 'twitter' / 'a' / '1.jpg').exists() and not (P / 'T').exists(), d)
    d, _p = go('plan', [(P / 'A', 'A')], P / 'T', platforms=['nothing'])
    check('7 모르는 이름뿐인 목록도 거절', not d['ok'] and d.get('why') == cons.NO_PLATFORM, d)
    d, plan = go('plan', [(P / 'A', 'A')], P / 'T')
    check("7 칸이 아예 없을 때(손으로 부름)만 모든 플랫폼", d['ok'] and set(plan['platforms']) == {'twitter', 'pixiv'}, plan['platforms'])

    # ── 8. 숨은 파일 · 표시 — 다르면 휴지통으로 보내지 않는다
    H = R / 'hidden'
    A, T = H / 'A', H / 'T'
    al, tl = A / 'twitter' / 'alice', T / 'twitter' / 'alice'
    mk(al / '.notes', b'SOURCE NOTES')
    mk(tl / '.notes', b'TARGET NOTES')
    mk(al / '.same', b'SAME')
    mk(tl / '.same', b'SAME')
    mk(al / '.hanishiki_walk_tw_a.json', b'{"top":"A"}')
    mk(tl / '.hanishiki_walk_tw_a.json', b'{"top":"T"}')
    mk(al / '.hanishiki_floor_b.json', b'{"f":1}')
    mk(tl / '.hanishiki_floor_b.json', b'{"f":1}')
    mk(al / '.hanishiki_media_retry_a.json', json.dumps({'1': {}, '2': {}}).encode())
    mk(tl / '.hanishiki_media_retry_a.json', json.dumps({'1': {'tries': 3}}).encode())
    mk(al / '.hanishiki_media_retry_bad.json', json.dumps({'1': {}}).encode())
    mk(tl / '.hanishiki_media_retry_bad.json', json.dumps([1, 2]).encode())   # 꼴이 달라 합치지 못함
    before_t = {p.name: p.read_bytes() for p in tl.iterdir()}
    done, _p = go('run', [(A, 'A')], T, mode='move')
    left = sorted(p.name for p in al.iterdir())
    check('8 다른 숨은 파일 · 다른 걸음 표시 · 합치지 못한 장부는 받은 곳에 그대로(휴지통 아님)',
          left == ['.hanishiki_media_retry_bad.json', '.hanishiki_walk_tw_a.json', '.notes']
          and not {'.notes', '.hanishiki_walk_tw_a.json', '.hanishiki_media_retry_bad.json'} & set(trashed()), (left, trashed()))
    check('8 모을 곳의 숨은 파일 · 표시는 그대로', (tl / '.notes').read_bytes() == before_t['.notes']
          and (tl / '.hanishiki_walk_tw_a.json').read_bytes() == before_t['.hanishiki_walk_tw_a.json'])
    check('8 같은 바이트(.same · 같은 floor)와 모두 합친 다시 받을 목록만 휴지통으로',
          {'.same', '.hanishiki_floor_b.json', '.hanishiki_media_retry_a.json'} <= set(trashed())
          and set(json.loads((tl / '.hanishiki_media_retry_a.json').read_text())) == {'1', '2'}, trashed())
    check('8 받은 곳에 둔 것을 센다(kept_source 3)', done['counts']['kept_source'] == 3, done['counts'])
    check('8 union_covers — 빠진 ID 가 있으면 아니다', not cons.union_covers('union_json', str(al / '.hanishiki_media_retry_bad.json'),
                                                                       str(tl / '.hanishiki_media_retry_bad.json')))
    shutil.rmtree(R, ignore_errors=True)


def _rewrite_member(p: Path, member: str, fn) -> None:
    """xlsx(zip) 안의 한 파일을 fn(bytes) → bytes 로 바꿔 다시 싼다(zip 자체는 멀쩡)."""
    import zipfile
    items = []
    with zipfile.ZipFile(p) as z:
        for info in z.infolist():
            items.append((info, z.read(info.filename)))
    with zipfile.ZipFile(p, 'w', zipfile.ZIP_DEFLATED) as z:
        for info, data in items:
            z.writestr(info.filename, fn(data) if info.filename == member else data)


def _flip_deflate(p: Path, member: str) -> None:
    """zip 안 한 파일의 압축된 바이트를 2/3 자리에서 40바이트 뒤집는다 — 앞 다섯 줄은 읽히고 뒤에서 zlib.error · CRC 가 난다."""
    import struct
    import zipfile
    with zipfile.ZipFile(p) as z:
        info = z.getinfo(member)
    raw = bytearray(p.read_bytes())
    off = info.header_offset
    n, m = struct.unpack('<HH', raw[off + 26:off + 30])
    start = off + 30 + n + m
    at = start + info.compress_size * 2 // 3
    for i in range(at, at + 40):
        raw[i] ^= 0xA5
    p.write_bytes(bytes(raw))


def regressions2(check, work: Path) -> None:
    """검토 2회차(2026-12-11)의 도우미 쪽 — 깨진 장부 · 항목/값 시트 · 실행의 'same' · 같은 이름의 칸."""
    R = work / 'regr2'
    shutil.rmtree(R, ignore_errors=True)
    rtrash = trash_in(R)
    cons.trash_dir_for = lambda p: str(rtrash)

    def trashed():
        return sorted(os.listdir(rtrash)) if rtrash.exists() else []

    def done_ev():
        return [e for e in EVENTS if e['ev'] == 'done']

    # ── 1. 뒷부분이 깨진 받은 곳 장부 — 판이 죽지 않고(옆에 두고 받은 곳 것은 그대로) 뒤의 파일도 마저 한다
    big = [[str(i), 'text %d' % i] for i in range(1, 3001)]
    for how in ('xml', 'deflate'):
        for mode in ('copy', 'move'):
            X = R / ('corrupt_%s_%s' % (how, mode))
            A, T = X / 'A', X / 'T'
            src = wb_write(A / 'tumblr' / 'blog' / 'blog.xlsx', ['ID', 'text'], big)
            if how == 'xml':
                _rewrite_member(src, 'xl/worksheets/sheet1.xml',
                                lambda d: d.replace(b'<c r="B2000"', b'<c r="B2000"><bad></c', 1))
            else:
                _flip_deflate(src, 'xl/worksheets/sheet1.xml')
            src_bytes = src.read_bytes()
            wb_write(T / 'tumblr' / 'blog' / 'blog.xlsx', ['ID', 'text'], [['1', 'one']])
            t_bytes = (T / 'tumblr' / 'blog' / 'blog.xlsx').read_bytes()
            mk(A / 'tumblr' / 'zz' / 'z1.jpg', b'Z1')
            mk(A / 'tumblr' / 'zz' / 'z2.jpg', b'Z2')
            check('1 깨진 장부(%s) — 미리 보기는 머리만 보아 합칠 수 있다고 본다(실행에서 걸러야 하는 경우)' % how,
                  cons.xlsx_check(str(src), str(T / 'tumblr' / 'blog' / 'blog.xlsx')) == '')
            try:
                done, _p = go('run', [(A, 'A')], T, mode=mode)
                crashed = ''
            except Exception as ex:   # noqa: BLE001
                done, crashed = {}, '%s: %s' % (type(ex).__name__, ex)
            aside = T / 'tumblr' / 'blog' / 'blog (from A).xlsx'
            check('1 깨진 장부(%s · %s) — 판이 죽지 않고 done · 뒤의 파일도 마저 · 받은 곳 장부 그대로 · 옆에 (from A) · 모을 곳 장부 그대로' % (how, mode),
                  not crashed and len(done_ev()) == 1 and (T / 'tumblr' / 'zz' / 'z1.jpg').exists() and (T / 'tumblr' / 'zz' / 'z2.jpg').exists()
                  and src.read_bytes() == src_bytes and aside.read_bytes() == src_bytes
                  and (T / 'tumblr' / 'blog' / 'blog.xlsx').read_bytes() == t_bytes and 'blog.xlsx' not in trashed(),
                  (crashed, done.get('counts'), files(T)))
            ev = [e for e in EVENTS if e['ev'] == 'xlsx' and e.get('kept_as')]
            check('1 깨진 장부(%s · %s) — 까닭을 알린다(끝까지 읽지 못함)' % (how, mode),
                  ev and '끝까지 읽지 못했습니다' in ev[0].get('why', ''), [e.get('why') for e in ev])
    # 이어 하기 — 멈춘 판의 남은 일에 깨진 장부가 있어도 이어 하기가 죽지 않고 끝낸다(예전엔 같은 파일에서 늘 다시 죽었다)
    for mode in ('copy', 'move'):
        X = R / ('corrupt_resume_' + mode)
        A, T = X / 'A', X / 'T'
        for i in range(3):
            mk(A / 'tumblr' / 'aa' / ('a%d.jpg' % i), b'A%d' % i)
        src = wb_write(A / 'tumblr' / 'zblog' / 'blog.xlsx', ['ID', 'text'], big)
        _flip_deflate(src, 'xl/worksheets/sheet1.xml')
        src_bytes = src.read_bytes()
        wb_write(T / 'tumblr' / 'zblog' / 'blog.xlsx', ['ID', 'text'], [['1', 'one']])
        mk(A / 'tumblr' / 'zz' / 'z1.jpg', b'Z1')
        calls = []
        real_run_op = cons.Runner.run_op

        def stop_after(self, op, _real=real_run_op, _calls=calls):
            _real(self, op)
            _calls.append(op['src'])
            if len(_calls) == 1:
                org.STOP.set()
        cons.Runner.run_op = stop_after
        try:
            d1, _p = go('run', [(A, 'A')], T, mode=mode)
        finally:
            cons.Runner.run_op = real_run_op
            org.STOP.clear()
        pending = not (T / 'tumblr' / 'zblog' / 'blog (from A).xlsx').exists()
        try:
            done, _p = go('resume', [], T)
            crashed = ''
        except Exception as ex:   # noqa: BLE001
            done, crashed = {}, '%s: %s' % (type(ex).__name__, ex)
        check('1 이어 하기(%s) — 남은 일에 깨진 장부가 있어도 죽지 않고 done · 나머지 파일 · 받은 곳 장부 그대로 · 옆에 (from A)' % mode,
              d1.get('stopped') and pending and not crashed and len(done_ev()) == 1 and done.get('cmd') == 'resume'
              and all((T / 'tumblr' / 'aa' / ('a%d.jpg' % i)).exists() for i in range(3)) and (T / 'tumblr' / 'zz' / 'z1.jpg').exists()
              and src.read_bytes() == src_bytes and (T / 'tumblr' / 'zblog' / 'blog (from A).xlsx').read_bytes() == src_bytes,
              (d1.get('stopped'), pending, crashed, done.get('counts'), files(T)))
    # merge_rows 를 바로 불러도 MergeRefused(다른 예외가 아님)
    X = R / 'corrupt_xml_copy'
    try:
        cons.merge_rows(str(X / 'A' / 'tumblr' / 'blog' / 'blog.xlsx'), str(X / 'T' / 'tumblr' / 'blog' / 'blog.xlsx'))
        got = 'no error'
    except cons.MergeRefused:
        got = 'MergeRefused'
    except Exception as ex:   # noqa: BLE001
        got = type(ex).__name__
    check('1 merge_rows — 깨진 받은 곳 장부는 MergeRefused', got == 'MergeRefused', got)
    # 판 안의 어떤 뜻밖의 예외도(일꾼 하나) 판을 죽이지 않는다 — 세고 · 받은 곳 그대로 · 다음 파일로 · 이어 하기도 마저
    X = R / 'catchall'
    A, T = X / 'A', X / 'T'
    wb_write(A / 'pixiv' / '7_complete.xlsx', ['ID', 'Title'], [['2', 'b']])   # 수집기 장부의 자리(작가 폴더의 엑셀은 첨부 — 장부 아님)
    wb_write(T / 'pixiv' / '7_complete.xlsx', ['ID', 'Title'], [['1', 'a']])
    mk(A / 'pixiv' / 'p' / 'x1.jpg', b'X1')
    mk(A / 'pixiv' / 'p' / 'x2.jpg', b'X2')
    real_merge = cons.Runner.merge

    def boom(self, op):
        raise ValueError('뜻밖')
    cons.Runner.merge = boom
    try:
        try:
            done, _p = go('run', [(A, 'A')], T, mode='move')
            crashed = ''
        except Exception as ex:   # noqa: BLE001
            done, crashed = {}, type(ex).__name__
    finally:
        cons.Runner.merge = real_merge
    check('1 판 안의 뜻밖의 예외 — done · 문제 1 · 받은 곳 장부 그대로(휴지통 아님) · 다른 파일은 옮김',
          not crashed and len(done_ev()) == 1 and done['counts']['errors'] == 1 and done['counts']['kept_source'] >= 1
          and (A / 'pixiv' / '7_complete.xlsx').exists() and '7_complete.xlsx' not in trashed()
          and (T / 'pixiv' / 'p' / 'x1.jpg').exists() and (T / 'pixiv' / 'p' / 'x2.jpg').exists(), (crashed, done.get('counts')))
    check('1 뜻밖의 예외는 error 로그', any('처리하지 못해' in m and 'ValueError' in m for m in logs('error')), logs('error'))
    real_build = cons.build_plan
    cons.build_plan = lambda cfg: (_ for _ in ()).throw(RuntimeError('계획 실패'))
    try:
        try:
            done, _p = go('run', [(A, 'A')], T)
            crashed = ''
        except Exception as ex:   # noqa: BLE001
            done, crashed = {}, type(ex).__name__
    finally:
        cons.build_plan = real_build
    check("1 handle — 어떤 예외에도 'done'(ok=False · failed)", not crashed and len(done_ev()) == 1 and done.get('ok') is False
          and done.get('failed') and 'RuntimeError' in done.get('why', ''), (crashed, done))

    # ── 2. 항목/값 시트(프로필) — 자료 줄을 머리로 잡지 않는다 · 줄로 합치지 않고 옆에 · 휴지통 아님
    def kv_write(p, hdr, rows):
        return wb_write(p, hdr, rows, 'd97757')
    X = R / 'kv'
    A, T = X / 'A', X / 'T'
    tprof = kv_write(T / 'twitter' / 'al' / 'profiles' / 'target' / 'al' / 'al_profile.xlsx', ['Field', 'Value'],
                     [['ID', '111'], ['Bio', 'old bio'], ['Followers', '100']])
    sprof = kv_write(A / 'twitter' / 'al' / 'profiles' / 'target' / 'al' / 'al_profile.xlsx', ['Field', 'Value'],
                     [['ID', '111'], ['Bio', 'NEW bio'], ['Followers', '150'], ['Birthday', '1/1']])
    sprof2 = kv_write(A / 'twitter' / 'al' / 'profiles' / 'target' / 'al2' / 'al2_profile.xlsx', ['Field', 'Value'],
                      [['ID', '222'], ['Bio', 'x']])
    kv_write(T / 'twitter' / 'al' / 'profiles' / 'target' / 'al2' / 'al2_profile.xlsx', ['Field', 'Value'], [['ID', '111'], ['Bio', 'y']])
    tbs = kv_write(T / 'bluesky' / 'bo' / 'excel' / 'bo_profile.xlsx', ['Item', 'Value'],
                   [['Handle', 'bo'], ['Display Name', 'B'], ['Description', 'old'], ['DID', 'did:plc:x'], ['Followers', '1']])
    sbs = kv_write(A / 'bluesky' / 'bo' / 'excel' / 'bo_profile.xlsx', ['Item', 'Value'],
                   [['Handle', 'bo'], ['Display Name', 'B'], ['Description', 'new'], ['DID', 'did:plc:x'], ['Followers', '9']])
    same_kv = kv_write(A / 'twitter' / 'al' / 'same_profile.xlsx', ['Field', 'Value'], [['ID', '5']])
    shutil.copy2(same_kv, T / 'twitter' / 'al' / 'same_profile.xlsx')
    before_t = {str(p): p.read_bytes() for p in (tprof, tbs)}
    sb = {str(p): p.read_bytes() for p in (sprof, sprof2, sbs)}
    wb = openpyxl.load_workbook(sprof, read_only=True)
    check('2 find_table — 항목/값 시트의 자료 줄(ID, 111)을 머리로 잡지 않는다', cons.find_table(wb) is None)
    wb.close()
    why = cons.xlsx_check(str(sprof), str(tprof))
    check('2 xlsx_check — 항목/값 꼴이라 합치지 않는다고 미리 알린다', '항목/값' in why, why)
    done, plan = go('run', [(A, 'A')], T, mode='move')
    tdir = T / 'twitter' / 'al' / 'profiles' / 'target'
    # ★ 13회차 — 트위터 profiles/… 의 프로필 · 블루스카이의 uri 칸 없는 엑셀은 '그때의 명단'(보통 파일): 모을 곳 그대로 · 받은 곳 것은 (2) 로
    #   옮긴다(휴지통 아님 · 같은 바이트). 장부 자리의 항목/값 시트(트위터 <대상>/*.xlsx)는 예전처럼 옆에 (from A) · 받은 곳 그대로
    check('2 트위터 프로필(Field/Value · 같은 ID) — 모을 곳 그대로 · 받은 곳 것은 (2) 로 새 스냅숏(그때의 명단 · 13회차)',
          tprof.read_bytes() == before_t[str(tprof)] and not sprof.exists()
          and (tdir / 'al' / 'al_profile (2).xlsx').read_bytes() == sb[str(sprof)], (done['counts'], files(T)))
    check('2 다른 ID 의 프로필도 칸을 늘리지 않고 (2) 로', not sprof2.exists()
          and (tdir / 'al2' / 'al2_profile (2).xlsx').read_bytes() == sb[str(sprof2)]
          and [c.value for c in openpyxl.load_workbook(tdir / 'al2' / 'al2_profile.xlsx').active[2]] == ['ID', '111'])
    check('2 블루스카이 Item/Value(DID 가 5번 줄 · uri 칸 없음) — 모을 곳 그대로 · 받은 곳 것은 (2)', tbs.read_bytes() == before_t[str(tbs)]
          and not sbs.exists() and (T / 'bluesky' / 'bo' / 'excel' / 'bo_profile (2).xlsx').read_bytes() == sb[str(sbs)])
    check('2 프로필은 휴지통으로 보내지 않는다(같은 바이트만 같음으로)', not {'al_profile.xlsx', 'al2_profile.xlsx', 'bo_profile.xlsx'} & set(trashed())
          and 'same_profile.xlsx' in trashed() and done['counts']['conflict'] >= 3, (trashed(), done['counts']))
    # 장부 자리(트위터 <대상>/*.xlsx)의 항목/값 시트 — 줄로 합치지 않고 옆에 · 받은 곳 그대로
    X = R / 'kv2'
    A, T = X / 'A', X / 'T'
    tk = kv_write(T / 'twitter' / 'al' / 'al_info.xlsx', ['Field', 'Value'], [['ID', '111'], ['Bio', 'old']])
    sk = kv_write(A / 'twitter' / 'al' / 'al_info.xlsx', ['Field', 'Value'], [['ID', '111'], ['Bio', 'new']])
    bk, bsk = tk.read_bytes(), sk.read_bytes()
    done, plan = go('run', [(A, 'A')], T, mode='move')
    check('2 장부 자리의 항목/값 시트 — 모을 곳 그대로 · 받은 곳 그대로 · 옆에 (from A) · 휴지통 아님',
          tk.read_bytes() == bk and sk.read_bytes() == bsk and (T / 'twitter' / 'al' / 'al_info (from A).xlsx').read_bytes() == bsk
          and 'al_info.xlsx' not in trashed() and done['counts']['kept_source'] >= 1, (done['counts'], files(T)))
    # 머리가 1번 줄이 아니어도(맨 위가 빈 줄) 처음으로 값이 있는 줄이면 머리
    X = R / 'firstrow'
    p = X / 'f.xlsx'
    X.mkdir(parents=True, exist_ok=True)
    wbx = openpyxl.Workbook()
    wbx.active.append([])
    wbx.active.append(['ID', 'text'])
    wbx.active.append(['1', 'a'])
    wbx.save(p)
    wb = openpyxl.load_workbook(p, read_only=True)
    t = cons.find_table(wb)
    wb.close()
    check('2 find_table — 처음으로 값이 있는 줄(빈 줄 다음)은 머리로', t is not None and t[1] == 2 and t[4] == ('id',), t and t[1:])
    wb = openpyxl.load_workbook(wb_write(X / 'g.xlsx', ['note', 'memo'], [['ID', 'x'], ['1', 'y']]), read_only=True)
    check('2 find_table — 첫 줄이 머리가 아니면 아래 줄의 ID 를 머리로 잡지 않는다', cons.find_table(wb) is None)
    wb.close()

    # ── 6. 실행의 'same' — 이 판이 센 것(복사도 센다)
    X = R / 'same_count'
    mk(X / 'A' / 'asked' / 'q' / '1.txt', b'S1')
    mk(X / 'A' / 'asked' / 'q' / '2.txt', b'S2')
    mk(X / 'A' / 'asked' / 'q' / '3.txt', b'NEW')
    mk(X / 'T' / 'asked' / 'q' / '1.txt', b'S1')
    mk(X / 'T' / 'asked' / 'q' / '2.txt', b'S2')
    done, plan = go('run', [(X / 'A', 'A')], X / 'T')
    st = [e for e in EVENTS if e['ev'] == 'start']
    check("6 복사 판의 counts.same 은 이 판이 센 같은 파일 수(2) · 새로 1", done['counts']['same'] == 2 and done['counts']['placed'] == 1, done['counts'])
    check("3 'start' · 'done' 에 이 판의 받은 곳 · 플랫폼 · 홈(저장 경로 바꾸기가 쓴다)",
          st and st[0].get('sources') == [str(X / 'A')] and 'asked' in st[0].get('platforms', []) and st[0].get('home')
          and done.get('sources') == [str(X / 'A')] and plan.get('sources') == [str(X / 'A')] and plan.get('home'), (st, done.get('sources')))

    # ── 7. 같은 이름의 칸 — 줄을 합치지 않고 받은 곳 장부를 둔다(옆에 (from A))
    for name, thdr, trow, shdr, srow in (
            ('both', ['ID', 'Tag', 'Tag'], ['1', 'x', 'y'], ['ID', 'Tag', 'Tag'], ['2', 'first', 'second']),
            ('src', ['ID', 'Title', 'Tag'], ['1', 'T1', 't'], ['ID', 'Title', 'Tag', 'tag '], ['2', 'T2', 'first-tag', 'second-tag'])):
        X = R / ('dup_' + name)
        s = wb_write(X / 'A' / 'pixiv' / '9_complete.xlsx', shdr, [srow])
        t = wb_write(X / 'T' / 'pixiv' / '9_complete.xlsx', thdr, [trow])
        sbytes, tbytes = s.read_bytes(), t.read_bytes()
        try:
            cons.merge_rows(str(s), str(t))
            got = 'merged'
        except cons.MergeRefused as ex:
            got = str(ex)
        check('7 같은 이름의 칸(%s) — merge_rows 가 거절' % name, '같은 이름' in got, got)
        done, _p = go('run', [(X / 'A', 'A')], X / 'T', mode='move')
        check('7 같은 이름의 칸(%s) — 옮기기여도 받은 곳 장부 그대로 · 모을 곳 그대로 · 옆에 (from A) · 휴지통 아님' % name,
              s.exists() and s.read_bytes() == sbytes and t.read_bytes() == tbytes
              and (X / 'T' / 'pixiv' / '9_complete (from A).xlsx').read_bytes() == sbytes
              and done['counts']['trashed'] == 0 and done['counts']['kept_source'] == 1, done['counts'])
    X = R / 'dup_cov'
    wb_write(X / 's.xlsx', ['id', 'Tag', 'Tag'], [['1', 'first', 'second']])
    wb_write(X / 't.xlsx', ['id', 'Tag', 'Tag'], [['1', 'second', 'x']])
    gaps = cons.coverage(str(X / 's.xlsx'), str(X / 't.xlsx'), {'sheet': 'Sheet', 'hrow': 1, 'kcols': [0]})
    check('7 coverage — 같은 이름의 칸이 있으면 담겼다고 하지 않는다', gaps and '같은 이름' in gaps[0], gaps)
    shutil.rmtree(R, ignore_errors=True)


def _set_dimension(p: Path, ref: str) -> None:
    """시트 XML 의 <dimension ref="…"/> 를 ref 로 — 다른 프로그램이 크기를 모자라게 적은 장부(QXlsx 는 바르게 쓴다)."""
    import re as _re
    _rewrite_member(p, 'xl/worksheets/sheet1.xml',
                    lambda d: _re.sub(rb'<dimension ref="[^"]*"/>', b'<dimension ref="' + ref.encode() + b'"/>', d))


def _known_walk(ids_newest_first, known, n) -> list:
    """TwitterCollector KnownRun::see 흉내 — n 개 잇따라 아는 ID 면 멈춘다(n=0: 끝까지). 받은(새) ID 들."""
    got, run = [], 0
    for i in ids_newest_first:
        if i in known:
            run += 1
            if n and run >= n:
                break
            continue
        run = 0
        got.append(i)
    return got


def regressions3(check, work: Path) -> None:
    """검토 3회차(2026-12-12)의 도우미 쪽 — 걸음 표시 · 되돌리기 멈춤 · 크기를 모자라게 적은 장부."""
    R = work / 'regr3'
    shutil.rmtree(R, ignore_errors=True)
    rtrash = trash_in(R)
    cons.trash_dir_for = lambda p: str(rtrash)
    mark_v = json.dumps({'v': 1, 'full': '2026-12-10T00:00:00', 'at': '2026-12-10T00:00:00'}).encode()

    # ── 1. 장부에 줄을 보태면 그 계정의 '끊김 없이 다 봤다' 표시를 이 판 폴더로(다음 수집이 끝까지 걸어 빈 곳을 채운다)
    X = R / 'marks'
    A, T = X / 'A', X / 'T'
    ta, sa = T / 'twitter' / 'alice', A / 'twitter' / 'alice'
    if XL:
        wb_write(ta / 'alice_likes.xlsx', ['id', 'tweet_url'], [[str(i), 'u%d' % i] for i in range(10, 0, -1)])
        wb_write(sa / 'alice_likes.xlsx', ['id', 'tweet_url'], [[str(i), 'u%d' % i] for i in range(25, 20, -1)])
    else:
        mk(sa / 'media' / 'likes' / 'n.jpg', b'NEWLIKE')
    tmark = mk(ta / '.hanishiki_walk_tw_likes_r2_m1_c0.json', mark_v)
    tfail = mk(ta / '.hanishiki_walkfail_tw_likes_r2_m1_c0.json', b'{"ids":["7"]}')
    # 블루스카이 — 표시는 계정의 excel/ 에
    tb, sb = T / 'bluesky' / 'bob', A / 'bluesky' / 'bob'
    bmark = mk(tb / 'excel' / '.hanishiki_walk_bs_posts_m1.json', mark_v)
    mk(tb / 'media' / 'old.jpg', b'OLD')
    mk(sb / 'media' / 'new.jpg', b'NEW-BS')
    # pixiv — 표시는 플랫폼 폴더에 px_<작가ID>_*. 123 의 작품이 늘면 123 의 표시만(1234 · 다른 작가는 그대로)
    tp = T / 'pixiv'
    p123 = mk(tp / '.hanishiki_walk_px_123_user_g1_c1.json', mark_v)
    p123b = mk(tp / '.hanishiki_walk_px_123_bookmarks_g0_c0.json', mark_v)
    p1234 = mk(tp / '.hanishiki_walk_px_1234_user_g1_c1.json', mark_v)
    p555 = mk(tp / '.hanishiki_walk_px_555_user_g1_c1.json', mark_v)
    mk(tp / '123_Name' / 'illusts' / 'a (1).jpg', b'PX-1')
    mk(A / 'pixiv' / '123_Name' / 'illusts' / 'b (2).jpg', b'PX-2')
    if XL:   # 플랫폼 폴더의 그 작가 장부에 줄이 늘어도 — px_555_*
        wb_write(tp / '555_complete.xlsx', ['ID', 'Title'], [['1', 'a']], '0096FA')
        wb_write(A / 'pixiv' / '555_complete.xlsx', ['ID', 'Title'], [['1', 'a'], ['2', 'b']], '0096FA')
    # 같은 바이트만 있는 계정 · 빈칸만 채운 장부 — 표시는 그대로
    tc, sc = T / 'twitter' / 'carol', A / 'twitter' / 'carol'
    cmark = mk(tc / '.hanishiki_walk_tw_likes_r2_m1_c0.json', mark_v)
    mk(tc / 'media' / 's.jpg', b'SAME')
    mk(sc / 'media' / 's.jpg', b'SAME')
    if XL:
        wb_write(tc / 'carol_likes.xlsx', ['id', 'tweet_url'], [['1', '']])
        wb_write(sc / 'carol_likes.xlsx', ['id', 'tweet_url'], [['1', 'u1']])
    t_before = snap(T)
    done, _p = go('run', [(A, 'A')], T)
    rid = done.get('runId', '')
    park = T / cons.WORK_DIR / rid / cons.MARKS_DIR
    moved = sorted(str(p.relative_to(park)) for p in park.rglob('*') if p.is_file()) if park.exists() else []
    want_moved = sorted(['twitter/alice/.hanishiki_walk_tw_likes_r2_m1_c0.json', 'bluesky/bob/excel/.hanishiki_walk_bs_posts_m1.json',
                         'pixiv/.hanishiki_walk_px_123_user_g1_c1.json', 'pixiv/.hanishiki_walk_px_123_bookmarks_g0_c0.json']
                        + (['pixiv/.hanishiki_walk_px_555_user_g1_c1.json'] if XL else []))
    check('1 줄 · 새 파일을 보탠 계정의 걸음 표시는 이 판 폴더로(트위터 계정 · 블루스카이 excel/ · pixiv 작가 px_<ID>_*)',
          done['ok'] and moved == want_moved and done['counts']['marks'] == len(want_moved), (moved, done['counts']))
    check('1 다른 것은 그대로 — 받지 못한 목록(walkfail) · 다른 작가(px_1234) · 같은 바이트 · 빈칸만 채운 계정의 표시',
          tfail.exists() and p1234.exists() and cmark.exists() and (XL or p555.exists()), (tfail.exists(), p1234.exists(), cmark.exists()))
    check('1 옮긴 표시는 기록에(되돌리기가 돌려놓는다)', not tmark.exists() and not bmark.exists() and not p123.exists() and not p123b.exists()
          and sum(1 for e in cons.read_journal(str(T / cons.WORK_DIR / (rid + '.jsonl')))[1].values()
                  if e.get('op') == 'mark' and e.get('state') == 'done') == len(want_moved))
    if XL:
        known = {str(i) for i in list(range(1, 11)) + list(range(21, 26))}
        before = _known_walk([str(i) for i in range(26, 0, -1)], known, 3)
        after = _known_walk([str(i) for i in range(26, 0, -1)], known, 3 if tmark.exists() else 0)
        check('1 다음 수집(일찍 멈춤 3) — 표시가 남았다면 26 만 받고 21~25 에서 멈춰 11~20 을 놓친다 · 표시가 없으니 끝까지 걸어 채운다',
              before == ['26'] and after == ['26'] + [str(i) for i in range(20, 10, -1)], (before, after))
    done2, _p = go('undo', [], T)
    check('1 되돌리기 — 장부 · 파일과 함께 걸음 표시도 제자리(모을 곳이 처음 그대로)', done2['ok'] and snap(T) == t_before
          and done2['counts']['marks'] == len(want_moved), (done2, sorted(set(snap(T)) ^ set(t_before))))

    # 1b. 되돌리지 못한 것이 남은 계정의 표시는 돌려놓지 않는다(보탠 파일이 남았다 — 표시가 있으면 다시 일찍 멈춘다)
    done, _p = go('run', [(A, 'A')], T)
    rid = done.get('runId', '')
    mk(tb / 'media' / 'new.jpg', b'CHANGED AFTER MERGE')   # 합친 뒤 바뀐 사본 — 되돌리기가 두고 알린다
    done2, _p = go('undo', [], T)
    check('1b 되돌리지 못한 사본이 남은 계정(bluesky/bob)의 표시는 이 판 폴더에 둔다 · 다른 계정 것은 제자리',
          not done2['ok'] and done2['counts']['conflicts'] == 1 and not bmark.exists() and tmark.exists() and p123.exists(),
          (done2['counts'], bmark.exists(), tmark.exists()))
    (tb / 'media' / 'new.jpg').unlink()

    # 1c. 다른 이름으로 받은 수집기 표시가 그 사이 생겼으면(합친 뒤 수집이 끝까지 걸었다) 옛 표시를 덮지 않는다
    mk(A / 'twitter' / 'alice' / 'media' / 'x.jpg', b'X-NEW')
    done, _p = go('run', [(A, 'A')], T)
    rid = done.get('runId', '')
    mk(tmark, b'{"v":1,"full":"NEWER"}')
    done2, _p = go('undo', [], T)
    check('1c 합친 뒤 수집이 새 표시를 적었으면 그것을 둔다(옛 표시로 덮지 않는다)', tmark.read_bytes() == b'{"v":1,"full":"NEWER"}', tmark.read_bytes())

    # ── 2. 되돌리기 중 멈춤 — 'undo done' 을 적지 않고 다시 누르면 이어서. 임시 파일을 남기지 않는다
    for how in ('interrupt', 'top', 'eio'):
        X = R / ('undo_stop_' + how)
        A, T = X / 'A', X / 'T'
        al, tl = A / 'twitter' / 'al', T / 'twitter' / 'al'
        for i in range(3):
            mk(al / 'media' / ('%d.jpg' % i), b'A-%d' % i)
        mk(tl / '2.jpg', b'T-2')
        if XL:
            wb_write(al / 'al.xlsx', ['id', 'text'], [['1', 'one']])
            wb_write(tl / 'al.xlsx', ['id', 'text'], [['2', 'two']])
        t_before, s_before = snap(T), snap(A)
        done, _p = go('run', [(A, 'A')], T)
        check('2 [%s] 합치기 끝' % how, done['ok'], done)
        rid = done['runId']
        jp = T / cons.WORK_DIR / (rid + '.jsonl')
        real_lib, real_clone, real_trash = org._lib, org.clone_or_copy, cons.to_trash
        org._lib = lambda: None   # APFS 가 아닌 곳(exFAT · NAS)처럼 — 1MB 씩 복사하며 STOP 을 본다
        state = {'n': 0}
        if how == 'interrupt':
            def clone_stop(src, tmp):   # 장부 원본을 되돌려 쓰는 중에 중지를 누른 것처럼
                org.STOP.set()
                return real_clone(src, tmp)
            org.clone_or_copy = clone_stop
            if not XL:   # 장부가 없으면 사본을 휴지통으로 보내는 중에
                def trash_stop(p, note=None):
                    state['n'] += 1
                    if state['n'] == 2:
                        org.STOP.set()
                    return real_trash(p, note)
                cons.to_trash = trash_stop
        elif how == 'top':
            org.STOP.set()
        else:
            def trash_eio(p, note=None):
                state['n'] += 1
                if state['n'] == 1:
                    raise OSError(errno.EIO, 'Input/output error', p)
                return real_trash(p, note)
            cons.to_trash = trash_eio
        try:
            d1, _p = go('undo', [], T)
        finally:
            org.STOP.clear()
            org._lib, org.clone_or_copy, cons.to_trash = real_lib, real_clone, real_trash
        metas, ents = cons.read_journal(str(jp))
        last_meta = [m for m in metas if m.get('op') == 'undo'][-1:]
        want_why = cons.UNDO_RETRY % 1 if how == 'eio' else cons.UNDO_STOPPED
        check('2 [%s] 멈춘(못 다 한) 되돌리기 — partial · 까닭 · undo done 을 적지 않음' % how,
              not d1['ok'] and d1.get('partial') and d1.get('why') == want_why and bool(d1.get('stopped')) == (how != 'eio')
              and last_meta and last_meta[0].get('state') == 'partial', (d1, last_meta))
        check('2 [%s] 임시 파일(.cons-undo-*)이 남지 않는다' % how, not temps(T) and not temps(A), temps(T) + temps(A))
        if how != 'top':
            check('2 [%s] 멈추기 전에 되돌린 일은 기록에(undone)' % how, any(e.get('undone') for e in ents.values()),
                  [e for e in ents.values() if e.get('undone')])
        else:
            check('2 [top] 처음부터 멈춤 — 아무것도 바꾸지 않음', snap(T).keys() >= {'twitter/al/media/0.jpg'} and not any(e.get('undone') for e in ents.values()))
        mk(tl / ('.cons-undo-%d.part' % 99999), b'STALE')   # 내린 되돌리기가 남긴 것처럼
        d2, _p = go('resume', [], T)
        check('2 [%s] 반쯤 되돌린 판은 이어 하기가 집지 않는다' % how, not d2['ok'] and '이어 할 합치기가 없습니다' in d2.get('why', ''), d2)
        d2, _p = go('undo', [], T, runId=rid)
        check('2 [%s] 다시 누르면 이어서 되돌린다 — 모을 곳 · 받은 곳이 처음 그대로' % how,
              d2['ok'] and d2.get('runId') == rid and snap(T) == t_before and snap(A) == s_before and not temps(T),
              (d2, sorted(set(snap(T)) ^ set(t_before)), temps(T)))
        check('2 [%s] 이어서 할 때 되돌린 것은 건너뛴다(두 번 세지 않음)' % how,
              d1['counts'].get('removed', 0) + d2['counts'].get('removed', 0) == 3 and d2['counts']['conflicts'] == 0,
              (d1['counts'], d2['counts']))
        d3, _p = go('undo', [], T)
        check('2 [%s] 다 되돌린 판은 다시 되돌리지 않는다' % how, not d3['ok'] and '되돌릴 합치기가 없습니다' in d3.get('why', ''), d3)

    # ── 5. 시트 XML 이 크기를 모자라게 적은 장부 — 끝까지 읽어 합치고, 다 담겼을 때만 옮기기가 받은 곳 장부를 휴지통으로
    if XL:
        for ref in ('A1:E3', 'A1'):
            X = R / ('dim_' + ref.replace(':', '_'))
            A, T = X / 'A', X / 'T'
            hdr = ['id', 'tweet_url', 'text', 'bookmark_count', 'created_at']
            wb_write(T / 'twitter' / 'alice' / 'alice_complete.xlsx', hdr, [['1', 'u1', 't1', '0', '2025/11/01 00:00']])
            s = wb_write(A / 'twitter' / 'alice' / 'alice_complete.xlsx', hdr,
                         [[str(i), 'u%d' % i, 't%d' % i, '0', '2025/11/%02d 00:00' % i] for i in range(2, 8)])
            _set_dimension(s, ref)
            wb = cons.load_ro(openpyxl, str(s))
            n = sum(1 for _r in wb.worksheets[0].iter_rows(values_only=True))
            wb.close()
            check('5 [%s] load_ro — 적힌 크기를 버리고 7줄 모두 읽는다' % ref, n == 7, n)
            check('5 [%s] 미리 보기 검사(xlsx_check)도 머리를 다 읽는다' % ref,
                  cons.xlsx_check(str(s), str(T / 'twitter' / 'alice' / 'alice_complete.xlsx')) == '')
            done, _p = go('run', [(A, 'A')], T, mode='move')
            ids = sorted(int(r[0][0]) for r in wb_rows(T / 'twitter' / 'alice' / 'alice_complete.xlsx'))
            check('5 [%s] 옮기기 — 받은 곳의 줄을 모두 합친 뒤에만 받은 곳 장부를 휴지통으로' % ref,
                  done['ok'] and ids == list(range(1, 8)) and done['counts']['merged_rows'] == 6, (ids, done['counts']))
            # coverage 가 따로 다시 읽어 빠진 줄을 찾는다 — 합치기 전 모을 곳(1 만)과 견주면 6줄이 빠졌다고 한다
            m = X / 'm.xlsx'
            wb_write(m, hdr, [['1', 'u1', 't1', '0', '2025/11/01 00:00']])
            s2 = wb_write(X / 's2.xlsx', hdr, [[str(i), 'u', 't', '0', 'c'] for i in range(2, 8)])
            _set_dimension(s2, ref)
            gaps = cons.coverage(str(s2), str(m), {'sheet': 'Sheet', 'hrow': 1, 'kcols': [0]})
            check('5 [%s] coverage — 적힌 크기 밖의 줄도 빠졌다고 한다' % ref, any('담기지 않은 줄 6개' in g for g in gaps), gaps)
            _set_dimension(m, 'A1')
            # ★ 검토 10회차: 끝까지 읽어 키 · 줄 수는 맞다 — 그래도 적힌 크기가 실제와 다르면 맞지 않는다(QXlsx · 수집기가 그 크기로 읽는다)
            vb = cons.verify_xlsx(str(m), {'sheet': 'Sheet', 'hrow': 1, 'kcols': [0], 'header': [h.lower() for h in hdr],
                                           'keys': {'1'}, 'rows': 1})
            check('5 [%s] verify_xlsx — 저장한 것의 크기가 모자라게 적혀도 끝까지 보고(키 · 줄 수 맞음) 크기가 틀렸다고 한다' % ref,
                  vb.startswith('시트의 크기(dimension)가 실제와 다릅니다'), vb)
    shutil.rmtree(R, ignore_errors=True)


def _kill_on(op_name: str, nth: int = 1):
    """일지에 op_name 의 'done' 을 적으려는 순간 죽인다(앱 종료의 SIGKILL · 전원 흉내) — 파일은 이미 자리에 있다."""
    real_start, real_done = cons.Journal.start, cons.Journal.done
    ops, hits = {}, []

    def start(self, op, **kw):
        seq = real_start(self, op, **kw)
        ops[(id(self), seq)] = op
        return seq

    def done(self, seq, **kw):
        if ops.get((id(self), seq)) == op_name:
            hits.append(seq)
            if len(hits) == nth:
                raise KeyboardInterrupt
        return real_done(self, seq, **kw)

    def undo():
        cons.Journal.start, cons.Journal.done = real_start, real_done
    cons.Journal.start, cons.Journal.done = start, done
    return undo


def _strip_park(target: Path) -> None:
    """옛 판의 일지 흉내 — park 를 적지 않았다."""
    for jp in cons.journals(str(target)):
        lines = []
        for ln in Path(jp).read_text(encoding='utf-8').splitlines():
            try:
                rec = json.loads(ln)
            except ValueError:
                lines.append(ln)
                continue
            rec.pop('park', None)
            lines.append(json.dumps(rec, ensure_ascii=False))
        Path(jp).write_text('\n'.join(lines) + '\n', encoding='utf-8')


def _mac_tmp(name: str) -> Path:
    """맥 디스크의 임시 폴더 — 외장 디스크에 둔 디스크 이미지는 붙지 않는다(macOS 가 권한을 주지 않는다). 다 쓰면 지운다."""
    import tempfile
    return Path(os.path.realpath(tempfile.mkdtemp(prefix='akashi_uc_%s_' % name)))


class _Image:
    """작은 디스크 이미지를 맥의 임시 폴더에 만들어 붙인다 — 진짜 다른 디스크. 만들지 못하면 mnt 가 None. close() 가 떼고 지운다."""

    def __init__(self, name: str, fs: str = 'APFS'):
        import subprocess
        self.sp, self.tmp = subprocess, _mac_tmp(name)
        self.img, self.mnt = self.tmp / (name + '.sparseimage'), self.tmp / name
        try:
            self.sp.run(['hdiutil', 'create', '-quiet', '-size', '48m', '-fs', fs, '-volname', 'akashi_' + name, '-type', 'SPARSE', str(self.img)],
                        check=True, timeout=60, capture_output=True)
            self.mnt.mkdir(exist_ok=True)
            self.attach()
        except (OSError, self.sp.SubprocessError):
            self.close()
            self.mnt = None

    def attach(self) -> None:
        self.sp.run(['hdiutil', 'attach', '-quiet', '-nobrowse', '-noverify', '-mountpoint', str(self.mnt), str(self.img)],
                    check=True, timeout=60, capture_output=True)

    def detach(self) -> None:
        self.sp.run(['hdiutil', 'detach', '-quiet', '-force', str(self.mnt)], timeout=60, capture_output=True)

    def close(self) -> None:
        if self.mnt and os.path.ismount(self.mnt):
            self.detach()
        if not (self.mnt and os.path.ismount(self.mnt)):
            shutil.rmtree(self.tmp, ignore_errors=True)


def _case_insensitive_dir(R: Path):
    """대소문자를 가리지 않는 폴더 — 이 디스크가 그렇지 않으면 맥 디스크의 임시 폴더(맥 기본은 가리지 않는다), 그것도 가리면 작은 APFS
    디스크 이미지. (경로 | None, 치우기). ★ 그 폴더의 휴지통은 그 안의 trash 로 — 휴지통은 같은 디스크여야 한다."""
    def ci(d: Path) -> bool:
        d.mkdir(parents=True, exist_ok=True)
        probe = d / 'CaseProbe'
        probe.mkdir(exist_ok=True)
        try:
            return (d / 'caseprobe').exists()
        finally:
            probe.rmdir()
    if ci(R):
        return R / 'ci_here', lambda: None
    here = cons.trash_dir_for
    tmp = _mac_tmp('ci')
    vol = None
    if not ci(tmp):
        shutil.rmtree(tmp, ignore_errors=True)
        vol = _Image('ci')
        if vol.mnt is None:
            return None, lambda: None
        tmp = vol.mnt
    cons.trash_dir_for = lambda p: str(trash_in(tmp)) if str(p).startswith(str(tmp)) else here(p)

    def clean():
        cons.trash_dir_for = here
        if vol:
            vol.close()
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    return tmp, clean


def _case_checks(check, base: Path) -> None:
    # 큰/작은 글자만 다른 플랫폼 폴더 — 대소문자를 가리지 않는 디스크면 수집기가 쓴 바로 그 폴더(걷는다), 가리는 디스크면 모르는 폴더
    X = base
    mk(X / 'S' / 'Twitter' / 'carol' / 'c.jpg', b'TW-C')
    ci = (X / 'S' / 'twitter').exists()
    done, plan = go('plan', [(X / 'S', 'S')], X / 'T')
    if ci:
        check('2 (대소문자 무시 디스크) Twitter/carol — 수집기가 쓴 twitter 폴더라 걷는다', done['ok'] and 'carol' in (plan['platforms'].get('twitter') or {}).get('accounts', {}),
              plan['platforms'])
    else:
        check('2 (대소문자 구분 디스크) Twitter — 수집기의 폴더가 아니라 모르는 폴더', any(u['name'] == 'Twitter' for u in plan['flags']['unknown']), plan['flags'])
    # 모을 곳 안에 다른 탭 뿌리(YouTube/youtube) — 대소문자 무시 디스크에선 모을 곳의 youtube 가 바로 그 폴더 → 하지 않는다
    X = base / 'tnest'
    mk(X / 'S' / 'youtube' / 'C2' / 'w.mp4', b'YT-W')
    mk(X / 'T' / 'YouTube' / 'youtube' / 'Chan' / 'v.mp4', b'YT-V')
    done, _p = go('plan', [(X / 'S', 'S')], X / 'T')
    if ci:
        check('2 (대소문자 무시) 모을 곳의 YouTube 탭 뿌리와 youtube 가 겹치면 하지 않는다', not done['ok'] and done.get('why') == cons.OVERLAP_NESTED_T, done)
        done, _p = go('plan', [(X / 'S', 'S')], X / 'T', platforms=['twitter'])
        check('2 (대소문자 무시) 그 플랫폼을 빼면 된다', done['ok'], done)
    else:
        check('2 (대소문자 구분) 모을 곳의 YouTube 는 youtube 와 다른 폴더 — 막지 않는다', done['ok'], done)
    # 탭 기본 경로 — 이 디스크에서도 YouTube(안에 youtube/)는 ~/Downloads 의 유튜브 폴더가 아니다
    D, T = base / 'dl' / 'Downloads', base / 'dl' / 'T'
    mk(D / 'twitter' / 'alice' / 'a.jpg', b'TW-A')
    mk(D / 'YouTube' / 'youtube' / 'Chan' / 'v.mp4', b'YT-V')
    mk(D / 'Pixiv' / 'pixiv' / '123_n' / 'x.jpg', b'PX-X')
    done, plan = go('plan', [(D, 'D')], T)
    check('2 (%s) ~/Downloads 만 — YouTube · Pixiv 는 nested · 걷지 않음' % ('대소문자 무시' if ci else '대소문자 구분'),
          done['ok'] and sorted(n['name'] for n in plan['flags']['nested']) == ['Pixiv', 'YouTube'] and set(plan['platforms']) == {'twitter'},
          (plan['flags']['nested'], plan['platforms']))
    done, _p = go('run', [(D, 'D'), (D / 'YouTube', 'Y'), (D / 'Pixiv', 'P')], T)
    got = [k for k in files(T) if '.hanishiki_consolidate' not in k]
    check('2 (%s) 탭 뿌리마다 받은 곳 — T/youtube/Chan · T/pixiv/123_n' % ('대소문자 무시' if ci else '대소문자 구분'),
          done['ok'] and got == ['pixiv/123_n/x.jpg', 'twitter/alice/a.jpg', 'youtube/Chan/v.mp4'], (done.get('why'), got))


def regressions4(check, work: Path) -> None:
    """검토 4회차(2026-12-12)의 도우미 쪽 — 놓은 뒤 죽어도 걸음 표시가 남지 않음 · 탭 기본 경로(나란히 쌓인 수집 뿌리)."""
    R = work / 'regr4'
    shutil.rmtree(R, ignore_errors=True)
    rtrash = trash_in(R)
    cons.trash_dir_for = lambda p: str(rtrash)
    mark_v = json.dumps({'v': 1, 'full': '2026-12-10T00:00:00', 'at': '2026-12-10T00:00:00'}).encode()
    MARK = '.hanishiki_walk_tw_tweets_m0.json'

    def setup(X: Path, ledger: bool, media: bool):
        A, T = X / 'A', X / 'T'
        ta, sa = T / 'twitter' / 'al', A / 'twitter' / 'al'
        if ledger:
            wb_write(ta / 'al_complete.xlsx', ['id', 'tweet_url'], [['1', 'u1']])
            wb_write(sa / 'al_complete.xlsx', ['id', 'tweet_url'], [['9', 'u9'], ['1', 'u1']])
        if media:
            mk(ta / 'media' / 'old.jpg', b'OLD')
            mk(sa / 'media' / 'new.jpg', b'NEW-AL')
        mk(ta / MARK, mark_v)
        return A, T, ta

    def run_killed(A, T, mode, op_name, legacy=False, kill_replace=False):
        EVENTS.clear()
        undo_kill = _kill_on(op_name) if op_name else (lambda: None)
        real_touched, real_replace = cons.Runner.touched, cons.os.replace
        if legacy:   # 옛 순서 흉내 — 놓기 전에 표시를 옮기지 않았다
            cons.Runner.touched = lambda self, path: None
        if kill_replace:   # 확인한 장부를 바꿔 끼우기 바로 전에 죽는다(표시는 이미 옮김)
            def rep(src, dst, *a, **kw):
                if '.cons-' in os.path.basename(str(src)) and str(dst).endswith('.xlsx'):
                    raise KeyboardInterrupt
                return real_replace(src, dst, *a, **kw)
            cons.os.replace = rep
        killed = False
        try:
            cons.handle(dict(cmd='run', target=str(T), mode=mode, sources=[{'path': str(A), 'label': 'A'}]))
        except KeyboardInterrupt:
            killed = True
        finally:
            undo_kill()
            cons.Runner.touched = real_touched
            cons.os.replace = real_replace
        return killed

    cases = []
    if XL:
        cases += [('merge-done', True, False, 'copy', 'merge', False, False),      # 장부를 바꿔 끼운 뒤 · done 전
                  ('merge-replace', True, False, 'copy', None, False, True),       # 바꿔 끼우기 바로 전
                  ('merge-legacy', True, False, 'copy', 'merge', True, False)]     # 옛 판(표시를 놓은 뒤에 옮김) — 이어 하기가 옮긴다
    cases += [('copy-done', False, True, 'copy', 'copy', False, False),
              ('move-rename-done', False, True, 'move', 'move', False, False),
              ('copy-legacy', False, True, 'copy', 'copy', True, False),
              ('move-legacy', False, True, 'move', 'move', True, False)]
    for name, ledger, media, mode, op_name, legacy, kill_replace in cases:
        X = R / ('k_' + name)
        A, T, ta = setup(X, ledger, media)
        killed = run_killed(A, T, mode, op_name, legacy, kill_replace)
        landed = (ledger and sorted(r[0][0] for r in wb_rows(ta / 'al_complete.xlsx')) == ['1', '9']) \
            or (media and (ta / 'media' / 'new.jpg').exists())
        if not legacy:
            check('1 [%s] 죽기 전에 이미 표시를 이 판 폴더로(놓기 전에 옮김)' % name,
                  killed and not (ta / MARK).exists(), (killed, landed, sorted(os.listdir(ta))))
        else:
            check('1 [%s] (준비) 옛 순서 — 놓은 뒤 죽어 표시가 남음' % name, killed and landed and (ta / MARK).exists(),
                  (killed, landed, sorted(os.listdir(ta))))
            _strip_park(T)
        done, _p = go('resume', [], T)
        rid = done.get('runId', '')
        parked = T / cons.WORK_DIR / rid / cons.MARKS_DIR / 'twitter' / 'al' / MARK
        ids = sorted(r[0][0] for r in wb_rows(ta / 'al_complete.xlsx')) if ledger else []
        check('1 [%s] 이어 하기 — 끝나고 표시는 모을 곳에 없고 이 판 폴더에(다음 수집이 끝까지 걷는다)' % name,
              done['ok'] and not (ta / MARK).exists() and parked.read_bytes() == mark_v
              and (not ledger or ids == ['1', '9']) and (not media or (ta / 'media' / 'new.jpg').read_bytes() == b'NEW-AL')
              and (not legacy or done['counts']['marks'] >= 1),
              (done, sorted(os.listdir(ta)), ids))
        d2, _p = go('undo', [], T)
        check('1 [%s] 되돌리면 표시도 제자리로' % name, d2['ok'] and (ta / MARK).read_bytes() == mark_v
              and (not ledger or sorted(r[0][0] for r in wb_rows(ta / 'al_complete.xlsx')) == ['1'])
              and (not media or not (ta / 'media' / 'new.jpg').exists()), (d2, sorted(os.listdir(ta))))

    # 숨은 장부 합치기(union)는 표시를 옮기지 않는다 — 실행 · 이어 하기 같은 규칙
    e = {'op': 'union', 'state': 'done', 'dst': '/x/twitter/al/.hanishiki_media_retry_al.json'}
    check("1 이어 하기 규칙 — union 은 옮기지 않음 · park 없는 옛 copy 는 이름으로(장부 · 미디어는 옮김, '(from X).xlsx' · 숨은 파일은 아님)",
          not cons._resume_parks(e) and cons._resume_parks({'op': 'copy', 'dst': '/t/twitter/a/x.jpg'})
          and not cons._resume_parks({'op': 'copy', 'dst': '/t/twitter/a/a_complete (from B).xlsx'})
          and not cons._resume_parks({'op': 'copy', 'dst': '/t/twitter/a/.hanishiki_x.json'})
          and cons._resume_parks({'op': 'merge', 'added': 2}) and not cons._resume_parks({'op': 'merge', 'added': 0})
          and not cons._resume_parks({'op': 'merge', 'park': False, 'added': 3}))

    # ── 2. 탭 기본 경로 — ~/Downloads(Twitter) 안에 ~/Downloads/YouTube · Pixiv · Instagram(각 탭이 <뿌리>/<플랫폼>/ 로 씀)
    def downloads(D: Path):
        mk(D / 'twitter' / 'alice' / 'a.jpg', b'TW-A')
        mk(D / 'YouTube' / 'youtube' / 'Chan' / 'v.mp4', b'YT-V')
        mk(D / 'YouTube' / 'youtube' / '.yt_archive.txt', b'youtube vvv\n')
        mk(D / 'Pixiv' / 'pixiv' / '123_n' / 'x.jpg', b'PX-X')
        mk(D / 'Instagram' / 'instagram' / 'bob' / 'p.jpg', b'IG-P')
        mk(D / 'Fanbox' / 'readme.txt', b'not a root')   # 플랫폼 폴더가 없는 큰 글자 이름 — 수집 뿌리가 아님
    WANT = ['instagram/bob/p.jpg', 'pixiv/123_n/x.jpg', 'twitter/alice/a.jpg', 'youtube/.yt_archive.txt', 'youtube/Chan/v.mp4']
    X = R / 'nested'
    D = X / 'Downloads'
    downloads(D)
    # ★ 대소문자를 가리지 않는 디스크(맥 기본 APFS)에서는 Fanbox 가 곧 fanbox — ~/Downloads 뿌리의 fanbox 플랫폼 폴더다. 그 안에
    #   fanbox/ 가 없으니 다른 탭의 뿌리도 아니다. 그 디스크에서는 readme 도 fanbox 의 것으로 모이는 것이 맞다(시험이 디스크를 본다).
    CI = (D / 'fanbox').exists()
    WANT = sorted(WANT + (['fanbox/readme.txt'] if CI else []))
    PLATS = {'twitter', 'fanbox'} if CI else {'twitter'}
    MOVED = sorted(['twitter/alice/a.jpg'] + (['fanbox/readme.txt'] if CI else []))
    d_before = snap(D)
    done, plan = go('plan', [(D, 'Downloads')], X / 'T')
    nested = sorted(n['name'] for n in plan['flags']['nested'])
    check("2 ~/Downloads 만 — YouTube · Pixiv · Instagram 은 '다른 탭의 뿌리'(nested)로 알리고 걷지 않는다 · 플랫폼은 twitter 만",
          done['ok'] and nested == ['Instagram', 'Pixiv', 'YouTube'] and set(plan['platforms']) == PLATS
          and not any(u['name'] in ('YouTube', 'Pixiv', 'Instagram') for u in plan['flags']['unknown']), (nested, plan['platforms'], plan['flags']['unknown']))
    done, _p = go('run', [(D, 'Downloads')], X / 'T', mode='move')
    check('2 ~/Downloads 만 옮기기 — 다른 탭의 뿌리(YouTube/youtube · .yt_archive)는 그대로 · youtube/youtube 를 만들지 않음',
          done['ok'] and files(X / 'T') == MOVED and (D / 'YouTube' / 'youtube' / '.yt_archive.txt').exists()
          and (D / 'Pixiv' / 'pixiv' / '123_n' / 'x.jpg').exists() and (D / 'Instagram' / 'instagram' / 'bob' / 'p.jpg').exists(),
          (done, files(X / 'T'), sorted(snap(D))))
    shutil.rmtree(X)
    for mode in ('copy', 'move'):
        X = R / ('nested_' + mode)
        D, T = X / 'Downloads', X / 'T'
        downloads(D)
        d_before = snap(D)
        src = [(D, 'Twitter 탭'), (D / 'YouTube', 'YouTube 탭'), (D / 'Pixiv', 'Pixiv 탭'), (D / 'Instagram', 'Instagram 탭')]
        done, plan = go('run', src, T, mode=mode)
        got = [k for k in files(T) if '.hanishiki_consolidate' not in k]
        check('2 [%s] 탭 뿌리마다 받은 곳 — 겹침으로 막지 않고 T/youtube/Chan · T/pixiv/123_n · T/instagram/bob' % mode,
              done['ok'] and got == WANT and not (T / 'youtube' / 'youtube').exists() and not plan['flags']['nested'],
              (done.get('why'), got, plan['flags']['overlap']))
        check('2 [%s] 이 판의 받은 곳에 탭 뿌리가 든다(저장 경로 바꾸기가 youtube-path · pixiv-path 도 고친다)' % mode,
              set(done.get('sources') or []) == {str(x) for x, _l in src}, done.get('sources'))
        if mode == 'copy':
            check('2 [copy] 받은 곳은 그대로', snap(D) == d_before)
        else:
            check('2 [move] 받은 곳의 탭 뿌리 폴더 자체는 남고(맨 위) 그 안의 플랫폼 폴더만 비운다 · 모르는 Fanbox/readme 는 그대로',
                  (D / 'YouTube').is_dir() and not (D / 'YouTube' / 'youtube').exists() and ((D / 'Fanbox' / 'readme.txt').exists() != CI)
                  and not (D / 'twitter').exists(), sorted(snap(D)))
            d3, _p = go('undo', [], T)
            check('2 [move] 되돌리면 받은 곳이 처음 그대로', d3['ok'] and snap(D) == d_before,
                  (d3, sorted(set(snap(D)) ^ set(d_before))))
    # 진짜 겹침은 여전히 막는다 — 안쪽이 바깥쪽의 플랫폼 폴더 안
    X = R / 'nested_clash'
    D = X / 'Downloads'
    downloads(D)
    for inner in (D / 'twitter', D / 'twitter' / 'alice'):
        done, _p = go('plan', [(D, 'D'), (inner, 'inner')], X / 'T')
        check('2 받은 곳이 다른 받은 곳의 플랫폼 폴더 안이면 여전히 겹침(%s)' % inner.name, not done['ok'] and done.get('why') == cons.OVERLAP_SRC, done)
    check('2 sources_clash — 탭 뿌리는 겹침 아님 · 같은 곳은 겹침', not cons.sources_clash(str(D), str(D / 'YouTube'))
          and cons.sources_clash(str(D), str(D)) and cons.sources_clash(str(D / 'YouTube'), str(D / 'YouTube' / 'youtube' / 'Chan')))
    # 큰/작은 글자만 다른 이름 — 이 디스크(대소문자 구분일 수 있다)와, 대소문자를 가리지 않는 디스크(맥 기본 APFS)에서 함께 본다
    _case_checks(check, R / 'case_here')
    ci, detach = _case_insensitive_dir(R)
    try:
        if ci:
            _case_checks(check, ci / 'case_ci')
        else:
            print('  ⚠ 대소문자를 가리지 않는 디스크를 만들지 못해(hdiutil) 그 갈래는 이 디스크의 것만 봅니다', flush=True)
    finally:
        detach()
    shutil.rmtree(R, ignore_errors=True)


def _run_stop_after(sources, T, pred, mode='copy'):
    """pred(op) 인 일을 마치자마자 멈춘다(사용자의 중지) — 'stopped' 판."""
    real = cons.Runner.run_op

    def f(self, op):
        real(self, op)
        if pred(op):
            org.STOP.set()
    cons.Runner.run_op = f
    try:
        done, _p = go('run', sources, T, mode=mode)
    finally:
        cons.Runner.run_op = real
        org.STOP.clear()
    return done


def _run_kill_replace(sources, T, suffix, mode='copy'):
    """확인한 장부를 바꿔 끼우는 os.replace 에서 죽는다(앱 종료의 SIGKILL · 전원 흉내) — 'ready' 까지 적힌 판."""
    real = cons.os.replace

    def rep(src, dst, *a, **kw):
        if os.path.basename(str(src)).startswith('.cons-') and str(dst).endswith(suffix):
            raise KeyboardInterrupt
        return real(src, dst, *a, **kw)
    cons.os.replace = rep
    killed = False
    EVENTS.clear()
    try:
        cons.handle(dict(cmd='run', target=str(T), mode=mode, sources=[{'path': str(p), 'label': l} for p, l in sources]))
    except KeyboardInterrupt:
        killed = True
    finally:
        cons.os.replace = real
    return killed


def _jkeys(p: Path) -> list:
    return sorted(json.loads(p.read_text()))


def _ledger_ids(p: Path) -> list:
    return sorted(r[0][0] for r in wb_rows(p))


def _case_merge_checks(check, base: Path) -> None:
    """검토 5회차 3 — 큰/작은 글자만 다른 계정 · 장부 이름. 대소문자를 가리지 않는 모을 곳(맥 기본 APFS)에선 한 폴더 · 한 장부다:
    장부는 합치고 파일은 같음/겹침 — '(2)' · '(from X)' 사본을 만들지 않고, 미리 보기와 실행의 숫자가 같다. 가리는 디스크에선 따로."""
    X = base / 'casemerge'
    A, B, T = X / 'A', X / 'B', X / 'T'
    ci = cons.case_insensitive(str(base))
    probe = base / 'CaseProbe5'
    probe.mkdir(parents=True, exist_ok=True)
    really = (base / 'caseprobe5').exists()
    probe.rmdir()
    tag = '대소문자 무시' if really else '대소문자 구분'
    check('3 (%s) 디스크 재기 — pathconf 가 mkdir 로 잰 것과 같다(쓰지 않고)' % tag, ci == really, (ci, really))
    real_pc = os.pathconf

    def no_pc(*_a):
        raise OSError(errno.EINVAL, 'no pathconf')
    mk(base / 'Probe5File.txt', b'p')
    os.pathconf = no_pc
    try:
        fb = cons.case_insensitive(str(base))
    finally:
        os.pathconf = real_pc
    (base / 'Probe5File.txt').unlink()
    check('3 (%s) pathconf 를 못 쓰는 디스크(SMB)는 있는 이름의 큰/작은 글자를 바꿔 본다' % tag, fb == really, (fb, really))
    mk(A / 'twitter' / 'alice' / 'm' / 'x.jpg', b'X')
    mk(A / 'twitter' / 'alice' / 'm' / 'y.jpg', b'Y-A')
    mk(B / 'twitter' / 'Alice' / 'm' / 'x.jpg', b'X')
    mk(B / 'twitter' / 'Alice' / 'm' / 'y.jpg', b'Y-B')
    mk(A / 'twitter' / 'alice' / '.hanishiki_media_retry_alice.json', json.dumps({'1': {}}).encode())
    mk(B / 'twitter' / 'Alice' / '.hanishiki_media_retry_Alice.json', json.dumps({'2': {}}).encode())
    if XL:
        wb_write(A / 'twitter' / 'alice' / 'alice_complete.xlsx', ['id', 'tweet_url'], [['1', 'u1']])
        wb_write(B / 'twitter' / 'Alice' / 'Alice_complete.xlsx', ['id', 'tweet_url'], [['2', 'u2']])
        wb_write(T / 'twitter' / 'bob' / 'bob_complete.xlsx', ['id', 'tweet_url'], [['5', 'u5']])
        wb_write(A / 'twitter' / 'BOB' / 'bob_complete.xlsx', ['id', 'tweet_url'], [['6', 'u6']])
    T.mkdir(parents=True, exist_ok=True)
    t0 = snap(T)
    S = [(A, 'A'), (B, 'B')]
    done, plan = go('plan', S, T)
    tot = plan['totals']
    done, _p = go('run', S, T)
    c = done['counts']
    got = [k for k in files(T) if cons.WORK_DIR not in k]
    if really:
        want = ['twitter/alice/.hanishiki_media_retry_alice.json', 'twitter/alice/m/x.jpg', 'twitter/alice/m/y (2).jpg', 'twitter/alice/m/y.jpg']
        if XL:
            want = sorted(want + ['twitter/alice/alice_complete.xlsx', 'twitter/bob/bob_complete.xlsx'])
        check('3 (대소문자 무시) Alice · alice · BOB · bob 은 한 폴더 — 같은 파일은 한 번 · 다른 것만 (2) · 장부는 하나(사본 없음)',
              done['ok'] and got == want and sorted(n for n in os.listdir(T / 'twitter') if not n.startswith('.')) == ['alice', 'bob'], (done.get('why'), got))
        check('3 (대소문자 무시) 미리 보기와 실행이 같다 — 겹침 1 · 같음 1 · 합친 장부(엑셀 2 · 숨은 장부 1) · 옆에 둔 장부 0',
              tot['conflict'] == 1 and tot['same'] == 1 and c['conflict'] == 1 and c['kept_as'] == 0 and c['unions'] == 1
              and (not XL or (tot['xlsx'] == 2 and c['merged'] == 2)), ({k: tot[k] for k in ('conflict', 'same', 'xlsx')}, c))
        check('3 (대소문자 무시) 숨은 장부 · 엑셀 장부의 ID 를 합친다',
              _jkeys(T / 'twitter' / 'alice' / '.hanishiki_media_retry_alice.json') == ['1', '2']
              and (not XL or (_ledger_ids(T / 'twitter' / 'alice' / 'alice_complete.xlsx') == ['1', '2']
                              and _ledger_ids(T / 'twitter' / 'bob' / 'bob_complete.xlsx') == ['5', '6'])))
    else:
        want = ['twitter/Alice/.hanishiki_media_retry_Alice.json', 'twitter/Alice/m/x.jpg', 'twitter/Alice/m/y.jpg',
                'twitter/alice/.hanishiki_media_retry_alice.json', 'twitter/alice/m/x.jpg', 'twitter/alice/m/y.jpg']
        if XL:
            want = sorted(want + ['twitter/Alice/Alice_complete.xlsx', 'twitter/BOB/bob_complete.xlsx', 'twitter/alice/alice_complete.xlsx',
                                  'twitter/bob/bob_complete.xlsx'])
        check('3 (대소문자 구분) Alice · alice 는 다른 폴더 — 따로 둔다(합치지 않음 · 겹침 없음)',
              done['ok'] and got == want and c['conflict'] == 0 and tot['conflict'] == 0, (done.get('why'), got, c))
    d2, _p = go('undo', [], T)
    check('3 (%s) 되돌리면 모을 곳이 처음 그대로' % tag, d2['ok'] and snap(T) == t0, (d2, sorted(set(snap(T)) ^ set(t0))))


def regressions5(check, work: Path) -> None:
    """검토 5회차(2026-12-17)의 도우미 쪽 — 같은 장부의 합치기 사슬 · 이어 하기의 '끝남' 판정 · 큰/작은 글자만 다른 이름."""
    R = work / 'regr5'
    shutil.rmtree(R, ignore_errors=True)
    cons.trash_dir_for = lambda p: str(trash_in(R))
    kinds = [('json', '.hanishiki_media_retry_al.json')] + ([('xlsx', 'al_complete.xlsx')] if XL else [])

    def put(p: Path, kind: str, ids: list) -> None:
        if kind == 'json':
            mk(p, json.dumps({i: {} for i in ids}).encode())
        else:
            wb_write(p, ['id', 'tweet_url'], [[i, 'u' + i] for i in ids])

    def ids_of(p: Path, kind: str) -> list:
        return _jkeys(p) if kind == 'json' else _ledger_ids(p)

    # ── 1. 멈춤 → 수집기가 장부에 씀 → 이어 하기 → 되돌리기: 끊긴 사슬이면 떠 둔 원본으로 덮지 않는다(수집기의 줄이 남는다)
    for kind, name in kinds:
        for collector in (True, False):
            X = R / ('chain_%s_%s' % (kind, 'w' if collector else 'n'))
            A, B, T = X / 'A', X / 'B', X / 'T'
            put(T / 'twitter' / 'al' / name, kind, ['1'])
            put(A / 'twitter' / 'al' / name, kind, ['1', '9'])
            put(B / 'twitter' / 'al' / name, kind, ['1', '8'])
            tl = T / 'twitter' / 'al' / name
            d1 = _run_stop_after([(A, 'A'), (B, 'B')], T, lambda op, n=name: op['src'].endswith(os.sep + n) and '/A/' in op['src'])
            ok1 = d1.get('stopped') and ids_of(tl, kind) == ['1', '9']
            if collector:
                put(tl, kind, ['1', '7', '9'])   # 멈춘 사이 수집기가 7 을 보탰다
            d2, _p = go('resume', [], T)
            rid = d2.get('runId', '')
            want2 = ['1', '7', '8', '9'] if collector else ['1', '8', '9']
            bdir = T / cons.WORK_DIR / rid / ('state_backup' if kind == 'json' else 'xlsx_backup') / 'twitter' / 'al'
            backs = sorted(os.listdir(bdir)) if bdir.exists() else []
            check('1 [%s · %s] (준비) 멈춤 · 이어 하기 — 장부 %s' % (kind, '수집기가 씀' if collector else '그대로', want2),
                  ok1 and d2['ok'] and ids_of(tl, kind) == want2, (d1, d2, ids_of(tl, kind)))
            if collector:
                stem, ext = os.path.splitext(name)
                check('1 [%s] 그 사이 바뀐 장부는 새로 떠 둔다(%s (2)%s = 수집기가 쓴 장부)' % (kind, stem, ext),
                      backs == sorted([name, '%s (2)%s' % (stem, ext)]) and ids_of(bdir / ('%s (2)%s' % (stem, ext)), kind) == ['1', '7', '9'], backs)
            else:
                check('1 [%s] 사슬이 이어지면 원본은 한 벌(처음 것)' % kind, backs == [name], backs)
            d3, _p = go('undo', [], T)
            if collector:
                check('1 [%s] 되돌리기 — 끊긴 사슬이라 원본으로 덮지 않고 알린다(수집기가 보탠 7 이 남는다)' % kind,
                      not d3['ok'] and d3['counts']['conflicts'] >= 1 and ids_of(tl, kind) == want2
                      and any('다른 까닭으로' in m for m in logs('warning')), (d3, ids_of(tl, kind)))
            else:
                check('1 [%s] 되돌리기 — 이어진 사슬은 처음 원본으로' % kind, d3['ok'] and ids_of(tl, kind) == ['1'], (d3, ids_of(tl, kind)))

    # ── 2. 바꿔 끼우다 죽음('ready' 까지) → 수집기가 장부에 씀 → 이어 하기: '끝남' 으로 적지 않고 버린다 · 다시 합친다 ·
    #       되돌리면 수집기가 쓴 장부로(원본으로 덮지 않음)
    for kind, name in kinds:
        X = R / ('ready_' + kind)
        A, T = X / 'A', X / 'T'
        tl = T / 'twitter' / 'al' / name
        put(tl, kind, ['1'])
        put(A / 'twitter' / 'al' / name, kind, ['1', '9'])
        killed = _run_kill_replace([(A, 'A')], T, name)
        jp = cons.journals(str(T))[0]
        _m, ents = cons.read_journal(jp)
        e = next(x for x in ents.values() if x.get('op') in ('merge', 'union'))
        check('2 [%s] (준비) 바꿔 끼우기 전에 놓을 지문을 적었다(ready)' % kind, killed and e.get('state') == 'ready' and e.get('after')
              and ids_of(tl, kind) == ['1'], (killed, e))
        put(tl, kind, ['1', '7'])
        d2, _p = go('resume', [], T)
        _m, ents = cons.read_journal(jp)
        e2 = ents[e['seq']]
        check('2 [%s] 이어 하기 — 장부가 그 지문이 아니라 끝남으로 적지 않는다(void) · 받은 곳 장부를 다시 합친다 · 임시 파일 없음' % kind,
              d2['ok'] and e2.get('state') == 'void' and ids_of(tl, kind) == ['1', '7', '9'] and not temps(T), (d2, e2, ids_of(tl, kind), temps(T)))
        d3, _p = go('undo', [], T)
        check('2 [%s] 되돌리기 — 수집기가 쓴 장부(1 · 7)로 돌아온다(처음 원본 1 로 덮지 않음)' % kind,
              d3['ok'] and ids_of(tl, kind) == ['1', '7'], (d3, ids_of(tl, kind)))
    # 바꿔 끼운 뒤 죽음 — 장부가 그 지문이면 끝남(되돌릴 수 있게)
    X = R / 'ready_landed'
    A, T = X / 'A', X / 'T'
    tl = T / 'twitter' / 'al' / '.hanishiki_media_retry_al.json'
    put(tl, 'json', ['1'])
    put(A / 'twitter' / 'al' / tl.name, 'json', ['1', '9'])
    undo_kill = _kill_on('union')
    try:
        cons.handle(dict(cmd='run', target=str(T), mode='copy', sources=[{'path': str(A), 'label': 'A'}]))
        killed = False
    except KeyboardInterrupt:
        killed = True
    finally:
        undo_kill()
    d2, _p = go('resume', [], T)
    _m, ents = cons.read_journal(cons.journals(str(T))[0])
    e = next(x for x in ents.values() if x.get('op') == 'union')
    check("2 바꿔 끼운 뒤 죽은 판 — 장부가 적은 지문이면 이어 하기가 '끝남' 으로(되돌릴 수 있게)", killed and d2['ok'] and e.get('state') == 'done'
          and e.get('resumed') and _jkeys(tl) == ['1', '9'], (killed, e))
    d3, _p = go('undo', [], T)
    check('2 그 판을 되돌리면 처음 장부로', d3['ok'] and _jkeys(tl) == ['1'], (d3, _jkeys(tl)))

    # ── 3. 큰/작은 글자만 다른 계정 · 장부 — 이 디스크와 대소문자를 가리지 않는 디스크(맥 기본 APFS) 둘 다
    _case_merge_checks(check, R / 'case_here')
    ci, detach = _case_insensitive_dir(R)
    try:
        if ci:
            _case_merge_checks(check, ci / 'case_ci5')
        else:
            print('  ⚠ 대소문자를 가리지 않는 디스크를 만들지 못해(hdiutil) 3 은 이 디스크의 것만 봅니다', flush=True)
    finally:
        detach()
    shutil.rmtree(R, ignore_errors=True)


def regressions6(check, work: Path) -> None:
    """검토 6회차(2026-12-18)의 도우미 쪽 — 휴지통 자리를 먼저 적음 · 끊긴 장부 되돌리기 · 둘 이상 합친 장부 되돌리기 ·
    걸은 받은 곳만 알림 · 이어 하기의 did."""
    R = work / 'regr6'
    shutil.rmtree(R, ignore_errors=True)
    trash = trash_in(R)
    cons.trash_dir_for = lambda p: str(trash)
    kinds = [('json', '.hanishiki_media_retry_al.json')] + ([('xlsx', 'al_complete.xlsx')] if XL else [])

    def put(p: Path, kind: str, ids: list) -> None:
        if kind == 'json':
            mk(p, json.dumps({i: {} for i in ids}).encode())
        else:
            wb_write(p, ['id', 'tweet_url'], [[i, 'u' + i] for i in ids])

    def ids_of(p: Path, kind: str) -> list:
        return _jkeys(p) if kind == 'json' else _ledger_ids(p)

    # ── 1. 받은 곳 파일을 휴지통으로 보낸 뒤 'done' 전에 죽음 → 이어 하기 → 되돌리기: 그 파일이 받은 곳으로 돌아온다
    X = R / 'trash_kill'
    A, B, T = X / 'A', X / 'B', X / 'T'
    mk(A / 'twitter' / 'alice' / '1.jpg', b'SAME')
    mk(B / 'twitter' / 'alice' / '1.jpg', b'SAME')
    before = {k: snap(X / k) for k in ('A', 'B')}
    undo_kill = _kill_on('trash')
    try:
        cons.handle(dict(cmd='run', target=str(T), mode='move', sources=[{'path': str(A), 'label': 'A'}, {'path': str(B), 'label': 'B'}]))
        killed = False
    except KeyboardInterrupt:
        killed = True
    finally:
        undo_kill()
    jp = cons.journals(str(T))[0]
    _m, ents = cons.read_journal(jp)
    te = next((x for x in ents.values() if x.get('op') == 'trash'), {})
    check('1 (준비) 휴지통으로 보낸 뒤 끊김 — start 에 보낼 자리(dst)를 먼저 적었다', killed and te.get('state') == 'start'
          and te.get('dst') and os.path.isfile(te['dst']), (killed, te))
    d2, _p = go('resume', [], T)
    _m, ents = cons.read_journal(jp)
    te2 = ents.get(te.get('seq'), {})
    check("1 이어 하기 — 보낸 자리에 같은 지문이면 '끝남'(버리지 않음)", d2['ok'] and te2.get('state') == 'done' and te2.get('dst') == te.get('dst'),
          (d2, te2))
    d3, _p = go('undo', [], T)
    check('1 되돌리기 — 휴지통으로 간 받은 곳 파일까지 제자리로(받은 곳 둘 다 처음 그대로)',
          d3['ok'] and all(snap(X / k) == before[k] for k in before), (d3, {k: snap(X / k) for k in before}))

    # 1b. 다른 디스크 옮기기(복사 → 휴지통) — 휴지통으로 보낸 뒤 'done' 전에 죽음: 보낸 자리를 먼저 적어 이어 하기가 그것을 적는다
    X = R / 'trash_kill_x'
    A, T = X / 'A', X / 'T'
    mk(A / 'twitter' / 'alice' / '2.jpg', b'TWO')
    before = snap(A)
    ino0 = os.lstat(A / 'twitter' / 'alice' / '2.jpg').st_ino
    real_mr, real_tt = cons._move_rename, cons.to_trash

    def exdev(_s, _d):
        raise OSError(errno.EXDEV, 'cross-device')

    def tt_kill(path, note=None):
        r = real_tt(path, note)
        raise KeyboardInterrupt
    cons._move_rename, cons.to_trash = exdev, tt_kill
    try:
        cons.handle(dict(cmd='run', target=str(T), mode='move', sources=[{'path': str(A), 'label': 'A'}]))
        killed = False
    except KeyboardInterrupt:
        killed = True
    finally:
        cons._move_rename, cons.to_trash = real_mr, real_tt
    jp = cons.journals(str(T))[0]
    _m, ents = cons.read_journal(jp)
    me = next((x for x in ents.values() if x.get('op') == 'move' and x.get('how') == 'copy'), {})
    check('1b (준비) 복사 → 휴지통 뒤 끊김 — 보낸 자리(trash)를 보내기 전에 적었다', killed and me.get('state') == 'start'
          and me.get('trash') and os.path.isfile(me['trash']), (killed, me))
    d2, _p = go('resume', [], T)
    _m, ents = cons.read_journal(jp)
    check('1b 이어 하기 — 끝남에 휴지통 자리를 적는다', d2['ok'] and ents[me['seq']].get('state') == 'done'
          and ents[me['seq']].get('trash') == me.get('trash'), (d2, ents.get(me.get('seq'))))
    d3, _p = go('undo', [], T)
    check('1b 되돌리기 — 휴지통의 그 파일(처음 그 파일 · 같은 inode)이 제자리로', d3['ok'] and snap(A) == before
          and os.lstat(A / 'twitter' / 'alice' / '2.jpg').st_ino == ino0, (d3, snap(A), before))

    # ── 2. 되돌리기가 합친 장부를 휴지통으로 보낸 뒤 원본을 두기 전에 죽음 → 다시 되돌리기가 마저 한다
    for kind, name in kinds:
        for bad_backup in (False, True):
            X = R / ('undo_kill_%s_%s' % (kind, 'bad' if bad_backup else 'ok'))
            A, T = X / 'A', X / 'T'
            tl = T / 'twitter' / 'al' / name
            put(tl, kind, ['1'])
            put(A / 'twitter' / 'al' / name, kind, ['1', '2'])
            d1, _p = go('run', [(A, 'A')], T)
            real_pub = org.publish

            def pub_kill(src, dst, *a, **kw):
                if os.path.basename(src).startswith(cons.UNDO_TMP):
                    raise KeyboardInterrupt
                return real_pub(src, dst, *a, **kw)
            org.publish = pub_kill
            try:
                cons.handle(dict(cmd='undo', target=str(T)))
                killed = False
            except KeyboardInterrupt:
                killed = True
            finally:
                org.publish = real_pub
            check('2 [%s%s] (준비) 합친 장부를 휴지통으로 보낸 뒤 끊김 — 장부가 제자리에 없다' % (kind, ' · 원본 망가짐' if bad_backup else ''),
                  d1['ok'] and killed and not tl.exists(), (d1, killed))
            if bad_backup:
                _m, ents = cons.read_journal(cons.journals(str(T))[0])
                b = next(x for x in ents.values() if x.get('op') in ('merge', 'union'))['backup']
                Path(b).write_bytes(b'broken')
            d2, _p = go('undo', [], T)
            if not bad_backup:
                check('2 [%s] 다시 되돌리기 — 떠 둔 원본을 제자리에 둔다(제자리로 1 · 알림 없음 · 끝남)' % kind,
                      d2['ok'] and d2['counts']['restored'] >= 1 and d2['counts']['conflicts'] == 0 and ids_of(tl, kind) == ['1']
                      and not any('합친 뒤 장부가 바뀌었습니다' in m for m in logs('warning')), (d2, tl.exists() and ids_of(tl, kind)))
            else:
                check('2 [%s] 원본이 망가졌으면 휴지통의 합친 장부를 제자리로 돌려놓고 알린다(장부가 없어지지 않음)' % kind,
                      tl.exists() and ids_of(tl, kind) == ['1', '2'] and d2['counts']['conflicts'] >= 1, (d2, tl.exists() and ids_of(tl, kind)))

    # ── 3. 옮기기 — 같은 장부에 받은 곳 둘(A · B)의 장부를 합친 판을 되돌리면 모을 곳 장부도 처음으로 · 받은 곳 장부도 제자리로
    for kind, name in kinds:
        X = R / ('two_src_' + kind)
        A, B, T = X / 'A', X / 'B', X / 'T'
        tl = T / 'twitter' / 'al' / name
        put(tl, kind, ['1'])
        put(A / 'twitter' / 'al' / name, kind, ['1', '2'])
        put(B / 'twitter' / 'al' / name, kind, ['1', '3'])
        mk(A / 'twitter' / 'al' / 'a.jpg', b'A')
        mk(B / 'twitter' / 'al' / 'b.jpg', b'B')
        before = {k: snap(X / k) for k in ('A', 'B')}
        d1, _p = go('run', [(A, 'A'), (B, 'B')], T, mode='move')
        check('3 [%s] (준비) 옮기기로 두 받은 곳 장부를 합침 — 받은 곳 장부는 휴지통으로' % kind,
              d1['ok'] and sorted(ids_of(tl, kind)) == ['1', '2', '3'] and not (A / 'twitter' / 'al' / name).exists(), d1)
        d2, _p = go('undo', [], T)
        check('3 [%s] 되돌리기 — 모을 곳 장부는 처음(1)으로 · 받은 곳 둘 다 처음 그대로 · 알림 없음' % kind,
              d2['ok'] and d2['counts']['conflicts'] == 0 and ids_of(tl, kind) == ['1'] and all(snap(X / k) == before[k] for k in before),
              (d2, ids_of(tl, kind), {k: snap(X / k) for k in before}))

    # ── 4. 빠진 디스크의 받은 곳 — 'start' · 'done' 의 sources 는 걸은 곳만, 빠진 곳은 skipped 로
    X = R / 'dead_src'
    A, T = X / 'A', X / 'T'
    mk(A / 'bluesky' / 'bob' / 'p.jpg', b'P')
    N = Path('/Volumes/FakeNAS_regr6_zz/DL')
    EVENTS.clear()
    d1 = cons.handle(dict(cmd='run', target=str(T), mode='copy', sources=[{'path': str(A), 'label': 'A'}, {'path': str(N), 'label': 'N'}]))
    st = next((e for e in EVENTS if e['ev'] == 'start'), {})
    check('4 빠진 받은 곳은 걷지 않았다 — start · done 의 sources 에서 빼고 skipped 로',
          d1['ok'] and d1.get('sources') == [str(A)] and d1.get('skipped') == [str(N)] and st.get('sources') == [str(A)]
          and st.get('skipped') == [str(N)], (d1, st))

    # ── 5. 'run done' 전에 끊긴 판을 이어 하면 — 이번 숫자는 0 이어도 일지로 잰 did=True
    X = R / 'did_resume'
    A, T = X / 'A', X / 'T'
    for i in range(3):
        mk(A / 'instagram' / 'u' / ('%d.jpg' % i), b'I%d' % i)
    d1, _p = go('run', [(A, 'A')], T, mode='move')
    jp = Path(cons.journals(str(T))[0])
    lines = [ln for ln in jp.read_text(encoding='utf-8').splitlines() if not ('"op": "run"' in ln and '"state": "done"' in ln)]
    jp.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    EVENTS.clear()
    d2 = cons.handle(dict(cmd='resume', target=str(T)))
    st = next((e for e in EVENTS if e['ev'] == 'start'), {})
    check("5 (준비) 'done' 전에 끊긴 판 — 이어 하기는 새로 둔 것이 없다", d1['ok'] and d2['ok'] and d2['counts']['placed'] == 0, (d1, d2))
    check('5 이어 하기의 start · done 에 일지로 잰 did=True(앞 부분이 다 놓음)', d2.get('did') is True and st.get('did') is True, (d2, st))
    EVENTS.clear()
    B = X / 'B'
    mk(B / 'instagram' / 'u' / '0.jpg', b'I0')
    d3 = cons.handle(dict(cmd='run', target=str(T), mode='copy', sources=[{'path': str(B), 'label': 'B'}]))
    check('5 한 일 없는 새 판은 그대로 빈 판(empty · did 없음)', d3.get('empty') and not d3.get('did'), d3)
    shutil.rmtree(R, ignore_errors=True)


def _undo_clean(jp) -> tuple:
    """되돌린 판의 일지 — ('undo done' 이 있나, 남은 start · ready seq 들)."""
    metas, ents = cons.read_journal(jp)
    return (any(m.get('op') == 'undo' and m.get('state') == 'done' for m in metas),
            sorted(s for s, e in ents.items() if e.get('state') in ('start', 'ready')))


def _media(T: Path) -> list:
    return [k for k in files(T) if not k.startswith(cons.WORK_DIR) and '.hanishiki_consolidate' not in k]


def regressions7(check, work: Path) -> None:
    """검토 7회차(2026-12-18) — 1 끊긴 판(SIGKILL · 전원)을 이어 하기 없이 되돌리면 끊긴 일까지 맞춰 되돌린다 · 2 잠그지 못한
    이어 하기는 그 판을 '끝남' 으로 적지 않는다 · 새 판은 잠근 뒤에야 'start'(못 잠그면 empty)."""
    import fcntl
    R = work / 'regr7'
    shutil.rmtree(R, ignore_errors=True)
    trash = trash_in(R)
    cons.trash_dir_for = lambda p: str(trash)

    def run_killed(T, sources, mode='move'):
        try:
            cons.handle(dict(cmd='run', target=str(T), mode=mode, sources=[{'path': str(p), 'label': l} for p, l in sources]))
            return False
        except KeyboardInterrupt:
            return True

    def ent_states(jp, op):
        _m, ents = cons.read_journal(jp)
        return [e.get('state') for e in ents.values() if e.get('op') == op]

    # ── 1a. 같은 디스크 옮기기(이름 바꾸기) — 둘째 파일의 이름을 바꾼 뒤 'done' 전에 죽음 → 바로 되돌리기
    X = R / 'u_rename'
    A, T = X / 'A', X / 'T'
    mk(A / 'twitter' / 'alice' / 'a.jpg', b'AAA')
    mk(A / 'twitter' / 'alice' / 'b.jpg', b'BBB')
    before = snap(A)
    undo_kill = _kill_on('move', 2)
    try:
        killed = run_killed(T, [(A, 'A')])
    finally:
        undo_kill()
    jp = cons.journals(str(T))[0]
    check('1a (준비) 둘째 파일을 옮긴 뒤 끊김 — 일지에 start 가 남았다', killed and 'start' in ent_states(jp, 'move')
          and (T / 'twitter' / 'alice' / 'b.jpg').exists(), ent_states(jp, 'move'))
    d, _p = go('undo', [], T)
    ud, left = _undo_clean(jp)
    check('1a 되돌리기 — 끊긴 일(b.jpg)까지 받은 곳으로 · 모을 곳에 남지 않음', d['ok'] and snap(A) == before and not _media(T)
          and d['counts']['restored'] == 2, (d, snap(A), _media(T)))
    check("1a 'undo done' 은 남은 start · ready 가 없을 때만", ud and not left, (ud, left))

    # ── 1b. 다른 디스크 옮기기(복사 → 휴지통) — 받은 곳을 휴지통으로 보낸 뒤 'done' 전에 죽음 → 바로 되돌리기
    X = R / 'u_xdev_trash'
    A, T = X / 'A', X / 'T'
    mk(A / 'twitter' / 'alice' / 'c.jpg', b'CCC')
    before = snap(A)
    ino0 = os.lstat(A / 'twitter' / 'alice' / 'c.jpg').st_ino
    real_mr, real_tt = cons._move_rename, cons.to_trash

    def exdev(_s, _d):
        raise OSError(errno.EXDEV, 'cross-device')

    def tt_kill_after(path, note=None):
        real_tt(path, note)
        raise KeyboardInterrupt

    cons._move_rename, cons.to_trash = exdev, tt_kill_after
    try:
        killed = run_killed(T, [(A, 'A')])
    finally:
        cons._move_rename, cons.to_trash = real_mr, real_tt
    jp = cons.journals(str(T))[0]
    check('1b (준비) 받은 곳이 휴지통에만 있다', killed and not (A / 'twitter' / 'alice' / 'c.jpg').exists()
          and 'start' in ent_states(jp, 'move'), ent_states(jp, 'move'))
    d, _p = go('undo', [], T)
    ud, left = _undo_clean(jp)
    check('1b 되돌리기 — 휴지통의 그 파일(같은 inode)이 제자리로 · 모을 곳의 사본은 치움', d['ok'] and snap(A) == before
          and os.lstat(A / 'twitter' / 'alice' / 'c.jpg').st_ino == ino0 and not _media(T) and ud and not left, (d, snap(A), _media(T), left))

    # ── 1c. 다른 디스크 옮기기 — 모을 곳에 놓은 뒤 휴지통으로 보내기 전에 죽음 → 되돌리기는 받은 곳을 휴지통으로 보내지 않고 사본만 치운다
    X = R / 'u_xdev_placed'
    A, T = X / 'A', X / 'T'
    mk(A / 'twitter' / 'alice' / 'd.jpg', b'DDD')
    before = snap(A)
    ino0 = os.lstat(A / 'twitter' / 'alice' / 'd.jpg').st_ino

    def tt_kill_before(path, note=None):
        raise KeyboardInterrupt

    cons._move_rename, cons.to_trash = exdev, tt_kill_before
    try:
        killed = run_killed(T, [(A, 'A')])
    finally:
        cons._move_rename, cons.to_trash = real_mr, real_tt
    jp = cons.journals(str(T))[0]
    trash_before = snap(trash) if trash.exists() else {}
    d, _p = go('undo', [], T)
    ud, left = _undo_clean(jp)
    check('1c (준비) 모을 곳에 놓고 받은 곳은 그대로인 채 끊김', killed and (A / 'twitter' / 'alice' / 'd.jpg').exists())
    check('1c 되돌리기 — 받은 곳 그 파일(같은 inode)은 그대로 · 모을 곳의 사본만 휴지통으로', d['ok'] and snap(A) == before
          and os.lstat(A / 'twitter' / 'alice' / 'd.jpg').st_ino == ino0 and not _media(T) and d['counts']['removed'] == 1
          and ud and not left, (d, snap(A), _media(T), left, trash_before))

    # ── 1d. 같은 파일을 휴지통으로(trash) 보낸 뒤 'done' 전에 죽음 → 바로 되돌리기 — 받은 곳 둘 다 처음 그대로
    X = R / 'u_trash'
    A, B, T = X / 'A', X / 'B', X / 'T'
    mk(A / 'twitter' / 'alice' / '1.jpg', b'SAME')
    mk(B / 'twitter' / 'alice' / '1.jpg', b'SAME')
    before = {k: snap(X / k) for k in ('A', 'B')}
    undo_kill = _kill_on('trash')
    try:
        killed = run_killed(T, [(A, 'A'), (B, 'B')])
    finally:
        undo_kill()
    jp = cons.journals(str(T))[0]
    check('1d (준비) 받은 곳 B 의 같은 파일이 휴지통에만 있다', killed and not (B / 'twitter' / 'alice' / '1.jpg').exists()
          and 'start' in ent_states(jp, 'trash'), ent_states(jp, 'trash'))
    d, _p = go('undo', [], T)
    ud, left = _undo_clean(jp)
    check('1d 되돌리기 — 휴지통으로 간 받은 곳 파일까지 제자리로(받은 곳 둘 다 처음 그대로 · 모을 곳 비움)',
          d['ok'] and all(snap(X / k) == before[k] for k in before) and not _media(T) and ud and not left,
          (d, {k: snap(X / k) for k in before}, _media(T), left))

    # ── 1e. 장부 합치기 · 숨은 장부 합치기 — 바꿔 끼운 뒤 'done' 전에 죽음 → 바로 되돌리기: 모을 곳 장부는 원본으로, 받은 곳 장부는 그대로
    kinds = [('union', 'json', '.hanishiki_media_retry_al.json')] + ([('merge', 'xlsx', 'al_complete.xlsx')] if XL else [])
    for op_name, kind, name in kinds:
        for after_swap in (True, False):
            X = R / ('u_%s_%s' % (op_name, 'swapped' if after_swap else 'ready'))
            A, T = X / 'A', X / 'T'
            sp, tp = A / 'twitter' / 'alice' / name, T / 'twitter' / 'alice' / name
            if kind == 'json':
                mk(sp, json.dumps({'1': {}, '2': {}}).encode())
                mk(tp, json.dumps({'3': {}}).encode())
            else:
                wb_write(sp, ['id', 'tweet_url'], [['1', 'u1'], ['2', 'u2']])
                wb_write(tp, ['id', 'tweet_url'], [['3', 'u3']])
            sb, tb = sp.read_bytes(), tp.read_bytes()
            if after_swap:
                undo_kill = _kill_on(op_name)
                try:
                    killed = run_killed(T, [(A, 'A')])
                finally:
                    undo_kill()
            else:
                killed = _run_kill_replace([(A, 'A')], T, name, mode='move')
            jp = cons.journals(str(T))[0]
            st = ent_states(jp, op_name)
            check('1e [%s · %s] (준비) 끊긴 판 — 일지에 %s' % (op_name, 'swapped' if after_swap else 'ready', 'ready'),
                  killed and 'ready' in st and (tp.read_bytes() != tb) == after_swap, (killed, st))
            d, _p = go('undo', [], T)
            ud, left = _undo_clean(jp)
            check('1e [%s · %s] 되돌리기 — 모을 곳 장부는 원본 바이트로 · 받은 곳 장부는 그대로 · undo done 은 남은 것 없을 때'
                  % (op_name, 'swapped' if after_swap else 'ready'),
                  d['ok'] and tp.read_bytes() == tb and sp.read_bytes() == sb and ud and not left, (d, left, logs('warning')[-3:]))

    # ── 1f. 끊긴 일을 맞추지 못함(디스크 문제) — 되돌리지 않고 '이어 하기 먼저'(needResume) · 'undo' 를 적지 않음 → 이어 하기는 된다
    X = R / 'u_unresolved'
    A, T = X / 'A', X / 'T'
    mk(A / 'twitter' / 'alice' / 'a.jpg', b'AAA')
    mk(A / 'twitter' / 'alice' / 'b.jpg', b'BBB')
    undo_kill = _kill_on('move', 2)
    try:
        run_killed(T, [(A, 'A')])
    finally:
        undo_kill()
    jp = cons.journals(str(T))[0]
    real_hash = cons.Plan.hash

    def bad_hash(self, p, st=None):
        raise OSError(errno.EIO, 'I/O error')
    cons.Plan.hash = bad_hash
    try:
        d, _p = go('undo', [], T)
    finally:
        cons.Plan.hash = real_hash
    metas, _e = cons.read_journal(jp)
    check("1f 맞추지 못하면 되돌리지 않는다 — needResume · 'undo' 기록 없음 · 아무것도 옮기지 않음",
          not d['ok'] and d.get('needResume') and d.get('runId') and not any(m.get('op') == 'undo' for m in metas)
          and (T / 'twitter' / 'alice' / 'b.jpg').exists() and '이어 하기' in d.get('why', ''), (d, metas))
    d2, _p = go('resume', [], T)
    d3, _p = go('undo', [], T)
    check('1f 그 뒤 이어 하기 → 되돌리기가 된다(받은 곳 처음 그대로)', d2['ok'] and d3['ok'] and sorted(files(A)) == [
        'twitter/alice/a.jpg', 'twitter/alice/b.jpg'] and not _media(T), (d2, d3, files(A), _media(T)))

    # ── 2a. 잠금 파일을 쓸 수 없음(chmod 444) — 이어 하기는 그 판을 '끝남' 으로 적지 않고 멈춘 판으로 알린다 → 고친 뒤 이어 하기로 마저
    X = R / 'r_lock444'
    A, T = X / 'A', X / 'T'
    for i in range(30):
        mk(A / 'twitter' / 'alice' / ('%02d.jpg' % i), b'P%02d' % i)
    n = [0]

    def after10(op):
        n[0] += 1
        return n[0] == 10
    d1 = _run_stop_after([(A, 'A')], T, after10)
    rid = d1.get('runId')
    lock = T / 'twitter' / cons.LOCK_NAME
    os.chmod(lock, 0o444)
    try:
        EVENTS.clear()
        d2 = cons.handle(dict(cmd='resume', target=str(T), runId=rid))
        starts = [e for e in EVENTS if e['ev'] == 'start']
    finally:
        os.chmod(lock, 0o644)
    metas, _e = cons.read_journal(cons.journals(str(T))[0])
    check('2a (준비) 10개 뒤 멈춘 판', d1.get('stopped') and len(_media(T)) == 10, (d1, len(_media(T))))
    check("2a 쓸 수 없는 잠금 — done 은 cmd=resume · 같은 runId · stopped · ok=false, 'start' 없음", not d2['ok'] and d2.get('cmd') == 'resume'
          and d2.get('runId') == rid and d2.get('stopped') is True and not starts, (d2, starts))
    check("2a 일지에 'run done(abandoned)' 을 적지 않는다", not any(m.get('op') == 'run' and m.get('state') == 'done' for m in metas), metas)
    d3, _p = go('resume', [], T, runId=rid)
    check('2a 고친 뒤 이어 하기로 마저 — 30개 모두', d3['ok'] and len(_media(T)) == 30, (d3, len(_media(T))))

    # ── 2b. 다른 합치기가 잠금을 쥠(flock) — 이어 하기는 맞추지도 끝남으로 적지도 않는다 → 풀린 뒤 마저
    X = R / 'r_lockheld'
    A, T = X / 'A', X / 'T'
    for i in range(20):
        mk(A / 'twitter' / 'alice' / ('%02d.jpg' % i), b'Q%02d' % i)
    n[0] = 0
    d1 = _run_stop_after([(A, 'A')], T, after10)
    rid = d1.get('runId')
    held = open(T / 'twitter' / cons.LOCK_NAME, 'a')
    fcntl.flock(held.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        d2, _p = go('resume', [], T, runId=rid)
        # cmd_run 쪽(이어 하기가 맞춘 뒤 다른 것이 잡음)도 — 앞의 맞추기 잠금을 건너뛰게 하고 본다
        real_le = cons._lock_existing
        cons._lock_existing = lambda t, ents: ([], '')
        try:
            d2b, _p = go('resume', [], T, runId=rid)
        finally:
            cons._lock_existing = real_le
        EVENTS.clear()
        d4 = cons.handle(dict(cmd='run', target=str(T), mode='copy', sources=[{'path': str(A), 'label': 'A'}]))
        starts = [e for e in EVENTS if e['ev'] == 'start']
        js_after = cons.journals(str(T))
    finally:
        held.close()
    metas, _e = cons.read_journal([p for p in cons.journals(str(T)) if rid in p][0])
    check('2b 잡힌 잠금 — 이어 하기는 stopped · 같은 runId(맞추기 전에 · cmd_run 에서 둘 다)', all(
        not x['ok'] and x.get('cmd') == 'resume' and x.get('runId') == rid and x.get('stopped') is True and '다른 합치기' in x.get('why', '')
        for x in (d2, d2b)), (d2, d2b))
    check("2b 일지에 'run done' 을 적지 않는다", not any(m.get('op') == 'run' and m.get('state') == 'done' for m in metas), metas)
    check("2b 잠그지 못한 새 판 — 'start' 없이 empty · 기록을 남기지 않는다(화면은 앞 판을 그대로)",
          not d4['ok'] and d4.get('empty') and not d4.get('runId') and not starts and len(js_after) == 1, (d4, starts, js_after))
    d3, _p = go('resume', [], T, runId=rid)
    check('2b 풀린 뒤 이어 하기로 마저 — 20개 모두', d3['ok'] and len(_media(T)) == 20, (d3, len(_media(T))))

    # ── 2c. 새 모을 곳에서 잠그지 못한 새 판 — 이 판이 만든 모을 곳 · 플랫폼 폴더 · 잠금 파일 · 기록을 모두 치운다
    X = R / 'r_lock_new'
    A, T = X / 'A', X / 'Tnew'
    mk(A / 'twitter' / 'alice' / 'x.jpg', b'X')
    real_flock = org.fcntl.flock

    def busy(*_a):
        raise OSError(errno.EWOULDBLOCK, os.strerror(errno.EWOULDBLOCK))
    org.fcntl.flock = busy
    try:
        EVENTS.clear()
        d5 = cons.handle(dict(cmd='run', target=str(T), mode='copy', sources=[{'path': str(A), 'label': 'A'}]))
        starts = [e for e in EVENTS if e['ev'] == 'start']
    finally:
        org.fcntl.flock = real_flock
    check('2c 새 모을 곳 — empty · start 없음 · 만든 모을 곳을 남기지 않는다', not d5['ok'] and d5.get('empty') and not starts
          and not T.exists(), (d5, starts, snap(T) if T.exists() else None))
    shutil.rmtree(R, ignore_errors=True)


UI_PRELUDE = r"""
var window = globalThis;
var LOGS = [], PUSHED = [], CONFIRMS = [], ORG_SAVED = { n: 0 };
var _els = {};
function mkEl(id) {
    return { id: id, value: '', defaultValue: '', hidden: false, disabled: false, textContent: '', innerHTML: '', title: '', checked: false,
             style: {}, dataset: {}, classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
             dispatchEvent() {}, addEventListener() {}, setAttribute() {}, getAttribute() { return null; }, appendChild() {},
             querySelector() { return mkEl('q'); }, querySelectorAll() { return []; } };
}
function el(id) { return _els[id] || (_els[id] = mkEl(id)); }
var document = { getElementById: el, querySelector() { return mkEl('q'); }, querySelectorAll() { return []; }, createElement() { return mkEl('c'); } };
var backend = null;
function Event(type) { this.type = type; }
function appendLog(m) { LOGS.push(String(m)); }
function _orgEsc(s) { return String(s); }
function _orgPlat(p) { return [p, p]; }
function confirm(m) { CONFIRMS.push(String(m)); return true; }
var naikakukaiWatches = [];
function renderNaikakukaiList() {}
function saveConfig() {}
function _nkPushLive() { PUSHED.push(JSON.parse(JSON.stringify({ watches: naikakukaiWatches }))); }
var organizeConf = { overrides: {}, seen: {} }, organizeRules = [];
function organizeSave() { ORG_SAVED.n++; }
function renderOrganizeRules() {}
function renderOrganizeAccounts() {}
"""


def _tw_ledger(p: Path, header: list, rows: list, links=True, freeze=True, width=True) -> Path:
    """수집기(QXlsx) 꼴의 트위터 장부 — 머리는 굵게 · 파랑 바탕, 주소 칸은 링크(파랑 밑줄), 칸 너비 · 틀 고정. rows: [{머리: 값}]."""
    from openpyxl.styles import Font, PatternFill
    p.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(header)
    for c in ws[1]:
        c.font = Font(bold=True, color='FFFFFF')
        c.fill = PatternFill('solid', fgColor='0070C0')
    for i, r in enumerate(rows, 2):
        for j, h in enumerate(header, 1):
            v = r.get(h)
            if v is None:
                continue
            cell = ws.cell(row=i, column=j)
            cell.value = v
            cell.data_type = 's'
            if links and isinstance(v, str) and v.startswith('https://'):
                cell.hyperlink = v
                cell.font = Font(color='0000FF', underline='single')
    if width:
        ws.column_dimensions['C'].width = 50
    if freeze:
        ws.freeze_panes = 'A2'
    wb.save(p)
    return p


def _xl_cells(p: Path) -> tuple:
    """견줄 것 — 줄마다 칸의 (값, 갈래, 굵게, 글자색, 밑줄, 바탕, 링크) · 칸 너비 · 틀 고정 · 시트 이름."""
    wb = openpyxl.load_workbook(p)
    ws = wb.active
    rows = []
    for row in ws.iter_rows():
        out = []
        for c in row:
            if c.value is None and not c.has_style:
                out.append(None)
                continue
            fc = c.font.color
            out.append((c.value, c.data_type if c.value is not None else None, bool(c.font.b),
                        (fc.rgb if isinstance(fc.rgb, str) else ('theme', fc.theme)) if fc is not None else None, c.font.u, c.fill.fgColor.rgb,
                        c.hyperlink.target if c.hyperlink is not None else None))
        while out and out[-1] is None:
            out.pop()
        rows.append(out)
    while rows and not rows[-1]:
        rows.pop()
    return rows, {k: v.width for k, v in ws.column_dimensions.items() if v.width}, ws.freeze_panes, ws.title


PERF_CHILD = r'''
import importlib.util, os, resource, sys, time
tools, d, kind = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, tools)
spec = importlib.util.spec_from_file_location('c', os.path.join(tools, 'consolidate.py'))
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
t, s = os.path.join(d, 't.xlsx'), os.path.join(d, 's_%s.xlsx' % kind)
t0 = time.time()
res = c.merge_rows(s, t)
job, added, want = res[0], res[1], res[-1]
part = os.path.join(d, 'm_%s.xlsx' % kind)
if added:
    (job.save if hasattr(job, 'save') else job.save)(part)
    if hasattr(c, '_Rebuild'):
        bad, gaps = c.coverage(s, part, want, check=True)
    else:
        bad, gaps = c.verify_xlsx(part, want), c.coverage(s, part, want)
else:
    bad, gaps = '', c.coverage(s, t, want)
print('RESULT', added, repr(bad), len(gaps), '%.2f' % (time.time() - t0), '%.0f' % (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1 << 20)))
'''


def regressions8(check, work: Path) -> None:
    """검토 8회차 1 — 큰 트위터 장부 합치기가 모을 곳 크기만큼 메모리 · 시간을 쓰고(2만 줄 21초 · 611MB) 진행도 멈춤도 없었다.
    · 읽기 전용으로 훑어 쓸 것이 없으면 다시 쓰지 않는다(쓸 것 None) · 쓸 것이 있으면 흘려 다시 쓴다 — 예전 길(통째로)과 칸마다 같은
      결과(값 · 갈래 · 꾸밈 · 링크 · 칸 너비 · 틀 고정 · created_at 차례 · 붙인 칸의 머리 꾸밈)
    · 멈춤을 줄 몇천 개마다 본다(쓰는 중에 멈추면 모을 곳 · 받은 곳 그대로 · 임시 파일 없음 · 이어 하기가 마저) · 진행(note)을 알린다
    · 2만 줄 장부에 새 줄 2개 — 시간 · 최대 메모리가 예전의 몇 분의 1."""
    import random
    import subprocess
    if not XL:
        return
    X = work / 'r8'
    shutil.rmtree(X, ignore_errors=True)
    H15, H17 = list(cons.TWEET_COLUMNS[:15]), list(cons.TWEET_COLUMNS[:17])

    def tw_row(i, ca, **kw):
        r = {'id': str(i), 'tweet_url': 'https://x.com/a/status/%d' % i, 'text': 'text %d' % i, 'author_username': 'alice',
             'bookmark_count': '0', 'created_at': ca}
        r.update(kw)
        return r

    base = [tw_row(100 + i, '2025-11-%02d 10:00:00' % (28 - i)) for i in range(20)]
    base[3]['text'] = ''                 # 빈칸 — 받은 곳 값으로 채운다
    base[5]['created_at'] = base[4]['created_at']   # 같은 때 — 있던 줄 먼저
    src_rows = [tw_row(900, '2025-11-30 00:00:00', text='=1+1'),            # 가장 새 글 · '=' 로 시작하는 글
                tw_row(901, base[4]['created_at'], text='#N/A', retweet_time='x'),   # 있던 줄과 같은 때 · 오류 꼴 글 · 붙일 칸
                tw_row(902, '2025-11-15 12:00:00', source='https://src.example/a'),
                tw_row(103, base[3]['created_at'], text='filled', bookmark_count='5'),   # 같은 ID — 빈칸 · '0' 채움
                tw_row(904, '')]                                                     # created_at 이 빈 새 줄 — 맨 뒤
    for tag, rows in (('차례대로', base), ('흐트러진', random.Random(8).sample(base, len(base)))):
        d = X / tag
        t = _tw_ledger(d / 't.xlsx', H15, rows)
        s = _tw_ledger(d / 's.xlsx', H17, src_rows, freeze=False, width=False)
        job, added, filled, cols, dropped, unc, want = cons.merge_rows(str(s), str(t))
        meta = cons._sheet_meta(str(t), job.spath) if job is not None else None
        check('8-1 [%s] 쓸 것이 있다 — 흘려 쓰는 길(앞뒤만 읽어 링크 · 너비 · 틀 고정을 안다)' % tag,
              job is not None and meta is not None and len(meta['links']) == 20 and meta['freeze'] == 'A2' and job.ordered == (tag == '차례대로'),
              (job and job.ordered, meta and len(meta['links'])))
        job.save(str(d / 'new.xlsx'))
        cons._apply_full(openpyxl, job).save(str(d / 'old.xlsx'))
        a, b = _xl_cells(d / 'new.xlsx'), _xl_cells(d / 'old.xlsx')
        check('8-1 [%s] 흘려 쓴 장부 = 예전 길(통째로)로 쓴 장부 — 칸마다 값 · 갈래 · 꾸밈 · 링크, 칸 너비 · 틀 고정 · 시트 이름' % tag,
              a == b, [(i, x, y) for i, (x, y) in enumerate(zip(a[0], b[0])) if x != y][:3] or a[1:] + b[1:])
        ids = [r[0][0] for r in a[0][1:]]
        hdr = a[0][0]
        check('8-1 [%s] created_at 내림차순(같은 때면 있던 줄 먼저 · 빈 때는 맨 뒤) · 붙인 칸의 머리는 머리 꾸밈 그대로' % tag,
              ids[:1] == ['900'] and ids.index('104') < ids.index('105') < ids.index('901') and ids[-1] == '904'
              and [h[0] for h in hdr] == H17 and hdr[15][2:6] == hdr[16][2:6] == hdr[14][2:6]
              and hdr[14][2] is True and str(hdr[14][5]).endswith('0070C0'),
              (ids, hdr[14:]))
        rr = {r[0][0]: r for r in a[0][1:]}
        check("8-1 [%s] 채운 빈칸 · '0' 은 글로 · '=…' · '#N/A' 는 글(수식 · 오류 아님) · 있던 링크는 그대로 · 새 줄은 꾸밈 없이" % tag,
              filled == 2 and added == 4 and rr['103'][2][:2] == ('filled', 's') and rr['103'][7][:2] == ('5', 's')
              and rr['900'][2][:2] == ('=1+1', 's') and rr['901'][2][:2] == ('#N/A', 's')
              and rr['101'][1][6] == 'https://x.com/a/status/101' and str(rr['101'][1][3]).endswith('0000FF')
              and rr['900'][1][6] is None, (filled, added, rr['103'][:8], rr['900'][:3], rr['101'][1]))
        bad, gaps = cons.coverage(str(s), str(d / 'new.xlsx'), want, check=True)
        check('8-1 [%s] 저장 뒤 확인 · 담겼나 보기(한 번에 읽음) — 다 맞음' % tag, bad == '' and gaps == [], (bad, gaps))
    # 블루스카이(트위터가 아닌 장부) — 있던 줄 뒤에 붙인다 · 예전 길과 같다
    d = X / 'bsky'
    t = wb_write(d / 't.xlsx', BS_HDR, [['post', 'at://b/%d' % i, 'https://bsky.app/p/%d' % i, 't%d' % i, 'ja', '2025'] for i in range(5)])
    s = wb_write(d / 's.xlsx', BS_HDR, [['post', 'at://b/9', '', '=2', '', ''], ['post', 'at://b/1', '', '', 'en', '']])
    job, added, filled, *_r, want = cons.merge_rows(str(s), str(t))
    job.save(str(d / 'new.xlsx'))
    cons._apply_full(openpyxl, job).save(str(d / 'old.xlsx'))
    a, b = _xl_cells(d / 'new.xlsx'), _xl_cells(d / 'old.xlsx')
    check('8-1 블루스카이 장부 — 흘려 쓴 것 = 예전 길 · 새 줄은 끝에', a == b and [r[1][0] for r in a[0][1:]][-1] == 'at://b/9' and added == 1,
          (a[0][-2:], b[0][-2:]))
    # 쓸 것이 없다 — 다시 쓰지 않는다(예전엔 늘 통째로 읽은 통합문서를 돌려줬다)
    d = X / 'none'
    t = _tw_ledger(d / 't.xlsx', H15, base)
    s = _tw_ledger(d / 's.xlsx', H15, [dict(base[0]), dict(base[7])])
    res = cons.merge_rows(str(s), str(t))
    check('8-1 받은 곳이 모을 곳에 다 있다 — 쓸 것 없음(None · 다시 쓰지 않음)', res[0] is None and res[1] == 0 and res[2] == 0, res[:3])

    # ── 멈춤 — 쓰는 중에 멈추면 모을 곳 · 받은 곳 그대로 · 임시 파일 없음 · 일지에 끝난 merge 없음 · 이어 하기가 마저 합친다
    big = [tw_row(10 ** 6 + i, '2025-%02d-%02d %02d:00:00' % (1 + (5999 - i) // 600, 1 + (5999 - i) // 24 % 25, (5999 - i) % 24))
           for i in range(5999, -1, -1)]
    A, T = X / 'stop' / 'A', X / 'stop' / 'T'
    ta = _tw_ledger(T / 'twitter' / 'al' / 'al_complete.xlsx', H15, big, freeze=False)
    _tw_ledger(A / 'twitter' / 'al' / 'al_complete.xlsx', H15, [tw_row(7, '2026-01-01 00:00:00'), tw_row(8, '2024-01-01 00:00:00')], freeze=False)
    t0, a0 = ta.read_bytes(), (A / 'twitter' / 'al' / 'al_complete.xlsx').read_bytes()
    real_note = cons.Runner.note
    notes = []

    def stop_on_write(self, text):
        notes.append(text)
        if '쓰는 중' in text:
            org.STOP.set()
    cons.Runner.note = stop_on_write
    try:
        done, _p = go('run', [(A, 'A')], T, mode='move')
    finally:
        cons.Runner.note = real_note
        org.STOP.clear()
    jp = sorted(cons.journals(T))[-1] if cons.journals(T) else None
    ents = [json.loads(x) for x in Path(jp).read_text().splitlines() if x.strip()] if jp else []
    merged_done = [e for e in ents if e.get('op') == 'merge' and e.get('state') == 'done']
    check('8-1 장부를 쓰는 중에 멈춤 — 판이 멈춤 · 모을 곳 · 받은 곳 장부 그대로 · 임시 파일 없음 · 끝난 merge 없음',
          not done['ok'] and done.get('stopped') and ta.read_bytes() == t0
          and (A / 'twitter' / 'al' / 'al_complete.xlsx').read_bytes() == a0 and not temps(T) and not merged_done
          and not [x for x in __import__('openpyxl').worksheet._writer.ALL_TEMP_FILES if os.path.exists(x)],
          (done.get('why'), done.get('stopped'), temps(T), merged_done, notes[-2:]))
    check('8-1 큰 장부를 읽는 동안 진행을 알린다(줄 수)', any('장부 읽는 중' in n and '2000줄' in n for n in notes), notes[:4])
    d2, _p = go('resume', [], T)
    check('8-1 이어 하기가 마저 합친다(새 줄 2개 · 받은 곳은 휴지통으로)', d2['ok'] and len(wb_rows(ta)) == 6002
          and not (A / 'twitter' / 'al' / 'al_complete.xlsx').exists(), (d2.get('why'), len(wb_rows(ta))))
    ev = [e for e in EVENTS if e.get('ev') == 'progress' and e.get('note')]
    check("8-1 진행 알림(progress) 에 무엇을 하는지(note) — 화면이 '합치는 중' 옆에 보인다", bool(ev), len(ev))

    # ── 시간 · 메모리 — 2만 줄(38칸 · 주소 칸 링크) 장부에 새 줄 2개 / 새 줄 없음. 예전: 2만 줄 21초 · 611MB(검토 8회차, 이 맥 12초 · 410MB)
    P = X / 'perf'
    P.mkdir(parents=True, exist_ok=True)
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.styles import Font, PatternFill
    from openpyxl.worksheet.hyperlink import Hyperlink
    H = list(cons.TWEET_COLUMNS)

    def perf_ledger(p, ids):
        wb = openpyxl.Workbook(write_only=True)
        ws = wb.create_sheet('Sheet1')
        ws.column_dimensions['C'].width = 50
        hdr = []
        for h in H:
            x = WriteOnlyCell(ws, h)
            x.font, x.fill = Font(bold=True, color='FFFFFF'), PatternFill('solid', fgColor='0070C0')
            hdr.append(x)
        ws.append(hdr)
        for i in ids:
            row = [None] * len(H)
            row[0] = str(i)
            for c, u in ((1, 'https://x.com/a/status/%d' % i), (29, 'https://pbs.twimg.com/p/%d.jpg' % i)):
                cu = WriteOnlyCell(ws, u)
                cu._hyperlink = Hyperlink(ref='', target=u)
                cu.font = Font(color='0000FF', underline='single')
                row[c] = cu
            row[2], row[6], row[7], row[14] = ('text %d ' % i) * 8, 'alice', '0', '2025-01-01 %010d' % i
            ws.append(row)
        wb.save(p)
    N = 20000
    t0 = time.process_time()
    perf_ledger(P / 't.xlsx', range(10 ** 6 + N, 10 ** 6, -1))
    pace = max(1.0, (time.process_time() - t0) / 2.6)   # 한도는 이 장부를 쓰는 데 2.6초 걸리는 맥의 것 — 느린 컴퓨터(시험 서버)에서는 그만큼 늘린다
    perf_ledger(P / 's_add.xlsx', [10 ** 6 + N + 5, 10 ** 6 + 7])
    perf_ledger(P / 's_none.xlsx', [10 ** 6 + 9, 10 ** 6 + 7])
    (P / 'child.py').write_text(PERF_CHILD)
    for kind, tmax, mmax in (('add', 9.0 * pace, 260), ('none', 4.0 * pace, 200)):
        r = subprocess.run([sys.executable, '-B', str(P / 'child.py'), str(TOOLS), str(P), kind], capture_output=True, text=True, timeout=300)
        line = next((x for x in r.stdout.splitlines() if x.startswith('RESULT')), '')
        f = line.split()
        ok = len(f) == 6 and f[2] == "''" and f[3] == '0'
        sec, mb = (float(f[4]), float(f[5])) if ok else (999.0, 9999.0)
        check('8-1 2만 줄 장부 · 새 줄 %s — %.1f초(< %.0f) · 최대 %.0fMB(< %d) · 확인 다 맞음' % ('2개' if kind == 'add' else '없음', sec, tmax, mb, mmax),
              ok and f[1] == ('1' if kind == 'add' else '0') and sec < tmax and mb < mmax, (line, r.stderr[-400:]))
    shutil.rmtree(X, ignore_errors=True)


def _t_xattrs(path) -> dict:
    """시험의 확장 속성 읽기 — 고칠 대상(organize.xattrs)과 따로(ctypes · 시스템의 출처 · 격리 표시는 뺀다)."""
    if C.paths.LINUX:
        return {k: os.getxattr(str(path), k, follow_symlinks=False) for k in os.listxattr(str(path), follow_symlinks=False)}
    import ctypes
    c = ctypes.CDLL('/usr/lib/libSystem.B.dylib', use_errno=True)
    c.listxattr.restype = c.getxattr.restype = ctypes.c_ssize_t
    c.listxattr.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
    c.getxattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int]
    p = os.fsencode(str(path))
    n = c.listxattr(p, None, 0, 1)
    if n <= 0:
        return {}
    buf = ctypes.create_string_buffer(n)
    n = c.listxattr(p, buf, n, 1)
    out = {}
    for raw in buf.raw[:n].split(b'\0'):
        name = raw.decode()
        if not raw or name in ('com.apple.provenance', 'com.apple.quarantine'):
            continue
        sz = c.getxattr(p, raw, None, 0, 0, 1)
        vb = ctypes.create_string_buffer(max(sz, 1))
        got = c.getxattr(p, raw, vb, sz, 0, 1)
        out[name] = vb.raw[:got]
    return out


def _t_setx(path, name: str, value: bytes) -> None:
    if C.paths.LINUX:
        return os.setxattr(str(path), name, value, follow_symlinks=False)
    import ctypes
    c = ctypes.CDLL('/usr/lib/libSystem.B.dylib', use_errno=True)
    c.setxattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int]
    if c.setxattr(os.fsencode(str(path)), name.encode(), value, len(value), 0, 1) != 0:
        raise OSError(ctypes.get_errno(), 'setxattr', str(path))


def regressions9(check, work: Path) -> None:
    """검토 9회차(2026-12-18) — 1 다른 디스크의 복사 · 옮기기가 확장 속성(파인더 설명 · 글 주소 · EXIF 표시 · 폴더의 프로필 주소)을
    잃었다(옮기기는 받은 곳까지 휴지통 · rmdir) · 2 흘려 쓰기가 차트 시트 · 줄 높이 · 숨김을 버렸다 · 3 32,767자를 넘는 칸이 말없이
    잘렸다 · 6 미리 살피는 중의 멈춤이 판 숫자처럼 · 7 끝난 판을 이어 하기 하면 그 판의 진짜 상태를 알려 준다."""
    R = work / 'regr9'
    shutil.rmtree(R, ignore_errors=True)
    trash = trash_in(R)
    cons.trash_dir_for = lambda p: str(trash)
    xa, sx = _t_xattrs, _t_setx

    def exdev(_s, _d):
        raise OSError(errno.EXDEV, 'cross-device')

    # ── 1. 확장 속성 — 다른 디스크(EXDEV · clonefile 도 안 됨)로 옮기기
    X = R / 'xattr'
    A, T = X / 'A', X / 'T'
    WF = b'bplist00\xa1\x01_\x10\x1ehttps://bsky.app/p/rv9\x08\n\x00\x00\x00\x00\x00\x00\x01\x01'
    p_new = mk(A / 'bluesky' / 'bob' / 'rv9_p.jpg', b'P-RV9')
    for n, v in (('com.apple.metadata:kMDItemWhereFroms', WF), ('com.hanishiki.exif', b'1'),
                 ('com.apple.metadata:kMDItemFinderComment', b'https://bsky.app/profile/bob/post/rv9')):
        sx(str(p_new), n, v)
    sx(str(mk(A / 'bluesky' / 'bob' / 'same.jpg', b'SAME')), 'com.hanishiki.exif', b'1')
    mk(T / 'bluesky' / 'bob' / 'same.jpg', b'SAME')                       # 같은 바이트 · 표시 없음 → 달아 주고 받은 곳은 휴지통으로
    sx(str(mk(A / 'bluesky' / 'bob' / 'diff.jpg', b'DIFF')), 'com.hanishiki.exif', b'1')
    sx(str(mk(T / 'bluesky' / 'bob' / 'diff.jpg', b'DIFF')), 'com.hanishiki.exif', b'2')   # 값이 다르다 → 받은 곳에 둔다
    sx(str(A / 'bluesky' / 'bob'), 'com.hanishiki.profile_url', b'https://p/bob')
    mk(A / 'bluesky' / 'carol' / 'c.jpg', b'C')
    sx(str(A / 'bluesky' / 'carol'), 'com.hanishiki.profile_url', b'https://p/carol')
    mk(A / 'bluesky' / 'dave' / 'd.jpg', b'D')
    sx(str(A / 'bluesky' / 'dave'), 'com.hanishiki.profile_url', b'https://p/dave-A')
    (T / 'bluesky' / 'dave').mkdir(parents=True)
    sx(str(T / 'bluesky' / 'dave'), 'com.hanishiki.profile_url', b'https://p/dave-T')
    want_new = xa(str(p_new))
    real_mr, real_lib = cons._move_rename, org._lib
    cons._move_rename, org._lib = exdev, (lambda: None)   # 다른 디스크처럼 — 이름 바꾸기 · clonefile 모두 안 됨
    try:
        d, _p = go('run', [(A, 'A')], T, mode='move')
    finally:
        cons._move_rename, org._lib = real_mr, real_lib
    tb = T / 'bluesky'
    check('9-1 다른 디스크 옮기기 — 복사 길(clonefile 없이)로', d['counts']['copied'] >= 3 and d['counts']['renamed'] == 0, d['counts'])
    check('9-1 사본에 파인더 설명 · 글 주소(WhereFroms) · EXIF 표시가 그대로 · 받은 곳 것은 휴지통으로(확장 속성과 함께)',
          len(want_new) == 3 and xa(str(tb / 'bob' / 'rv9_p.jpg')) == want_new and not p_new.exists()
          and xa(str(trash / 'rv9_p.jpg')) == want_new, (xa(str(tb / 'bob' / 'rv9_p.jpg')), want_new))
    check('9-1 같은 바이트 — 모을 곳 것에 없는 표시를 달고 받은 곳 것은 휴지통으로', xa(str(tb / 'bob' / 'same.jpg')) == {'com.hanishiki.exif': b'1'}
          and not (A / 'bluesky' / 'bob' / 'same.jpg').exists(), xa(str(tb / 'bob' / 'same.jpg')))
    check('9-1 같은 바이트 · 확장 속성 값이 다름 — 덮지 않고 받은 곳 것을 그대로 둔다', (A / 'bluesky' / 'bob' / 'diff.jpg').exists()
          and xa(str(tb / 'bob' / 'diff.jpg')) == {'com.hanishiki.exif': b'2'} and d['counts']['kept_source'] >= 1, d['counts'])
    check('9-1 폴더의 확장 속성(프로필 주소)을 모을 곳 폴더로 — 있는 다른 값은 덮지 않는다',
          xa(str(tb / 'bob')).get('com.hanishiki.profile_url') == b'https://p/bob' and xa(str(tb / 'carol')).get('com.hanishiki.profile_url') == b'https://p/carol'
          and xa(str(tb / 'dave')).get('com.hanishiki.profile_url') == b'https://p/dave-T', (xa(str(tb / 'bob')), xa(str(tb / 'carol')), xa(str(tb / 'dave'))))
    check('9-1 비운 폴더 — 모을 곳 폴더에 같은 값이 있으면 지우고(carol), 없거나 다르면 남긴다(dave)',
          not (A / 'bluesky' / 'carol').exists() and (A / 'bluesky' / 'dave').is_dir() and not os.listdir(A / 'bluesky' / 'dave')
          and xa(str(A / 'bluesky' / 'dave')).get('com.hanishiki.profile_url') == b'https://p/dave-A',
          sorted(os.listdir(A / 'bluesky')) if (A / 'bluesky').is_dir() else '받은 곳의 bluesky 폴더가 통째로 지워짐')
    d, _p = go('undo', [], T)
    check('9-1 되돌리기 — 지운 폴더를 확장 속성과 함께 되살린다 · 파일은 확장 속성 그대로 제자리',
          d['ok'] and xa(str(A / 'bluesky' / 'carol')).get('com.hanishiki.profile_url') == b'https://p/carol'
          and xa(str(p_new)) == want_new and (A / 'bluesky' / 'carol' / 'c.jpg').exists(), (d, xa(str(A / 'bluesky' / 'carol'))))
    check('9-1 되돌리기 — 이 판이 모을 곳에 단 확장 속성은 뗀다(있던 값은 그대로)', xa(str(tb / 'bob' / 'same.jpg')) == {}
          and 'com.hanishiki.profile_url' not in xa(str(tb / 'bob')) and not (tb / 'carol').exists()
          and xa(str(tb / 'dave')).get('com.hanishiki.profile_url') == b'https://p/dave-T', (xa(str(tb / 'bob' / 'same.jpg')), xa(str(tb / 'bob'))))
    # copyfile(3) 이 없는 곳 — 확장 속성을 하나씩 옮긴다
    q = mk(R / 'cf' / 'q.jpg', b'Q')
    sx(str(q), 'com.hanishiki.exif', b'1')
    real_sys = getattr(org, '_sys', None)
    sysc = real_sys() if real_sys else None

    class NoCopyfile:
        def __getattr__(self, n):
            return getattr(sysc, n)

        @staticmethod
        def copyfile(*_a):
            return -1
    org._sys, org._lib = (lambda: NoCopyfile()), (lambda: None)
    try:
        how = org.clone_or_copy(str(q), str(R / 'cf' / 'q2.jpg'))
    finally:
        org._lib = real_lib
        if real_sys:
            org._sys = real_sys
        else:
            del org._sys
    check('9-1 copyfile 이 안 되면 확장 속성을 하나씩 옮긴다', how == 'copy' and xa(str(R / 'cf' / 'q2.jpg')) == {'com.hanishiki.exif': b'1'},
          xa(str(R / 'cf' / 'q2.jpg')))

    # ── 6. 미리 살피는 중의 멈춤 — 판 숫자 없이 planStop
    X = R / 'planstop'
    for i in range(30):
        mk(X / 'A' / 'tumblr' / ('b%02d' % i) / 'p.jpg', b'P%d' % i)
    mk(X / 'T' / 'tumblr' / 'b00' / 'p.jpg', b'P0')
    real_walk = cons.Plan.walk

    def walk_stop(self, src, plat, top):
        org.STOP.set()
        return real_walk(self, src, plat, top)
    cons.Plan.walk = walk_stop
    try:
        d, plan = go('run', [(X / 'A', 'A')], X / 'T')
        d2, plan2 = go('plan', [(X / 'A', 'A')], X / 'T')
    finally:
        cons.Plan.walk = real_walk
        org.STOP.clear()
    check('9-6 미리 살피다 멈춤 — planStop · 판 숫자 없음(미리 본 수를 보내지 않음) · runId 없음 · 한 일 없음',
          not d['ok'] and d.get('planStop') and d.get('stopped') and d['counts'] == {} and not d.get('runId') and plan['stopped']
          and not cons.journals(str(X / 'T')) and files(X / 'T') == ['tumblr/b00/p.jpg'], (d, files(X / 'T')))
    check('9-6 미리 보기의 멈춤도 planStop', d2.get('planStop') and d2['counts'] == {}, d2)

    # ── 7. 끝난 판을 이어 하기 — 그 판의 진짜 상태(finished · did · undone)를 runId 와 함께
    X = R / 'finished'
    mk(X / 'A' / 'fanbox' / 'cr' / 'f.jpg', b'F')
    d, _p = go('run', [(X / 'A', 'A')], X / 'T')
    rid = d.get('runId')
    r1, _p = go('resume', [], X / 'T', runId=rid)
    check('9-7 끝난 판을 이어 하기 — runId · finished · 일지로 잰 did(둔 것 있음) · 받은 곳 · 플랫폼', not r1['ok'] and r1.get('runId') == rid
          and r1.get('finished') and r1.get('did') is True and not r1.get('undone') and not r1.get('stopped')
          and r1.get('sources') == [str(X / 'A')] and 'fanbox' in r1.get('platforms', []), r1)
    go('undo', [], X / 'T', runId=rid)
    r2, _p = go('resume', [], X / 'T', runId=rid)
    check('9-7 되돌린 판을 이어 하기 — undone 으로 알린다', r2.get('runId') == rid and r2.get('finished') and r2.get('undone'), r2)
    r3, _p = go('resume', [], X / 'T', runId='20990101-000000-deadbeef')
    check('9-7 기록이 없는 판 — gone(이어 하거나 되돌릴 것 없음)', r3.get('gone') and r3.get('undone') and r3.get('did') is False, r3)
    r4, _p = go('resume', [], X / 'T')
    check('9-7 runId 없이 — 예전처럼 이어 할 것이 없다고만', not r4.get('runId') and '이어 할 합치기가 없습니다' in r4.get('why', ''), r4)

    if not XL:
        return
    from openpyxl.chart import BarChart, Reference

    # ── 2. 차트 시트 · 줄 높이 · 숨김
    X = R / 'chart'
    A, T = X / 'A', X / 'T'

    def ledger(p, ids, chart=False, dims=False, long_at=None):
        p.parent.mkdir(parents=True, exist_ok=True)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(['id', 'title', 'article_text'])
        for i in ids:
            ws.append([str(i), 't%d' % i, 'a%d' % i])
        if long_at is not None:
            c = ws.cell(row=long_at, column=3)
            c._value, c.data_type = 'L' * 50000, 's'   # ★ openpyxl 은 값을 넣을 때 자른다 — 수집기(QXlsx)처럼 통째로
        if dims:
            ws.row_dimensions[2].hidden = True
            ws.row_dimensions[3].height = 60
        if chart:
            cs = wb.create_chartsheet('Chart')
            ch = BarChart()
            ch.add_data(Reference(ws, min_col=1, min_row=1, max_row=3))
            cs.add_chart(ch)
        wb.save(p)
        return p
    tl = ledger(T / 'pixiv' / '123_complete.xlsx', [1, 2], chart=True)
    ledger(A / 'pixiv' / '123_complete.xlsx', [1, 2, 3])
    tt = ledger(T / 'tumblr' / 'blog' / 'blog_complete.xlsx', [1, 2, 3], dims=True)
    ledger(A / 'tumblr' / 'blog' / 'blog_complete.xlsx', [1, 2, 3, 4])
    d, _p = go('run', [(A, 'A')], T, mode='move')
    wb = openpyxl.load_workbook(tl)
    wt = openpyxl.load_workbook(tt)
    check('9-2 차트 시트가 있는 장부 — 시트(차트 시트 포함)를 그대로 두고 합친다 · 받은 곳은 휴지통으로',
          d['ok'] and wb.sheetnames == ['Sheet', 'Chart'] and [r[0] for r in wb['Sheet'].iter_rows(min_row=2, values_only=True)] == ['1', '2', '3']
          and not (A / 'pixiv' / '123_complete.xlsx').exists(), (d, wb.sheetnames))
    ws = wt.active
    check('9-2 줄 높이 · 숨김 — 그대로', ws.row_dimensions[2].hidden and ws.row_dimensions[3].height == 60
          and [r[0] for r in ws.iter_rows(min_row=2, values_only=True)] == ['1', '2', '3', '4'],
          (ws.row_dimensions[2].hidden, ws.row_dimensions[3].height))
    p0 = ledger(X / 'u' / 'rows.xlsx', [1, 2], dims=True)
    check('9-2 줄 꾸밈이 있는 시트는 흘려 쓰지 않는다(_sheet_meta None) · 없는 시트는 흘려 쓴다',
          cons._sheet_meta(str(p0), 'xl/worksheets/sheet1.xml') is None
          and cons._sheet_meta(str(ledger(X / 'u' / 'plain.xlsx', [1, 2])), 'xl/worksheets/sheet1.xml') is not None)
    # 확인(verify) — 시트 · 줄 꾸밈이 달라지면 잡는다
    pc = ledger(X / 'u' / 'c.xlsx', [1, 2], chart=True)
    pn = ledger(X / 'u' / 'n.xlsx', [1, 2])
    src = ledger(X / 'u' / 's.xlsx', [1])
    want = {'header': ['id', 'title', 'article_text'], 'keys': {'1', '2'}, 'rows': 2, 'sheet': 'Sheet', 'hrow': 1, 'kcols': [0], 'name': 'c.xlsx',
            'sheets': ['Sheet', 'Chart'], 'dst': str(pc), 'spath': 'xl/worksheets/sheet1.xml'}
    bad1, _g = cons.coverage(str(src), str(pn), want, check=True)
    bad2, _g = cons.coverage(str(src), str(pn), dict(want, sheets=['Sheet'], dst=str(p0)), check=True)
    bad3, _g = cons.coverage(str(src), str(pn), dict(want, sheets=['Sheet'], dst=str(pn)), check=True)
    check('9-2 확인 — 차트 시트가 빠지면 · 줄 높이 · 숨김이 달라지면 맞지 않는다(같으면 맞음)',
          '시트가 달라졌습니다' in bad1 and '줄의 높이' in bad2 and bad3 == '', (bad1, bad2, bad3))

    # ── 3. 32,767자를 넘는 칸 — 다시 쓰지 않고 옆에 둔다(받은 곳 그대로)
    X = R / 'long'
    A, T = X / 'A', X / 'T'
    t1 = ledger(T / 'twitter' / 'al' / 'al_likes.xlsx', [1, 2], long_at=2)
    ledger(A / 'twitter' / 'al' / 'al_likes.xlsx', [1, 2, 3])
    t2 = ledger(T / 'twitter' / 'bo' / 'bo_likes.xlsx', [1, 2])
    ledger(A / 'twitter' / 'bo' / 'bo_likes.xlsx', [1, 2, 3], long_at=4)
    b1, b2 = t1.read_bytes(), t2.read_bytes()
    d, _p = go('run', [(A, 'A')], T, mode='move')
    kept = [e for e in EVENTS if e['ev'] == 'xlsx' and e.get('kept_as')]
    check('9-3 모을 곳 · 받은 곳의 긴 칸 — 합치지 않는다(모을 곳 장부 바이트 그대로 · 받은 곳 장부 그대로 · 옆에 (from A))',
          t1.read_bytes() == b1 and t2.read_bytes() == b2 and (A / 'twitter' / 'al' / 'al_likes.xlsx').exists()
          and (A / 'twitter' / 'bo' / 'bo_likes.xlsx').exists() and (T / 'twitter' / 'al' / 'al_likes (from A).xlsx').exists()
          and (T / 'twitter' / 'bo' / 'bo_likes (from A).xlsx').exists() and len(kept) == 2
          and all('32,767' in e.get('why', '') for e in kept), (d['counts'], kept))
    fa = T / 'twitter' / 'bo' / 'bo_likes (from A).xlsx'
    n_full = 0
    if fa.exists():
        full = openpyxl.load_workbook(fa, read_only=True)
        n_full = len(next(full.active.iter_rows(min_row=4, values_only=True))[2])
        full.close()
    check("9-3 옆에 둔 '(from A)' 는 글 전체(5만 자)", n_full == 50000, n_full)
    # 담겼나 보기 — 잘린 칸은 담기지 않은 것으로
    sl = ledger(X / 'u' / 'src.xlsx', [1, 2], long_at=3)
    cut = ledger(X / 'u' / 'cut.xlsx', [1, 2])
    wb = openpyxl.load_workbook(cut)
    wb.active.cell(row=3, column=3).value = 'L' * 50000   # openpyxl 이 32,767자로 자른다(예전 합치기와 같다)
    wb.save(cut)
    gaps = cons.coverage(str(sl), str(cut), {'header': ['id', 'title', 'article_text'], 'keys': {'1', '2'}, 'rows': 2, 'sheet': 'Sheet', 'hrow': 1,
                                             'kcols': [0], 'name': 'cut.xlsx'})
    check('9-3 담겼나 보기 — 32,767자로 잘린 칸은 담기지 않은 것으로', any('잘린' in g for g in gaps), gaps)


def regressions10(check, work: Path) -> None:
    """검토 10회차(2026-12-19) — 1 이어 하기의 맞추기(_reconcile)가 다른 디스크 옮기기의 받은 곳 것을 확장 속성 확인 없이 휴지통으로 ·
    2 흘려 쓴 장부에 <dimension> 이 없어 QXlsx 가 칸 수를 0 으로 읽었다(트위터 수집기의 다음 저장이 22~38칸을 지움)."""
    import zipfile
    R = work / 'regr10'
    shutil.rmtree(R, ignore_errors=True)
    trash = trash_in(R)
    cons.trash_dir_for = lambda p: str(trash)
    xa, sx = _t_xattrs, _t_setx

    def exdev(_s, _d):
        raise OSError(errno.EXDEV, 'cross-device')

    # ── 1. 확장 속성을 받지 않는 디스크로 옮기다(다른 디스크) 'done' 전에 죽음 → 이어 하기는 받은 곳 것을 휴지통으로 보내지 않는다
    X = R / 'reconcile_xattr'
    A, T = X / 'A', X / 'T'
    WF = b'bplist00\xa1\x01_\x10\x1ehttps://bsky.app/p/rv10\x08\n\x00\x00\x00\x00\x00\x00\x01\x01'
    src = mk(A / 'bluesky' / 'bob' / 'x.jpg', b'X-RV10')
    sx(str(src), 'com.apple.metadata:kMDItemWhereFroms', WF)
    want_x = xa(str(src))
    real_mr, real_lib, real_cm = cons._move_rename, org._lib, org.copy_meta
    real_set = org.set_xattr

    def set_x(path, name, value):   # 모을 곳 디스크는 확장 속성을 받지 않는다(이름 붙은 흐름이 없는 SMB 등)
        if str(path).startswith(str(T)):
            raise OSError(errno.ENOTSUP, 'Operation not supported', str(path))
        return real_set(path, name, value)
    cons._move_rename, org._lib, org.copy_meta, org.set_xattr = exdev, (lambda: None), (lambda s, d: None), set_x
    undo_kill = _kill_on('move')
    killed = False
    try:
        try:
            cons.handle(dict(cmd='run', target=str(T), mode='move', sources=[{'path': str(A), 'label': 'A'}]))
        except KeyboardInterrupt:
            killed = True
    finally:
        undo_kill()
    try:
        jp = cons.journals(str(T))[0]
        _m, ents = cons.read_journal(jp)
        st = [e.get('state') for e in ents.values() if e.get('op') == 'move' and e.get('state') != 'void']
        check('10-1 (준비) 모을 곳에 사본(확장 속성 없음)을 둔 채 끊김 — 받은 곳은 그대로 · 일지는 start', killed and src.exists()
              and (T / 'bluesky' / 'bob' / 'x.jpg').exists() and xa(str(T / 'bluesky' / 'bob' / 'x.jpg')) == {} and st == ['start'], st)
        EVENTS.clear()
        d = cons.handle(dict(cmd='resume', target=str(T), sources=[]))
        _m, ents = cons.read_journal(jp)
        mv = [e for e in ents.values() if e.get('op') == 'move' and e.get('state') != 'void']
        check('10-1 이어 하기 — 받은 곳 것(확장 속성을 가진 유일한 파일)을 휴지통으로 보내지 않고 알린다 · 일지는 done(trash 없음)',
              src.exists() and xa(str(src)) == want_x and not (trash / 'x.jpg').exists()
              and [e.get('state') for e in mv] == ['done'] and not mv[0].get('trash')
              and any('확장 속성' in m and str(src) in m for m in logs('warning')), (d, mv, logs('warning')))
        d, _p = go('undo', [], T)
        check('10-1 되돌리기 — 모을 곳의 사본만 치우고 받은 곳 것은 확장 속성 그대로', d['ok'] and src.exists() and xa(str(src)) == want_x
              and not (T / 'bluesky' / 'bob' / 'x.jpg').exists(), d)
    finally:
        cons._move_rename, org._lib, org.copy_meta, org.set_xattr = real_mr, real_lib, real_cm, real_set
    # 받는 디스크면 예전처럼 휴지통으로(확장 속성이 사본에 다 있다)
    X = R / 'reconcile_xattr_ok'
    A, T = X / 'A', X / 'T'
    src = mk(A / 'bluesky' / 'bob' / 'y.jpg', b'Y-RV10')
    sx(str(src), 'com.apple.metadata:kMDItemWhereFroms', WF)
    cons._move_rename, org._lib = exdev, (lambda: None)
    undo_kill = _kill_on('move')
    try:
        try:
            cons.handle(dict(cmd='run', target=str(T), mode='move', sources=[{'path': str(A), 'label': 'A'}]))
        except KeyboardInterrupt:
            pass
    finally:
        undo_kill()
        cons._move_rename, org._lib = real_mr, real_lib
    # Runner.attempt 가 trash 까지 했을 수도 있으니 받은 곳이 남은 판만 본다(죽인 곳은 'done' 직전 — 휴지통으로 보낸 뒤)
    if src.exists():
        cons.handle(dict(cmd='resume', target=str(T), sources=[]))
    check('10-1 확장 속성이 사본에 다 있으면 받은 곳 것은 휴지통으로(옮기기 마저)', not src.exists()
          and xa(str(T / 'bluesky' / 'bob' / 'y.jpg')) == xa(str(trash / 'y.jpg')) != {}, sorted(os.listdir(trash)) if trash.exists() else None)

    # ── 4. 못 옮긴 캡쳐(임시 디스크)의 옆 기록 — 옮기기 뒤 dest 를 모을 곳의 같은 자리로 · 되돌리면 예전 자리로
    X = R / 'staged'
    A, T, B, CAP = X / 'A', X / 'T', X / 'B', X / 'cap'
    mk(A / 'twitter' / 'alice' / 'media' / 'tweets' / 'a.jpg', b'A1')
    mk(A / 'pixiv' / '1_p' / 'p.jpg', b'P1')
    mk(B / 'twitter' / 'zed' / 'z.jpg', b'Z1')
    os.symlink(str(A), str(X / 'A-link'))   # 다른 철자(링크)로 적힌 옆 기록

    def stage(name, dest):
        mk(CAP / name, b'<html>' + name.encode())
        (CAP / (name + '.dest.json')).write_text(json.dumps({'dest': str(dest), 'url': 'https://x.invalid/' + name, 'bytes': 9}))
        return CAP / (name + '.dest.json')
    s1 = stage('1_cap.html', A / 'twitter' / 'alice' / 'captures' / 'cap.html')
    s2 = stage('2_cap.html', X / 'A-link' / 'x' / 'alice' / 'captures' / 'likes' / 'l.html')   # 옛 이름 x · 링크 철자
    s3 = stage('3_cap.html', A / 'pixiv' / '1_p' / 'captures' / 'p.html')                      # 합치지 않은 플랫폼
    s4 = stage('4_cap.html', B / 'twitter' / 'zed' / 'captures' / 'z.html')                    # 다른 받은 곳
    before = {p: json.loads(p.read_text()) for p in (s1, s2, s3, s4)}
    d, _p = go('run', [(A, 'A')], T, mode='move', platforms=['twitter'], staged_dirs=[str(CAP)])
    got = {p: json.loads(p.read_text()) for p in (s1, s2, s3, s4)}
    check('10-4 옮기기 뒤 — 옮긴 받은 곳 안의 캡쳐 자리를 모을 곳의 같은 자리로(옛 이름 x · 링크 철자도) · 나머지 기록(url)은 그대로',
          d['ok'] and got[s1]['dest'] == str(T / 'twitter' / 'alice' / 'captures' / 'cap.html')
          and got[s2]['dest'] == str(T / 'twitter' / 'alice' / 'captures' / 'likes' / 'l.html')
          and got[s1]['url'] == before[s1]['url'] and d['counts'].get('staged') == 2, (d['counts'], got[s1], got[s2]))
    check('10-4 합치지 않은 플랫폼 · 다른 받은 곳의 캡쳐는 그대로 · 임시 파일 없음', got[s3] == before[s3] and got[s4] == before[s4]
          and not [n for n in os.listdir(CAP) if n.endswith('.part')], sorted(os.listdir(CAP)))
    d, _p = go('undo', [], T)
    got = {p: json.loads(p.read_text()) for p in (s1, s2, s3, s4)}
    check('10-4 되돌리기 — 고친 자리를 예전 값으로', d['ok'] and got == before, (d, got[s1]))
    # 복사는 고치지 않는다(받은 곳이 그대로 있다)
    d, _p = go('run', [(A, 'A')], X / 'T2', mode='copy', platforms=['twitter'], staged_dirs=[str(CAP)])
    check('10-4 복사 — 옆 기록은 그대로', d['ok'] and json.loads(s1.read_text()) == before[s1], json.loads(s1.read_text()))
    # 이어 하기 — 옆 기록을 고친 뒤 'done' 전에 끊김 → 맞춘 뒤 되돌리면 예전 값
    T3 = X / 'T3'
    undo_kill = _kill_on('staged')
    try:
        try:
            cons.handle(dict(cmd='run', target=str(T3), mode='move', platforms=['twitter'], staged_dirs=[str(CAP)],
                             sources=[{'path': str(A), 'label': 'A'}]))
        except KeyboardInterrupt:
            pass
    finally:
        undo_kill()
    mid = json.loads(s1.read_text())['dest']
    EVENTS.clear()
    cons.handle(dict(cmd='resume', target=str(T3), sources=[], staged_dirs=[str(CAP)]))
    _m, ents = cons.read_journal(cons.journals(str(T3))[0])
    st = sorted(e.get('state') for e in ents.values() if e.get('op') == 'staged')
    d, _p = go('undo', [], T3)
    check('10-4 끊긴 옆 기록 고치기 — 이어 하기가 끝난 것으로 맞추고 되돌리기가 예전 값으로', mid == str(T3 / 'twitter' / 'alice' / 'captures' / 'cap.html')
          and 'start' not in st and json.loads(s1.read_text())['dest'] == before[s1]['dest'], (mid, st, json.loads(s1.read_text())))

    if not XL:
        return
    # ── 2. 시트 크기(<dimension>) — 흘려 쓴 장부 · 통째로 쓴 장부 모두 실제 범위로 · 확인이 없는 것을 잡는다
    X = R / 'dimension'
    H = list(cons.TWEET_COLUMNS)

    def full_rows(ids):
        return [{h: ('%d' % (1000 + i) if h == 'id' else '2025-01-%02d 00:00:00' % i if h == 'created_at' else '%s-%d' % (h, i))
                 for h in H} for i in ids]
    t = _tw_ledger(X / 'T' / 'twitter' / 'al' / 'al_complete.xlsx', H, full_rows([9, 7, 5]))
    _tw_ledger(X / 'A' / 'twitter' / 'al' / 'al_complete.xlsx', H, full_rows([8, 6]))
    meta = cons._sheet_meta(str(t), 'xl/worksheets/sheet1.xml')
    d, _p = go('run', [(X / 'A', 'A')], X / 'T', mode='move')

    def dim_of(p):
        with zipfile.ZipFile(p) as zf:
            m = __import__('re').search(rb'<dimension ref="([^"]+)"/>', zf.read('xl/worksheets/sheet1.xml')[:4000])
            return m.group(1).decode() if m else None
    check('10-2 흘려 쓴 트위터 장부(38칸) — <dimension ref="A1:AL6"/> · 받은 곳은 휴지통으로', meta is not None and d['ok']
          and dim_of(t) == 'A1:AL6' and cons.dimension_bad(str(t)) == '' and not (X / 'A' / 'twitter' / 'al' / 'al_complete.xlsx').exists(),
          (dim_of(t), d['counts']))
    with zipfile.ZipFile(t) as zf:
        x = zf.read('xl/worksheets/sheet1.xml')
        zip64 = any(i.extra for i in zf.infolist())
    check('10-2 크기는 스키마 자리(sheetPr 뒤 · sheetViews 앞) · zip64 를 쓰지 않는다(QXlsx 가 못 읽음)',
          x.index(b'</sheetPr>') < x.index(b'<dimension') < x.index(b'<sheetViews') and not zip64)
    # 크기가 없는 장부 — 확인(coverage check · verify_xlsx)이 잡는다
    nod = X / 'u' / 'nodim.xlsx'
    nod.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook(write_only=True)
    ws = wb.create_sheet('Sheet')
    ws.append(['id', 'text'])
    ws.append(['1', 'a'])
    wb.save(nod)
    src_l = ledger_src = X / 'u' / 'src.xlsx'
    wb = openpyxl.Workbook()
    wb.active.append(['id', 'text'])
    wb.active.append(['1', 'a'])
    wb.save(src_l)
    want = {'header': ['id', 'text'], 'keys': {'1'}, 'rows': 1, 'sheet': 'Sheet', 'hrow': 1, 'kcols': [0], 'name': 'nodim.xlsx'}
    bad, _g = cons.coverage(str(ledger_src), str(nod), want, check=True)
    check('10-2 확인 — <dimension> 이 없는 장부는 맞지 않는다(coverage check · verify_xlsx)', dim_of(nod) is None
          and 'dimension' in bad and 'dimension' in cons.verify_xlsx(str(nod), want), bad)
    b0 = nod.read_bytes()
    changed = cons.fix_dimensions(str(nod))
    check('10-2 fix_dimensions — 없는 크기를 달고(A1:B2) · 두 번째는 그대로 · 임시 파일 없음', changed and dim_of(nod) == 'A1:B2'
          and not cons.fix_dimensions(str(nod)) and not os.path.exists(str(nod) + cons.DIM_TMP)
          and cons.coverage(str(ledger_src), str(nod), want, check=True)[0] == '' and b0 != nod.read_bytes(), dim_of(nod))
    # 틀린 크기(A1 만 적은 것) · 접두가 붙은 네임스페이스 · r= 없는 칸
    wrong = X / 'u' / 'wrong.xlsx'
    shutil.copy(nod, wrong)
    _set_dimension(wrong, 'A1')
    pre = X / 'u' / 'prefixed.xlsx'
    with zipfile.ZipFile(nod) as zin, zipfile.ZipFile(pre, 'w', zipfile.ZIP_DEFLATED) as zout:
        for i in zin.infolist():
            b = zin.read(i)
            if i.filename == 'xl/worksheets/sheet1.xml':
                b = (b'<x:worksheet xmlns:x="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><x:sheetPr/><x:sheetData>'
                     b'<x:row><x:c t="inlineStr"><x:is><x:t>a</x:t></x:is></x:c><x:c/><x:c t="inlineStr"><x:is><x:t>b</x:t></x:is></x:c></x:row>'
                     b'<x:row r="4"><x:c r="B4"/></x:row></x:sheetData></x:worksheet>')
            zout.writestr(i, b)
    cons.fix_dimensions(str(wrong))
    cons.fix_dimensions(str(pre))
    with zipfile.ZipFile(pre) as zf:
        px = zf.read('xl/worksheets/sheet1.xml')
    gap = X / 'u' / 'gap.xlsx'
    wb = openpyxl.Workbook(write_only=True)
    ws = wb.create_sheet('Sheet')
    ws.append([])
    ws.append([None, 'b2', None, 'd2'])
    ws.append([None, None, 'c3'])
    ws.append([])
    wb.save(gap)
    cons.fix_dimensions(str(gap))
    check('10-2 빈 줄 · 왼쪽이 빈 칸 — 실제 칸의 범위(B2:D3)', dim_of(gap) == 'B2:D3' and cons.dimension_bad(str(gap)) == '', dim_of(gap))
    check('10-2 틀린 크기는 고치고 · 접두 네임스페이스는 같은 접두로 sheetPr 뒤에 · r= 없는 칸도 센다(A1:C4)',
          dim_of(wrong) == 'A1:B2' and b'<x:sheetPr/><x:dimension ref="A1:C4"/><x:sheetData>' in px, (dim_of(wrong), px[:200]))


def regressions11(check, work: Path) -> None:
    """검토 11회차(2026-12-19) — 1 _sheet_extent 가 1MB 조각 경계가 마지막 줄의 <row> 꼬리표와 첫 칸 사이에 오면 그 줄을 빠뜨렸다
    (fix_dimensions 가 한 줄 짧은 <dimension> 을 쓰거나, 바이트가 밀린 뒤의 확인이 '크기가 다름' 으로 합치기를 버렸다)."""
    import zipfile
    R = work / 'regr11'
    shutil.rmtree(R, ignore_errors=True)
    R.mkdir(parents=True)
    B = 1 << 20
    NS = b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'

    def cells(r: int, cols: str, pad: bytes = b'') -> bytes:
        return b''.join(b'<c r="%s%d" t="inlineStr"><is><t>%s</t></is></c>' % (c.encode(), r, (pad if c == cols[0] else b'v'))
                        for c in cols)

    def sheet_last_row_at(off: int, nrows: int = 47, cols: str = 'ABCDEFG', dim: bytes = b'') -> bytes:
        """마지막 줄의 <row r="N"> 꼬리표가 바이트 B+off 에서 끝나게 첫 칸의 글을 늘린 시트 XML."""
        head = NS + dim + b'<sheetData>'
        mid = b''.join(b'<row r="%d">' % r + cells(r, cols) + b'</row>' for r in range(2, nrows))
        last = b'<row r="%d">' % nrows
        r1 = lambda pad: b'<row r="1">' + cells(1, cols, pad) + b'</row>'   # noqa: E731
        pad = B + off - len(head + r1(b'') + mid + last)
        body = head + r1(b'P' * pad) + mid + last
        assert len(body) == B + off, (len(body), B + off)
        return body + cells(nrows, cols) + b'</row></sheetData></worksheet>'

    def put(name: str, xml: bytes) -> Path:
        p = R / name
        with zipfile.ZipFile(p, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('xl/worksheets/sheet1.xml', xml)
        return p

    got = {}
    for off in (0, -1, -3, -10, -30, 5):
        p = put('last%d.xlsx' % off, sheet_last_row_at(off))
        with zipfile.ZipFile(p) as z:
            got[off] = cons._sheet_extent(z, 'xl/worksheets/sheet1.xml')[1]
    check('장부 크기 — 1MB 조각 경계가 마지막 줄의 꼬리표 끝 · 첫 칸 안(0 · -1 · -3 · -10 · -30 · +5바이트)이어도 그 줄을 센다(A1:G47)',
          all(v == 'A1:G47' for v in got.values()), got)
    # 크기를 단 뒤의 확인 — 단 꼬리표만큼 바이트가 밀려도(경계가 어디 오든) 같은 크기로 본다
    bad = {}
    for off in (0, -1, -3, -10, -30):
        p = put('fix%d.xlsx' % off, sheet_last_row_at(off))
        cons.fix_dimensions(str(p))
        with zipfile.ZipFile(p) as z:
            dim = cons._sheet_extent(z, 'xl/worksheets/sheet1.xml')[0]
        why = cons.dimension_bad(str(p))
        if why or dim != 'A1:G47':
            bad[off] = (dim, why)
    check('장부 크기 — fix_dimensions 가 단 크기가 실제와 같고 바로 다음 확인(dimension_bad)도 맞다', not bad, bad)
    # 꼬리표 dimension 이 이미 있을 때 — 경계가 마지막 줄에 와도 '다름' 으로 보지 않는다(합치기를 버리지 않는다)
    bad = {}
    for off in (0, -3, -10):
        p = put('dim%d.xlsx' % off, sheet_last_row_at(off, dim=b'<dimension ref="A1:G47"/>'))
        why = cons.dimension_bad(str(p))
        if why:
            bad[off] = why
    check("장부 크기 — 맞는 <dimension> 을 경계 때문에 '다름' 으로 보지 않는다", not bad, bad)
    # 첫(유일한) 줄의 칸이 다음 조각으로 넘어가도 — 가장 작은 줄 번호(lo_r)로도 센다
    tag = b'<row r="5">'
    head = NS + b'<!--' + b'P' * (B - len(NS) - len(b'<!----><sheetData>') - len(tag)) + b'--><sheetData>'
    xml = head + tag + cells(5, 'BC') + b'</row></sheetData></worksheet>'
    assert len(head + tag) == B
    p = put('lo.xlsx', xml)
    with zipfile.ZipFile(p) as z:
        lo = cons._sheet_extent(z, 'xl/worksheets/sheet1.xml')[1]
    check('장부 크기 — 하나뿐인 줄의 칸이 다음 조각으로 넘어가도 그 줄(B5:C5)', lo == 'B5:C5', lo)

    # ── 4. 못 옮긴 캡쳐의 옆 기록 — 합치기가 고쳐 적으면 cons_run(앱은 이 표시가 있을 때만 없는 주인 폴더를 다시 만들지 않는다).
    #   되돌리면 예전 값(앞 판이 단 표시 포함)으로
    trash = trash_in(R)
    cons.trash_dir_for = lambda p: str(trash)
    X = R / 'staged'
    A, T, T2, CAP = X / 'A', X / 'T', X / 'T2', X / 'cap'
    mk(A / 'twitter' / 'alice' / 'media' / 'a.jpg', b'A1')
    mk(CAP / '1_cap.html', b'<html>1')
    side = CAP / '1_cap.html.dest.json'
    orig = {'dest': str(A / 'twitter' / 'alice' / 'captures' / 'c.html'), 'url': 'https://x.invalid/1', 'bytes': 7}
    side.write_text(json.dumps(orig))
    d1, _p = go('run', [(A, 'A')], T, mode='move', platforms=['twitter'], staged_dirs=[str(CAP)])
    r1 = json.loads(side.read_text())
    check("11-4 옮기기가 고쳐 적은 옆 기록에 그 판의 표시(cons_run) · 자리는 모을 곳", d1['ok'] and r1.get('cons_run') == d1.get('runId')
          and r1['dest'] == str(T / 'twitter' / 'alice' / 'captures' / 'c.html'), r1)
    d2, _p = go('run', [(T, 'T')], T2, mode='move', platforms=['twitter'], staged_dirs=[str(CAP)])
    r2 = json.loads(side.read_text())
    check('11-4 다시 옮기면 새 판의 표시', d2['ok'] and r2.get('cons_run') == d2.get('runId') and r2['dest'].startswith(str(T2)), r2)
    d3, _p = go('undo', [], T2)
    r3 = json.loads(side.read_text())
    check('11-4 뒤 판을 되돌리면 앞 판의 표시 · 자리로', d3['ok'] and r3 == r1, (r3, r1))
    d4, _p = go('undo', [], T)
    check('11-4 앞 판도 되돌리면 처음 옆 기록 그대로(표시 없음)', d4['ok'] and json.loads(side.read_text()) == orig, json.loads(side.read_text()))


def regressions12(check, work: Path) -> None:
    """검토 12회차(2026-12-19) — 1 이름 끝이 .xlsx 이기만 하면 장부로 보고 줄로 합쳤다(fanbox 글의 첨부 price_list.xlsx 가 두 판의
    섞임이 되고 '(2)' 도 없고, 옮기기면 받은 곳 것은 휴지통으로). 이제 수집기 장부의 자리 · 이름만 합치고 나머지는 보통 파일."""
    R = work / 'regr12'
    shutil.rmtree(R, ignore_errors=True)
    rtrash = trash_in(R)
    cons.trash_dir_for = lambda p: str(rtrash)
    # is_ledger — 실제 수집기의 저장 자리(그 플랫폼 폴더 아래의 폴더 · 이름)
    # (트위터 profiles/…/<대상>_profile.xlsx 는 13회차부터 '그때의 명단' — 보통 파일. regressions13 의 13-1)
    yes = [('twitter', ['alice'], 'alice_complete.xlsx'), ('twitter', ['alice'], 'alice_likes.xlsx'),
           ('bluesky', ['bob', 'excel'], 'bob_posts.xlsx'), ('bluesky', ['bob', 'excel'], 'blocks.xlsx'),
           ('instagram', ['carol', 'excel'], 'carol_complete.xlsx'), ('tumblr', ['blog', 'excel'], 'blog_photo.xlsx'),
           ('tumblr', ['blog'], 'blog.xlsx'), ('spinspin', ['t', 'excel'], 't_complete.xlsx'), ('asked', ['q', 'excel'], 'q_posts.xlsx'),
           ('discord', ['srv', 'general_1', 'excel'], 'general_messages.xlsx'), ('discord', ['srv', 'general_1'], 'general_tmp.xlsx'),
           ('pixiv', [], '123_complete.xlsx'), ('pixiv', [], '123_bookmarks_complete.xlsx'),
           ('fanbox', ['creator'], 'creator_fanbox.xlsx'), ('youtube', ['excel'], 'youtube_video.xlsx'),
           ('niconico', ['excel'], 'niconico_complete.xlsx'), ('twitter', ['Alice'], 'Alice_COMPLETE.XLSX')]
    no = [('fanbox', ['creator', 'posts', '123'], 'price_list.xlsx'), ('fanbox', ['creator', 'media', '123'], 'price_list.xlsx'),
          ('fanbox', ['creator'], 'price_list.xlsx'), ('pixiv', ['123_name'], '123_complete.xlsx'), ('pixiv', [], 'notes.xlsx'),
          ('twitter', ['alice', 'media'], 'sheet.xlsx'), ('twitter', ['alice', 'complete'], 'a.xlsx'),
          ('tumblr', ['blog', 'complete'], 'blog.xlsx'), ('discord', ['srv', 'general_1', 'messages'], 'report.xlsx'),
          ('youtube', ['video'], 'x.xlsx'), ('bluesky', ['bob', 'excel', 'old'], 'bob_posts.xlsx'), ('twitter', ['alice'], 'a.xlsx.txt')]
    bad = [c for c in yes if not cons.is_ledger(*c)] + [c for c in no if cons.is_ledger(*c)]
    check('12-1 is_ledger — 수집기 장부의 자리 · 이름만 장부(첨부 · 받은 파일 · 작가 폴더의 엑셀은 아님)', not bad, bad)
    # 12-2 쉬는 감시 알림(#cons-hold-note)이 '저장 경로 바꾸기 를 누르면' 이라 알린다 — 그 단추가 알림 안에 있어야 한다
    import re as _re
    html = (CHERNOBYL / 'resources' / 'html' / 'index.html').read_text(encoding='utf-8')
    m = _re.search(r'<div class="cons-after" id="cons-hold-note" hidden>(.*?)</div>', html, _re.S)
    # ★ 13회차 — 그 단추는 감시를 쉬게 한 판으로 바꾸는 consolidateHoldRepath(마지막 합치기가 아니라)
    check("12-2 쉬는 감시 알림 안에 '저장 경로 바꾸기' 단추(consolidateHoldRepath)", bool(m) and _re.search(
        r'<button[^>]*id="cons-hold-repath-btn"[^>]*onclick="consolidateHoldRepath\(\)"', m.group(1)) is not None, m.group(1)[:300] if m else None)
    if not XL:
        return

    def trashed():
        return sorted(os.listdir(rtrash)) if rtrash.exists() else []
    # fanbox 글의 첨부 — 같은 이름 · 다른 내용. 복사 · 옮기기 모두 줄로 섞지 않고 'price_list (2).xlsx'
    for mode in ('copy', 'move'):
        X = R / mode
        A, T = X / 'A', X / 'T'
        for sub in ('posts', 'media'):
            ta = wb_write(T / 'fanbox' / 'creator' / sub / '123' / 'price_list.xlsx', ['ID', 'Item', 'Price'], [[1, 'A', 100], [2, 'B', 200]])
            sa = wb_write(A / 'fanbox' / 'creator' / sub / '123' / 'price_list.xlsx', ['ID', 'Item', 'Price'], [[1, 'A', 90], [3, 'C', 300]])
        tb, sb = ta.read_bytes(), sa.read_bytes()
        # 진짜 장부는 그대로 줄로 합친다
        wb_write(T / 'fanbox' / 'creator' / 'creator_fanbox.xlsx', ['ID', 'Title'], [['1', 'one']])
        wb_write(A / 'fanbox' / 'creator' / 'creator_fanbox.xlsx', ['ID', 'Title'], [['2', 'two']])
        done, _p = go('run', [(A, 'A')], T, mode=mode, platforms=['fanbox'])
        okf = True
        for sub in ('posts', 'media'):
            d = T / 'fanbox' / 'creator' / sub / '123'
            okf = okf and (d / 'price_list.xlsx').read_bytes() == tb and (d / 'price_list (2).xlsx').read_bytes() == sb
        check('12-1 첨부 엑셀(%s) — 모을 곳 것 그대로 · 받은 곳 것은 price_list (2).xlsx(같은 바이트) · 줄을 섞지 않음' % mode,
              done['ok'] and okf and done['counts']['conflict'] == 2 and done['counts']['merged'] == 1, done['counts'])
        ids = sorted(str(r[0][0]) for r in wb_rows(T / 'fanbox' / 'creator' / 'creator_fanbox.xlsx'))
        check('12-1 같은 판의 진짜 장부(<크리에이터>/<대상>_fanbox.xlsx)는 줄로 합친다(%s)' % mode, ids == ['1', '2'], ids)
        if mode == 'move':
            check('12-1 옮기기 — 첨부의 받은 곳 판은 휴지통이 아니라 (2) 로 옮겨졌다(내용 그대로)',
                  not (A / 'fanbox' / 'creator' / 'posts' / '123' / 'price_list.xlsx').exists() and 'price_list.xlsx' not in trashed(),
                  trashed())
        # 같은 바이트의 첨부는 '같음'
        X2 = R / (mode + '_same')
        wb_write(X2 / 'T' / 'fanbox' / 'c' / 'posts' / '1' / 'p.xlsx', ['ID'], [[1]])
        (X2 / 'A' / 'fanbox' / 'c' / 'posts' / '1').mkdir(parents=True)
        shutil.copy2(X2 / 'T' / 'fanbox' / 'c' / 'posts' / '1' / 'p.xlsx', X2 / 'A' / 'fanbox' / 'c' / 'posts' / '1' / 'p.xlsx')
        d2, _p = go('run', [(X2 / 'A', 'A')], X2 / 'T', mode=mode, platforms=['fanbox'])
        check('12-1 같은 바이트의 첨부 엑셀(%s) — 같음 · (2) 없음' % mode,
              d2['ok'] and d2['counts']['merged'] == 0 and not (X2 / 'T' / 'fanbox' / 'c' / 'posts' / '1' / 'p (2).xlsx').exists(),
              d2['counts'])


def _add_part(p: Path, name: str, data: bytes, ctype: str = '') -> None:
    """xlsx(zip)에 부분 하나를 더한다(내용 형식 표에도 — ctype 이 있으면)."""
    import zipfile
    items = []
    with zipfile.ZipFile(p) as z:
        for info in z.infolist():
            items.append((info.filename, z.read(info.filename)))
    with zipfile.ZipFile(p, 'w', zipfile.ZIP_DEFLATED) as z:
        for fn, d in items:
            if fn == '[Content_Types].xml' and ctype:
                d = d.replace(b'</Types>', b'<Override PartName="/%s" ContentType="%s"/></Types>' % (name.encode(), ctype.encode()))
            z.writestr(fn, d)
        z.writestr(name, data)


def _with_textbox(p: Path, note: str) -> None:
    """장부의 첫 시트에 글상자(xdr:sp · txBody) 그림을 단다 — openpyxl 은 읽지 못하고 다시 쓰면 버린다."""
    import zipfile
    draw = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            '<xdr:twoCellAnchor><xdr:from><xdr:col>5</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>1</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>'
            '<xdr:to><xdr:col>8</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>5</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>'
            '<xdr:sp macro="" textlink=""><xdr:nvSpPr><xdr:cNvPr id="2" name="TextBox 1"/><xdr:cNvSpPr txBox="1"/></xdr:nvSpPr>'
            '<xdr:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="100" cy="100"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr>'
            '<xdr:txBody><a:bodyPr/><a:p><a:r><a:t>%s</a:t></a:r></a:p></xdr:txBody></xdr:sp><xdr:clientData/></xdr:twoCellAnchor>'
            '</xdr:wsDr>' % note).encode()
    _add_part(p, 'xl/drawings/drawing1.xml', draw, 'application/vnd.openxmlformats-officedocument.drawing+xml')
    rels = (b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            b'<Relationship Id="rIdDr1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing" '
            b'Target="../drawings/drawing1.xml"/></Relationships>')
    with zipfile.ZipFile(p) as z:
        has_rels = 'xl/worksheets/_rels/sheet1.xml.rels' in z.namelist()
    if has_rels:
        _rewrite_member(p, 'xl/worksheets/_rels/sheet1.xml.rels', lambda d: d.replace(b'</Relationships>', rels.split(b'relationships">', 1)[1]))
    else:
        _add_part(p, 'xl/worksheets/_rels/sheet1.xml.rels', rels)

    def sheet(d: bytes) -> bytes:
        if b'xmlns:r=' not in d.split(b'>', 2)[1]:
            d = d.replace(b'<worksheet ', b'<worksheet xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" ', 1)
        return d.replace(b'</worksheet>', b'<drawing r:id="rIdDr1"/></worksheet>')
    _rewrite_member(p, 'xl/worksheets/sheet1.xml', sheet)


def _zip_text(p: Path) -> bytes:
    import zipfile
    with zipfile.ZipFile(p) as z:
        return b''.join(z.read(n) for n in z.namelist())


def _cell_xml(p: Path, ref: str) -> str:
    """시트 XML 의 그 칸(<c r="ref" …>…</c>) — QXlsx 가 읽는 그대로의 꼴(t= 가 없으면 수, t="s"/"inlineStr"/"str" 이면 글)."""
    import re as _re
    import zipfile
    with zipfile.ZipFile(p) as z:
        x = z.read('xl/worksheets/sheet1.xml').decode('utf-8')
    m = _re.search(r'<c r="%s"[^>]*?(?:/>|>.*?</c>)' % ref, x, _re.S)
    return m.group(0) if m else ''


def _is_num_cell(xml: str, v: str) -> bool:
    import re as _re
    t = _re.search(r'\bt="([^"]*)"', xml.split('>', 1)[0])
    return bool(xml) and (t is None or t.group(1) == 'n') and ('<v>%s</v>' % v) in xml


def regressions13(check, work: Path) -> None:
    """검토 13회차(2026-12-19) — 1 팔로워 · 팔로잉 · 차단 같은 '그때의 명단'(블루스카이의 uri 칸 없는 엑셀 · 트위터 <대상>_followers 등)을
    줄로 합쳐 모을 곳의 옛 값이 이기고 옮기기면 새 명단을 휴지통으로 보냈다 → 보통 파일. 장부의 같은 ID 에 다른 값(블루스카이는 새 것이
    이기는 수집기)은 담기지 않은 것으로. 붙인 줄의 수는 수로. 4 통째로 다시 쓰기(openpyxl)가 버리는 부분(글상자 · 그림 · extLst)이
    있는 장부는 다시 쓰지 않고 옆에 둔다."""
    R = work / 'regr13'
    shutil.rmtree(R, ignore_errors=True)
    rtrash = trash_in(R)
    cons.trash_dir_for = lambda p: str(rtrash)
    # 13-1 is_ledger — 트위터의 그때의 명단(팔로워 · 팔로잉 · 좋아요한/리트윗한 사람 · 날짜별 프로필)은 장부가 아니다
    no = [('twitter', ['alice'], 'alice_followers.xlsx'), ('twitter', ['alice'], 'alice_following.xlsx'),
          ('twitter', ['alice'], 'alice_favoriters_1234567890.xlsx'), ('twitter', ['alice'], 'alice_retweeters_1234567890.xlsx'),
          ('twitter', ['alice', 'profiles', '20260323'], 'alice_profile.xlsx'), ('twitter', ['alice', 'profiles', 'target', 'al2'], 'al2_profile.xlsx'),
          ('twitter', ['Alice'], 'Alice_FOLLOWERS.xlsx')]
    yes = [('twitter', ['alice'], 'alice_complete.xlsx'), ('twitter', ['alice'], 'alice_likes.xlsx'), ('twitter', ['alice'], 'alice_list_123.xlsx'),
           ('twitter', ['followers'], 'followers_complete.xlsx'), ('bluesky', ['bob', 'excel'], 'bob_followers.xlsx')]
    bad = [c for c in yes if not cons.is_ledger(*c)] + [c for c in no if cons.is_ledger(*c)]
    check('13-1 is_ledger — 트위터의 그때의 명단(followers · following · favoriters_<글> · retweeters_<글> · 프로필)은 장부가 아니다', not bad, bad)
    if not XL:
        return

    def trashed():
        return sorted(os.listdir(rtrash)) if rtrash.exists() else []
    BF = ['DID', 'Handle', 'Name', 'Description', 'Followers']
    TF = ['ID', 'Handle', 'Name', 'Profile URL', 'Bio', 'Followers']
    for mode in ('copy', 'move'):
        X = R / ('snap_' + mode)
        A, T = X / 'A', X / 'T'
        tb = wb_write(T / 'bluesky' / 'bob' / 'excel' / 'bob_followers.xlsx', BF, [['did:a', 'a.old', 'A', '', 10], ['did:b', 'b.old', 'B', 'old bio', 10]])
        sb = wb_write(A / 'bluesky' / 'bob' / 'excel' / 'bob_followers.xlsx', BF, [['did:b', 'b.new', 'B', 'new bio', 50], ['did:c', 'c', 'C', '', 5]])
        tk = wb_write(T / 'bluesky' / 'bob' / 'excel' / 'blocks.xlsx', ['DID', 'Handle', 'Name', 'Description', 'Avatar'], [['did:x', 'x', '', '', '']])
        sk = wb_write(A / 'bluesky' / 'bob' / 'excel' / 'blocks.xlsx', ['DID', 'Handle', 'Name', 'Description', 'Avatar'], [['did:y', 'y', '', '', '']])
        tn = wb_write(T / 'bluesky' / 'bob' / 'excel' / 'notifications.xlsx', ['URI', 'Reason', 'Read', 'Author Handle'], [['at://1', 'like', 'True', 'p']])
        sn = wb_write(A / 'bluesky' / 'bob' / 'excel' / 'notifications.xlsx', ['URI', 'Reason', 'Read', 'Author Handle'], [['at://2', 'like', 'False', 'q']])
        tt = wb_write(T / 'twitter' / 'al' / 'al_followers.xlsx', TF, [['1', 'one', 'One', '', 'old', '10']])
        st = wb_write(A / 'twitter' / 'al' / 'al_followers.xlsx', TF, [['1', 'one_new', 'One', '', 'new', '99'], ['2', 'two', 'Two', '', '', '1']])
        tp = wb_write(T / 'twitter' / 'al' / 'profiles' / '20261219' / 'al_profile.xlsx', ['screen_name', 'name', 'description'], [['al', 'Al', 'old']])
        sp = wb_write(A / 'twitter' / 'al' / 'profiles' / '20261219' / 'al_profile.xlsx', ['screen_name', 'name', 'description'], [['al', 'Al', 'new']])
        # 같은 바이트의 명단은 '같음'
        same = wb_write(T / 'twitter' / 'al' / 'al_following.xlsx', TF, [['3', 'three', '', '', '', '0']])
        (A / 'twitter' / 'al').mkdir(parents=True, exist_ok=True)
        shutil.copy2(same, A / 'twitter' / 'al' / 'al_following.xlsx')
        pairs = [(tb, sb), (tk, sk), (tn, sn), (tt, st), (tp, sp)]
        before = [(t.read_bytes(), s.read_bytes()) for t, s in pairs]
        d, plan = go('run', [(A, 'A')], T, mode=mode, platforms=['bluesky', 'twitter'])
        ok = d['ok']
        det = []
        for (t, s), (tbytes, sbytes) in zip(pairs, before):
            two = t.with_name(t.stem + ' (2)' + t.suffix)
            good = t.read_bytes() == tbytes and two.exists() and two.read_bytes() == sbytes
            if mode == 'move':
                good = good and not s.exists() and s.name not in trashed()
            else:
                good = good and s.read_bytes() == sbytes
            if not good:
                det.append(str(t.relative_to(T)))
        check('13-1 그때의 명단(%s) — 줄로 합치지 않고 모을 곳 것 그대로 · 받은 곳 것은 이름 (2)(같은 바이트)%s' % (mode, ' · 휴지통이 아니라 옮김' if mode == 'move' else ''),
              ok and not det and d['counts']['merged'] == 0 and d['counts']['kept_as'] == 0, (det, d['counts'], trashed()))
        check('13-1 같은 바이트의 명단(%s) — 같음 · (2) 없음' % mode,
              not (T / 'twitter' / 'al' / 'al_following (2).xlsx').exists() and (mode == 'copy' or not (A / 'twitter' / 'al' / 'al_following.xlsx').exists()),
              files(T / 'twitter'))
        if mode == 'copy':
            check('13-1 미리 보기 — 그때의 명단은 장부(xlsx) 갈래가 아니라 이름 겹침', plan and plan['totals']['xlsx'] == 0 and plan['totals']['conflict'] == 5,
                  plan and plan['totals'])
    # 13-1 장부의 같은 ID 에 다른 값 — 블루스카이(수집기는 새 값이 이긴다 — 어느 쪽이 새 것인지 모른다)는 담기지 않은 것으로(받은 곳 그대로 +
    #   '(from A)'), 트위터(수집기도 있던 줄의 값을 두고 빈칸만 채운다)는 모을 곳 값이 이긴다(수집기와 같은 규칙)
    X = R / 'differ'
    A, T = X / 'A', X / 'T'
    tbp = wb_write(T / 'bluesky' / 'bob' / 'excel' / 'bob_posts.xlsx', BS_HDR + ['like_count'],
                   [['Post', 'at://1', 'u1', 'old text', 'ja', '2026-01-01', 1]])
    wb_write(A / 'bluesky' / 'bob' / 'excel' / 'bob_posts.xlsx', BS_HDR + ['like_count'],
             [['Post', 'at://1', 'u1', 'edited text', 'ja', '2026-01-01', 1], ['Post', 'at://2', 'u2', 'two', 'ja', '2026-01-02', 5]])
    ttw = wb_write(T / 'twitter' / 'al' / 'al_likes.xlsx', TW_HDR, [['1', 'u1', 'one', '0', '2026-01-01'], ['2', 'u2', 'two', '3', '2026-01-02']])
    wb_write(A / 'twitter' / 'al' / 'al_likes.xlsx', TW_HDR, [['1', 'u1', 'one', '7', '2026-01-01'], ['2', 'u2', 'two (edited)', '9', '2026-01-02'],
                                                             ['3', 'u3', 'three', '1', '2026-01-03']])
    d, _p = go('run', [(A, 'A')], T, mode='move', platforms=['bluesky', 'twitter'])
    kept = [e for e in EVENTS if e['ev'] == 'xlsx' and e.get('kept_as')]
    ids = sorted(str(r[1][0]) for r in wb_rows(tbp))
    check('13-1 블루스카이 장부의 같은 ID 에 다른 값 — 새 줄은 합치되 받은 곳 장부는 휴지통이 아니라 그대로 · 옆에 (from A)',
          d['ok'] and ids == ['at://1', 'at://2'] and (A / 'bluesky' / 'bob' / 'excel' / 'bob_posts.xlsx').exists()
          and (T / 'bluesky' / 'bob' / 'excel' / 'bob_posts (from A).xlsx').exists()
          and any('다른 값' in e.get('why', '') for e in kept), (ids, d['counts'], kept))
    tw = {str(r[0][0]): [c[0] for c in r] for r in wb_rows(ttw)}
    check('13-1 트위터 장부의 같은 ID 에 다른 값 — 모을 곳 값이 이긴다(수집기 규칙 · bookmark 0 은 빈칸) · 받은 곳은 휴지통',
          sorted(tw) == ['1', '2', '3'] and tw['2'][2] == 'two' and str(tw['1'][3]) == '7' and not (A / 'twitter' / 'al' / 'al_likes.xlsx').exists(),
          (tw, d['counts']))
    # 13-1 붙인 줄 · 채운 칸의 수는 수로(QXlsx 처럼 시트 XML 을 읽어 — t= 없음 · <v>5</v>). 흘려 쓰기 · 통째로 쓰기 · 트위터 정렬 모두
    X = R / 'types'
    A, T = X / 'A', X / 'T'
    hdr = ['uri', 'text', 'like_count', 'score']
    t_s = wb_write(T / 'bluesky' / 'bob' / 'excel' / 'bob_likes.xlsx', hdr, [['at://1', 'one', None, 1.5]])
    wb_write(A / 'bluesky' / 'bob' / 'excel' / 'bob_likes.xlsx', hdr, [['at://1', 'one', 7, 1.5], ['at://2', 'two', 5, 2.25]])
    t_f = wb_write(T / 'bluesky' / 'cat' / 'excel' / 'cat_likes.xlsx', hdr, [['at://1', 'one', None, 1.5]])
    wf = openpyxl.load_workbook(t_f)
    wf.active.merge_cells('F1:G1')   # 합친 칸 — 흘려 쓰지 않고 통째로(known 부분뿐이라 다시 쓴다)
    wf.save(t_f)
    wb_write(A / 'bluesky' / 'cat' / 'excel' / 'cat_likes.xlsx', hdr, [['at://1', 'one', 7, 1.5], ['at://2', 'two', 5, 2.25]])
    thdr = ['id', 'tweet_url', 'text', 'bookmark_count', 'created_at', 'view_count']
    t_t = wb_write(T / 'twitter' / 'dd' / 'dd_likes.xlsx', thdr, [['2', 'u2', 'b', '0', '2026-01-02', None]])
    wt_ = openpyxl.load_workbook(t_t)
    wt_.active.merge_cells('H1:I1')
    wt_.save(t_t)
    wb_write(A / 'twitter' / 'dd' / 'dd_likes.xlsx', thdr, [['2', 'u2', 'b', '0', '2026-01-02', 40], ['3', 'u3', 'c', '0', '2026-01-03', 12]])
    d, _p = go('run', [(A, 'A')], T, mode='copy', platforms=['bluesky', 'twitter'])
    cs = {k: _cell_xml(t_s, k) for k in ('C2', 'C3', 'D3')}
    cf = {k: _cell_xml(t_f, k) for k in ('C2', 'C3', 'D3')}
    ct = {k: _cell_xml(t_t, k) for k in ('F2', 'F3')}
    ok_s = _is_num_cell(cs['C2'], '7') and _is_num_cell(cs['C3'], '5') and _is_num_cell(cs['D3'], '2.25')
    ok_f = _is_num_cell(cf['C2'], '7') and _is_num_cell(cf['C3'], '5') and _is_num_cell(cf['D3'], '2.25')
    ok_t = _is_num_cell(ct['F2'], '12') and _is_num_cell(ct['F3'], '40')   # created_at 내림차순 — 3 이 위
    check('13-1 붙인 줄 · 채운 빈칸의 수는 수 그대로(흘려 쓰기) — 받은 곳 5 → 5(글 "5" 아님)', d['ok'] and ok_s, cs)
    check('13-1 붙인 줄 · 채운 빈칸의 수는 수 그대로(통째로 쓰기)', ok_f, cf)
    check('13-1 붙인 줄 · 채운 빈칸의 수는 수 그대로(트위터 정렬 · 통째로)', ok_t, ct)
    # '=…' 글은 여전히 글(수식이 되지 않는다)
    X = R / 'formula'
    A, T = X / 'A', X / 'T'
    tq = wb_write(T / 'bluesky' / 'q' / 'excel' / 'q_likes.xlsx', hdr, [['at://1', 'one', 1, 1]])
    wq = openpyxl.Workbook()
    wq.active.append(hdr)
    wq.active.append(['at://2', '=1+1', 2, 2])
    wq.active['B2'].data_type = 's'
    (A / 'bluesky' / 'q' / 'excel').mkdir(parents=True)
    wq.save(A / 'bluesky' / 'q' / 'excel' / 'q_likes.xlsx')
    go('run', [(A, 'A')], T, mode='copy', platforms=['bluesky'])
    b3 = _cell_xml(tq, 'B3')
    check("13-1 '=…' 글은 붙여도 글(수식 아님)", '<f>' not in b3 and '1+1' in b3, b3)

    # 13-4 통째로 다시 쓰기가 버리는 부분이 있는 장부 — 글상자(drawing) · 시트 extLst: 다시 쓰지 않고 옆에 둔다(받은 곳 그대로)
    X = R / 'parts'
    A, T = X / 'A', X / 'T'
    tx = wb_write(T / 'bluesky' / 'bob' / 'excel' / 'bob_posts.xlsx', BS_HDR, [['Post', 'at://1', 'u1', 'one', 'ja', '2026-01-01']])
    _with_textbox(tx, 'MY IMPORTANT NOTE')
    wb_write(A / 'bluesky' / 'bob' / 'excel' / 'bob_posts.xlsx', BS_HDR, [['Post', 'at://2', 'u2', 'two', 'ja', '2026-01-02']])
    te = wb_write(T / 'tumblr' / 'blog' / 'excel' / 'blog_complete.xlsx', ['id', 'title'], [['1', 'one']])
    _rewrite_member(te, 'xl/worksheets/sheet1.xml', lambda b: b.replace(
        b'</worksheet>', b'<extLst><ext uri="{CCE6A557-97BC-4b89-ADB6-D9C93CAAB3DF}" '
        b'xmlns:x14="http://schemas.microsoft.com/office/spreadsheetml/2009/9/main"><x14:dataValidations count="0"/></ext></extLst></worksheet>'))
    wb_write(A / 'tumblr' / 'blog' / 'excel' / 'blog_complete.xlsx', ['id', 'title'], [['2', 'two']])
    bx, be = tx.read_bytes(), te.read_bytes()
    check('13-4 (준비) 글상자 · extLst 장부는 통째로 가는 꼴(_sheet_meta None) · openpyxl 은 글상자를 읽지 못한다',
          cons._sheet_meta(str(tx), 'xl/worksheets/sheet1.xml') is None and cons._sheet_meta(str(te), 'xl/worksheets/sheet1.xml') is None
          and b'MY IMPORTANT NOTE' in _zip_text(tx))
    d, _p = go('run', [(A, 'A')], T, mode='move', platforms=['bluesky', 'tumblr'])
    kept = [e for e in EVENTS if e['ev'] == 'xlsx' and e.get('kept_as')]
    check('13-4 버려질 부분이 있는 장부 — 다시 쓰지 않는다(모을 곳 바이트 그대로 · 글상자 그대로) · 받은 곳 장부 그대로 · 옆에 (from A)',
          tx.read_bytes() == bx and te.read_bytes() == be and b'MY IMPORTANT NOTE' in _zip_text(tx)
          and (A / 'bluesky' / 'bob' / 'excel' / 'bob_posts.xlsx').exists() and (A / 'tumblr' / 'blog' / 'excel' / 'blog_complete.xlsx').exists()
          and (T / 'bluesky' / 'bob' / 'excel' / 'bob_posts (from A).xlsx').exists() and (T / 'tumblr' / 'blog' / 'excel' / 'blog_complete (from A).xlsx').exists()
          and len(kept) == 2 and d['counts']['merged'] == 0, (d['counts'], kept))
    # 쓸 것(_Rebuild)을 직접 저장해도 버리지 않는다(MergeRefused)
    job = cons.merge_rows(str(A / 'tumblr' / 'blog' / 'excel' / 'blog_complete.xlsx'), str(te))[0]
    try:
        job.save(str(X / 'direct.xlsx'))
        refused = False
    except cons.MergeRefused:
        refused = True
    check('13-4 _Rebuild.save 도 버려질 부분이 있으면 MergeRefused(쓰지 않음)', refused and not (X / 'direct.xlsx').exists(), refused)


class _Far:
    """모을 곳이 다른 디스크인 것처럼 — 이름 바꾸기 · clonefile 이 안 되고 st_dev 가 다르다(빈 공간은 넉넉한 것으로)."""

    class Vfs:
        f_bavail, f_frsize = 1 << 30, 4096

    def __enter__(self):
        def exdev(_s, _d):
            raise OSError(errno.EXDEV, 'cross-device')
        self.s = (cons._move_rename, org._lib, cons._dev, os.statvfs)
        cons._move_rename, org._lib, cons._dev, os.statvfs = exdev, (lambda: None), (lambda p: -1), (lambda p: _Far.Vfs())
        return self

    def __exit__(self, *_a):
        cons._move_rename, org._lib, cons._dev, os.statvfs = self.s


def _cut_journal(jp, pred) -> None:
    """기록을 pred(줄) 인 첫 줄까지만 남긴다 — 그 뒤는 디스크가 빠지며 잃은 것."""
    keep = []
    for ln in Path(jp).read_text(encoding='utf-8').splitlines():
        keep.append(ln)
        if pred(json.loads(ln)):
            break
    Path(jp).write_text('\n'.join(keep) + '\n', encoding='utf-8')


def regressions15(check, work: Path) -> None:
    """검토 15회차(2026-12-23)의 도우미 쪽 — 0 숨은 장부의 목록 안 항목 · 1 디스크가 거절한 쓰기(fsync) · 2 모을 곳의 케이블이 빠짐 ·
    3 번호가 붙은 그때의 명단 · 4 읽지 못한 폴더 · 5 받은 곳 디스크가 빠진 채 되돌리기 · 6 끊긴 되돌리기 · 7 반쪽 기록 줄 · 8 파인더로 잠근
    파일 · 9 ~/Downloads 와 그 안의 YouTube · 10 같은 옮기기를 한 번 더 · 11 세 곳의 장부 · 12 폴더 속성 · 13 읽기 전용 받은 곳의 휴지통."""
    import fcntl
    import stat
    R = work / 'regr15'
    shutil.rmtree(R, ignore_errors=True)
    rtrash = trash_in(R)
    cons.trash_dir_for = lambda p: str(rtrash)

    def trashed():
        return sorted(os.listdir(rtrash)) if rtrash.exists() else []

    def killed(cmd, sources, T, mode='move', **kw):
        EVENTS.clear()
        try:
            cons.handle(dict(cmd=cmd, target=str(T), mode=mode, sources=[{'path': str(p), 'label': lab} for p, lab in sources], **kw))
        except KeyboardInterrupt:
            return True
        return False

    # ── 0. 대화 대기 목록 {"ids": […]} — 같은 키의 목록은 항목마다 합친다
    PEND = '.hanishiki_conv_pending_alice_complete.json'
    for mode in ('move', 'copy'):
        X = R / ('pend_' + mode)
        A, T = X / 'A', X / 'T'
        sp = mk(A / 'twitter' / 'alice' / PEND, json.dumps({'ids': ['11', '21', '12', '13']}).encode())
        tp = mk(T / 'twitter' / 'alice' / PEND, json.dumps({'ids': ['21', '22']}).encode())
        a0, t0 = snap(A), snap(T)
        d, _p = go('run', [(A, 'A')], T, mode=mode)
        ids = json.loads(tp.read_text())['ids']
        check('15-0 (%s) 대화 대기 목록 — 받은 곳의 답글 ID 도 모을 곳에(항목마다 · 겹친 것은 한 번)' % mode,
              d['ok'] and ids == ['21', '22', '11', '12', '13'] and sp.exists() == (mode == 'copy'), (ids, d))
        d, _p = go('undo', [], T)
        check('15-0 (%s) 되돌리면 두 곳 모두 처음 그대로' % mode, d['ok'] and snap(A) == a0 and snap(T) == t0, d)
    X = R / 'pend_mixed'
    sp = mk(X / 'A' / 'twitter' / 'alice' / PEND, b'{"ids": ["11"]}')
    tp = mk(X / 'T' / 'twitter' / 'alice' / PEND, b'{"ids": {"21": 1}}')
    d, _p = go('run', [(X / 'A', 'A')], X / 'T', mode='move')
    check('15-0 꼴이 다른 목록은 합치지 않고 받은 곳에 둔다', sp.exists() and tp.read_bytes() == b'{"ids": {"21": 1}}' and d['counts']['kept_source'] == 1, d)

    # ── 1. fsync 가 알리는 쓰기 오류 — 받은 곳 것을 휴지통으로 보내지 않는다. '받지 않음' 은 오류가 아니다
    def fd_path(fd) -> str:
        return os.fsdecode(fcntl.fcntl(fd, fcntl.F_GETPATH, b'\0' * 1024).rstrip(b'\0'))
    real_fsync = os.fsync

    def bad_fsync(code):
        def f(fd):
            if os.path.basename(fd_path(fd)).startswith('.cons-'):
                raise OSError(code, os.strerror(code))
            return real_fsync(fd)
        return f
    for name, code in (('EIO', errno.EIO), ('ENOTSUP', errno.ENOTSUP)):
        X = R / ('fsync_' + name)
        A, T = X / 'A', X / 'T'
        mk(A / 'pixiv' / '1_a' / 'x.jpg', b'X')
        mk(A / 'youtube' / '.yt_archive.txt', b'youtube aaa\n')
        mk(T / 'youtube' / '.yt_archive.txt', b'youtube zzz\n')
        if XL:
            wb_write(A / 'twitter' / 'al' / 'al_complete.xlsx', ['id', 'tweet_url'], [['5', 'u5']])
            wb_write(T / 'twitter' / 'al' / 'al_complete.xlsx', ['id', 'tweet_url'], [['1', 'u1']])
        a0, t0, tr0 = snap(A), snap(T), trashed()
        os.fsync = bad_fsync(code)
        try:
            with _Far():
                d, _p = go('run', [(A, 'A')], T, mode='move')
        finally:
            os.fsync = real_fsync
        if name == 'EIO':
            check('15-1 디스크가 쓰지 못했다고 알리면(EIO) — 옮긴 것이 아니다: 받은 곳 그대로 · 휴지통에 없음 · 모을 곳 장부 그대로 · 문제로 센다',
                  not d['ok'] and snap(A) == a0 and trashed() == tr0 and not temps(T) and not (T / 'pixiv' / '1_a' / 'x.jpg').exists()
                  and all(snap(T).get(k) == v for k, v in t0.items()) and d['counts']['errors'] >= (3 if XL else 2), (d, sorted(set(snap(T)) ^ set(t0))))
        else:
            check('15-1 fsync 를 받지 않는 디스크(ENOTSUP)는 예전처럼 옮긴다', d['ok'] and not files(A) and len(trashed()) == len(tr0) + (3 if XL else 2), (d, files(A)))
    f = os.open(str(mk(R / 'ro.bin', b'1')), os.O_RDONLY)
    res = []
    for code, ro in ((errno.EACCES, True), (errno.EBADF, True), (errno.EACCES, False), (errno.EIO, True)):
        def g(_fd, code=code):
            raise OSError(code, os.strerror(code))
        os.fsync = g
        try:
            cons._fsync_fd(f, ro)
            res.append('ok')
        except OSError as ex:
            res.append(ex.errno)
        finally:
            os.fsync = real_fsync
    os.close(f)
    check('15-1 읽기로만 연 파일에 권한 문제로 답하는 네트워크 디스크는 오류로 치지 않는다(쓰기로 연 것 · EIO 는 오류)',
          res == ['ok', 'ok', errno.EACCES, errno.EIO], res)

    # ── 2. 모을 곳의 케이블이 빠짐 — 휴지통으로 보내기 전에 모을 곳의 이름과 기록이 디스크에 있다
    X = R / 'order'
    A, T = X / 'A', X / 'T'
    for i in range(70):
        mk(A / 'instagram' / ('u%d' % (i % 3)) / 'posts' / ('%02d.jpg' % i), b'P%d' % i)
    if XL:
        wb_write(A / 'twitter' / 'al' / 'al_complete.xlsx', ['id', 'tweet_url'], [['5', 'u5']])
        wb_write(T / 'twitter' / 'al' / 'al_complete.xlsx', ['id', 'tweet_url'], [['1', 'u1']])
    a0, t0 = snap(A), snap(T)
    order: list = []
    real = (cons._fsync_dir, cons.Journal.sync, cons.to_trash, org.publish, os.replace)

    def o_dir(p):
        order.append(('dir', os.path.abspath(p)))
        return real[0](p)

    def o_sync(self, strict=False):
        r = real[1](self, strict)
        order.append(('sync', strict))
        return r

    def o_trash(path, note=None):
        order.append(('trash', os.path.basename(path)))
        return real[2](path, note)

    def o_pub(tmp, dst):
        r = real[3](tmp, dst)
        order.append(('pub', os.path.abspath(dst)))
        return r

    def o_rep(src, dst, *a, **kw):
        r = real[4](src, dst, *a, **kw)
        order.append(('pub', os.path.abspath(str(dst))))
        return r
    cons._fsync_dir, cons.Journal.sync, cons.to_trash, org.publish, os.replace = o_dir, o_sync, o_trash, o_pub, o_rep
    try:
        with _Far():
            d, _p = go('run', [(A, 'A')], T, mode='move')
    finally:
        cons._fsync_dir, cons.Journal.sync, cons.to_trash, org.publish, os.replace = real
    late = []
    for i, (kind, name) in enumerate(order):
        if kind != 'trash':
            continue
        k = max((j for j in range(i) if order[j][0] == 'pub' and order[j][1].startswith(str(T)) and os.path.basename(order[j][1]) == name), default=-1)
        j = next((j for j in range(k + 1, i) if k >= 0 and order[j] == ('dir', os.path.dirname(order[k][1]))), -1)
        if k < 0 or j < 0 or ('sync', True) not in order[j + 1:i]:
            late.append(name)
    n = sum(1 for x in order if x[0] == 'trash')
    check('15-2 다른 디스크로 옮기기 — 파일 · 장부마다 모을 곳의 이름 → 폴더와 기록을 디스크에 내림 → 그 뒤에야 휴지통(%d개)' % n,
          d['ok'] and n == (71 if XL else 70) and not late, (n, late[:5], d))
    check('15-2 묶어서 내린다(파일마다 하지 않는다 — NAS 에서 느리다)', sum(1 for x in order if x == ('sync', True)) <= 6, sum(1 for x in order if x == ('sync', True)))
    d, _p = go('undo', [], T)
    check('15-2 되돌리면 처음 그대로', d['ok'] and snap(A) == a0 and snap(T) == t0, d)
    # 폴더를 내리지 못하면(디스크 문제) 받은 곳에 그대로 — 다시 하면 마저
    X = R / 'flushbad'
    A, T = X / 'A', X / 'T'
    mk(A / 'instagram' / 'u' / 'posts' / '1.jpg', b'ONE')
    a0, tr0 = snap(A), trashed()

    def dir_bad(_p):
        raise OSError(errno.EIO, os.strerror(errno.EIO))
    cons._fsync_dir = dir_bad
    try:
        with _Far():
            d, _p = go('run', [(A, 'A')], T, mode='move')
    finally:
        cons._fsync_dir = real[0]
    check('15-2 모을 곳의 폴더를 내리지 못하면 받은 곳 것을 보내지 않는다 · 문제로 센다', not d['ok'] and snap(A) == a0 and trashed() == tr0, (d, files(A)))
    with _Far():
        d, _p = go('run', [(A, 'A')], T, mode='move')
    check('15-2 다시 하면 마저 옮긴다', d['ok'] and not files(A) and files(T) == ['instagram/u/posts/1.jpg'], (d, files(A), files(T)))

    # 옛 판(내리기 전에 보냄)이 끊긴 자리 — 받은 곳 것은 휴지통에, 모을 곳엔 이름을 달기 전의 확인된 사본만
    X = R / 'adopt'
    A, T = X / 'A', X / 'T'
    src = mk(A / 'instagram' / 'u' / 'posts' / '写真.jpg', b'PHOTO')
    with _Far():
        go('run', [(A, 'A')], T, mode='move')
    jp = cons.journals(str(T))[0]
    _m, ents = cons.read_journal(jp)
    e = next(e for e in ents.values() if e.get('op') == 'move' and e.get('tmp'))
    os.rename(e['dst'], e['tmp'])
    _cut_journal(jp, lambda r: bool(r.get('tmp')))
    (A / 'instagram' / 'u' / 'posts').mkdir(parents=True, exist_ok=True)
    check('15-2 (준비) 받은 곳에도 모을 곳에도 그 이름이 없고 임시 사본만 있다', not src.exists() and not Path(e['dst']).exists() and Path(e['tmp']).exists())
    d, _p = go('resume', [], T)
    check('15-2 이어 하기 — 확인된 임시 사본을 지우지 않고 제자리에 둔다', d['ok'] and Path(e['dst']).read_bytes() == b'PHOTO' and not temps(T), (d, files(T)))
    d, _p = go('undo', [], T)
    check('15-2 그 판을 되돌리면 받은 곳으로', d['ok'] and src.read_bytes() == b'PHOTO' and not files(T), (d, files(T)))
    if XL:
        # 장부 — 받은 곳 장부는 휴지통에, 모을 곳 장부는 합치기 전으로: 말없이 '끝' 이라 하지 않는다
        X = R / 'lostrows'
        A, T = X / 'A', X / 'T'
        sl = wb_write(A / 'twitter' / 'al' / 'al_complete.xlsx', ['id', 'tweet_url'], [['5', 'u5'], ['6', 'u6']])
        tl = wb_write(T / 'twitter' / 'al' / 'al_complete.xlsx', ['id', 'tweet_url'], [['1', 'u1']])
        old = tl.read_bytes()
        with _Far():
            go('run', [(A, 'A')], T, mode='move')
        jp = cons.journals(str(T))[0]
        tl.write_bytes(old)
        _cut_journal(jp, lambda r: r.get('state') == 'ready')
        A.mkdir(exist_ok=True)
        d, _p = go('resume', [], T)
        check('15-2 이어 하기 — 받은 곳의 장부가 사라졌으면 "끝" 이라 하지 않고 휴지통을 보라고 알린다',
              not d['ok'] and d['counts']['errors'] == 1 and any('휴지통을 확인' in m and str(sl) in m for m in logs('warning')), (d, logs()))

    # ── 3. 번호가 붙은 그때의 명단 — 이 도구가 붙인 '(2)' · 파인더의 사본도 장부가 아니다
    snaps = ['alice_followers (2).xlsx', 'alice_following (3).xlsx', 'alice_favoriters_123 (2).xlsx', 'alice_retweeters_9 (from A).xlsx', 'alice_followersのコピー.xlsx']
    bad = [n for n in snaps if cons.is_ledger('twitter', ['alice'], n)]
    check('15-3 번호 · 사본 표시가 붙은 그때의 명단도 장부가 아니다', not bad and cons.is_ledger('twitter', ['alice'], 'alice_complete.xlsx'), bad)
    if XL:
        X = R / 'snaps'
        A, T = X / 'A', X / 'T'
        TF = ['ID', 'Handle', 'Name']
        tf = wb_write(T / 'twitter' / 'alice' / 'alice_followers (2).xlsx', TF, [['1', 'old-name', 'O']])
        sf = wb_write(A / 'twitter' / 'alice' / 'alice_followers (2).xlsx', TF, [['1', 'new-name', 'N'], ['2', 'two', 'T']])
        tb, sb, tr0 = tf.read_bytes(), sf.read_bytes(), trashed()
        d, _p = go('run', [(A, 'A')], T, mode='move')
        got = files(T)
        check('15-3 옮기기 — 두 명단을 섞지 않는다(둘 다 그대로 · 휴지통 없음)', d['ok'] and d['counts']['merged'] == 0 and tf.read_bytes() == tb
              and len(got) == 2 and any((T / g).read_bytes() == sb for g in got) and trashed() == tr0, (d, got))

    # ── 4. 읽지 못한 폴더 — '끝' 이 아니다. 고친 뒤 이어 하기로 마저
    X = R / 'unread'
    A, T = X / 'A', X / 'T'
    mk(A / 'twitter' / 'alice' / 'a.jpg', b'A')
    mk(A / 'twitter' / 'bob' / 'b.jpg', b'B')
    os.chmod(A / 'twitter' / 'bob', 0)
    try:
        d, _p = go('run', [(A, 'A')], T)
        rid = d.get('runId', '')
        check('15-4 읽지 못한 폴더가 있으면 — 끝이 아니라 멈춘 판(까닭을 알림 · 나머지는 합침)', not d['ok'] and d.get('stopped') and rid
              and '읽지 못한 폴더 1곳' in d.get('why', '') and files(T) == ['twitter/alice/a.jpg'] and d['counts']['errors'] == 1, (d, files(T)))
        d, _p = go('resume', [], T, runId=rid)
        check('15-4 아직 못 읽으면 이어 하기도 멈춘 채로', not d['ok'] and d.get('stopped') and d.get('runId') == rid, d)
        nj = len(cons.journals(str(T)))
        d, _p = go('run', [(A, 'A')], T)
        check('15-4 할 일이 없고 읽지 못한 폴더만 있는 새 판은 빈 판(기록 없음 — 앞 판을 갈아 치우지 않는다)',
              not d['ok'] and d.get('empty') and not d.get('runId') and '읽지 못한 폴더' in d.get('why', '') and len(cons.journals(str(T))) == nj, d)
    finally:
        os.chmod(A / 'twitter' / 'bob', 0o755)
    d, _p = go('resume', [], T, runId=rid)
    check('15-4 권한을 고친 뒤 이어 하기 — 마저 끝난다', d['ok'] and files(T) == ['twitter/alice/a.jpg', 'twitter/bob/b.jpg'], (d, files(T)))

    # ── 6. 끊긴 되돌리기 — 이어 하기가 다시 합치지 않는다 · 다시 되돌리면 마저
    if XL:
        for mode in ('copy', 'move'):
            X = R / ('undokill_' + mode)
            A, T = X / 'A', X / 'T'
            wb_write(A / 'twitter' / 'al' / 'al_complete.xlsx', ['id', 'tweet_url'], [['5', 'u5'], ['6', 'u6']])
            tl = wb_write(T / 'twitter' / 'al' / 'al_complete.xlsx', ['id', 'tweet_url'], [['1', 'u1'], ['2', 'u2']])
            for i in range(3):
                mk(A / 'twitter' / 'al' / 'media' / ('m%d.jpg' % i), b'M%d' % i)
            a0, t0 = snap(A), snap(T)
            seen = []
            d = _run_stop_after([(A, 'A')], T, lambda op: (seen.append(op['act']), 'merge' in seen and len(seen) >= 2)[1], mode=mode)
            rid = d['runId']
            check('15-6 (%s 준비) 장부를 합친 뒤 멈춘 판' % mode, d.get('stopped') and _ledger_ids(tl) == ['1', '2', '5', '6'], (d, _ledger_ids(tl)))

            def pub_kill(tmp, dst):
                r = real[3](tmp, dst)
                if str(dst) == str(tl):
                    raise KeyboardInterrupt
                return r
            org.publish = pub_kill
            try:
                k = killed('undo', [], T, mode=mode, runId=rid)
            finally:
                org.publish = real[3]
            d, _p = go('resume', [], T, runId=rid)
            check('15-6 (%s) 되돌리다 끊긴 판은 이어 하지 않는다(장부는 되돌린 그대로)' % mode,
                  k and not d['ok'] and '되돌리는 중에 멈췄습니다' in d.get('why', '') and _ledger_ids(tl) == ['1', '2'], (k, d, _ledger_ids(tl)))
            d, _p = go('undo', [], T, runId=rid)
            check('15-6 (%s) 다시 되돌리면 마저 — 두 곳 모두 처음 그대로' % mode, d['ok'] and snap(T) == t0 and snap(A) == a0,
                  (d, sorted(set(snap(T)) ^ set(t0)), sorted(set(snap(A)) ^ set(a0))))
            d, _p = go('undo', [], T, runId=rid)
            check("15-6 (%s) 이미 되돌린 판은 그렇다고 알린다(화면이 '되돌림' 으로 맞춘다)" % mode, d['ok'] and d.get('runId') == rid
                  and '이미 되돌렸습니다' in d.get('why', '') and snap(T) == t0, d)
        # 옛 앱의 기록('되돌리는 중' 표시 없이 끊김)을 이어 한 판 — 되돌린 합치기는 사슬에서 뺀다
        X = R / 'undolegacy'
        A, T = X / 'A', X / 'T'
        wb_write(A / 'twitter' / 'al' / 'al_complete.xlsx', ['id', 'tweet_url'], [['5', 'u5']])
        tl = wb_write(T / 'twitter' / 'al' / 'al_complete.xlsx', ['id', 'tweet_url'], [['1', 'u1']])
        mk(A / 'twitter' / 'al' / 'media' / 'm.jpg', b'M')
        t0 = snap(T)
        d = _run_stop_after([(A, 'A')], T, lambda op: op['act'] == 'merge')
        jp = cons.journals(str(T))[0]
        _m, ents = cons.read_journal(jp)
        q = next(s for s, e in ents.items() if e.get('op') == 'merge')
        shutil.copy2(ents[q]['backup'], tl)
        with open(jp, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'seq': q, 'undone': True}) + '\n')
        d, _p = go('resume', [], T)
        ids = _ledger_ids(tl)
        d2, _p = go('undo', [], T)
        check('15-6 옛 기록 — 되돌린 합치기 뒤에 다시 합친 장부도 원본으로 되돌린다', d['ok'] and ids == ['1', '5'] and d2['ok'] and snap(T) == t0,
              (d, ids, d2, sorted(set(snap(T)) ^ set(t0))))

    # ── 7. 반쪽 기록 줄 — 한글 · 가나의 한가운데서 끊겨도 읽는다 · 새 기록이 그 줄에 붙지 않는다
    for where in ('글자 한가운데', "'start' 줄 가운데"):
        X = R / ('torn_%d' % len(where))
        A, T = X / 'A', X / 'T'
        for i in range(1, 4):
            mk(A / 'instagram' / 'u' / 'posts' / ('写真%d.jpg' % i), b'P%d' % i)
        a0 = snap(A)
        uk = _kill_on('copy', 2)
        try:
            k = killed('run', [(A, 'A')], T, mode='copy')
        finally:
            uk()
        jp = Path(cons.journals(str(T))[0])
        raw = jp.read_bytes()
        last = raw.rstrip(b'\n').rfind(b'\n') + 1
        cut = raw.rfind('写'.encode()) + 1 if where.startswith('글자') else raw.find(b'"hash"', last) + 3
        jp.write_bytes(raw[:cut])
        d, _p = go('resume', [], T)
        check('15-7 (%s) 이어 하기가 된다 — 모두 모을 곳에' % where, k and d['ok'] and sorted(files(T)) == ['instagram/u/posts/写真%d.jpg' % i for i in (1, 2, 3)], (k, d, files(T)))
        d, _p = go('undo', [], T)
        left = files(T)
        check('15-7 (%s) 되돌리기 — 끊긴 줄의 파일 하나만 남고(그렇다고 알린다) 나머지는 모두 되돌린다' % where,
              not d.get('failed') and left == ['instagram/u/posts/写真2.jpg'] and d['counts']['conflicts'] == 1
              and any('끊긴 줄이 1개' in m for m in logs('warning')) and snap(A) == a0, (d, left, logs()))
    X = R / 'noop_rec'
    A, T = X / 'A', X / 'T'
    mk(A / 'instagram' / 'u' / 'posts' / '1.jpg', b'1')
    go('run', [(A, 'A')], T)
    jp = cons.journals(str(T))[0]
    with open(jp, 'a', encoding='utf-8') as f:
        f.write(json.dumps({'seq': 77, 'state': 'done', 'dst': str(T / 'instagram' / 'q.jpg')}) + '\n')
    d, _p = go('undo', [], T)
    check('15-7 무엇을 했는지 모르는 끝난 줄은 말없이 넘기지 않는다', d['counts']['conflicts'] == 1 and not d['ok'] and not files(T), d)

    # ── 8. 파인더로 잠근 파일(uchg) — 같은 디스크의 복사도 된다 · 잠긴 임시 파일이 남지 않는다
    X = R / 'locked'
    A, T = X / 'A', X / 'T'
    lk = mk(A / 'twitter' / 'alice' / 'l.jpg', b'LOCKED')
    mk(A / 'twitter' / 'alice' / 'n.jpg', b'N')
    os.chflags(lk, stat.UF_IMMUTABLE)
    try:
        d, _p = go('run', [(A, 'A')], T)
        tl8 = T / 'twitter' / 'alice' / 'l.jpg'
        check('15-8 잠근 파일도 복사된다(사본은 잠기지 않음 · 받은 곳은 잠긴 그대로 · 임시 파일 없음)', d['ok'] and tl8.read_bytes() == b'LOCKED'
              and not os.lstat(tl8).st_flags & stat.UF_IMMUTABLE and os.lstat(lk).st_flags & stat.UF_IMMUTABLE and not temps(T), (d, temps(T)))
        d, _p = go('undo', [], T)
        check('15-8 되돌리면 모을 곳에 아무것도 남지 않는다', d['ok'] and not files(T), (d, files(T)))
        with _Far():
            d, _p = go('run', [(A, 'A')], T, mode='move')
        check('15-8 다른 디스크로 옮기기 — 사본을 두고, 잠겨 휴지통으로 못 보낸 받은 곳 것은 그대로 · 알린다',
              not d['ok'] and tl8.read_bytes() == b'LOCKED' and lk.exists() and not (A / 'twitter' / 'alice' / 'n.jpg').exists() and not temps(T), (d, files(A), files(T)))
    finally:
        os.chflags(lk, 0)

    # ── 10. 같은 옮기기를 한 번 더 — 할 일이 없다(작은 판이 앞의 큰 판을 갈아 치우지 않는다)
    MARK = '.hanishiki_walk_tw_complete_tweets_m0.json'
    X = R / 'again'
    A, T = X / 'A', X / 'T'
    mk(A / 'twitter' / 'alice' / 'new.jpg', b'NEW')
    mk(A / 'twitter' / 'alice' / MARK, b'{"top": "A"}')
    mk(T / 'twitter' / 'alice' / 'old.jpg', b'OLD')
    mk(T / 'twitter' / 'alice' / MARK, b'{"top": "T"}')
    Y0, Y1, Y2 = X / 'Y0', X / 'Y1', X / 'Y2'
    for y, b in ((Y0, b'youtube a\n'), (Y1, b'youtube b\n'), (Y2, b'youtube a\n')):
        mk(y / 'youtube' / '.yt_archive.txt', b)
    S = [(A, 'A'), (Y0, 'Y0'), (Y1, 'Y1'), (Y2, 'Y2')]
    before = [snap(p) for p, _l in S] + [snap(T)]
    d, _p = go('run', S, T, mode='move')
    rid = d.get('runId')
    check('15-10 첫 옮기기가 받은 곳의 걸음 표시 · 세 곳의 yt-dlp 장부까지 모두 치운다', d['ok'] and d['counts']['kept_source'] == 0 and not any(files(p) for p, _l in S)
          and (T / 'youtube' / '.yt_archive.txt').read_text().splitlines() == ['youtube a', 'youtube b'], (d, [files(p) for p, _l in S]))
    d, _p = go('run', S, T, mode='move')
    check('15-10 한 번 더 — 할 일 없음(기록 없음)', d['ok'] and d.get('empty') and len(cons.journals(str(T))) == 1, d)
    d, _p = go('undo', [], T, runId=rid)
    check('15-10 되돌리면 모두 처음 그대로', d['ok'] and [snap(p) for p, _l in S] + [snap(T)] == before, d)

    # ── 11. 세 곳의 장부 — 미리 볼 때 같던 장부가 먼저 합친 것 때문에 달라져도 '(2)' 를 만들지 않는다
    if XL:
        X = R / 'three'
        S0, S1, T = X / 'S0', X / 'S1', X / 'T'
        one = wb_write(S1 / 'twitter' / 'alice' / 'alice_complete.xlsx', ['id', 'tweet_url'], [['1', 'u1'], ['2', 'u2']])
        (T / 'twitter' / 'alice').mkdir(parents=True)
        shutil.copy2(one, T / 'twitter' / 'alice' / 'alice_complete.xlsx')
        wb_write(S0 / 'twitter' / 'alice' / 'alice_complete.xlsx', ['id', 'tweet_url'], [['3', 'u3'], ['4', 'u4']])
        before = [snap(S0), snap(S1), snap(T)]
        d, _p = go('run', [(S0, 'S0'), (S1, 'S1')], T, mode='move')
        check('15-11 세 곳의 장부 — 하나로(사본 없음)', d['ok'] and files(T) == ['twitter/alice/alice_complete.xlsx']
              and _ledger_ids(T / 'twitter' / 'alice' / 'alice_complete.xlsx') == ['1', '2', '3', '4'] and not files(S0) and not files(S1), (d, files(T)))
        d, _p = go('undo', [], T)
        check('15-11 되돌리면 처음 그대로', d['ok'] and [snap(S0), snap(S1), snap(T)] == before, d)

    # ── 12. 폴더 속성 — 지운 바로 뒤 · 단 바로 뒤에 끊겨도 되돌리기가 돌려놓는다
    PU = 'com.hanishiki.profile_url'
    for step in ('rmdir', 'xattr'):
        X = R / ('dirmeta_' + step)
        A, T = X / 'A', X / 'T'
        mk(A / 'twitter' / 'alice' / 'a.jpg', b'A')
        _t_setx(A / 'twitter' / 'alice', PU, b'https://p/alice')
        (T / 'twitter' / 'alice').mkdir(parents=True)
        real_rm, real_sx = os.rmdir, org.set_xattr

        def rm_kill(p, *a, **kw):
            real_rm(p, *a, **kw)
            if os.path.basename(str(p)) == 'alice':
                raise KeyboardInterrupt

        def sx_kill(p, n, v):
            real_sx(p, n, v)
            if n == PU:
                raise KeyboardInterrupt
        if step == 'rmdir':
            os.rmdir = rm_kill
        else:
            org.set_xattr = sx_kill
        try:
            k = killed('run', [(A, 'A')], T)
        finally:
            os.rmdir, org.set_xattr = real_rm, real_sx
        d, _p = go('undo', [], T)
        check('15-12 (%s 직후 끊김) 되돌리면 받은 곳 폴더의 프로필 주소가 그대로 · 모을 곳 폴더엔 남지 않음' % step,
              k and d['ok'] and _t_xattrs(A / 'twitter' / 'alice').get(PU) == b'https://p/alice' and PU not in _t_xattrs(T / 'twitter' / 'alice')
              and (A / 'twitter' / 'alice' / 'a.jpg').exists(), (k, d, _t_xattrs(A / 'twitter' / 'alice'), _t_xattrs(T / 'twitter' / 'alice')))

    # ── 13. 이름 바꾸기를 못 하는 디스크(하드 링크로) · 받은 곳 폴더가 읽기 전용 — 끝없이 링크를 만들지 않는다
    X = R / 'rofolder'
    A, T = X / 'A', X / 'T'
    p1 = mk(A / 'twitter' / 'alice' / '1.jpg', b'ONE')
    mk(T / 'twitter' / 'alice' / '1.jpg', b'ONE')
    tr0 = trashed()
    os.chmod(p1.parent, 0o555)
    n_pub = []

    def o_count(tmp, dst):
        n_pub.append(dst)
        if len(n_pub) > 20:
            raise KeyboardInterrupt
        return real[3](tmp, dst)
    org.publish = o_count
    try:
        with _Far():
            k = killed('run', [(A, 'A')], T)
    finally:
        org.publish = real[3]
        os.chmod(p1.parent, 0o755)
    d = next((e for e in EVENTS if e['ev'] == 'done'), {})
    check('15-13 휴지통으로 못 보내는 받은 곳 — 한 번 해 보고 그대로 둔다(휴지통에 링크를 남기지 않는다)', not k and p1.exists() and os.lstat(p1).st_nlink == 1
          and trashed() == tr0 and d.get('counts', {}).get('kept_source') == 1, (k, len(n_pub), trashed(), d))

    # ── 9. ~/Downloads 와 그 안의 YouTube(유튜브 탭의 저장 뿌리) — 대소문자를 가리지 않는 디스크에서 두 순서 모두
    base, detach = _case_insensitive_dir(R / 'ci15')
    if base is None:
        print('  ⚠ 디스크 이미지를 만들지 못해 15-9(대소문자 무시 디스크)를 건너뜁니다', flush=True)
    else:
        try:
            for first in ('Downloads', 'YouTube'):
                D, T = base / ('d_' + first) / 'Downloads', base / ('d_' + first) / 'T'
                mk(D / 'twitter' / 'alice' / 'a.jpg', b'TW')
                mk(D / 'YouTube' / 'youtube' / 'Chan' / 'v.mp4', b'YT')
                S = [(D, 'D'), (D / 'YouTube', 'Y')]
                if first == 'YouTube':
                    S.reverse()
                d, _p = go('run', S, T, mode='move')
                check('15-9 (%s 먼저) 옮긴 뒤에도 유튜브 탭의 저장 폴더는 남는다' % first, d['ok'] and (D / 'YouTube').is_dir()
                      and files(T) == ['twitter/alice/a.jpg', 'youtube/Chan/v.mp4'], (d, files(T), os.listdir(D)))
                d, plan = go('plan', S, T)
                check('15-9 (%s 먼저) 같은 목록으로 다시 보아도 막히지 않는다' % first, d['ok'] and plan['totals']['files'] == 0, d)
                mk(D / 'YouTube' / 'youtube' / 'Chan' / 'w.mp4', b'YT2')
                real_rm = os.rmdir

                def rm_kill9(p, *a, **kw):
                    real_rm(p, *a, **kw)
                    if os.path.basename(str(p)) == 'youtube':
                        raise KeyboardInterrupt
                os.rmdir = rm_kill9
                try:
                    k = killed('run', S, T)
                finally:
                    os.rmdir = real_rm
                d, _p = go('resume', [], T)
                check('15-9 (%s 먼저) 빈 폴더를 지운 뒤 끊겨도 이어 하기가 된다' % first, k and d['ok'] and (D / 'YouTube').is_dir(), (k, d))
        finally:
            detach()

    # ── 5 · 14. 진짜 다른 디스크(디스크 이미지) — 옮기기 · 되돌리기, 그 디스크가 빠진 채 되돌리기
    vol = _Image('vol15')
    if vol.mnt is None:
        print('  ⚠ 디스크 이미지를 만들지 못해 15-5 · 15-14(진짜 다른 디스크)를 건너뜁니다', flush=True)
        return
    vtrash = vol.mnt / '.tr'
    cons.trash_dir_for = lambda p: str(vtrash if str(p).startswith(str(vol.mnt)) else rtrash)
    try:
        for mode in ('copy', 'move'):
            A, T = vol.mnt / ('S_' + mode), R / ('T5_' + mode)
            mk(A / 'instagram' / 'u' / 'posts' / '1.jpg', b'ONE')
            mk(A / 'instagram' / 'u' / 'posts' / '2.jpg', b'TWO')
            mk(T / 'instagram' / 'u' / 'posts' / '0.jpg', b'ZERO')
            if XL:
                wb_write(A / 'twitter' / 'al' / 'al_complete.xlsx', ['id', 'tweet_url'], [['5', 'u5']])
                wb_write(T / 'twitter' / 'al' / 'al_complete.xlsx', ['id', 'tweet_url'], [['1', 'u1']])
            a0, t0 = snap(A), snap(T)
            d, _p = go('run', [(A, 'A')], T, mode=mode)
            t1 = snap(T)
            check('15-14 진짜 다른 디스크 — %s' % ('복사' if mode == 'copy' else '옮기기(그 디스크의 휴지통으로)'), d['ok'] and d['counts']['copied'] == 2 and d['counts']['cloned'] == 0
                  and (snap(A) == a0 if mode == 'copy' else not files(A) and len(os.listdir(vtrash)) == (3 if XL else 2)), d)
            vol.detach()
            d, _p = go('undo', [], T)
            check('15-5 (%s) 받은 곳 디스크가 빠져 있으면 되돌리지 않고 알린다 — 모을 곳 그대로 · 빈 자리에 폴더를 만들지 않음' % mode,
                  not d['ok'] and d.get('refused') and org.NOT_ATTACHED in d.get('why', '') and snap(T) == t1 and not os.listdir(vol.mnt), (d, os.listdir(vol.mnt)))
            vol.attach()
            d, _p = go('undo', [], T)
            check('15-5 (%s) 다시 연결하면 되돌린다 — 두 곳 모두 처음 그대로' % mode, d['ok'] and snap(A) == a0 and snap(T) == t0,
                  (d, sorted(set(snap(A)) ^ set(a0)), sorted(set(snap(T)) ^ set(t0))))
        # 디스크는 있는데 받은 곳 폴더만 지웠다 — 막지 않는다(되돌리기가 다시 만든다)
        A, T = vol.mnt / 'S_gone', R / 'T5_gone'
        mk(A / 'instagram' / 'u' / 'posts' / '1.jpg', b'ONE')
        a0 = snap(A)
        go('run', [(A, 'A')], T, mode='move')
        shutil.rmtree(A)
        d, _p = go('undo', [], T)
        check('15-5 받은 곳 폴더만 지운 것은 빠진 디스크가 아니다 — 되돌린다', d['ok'] and snap(A) == a0, (d, files(A)))
    finally:
        cons.trash_dir_for = lambda p: str(rtrash)
        vol.close()


class _Quick:
    """도우미의 죽음을 자리마다 보는 시험 — 전원이 아니라 kill 이니 디스크에 내리기(fsync)와 마운트 살피기(stat 을 따로 띄움)를 건너뛴다(빠르게)."""

    def __enter__(self):
        self.s = {n: getattr(cons, n) for n in ('_fsync', '_fsync_fd', '_fsync_dir', '_drain')}
        self.p = org._probe_alive
        for n in self.s:
            setattr(cons, n, lambda *_a, **_k: None)
        org._probe_alive = lambda mp, timeout=8.0: os.path.exists(mp)
        return self

    def __exit__(self, *_a):
        for n, f in self.s.items():
            setattr(cons, n, f)
        org._probe_alive = self.p


def _forked(fn, arm) -> int:
    """fn() 을 갈라 낸 프로세스에서 — arm() 이 심은 자리에서 kill -9 처럼 바로 끝난다(9). 끝까지 갔으면 0, 뜻밖에 터지면 3."""
    pid = os.fork()
    if pid == 0:
        rc = 3
        try:
            arm()
            fn()
            rc = 0
        finally:
            os._exit(rc)
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])


def _clone_tree(a: Path, b: Path) -> None:
    """폴더 통째로 같은 디스크에 — APFS 는 클론(한 번의 부름), 아니면 복사."""
    import ctypes
    if ctypes.CDLL(None, use_errno=True).clonefile(os.fsencode(a), os.fsencode(b), 0) != 0:
        shutil.copytree(a, b, symlinks=True)


def _wipe(d: Path) -> None:
    """지운다 — 읽기 전용으로 만든 폴더가 있어도."""
    for dirpath, _dn, _fn in os.walk(d):
        os.chmod(dirpath, 0o755)
    shutil.rmtree(d, ignore_errors=True)


class _UndoLog:
    """되돌리기의 일지 — hit(몇 번째)인 '되돌림' 을 적은 바로 뒤에 fn() 을 한다(죽기 · 디스크 빼기). instead — 적는 대신(적지 못함)."""

    def __init__(self, f, hit, fn, instead=False):
        self.f, self.hit, self.fn, self.instead, self.n = f, hit, fn, instead, 0

    def __getattr__(self, k):
        return getattr(self.f, k)

    def write(self, s):
        self.n += '"undone": true' in s
        now = '"undone": true' in s and self.hit(self.n)
        if not (now and self.instead):
            self.f.write(s)
        if now:
            self.f.flush()
            self.fn()


def _on_undone(n, fn, instead=False):
    """되돌리기가 n 번째(또는 n(몇 번째)인) 일을 되돌린 바로 뒤에(instead — 그 줄을 적는 대신) fn(). 되돌려 놓는 함수를 돌려준다."""
    real = cons.open_journal
    cons.open_journal = lambda p: _UndoLog(real(p), n if callable(n) else lambda k: k == n, fn, instead)

    def off():
        cons.open_journal = real
    return off


def regressions16(check, work: Path) -> None:
    """검토 16회차(2026-12-24)의 도우미 쪽 — 17 첫 받은 곳의 장부 · 18 비울 수 없는 받은 곳 · 19 달지 못한 확장 속성 · 20 지워진 클라우드 받은 곳 ·
    21 되돌리다 멈춘 판, 그리고 그 옆의 같은 잘못(빈 판 · 서로를 가리키는 거절 · 모을 곳의 디스크 · 반만 읽은 기록 · 되돌리는 사이 빠진 디스크)."""
    import stat
    R = work / 'regr16'
    shutil.rmtree(R, ignore_errors=True)
    R.mkdir(parents=True)
    rtrash = trash_in(R)
    cons.trash_dir_for = lambda p: str(rtrash)
    IMG = ('instagram', 'u', 'posts')

    def raw(cmd, sources, T, **kw):
        return dict(cmd=cmd, target=str(T), sources=[{'path': str(p), 'label': p.name} for p in sources], **kw)

    def lines(T) -> list:
        return [json.loads(x) for x in Path(cons.journals(str(T))[0]).read_text(encoding='utf-8').splitlines()]

    X = R / 'w'

    def far_run(make, keep: Path, old=False) -> tuple:
        """다른 디스크로 옮기는 판 하나 — 일지의 줄마다 적기 바로 앞 · 바로 뒤의 X(받은 곳 · 모을 곳 · 휴지통)를 통째로 떠 둔다. 도우미가 그 순간
        죽었으면(앱 종료의 kill) 남았을 바로 그것이다. (끝, 받은 곳들, 처음의 받은 곳들, [(몇째 줄, 앞인가, 뜬 자리)]). 앞 줄 뒤와 같은 것은 뜨지 않는다.
        old — 줄을 먼저 끝내지 않던 도우미의 차례로(검토 15회차까지의 일지). 첫 합치기부터만 뜬다: 그 앞의 줄은 지금 차례와 같다."""
        _wipe(X)
        _wipe(keep)
        keep.mkdir(parents=True)
        srcs = make()
        s0 = [snap(s) for s in srcs]
        (X / 'T').mkdir()
        put, out, last, n, on = cons.Journal.put, [], [None], [0], [not old]

        def sig():
            every = [os.path.join(dp, x) for dp, dn, fn in os.walk(X) for x in dn + fn]
            return sorted((p, st.st_ino, st.st_size, st.st_mtime_ns) for p in every for st in [os.lstat(p)])

        def shot(before):
            now = sig()
            if now != last[0]:
                at = keep / ('%03d%s' % (n[0], 'a' if before else 'b'))
                _clone_tree(X, at)
                out.append((n[0], before, at))
                last[0] = now

        def put2(self, **rec):
            n[0] += 1
            if on[0]:
                shot(True)
            put(self, **rec)
            on[0] = on[0] or rec.get('op') in ('merge', 'union')
            if on[0]:
                shot(False)
        settle_first = getattr(cons.Runner, 'close_copy', None)
        if old:
            cons.Runner.close_copy = lambda self, dst: None
        cons.Journal.put = put2
        try:
            with _Far():
                d, _p = go('run', [(s, s.name) for s in srcs], X / 'T', mode='move')
        finally:
            cons.Journal.put = put
            if settle_first:
                cons.Runner.close_copy = settle_first
            elif old:
                del cons.Runner.close_copy
        return d, srcs, s0, out

    def back_to(at: Path) -> str:
        """그 순간으로 — 그 판의 이름을 돌려준다."""
        _wipe(X)
        _clone_tree(at, X)
        return os.path.basename(cons.journals(str(X / 'T'))[0])[:-len('.jsonl')]

    def every_stop(tag, shots, srcs, s0, during=None):
        """끊긴 자리마다 — 되돌리면(이어 한 뒤 되돌려도) 두 곳 모두 처음 그대로인가."""
        for resume in (False, True):
            bad, n = [], 0
            for line, before, at in shots:
                if resume and before:
                    continue
                rid, n = back_to(at), n + 1
                if resume:
                    with _Far():
                        d, _p = go('resume', [], X / 'T', runId=rid)
                    bad += [(line, x) for x in (during(d) if during else ())]
                d, _p = go('undo', [], X / 'T', runId=rid)
                # 적기 바로 앞에 끊기면 적지 못한 빈 폴더 · 잠금 파일은 남을 수 있다(해롭지 않다)
                left = files(X / 'T') if before else sorted(snap(X / 'T'))
                if not d['ok'] or left or [snap(s) for s in srcs] != s0:
                    bad.append((line, before, d.get('why') or d['ok'], left, [files(s) for s in srcs]))
            check('%s — 끊긴 뒤 %s되돌리면 두 곳 모두 처음 그대로(일지의 줄마다)' % (tag, '이어 하고 ' if resume else ''), n > 20 and not bad, (n, len(bad), bad[:3]))

    # ── 17. 첫 받은 곳의 장부가 줄에 서 있는 사이 둘째 받은 곳의 장부를 그 위에 합쳤다 — 끊기면 첫 장부를 모을 곳에 남긴 채 '되돌림' 이라고 했다
    ACCT = [unicodedata.normalize('NFC', 'aliceガ'), unicodedata.normalize('NFD', 'Aliceガ' if cons.case_insensitive(str(R)) else 'aliceガ')]   # 한 계정이다
    LED = [wb_write(R / 'mk' / ('%d.xlsx' % k), ['id', 'tweet_url'], [[str(k), 'u%d' % k]]).read_bytes() for k in (1, 2)] if XL else []

    def ledgers():
        """엑셀 장부 둘 · 다시 받을 목록(JSON) 둘 · yt-dlp 목록(줄) 셋."""
        srcs = [X / 'S1', X / 'S2', X / 'S3']
        for k, s in enumerate(srcs, 1):
            mk(s / 'youtube' / '.yt_archive.txt', b'youtube v%d\n' % k)
            if k < 3:
                a = ACCT[k - 1]
                mk(s / 'twitter' / a / ('.hanishiki_media_retry_%s_complete.json' % a), json.dumps({str(k): {'tries': k}}).encode())
                if XL:
                    mk(s / 'twitter' / a / (a + '_complete.xlsx'), LED[k - 1])
        return srcs
    cons.trash_dir_for = lambda p: str(trash_in(X))
    with _Quick():
        for old in (False, True):
            tag = '16-17 장부 · 숨은 장부' + (' · 예전 차례로 적힌 일지' if old else '')
            d, srcs, s0, shots = far_run(ledgers, R / 'shots', old)
            if not old:
                check('16-17 (준비) 둘째 받은 곳부터는 첫 장부 위에 합친다', d['ok'] and d['counts']['unions'] == 3 and d['counts']['merged'] == len(LED) // 2
                      and len(files(X / 'T')) == (3 if XL else 2) and not any(files(s) for s in srcs), (d, files(X / 'T')))
                st, late = {}, []
                for r in lines(X / 'T'):
                    if r.get('op') in ('merge', 'union') and r.get('state') == 'start':
                        late += [r['dst'] for x in st.values() if x.get('dst') == r['dst'] and x['state'] == 'start']
                    if 'seq' in r:
                        st.setdefault(r['seq'], {}).update(r)
                check('16-17 그 자리의 사본을 끝낸 뒤에 합치기 시작한다', not late, late)
            every_stop(tag, shots, srcs, s0)
        # 검토 15회차의 이어 하기가 그 사본을 이미 '버림' 으로 적고 끝낸 판 — 되돌리기 · 이어 하기가 되살린다(합치기를 막 끝낸 자리마다)
        bad, n = [], 0
        for line, before, at in shots:
            rid = back_to(at)
            jp = X / 'T' / cons.WORK_DIR / (rid + '.jsonl')
            ents = cons.read_journal(str(jp))[1]
            tail = lines(X / 'T')[-1:]
            if before or not tail or tail[0].get('state') != 'done' or ents.get(tail[0].get('seq'), {}).get('op') not in ('merge', 'union'):
                continue
            n += 1
            for fin in (True, False):
                back_to(at)
                add = []
                for s, e in ents.items():   # 그때의 규칙 — 지금 그 자리의 지문이 일지와 같으면 '끝남', 아니면 '버림'
                    if e.get('state') == 'start':
                        ok = os.path.isfile(e['dst']) and cons.sha256_of(e['dst']) == e['hash']
                        add.append(dict({'seq': s, 'resumed': True}, **({'state': 'done', 'trash': ''} if ok else {'state': 'void'})))
                voids = sum(1 for r in add if r['state'] == 'void')
                add += [{'op': 'run', 'state': 'resume'}] + ([{'op': 'run', 'state': 'done'}] if fin else [])
                with open(jp, 'a', encoding='utf-8') as f:
                    f.write(''.join(json.dumps(r) + '\n' for r in add))
                if not fin:
                    with _Far():
                        go('resume', [], X / 'T', runId=rid)
                d, _p = go('undo', [], X / 'T', runId=rid)
                if not voids or not d['ok'] or snap(X / 'T') or [snap(s) for s in srcs] != s0:
                    bad.append((line, fin, voids, d, files(X / 'T')))
        check('16-17 앞 도우미의 이어 하기가 잘못 버린 사본도 되살려 되돌린다', n >= 3 and not bad, (n, len(bad), bad[:2]))

        # ── 18. 받은 곳을 비울 수 없다(폴더가 읽기 전용) — 끊긴 판을 이어 하면 줄에 서 있던 사본을 모두 잊었다
        def ro_source():
            for i in range(1, 6):
                mk(X / 'S' / Path(*IMG) / ('%d.jpg' % i), b'pic%d' % i)
            os.chmod(X / 'S' / Path(*IMG), 0o555)
            return [X / 'S']

        def ro_after(d):
            if len(files(X / 'T')) != 5 or len(files(X / 'S')) != 5:
                yield '이어 하기 뒤 모을 곳 %s' % files(X / 'T')
            if d.get('did') is not True or not d.get('runId'):
                yield 'did %s · runId %s' % (d.get('did'), d.get('runId'))
        try:
            d, srcs, s0, shots = far_run(ro_source, R / 'shots')
            check('16-18 (준비) 비울 수 없는 받은 곳 — 사본은 모을 곳에 두고 받은 곳 것도 그대로 · 문제로 알린다', not d['ok'] and d['counts']['placed'] == 5
                  and d['counts']['errors'] >= 5 and len(files(X / 'T')) == 5 and [snap(s) for s in srcs] == s0, d)
            every_stop('16-18 비울 수 없는 받은 곳', shots, srcs, s0, ro_after)
        finally:   # 읽기 전용 폴더를 남기면 다음 시험이 그 자리를 지우지 못한다
            _wipe(X)
            _wipe(R / 'shots')
    cons.trash_dir_for = lambda p: str(rtrash)

    # ── 19. 모을 곳의 같은 파일에 확장 속성을 달 수 없다 — 하지 못한 일은 한 일이 아니다
    EXIF, OWN = 'com.hanishiki.exif', 'com.hanishiki.aaa'

    def no_attr(kind, d: Path):
        real = org.set_xattr
        if kind == '잠금':
            os.chflags(d / 'x.jpg', stat.UF_IMMUTABLE)
            return lambda: os.chflags(d / 'x.jpg', 0)
        if kind == '읽기 전용':
            os.chmod(d / 'x.jpg', 0o444)
            return lambda: os.chmod(d / 'x.jpg', 0o644)

        def refuse(p, n, v):
            if n == EXIF:
                raise OSError(errno.ENOTSUP, os.strerror(errno.ENOTSUP), p)
            real(p, n, v)
        org.set_xattr = refuse

        def back():
            org.set_xattr = real
        return back
    for kind in ('잠금', '읽기 전용', '받지 않는 디스크'):
        X = R / 'xa'
        shutil.rmtree(X, ignore_errors=True)
        S, T = X / 'S', X / 'T'
        for i in range(1, 4):
            mk(S / Path(*IMG) / ('%d.jpg' % i), b'pic%d' % i)
        for d in (S, T):
            mk(d / Path(*IMG) / 'x.jpg', b'same bytes')
        _t_setx(S / Path(*IMG) / 'x.jpg', EXIF, b'1')
        s0, t0 = snap(S), snap(T)
        off = no_attr(kind, T / Path(*IMG))
        try:
            d1, _p = go('run', [(S, 'S')], T, mode='move')
            d2, _p = go('run', [(S, 'S')], T, mode='move')
        finally:
            off()
        n = len(cons.journals(str(T)))
        d3, _p = go('undo', [], T, runId=d1.get('runId', ''))
        check('16-19 (%s) 같은 옮기기를 한 번 더 — 빈 판(기록 없음)이라 앞의 큰 판을 되돌릴 수 있다' % kind,
              d1['counts']['placed'] == 3 and d1['counts']['kept_source'] == 1 and d2.get('empty') and not d2.get('runId') and n == 1
              and d3['ok'] and snap(S) == s0 and snap(T) == t0, (d1, d2, n, d3))
    # 둘 중 하나만 달렸다 — 달린 것만 적고, 되돌리면 그것을 뗀다
    X = R / 'xa_part'
    S, T = X / 'S', X / 'T'
    for d in (S, T):
        mk(d / Path(*IMG) / 'x.jpg', b'same bytes')
    for a in (OWN, EXIF):
        _t_setx(S / Path(*IMG) / 'x.jpg', a, b'1')
    off = no_attr('', T)
    try:
        d1, _p = go('run', [(S, 'S')], T, mode='move')
    finally:
        off()
    tx = T / Path(*IMG) / 'x.jpg'
    e = next((e for e in cons.read_journal(cons.journals(str(T))[0])[1].values() if e.get('op') == 'xattr'), {}) if cons.journals(str(T)) else {}
    had = sorted(_t_xattrs(tx))
    d2, _p = go('undo', [], T)
    check('16-19 하나만 달렸으면 그것만 적는다 · 되돌리면 뗀다', OWN in had and EXIF not in had and e.get('state') == 'done' and list(e.get('names') or {}) == [OWN]
          and d1.get('runId') and d2['ok'] and OWN not in _t_xattrs(tx), (d1, had, e, d2, sorted(_t_xattrs(tx))))

    # ── 20. Mountain Duck · 클라우드 — 붙어 있는데 받은 곳 폴더만 지운 것은 '빠짐' 이 아니다. 빠지고 빈 폴더만 남은 것은 빠진 것이다
    real_nm = org._net_mount
    for kind in ('duck', 'cloud'):
        X = R / ('net_' + kind)
        place, T = X / 'mnt' / 'prov', X / 'T'
        S = place / 'S'
        org._net_mount = lambda p, place=place, kind=kind: (kind, str(place)) if (str(p) + '/').startswith(str(place) + '/') else real_nm(p)
        try:
            mk(place / 'other.txt', b'o')
            for i in (1, 2):
                mk(S / Path(*IMG) / ('%d.jpg' % i), b'pic%d' % i)
            s0 = snap(S)
            d, _p = go('run', [(S, 'S')], T, mode='move')
            t1 = snap(T)
            os.rename(place, X / 'away')
            d1, _p = go('undo', [], T)
            place.mkdir()
            d2, _p = go('undo', [], T)
            check('16-20 (%s) 빠졌으면(자리가 없음 · 빈 폴더로 남음) 되돌리지 않고 알린다 — 그 자리에 아무것도 만들지 않는다' % kind,
                  d['ok'] and all(x.get('refused') and org.NOT_ATTACHED in x.get('why', '') for x in (d1, d2))
                  and snap(T) == t1 and not os.listdir(place), (d, d1, d2))
            place.rmdir()
            os.rename(X / 'away', place)
            shutil.rmtree(S)
            d3, _p = go('undo', [], T)
            check('16-20 (%s) 비게 된 받은 곳 폴더를 지웠어도 되돌린다' % kind, d3['ok'] and snap(S) == s0 and not files(T), (d3, files(S), files(T)))
        finally:
            org._net_mount = real_nm

    # ── 21. 되돌리다 멈춘 판 — 화면이 '끝난 판' 으로 보지 않게 undoing 을 단다(그 판에만)
    X = R / 'half'

    def moved(name='S', n=3):
        shutil.rmtree(X, ignore_errors=True)
        S, T = X / name, X / 'T'
        for i in range(1, n + 1):
            mk(S / Path(*IMG) / ('%d.jpg' % i), b'pic%d' % i)
        s0 = snap(S)
        d, _p = go('run', [(S, 'S')], T, mode='move')
        return S, T, s0, d['runId']
    S, T, s0, rid = moved()
    d0, _p = go('resume', [], T, runId=rid)
    check('16-21 끝난 판의 이어 하기 — undoing 없음', d0.get('finished') and d0.get('did') is True and 'undoing' not in d0, d0)
    lk = open(T / 'instagram' / cons.LOCK_NAME, 'a')
    real_away = cons.disk_away
    try:
        import fcntl
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        d1, _p = go('undo', [], T, runId=rid)
        cons.disk_away = lambda p, rec: org.NOT_ATTACHED if str(p) == str(S) else real_away(p, rec)
        d2, _p = go('undo', [], T, runId=rid)
        cons.disk_away = real_away
        check('16-21 시작하기 전의 거절(잠김 · 디스크가 빠짐) — undoing 없음',
              d1.get('refused') and d2.get('refused') and 'undoing' not in d1 and 'undoing' not in d2, (d1, d2))
        fcntl.flock(lk, fcntl.LOCK_UN)
        rc = _forked(lambda: cons.handle(raw('undo', [], T, runId=rid)), lambda: _on_undone(1, lambda: os._exit(9)))
        d3, _p = go('resume', [], T, runId=rid)
        check('16-21 되돌리는 중에 앱이 끝난 판의 이어 하기 — finished · undone 아님 · undoing', rc == 9 and d3.get('finished') is True
              and d3.get('undone') is False and d3.get('undoing') is True and d3.get('runId') == rid, (rc, d3))
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        d4, _p = go('undo', [], T, runId=rid)
        fcntl.flock(lk, fcntl.LOCK_UN)
        cons.disk_away = lambda p, rec: org.NOT_ATTACHED if str(p) == str(S) else real_away(p, rec)
        d5, _p = go('undo', [], T, runId=rid)
        cons.disk_away = real_away
        check('16-21 반쯤 되돌린 판의 거절(잠김 · 디스크가 빠짐)에도 undoing 과 그 판의 이름', all(x.get('refused') and x.get('undoing') is True and x.get('runId') == rid
                                                                                      for x in (d4, d5)), (d4, d5))
    finally:
        cons.disk_away = real_away
        lk.close()
    d6, _p = go('undo', [], T, runId=rid)
    d7, _p = go('resume', [], T, runId=rid)
    d8, _p = go('undo', [], T, runId=rid)
    check('16-21 마저 되돌리면 undoing 이 없다(되돌리기 · 그 뒤의 이어 하기 · 한 번 더)', d6['ok'] and snap(S) == s0 and not files(T) and d7.get('undone') is True
          and not any('undoing' in x for x in (d6, d7, d8)), (d6, d7, d8))
    # 멈춘 되돌리기 · 되돌리다 터진 끝 — 화면이 '되돌림' 으로 적지 않게 partial 도
    S, T, s0, rid = moved()
    off = _on_undone(1, lambda: cons.STOP.set())
    try:
        d1, _p = go('undo', [], T, runId=rid)
    finally:
        off()
        cons.STOP.clear()

    def boom(code):
        def f():
            raise (OSError(code, os.strerror(code)) if code else RuntimeError('boom'))
        return f
    res = []
    real_sweep = cons._sweep_undo_tmps
    for code in (errno.ENOSPC, 0):
        cons._sweep_undo_tmps = lambda dirs, code=code: boom(code)()
        try:
            res.append(go('undo', [], T, runId=rid)[0])
        finally:
            cons._sweep_undo_tmps = real_sweep
    check('16-21 멈춘 되돌리기 · 되돌리다 터진 끝 — partial · undoing · 그 판의 이름',
          all(x.get('partial') and x.get('undoing') is True and x.get('runId') == rid and not x['ok']
                                                                              for x in [d1] + res), (d1, res))
    d2, _p = go('undo', [], T, runId=rid)
    check('16-21 그 뒤 마저 되돌린다', d2['ok'] and snap(S) == s0 and not files(T), d2)

    # ── 옆 — 한 일이 빈 폴더 · 잠금 파일뿐인 판은 빈 판이다
    S, T, s0, rid = moved()
    B = X / 'B'
    lk2 = mk(B / 'tumblr' / 'blog' / 'n.jpg', b'NO')
    os.chmod(lk2, 0)
    t1 = snap(T)
    d1, _p = go('run', [(B, 'B')], T, mode='move')
    os.chmod(lk2, 0o644)
    d2, _p = go('undo', [], T, runId=rid)
    check('16-옆 아무것도 놓지 못한 판 — 빈 판(만든 폴더 · 잠금 파일을 치운다) · 앞 판을 되돌릴 수 있다', not d1['ok'] and d1.get('empty') and not d1.get('runId')
          and d2['ok'] and snap(S) == s0 and not files(T) and all(k in t1 for k in snap(T)), (d1, d2, sorted(set(snap(T)) - set(t1))))

    # ── 옆 — 끝난 판의 일을 맞추지 못했다: '이어 하기를 먼저' 라고 하면 두 단추가 서로를 가리킨다
    S, T, s0, rid = moved()
    jp = cons.journals(str(T))[0]
    seq = max(s for s, e in cons.read_journal(jp)[1].items() if e.get('op') == 'move')
    with open(jp, 'a', encoding='utf-8') as f:
        f.write(json.dumps({'seq': seq, 'state': 'start'}) + '\n')
    bad_one = cons.read_journal(jp)[1][seq]['dst']
    real_hash = cons.Plan.hash

    def sick(self, path, st=None):
        if str(path) == bad_one:
            raise OSError(errno.EIO, os.strerror(errno.EIO), path)
        return real_hash(self, path, st)
    cons.Plan.hash = sick
    try:
        d1, _p = go('undo', [], T, runId=rid)
    finally:
        cons.Plan.hash = real_hash
    n1 = len(files(T))
    d2, _p = go('undo', [], T, runId=rid)
    check('16-옆 끝난 판 — 맞추지 못한 하나만 남기고 되돌린다(이어 하기를 시키지 않는다) · 다시 누르면 그것도',
          d1.get('partial') and d1.get('undoing') and not d1.get('needResume') and n1 == 1 and d2['ok'] and snap(S) == s0 and not files(T), (d1, n1, d2))

    # ── 옆 — 되돌리는 사이 한 번 읽지 못한 파일은 '바뀐 것' 이 아니다
    S, T, s0, rid = moved()
    bad_one = str(T / Path(*IMG) / '2.jpg')
    cons.Plan.hash = sick
    try:
        d1, _p = go('undo', [], T, runId=rid)
    finally:
        cons.Plan.hash = real_hash
    d2, _p = go('undo', [], T, runId=rid)
    check('16-옆 한 번 읽지 못한 파일 — 되돌림으로 적지 않고 다시 누르면 마저', d1.get('partial') and d1['counts']['conflicts'] == 0 and d2['ok'] and snap(S) == s0
          and not files(T), (d1, d2, files(T)))

    # ── 옆 — 모을 곳의 디스크가 빠졌다: 기록을 볼 수 없는 것이지 되돌린 판이 아니다
    S, T, s0, rid = moved()
    disk = X / 'disk'
    disk.mkdir()
    T2 = disk / 'T'
    for i in range(1, 3):
        mk(X / 'S2' / Path(*IMG) / ('%d.jpg' % i), b'q%d' % i)
    s2 = snap(X / 'S2')
    d, _p = go('run', [(X / 'S2', 'S2')], T2, mode='move')
    rid = d['runId']
    os.rename(disk, X / 'unplugged')
    org._net_mount = lambda p: ('volume', str(disk)) if (str(p) + '/').startswith(str(disk) + '/') else real_nm(p)
    try:
        d1, _p = go('resume', [], T2, runId=rid)
        d2, _p = go('undo', [], T2, runId=rid)
    finally:
        org._net_mount = real_nm
    disk.mkdir()   # 홈 폴더 안에 붙인 디스크 — 빠지면 빈 보통 폴더가 남는다
    d3, _p = go('resume', [], T2, runId=rid)
    d4, _p = go('undo', [], T2, runId=rid)
    mk(disk / '새 폴더' / 'x', b'')   # 정말 지운 것이면 — 알린 대로 폴더를 하나 만들면 풀린다
    d7, _p = go('resume', [], T2, runId=rid)
    shutil.rmtree(disk)
    check('16-옆 모을 곳의 디스크가 빠진 채 이어 하기 · 되돌리기 — 그렇다고 알린다(끝났다 · 되돌렸다 하지 않는다)',
          not any(x.get('finished') or x.get('undone') or x.get('gone') or x.get('runId') for x in (d1, d3)) and org.NOT_ATTACHED in d1.get('why', '')
          and all(x.get('refused') for x in (d2, d4)) and org.NOT_ATTACHED in d2.get('why', '') and '비어 있습니다' in d3['why'] and '비어 있습니다' in d4['why'],
          (d1, d2, d3, d4))
    os.rename(X / 'unplugged', disk)
    d5, _p = go('undo', [], T2, runId=rid)
    check('16-옆 다시 연결하면 되돌린다', d5['ok'] and snap(X / 'S2') == s2 and not files(T2), d5)
    check('16-옆 그 거절은 알린 대로 하면 풀린다(모을 곳을 정말 지웠을 때)', '새 폴더를 하나' in d3['why'] and d7.get('gone') and d7.get('undone'), (d3, d7))
    d6, _p = go('resume', [], X / 'T_none', runId=rid)
    check('16-옆 디스크는 있는데 모을 곳이 없으면 예전처럼 gone', d6.get('gone') and d6.get('undone') and d6.get('did') is False, d6)

    # ── 옆 — 기록을 반만 읽었다(흔들리는 디스크): 읽은 데까지만 되돌리고 '되돌림' 이라 하지 않는다 — 줄마다
    class Half:
        def __init__(self, f, n):
            self.f, self.n = f, n

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            self.f.close()

        def __iter__(self):
            for i, ln in enumerate(self.f):
                if i >= self.n:
                    raise OSError(errno.EIO, os.strerror(errno.EIO))
                yield ln
    bad, n = [], 0
    with _Quick():
        while True:
            n += 1
            S, T, s0, rid = moved()
            total = len(lines(T))
            if n >= total:
                break
            cons.open = lambda p, mode='r', *a, n=n, **kw: Half(open(p, mode, *a, **kw), n) if mode == 'rb' and str(p).endswith('.jsonl') \
                and sys._getframe(1).f_code.co_name == 'read_journal' else open(p, mode, *a, **kw)
            try:
                d1, _p = go('undo', [], T, runId=rid)
            finally:
                del cons.open
            left = len(files(T))
            d2, _p = go('undo', [], T, runId=rid)
            if d1['ok'] or left != 3 or not d2['ok'] or snap(S) != s0 or files(T):
                bad.append((n, d1, left, d2, files(T)))
    check('16-옆 반만 읽은 기록 — 되돌리지 않고 알린다 · 다시 누르면 모두(줄마다)', n > 10 and not bad, (n, bad[:2]))

    # ── 옆 — 되돌리는 사이 받은 곳의 디스크가 빠졌다: 남은 것을 '원본이 없다' 로 두고 끝내지 않는다 — 일마다
    for mode in ('move', 'copy'):
        bad, n = [], 0
        with _Quick():
            while True:
                n += 1
                shutil.rmtree(X, ignore_errors=True)
                disk, T = X / 'disk', X / 'T'
                S = disk / 'S'
                for i in range(1, 4):
                    mk(S / Path(*IMG) / ('%d.jpg' % i), b'pic%d' % i)
                cons.trash_dir_for = lambda p, disk=disk: str(disk / 'Trashes') if str(p).startswith(str(disk)) else str(rtrash)
                s0 = snap(S)
                with _Far():
                    d, _p = go('run', [(S, 'S')], T, mode=mode)

                def unplug():
                    os.rename(disk, X / 'unplugged')
                    disk.mkdir()   # 빈 마운트 자리
                out = []
                off = _on_undone(n, lambda: (unplug(), out.append(1)))
                cons.disk_away = lambda p, rec: (org.NOT_ATTACHED if (str(p) + '/').startswith(str(disk) + '/') and (X / 'unplugged').exists()
                                                 else real_away(p, rec))
                try:
                    d1, _p = go('undo', [], T, runId=d['runId'])
                finally:
                    off()
                    cons.disk_away = real_away
                if not out:
                    break
                junk = sorted(os.listdir(disk))
                shutil.rmtree(disk)
                os.rename(X / 'unplugged', disk)
                d2, _p = go('undo', [], T, runId=d['runId'])
                # 마지막 일을 되돌린 뒤에 빠졌으면 다 되돌린 것이다
                if junk or not (d1['ok'] or d1.get('partial') and d1.get('undoing') and '디스크가 빠졌습니다' in d1.get('why', '')) or not d2['ok'] \
                        or snap(S) != s0 or files(T):
                    bad.append((n, junk, d1, d2, files(T), files(S)))
        cons.trash_dir_for = lambda p: str(rtrash)
        check('16-옆 되돌리는 사이 받은 곳의 디스크가 빠짐(%s) — 멈추고 알린다 · 연결하면 마저(일마다)' % ('옮기기' if mode == 'move' else '복사'), n > 3 and not bad, (n, bad[:2]))

    # ── 옆 — 받은 곳 것은 휴지통에서 돌아왔는데 모을 곳의 사본은 그 뒤 바뀌었다: 남긴 것을 알린다
    shutil.rmtree(X, ignore_errors=True)
    S, T = X / 'S', X / 'T'
    mk(S / Path(*IMG) / '1.jpg', b'pic1')
    s0 = snap(S)
    with _Far():
        go('run', [(S, 'S')], T, mode='move')
    mk(T / Path(*IMG) / '1.jpg', b'pic1 + exif')
    d, _p = go('undo', [], T)
    check('16-옆 바뀐 사본을 모을 곳에 두었으면 그렇다고 알린다(받은 곳은 제자리로)', not d['ok'] and d['counts']['conflicts'] == 1 and d['counts']['restored'] == 1
          and [c['path'] for c in d['conflicts']] == [str(T / Path(*IMG) / '1.jpg')] and snap(S) == s0 and files(T) == ['/'.join(IMG) + '/1.jpg'], d)

    # ── 옆 — 네트워크 디스크는 해 놓고 답만 잃을 때가 있다: 오류로 끝났다고 '하지 않은 일' 로 적지 않는다 — 이름을 바꾸는 일마다
    BLIND, EXISTS, LINK = ' · 바로 뒤에는 볼 수도 없다', " · '이미 있다' 로 답한다", ' · 배타적 이름 바꾸기가 없는 디스크'

    class Lost:
        """이름 바꾸기(이름 달기 · 바꿔 끼우기 · 빈 폴더 지우기)를 해 놓고 오류로 답한다 — every 번에 한 번, first 번째부터.
        BLIND — 그 바로 뒤의 한 번은 볼 수도 없다. EXISTS — 이름 달기는 오류가 아니라 '이미 있다' 로 답한다. LINK — 이름 달기의 하드 링크에서."""
        def __init__(self, every, first, how):
            self.every, self.first, self.how, self.n, self.hide = every, first, how, 0, False

        def wrap(self, f):
            def g(*a, **kw):
                got = f(*a, **kw)
                self.n += 1
                if self.n > 400:   # 예전엔 LINK 에서 ' (2)', ' (3)' … 하드 링크를 끝없이 달았다 — 멈춰 세워 실패로 보인다
                    raise RuntimeError('이름을 끝없이 바꾼다')
                if self.n % self.every == self.first:
                    if self.how == EXISTS and f is self.real[0]:
                        return False
                    self.hide = self.how == BLIND and f is not self.real[2]
                    raise OSError(errno.EIO, os.strerror(errno.EIO), str(a[0]))
                return got
            return g

        def lstat(self, p, **kw):
            if self.hide:
                self.hide = False
                raise OSError(errno.ENXIO, os.strerror(errno.ENXIO), str(p))
            return self.real[3](p, **kw)

        def __enter__(self):
            self.real = (org.publish, os.replace, os.rmdir, os.lstat, os.link, org._lib)
            if self.how == LINK:
                org._lib, os.link = (lambda: None), self.wrap(os.link)
            else:
                org.publish = self.wrap(org.publish)
            os.replace, os.rmdir, os.lstat = self.wrap(os.replace), self.wrap(os.rmdir), self.lstat
            return self

        def __exit__(self, *_a):
            org.publish, os.replace, os.rmdir, os.lstat, os.link, org._lib = self.real

    def all_kinds():
        """장부 · 다시 받을 목록 · 같은 파일 · 걸음 표시 · 못 옮긴 캡쳐 — 이름을 바꾸는 일이 갈래마다 있다. (받은 곳들, 지금 모습을 재는 함수)."""
        srcs, T, cap = ledgers()[:2], X / 'T', X / 'cap' / 'c.jpg'
        for q in srcs:
            mk(q / 'twitter' / ACCT[0] / 'media' / '1.jpg', b'one')
        mk(T / 'twitter' / ACCT[0] / '.hanishiki_walk_x.json', b'{}')
        mk(cap, b'cap')
        side = mk(X / 'cap' / ('c.jpg' + cons.SIDE_SUFFIX), json.dumps({'dest': str(srcs[0] / 'twitter' / ACCT[0] / 'media' / 'c.jpg')}).encode())
        return srcs, lambda: ([snap(q) for q in srcs], snap(T), json.loads(side.read_bytes()), sorted(os.listdir(side.parent)))
    cap = dict(staged_dirs=[str(X / 'cap')])
    cons.trash_dir_for = lambda p: str(trash_in(X))   # 통째로 떠 두는 X 안에
    turns = [(5, k) for k in range(5)] + [(1, 0)]   # 다섯에 하나씩(자리마다 한 번) · 모두
    ways = (('', turns), (BLIND, turns), (EXISTS, turns[-1:]), (LINK, turns[-1:]))
    for far in (False, True):
        disk, where = _Far if far else contextlib.nullcontext, '다른 디스크' if far else '같은 디스크'
        for how, at in ways:
            bad, most = {'합치기': [], '되돌리기': []}, {'합치기': 0, '되돌리기': 0}
            for every, first in at:
                _wipe(X)
                srcs, now = all_kinds()
                was, lost = now(), Lost(every, first, how)
                with _Quick(), disk():
                    with lost:
                        d, _p = go('run', [(q, q.name) for q in srcs], X / 'T', mode='move', **cap)
                    u, _p = go('undo', [], X / 'T', runId=d.get('runId'), **cap)
                most['합치기'] = max(most['합치기'], lost.n)
                if not u['ok'] or now() != was or how != BLIND and not d['ok']:
                    bad['합치기'].append((every, first, d.get('why') or d['ok'], u.get('why') or u['ok'], files(X / 'T'), [files(q) for q in srcs]))
            _wipe(X)
            _wipe(R / 'done')
            srcs, now = all_kinds()
            was = now()
            with _Quick(), disk():
                go('run', [(q, q.name) for q in srcs], X / 'T', mode='move', **cap)
                _clone_tree(X, R / 'done')
                for every, first in at:
                    rid, lost = back_to(R / 'done'), Lost(every, first, how)
                    with lost:
                        u, _p = go('undo', [], X / 'T', runId=rid, **cap)
                    if how == BLIND and u.get('partial'):
                        u, _p = go('undo', [], X / 'T', runId=rid, **cap)
                    most['되돌리기'] = max(most['되돌리기'], lost.n)
                    if not u['ok'] or now() != was:
                        bad['되돌리기'].append((every, first, u, files(X / 'T'), [files(q) for q in srcs]))
            for phase, b in bad.items():
                check('16-옆 해 놓고 오류로 답한 %s(%s%s) — 되돌리면 처음 그대로(이름을 바꾸는 일마다)' % (phase, where, how),
                      most[phase] > (10 if how == BLIND else 15) and not b, (most[phase], len(b), b[:2]))   # 볼 수도 없던 장부의 일은 다음 번으로 미뤄 첫 번의 일이 적다
        # 되돌린 일을 적지 못했다(가득 찬 디스크) — 한 일을 모른 채 같은 자리의 그 앞의 일로 넘어가면, 다음번에 장부를 모을 곳에 다시 두고 성공했다고 했다
        for old in (False, True):   # old — 앞의 도우미가 이미 그렇게 넘어간 판
            stuck, full = [], []

            def no_room():
                full.append(1)
                raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
            for every, first in turns[:5]:
                rid, ops = back_to(R / 'done'), getattr(cons, '_PUT_OPS', ())
                off = _on_undone(lambda k: k % every == first, no_room, instead=True)
                cons._PUT_OPS = () if old else ops
                try:
                    with _Quick(), disk():
                        u1, _p = go('undo', [], X / 'T', runId=rid, **cap)
                finally:
                    off()
                    cons._PUT_OPS = ops
                with _Quick(), disk():
                    u, _p = go('undo', [], X / 'T', runId=rid, **cap)
                if not u1.get('partial') or not u['ok'] or now() != was:
                    stuck.append((every, first, u1, u, files(X / 'T'), [files(q) for q in srcs]))
            check('16-옆 되돌린 일을 적지 못함(%s%s) — 다시 누르면 처음 그대로(줄마다)' % (where, ' · 앞 도우미가 남긴 판' if old else ''), len(full) > 15 and not stuck,
                  (len(full), len(stuck), stuck[:2]))
    _wipe(X)
    _wipe(R / 'done')
    cons.trash_dir_for = lambda p: str(rtrash)

    # ── 옆 — 배타적 이름 바꾸기가 없는 디스크(하드 링크를 달고 옛 이름을 지운다)에서 그 사이 끊겼다: 한 파일의 두 이름 — 마저 옮기거나 거둔다
    def linked():
        for q in (X / 'S1', X / 'S2'):
            mk(q / 'youtube' / '.yt_archive.txt', b'youtube ' + q.name.encode() + b'\n')
            mk(q / Path(*IMG) / '1.jpg', b'one')
            mk(q / Path(*IMG) / (q.name + '.jpg'), q.name.encode())
        mk(X / 'T' / Path(*IMG) / '.hanishiki_walk_x.json', b'{}')
        return [X / 'S1', X / 'S2']

    def die_at_link(n):
        real, k = os.link, [0]

        def link(a, b, **kw):
            real(a, b, **kw)
            k[0] += 1
            if k[0] == n:
                os._exit(9)
        org._lib, os.link = (lambda: None), link
    cons.trash_dir_for = lambda p: str(trash_in(X))
    for tag in ('되돌리기', '이어 하고 되돌리기', '되돌리다 끊긴 뒤 되돌리기'):
        bad, n, rc = [], 0, 9
        while rc == 9:
            n += 1
            _wipe(X)
            srcs = linked()
            was = [snap(q) for q in srcs + [X / 'T']]
            pairs = [(q, q.name) for q in srcs]
            with _Quick():
                if tag.startswith('되돌리다'):
                    go('run', pairs, X / 'T', mode='move')
                rc = _forked(lambda: go('undo', [], X / 'T') if tag.startswith('되돌리다') else go('run', pairs, X / 'T', mode='move'), lambda: die_at_link(n))
                d = {}
                if tag.startswith('이어') and rc == 9:
                    d, _p = go('resume', [], X / 'T')
                    if not d['ok'] or any(files(q) for q in srcs):
                        bad.append((n, '이어 하기', d, [files(q) for q in srcs]))
                if rc == 9 or not tag.startswith('되돌리다'):
                    d, _p = go('undo', [], X / 'T')
                    if not d['ok'] or [snap(q) for q in srcs + [X / 'T']] != was:
                        bad.append((n, d, files(X / 'T'), [files(q) for q in srcs]))
        check('16-옆 하드 링크만 단 채 끊김 — %s: 처음 그대로(링크마다)' % tag, n > 5 and rc == 0 and not bad, (n, rc, len(bad), bad[:2]))
    # 파일 번호를 지어내는 디스크에서는 다른 파일도 '한 파일의 두 이름' 으로 보일 수 있다 — 내용까지 같을 때만 옛 이름을 지운다
    real_two, left = getattr(cons, '_two_names', None), None
    for n in range(1, 30):
        _wipe(X)
        pairs = [(q, q.name) for q in linked()]
        with _Quick():
            rc = _forked(lambda: go('run', pairs, X / 'T', mode='move'), lambda: die_at_link(n))
        left = next((e['src'] for e in cons.read_journal(cons.journals(str(X / 'T'))[0])[1].values()
                     if e.get('state') == 'start' and e.get('how') == 'rename'), None)
        if left or rc != 9:
            break
    os.replace(mk(X / 'new', b'new version'), left)   # 끊긴 사이 수집기가 그 파일을 새로 썼다
    cons._two_names = lambda a, b: True
    try:
        with _Quick():
            d, _p = go('resume', [], X / 'T')
    finally:
        cons._two_names = real_two
        if real_two is None:
            del cons._two_names
    check('16-옆 두 이름처럼 보여도 내용이 다르면 지우지 않는다',
          d['ok'] and [q for q in X.rglob('*.jpg') if q.is_file() and q.read_bytes() == b'new version'], (left, d, files(X)))
    # 같은 이름을 두 길로 부른 것은 두 이름이 아니다 — 거두면 하나뿐인 이름이 없어진다
    one = mk(X / 'S1' / 'd' / 'a.jpg', b'a')
    os.link(one, X / 'other.jpg')
    os.symlink(X / 'S1' / 'd', X / 'way')
    two = getattr(cons, '_two_names', lambda a, b: None)
    check('16-옆 두 이름 가리기 — 다른 이름만 · 링크된 폴더로 본 같은 이름은 아니다',
          two(str(one), str(X / 'other.jpg')) is True and two(str(one), str(X / 'way' / 'a.jpg')) is False and two(str(one), str(one)) is False)
    _wipe(X)
    cons.trash_dir_for = lambda p: str(rtrash)

    # ── 옆 — 다 쓴 임시 사본만 남기고 끊겼는데 받은 곳에는 그 파일이 없다: 제자리에 두지 못했다고 유일한 사본을 지우거나 잊지 않는다
    for mode in ('copy', 'move'):
        S, T = X / 'S', X / 'T'
        _wipe(X)
        for i in range(1, 4):
            mk(S / Path(*IMG) / ('%d.jpg' % i), b'only%d' % i)
        s0 = snap(S)
        with _Quick(), _Far():
            d, _p = go('run', [(S, 'S')], T, mode=mode)
            rid, one = d['runId'], T / Path(*IMG) / '2.jpg'
            jp = Path(cons.journals(str(T))[0])
            seq = next(q for q, e in cons.read_journal(str(jp))[1].items() if e.get('dst') == str(one))
            tmp = one.with_name('.cons-%s-1-9.part' % rid)   # 이름을 달기 바로 전에 끊긴 판 — 그 뒤 받은 곳의 것이 없어졌다
            os.rename(one, tmp)
            for q in list((trash_in(X)).glob('2*.jpg')) + list(rtrash.glob('2*.jpg')) + [S / Path(*IMG) / '2.jpg']:
                q.unlink(missing_ok=True)
            recs = [json.loads(ln) for ln in jp.read_text(encoding='utf-8').splitlines()]   # 판의 끝과 그 일의 끝이 적히기 전
            recs = [q for q in recs if q.get('state') != 'done' or q.get('seq', seq) != seq] + [{'seq': seq, 'state': 'start', 'tmp': str(tmp), 'trash': ''}]
            jp.write_text(''.join(json.dumps(q) + '\n' for q in recs), encoding='utf-8')
            real_pub = org.publish

            def no_name(a, b):
                if '.cons-' in os.path.basename(str(a)):
                    raise OSError(errno.EACCES, os.strerror(errno.EACCES), str(b))
                return real_pub(a, b)
            org.publish = no_name
            try:
                d1, _p = go('resume', [], T, runId=rid)
                said = [m for m in logs('warning') if str(tmp) in m]
            finally:
                org.publish = real_pub
            held = tmp.is_file()
            d2, _p = go('undo', [], T, runId=rid)
        there = files(T) + files(S)
        ok = d2['ok'] and snap(S) == s0 if mode == 'move' else not d2['ok'] and d2['counts']['conflicts'] == 1 and one.read_bytes() == b'only2'
        check('16-옆 유일한 임시 사본(%s) — 제자리에 두지 못하면 지우지 않고 알린다 · 되돌리기가 마저 맞춘다' % ('복사' if mode == 'copy' else '옮기기'), held and len(said) == 1
              and not d1['ok'] and ok and not tmp.exists(), (held, said, d1, d2, there))
    _wipe(X)

    # ── 옆 — 이어 하기: 다 옮긴 뒤 비게 된 받은 곳을 지웠다 / 폴더는 있는데 그 디스크가 아니다
    shutil.rmtree(X, ignore_errors=True)
    S, T = X / 'S', X / 'T'
    for i in range(1, 4):
        mk(S / Path(*IMG) / ('%d.jpg' % i), b'pic%d' % i)
    s0 = snap(S)
    real_put = cons.Journal.put

    def last_line(self, **rec):
        if rec.get('op') == 'run' and rec.get('state') == 'done':
            os._exit(9)
        real_put(self, **rec)
    rc = _forked(lambda: cons.handle(raw('run', [S], T, mode='move')), lambda: setattr(cons.Journal, 'put', last_line))
    shutil.rmtree(S)
    d1, _p = go('resume', [], T)
    d2, _p = go('undo', [], T)
    check('16-옆 비게 된 받은 곳을 지운 뒤에도 이어 하기로 끝낸다(그 받은 곳도 옮긴 것으로) · 되돌리면 다시 생긴다',
          rc == 9 and d1['ok'] and not d1.get('stopped') and d1.get('did') is True and d1.get('sources') == [str(S)] and not d1.get('skipped')
          and d2['ok'] and snap(S) == s0 and not files(T), (rc, d1, d2))
    shutil.rmtree(X, ignore_errors=True)
    S, T, S2 = X / 'mnt' / 'S', X / 'T', X / 'S2'
    for d, b in ((S, b'pic'), (S2, b'two')):
        for i in range(1, 4):
            mk(d / Path(*IMG) / ('%s%d.jpg' % (d.name, i)), b + b'%d' % i)
    s0 = [snap(S), snap(S2)]
    mnt, real_ism, real_mof = str(X / 'mnt'), os.path.ismount, cons.mount_of
    on = [True]
    os.path.ismount = lambda p: on[0] if str(p) == mnt else real_ism(p)
    cons.mount_of = lambda p: mnt if on[0] and str(p).startswith(mnt) else real_mof(p)
    try:
        uk = _run_stop_after([(S, 'S'), (S2, 'S2')], T, lambda op: str(op.get('src', '')).endswith('S1.jpg'), mode='move')
        os.rename(mnt, str(X / 'unplugged'))
        on[0] = False
        S.mkdir(parents=True)   # 빠진 자리에 같은 이름의 빈 폴더
        d1, _p = go('resume', [], T)
        d2, _p = go('undo', [], T)
        check('16-옆 이어 하기 — 받은 곳 폴더가 있어도 그 디스크가 아니면 걷지 않고(살피지 못함) 적어 둔 디스크를 덮어쓰지 않는다',
              d1.get('skipped') == [str(S)] and d1.get('sources') == [str(S2)] and d2.get('refused')
              and org.NOT_ATTACHED in d2.get('why', '') and not files(S), (uk, d1, d2))
        shutil.rmtree(mnt)
        os.rename(str(X / 'unplugged'), mnt)
        on[0] = True
        d3, _p = go('undo', [], T)
        check('16-옆 다시 연결하면 되돌린다', d3['ok'] and [snap(S), snap(S2)] == s0 and not files(T), (d3, files(T)))
    finally:
        os.path.ismount, cons.mount_of = real_ism, real_mof
    shutil.rmtree(R, ignore_errors=True)


def regressions18(check, work: Path) -> None:
    """검토 18회차(2027-01-01) — 되돌리다 받은 곳의 장부를 휴지통에서 꺼내지 못했다(잠깐의 오류): 그것을 합친 모을 곳의 장부와 처음 둔 사본도 함께
    다음으로 미룬다. 예전엔 합친 것만 미루고 처음 사본을 되돌린 것으로 적어, 다시 누르면 첫 받은 곳의 장부가 모을 곳에 남았는데도 다 되돌렸다고 했다."""
    R = work / 'regr18'
    shutil.rmtree(R, ignore_errors=True)
    X = R / 'w'
    cons.trash_dir_for = lambda p: str(X / 'trash')

    def make(filled: bool) -> list:
        _wipe(X)
        out = []
        for q, n in (('S1', '5'), ('S2', '6'), ('S3', '7')):
            a = X / q / 'twitter' / 'new'
            mk(a / '.hanishiki_media_retry_new_complete.json', json.dumps({n: {'tries': 1}}).encode())
            mk(a / 'media' / (n + '.jpg'), n.encode())
            mk(X / q / 'youtube' / '.yt_archive.txt', b'youtube ' + q.encode() + b'\n')
            if XL:
                wb_write(a / 'new_complete.xlsx', TW_HDR, [[n, 'https://x.com/a/status/' + n, 't' + n, '0', '2025/11/0%s 09:00' % n]])
            out.append(X / q)
        if filled:
            mk(X / 'T' / 'youtube' / '.yt_archive.txt', b'youtube zzz\n')
        return out
    for far in (False, True):
        for filled in (False, True):
            bad, n, most = [], 0, 0
            while n < 60:
                n += 1
                srcs = make(filled)
                was = [snap(q) for q in srcs + [X / 'T']]
                real, k = cons._publish, [0]

                def one_fails(a, b, *r, **kw):
                    if str(a).startswith(str(X / 'trash') + os.sep):
                        k[0] += 1
                        if k[0] == n:
                            raise OSError(errno.EIO, os.strerror(errno.EIO))
                    return real(a, b, *r, **kw)
                with _Quick(), _Far() if far else contextlib.nullcontext():
                    d, _p = go('run', [(q, q.name) for q in srcs], X / 'T', mode='move')
                    cons._publish = one_fails
                    try:
                        u1, _p = go('undo', [], X / 'T', runId=d.get('runId'))
                    finally:
                        cons._publish = real
                    hit = k[0] >= n
                    u2, _p = go('undo', [], X / 'T', runId=d.get('runId')) if hit else (u1, None)
                most = max(most, k[0])
                now = [snap(q) for q in srcs + [X / 'T']]
                if not d['ok'] or (hit and not u1.get('partial')) or not u2['ok'] or now != was:
                    bad.append((n, u1.get('why'), u2.get('why') or u2['ok'], files(X / 'T')))
                if not hit:
                    break
            check('18 되돌리다 휴지통에서 하나를 못 꺼냈다(%s%s) — 다시 누르면 처음 그대로(하나마다)' % ('다른 디스크' if far else '같은 디스크', ' · 모을 곳에 이미 있음' if filled else ''),
                  n > 3 and not bad, (n, most, len(bad), bad[:2]))
    _wipe(X)


def regressions_ui(check, work: Path) -> None:
    """검토 5회차 5 · 6 · 7 · 8 · 9 — 화면의 합치기 조각(index.html)을 떼어 jsc(맥의 JavaScriptCore)로 돌린다(앱 없이 · 몇 초)."""
    import re
    import subprocess
    if not C.js_shell():
        check('화면 조각을 돌릴 jsc(우분투는 node)가 있다', False)
        return
    html = (CHERNOBYL / 'resources' / 'html' / 'index.html').read_text(encoding='utf-8')
    a = html.index('        // ── 합치기 — 여러 곳에 나눠 받은 저장 폴더를 한 곳으로')
    b = html.index('        // ── 크롤링 ──', a)
    consts = [re.search(r'const ORG_PLATFORMS = \[.*?\]\];', html, re.S).group(0), re.search(r'const pathIdMap = \{.*?\};', html, re.S).group(0)]
    body = (HERE / 'unit' / 'ut_consolidate_ui.js').read_text(encoding='utf-8')
    js = work / 'ut_consolidate_ui.run.js'
    js.write_text(UI_PRELUDE + '\n'.join(consts) + '\n' + html[a:b] + '\n' + body, encoding='utf-8')
    # ★ jsc 는 ASCII 가 아닌 경로를 열지 못한다(디스크 이름이 일본어 · 한글이면) — 그 폴더에서 이름만 넘긴다
    r = subprocess.run(C.js_shell() + [js.name], cwd=str(work), capture_output=True, text=True, timeout=60)
    out = r.stdout
    n = 0
    for ln in out.splitlines():
        t = ln.strip()
        if t.startswith(('✔', '✘')):
            name, _sep, det = t[1:].strip().partition('  — ')
            check('화면 ' + name, t.startswith('✔'), det)
            n += 1
    check('화면 조각 시험이 끝까지 돌았다(jsc)', r.returncode == 0 and 'END' in out and n >= 15, (r.returncode, (r.stderr or out)[-600:]))


def main() -> int:
    check = C.Checks()
    if not XL:
        print('  ⚠ openpyxl 이 없어(이 파이썬 · 번들 파이썬 모두) 엑셀 합치기 갈래는 건너뜁니다', flush=True)
    work = C.work_dir('unit_consolidate')
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    trash = trash_in(work)
    real_trash = cons.trash_dir_for
    cons.trash_dir_for = lambda p: str(trash)   # 진짜 휴지통 대신

    # ── 미리 보기 — 받은 곳 셋
    W = work / 'three'
    A, B, Cc, T = build3(W)
    S3 = [(A, 'A'), (B, 'B'), (Cc, 'C')]
    src_before = {str(p): snap(p) for p, _l in S3}
    t_before = snap(T)
    done, plan = go('plan', S3, T)
    tot = plan['totals']
    want = {'new': 8 if XL else 7, 'same': 2, 'conflict': 1, 'xlsx': 4 if XL else 0, 'state': 6, 'skipped': 4}
    check('미리 보기 갈래 수 — 새것 · 같음 · 이름 겹침 · 엑셀 · 숨은 표시 · 건너뜀', all(tot[k] == v for k, v in want.items()),
          ({k: tot[k] for k in want}, want))
    check('미리 보기는 아무것도 바꾸지 않는다(받은 곳 · 모을 곳 그대로)',
          snap(T) == t_before and all(snap(p) == src_before[str(p)] for p, _l in S3))
    check("옛 이름 x · bsky 는 twitter · bluesky 로 센다", set(plan['platforms']) == {'twitter', 'bluesky', 'pixiv', 'youtube'}
          and 'alice' in plan['platforms']['twitter']['accounts'], sorted(plan['platforms']))
    check('모르는 맨 위 폴더(misc)는 두고 알린다', any(u['name'] == 'misc' for u in plan['flags']['unknown']), plan['flags']['unknown'])
    check("이름 겹침은 '(2)' 로 미리 알린다", [os.path.basename(c['dst']) for c in plan['conflicts']] == ['20251104_0000_conf-2(k2) (2).jpg'],
          plan['conflicts'])
    if XL:
        check("깨진 엑셀은 미리 보기에서 '(from C)' 로", [os.path.basename(k['kept_as']) for k in plan['kept_as']] == ['alice_likes (from C).xlsx'],
              plan['kept_as'])
    check('링크는 따라가지 않는다(파일 링크 · 폴더 링크 둘 다 건너뜀)', plan['flags']['links'] == 2, plan['flags'])

    # ── 복사
    done, plan = go('run', S3, T)
    rid = done.get('runId', '')
    check('복사 — 끝남', done['ok'] and done['counts']['errors'] == 0, done)
    check('복사 — 받은 곳은 바이트 · 시각 그대로', all(snap(p) == src_before[str(p)] for p, _l in S3))
    tw = T / 'twitter' / 'alice' / 'media' / 'tweets'
    check("이름 겹침은 '(2)' 로 · 원래 것은 그대로", (tw / '20251104_0000_conf-2(k2).jpg').read_bytes() == b'TW-2-A'
          and (tw / '20251104_0000_conf-2(k2) (2).jpg').read_bytes() == b'TW-2-B')
    ga = [n for n in os.listdir(tw) if unicodedata.normalize('NFC', n) == NFC_GA]
    check('NFC/NFD 이름 — 같은 파일은 한 번만', len(ga) == 1 and (tw / ga[0]).read_bytes() == b'GA', ga)
    check('링크는 따라가지 않는다(모을 곳에 링크 · 링크 너머 파일 없음)',
          not (tw / 'link.jpg').exists() and not (T / 'twitter' / 'alice' / 'linkdir').exists()
          and not any(v == ('OUTSIDE',) or (isinstance(v, tuple) and v[0] == b'OUTSIDE') for v in snap(T).values()))
    check("x → twitter · bsky → bluesky (옛 이름 폴더를 만들지 않는다)", not (T / 'x').exists() and not (T / 'bsky').exists()
          and (T / 'bluesky' / 'bob' / 'media' / 'bob' / 'posts' / '20251104_1200_b (r2).jpg').read_bytes() == b'BS-2')
    check('임시 · .DS_Store · 모르는 폴더는 가져오지 않는다', not any(k.endswith(('.part', '.DS_Store')) for k in files(T)) and not (T / 'misc').exists())
    parked = T / cons.WORK_DIR / rid / cons.MARKS_DIR / 'twitter' / 'alice' / '.hanishiki_walk_tw_complete_tweets_m0.json'
    check('걸음 표시 — 받은 곳 것은 가져오지 않고, 새 것을 받은 모을 곳 계정의 표시는 이 판 폴더로(다음 수집이 끝까지 본다)',
          not [k for k in files(T) if '.hanishiki_walk_' in k] and parked.read_bytes() == b'{"top": "T"}'
          and done['counts']['marks'] == 1, ([k for k in files(T) if '.hanishiki_walk_' in k], done['counts']))
    retry = json.loads((T / 'twitter' / 'alice' / '.hanishiki_media_retry_alice_complete.json').read_text())
    check('다시 받을 목록은 ID 를 합친다(같은 ID 면 모을 곳 쪽 기록)', set(retry) == {'10', '20'} and retry['10']['tries'] == 1, retry)
    arch = (T / 'youtube' / '.yt_archive.txt').read_text().splitlines()
    check('yt-dlp 장부는 줄을 합친다(모을 곳 줄이 먼저)', arch == ['youtube zzz', 'youtube aaa', 'youtube bbb', 'youtube ccc'], arch)
    check('임시 파일이 남지 않는다', not temps(T), temps(T))
    if XL:
        x = T / 'twitter' / 'alice' / 'alice_complete.xlsx'
        rows = wb_rows(x)
        ids = [r[0][0] for r in rows]
        r2 = next(r for r in rows if r[0][0] == '2')
        r1 = next(r for r in rows if r[0][0] == '1')
        r3 = next(r for r in rows if r[0][0] == '3')
        check('엑셀 — 키의 합 · 트위터 장부는 created_at 내림차순', ids == ['3', '2', '1'], ids)
        check('엑셀 — 같은 ID 는 모을 곳 줄이 이기고 빈칸만 채운다', r1[2][0] == 'hello' and r2[2][0] == 'text-two-B' and r2[3][0] == '5',
              (r1, r2))
        check("엑셀 — '=' 로 시작하는 글은 글(수식 아님)", r3[2] == ('=1+1', 's'), r3[2])
        wb = openpyxl.load_workbook(x)
        ws = wb.active
        check('엑셀 — 머리 줄 · 꾸밈 · 칸 너비 그대로', [c.value for c in ws[1]] == TW_HDR and ws['A1'].font.bold
              and ws['A1'].fill.fgColor.rgb.endswith('0070C0') and ws.column_dimensions['C'].width == 55)
        bk = T / cons.WORK_DIR / rid / 'xlsx_backup' / 'twitter' / 'alice' / 'alice_complete.xlsx'
        check('엑셀 — 합치기 전 원본을 떠 둔다(한 번만 · 원래 바이트)', bk.exists() and bk.read_bytes() == t_before['twitter/alice/alice_complete.xlsx'][0])
        keys = [(r[0][0], r[1][0]) for r in wb_rows(T / 'bluesky' / 'bob' / 'excel' / 'bob_posts.xlsx')]
        check('엑셀 — 블루스카이는 (type, uri) 로', sorted(keys) == [('like', 'at://b/1'), ('post', 'at://b/1'), ('post', 'at://b/2')], keys)
        check("엑셀 — 읽지 못한 장부는 합치지 않고 '(from C)' 로 옆에",
              (T / 'twitter' / 'alice' / 'alice_likes (from C).xlsx').read_bytes() == b'PK\x03\x04 broken'
              and (T / 'twitter' / 'alice' / 'alice_likes.xlsx').read_bytes() == t_before['twitter/alice/alice_likes.xlsx'][0])
        check('엑셀 — 새 장부(모을 곳에 없음)는 그대로 복사', (T / 'pixiv' / '123_complete.xlsx').exists())
        check("엑셀 — xlsx 알림(합친 줄 수 · 옆에 둔 이름)", any(e['ev'] == 'xlsx' and e.get('merged_rows') == 2 for e in EVENTS)
              and any(e['ev'] == 'xlsx' and e.get('kept_as') for e in EVENTS))
    nj = len(cons.journals(T))
    done2, _p = go('run', S3, T)
    c2 = done2['counts']
    check('다시 돌리면 할 일 없음(둔 것 0 · 합친 것 0 · 새 기록 없음)', done2['ok'] and c2['placed'] == 0 and c2['merged'] == 0
          and c2['unions'] == 0 and c2['conflict'] == 0 and len(cons.journals(T)) == nj, (c2, len(cons.journals(T)), nj))
    done3, _p = go('undo', [], T)
    check('되돌리기(복사) — 모을 곳이 처음 그대로(합친 장부는 떠 둔 원본으로)', done3['ok'] and snap(T) == t_before,
          (done3, sorted(set(snap(T)) ^ set(t_before))))
    check('되돌리기(복사) — 받은 곳 그대로', all(snap(p) == src_before[str(p)] for p, _l in S3))
    tr = sorted(os.listdir(trash)) if trash.exists() else []
    check('되돌리기(복사) — 치운 사본 · 합친 장부는 휴지통으로(아주 지우지 않음)', '20251103_1420_hi-1(k1).jpg' in tr and 'ガ.jpg' in
          [unicodedata.normalize('NFC', x) for x in tr] and (not XL or 'alice_complete.xlsx' in tr), tr)
    shutil.rmtree(trash, ignore_errors=True)
    done4, _p = go('undo', [], T)
    check('되돌린 판은 다시 되돌리지 않는다', not done4['ok'] and '되돌릴 합치기가 없습니다' in done4.get('why', ''), done4)

    # openpyxl 이 없는 파이썬(/usr/bin/python3 로 떨어짐) — 합치지 않고 옆에
    W2 = work / 'noxl'
    mk(W2 / 'S' / 'twitter' / 'u' / 'u_complete.xlsx', b'SRC-XLSX')
    mk(W2 / 'T' / 'twitter' / 'u' / 'u_complete.xlsx', b'TGT-XLSX')
    real_op = cons._openpyxl
    cons._openpyxl = lambda: None
    try:
        done, plan = go('run', [(W2 / 'S', 'S')], W2 / 'T')
    finally:
        cons._openpyxl = real_op
    check("openpyxl 이 없으면 합치지 않고 '(from S)' 로", done['ok'] and (W2 / 'T' / 'twitter' / 'u' / 'u_complete (from S).xlsx').read_bytes() == b'SRC-XLSX'
          and (W2 / 'T' / 'twitter' / 'u' / 'u_complete.xlsx').read_bytes() == b'TGT-XLSX', done)

    # ── 옮기기 — 같은 디스크는 이름 바꾸기
    def build_move(M: Path):
        MA, MB, MT = M / 'MA', M / 'MB', M / 'MT'
        mk(MA / 'twitter' / 'carol' / 'media' / 'a.jpg', b'A-bytes')
        mk(MA / 'twitter' / 'carol' / 'media' / 'b.jpg', b'B-bytes')
        mk(MA / 'twitter' / 'carol' / '.hanishiki_walk_tw_x.json', b'{"top": "MA"}')
        mk(MB / 'twitter' / 'carol' / 'media' / 'a.jpg', b'A-bytes')     # 같은 바이트 — 받은 곳 쪽은 휴지통으로
        mk(MB / 'twitter' / 'carol' / 'media' / 'c.jpg', b'C-bytes')
        mk(MB / 'twitter' / 'carol' / 'media' / 'tmp.part', b'PART')      # 건너뜀 — 받은 곳에 남는다
        mk(MT / 'twitter' / 'carol' / '.keep', b'')
        if XL:
            wb_write(MA / 'twitter' / 'carol' / 'carol_complete.xlsx', TW_HDR, [['5', 'u5', 'five', '0', '2025/11/06 00:00']])
            wb_write(MT / 'twitter' / 'carol' / 'carol_complete.xlsx', TW_HDR, [['4', 'u4', 'four', '0', '2025/11/01 00:00']])
        return MA, MB, MT

    M = work / 'move1'
    MA, MB, MT = build_move(M)
    before = {k: snap(M / k) for k in ('MA', 'MB', 'MT')}
    renames = []
    real_mr = cons._move_rename
    cons._move_rename = lambda s, d: (renames.append(s), real_mr(s, d))[1]
    try:
        done, plan = go('run', [(MA, 'MA'), (MB, 'MB')], MT, mode='move')
    finally:
        cons._move_rename = real_mr
    got = files(MT)
    check('옮기기 — 같은 디스크는 이름 바꾸기(복사 없음)', done['ok'] and done['counts']['renamed'] == 3 and done['counts']['copied'] == 0
          and done['counts']['cloned'] == 0 and len(renames) == 3, (done, renames))
    check('옮기기 — 모을 곳에 모두', {'twitter/carol/media/a.jpg', 'twitter/carol/media/b.jpg', 'twitter/carol/media/c.jpg'} <= set(got), got)
    trashed = sorted(os.listdir(trash)) if trash.exists() else []
    check('옮기기 — 같은 바이트 · 받은 곳의 걸음 표시 · 합친 장부의 원본은 휴지통으로(지우지 않음)',
          sorted(trashed) == sorted(['a.jpg', '.hanishiki_walk_tw_x.json'] + (['carol_complete.xlsx'] if XL else [])), trashed)
    check('옮기기 — 걸음 표시는 가져오지 않는다', '.hanishiki_walk_tw_x.json' not in ' '.join(got), got)
    check('옮기기 — 빈 폴더만 지운다(받은 곳 맨 위는 남고, 건너뛴 파일이 있는 폴더도 남는다)',
          MA.is_dir() and not (MA / 'twitter').exists() and (MB / 'twitter' / 'carol' / 'media' / 'tmp.part').exists())
    done, _p = go('undo', [], MT)
    check('되돌리기(옮기기) — 받은 곳 · 모을 곳 모두 처음 그대로', done['ok'] and all(snap(M / k) == before[k] for k in before),
          (done, {k: sorted(set(snap(M / k)) ^ set(before[k])) for k in before}))
    check('되돌리기(옮기기) — 휴지통에서 돌아옴(남는 것은 되돌리며 치운 합친 장부뿐)',
          sorted(os.listdir(trash) if trash.exists() else []) == (['carol_complete.xlsx'] if XL else []), os.listdir(trash) if trash.exists() else [])

    # ── 옮기기 — 다른 디스크(EXDEV 로 흉내): 복사 → 확인 → 휴지통. 확인에 실패한 것은 받은 곳에 남는다
    M = work / 'move2'
    MA, MB, MT = build_move(M)
    before = {k: snap(M / k) for k in ('MA', 'MB', 'MT')}

    def exdev(_s, _d):
        raise OSError(errno.EXDEV, 'cross-device')
    real_sha = cons.sha256_of
    bad = []

    def sha_once_bad(p):
        if os.path.basename(p).startswith('.cons-') and not bad:
            bad.append(p)
            return 'f' * 64
        return real_sha(p)
    cons._move_rename = exdev
    cons.sha256_of = sha_once_bad
    try:
        done, plan = go('run', [(MA, 'MA'), (MB, 'MB')], MT, mode='move')
    finally:
        cons._move_rename = real_mr
        cons.sha256_of = real_sha
    check('다른 디스크 — 복사 길로(이름 바꾸기 아님)', done['counts']['renamed'] == 0 and done['counts']['placed'] == 3, done['counts'])
    check('지문이 다르면 받은 곳을 그대로 둔다(첫 파일 a.jpg)', (MA / 'twitter' / 'carol' / 'media' / 'a.jpg').read_bytes() == b'A-bytes'
          and done['counts']['kept_source'] >= 1 and not done['ok'], done)
    check('확인된 것만 휴지통으로 · 모을 곳에는 모두(a.jpg 는 MB 쪽에서)', {'b.jpg', 'c.jpg', 'a.jpg'} <= set(os.listdir(trash))
          and {'twitter/carol/media/a.jpg', 'twitter/carol/media/b.jpg', 'twitter/carol/media/c.jpg'} <= set(files(MT)), (os.listdir(trash), files(MT)))
    check('임시 파일이 남지 않는다(지문이 다른 사본도 지움)', not temps(MT), temps(MT))
    done, _p = go('undo', [], MT)
    check('되돌리기(다른 디스크 옮기기) — 처음 그대로', done['ok'] and all(snap(M / k) == before[k] for k in before),
          (done, {k: sorted(set(snap(M / k)) ^ set(before[k])) for k in before}))

    # ── 멈춘 뒤 이어 하기
    SR = work / 'resume'
    for i in range(6):
        mk(SR / 'S' / 'instagram' / 'u' / 'posts' / ('%d.jpg' % i), b'IG-%d' % i)
    ST = SR / 'T'
    ST.mkdir(parents=True)
    t0 = snap(ST)
    calls = []
    real_run_op = cons.Runner.run_op

    def stop_after(self, op):
        real_run_op(self, op)
        calls.append(op['src'])
        if len(calls) == 2:
            org.STOP.set()
    cons.Runner.run_op = stop_after
    try:
        done, _p = go('run', [(SR / 'S', 'S')], ST)
    finally:
        cons.Runner.run_op = real_run_op
        org.STOP.clear()
    rid = done.get('runId', '')
    check('멈춤 — 하던 파일까지 끝내고 멈춘다', done.get('stopped') and len(files(ST / 'instagram')) == 2, (done, files(ST)))
    # 죽은 판처럼 — 반쯤 쓴 임시 파일과 'start' 만 있는 기록 한 줄
    orphan = ST / 'instagram' / 'u' / 'posts' / ('.cons-%s-1-999.part' % rid)
    mk(orphan, b'HALF')
    jp = ST / cons.WORK_DIR / (rid + '.jsonl')
    with open(jp, 'a', encoding='utf-8') as f:
        f.write(json.dumps({'seq': 9999, 'op': 'copy', 'state': 'start', 'src': str(SR / 'S' / 'instagram' / 'u' / 'posts' / '5.jpg'),
                            'dst': str(ST / 'instagram' / 'u' / 'posts' / '5.jpg'), 'tmp': str(orphan), 'hash': 'x'}) + '\n')
    done, _p = go('resume', [], ST)
    metas, ents = cons.read_journal(str(jp))
    check('이어 하기 — 끝남 · 6개 모두', done['ok'] and len(files(ST / 'instagram')) == 6, (done, files(ST)))
    check('이어 하기 — 임시 파일 없음', not temps(ST), temps(ST))
    check("이어 하기 — 기록의 모든 일이 끝남(done · void) · 판 끝 표시", all(e.get('state') in ('done', 'void') for e in ents.values())
          and any(m.get('op') == 'run' and m.get('state') == 'done' for m in metas), [e for e in ents.values() if e.get('state') == 'start'])
    done, _p = go('resume', [], ST)
    check('끝난 판은 다시 이어 하지 않는다', not done['ok'] and '이어 할 합치기가 없습니다' in done.get('why', ''), done)
    done, _p = go('undo', [], ST)
    check('되돌리기(이어 한 판) — 처음 그대로', done['ok'] and snap(ST) == t0, sorted(set(snap(ST)) ^ set(t0)))

    # ── 빈 공간이 모자라면 시작하지 않는다(다른 디스크에서 복사할 바이트 + 10GB)
    SP = work / 'space'
    mk(SP / 'S' / 'tumblr' / 'blog' / 'photo' / 'p.jpg', b'P' * 1000)
    real_dev, real_vfs = cons._dev, os.statvfs

    class FakeVfs:
        f_bavail, f_frsize = 1000, 4096
    cons._dev = lambda p: -1                      # 모든 받은 파일이 다른 디스크에 있는 것처럼
    os.statvfs = lambda p: FakeVfs()
    try:
        done, plan = go('run', [(SP / 'S', 'S')], SP / 'T')
    finally:
        cons._dev, os.statvfs = real_dev, real_vfs
    check('빈 공간이 모자라면 시작하지 않는다', not done['ok'] and cons.NEED in done.get('why', '') and not plan['space']['ok']
          and plan['space']['need'] == 1000 and not (SP / 'T').exists(), (done, plan['space']))

    # ── 겹침 — 모을 곳이 받은 곳 안(아직 없는 폴더 · 있는 폴더 둘 다)
    OV = work / 'overlap'
    mk(OV / 'S' / 'twitter' / 'a' / '1.jpg', b'1')
    done, plan = go('run', [(OV / 'S', 'S')], OV / 'S' / 'merged')
    check('모을 곳이 받은 곳 안(새 폴더)이면 하지 않는다', not done['ok'] and done.get('why') == cons.OVERLAP and not (OV / 'S' / 'merged').exists(), done)
    (OV / 'S' / 'twitter' / 'a' / 'sub').mkdir()
    done, plan = go('run', [(OV / 'S', 'S')], OV / 'S' / 'twitter' / 'a' / 'sub')
    check('모을 곳이 받은 곳 안(있는 폴더)이면 하지 않는다', not done['ok'] and done.get('why') == cons.OVERLAP, done)
    done, plan = go('plan', [(OV / 'S', 'S'), (OV / 'S' / 'twitter', 'S2')], OV / 'T')
    check('받은 곳끼리 겹치면 하지 않는다', not done['ok'] and done.get('why') == cons.OVERLAP_SRC, done)

    # ── 빠진 디스크 · 응답 없는 마운트 — 들여다보지 않고 알린다. 다른 받은 곳은 그대로 합친다
    DM = work / 'dead'
    duck = DM / 'duck' / 'conn'
    mk(duck / 'save' / 'twitter' / 'zed' / 'z.jpg', b'Z')
    mk(DM / 'live' / 'twitter' / 'zed' / 'l.jpg', b'L')
    real_net, real_probe = org._net_mount, org._probe_alive
    org._net_mount = lambda p: ('duck', str(duck)) if str(p).startswith(str(duck)) else (None, None)
    org._probe_alive = lambda mp, timeout=8.0: False
    dead_before = snap(duck)
    try:
        done, plan = go('run', [(duck / 'save', 'NAS'), (DM / 'live', 'live')], DM / 'T')
        check('응답 없는 마운트는 들여다보지 않고 알린다 · 다른 곳은 합친다', done['ok'] and files(DM / 'T') == ['twitter/zed/l.jpg']
              and plan['flags']['dead'] and org.NOT_ATTACHED in plan['flags']['dead'][0]['why'] and snap(duck) == dead_before,
              (done, plan['flags']['dead'], files(DM / 'T')))
        done, plan = go('run', [(DM / 'live', 'live')], duck / 'save' / 'T')
        check('모을 곳이 응답 없는 마운트면 하지 않는다', not done['ok'] and org.NOT_ATTACHED in done.get('why', '') and snap(duck) == dead_before, done)
    finally:
        org._net_mount, org._probe_alive = real_net, real_probe

    # ── 잠금 — 이미 잡힘은 거절, 잠금을 못 거는 디스크는 알리고 잠금 없이
    LK = work / 'lock'
    mk(LK / 'S' / 'fanbox' / 'cr' / 'media' / 'f.jpg', b'F')
    real_flock = org.fcntl.flock

    def flock_err(code):
        def f(*_a):
            raise OSError(code, os.strerror(code))
        return f
    try:
        org.fcntl.flock = flock_err(errno.EWOULDBLOCK)
        done, _p = go('run', [(LK / 'S', 'S')], LK / 'T')
        check("이미 잡힌 잠금은 '다른 합치기' 로 거절", not done['ok'] and '다른 합치기' in done.get('why', '') and not files(LK / 'T' / 'fanbox' / 'cr'), done)
        org.fcntl.flock = flock_err(errno.ENOTSUP)
        done, _p = go('run', [(LK / 'S', 'S')], LK / 'T2')
        check('잠금을 지원하지 않는 디스크는 알리고 잠금 없이', done['ok'] and 'fanbox/cr/media/f.jpg' in files(LK / 'T2')
              and any('잠금 없이' in m for m in logs('warning')), (done, files(LK / 'T2')))
    finally:
        org.fcntl.flock = real_flock

    # ── 이름 길이 — '(2)' 를 붙여도 이름 하나 255바이트를 넘지 않는다(정리하기와 같은 규칙)
    long = 'あ' * 90 + '.jpg'
    n2 = org.numbered(long, 2)
    check("긴 이름의 '(2)' 도 255바이트 안 · 확장자 그대로", len(n2.encode('utf-8')) <= 255 and n2.endswith(' (2).jpg'), len(n2.encode()))

    regressions(check, work)
    if XL:
        regressions2(check, work)
    regressions3(check, work)
    regressions4(check, work)
    regressions5(check, work)
    regressions6(check, work)
    regressions7(check, work)
    regressions8(check, work)
    regressions9(check, work)
    regressions10(check, work)
    regressions11(check, work)
    regressions12(check, work)
    regressions13(check, work)
    regressions15(check, work)
    regressions16(check, work)
    regressions18(check, work)
    regressions_ui(check, work)

    cons.trash_dir_for = real_trash
    mine = os.path.join(str(Path.home()), '.Trash') if not cons.LINUX else os.path.join(
        os.environ.get('XDG_DATA_HOME') or os.path.join(str(Path.home()), '.local', 'share'), 'Trash', 'files')
    check('진짜 휴지통 자리 — 홈 디스크면 내 휴지통', real_trash(str(Path.home())) == mine, (real_trash(str(Path.home())), mine))
    return check.summary()


if __name__ == '__main__':
    sys.exit(main())
