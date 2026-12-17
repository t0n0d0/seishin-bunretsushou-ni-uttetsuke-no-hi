// 합치기 화면(index.html 의 '합치기' 조각) 단위 시험 — unit_consolidate.py 가 그 조각을 떼어 이 시험 앞에 붙여 jsc(맥의
// JavaScriptCore)로 돌린다. 화면 · 앱 · 네트워크 없음. 줄마다 '✔ 이름' · '✘ 이름 — 자세히'.
// 검토 5회차(2026-12-17): 5 한 일 없는 판은 '저장 경로 바꾸기' 를 숨김 · 6 정리하기 받은 곳도 바꿈(되돌리면 예전으로) ·
//   7 같은 곳 · 겹침은 글자 그대로 + 백엔드의 정체(id · chain) · 8 内閣会 기본 경로는 内閣会 플랫폼을 합쳤을 때만 ·
//   9 内閣会 감시의 예전 경로는 실제로 받던 곳(빈 값이면 기본)으로 적고 되돌릴 때 도는 内閣会에도 넘김

function check(name, ok, detail) {
    print((ok ? '  ✔ ' : '  ✘ ') + name + (ok || detail === undefined ? '' : '  — ' + JSON.stringify(detail)));
}
function reset() {
    consConf = _consBlank();
    for (const k in _consInfo) delete _consInfo[k];
    LOGS.length = 0; PUSHED.length = 0; CONFIRMS.length = 0;
    naikakukaiWatches = [];
    organizeConf = { root: '', template: '', off: [], overrides: {}, seen: {} };
    organizeRules = [];
    _consHome = '/H';
    ['twitter-path', 'bsky-path', 'youtube-path', 'niconico-path', 'discord-path', 'instagram-path', 'pixiv-path', 'fanbox-path',
     'tumblr-path', 'spinspin-path', 'asked-path', 'naikakukai-path'].forEach(id => { const e = el(id); e.value = ''; e.defaultValue = ''; });
    el('cons-after').hidden = true;
}
function ev(o) { _consRunning = true; _consCmd = o.cmd; consolidateEvent(JSON.stringify(o)); }
function roots(list, add) { _consWantAdd = !!add; onConsolidateRoots(JSON.stringify({ roots: list, targets: [], ambiguous: true })); }

// ── 7. 같은 곳 · 겹침 — 외장(대소문자 구분)의 Save · save 는 다른 두 폴더, 내장(구분 안 함)의 Save · save 는 백엔드가 같은 id 로
reset();
roots([{ path: '/E/Save', exists: true, present: true, id: '1:10', chain: ['1:10', '1:2', '1:1'] },
       { path: '/E/save', exists: true, present: true, id: '1:11', chain: ['1:11', '1:2', '1:1'] },
       { path: '/E/Save/twitter', exists: true, present: true, id: '1:12', chain: ['1:12', '1:10', '1:2', '1:1'] },
       { path: '/I/Save', exists: true, present: true, id: '2:5', chain: ['2:5', '2:2', '2:1'] },
       { path: '/I/save', exists: true, present: true, id: '2:5', chain: ['2:5', '2:2', '2:1'] },
       { path: '/I/link/twitter', exists: true, present: true, id: '2:9', chain: ['2:9', '2:5', '2:2', '2:1'] }]);
check('7 외장(대소문자 구분)의 Save · save 는 다른 곳(글자를 작게 맞추지 않음)', !_consSame('/E/Save', '/E/save') && !_consSame('/E/Save/', '/E/save'));
check('7 외장 save 와 Save/twitter 는 겹치지 않음', !_consOverlap('/E/save', '/E/Save/twitter') && _consOverlap('/E/Save', '/E/Save/twitter'));
check('7 내장(구분 안 함)의 Save · save 는 백엔드가 잰 같은 정체(id)라 같은 곳', _consSame('/I/Save', '/I/save'));
check('7 이름이 달라도 위 폴더들의 정체(chain)로 겹침을 본다(링크 · 대소문자)', _consOverlap('/I/save', '/I/link/twitter') && _consClash('/I/save', '/I/link/twitter'));
check('7 정체를 모르는 경로는 글자 그대로만', !_consSame('/U/A', '/U/a') && _consSame('/U/A/', '/U/A'));
reset();
consConf.target = '/T';
roots([{ path: '/E/Save', exists: true, present: true, id: '1:10', chain: ['1:10'] },
       { path: '/E/save', exists: true, present: true, id: '1:11', chain: ['1:11'] }], true);
check('7 불러오기 — 외장의 Save · save 를 둘 다 켜서 넣는다(하나로 합치거나 겹침으로 끄지 않음)',
      consConf.sources.length === 2 && consConf.sources.every(s => s.on && !s.note), consConf.sources);

// ── 5. 한 일 없는 판(empty)은 '저장 경로 바꾸기' 를 숨기고 앞 판의 받은 곳으로 바꾸지 않는다
reset();
consConf.target = '/T';
el('twitter-path').value = '/A';
ev({ ev: 'start', cmd: 'run', runId: 'r1', target: '/T', mode: 'copy', sources: ['/A'], platforms: ['twitter'], home: '/H' });
ev({ ev: 'done', cmd: 'run', ok: true, runId: 'r1', counts: { placed: 3 }, sources: ['/A'], platforms: ['twitter'], home: '/H' });
check('5 (준비) 둔 것이 있는 판 — 저장 경로 바꾸기가 보인다', el('cons-after').hidden === false && consConf.last.did === true, consConf.last);
consConf.target = '/T2';
ev({ ev: 'start', cmd: 'run', runId: 'r2', target: '/T2', mode: 'copy', sources: ['/B'], platforms: ['twitter'], home: '/H' });
ev({ ev: 'done', cmd: 'run', ok: true, empty: true, counts: { placed: 0 } });
check("5 한 일 없는 판(empty) — '저장 경로 바꾸기' 를 숨김 · 마지막 합치기는 앞 판 그대로", el('cons-after').hidden === true && consConf.last.runId === 'r1',
      [el('cons-after').hidden, consConf.last]);
ev({ ev: 'start', cmd: 'run', runId: 'r3', target: '/T2', mode: 'copy', sources: ['/A'], platforms: ['twitter'], home: '/H' });
ev({ ev: 'done', cmd: 'run', ok: true, runId: 'r3', counts: { placed: 0, same: 4 }, sources: ['/A'], platforms: ['twitter'], home: '/H' });
check('5 기록은 남았지만 모을 곳에 둔 것이 없는 판도 숨김', el('cons-after').hidden === true && consConf.last.runId === 'r3' && consConf.last.did === false);
CONFIRMS.length = 0;
consolidateRepath();
check('5 그런 판으로는 저장 경로를 바꾸지 않는다(묻지도 않음)', el('twitter-path').value === '/A' && CONFIRMS.length === 0
      && LOGS.some(l => l.indexOf('둔 것이 없어') >= 0), LOGS);
ev({ ev: 'start', cmd: 'resume', runId: 'r3', target: '/T2', mode: 'copy', sources: ['/A'], platforms: ['twitter'], home: '/H' });
ev({ ev: 'done', cmd: 'resume', ok: true, runId: 'r3', counts: { placed: 2 }, sources: ['/A'], platforms: ['twitter'], home: '/H' });
check('5 이어 하기가 둔 것이 있으면 보인다', el('cons-after').hidden === false && consConf.last.did === true);

// ── 6 · 8 · 9. 저장 경로 바꾸기 → 되돌리기
reset();
el('twitter-path').value = '/A';
el('naikakukai-path').value = '/A';
el('niconico-path').value = '/A';
organizeConf.overrides = { 'twitter:alice': { source: '/A/twitter/alice', name: 'Alice' }, 'twitter:old': { source: '/A/x/old' },
                           'pixiv:1': { source: '/A/pixiv/1_n' }, 'twitter:bob': { source: '/Z/twitter/bob' } };
organizeRules = [{ id: 'r1', platform: 'bluesky', target: 'bob', source: '/A/bsky/bob' }, { id: 'r2', platform: 'twitter', target: 'z', source: '/A/Twitter/z' },
                 { id: 'r3', platform: 'twitter', target: 'w', source: '' }];
naikakukaiWatches = [{ platform: 'niconico', target: '123', path: '' }, { platform: 'twitter', target: 'carol', path: '' },
                     { platform: 'twitter', target: 'dave', path: '/Q' }];
consConf.last = { runId: 'r9', target: '/T', mode: 'copy', at: 1, stopped: false, undone: false, sources: ['/A', '/H/Downloads'],
                  platforms: ['youtube'], home: '/H', did: true };
let plan = _consRepathPlan();
check('8 유튜브만 합친 판은 内閣会 기본 경로를 바꾸지 않는다(内閣会는 유튜브를 받지 않음)', !plan.tabs.some(x => x.id === 'naikakukai-path'), plan.tabs);
consConf.last.platforms = ['twitter', 'bluesky', 'niconico'];
plan = _consRepathPlan();
check('8 内閣会 플랫폼(트위터 · 블루스카이 · 니코동)을 합친 판은 바꾼다', plan.tabs.some(x => x.id === 'naikakukai-path'), plan.tabs);
check('9 경로가 빈 감시도 실제로 받던 곳으로 본다(니코동 → 니코동 탭 경로 /A · 트위터 → ~/Downloads)',
      plan.watches.length === 2 && plan.watches.every(w => w.target !== 'dave'), plan.watches);
check('6 정리하기 받은 곳 — 합친 받은 곳의 합친 플랫폼 폴더만(옛 이름 x · bsky 는 지금 이름으로) · 다른 곳 · 합치지 않은 플랫폼 · Twitter(이름이 다름)는 그대로',
      JSON.stringify(plan.orgs.map(x => [x.key || x.id, x.to]).sort()) === JSON.stringify([['r1', '/T/bluesky/bob'], ['twitter:alice', '/T/twitter/alice'], ['twitter:old', '/T/twitter/old']]),
      plan.orgs);
CONFIRMS.length = 0; PUSHED.length = 0;
consolidateRepath();
check('6 저장 경로 바꾸기 — 정리하기 받은 곳 · 규칙도 모을 곳의 같은 자리로(설정 저장) · 확인 창에 목록',
      organizeConf.overrides['twitter:alice'].source === '/T/twitter/alice' && organizeConf.overrides['twitter:alice'].name === 'Alice'
      && organizeConf.overrides['twitter:old'].source === '/T/twitter/old' && organizeRules[0].source === '/T/bluesky/bob'
      && organizeConf.overrides['pixiv:1'].source === '/A/pixiv/1_n' && organizeConf.overrides['twitter:bob'].source === '/Z/twitter/bob'
      && organizeRules[1].source === '/A/Twitter/z' && ORG_SAVED.n > 0 && /정리하기 받은 곳 \(twitter:alice\)/.test(CONFIRMS[0] || ''),
      [organizeConf.overrides, organizeRules, CONFIRMS]);
const rp = consConf.last.repath;
check('9 바꾸기 전 값은 실제로 받던 곳(빈 경로 → 니코동 /A · 트위터 ~/Downloads)',
      rp.watches.some(w => w.target === '123' && w.from === '/A') && rp.watches.some(w => w.target === 'carol' && w.from === '~/Downloads'), rp.watches);
check('9 (준비) 감시는 모을 곳으로 · 도는 内閣会에도 넘김', naikakukaiWatches[0].path === '/T' && naikakukaiWatches[1].path === '/T' && PUSHED.length >= 1);
// 되돌리기 — 사용자가 그 사이 바꾼 정리하기 칸은 그대로
organizeConf.overrides['twitter:old'].source = '/elsewhere/old';
PUSHED.length = 0; CONFIRMS.length = 0;
consConf.last.undone = true;
_consRepathRestore(consConf.last, 0);
check('6 되돌리면 정리하기 받은 곳 · 규칙도 예전 값으로(그 사이 바꾼 칸은 그대로)',
      organizeConf.overrides['twitter:alice'].source === '/A/twitter/alice' && organizeRules[0].source === '/A/bsky/bob'
      && organizeConf.overrides['twitter:old'].source === '/elsewhere/old' && /정리하기 규칙 \(bob\)/.test(CONFIRMS[0] || ''),
      [organizeConf.overrides, organizeRules, CONFIRMS]);
const last = PUSHED[PUSHED.length - 1] || { watches: [] };
check('9 되돌리면 감시는 실제로 받던 곳으로 · 도는 内閣会에 그 값을 넘긴다(빈 값이 아님)',
      naikakukaiWatches[0].path === '/A' && naikakukaiWatches[1].path === '~/Downloads'
      && last.watches.some(w => w.target === '123' && w.path === '/A') && last.watches.some(w => w.target === 'carol' && w.path === '~/Downloads'),
      [naikakukaiWatches, last]);
// 옛 기록(빈 값을 적은 판)도 실제로 받던 곳으로 되돌린다
reset();
el('niconico-path').value = '/N';
naikakukaiWatches = [{ platform: 'niconico', target: '7', path: '/T' }];
consConf.last = { runId: 'r8', target: '/T', home: '/H', undone: true, repath: { target: '/T', tabs: [], watches: [{ platform: 'niconico', target: '7', from: '' }] } };
_consRepathRestore(consConf.last, 0);
check('9 옛 기록(빈 값)도 실제로 받던 곳(니코동 탭 경로)으로', naikakukaiWatches[0].path === '/N', naikakukaiWatches);
print('END');
