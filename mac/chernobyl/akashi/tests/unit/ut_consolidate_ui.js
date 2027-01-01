// 합치기 화면(index.html 의 '합치기' 조각) 단위 시험 — unit_consolidate.py 가 그 조각을 떼어 이 시험 앞에 붙여 jsc(맥의
// JavaScriptCore)로 돌린다. 화면 · 앱 · 네트워크 없음. 줄마다 '✔ 이름' · '✘ 이름 — 자세히'.
// 검토 5회차(2026-12-17): 5 한 일 없는 판은 '저장 경로 바꾸기' 를 숨김 · 6 정리하기 받은 곳도 바꿈(되돌리면 예전으로) ·
//   7 같은 곳 · 겹침은 글자 그대로 + 백엔드의 정체(id · chain) · 8 内閣会 기본 경로는 内閣会 플랫폼을 합쳤을 때만 ·
//   9 内閣会 감시의 예전 경로는 실제로 받던 곳(빈 값이면 기본)으로 적고 되돌릴 때 도는 内閣会에도 넘김
// 검토 6회차(2026-12-18): 10 걷지 않은(빠진 디스크) 받은 곳을 쓰던 탭 · 감시는 바꾸지 않음 · 11 'done' 전에 끊긴 판을 이어 하면
//   did 는 도우미가 일지로 잰 것 · 12 '앱이 아는 곳 불러오기' 의 답을 다른 잼이 가로채지 않음(요청 번호)
// 검토 8회차(2026-12-18): 16 같은 폴더의 다른 이름(aliases — Downloads · downloads)을 쓰는 탭 · 内閣会 감시도 저장 경로 바꾸기 · 되돌리기 ·
//   17 모을 곳의 링크(다른 이름)인 받은 곳은 빼고 보낸다
// 검토 9회차(2026-12-18): 18 정리하기 받은 곳도 다른 이름(aliases)으로 찾는다 · 19 아무것도 두기 전에 멈춘 새 판은 마지막 합치기를
//   갈아 치우지 않는다(pending 으로 이어 하기) · 20 미리 살피다 멈춤 · 21 끝나 있던 판(마지막 'done' 을 못 받음)을 도우미의 답으로 맞춘다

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
function roots(list, add) {   // 불러오기(add)의 답처럼 — 그 요청 번호를 달아 보낸다
    let req;
    if (add) { _consAddReq = ++_consReqSeq; req = _consAddReq; }
    onConsolidateRoots(JSON.stringify({ roots: list, targets: [], ambiguous: true, req: req }));
}

// ── 7. 같은 곳 · 겹침 — 외장(대소문자 구분)의 Save · save 는 다른 두 폴더, 내장(구분 안 함)의 Save · save 는 백엔드가 같은 id 로
reset();
roots([{ path: '/E/Save', exists: true, present: true, id: '1:10', chain: ['1:10', '1:2', '1:1'] },
       { path: '/E/save', exists: true, present: true, id: '1:11', chain: ['1:11', '1:2', '1:1'] },
       { path: '/E/Save/twitter', exists: true, present: true, id: '1:12', chain: ['1:12', '1:10', '1:2', '1:1'] },
       // ★ 백엔드는 같은 정체의 다른 이름을 한 줄로 합치고 aliases 로 보낸다(검토 8회차 — 예전 시험은 백엔드가 보내지 않는 꼴로 두 줄을 넣어
       //   다른 이름을 버리는 것을 가렸다)
       { path: '/I/Save', exists: true, present: true, id: '2:5', chain: ['2:5', '2:2', '2:1'], aliases: ['/I/save'] },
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

// ── 10. 걷지 않은 받은 곳(빠진 NAS) — 도우미가 sources 에서 빼고 skipped 로 보낸다. 그 곳을 쓰던 탭 · 감시는 바꾸지 않는다
reset();
el('twitter-path').value = '/A';
el('bsky-path').value = '/Volumes/FakeNAS/DL';
naikakukaiWatches = [{ platform: 'bluesky', target: 'bob', path: '/Volumes/FakeNAS/DL' }, { platform: 'twitter', target: 'al', path: '/A' }];
consConf.target = '/T';
ev({ ev: 'start', cmd: 'run', runId: 'r10', target: '/T', mode: 'move', sources: ['/A'], skipped: ['/Volumes/FakeNAS/DL'], platforms: ['twitter', 'bluesky'], home: '/H' });
ev({ ev: 'done', cmd: 'run', ok: true, runId: 'r10', counts: { placed: 1 }, sources: ['/A'], skipped: ['/Volumes/FakeNAS/DL'], platforms: ['twitter', 'bluesky'], home: '/H', did: true });
CONFIRMS.length = 0;
consolidateRepath();
check('10 걷지 않은 받은 곳(빠진 NAS)을 쓰던 블루스카이 탭 · 内閣会 감시는 그대로 · 걸은 곳(/A)의 것만 모을 곳으로',
      el('bsky-path').value === '/Volumes/FakeNAS/DL' && naikakukaiWatches[0].path === '/Volumes/FakeNAS/DL'
      && el('twitter-path').value === '/T' && naikakukaiWatches[1].path === '/T' && !/FakeNAS/.test(CONFIRMS[0] || ''),
      [el('bsky-path').value, naikakukaiWatches, CONFIRMS]);
// 옛 꼴(sources 에 함께 든 채 skipped 로도 온 기록)도 빼고 본다
consConf.last = { runId: 'r10b', target: '/T', mode: 'move', at: 1, stopped: false, undone: false, sources: ['/A', '/Volumes/FakeNAS/DL'],
                  skipped: ['/Volumes/FakeNAS/DL'], platforms: ['twitter', 'bluesky'], home: '/H', did: true };
el('bsky-path').value = '/Volumes/FakeNAS/DL';
const p10 = _consRepathPlan();
check('10 skipped 에 든 곳은 sources 에 있어도 바꾸지 않는다', !p10.tabs.some(x => x.id === 'bsky-path') && !p10.watches.some(w => w.target === 'bob'), p10);

// ── 11. 'done' 전에 끊긴 판(start 만 옴) → 이어 하기 — 이번 숫자는 0 이지만 도우미가 일지로 잰 did 로 '저장 경로 바꾸기' 가 보인다
reset();
el('twitter-path').value = '/A';
consConf.target = '/T';
ev({ ev: 'start', cmd: 'run', runId: 'r11', target: '/T', mode: 'move', sources: ['/A'], platforms: ['twitter'], home: '/H', did: false });
_consRunning = false;   // 도우미가 'done' 없이 내려감
check('11 (준비) start 만 온 판은 did=false', consConf.last.runId === 'r11' && consConf.last.did === false, consConf.last);
ev({ ev: 'start', cmd: 'resume', runId: 'r11', target: '/T', mode: 'move', sources: ['/A'], platforms: ['twitter'], home: '/H', did: true });
check('11 이어 하기의 start 가 일지로 잰 did 를 적는다', consConf.last.did === true, consConf.last);
ev({ ev: 'done', cmd: 'resume', ok: true, runId: 'r11', counts: { placed: 0, same: 3 }, sources: ['/A'], platforms: ['twitter'], home: '/H', did: true });
CONFIRMS.length = 0;
const vis11 = el('cons-after').hidden === false;
consolidateRepath();
check("11 이어 하기 끝 — 숫자는 0 이어도 '저장 경로 바꾸기' 가 보이고 바꾼다", vis11 && consConf.last.did === true && el('twitter-path').value === '/T',
      [vis11, consConf.last, el('twitter-path').value, LOGS]);

// ── 12. '앱이 아는 곳 불러오기' 의 답이 오기 전에 다른 잼(모을 곳 바꿈 · 탭 바꿈)이 시작돼도 그 답을 버리지 않는다
reset();
var SENT = [];
backend = { consolidateSuggestRoots(j) { SENT.push(JSON.parse(j)); } };
const R12 = [{ path: '/S1', label: '트위터', exists: true, present: true, id: '9:1', chain: ['9:1'] },
             { path: '/S2', label: '유튜브', exists: true, present: true, id: '9:2', chain: ['9:2'] }];
const reply = (req, list) => onConsolidateRoots(JSON.stringify({ roots: list || R12, targets: [], ambiguous: true, req: req }));
consolidateLoadSuggest();
consolidateSetTarget('/T');
consolidateOnOpen();
check('12 (준비) 요청마다 다른 번호를 붙여 보낸다', SENT.length === 3 && SENT.every(x => typeof x.req === 'number' && Array.isArray(x.extra))
      && new Set(SENT.map(x => x.req)).size === 3, SENT);
reply(SENT[2].req); reply(SENT[1].req);
check('12 다른 잼의 답은 넣지 않는다', consConf.sources.length === 0, consConf.sources);
reply(SENT[0].req);
check('12 늦게 온 불러오기의 답은 넣는다(그 사이 다른 잼이 시작돼도)', consConf.sources.map(s => s.path).join(',') === '/S1,/S2'
      && LOGS.some(l => l.indexOf('새로 넣은 곳 2곳') >= 0), [consConf.sources, LOGS]);
reply(SENT[0].req);
check('12 같은 답이 두 번 와도 한 번만', consConf.sources.length === 2, consConf.sources);
// 차례대로 온 경우도
reset(); SENT.length = 0;
consolidateLoadSuggest(); consolidateSetTarget('/T');
reply(SENT[0].req); reply(SENT[1].req);
check('12 보낸 차례로 와도 넣는다', consConf.sources.length === 2, consConf.sources);
// 늦게 온 옛 답이 새 답의 잰 값을 덮지 않는다
reset(); SENT.length = 0;
consolidateSetTarget('/T'); consolidateOnOpen();
reply(SENT[1].req, [{ path: '/S1', exists: true, present: true, free: 200 }]);
reply(SENT[0].req, [{ path: '/S1', exists: false, present: false, free: 0 }]);
check('12 늦게 온 옛 잼의 답은 새 답의 잰 값(붙어 있나)을 덮지 않는다', _consInfo[_consKeyOf('/S1')].present === true, _consInfo);
backend = null;
// ── 13 · 14. 잠그지 못한 이어 하기 · 새 판(검토 7회차) — 도우미는 'start' 를 잠근 뒤에야 보내고, 이어 하기는 runId · stopped 로 끝낸다.
//   화면은 멈춘 판을 그대로(이어 하기 단추가 켜진 채) 두어야 한다. 새 판은 empty — 앞의 마지막 합치기(저장 경로 기록 포함)를 그대로
reset();
consConf.target = '/T';
ev({ ev: 'start', cmd: 'run', runId: 'r7', target: '/T', mode: 'move', sources: ['/A', '/B'], platforms: ['twitter'], home: '/H' });
ev({ ev: 'done', cmd: 'run', ok: false, stopped: true, runId: 'r7', why: '중지했습니다', counts: { placed: 4 }, sources: ['/A', '/B'], platforms: ['twitter'], home: '/H' });
consConf.last.repath = { tabs: { 'twitter-path': '/A' } };
const before13 = JSON.stringify(consConf.last);
check('13 (준비) 멈춘 판 — 이어 하기 단추가 켜져 있다', consConf.last.stopped === true && el('cons-resume-btn').disabled === false, consConf.last);
ev({ ev: 'plan', ok: true, cmd: 'resume', totals: {} });
ev({ ev: 'done', cmd: 'resume', ok: false, stopped: true, runId: 'r7', why: '다른 합치기가 같은 곳(/T/twitter)을 쓰고 있습니다 — 이 판은 그대로 두었습니다',
     counts: { placed: 0 }, sources: ['/A', '/B'], platforms: ['twitter'], home: '/H' });
check('13 잠그지 못한 이어 하기 — 같은 판이 멈춘 채 · 이어 하기 · 되돌리기 단추가 켜진 채', consConf.last.runId === 'r7' && consConf.last.stopped === true
      && !consConf.last.undone && el('cons-resume-btn').disabled === false && el('cons-undo-btn').disabled === false, consConf.last);
check('13 받은 곳 · 모드 · 한 일(did) · 저장 경로 기록을 잃지 않는다', consConf.last.mode === 'move' && consConf.last.did === true
      && consConf.last.sources.join(',') === '/A,/B' && consConf.last.repath && consConf.last.repath.tabs['twitter-path'] === '/A', consConf.last);
check('13 멈춤으로 알린다(이어 하기로 마저)', LOGS.some(l => l.indexOf('이어 하기') >= 0 && l.indexOf('다른 합치기') >= 0), LOGS.slice(-2));
LOGS.length = 0;
ev({ ev: 'plan', ok: true, cmd: 'run', totals: {} });
ev({ ev: 'done', cmd: 'run', ok: false, empty: true, why: '다른 합치기가 같은 곳(/T/twitter)을 쓰고 있습니다', counts: { placed: 0 } });
check("14 잠그지 못한 새 판(empty · start 없음) — 앞의 마지막 합치기를 그대로(저장 경로 기록 · 멈춤 포함)", JSON.stringify(Object.assign({}, consConf.last, { at: 0 }))
      === JSON.stringify(Object.assign(JSON.parse(before13), { at: 0, did: true })) && el('cons-resume-btn').disabled === false, [consConf.last, before13]);
check('14 합치지 못했다고 알린다', LOGS.some(l => l.indexOf('합치지 못했습니다') >= 0 && l.indexOf('다른 합치기') >= 0), LOGS);
// 15. 되돌리기가 끊긴 판을 맞추지 못함(needResume) — 그 판을 '되돌림' 으로 적지 않고 이어 하기 단추를 그대로
LOGS.length = 0;
ev({ ev: 'done', cmd: 'undo', ok: false, partial: true, needResume: true, runId: 'r7', why: '끊긴 합치기의 마지막 일 1개를 맞추지 못해 되돌리지 않았습니다 — 이어 하기를 먼저',
     counts: { restored: 0, removed: 0, conflicts: 0, errors: 0 } });
check("15 needResume — '되돌림' 으로 적지 않고 이어 하기 · 되돌리기 단추가 켜진 채", !consConf.last.undone && consConf.last.stopped === true
      && el('cons-resume-btn').disabled === false && el('cons-undo-btn').disabled === false && el('cons-meta').textContent === '이어 하기 먼저', [consConf.last, el('cons-meta').textContent]);
check('15 이어 하기를 먼저 하라고 알린다', LOGS.some(l => l.indexOf('되돌리지 않았습니다') >= 0 && l.indexOf('이어 하기') >= 0), LOGS);

// ── 16. 같은 폴더의 다른 이름(검토 8회차) — 대소문자를 가리지 않는 내장 디스크의 /H/Downloads · /H/downloads. 백엔드는 한 줄 + aliases
reset();
el('twitter-path').value = '/H/Downloads';
el('bsky-path').value = '/H/downloads';
naikakukaiWatches = [{ platform: 'bluesky', target: 'bob', path: '/H/downloads' }, { platform: 'twitter', target: 'al', path: '/H/Other' }];
roots([{ path: '/H/Downloads', exists: true, present: true, id: '1:5', chain: ['1:5', '1:2', '1:1'], aliases: ['/H/downloads'] },
       { path: '/H/Other', exists: true, present: true, id: '1:6', chain: ['1:6', '1:2', '1:1'] }]);
check('16 다른 이름도 정체를 안다(같은 곳)', _consSame('/H/Downloads', '/H/downloads') && _consSame('/H/downloads/', '/H/Downloads')
      && !_consSame('/H/downloads', '/H/Other'), _consInfo);
consConf.target = '/T';
ev({ ev: 'start', cmd: 'run', runId: 'r16', target: '/T', mode: 'move', sources: ['/H/Downloads'], platforms: ['twitter', 'bluesky'], home: '/H', did: true });
ev({ ev: 'done', cmd: 'run', ok: true, runId: 'r16', counts: { placed: 5 }, sources: ['/H/Downloads'], platforms: ['twitter', 'bluesky'], home: '/H', did: true });
CONFIRMS.length = 0;
consolidateRepath();
check('16 저장 경로 바꾸기 — 다른 이름(/H/downloads)을 쓰던 블루스카이 탭 · 内閣会 감시도 모을 곳으로(확인 창에 함께) · 다른 곳은 그대로',
      el('twitter-path').value === '/T' && el('bsky-path').value === '/T' && naikakukaiWatches[0].path === '/T' && naikakukaiWatches[1].path === '/H/Other'
      && /Bluesky 탭: \/H\/downloads/.test(CONFIRMS[0] || '') && /Twitter 탭/.test(CONFIRMS[0] || ''),
      [el('bsky-path').value, naikakukaiWatches, CONFIRMS]);
CONFIRMS.length = 0;
consConf.last.undone = true;
_consRepathRestore(consConf.last, 0);
check('16 되돌리면 각 이름 그대로 예전 값으로(블루스카이 탭 · 감시는 /H/downloads)',
      el('twitter-path').value === '/H/Downloads' && el('bsky-path').value === '/H/downloads' && naikakukaiWatches[0].path === '/H/downloads',
      [el('twitter-path').value, el('bsky-path').value, naikakukaiWatches]);
// 모을 곳이 다른 이름으로 적힌 경우 — 되돌리기의 '지금도 모을 곳을 가리키나' 도 정체로 본다
reset();
roots([{ path: '/I/T', exists: true, present: true, id: '2:7', chain: ['2:7', '2:1'], aliases: ['/I/t'] }]);
el('twitter-path').value = '/I/t';
consConf.last = { runId: 'r16b', target: '/I/T', home: '/H', undone: true, repath: { target: '/I/T', tabs: [{ id: 'twitter-path', label: 'Twitter 탭', from: '/A' }], watches: [] } };
_consRepathRestore(consConf.last, 0);
check('16 탭이 모을 곳의 다른 이름(/I/t)을 가리켜도 되돌린다', el('twitter-path').value === '/A', el('twitter-path').value);

// ── 17. 모을 곳의 링크(다른 이름)인 받은 곳 — 정체가 같으니 '모을 곳과 같아' 빼고 보낸다(도우미가 '겹칩니다' 로 막지 않게)
reset();
consConf.target = '/d/T';
roots([{ path: '/d/Tlink', exists: true, present: true, id: '4:9', chain: ['4:9', '4:2', '4:1'], aliases: ['/d/T'] }]);
consConf.sources = [{ path: '/d/Tlink', label: '링크', on: true }, { path: '/d/A', label: 'A', on: true }];
const q17 = _consRequest();
check('17 켜 둔 받은 곳이 모을 곳의 링크면 요청에서 뺀다', q17.sources.map(s => s.path).join(',') === '/d/A', q17);
reset();
consConf.target = '/d/T';
roots([{ path: '/d/T', exists: true, present: true, id: '4:9', chain: ['4:9', '4:2', '4:1'], aliases: ['/d/Tlink'] },
       { path: '/d/A', exists: true, present: true, id: '4:3', chain: ['4:3', '4:2', '4:1'] }], true);
check('17 불러오기 — 모을 곳(과 그 링크)은 꺼서 넣고 다른 곳은 켠다',
      consConf.sources.length === 2 && consConf.sources.find(s => s.path === '/d/T').on === false && consConf.sources.find(s => s.path === '/d/A').on === true
      && _consSame('/d/Tlink', consConf.target), consConf.sources);
// ── 18. 정리하기 받은 곳이 받은 곳의 다른 이름(/H/Downloads ↔ 기록의 /H/downloads)으로 적혀 있어도 저장 경로 바꾸기가 고친다
reset();
roots([{ path: '/H/downloads', exists: true, present: true, id: '1:50', chain: ['1:50', '1:2', '1:1'], aliases: ['/H/Downloads'] }]);
el('twitter-path').value = '/H/downloads';
organizeConf.overrides = { 'twitter:alice': { source: '/H/Downloads/twitter/alice' }, 'twitter:zed': { source: '/H/Other/twitter/zed' } };
organizeRules = [{ id: 'q1', platform: 'twitter', target: 'w', source: '/H/Downloads/x/w' }];
consConf.last = { runId: 'r18', target: '/V/All', mode: 'move', at: 1, stopped: false, undone: false, sources: ['/H/downloads'],
                  platforms: ['twitter'], home: '/H', did: true };
CONFIRMS.length = 0;
consolidateRepath();
check('18 다른 이름으로 적힌 정리하기 받은 곳 · 규칙도 모을 곳의 같은 자리로(확인 창에 함께) · 다른 곳은 그대로',
      el('twitter-path').value === '/V/All' && organizeConf.overrides['twitter:alice'].source === '/V/All/twitter/alice'
      && organizeRules[0].source === '/V/All/twitter/w' && organizeConf.overrides['twitter:zed'].source === '/H/Other/twitter/zed'
      && /정리하기 받은 곳 \(twitter:alice\)/.test(CONFIRMS[0] || ''), [organizeConf.overrides, organizeRules, CONFIRMS]);

// ── 19. 앞 판(RA)이 옮긴 뒤 새 판(RB)이 아무것도 두기 전에 멈춤 — 마지막 합치기는 RA(저장 경로 기록 포함) · RB 는 이어 하기로(pending)
reset();
el('twitter-path').value = '/A';
consConf.target = '/T';
ev({ ev: 'start', cmd: 'run', runId: 'RA', target: '/T', mode: 'move', sources: ['/A'], platforms: ['twitter'], home: '/H' });
ev({ ev: 'done', cmd: 'run', ok: true, runId: 'RA', counts: { placed: 10 }, sources: ['/A'], platforms: ['twitter'], home: '/H', did: true });
consolidateRepath();
check('19 (준비) RA 의 저장 경로 바꾸기 기록', consConf.last.runId === 'RA' && !!consConf.last.repath && el('twitter-path').value === '/T', consConf.last);
ev({ ev: 'start', cmd: 'run', runId: 'RB', target: '/T', mode: 'move', sources: ['/B'], platforms: ['twitter'], home: '/H', did: false });
ev({ ev: 'done', cmd: 'run', ok: false, stopped: true, runId: 'RB', why: '중지했습니다', counts: { placed: 0, same: 1500 }, sources: ['/B'],
     platforms: ['twitter'], home: '/H', did: false });
check('19 멈춘 빈 새 판 — 마지막 합치기는 RA 그대로(저장 경로 기록 포함) · RB 는 이어 할 판(pending)',
      consConf.last.runId === 'RA' && !!consConf.last.repath && consConf.last.did === true && !consConf.last.stopped
      && consConf.pending && consConf.pending.runId === 'RB' && consConf.pending.stopped === true, [consConf.last, consConf.pending]);
check('19 되돌리기는 RA · 이어 하기는 RB · 두 단추 모두 켜짐', _consLastReq()[0].runId === 'RA' && _consLastReq(true)[0].runId === 'RB'
      && el('cons-undo-btn').disabled === false && el('cons-resume-btn').disabled === false, [_consLastReq(), _consLastReq(true)]);
ev({ ev: 'start', cmd: 'resume', runId: 'RB', target: '/T', mode: 'move', sources: ['/B'], platforms: ['twitter'], home: '/H', did: false });
ev({ ev: 'done', cmd: 'resume', ok: false, stopped: true, runId: 'RB', why: '중지했습니다', counts: { placed: 0 }, sources: ['/B'], platforms: ['twitter'], home: '/H', did: false });
check('19 이어 하기도 아무것도 두기 전에 멈춤 — 여전히 RA · RB pending', consConf.last.runId === 'RA' && !!consConf.last.repath
      && consConf.pending && consConf.pending.runId === 'RB', [consConf.last, consConf.pending]);
ev({ ev: 'start', cmd: 'resume', runId: 'RB', target: '/T', mode: 'move', sources: ['/B'], platforms: ['twitter'], home: '/H', did: false });
ev({ ev: 'done', cmd: 'resume', ok: true, runId: 'RB', counts: { placed: 3 }, sources: ['/B'], platforms: ['twitter'], home: '/H', did: true });
check('19 이어 하기가 둔 것이 있으면 RB 가 마지막 합치기 · pending 없음', consConf.last.runId === 'RB' && consConf.last.did === true
      && !consConf.pending && !consConf.last.fallback, [consConf.last, consConf.pending]);
// 'done' 을 받지 못한 새 판(앱 종료) → 이어 하기가 일지로 보아도 한 일이 없음 — 앞 판으로 돌아간다
consConf.last.repath = { target: '/T', tabs: [], watches: [] };
ev({ ev: 'start', cmd: 'run', runId: 'RC', target: '/T', mode: 'move', sources: ['/C'], platforms: ['twitter'], home: '/H', did: false });
_consRunning = false;
check('19 (준비) start 만 온 RC — 마지막 합치기 자리에(앞 판을 fallback 으로)', consConf.last.runId === 'RC' && consConf.last.fallback
      && consConf.last.fallback.runId === 'RB', consConf.last);
ev({ ev: 'start', cmd: 'resume', runId: 'RC', target: '/T', mode: 'move', sources: ['/C'], platforms: ['twitter'], home: '/H', did: false });
ev({ ev: 'done', cmd: 'resume', ok: true, runId: 'RC', counts: { placed: 0 }, sources: ['/C'], platforms: ['twitter'], home: '/H', did: false });
check('19 한 일 없이 끝난 이어 하기 — 앞 판(RB · 저장 경로 기록)으로 · pending 없음', consConf.last.runId === 'RB' && !!consConf.last.repath && !consConf.pending,
      [consConf.last, consConf.pending]);

// ── 20. 미리 살피는 중에 멈춤 — '미리 살피다 멈춤' · 100% 막대 · 미리 본 숫자 없음 · 마지막 합치기 그대로
reset();
consConf.last = { runId: 'r20', target: '/T', mode: 'copy', at: 1, stopped: false, undone: false, sources: ['/A'], platforms: ['twitter'], home: '/H', did: true };
const b20 = JSON.stringify(consConf.last);
_consRunning = true; _consCmd = 'run';
el('cons-progress-fill').style.width = '0%'; el('cons-kv-same').textContent = '0';
ev({ ev: 'plan', ok: false, cmd: 'run', stopped: true, why: '미리 살피는 중에 멈췄습니다 — 아무것도 옮기거나 복사하지 않았습니다', totals: { same: 506 } });
ev({ ev: 'done', cmd: 'run', ok: false, stopped: true, planStop: true, counts: {}, why: '미리 살피는 중에 멈췄습니다 — 아무것도 옮기거나 복사하지 않았습니다' });
check("20 미리 살피다 멈춤 — 상태 글 · 막대는 0% · '같음' 숫자 0 · 마지막 합치기 그대로",
      el('cons-meta').textContent === '미리 살피다 멈춤' && el('cons-progress-fill').style.width === '0%' && el('cons-kv-same').textContent === '0'
      && JSON.stringify(consConf.last) === b20, [el('cons-meta').textContent, el('cons-progress-fill').style.width, el('cons-kv-same').textContent]);
check("20 '합치지 못했습니다' · '시작하지 못했습니다' 가 아니라 멈춤으로 알린다", !LOGS.some(l => /합치지 못했습니다|시작하지 못했습니다/.test(l))
      && LOGS.some(l => l.indexOf('미리 살피는 중에 멈췄습니다') >= 0), LOGS);

// ── 21. 마지막 'done' 을 받지 못한 판(앱 종료) — 이어 하기에 도우미가 '이미 끝남'(finished · 일지로 잰 did)으로 답하면 그대로 맞춘다
reset();
el('twitter-path').value = '/A';
consConf.target = '/T';
ev({ ev: 'start', cmd: 'run', runId: 'r21', target: '/T', mode: 'move', sources: ['/A'], platforms: ['twitter'], home: '/H', did: false });
_consRunning = false;
_consButtons();   // 앱을 다시 켠 뒤처럼
check('21 (준비) start 만 온 판 — 멈춤 · did=false · 이어 하기 켜짐', consConf.last.stopped === true && consConf.last.did === false
      && el('cons-resume-btn').disabled === false, consConf.last);
ev({ ev: 'done', cmd: 'resume', ok: false, runId: 'r21', finished: true, undone: false, did: true, counts: {}, sources: ['/A'], platforms: ['twitter'],
     home: '/H', why: '이 합치기는 이미 끝나 있었습니다(앱이 끝나며 마지막 알림을 받지 못함) — 기록을 맞췄습니다' });
const vis21 = el('cons-after').hidden === false;
check("21 끝나 있던 판 — 멈춤을 풀고(이어 하기 꺼짐) 일지로 잰 did · '저장 경로 바꾸기' 가 보인다 · 되돌리기는 켜짐",
      consConf.last.runId === 'r21' && consConf.last.stopped === false && consConf.last.did === true && el('cons-resume-btn').disabled === true
      && el('cons-undo-btn').disabled === false && vis21, [consConf.last, vis21]);
CONFIRMS.length = 0;
consolidateRepath();
check('21 저장 경로 바꾸기가 그 판으로 바꾼다(둔 것이 없다고 막지 않음)', el('twitter-path').value === '/T' && !LOGS.some(l => l.indexOf('둔 것이 없어') >= 0), LOGS);
check("21 '합치지 못했습니다' 로 알리지 않는다", !LOGS.some(l => l.indexOf('합치지 못했습니다') >= 0), LOGS);
ev({ ev: 'done', cmd: 'resume', ok: false, runId: 'r21', finished: true, undone: true, did: false, counts: {}, why: '이 합치기는 이미 되돌렸습니다' });
check('21 되돌린 판이라고 답하면 — 되돌림으로 적고 이어 하기 · 되돌리기 모두 꺼짐', consConf.last.undone === true && el('cons-resume-btn').disabled === true
      && el('cons-undo-btn').disabled === true, consConf.last);

// ── 22. 합치기 뒤 보류(검토 10회차) — 백엔드가 알린 쉬는 감시를 보이고, 저장 경로 바꾸기 · 되돌린 뒤 답 · 다시 켜기가 보류를 거둔다
reset();
var RELEASED = [], REFRESH = [];
backend = { consolidateHoldRelease(j) { RELEASED.push(JSON.parse(j)); }, consolidateHolds(j) { REFRESH.push(JSON.parse(j)); } };
el('twitter-path').value = '/A';
naikakukaiWatches = [{ platform: 'twitter', target: 'carol', path: '/A' }, { platform: 'bluesky', target: 'bob', path: '/Z' }];
consConf.target = '/T';
ev({ ev: 'start', cmd: 'run', runId: 'r22', target: '/T', mode: 'move', sources: ['/A'], platforms: ['twitter'], home: '/H', did: false });
onConsolidateHolds(JSON.stringify({ holds: [{ runId: 'r22', kind: 'move', roots: ['/A'], platforms: ['twitter'] }], held: ['twitter\ncarol'] }));
check('22 쉬는 감시 — 그 감시만 쉼으로 · 합치기 탭에 몇 개가 쉬는지', consolidateWatchHeld(naikakukaiWatches[0]) && !consolidateWatchHeld(naikakukaiWatches[1])
      && el('cons-hold-note').hidden === false && el('cons-hold-count').textContent === '1', [el('cons-hold-note').hidden, el('cons-hold-count').textContent]);
ev({ ev: 'done', cmd: 'run', ok: true, runId: 'r22', did: true, counts: { placed: 1, trashed: 1 }, sources: ['/A'], platforms: ['twitter'], home: '/H', mode: 'move' });
check('22 끝난 뒤에도 보류는 그대로(화면이 거두지 않는다 — 사용자가 답할 때까지)', RELEASED.length === 0, RELEASED);
consolidateHoldResume(1);
check("22 '다시 켜기' 는 쉬는 감시에만(쉬지 않는 감시는 아무것도 하지 않음)", RELEASED.length === 0, RELEASED);
consolidateHoldResume(0);
check("22 '다시 켜기' — 그 감시 열쇠만 거둔다", RELEASED.length === 1 && RELEASED[0].watch === 'twitter\ncarol' && !RELEASED[0].runId, RELEASED);
RELEASED.length = 0;
consolidateRepath();
check('22 저장 경로 바꾸기 — 감시를 모을 곳으로 바꾸고 그 판의 보류를 거둔 뒤 목록을 다시 보낸다', naikakukaiWatches[0].path === '/T'
      && RELEASED.some(r => r.runId === 'r22') && REFRESH.length > 0 && REFRESH[REFRESH.length - 1][0].path === '/T', [RELEASED, REFRESH.length]);
// 되돌리기 — 경로를 바꿨던 판: 묻고(예) 보류를 거둔다
RELEASED.length = 0;
onConsolidateHolds(JSON.stringify({ holds: [{ runId: 'r22', kind: 'undo', roots: ['/T'] }], held: ['twitter\ncarol'] }));
ev({ ev: 'done', cmd: 'undo', ok: true, runId: 'r22', counts: { restored: 1, removed: 0 }, conflicts: [] });
check('22 되돌린 뒤 — 저장 경로를 예전으로 돌리고(예) 그 판의 보류를 거둔다', naikakukaiWatches[0].path === '/A' && RELEASED.some(r => r.runId === 'r22'),
      [naikakukaiWatches[0].path, RELEASED]);
// 되돌리기 — 경로를 바꾸지 않았던 판: 묻지 않고 보류를 거둔다 · 아니오로 답해도 거둔다
reset();
RELEASED.length = 0;
naikakukaiWatches = [{ platform: 'twitter', target: 'carol', path: '/T' }];
consConf.target = '/T';
ev({ ev: 'start', cmd: 'run', runId: 'r22b', target: '/T', mode: 'copy', sources: ['/A'], platforms: ['twitter'], home: '/H', did: false });
ev({ ev: 'done', cmd: 'run', ok: true, runId: 'r22b', did: true, counts: { placed: 1 }, sources: ['/A'], platforms: ['twitter'], home: '/H' });
CONFIRMS.length = 0;
ev({ ev: 'done', cmd: 'undo', ok: true, runId: 'r22b', counts: { restored: 0, removed: 1 }, conflicts: [] });
check('22 경로를 바꾸지 않았던 판을 되돌림 — 묻지 않고 보류를 거둔다', CONFIRMS.length === 0 && RELEASED.some(r => r.runId === 'r22b'), [CONFIRMS, RELEASED]);
reset();
RELEASED.length = 0;
el('twitter-path').value = '/A';
naikakukaiWatches = [{ platform: 'twitter', target: 'carol', path: '/A' }];
consConf.target = '/T';
ev({ ev: 'start', cmd: 'run', runId: 'r22c', target: '/T', mode: 'move', sources: ['/A'], platforms: ['twitter'], home: '/H', did: false });
ev({ ev: 'done', cmd: 'run', ok: true, runId: 'r22c', did: true, counts: { placed: 1 }, sources: ['/A'], platforms: ['twitter'], home: '/H' });
consolidateRepath();
RELEASED.length = 0;
const realConfirm = confirm;
confirm = function(m) { CONFIRMS.push(String(m)); return !/예전으로 되돌릴까요/.test(m); };
ev({ ev: 'done', cmd: 'undo', ok: true, runId: 'r22c', counts: { restored: 1 }, conflicts: [] });
confirm = realConfirm;
check('22 되돌린 뒤 경로 되돌리기를 아니오 — 경로는 모을 곳 그대로 · 보류는 거둔다(사용자가 답함)', naikakukaiWatches[0].path === '/T'
      && RELEASED.some(r => r.runId === 'r22c'), [naikakukaiWatches[0].path, RELEASED]);
// ── 23. 검토 11회차 — 되돌린 뒤의 보류는 consConf.last 를 몰라도 거둔다 · 멈춘 되돌리기는 거두지 않는다 · 저장 경로 기록이 있을 때만
//   백엔드에 repathed 를 보낸다(백엔드는 그때만 모을 곳을 보류)
reset();
RELEASED.length = 0;
naikakukaiWatches = [{ platform: 'twitter', target: 'zed', path: '/T' }];
consConf.target = '/T';
consConf.last = null;
CONFIRMS.length = 0;
ev({ ev: 'done', cmd: 'undo', ok: true, runId: 'r23', target: '/T', mode: 'copy', sources: ['/A'], platforms: ['twitter'], counts: { restored: 0, removed: 1 }, conflicts: [] });
check('23 모르던 판(consConf.last 없음)을 되돌림 — 묻지 않고 그 판의 보류를 거둔다(감시가 영영 쉬지 않게)',
      CONFIRMS.length === 0 && RELEASED.some(r => r.runId === 'r23') && consConf.last && consConf.last.runId === 'r23' && consConf.last.undone === true,
      [CONFIRMS, RELEASED, consConf.last]);
reset();
RELEASED.length = 0;
consConf.target = '/T';
consConf.last = { runId: 'r23b', target: '/T', mode: 'move', at: 1, stopped: false, undone: false, sources: ['/A'], platforms: ['twitter'] };
ev({ ev: 'done', cmd: 'undo', ok: false, runId: 'r23b', partial: true, stopped: true, target: '/T', mode: 'move', counts: { restored: 1 }, conflicts: [] });
check('23 멈춘(partial) 되돌리기 — 보류를 거두지 않는다(받은 곳 · 모을 곳이 반쯤)', RELEASED.length === 0 && consConf.last.undone === false, RELEASED);
consConf.last = null;
ev({ ev: 'done', cmd: 'undo', ok: false, runId: 'r23c', partial: true, stopped: true, target: '/T', mode: 'move', counts: { restored: 1 }, conflicts: [] });
ev({ ev: 'done', cmd: 'undo', ok: false, runId: 'r23d', needResume: true, counts: {}, why: 'x' });
check('23 모르던 판의 멈춘 되돌리기 · 아무것도 되돌리지 않은 되돌리기(needResume)도 거두지 않는다', RELEASED.length === 0, RELEASED);
// 되돌리기 요청 — 저장 경로 기록(repath)이 있는 판만 repathed
var UNDO_REQ = [];
backend = { consolidateUndo(j) { UNDO_REQ.push(JSON.parse(j)); }, consolidateHoldRelease(j) { RELEASED.push(JSON.parse(j)); }, consolidateHolds() {} };
reset();
consConf.target = '/T';
_consRunning = false;
consConf.last = { runId: 'r23e', target: '/T', mode: 'move', at: 1, stopped: false, undone: false, repath: { target: '/T', tabs: [], watches: [] } };
consolidateUndoNow();
_consRunning = false;
consConf.last = { runId: 'r23f', target: '/T', mode: 'copy', at: 1, stopped: false, undone: false };
consolidateUndoNow();
_consRunning = false;
consConf.last = null;
consolidateUndoNow();
_consRunning = false;
check('23 되돌리기 요청 — 저장 경로를 바꿨던 판만 repathed(모르는 판 · 바꾸지 않은 판은 없음)', UNDO_REQ.length === 3 && UNDO_REQ[0].repathed === true
      && UNDO_REQ[0].runId === 'r23e' && !UNDO_REQ[1].repathed && UNDO_REQ[1].runId === 'r23f' && !UNDO_REQ[2].repathed && !UNDO_REQ[2].runId, UNDO_REQ);
backend = null;

// ── 24. 검토 12회차 — '저장 경로 바꾸기' 는 consConf.last 로 정한다: 다시 켠 뒤(설정 복원)에도 보이고, 막힌(busy) · 시작 전에
//   실패한 다시 하기는 숨기지 않는다(백엔드가 받아들인 'start' 에서야 숨김). 쉬는 감시 알림 옆에도 그 단추
reset();
var RUN_REQ = [];
backend = { consolidateRun(j) { RUN_REQ.push(JSON.parse(j)); }, consolidateResume(j) { RUN_REQ.push(JSON.parse(j)); },
            consolidateHoldRelease() {}, consolidateHolds() {} };
el('twitter-path').value = '/A';
consConf.target = '/T';
consConf.sources = [{ path: '/A', label: 'A', on: true }];
ev({ ev: 'start', cmd: 'run', runId: 'r24', target: '/T', mode: 'move', sources: ['/A'], platforms: ['twitter'], home: '/H', did: false });
ev({ ev: 'done', cmd: 'run', ok: true, did: true, runId: 'r24', counts: { placed: 3, trashed: 3 }, sources: ['/A'], platforms: ['twitter'], home: '/H' });
_consRunning = false;
check('24 (준비) 끝난 옮기기 — 저장 경로 바꾸기가 보인다', el('cons-after').hidden === false, consConf.last);
// 다시 하기가 수집 중이라 막힘(busy)
_consStart('run', _consRequest());
check("24 시작을 누른 것만으로는 숨기지 않는다(백엔드가 받아들이기 전) · 도는 동안 단추는 꺼짐",
      el('cons-after').hidden === false && el('cons-repath-btn').disabled === true && el('cons-hold-repath-btn').disabled === true && RUN_REQ.length === 1,
      [el('cons-after').hidden, el('cons-repath-btn').disabled, RUN_REQ.length]);
consolidateEvent(JSON.stringify({ ev: 'busy', why: '트위터 수집이 돌고 있습니다' }));
check('24 막힘(busy) 뒤 — 저장 경로 바꾸기가 그대로 보이고 눌린다 · 마지막 합치기 그대로',
      el('cons-after').hidden === false && el('cons-repath-btn').disabled === false && consConf.last.runId === 'r24' && !_consRunning,
      [el('cons-after').hidden, el('cons-repath-btn').disabled, consConf.last]);
// 'start' 전에 실패한 끝(runId 없음 — 미리 살피다 막힘)
_consStart('run', _consRequest());
consolidateEvent(JSON.stringify({ ev: 'plan', ok: false, why: '모을 곳의 빈 공간이 모자랍니다' }));
consolidateEvent(JSON.stringify({ ev: 'done', ok: false, failed: true, why: '모을 곳의 빈 공간이 모자랍니다', counts: {} }));
check("24 'start' 전에 실패한 다시 하기도 숨기지 않는다", el('cons-after').hidden === false && consConf.last.runId === 'r24', [el('cons-after').hidden, consConf.last]);
// 백엔드가 받아들이면('start') 숨긴다
_consStart('run', _consRequest());
consolidateEvent(JSON.stringify({ ev: 'start', cmd: 'run', runId: 'r24b', target: '/T', mode: 'move', sources: ['/A'], platforms: ['twitter'], home: '/H', did: false }));
check("24 'start' 가 오면 숨긴다(새 판이 돈다)", el('cons-after').hidden === true, el('cons-after').hidden);
_consRunning = false;
// 다시 켠 뒤 — 저장된 설정을 되살리면 마지막 합치기로 정한다
function restoreLast(last) {
    el('cons-after').hidden = true;   // HTML 의 기본
    consolidateRestore({ consolidate: { target: '/T', mode: 'move', sources: [{ path: '/A', label: 'A', on: true }], platforms: ['twitter'], last: last } });
    return el('cons-after').hidden === false;
}
const base24 = { runId: 'r24', target: '/T', mode: 'move', at: 1, stopped: false, undone: false, sources: ['/A'], platforms: ['twitter'], home: '/H', did: true };
const shown24 = restoreLast(Object.assign({}, base24));
check('24 다시 켠 뒤(설정 복원) — 둔 것이 있는 끝난 판이면 저장 경로 바꾸기가 보인다', shown24, consConf.last);
CONFIRMS.length = 0;
consolidateRepath();
check('24 다시 켠 뒤에도 그 단추로 그 판의 경로를 바꾼다(기록 repath 포함)', el('twitter-path').value === '/T' && consConf.last.repath
      && el('cons-after').hidden === true, [el('twitter-path').value, consConf.last]);
const hid24 = [Object.assign({}, base24, { stopped: true }), Object.assign({}, base24, { undone: true }), Object.assign({}, base24, { did: false }),
               Object.assign({}, base24, { repath: { target: '/T', tabs: [], watches: [] } }), Object.assign({}, base24, { undoPartial: true }), null]
    .map(restoreLast);
check('24 다시 켠 뒤 — 멈춘 판 · 되돌린 판 · 둔 것 없는 판 · 이미 경로를 바꾼 판 · 반쯤 되돌린 판 · 기록 없음은 숨김', hid24.every(v => !v), hid24);
// 반쯤 되돌린 판은 그 자리에서 숨기고 기록한다 · 아무것도 되돌리지 않은 끝(needResume)은 그대로
consolidateRestore({ consolidate: { target: '/T', mode: 'move', sources: [], platforms: ['twitter'], last: Object.assign({}, base24) } });
ev({ ev: 'done', cmd: 'undo', ok: false, runId: 'r24', partial: true, needResume: true, counts: {}, why: 'x' });   // 도우미의 꼴(partial 과 함께)
const keep24 = el('cons-after').hidden === false;
ev({ ev: 'done', cmd: 'undo', ok: false, runId: 'r24', partial: true, stopped: true, counts: { restored: 2 }, conflicts: [] });
check('24 아무것도 되돌리지 않은 되돌리기는 그대로 · 반쯤 되돌리면 숨기고 undoPartial 로 적는다(다시 켠 뒤에도 숨김)',
      keep24 && el('cons-after').hidden === true && consConf.last.undoPartial === true && consConf.last.undone === false, [keep24, consConf.last]);
backend = null;
_consRunning = false;

// ── 25. 검토 12회차 — 디스크가 빠진 채 이어 한 옮기기: 저장 경로 바꾸기가 그 판의 보류를 통째로 거두지 않는다(빠진 받은 곳은 반쯤 옮겨짐)
reset();
var REL25 = [];
backend = { consolidateHoldRelease(j) { REL25.push(JSON.parse(j)); }, consolidateHolds() {} };
el('twitter-path').value = '/S2';
naikakukaiWatches = [{ platform: 'twitter', target: 'carol', path: '/S1' }, { platform: 'twitter', target: 'dave', path: '/S2' }];
consConf.target = '/T';
ev({ ev: 'start', cmd: 'resume', runId: 'r25', target: '/T', mode: 'move', sources: ['/S2'], skipped: ['/S1'], platforms: ['twitter'], home: '/H', did: true });
ev({ ev: 'done', cmd: 'resume', ok: true, did: true, runId: 'r25', counts: { placed: 2 }, sources: ['/S2'], skipped: ['/S1'], platforms: ['twitter'], home: '/H' });
_consRunning = false;
onConsolidateHolds(JSON.stringify({ holds: [{ runId: 'r25', kind: 'move', roots: ['/S1', '/S2'], platforms: ['twitter'] }], held: ['twitter\ncarol', 'twitter\ndave'] }));
CONFIRMS.length = 0;
consolidateRepath();
check('25 빠진 받은 곳(S1)이 그 판의 보류에 있으면 — S2 를 쓰던 탭 · 감시만 바꾸고 보류는 거두지 않는다(S1 감시는 계속 쉼)',
      el('twitter-path').value === '/T' && naikakukaiWatches[1].path === '/T' && naikakukaiWatches[0].path === '/S1' && REL25.length === 0
      && LOGS.some(l => l.indexOf('계속 쉽니다') >= 0), [REL25, naikakukaiWatches]);
// 빠진 받은 곳이 보류에 없으면(처음부터 빠져 옮긴 것이 없음) 예전처럼 거둔다
reset();
REL25.length = 0;
el('twitter-path').value = '/S2';
naikakukaiWatches = [{ platform: 'twitter', target: 'dave', path: '/S2' }];
consConf.target = '/T';
ev({ ev: 'start', cmd: 'run', runId: 'r25b', target: '/T', mode: 'move', sources: ['/S2'], skipped: ['/S1'], platforms: ['twitter'], home: '/H', did: false });
ev({ ev: 'done', cmd: 'run', ok: true, did: true, runId: 'r25b', counts: { placed: 2 }, sources: ['/S2'], skipped: ['/S1'], platforms: ['twitter'], home: '/H' });
_consRunning = false;
onConsolidateHolds(JSON.stringify({ holds: [{ runId: 'r25b', kind: 'move', roots: ['/S2'], platforms: ['twitter'] }], held: ['twitter\ndave'] }));
consolidateRepath();
check('25 빠진 받은 곳이 보류 뿌리에 없으면(옮긴 것 없음) 저장 경로 바꾸기가 그 판의 보류를 거둔다', REL25.length === 1 && REL25[0].runId === 'r25b', REL25);
onConsolidateHolds(JSON.stringify({ holds: [], held: [] }));
backend = null;
_consRunning = false;
// ── 26. 검토 13회차 — 쉬는 감시 알림의 '저장 경로 바꾸기' 는 그 감시를 쉬게 한 판(runId)으로 바꾼다: 옮기기 r1 이 감시를 쉬게 한 뒤
//   복사 r2 를 해도 r1 의 받은 곳(/A) → r1 의 모을 곳(/T) · r1 의 보류를 거둔다(r2 의 받은 곳 /B 는 그대로). 다시 켠 뒤에도
reset();
var REL26 = [], SAVED26 = [];
backend = { consolidateHoldRelease(j) { REL26.push(JSON.parse(j)); }, consolidateHolds() {}, saveConfig(j) { SAVED26.push(j); } };
el('twitter-path').value = '/A';
el('bsky-path').value = '/B';
naikakukaiWatches = [{ platform: 'twitter', target: 'carol', path: '/A' }];
consConf.target = '/T';
ev({ ev: 'start', cmd: 'run', runId: 'r26a', target: '/T', mode: 'move', sources: ['/A'], platforms: ['twitter'], home: '/H', did: false });
ev({ ev: 'done', cmd: 'run', ok: true, did: true, runId: 'r26a', counts: { placed: 3, trashed: 3 }, sources: ['/A'], platforms: ['twitter'], home: '/H' });
_consRunning = false;
const holds26 = JSON.stringify({ holds: [{ runId: 'r26a', kind: 'move', roots: ['/A'], platforms: ['twitter'] }], held: ['twitter\ncarol'] });
onConsolidateHolds(holds26);
consConf.target = '/T2';
ev({ ev: 'start', cmd: 'run', runId: 'r26b', target: '/T2', mode: 'copy', sources: ['/B'], platforms: ['bluesky'], home: '/H', did: false });
ev({ ev: 'done', cmd: 'run', ok: true, did: true, runId: 'r26b', counts: { placed: 1 }, sources: ['/B'], platforms: ['bluesky'], home: '/H' });
_consRunning = false;
onConsolidateHolds(holds26);   // 복사는 보류를 바꾸지 않는다(Common::consHoldsAfterDone)
check('26 (준비) 마지막 합치기는 복사 r2 · 쉬는 감시 알림이 보이고 단추가 켜져 있다',
      consConf.last.runId === 'r26b' && el('cons-hold-note').hidden === false && el('cons-hold-repath-btn').disabled === false,
      [consConf.last && consConf.last.runId, el('cons-hold-repath-btn').disabled, el('cons-hold-repath-btn').title]);
// 다시 켠 뒤(설정 복원) — 저장된 기록(runs)으로
const saved26 = JSON.parse(SAVED26[SAVED26.length - 1]);
consolidateRestore(saved26);
onConsolidateHolds(holds26);
CONFIRMS.length = 0;
consolidateHoldRepath();
check('26 알림의 단추는 감시를 쉬게 한 r1 으로 — Twitter 탭 · carol 감시 /A → /T(r1 의 모을 곳) · Bluesky 탭(/B, r2)은 그대로',
      el('twitter-path').value === '/T' && naikakukaiWatches[0].path === '/T' && el('bsky-path').value === '/B'
      && CONFIRMS.length === 1 && CONFIRMS[0].indexOf('/A') >= 0 && CONFIRMS[0].indexOf('/B') < 0 && CONFIRMS[0].indexOf('/T2') < 0,
      [el('twitter-path').value, naikakukaiWatches, el('bsky-path').value, CONFIRMS]);
check('26 거두는 보류는 r1 의 것 · r1 의 기록에 저장 경로 기록(repath) · 마지막 합치기(r2)는 그대로',
      REL26.length === 1 && REL26[0].runId === 'r26a' && consConf.last.runId === 'r26b' && !consConf.last.repath
      && consConf.runs.r26a && consConf.runs.r26a.repath && consConf.runs.r26a.repath.target === '/T', [REL26, consConf.last, consConf.runs]);
// 보류가 풀리면 그 판의 기록은 버린다(마지막 합치기 · 이어 할 판은 둔다)
onConsolidateHolds(JSON.stringify({ holds: [], held: [] }));
check('26 보류가 없어진 판의 기록은 버린다', !consConf.runs.r26a, Object.keys(consConf.runs));
backend = null;
_consRunning = false;

// ── 27. 검토 13회차 — 멈춘 · 반쯤 되돌린 · 이어 하기가 먼저인 옮기기는 알림의 단추로도 저장 경로를 바꾸지 않는다(보류도 그대로) ·
//   단추는 꺼지고 까닭을 보인다. 이어 하기로 끝내면 켜진다
reset();
var REL27 = [];
backend = { consolidateHoldRelease(j) { REL27.push(JSON.parse(j)); }, consolidateHolds() {}, saveConfig() {} };
el('twitter-path').value = '/A';
naikakukaiWatches = [{ platform: 'twitter', target: 'carol', path: '/A' }];
consConf.target = '/T';
ev({ ev: 'start', cmd: 'run', runId: 'r27', target: '/T', mode: 'move', sources: ['/A'], platforms: ['twitter'], home: '/H', did: false });
const holds27 = JSON.stringify({ holds: [{ runId: 'r27', kind: 'move', roots: ['/A'], platforms: ['twitter'] }], held: ['twitter\ncarol'] });
onConsolidateHolds(holds27);
ev({ ev: 'done', cmd: 'run', ok: false, stopped: true, did: true, runId: 'r27', counts: { placed: 3 }, sources: ['/A'], platforms: ['twitter'], home: '/H' });
_consRunning = false;
_consButtons();
check('27 멈춘 옮기기 — 알림은 보이되 단추는 꺼지고 까닭(이어 하기)을 보인다',
      el('cons-hold-note').hidden === false && el('cons-hold-repath-btn').disabled === true && el('cons-hold-why').hidden === false
      && el('cons-hold-why').textContent.indexOf('이어 하기') >= 0 && el('cons-hold-repath-btn').title.indexOf('이어 하기') >= 0,
      [el('cons-hold-repath-btn').disabled, el('cons-hold-why').textContent]);
CONFIRMS.length = 0;
LOGS.length = 0;
consolidateHoldRepath();
consolidateRepath();
check('27 멈춘 옮기기 — 누르거나 불러도 탭 · 감시 그대로 · 보류 그대로 · 묻지도 않는다 · 까닭을 로그에',
      el('twitter-path').value === '/A' && naikakukaiWatches[0].path === '/A' && REL27.length === 0 && CONFIRMS.length === 0
      && LOGS.some(l => l.indexOf('이어 하기') >= 0) && !consConf.last.repath, [el('twitter-path').value, REL27, CONFIRMS, LOGS]);
// 이어 하기가 먼저(needResume) · 반쯤 되돌림도 꺼짐
consConf.last.stopped = false;
consConf.last.needResume = true;
_consHoldBtn();
const nr27 = el('cons-hold-repath-btn').disabled;
consConf.last.needResume = false;
consConf.last.undoPartial = true;
_consHoldBtn();
const up27 = el('cons-hold-repath-btn').disabled && el('cons-hold-why').textContent.indexOf('되돌리기') >= 0;
consConf.last.undoPartial = false;
consConf.last.stopped = true;
check('27 이어 하기가 먼저인 판(needResume) · 반쯤 되돌린 판도 단추가 꺼진다', nr27 && up27, [nr27, up27]);
// 되돌리기가 needResume 으로 끝나면 그 판에 적는다
ev({ ev: 'done', cmd: 'undo', ok: false, runId: 'r27', partial: true, needResume: true, counts: {}, why: 'x' });
_consRunning = false;
check('27 되돌리기의 needResume 을 그 판에 적는다(단추 꺼짐)', consConf.last.needResume === true && el('cons-hold-repath-btn').disabled === true, consConf.last);
// 이어 하기로 끝내면 켜지고, 누르면 바꾸고 그 판의 보류를 거둔다
ev({ ev: 'start', cmd: 'resume', runId: 'r27', target: '/T', mode: 'move', sources: ['/A'], platforms: ['twitter'], home: '/H', did: true });
ev({ ev: 'done', cmd: 'resume', ok: true, did: true, runId: 'r27', counts: { placed: 1, trashed: 4 }, sources: ['/A'], platforms: ['twitter'], home: '/H' });
_consRunning = false;
onConsolidateHolds(holds27);
const on27 = el('cons-hold-repath-btn').disabled === false && el('cons-hold-why').hidden === true;
consolidateHoldRepath();
check('27 이어 하기로 끝낸 뒤 — 단추가 켜지고 눌러 바꾼다 · 그 판의 보류를 거둔다',
      on27 && el('twitter-path').value === '/T' && naikakukaiWatches[0].path === '/T' && REL27.length === 1 && REL27[0].runId === 'r27',
      [on27, el('twitter-path').value, REL27]);
onConsolidateHolds(JSON.stringify({ holds: [], held: [] }));
backend = null;
_consRunning = false;

// ── 28. 검토 15회차 — 시작하기 전에 거절한 되돌리기(refused — 받은 곳의 디스크가 빠짐): 아무것도 되돌리지 않았으니 그 판 · 되돌리기 단추 ·
//   <저장 경로 바꾸기> 가 그대로다. 앱이 끝나며 '되돌림' 을 못 받은 판은 도우미의 답(이미 되돌렸습니다)으로 맞춘다
reset();
backend = null;
consConf.target = '/T';
el('twitter-path').value = '/A';
ev({ ev: 'start', cmd: 'run', runId: 'r28', target: '/T', mode: 'copy', sources: ['/A'], platforms: ['twitter'], home: '/H' });
ev({ ev: 'done', cmd: 'run', ok: true, did: true, runId: 'r28', counts: { placed: 3 }, sources: ['/A'], platforms: ['twitter'], home: '/H' });
_consRunning = false;
const last28 = JSON.stringify(consConf.last);
LOGS.length = 0;
ev({ ev: 'done', cmd: 'undo', ok: false, refused: true, counts: { restored: 0, removed: 0, conflicts: 0, errors: 0 }, why: '받은 곳의 디스크가 없어 되돌리지 않았습니다' });
_consButtons();
check('28 거절한 되돌리기 — 되돌리지 않았다고 알리고 그 판 · 단추 · 저장 경로 바꾸기는 그대로',
      el('cons-meta').textContent === '되돌리지 않음' && JSON.stringify(consConf.last) === last28 && el('cons-after').hidden === false
      && el('cons-undo-btn').disabled === false && LOGS.some(l => l.indexOf('디스크가 없어') >= 0), [el('cons-meta').textContent, consConf.last, el('cons-after').hidden, LOGS]);
ev({ ev: 'done', cmd: 'undo', ok: true, runId: 'r28', counts: {}, why: '이 합치기는 이미 되돌렸습니다' });
_consRunning = false;
_consButtons();
check('28 이미 되돌린 판 — 되돌림으로 맞춘다(단추 꺼짐)', consConf.last.undone === true && el('cons-undo-btn').disabled === true && el('cons-after').hidden === true, consConf.last);
// ── 29. 검토 16회차 21 — 되돌리는 중에 앱이 끝난 판: 되돌리기를 시작할 때 '반쯤 되돌림'(undoPartial)을 먼저 적어 두고, 아무것도 되돌리지 않은
//   답이면 앞의 값으로 돌린다. 도우미가 '되돌리다 만 판' 이라고 알려 주면(undoing) 이어 하기의 답이든 거절이든 적는다
var ORDER29 = [], SAVED29 = [];
const saver29 = { consolidateUndo() { ORDER29.push('undo'); }, consolidateResume() { ORDER29.push('resume'); }, consolidateHoldRelease() {}, consolidateHolds() {},
                  saveConfig(j) { ORDER29.push('save'); SAVED29.push(JSON.parse(j).consolidate); } };
const fin29 = more => Object.assign({ runId: 'r29', target: '/T', mode: 'move', at: 1, stopped: false, undone: false, sources: ['/A'], platforms: ['twitter'], home: '/H', did: true }, more || {});
function open29(last) {   // 앱을 막 켠 화면 — 저장된 설정을 되살린다
    reset();
    _consRunning = false;
    backend = saver29;
    el('cons-after').hidden = true;
    consolidateRestore({ consolidate: { target: '/T', mode: 'move', sources: [], platforms: ['twitter'], last: last } });
    ORDER29.length = 0;
    SAVED29.length = 0;
}
function go29(last, how, answer) {   // 되돌리기 · 이어 하기를 눌러 그 답을 받는다
    open29(last);
    if (how === 'undo') consolidateUndoNow(); else consolidateResumeNow();
    if (answer) consolidateEvent(JSON.stringify(Object.assign({ ev: 'done', cmd: how, ok: false, counts: {} }, answer)));
    _consButtons();
    const s = SAVED29[SAVED29.length - 1];
    return { after: el('cons-after').hidden === false, undo: !el('cons-undo-btn').disabled, resume: !el('cons-resume-btn').disabled, block: _consRepathBlock(consConf.last),
             half: !!(consConf.last && consConf.last.undoPartial), kept: !!(s && s.last && s.last.undoPartial), last: consConf.last };
}
const press29 = go29(fin29(), 'undo', null);
check("29 끝난 판을 되돌리기 시작하면 '반쯤 되돌림' 을 먼저 저장하고 나서 보낸다(알림의 단추가 보는 판 기록에도)", ORDER29[0] === 'save' && ORDER29[ORDER29.length - 1] === 'undo'
      && SAVED29[0].last.undoPartial === true && SAVED29[0].runs.r29.undoPartial === true, [ORDER29, SAVED29]);
const quit29 = SAVED29[SAVED29.length - 1];
_consRunning = false;
if (quit29) consolidateRestore(JSON.parse(JSON.stringify({ consolidate: quit29 })));
check('29 그 사이에 앱이 끝났다 켜져도 — 저장 경로 바꾸기를 내밀지 않고 되돌리기는 다시 누를 수 있다', !!quit29 && el('cons-after').hidden === true
      && _consRepathBlock(consConf.last).indexOf('반쯤') === 0 && el('cons-undo-btn').disabled === false, [press29, consConf.last]);
const none29 = [['수집 중이라 막힘', { ev: 'busy', why: '트위터 수집이 돌고 있습니다' }], ['받은 곳의 디스크가 없음', { refused: true, why: 'x' }],
                ['이어 하기가 먼저', { partial: true, needResume: true, runId: 'r29', why: 'x' }]].map(x => [x[0], go29(fin29(), 'undo', x[1])]);
check('29 아무것도 되돌리지 않은 답(막힘 · 거절 · 이어 하기 먼저)이면 앞의 값으로 — 저장된 것도, 저장 경로 바꾸기도 그대로',
      none29.every(x => !x[1].half && !x[1].kept && x[1].after && x[1].undo), none29);
check("29 끝난 판으로 적혀 있어도 '이어 하기가 먼저' 라는 답이면 이어 하기 단추가 켜진다", none29[2][1].resume === true && !none29[0][1].resume, none29[2]);
const was29 = go29(fin29({ undoPartial: true }), 'undo', { refused: true, why: 'x' });
check("29 앞서 '반쯤 되돌림' 이던 판은 거절돼도 그대로다", was29.half && !was29.after && was29.undo, was29);
const ref29 = go29(fin29(), 'undo', { refused: true, undoing: true, runId: 'r29', why: 'x' });
check('29 거절했지만 앞서 되돌리다 만 판이라고 알려 오면(refused · undoing) 적어 두고 저장 경로 바꾸기를 숨긴다', ref29.half && ref29.kept && !ref29.after && ref29.undo, ref29);
const lost29 = [{ stopped: true, why: '멈췄습니다' }, { failed: true, why: '도우미가 끝을 알리지 못했습니다' }].map(a => go29(fin29(), 'undo', a));
check('29 어떻게 됐는지 모르는 끝(도우미를 내림 · 죽음 — runId 없음)은 반쯤 되돌린 것으로 둔다', lost29.every(x => x.half && x.kept && !x.after && x.undo), lost29);
const cut29 = go29(fin29(), 'undo', { partial: true, undoing: true, runId: 'r29', why: '되돌리는 중에 받은 곳의 디스크가 빠졌습니다' });
check('29 되돌리는 중에 디스크가 빠진 답(partial · undoing — 숫자는 아직 0) — 반쯤 되돌린 판으로', cut29.half && cut29.kept && !cut29.after && !cut29.last.undone && cut29.undo, cut29);
const all29 = go29(fin29(), 'undo', { ok: true, runId: 'r29', counts: { restored: 3 } });
check("29 다 되돌리면 '되돌림' 만 남는다", all29.last.undone === true && !all29.half && !all29.kept && !all29.after && !all29.undo, all29);
// 멈춘 판을 되돌리다 앱이 끝난 뒤 이어 하기 — 도우미는 '되돌리는 중에 멈췄다' 고 답한다(찾아낸 시나리오 그대로)
const half29 = go29(fin29({ stopped: true }), 'resume', { finished: true, undone: false, undoing: true, did: true, runId: 'r29', sources: ['/A'], platforms: ['twitter'], home: '/H',
    why: '이 합치기는 되돌리는 중에 멈췄습니다 — 되돌리기를 다시 누르면 이어서 되돌립니다' });
check("29 멈춘 판의 이어 하기에 '되돌리다 만 판'(undoing) — 끝난 판으로 보지 않는다: 저장 경로 바꾸기는 숨기고 되돌리기만", half29.half && half29.kept && !half29.after && half29.undo && !half29.resume
      && half29.block.indexOf('반쯤') === 0 && el('cons-meta').textContent === '되돌리다 만 판' && SAVED29[SAVED29.length - 1].runs.r29.undoPartial === true, [half29, el('cons-meta').textContent]);
const end29 = go29(fin29({ stopped: true }), 'resume', { finished: true, undone: false, did: true, runId: 'r29', sources: ['/A'], platforms: ['twitter'], home: '/H', why: 'x' });
check('29 정말 끝나 있던 판이면 저장 경로 바꾸기가 보인다', !end29.half && end29.after && !end29.resume && el('cons-meta').textContent === '끝나 있던 판', [end29, el('cons-meta').textContent]);
const keep29 = go29(fin29({ stopped: true, undoPartial: true }), 'resume', { finished: true, undone: false, did: true, runId: 'r29', sources: ['/A'], platforms: ['twitter'], home: '/H', why: 'x' });
check("29 끝나 있던 판으로 다시 적을 때 '반쯤 되돌림' 을 잃지 않는다", keep29.half && !keep29.after, keep29);
const fb29 = go29(fin29({ stopped: true, did: false, fallback: fin29({ runId: 'r28' }) }), 'resume', { finished: true, undone: false, undoing: true, did: false, runId: 'r29', why: 'x' });
check('29 거의 다 되돌린 판(남은 것 없음)도 앞 판으로 넘어가지 않는다 — 되돌리기를 마저 할 수 있게', fb29.last.runId === 'r29' && fb29.half && fb29.undo, fb29);
// 모을 곳의 디스크가 빠짐 — 까닭만 온다
el('cons-progress-fill').style.width = '37%';
const away29 = go29(fin29({ stopped: true }), 'resume', { why: '모을 곳이 비어 있습니다(디스크가 빠졌을 수 있습니다)' });
check('29 모을 곳의 디스크가 빠진 이어 하기(까닭만) — 판은 그대로 · 이어 하기 켜짐 · 막대를 채우거나 끝이라고 하지 않는다', away29.last.stopped === true && away29.resume && away29.undo && !away29.after
      && el('cons-progress-fill').style.width === '0%' && el('cons-meta').textContent === '하지 못함' && LOGS.some(l => l.indexOf('모을 곳이 비어') >= 0),
      [away29, el('cons-progress-fill').style.width, el('cons-meta').textContent]);
// 화면이 모르는 판(설정이 없음)을 도우미가 골라 되돌렸다
const new29 = go29(null, 'undo', { partial: true, needResume: true, runId: 'r30', why: 'x' });
check("29 모르던 판에 '이어 하기가 먼저' — 멈춘 판으로 적어 이어 하기 · 되돌리기가 모두 켜진다", new29.last && new29.last.runId === 'r30' && new29.last.stopped === true && new29.last.needResume === true
      && new29.resume && new29.undo && !new29.after, new29);
const new29b = go29(null, 'undo', { partial: true, stopped: true, undoing: true, runId: 'r31', mode: 'move', counts: { restored: 2 }, why: 'x' });
check('29 모르던 판을 되돌리다 멈춤 — 반쯤 되돌린 판으로(되돌리기만 켜진다)', new29b.last && new29b.last.runId === 'r31' && new29b.half && new29b.kept && !new29b.last.undone && new29b.undo && !new29b.resume
      && new29b.block.indexOf('반쯤') === 0, new29b);
backend = null;
_consRunning = false;
print('END');
