#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""합치기 — 여러 곳에 나눠 받은 저장 폴더들을 한 곳으로 모은다. 수집기가 만든 모양을 그대로 둔다.

    받은 곳 A/twitter/alice/media/…  ┐
    받은 곳 B/x/alice/media/…        ├→  모을 곳/twitter/alice/media/…     ← <플랫폼>/<같은 상대 경로>
    받은 곳 C/bsky/bob/excel/…       ┘    모을 곳/bluesky/bob/excel/…       ← 옛 이름(x · bsky)은 지금 수집기가 쓰는 이름으로

앱이 부른다:  python3 consolidate.py --stdin-args     (첫 줄 = {"cmd": "plan|run|resume|undo", "sources": [{"path", "label"}],
                                                        "target": "…", "platforms": [...], "mode": "copy|move", "runId": "…"})
손으로:      python3 consolidate.py --args-file args.json
stdout 은 줄마다 JSON: log · plan · progress · conflict · xlsx · done. stdin 이 닫히거나 SIGTERM 이면 하던 파일까지 끝내고 멈춘다.

★ 사용자 요청(2026-12-10): "습관적으로 다운받을 때 여러 곳에 나눠서 받는데 그거 통합하는 것" — 저장 경로를 이 디스크 · 저 디스크로
  바꿔 가며 받아 같은 계정이 여러 곳에 흩어졌다(앱도 디스크 1이 10GB 아래면 보조 경로로 바꿔 받는다 — Common::pickSavePath).
★ 모양을 바꾸지 않는다 — 수집기는 '경로에 파일이 있나' 와 엑셀의 ID 로 받은 것을 건너뛴다. 정리하기(연호 · 달 폴더)처럼 모양을
  바꾸면 다음 수집이 전부를 다시 받는다. 그래서 <모을 곳>/<플랫폼>/<받은 곳에서의 상대 경로> 그대로 둔다.
★ 덮지 않는다 — 같은 경로에 다른 내용이 있으면 'name (2).ext'(정리하기와 같은 이름 규칙 — organize.numbered). 같은 바이트면
  한 번만(크기 → SHA-256). 숨은 임시 이름으로 쓴 뒤 '없을 때만' 이름을 단다(renamex_np RENAME_EXCL).
★ 엑셀 장부는 합친다 — 수집기는 엑셀의 ID 를 '받은 것' 으로 본다. 한쪽 장부만 남기면 다른 쪽의 글을 다시 받거나(장부가 모자람),
  파일 없이 건너뛴다(장부만 있음). 모을 곳의 장부에 다른 쪽 줄을 머리 이름으로 맞춰 붙인다(같은 ID 면 모을 곳의 줄이 이기고 빈칸만
  채운다 — 트위터 수집기의 규칙). 붙이기 전에 원래 장부를 .hanishiki_consolidate/<runId>/xlsx_backup/ 에 둔다. 읽지 못하거나 ID 칸을
  못 찾으면 합치지 않고 'name (from <받은 곳>).xlsx' 로 옆에 둔다(모르는 꼴을 고쳐 쓰다 줄을 잃지 않게).
  모든 값을 글(data_type 's')로 쓴다 — '=' 로 시작하는 글이 수식이 되지 않게(QXlsx 는 그렇게 바꿔 썼다).
★ 걸음 표시(.hanishiki_walk_* · walkfail · floor · .progress_*)는 모을 곳의 것만 — 받은 곳의 표시를 가져오면 '여기까지 다 받았다'
  가 다른 폴더의 사정을 말하게 된다. 표시가 없으면 수집기가 끝까지 한 번 걸으며 빈 곳을 채운다(끊긴 판 뒤의 앱 규칙과 같다).
  ★ 모을 곳의 '끊김 없이 다 봤다' 표시(.hanishiki_walk_*)도 — 그 계정에 장부 줄을 보태거나 새 파일을 두면 이 판 폴더
  (.hanishiki_consolidate/<runId>/marks/)로 옮긴다(기록에 적고 되돌리기가 돌려놓는다). 받은 곳의 새 글 몇 개만 보태도 다음 수집이
  그 위에서 일찍 멈춰 아래의 빈 곳을 4~5주 동안 못 채웠다 — Common::dropCleanWalkMarks 와 같은 규칙(검토 3회차 2026-12-12).
  다시 받을 목록(.hanishiki_media_retry_* 등 .hanishiki_*.json)은 ID 를 합치고, yt-dlp 장부(.yt_archive*.txt · .yt_cleaned_*.txt ·
  .yt_postprocessed.txt)는 줄을 합친다. 정리하기의 장부(.hanishiki_organize*)는 가져오지 않는다.
★ 옮기기(move)는 확인한 뒤에만 — 같은 디스크면 이름만 바꾼다(복사 없음). 다른 디스크면 복사 → SHA-256 이 같을 때만 받은 곳의 파일을
  휴지통(그 디스크의 .Trashes/<uid> · 홈 디스크는 ~/.Trash)으로. 지우지(unlink) 않는다. 빈 폴더만 rmdir(통째로 지우지 않는다).
★ 되돌릴 수 있게 — 한 번 할 때마다 <모을 곳>/.hanishiki_consolidate/<runId>.jsonl 에 한 일을 한 줄씩 적는다(start → done).
  끊겼으면 resume 이 이어서 끝내고, undo 는 마지막 합치기를 되돌린다(그 사이 바뀐 파일은 건드리지 않고 알린다).
  되돌리기도 멈출 수 있다 — 일마다 STOP 을 보고, 멈췄거나 잠깐의 문제(디스크 · NAS)가 남으면 'undo partial' 을 적어 다시 누르면 같은 판의
  남은 일부터 이어서 되돌린다(되돌린 일은 {seq, undone} 으로 적는다 · 검토 3회차).
★ 빠진 디스크 · 응답 없는 마운트는 들여다보지 않는다(organize.root_state — 따로 띄운 stat). 받은 곳과 모을 곳 · 받은 곳끼리 겹치면
  (한쪽이 다른 쪽 안 — inode 로 비교해 대소문자 · 한글 정규화 · 링크와 무관) 하지 않는다. 링크는 따라가지 않는다.
★ 빈 공간 — 다른 디스크에서 실제로 복사할 바이트 + 10GB(pickSavePath 와 같은 문턱)가 남아 있어야 시작하고, 2GB 마다 다시 잰다.
★ 검토(2026-12-11)로 고친 것 — 모을 곳 안의 플랫폼 · 계정 폴더(그 아래 · 옛 이름 폴더 포함)가 링크이거나 받은 곳과 겹치면 하지
  않는다(OVERLAP_LINK) · 휴지통으로 보내기 전에 늘 '같은 파일(inode · 실제 경로)' 인지 본다 · 되돌리기는 받은 곳 원본이 같은 지문으로
  있을 때만 사본을 치우고 그것도 휴지통으로(아주 지우지 않는다) · 장부는 받은 곳에만 있는 칸을 끝에 붙이고(트위터는 tweetColumns 자리),
  다 담지 못하면(다른 시트 · ID 없는 줄 · 붙이지 못한 칸) 받은 곳 장부를 두고 옆에도 한 벌 · 기록을 만들면 바로 {ev:'start', runId} ·
  한 일 없는 판은 runId 대신 empty · 빈 플랫폼 목록은 거절(칸이 없을 때만 모두) · 다른 숨은 파일 · 표시는 받은 곳에 둔다.
정리하기(organize.py)의 조각(clone_or_copy · publish · sha256_of · overlap · root_state · try_flock · numbered · safe_name)을 불러 쓴다
— 같은 폴더에 있고 고침 꾸러미로 함께 고친다. 엑셀 합치기에만 openpyxl(번들 파이썬)을 쓰고, 없으면 합치지 않고 옆에 둔다.
"""
from __future__ import annotations

import argparse
import base64
import errno
import hashlib
import json
import os
import re
import signal
import stat
import sys
import threading
import time
import unicodedata

# ★ 앱이 '지금 쓰는' organize.py 의 폴더를 알려 준다(HanishikiBackend::consolidateStart). 고침 꾸러미가 둘 중 하나만 고쳤으면
#   파이썬이 먼저 보는 스크립트 폴더에는 organize 가 없거나(고친 consolidate 옆) 옛것이 있다(번들 consolidate 옆).
_ORG_DIR = os.environ.get('HANISHIKI_ORGANIZE_DIR', '')
if _ORG_DIR and os.path.isfile(os.path.join(_ORG_DIR, 'organize.py')):
    sys.path.insert(0, _ORG_DIR)
try:
    import organize as org
except ImportError:   # 손으로 다른 폴더에서 부를 때 — 앱은 PYTHONPATH 에 도우미 폴더를 넣어 준다
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import organize as org

STOP = org.STOP   # ★ clone_or_copy 가 이것을 본다 — 따로 두면 큰 파일 복사 중에 멈추지 못한다
emit = org.emit
sha256_of = org.sha256_of   # 시험이 바꿔 끼운다(검증 실패 흉내) — 모듈 이름으로 부른다

# 지금 수집기가 쓰는 플랫폼 폴더 이름 — 옛 이름(x · bsky)은 이 이름으로 모은다(organize.PLATFORM_DIRS 와 같은 짝)
CANON = ('twitter', 'bluesky', 'instagram', 'pixiv', 'fanbox', 'tumblr', 'youtube', 'niconico', 'discord', 'spinspin', 'asked')
ALIASES = dict({p: p for p in CANON}, **{a: p for p, names in org.PLATFORM_DIRS.items() for a in names})
WORK_DIR = '.hanishiki_consolidate'
LOCK_NAME = '.hanishiki_consolidate.lock'
GB = 1024 ** 3
MARGIN = 10 * GB          # Common::pickSavePath 의 10GB 와 같다
RECHECK_EVERY = 2 * GB
NEED = '모을 곳의 빈 공간이 모자랍니다'
OVERLAP = '받은 곳과 모을 곳이 겹칩니다(한쪽이 다른 쪽 안) — 따로 떨어진 곳을 고르십시오'
OVERLAP_SRC = '받은 곳끼리 겹칩니다(한쪽이 다른 쪽 안) — 하나만 남기십시오'
# 모을 곳 바로 아래의 다른 탭 뿌리(~/Downloads/YouTube)가 대소문자를 가리지 않는 디스크에서 모을 곳의 플랫폼 폴더(youtube)와 같은 폴더다
OVERLAP_NESTED_T = '모을 곳 안의 다른 탭 저장 폴더가 플랫폼 폴더와 이름이 겹칩니다(대소문자만 다름) — 다른 모을 곳을 고르거나 그 플랫폼을 빼십시오'
# ★ 모을 곳 안의 플랫폼 · 계정 폴더(또는 그 아래)가 링크이거나 받은 곳과 겹친다 — 따라가면 '같은 파일' 을 같다고 보고 받은 곳 쪽
#   (= 모을 곳의 그 파일)을 휴지통으로 보낸다(검토 2026-12-11: twitter → 받은 곳/twitter 링크에서 유일한 사본이 휴지통으로 갔다)
OVERLAP_LINK = '모을 곳 안의 폴더가 링크이거나 받은 곳과 겹칩니다 — 링크를 풀거나 다른 모을 곳을 고르십시오'
NO_PLATFORM = '플랫폼을 하나 이상 고르십시오'
PLAN_STOPPED = '미리 살피는 중에 멈췄습니다 — 아무것도 옮기거나 복사하지 않았습니다'
# 트위터 장부의 칸(TwitterCollector tweetColumns — 차례 그대로 · 새 칸은 늘 끝에). 수집기는 칸 번호로 읽고 이 차례로 다시 쓴다 —
#   모을 곳 장부에 없는 칸을 붙일 때 이 차례의 자리에 둔다(그 자리가 맞지 않으면 붙이지 않고 옆에 둔다)
TWEET_COLUMNS = ('id', 'tweet_url', 'text', 'language', 'type', 'author_name', 'author_username', 'bookmark_count',
                 'favorite_count', 'retweet_count', 'retweeted', 'reply_count', 'quote_count', 'view_count', 'created_at',
                 'retweet_time', 'source', 'hashtags', 'urls', 'media_type', 'media_urls', 'conversation_id', 'in_reply_to',
                 'is_quote', 'quoted_tweet_url', 'possibly_sensitive', 'user_followers', 'user_following', 'user_verified',
                 'user_profile_image', 'alt_text', 'card_title', 'card_url', 'article_title', 'article_text', 'edit_ids',
                 'quoted_text', 'quoted_author')
# 키 칸 — 수집기마다 엑셀 머리 이름(작은 글자로 견준다). 앞의 것이 먼저.
#   bluesky_daemon(type+uri · uri · DID) · TwitterCollector(id · rest_id · reply_url · tweet_url) · 인스타그램(Shortcode) ·
#   pixiv · 유튜브 · 니코동 · tumblr(ID) · fanbox · asked(id) · 디스코드(Message ID) · spinspin(letterId)
KEY_HEADERS = (('type', 'uri'), ('uri',), ('id',), ('message id',), ('shortcode',), ('rest_id',), ('did',),
               ('letterid',), ('tweet_url',), ('reply_url',))
# 항목/값 꼴의 머리 — 트위터 프로필(Field/Value) · 블루스카이 프로필(Item/Value) 과 손으로 만든 같은 꼴. 줄로 합치지 않는다
KV_HEADERS = {('field', 'value'), ('item', 'value'), ('key', 'value'), ('name', 'value'), ('property', 'value'),
              ('항목', '값'), ('필드', '값'), ('이름', '값'), ('項目', '値'), ('名前', '値'), ('キー', '値')}
SEPARATORS = ('─', '═', '===')   # 인스타그램 · pixiv · 디스코드가 끼우는 구분 줄 — 자료가 아니다
TWEET_SORTED = {'id', 'tweet_url', 'created_at'}   # tweetColumns() 의 장부 — 수집기가 created_at 내림차순으로 다시 쓴다


def log(msg: str, level: str = 'info') -> None:
    emit('log', level=level, msg=msg)


def _nfc(s: str) -> str:
    return unicodedata.normalize('NFC', s or '')


def name_class(fn: str) -> str:
    """파일 이름의 갈래 — skip · keep(모을 곳 것만) · union_json · union_lines · hidden(없을 때만) · xlsx · file."""
    low = fn.lower()
    if fn == '.DS_Store' or fn.startswith(('._', '.org-', '.cons-', '~$', '.hanishiki_organize', '.hanishiki_consolidate')) \
            or low.endswith(org.SKIP_SUFFIX):
        return 'skip'
    if fn.startswith(('.hanishiki_walk_', '.hanishiki_walkfail_', '.hanishiki_floor_', '.progress_')):
        return 'keep'
    if fn.startswith('.hanishiki_') and low.endswith('.json'):
        return 'union_json'
    if (fn.startswith(('.yt_archive', '.yt_cleaned_')) and low.endswith('.txt')) or fn == '.yt_postprocessed.txt':
        return 'union_lines'
    if fn.startswith('.'):
        return 'hidden'
    if low.endswith('.xlsx'):
        return 'xlsx'
    return 'file'


# 수집기가 쓰는 장부의 자리 — 그 밖의 .xlsx(첨부 · 받은 파일 — fanbox media/<글>/ · 디스코드 messages/ · pixiv 작가 폴더 · 손으로 넣은 것)는
#   보통 파일이다: 같은 바이트면 같음, 다르면 'name (2).xlsx'. 줄로 섞으면 어느 원본과도 다른 파일이 되고, fanbox 처럼 있는 파일을 건너뛰는
#   수집기는 다시 받지도 않는다(검토 2026-12-19). 자리(플랫폼 폴더 아래의 폴더들) + 이름으로 고른다:
#   트위터 <대상>/<대상>_<종류>.xlsx(TwitterCollector · 댓글 크롤) · <대상>/profiles/…/<대상>_profile.xlsx ·
#   블루스카이 · 인스타그램 · tumblr · spinspin · asked <계정>/excel/*.xlsx(옛 판의 <계정>/*.xlsx 도) ·
#   디스코드 <서버>/<채널>/excel/*.xlsx · <서버>/<채널>/<채널>_<임시>.xlsx ·
#   pixiv 플랫폼 폴더의 <ID>_complete.xlsx · <ID>_bookmarks_complete.xlsx · fanbox <크리에이터>/<대상>_fanbox.xlsx ·
#   유튜브 · 니코동 excel/<플랫폼>_<종류>.xlsx
# ★ '그때의 명단'(검토 13회차 2026-12-19)은 장부가 아니다 — 수집기가 판마다 통째로 새로 쓰는 시점의 목록이라, 줄로 섞으면 어느 날의
#   명단도 아닌 것이 되고(언팔로한 사람이 남고 옛 핸들 · 소개 · 숫자가 이긴다) 옮기기면 새 명단을 휴지통으로 보냈다. 보통 파일로(같은
#   바이트면 같음, 다르면 'name (2).xlsx'):
#   트위터 <대상>_followers.xlsx · <대상>_following.xlsx(TwitterCollector — 끝까지 받은 판은 새로 씀) · <대상>_favoriters_<글>.xlsx ·
#   <대상>_retweeters_<글>.xlsx(받을 때마다 새로 씀) · profiles/…/<대상>_profile.xlsx(saveProfileExcel — 날짜 폴더에 새로 씀)
#   블루스카이 — 머리에 'uri' 칸이 없는 엑셀(followers · following · blocks · mutes · notifications(URI) · messages):
#   bluesky_daemon.save_xlsx 가 'uri' 칸이 있을 때만 옛 줄과 합치고 나머지는 새로 쓴다. 자리 · 이름이 아니라 머리로 가른다(is_bs_snapshot)
_PX_LEDGER = re.compile(r'^\d+(?:_bookmarks)?_complete\.xlsx$')
_TW_SNAPSHOT = re.compile(r'_(?:followers|following|(?:favoriters|retweeters)_\d+)\.xlsx$')


def is_ledger(plat: str, parts, fn: str) -> bool:
    """plat(바른 이름) 폴더 아래 parts(폴더들) 에 있는 fn 이 수집기 장부인가 — 장부만 줄로 합친다."""
    low = _nfc(fn).lower()
    if not low.endswith('.xlsx'):
        return False
    p = [_nfc(x).lower() for x in parts]
    n = len(p)
    if plat == 'pixiv':
        return n == 0 and bool(_PX_LEDGER.match(low))
    if plat == 'fanbox':
        return n == 1 and low.endswith('_fanbox.xlsx')
    if plat in ('youtube', 'niconico'):
        return n == 0 or p == ['excel']
    if plat == 'discord':
        return n == 2 or (n == 3 and p[2] == 'excel')
    if plat == 'twitter' and _TW_SNAPSHOT.search(low):
        return False   # 그때의 명단 — 위 설명(profiles/… 의 프로필은 아래 '폴더 하나 · excel' 에 들지 않아 보통 파일)
    if plat in ('twitter', 'bluesky', 'instagram', 'tumblr', 'spinspin', 'asked'):
        return n == 1 or (n == 2 and p[1] == 'excel')
    return False


def is_bs_snapshot(path: str) -> bool:
    """블루스카이 엑셀의 머리에 'uri' 칸이 없다 — bluesky_daemon.save_xlsx 가 합치지 않고 새로 쓰는 '그때의 명단'(위 설명).
    수집기처럼 글자 그대로('uri' — 알림의 'URI' 는 아님) 본다. 읽지 못하면 False(장부 확인 xlsx_check 가 까닭을 알린다)."""
    op = _openpyxl()
    if op is None:
        return False
    try:
        wb = load_ro(op, path)
    except Exception:   # noqa: BLE001
        return False
    try:
        for ws in wb.worksheets:
            i, hdr = _first_row(ws)
            if i:
                return 'uri' not in hdr
        return False
    except Exception:   # noqa: BLE001
        return False
    finally:
        wb.close()


# 같은 ID 의 줄에 모을 곳과 다른 값이 있으면 '담기지 않음' 으로 보는 플랫폼 — 그 수집기는 같은 ID 를 다시 받으면 새 값이 이긴다
#   (bluesky_daemon.save_xlsx: 이번 판의 줄을 먼저 두고 옛 줄은 없는 ID 만 덧붙인다). 두 장부 중 어느 쪽이 새 것인지 알 수 없으니
#   모을 곳 값을 두되 받은 곳 장부는 휴지통으로 보내지 않고 옆에 '(from X)' 로 둔다(검토 13회차). 나머지 수집기(트위터
#   saveExcelStreaming · 인스타그램 · pixiv · tumblr …)는 있던 줄을 두고 빈칸만 채운다 — 합치기도 같은 규칙(모을 곳 값이 이김)이라
#   다른 값은 수집기가 다음 판에 하는 것과 같다(트위터의 숫자 칸처럼 판마다 달라지는 값으로 모든 장부가 옆에 남지 않게)
NEWER_WINS = {'bluesky'}


# ── 모을 곳의 걸음 표시(끊김 없이 다 봤다) ──────────────────────────────────────────────────────────────────────
# Common::walkMarkPath — <dir>/.hanishiki_walk_<kind>.json. 수집기마다 dir:
#   트위터 <뿌리>/twitter/<대상>(tw_likes · tw_bookmarks · tw_reposts · tw_tweets_ · 목록) · 인스타그램 instagram/<사용자>(ig_posts · ig_reels) ·
#   fanbox/<크리에이터>(fb_posts) · tumblr/<블로그>(tb_posts) · 블루스카이 bluesky/<핸들>/excel(bs_posts_ · bs_likes_ · 답글 — bluesky_daemon) ·
#   pixiv 는 플랫폼 폴더에 px_<작가ID>_<종류>_g…(장부도 pixiv/<ID>_complete.xlsx · <ID>_bookmarks_complete.xlsx, 파일은 pixiv/<ID>[_이름]/)
WALK_HEAD = '.hanishiki_walk_'
MARKS_DIR = 'marks'
_PX_UID = re.compile(r'^(\d+)(?:_|$)')


def walk_marks(d: str, prefix: str = '') -> list:
    """dropCleanWalkMarks(dir, prefix) 가 지우는 것과 같은 것 — <d>/.hanishiki_walk_<prefix>*.json(숨은 파일 · 폴더 아님).
    QDir 이름 거르기처럼 큰/작은 글자를 가리지 않는다. 보통 파일만(링크는 따라가지도 옮기지도 않는다)."""
    try:
        names = os.listdir(d)
    except OSError:
        return []
    head = (WALK_HEAD + prefix).lower()
    out = []
    for n in sorted(names):
        low = n.lower()
        if low.startswith(head) and low.endswith('.json'):
            p = os.path.join(d, n)
            if os.path.isfile(p) and not os.path.islink(p):
                out.append(p)
    return out


def acct_key(target: str, path: str) -> str:
    """모을 곳 안의 경로가 속한 '걸음 단위' — 'twitter/alice' · 'pixiv/#123'(작가 폴더와 플랫폼 폴더의 그 작가 장부 · 표시) · 'youtube'.
    모을 곳 밖이면 ''."""
    rel = os.path.relpath(path, target)
    if rel == '.' or rel.startswith('..'):
        return ''
    parts = rel.split(os.sep)
    plat = ALIASES.get(_nfc(parts[0]).lower(), _nfc(parts[0]).lower())
    if plat == 'pixiv' and len(parts) >= 2:
        m = _PX_UID.match(parts[1])
        if m:
            return 'pixiv/#' + m.group(1)
    if len(parts) >= 3:
        return plat + '/' + _nfc(parts[1]).lower()
    return plat


def mark_spots(target: str, path: str) -> list:
    """모을 곳에 둔(또는 줄을 보탠) path 때문에 버려야 할 걸음 표시의 자리 — [(폴더, 접두)].
    계정 폴더와 그 excel/(블루스카이), pixiv 는 플랫폼 폴더의 px_<ID>_*."""
    rel = os.path.relpath(path, target)
    if rel == '.' or rel.startswith('..'):
        return []
    parts = rel.split(os.sep)
    if len(parts) < 2:
        return []
    pdir = os.path.join(target, parts[0])
    out = []
    if len(parts) >= 3:
        adir = os.path.join(pdir, parts[1])
        out += [(adir, ''), (os.path.join(adir, 'excel'), '')]
    if ALIASES.get(_nfc(parts[0]).lower()) == 'pixiv':
        m = _PX_UID.match(parts[1])
        if m:
            out.append((pdir, 'px_%s_' % m.group(1)))
    return out


def numbered_path(base: str, k: int) -> str:
    return os.path.join(os.path.dirname(base), org.numbered(os.path.basename(base), k))


def from_name(dst: str, label: str) -> str:
    """합치지 못한 엑셀을 옆에 둘 이름 — 'alice_complete (from 외장2).xlsx'. ★ 보기 도구는 *_complete.xlsx 를 장부로 읽는다 —
    끝이 ').xlsx' 라 장부로 섞이지 않는다."""
    stem, _dot, ext = os.path.basename(dst).rpartition('.')
    return os.path.join(os.path.dirname(dst), org.safe_name('%s (from %s).%s' % (stem, org.safe_name(label, 60), ext)))


def _free(path: str) -> int:
    s = os.statvfs(path)
    return s.f_bavail * s.f_frsize


def _dev(path: str) -> int:
    """모을 곳의 디스크 번호 — 받은 파일의 st_dev 와 다르면 실제로 복사할 바이트로 센다(시험이 바꿔 끼운다)."""
    return os.stat(path).st_dev


def _gb(n: int) -> str:
    return '%.1fGB' % (n / GB)


def _anchor(path: str) -> str:
    """있는 가장 가까운 위 폴더(자기 자신 포함)."""
    p = path
    while p and not os.path.isdir(p):
        nxt = os.path.dirname(p)
        if nxt == p:
            break
        p = nxt
    return p


def _chain(p: str) -> list:
    out, cur = [], os.path.realpath(p)
    while True:
        try:
            st = os.stat(cur)
            out.append((st.st_dev, st.st_ino))
        except OSError:
            pass
        nxt = os.path.dirname(cur)
        if nxt == cur:
            return out
        cur = nxt


def contains(parent: str, child: str) -> bool:
    """child 가 parent 이거나 그 안인가 — inode 로(대소문자 · NFC/NFD · 링크와 무관)."""
    try:
        st = os.stat(parent)
    except OSError:
        return False
    return (st.st_dev, st.st_ino) in _chain(child)


def collector_plats(d: str) -> list:
    """d 가 수집 뿌리(<뿌리>/<플랫폼>/ — 수집기가 쓰는 이름 그대로의 플랫폼 폴더를 바로 아래에 가짐)면 그 이름들, 아니면 []."""
    try:
        names = os.listdir(d)
    except OSError:
        return []
    out = []
    for n in sorted(names):
        f = os.path.join(d, n)
        if _nfc(n) in ALIASES and os.path.isdir(f) and not os.path.islink(f):
            out.append(_nfc(n))
    return out


def platform_child(root: str, n: str) -> tuple:
    """받은 곳(또는 모을 곳) 뿌리 바로 아래 이름 n 의 갈래 — (플랫폼 | None, 'plat' | 'nested' | 'unknown').
    ★ 수집기는 <뿌리>/ 아래에 작은 글자 이름(twitter · youtube · pixiv … · 옛 이름 x · bsky) 그대로 쓴다(검토 4회차). 예전엔 큰/작은 글자를
      가리지 않고 맞춰, 탭 기본 경로 ~/Downloads/YouTube(그 안에 YouTube 탭이 쓴 youtube/)를 ~/Downloads 의 유튜브 플랫폼 폴더로 읽어
      모을 곳에 youtube/youtube/… 로 놓고, 옮기기는 YouTube 탭의 폴더(.yt_archive 포함)를 통째로 비웠다.
    - 이름이 그대로 맞으면 플랫폼 폴더('plat'). ★ 그 안에 플랫폼 이름 폴더가 있어도 계정일 수 있다(@twitter → twitter/twitter) — 그대로 플랫폼.
    - 이름이 다르면서 그 안에 플랫폼 폴더가 있으면 따로 된 수집 뿌리('nested' — 다른 탭의 저장 경로). 플랫폼 폴더로 보지 않는다.
    - 큰/작은 글자만 다르고 수집 뿌리가 아니면: 작은 글자 경로가 바로 그 폴더일 때만(대소문자를 가리지 않는 디스크 — 수집기가 거기에 썼다)
      플랫폼, 아니면 모르는 폴더."""
    nn = _nfc(n)
    if nn in ALIASES:
        return ALIASES[nn], 'plat'
    full = os.path.join(root, n)
    real_dir = os.path.isdir(full) and not os.path.islink(full)
    if real_dir and collector_plats(full):
        return None, 'nested'
    c = ALIASES.get(nn.lower())
    if c and real_dir:
        low = os.path.join(root, nn.lower())
        try:
            if os.path.lexists(low) and os.path.samefile(low, full):
                return c, 'plat'
        except OSError:
            pass
    return None, 'unknown'


def walked_tops(root: str) -> list:
    """뿌리 아래에서 플랫폼 폴더로 걸을 곳(고른 플랫폼과 무관하게 모두)."""
    try:
        names = os.listdir(root)
    except OSError:
        return []
    return [os.path.join(root, n) for n in sorted(names) if not n.startswith('.') and platform_child(root, n)[1] == 'plat']


def sources_clash(a: str, b: str) -> bool:
    """받은 곳 둘이 정말 겹치나 — 같은 곳이거나, 안쪽이 바깥쪽의 플랫폼 폴더(걷는 곳) 안이면 겹친다.
    ★ 안쪽이 바깥쪽의 플랫폼 폴더 밖이면(~/Downloads 와 그 안의 YouTube 탭 뿌리 ~/Downloads/YouTube) 걷는 나무가 갈라져 있어
      함께 켜도 된다(검토 4회차 — 다른 탭의 진짜 저장 뿌리를 따로 된 받은 곳으로)."""
    if not org.overlap(a, b):
        return False
    try:
        sa, sb = os.stat(a), os.stat(b)
    except OSError:
        return True
    if (sa.st_dev, sa.st_ino) == (sb.st_dev, sb.st_ino):
        return True
    outer, inner = (a, b) if contains(a, b) else (b, a)
    return any(org.overlap(top, inner) for top in walked_tops(outer))


def same_file(a: str, b: str) -> bool:
    """a 와 b 가 같은 파일인가 — (st_dev, st_ino) 가 같거나(링크를 따라 · 하드 링크) 실제 경로가 같다. ★ 휴지통으로 보내기 전에 늘 본다:
    받은 곳의 파일과 '모을 곳의 같은 파일' 이 실은 한 파일이면 받은 곳 쪽을 보내는 것이 유일한 사본을 보내는 것이다."""
    if not a or not b:
        return False
    try:
        sa, sb = os.stat(a), os.stat(b)
        if (sa.st_dev, sa.st_ino) == (sb.st_dev, sb.st_ino):
            return True
    except OSError:
        pass
    try:
        return os.path.realpath(a) == os.path.realpath(b)
    except (OSError, ValueError):
        return False


def _fsync(path: str) -> None:
    try:
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass


def _unlink_quiet(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def _vh(vals: dict) -> dict:
    """확장 속성 {이름: 바이트} → {이름: 값의 sha256} — 일지에 적어 되돌릴 때 '그 사이 바뀌지 않았나' 를 본다."""
    return {n: hashlib.sha256(v).hexdigest() for n, v in vals.items()}


def _keep_xattrs(frm: str, to: str) -> None:
    """다시 쓴 장부(to — 임시 파일)에 지금 장부(frm)의 확장 속성을 그대로 단다(시각 · 권한은 새것). 받지 않는 디스크면 넘긴다."""
    try:
        for n, v in org.xattrs(frm).items():
            org.set_xattr(to, n, v)
    except OSError:
        pass


class HashMismatch(Exception):
    pass


class MergeRefused(Exception):
    pass


# ── 휴지통 ───────────────────────────────────────────────────────────────────────────────────────────────────────
def trash_dir_for(path: str) -> str:
    """path 와 같은 디스크의 휴지통 — 홈 디스크는 ~/.Trash, 다른 디스크는 <마운트 자리>/.Trashes/<uid>.
    ★ 같은 디스크여야 이름 바꾸기로 옮겨진다 — 디스크를 넘는 복사 + 지우기는 하지 않는다."""
    dev = os.lstat(path).st_dev
    home = os.path.expanduser('~')
    try:
        if os.stat(home).st_dev == dev:
            return os.path.join(home, '.Trash')
    except OSError:
        pass
    cur = os.path.dirname(os.path.abspath(path))
    while True:
        up = os.path.dirname(cur)
        if up == cur:
            break
        try:
            if os.stat(up).st_dev != dev:
                break
        except OSError:
            break
        cur = up
    return os.path.join(cur, '.Trashes', str(os.getuid()))


def trash_slot(path: str) -> str:
    """path 를 보낼 휴지통 자리(같은 이름이 있으면 'name (2)' …) — 아직 옮기지 않는다. 못 하면 OSError."""
    d = trash_dir_for(path)
    os.makedirs(d, exist_ok=True)
    if os.stat(d).st_dev != os.lstat(path).st_dev:
        raise OSError(errno.EXDEV, '휴지통이 다른 디스크에 있습니다', d)
    name = os.path.basename(path)
    k = 1
    while True:
        cand = os.path.join(d, org.numbered(name, k))
        if not os.path.lexists(cand):
            return cand
        k += 1


def _write_json_atomic(path: str, obj) -> None:
    """JSON 을 같은 폴더의 임시 이름(<이름>.cons.part — 앱의 배달이 캡쳐로 읽지 않는 꼴)에 다 쓰고 디스크에 내린 뒤 바꿔 끼운다."""
    tmp = path + '.cons.part'
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        _unlink_quiet(tmp)
        raise


def to_trash(path: str, note=None) -> str:
    """받은 곳의 파일을 휴지통으로(이름 바꾸기만 — 같은 이름이 있으면 'name (2)'). 옮긴 자리를 돌려준다. 못 하면 OSError.
    ★ note(자리) — 옮기기 '전에' 그 자리를 일지에 적게 한다(검토 6회차: 옮긴 뒤 적기 전에 죽으면 이어 하기가 그 일을 버려, 되돌리기가
      휴지통의 그 파일을 찾지 못했다). 옮기는 사이 그 자리가 생기면 다음 자리를 다시 적고 그리로 옮긴다."""
    while True:
        cand = trash_slot(path)
        if note:
            note(cand)
        if org.publish(path, cand):
            return cand


def _in_trash(path: str) -> bool:
    """path 가 이미 그 디스크의 휴지통 바로 안인가(to_trash 가 둔 자리)."""
    try:
        return os.path.realpath(os.path.dirname(path)) == os.path.realpath(trash_dir_for(path))
    except OSError:
        return False


def _move_rename(src: str, dst: str) -> bool:
    """같은 디스크 옮기기 — dst 가 있으면 False(덮지 않는다). 다른 디스크면 OSError(EXDEV)."""
    return org.publish(src, dst)


# ── 이름 맞추기(NFC/NFD · 대소문자) ─────────────────────────────────────────────────────────────────────────────
_PC_CASE_SENSITIVE = 11   # <unistd.h> _PC_CASE_SENSITIVE(다윈) — 파이썬의 pathconf_names 에 없다


def case_insensitive(path: str) -> bool:
    """path(없으면 있는 가장 가까운 위 폴더)의 디스크가 큰/작은 글자를 가리지 않나 — 맥 기본 APFS 는 가리지 않고, 외장 · NAS 는
    가릴 수 있다. ★ 아무것도 쓰지 않고 잰다(미리 보기는 아무것도 바꾸지 않는다): pathconf(_PC_CASE_SENSITIVE), 못 하면(SMB 등)
    있는 이름의 큰/작은 글자를 바꿔 같은 파일이 보이나. 둘 다 모르면 '가린다'(예전 동작 — 합치지 않고 '(2)' 로 둔다)."""
    a = _anchor(path)
    try:
        return os.pathconf(a, _PC_CASE_SENSITIVE) == 0
    except (OSError, ValueError):
        pass
    tries = []
    try:
        tries = [os.path.join(a, n) for n in sorted(os.listdir(a))[:200]]
    except OSError:
        pass
    tries.append(a)
    for p in tries:
        d, n = os.path.split(p)
        flip = n.swapcase()
        if not n or flip == n:
            continue
        try:
            st = os.lstat(p)
        except OSError:
            continue
        try:
            fl = os.lstat(os.path.join(d, flip))
        except OSError:
            return False   # 바꾼 이름이 없다 — 가리는 디스크
        return (fl.st_dev, fl.st_ino) == (st.st_dev, st.st_ino)
    return False


class DirCache:
    """폴더마다 '맞춘 이름 → 실제 이름'. APFS 는 NFC/NFD 를 같은 이름으로 보지만 NAS(SMB · 리눅스)는 다르게 본다 —
    거기서 'ガ'(NFC)와 'ガ'(NFD)가 두 폴더로 갈라지지 않게 있는 이름을 쓴다. 새로 만드는 이름은 NFC.
    ★ ci — 모을 곳의 디스크가 큰/작은 글자를 가리지 않는다(맥 기본 APFS · 검토 5회차). 그 디스크에선 'Alice' 와 'alice' 가 한
      폴더 · 한 장부다 — 같은 자리로 맞춰(있는 이름 · 이 판이 먼저 정한 이름) 장부는 합치고 파일은 같음/겹침으로 본다.
      예전엔 다른 자리로 세어 미리 보기는 '새로' 둘, 실행은 같은 자리에 부딪혀 장부를 '(2)' 로 옆에 두었다."""

    def __init__(self, ci: bool = False):
        self.ci = ci
        self.m: dict = {}
        self.v: dict = {}   # (폴더, 맞춘 이름) → 이 판이 처음 정한 이름(아직 디스크에 없는 것)

    def key(self, name: str) -> str:
        n = _nfc(name)
        return n.lower() if self.ci else n

    def names(self, d: str) -> dict:
        if d not in self.m:
            try:
                ls = os.listdir(d)
            except OSError:
                ls = []
            self.m[d] = {}
            for n in sorted(ls):
                self.m[d].setdefault(self.key(n), n)
        return self.m[d]

    def get(self, d: str, name: str) -> str:
        """디스크에 있는 이름(맞춰 찾음) — 없으면 ''."""
        return self.names(d).get(self.key(name)) or ''

    def resolve(self, d: str, name: str) -> str:
        k = self.key(name)
        real = self.names(d).get(k) or self.v.get((d, k))
        if not real:
            real = _nfc(name)
            self.v[(d, k)] = real
        return os.path.join(d, real)

    def add(self, path: str) -> None:
        d, n = os.path.split(path)
        if d in self.m:
            self.m[d].setdefault(self.key(n), n)


# ── 엑셀 ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _openpyxl():
    try:
        import openpyxl
        return openpyxl
    except ImportError:
        return None


def load_ro(op, src):
    """읽기 전용으로 연다 — 시트마다 적힌 크기(<dimension>)를 버리고 실제 줄 · 칸을 끝까지 읽게(reset_dimensions).
    ★ openpyxl 의 읽기 전용은 시트 XML 의 <dimension ref="A1:E3"/> 까지만 읽는다. 다른 프로그램이 쓰거나 손으로 고친 장부가 크기를
      모자라게 적으면(A1 만 적은 것도 흔하다) 그 아래 줄 · 오른쪽 칸을 못 읽었고, coverage() 도 같은 방식으로 읽어 '다 담겼다' 고
      보고 옮기기가 받은 곳 장부를 휴지통으로 보냈다(검토 3회차 2026-12-12). 읽는 길(합치기 · 담겼나 보기 · 저장 뒤 확인 · 미리 보기)이
      모두 이것으로 연다."""
    # ★ 읽기 전용 시트는 열 때 <dimension> 을 찾아 시트 XML 을 훑는다 — 그 줄이 없는 장부(openpyxl 쓰기 전용 · 합친 장부)는 시트를
    #   끝까지 한 번 더 읽었다(15만 줄이면 수십 초). 아래에서 어차피 버리는 크기라 열 때는 읽지 않는다(검토 8회차)
    # ★ 같은 까닭으로 시트에 딸린 관계 목록(xl/worksheets/_rels — 링크마다 한 줄)도 읽지 않는다. 읽기 전용 판은 그것을 읽기만 하고
    #   쓰지 않는데, 트위터 장부는 글 주소 · 프로필 그림이 모두 링크라 6만 줄이면 1천만 바이트 · 수십만 개의 객체가 됐다
    ro_cls = get_size = xr = get_dep = None
    try:
        from openpyxl.worksheet import _read_only as ro_mod
        ro_cls = ro_mod.ReadOnlyWorksheet
        get_size = ro_cls.__dict__.get('_get_size')
        if get_size is not None:
            ro_cls._get_size = lambda self: None
        from openpyxl.reader import excel as xr
        from openpyxl.packaging.relationship import RelationshipList
        get_dep = xr.__dict__.get('get_dependents')
        if get_dep is not None:
            def _deps(archive, filename, _real=get_dep):
                if '/worksheets/_rels/' in filename:
                    return RelationshipList()
                return _real(archive, filename)
            xr.get_dependents = _deps
    except Exception:   # noqa: BLE001 — 다른 판의 openpyxl — 그대로 연다
        pass
    try:
        wb = op.load_workbook(src, read_only=True, data_only=False)
    finally:
        if ro_cls is not None and get_size is not None:
            ro_cls._get_size = get_size
        if xr is not None and get_dep is not None:
            xr.get_dependents = get_dep
    for ws in wb.worksheets:
        reset = getattr(ws, 'reset_dimensions', None)
        if reset:
            reset()
    return wb


def _cellstr(v) -> str:
    if v is None:
        return ''
    if isinstance(v, bool):
        return 'TRUE' if v else 'FALSE'
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _is_sep(row) -> bool:
    for v in row:
        s = _cellstr(v).strip()
        if s:
            return s.startswith(SEPARATORS)
    return False


def _first_row(ws):
    """(줄 번호, 머리 글 목록) — 시트의 위 다섯 줄 가운데 처음으로 값이 있는 줄. 없으면 (0, [])."""
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=5, values_only=True), 1):
        hdr = [_cellstr(v).strip() for v in row]
        if any(hdr):
            return i, hdr
    return 0, []


def _is_kv(hdr) -> bool:
    """항목/값 꼴의 머리(Field/Value · Item/Value · 항목/값 …) — 한 사람의 프로필처럼 줄마다 '이름, 값' 인 시트."""
    low = [h.lower() for h in hdr]
    while low and not low[-1]:
        low.pop()
    return len(low) == 2 and (low[0], low[1]) in KV_HEADERS


def find_table(wb):
    """(시트, 머리 줄 번호, 머리 글 목록, 키 칸 번호들(0부터), 키 머리) — 시트마다 '처음으로 값이 있는 줄' 만 머리로 본다. 없으면 None.
    ★ 수집기는 모두 머리를 1번 줄에 쓴다(ExcelWriter.writeHeader · bluesky_daemon · QXlsx 직접 쓰기 — 2026-12-11 모두 살핌). 예전엔
      위 다섯 줄 어디서나 키 머리를 찾아, 항목/값 시트(트위터 *_profile.xlsx 의 2번 줄 ['ID', 사용자 번호] · 블루스카이 프로필의
      5번 줄 ['DID', did])의 자료 줄을 머리로 잡고 'Bio' · 'Followers' 를 ID 로 보아 새 프로필을 버렸다(검토 2026-12-11).
      항목/값 시트는 줄로 합치지 않는다 — 다른 파일처럼 같으면 같음, 다르면 옆에 둔다."""
    for ws in wb.worksheets:
        i, hdr = _first_row(ws)
        if not i or _is_kv(hdr):
            continue
        low = [h.lower() for h in hdr]
        for spec in KEY_HEADERS:
            if all(s in low for s in spec):
                return ws, i, hdr, [low.index(s) for s in spec], spec
    return None


def _kv_only(wb) -> bool:
    """시트가 모두 항목/값 꼴이거나 비었다(줄로 합칠 표가 없다)."""
    seen = False
    for ws in wb.worksheets:
        i, hdr = _first_row(ws)
        if not i:
            continue
        if not _is_kv(hdr):
            return False
        seen = True
    return seen


def _dup_names(hdr) -> list:
    """머리에 같은 이름(앞뒤 빈칸 · 큰/작은 글자를 가리지 않음)이 두 번 이상 — 그 이름들."""
    seen, dup = set(), []
    for h in hdr:
        h = _cellstr(h).strip().lower()
        if not h:
            continue
        if h in seen and h not in dup:
            dup.append(h)
        seen.add(h)
    return dup


DUP_HDR = '머리에 같은 이름의 칸이 둘 이상이라(%s) 줄을 합치지 않습니다 — 한 칸의 값이 다른 칸에 덮입니다'
KV_SHEET = '항목/값 꼴의 장부(프로필 같은 한 벌짜리)라 줄로 합치지 않습니다'


def _key(row, cols) -> str:
    vals = [_cellstr(row[c]).strip() if c < len(row) else '' for c in cols]
    return '' if not any(vals) else '\x1f'.join(vals)


def xlsx_check(src: str, dst: str) -> str:
    """합칠 수 있나(미리 보기용 — 머리만 읽는다). '' 이면 된다, 아니면 까닭."""
    op = _openpyxl()
    if op is None:
        return '이 파이썬에 openpyxl 이 없습니다'
    specs = []
    for p in (dst, src):
        try:
            wb = load_ro(op, p)
        except Exception as ex:   # 깨진 zip · 모르는 꼴 — 무엇이든 '못 읽음'
            return '읽지 못했습니다 — %s (%s)' % (os.path.basename(p), type(ex).__name__)
        try:
            t = find_table(wb)
            kv = not t and _kv_only(wb)
        except Exception as ex:   # 앞부분이 깨진 시트(읽기 전용은 줄을 읽을 때 푼다) — 미리 보기가 죽지 않게
            return '읽지 못했습니다 — %s (%s)' % (os.path.basename(p), type(ex).__name__)
        finally:
            wb.close()
        if kv:
            return '%s — %s' % (KV_SHEET, os.path.basename(p))
        if not t:
            return 'ID 칸을 찾지 못했습니다 — %s' % os.path.basename(p)
        dup = _dup_names(t[2])
        if dup:
            return '%s — %s' % (DUP_HDR % ', '.join(dup[:4]), os.path.basename(p))
        specs.append(t[4])
    if specs[0] != specs[1]:
        return '두 장부의 ID 칸이 다릅니다'
    return ''


def _norm_row(row) -> tuple:
    vals = [_cellstr(v).strip() for v in row]
    while vals and not vals[-1]:
        vals.pop()
    return tuple(vals)


def extend_header(low: list, hdr_o: list, tw: bool):
    """모을 곳 머리(low — 작은 글자, 끝의 빈칸 뺌)에 받은 곳에만 있는 칸을 붙일 자리 — ([(자리(0부터), 머리 글)], 붙이지 못한 칸들, 까닭 | '').
    ★ 끝에 붙인다(있는 칸의 번호는 그대로). 트위터 장부는 칸 번호로 읽고 tweetColumns 차례로 다시 쓴다 — 모을 곳 머리가 그 차례의
      앞부분일 때만 그 차례의 자리에(사이 칸도 머리와 함께) 붙인다. 블루스카이 · 나머지는 머리 이름으로 읽는다(bluesky_daemon.save_xlsx 도
      옛 파일에만 있는 칸을 끝에 붙여 지킨다) — 받은 곳의 차례대로 끝에 붙인다."""
    extra, seen = [], set(low)
    for h in hdr_o:
        h = h.strip()
        if h and h.lower() not in seen:
            seen.add(h.lower())
            extra.append(h)
    if not extra:
        return [], [], ''
    n = len(low)
    if not tw:
        return [(n + i, h) for i, h in enumerate(extra)], [], ''
    if tuple(low) != TWEET_COLUMNS[:n]:
        return [], extra, '트위터 장부의 칸 차례가 수집기(tweetColumns)와 달라 칸을 붙이지 못합니다'
    unknown = [h for h in extra if h.lower() not in TWEET_COLUMNS]
    known = [h for h in extra if h.lower() in TWEET_COLUMNS]
    add = []
    if known:
        upto = max(TWEET_COLUMNS.index(h.lower()) for h in known) + 1
        add = [(n + i, name) for i, name in enumerate(TWEET_COLUMNS[n:upto])]
    if unknown:
        return add, unknown, '트위터 수집기가 모르는 칸이라 붙이지 않았습니다'
    return add, [], ''


# ★ 큰 장부(검토 8회차 2026-12-18) — 트위터 수집기의 장부는 15만 줄을 넘기도 한다(TwitterCollector 는 15만 줄 위에서만 줄 기억을
#   건너뛴다). 예전엔 모을 곳 장부를 꾸밈까지 통째로 읽는 판(openpyxl 일반 판)으로 열고, 트위터 장부면 두 줄만 붙여도 모든 칸(값 ·
#   꾸밈 사본 · 링크)을 읽어 다시 썼고, 담겼나 보기는 합친 장부의 모든 시트를 줄 목록으로 들고 있었다 — 2만 줄에 21초 · 611MB,
#   6만 줄에 62초 · 1.6GB(1천 줄마다 약 1초 · 27MB). 그동안 진행도 안 알리고 멈춤도 보지 않았다.
#   지금: 모을 곳은 읽기 전용으로 한 번 훑어 키 → 줄 번호 · 빈칸 표시만 들고, 받은 곳을 훑어 새 키와 채울 빈칸을 셈한다. 쓸 것이
#   없으면 다시 쓰지 않는다. 쓸 것이 있으면 쓰기 전용 통합문서로 줄을 흘려 다시 쓴다(트위터는 수집기 saveExcelStreaming 처럼
#   created_at 내림차순 — 장부가 이미 그 차례면 새 줄만 사이사이에 끼운다). 담겼나 보기 · 저장 뒤 확인은 키 → 줄 지도만 쓴다.
#   줄을 ROW_TICK 개 읽을 때마다 멈춤을 보고 진행을 알린다(Runner 가 _TICK 을 단다).
ROW_TICK = 2000
# ★ 엑셀 칸 하나의 한도(32,767자) — openpyxl 은 쓸 때 그 뒤를 말없이 자른다(Cell.check_string). 수집기(QXlsx 공유 문자열)는 자르지
#   않아 트위터 article_text(X 글 전문)가 그보다 길 수 있다. 다시 써야 하는 장부에 그런 칸이 있으면 합치지 않고 옆에 둔다(검토 9회차)
XL_MAX = 32767
LONG_CELL = '칸 하나에 엑셀 한도(32,767자)를 넘는 글이 있어 합치지 않습니다 — 다시 쓰면 그 글이 잘립니다(%s)'


def _long_in(row) -> int:
    """줄에서 32,767자를 넘는 글 칸의 번호(0부터) — 없으면 -1."""
    for j, v in enumerate(row):
        if type(v) is str and len(v) > XL_MAX:
            return j
    return -1
ROWS_TMP = '.rows'   # 흘려 쓰는 동안 시트 XML 을 모으는 임시 파일 — '<합친 장부 임시 파일>.rows'(모을 곳 디스크 · 이어 하기가 치운다)
# ★ 앱의 임시 디스크에 남은 '못 옮긴 캡쳐'(.abiwa_cap/<파일> + 옆 기록 <파일>.dest.json {dest, url, …}) — 앱이 그 폴더들을 알려 준다
#   (handle 이 단다). 옮기기가 끝나면 옆 기록의 dest 가 옮긴 받은 곳 안이면 모을 곳의 같은 자리로 고쳐 적는다(검토 10회차: 배달이 비운
#   받은 곳에 계정 폴더를 다시 만들어 캡쳐를 놓았다). 일지(staged)에 적어 되돌리기가 예전 값으로 돌린다
STAGED_DIRS: list = []
SIDE_SUFFIX = '.dest.json'
DIM_TMP = '.dim'     # 크기(<dimension>)를 단 장부를 다시 묶는 임시 파일 — '<합친 장부 임시 파일>.dim'(이어 하기가 치운다)
_TICK = [None]   # Runner.merge 가 단다 — f(알림 글). 없으면 멈춤만 본다


def _check(note: str = '') -> None:
    """큰 장부를 읽고 쓰는 사이사이 — 멈춤이면 InterruptedError(부른 쪽이 임시 파일 · 일지를 치우고 판이 멈춘다), 아니면 진행 알림."""
    if STOP.is_set():
        raise InterruptedError('중지')
    f = _TICK[0]
    if f:
        f(note)


def _rows_ro(ws, values_only: bool = True):
    """읽기 전용 시트의 줄 — (줄 번호, 줄). ★ 빈 줄도 번호를 비우지 않고 낸다(openpyxl 이 빠진 줄을 빈 줄로 채운다)."""
    for r, row in enumerate(ws.iter_rows(min_row=1, values_only=values_only), 1):
        yield r, row


def _blank_at(row, c: int, bm: int) -> int:
    """(빈칸이면 1, bookmark_count 의 '0' 이면 2, 아니면 0) — 같은 ID 의 줄에서 받은 곳 값으로 채울 수 있는 칸인가(수집기와 같은 규칙)."""
    tv = _cellstr(row[c]).strip() if c < len(row) else ''
    if not tv:
        return 1
    if c == bm and tv == '0':
        return 2
    return 0


class _Rebuild:
    """합칠 것이 있다 — save(path) 가 모을 곳 장부를 path 에 새로 쓴다(모을 곳 자체는 건드리지 않는다)."""

    def __init__(self, **kw):
        self.__dict__.update(kw)

    def meta(self):
        """흘려 쓰기에 쓸 시트의 나머지(_sheet_meta) — None 이면 통째로 고친다. 한 번만 잰다(refusal · save 가 함께 쓴다)."""
        if '_meta' not in self.__dict__:
            self._meta = _sheet_meta(self.dst, self.spath) if self.single else None
        return self._meta

    def refusal(self) -> str:
        """다시 쓰면 잃는 것이 있어 합치지 않을 까닭 — '' 이면 쓸 수 있다. 통째로 고치는 길(openpyxl 읽고 쓰기)만 — 흘려 쓰기는 모르는
        부분이 있으면 애초에 가지 않는다."""
        return '' if self.meta() is not None else full_unsafe(self.dst)

    def save(self, path: str) -> None:
        op = _openpyxl()
        meta = self.meta()
        if meta is None:
            # 시트가 여럿 · 이름 붙은 범위 · 합친 칸 · 조건부 서식 같은 것이 있는 장부 — 예전처럼 통째로 읽어 고친다(드물다 · 수집기는 쓰지 않는다)
            # ★ 단, openpyxl 이 읽지 못해 다시 쓰면 버리는 부분(글상자 · 그림 · 주석 · 시트 extLst …)이 있으면 쓰지 않는다(검토 13회차)
            why = full_unsafe(self.dst)
            if why:
                raise MergeRefused(why)
            _check('장부를 통째로 읽는 중 — %s' % os.path.basename(self.dst))
            wb = _apply_full(op, self)
            _check('저장하는 중 — %s' % os.path.basename(self.dst))
            wb.save(path)
        else:
            _stream_rebuild(op, self, meta, path)
        # ★ 시트마다 맞는 <dimension> — 흘려 쓰기(openpyxl 쓰기 전용)는 쓰지 않아 QXlsx 가 lastColumn()=0 으로 읽고 트위터 수집기의 다음
        #   저장이 22~38칸을 지웠다(검토 10회차). 통째로 쓴 것도 확인해(맞으면 그대로) 모든 장부가 같은 규칙을 지킨다
        _check('장부 크기 적는 중 — %s' % os.path.basename(self.dst))
        fix_dimensions(path)


def merge_rows(src: str, dst: str):
    """src 장부의 줄을 dst 장부에 합칠 계획을 세운다 — 저장은 하지 않는다.
    (쓸 것 | None, 붙인 줄 수, 채운 칸 수, 붙인 칸 이름들, 붙이지 못한 칸 이름들, 담지 못한 까닭들, 검증용 {머리, 키 집합, 줄 수}).
    쓸 것(_Rebuild)의 save(path) 가 합친 장부를 path 에 쓴다 — 붙일 줄 · 채울 칸 · 붙일 칸이 없으면 None(다시 쓰지 않는다).
    합칠 수 없으면 MergeRefused. ★ 받은 곳에만 있는 칸은 모을 곳 머리 끝에 붙인다(extend_header). 붙이지 못한 칸 · ID 가 빈 줄은
    '담지 못한 까닭' 으로 돌려준다 — 부른 쪽이 받은 곳 장부를 휴지통으로 보내지 않고 옆에도 둔다.
    ★ 모을 곳 · 받은 곳 모두 읽기 전용으로 훑는다(키 → 줄 번호 · 빈칸 표시만 든다 — 위 '큰 장부' 참고)."""
    op = _openpyxl()
    if op is None:
        raise MergeRefused('이 파이썬에 openpyxl 이 없습니다')
    name = os.path.basename(dst)
    try:
        wt = load_ro(op, dst)
    except Exception as ex:
        raise MergeRefused('모을 곳의 장부를 읽지 못했습니다 (%s)' % type(ex).__name__)
    wo = None
    try:
        try:
            t = find_table(wt)
            kv = not t and _kv_only(wt)
        except Exception as ex:
            raise MergeRefused('모을 곳의 장부를 읽지 못했습니다 (%s)' % type(ex).__name__)
        if kv:
            raise MergeRefused(KV_SHEET)
        if not t:
            raise MergeRefused('모을 곳의 장부에서 ID 칸을 찾지 못했습니다')
        ws, hrow, hdr, kcols, spec = t
        dup = _dup_names(hdr)
        if dup:
            # ★ 같은 이름의 칸이 둘 — 칸 짝을 이름으로 맞추면 뒤 칸이 앞 칸을 덮고 담겼는지 보기(coverage)도 첫 칸만 본다(검토 2026-12-11)
            raise MergeRefused('모을 곳 장부의 ' + DUP_HDR % ', '.join(dup[:4]))
        low = [h.lower() for h in hdr]
        while low and not low[-1]:
            low.pop()
        nlow0 = len(low)
        tw = TWEET_SORTED <= set(low)
        uncovered = []
        try:
            wo = load_ro(op, src)   # 수식 칸은 '=…' 글로 온다
        except Exception as ex:
            raise MergeRefused('받은 곳의 장부를 읽지 못했습니다 (%s)' % type(ex).__name__)
        try:
            to = find_table(wo)
        except Exception as ex:
            raise MergeRefused('받은 곳의 장부를 끝까지 읽지 못했습니다 (%s)' % type(ex).__name__)
        if not to or to[4] != spec:
            if not to and _kv_only(wo):
                raise MergeRefused('받은 곳의 ' + KV_SHEET)
            raise MergeRefused('받은 곳의 장부에서 같은 ID 칸(%s)을 찾지 못했습니다' % '+'.join(spec))
        wso, hrow_o, hdr_o, kcols_o, _spec = to
        dup = _dup_names(hdr_o)
        if dup:
            raise MergeRefused('받은 곳 장부의 ' + DUP_HDR % ', '.join(dup[:4]))
        add, dropped, why = extend_header(low, hdr_o, tw)
        low_x = low + [h.lower() for _p, h in add]   # 칸을 붙인다면의 머리(붙일 자리가 비었나는 아래 훑기에서 본다)
        cmap_x = {}
        for j, h in enumerate(hdr_o):
            hl = h.strip().lower()
            if hl and hl in low_x:
                cmap_x[j] = low_x.index(hl)
        tcols = sorted(set(cmap_x.values()))
        bm = low_x.index('bookmark_count') if tw and 'bookmark_count' in low_x else -1
        ccol = low_x.index('created_at') if tw else -1
        addc = [p for p, _h in add]
        # ── 모을 곳을 한 번 훑는다 — 키 → 첫 줄 번호 · 그 줄의 채울 수 있는 칸(비트) · 마지막 자료 줄 · 차례 · 붙일 자리가 비었나
        rows_t, blanks, zeros = {}, {}, set()
        last, busy, ordered, prev, maxcol, nrows = hrow, False, True, None, 0, 0
        long_t = ''   # 모을 곳에 32,767자를 넘는 칸이 있다(다시 쓰면 잘린다) — 그 칸의 머리
        try:
            for r, row in _rows_ro(ws):
                if r % ROW_TICK == 0:
                    _check('장부 읽는 중 — %s %d줄' % (name, r))
                nrows = r
                if not long_t:
                    j = _long_in(row)
                    if j >= 0:
                        long_t = '모을 곳 %d줄 %s' % (r, low[j] if j < len(low) else '칸 %d' % (j + 1))
                if len(row) > maxcol:
                    maxcol = len(row)
                if addc and not busy and any(c < len(row) and _cellstr(row[c]).strip() for c in addc):
                    busy = True
                if r <= hrow:
                    continue
                if any(_cellstr(v).strip() for v in row):
                    last = r
                if _is_sep(row):
                    continue
                if tw and ordered:
                    s = _cellstr(row[ccol]) if ccol < len(row) else ''
                    if prev is not None and s > prev:
                        ordered = False
                    prev = s
                k = _key(row, kcols)
                if k and k not in rows_t:
                    rows_t[k] = r
                    m = 0
                    for c in tcols:
                        b = _blank_at(row, c, bm)
                        if b:
                            m |= 1 << c
                            if b == 2:
                                zeros.add(r)
                    if m:
                        blanks[r] = m
        except InterruptedError:
            raise
        except Exception as ex:
            raise MergeRefused('모을 곳의 장부를 끝까지 읽지 못했습니다 (%s)' % type(ex).__name__)
        if add and busy:
            # 붙일 자리가 비어 있어야 한다(머리 없는 칸에 값이 있으면 그 값과 섞인다)
            dropped = [h for _p, h in add if h.lower() in {x.strip().lower() for x in hdr_o}] + dropped
            add, why = [], '모을 곳 장부의 머리 없는 칸에 값이 있어 칸을 붙이지 못했습니다'
        if dropped:
            uncovered.append('%s — %s' % (why or '칸을 붙이지 못했습니다', ', '.join(dropped[:8])))
        low = low + [h.lower() for _p, h in add]
        cmap = {j: c for j, c in cmap_x.items() if c < len(low)}
        n_t = len(rows_t)
        # ── 받은 곳을 훑는다 — 새 줄 · 같은 ID 줄의 채울 칸
        new_rows, new_by_key, fills, filled, nokey = [], {}, {}, 0, 0
        long_s = {}   # 32,767자를 넘는 칸이 있는 받은 곳 줄의 키 → 알림 글(새 줄이 되면 다시 쓴다)
        long_fill = ''   # 모을 곳 빈칸에 채울 받은 곳 값이 32,767자를 넘는다
        try:
            for i, row in enumerate(wso.iter_rows(min_row=hrow_o + 1, values_only=True), 1):
                if i % ROW_TICK == 0:
                    _check('받은 곳 장부 읽는 중 — %s %d줄' % (name, i))
                if _is_sep(row):
                    continue
                k = _key(row, kcols_o)
                j = _long_in(row)
                if j >= 0 and k and k not in long_s:
                    long_s[k] = '받은 곳 %d줄 %s' % (hrow_o + i, hdr_o[j] if j < len(hdr_o) else '칸 %d' % (j + 1))
                if not k:
                    if any(_cellstr(v).strip() for v in row):
                        nokey += 1    # ★ ID 가 빈 줄 — 붙일 자리를 모른다(수집기도 ID 로만 줄을 안다). 버리지 않고 알린다
                    continue
                if k in new_by_key:
                    # 받은 곳 안에서 같은 ID 가 두 번 — 앞 줄의 빈칸만 채운다
                    vals = new_by_key[k]
                    for j, c in cmap.items():
                        ov = _cellstr(row[j]) if j < len(row) else ''
                        if ov.strip() and not _cellstr(vals.get(c)).strip():
                            vals[c] = row[j]   # ★ 받은 곳 칸의 값 그대로(수는 수 — 검토 13회차)
                    continue
                if k in rows_t:
                    # ★ 같은 ID — 모을 곳의 줄이 이긴다. 빈칸만 채운다(트위터 수집기와 같은 규칙: bookmark_count 의 '0' 도 빈칸)
                    r = rows_t[k]
                    m = blanks.get(r, 0)
                    if not m:
                        continue
                    f = fills.get(r)
                    for j, c in cmap.items():
                        if not (m >> c) & 1:
                            continue
                        ov = _cellstr(row[j]) if j < len(row) else ''
                        if not ov.strip():
                            continue
                        cur = f[c] if f and c in f else ('0' if c == bm and r in zeros else '')
                        tv = _cellstr(cur).strip()
                        if not tv or (c == bm and tv == '0'):
                            if tv != ov:
                                if len(ov) > XL_MAX and not long_fill:
                                    long_fill = '받은 곳 %d줄 %s' % (hrow_o + i, hdr_o[j] if j < len(hdr_o) else '칸 %d' % (j + 1))
                                if f is None:
                                    f = fills[r] = {}
                                f[c] = row[j]   # ★ 값 그대로(수는 수 — 글 '5' 로 바꾸지 않는다)
                                filled += 1
                    continue
                vals = {}
                for j, c in cmap.items():
                    # ★ 받은 곳 칸의 값 그대로 — 수 · 참거짓 · 날짜는 그 갈래로, 글은 글로(쓸 때 '=…' 도 글). 예전엔 모두 글로 바꿔(_cellstr)
                    #   블루스카이 Followers 5 가 글 '5' 가 되었다(검토 13회차 — QXlsx 는 inlineStr 로 읽는다)
                    v = row[j] if j < len(row) else None
                    if _cellstr(v) != '':
                        vals[c] = v
                new_rows.append(vals)
                new_by_key[k] = vals
        except InterruptedError:
            raise
        except Exception as ex:
            # ★ 읽기 전용 통합문서는 줄을 읽을 때에야 시트를 푼다 — 뒷부분이 깨진 장부(나쁜 압축 · CRC · 잘못된 XML · 잘린 사본)는
            #   여기서 ParseError · zlib.error · BadZipFile 을 낸다(OSError 가 아니다). 판 전체가 죽지 않게 '합치지 못함' 으로 —
            #   부른 쪽이 받은 곳 장부를 그대로 두고 옆에 '(from X)' 로 둔다(검토 2026-12-11)
            raise MergeRefused('받은 곳의 장부를 끝까지 읽지 못했습니다 (%s)' % type(ex).__name__)
        if nokey:
            uncovered.append('ID 가 빈 줄 %d개' % nokey)
        if new_rows or filled or add:
            # ★ 다시 써야 한다 — 모을 곳의 긴 칸, 또는 새로 붙거나 채울 받은 곳의 긴 칸이 있으면 잘리지 않게 합치지 않는다(옆에 둔다)
            lw = long_t or long_fill or next((v for kk, v in long_s.items() if kk in new_by_key), '')
            if lw:
                raise MergeRefused(LONG_CELL % lw)
        # ★ 차트 시트도 센다(wb.worksheets 는 표 시트만 — 차트 시트가 있는 장부를 '시트 하나' 로 보아 흘려 쓰며 차트 시트를 버렸다 · 검토 9회차)
        sheets = list(wt.sheetnames)
        single = len(sheets) == 1 and len(wt.worksheets) == 1 and not len(getattr(wt, 'defined_names', {}) or {})
        sheet = ws.title
        spath = getattr(ws, '_worksheet_path', '')
    finally:
        wt.close()
        if wo is not None:
            wo.close()
    keys = set(rows_t)
    keys.update(new_by_key)
    want = {'header': low, 'keys': keys, 'rows': max(n_t, len(keys)), 'sheet': sheet, 'hrow': hrow, 'kcols': kcols, 'name': name,
            'sheets': sheets, 'dst': dst, 'spath': spath}
    job = None
    if new_rows or filled or add:
        job = _Rebuild(dst=dst, sheet=sheet, spath=spath, single=single, hrow=hrow, last=last, nrows=nrows, ncol=max(len(low), maxcol),
                       nlow0=nlow0, add=add, fills=fills, new_rows=new_rows, tw=tw, ccol=ccol, ordered=ordered)
    return job, len(new_rows), filled, [h for _p, h in add], dropped, uncovered, want


def _apply_full(op, job):
    """예전 길 — 모을 곳을 꾸밈까지 통째로(일반 판) 읽어 머리 칸 · 빈칸 · 새 줄을 넣은 통합문서(저장 전)."""
    from copy import copy
    wb = op.load_workbook(job.dst)    # ★ 꾸밈 · 칸 너비 · 시트 차례를 그대로 두려고 읽기 전용이 아닌 판으로
    ws = wb[job.sheet]
    if job.add:
        last_h = ws.cell(row=job.hrow, column=max(1, job.nlow0))
        for p, nm in job.add:
            cell = ws.cell(row=job.hrow, column=p + 1)
            cell.value = nm
            cell.data_type = 's'
            if last_h.has_style:
                cell._style = copy(last_h._style)
    for r, f in job.fills.items():
        for c, v in f.items():
            _put(ws.cell(row=r, column=c + 1), v)
    if job.new_rows:
        ncol = max(job.ncol, ws.max_column or 0)
        if job.tw:
            _write_sorted(ws, job.hrow, job.last, ncol, job.ccol, job.new_rows)
        else:
            for i, vals in enumerate(job.new_rows, job.last + 1):
                for c, v in vals.items():
                    _put(ws.cell(row=i, column=c + 1), v)
    return wb


def _put(cell, v) -> None:
    """받은 곳의 값을 칸에 — 글은 글(★ '=…' 글이 수식이 되지 않게), 수 · 참거짓 · 날짜는 그 갈래 그대로(검토 13회차)."""
    cell.value = v
    if isinstance(v, str):
        cell.data_type = 's'


# ★ 통째로 고치는 길(openpyxl load_workbook → save)이 지키는 부분 — _KNOWN_PARTS(수집기가 쓰는 것) + openpyxl 이 읽어 다시 쓰는 차트
#   (차트 시트 · 차트만 담은 그림 · 차트 XML — 검토 9회차의 차트 시트 장부). 그 밖의 것(글상자 · 도형 · 그림(xl/media) · 주석 · 표 ·
#   피벗 · 매크로 · 외부 연결 · 슬라이서 · 컨트롤 · 차트 꾸밈(style/colors) …)이 있거나 시트에 extLst(x14 자료 검사 · 스파크라인 · 조건부
#   서식 확장)가 있으면 다시 쓰지 않는다 — openpyxl 이 말없이 버리고, 저장 뒤 확인(칸 · 머리 · 키 · 줄 · 시트 · 줄 꾸밈)은 그것을 보지
#   않아 '합침' 으로 끝나고 옮기기면 받은 곳 장부를 휴지통으로 보냈다(검토 13회차). 부른 쪽이 MergeRefused 로 옆에 '(from X)' 로 둔다
_FULL_EXTRA_PARTS = re.compile(r'^(xl/chartsheets/[^/]+\.xml|xl/chartsheets/_rels/[^/]+\.xml\.rels|xl/drawings/[^/]+\.xml|'
                               r'xl/drawings/_rels/[^/]+\.xml\.rels|xl/charts/chart\d+\.xml)$')
_XDR_NS = '{http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing}'
_CHART_URI = 'http://schemas.openxmlformats.org/drawingml/2006/chart'
_EXTLST = re.compile(rb'<(?:[\w.-]+:)?extLst\b')
FULL_LOSS = '다시 쓰면 잃는 부분이 있어(%s) 줄을 합치지 않습니다 — 그림 · 글상자 · 주석 같은 것은 장부를 다시 쓰면 사라집니다'


def full_unsafe(path: str) -> str:
    """통째로 고치는 길로 다시 쓰면 잃는 부분 — 있으면 그 까닭(FULL_LOSS), 없으면 ''. 못 읽으면 까닭(쓰지 않는다)."""
    import zipfile
    import xml.etree.ElementTree as ET
    try:
        zf = zipfile.ZipFile(path)
    except Exception as ex:   # noqa: BLE001
        return FULL_LOSS % ('읽지 못함 — %s' % type(ex).__name__)
    try:
        names = [n for n in zf.namelist() if not n.endswith('/')]
        odd = [n for n in names if not _KNOWN_PARTS.match(n) and not _FULL_EXTRA_PARTS.match(n)]
        if odd:
            return FULL_LOSS % ', '.join(odd[:4])
        for n in names:
            if n.startswith('xl/drawings/') and n.endswith('.xml') and '/_rels/' not in n:
                # 차트만 담은 그림이어야 — 앵커마다 자리(from · to · pos · ext) · clientData 말고는 차트 graphicFrame 뿐
                root = ET.fromstring(zf.read(n))
                for anchor in root:
                    for ch in anchor:
                        tag = ch.tag[len(_XDR_NS):] if ch.tag.startswith(_XDR_NS) else ch.tag
                        if tag in ('from', 'to', 'pos', 'ext', 'clientData'):
                            continue
                        if tag == 'graphicFrame' and any(g.get('uri') == _CHART_URI for g in ch.iter()
                                                         if g.tag.endswith('}graphicData')):
                            continue
                        return FULL_LOSS % ('%s 의 %s' % (n, tag))
            elif _WS_PART.match(n):
                with zf.open(n) as f:
                    carry, k = b'', 0
                    while True:
                        chunk = f.read(1 << 20)
                        k += 1
                        if k % 8 == 0:
                            _check()
                        if not chunk:
                            break
                        data = carry + chunk
                        if _EXTLST.search(data):
                            return FULL_LOSS % ('%s 의 extLst' % n)
                        carry = data[-64:]
    except InterruptedError:
        raise
    except Exception as ex:   # noqa: BLE001
        return FULL_LOSS % ('읽지 못함 — %s' % type(ex).__name__)
    finally:
        zf.close()
    return ''


_SHEET_TAGS = {'sheetPr', 'dimension', 'sheetViews', 'sheetFormatPr', 'cols', 'sheetData', 'hyperlinks', 'pageMargins',
               'pageSetup', 'printOptions', 'headerFooter'}
_MAIN_NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
_REL_NS = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
_PKG_REL_NS = '{http://schemas.openxmlformats.org/package/2006/relationships}'


_ROW_TAG = re.compile(rb'<row\b([^>]*)>')
_ROW_ATTR = re.compile(rb'([\w:.-]+)\s*=\s*"([^"]*)"')
# 줄 꾸밈이 아닌 것 · 기본값(0)이면 없는 것과 같은 것 — QXlsx 는 다시 쓴 장부에 customHeight="0" 을 단다
_ROW_PLAIN = {b'r', b'spans'}
_ROW_ZERO = {b'customHeight', b'hidden', b'outlineLevel', b'collapsed', b'customFormat', b'thickTop', b'thickBot'}


def _row_sig(attrs: bytes, for_verify: bool = False) -> tuple:
    """<row …> 의 꾸밈 — 높이 · 숨김 · 묶음 · 줄 서식(빈 튜플이면 꾸밈 없음). for_verify — 다시 쓴 장부와 견줄 꼴(서식 번호 · customHeight 는
    쓰는 쪽마다 달라 뺀다 · 높이는 수로)."""
    out = []
    for n, v in _ROW_ATTR.findall(attrs):
        if n in _ROW_PLAIN or n.endswith(b':dyDescent') or (n in _ROW_ZERO and v in (b'0', b'false')):
            continue
        if for_verify:
            if n in (b's', b'customFormat', b'customHeight') or n.endswith(b':dyDescent'):
                continue
            if n == b'ht':
                try:
                    v = repr(float(v)).encode()
                except ValueError:
                    pass
            elif v == b'true':
                v = b'1'
        out.append((n, v))
    return tuple(sorted(out))


def _row_attr_counts(path: str, spath: str):
    """시트의 꾸민 줄(높이 · 숨김 · 묶음)의 꼴 → 줄 수(Counter). 읽지 못하면 None. 줄 자료는 바이트로 훑는다(풀어 읽지 않는다)."""
    import collections
    import zipfile
    if not spath:
        return None
    out = collections.Counter()
    try:
        with zipfile.ZipFile(path) as zf, zf.open(spath) as f:
            carry, n = b'', 0
            while True:
                chunk = f.read(1 << 20)
                n += 1
                if n % 8 == 0:
                    _check()
                if not chunk:
                    break
                data = carry + chunk
                lt, gt = data.rfind(b'<'), data.rfind(b'>')
                cut = lt if lt > gt else len(data)
                for m in _ROW_TAG.finditer(data, 0, cut):
                    sig = _row_sig(m.group(1), True)
                    if sig:
                        out[sig] += 1
                carry = data[cut:]
    except InterruptedError:
        raise
    except Exception:   # noqa: BLE001
        return None
    return out


# 흘려 쓰기가 아는 통합문서의 부분 — 이 밖의 것(그림 · 차트 · 피벗 · 외부 연결 · 매크로 · 주석 · 표 · 사용자 XML …)이 있으면 통째로 고친다
_KNOWN_PARTS = re.compile(r'^(\[Content_Types\]\.xml|_rels/\.rels|docProps/[^/]+\.xml|xl/workbook\.xml|xl/_rels/workbook\.xml\.rels|'
                          r'xl/styles\.xml|xl/sharedStrings\.xml|xl/theme/[^/]+\.xml|xl/calcChain\.xml|xl/worksheets/[^/]+\.xml|'
                          r'xl/worksheets/_rels/[^/]+\.rels|xl/printerSettings/[^/]+\.bin)$')


def _sheet_meta(path: str, spath: str):
    """흘려 다시 쓰기에 필요한 시트의 나머지 — {'cols': [...], 'freeze': 'A2' | None, 'links': {줄: [(칸, target, location, display, tooltip)]}}.
    줄 자료(sheetData)는 바이트로 건너뛰고 앞뒤만 읽는다. 흘려 쓰기가 지키지 못하는 것(합친 칸 · 조건부 서식 · 자료 검사 · 표 · 그림 ·
    이름 붙은 네임스페이스 접두 · 범위 링크 …)이 있으면 None — 부른 쪽이 예전 길(통째로)로 간다."""
    import zipfile
    import xml.etree.ElementTree as ET
    if not spath:
        return None
    try:
        zf = zipfile.ZipFile(path)
    except Exception:   # noqa: BLE001
        return None
    try:
        # ★ 모르는 부분(차트 시트 · 그림 · 피벗 …)이 있으면 흘려 쓰지 않는다 — 새 통합문서에는 그 시트 하나만 들어간다(검토 9회차)
        if any(not _KNOWN_PARTS.match(n) for n in zf.namelist() if not n.endswith('/')):
            return None
        rels_path = '%s/_rels/%s.rels' % tuple(spath.rsplit('/', 1))
        rels = {}
        if rels_path in zf.namelist():
            for _ev, el in ET.iterparse(zf.open(rels_path)):
                if el.tag == _PKG_REL_NS + 'Relationship':
                    if not el.get('Type', '').endswith('/hyperlink'):
                        return None   # 그림 · 주석 · 표 같은 딸린 것 — 흘려 쓰기가 옮기지 못한다
                    rels[el.get('Id')] = el.get('Target')
                el.clear()
        pp = ET.XMLPullParser(events=('start', 'end'))
        out = {'cols': [], 'freeze': None, 'links': {}}
        depth = [0]
        hl_box = [None]

        def take(ok_tail: bool) -> bool:
            for ev, el in pp.read_events():
                if ev == 'start':
                    depth[0] += 1
                    if depth[0] == 2:
                        tag = el.tag
                        if not tag.startswith(_MAIN_NS) or tag[len(_MAIN_NS):] not in _SHEET_TAGS:
                            return False
                        if tag == _MAIN_NS + 'hyperlinks':
                            hl_box[0] = el
                    continue
                depth[0] -= 1
                tag = el.tag[len(_MAIN_NS):] if el.tag.startswith(_MAIN_NS) else el.tag
                if tag == 'col':
                    out['cols'].append(dict(el.attrib))
                elif tag == 'pane':
                    if el.get('state') in ('frozen', 'frozenSplit') and el.get('topLeftCell'):
                        out['freeze'] = el.get('topLeftCell')
                elif tag == 'hyperlink':
                    ref = el.get('ref', '')
                    if ':' in ref:
                        return False
                    m = re.match(r'^([A-Z]{1,3})(\d+)$', ref)
                    if not m:
                        return False
                    from openpyxl.utils import column_index_from_string
                    rid = el.get(_REL_NS + 'id')
                    target = rels.get(rid) if rid else None
                    if rid and target is None:
                        return False
                    out['links'].setdefault(int(m.group(2)), []).append(
                        (column_index_from_string(m.group(1)) - 1, target, el.get('location'), el.get('display'), el.get('tooltip')))
                    if hl_box[0] is not None:
                        hl_box[0].clear()   # 다 읽은 링크 요소를 버린다(15만 줄이면 수십만 개)
                elif tag == 'sheetPr':
                    if any(ch.tag not in (_MAIN_NS + 'outlinePr', _MAIN_NS + 'pageSetUpPr') for ch in el):
                        return False
            return True

        with zf.open(spath) as f:
            buf, head_done, tail, n = b'', False, False, 0
            while True:
                chunk = f.read(1 << 20)
                n += 1
                if n % 8 == 0:
                    _check()
                if not chunk:
                    break
                buf += chunk
                if not head_done:
                    i = buf.find(b'<sheetData')
                    if i < 0:
                        if b'sheetData' in buf:   # 접두가 붙은 이름(x:sheetData) — 모르는 꼴
                            return None
                        continue
                    j = buf.find(b'>', i)
                    if j < 0:
                        continue
                    pp.feed(buf[:i])
                    if not take(False):
                        return None
                    head_done = True
                    if buf[j - 1:j] == b'/':   # <sheetData/>
                        tail, buf = True, buf[j + 1:]
                    else:
                        buf = buf[j + 1:]
                if head_done and not tail:
                    # ★ 줄의 꾸밈(높이 · 숨김 · 묶음 · 줄 서식)이 있으면 흘려 쓰지 않는다 — 흘려 쓰기는 값 · 칸 꾸밈만 옮긴다(검토 9회차)
                    k = buf.find(b'</sheetData>')
                    seg = buf if k < 0 else buf[:k]
                    lt, gt = seg.rfind(b'<'), seg.rfind(b'>')
                    cut = lt if (k < 0 and lt > gt) else len(seg)
                    for m in _ROW_TAG.finditer(seg, 0, cut):
                        if _row_sig(m.group(1)):
                            return None
                    if k < 0:
                        buf = seg[cut:]
                        continue
                    tail, buf = True, buf[k + len(b'</sheetData>'):]
                if tail:
                    pp.feed(buf)
                    buf = b''
                    if not take(True):
                        return None
            if not head_done or not tail:
                return None
            pp.close()
            if not take(True):
                return None
        return out
    except InterruptedError:
        raise
    except Exception:   # noqa: BLE001 — 모르는 꼴은 예전 길로
        return None
    finally:
        zf.close()


_XL_ERRORS = ('#NULL!', '#DIV/0!', '#VALUE!', '#REF!', '#NAME?', '#NUM!', '#N/A')


def _stream_rebuild(op, job, meta: dict, path: str) -> None:
    """모을 곳 장부를 쓰기 전용 통합문서로 path 에 다시 쓴다 — 머리 위 줄 · 머리(붙인 칸은 머리 끝 칸의 꾸밈으로) · 자료 줄(값 · 갈래 ·
    꾸밈 · 링크 그대로, 채운 빈칸은 글로) · 새 줄(꾸밈 없이 글로). 트위터는 created_at 내림차순(같은 값이면 있던 줄 먼저 — 예전
    _write_sorted 와 같은 차례)이고 구분 줄은 끝에, 나머지는 있던 줄 뒤에 새 줄. 칸 너비 · 틀 고정도 옮긴다."""
    from copy import copy
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.dimensions import ColumnDimension
    from openpyxl.worksheet.hyperlink import Hyperlink
    name = os.path.basename(job.dst)
    nwb = op.Workbook(write_only=True)
    nws = nwb.create_sheet(job.sheet)
    for a in meta['cols']:
        try:
            mn, mx = int(a.get('min', 0)), int(a.get('max', 0))
        except ValueError:
            continue
        if mn < 1 or mx < mn:
            continue
        kw = {'min': mn, 'max': mx}
        if a.get('width') is not None:
            kw['width'] = float(a['width'])
        for b in ('hidden', 'customWidth', 'bestFit'):
            if a.get(b) in ('1', 'true'):
                kw[b] = True
        nws.column_dimensions[get_column_letter(mn)] = ColumnDimension(nws, **kw)
    if meta['freeze']:
        nws.freeze_panes = meta['freeze']
    # ★ 시트 XML 을 모으는 임시 파일을 모을 곳 디스크의 숨은 이름으로(openpyxl 은 시스템 임시 폴더 — 15만 줄이면 수백 MB 를 내장
    #   디스크에 썼고, 멈추거나 죽으면 거기 남았다). 칸 너비 · 틀 고정을 단 뒤에 만든다(머리 부분을 이때 쓴다)
    from openpyxl.worksheet import _writer as wmod
    rows_tmp = path + ROWS_TMP
    _unlink_quiet(rows_tmp)
    nws._writer = wmod.WorksheetWriter(nws, out=rows_tmp)
    wmod.ALL_TEMP_FILES.append(rows_tmp)   # 저장이 끝나면 openpyxl 이 이 목록에서 빼며 지운다(cleanup)
    nws._writer.write_top()
    links = meta['links']
    styles = {}

    def style_of(rc):
        sid = getattr(rc, '_style_id', 0)
        if not sid:
            return None
        st = styles.get(sid)
        if st is None:
            tmpl = WriteOnlyCell(nws)
            tmpl.font, tmpl.fill, tmpl.border = copy(rc.font), copy(rc.fill), copy(rc.border)
            tmpl.alignment, tmpl.protection = copy(rc.alignment), copy(rc.protection)
            tmpl.number_format = rc.number_format
            st = styles[sid] = copy(tmpl._style)
        return st

    def link(cell, hl) -> None:
        # ★ cell.hyperlink = … 은 칸 자리(coordinate)를 바로 읽는다 — 쓰기 전용 칸은 줄에 붙일 때에야 자리가 정해진다(그때 ref 를 단다)
        cell._hyperlink = Hyperlink(ref='', target=hl[1], location=hl[2], display=hl[3], tooltip=hl[4])
        if cell.value is None:
            cell.value = hl[1] or hl[2]   # 통째로 연 판과 같게 — 빈 칸에 링크를 달면 주소를 값으로

    def as_text(v) -> bool:
        return isinstance(v, str) and (v.startswith('=') or v in _XL_ERRORS)

    def out_row(r, cells, fill=None, extra=None):
        """읽은 줄(ReadOnlyCell 들) → 쓸 줄. r: 원래 줄 번호(링크 · 채울 칸), fill: {칸: 글}, extra: [(칸, 글, 꾸밈)] (붙일 머리 칸)."""
        lk = links.get(r)
        lk = {x[0]: x for x in lk} if lk else None
        n = len(cells)
        if fill:
            n = max(n, max(fill) + 1)
        if extra:
            n = max(n, max(c for c, _v, _s in extra) + 1)
        if lk:
            n = max(n, max(lk) + 1)
        row = [None] * n
        for c, rc in enumerate(cells):
            v = rc.value
            dt = getattr(rc, 'data_type', 'n')
            st = style_of(rc)
            if fill and c in fill:
                v = fill[c]
                dt = 's' if isinstance(v, str) else 'n'   # 채운 값의 갈래 그대로(수는 수 — 검토 13회차)
            hl = lk.get(c) if lk else None
            if st is None and hl is None and not (dt == 'e' or (dt == 's' and as_text(v))):
                row[c] = v
                continue
            cell = WriteOnlyCell(nws, value=v)
            if v is not None and dt in ('s', 'e'):
                cell.data_type = dt   # ★ 값을 넣으면 '=…' 이 수식(f) · '#N/A' 가 오류(e)로 바뀐다 — 원래 갈래로
            if st is not None:
                cell._style = copy(st)
            if hl is not None:
                link(cell, hl)
            row[c] = cell
        for c in range(len(cells), n):
            v = fill.get(c) if fill else None
            hl = lk.get(c) if lk else None
            if v is None and hl is None:
                continue
            cell = WriteOnlyCell(nws, value=v)
            if isinstance(v, str):
                cell.data_type = 's'
            if hl is not None:
                link(cell, hl)
            row[c] = cell
        for c, v, st in extra or ():
            cell = WriteOnlyCell(nws, value=v)
            cell.data_type = 's'
            if st is not None:
                cell._style = copy(st)
            row[c] = cell
        while row and row[-1] is None:
            row.pop()
        return row

    def new_row(vals):
        n = max(vals) + 1 if vals else 0
        row = [None] * n
        for c, v in vals.items():
            if as_text(v):
                cell = WriteOnlyCell(nws, value=v)
                cell.data_type = 's'
                row[c] = cell
            else:
                row[c] = v
        return row

    def sort_key(v) -> str:
        return _cellstr(v)

    try:
        _stream_rows(op, job, nws, out_row, new_row, sort_key, style_of, name)
        _check('장부 저장하는 중 — %s' % name)
        nwb.save(path)
    except BaseException:
        try:   # 쓰던 것을 닫는다(닫지 않으면 openpyxl 이 버려진 쓰개를 정리하며 오류를 찍는다)
            if not nws.closed:
                nws.close()
        except Exception:   # noqa: BLE001
            pass
        _unlink_quiet(rows_tmp)
        if rows_tmp in wmod.ALL_TEMP_FILES:
            wmod.ALL_TEMP_FILES.remove(rows_tmp)
        raise


def _stream_rows(op, job, nws, out_row, new_row, sort_key, style_of, name: str) -> None:
    """_stream_rebuild 의 줄 흘리기 — 모을 곳을 읽기 전용으로 한 줄씩 읽어 nws 에 붙인다."""
    wt = load_ro(op, job.dst)
    try:
        ws = wt[job.sheet]
        seps, held = [], []
        news = job.new_rows
        if job.tw:
            # 새 줄은 created_at 내림차순(같은 값이면 받은 곳의 차례) — sorted(reverse=True) 는 같은 값의 차례를 지킨다
            news = sorted(news, key=lambda v: sort_key(v.get(job.ccol)), reverse=True)
        ni = 0
        written = 0
        for r, cells in _rows_ro(ws, values_only=False):
            if r % ROW_TICK == 0:
                _check('장부 쓰는 중 — %s %d/%d줄' % (name, r, job.nrows))
            if r < job.hrow:
                nws.append(out_row(r, cells))
                continue
            if r == job.hrow:
                extra = None
                if job.add:
                    lc = job.nlow0 - 1
                    st = style_of(cells[lc]) if 0 <= lc < len(cells) else None
                    extra = [(p, nm, st) for p, nm in job.add]
                nws.append(out_row(r, cells, extra=extra))
                continue
            if r > job.last:
                break   # 마지막 자료 줄 뒤의 빈 줄 — 예전처럼 새 줄 · 구분 줄이 그 자리에 온다
            vals = [c.value for c in cells]
            if _is_sep(vals):
                if job.tw:
                    seps.append(out_row(r, cells))
                else:
                    nws.append(out_row(r, cells))
                continue
            row = out_row(r, cells, fill=job.fills.get(r))
            if not job.tw:
                nws.append(row)
                continue
            key = sort_key(vals[job.ccol]) if job.ccol < len(vals) else ''
            if not job.ordered:
                held.append((key, row))
                continue
            while ni < len(news) and sort_key(news[ni].get(job.ccol)) > key:
                nws.append(new_row(news[ni]))
                ni += 1
                written += 1
            nws.append(row)
        if held:
            # 차례가 흐트러진 장부(손으로 고친 것) — 있던 줄만 모아 정렬한다(예전처럼 같은 값이면 있던 줄 먼저 · 새 줄은 그 뒤)
            _check('장부 정렬하는 중 — %s' % name)
            merged = [(k, 0, i, row) for i, (k, row) in enumerate(held)]
            merged += [(sort_key(v.get(job.ccol)), 1, i, v) for i, v in enumerate(news)]
            merged.sort(key=lambda x: (x[1], x[2]))
            merged.sort(key=lambda x: x[0], reverse=True)
            for _k, isnew, _i, x in merged:
                nws.append(new_row(x) if isnew else x)
            ni = len(news)
            del held, merged
        for v in news[ni:]:
            nws.append(new_row(v))
        for row in seps:
            nws.append(row)
    finally:
        wt.close()


# ── 시트 크기(<dimension>) ─────────────────────────────────────────────────────────────────────────────────────
# ★ 검토 10회차: openpyxl 쓰기 전용(흘려 쓰기)은 <dimension> 을 쓰지 않는다. QXlsx 는 그 줄이 없고 칸마다 r= 가 있으면 lastColumn()=0
#   (lastRow 만 맞다)으로 읽고, 트위터 수집기는 그 값(21 아래면 21)까지만 읽어 다시 쓴다 — 합친 뒤 첫 저장에 22~38칸(conversation_id …
#   quoted_author)이 모든 줄에서 지워졌다. 도우미가 쓰는 장부는 모두 시트마다 맞는 <dimension ref="A1:AL6"/> 을 단다.
_WS_PART = re.compile(r'^xl/worksheets/[^/]+\.xml$')
_DIM_ANY = re.compile(rb'<(?:[\w.-]+:)?dimension\b[^>]*?(?:/>|>.*?</(?:[\w.-]+:)?dimension\s*>)', re.S)
_DIM_REF = re.compile(rb'\bref\s*=\s*"([^"]*)"')
_SHEETDATA = re.compile(rb'<(?:[\w.-]+:)?sheetData\b')
_ROOT_WS = re.compile(rb'<(?:([\w.-]+):)?worksheet\b[^>]*>')
_SHEETPR = re.compile(rb'<(?:[\w.-]+:)?sheetPr\b(?:[^>]*?/>|.*?</(?:[\w.-]+:)?sheetPr\s*>)', re.S)
_CELL_ROW = re.compile(rb'<(?:[\w.-]+:)?(row|c)\b([^>]*)>')
_R_REF = re.compile(rb'(?:^|\s)r\s*=\s*"([A-Za-z]*)(\d*)"')


def _col_num(letters: bytes) -> int:
    n = 0
    for ch in letters.upper():
        n = n * 26 + (ch - 64)
    return n


def _col_letters(n: int) -> str:
    s = ''
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


_FAST_CELL_COL = re.compile(rb'<c r="([A-Z]{1,3})\d+"')
_FAST_ROW_CELLS = re.compile(rb'<row r="(\d+)"[^>]*(?<!/)>\s*<c[\s>/]')
_FAST_ROW_ANY = re.compile(rb'<row r="(\d+)"')


def _col_key(letters: bytes) -> tuple:
    return (len(letters), letters)


def _sheet_extent(zf, name: str):
    """시트 XML 을 바이트로 훑어 (적힌 <dimension> ref | None, 실제 칸의 범위 'A1:AL6' | 'A1'(칸 없음)). 칸에 r= 이 없으면 앞 칸 · 줄의 다음.
    ★ 빠른 길 — 접두 없는 꼬리표 · 칸마다 r= 이 맨 앞(openpyxl · QXlsx · 엑셀이 쓰는 꼴)이면 칸 글자 · 줄 번호만 C 로 모은다(6만 줄
      124MB 에 2.7초 → 1초 안팎). 한 조각이라도 그 꼴이 아니면 그 조각은 꼬리표마다 센다."""
    lo_r = lo_c = None
    hi_r = hi_c = 0
    cur_r = cur_c = 0
    dim = None
    head_done = False
    with zf.open(name) as f:
        carry, n = b'', 0
        while True:
            chunk = f.read(1 << 20)
            n += 1
            if n % 8 == 0:
                _check()
            if not chunk and not carry:
                break
            data = carry + chunk
            if chunk:
                lt, gt = data.rfind(b'<'), data.rfind(b'>')
                cut = lt if lt > gt else len(data)
            else:
                cut = len(data)
            if not head_done:
                m = _SHEETDATA.search(data, 0, cut)
                if m or not chunk:
                    hd = _DIM_ANY.search(data, 0, m.start() if m else cut)
                    if hd:
                        rm = _DIM_REF.search(hd.group(0))
                        dim = rm.group(1).decode('ascii', 'replace') if rm else ''
                    head_done = True
                elif len(data) > (8 << 20):
                    head_done = True   # 머리가 8MB 를 넘는 시트는 없다 — 크기 줄을 찾지 않는다
            seg = data[:cut]
            cols = _FAST_CELL_COL.findall(seg)
            n_cells = seg.count(b'<c ') + seg.count(b'<c>') + seg.count(b'<c/>')
            if n_cells == len(cols) and b':c ' not in seg and b':row ' not in seg:
                if cols:
                    letters = set(cols)
                    lo = _col_num(min(letters, key=_col_key))
                    hi = _col_num(max(letters, key=_col_key))
                    rows = [int(x) for x in _FAST_ROW_CELLS.findall(seg)]
                    # ★ 조각이 줄 꼬리표 없이 칸으로 시작하면 — 앞 조각의 끝 줄(<row r="N"> 이 앞 조각 끝에 붙고 칸만 넘어옴)의 칸이다.
                    #   그 줄 번호도 센다(검토 11회차: 1MB 경계가 마지막 줄의 꼬리표와 첫 칸 사이에 오면 그 줄을 빠뜨려 크기가 한 줄 짧았다)
                    fr = seg.find(b'<row ')
                    if cur_r and (fr < 0 or _FAST_CELL_COL.search(seg).start() < fr):
                        rows.append(cur_r)
                    if rows:
                        lo_r = min(rows) if lo_r is None else min(lo_r, min(rows))
                        hi_r = max(hi_r, max(rows))
                    lo_c = lo if lo_c is None else min(lo_c, lo)
                    hi_c = max(hi_c, hi)
                    lc = _FAST_CELL_COL.match(seg, seg.rfind(b'<c r="'))
                    if lc:
                        cur_c = _col_num(lc.group(1))
                allr = _FAST_ROW_ANY.findall(seg)
                if allr:
                    cur_r = int(allr[-1])
                    if not cols or seg.rfind(b'<row ') > seg.rfind(b'<c '):
                        cur_c = 0
            else:
                for m in _CELL_ROW.finditer(seg):
                    rr = _R_REF.search(m.group(2))
                    if m.group(1) == b'row':
                        cur_r = int(rr.group(2)) if rr and rr.group(2) else cur_r + 1
                        cur_c = 0
                        continue
                    if rr and rr.group(1):
                        cur_c = _col_num(rr.group(1))
                        if rr.group(2):
                            cur_r = int(rr.group(2))
                    else:
                        cur_c += 1
                    lo_r = cur_r if lo_r is None else min(lo_r, cur_r)
                    lo_c = cur_c if lo_c is None else min(lo_c, cur_c)
                    hi_r, hi_c = max(hi_r, cur_r), max(hi_c, cur_c)
            carry = data[cut:]
            if not chunk:
                break
    if lo_r is None:
        return dim, 'A1'
    a, b = '%s%d' % (_col_letters(lo_c), lo_r), '%s%d' % (_col_letters(hi_c), hi_r)
    return dim, a if a == b else '%s:%s' % (a, b)


def _dim_norm(ref) -> str:
    """'A1:A1' 과 'A1' 처럼 같은 범위를 같은 글로(대문자 · '$' 없이)."""
    if ref is None:
        return ''
    ref = ref.replace('$', '').strip().upper()
    a, _s, b = ref.partition(':')
    return a if not b or a == b else ref


def dimension_bad(path: str) -> str:
    """장부의 시트마다 <dimension> 이 있고 실제 칸의 범위와 같은가 — '' 이면 맞다(QXlsx · 수집기가 그 크기로 읽는다)."""
    import zipfile
    try:
        with zipfile.ZipFile(path) as zf:
            for name in zf.namelist():
                if not _WS_PART.match(name):
                    continue
                dim, real = _sheet_extent(zf, name)
                if dim is None:
                    return '시트의 크기(dimension)가 적혀 있지 않습니다(%s)' % os.path.basename(name)
                if _dim_norm(dim) != _dim_norm(real):
                    return '시트의 크기(dimension)가 실제와 다릅니다(%s: %s → %s)' % (os.path.basename(name), dim, real)
    except InterruptedError:
        raise
    except Exception as ex:   # noqa: BLE001
        return '시트의 크기를 읽지 못했습니다 (%s)' % type(ex).__name__
    return ''


def _with_dimension(head: bytes, ref: str) -> bytes:
    """시트 XML 의 머리(<sheetData> 앞)에 <dimension ref=…/> 을 스키마 자리에 — sheetPr 바로 뒤(없으면 worksheet 여는 꼬리표 뒤).
    있던 dimension 은 뺀다."""
    head = _DIM_ANY.sub(b'', head, count=1)
    root = _ROOT_WS.search(head)
    if root is None:
        raise ValueError('worksheet 꼬리표가 없습니다')
    pre = (root.group(1) + b':') if root.group(1) else b''
    tag = b'<' + pre + b'dimension ref="' + ref.encode('ascii') + b'"/>'
    pr = _SHEETPR.search(head, root.end())
    at = pr.end() if pr and not head[root.end():pr.start()].strip() else root.end()   # sheetPr 은 맨 앞 자식일 때만
    return head[:at] + tag + head[at:]


def fix_dimensions(path: str) -> bool:
    """path(xlsx)의 시트마다 실제 칸의 범위로 <dimension> 을 단다 — 이미 맞으면 그대로(False). 바꾸면 같은 폴더의 임시 파일
    (path + DIM_TMP)에 묶음 전체를 다시 쓰고(다른 부분은 바이트 · 압축 방식 그대로) 디스크에 내린 뒤 바꿔 끼운다(True).
    ★ 그 사이 끊겨도 path 는 앞의 것 그대로다 — 임시 파일은 이어 하기가 치운다."""
    import zipfile
    fixes = {}
    with zipfile.ZipFile(path) as zf:
        for name in zf.namelist():
            if _WS_PART.match(name):
                dim, real = _sheet_extent(zf, name)
                if dim is None or _dim_norm(dim) != _dim_norm(real):
                    fixes[name] = real
    if not fixes:
        return False
    tmp = path + DIM_TMP
    _unlink_quiet(tmp)
    try:
        with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, 'w') as zout:
            for info in zin.infolist():
                _check()
                zi = zipfile.ZipInfo(info.filename, info.date_time)
                zi.compress_type, zi.external_attr, zi.create_system = info.compress_type, info.external_attr, info.create_system
                big = info.file_size + 4096 >= zipfile.ZIP64_LIMIT
                with zin.open(info) as fi, zout.open(zi, 'w', force_zip64=big) as fo:
                    if info.filename in fixes:
                        head = b''
                        while True:
                            b = fi.read(1 << 16)
                            head += b
                            m = _SHEETDATA.search(head)
                            if m or not b:
                                break
                        cut = m.start() if m else len(head)
                        fo.write(_with_dimension(head[:cut], fixes[info.filename]))
                        fo.write(head[cut:])
                    while True:
                        b = fi.read(1 << 20)
                        if not b:
                            break
                        fo.write(b)
        _fsync(tmp)
        os.replace(tmp, path)
    except BaseException:
        _unlink_quiet(tmp)
        raise
    return True


def coverage(src: str, merged: str, want: dict, check: bool = False):
    """받은 곳 장부의 '값이 있는 모든 칸' 이 합친 장부에 담겼나 — 따로 다시 읽어 본다. 담기지 않은 까닭들([] 이면 모두 담김).
    · 표 시트: 머리 위 줄은 모을 곳의 머리 위 줄에 그대로 있어야 · 머리의 칸은 모을 곳 머리에 · 줄마다 같은 ID 의 줄이 있고 값이 있던
      칸마다 그 칸이 비어 있지 않아야 한다(같은 ID 면 모을 곳의 값이 이긴다 — 수집기도 같은 ID 를 같은 글로 보고 있던 줄을 둔다).
    · 다른 시트: 값이 있으면 모을 곳에 같은 이름의 시트가 있고 그 줄들을 모두 가져야 한다(시트는 옮겨 붙이지 않는다).
    ★ 옮기기는 이것이 [] 일 때만 받은 곳 장부를 휴지통으로 보낸다.
    ★ 합친 장부를 통째로 들지 않는다(검토 8회차) — 받은 곳 줄마다 '값이 있던 칸' 비트만 키 → 비트로 들고, 합친 장부는 한 줄씩 흘려
      그 키의 첫 줄만 본다(예전엔 합친 장부의 모든 시트를 줄 목록으로 들었다 — 15만 줄이면 GB 단위).
    check=True 면 같은 훑기에서 verify_xlsx 의 확인(머리 · 키 · 줄 수)도 한다 — (verify 까닭 | '', 까닭들). 합친 장부를 두 번 읽지 않게."""
    if check:
        state = {'keys': set(), 'n': 0, 'hdr': None}
        gaps = _coverage(src, merged, want, state)
        if state['hdr'] is None and want['sheet'] not in (state.get('sheets') or ()):
            return '다시 열지 못했습니다 (시트 없음)', gaps
        if state.get('error'):
            return state['error'], gaps
        if state['hdr'] != want['header']:
            return '머리가 달라졌습니다', gaps
        if not want['keys'] <= state['keys']:
            return 'ID %d개가 빠졌습니다' % len(want['keys'] - state['keys']), gaps
        if state['n'] < want['rows']:
            return '줄이 줄었습니다(%d < %d)' % (state['n'], want['rows']), gaps
        # ★ 시트(차트 시트 포함)와 줄의 높이 · 숨김 · 묶음도 그대로인가(검토 9회차 — 흘려 쓰기가 차트 시트 · 줄 꾸밈을 말없이 버렸다)
        if want.get('sheets') is not None and list(state.get('sheets') or ()) != list(want['sheets']):
            return '시트가 달라졌습니다(%s → %s)' % (', '.join(want['sheets']), ', '.join(state.get('sheets') or ())), gaps
        # ★ 시트 크기(<dimension>)가 적혀 있고 실제와 같은가 — openpyxl 은 없어도 읽지만 QXlsx(수집기)는 칸 수를 0 으로 본다(검토 10회차)
        dbad = dimension_bad(merged)
        if dbad:
            return dbad, gaps
        if want.get('dst') and want.get('spath'):
            a = _row_attr_counts(want['dst'], want['spath'])
            b = _row_attr_counts(merged, state.get('spath') or '')
            if a is None or b is None:
                return '줄의 높이 · 숨김을 다시 읽지 못했습니다', gaps
            if a != b:
                return '줄의 높이 · 숨김 · 묶음이 달라졌습니다', gaps
        return '', gaps
    return _coverage(src, merged, want, None)


def _coverage(src: str, merged: str, want: dict, state) -> list:
    op = _openpyxl()
    gaps = []
    name = os.path.basename(want.get('name') or src)
    try:
        wo = load_ro(op, src)
    except Exception as ex:
        return ['받은 곳 장부를 다시 읽지 못했습니다 (%s)' % type(ex).__name__]
    try:
        with open(merged, 'rb') as f:
            wt = load_ro(op, f)
            try:
                hrow = want['hrow']
                tws = wt[want['sheet']] if want['sheet'] in wt.sheetnames else None
                tpre, thdr = set(), []
                if state is not None:
                    state['sheets'] = list(wt.sheetnames)
                    state['spath'] = getattr(tws, '_worksheet_path', '') if tws is not None else ''
                if tws is not None:
                    for r, row in _rows_ro(tws):
                        if r >= hrow:
                            thdr = [h.lower() for h in _norm_row(row)]
                            if state is not None:
                                hv = [_cellstr(v).strip().lower() for v in row]
                                while hv and not hv[-1]:
                                    hv.pop()
                                state['hdr'] = hv
                            break
                        tpre.add(_norm_row(row))
                to = find_table(wo)
                if not to:
                    _verify_pass(tws, want, state)
                    return ['받은 곳 장부에서 ID 칸을 찾지 못했습니다']
                so, hrow_o, hdr_o, kcols_o, _spec = to
                dup = _dup_names(hdr_o) or _dup_names(thdr)
                if dup:   # 같은 이름의 칸 — 아래의 '그 이름의 첫 칸' 보기로는 덮인 값을 찾지 못한다
                    _verify_pass(tws, want, state)
                    return [DUP_HDR % ', '.join(dup[:4])]
                tcol = {}
                for j, h in enumerate(hdr_o):
                    hl = h.strip().lower()
                    if hl and hl in thdr:
                        tcol[j] = thdr.index(hl)
                need = {}   # 키 → 값이 있던 칸(받은 곳 칸 번호) 비트 — 같은 키의 줄이 여럿이면 줄마다(목록)
                longs = {}  # 키 → [(받은 곳 칸, 글 길이)] — 32,767자를 넘는 칸은 길이까지 견준다(잘림 — 검토 9회차)
                # ★ differ(NEWER_WINS — 새 값이 이기는 수집기의 장부): 키 → [(받은 곳 칸, 값)] — 같은 ID 의 줄에 모을 곳과 다른 값이 있으면
                #   담기지 않은 것으로(검토 13회차). 그 장부에서만 값을 든다(다른 장부는 예전처럼 비트만)
                differ = bool(want.get('differ'))
                svals = {}
                miss_rows = miss_cells = nokey = miss_long = diff_cells = 0
                miss_cols = set()
                for i, row in enumerate(so.iter_rows(values_only=True), 1):
                    if i % ROW_TICK == 0:
                        _check('담겼나 보는 중 — %s %d줄' % (name, i))
                    nr = _norm_row(row)
                    if not nr:
                        continue
                    if i < hrow_o:
                        if nr not in tpre:
                            miss_rows += 1
                        continue
                    if i == hrow_o:
                        for h in nr:
                            if h and h.lower() not in thdr:
                                miss_cols.add(h)
                        continue
                    if _is_sep(row):
                        continue
                    k = _key(row, kcols_o)
                    if not k:
                        nokey += 1
                        continue
                    m = 0
                    for j, v in enumerate(nr):
                        if not v:
                            continue
                        if len(v) > XL_MAX:
                            longs.setdefault(k, []).append((j, len(v)))
                        h = hdr_o[j].strip().lower() if j < len(hdr_o) else ''
                        if not h:
                            miss_cells += 1
                            continue
                        if j not in tcol:
                            miss_cols.add(hdr_o[j].strip())
                            continue
                        m |= 1 << j
                        if differ:
                            svals.setdefault(k, []).append((j, v))
                    old = need.get(k)
                    if old is None:
                        need[k] = m
                    elif isinstance(old, list):
                        old.append(m)
                    else:
                        need[k] = [old, m]
                kc = want['kcols']
                seen = set()
                vkeys = state['keys'] if state is not None else None
                if tws is not None and (need or state is not None):
                    for r, row in _rows_ro(tws):
                        if r % ROW_TICK == 0:
                            _check('담겼나 보는 중 — %s %d줄' % (name, r))
                        if r <= hrow or _is_sep(row):
                            continue
                        k = _key(row, kc)
                        if vkeys is not None and k and k not in vkeys:
                            vkeys.add(k)
                            state['n'] += 1
                        if not k or k in seen or k not in need:
                            continue
                        seen.add(k)
                        tr = _norm_row(row)
                        for j, ln in longs.get(k, ()):
                            c = tcol.get(j)
                            if c is None or c >= len(tr) or len(tr[c]) < ln:
                                miss_long += 1
                        for j, v in svals.get(k, ()):
                            c = tcol[j]
                            if c < len(tr) and tr[c] and tr[c] != v:
                                diff_cells += 1
                        ms = need[k]
                        for m in (ms if isinstance(ms, list) else (ms,)):
                            j = 0
                            while m:
                                if m & 1:
                                    c = tcol[j]
                                    if c >= len(tr) or not tr[c]:
                                        miss_cells += 1
                                m >>= 1
                                j += 1
                for k, ms in need.items():
                    if k not in seen:
                        miss_rows += len(ms) if isinstance(ms, list) else 1
                if miss_cols:
                    gaps.append('모을 곳 장부에 없는 칸 — %s' % ', '.join(sorted(miss_cols)[:8]))
                if nokey:
                    gaps.append('ID 가 빈 줄 %d개' % nokey)
                if miss_rows:
                    gaps.append('담기지 않은 줄 %d개' % miss_rows)
                if miss_cells:
                    gaps.append('담기지 않은 칸 %d개' % miss_cells)
                if miss_long:
                    gaps.append('엑셀 한도(32,767자)를 넘는 글이 다 담기지 않은(잘린) 칸 %d개' % miss_long)
                if diff_cells:
                    gaps.append(DIFFER % diff_cells)
                for ws in wo.worksheets:
                    if ws.title == so.title:
                        continue
                    rows = [r for r in (_norm_row(x) for x in ws.iter_rows(values_only=True)) if r]
                    if not rows:
                        continue
                    if ws.title not in wt.sheetnames:
                        gaps.append("다른 시트 '%s' 의 줄 %d개" % (ws.title, len(rows)))
                        continue
                    left = set(rows)
                    for r, row in _rows_ro(wt[ws.title]):
                        if r % ROW_TICK == 0:
                            _check()
                        left.discard(_norm_row(row))
                        if not left:
                            break
                    if left:
                        gaps.append("다른 시트 '%s' 의 줄 %d개" % (ws.title, sum(1 for r in rows if r in left)))
            finally:
                wt.close()
    except InterruptedError:
        raise
    except Exception as ex:
        if state is not None:
            state['error'] = '다시 열지 못했습니다 (%s)' % type(ex).__name__
        return ['담겼는지 확인하지 못했습니다 (%s)' % type(ex).__name__]
    finally:
        wo.close()
    return gaps


DIFFER = ('같은 ID 의 줄에 모을 곳과 다른 값이 있는 칸 %d개 — 이 수집기는 새 값을 두지만 어느 장부가 새 것인지 몰라 모을 곳 값을 두고, '
          '받은 곳 장부는 그대로 둡니다')


def _verify_pass(tws, want: dict, state) -> None:
    """coverage(check=True) 가 일찍 끝날 때 — verify 의 키 · 줄 수만 따로 센다."""
    if state is None or tws is None:
        return
    for r, row in _rows_ro(tws):
        if r % ROW_TICK == 0:
            _check()
        if r <= want['hrow'] or _is_sep(row):
            continue
        k = _key(row, want['kcols'])
        if k and k not in state['keys']:
            state['keys'].add(k)
            state['n'] += 1


def _write_sorted(ws, hrow: int, last: int, ncol: int, ccol: int, new_rows: list) -> None:
    """트위터 장부(예전 길 — 통째로 연 통합문서) — 수집기(saveExcelStreaming)처럼 created_at 내림차순으로 줄을 다시 놓는다.
    칸의 값 · 꾸밈 · 링크를 함께 옮긴다."""
    from copy import copy
    data, seps = [], []
    rdims = {}   # ★ 줄의 높이 · 숨김 · 묶음도 그 줄과 함께 옮긴다(검토 9회차 — 자리에 남아 다른 글에 붙었다)
    for r in range(hrow + 1, last + 1):
        cells = []
        for c in range(1, ncol + 1):
            cell = ws.cell(row=r, column=c)
            hl = cell.hyperlink.target if cell.hyperlink is not None else None
            cells.append((cell.value, cell.data_type, copy(cell._style), hl))
        row_vals = [x[0] for x in cells]
        if r in ws.row_dimensions:
            rdims[id(cells)] = ws.row_dimensions.pop(r)
        (seps if _is_sep(row_vals) else data).append(cells)
    from openpyxl.styles.cell_style import StyleArray
    for vals in new_rows:
        # 글만 's'(수식 · 오류로 바뀌지 않게) — 수 · 날짜는 openpyxl 이 값으로 정한 갈래 그대로(검토 13회차)
        data.append([(vals.get(c), 's' if isinstance(vals.get(c), str) else None, StyleArray(), None) for c in range(ncol)])   # 새 줄은 꾸밈 없이(자리를 내준 줄의 꾸밈이 남지 않게)
    data.sort(key=lambda cells: _cellstr(cells[ccol][0]) if ccol < len(cells) else '', reverse=True)
    for i, cells in enumerate(data + seps, hrow + 1):
        rd = rdims.get(id(cells))
        if rd is not None:
            rd.index = i
            ws.row_dimensions[i] = rd
        for c, (v, dt, style, hl) in enumerate(cells, 1):
            cell = ws.cell(row=i, column=c)
            cell.hyperlink = hl or None    # 링크를 먼저 — 링크를 달면 빈 칸에 주소를 값으로 넣는다
            cell.value = v
            if v is not None and dt:
                cell.data_type = dt        # ★ 값을 넣으면 '=…' 이 수식(f)으로 바뀐다 — 원래 갈래로 되돌린다
            cell._style = copy(style)


def verify_xlsx(path: str, want: dict) -> str:
    """저장한 것을 다시 열어 본다 — 머리가 같고 · 키가 모두 있고 · 줄이 줄지 않았나. '' 이면 맞다(한 줄씩 흘려 읽는다)."""
    op = _openpyxl()
    name = os.path.basename(want.get('name') or path)
    try:
        with open(path, 'rb') as f:
            wb = load_ro(op, f)
            try:
                ws = wb[want['sheet']]
                rows = ws.iter_rows(min_row=1, values_only=True)
                keys, n = set(), 0
                for r, row in enumerate(rows, 1):
                    if r % ROW_TICK == 0:
                        _check('저장한 장부 확인하는 중 — %s %d줄' % (name, r))
                    if r < want['hrow']:
                        continue
                    if r == want['hrow']:
                        hdr = [_cellstr(v).strip().lower() for v in row]
                        while hdr and not hdr[-1]:
                            hdr.pop()
                        if hdr != want['header']:
                            return '머리가 달라졌습니다'
                        continue
                    if _is_sep(row):
                        continue
                    k = _key(row, want['kcols'])
                    if k and k not in keys:
                        keys.add(k)
                        n += 1
            finally:
                wb.close()
    except InterruptedError:
        raise
    except Exception as ex:
        return '다시 열지 못했습니다 (%s)' % type(ex).__name__
    if not want['keys'] <= keys:
        return 'ID %d개가 빠졌습니다' % len(want['keys'] - keys)
    if n < want['rows']:
        return '줄이 줄었습니다(%d < %d)' % (n, want['rows'])
    return dimension_bad(path)   # ★ 시트 크기(<dimension>)도 — 검토 10회차


# ── 숨은 장부 합치기 ─────────────────────────────────────────────────────────────────────────────────────────────
def union_content(cls: str, src: str, dst: str):
    """(합친 바이트 | None(바뀐 것 없음), 까닭 | '') — 까닭이 있으면 합치지 못한 것(모을 곳 것을 그대로 둔다)."""
    if cls == 'union_lines':
        with open(dst, 'rb') as f:
            t = f.read().decode('utf-8', 'surrogateescape')
        with open(src, 'rb') as f:
            s = f.read().decode('utf-8', 'surrogateescape')
        # .yt_postprocessed.txt 는 '파일\t크기:시각' — 같은 파일이면 모을 곳의 줄을 둔다. 나머지는 줄 그대로
        keyf = (lambda ln: ln.split('\t', 1)[0]) if os.path.basename(dst) == '.yt_postprocessed.txt' else (lambda ln: ln)
        have = {keyf(ln.strip()) for ln in t.splitlines() if ln.strip()}
        add = []
        for ln in s.splitlines():
            ln = ln.strip()
            if ln and keyf(ln) not in have:
                have.add(keyf(ln))
                add.append(ln)
        if not add:
            return None, ''
        out = t + ('' if not t or t.endswith('\n') else '\n') + '\n'.join(add) + '\n'
        return out.encode('utf-8', 'surrogateescape'), ''
    try:
        with open(dst, encoding='utf-8') as f:
            a = json.load(f)
        with open(src, encoding='utf-8') as f:
            b = json.load(f)
    except (OSError, ValueError) as ex:
        return None, '읽지 못했습니다 (%s)' % type(ex).__name__
    changed = False
    if isinstance(a, dict) and isinstance(b, dict):
        for k, v in b.items():
            if k not in a:       # ★ 같은 ID 면 모을 곳의 기록(시도 횟수 등)을 둔다
                a[k] = v
                changed = True
    elif isinstance(a, list) and isinstance(b, list):
        seen = {json.dumps(x, sort_keys=True, ensure_ascii=False) for x in a}
        for x in b:
            k = json.dumps(x, sort_keys=True, ensure_ascii=False)
            if k not in seen:
                seen.add(k)
                a.append(x)
                changed = True
    else:
        return None, '꼴이 달라 합치지 못했습니다'
    if not changed:
        return None, ''
    return json.dumps(a, ensure_ascii=False).encode('utf-8'), ''


def union_covers(cls: str, src: str, dst: str) -> bool:
    """dst 가 src 의 모든 항목을 가졌나(합친 뒤 다시 읽어 본다) — 줄 장부는 줄(.yt_postprocessed 는 파일 이름)마다, JSON 은 dict 면
    키(ID — 같은 ID 면 모을 곳의 기록이 이긴다), list 면 항목마다. ★ 옮기기는 이것이 참일 때만 받은 곳의 숨은 장부를 휴지통으로."""
    try:
        if cls == 'union_lines':
            with open(dst, 'rb') as f:
                t = f.read().decode('utf-8', 'surrogateescape')
            with open(src, 'rb') as f:
                s = f.read().decode('utf-8', 'surrogateescape')
            keyf = (lambda ln: ln.split('\t', 1)[0]) if os.path.basename(dst) == '.yt_postprocessed.txt' else (lambda ln: ln)
            have = {keyf(ln.strip()) for ln in t.splitlines() if ln.strip()}
            return all(keyf(ln.strip()) in have for ln in s.splitlines() if ln.strip())
        with open(dst, encoding='utf-8') as f:
            a = json.load(f)
        with open(src, encoding='utf-8') as f:
            b = json.load(f)
    except (OSError, ValueError):
        return False
    if isinstance(a, dict) and isinstance(b, dict):
        return all(k in a for k in b)
    if isinstance(a, list) and isinstance(b, list):
        seen = {json.dumps(x, sort_keys=True, ensure_ascii=False) for x in a}
        return all(json.dumps(x, sort_keys=True, ensure_ascii=False) in seen for x in b)
    return a == b


# ── 기록(journal) ────────────────────────────────────────────────────────────────────────────────────────────────
class Journal:
    """<모을 곳>/.hanishiki_consolidate/<runId>.jsonl — 줄마다 {seq, op, src, dst, size, hash, state: start|done|void}.
    ★ 줄마다 flush(프로세스가 죽어도 남는다), fsync 는 64줄 · 2초마다(전원이 나가도 대부분 남는다 — 줄마다 fsync 는 NAS 에서 느렸다)."""

    def __init__(self, path: str):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.path = path
        self.f = open(path, 'a', encoding='utf-8')
        self.n, self.t, self.seq = 0, time.time(), 0
        self.real = 0       # 되돌릴 일(파일 · 장부)
        self.made = 0       # 만든 폴더 · 잠금 파일

    def put(self, **rec) -> None:
        rec.setdefault('t', round(time.time(), 3))
        self.f.write(json.dumps(rec, ensure_ascii=False) + '\n')
        self.f.flush()
        self.n += 1
        if self.n >= 64 or time.time() - self.t >= 2.0:
            self.sync()

    def sync(self) -> None:
        try:
            os.fsync(self.f.fileno())
        except OSError:
            pass
        self.n, self.t = 0, time.time()

    def start(self, op: str, **kw) -> int:
        self.seq += 1
        self.put(seq=self.seq, op=op, state='start', **kw)
        return self.seq

    def done(self, seq: int, **kw) -> None:
        self.put(seq=seq, state='done', **kw)
        self.real += 1

    def void(self, seq: int, **kw) -> None:
        self.put(seq=seq, state='void', **kw)

    def once(self, op: str, **kw) -> None:
        self.seq += 1
        self.put(seq=self.seq, op=op, state='done', **kw)
        self.made += 1

    def close(self) -> None:
        try:
            self.sync()
            self.f.close()
        except (OSError, ValueError):
            pass


def read_journal(path: str):
    """(머리 기록들(run · undo), seq → 합친 기록). 끝의 반쪽 줄(죽은 판)은 버린다."""
    metas, ents = [], {}
    try:
        with open(path, encoding='utf-8') as f:
            for ln in f:
                try:
                    rec = json.loads(ln)
                except ValueError:
                    continue
                if 'seq' not in rec:
                    metas.append(rec)
                    continue
                e = ents.setdefault(rec['seq'], {})
                for k, v in rec.items():
                    if k == 't' and 't' in e:
                        continue
                    e[k] = v
    except OSError:
        pass
    return metas, ents


def journals(target: str) -> list:
    """모을 곳의 기록들 — 새것부터(runId 가 시각으로 시작한다)."""
    d = os.path.join(target, WORK_DIR)
    try:
        names = [n for n in os.listdir(d) if n.endswith('.jsonl') and not n.startswith('.')]
    except OSError:
        return []
    def started(n: str) -> tuple:
        # ★ runId 는 '초 + 아무 수' — 같은 초에 두 판이면 이름 차례가 시작 차례가 아니다. 첫 줄의 시각(t)으로 가른다
        t = 0.0
        try:
            with open(os.path.join(d, n), encoding='utf-8') as f:
                t = float(json.loads(f.readline() or '{}').get('t') or 0)
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        return n[:15], t, n
    return [os.path.join(d, n) for n in sorted(names, key=started, reverse=True)]


def new_run_id() -> str:
    # ★ 시각 + 아무 수 — 같은 초에 두 번 돌리면(다시 돌림) 같은 이름이 되어 앞 판의 기록에 이어 쓰고, 빈 판을 치우며 함께 지웠다
    return time.strftime('%Y%m%d_%H%M%S') + '_' + os.urandom(3).hex()


RUN_ID_OK = re.compile(r'^[A-Za-z0-9_\-]{1,64}$')


# ── 설정 ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def norm_cfg(cfg: dict) -> dict:
    srcs = []
    for s in cfg.get('sources') or []:
        if isinstance(s, str):
            s = {'path': s}
        if not isinstance(s, dict):
            continue
        p = os.path.expanduser(str(s.get('path') or '').strip())
        if not p:
            continue
        p = os.path.abspath(p)
        label = str(s.get('label') or '').strip() or os.path.basename(p.rstrip('/')) or p
        srcs.append({'path': p, 'label': label})
    target = os.path.expanduser(str(cfg.get('target') or '').strip())
    # ★ '모든 플랫폼' 은 칸이 아예 없을 때(손으로 부를 때)만 — 앱이 보낸 빈 목록은 '아무것도 고르지 않음' 이다(검토 2026-12-11:
    #   체크를 모두 끄면 모든 플랫폼을 옮겼다). 빈 목록 · 모르는 이름뿐이면 platforms=[] 로 두고 plan · run 이 거절한다.
    raw_plats = cfg.get('platforms')
    plats = []
    if raw_plats is None:
        plats = list(CANON)
    else:
        for p in (raw_plats if isinstance(raw_plats, (list, tuple)) else [raw_plats]):
            c = ALIASES.get(str(p).strip().lower())
            if c and c not in plats:
                plats.append(c)
    return {'sources': srcs, 'target': os.path.abspath(target) if target else '', 'platforms': plats,
            'mode': 'move' if cfg.get('mode') == 'move' else 'copy'}


# ── 미리 보기(plan) ───────────────────────────────────────────────────────────────────────────────────────────────
KINDS = ('new', 'same', 'conflict', 'xlsx', 'state', 'skipped')


class Plan:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.target = cfg['target']
        self.mode = cfg['mode']
        self.ok, self.why = True, ''
        self.stopped = False         # 미리 살피는 중에 멈췄다(중지) — 판의 숫자가 아니다(검토 9회차)
        self.ops: list = []
        self.stats: dict = {}
        self.totals = dict({k: 0 for k in KINDS}, files=0, bytes=0, copy_bytes=0)
        self.flags = {'dead': [], 'overlap': [], 'unknown': [], 'denied': [], 'links': 0, 'target_alias': [], 'errors': [],
                      'nested': []}
        self.conflicts: list = []
        self.kept: list = []
        self.need = 0
        self.free = 0
        self.tdev = None
        self.ci = False              # 모을 곳의 디스크가 큰/작은 글자를 가리지 않나(build 가 한 번 잰다)
        self.dirs = DirCache()
        self.planned: dict = {}     # 맞춘 경로(pkey) → (받은 곳 경로, stat) — 이번에 둘 것
        self.hc: dict = {}          # 경로 → (크기, 시각, inode, 지문)
        self.alive: list = []
        self.walked: list = []       # 실제로 걸은 받은 곳(살아 있고 읽힌 곳) — '저장 경로 바꾸기' 는 이것만(검토 6회차)
        self.last_emit = 0.0
        self.tchecked: set = set()   # 링크 · 겹침을 본 모을 곳 안의 폴더
        self.same_noop = 0           # 같은 바이트라 할 일이 없는 파일(복사) — 실행의 'same' 에 그대로 센다(옮기기는 실행 때 확인하며 센다)
        self.dirmap: dict = {}       # 걸은 받은 곳 폴더 → 모을 곳의 같은 자리(폴더의 확장 속성을 옮기고 · 비운 폴더를 지울 때 견준다 — 검토 9회차)

    # 지문(같은 파일을 두 번 재지 않게)
    def hash(self, path: str, st=None) -> str:
        st = st or os.lstat(path)
        c = self.hc.get(path)
        if c and c[:3] == (st.st_size, st.st_mtime_ns, st.st_ino):
            return c[3]
        h = sha256_of(path)
        self.hc[path] = (st.st_size, st.st_mtime_ns, st.st_ino, h)
        return h

    def pkey(self, path: str) -> str:
        """이번에 둘 자리의 열쇠 — NFC, 큰/작은 글자를 가리지 않는 모을 곳이면 작은 글자로(같은 자리)."""
        k = _nfc(path)
        return k.lower() if self.ci else k

    def where(self, path: str):
        """(None | 'planned' | 'disk', 실제 경로 또는 계획 기록)."""
        k = self.pkey(path)
        if k in self.planned:
            return 'planned', self.planned[k]
        d, n = os.path.split(path)
        real = self.dirs.get(d, n)
        if real:
            return 'disk', os.path.join(d, real)
        if os.path.lexists(path):
            return 'disk', path
        return None, None

    def identical(self, w, ref, size: int, src: str, st) -> bool:
        try:
            if w == 'planned':
                ps, pst = ref
                return pst.st_size == size and self.hash(ps, pst) == self.hash(src, st)
            dst = os.lstat(ref)
            return stat.S_ISREG(dst.st_mode) and dst.st_size == size and self.hash(ref, dst) == self.hash(src, st)
        except OSError:
            return False

    def count(self, plat: str, acc: str, kind: str, size: int = 0) -> None:
        p = self.stats.setdefault(plat, {'totals': dict({k: 0 for k in KINDS}, bytes=0), 'accounts': {}})
        a = p['accounts'].setdefault(acc, dict({k: 0 for k in KINDS}, bytes=0))
        for t in (p['totals'], a, self.totals):
            t[kind] += 1
        if kind != 'skipped':
            self.totals['files'] += 1

    def add_place(self, op: dict, dst: str, st) -> None:
        op['act'], op['dst'] = 'place', dst
        self.planned[self.pkey(dst)] = (op['src'], st)
        self.ops.append(op)
        self.totals['bytes'] += st.st_size
        p = self.stats[op['plat']]
        p['totals']['bytes'] += st.st_size
        p['accounts'][op['acc']]['bytes'] += st.st_size
        if st.st_dev != self.tdev:
            self.need += st.st_size
            self.totals['copy_bytes'] += st.st_size

    def classify(self, src: dict, plat: str, acc: str, path: str, st, cls: str, dst: str) -> None:
        op = {'src': path, 'size': st.st_size, 'plat': plat, 'acc': acc, 'label': src['label'], 'cls': cls, 'base': dst}
        move = self.mode == 'move'
        w, ref = self.where(dst)
        if cls == 'keep':
            self.count(plat, acc, 'state')
            if move:
                # 받은 곳의 걸음 표시 — 가져오지 않는다. 모을 곳에 없으면 받은 곳 쪽은 휴지통으로(빈 폴더가 남게 — 표시는 그 폴더의
                #   사정이라 모을 곳에선 뜻이 없다). ★ 모을 곳에 같은 이름이 있으면: 같은 바이트면 같음, 다르면 받은 곳에 그대로 둔다
                #   (합치지 않은 다른 표시를 휴지통으로 보내지 않는다 — 검토 2026-12-11)
                if w is None:
                    self.ops.append(dict(op, act='keep', kind='state'))
                elif self.identical(w, ref, st.st_size, path, st):
                    self.ops.append(dict(op, act='same', kind='state', dst=ref if w == 'disk' else dst))
                else:
                    self.ops.append(dict(op, act='keep_src', kind='state', dst=ref if w == 'disk' else dst,
                                         why='모을 곳의 표시와 달라'))
            return
        if cls in ('union_json', 'union_lines', 'hidden'):
            op['kind'] = 'state'
            self.count(plat, acc, 'state')
            if w is None:
                self.add_place(op, dst, st)
            elif self.identical(w, ref, st.st_size, path, st):
                # ★ 같은 바이트 — 옮기기면 같음으로(실행 때 다시 견주고 휴지통으로)
                if move:
                    self.ops.append(dict(op, act='same', dst=ref if w == 'disk' else dst))
            elif cls == 'hidden':
                # ★ 다른 내용의 숨은 파일 — 합칠 줄 모른다. 덮지도 휴지통으로 보내지도 않고 받은 곳에 둔다(옮기기면 알린다)
                if move:
                    self.ops.append(dict(op, act='keep_src', dst=ref if w == 'disk' else dst, why='모을 곳의 숨은 파일과 내용이 달라'))
            else:
                self.ops.append(dict(op, act='union', dst=ref if w == 'disk' else dst))
            return
        if w is None:
            op['kind'] = 'new'
            self.count(plat, acc, 'new')
            self.add_place(op, dst, st)
            return
        if self.identical(w, ref, st.st_size, path, st):
            self.count(plat, acc, 'same')
            if move:
                self.ops.append(dict(op, act='same', kind='same', dst=ref if w == 'disk' else dst))
            else:
                self.same_noop += 1
            return
        if cls == 'xlsx' and plat == 'bluesky' and (is_bs_snapshot(path) or is_bs_snapshot(ref if w == 'disk' else ref[0])):
            cls = 'file'   # 블루스카이의 '그때의 명단'(uri 칸 없음) — 줄로 섞지 않고 보통 파일처럼(아래 'name (2)')
        if cls == 'xlsx':
            op.update(act='merge', kind='xlsx', dst=ref if w == 'disk' else dst)
            self.count(plat, acc, 'xlsx')
            why = xlsx_check(path, ref if w == 'disk' else ref[0])
            if why:
                orig = op['dst']
                op['keep_as'], op['why'] = from_name(orig, src['label']), why
                self.kept.append({'src': path, 'dst': orig, 'kept_as': op['keep_as'], 'why': why})
                self.add_place(op, op['keep_as'], st)   # act='place' — run_op 이 keep_as 자리에 둔다
                op['dst'] = orig
            else:
                self.ops.append(op)
                self.need += st.st_size + (os.lstat(ref).st_size if w == 'disk' else ref[1].st_size)
            return
        k = 2
        while True:
            cand = numbered_path(dst, k)
            w2, ref2 = self.where(cand)
            if w2 is None:
                op['kind'] = 'conflict'
                self.count(plat, acc, 'conflict')
                self.conflicts.append({'src': path, 'dst': cand, 'base': dst})
                self.add_place(op, cand, st)
                return
            if self.identical(w2, ref2, st.st_size, path, st):
                self.count(plat, acc, 'same')
                if move:
                    self.ops.append(dict(op, act='same', kind='same', dst=ref2 if w2 == 'disk' else cand))
                else:
                    self.same_noop += 1
                return
            k += 1

    def walk(self, src: dict, plat: str, top: str) -> None:
        tplat = self.dirs.resolve(self.target, plat)
        tdirs = {top: tplat}
        self.check_tdir(tplat, True)
        errs = self.flags['errors']

        def onerror(e):
            errs.append('%s — %s' % (getattr(e, 'filename', '?'), e.strerror or e))

        for dirpath, dirnames, filenames in os.walk(top, onerror=onerror):   # followlinks=False — 링크 폴더는 들어가지 않는다
            if STOP.is_set():
                self.stopped = True
                self.refuse(PLAN_STOPPED)
                return
            now = time.time()
            if now - self.last_emit >= 0.5:   # 큰 보관함은 훑기만 몇 분 — 살아 있음을 알린다
                self.last_emit = now
                emit('progress', phase='plan', files_done=self.totals['files'] + self.totals['skipped'], files_total=0,
                     bytes_done=0, bytes_total=self.totals['bytes'])
            rel = os.path.relpath(dirpath, top)
            parts = [] if rel == '.' else rel.split(os.sep)
            tdir = tdirs[dirpath]
            self.dirmap[dirpath] = tdir
            keep = []
            for d in sorted(dirnames):
                full = os.path.join(dirpath, d)
                acc = parts[0] if parts else d
                if os.path.islink(full):
                    self.flags['links'] += 1
                    self.count(plat, acc, 'skipped')
                    continue
                if d.startswith('.'):   # 수집기의 임시 폴더(.abiwa_tmp · .tmp_profiles) · 우리 기록 폴더
                    self.count(plat, acc, 'skipped')
                    continue
                keep.append(d)
                tdirs[full] = self.dirs.resolve(tdir, d)
                self.check_tdir(tdirs[full], not parts)   # 계정 폴더(플랫폼 바로 아래)는 겹침까지, 더 깊은 곳은 링크만
            dirnames[:] = keep
            acc = parts[0] if parts else ''
            for fn in sorted(filenames):
                p = os.path.join(dirpath, fn)
                try:
                    st = os.lstat(p)
                except OSError as ex:
                    errs.append('%s — %s' % (p, ex.strerror))
                    continue
                if not stat.S_ISREG(st.st_mode):   # 링크 · FIFO · 장치 — 밖의 파일을 끌어오거나 멈춘다
                    if stat.S_ISLNK(st.st_mode):
                        self.flags['links'] += 1
                    self.count(plat, acc, 'skipped')
                    continue
                cls = name_class(fn)
                if cls == 'xlsx' and not is_ledger(plat, parts, fn):
                    cls = 'file'   # 장부가 아닌 엑셀(첨부 등) — 줄로 섞지 않고 보통 파일처럼(같음 · 'name (2).xlsx')
                if cls == 'skip':
                    self.count(plat, acc, 'skipped')
                    continue
                try:
                    self.classify(src, plat, acc, p, st, cls, self.dirs.resolve(tdir, fn))
                except OSError as ex:
                    errs.append('%s — %s' % (p, ex.strerror or ex))

    def check_tdir(self, tdir: str, deep: bool) -> None:
        """모을 곳 안의 폴더(플랫폼 · 계정 · 그 아래 · 옛 이름 폴더) — 링크이면, 또는 받은 곳과 겹치면(deep 일 때 — inode 로 양쪽) 깃발.
        ★ 링크가 없으면 그 아래는 모을 곳 안이라 맨 위의 겹침 검사가 덮는다. 그래서 깊은 곳은 링크만 본다(빠르게)."""
        if tdir in self.tchecked:
            return
        self.tchecked.add(tdir)
        if not os.path.lexists(tdir):
            return
        bad = ''
        if os.path.islink(tdir):
            bad = os.path.realpath(tdir)
        elif deep or os.path.realpath(tdir) != os.path.join(os.path.realpath(os.path.dirname(tdir)), os.path.basename(tdir)):
            for s in self.alive:
                if org.overlap(s['path'], tdir):
                    bad = s['path']
                    break
        if bad and len(self.flags['overlap']) < 50:
            self.flags['overlap'].append({'a': tdir, 'b': bad, 'why': OVERLAP_LINK})

    def refuse(self, why: str) -> None:
        if self.ok:
            self.ok, self.why = False, why

    def build(self) -> 'Plan':
        org._ROOT_STATE.clear()   # ★ 디스크는 그 사이 빠지거나 붙는다 — 부를 때마다 새로 잰다
        t = self.target
        if not t:
            self.refuse('모을 곳이 비어 있습니다')
            return self
        if not self.cfg['platforms']:
            self.refuse(NO_PLATFORM)
            return self
        if os.path.isdir(t):
            ok, why = org.root_state(t)
        elif os.path.lexists(t):
            ok, why = False, '모을 곳이 폴더가 아닙니다 — %s' % t
        else:
            parent = os.path.dirname(t.rstrip('/'))
            if not os.path.isdir(parent):
                ok, why = False, '모을 곳이 없고 그 위 폴더도 없습니다(디스크가 빠졌거나 지워짐) — %s' % t
            else:
                ok, why = org.root_state(parent)
        if not ok:
            self.flags['dead'].append({'path': t, 'label': '모을 곳', 'why': why})
            self.refuse(why)
            return self
        anchor = _anchor(t)
        self.tdev = _dev(anchor)
        # ★ 모을 곳의 디스크가 큰/작은 글자를 가리나 — 한 번 잰다(쓰지 않고). 가리지 않으면 'Alice' · 'alice' 계정 · 장부가 한 자리다
        self.ci = case_insensitive(t)
        self.dirs = DirCache(self.ci)
        for s in self.cfg['sources']:
            ok, why = org.root_state(s['path'])
            if not ok:   # ★ 떨어진 마운트는 들여다보지 않는다 — 끊긴 NAS 에 listdir 을 걸면 멈춘다
                self.flags['dead'].append({'path': s['path'], 'label': s['label'], 'why': why})
                log('살피지 못한 받은 곳 — %s (%s)' % (s['label'], why), 'warning')
                continue
            self.alive.append(s)
        for s in self.alive:
            if (os.path.isdir(t) and org.overlap(s['path'], t)) or (not os.path.isdir(t) and contains(s['path'], anchor)):
                self.flags['overlap'].append({'a': s['path'], 'b': t, 'why': OVERLAP})
        for i, a in enumerate(self.alive):
            for b in self.alive[i + 1:]:
                if sources_clash(a['path'], b['path']):
                    self.flags['overlap'].append({'a': a['path'], 'b': b['path'], 'why': OVERLAP_SRC})
        if self.flags['overlap']:
            self.refuse(self.flags['overlap'][0]['why'])
            return self
        if not self.alive:
            self.refuse('살아 있는 받은 곳이 없습니다' if self.cfg['sources'] else '받은 곳이 없습니다')
            return self
        plats = self.cfg['platforms']
        if os.path.isdir(t):
            for n in sorted(os.listdir(t)):
                if n.startswith('.'):
                    continue
                c, kind = platform_child(t, n)
                if kind == 'nested':
                    # ★ 모을 곳 안의 다른 탭 뿌리(~/Downloads/YouTube) — 대소문자를 가리지 않는 디스크에선 모을 곳의 플랫폼 폴더
                    #   (youtube)가 바로 그 폴더다. 거기에 놓으면 그 탭의 뿌리에 섞인다 — 고른 플랫폼이면 하지 않는다
                    lc = ALIASES.get(_nfc(n).lower())
                    low = os.path.join(t, _nfc(n).lower())
                    try:
                        clash = bool(lc) and os.path.lexists(low) and os.path.samefile(low, os.path.join(t, n))
                    except OSError:
                        clash = False
                    if clash and lc in plats:
                        self.flags['overlap'].append({'a': os.path.join(t, n), 'b': t, 'why': OVERLAP_NESTED_T})
                    continue
                if c and _nfc(n) != c and os.path.isdir(os.path.join(t, n)):
                    self.flags['target_alias'].append(n)
                if c in plats:   # 고른 플랫폼의 폴더(지금 이름 · 옛 이름) — 링크 · 겹침이면 하지 않는다
                    self.check_tdir(os.path.join(t, n), True)
            if self.flags['overlap']:
                self.refuse(self.flags['overlap'][0]['why'])
                return self
        for s in self.alive:
            try:
                names = sorted(os.listdir(s['path']))
            except OSError as ex:
                self.flags['denied'].append({'path': s['path'], 'why': str(ex.strerror or ex)})
                continue
            self.walked.append(s)
            for n in names:
                if n.startswith('.'):
                    continue
                full = os.path.join(s['path'], n)
                c, kind = platform_child(s['path'], n)
                if kind == 'nested':
                    # ★ 다른 탭의 저장 뿌리(~/Downloads/YouTube → 그 안의 youtube/) — 플랫폼 폴더가 아니다. 따로 된 받은 곳으로
                    #   넣었으면 그쪽이 걷는다. 아니면 알린다(화면이 '받은 곳으로 넣기' 를 보인다)
                    if not any(same_file(full, x['path']) for x in self.alive):
                        self.flags['nested'].append({'label': s['label'], 'name': n, 'path': full, 'plats': collector_plats(full)})
                    continue
                if c is None:
                    # ★ 모르는 폴더 · 파일은 그대로 둔다(사용자의 것일 수 있다) — 알리기만
                    self.flags['unknown'].append({'label': s['label'], 'name': n})
                    continue
                if c not in plats:
                    continue
                if os.path.islink(full) or not os.path.isdir(full):
                    self.flags['links'] += int(os.path.islink(full))
                    self.flags['unknown'].append({'label': s['label'], 'name': n})
                    continue
                self.walk(s, c, full)
        if self.flags['overlap']:
            self.refuse(self.flags['overlap'][0]['why'])
            return self
        try:
            self.free = _free(anchor)
        except OSError:
            self.free = 0
        if self.need and self.free < self.need + MARGIN:
            self.refuse('%s — 필요 %s + 여유 10GB, 남은 %s' % (NEED, _gb(self.need), _gb(self.free)))
        return self

    def event(self) -> dict:
        return {'ok': self.ok, 'why': self.why, 'stopped': self.stopped, 'mode': self.mode, 'target': self.target, 'totals': self.totals,
                'platforms': self.stats, 'flags': self.flags, 'conflicts': self.conflicts[:300], 'kept_as': self.kept[:300],
                'space': {'need': self.need, 'free': self.free, 'margin': MARGIN,
                          'ok': not self.need or self.free >= self.need + MARGIN},
                'sources': [x['path'] for x in self.cfg.get('sources') or []], 'home': os.path.expanduser('~')}


def build_plan(cfg: dict) -> Plan:
    return Plan(cfg).build()


# ── 실행 ─────────────────────────────────────────────────────────────────────────────────────────────────────────
PARK_CLS = ('file', 'xlsx')   # 걸음 표시를 버리게 하는 '받아 둔 것' — 미디어 · 장부(숨은 장부 · 표시는 아니다)


class Parker:
    """걸음 표시를 이 판 폴더(<모을 곳>/.hanishiki_consolidate/<runId>/marks/…)로 옮긴다 — 실행(Runner)과 이어 하기(cmd_resume)가
    함께 쓴다. 옮기기 전에 일지에 'mark' 를 먼저 적는다(끊겨도 이어 하기가 끝내고 되돌리기가 돌려놓는다)."""

    def __init__(self, target: str, run_id: str, journal, counts: dict, err):
        self.target, self.run_id, self.j, self.c, self.err = target, run_id, journal, counts, err
        self.marked: set = set()    # (폴더, 접두) — 걸음 표시를 이미 살핀 자리

    def touched(self, path: str) -> None:
        acct = acct_key(self.target, path)
        for d, pre in mark_spots(self.target, path):
            if (d, pre) in self.marked:
                continue
            self.marked.add((d, pre))
            for m in walk_marks(d, pre):
                self.park_mark(m, acct)

    def park_mark(self, m: str, acct: str) -> None:
        to = os.path.join(self.target, WORK_DIR, self.run_id, MARKS_DIR, os.path.relpath(m, self.target))
        try:
            os.makedirs(os.path.dirname(to), exist_ok=True)
            h = sha256_of(m)
        except OSError as ex:
            self.err('걸음 표시를 옮기지 못했습니다(다음 수집이 일찍 멈출 수 있습니다) — %s (%s)' % (m, ex.strerror or ex))
            return
        k = 1
        while os.path.lexists(numbered_path(to, k)):
            k += 1
        to = numbered_path(to, k)
        seq = self.j.start('mark', src=m, dst=to, hash=h, acct=acct)
        try:
            ok = org.publish(m, to)
        except OSError as ex:
            self.j.void(seq, why=str(ex.strerror or ex))
            self.err('걸음 표시를 옮기지 못했습니다(다음 수집이 일찍 멈출 수 있습니다) — %s (%s)' % (m, ex.strerror or ex))
            return
        if not ok:
            self.j.void(seq)
            return
        self.j.done(seq)
        self.c['marks'] = self.c.get('marks', 0) + 1


class Runner:
    def __init__(self, plan: Plan, run_id: str, journal: Journal, ents=None):
        self.p = plan
        self.mode = plan.mode
        self.target = plan.target
        self.run_id = run_id
        self.j = journal
        self.c = {'placed': 0, 'renamed': 0, 'cloned': 0, 'copied': 0, 'same': 0, 'conflict': 0, 'merged': 0, 'merged_rows': 0,
                  'kept_as': 0, 'unions': 0, 'trashed': 0, 'rmdir': 0, 'errors': 0, 'kept_source': 0, 'marks': 0, 'dir_meta': 0,
                  'staged': 0}
        self.meta_warned = 0
        # ★ 'same' 은 이 판이 센 것 — 복사는 같은 바이트라 할 일이 없는 파일을 미리 보기 없이 이 판의 계획에서 센다(화면은 이것만 쓴다 ·
        #   예전엔 앞의 미리 보기 숫자를 섞어 보였다 — 검토 2026-12-11)
        self.c['same'] = plan.same_noop
        # 장부(엑셀 · 숨은 장부)마다 이 판이 마지막으로 떠 둔 원본과 마지막으로 놓은 것의 지문 — 이어 하기는 일지에서 되살린다.
        #   ★ 같은 장부에 두 번째로 합칠 때, 그 사이 장부가 이 판이 놓은 그대로면(사슬이 이어짐) 첫 원본을 그대로 쓰고, 다르면
        #     (멈춘 뒤 수집기가 썼다) 그때의 장부를 새로 떠 둔다(검토 5회차)
        self.backups: dict = {}
        self.afters: dict = {}
        for seq in sorted(ents or {}):
            e = ents[seq]
            if e.get('op') in ('merge', 'union') and e.get('dst'):
                k = plan.pkey(e['dst'])
                if e.get('backup'):
                    self.backups[k] = e['backup']
                if e.get('state') == 'done' and e.get('after'):
                    self.afters[k] = e['after']
        self.n = 0
        self.files_done, self.bytes_done = 0, 0
        self.files_total = len(plan.ops)
        self.bytes_total = sum(op['size'] for op in plan.ops if op['act'] == 'place')
        self.copied = 0
        self.checked_at = 0
        self.halt = ''
        self.last_emit = 0.0
        self.parker = Parker(self.target, run_id, journal, self.c, self.err)

    def touched(self, path: str) -> None:
        """모을 곳의 path 에 새 파일을 둘(또는 장부에 줄을 보탤) 참이다 — 그 계정(pixiv 는 그 작가)의 걸음 표시를 이 판 폴더로 옮긴다.
        ★ Common::dropCleanWalkMarks 와 같은 규칙: '받아 둔 것' 이 바뀌면 다음 수집이 끝까지 한 번 걷는다. 표시를 두면 받은 곳에서 온
          새 글 위에서 일찍 멈춰 그 아래(받은 곳도 모을 곳도 받지 않은 사이)를 표시가 낡을 때(4~5주)까지 못 채웠다(검토 3회차).
        ★ 파일이 자리에 '놓이기 전에' 부른다(검토 4회차) — 놓은 뒤에 옮기면 그 사이에 도우미가 죽을 때(앱 종료의 SIGKILL · 전원)
          보탠 것과 표시가 함께 남고, 이어 하기의 새 계획은 그 파일을 '같음' · 보탤 줄 0 으로 보아 다시 부르지 않았다.
          일찍 옮겨 생기는 손해는 끝까지 한 번 더 걷는 것뿐이다."""
        self.parker.touched(path)

    def err(self, msg: str, level: str = 'warning') -> None:
        self.c['errors'] += 1
        if self.c['errors'] <= 20:
            log(msg, level)

    def progress(self, force: bool = False) -> None:
        now = time.time()
        if force or now - self.last_emit >= 0.5:
            self.last_emit = now
            emit('progress', phase='run', files_done=self.files_done, files_total=self.files_total,
                 bytes_done=self.bytes_done, bytes_total=self.bytes_total)

    def on_disk(self, path: str) -> str:
        """디스크에 있는 같은 이름(NFC/NFD 를 가리는 NAS 면 다른 정규화의 이름도) — 없으면 ''."""
        if os.path.lexists(path):
            return path
        d, n = os.path.split(path)
        real = self.p.dirs.get(d, n)
        return os.path.join(d, real) if real and os.path.lexists(os.path.join(d, real)) else ''

    def ensure_dir(self, d: str) -> None:
        """모을 곳 안의 폴더를 하나씩 만든다 — 만든 것을 적어 되돌릴 때 지운다(비었을 때만)."""
        missing = []
        cur = d
        while not os.path.isdir(cur):
            missing.append(cur)
            nxt = os.path.dirname(cur)
            if nxt == cur:
                break
            cur = nxt
        for m in reversed(missing):
            try:
                os.mkdir(m)
            except FileExistsError:
                if not os.path.isdir(m):
                    raise
                continue
            self.j.once('mkdir', dst=m)
            self.p.dirs.add(m)

    def space_check(self) -> None:
        if self.copied - self.checked_at < RECHECK_EVERY:
            return
        self.checked_at = self.copied
        try:
            free = _free(_anchor(self.target))
        except OSError:
            return
        left = max(0, self.p.need - self.copied)
        if free < left + MARGIN:
            self.halt = '%s — 남은 %s, 더 필요 %s + 여유 10GB(여기서 멈춥니다 · 이어서 하려면 공간을 비운 뒤 이어 하기)' % (NEED, _gb(free), _gb(left))

    def backup(self, dst: str, kind: str, cur: str) -> str:
        """합치기 전 모을 곳의 장부(지금 지문 cur)를 떠 둔다 — 같은 판의 두 번째 합치기는, 장부가 앞 합치기가 놓은 그대로(사슬이
        이어짐)면 첫 원본을 그대로 쓴다. ★ 그 사이 장부가 바뀌었으면(멈춘 뒤 수집기가 줄을 보탬 → 이어 하기) 그때의 장부를 'name (2)'
        로 새로 떠 둔다 — 예전엔 첫 원본을 다시 써서, 되돌리기가 그 원본으로 수집기가 보탠 줄까지 덮었다(검토 5회차)."""
        k = self.p.pkey(dst)
        b = self.backups.get(k)
        try:
            if b and os.path.isfile(b) and (cur == self.afters.get(k) or self.p.hash(b) == cur):
                return b
        except OSError:
            pass
        base = os.path.join(self.target, WORK_DIR, self.run_id, kind, os.path.relpath(dst, self.target))
        os.makedirs(os.path.dirname(base), exist_ok=True)
        n = 1
        while True:
            cand = numbered_path(base, n)
            if not os.path.lexists(cand):
                break
            try:   # 일지에 적기 전에 끊긴 판이 떠 둔 것 — 지금 장부와 같으면 그것을 쓴다
                if cand != b and os.path.isfile(cand) and not os.path.islink(cand) and self.p.hash(cand) == cur:
                    self.backups[k] = cand
                    return cand
            except OSError:
                pass
            n += 1
        tmp = cand + '.part'
        _unlink_quiet(tmp)
        try:
            org.clone_or_copy(dst, tmp)
            if sha256_of(tmp) != cur:   # 뜨는 사이 바뀌었다 — 이 원본으로는 되돌릴 수 없다
                raise OSError(errno.EIO, '장부의 원본을 떠 두는 사이 장부가 바뀌었습니다', dst)
            os.rename(tmp, cand)
        except BaseException:
            _unlink_quiet(tmp)
            raise
        self.backups[k] = cand
        return cand

    def staged_dest(self, dest: str, roots: list, plats: set) -> str:
        """못 옮긴 캡쳐의 dest 가 이 판이 걸은 받은 곳의 <플랫폼>/… 안이면 모을 곳의 같은 자리, 아니면 ''. 받은 곳은 글자가 아니라 정체
        (dev · inode)로 찾는다 — 옆 기록은 다른 철자(링크 · 대소문자)로 적혔을 수 있다. 사이 폴더는 걸을 때 적은 자리(dirmap)로."""
        cur, parts = os.path.abspath(dest), []
        while True:
            up = os.path.dirname(cur)
            if up == cur:
                return ''
            parts.insert(0, os.path.basename(cur))
            cur = up
            try:
                st = os.stat(cur)
            except OSError:
                continue
            root = next((rp for rp, rid in roots if rid == (st.st_dev, st.st_ino)), None)
            if root is None:
                continue
            if len(parts) < 2:
                return ''
            plat = ALIASES.get(_nfc(parts[0]).lower())
            if not plat or plat not in plats:
                return ''
            d, rest = os.path.join(root, *parts[:-1]), []
            tdir = self.p.dirmap.get(d)
            while tdir is None and d != root:
                rest.insert(0, os.path.basename(d))
                d = os.path.dirname(d)
                tdir = self.p.dirmap.get(d) if d != root else None
            if tdir is None:
                tdir, rest = self.p.dirs.resolve(self.target, plat), parts[1:-1]
            return os.path.join(tdir, *rest, parts[-1])

    def retarget_staged(self) -> None:
        """옮기기가 끝난 뒤 — 임시 디스크에 남은 캡쳐(STAGED_DIRS)의 옆 기록 dest 를 모을 곳의 같은 자리로(일지 staged — 되돌리면 예전 값).
        ★ 앱은 합치기가 도는 동안 배달하지 않는다(검토 8회차) — 이 사이 옆 기록을 바꿔도 겨루지 않는다."""
        roots = []
        for s in self.p.walked:
            try:
                st = os.stat(s['path'])
            except OSError:
                continue
            roots.append((s['path'], (st.st_dev, st.st_ino)))
        if not roots or not STAGED_DIRS:
            return
        plats = set(self.p.cfg.get('platforms') or ())
        for d in STAGED_DIRS:
            try:
                names = sorted(os.listdir(d))
            except OSError:
                continue
            for n in names:
                if not n.endswith(SIDE_SUFFIX) or n.startswith('.'):
                    continue
                side = os.path.join(d, n)
                if os.path.islink(side) or not os.path.isfile(side[:-len(SIDE_SUFFIX)]):
                    continue
                try:
                    with open(side, encoding='utf-8') as f:
                        rec = json.load(f)
                except (OSError, ValueError):
                    continue
                dest = rec.get('dest') if isinstance(rec, dict) else None
                if not isinstance(dest, str) or not dest:
                    continue
                new = self.staged_dest(dest, roots, plats)
                if not new or new == dest:
                    continue
                # ★ cons_run — 합치기가 고쳐 적었다는 표시(검토 11회차). 앱은 이 표시가 있는 캡쳐의 주인 폴더가 없으면 다시 만들지 않는다
                #   (합치기와 상관없이 없던 폴더 — 처음 받는 계정 · 크롤 폴더 — 는 예전처럼 만든다). 되돌리면 예전 값(before_cons)으로
                seq = self.j.start('staged', src=side, dst=new, before=dest, before_cons=rec.get('cons_run'))
                try:
                    _write_json_atomic(side, dict(rec, dest=new, cons_run=self.run_id))
                except OSError as ex:
                    self.j.void(seq, why=str(ex.strerror or ex))
                    log('못 옮긴 캡쳐의 자리를 모을 곳으로 고치지 못했습니다 — %s (%s)' % (side, ex.strerror or ex), 'warning')
                    continue
                self.j.done(seq)
                self.c['staged'] += 1
                log('못 옮긴 캡쳐(임시 디스크)가 갈 자리를 모을 곳으로 고쳤습니다 — %s → %s' % (dest, new))

    def keep_src(self, src: str, why: str) -> None:
        """받은 곳의 파일을 그대로 둔다(휴지통으로 보내지 않는다) — 세고 알린다."""
        self.c['kept_source'] += 1
        if self.c['kept_source'] <= 20:
            log('받은 곳에 그대로 둡니다 — %s (%s)' % (src, why), 'warning')

    def meta_why(self, src: str, dst: str) -> str:
        """받은 곳 파일의 확장 속성(파인더 설명 · 글 주소 · EXIF 표시)이 모을 곳의 짝(dst)에 모두 같은 값으로 있나 — 없는 것은 달아 주고
        (덮지 않는다 · 일지에 적어 되돌릴 때 뗀다), 값이 다르거나 달 수 없으면 까닭(받은 곳 것을 휴지통으로 보내지 않는다 — 검토 9회차)."""
        try:
            added, differ = org.carry_xattrs(src, dst)
        except OSError as ex:
            return '확장 속성(파인더 설명 · 글 주소 · EXIF 표시)을 모을 곳의 것에 달지 못했습니다 (%s)' % (ex.strerror or ex)
        if added:
            self.j.once('xattr', dst=dst, names=_vh(added))
        if differ:
            return '모을 곳의 것과 확장 속성이 다릅니다(%s)' % ', '.join(differ[:4])
        return ''

    def trash_src(self, src: str, h: str, against=(), what: str = 'trash', meta_to: str = '') -> bool:
        """받은 곳의 파일을 휴지통으로 — 지문 h 를 적어 둔다(되돌릴 때 같은지 본다). 못 하면 받은 곳에 그대로 두고 알린다.
        ★ against(모을 곳 쪽의 짝)와 같은 파일이면(같은 inode · 같은 실제 경로 — 모을 곳 안의 링크가 받은 곳을 가리킴) 보내지 않는다:
          그것이 유일한 사본이다. 모을 곳 안이 실제로 받은 곳 안이어도 보내지 않는다."""
        for a in against:
            if a and same_file(src, a):
                self.keep_src(src, '모을 곳의 파일과 같은 파일입니다(링크 · 하드 링크) — 휴지통으로 보내면 유일한 사본이 갑니다')
                return False
        if contains(self.target, src):
            self.keep_src(src, '모을 곳 안의 파일입니다')
            return False
        if meta_to and os.path.lexists(meta_to):
            why = self.meta_why(src, meta_to)
            if why:
                self.keep_src(src, why)
                return False
        seqs = []

        def note(cand: str) -> None:
            # ★ 보낼 자리를 옮기기 전에 적는다(start 의 dst) — 옮긴 뒤 끊겨도 이어 하기가 그 자리로 '끝남' 을 적는다(검토 6회차)
            if not seqs:
                seqs.append(self.j.start(what, src=src, hash=h, dst=cand))
            else:
                self.j.put(seq=seqs[0], dst=cand)
        try:
            dst = to_trash(src, note)
        except OSError as ex:
            if seqs:
                self.j.void(seqs[0], why=str(ex.strerror or ex))
            self.c['kept_source'] += 1
            self.err('휴지통으로 옮기지 못해 받은 곳에 그대로 둡니다 — %s (%s)' % (src, ex.strerror or ex))
            return False
        self.j.done(seqs[0], dst=dst)
        self.c['trashed'] += 1
        return True

    def run_op(self, op: dict) -> None:
        act = op['act']
        if act == 'place':
            if op.get('keep_as'):
                # 미리 보기에서 합치지 못한다고 본 장부 — 옆에 한 벌 복사(옮기기여도 받은 곳 것은 그대로)
                if self.place(op, op['keep_as'], copy_only=True):
                    self.c['kept_as'] += 1
                if self.mode == 'move':
                    self.keep_src(op['src'], '장부를 합치지 못했습니다')
                emit('xlsx', target=op['dst'], source=op['src'], merged_rows=0, kept_as=op['keep_as'], why=op.get('why', ''))
            else:
                self.place(op, op['base'])
        elif act == 'keep_src':
            self.keep_src(op['src'], op.get('why', '합치지 않았습니다'))
        elif act in ('same', 'keep'):
            if self.mode == 'move':
                st = os.lstat(op['src'])
                h = self.p.hash(op['src'], st)
                dst = op['dst'] if act == 'same' else self.on_disk(op['base'])
                if act == 'same' or dst:
                    try:
                        d = os.lstat(dst)
                        ok = stat.S_ISREG(d.st_mode) and d.st_size == st.st_size and self.p.hash(dst, d) == h
                    except OSError:
                        ok = False
                    if not ok:
                        if op.get('kind') == 'state':
                            # 숨은 파일 · 표시 — '(2)' 로 두지 않는다. 받은 곳에 그대로
                            self.keep_src(op['src'], '모을 곳의 것과 내용이 달라')
                        else:   # 그 사이 모을 곳의 것이 바뀌었다 — 받은 곳 것을 그대로 두기 위해 다시 둔다
                            self.place(op, op['base'])
                        return
                    if act == 'same':
                        self.c['same'] += 1
                self.trash_src(op['src'], h, against=(dst, op['base']), meta_to=dst)
        elif act == 'union':
            self.union(op)
        elif act == 'merge':
            self.merge(op)

    def place(self, op: dict, base: str, copy_only: bool = False) -> bool:
        """받은 파일을 base(겹치면 'base (2)' …)에 둔다. 새로 두었으면 True, 같은 바이트가 이미 있어 넘겼으면 False.
        copy_only — 옮기기여도 복사만(받은 곳 것은 그대로 · 휴지통으로 보내지 않는다: 합치지 못한 장부를 옆에 둘 때)."""
        src = op['src']
        st = os.lstat(src)
        if not stat.S_ISREG(st.st_mode):
            raise OSError(errno.EINVAL, '받은 곳의 파일이 바뀌었습니다', src)
        h = self.p.hash(src, st)
        self.ensure_dir(os.path.dirname(base))
        k = 1
        while True:
            cand = numbered_path(base, k)
            ref = self.on_disk(cand)   # 실행 때는 디스크만 본다(계획에서 세운 자리는 아직 없다)
            if ref:
                try:
                    d = os.lstat(ref)
                    same = stat.S_ISREG(d.st_mode) and d.st_size == st.st_size and self.p.hash(ref, d) == h
                except OSError:
                    same = False
                if same:   # ★ 같은 바이트가 이미 있다 — 한 벌 더 두지 않는다
                    self.c['same'] += 1
                    if self.mode == 'move' and not copy_only:
                        self.trash_src(src, h, against=(ref,), meta_to=ref)
                    return False
                k += 1
                continue
            res = self.attempt(src, st, h, cand, op, copy_only)
            if res == 'race':
                continue
            if k > 1:
                self.c['conflict'] += 1
                emit('conflict', src=src, dst=cand, base=base)
            self.bytes_done += st.st_size
            return True

    def attempt(self, src: str, st, h: str, cand: str, op: dict, copy_only: bool = False) -> str:
        move = self.mode == 'move' and not copy_only
        park = self.parks(op, copy_only)
        if move and st.st_dev == os.stat(os.path.dirname(cand)).st_dev:
            seq = self.j.start('move', how='rename', src=src, dst=cand, size=st.st_size, hash=h, park=park)
            if park:   # ★ 놓기 전에 — 일지(move start)를 먼저 적고 표시를 옮긴 뒤 이름을 바꾼다
                self.touched(cand)
            try:
                ok = _move_rename(src, cand)
            except OSError as ex:
                self.j.void(seq)
                if ex.errno != errno.EXDEV:
                    raise
                ok = None   # 같은 디스크로 보였는데 넘을 수 없다(펌웨어 링크 · 묶인 마운트) — 복사로
            if ok:
                self.j.done(seq)
                self.p.dirs.add(cand)
                self.c['placed'] += 1
                self.c['renamed'] += 1
                return 'placed'
            if ok is False:
                self.j.void(seq)
                return 'race'
        self.n += 1
        tmp = os.path.join(os.path.dirname(cand), '.cons-%s-%d-%d.part' % (self.run_id, os.getpid(), self.n))
        seq = self.j.start('move' if move else 'copy', how='copy', src=src, dst=cand, size=st.st_size, hash=h, tmp=tmp, park=park)
        try:
            how = org.clone_or_copy(src, tmp)
            if how == 'copy':
                _fsync(tmp)
            if sha256_of(tmp) != h:
                _unlink_quiet(tmp)
                self.j.void(seq, why='hash')
                raise HashMismatch(src)
            if park:   # ★ 확인한 사본을 놓기 전에 표시를 옮긴다(놓은 뒤 죽어도 표시가 새 파일 옆에 남지 않게)
                self.touched(cand)
            if not org.publish(tmp, cand):
                _unlink_quiet(tmp)
                self.j.void(seq)
                return 'race'
        except HashMismatch:
            raise
        except BaseException:
            _unlink_quiet(tmp)
            self.j.void(seq)
            raise
        self.p.dirs.add(cand)
        self.c['placed'] += 1
        self.c['cloned' if how == 'clone' else 'copied'] += 1
        if how == 'copy' or st.st_dev != self.p.tdev:
            self.copied += st.st_size
        trash = ''
        # ★ 확장 속성(파인더 설명 · 글 주소 · EXIF 표시)도 옮겨졌나 — 다른 디스크의 복사는 예전엔 데이터만 옮겼다(검토 9회차)
        lost = org.xattr_diff(src, cand)
        if lost and not move and self.meta_warned < 20:
            self.meta_warned += 1
            log('모을 곳의 디스크가 확장 속성(파인더 설명 · 글 주소 · EXIF 표시)을 받지 않아 사본에 없습니다 — %s (%s)'
                % (cand, ', '.join(lost[:4])), 'warning')
        if move:
            # ★ 확인한 바이트만 떠난다 — 복사하는 사이 받은 곳의 파일이 바뀌었으면(수집기가 EXIF 를 다시 씀) 두고 알린다
            try:
                st2 = os.lstat(src)
                unchanged = (st2.st_size, st2.st_mtime_ns, st2.st_ino) == (st.st_size, st.st_mtime_ns, st.st_ino)
            except OSError:
                unchanged = False
            if not unchanged:
                self.c['kept_source'] += 1
                self.err('복사하는 사이 받은 곳의 파일이 바뀌어 그대로 둡니다 — %s' % src)
            elif same_file(src, cand) or contains(self.target, src):
                self.keep_src(src, '모을 곳의 파일과 같은 파일입니다')
            elif lost:
                self.keep_src(src, '확장 속성(파인더 설명 · 글 주소 · EXIF 표시)을 모을 곳의 사본에 옮기지 못했습니다(%s)' % ', '.join(lost[:4]))
            else:
                try:
                    # ★ 보낼 자리를 먼저 일지에(같은 seq 의 trash) — 보낸 뒤 'done' 전에 끊겨도 이어 하기 · 되돌리기가 찾는다(검토 6회차)
                    trash = to_trash(src, lambda cand: self.j.put(seq=seq, trash=cand))
                    self.c['trashed'] += 1
                except OSError as ex:
                    self.c['kept_source'] += 1
                    self.err('휴지통으로 옮기지 못해 받은 곳에 그대로 둡니다 — %s (%s)' % (src, ex.strerror or ex))
        self.j.done(seq, how=how, trash=trash)
        return 'placed'

    @staticmethod
    def parks(op: dict, copy_only: bool) -> bool:
        """새로 둘 파일이 걸음 표시를 버리게 하나 — 미디어 · 장부(모을 곳에 없던 것). 숨은 장부 · 표시는 '받아 둔 것' 이 아니고,
        옆에 둔 '(from X).xlsx'(copy_only)는 수집기가 읽지 않는다. 일지에도 적는다(park) — 이어 하기가 같은 규칙으로 옮긴다."""
        return not copy_only and op.get('cls') in PARK_CLS

    def ready(self, seq: int, after: str) -> None:
        """바꿔 끼우기 바로 전 — 놓을 것의 지문을 일지에 적고 디스크까지 내린다. 끊겨도 이어 하기는 모을 곳의 장부가 이 지문일 때만
        '끝남' 으로 본다(그 사이 다른 까닭으로 바뀐 장부를 이 판이 합친 것으로 적지 않는다 — 검토 5회차)."""
        self.j.put(seq=seq, state='ready', after=after)
        self.j.sync()

    def tmp_for(self, dst: str, ext: str = '') -> str:
        self.n += 1
        return os.path.join(os.path.dirname(dst), '.cons-%s-%d-%d%s.part' % (self.run_id, os.getpid(), self.n, ext))

    def write_atomic(self, dst: str, data: bytes, seq: int, tmp: str) -> str:
        """data 를 숨은 임시 파일 tmp(일지의 start 에 적어 둔 것 — 끊기면 이어 하기가 치운다)로 써서 dst 와 바꿔 끼운다.
        놓은 것의 지문을 돌려준다."""
        ah = hashlib.sha256(data).hexdigest()
        try:
            with open(tmp, 'xb') as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            _keep_xattrs(dst, tmp)   # 지금 숨은 장부의 확장 속성을 그대로(검토 9회차)
            self.ready(seq, ah)
            os.replace(tmp, dst)
        except Exception:
            _unlink_quiet(tmp)
            raise
        return ah

    def union(self, op: dict) -> None:
        src, dst = op['src'], op['dst']
        if not os.path.lexists(dst):
            self.place(op, op['base'])
            return
        if same_file(src, dst):
            self.keep_src(src, '모을 곳의 파일과 같은 파일입니다(링크)')
            return
        sh = self.p.hash(src)
        data, bad = union_content(op['cls'], src, dst)
        if bad:
            self.keep_src(src, '숨은 장부를 합치지 못해 모을 곳 것을 그대로 둡니다 — %s' % bad)
            return
        if data is not None:
            before = sha256_of(dst)
            backup = self.backup(dst, 'state_backup', before)
            # park=False — 숨은 장부(다시 받을 목록 · yt-dlp 장부)는 '받아 둔 것' 이 아니다(검토 3회차 규칙 · 표시를 그대로 둔다).
            #   이어 하기는 이 값을 보고 같은 규칙으로 가린다
            tmp = self.tmp_for(dst)
            seq = self.j.start('union', src=src, dst=dst, backup=backup, before=before, shash=sh, park=False, tmp=tmp)
            try:
                after = self.write_atomic(dst, data, seq, tmp)
            except Exception:
                self.j.void(seq)
                raise
            self.j.done(seq, after=after)
            self.afters[self.p.pkey(dst)] = after
            self.c['unions'] += 1
        if self.mode == 'move':
            # ★ 합친 것을 다시 읽어 받은 곳의 모든 항목이 들었을 때만 휴지통으로 — 아니면 받은 곳에 둔다
            if union_covers(op['cls'], src, dst):
                self.trash_src(src, sh, against=(dst,), meta_to=dst)
            else:
                self.keep_src(src, '합친 숨은 장부에 받은 곳의 항목이 모두 들지 않았습니다')

    def note(self, text: str) -> None:
        """큰 장부를 읽고 쓰는 동안의 진행 — 0.5초에 한 번(파일 수 · 바이트는 그대로, 무엇을 하는지만 덧붙인다)."""
        now = time.time()
        if now - self.last_emit >= 0.5:
            self.last_emit = now
            emit('progress', phase='run', files_done=self.files_done, files_total=self.files_total,
                 bytes_done=self.bytes_done, bytes_total=self.bytes_total, note=text)

    def merge(self, op: dict) -> None:
        # ★ 큰 장부는 읽고 쓰는 데 오래 걸린다 — 줄 몇천 개마다 멈춤을 보고 진행을 알린다(검토 8회차). 멈추면 InterruptedError —
        #   만든 임시 파일과 일지의 이 일을 치우고(모을 곳 장부 · 받은 곳 장부는 그대로) 판이 멈춘다. 이어 하기가 다시 합친다
        _TICK[0] = self.note
        try:
            self._merge(op)
        finally:
            _TICK[0] = None

    def _merge(self, op: dict) -> None:
        src, dst = op['src'], op['dst']
        if not os.path.lexists(dst):
            self.place(op, op['base'])
            return
        if same_file(src, dst):
            self.keep_src(src, '모을 곳의 장부와 같은 파일입니다(링크)')
            return
        st = os.lstat(src)
        h = self.p.hash(src, st)
        try:
            d = os.lstat(dst)
            if d.st_size == st.st_size and self.p.hash(dst, d) == h:
                self.c['same'] += 1
                if self.mode == 'move':
                    self.trash_src(src, h, against=(dst,), meta_to=dst)
                return
        except OSError:
            pass
        _check('장부 여는 중 — %s' % os.path.basename(dst))
        try:
            job, added, filled, cols, dropped, uncovered, want = merge_rows(src, dst)
        except MergeRefused as ex:
            self.keep_aside(op, str(ex))
            return
        if op.get('plat') in NEWER_WINS:
            want['differ'] = True   # 같은 ID 에 다른 값 — 담기지 않은 것으로(검토 13회차 · NEWER_WINS 설명)
        part = ''
        seq = 0
        if job is not None:
            _check()
            why = job.refusal()   # ★ 다시 쓰면 잃는 부분(검토 13회차) — 백업 · 일지 전에
            if why:
                self.keep_aside(op, why)
                return
            before = sha256_of(dst)
            backup = self.backup(dst, 'xlsx_backup', before)
            part = self.tmp_for(dst, '.xlsx')
            seq = self.j.start('merge', src=src, dst=dst, backup=backup, before=before, tmp=part, shash=h, park=bool(added))
            try:
                job.save(part)
                _fsync(part)
                # ★ 저장한 것을 다시 열어 본다(머리 · 키 · 줄 수) — 받은 곳의 '값이 있는 모든 칸' 이 담겼나와 한 번에 읽는다
                _check('저장한 장부 확인하는 중 — %s' % os.path.basename(dst))
                bad, gaps = coverage(src, part, want, check=True)
            except MergeRefused as ex:   # 쓰는 사이에 바뀐 장부(refusal 뒤) — 쓰지 않고 옆에 둔다
                _unlink_quiet(part)
                self.j.void(seq, why=str(ex))
                self.keep_aside(op, str(ex))
                return
            except BaseException:
                _unlink_quiet(part)
                self.j.void(seq)
                raise
            if bad:
                _unlink_quiet(part)
                self.j.void(seq, why=bad)
                self.keep_aside(op, '합친 장부를 확인하지 못했습니다 — ' + bad)
                return
        else:
            # ★ 받은 곳의 '값이 있는 모든 칸' 이 담겼나 — 모을 곳 장부를 따로 다시 읽어 본다(옮기기의 휴지통은 이것이 다 맞을 때만)
            _check('담겼나 보는 중 — %s' % os.path.basename(dst))
            gaps = coverage(src, dst, want)
        for g in uncovered:
            if g not in gaps:
                gaps.insert(0, g)
        if part:
            try:
                after = org.sha256_of(part)   # 놓을 것의 지문(복사 확인용 sha256_of 와 따로 — 시험은 그것만 바꿔 끼운다)
                if added:   # 장부에 ID 가 는다 — 그 계정의 걸음 표시를 버린다(빈칸만 채운 것은 '받아 둔 것' 이 그대로다).
                    #   ★ 확인을 마친 장부를 바꿔 끼우기 '전에'(검토 4회차 — 바꿔 끼운 뒤 죽으면 표시가 남았다)
                    self.touched(dst)
                _keep_xattrs(dst, part)   # 지금 장부의 확장 속성을 다시 쓴 장부에도(검토 9회차)
                self.ready(seq, after)   # ★ 놓을 지문을 먼저 적는다 — 이어 하기는 장부가 이 지문일 때만 '끝남'(검토 5회차)
                os.replace(part, dst)
            except Exception:
                _unlink_quiet(part)
                self.j.void(seq)
                raise
            self.j.done(seq, after=after, added=added, filled=filled, cols=cols)
            self.afters[self.p.pkey(dst)] = after
            self.c['merged'] += 1
            self.c['merged_rows'] += added
        emit('xlsx', target=dst, source=src, merged_rows=added, filled=filled, added_cols=cols[:20], dropped_cols=dropped[:20])
        if cols:
            log('받은 곳 장부에만 있던 칸 %d개를 모을 곳 장부 끝에 붙였습니다 — %s (%s)' % (len(cols), os.path.basename(dst), ', '.join(cols[:8])))
        if gaps:
            # 담지 못한 것이 있다 — 받은 곳 장부는 그대로 두고(휴지통으로 보내지 않는다) 모을 곳 옆에도 한 벌 둔다
            self.keep_aside(op, '모두 담지 못했습니다 — ' + ' · '.join(gaps[:4]))
            return
        if self.mode == 'move':
            self.trash_src(src, h, against=(dst,), meta_to=dst)

    def keep_aside(self, op: dict, why: str) -> None:
        """합치지 못한(또는 다 담지 못한) 장부 — 모을 곳 옆에 'name (from <받은 곳>).xlsx' 로 한 벌 복사해 두고, 받은 곳 것은 그대로 둔다
        (옮기기여도 휴지통으로 보내지 않는다 · 옮기지 않는다)."""
        aside = from_name(op['dst'], op['label'])
        log('장부를 다 합치지 못해 옆에도 둡니다(받은 곳 것은 그대로) — %s → %s (%s)' % (op['src'], os.path.basename(aside), why), 'warning')
        placed = self.place(op, aside, copy_only=True)
        if placed:
            self.c['kept_as'] += 1
        if self.mode == 'move':
            self.keep_src(op['src'], '장부를 다 합치지 못했습니다')
        emit('xlsx', target=op['dst'], source=op['src'], merged_rows=0, kept_as=aside, why=why)

    def carry_dirs(self) -> None:
        """받은 곳 폴더의 확장 속성(TwitterCollector 의 com.hanishiki.profile_url / banner_url 등)을 모을 곳의 같은 폴더로 — 없는 것만 단다
        (값이 다른 것은 덮지 않고 알린다). 일지(xattr)에 적어 되돌릴 때 뗀다(검토 9회차: 옮기기의 rmdir 이 그것들을 아주 지웠다)."""
        differ = []
        for sd in sorted(self.p.dirmap):
            if STOP.is_set():
                return
            td = self.p.dirmap[sd]
            try:
                if not org.xattrs(sd):
                    continue
                self.ensure_dir(td)
                added, dif = org.carry_xattrs(sd, td)
            except OSError as ex:
                self.err('폴더의 확장 속성을 모을 곳에 옮기지 못했습니다 — %s (%s)' % (sd, ex.strerror or ex))
                continue
            if added:
                self.j.once('xattr', dst=td, names=_vh(added))
                self.c['dir_meta'] += 1
            if dif:
                differ.append('%s (%s)' % (sd, ', '.join(dif[:3])))
        if differ:
            log('모을 곳 폴더에 다른 값이 이미 있어 받은 곳 폴더의 확장 속성 %d곳을 덮지 않았습니다(받은 곳 폴더는 그대로 둡니다) — %s'
                % (len(differ), ' · '.join(differ[:4])), 'warning')

    def remove_empty_dirs(self) -> None:
        """옮기기 — 비게 된 받은 곳의 폴더만 지운다(rmdir 은 빈 폴더만 지운다 · 통째로 지우지 않는다). 받은 곳 맨 위는 둔다."""
        for s in self.p.alive:
            try:
                names = os.listdir(s['path'])
            except OSError:
                continue
            for n in sorted(names):
                c, _kind = platform_child(s['path'], n)   # ★ 걸은 플랫폼 폴더만 — 안의 다른 탭 뿌리는 건드리지 않는다
                top = os.path.join(s['path'], n)
                if n.startswith('.') or not c or c not in self.p.cfg['platforms'] or os.path.islink(top) or not os.path.isdir(top):
                    continue
                for dirpath, _dn, _fn in os.walk(top, topdown=False):
                    if os.path.islink(dirpath):
                        continue
                    # ★ 폴더의 확장 속성(프로필 주소 등) — rmdir 은 휴지통으로 가지 않고 아주 지운다. 모을 곳의 같은 폴더에 같은 값으로
                    #   모두 있을 때만 지우고, 그 값을 일지(rmdir)에 적어 되돌릴 때 다시 단다. 아니면 빈 폴더를 그대로 둔다(검토 9회차)
                    try:
                        if os.listdir(dirpath):
                            continue
                        xa = org.xattrs(dirpath)
                    except OSError:
                        continue
                    if xa:
                        td = self.p.dirmap.get(dirpath)
                        if not td or org.xattr_diff(dirpath, td):
                            log('폴더의 확장 속성(프로필 주소 등)이 모을 곳 폴더에 없거나 달라 빈 폴더를 그대로 둡니다 — %s' % dirpath, 'warning')
                            continue
                    try:
                        os.rmdir(dirpath)
                    except OSError:
                        continue
                    if xa:
                        self.j.once('rmdir', src=dirpath, xattrs={n: base64.b64encode(v).decode('ascii') for n, v in xa.items()})
                    else:
                        self.j.once('rmdir', src=dirpath)
                    self.c['rmdir'] += 1


def _lock_all(r: Runner, plats) -> tuple:
    """플랫폼마다 <모을 곳>/<플랫폼>/.hanishiki_consolidate.lock 에 flock — (열린 파일들, 까닭 | '')."""
    files = []
    for plat in plats:
        tplat = r.p.dirs.resolve(r.target, plat)
        r.ensure_dir(tplat)
        path = os.path.join(tplat, LOCK_NAME)
        existed = os.path.lexists(path)
        try:
            f = open(path, 'a')
        except OSError as ex:
            return files, ('%s(읽기 전용 디스크 · 권한 없음) — %s' % (org.CANT_WRITE, tplat)) if org._cant_write(ex) else str(ex)
        files.append(f)
        if not existed:
            r.j.once('lock', dst=path)
        lk = org.try_flock(f)
        if lk == 'busy':
            return files, '다른 합치기가 같은 곳(%s)을 쓰고 있습니다 — 끝난 뒤 다시 하십시오' % tplat
        if lk == 'nolock':
            log('이 디스크는 잠금을 지원하지 않아 잠금 없이 합칩니다(같은 곳에 다른 합치기를 함께 돌리지 마십시오) — %s' % tplat, 'warning')
        elif lk == 'readonly':
            return files, '%s(읽기 전용 디스크 · 권한 없음) — %s' % (org.CANT_WRITE, tplat)
        elif lk:
            return files, '모을 곳을 잠그지 못했습니다 — %s' % lk
    return files, ''


def _unlock(files) -> None:
    for f in files:
        try:
            f.close()
        except OSError:
            pass


def _finish(ok: bool, counts: dict, why: str = '', **kw) -> dict:
    ev = dict(ok=ok, counts=counts, **kw)
    if why:
        ev['why'] = why
    emit('done', **ev)
    return ev


_DID_OPS = ('copy', 'move', 'merge', 'union', 'trash')


def _journal_did(jpath: str) -> bool:
    """이 판(앞의 끊긴 부분 포함)이 모을 곳에 무엇을 두었나 — 일지의 끝난 놓기 · 장부 합치기 · 숨은 장부 · 옮기기의 휴지통.
    ★ 이어 하기의 숫자는 이번 부분의 것뿐이다 — 'done' 전에 끊긴 판을 이어 하면 0 이라 화면이 '한 일 없음' 으로 보았다(검토 6회차)."""
    _metas, ents = read_journal(jpath)
    return any(e.get('state') == 'done' and not e.get('undone') and e.get('op') in _DID_OPS for e in ents.values())


def _run_info(cfg: dict, plan=None, jpath: str = '') -> dict:
    """화면이 '마지막 합치기' 로 적어 둘 것 — 이 판의 받은 곳 · 플랫폼(이어 하기는 기록의 것)과 홈(탭 경로의 '~' 를 풀어 견주게).
    '저장 경로 바꾸기' 는 이것으로 이 판의 받은 곳을 쓰던 탭만 고친다(검토 2026-12-11).
    ★ sources 는 이 부분이 실제로 걸은 곳만 — 빠진 디스크 · 읽지 못한 곳은 skipped 로 따로(검토 6회차: 걷지 않은 NAS 를 쓰던 탭 ·
      감시까지 모을 곳으로 바꿔, 그 NAS 의 장부 · 표시 없이 처음부터 다시 받았다). 이어 하기는 마지막 부분이 다시 걷는다 — 그때
      빠진 곳은 다 합치지 못했으니 뺀다. did — 일지 전체로 잰 '모을 곳에 둔 것이 있나'."""
    walked = plan.walked if plan is not None else (cfg.get('sources') or [])
    info = {'sources': [s['path'] for s in walked], 'platforms': list(cfg.get('platforms') or []),
            'home': os.path.expanduser('~'), 'mode': 'move' if cfg.get('mode') == 'move' else 'copy'}
    if plan is not None:
        seen = {s['path'] for s in walked}
        info['skipped'] = [s['path'] for s in cfg.get('sources') or [] if s['path'] not in seen]
    if jpath:
        info['did'] = _journal_did(jpath)
    return info


def cmd_plan(cfg: dict) -> dict:
    p = build_plan(cfg)
    emit('plan', **p.event())
    if p.stopped:
        return _finish(False, {}, p.why, cmd='plan', stopped=True, planStop=True)
    return _finish(p.ok, p.totals, p.why, cmd='plan')


def _abandon_new(t: str, jpath: str) -> bool:
    """잠그지 못한 새 판 — 그 일지가 적은 만든 폴더 · 잠금 파일(빈 것만)을 거꾸로 치우고 일지를 지운다. 남은 것이 있으면 True."""
    _metas, ents = read_journal(jpath)
    _unlink_quiet(jpath)
    left = False
    for seq in sorted(ents, reverse=True):
        e = ents[seq]
        d = e.get('dst') or ''
        if e.get('state') != 'done' or not d:
            continue
        try:
            if e.get('op') == 'lock':
                st = os.lstat(d)
                if os.path.basename(d) == LOCK_NAME and stat.S_ISREG(st.st_mode) and st.st_size == 0 and contains(t, d):
                    os.unlink(d)
                else:
                    left = True
            elif e.get('op') == 'mkdir':
                if os.path.normpath(d) == os.path.normpath(t):
                    try:
                        os.rmdir(os.path.join(t, WORK_DIR))   # 일지 폴더(비었을 때만) — 모을 곳을 이 판이 만들었다
                    except OSError:
                        pass
                os.rmdir(d)
            else:
                left = True
        except FileNotFoundError:
            continue
        except OSError:
            left = True
    return left


def cmd_run(cfg: dict, run_id: str = '', resume_path: str = '', pre_counts=None) -> dict:
    p = build_plan(cfg)
    emit('plan', **p.event())
    if not p.ok:
        # ★ 미리 살피는 중의 멈춤 — 미리 본 숫자(p.totals)는 이 판이 한 것이 아니다. 숫자 없이 planStop 으로 알린다(화면이 '끝(문제 있음)' ·
        #   100% · 미리 본 '같음' 수를 보였다 — 검토 9회차)
        counts = {} if p.stopped else p.totals
        extra = {'planStop': True, 'stopped': True} if p.stopped else {}
        if resume_path:   # 이어 하기 — 그 판을 그대로(멈춘 판으로) 둔다
            extra['stopped'] = True
            return _finish(False, counts, p.why, cmd='resume', runId=run_id, **extra)
        return _finish(False, counts, p.why, cmd='run', **extra)
    t = cfg['target']
    if not os.path.isdir(t):
        try:
            os.mkdir(t)   # 맨 위 하나만 — 바로 위 폴더가 있을 때(build 가 보았다). 깊은 경로를 통째로 만들지 않는다
            made_target = True
        except OSError as ex:
            if resume_path:   # 이어 하기 — 그 판을 그대로(멈춘 판으로) 둔다
                return _finish(False, p.totals, '모을 곳을 만들지 못했습니다 — %s' % (ex.strerror or ex), cmd='resume',
                               runId=run_id, stopped=True)
            return _finish(False, p.totals, '모을 곳을 만들지 못했습니다 — %s' % (ex.strerror or ex), cmd='run')
    else:
        made_target = False
    if not resume_path and run_id and os.path.lexists(os.path.join(t, WORK_DIR, run_id + '.jsonl')):
        return _finish(False, p.totals, '같은 runId 의 기록이 이미 있습니다 — 이어 하려면 resume 으로', cmd='run')
    run_id = run_id or new_run_id()
    while not resume_path and os.path.lexists(os.path.join(t, WORK_DIR, run_id + '.jsonl')):
        run_id = new_run_id()
    jpath = resume_path or os.path.join(t, WORK_DIR, run_id + '.jsonl')
    j = Journal(jpath)
    ents = {}
    if resume_path:
        metas, ents = read_journal(jpath)
        j.seq = max(ents) if ents else 0
    else:
        j.put(op='run', state='start', run=run_id, cfg=cfg)
    j.sync()
    if made_target:
        j.once('mkdir', dst=t)
    r = Runner(p, run_id, j, ents)
    r.c['marks'] += (pre_counts or {}).get('marks', 0)   # 이어 하기가 맞추며 옮긴 걸음 표시
    plats = sorted({op['plat'] for op in p.ops})
    try:
        locks, why = _lock_all(r, plats)
    except OSError as ex:   # 플랫폼 폴더를 만들지 못함(읽기 전용 · 권한) — 잠그지 못한 것과 같이
        locks, why = [], ('%s(읽기 전용 디스크 · 권한 없음) — %s' % (org.CANT_WRITE, t)) if org._cant_write(ex) else str(ex.strerror or ex)
    if why:
        _unlock(locks)
        if resume_path:
            # ★ 이어 하기 — 끊긴 판의 일지에 '끝남' 을 적지 않는다(검토 7회차: 잠금이 잡혀 있거나 쓸 수 없을 때 이어 하기를 누르면 그 판이
            #   '끝남' 으로 적혀 다시는 이어 할 수 없었고, 화면도 이어 하기 단추를 껐다). 멈춘 판 그대로 — 화면은 이어 하기를 그대로 둔다
            j.close()
            return _finish(False, r.c, why + ' — 이 판은 그대로 두었습니다(풀린 뒤 이어 하기로 마저)', cmd='resume', runId=run_id,
                           stopped=True, **_run_info(cfg, p, jpath))
        # ★ 새 판 — 시작하지 못했다. 'start' 를 알리기 전이다(화면은 앞의 '마지막 합치기' 를 그대로 둔다). 이 판이 만든 폴더 · 잠금 파일을
        #   치우고 기록을 지운다(empty). 치우지 못한 것이 남으면 기록을 '끝남(abandoned)' 으로 남긴다 — 그래도 화면에는 빈 판으로
        #   알린다(되돌릴 것은 빈 폴더 · 잠금 파일뿐)
        j.close()
        if _abandon_new(t, jpath):
            j2 = Journal(jpath)
            j2.put(op='run', state='done', run=run_id, abandoned=why)
            j2.close()
        return _finish(False, r.c, why, cmd='run', empty=True)
    # ★ 잠근 바로 뒤에 알린다 — 앱이 끝나거나(도우미를 내림) 멈춤이 늦어 'done' 이 오지 않아도 화면이 이 판을 '멈춘 마지막 합치기'
    #   로 적어 둔다(검토 2026-12-11: 끊긴 판 대신 앞 판을 이어 하기 · 되돌리기 했다). 잠그기 전에 알리면 잠그지 못한 새 판이 앞의
    #   마지막 합치기를 갈아 치웠다(검토 7회차)
    emit('start', runId=run_id, cmd='resume' if resume_path else 'run', target=t, **_run_info(cfg, p, jpath))
    stopped = False
    try:
        log('합치기 시작 — 파일 %d개 · %s (%s)' % (r.files_total, _gb(r.bytes_total), '옮기기' if p.mode == 'move' else '복사'))
        for op in p.ops:
            if STOP.is_set() or r.halt:
                break
            try:
                r.run_op(op)
            except HashMismatch as ex:
                r.c['kept_source'] += 1
                r.err('복사한 것이 받은 곳과 다릅니다(SHA-256) — 받은 곳을 그대로 둡니다 · %s' % ex)
            except InterruptedError:
                break
            except OSError as ex:
                r.err('%s — %s' % (op['src'], ex.strerror or ex))
            except Exception as ex:   # noqa: BLE001
                # ★ 파일 하나의 뜻밖의 문제(깨진 장부의 ParseError · zlib.error …)가 판 전체를 죽이지 않게 — 받은 곳 것은 그대로 두고
                #   (휴지통으로 보내지 않는다) 세고 다음 파일로. 예전엔 'done' 없이 죽어 뒤의 파일을 모두 건너뛰고, 이어 하기도 같은
                #   파일에서 다시 죽었다(검토 2026-12-11)
                if p.mode == 'move' and os.path.lexists(op['src']):
                    r.c['kept_source'] += 1
                r.err('처리하지 못해 받은 곳에 그대로 둡니다 — %s (%s: %s)' % (op['src'], type(ex).__name__, str(ex)[:200]), 'error')
            r.files_done += 1
            r.space_check()
            r.progress()
        stopped = STOP.is_set() or bool(r.halt)
        if not stopped:
            r.carry_dirs()   # 폴더의 확장 속성(검토 9회차)
            stopped = STOP.is_set()
        if p.mode == 'move' and not stopped:
            r.retarget_staged()   # 못 옮긴 캡쳐의 옆 기록 — 옮긴 받은 곳 → 모을 곳(검토 10회차)
            r.remove_empty_dirs()
        r.progress(force=True)
    finally:
        _unlock(locks)
    if not stopped:
        j.put(op='run', state='done', run=run_id, counts=r.c)
    j.close()
    if not stopped and j.real == 0 and j.made == 0 and not resume_path:
        # 한 일이 없는 판(다시 돌림) — 기록을 남기면 '마지막 합치기 되돌리기' 가 빈 판을 가리킨다. ★ 지운 판의 runId 는 돌려주지
        #   않는다(empty) — 화면은 앞의 '마지막 합치기' 를 그대로 둔다(지운 기록을 가리키면 되돌리기가 늘 실패했다 — 검토 2026-12-11)
        _unlink_quiet(jpath)
        return _finish(r.c['errors'] == 0, r.c, '' if not r.c['errors'] else '문제 %d개 — 로그를 보십시오' % r.c['errors'],
                       cmd='run', empty=True)
    if r.halt:
        return _finish(False, r.c, r.halt, cmd='run', runId=run_id, stopped=True, **_run_info(cfg, p, jpath))
    if STOP.is_set():
        return _finish(False, r.c, '중지했습니다 — 이어 하기로 끝낼 수 있습니다', cmd='run', runId=run_id, stopped=True, **_run_info(cfg, p, jpath))
    return _finish(r.c['errors'] == 0, r.c, '' if not r.c['errors'] else '문제 %d개 — 로그를 보십시오' % r.c['errors'],
                   cmd='resume' if resume_path else 'run', runId=run_id, **_run_info(cfg, p, jpath))


def _find_journal(target: str, run_id: str, want: str):
    """want='resume' — 끝나지 않은 기록, 'undo' — 되돌리지 않은 가장 새 기록. (경로, 머리 기록들, 기록들) 또는 None.
    ★ 되돌리다 멈춘 판('undo partial')은 되돌리기가 다시 집는다(이어서 되돌린다). 이어 하기는 집지 않는다 — 반쯤 되돌린 판을
      다시 합치면 되돌린 것과 합친 것이 섞인다."""
    for path in journals(target):
        rid = os.path.basename(path)[:-len('.jsonl')]
        if run_id and rid != run_id:
            continue
        metas, ents = read_journal(path)
        undone = any(m.get('op') == 'undo' and m.get('state') == 'done' for m in metas)
        undoing = any(m.get('op') == 'undo' for m in metas)
        finished = any(m.get('op') == 'run' and m.get('state') == 'done' for m in metas)
        if undone or (want == 'resume' and (finished or undoing)):
            if run_id:
                return None
            continue
        return path, metas, ents
    return None



def _journal_plats(t: str, ents: dict) -> list:
    """일지가 모을 곳에 둔 자리들의 맨 위 폴더(플랫폼 — 실제 글자 그대로). 잠금 파일 자리를 찾는 데 쓴다."""
    out = set()
    for e in ents.values():
        d = e.get('dst') or ''
        if not d or e.get('op') in ('trash', 'rmdir'):
            continue
        rel = os.path.relpath(d, t)
        if rel == '.' or rel.startswith('..'):
            continue
        out.add(rel.split(os.sep)[0])
    return sorted(out)


def _lock_existing(t: str, ents: dict) -> tuple:
    """이 판이 쓴 플랫폼 폴더의 '있는' 잠금 파일만 잡는다(새로 만들지 않는다 — 되돌린 뒤 남지 않게). (열린 파일들, 잡혀 있으면 까닭 | '').
    열 수 없는 잠금 파일(읽기 전용)은 건너뛴다 — 맞추기 · 되돌리기는 그 플랫폼 폴더에 새로 쓰지 않거나, 써 보아야 안다."""
    locks = []
    for plat in _journal_plats(t, ents):
        lp = os.path.join(t, plat, LOCK_NAME)
        if not os.path.isfile(lp):
            continue
        try:
            f = open(lp, 'a')
        except OSError:
            continue
        locks.append(f)
        if org.try_flock(f) == 'busy':
            _unlock(locks)
            return [], '다른 합치기가 같은 곳(%s)을 쓰고 있습니다 — 끝난 뒤 다시 하십시오' % os.path.join(t, plat)
    return locks, ''


def _side_rec(side: str) -> dict:
    """못 옮긴 캡쳐의 옆 기록({dest, url, …}) — 없거나 읽지 못하면 {}."""
    try:
        with open(side, encoding='utf-8') as f:
            rec = json.load(f)
    except (OSError, ValueError):
        return {}
    return rec if isinstance(rec, dict) else {}


def _side_dest(side: str) -> str:
    d = _side_rec(side).get('dest')
    return d if isinstance(d, str) else ''


def _reconcile(t: str, j, ents: dict, hc, for_undo: bool = False) -> tuple:
    """끊긴 판의 'start' · 'ready' 일을 맞춘다 — 이름을 이미 달았으면(같은 지문) 'done', 아니면 'void'(임시 파일 지움).
    이어 하기 · 되돌리기가 함께 쓴다(검토 7회차: 되돌리기가 이것 없이 'done' 만 보아 끊긴 일의 파일을 모을 곳 · 휴지통에 둔 채
    '되돌림' 으로 적었다). (맞춘 수, 맞추지 못한 [(seq, 까닭)], 찾지 못한 받은 곳 파일 [경로]).
    for_undo — 되돌리기: 다른 디스크 옮기기에서 받은 곳 것이 그대로면 휴지통으로 보내 마저 하지 않는다(되돌리기가 사본만 치운다).
    디스크 문제(OSError)는 버리지 않고 남긴다(맞추지 못함 — 되돌리기는 이어 하기를 먼저 하라고 알린다). 이어 하기는 예전처럼 버린다."""
    fixed, unresolved, lost = 0, [], []
    for seq in sorted(ents):
        e = ents[seq]
        if e.get('state') not in ('start', 'ready'):
            continue
        op, src, dst, h = e.get('op'), e.get('src', ''), e.get('dst', ''), e.get('hash', '')
        try:
            tmp = e.get('tmp') or ''
            for x in ((tmp, tmp + ROWS_TMP, tmp + DIM_TMP) if tmp else ()):   # ★ 장부를 흘려 쓰던 줄 임시 파일(.rows)도 — 검토 8회차
                if os.path.basename(x).startswith('.cons-') and contains(t, os.path.dirname(x)) \
                        and os.path.isfile(x) and not os.path.islink(x):   # 우리 임시 파일만(모을 곳 안 · 보통 파일)
                    _unlink_quiet(x)
            if op in ('copy', 'move'):
                rec = e.get('trash') or ''   # 휴지통으로 보내기 전에 적어 둔 자리(보낸 뒤 끊겼을 수 있다)
                rec_ok = op == 'move' and rec and not os.path.lexists(src) and os.path.isfile(rec) \
                    and not os.path.islink(rec) and hc.hash(rec) == h
                if dst and os.path.isfile(dst) and not os.path.islink(dst) and hc.hash(dst) == h:
                    trash = ''
                    if op == 'move' and e.get('how') == 'copy' and os.path.isfile(src) and hc.hash(src) == h \
                            and not same_file(src, dst) and not contains(t, src):
                        # ★ Runner.attempt 와 같은 규칙 — 모을 곳의 사본에 확장 속성(파인더 설명 · 글 주소 · EXIF 표시)이 다 옮겨졌을
                        #   때만 받은 곳 것을 휴지통으로. 아니면 그것이 그 값을 가진 유일한 파일이다: 두고 알린다(검토 10회차)
                        lost_x = [] if for_undo else org.xattr_diff(src, dst)
                        if lost_x:
                            log('받은 곳에 그대로 둡니다 — %s (확장 속성(파인더 설명 · 글 주소 · EXIF 표시)을 모을 곳의 사본에 옮기지 '
                                '못했습니다(%s))' % (src, ', '.join(lost_x[:4])), 'warning')
                        elif not for_undo:
                            trash = to_trash(src, lambda cand, s=seq: j.put(seq=s, trash=cand))
                    elif rec_ok:
                        trash = rec
                    j.put(seq=seq, state='done', trash=trash, resumed=True)
                    j.real += 1
                    fixed += 1
                elif rec_ok:
                    # ★ 받은 곳 것은 휴지통에 있는데 모을 곳의 사본이 없거나 바뀌었다 — 버리면 그 파일이 휴지통에만 남는다. 그 자리를
                    #   적어 'done' 으로(되돌리기가 제자리로 · 모을 곳의 바뀐 것은 두고 알린다)
                    j.put(seq=seq, state='done', trash=rec, resumed=True)
                    j.real += 1
                    fixed += 1
                else:
                    if op == 'move' and src and not os.path.lexists(src):
                        lost.append(src)
                        log('옮기다 끊긴 파일을 받은 곳 · 모을 곳 · 적어 둔 휴지통 자리에서 찾지 못했습니다 — %s' % src, 'warning')
                    j.void(seq, resumed=True)
            elif op in ('merge', 'union'):
                # ★ 바꿔 끼우기 전에 적은 지문(ready)과 지금 장부가 같을 때만 '끝남' — 예전엔 '원본과 다르면 끝남' 으로 보아, 멈춘 사이
                #   수집기가 쓴 장부를 이 판이 합친 것으로 적고 되돌리기가 그 위에 원본을 덮었다(검토 5회차). 다르면 버린다
                #   (새 미리 보기가 받은 곳 장부를 지금 장부에 다시 합친다)
                ah = e.get('after') if e.get('state') == 'ready' else ''
                if ah and dst and os.path.isfile(dst) and not os.path.islink(dst) and hc.hash(dst) == ah:
                    j.put(seq=seq, state='done', after=ah, resumed=True)
                    j.real += 1
                    fixed += 1
                else:
                    j.void(seq, resumed=True)
            elif op == 'trash':
                # ★ 받은 곳의 파일을 휴지통으로 보내다 끊겼다 — start 에 적어 둔 자리(dst)에 같은 지문으로 있고 받은 곳에 없으면 보낸 것이다.
                #   '끝남' 으로 그 자리를 적어 되돌리기가 돌려놓게 한다(검토 6회차: 버려서 그 파일이 휴지통에만 남았다)
                if dst and not os.path.lexists(src) and os.path.isfile(dst) and not os.path.islink(dst) and hc.hash(dst) == h:
                    j.put(seq=seq, state='done', dst=dst, resumed=True)
                    j.real += 1
                    fixed += 1
                else:
                    if not os.path.lexists(src):
                        lost.append(src)
                        log('휴지통으로 보내다 끊긴 파일을 받은 곳에서도, 적어 둔 휴지통 자리에서도 찾지 못했습니다 — %s' % src, 'warning')
                    j.void(seq, resumed=True)
            elif op == 'staged':
                # 못 옮긴 캡쳐의 옆 기록을 고치다 끊겼다 — 이미 새 자리로 적혀 있으면 끝난 것으로(되돌리기가 예전 값으로 돌리게)
                if _side_dest(src) == dst:
                    j.put(seq=seq, state='done', resumed=True)
                    j.real += 1
                    fixed += 1
                else:
                    j.void(seq, resumed=True)
            elif op == 'mark':
                # 걸음 표시를 이 판 폴더로 옮기다 끊겼다 — 옮겨졌으면 끝난 것으로(되돌리기가 돌려놓게)
                if dst and os.path.isfile(dst) and not os.path.lexists(src):
                    j.put(seq=seq, state='done', resumed=True)
                    j.real += 1
                else:
                    j.void(seq, resumed=True)
            else:
                j.void(seq, resumed=True)
        except OSError as ex:
            if for_undo:
                unresolved.append((seq, '%s (%s)' % (src or dst, ex.strerror or ex)))
            else:
                j.void(seq, resumed=True, why=str(ex))
    j.sync()
    return fixed, unresolved, lost


def _journal_state(target: str, run_id: str):
    """그 판의 일지가 지금 어떤가 — None(일지 없음) 또는 (경로, 머리 기록들, {'finished', 'undone', 'undoing'})."""
    path = os.path.join(target, WORK_DIR, run_id + '.jsonl')
    if not os.path.isfile(path):
        return None
    metas, _ents = read_journal(path)
    return path, metas, {'finished': any(m.get('op') == 'run' and m.get('state') == 'done' for m in metas),
                         'undone': any(m.get('op') == 'undo' and m.get('state') == 'done' for m in metas),
                         'undoing': any(m.get('op') == 'undo' for m in metas)}


def cmd_resume(cfg: dict) -> dict:
    t = cfg['target']
    found = _find_journal(t, cfg.get('runId') or '', 'resume')
    if not found and cfg.get('runId'):
        # ★ 화면이 적어 둔 판이 이어 할 것이 아니다 — 끝났거나(앱이 끝나며 마지막 'done' 을 받지 못함) 되돌렸거나 일지가 없다. 그 판의 진짜
        #   상태(finished · undone · 일지로 잰 did)를 runId 와 함께 돌려준다 — 화면이 이어 하기를 끄고 한 일(did)을 맞춘다(검토 9회차:
        #   이어 하기가 늘 켜진 채 늘 실패했고, 저장 경로 바꾸기가 '둔 것이 없다' 로 막혔다)
        rid = cfg['runId']
        st = _journal_state(t, rid)
        if st is None:
            return _finish(False, {}, '이 합치기의 기록이 모을 곳에 없습니다 — 이어 하거나 되돌릴 것이 없습니다', cmd='resume', runId=rid,
                           gone=True, finished=True, undone=True, did=False)
        path, metas, flags = st
        meta = next((m for m in metas if m.get('op') == 'run' and m.get('state') == 'start'), None)
        rcfg = norm_cfg((meta or {}).get('cfg') or {})
        why = ('이 합치기는 이미 되돌렸습니다' if flags['undone'] else
               '이 합치기는 되돌리는 중에 멈췄습니다 — 되돌리기를 다시 누르면 이어서 되돌립니다' if flags['undoing'] else
               '이 합치기는 이미 끝나 있었습니다(앱이 끝나며 마지막 알림을 받지 못함) — 기록을 맞췄습니다')
        return _finish(False, {}, why, cmd='resume', runId=rid, finished=True, undone=flags['undone'], did=_journal_did(path),
                       **{k: v for k, v in _run_info(rcfg, None, '').items() if k != 'did'})
    if not found:
        return _finish(False, {}, '이어 할 합치기가 없습니다', cmd='resume')
    path, metas, ents = found
    run_id = os.path.basename(path)[:-len('.jsonl')]
    meta = next((m for m in metas if m.get('op') == 'run' and m.get('state') == 'start'), None)
    if not meta:
        return _finish(False, {}, '기록의 머리를 읽지 못했습니다 — %s' % path, cmd='resume')
    rcfg = norm_cfg(meta.get('cfg') or {})
    rcfg['target'] = t
    org._ROOT_STATE.clear()
    if not org.root_state(t)[0]:
        return _finish(False, {}, org.root_state(t)[1], cmd='resume')
    # ★ 다른 도우미(멈춤이 늦어 내린 앞 도우미 · 다른 맥)가 이 판의 자리를 쓰는 동안 맞추지 않는다 — 있는 잠금 파일만 잡아 본다.
    #   잡혀 있으면 이 판을 그대로(이어 할 수 있게) 둔다(검토 7회차)
    locks, busy = _lock_existing(t, ents)
    if busy:
        return _finish(False, {}, busy, cmd='resume', runId=run_id, stopped=True, **_run_info(rcfg, None, path))
    # ★ 끊긴 일 맞추기 — 반쯤 한 것을 끝내거나(이미 이름을 달았으면) 버린다(임시 파일 지움). 나머지는 새 미리 보기가 다시 센다
    j = Journal(path)
    j.seq = max(ents) if ents else 0
    try:
        fixed, _unresolved, _lost = _reconcile(t, j, ents, Plan(rcfg))
    except BaseException:
        _unlock(locks)
        raise
    # ★ 걸음 표시 — 이 판이 놓은(끝낸 · 방금 맞춘) 모든 파일 · 장부의 계정 표시를 옮긴다(검토 4회차). 지금 판은 놓기 전에 옮기지만,
    #   옛 판이나 'mark' 를 적기 전에 끊긴 판은 표시가 보탠 것 옆에 남아 있다. 새 계획은 그 파일을 '같음' · 보탤 줄 0 으로 보아
    #   다시 옮기지 않으므로 여기서 한다. 이미 옮겼으면 찾을 것이 없다(두 번 옮기지 않는다).
    try:
        _, ents = read_journal(path)
        pc = {'marks': 0}
        parker = Parker(t, run_id, j, pc, lambda msg, level='warning': log(msg, level))
        for seq in sorted(ents):
            e = ents[seq]
            dst = e.get('dst', '')
            if e.get('state') != 'done' or not dst or not _resume_parks(e) or not os.path.lexists(dst):
                continue
            try:
                parker.touched(dst)
            except OSError as ex:
                log('걸음 표시를 옮기지 못했습니다(다음 수집이 일찍 멈출 수 있습니다) — %s (%s)' % (dst, ex.strerror or ex), 'warning')
    finally:
        _unlock(locks)   # cmd_run 이 다시 잡는다(그 사이 다른 것이 잡으면 이 판을 이어 할 수 있게 둔 채 멈춤으로 알린다)
    j.close()
    if fixed:
        log('끊긴 자리 %d곳을 마저 맞췄습니다' % fixed)
    if pc['marks']:
        log('끊긴 판이 놓은 것 옆의 걸음 표시 %d개를 이 판 폴더로 옮겼습니다' % pc['marks'])
    return cmd_run(rcfg, run_id, path, pre_counts=pc)


def _resume_parks(e: dict) -> bool:
    """이어 하기 — 끝난 일지 항목이 걸음 표시를 버리게 하나(Runner.parks · merge 의 added · union 과 같은 규칙).
    park 를 적지 않은 옛 일지는 이름 · 보탠 줄로 가린다."""
    op = e.get('op')
    if op not in ('copy', 'move', 'merge', 'union'):
        return False
    if 'park' in e:
        return bool(e['park'])
    if op == 'merge':
        return e.get('added', 1) != 0
    if op == 'union':
        return False   # 숨은 장부 — 실행과 같은 규칙(Runner.union 은 표시를 옮기지 않는다)
    n = os.path.basename(e.get('dst', ''))
    return name_class(n) in PARK_CLS and not (n.endswith(').xlsx') and ' (from ' in n)


UNDO_TMP = '.cons-undo-'
UNDO_STOPPED = '되돌리기를 멈췄습니다 — 다시 누르면 이어서 되돌립니다'
UNDO_RETRY = '되돌리지 못한 것 %d개(잠깐의 문제) — 다시 누르면 이어서 되돌립니다'


def _sweep_undo_tmps(dirs) -> int:
    """되돌리기가 쓰다 남긴 숨은 임시 파일(.cons-undo-<pid>.part)만 지운다 — 멈춤 · 내림 · 전원으로 남은 것. 보통 파일만."""
    n = 0
    for d in sorted(dirs):
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for x in names:
            if x.startswith(UNDO_TMP) and x.endswith('.part'):
                p = os.path.join(d, x)
                if os.path.isfile(p) and not os.path.islink(p):
                    _unlink_quiet(p)
                    n += 1
    return n


def cmd_undo(cfg: dict) -> dict:
    t = cfg['target']
    found = _find_journal(t, cfg.get('runId') or '', 'undo')
    if not found:
        return _finish(False, {}, '되돌릴 합치기가 없습니다', cmd='undo')
    path, metas, ents = found
    run_id = os.path.basename(path)[:-len('.jsonl')]
    # ★ 그 판의 받은 곳 · 플랫폼 · 방식 · 모을 곳 — 앱이 되돌린 뒤 모을 곳을 쓰는 内閣会 감시를 잠시 멈추고 '새 트윗 확인' 의 기억을 지운다(검토 10회차)
    rmeta = next((m for m in metas if m.get('op') == 'run' and m.get('state') == 'start'), None)
    uinfo = dict({k: v for k, v in _run_info(norm_cfg((rmeta or {}).get('cfg') or {}), None, '').items() if k != 'did'}, target=t)
    org._ROOT_STATE.clear()
    ok, why = org.root_state(t)
    if not ok:
        return _finish(False, {}, why, cmd='undo')
    again = any(m.get('op') == 'undo' and m.get('state') == 'partial' for m in metas)
    c = {'restored': 0, 'removed': 0, 'conflicts': 0, 'errors': 0, 'marks': 0}
    hc = Plan({'target': t, 'mode': 'copy', 'sources': [], 'platforms': list(CANON)})
    # 같은 장부의 기록끼리 묶는 열쇠 — 큰/작은 글자를 가리지 않는 모을 곳이면 'Alice/…' 와 'alice/…' 가 한 장부다
    ci = case_insensitive(t)

    def ukey(p: str) -> str:
        k = _nfc(p)
        return k.lower() if ci else k
    conflicts = []
    failed_accts = set()   # 되돌리지 못한 것이 남은 계정 — 그 계정의 걸음 표시는 돌려놓지 않는다(보탠 줄 · 파일이 남았다)

    def conflict(msg: str, p: str, acct_of: str = '') -> None:
        c['conflicts'] += 1
        conflicts.append({'path': p, 'why': msg})
        emit('conflict', src=p, dst='', why=msg)
        if acct_of:
            failed_accts.add(acct_key(t, acct_of))
        if c['conflicts'] <= 20:
            log('되돌리지 못함 — %s (%s)' % (p, msg), 'warning')

    def same(p: str, h: str) -> bool:
        try:
            st = os.lstat(p)
            return stat.S_ISREG(st.st_mode) and hc.hash(p, st) == h
        except OSError:
            return False

    def discard(p: str) -> None:
        """★ 되돌리기는 무엇도 아주 지우지 않는다 — 이 판이 만든 사본도 휴지통으로(검토 2026-12-11: unlink 로 유일한 사본을 지웠다).
        이미 휴지통 안이면 그대로 둔다. 휴지통으로 못 보내면 OSError — 그 파일은 그대로 남는다."""
        if not _in_trash(p):
            to_trash(p)

    def put_back(frm: str, to: str, h: str) -> bool:
        """frm → to(없을 때만). 같은 디스크면 이름 바꾸기, 아니면 복사 · 확인 뒤 frm 을 휴지통으로(지우지 않는다).
        False — 지문이 다르거나 그 사이 to 가 생김(고칠 수 없는 것: 알린다). OSError — 디스크 · 멈춤(InterruptedError) 같은
        잠깐의 문제(다시 누르면 이어서). ★ 임시 파일은 어느 쪽이든 남기지 않는다."""
        os.makedirs(os.path.dirname(to), exist_ok=True)
        if os.lstat(frm).st_dev == os.stat(os.path.dirname(to)).st_dev:
            try:
                return org.publish(frm, to)
            except OSError as ex:
                if ex.errno != errno.EXDEV:
                    raise
        tmp = os.path.join(os.path.dirname(to), '%s%d.part' % (UNDO_TMP, os.getpid()))
        _unlink_quiet(tmp)
        try:
            org.clone_or_copy(frm, tmp)   # ★ 확장 속성 · 플래그도 함께(검토 9회차)
            if sha256_of(tmp) != h or not org.publish(tmp, to):
                _unlink_quiet(tmp)
                return False
        except BaseException:
            _unlink_quiet(tmp)
            raise
        lost = org.xattr_diff(frm, to)
        if lost:   # 받지 않는 디스크 — 확장 속성이 남은 쪽(frm)을 치우지 않는다
            log('제자리에 돌려놓았지만 확장 속성(%s)을 옮기지 못해 사본도 그대로 둡니다 — %s' % (', '.join(lost[:4]), frm), 'warning')
            return True
        try:
            discard(frm)
        except OSError as ex:
            log('제자리로 돌려놓은 뒤 남은 사본을 휴지통으로 보내지 못해 그대로 둡니다 — %s (%s)' % (frm, ex.strerror or ex), 'warning')
        return True

    # ★ 잠금 먼저(있는 잠금 파일만 — 없으면 새로 만들지 않는다) — 다른 도우미가 이 판의 자리를 쓰는 동안 맞추거나 되돌리지 않는다
    locks, busy = _lock_existing(t, ents)
    if busy:
        return _finish(False, c, busy, cmd='undo')
    # ★ 끊긴 판(앱 종료의 SIGKILL · 멈춤이 늦어 내림 · 전원)의 'start' · 'ready' 일을 이어 하기와 같은 규칙으로 먼저 맞춘다 — 이름을 이미
    #   달았으면 'done'(아래에서 되돌린다), 아니면 'void'. 예전엔 'done' 만 보아 끊긴 일의 파일을 모을 곳 · 휴지통에 둔 채 'undo done'
    #   을 적었고, 그 뒤엔 이어 하기도 되돌리기도 그 판을 집지 않았다(검토 7회차). 맞추지 못하면(디스크 문제) 되돌리지 않고 알린다
    if any(e.get('state') in ('start', 'ready') for e in ents.values()):
        j = Journal(path)
        j.seq = max(ents) if ents else 0
        try:
            fixed, unresolved, lost = _reconcile(t, j, ents, hc, for_undo=True)
        except BaseException:
            j.close()
            _unlock(locks)
            raise
        j.close()
        _m, ents = read_journal(path)
        left = sorted(s for s, e in ents.items() if e.get('state') in ('start', 'ready'))
        if unresolved or left:
            _unlock(locks)
            why = ('끊긴 합치기의 마지막 일 %d개를 맞추지 못해 되돌리지 않았습니다 — 이어 하기를 먼저 한 뒤 되돌리십시오(%s)'
                   % (max(len(unresolved), len(left)), unresolved[0][1] if unresolved else 'seq %s' % left[0]))
            log(why, 'warning')
            return _finish(False, c, why, cmd='undo', runId=run_id, partial=True, needResume=True)
        if fixed:
            log('끊긴 자리 %d곳을 맞춘 뒤 되돌립니다' % fixed)
        for lp in lost:
            conflict('끊긴 일의 받은 곳 파일을 받은 곳 · 모을 곳 · 휴지통 어디에서도 찾지 못했습니다', lp)
    jf = open(path, 'a', encoding='utf-8')

    def done_seq(*seqs) -> None:
        """되돌린 일 — 기록에 적는다(멈춘 뒤 다시 누르면 이것들은 건너뛰고 이어서 되돌린다)."""
        for s in seqs:
            jf.write(json.dumps({'seq': s, 'undone': True, 't': round(time.time(), 3)}) + '\n')
            ents[s]['undone'] = True
        jf.flush()

    live = {s: e for s, e in ents.items() if e.get('state') == 'done'}
    # 앞 되돌리기가 남긴 임시 파일 — 이 판이 쓰는 폴더들(모을 곳 쪽 · 받은 곳 쪽)
    tmp_dirs = set()
    for e in live.values():
        for k in ('src', 'dst'):
            if e.get(k) and e.get('op') in ('copy', 'move', 'trash', 'merge', 'union'):
                tmp_dirs.add(os.path.dirname(e[k]))
    swept = _sweep_undo_tmps(tmp_dirs)
    if swept:
        log('앞 되돌리기가 남긴 임시 파일 %d개를 치웠습니다' % swept)
    if again:
        log('멈춘 되돌리기를 이어서 합니다 — 되돌린 것은 건너뜁니다')

    restored_dst = set()
    tried_trash = set()   # 이 되돌리기가 이미 본 'trash' 일(장부 사슬을 보기 전에 먼저 돌려놓은 것 포함)
    mkdirs, lockfiles, marks = [], [], []
    stopped = False

    def undo_trash(seq: int, e: dict) -> None:
        """휴지통으로 보낸 받은 곳의 파일을 제자리로. OSError 는 부른 쪽이(잠깐의 문제)."""
        tried_trash.add(seq)
        src, dst, h = e.get('src', ''), e.get('dst', ''), e.get('hash', '')
        if os.path.lexists(src) and same(src, h) and not (dst and os.path.lexists(dst)):
            done_seq(seq)      # 이미 제자리(앞 되돌리기가 돌려놓고 끊겼다)
        elif os.path.lexists(src):
            conflict('받은 곳에 같은 이름이 생겼습니다', src)
        elif dst and same(dst, h) and put_back(dst, src, h):
            c['restored'] += 1
            done_seq(seq)
        else:
            conflict('휴지통에서 찾지 못했습니다', dst or src)

    def restore_copy(b: str, dst: str) -> bool:
        """떠 둔 원본 b 를 비어 있는 dst 자리에 복사해 둔다(임시 파일 → 이름 달기 · 덮지 않는다)."""
        tmp = os.path.join(os.path.dirname(dst), '%s%d.part' % (UNDO_TMP, os.getpid()))
        _unlink_quiet(tmp)
        try:
            org.clone_or_copy(b, tmp)
            if not org.publish(tmp, dst):
                _unlink_quiet(tmp)
                return False
        except BaseException:
            _unlink_quiet(tmp)
            raise
        return True
    try:
        for seq in sorted(live, reverse=True):
            # ★ 멈춤 — 일 하나마다 본다. 예전엔 보지 않아 큰 파일 복사가 InterruptedError 로 실패한 채 'undo done' 을 적어
            #   반쯤 되돌린 판을 다시 되돌릴 수 없었다(검토 3회차)
            if STOP.is_set():
                stopped = True
                break
            e = live[seq]
            if e.get('undone'):
                continue
            op, src, dst, h = e.get('op'), e.get('src', ''), e.get('dst', ''), e.get('hash', '')
            try:
                if op == 'mkdir':
                    mkdirs.append(dst)
                elif op == 'lock':
                    lockfiles.append(dst)
                elif op == 'mark':
                    marks.append(e)   # 걸음 표시는 끝에 — 그 계정의 것이 모두 되돌려졌을 때만 돌려놓는다
                elif op == 'rmdir':
                    os.makedirs(src, exist_ok=True)
                    # ★ 지울 때 적어 둔 폴더의 확장 속성을 다시 단다(없는 것만 — 그 사이 생긴 값은 덮지 않는다 · 검토 9회차)
                    have = org.xattrs(src) if e.get('xattrs') else {}
                    for n, b64 in (e.get('xattrs') or {}).items():
                        if n not in have:
                            org.set_xattr(src, n, base64.b64decode(b64))
                    done_seq(seq)
                elif op == 'staged':
                    # ★ 못 옮긴 캡쳐의 옆 기록 — 이 판이 고친 자리(dst) 그대로면 예전 자리(before)로(검토 10회차). 이미 배달됐으면(옆 기록
                    #   없음) 모을 곳의 캡쳐는 그대로 둔다 — 카드가 받은 곳으로 돌아가도 캡쳐는 모을 곳의 그 계정 폴더에 있다(알린다)
                    rec = _side_rec(src)
                    if rec.get('dest') == dst and e.get('before'):
                        back = dict(rec, dest=e['before'])
                        if e.get('before_cons'):
                            back['cons_run'] = e['before_cons']
                        else:
                            back.pop('cons_run', None)
                        _write_json_atomic(src, back)
                    elif not os.path.lexists(src) and os.path.lexists(dst):
                        log('못 옮겼던 캡쳐가 합친 뒤 모을 곳에 배달되어 그대로 둡니다 — %s' % dst, 'warning')
                    done_seq(seq)
                elif op == 'xattr':
                    # 이 판이 모을 곳의 파일 · 폴더에 단 확장 속성 — 그 사이 바뀌지 않은 것만 뗀다
                    if os.path.lexists(dst):
                        have = org.xattrs(dst)
                        for n, vh in (e.get('names') or {}).items():
                            if n in have and hashlib.sha256(have[n]).hexdigest() == vh:
                                org.remove_xattr(dst, n)
                    done_seq(seq)
                elif op == 'copy':
                    if same(dst, h):
                        # ★ 이 판이 만든 사본 — 받은 곳에 원본이 같은 지문으로 그대로 있을 때만 치운다(휴지통으로). 받은 곳 것이 없거나
                        #   바뀌었으면 이것이 유일한 사본일 수 있다 — 두고 알린다
                        if not src or same_file(src, dst) or not same(src, h):
                            conflict('받은 곳의 원본이 없거나 바뀌어 합친 사본을 두었습니다', dst, dst)
                        else:
                            discard(dst)
                            c['removed'] += 1
                            done_seq(seq)
                    elif os.path.lexists(dst):
                        conflict('합친 뒤 바뀌었습니다 — 두었습니다', dst, dst)
                    else:
                        done_seq(seq)   # 이미 없다(앞 되돌리기가 치움)
                elif op == 'move':
                    trash = e.get('trash') or ''
                    if os.path.lexists(src):
                        if same(src, h) and same(dst, h) and not same_file(src, dst):
                            discard(dst)   # 받은 곳을 휴지통으로 보내지 못했던 것 — 모을 곳의 것은 사본(휴지통으로)
                            c['removed'] += 1
                            done_seq(seq)
                        elif same(src, h) and not os.path.lexists(dst):
                            done_seq(seq)  # 이미 제자리
                        else:
                            conflict('받은 곳에 같은 이름이 생겼습니다', src, dst)
                    elif trash and same(trash, h) and put_back(trash, src, h):
                        if same(dst, h) and not same_file(src, dst):
                            discard(dst)
                        c['restored'] += 1
                        done_seq(seq)
                    elif same(dst, h):
                        if put_back(dst, src, h):
                            c['restored'] += 1
                            done_seq(seq)
                        else:
                            conflict('제자리로 돌려놓지 못했습니다', dst, dst)
                    else:
                        conflict('합친 뒤 바뀌었거나 없어졌습니다', dst, dst)
                elif op == 'trash':
                    if seq not in tried_trash:
                        undo_trash(seq, e)
                elif op in ('merge', 'union'):
                    gk = ukey(dst)
                    if gk in restored_dst:
                        continue
                    restored_dst.add(gk)
                    # ★ 같은 장부의 합치기들은 한 사슬이다 — seq 차례로 늘 앞 일의 '놓은 것(after)' 위에 다음 일이 합쳤어야(before) 한다.
                    #   한 고리라도 끊겼으면(멈춘 뒤 수집기가 장부에 줄을 보탠 다음 이어 하기가 다시 합침) 첫 원본으로 되돌리면 그 사이
                    #   보탠 줄을 잃는다 — 되돌리지 않고 지금 장부를 두고 알린다(검토 5회차)
                    group = sorted((x for x in live.values() if x.get('op') == op and ukey(x.get('dst', '')) == gk), key=lambda x: x['seq'])
                    first, e = group[0], group[-1]
                    broken = [y for x, y in zip(group, group[1:]) if not y.get('before') or y.get('before') != x.get('after')]
                    b = first.get('backup', '')
                    # ★ 합친 장부에는 받은 곳에서 온 줄이 들어 있다 — 받은 곳 것이 그대로(같은 지문) 있을 때만 원본으로 되돌린다.
                    #   (옮기기면 받은 곳 것은 휴지통에서 먼저 돌아와 있다 — 기록을 거꾸로 되돌린다.) 받은 곳 것이 없거나 바뀌었으면
                    #   합친 장부가 그 줄의 유일한 사본일 수 있다 — 두고 알린다
                    # ★ 옮기기면 이 장부에 합친 받은 곳 장부들이 모두 휴지통에서 돌아와 있어야 한다 — 거꾸로 되돌리면 앞 받은 곳(A)의
                    #   'trash' 는 seq 가 낮아 아직 돌려놓지 않았다. 사슬을 보기 전에 이 무리의 받은 곳 'trash' 를 먼저 돌려놓는다
                    #   (검토 6회차: 두 받은 곳 이상을 합친 장부는 늘 '받은 곳 장부가 없음' 으로 남고 되돌리기는 끝남으로 적혔다)
                    gsrcs = {_nfc(x.get('src', '')): x['seq'] for x in group if x.get('src')}
                    for ts in sorted(live, reverse=True):
                        y = live[ts]
                        if y.get('op') == 'trash' and ts not in tried_trash and not y.get('undone') \
                                and _nfc(y.get('src', '')) in gsrcs and ts > gsrcs[_nfc(y.get('src', ''))]:
                            undo_trash(ts, y)
                    srcs_ok = all((not x.get('shash') and os.path.lexists(x.get('src', ''))) or same(x.get('src', ''), x.get('shash', ''))
                                  for x in group)
                    if broken:
                        conflict('합친 사이 장부가 다른 까닭으로 바뀌었습니다(멈춘 뒤 수집 등) — 원본으로 덮지 않고 지금 장부를 두었습니다'
                                 '(원본: %s)' % ' · '.join(dict.fromkeys(x.get('backup', '') for x in group if x.get('backup'))), dst, dst)
                    elif not os.path.lexists(dst):
                        # ★ 장부가 제자리에 없다 — 앞 되돌리기가 합친 장부를 휴지통으로 보낸 뒤 원본을 두기 전에 끊겼다(undoing 에 보낸 자리).
                        #   떠 둔 원본이 그대로면 그것을 둔다(되돌리기를 마저). 아니면 휴지통의 합친 장부를 제자리로. 없는 장부를 '합친 뒤
                        #   바뀌었다' 로 알리고 끝남으로 적지 않는다(검토 6회차: 수집기가 장부 없이 계정을 처음부터 다시 받았다)
                        trashed = next((x.get('undoing') for x in reversed(group) if x.get('undoing')), '')
                        if b and same(b, first.get('before', '')) and restore_copy(b, dst):
                            c['restored'] += 1
                            done_seq(*[x['seq'] for x in group])
                        elif trashed and same(trashed, e.get('after', '')) and put_back(trashed, dst, e.get('after', '')):
                            conflict('떠 둔 원본이 없거나 바뀌어 합친 장부를 휴지통에서 제자리로 돌려놓았습니다', dst, dst)
                        else:
                            conflict('장부가 제자리에 없고 떠 둔 원본 · 합친 장부도 찾지 못했습니다(원본: %s)' % b, dst, dst)
                    elif first.get('before') and same(dst, first.get('before', '')) and not same(dst, e.get('after', '')):
                        done_seq(*[x['seq'] for x in group])   # 이미 원본으로 돌아와 있다(앞 되돌리기가 돌려놓고 끊겼다)
                    elif not same(dst, e.get('after', '')):
                        conflict('합친 뒤 장부가 바뀌었습니다 — 두었습니다(원본: %s)' % b, dst, dst)
                    elif not b or not same(b, first.get('before', '')):
                        conflict('떠 둔 원본이 없거나 바뀌었습니다', b or dst, dst)
                    elif not srcs_ok:
                        conflict('받은 곳의 장부가 없거나 바뀌어 합친 장부를 두었습니다(원본: %s)' % b, dst, dst)
                    else:
                        tmp = os.path.join(os.path.dirname(dst), '%s%d.part' % (UNDO_TMP, os.getpid()))
                        _unlink_quiet(tmp)

                        def note(cand: str, gseq=e['seq']) -> None:
                            # ★ 합친 장부를 보낼 휴지통 자리를 보내기 전에 적고 디스크까지 내린다 — 보낸 뒤 원본을 두기 전에 끊기면 다음
                            #   되돌리기가 이것으로 마저 한다(검토 6회차)
                            jf.write(json.dumps({'seq': gseq, 'undoing': cand, 't': round(time.time(), 3)}, ensure_ascii=False) + '\n')
                            jf.flush()
                            try:
                                os.fsync(jf.fileno())
                            except OSError:
                                pass
                        try:
                            org.clone_or_copy(b, tmp)   # ★ 멈춤(InterruptedError) · 디스크 문제여도 임시 파일을 남기지 않는다
                            to_trash(dst, note)         # 합친 장부도 아주 지우지 않는다 — 휴지통으로
                        except BaseException:
                            _unlink_quiet(tmp)
                            raise
                        if not org.publish(tmp, dst):
                            _unlink_quiet(tmp)
                            conflict('원본을 제자리에 두지 못했습니다(합친 장부는 휴지통에)', dst, dst)
                        else:
                            c['restored'] += 1
                            done_seq(*[x['seq'] for x in group])
            except OSError as ex:
                # 디스크 · 멈춤 같은 잠깐의 문제 — 'undo done' 을 적지 않는다(다시 누르면 이 일부터 이어서)
                c['errors'] += 1
                if dst:
                    failed_accts.add(acct_key(t, dst))
                if isinstance(ex, InterruptedError):
                    stopped = True
                    break
                log('되돌리는 중 문제 — %s (%s)' % (dst or src, ex.strerror or ex), 'warning')
        # 걸음 표시 — 그 계정에서 되돌리지 못한 것이 없을 때만 제자리로(보탠 줄 · 파일이 남았으면 표시 없이 두어 다음 수집이 끝까지 본다)
        for e in marks:
            if stopped or STOP.is_set():
                stopped = True
                break
            src, dst, h = e.get('src', ''), e.get('dst', ''), e.get('hash', '')
            if e.get('acct', '') in failed_accts:
                continue
            try:
                if os.path.lexists(src):
                    done_seq(e['seq'])     # 그 뒤 수집이 새 표시를 적었다 — 옛 표시는 이 판 폴더에 둔다
                elif same(dst, h) and org.publish(dst, src):
                    c['marks'] += 1
                    done_seq(e['seq'])
                elif not os.path.lexists(dst):
                    done_seq(e['seq'])     # 옮겨 둔 표시가 없다 — 표시 없이(다음 수집이 끝까지 본다)
            except OSError as ex:
                c['errors'] += 1
                log('걸음 표시를 돌려놓지 못했습니다 — %s (%s)' % (src, ex.strerror or ex), 'warning')
    finally:
        _unlock(locks)
        _sweep_undo_tmps(tmp_dirs)   # 이 되돌리기의 임시 파일이 어디에도 남지 않게
    stopped = stopped or STOP.is_set()
    partial = stopped or c['errors'] > 0
    if not partial:
        for lp in lockfiles:   # 이 판이 새로 만든 빈 잠금 파일만(보통 파일 · 0바이트 · 모을 곳 안 — 무엇이 쓰였으면 둔다)
            try:
                lst = os.lstat(lp)
            except OSError:
                continue
            if os.path.basename(lp) == LOCK_NAME and stat.S_ISREG(lst.st_mode) and lst.st_size == 0 and contains(t, lp):
                _unlink_quiet(lp)
        for d in mkdirs:   # 기록의 거꾸로 — 안쪽부터. 빈 것만
            try:
                os.rmdir(d)
            except OSError:
                pass
    # ★ 멈췄거나 잠깐의 문제가 남았으면 'undo partial' — 'done' 이 아니라 다시 누르면 같은 판을 집어 남은 것부터 되돌린다
    jf.write(json.dumps({'op': 'undo', 'state': 'partial' if partial else 'done', 'run': run_id, 'counts': c,
                         'stopped': stopped, 't': round(time.time(), 3)}, ensure_ascii=False) + '\n')
    jf.close()
    if partial:
        why = UNDO_STOPPED if stopped else UNDO_RETRY % c['errors']
        log(why, 'warning')
        return _finish(False, c, why, cmd='undo', runId=run_id, partial=True, stopped=stopped, conflicts=conflicts[:300], **uinfo)
    return _finish(c['conflicts'] == 0, c,
                   '' if not c['conflicts'] else '되돌리지 못한 것 %d개 — 로그를 보십시오' % c['conflicts'],
                   cmd='undo', runId=run_id, conflicts=conflicts[:300], **uinfo)



def handle(raw: dict) -> dict:
    cmd = str(raw.get('cmd') or 'plan')
    cfg = norm_cfg(raw)
    rid = str(raw.get('runId') or '').strip()
    if rid and not RUN_ID_OK.match(rid):
        return _finish(False, {}, 'runId 가 맞지 않습니다', cmd=cmd)
    cfg['runId'] = rid
    STAGED_DIRS[:] = [os.path.abspath(os.path.expanduser(str(d))) for d in (raw.get('staged_dirs') or [])
                      if isinstance(d, str) and d.strip()]
    try:
        if cmd == 'plan':
            return cmd_plan(cfg)
        if cmd == 'run':
            return cmd_run(cfg, rid)
        if cmd == 'resume':
            return cmd_resume(cfg)
        if cmd == 'undo':
            return cmd_undo(cfg)
    except OSError as ex:
        why = (org.CANT_WRITE + ' — ' if org._cant_write(ex) else '') + str(ex)
        log(why, 'error')
        return _finish(False, {}, why, cmd=cmd)
    except Exception as ex:   # noqa: BLE001 — 무엇이 터져도 'done' 은 낸다(화면이 '도는 중' 에 머물지 않게)
        why = '뜻밖의 문제로 멈췄습니다 — %s: %s' % (type(ex).__name__, str(ex)[:200])
        log(why, 'error')
        return _finish(False, {}, why, cmd=cmd, failed=True)
    return _finish(False, {}, '모르는 명령입니다 — %s' % cmd, cmd=cmd)


def main() -> int:
    ap = argparse.ArgumentParser(description='합치기 — 여러 저장 폴더를 한 곳으로(수집기 모양 그대로)')
    ap.add_argument('--stdin-args', action='store_true')
    ap.add_argument('--args-file')
    a = ap.parse_args()
    if a.stdin_args:
        raw = json.loads(sys.stdin.readline() or '{}')

        def watch_stdin():   # 앱이 stdin 을 닫으면(중지 · 앱이 죽음) 하던 파일까지 끝내고 멈춘다
            for _ in sys.stdin:
                pass
            STOP.set()
        threading.Thread(target=watch_stdin, daemon=True).start()
    elif a.args_file:
        with open(a.args_file, encoding='utf-8') as f:
            raw = json.load(f)
    else:
        ap.error('--stdin-args 또는 --args-file')
    signal.signal(signal.SIGTERM, lambda *_: STOP.set())
    signal.signal(signal.SIGINT, lambda *_: STOP.set())
    handle(raw if isinstance(raw, dict) else {})
    return 0


if __name__ == '__main__':
    sys.exit(main())
