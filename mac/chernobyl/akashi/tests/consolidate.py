#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""합치기 시험 — 격리 사본의 '합치기' 탭을 실제로 눌러, 여러 곳에 나눠 받은 가짜 저장 폴더를 한 곳으로 모으는지 본다.

    python3 -B akashi/tests/consolidate.py      # 혼자(약 1분)
    python3 -B akashi/tests/run_all.py --only consolidate

사용자(2026-12-10): "제가 습관적으로 다운받을때 여러곳에다가 나눠서 받는데 그거 통합하는거 프로그램좀 앱 내부에 만들어주삼".

살피는 것:
  1 앱이 아는 곳 불러오기 — 탭 저장 경로 · 内閣会 감시 경로가 받은 곳으로, 가장 많이 쓰는 탭 경로가 모을 곳으로(그 자리는 꺼 둠)
  2 미리 보기 — 새로 · 같음 · 이름 겹침 · 장부 · 표시 · 건너뜀 숫자가 화면에, 플랫폼 · 계정 표, 모르는 폴더 알림, 시작 단추가 풀림
  3 겹치는 받은 곳(모을 곳 안)을 넣으면 붉은 경고 · 시작 단추 잠김
  4 복사 — 모을 곳의 나무(옛 이름 x · bsky 는 지금 이름으로) · '(2)' · 장부의 ID 합집합(머리 줄 그대로) · 받은 곳은 바이트 · 시각까지 그대로 ·
    걸음 표시는 모을 곳 것만 · 다시 하면 새로 0 · 설정에 화면 상태가 남음
  5 옮기기(새 묶음) — 같은 디스크면 이름만 바꿈 · 같은 내용은 확인 뒤 휴지통(격리 사본의 ~/.Trash) · 빈 폴더 치움
  6 마지막 합치기 되돌리기 — 받은 곳 나무가 처음과 같다
  7 수집이 돌고 있으면 합치기를 거절한다(바쁨 · 까닭)
  8 화면 JS 오류 없음
  검토 3회차(2026-12-12) 회귀: 불러오기는 아는 수집 탭 칸만(디스크 설정 임시 폴더 settings-disk-path · crawl-path 는 넣지 않음) ·
  켠 받은 곳과 겹치는 곳은 꺼서 까닭과 함께 · 새 파일을 둔 모을 곳 계정의 걸음 표시는 이 판 폴더로(되돌리면 제자리) ·
  저장 경로 바꾸기 뒤 되돌리면 예전 경로로 되돌릴지 묻고(탭 · 内閣会 감시 · 설정 저장) · 멈춘(partial) 되돌리기는 '되돌림' 으로 적지 않음
  검토 2회차(2026-12-11) 회귀: 손대지 않은 탭(기본 ~/Downloads)은 모을 곳 후보로 세지 않음 · 후보가 갈리지 않으면 고르지 않음 ·
  미리 보기에 内閣会 감시 경로 알림 · 저장 경로 바꾸기는 그 판의 받은 곳을 쓰던 탭(그 판의 플랫폼)과 内閣会 감시만(확인 창에 목록) ·
  '같아서 건너뜀' 은 그 판이 센 것(미리 보기 숫자를 섞지 않음)
  검토(2026-12-11) 회귀: 플랫폼을 모두 끄면 미리 보기 · 시작이 잠김(모두가 아님) · 한 일 없는 다시 돌림은 '마지막 합치기' 를 바꾸지
  않음 · 'start' 로 끊긴 판을 바로 적음(done 없이 내려도 이어 하기) · 마지막 합치기를 몰라도 runId 없이 되돌리기
모든 자료는 지어낸 것이다.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import paths  # noqa: E402

TOOLS = Path(__file__).resolve().parent.parent.parent / 'resources' / 'tools'
_spec = importlib.util.spec_from_file_location('organize_tool', str(TOOLS / 'organize.py'))
org = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(org)   # 장부를 표준 라이브러리로 되읽는다(org._xlsx_rows)

TW_HDR = ['id', 'tweet_url', 'text', 'bookmark_count', 'created_at']
# 장부는 openpyxl 이 있는 번들 파이썬으로 만든다(앱의 장부 꼴 — 머리 줄 굵게 · 색)
_MKXLSX = r'''
import sys, json, os, openpyxl
from openpyxl.styles import Font, PatternFill
for path, header, rows in json.loads(sys.stdin.read()):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(header)
    for c in ws[1]:
        c.font = Font(bold=True); c.fill = PatternFill('solid', fgColor='0070C0')
    for r in rows:
        ws.append(r)
    wb.save(path)
'''


def mk(p: Path, data: bytes) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def tw_row(i: int, day: int) -> list:
    return [str(i), 'https://x.com/alice/status/%d' % i, '글 %d' % i, '0', '2026/11/%02d 12:00' % day]


def build(base: Path, py: Path) -> dict:
    """받은 곳 셋(A: 트위터 탭 · B: 블루스카이 탭 · C: 内閣会 감시)과 모을 곳 T(디스코드 탭 경로 — 이미 받은 것이 조금 있다)."""
    A, B, Cc, T = base / 'diskA', base / 'diskB', base / 'watchC', base / 'main'
    m = 'twitter/alice/media/tweets/alice/'
    mk(A / m / '20261101_1200_a (1).jpg', b'A1' * 50)            # 새로
    mk(A / m / '20261102_1200_s (2).jpg', b'SS' * 40)            # 같음(T 에도)
    mk(A / m / '20261103_1200_c (3).jpg', b'X1' * 30)            # 이름 겹침 → (2)
    mk(A / 'twitter/alice/.hanishiki_walk_tw_alice_tweets.json', b'{"top":"9"}')   # 걸음 표시 — 모을 곳 것만
    mk(A / m / '20261104_1200_p.jpg.part', b'partial')           # 건너뜀
    mk(B / 'x/alice/media/tweets/alice/20261105_1200_b (5).jpg', b'B2' * 20)   # 옛 이름 x → twitter
    mk(B / 'bsky/bob/media/bob/posts/20261105_1200_hi (rk1).jpg', b'P1' * 25)  # 옛 이름 bsky → bluesky
    mk(B / 'Unknown/stuff.txt', b'not ours')                     # 플랫폼 폴더가 아님 — 그대로
    mk(Cc / 'twitter/carol/media/tweets/carol/20261106_1200_c (6).jpg', b'C1' * 15)
    mk(A / 'inner/fanbox/zz/media/z.jpg', b'IN')                  # 회귀 3-3 · 4-2 — A 안의 다른 탭 저장 뿌리(그 안에 fanbox/) → 따로 된 받은 곳으로 켬
    mk(T / m / '20261102_1200_s (2).jpg', b'SS' * 40)
    mk(T / m / '20261103_1200_c (3).jpg', b'X0' * 30)
    mk(T / 'twitter/alice/.hanishiki_walk_tw_alice_tweets.json', b'{"top":"4"}')
    books = [
        [str(A / 'twitter/alice/alice_complete.xlsx'), TW_HDR, [tw_row(3, 3), tw_row(2, 2), tw_row(1, 1)]],
        [str(T / 'twitter/alice/alice_complete.xlsx'), TW_HDR, [tw_row(4, 4), tw_row(3, 3)]],
        [str(B / 'bsky/bob/excel/bob_posts.xlsx'), ['type', 'uri', 'text'], [['post', 'at://did:plc:fake/app.bsky.feed.post/rk1', '안녕']]],
    ]
    r = subprocess.run([str(py), '-B', '-c', _MKXLSX], input=json.dumps(books), text=True, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError('장부를 만들지 못함: ' + r.stderr[-300:])
    return {'A': A, 'B': B, 'C': Cc, 'T': T}


def snapshot(root: Path) -> dict:
    out = {}
    for p in sorted(root.rglob('*')):
        if p.is_file():
            st = p.stat()
            out[str(p.relative_to(root))] = (hashlib.sha256(p.read_bytes()).hexdigest(), st.st_mtime_ns)
    return out


def tree(dest: Path) -> list:
    return sorted(str(p.relative_to(dest)) for p in dest.rglob('*') if p.is_file() and '.hanishiki_consolidate' not in p.parts)


def cfg_now() -> dict:
    return json.loads((paths.data_dir(C.ISO / 'home') / paths.CONFIG_NAME).read_text(encoding='utf-8'))


def wait_idle(p, secs=90):
    t0 = time.time()
    time.sleep(0.3)
    while time.time() - t0 < secs:
        if p.eval('_consRunning', retry=True) is False:
            return p.eval("document.getElementById('cons-meta').textContent", retry=True), time.time() - t0
        time.sleep(0.3)
    return None, None


def plan_nums(p) -> dict:
    return p.eval("(function(){var o={};document.querySelectorAll('#cons-plan-sum b[data-k]').forEach(function(b){o[b.dataset.k]=+b.textContent});return o})()") or {}


def kv(p) -> dict:
    return p.eval("(function(){var o={};['placed','same','conflict','merged','trashed','errors'].forEach(function(k){o[k]=document.getElementById('cons-kv-'+k).textContent});return o})()") or {}


def log_text(p) -> str:
    return p.eval("document.getElementById('consolidate-log').textContent") or ''


def main() -> int:
    check = C.Checks()
    app = C.test_app()
    py = paths.bundled_python(app) if app else None
    if not py:
        print('번들 파이썬이 없습니다 — 빌드부터')
        return 2
    try:
        if not C.iso_start():
            return 2
        base = C.saves() / 'cons'
        R = build(base, py)
        A, B, Cc, T = R['A'], R['B'], R['C'], R['T']
        before = {k: snapshot(R[k]) for k in ('A', 'B', 'C')}
        t_orig = [x for x in tree(T) if not x.endswith('.hanishiki_consolidate.lock')]
        with C.page() as p:
            time.sleep(1.5)
            p.eval("switchTab('consolidate')")
            time.sleep(0.6)
            shown = p.eval("(function(){var t=document.getElementById('tab-consolidate');return !!t && t.offsetParent!==null})()")
            check('합치기 탭이 열린다(정리하기 바로 다음 메뉴)', shown is True and p.eval(
                "(function(){var n=[].map.call(document.querySelectorAll('.sidebar-nav .nav-item, .nav-item'),function(e){return e.textContent.trim()});"
                "var i=n.findIndex(function(t){return t.indexOf('정리하기')>=0});return i>=0 && n[i+1].indexOf('합치기')>=0})()") is True, shown)
            # ★ 격리 홈에도 ~/Downloads(받은 것이 있는) — 손대지 않은 탭 넷(Tumblr · SpinSpin · Asked · 内閣会)이 이 기본값을 든다.
            #   예전엔 이것을 넷으로 세어 T(두 탭)를 누르고 모을 곳이 되었다(검토 2회차). 이제 기본값은 세지 않는다
            dl = C.ISO / 'home' / 'Downloads'
            mk(dl / 'twitter' / 'zed' / 'media' / 'z.jpg', b'DL')
            # 탭 저장 경로 — 디스코드 · 픽시브 탭이 모을 곳(T, 두 탭이 씀 → 모을 곳 후보 맨 앞), 트위터 탭 A, 블루스카이 탭 B, 内閣会 감시 C
            p.eval("document.getElementById('twitter-path').value=%s; document.getElementById('bsky-path').value=%s;"
                   "document.getElementById('discord-path').value=%s; document.getElementById('pixiv-path').value=%s;"
                   "naikakukaiWatches.push({platform:'twitter', target:'carol', path:%s}); saveConfig();"
                   "window.confirm = function(){ return true };"
                   % tuple(json.dumps(str(x)) for x in (A, B, T, T, Cc)))
            # 회귀 3-3 — 디스크 설정의 임시 폴더(저장 경로들의 위 폴더) · 크롤 경로가 설정(formData)에 저장돼 있다 · Fanbox 탭은 A 안
            crawl = base / 'crawlroot'
            crawl.mkdir(parents=True, exist_ok=True)
            p.eval("document.getElementById('settings-disk-path').value=%s; document.getElementById('crawl-path').value=%s;"
                   "document.getElementById('fanbox-path').value=%s; _doSaveForm();"
                   % tuple(json.dumps(str(x)) for x in (base, crawl, A / 'inner')))
            time.sleep(1.0)
            fd = cfg_now().get('formData') or {}
            check('회귀 3-3 (준비) 임시 폴더 · 크롤 경로가 설정에 저장됨', fd.get('settings-disk-path') == str(base) and fd.get('crawl-path') == str(crawl),
                  {k: fd.get(k) for k in ('settings-disk-path', 'crawl-path')})
            # 1) 앱이 아는 곳 불러오기
            p.eval('consolidateLoadSuggest()')
            t0 = time.time()
            while time.time() - t0 < 15 and not p.eval('consConf.sources.length'):
                time.sleep(0.3)
            time.sleep(0.5)
            srcs = p.eval('consConf.sources.map(function(s){return [s.path, s.on, s.label]})') or []
            tgt = p.eval('consConf.target')
            got = {s[0]: s[1] for s in srcs}
            check('앱이 아는 곳 — 탭 경로 A · B · 内閣会 감시 C 는 켜서, 모을 곳(T)은 꺼서 목록에',
                  got.get(str(A)) is True and got.get(str(B)) is True and got.get(str(Cc)) is True and got.get(str(T)) is False, srcs)
            check('모을 곳 = 가장 많은 탭이 쓰는 저장 경로(T) — 기본값 그대로인 탭 넷의 ~/Downloads 는 세지 않는다(회귀 2-5)', tgt == str(T)
                  and p.eval('_consTargets.length && _consTargets[0].path') == str(T)
                  and not any(x == str(dl) for x in (p.eval('_consTargets.map(function(x){return x.path})') or [])), (tgt, p.eval('_consTargets')))
            check('회귀 2-5 손대지 않은 탭은 진짜 정한 값이 아니다(기본값) · 바꾼 탭은 정한 값',
                  p.eval("_consTabReal(document.getElementById('tumblr-path'))") is False
                  and p.eval("_consTabReal(document.getElementById('twitter-path'))") is True
                  and '기본값' in (lab_dl := ({s[0]: s[2] for s in srcs}.get(str(dl)) or '')), lab_dl)
            srcp = {s[0]: s for s in srcs}
            check("회귀 3-3 불러오기는 아는 수집 탭 칸만 — 임시 폴더(settings-disk-path · 저장 경로의 위 폴더) · 크롤 경로는 넣지 않는다",
                  str(base) not in srcp and str(crawl) not in srcp and not any('-path' in (s[2] or '') for s in srcs), srcs)
            inner = srcp.get(str(A / 'inner')) or []
            note = p.eval("(consConf.sources.find(function(s){return s.path===%s})||{}).note" % json.dumps(str(A / 'inner'))) or ''
            # ★ 검토 4회차 — A 안의 A/inner 는 다른 탭(Fanbox)의 진짜 저장 뿌리(<뿌리>/fanbox/)라 A 의 플랫폼 폴더 밖이다. 걷는 나무가 갈라져
            #   함께 켜도 겹치지 않는다(예전 3-3 은 꺼서 넣었다 — 그러면 그 탭의 자료가 빠졌다)
            check('회귀 4-2 켠 받은 곳(A) 안의 다른 탭 저장 뿌리(A/inner — 안에 fanbox/)는 따로 된 받은 곳으로 켜서 넣는다(겹침 아님)',
                  inner and inner[1] is True and not note, (inner, note))
            # ~/Downloads 는 이 시험의 받은 곳이 아니다 — 끈다
            p.eval("consolidateToggleSource(consConf.sources.findIndex(function(s){return s.path===%s}), false)" % json.dumps(str(dl)))
            # 후보가 갈리지 않으면(ambiguous) 모을 곳을 저절로 고르지 않는다
            # (불러오기의 답처럼 — 그 요청 번호를 달아 보낸다 · 검토 6회차)
            p.eval("consConf.target=''; _consAddReq=++_consReqSeq; onConsolidateRoots(JSON.stringify({req:_consAddReq, roots:[], ambiguous:true,"
                   " targets:[{path:'/fake/one',label:'a',exists:true,uses:1,data:0},{path:'/fake/two',label:'b',exists:true,uses:1,data:0}]}))")
            amb = p.eval('consConf.target')
            p.eval('consolidateSetTarget(%s)' % json.dumps(str(T)))
            check('회귀 2-5 후보가 갈리지 않으면 모을 곳을 고르지 않는다(알림)', amb == '' and '하나로 갈리지 않아' in log_text(p), (amb, log_text(p)[-120:]))
            # 회귀 2-3 — 이 판의 플랫폼에서 Instagram 을 뺀다(저장 경로 바꾸기가 그 탭을 건드리면 안 된다)
            p.eval("consolidateSetPlat('instagram', false)")
            lab = {s[0]: s[2] for s in srcs}
            check('받은 곳마다 어디서 왔는지(탭 · 内閣会)와 빈 공간', 'Twitter 탭' in (lab.get(str(A)) or '') and '内閣会 감시' in (lab.get(str(Cc)) or '')
                  and '남은 ' in (p.eval("document.querySelector('#cons-sources .cons-src-st').textContent") or ''), lab)
            check('미리 보기 전에는 시작 단추가 잠김', p.eval("document.getElementById('cons-start-btn').disabled") is True)

            # 2) 미리 보기
            p.eval('consolidatePlanNow()')
            meta, _ = wait_idle(p)
            nums = plan_nums(p)
            want = {'new': 6, 'same': 1, 'conflict': 1, 'xlsx': 1, 'state': 1, 'skipped': 1}
            check('미리 보기 숫자 — 새로 6(A/inner 의 fanbox 하나 포함) · 같음 1 · 이름 겹침 1 · 장부 1 · 표시 1 · 건너뜀 1', meta == '미리 봄' and nums == want, (meta, nums))
            keys = p.eval("[].map.call(document.querySelectorAll('#cons-plan-table tr[data-key]'),function(r){return r.dataset.key})") or []
            check('플랫폼 · 계정 표(옛 이름 x · bsky 는 지금 이름으로)', {'twitter', 'twitter/alice', 'twitter/carol', 'bluesky', 'bluesky/bob'} <= set(keys), keys)
            plan_html = p.eval("document.getElementById('cons-plan').textContent") or ''
            check("플랫폼 폴더가 아닌 것은 그대로 둔다고 알림(Unknown)", 'Unknown' in plan_html and not p.eval("!!document.querySelector('#cons-plan .cons-warn')"), plan_html[:200])
            check('미리 보기가 통과하면 시작 단추가 풀림', p.eval("document.getElementById('cons-start-btn').disabled") is False)
            notes = p.eval("[].map.call(document.querySelectorAll('#cons-plan .cons-note'),function(e){return e.textContent}).join(' / ')") or ''
            check('회귀 2-4 받은 곳(C)이 아직 内閣会 감시 경로면 미리 보기가 알린다(저장 경로 바꾸기로 고치라고)',
                  '内閣会 감시 1개' in notes and 'twitter @carol' in notes and '저장 경로 바꾸기' in notes, notes[-300:])
            # 회귀 7 — 플랫폼 체크를 모두 끄면 '모든 플랫폼' 이 아니라 잠김
            plats0 = p.eval('consConf.platforms.slice()') or []
            p.eval("clearLog('consolidate'); consConf.platforms.slice().forEach(function(x){ consolidateSetPlat(x, false) });")
            locked = p.eval("[document.getElementById('cons-plan-btn').disabled, document.getElementById('cons-start-btn').disabled,"
                            " document.getElementById('cons-plan-btn').title]") or []
            p.eval('consolidatePlanNow()')
            time.sleep(0.4)
            check("회귀 7 플랫폼을 모두 끄면 미리 보기 · 시작 잠김 · '하나 이상 고르십시오' · 눌러도 돌지 않음",
                  locked[:2] == [True, True] and '하나 이상' in (locked[2] or '') and p.eval('_consRunning') is False
                  and '플랫폼을 하나 이상 고르십시오' in log_text(p) and p.eval('consConf.platforms.length') == 0, (locked, log_text(p)[-120:]))
            # 화면의 막이를 건너뛰고 빈 목록을 바로 보내도(옮기기) 백엔드가 먼저 거절한다 — 도우미를 띄우지 않고 아무것도 옮기지 않는다
            t_before_bypass = tree(T)
            p.eval("clearLog('consolidate'); _consStart('run', {sources:[{path:%s,label:'A'}], target:%s, platforms:[], mode:'move'})"
                   % (json.dumps(str(A)), json.dumps(str(T))))
            meta7, _ = wait_idle(p, 20)
            lt7 = log_text(p)
            check("회귀 7 빈 플랫폼 목록을 바로 보내도 백엔드가 거절('하나 이상') · 받은 곳 · 모을 곳 그대로",
                  '플랫폼을 하나 이상 고르십시오' in lt7 and meta7 == '실패' and tree(T) == t_before_bypass
                  and snapshot(R['A']) == before['A'], (meta7, lt7[-160:]))
            p.eval("%s.forEach(function(x){ consolidateSetPlat(x, true) });" % json.dumps(plats0))

            # 3) 겹치는 받은 곳(모을 곳 안) — 붉은 경고 · 시작 잠김
            p.eval("consolidateAddSource(%s, '겹침 시험')" % json.dumps(str(T / 'twitter')))
            check('칸을 바꾸면 미리 보기가 낡아 시작 단추가 다시 잠김', p.eval("document.getElementById('cons-start-btn').disabled") is True)
            p.eval('consolidatePlanNow()')
            wait_idle(p)
            warn = p.eval("[].map.call(document.querySelectorAll('#cons-plan .cons-warn'),function(e){return e.textContent}).join(' / ')") or ''
            check('겹침 — 붉은 경고 · 시작 단추 잠김', '겹칩니다' in warn and p.eval("document.getElementById('cons-start-btn').disabled") is True, warn[:160])
            p.eval("consolidateRemoveSource(consConf.sources.findIndex(function(s){return s.label==='겹침 시험'}))")

            # 4) 복사
            p.eval('consolidatePlanNow()')
            wait_idle(p)
            p.eval('consolidateRunNow()')
            meta, took = wait_idle(p)
            k = kv(p)
            check('복사가 끝났다 — 새로 7(겹침 1 · A/inner 의 fanbox 1 포함) · 장부 1 · 문제 0', meta == '끝' and k.get('placed') == '7' and k.get('conflict') == '1'
                  and k.get('merged', '').startswith('1') and k.get('errors') == '0', (meta, k, '%.1fs' % (took or -1)))
            check("회귀 2-6 '같아서 건너뜀' 은 이 판(복사)이 센 것 — 1", k.get('same') == '1', k)
            lastsrc = p.eval('consConf.last && consConf.last.sources') or []
            check('회귀 2-3 마지막 합치기에 이 판의 받은 곳 · 플랫폼(Instagram 없음)을 적는다',
                  {str(A), str(A / 'inner'), str(B), str(Cc)} == set(lastsrc) and 'instagram' not in (p.eval('consConf.last.platforms') or ['instagram'])
                  and 'twitter' in (p.eval('consConf.last.platforms') or []), (lastsrc, p.eval('consConf.last.platforms')))
            tw = 'twitter/alice/media/tweets/alice/'
            want_tree = sorted([
                tw + '20261101_1200_a (1).jpg', tw + '20261102_1200_s (2).jpg', tw + '20261103_1200_c (3).jpg', tw + '20261103_1200_c (3) (2).jpg',
                tw + '20261105_1200_b (5).jpg', 'twitter/alice/alice_complete.xlsx',
                'twitter/carol/media/tweets/carol/20261106_1200_c (6).jpg',
                'bluesky/bob/media/bob/posts/20261105_1200_hi (rk1).jpg', 'bluesky/bob/excel/bob_posts.xlsx',
                'fanbox/zz/media/z.jpg',
            ])
            got_tree = [x for x in tree(T) if not x.endswith('.hanishiki_consolidate.lock')]
            check('모을 곳의 나무 — 모양 그대로 · 옛 이름은 지금 이름으로 · 겹침은 (2) · 플랫폼 아닌 폴더는 안 가져옴', got_tree == want_tree,
                  '\n      더 있음: %s\n      없음: %s' % (sorted(set(got_tree) - set(want_tree)), sorted(set(want_tree) - set(got_tree))))
            check('이름 겹침은 덮지 않음 — 모을 곳의 원래 파일 그대로, 받은 곳의 것은 (2)',
                  (T / tw / '20261103_1200_c (3).jpg').read_bytes() == b'X0' * 30 and (T / tw / '20261103_1200_c (3) (2).jpg').read_bytes() == b'X1' * 30)
            rows = org._xlsx_rows(str(T / 'twitter/alice/alice_complete.xlsx'))
            ids = [r[0] for r in rows[1:]]
            check('장부 — 머리 줄 그대로 · ID 합집합(1~4) · created_at 내림차순(수집기처럼)', rows and rows[0][:5] == TW_HDR and ids == ['4', '3', '2', '1'], rows[:6])
            parked = list((T / '.hanishiki_consolidate').rglob('marks/twitter/alice/.hanishiki_walk_tw_alice_tweets.json'))
            check('회귀 3-1 걸음 표시 — 받은 곳 것은 가져오지 않고, 새 파일을 둔 모을 곳 계정(alice)의 표시는 이 판 폴더로(다음 수집이 끝까지 본다)',
                  not (T / 'twitter/alice/.hanishiki_walk_tw_alice_tweets.json').exists() and len(parked) == 1
                  and parked[0].read_bytes() == b'{"top":"4"}', parked)
            backups = list((T / '.hanishiki_consolidate').rglob('xlsx_backup/*'))
            check('합치기 전 장부를 떠 둠(.hanishiki_consolidate/<runId>/xlsx_backup)', len(backups) == 1, backups)
            check('복사 — 받은 곳이 바이트 · 시각까지 그대로', all(snapshot(R[x]) == before[x] for x in ('A', 'B', 'C')))
            check("끝나면 '각 탭의 저장 경로를 모을 곳으로 바꾸기' 를 한 줄로(누를 때만)", p.eval("!document.getElementById('cons-after').hidden") is True
                  and p.eval("document.getElementById('twitter-path').value") == str(A))
            cc = cfg_now().get('consolidate') or {}
            check('설정에 화면 상태(받은 곳들 · 모을 곳 · 방식 · 마지막 합치기)', cc.get('target') == str(T)
                  and {str(A), str(B), str(Cc), str(T)} <= {s.get('path') for s in cc.get('sources') or []}
                  and cc.get('mode') == 'copy' and (cc.get('last') or {}).get('runId'), {k2: cc.get(k2) for k2 in ('target', 'mode', 'last')})
            run1 = (cc.get('last') or {}).get('runId')
            # 다시 — 새로 0
            p.eval('consolidatePlanNow()')
            wait_idle(p)
            nums2 = plan_nums(p)
            p.eval('consolidateRunNow()')
            meta2, _ = wait_idle(p)
            k2 = kv(p)
            check('다시 하면 새로 0 · 겹침 0(앞 판의 (2) 와 같음)', nums2.get('new') == 0 and nums2.get('conflict') == 0 and k2.get('placed') == '0' and meta2 == '끝', (nums2, k2, meta2))
            last2 = (cfg_now().get('consolidate') or {}).get('last') or {}
            check("회귀 6 한 일 없는 다시 돌림은 '마지막 합치기' 를 바꾸지 않음(지운 기록을 가리키지 않음)",
                  run1 and p.eval('consConf.last && consConf.last.runId') == run1 and last2.get('runId') == run1 and not last2.get('stopped'),
                  (run1, last2))
            check("회귀 5-5 한 일 없는 다시 돌림은 '저장 경로 바꾸기' 를 숨긴다(앞 판의 받은 곳으로 바꾸지 않게)",
                  p.eval("document.getElementById('cons-after').hidden") is True, p.eval("document.getElementById('cons-after').hidden"))
            # 저장 경로 바꾸기(누를 때만) — 이 판의 받은 곳을 쓰던 탭만. 받은 곳이 아닌 탭(YouTube: 다른 곳 · Tumblr: 기본값) ·
            #   이 판이 합치지 않은 플랫폼의 탭(Instagram — 경로는 받은 곳 A)은 그대로
            other = base / 'elsewhere'
            p.eval("document.getElementById('youtube-path').value=%s; document.getElementById('instagram-path').value=%s;"
                   "window._consConfirmMsg=''; window.confirm=function(m){ window._consConfirmMsg=String(m); return true };"
                   % (json.dumps(str(other)), json.dumps(str(A))))
            p.eval('consolidateRepath()')
            time.sleep(1.2)
            val = lambda i: p.eval("document.getElementById(%s).value" % json.dumps(i))
            msg = p.eval('window._consConfirmMsg') or ''
            check('저장 경로 바꾸기 — 받은 곳을 쓰던 탭(Twitter A · Bluesky B)은 모을 곳으로', val('twitter-path') == str(T) and val('bsky-path') == str(T),
                  (val('twitter-path'), val('bsky-path')))
            check('회귀 2-3 받은 곳이 아닌 탭 · 이 판이 합치지 않은 플랫폼의 탭은 그대로(YouTube · Tumblr 기본값 · Instagram)',
                  val('youtube-path') == str(other) and val('tumblr-path') == '~/Downloads' and val('instagram-path') == str(A)
                  and val('discord-path') == str(T), (val('youtube-path'), val('tumblr-path'), val('instagram-path')))
            check('회귀 2-3 확인 창에 바뀔 곳을 하나하나(탭 · 内閣会 감시) — 다른 탭은 없음',
                  'Twitter 탭' in msg and 'Bluesky 탭' in msg and '内閣会 감시 twitter @carol' in msg
                  and 'YouTube' not in msg and 'Instagram' not in msg and 'Tumblr' not in msg, msg)
            time.sleep(0.8)
            nkw = [w.get('path') for w in cfg_now().get('naikakukaiWatches') or [] if w.get('target') == 'carol']
            check('회귀 2-4 内閣会 감시(경로가 받은 곳 C)도 모을 곳으로 · 설정에 저장',
                  p.eval("naikakukaiWatches.filter(function(w){return w.target==='carol'})[0].path") == str(T) and nkw == [str(T)], nkw)
            p.eval("window.confirm = function(){ return true };")

            # 5) 옮기기 — 새 묶음
            mv = C.saves() / 'cons2'
            M, T2 = mv / 'oldA', mv / 'main2'
            mk(M / 'twitter/dave/media/tweets/dave/20261107_1200_d (7).jpg', b'D1' * 33)
            mk(M / 'twitter/dave/media/tweets/dave/20261108_1200_e (8).jpg', b'D2' * 22)
            mk(T2 / 'twitter/dave/media/tweets/dave/20261108_1200_e (8).jpg', b'D2' * 22)
            m_before = snapshot(M)
            ino = lambda f: (lambda st: (st.st_dev, st.st_ino))(os.lstat(f))
            m_new = ino(M / 'twitter/dave/media/tweets/dave/20261107_1200_d (7).jpg')
            m_same = ino(M / 'twitter/dave/media/tweets/dave/20261108_1200_e (8).jpg')
            trash = C.ISO / 'home' / ('.local/share/Trash/files' if C.paths.LINUX else '.Trash')
            far = os.stat(mv).st_dev != os.stat(C.ISO / 'home').st_dev      # 받는 자리가 꽂은 디스크 위다 — 휴지통은 그 디스크의 것
            if far:
                top = mv
                while os.stat(top.parent).st_dev == os.stat(mv).st_dev:
                    top = top.parent
                trash = top / '.Trash-%d' % os.getuid() / 'files'
            p.eval("consConf.sources = [{path:%s, label:'옛 디스크', on:true}]; consolidateSetTarget(%s); consolidateSetMode('move');"
                   "document.getElementById('twitter-path').value=%s; document.getElementById('twitter-path').dispatchEvent(new Event('change'));"
                   "naikakukaiWatches.push({platform:'twitter', target:'dave', path:%s}); saveConfig();"
                   % (json.dumps(str(M)), json.dumps(str(T2)), json.dumps(str(M)), json.dumps(str(M))))
            check("옮기기를 고르면 '확인 뒤에만 휴지통' 경고가 보임", p.eval("!document.getElementById('cons-mode-warn').hidden") is True)
            p.eval('consolidatePlanNow()')
            wait_idle(p)
            p.eval('consolidateRunNow()')
            meta3, _ = wait_idle(p)
            k3 = kv(p)
            dv = 'twitter/dave/media/tweets/dave/'
            check('옮기기 — 새것은 이름만 바꿔 모을 곳으로 · 같은 것은 휴지통으로 · 받은 곳의 빈 폴더는 치움',
                  meta3 == '끝' and (T2 / dv / '20261107_1200_d (7).jpg').read_bytes() == b'D1' * 33
                  and (trash / '20261108_1200_e (8).jpg').read_bytes() == b'D2' * 22 and k3.get('trashed') == '1'
                  and not (M / 'twitter').exists(), (meta3, k3, sorted(os.listdir(trash)) if trash.exists() else '휴지통 없음'))
            # 바이트만 견주면 '복사하고 지움' 도 통과한다(검토 14회차) — 같은 디스크의 이름 바꾸기면 파일 번호(inode)가 그대로다
            check('옮기기 — 정말 이름만 바꿨다(새것 · 휴지통으로 간 것 모두 같은 inode · 복사가 아님)',
                  far or (ino(T2 / dv / '20261107_1200_d (7).jpg') == m_new and ino(trash / '20261108_1200_e (8).jpg') == m_same),      # exFAT 의 파일 번호는 그때그때 붙인 것이다
                  (m_new, ino(T2 / dv / '20261107_1200_d (7).jpg'), m_same, ino(trash / '20261108_1200_e (8).jpg')))
            # 회귀 3-4 — 저장 경로 바꾸기(트위터 탭 · 内閣会 감시 dave 가 받은 곳 M) → 되돌리면 예전 경로로 되돌릴지 묻는다
            p.eval('consolidateRepath()')
            time.sleep(1.0)
            rp = p.eval('consConf.last && consConf.last.repath') or {}
            check('회귀 3-4 저장 경로 바꾸기가 예전 값을 그 판의 기록(last.repath)에 둔다',
                  val('twitter-path') == str(T2) and rp.get('target') == str(T2)
                  and any(x.get('id') == 'twitter-path' and x.get('from') == str(M) for x in rp.get('tabs') or [])
                  and any(w.get('target') == 'dave' and w.get('from') == str(M) for w in rp.get('watches') or []), rp)
            # 6) 되돌리기
            check('되돌리기 단추가 풀림', p.eval("document.getElementById('cons-undo-btn').disabled") is False)
            p.eval("window._consMsgs=[]; window.confirm=function(m){ window._consMsgs.push(String(m)); return true };")
            p.eval('consolidateUndoNow()')
            meta4, _ = wait_idle(p)
            time.sleep(1.2)
            msgs = p.eval('window._consMsgs') or []
            saved = cfg_now()
            dave = [w.get('path') for w in saved.get('naikakukaiWatches') or [] if w.get('target') == 'dave']
            check('회귀 3-4 되돌린 뒤 저장 경로도 예전으로(확인 창에 목록) — 트위터 탭 · 内閣会 감시 · 설정 저장',
                  len(msgs) == 2 and '예전으로 되돌릴까요' in msgs[1] and 'Twitter 탭' in msgs[1] and '内閣会 감시 twitter @dave' in msgs[1]
                  and val('twitter-path') == str(M) and (saved.get('formData') or {}).get('twitter-path') == str(M) and dave == [str(M)]
                  and not p.eval('consConf.last.repath'), (msgs[1:], val('twitter-path'), dave))
            check('마지막 합치기 되돌리기 — 받은 곳 나무가 처음과 같다(이름 · 내용 · 시각) · 모을 곳엔 원래 것만',
                  meta4 == '되돌림' and snapshot(M) == m_before and tree(T2) == [dv + '20261108_1200_e (8).jpg'], (meta4, tree(T2), sorted(snapshot(M))))
            check('되돌린 뒤 같은 판은 다시 되돌리지 않음', p.eval("document.getElementById('cons-undo-btn').disabled") is True)
            # 회귀 11-2 — 경로를 바꿨던 옮기기를 되돌림: 답(예)을 받은 뒤 그 판의 보류(모을 곳)가 남지 않는다 · dave 감시가 쉬지 않는다
            p.eval('consolidateHoldsRefresh()')
            time.sleep(0.8)
            hs = p.eval('_consHoldState') or {}
            rid5 = p.eval('consConf.last && consConf.last.runId')
            check('회귀 11-2 경로를 바꿨던 판을 되돌리고 답한 뒤 — 그 판의 보류 · 쉬는 감시가 없다',
                  rid5 and not hs.get('held') and not [h for h in hs.get('holds') or [] if h.get('runId') == rid5], (rid5, hs))
            # 회귀 3-2 · 3-4 — 멈춘(partial) 되돌리기: '되돌림' 으로 적지 않고(단추가 풀린 채) 이어서 하라고 알리며 저장 경로는 묻지 않는다
            p.eval("window._consMsgs=[]; clearLog('consolidate');"
                   "consConf.last = {runId:'20261212_000000_feed00', target:%s, mode:'move', at:Date.now(), stopped:false, undone:false,"
                   " repath:{target:%s, tabs:[{id:'twitter-path', label:'Twitter 탭', from:'/x/old'}], watches:[]}};"
                   "_consRunning = true; _consCmd = 'undo';"
                   "consolidateEvent(JSON.stringify({ev:'done', ok:false, cmd:'undo', runId:'20261212_000000_feed00', partial:true, stopped:true,"
                   " counts:{restored:1, removed:0, conflicts:0, errors:0}, why:'되돌리기를 멈췄습니다 — 다시 누르면 이어서 되돌립니다'}));"
                   % (json.dumps(str(T2)), json.dumps(str(T2))))
            time.sleep(0.3)
            check("회귀 3-2 멈춘 되돌리기 — '되돌리기를 멈췄습니다 — 다시 누르면 이어서 되돌립니다' · 되돌리기 단추가 풀린 채 · 그 판은 되돌림이 아님",
                  '되돌리기를 멈췄습니다 — 다시 누르면 이어서 되돌립니다' in log_text(p) and p.eval('consConf.last.undone') is False
                  and p.eval("document.getElementById('cons-undo-btn').disabled") is False
                  and p.eval("document.getElementById('cons-meta').textContent") == '되돌리기 멈춤', log_text(p)[-160:])
            check('회귀 3-4 멈춘(partial) 되돌리기는 저장 경로를 되돌릴지 묻지 않는다(기록은 남김)',
                  p.eval('window._consMsgs.length') == 0 and val('twitter-path') == str(M) and p.eval('!!consConf.last.repath') is True)
            p.eval("window.confirm = function(){ return true };")

            # 회귀 5 — 'start' 를 받으면 바로 '멈춘 마지막 합치기' 로 적는다. 'done' 이 runId 없이 와도(멈춤이 늦어 내림) 그대로
            p.eval("_consRunning = true; _consCmd = 'run';"
                   "consolidateEvent(JSON.stringify({ev:'start', runId:'20261211_000000_abcdef', cmd:'run', target:%s, mode:'copy'}));"
                   % json.dumps(str(T)))
            time.sleep(1.0)
            saved = (cfg_now().get('consolidate') or {}).get('last') or {}
            check("회귀 5 'start' 를 받자마자 runId · 멈춤으로 적고 설정에 저장", saved.get('runId') == '20261211_000000_abcdef' and saved.get('stopped') is True, saved)
            p.eval("consolidateEvent(JSON.stringify({ev:'done', ok:false, cmd:'run', counts:{}, why:'멈췄습니다', stopped:true}))")
            time.sleep(0.3)
            check("회귀 5 runId 없는 끝(내림)에도 끊긴 판이 '마지막' · 이어 하기 단추가 풀림",
                  p.eval('consConf.last.runId') == '20261211_000000_abcdef' and p.eval('consConf.last.stopped') is True
                  and p.eval("document.getElementById('cons-resume-btn').disabled") is False)
            # 마지막 합치기를 모르면 runId 없이 — 도우미가 모을 곳의 가장 새 '되돌리지 않은' 판(4 의 복사)을 되돌린다
            p.eval("consConf.last = null; consolidateSetTarget(%s); consolidateSetMode('copy');" % json.dumps(str(T)))
            time.sleep(0.3)
            check('회귀 5 마지막 합치기를 몰라도 되돌리기 · 이어 하기 단추가 풀림(모을 곳만 있으면)',
                  p.eval("document.getElementById('cons-undo-btn').disabled") is False and p.eval("document.getElementById('cons-resume-btn').disabled") is False)
            p.eval("clearLog('consolidate'); consolidateHoldsRefresh();")
            p.eval('consolidateUndoNow()')
            meta6, _ = wait_idle(p)
            back = [x for x in tree(T) if not x.endswith('.hanishiki_consolidate.lock')]
            check('회귀 5 runId 없이 되돌리기 — 4 의 복사가 되돌아가 모을 곳이 처음 그대로 · 받은 곳 그대로',
                  meta6 == '되돌림' and back == t_orig and all(snapshot(R[x]) == before[x] for x in ('A', 'B', 'C'))
                  and p.eval('consConf.last && consConf.last.runId') == run1 and p.eval('consConf.last.undone') is True,
                  (meta6, sorted(set(back) ^ set(t_orig)), p.eval('consConf.last')))
            # 회귀 11-2 — 모르던 판을 되돌려도 内閣会 감시(carol — 경로가 모을 곳 T)가 쉬지 않는다 · 보류가 남지 않는다 · '쉬게 했습니다' 를 적지 않는다
            time.sleep(1.5)
            p.eval('consolidateHoldsRefresh()')
            time.sleep(0.8)
            hs = p.eval('_consHoldState') or {}
            hf = paths.data_dir(C.ISO / 'home') / 'consolidate_holds.json'
            disk = json.loads(hf.read_text(encoding='utf-8')) if hf.exists() else []
            check('회귀 11-2 runId 없이 되돌린 뒤 — 쉬는 감시 없음 · 그 판의 보류가 화면 · 디스크 모두에 없음 · 쉬게 했다고 적지 않음',
                  not hs.get('held') and not [h for h in hs.get('holds') or [] if h.get('runId') == run1]
                  and not [h for h in disk if h.get('runId') == run1] and '쉬게 했습니다' not in log_text(p),
                  (hs, disk, log_text(p)[-300:]))

            # 7) 수집이 돌고 있으면 거절 — 진짜 수집 시작(계정 없음이라 곧 끝남) 바로 뒤에. 바쁨이 아니어도 받은 곳이 없어 아무것도 안 한다
            (C.saves() / 'cons_run').mkdir(parents=True, exist_ok=True)
            p.eval("clearLog('consolidate');"
                   "backend.startCollection(JSON.stringify({platform:'twitter', target:'nobody_demo', accounts:[], path:%s}));"
                   "_consStart('run', {sources:[], target:%s, platforms:['twitter'], mode:'copy'})"
                   % (json.dumps(str(C.saves() / 'cons_run')), json.dumps(str(T2))))
            meta5, _ = wait_idle(p, 30)
            lt = log_text(p)
            check('수집이 돌고 있으면 합치기를 거절(까닭: 수집 · twitter)', '수집이 돌고 있습니다(twitter' in lt and meta5 == '대기 중', (meta5, lt[-200:]))
            time.sleep(3)   # 그 수집이 끝나기를
            # 회귀 2-6 — 앞의 미리 보기 숫자가 이어 하기의 요약에 섞이지 않는다(그 판의 counts.same 만)
            p.eval("_consPlan = {ok:true, totals:{same:99}}; _consRunning = true; _consCmd = 'resume';"
                   "consolidateEvent(JSON.stringify({ev:'done', ok:true, cmd:'resume', counts:{placed:0, same:3}}));")
            time.sleep(0.3)
            check("회귀 2-6 이어 하기의 '같아서 건너뜀' 은 그 판의 3(미리 보기의 99 가 아님)",
                  p.eval("document.getElementById('cons-kv-same').textContent") == '3', p.eval("document.getElementById('cons-kv-same').textContent"))
            # 회귀 4-2 — 탭 기본 경로(~/Downloads · ~/Downloads/YouTube · ~/Downloads/Pixiv)가 나란히 쌓인 뿌리. 불러오기는 YouTube · Pixiv
            #   뿌리를 따로 된 받은 곳으로 켜서 넣고(겹침으로 끄지 않음), 합치면 모을 곳에 youtube/Chan · pixiv/123_n(youtube/youtube 아님),
            #   저장 경로 바꾸기는 YouTube · Pixiv 탭도 모을 곳으로
            mk(dl / 'YouTube' / 'youtube' / 'Chan' / 'v.mp4', b'YT-V')
            mk(dl / 'YouTube' / 'youtube' / '.yt_archive.txt', b'youtube vvv\n')
            mk(dl / 'Pixiv' / 'pixiv' / '123_n' / 'x.jpg', b'PX-X')
            T4 = C.saves() / 'cons4' / 'main4'
            T4.mkdir(parents=True, exist_ok=True)
            p.eval("['twitter-path','youtube-path','pixiv-path'].forEach(function(i){var e=document.getElementById(i); e.value=e.defaultValue;"
                   " e.dispatchEvent(new Event('change'))});"
                   "consConf.sources=[]; consConf.last=null; consolidateSetMode('copy'); consolidateSetTarget(%s);"
                   "consConf.platforms = CONS_PLATFORMS.map(function(x){return x[0]}); consolidateSave();" % json.dumps(str(T4)))
            p.eval('consolidateLoadSuggest()')
            t0 = time.time()
            while time.time() - t0 < 15 and not p.eval('consConf.sources.length'):
                time.sleep(0.3)
            time.sleep(0.5)
            p.eval("consConf.sources = consConf.sources.filter(function(s){return s.path===%s || s.path.indexOf(%s)===0}); consolidateSave(); _consStale(); _consRender();"
                   % (json.dumps(str(dl)), json.dumps(str(dl) + '/')))
            s4 = {s[0]: (s[1], s[3]) for s in (p.eval('consConf.sources.map(function(s){return [s.path, s.on, s.label, s.note||""]})') or [])}
            check('회귀 4-2 불러오기 — ~/Downloads 와 그 안의 YouTube · Pixiv 탭 뿌리를 모두 켜서(겹침으로 끄지 않음)',
                  s4.get(str(dl), (0,))[0] is True and s4.get(str(dl / 'YouTube'), (0,))[0] is True
                  and s4.get(str(dl / 'Pixiv'), (0,))[0] is True, s4)
            p.eval('consolidatePlanNow()')
            meta7, _ = wait_idle(p)
            check('회귀 4-2 미리 보기가 겹침으로 막히지 않는다', meta7 == '미리 봄' and p.eval('_consPlan && _consPlan.ok') is True,
                  (meta7, p.eval('_consPlan && _consPlan.why')))
            p.eval('consolidateRunNow()')
            meta8, _ = wait_idle(p)
            t4 = tree(T4)
            check('회귀 4-2 합치면 youtube/Chan · pixiv/123_n · twitter/zed (youtube/youtube · pixiv/pixiv 아님)',
                  meta8 == '끝' and 'youtube/Chan/v.mp4' in t4 and 'pixiv/123_n/x.jpg' in t4 and 'youtube/.yt_archive.txt' in t4
                  and 'twitter/zed/media/z.jpg' in t4 and not any(x.startswith(('youtube/youtube', 'pixiv/pixiv', 'YouTube', 'Pixiv')) for x in t4),
                  (meta8, t4))
            p.eval("window.confirm = function(){ return true };")
            p.eval('consolidateRepath()')
            time.sleep(1.0)
            check('회귀 4-2 저장 경로 바꾸기 — Twitter(~/Downloads) · YouTube · Pixiv 탭 모두 모을 곳으로',
                  val('twitter-path') == str(T4) and val('youtube-path') == str(T4) and val('pixiv-path') == str(T4),
                  (val('twitter-path'), val('youtube-path'), val('pixiv-path')))
            # 회귀 15-9 — 옮기기로 비워진 ~/Downloads/YouTube(안에 플랫폼 폴더가 더는 없다). 받은 곳 목록에 있는 한 따로 된 받은 곳이다 —
            #   도우미는 함께 받는데 화면만 ~/Downloads 의 플랫폼 폴더로 바꿔 읽어 '겹칩니다' 로 껐다(앱 쪽 consPlatformChild)
            shutil.rmtree(dl / 'YouTube' / 'youtube')
            p.eval("consConf.sources = consConf.sources.filter(function(s){return s.path===%s || s.path===%s});"
                   " consConf.sources.forEach(function(s){s.on = true; delete s.note}); consolidateSave(); _consStale(); _consProbe(false);"
                   % (json.dumps(str(dl)), json.dumps(str(dl / 'YouTube'))))
            asked = p.eval('_consReqSeq')
            t0 = time.time()
            while time.time() - t0 < 15 and p.eval('_consInfoReq') < asked:
                time.sleep(0.2)
            nested = p.eval("(_consInfo[_consKeyOf(%s)]||{}).nested" % json.dumps(str(dl))) or []
            clash = p.eval("_consClash(%s, %s)" % (json.dumps(str(dl)), json.dumps(str(dl / 'YouTube'))))
            p.eval('consolidatePlanNow()')
            meta9, _ = wait_idle(p)
            check('회귀 15-9 비워진 받은 곳(~/Downloads/YouTube)은 여전히 따로 된 곳 — 화면도 겹침으로 보지 않고 미리 보기가 돈다',
                  len(p.eval('consConf.sources')) == 2 and 'YouTube' in nested and clash is False and meta9 == '미리 봄' and p.eval('_consPlan && _consPlan.ok') is True,
                  (nested, clash, meta9, p.eval('_consPlan && _consPlan.why')))
            errs = C.page_errors(p)
            check('화면 JS 오류 없음', not errs, errs[:2])
    except Exception as e:  # noqa: BLE001 — 시험 도중의 어떤 실패도 판정 한 줄로
        check('시험 진행 중 오류 없음', False, '%s: %s · 앱 살아 있음=%s' % (type(e).__name__, e, C.iso_alive()))
    finally:
        C.keep_log('consolidate_app.log')
        C.iso_stop()
    return check.summary()


if __name__ == '__main__':
    sys.exit(main())
