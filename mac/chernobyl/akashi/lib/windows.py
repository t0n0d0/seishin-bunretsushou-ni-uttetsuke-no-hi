# -*- coding: utf-8 -*-
"""화면의 떠 있는 창(대화 상자) 여덟 — 배치 점검과 대비 점검이 함께 쓴다.

한 줄 = (이름, 고르는 글, 여는 글, 닫는 글). 여는 글은 되도록 화면의 진짜 함수로 열고, 자료가 있어야 나오는 것은 만든 이름만 잠깐 넣는다.
닫는 글은 넣은 것까지 되돌린다 — 저장(saveConfig)은 부르지 않는다. [취소] 단추는 누르지 않는다(이어서 방향 창의 취소는 체크를 푼다).
"""
from __future__ import annotations

_HIDE = "(function(i){var e=document.getElementById(i);if(e)e.classList.add('hidden')})('%s');"

WINDOWS = (
    ("글자로 편집", "#tl-text-modal", "openTargetTextEditor('twitter');", _HIDE % "tl-text-modal"),
    ("팔로잉에서 가져오기", "#tl-follow-modal",
     "openFollowImport('twitter'); _fiUsers = Array.from({length: 40}, function (x, i) {"
     " return { handle: 'akashi_sample_' + i, name: '표본 ' + i, have: i % 3 === 0, protected: i % 4 === 1, sel: i === 1 }; }); _fiRender();",
     "_fiUsers = []; _fiRender();" + _HIDE % "tl-follow-modal"),
    ("묶음 설정", "#tl-group-modal",
     "window.__akashiGroups = targetGroups.twitter; targetGroups.twitter = Object.assign({}, targetGroups.twitter, { '표본 가': { options: {} }, '표본 나': { options: {} } });"
     " openGroupSettings('twitter');",
     "if (window.__akashiGroups === undefined) delete targetGroups.twitter; else targetGroups.twitter = window.__akashiGroups; delete window.__akashiGroups;" + _HIDE % "tl-group-modal"),
    ("감시 대상 옵션", "#nk-watch-modal",
     "naikakukaiWatches.push({ platform: 'twitter', target: 'akashi_sample' }); try { openNaikakukaiWatchOptions(naikakukaiWatches.length - 1); } finally { naikakukaiWatches.pop(); }",
     _HIDE % "nk-watch-modal"),
    ("진짜 페이지 캡쳐 설정", "#captureOptModal", "document.getElementById('captureOptModal').style.display = 'flex';", "document.getElementById('captureOptModal').style.display = 'none';"),
    ("이어서 다운로드 방향", "#resumeModeModal",
     "document.getElementById('resumeModeModal').classList.add('show'); document.getElementById('rm-both').closest('label').classList.add('selected');",
     "document.getElementById('resumeModeModal').classList.remove('show'); document.getElementById('rm-both').closest('label').classList.remove('selected');"),
    ("임시 저장 디스크", "#disk-modal", "document.getElementById('disk-modal').classList.remove('hidden');", _HIDE % "disk-modal"),
    ("전체 다운로드", "#batch-overlay", "document.getElementById('batch-overlay').classList.add('open');", "document.getElementById('batch-overlay').classList.remove('open');"),
)
