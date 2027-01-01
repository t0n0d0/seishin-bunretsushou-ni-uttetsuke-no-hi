// 판의 상태(index.html) 단위 시험 — unit_run_state.py 가 화면의 <script> 를 모두 가짜 화면(창 하나 = realm 하나)에서 돌리고, 여기서 백엔드
// 노릇을 하며 신호를 앱과 같은 차례로 보낸다. 화면 · 앱 · 네트워크 없음. 줄마다 '✔ 이름' · '✘ 이름 — 자세히'.
// 2026-12-24(판 하나 = 깃발 하나): 1 하나씩 받기 · 2 실패한 판 · 3 중지 · 4 앞 판이 마무리하는 동안 다시 시작 · 5 목록(실패한 줄) · 6 줄 하나 중지 · 재시작 ·
//   7 목록과 하나씩 받기를 함께 · 8 목록과 새 글 확인 · 内閣会 폴링 · 9 일괄 창(오류 · 거절 · 중지) · 10 그 목록을 시작하지 않은 창 · 11 핸드폰 폭 ·
//   12 유튜브 · 니코동 · 크롤은 예전 규칙 · 13 끝난 목록 뒤의 중지 · 14 멈춘 목록 뒤 곧바로 새 목록 · 15 받아들여지지 않은 시작
// 검토 16회차(2026-12-24): 16 기록 칸의 글(남의 이름에 든 태그) · 17 정리하기 칸에 적는 중의 자동 정리 · 18 메뉴에서 빠진 고르기 값 · Asked 방법 ·
//   19 창마다 답하는 찾아보기 · 불러온 경로의 저장 · 검토 19회차: 20 대상 칸의 글 → 이름(백엔드와 같은 표)

let COUNT = 0;
function check(name, ok, detail) {
    COUNT++;
    print((ok ? '  ✔ ' : '  ✘ ') + name + (ok || detail === undefined ? '' : '  — ' + JSON.stringify(detail)));
}
const J = JSON.stringify, PAGE = JSON.parse(readFile('page.json')), PRELUDE = readFile('prelude.js');
const OPENED = [];
function scene(no, f) { try { f(); } catch (e) { check(no + ' 끝까지 보지 못했다', false, String(e) + ' ' + String(e.stack || '').split('\n').slice(0, 4).join(' < ')); } }

// ── 창 하나. hash 가 있으면 별도 창('#window=<탭>')
function openPage(hash) {
    const R = $.createRealm(), run = code => R.evalScript(code);
    run("var TREE = JSON.parse(readFile('page.json')).tree, HASH = " + J(hash) + ';');
    run(PRELUDE);
    PAGE.scripts.forEach((s, i) => { try { run(s); } catch (e) { run('ERRORS').push('script ' + i + ' ' + e); } });
    run("pageReady(); setConfig('{}'); restoreFormData('{}')");   // 백엔드가 붙고 저장된 설정(빈 것)이 왔다
    // 정리하기를 부른 플랫폼 — 진짜 정리는 17 에서만 본다
    run("var FLIPS = 0, ORGANIZED = [], _realOrganize = window.organizeAfterCollection; window.organizeAfterCollection = p => { ORGANIZED.push(p); return false; }; var $id = id => document.getElementById(id);");
    const w = { run, hash, val: code => JSON.parse(run('JSON.stringify(' + code + ' === undefined ? null : ' + code + ')')) };
    w.keys = p => { const [a, b] = w.val(`[$id('${p}-start-btn').disabled, $id('${p}-stop-btn').disabled]`); return a && !b ? '받는 중' : !a && b ? '쉼' : a + '/' + b; };
    // [중지] 가 잠깐이라도 잠기거나 풀리면 센다 — 끝 신호 여럿이 한꺼번에 와서 끝난 모습만 보면 깜빡임을 놓친다
    w.watch = p => w.run(`FLIPS = 0; (b => { let v = b.disabled; Object.defineProperty(b, 'disabled', { configurable: true, get: () => v, set(x) { if (!!x !== v) FLIPS++; v = !!x; } }); })($id('${p}-stop-btn'))`);
    w.flips = () => w.run('FLIPS');
    w.shown = () => w.val("[$id('stat-posts'), $id('stat-media'), $id('stat-status')].map(e => e.textContent)").join(' ');       // 위쪽의 셈 칸(지금 탭)
    w.led = p => w.run(`document.querySelector('.sidebar-nav .nav-item[data-plat="${p}"]').getAttribute('data-led')`);
    w.log = id => w.val(`Array.from($id('${id}').children).map(e => e.textContent.replace(/^\\[[\\d:]+\\] /, ''))`);
    w.states = p => w.val(`Object.values((_multis.${p} || { states: {} }).states)`).join(' ');
    w.row = (p, i) => w.val(`(s => s && [s.posts, s.media, s.status].join(' '))(_multis.${p}.statsByKey['${p}#${i}'])`);
    w.last = (p, i) => w.val(`(l => l && [l.status, l.posts, l.media].join(' '))((platformTargets.${p}[${i}].last))`);
    w.box = p => { w.run(`_updateMultiProgressNow('${p}')`); return w.run(`$id('${p === 'bluesky' ? 'bsky' : p}-multi-progress').textContent`); };
    OPENED.push(w);
    return w;
}

// ── 백엔드 노릇 — 신호의 차례는 HanishikiBackend.cpp 와 같다(startCollection · stopRuns · collectionDone). runBegan 은 옛 화면에 없어 있을 때만 부른다
function makeApp() {
    const app = { wins: [], runs: {}, waits: {}, sent: [], refuse: null }, plain = key => key.split('#')[0];
    const all = js => app.wins.forEach(w => w.run(js)), main = js => app.wins[0].run(js);
    const busy = p => Object.keys(app.runs).some(k => plain(k) === p && !app.runs[k].stopped && !app.runs[k].poll) || Object.keys(app.waits).some(k => plain(k) === p);
    const began = key => all(`window.runBegan && runBegan(${J(key)})`), keys = p => all(`setRunning(${J(p)}, ${busy(p)})`);
    const stats = (key, posts, media, status) => all(`updateStats(${posts}, ${media}, ${J(status)}, ${J(key)})`);
    const ended = p => main(`onCollectionEnded(${J(p)}, ${busy(p)})`);
    const go = (key, run) => { app.runs[key] = Object.assign({ posts: 0, media: 0 }, run); began(key); if (!app.runs[key].poll) keys(plain(key)); };
    app.busy = busy;
    app.stats = stats;
    app.open = hash => { const w = openPage(hash || ''); app.wins.push(w); return w; };
    app.pass = ms => app.wins.forEach(w => w.run('pass(' + ms + ')'));
    app.start = cfg => {
        const p = cfg.platform, key = cfg._parallelKey || p, old = app.runs[key];
        if (app.refuse && app.refuse(cfg)) { keys(p); stats(key, 0, 0, '오류'); if (key === p) main(`onCollectionRefused(${J(p)})`); return; }
        if (old && !old.stopped && !old.poll) { stats(key, old.posts, old.media, '수집 중'); keys(p); if (key === p) main(`onCollectionRefused(${J(p)})`); return; }   // 이미 수집 중
        if (old) { app.waits[key] = cfg; began(key); keys(p); stats(key, 0, 0, '차례 기다리는 중'); return; }
        go(key, { target: cfg.target });
    };
    app.stop = name => {
        const p = plain(name), mine = k => name === p ? plain(k) === p : k === name;
        Object.keys(app.waits).filter(mine).forEach(k => { delete app.waits[k]; stats(k, 0, 0, '중단됨'); });
        Object.keys(app.runs).filter(k => mine(k) && !app.runs[k].stopped).forEach(k => { const r = app.runs[k]; r.stopped = true; stats(k, r.posts, r.media, '중단됨'); });
        keys(p);
    };
    app.check = p => { go(p, { check: true }); stats(p, 0, 0, '수집 중'); };         // [새 글 확인]
    app.poll = p => { go(p, { poll: true }); stats(p, 0, 0, '수집 중'); };           // 内閣会 폴링 — 단추를 켜지 않는다
    // 백엔드에 온 부름을 처리한다(창마다 부른 차례대로)
    app.pump = () => app.wins.forEach(w => w.run('CALLS.splice(0)').forEach(c => {
        if (!/^(?:startCollection|stopCollection|checkNewPosts)$/.test(c[0])) return;
        app.sent.push(c[0] + ' ' + (c[0] === 'startCollection' ? JSON.parse(c[1])._parallelKey || JSON.parse(c[1]).platform : c[1]));
        if (c[0] === 'startCollection') app.start(JSON.parse(c[1])); else if (c[0] === 'stopCollection') app.stop(c[1]); else app.check(c[1]);
    }));
    app.stat = (key, posts, media, status) => { Object.assign(app.runs[key], { posts, media }); stats(key, posts, media, status || '수집 중'); };
    // 그 열쇠의 판(워커)이 정말 끝났다. how: '완료' · '오류'
    app.end = (key, how, more) => {
        const r = app.runs[key], p = plain(key), again = key in app.waits, m = Object.assign({ posts: r.posts, media: r.media }, more);
        delete app.runs[key];
        if (!again) { stats(key, m.posts, m.media, r.stopped ? '중단됨' : how); if (!r.stopped && !r.check && !r.poll) stats(key, m.posts, m.media, 'Done'); }
        if (key !== p) all(`window._tlTrackEnd && _tlTrackEnd(${J(key)}, ${J(Object.assign({ errors: 0, failed: how === '오류', newest: 0, early: 0, stopped: !!r.stopped, target: r.target, again }, m))})`);
        if (!r.poll) keys(p);
        if (!r.check || m.media > 0) ended(p);
        if (again) { const cfg = app.waits[key]; delete app.waits[key]; go(key, { target: cfg.target }); }
    };
    return app;
}
// 트위터 계정 하나와 대상들을 든 창
function twitter(app, targets, hash) {
    const w = app.open(hash);
    w.run(`accounts.twitter = [{ name: 'acc', auth_token: 'x', ct0: 'y' }]; $id('twitter-path').value = '/D/save';
           platformTargets.twitter = ${J((targets || []).map(t => typeof t === 'string' ? { target: t, enabled: true, accountIdx: 'all' } : t))}; renderPlatformTargetList('twitter')`);
    return w;
}
const single = (w, name) => w.run(`$id('twitter-target').value = ${J(name)}; startTwitter()`), list = w => w.run("$id('twitter-target').value = ''; startTwitter()");
const count = (lines, part) => lines.filter(l => l.includes(part)).length;

// ── 1. 하나씩 받기
scene(1, () => {
    const app = makeApp(), w = twitter(app);
    single(w, 'aaa');
    check('1 누른 순간 [시작] 이 잠기고 [중지] 가 풀린다(백엔드의 답 전에)', w.keys('twitter') === '받는 중', w.keys('twitter'));
    app.pump();
    check('1 받아들여지면 0 부터 · 수집 중', w.shown() === '0 0 수집 중' && w.keys('twitter') === '받는 중' && w.led('twitter') === 'live', w.shown());
    app.stat('twitter', 5, 3, '다운로드 3/12');
    check('1 받는 동안의 셈과 글', w.shown() === '5 3 다운로드 3/12' && w.run("$id('global-active').textContent") === '1', w.shown());
    app.end('twitter', '완료', { posts: 12, media: 7 });
    check('1 끝나면 받은 만큼 · 단추가 풀리고 · 정리하기를 한 번 부른다', w.shown() === '12 7 Done' && w.keys('twitter') === '쉼' && w.led('twitter') === 'idle' && w.val('ORGANIZED').join() === 'twitter',
          [w.shown(), w.keys('twitter'), w.val('ORGANIZED')]);
});

// ── 2. 실패한 판 — 맨 끝의 'Done' 이 보이던 '오류' 를 지우지 않는다(일괄 창은 그 'Done' 을 본다 — 9)
scene(2, () => {
    const app = makeApp(), w = twitter(app);
    single(w, 'aaa'); app.pump();
    app.stat('twitter', 2, 1);
    app.end('twitter', '오류', { posts: 4, media: 2 });
    check("2 실패한 판은 '오류' 로 남는다 · 셈은 받은 만큼", w.shown() === '4 2 오류' && w.keys('twitter') === '쉼', w.shown());
    check('2 옆줄의 불 · 현황판도 오류', w.led('twitter') === 'err' && w.run("switchTab('dashboard'); document.querySelector('.dash-card .dc-tag').textContent") === '오류', w.led('twitter'));
    w.run("switchTab('twitter')");
    check('2 다른 탭에 갔다 와도 오류', w.shown() === '4 2 오류', w.shown());
    single(w, 'bbb'); app.pump();
    check('2 다음 판이 시작하면 걷힌다', w.shown() === '0 0 수집 중' && w.led('twitter') === 'live', w.shown());
    app.end('twitter', '완료', { posts: 1, media: 1 });
    check('2 그 판이 잘 끝나면 오류가 아니다', w.shown() === '1 1 Done' && w.led('twitter') === 'idle', w.shown());
    w.run("updateStats(0, 0, '오류', 'twitter'); updateStats(3, 1, '다운로드 1/2', 'twitter'); updateStats(3, 2, 'Done', 'twitter')");
    check("2 오류 뒤에 도는 상태가 왔으면 그 뒤의 'Done' 은 끝이다", w.shown() === '3 2 Done', w.shown());
});

// ── 3. 중지 — 곧바로 풀리고, 정말 끝날 때 한 번 더 와도 그대로다
scene(3, () => {
    const app = makeApp(), w = twitter(app);
    single(w, 'aaa'); app.pump();
    app.stat('twitter', 9, 4);
    w.run('stopTwitter()'); app.pump();
    check('3 [중지] 는 백엔드를 한 번 부른다', count(app.sent, 'stopCollection') === 1 && app.sent.includes('stopCollection twitter'), app.sent);
    check('3 곧바로 중단됨 · 단추가 풀린다 · 셈은 그대로', w.shown() === '9 4 중단됨' && w.keys('twitter') === '쉼', [w.shown(), w.keys('twitter')]);
    app.end('twitter', '완료', { posts: 10, media: 5 });
    check("3 정말 끝난 뒤에도 중단됨 — 'Done' 이 없다", w.shown() === '10 5 중단됨' && w.keys('twitter') === '쉼', w.shown());
});

// ── 4. 멈춘 판이 마무리하는 동안 다시 시작 — 앞 판의 늦은 끝이 새 판의 단추 · 셈을 건드리지 않는다
scene(4, () => {
    const app = makeApp(), w = twitter(app);
    single(w, 'aaa'); app.pump();
    app.stat('twitter', 9, 4);
    w.run('stopTwitter()'); app.pump();
    single(w, 'bbb'); app.pump();
    check('4 앞 판이 끝날 때까지 차례를 기다린다', w.shown() === '0 0 차례 기다리는 중' && w.keys('twitter') === '받는 중' && w.led('twitter') === 'live', w.shown());
    const n = w.val('ORGANIZED').length;
    w.watch('twitter');
    app.end('twitter', '완료', { posts: 10, media: 5 });
    check('4 앞 판의 끝이 [중지] 를 한순간도 잠그지 않는다 · 새 판이 0 부터', w.keys('twitter') === '받는 중' && w.flips() === 0 && /^0 0 /.test(w.shown()), [w.keys('twitter'), w.flips(), w.shown()]);
    check('4 다른 판이 돌거나 기다리면(busy) 정리하기를 부르지 않는다', w.val('ORGANIZED').length === n, w.val('ORGANIZED'));
    app.stat('twitter', 2, 2);
    app.end('twitter', '완료');
    check('4 새 판의 끝은 그대로 온다', w.shown() === '2 2 Done' && w.keys('twitter') === '쉼' && w.val('ORGANIZED').length === n + 1, [w.shown(), w.val('ORGANIZED')]);
});

// ── 5. 목록 — 줄 하나가 끝나도 나머지가 받는 중이면 [중지] 는 그대로다
scene(5, () => {
    const app = makeApp(), w = twitter(app, ['aaa', { target: 'off', enabled: false, accountIdx: 'all' }, 'bbb', 'ccc']);
    list(w);
    app.pump();
    check('5 켜진 대상마다 줄 하나 · 제 열쇠로 보낸다', w.states('twitter') === 'running running running' && Object.keys(app.runs).join() === 'twitter#0,twitter#1,twitter#2', [w.states('twitter'), Object.keys(app.runs)]);
    app.stat('twitter#0', 28, 11);
    app.stat('twitter#1', 1, 0);
    w.watch('twitter');
    app.end('twitter#0', '완료', { posts: 30, media: 12 });
    check('5 줄 하나가 끝나도 [중지] 가 한순간도 잠기지 않는다', w.keys('twitter') === '받는 중' && w.flips() === 0, [w.keys('twitter'), w.flips()]);
    check('5 그 줄은 완료 · 마지막 셈이 그대로 적힌다', w.states('twitter') === 'done running running' && w.last('twitter', 0) === 'done 30 12', [w.states('twitter'), w.last('twitter', 0)]);
    app.end('twitter#1', '오류', { posts: 2, media: 0 });
    check("5 실패한 줄은 'Done' 이 와도 오류로 남는다", w.states('twitter') === 'done error running' && w.last('twitter', 2) === 'error 2 0' && w.row('twitter', 1) === '2 0 오류',
          [w.states('twitter'), w.last('twitter', 2), w.row('twitter', 1)]);
    check("5 진행 상자에 ✗ 와 '오류'", /✗ 2\. bbb \[전체\]20오류/.test(w.box('twitter')) && w.box('twitter').includes('진행중 1 · 완료 1 · 오류 1'), w.box('twitter'));
    check('5 도는 줄이 남아 있으면 정리하기를 부르지 않는다 · 끝 줄도 아직', w.val('ORGANIZED').length === 0 && count(w.log('twitter-log'), '병렬 다중 수집 종료') === 0, w.val('ORGANIZED'));
    app.stat('twitter#2', 3, 3);
    app.end('twitter#2', '완료', { posts: 3, media: 3, errors: 2 });
    app.pass(1000);
    check('5 모두 끝나면 단추가 풀리고 정리하기를 한 번', w.keys('twitter') === '쉼' && w.val('ORGANIZED').join() === 'twitter', [w.keys('twitter'), w.val('ORGANIZED')]);
    check('5 오류 줄이 있던 줄도 오류로 둔다(오류 난 것만 다시에 들어가게)', w.states('twitter') === 'done error error' && w.last('twitter', 3) === 'error 3 3', w.states('twitter'));
    app.wins.forEach(x => x.run("updateStats(3, 3, 'Done', 'twitter#2'); checkMultiAllDone('twitter')")); app.pass(1000);
    const end = w.log('twitter-log').filter(l => l.includes('병렬 다중 수집 종료'));
    check('5 끝 줄은 한 번 · 결과를 센다', end.length === 1 && end[0].includes('완료 1 · 오류 2 / 3'), end);
    app.pass(2000);
    check("5 대상 목록의 '오류 난 것만 다시' 에 그 수", w.run("$id('twitter-target-list').querySelector('[data-act=\"retry\"]').textContent") === '오류 난 것만 다시 (2)',
          w.run("$id('twitter-target-list').querySelector('[data-act=\"retry\"]').textContent"));
});
scene(5, () => {
    const app = makeApp(), w = twitter(app, ['aaa', 'bbb', 'ccc']), of = (i, k) => w.val(`platformTargets.twitter[${i}].${k}`);
    list(w); app.pump();
    app.end('twitter#0', '오류', { gone: 'suspended' });
    check("5 없는 계정은 오류가 아니다 — 결과는 'gone' · 줄은 끝난 것", w.last('twitter', 0) === 'gone 0 0' && of(0, 'gone.checks') === 1 && w.states('twitter') === 'done running running', [w.last('twitter', 0), w.states('twitter')]);
    app.end('twitter#1', '완료', { posts: 8, media: 4, fresh: 4, early: 10, newest: 77, reached: true });
    check('5 새 글 수 · 일찍 멈춤 · 가장 새 글을 적는다', of(1, 'last.fresh') === 4 && of(1, 'last.early') === 10 && of(1, 'newest') === 77 && of(1, 'newAt') === of(1, 'last.at'), of(1, 'last'));
    w.run("_tlTrackEnd('twitter#2', { posts: 99, media: 99, errors: 0, failed: false, stopped: false, again: false, target: 'zzz' })");
    check('5 다른 대상의 끝은 받지 않는다', w.states('twitter') === 'done done running' && w.last('twitter', 2) === null, w.states('twitter'));
    w.run("platformTargets.twitter[2].target = 'ccc2'");   // 받는 사이에 아이디를 고쳤다
    app.end('twitter#2', '완료', { posts: 5, media: 5 }); app.pass(1000);
    check('5 받는 사이 아이디를 고친 줄도 끝난다(고친 대상의 결과로는 적지 않는다)', w.states('twitter') === 'done done done' && w.last('twitter', 2) === null && count(w.log('twitter-log'), '병렬 다중 수집 종료') === 1, [w.states('twitter'), w.last('twitter', 2)]);
    w.run("accounts.bluesky = [{ name: 'b' }]; platformTargets.bluesky = [{ target: 'ddd', enabled: true, accountIdx: 'all' }]; $id('bsky-path').value = '/D/save'; startPlatformMulti('bluesky')"); app.pump();
    app.stat('bluesky#0', 3, 1);
    check('5 블루스카이 목록의 진행 상자 · 기록도 보인다', w.box('bluesky').includes('1. ddd [전체]31수집 중') && count(w.log('bluesky-log'), '병렬 다중 수집 시작') === 1, w.log('bluesky-log'));
});

// ── 6. 줄 하나만 멈추고 다시
scene(6, () => {
    const app = makeApp(), w = twitter(app, ['aaa', 'bbb']), row = act => w.run(`Array.from($id('twitter-multi-progress').querySelectorAll('button'))[1].getAttribute('onclick')`).startsWith(act);
    list(w); app.pump();
    app.stat('twitter#0', 1, 1); app.stat('twitter#1', 5, 5);
    w.run("stopMultiItem('twitter', 1)"); w.run('pass(20)');
    check('6 ⏹ 는 답을 기다리지 않고 그 줄만 멈춘 것으로', w.states('twitter') === 'running stopped' && row('startMultiItem'), w.states('twitter'));
    app.pump();
    check('6 그 줄만 멈춘다 · 나머지가 도니 [중지] 는 그대로', app.sent.slice(-1)[0] === 'stopCollection twitter#1' && !app.runs['twitter#0'].stopped && w.keys('twitter') === '받는 중' && w.last('twitter', 1) === 'stopped 5 5',
          [app.sent.slice(-1), w.keys('twitter'), w.last('twitter', 1)]);
    w.run("startMultiItem('twitter', 1)"); w.run('pass(20)');
    check('6 곧바로 ▶ — 다시 도는 줄 · 0 부터', w.states('twitter') === 'running running' && row('stopMultiItem') && w.row('twitter', 1).startsWith('0 0 '), [w.states('twitter'), w.row('twitter', 1)]);
    app.pump();
    check('6 앞 판이 끝날 때까지 기다린다고 보인다', w.row('twitter', 1) === '0 0 차례 기다리는 중', w.row('twitter', 1));
    app.end('twitter#1', '완료', { posts: 6, media: 6 });
    check('6 앞 판의 늦은 끝(again)은 새 판에 섞이지 않는다', w.states('twitter') === 'running running' && w.row('twitter', 1).startsWith('0 0 ') && w.last('twitter', 1) === 'stopped 5 5' && w.keys('twitter') === '받는 중',
          [w.states('twitter'), w.row('twitter', 1), w.last('twitter', 1)]);
    app.stat('twitter#1', 2, 1);
    app.end('twitter#1', '완료', { posts: 3, media: 1 });
    check('6 새 판의 결과가 적힌다', w.states('twitter') === 'running done' && w.last('twitter', 1) === 'done 3 1', [w.states('twitter'), w.last('twitter', 1)]);
    w.run("startMultiItem('twitter', 1); stopMultiItem('twitter', 1); startMultiItem('twitter', 1); stopMultiItem('twitter', 1)");
    app.pump();
    check('6 ▶⏹▶⏹ 를 잇달아 눌러도 멈춘 채로 끝난다', w.states('twitter') === 'running stopped' && w.row('twitter', 1).endsWith('중단됨'), [w.states('twitter'), w.row('twitter', 1)]);
    app.end('twitter#1', '완료');
    app.end('twitter#0', '완료');
    app.pass(1000);
    check('6 끝 줄은 멈춘 줄도 센다', count(w.log('twitter-log'), '완료 1 · 오류 0 · 중지 1 / 2') === 1 && w.keys('twitter') === '쉼', w.log('twitter-log').slice(-2));
    w.run("startMultiItem('twitter', 1)"); app.pump();
    app.end('twitter#1', '완료'); app.pass(1000);
    check('6 끝난 목록의 한 줄만 다시 돌려도 끝 줄이 그 결과로 나온다', count(w.log('twitter-log'), '병렬 다중 수집 종료') === 2 && w.log('twitter-log').slice(-1)[0].includes('완료 2 · 오류 0 / 2'), w.log('twitter-log').slice(-2));
});

// ── 7. 하나씩 받기와 목록을 함께 — 서로의 단추 · 상태를 건드리지 않는다
scene(7, () => {
    const app = makeApp(), w = twitter(app, ['aaa', 'bbb']);
    single(w, 'zed'); app.pump();
    app.stat('twitter', 4, 4);
    w.run("startPlatformMulti('twitter', platformTargets.twitter)"); app.pump();
    check('7 목록을 시작해도 하나씩 받기의 셈은 그대로', w.shown() === '4 4 수집 중', w.shown());
    w.watch('twitter');
    app.end('twitter#0', '완료'); app.end('twitter#1', '완료'); app.pass(1000);
    check('7 목록이 모두 끝나도 하나씩 받는 판의 [중지] 는 그대로', w.keys('twitter') === '받는 중' && w.flips() === 0 && count(w.log('twitter-log'), '병렬 다중 수집 종료') === 1, [w.keys('twitter'), w.flips()]);
    check('7 그 판의 셈도 그대로 · 정리하기는 아직', w.shown() === '4 4 수집 중' && w.val('ORGANIZED').length === 0, [w.shown(), w.val('ORGANIZED')]);
    app.end('twitter', '완료');
    check('7 그 판까지 끝나면 풀린다', w.keys('twitter') === '쉼' && w.val('ORGANIZED').join() === 'twitter', w.keys('twitter'));

    w.run("startPlatformMulti('twitter', platformTargets.twitter)"); app.pump();
    app.stats('twitter', 4, 4, '중단됨');   // 곁의 하나씩 받기만 멈췄다
    check("7 플랫폼 이름으로 온 '중단됨' 은 줄을 건드리지 않는다", w.states('twitter') === 'running running' && w.val('_multis.twitter.stopped') === false, w.states('twitter'));
    w.run('stopTwitter()'); app.pump();
    check('7 [중지] 는 모두 멈춘다 — 줄마다 중단됨 · 기록 한 줄 · 단추가 풀린다', w.states('twitter') === 'stopped stopped' && w.keys('twitter') === '쉼' && count(w.log('twitter-log'), '다중 수집 중지 요청') === 1
          && app.sent.slice(-1)[0] === 'stopCollection twitter' && w.last('twitter', 0).startsWith('stopped'), [w.states('twitter'), w.keys('twitter'), app.sent.slice(-2)]);
});

// ── 8. 목록 곁의 새 글 확인 · 内閣会 폴링
scene(8, () => {
    const app = makeApp(), w = twitter(app, ['aaa']);
    w.run("setCheckNew('twitter', 'old')");
    list(w); app.pump();
    app.stat('twitter#0', 7, 2);
    w.watch('twitter');
    app.check('twitter');
    app.stat('twitter', 1, 0);
    app.end('twitter', '완료', { posts: 1, media: 0 });
    check('8 새 글 확인이 끝나도 목록의 [중지] · 줄은 그대로', w.keys('twitter') === '받는 중' && w.flips() === 0 && w.states('twitter') === 'running' && w.row('twitter', 0) === '7 2 수집 중', [w.keys('twitter'), w.flips(), w.states('twitter')]);
    check('8 도는 동안 [새트윗확인] 은 잠긴다', w.run("$id('twitter-checknew-btn').disabled") === true);
    app.poll('twitter');
    app.stat('twitter', 3, 3);
    app.end('twitter', '완료');
    check('8 内閣会 폴링이 끝나도 목록의 [중지] 는 그대로', w.keys('twitter') === '받는 중' && w.flips() === 0 && w.states('twitter') === 'running', [w.keys('twitter'), w.flips()]);
    app.end('twitter#0', '완료', { posts: 8, media: 3 });
    check('8 목록까지 끝나면 풀리고 [새트윗확인] 을 쓸 수 있다', w.keys('twitter') === '쉼' && w.last('twitter', 0) === 'done 8 3' && w.run("$id('twitter-checknew-btn').disabled") === false, w.last('twitter', 0));
    app.poll('twitter');
    check('8 폴링만 돌면 단추는 쉬는 채다', w.keys('twitter') === '쉼' && w.shown() === '0 0 수집 중', [w.keys('twitter'), w.shown()]);
    app.end('twitter', '오류');
    check('8 폴링의 끝도 정리하기를 부른다', w.val('ORGANIZED').slice(-1)[0] === 'twitter' && w.shown() === '0 0 오류', [w.val('ORGANIZED'), w.shown()]);
});

// ── 9. 일괄 창 — 'Done' · 거절에서 다음 대상으로, 멈추면 일괄도 끝
scene(9, () => {
    const app = makeApp(), w = twitter(app), blog = () => w.log('batch-log').join('\n');
    const begin = names => { w.run(`openBatchModal(); clearBatchTargets(); $id('batch-platform').value = 'twitter'; $id('batch-input').value = ${J(names.join('\n'))}; addBatchTargets(); startBatch()`); app.pump(); };
    begin(['grace', 'heidi', '<i>ivan</i><b/onclick=x>']);
    app.stat('twitter', 5, 5);
    app.end('twitter', '오류');
    check("9 실패한 대상은 '오류' 로 적고('Done' 을 보고 넘어간다)", blog().includes('grace — 오류') && !blog().includes('grace — 완료'), blog());
    app.refuse = cfg => cfg.target === 'heidi';
    app.pass(2100); app.pump();
    check('9 2초 뒤 다음 대상 · 거절되면 그것도 오류로 적고 넘어간다', blog().includes('▶ [2/3] heidi') && blog().includes('heidi — 오류'), blog());
    app.pass(2100); app.pump();
    app.stat('twitter', 2, 2);
    app.end('twitter', '완료', { posts: 3, media: 2 });
    app.pass(2100);
    check('9 앞 대상의 오류 · 셈이 다음 대상에 남지 않는다 · 이름은 글자 그대로', blog().includes('<i>ivan</i><b/onclick=x> — 완료 (게시물: 3, 미디어: 2)') && w.run("$id('batch-log').querySelectorAll('i, b').length") === 0, blog());
    check('9 다 돌면 끝난다', blog().includes('━━ 일괄 다운로드 종료 ━━') && w.run("$id('batch-start-btn').style.display") === 'inline-flex' && count(app.sent, 'startCollection') === 3, app.sent.length);

    begin(['judy', 'kim']);
    app.end('twitter', '오류');
    w.run('stopBatch()'); app.pump();
    begin(['leo', 'mia']);
    const n = count(app.sent, 'startCollection');
    app.pass(2100); app.pump();
    check('9 쉬는 사이에 멈추고 다시 시작해도 첫 대상을 두 번 보내지 않는다', count(app.sent, 'startCollection') === n, [n, count(app.sent, 'startCollection')]);
    app.end('twitter', '완료', { posts: 1, media: 1 });
    check('9 앞 일괄의 오류가 새 일괄의 첫 대상에 남지 않는다', blog().includes('leo — 완료'), blog());
    app.pass(2100); app.pump();
    app.stop('twitter');   // 터미널 창 등 다른 곳에서 멈췄다 — 'Done' 은 오지 않는다
    check("9 도는 대상이 멈추면('중단됨') 기다리지 않고 일괄도 끝난다", blog().includes('일괄 다운로드 종료') && w.run("$id('batch-start-btn').style.display") === 'inline-flex', blog());
    begin(['nina', 'otto']);   // 멈춘 판이 아직 마무리하는 중 — 첫 대상은 기다린다
    check('9 앞 판을 기다리는 대상', w.shown() === '0 0 차례 기다리는 중', w.shown());
    app.end('twitter', '완료', { posts: 9, media: 9 });
    app.stat('twitter', 1, 1);
    app.pass(5000); app.pump();
    check('9 기다리던 앞 판의 끝을 이 대상의 끝으로 세지 않는다', !blog().includes('nina — ') && !blog().includes('종료'), blog());
    app.stop('twitter'); app.pass(100);
    app.end('twitter', '완료');
    app.pass(5000); app.pump();
    check('9 멈춘 뒤에 다음 대상을 시작하지 않는다', blog().includes('종료') && !app.busy('twitter') && count(app.sent, 'startCollection') === n + 2, app.sent.slice(-3));
    single(w, 'pat'); app.pump(); app.stop('twitter');
    begin(['quin', 'rosa']);
    app.stop('twitter');       // 기다리기만 하던 시작이 취소됐다
    app.end('twitter', '완료');
    check('9 기다리던 시작이 취소돼도 일괄이 멎어 있지 않는다', blog().includes('종료') && w.run("$id('batch-start-btn').style.display") === 'inline-flex', blog());
});

// ── 10. 그 목록을 시작하지 않은 창 — 단추만 따라간다(백엔드는 모든 창에 보낸다)
scene(10, () => {
    const app = makeApp(), w = twitter(app, ['aaa', 'bbb']), other = twitter(app, ['ccc', 'ddd'], '#window=twitter');
    list(w); app.pump();
    app.stat('twitter#0', 5, 5);
    check('10 다른 창의 단추도 함께 바뀐다 · 제 목록은 없다', other.keys('twitter') === '받는 중' && other.states('twitter') === '', other.states('twitter'));
    const lines = other.log('twitter-log').length;
    app.end('twitter#0', '완료', { posts: 9, media: 9 });
    check('10 줄이 끝나도 다른 창의 [중지] 는 그대로 · 그 창의 목록 · 기록에 적지 않는다', other.keys('twitter') === '받는 중' && other.last('twitter', 0) === null && other.log('twitter-log').length === lines,
          [other.keys('twitter'), other.last('twitter', 0)]);
    app.end('twitter#1', '완료'); app.pass(1000);
    check('10 모두 끝나면 두 창 다 풀린다', other.keys('twitter') === '쉼' && w.keys('twitter') === '쉼', other.keys('twitter'));
    list(other); app.pump();
    app.stat('twitter#0', 2, 2);
    check('10 다른 창의 목록이 같은 자리에서 돌아도 이 창의 끝난 줄은 그대로', w.states('twitter') === 'done done' && w.row('twitter', 0).startsWith('9 9 ') && w.keys('twitter') === '받는 중', [w.states('twitter'), w.row('twitter', 0)]);
    app.end('twitter#0', '오류'); app.end('twitter#1', '완료', { posts: 1, media: 1 }); app.pass(1000);
    check('10 그 결과는 시작한 창에만 적힌다', other.last('twitter', 0) === 'error 2 2' && other.last('twitter', 1) === 'done 1 1' && w.last('twitter', 0) === 'done 9 9' && count(w.log('twitter-log'), '병렬 다중 수집 종료') === 1,
          [other.last('twitter', 0), w.last('twitter', 0)]);
    single(other, 'eee'); app.pump();
    check('10 다른 창에서 시작한 판도 0 부터 보인다(앞 판의 수가 남지 않는다)', w.shown() === '0 0 수집 중', w.shown());
    app.stat('twitter', 6, 6);
    single(other, 'fff'); app.pump();   // 단추가 잠겨 있어도 다른 길(엔터 등)로 다시 눌렀다
    check('10 이미 도는 판에 또 시작하면 그 판의 셈이 다시 보인다', w.shown() === '6 6 수집 중' && other.shown() === '6 6 수집 중' && other.keys('twitter') === '받는 중', [w.shown(), other.shown()]);
});

// ── 11. 핸드폰 폭 — 백엔드가 같은 값을 다시 보낼 때마다 설정을 보던 사람을 실행 화면으로 되돌리지 않는다
scene(11, () => {
    const app = makeApp(), w = twitter(app, ['aaa', 'bbb', 'ccc']), view = () => w.run("$id('tab-twitter').dataset.fxview");
    w.run("Object.assign($id('tab-twitter').dataset, { fxmode: 'narrow', fxview: 'set' })");
    list(w);
    check('11 시작하면 실행 화면으로', view() === 'run', view());
    app.pump();
    w.run("fxSetView($id('tab-twitter'), 'set')");
    app.end('twitter#0', '완료');
    check('11 줄이 끝날 때마다 다시 넘기지 않는다', view() === 'set', view());
    w.run("$id('twitter-start-btn').disabled = false; setRunning('twitter', true)");
    check('11 같은 값이 와도 단추는 맞춘다', w.keys('twitter') === '받는 중' && view() === 'set', w.keys('twitter'));
});

// ── 12. 유튜브 · 니코동 · 크롤 — 예전처럼 끝 글이 단추를 푼다 · onCollectionEnded 는 인자 하나로 온다
scene(12, () => {
    const app = makeApp(), w = app.open();
    const free = (p, s) => { w.run(`setRunning('${p}', true); updateStats(1, 1, '수집 중', '${p}')`); const a = w.keys(p); w.run(`updateStats(2, 2, '${s}', '${p}')`); return a === '받는 중' && w.keys(p) === '쉼'; };
    check('12 끝 글이 단추를 푼다', free('youtube', '완료') && free('youtube', '중지됨') && free('niconico', '중지됨') && free('niconico', '오류') && free('crawl', 'Error') && free('crawl', 'Done') && free('crawl', '중단됨'));
    w.run("ORGANIZED.length = 0; setRunning('youtube', true); onCollectionEnded('youtube')");
    check("12 onCollectionEnded('youtube') 는 풀고 정리하기를 부른다", w.keys('youtube') === '쉼' && w.val('ORGANIZED').join() === 'youtube', [w.keys('youtube'), w.val('ORGANIZED')]);
    w.run("setRunning('twitter', true); updateStats(1, 1, '완료', 'twitter')");
    check('12 나머지 아홉은 끝 글로 풀리지 않는다 — 백엔드의 setRunning 만', w.keys('twitter') === '받는 중', w.keys('twitter'));
    w.run("setRunning('twitter', false); ['bluesky', 'discord', 'instagram', 'pixiv', 'fanbox', 'tumblr', 'spinspin', 'asked'].forEach(p => { setRunning(p, true); updateStats(0, 0, '중단됨', p); updateStats(0, 0, 'Done', p); })");
    check('12 여덟도 마찬가지', ['bluesky', 'discord', 'instagram', 'pixiv', 'fanbox', 'tumblr', 'spinspin', 'asked'].every(p => w.keys(p) === '받는 중'));
});

// ── 13. 끝난 목록 뒤에 하나씩 받다가 [중지]
scene(13, () => {
    const app = makeApp(), w = twitter(app, ['aaa']);
    list(w); app.pump(); app.end('twitter#0', '완료'); app.pass(1000);
    single(w, 'zed'); app.pump();
    app.sent.length = 0;
    w.run('stopTwitter()'); app.pump();
    check("13 끝난 지 오래된 목록의 '다중 수집 중지 요청' 을 적지 않는다 · 백엔드는 멈춘다", count(w.log('twitter-log'), '다중 수집 중지 요청') === 0 && app.sent.join() === 'stopCollection twitter' && w.shown().endsWith('중단됨'),
          [w.log('twitter-log').slice(-2), app.sent]);
    check('13 그 목록의 줄은 완료 그대로', w.states('twitter') === 'done' && w.last('twitter', 0).startsWith('done'), w.states('twitter'));
    const nine = { twitter: 'Twitter', bluesky: 'Bluesky', discord: 'Discord', instagram: 'Instagram', pixiv: 'Pixiv', fanbox: 'Fanbox', tumblr: 'Tumblr', spinspin: 'SpinSpin', asked: 'Asked' };
    w.run('CALLS.length = 0');
    Object.values(nine).forEach(n => w.run(`stop${n}()`));
    check('13 아홉의 [중지] 는 도는 것이 없어 보여도 백엔드까지 간다', w.val('CALLS').map(c => c.join(' ')).join() === Object.keys(nine).map(p => 'stopCollection ' + p).join(), w.val('CALLS'));
});

// ── 14. 멈춘 목록 뒤 곧바로 새 목록 — 앞 줄이 마무리하는 동안 새 줄은 기다린다
scene(14, () => {
    const app = makeApp(), w = twitter(app, ['aaa', 'bbb']);
    list(w); app.pump();
    app.stat('twitter#0', 5, 5); app.stat('twitter#1', 6, 6);
    w.run('stopTwitter()'); app.pump(); app.pass(1000);
    check('14 멈춘 목록도 끝 줄이 한 번', count(w.log('twitter-log'), '완료 0 · 오류 0 · 중지 2 / 2') === 1, w.log('twitter-log').slice(-1));
    w.run('platformTargets.twitter.reverse()');
    list(w); app.pump();
    check('14 곧바로 새 목록을 시작할 수 있다 · 차례를 기다린다', w.states('twitter') === 'running running' && w.row('twitter', 0) === '0 0 차례 기다리는 중' && w.keys('twitter') === '받는 중', [w.states('twitter'), w.row('twitter', 0)]);
    app.end('twitter#0', '완료'); app.end('twitter#1', '완료');
    check('14 앞 줄들의 늦은 끝이 새 줄의 것이 되지 않는다', w.states('twitter') === 'running running' && w.last('twitter', 0) === 'stopped 6 6' && w.last('twitter', 1) === 'stopped 5 5', [w.states('twitter'), w.last('twitter', 0), w.last('twitter', 1)]);
    app.end('twitter#0', '완료', { posts: 1, media: 0 }); app.end('twitter#1', '오류'); app.pass(1000);
    check('14 새 목록의 결과는 제 대상에', w.last('twitter', 0) === 'done 1 0' && w.last('twitter', 1) === 'error 0 0' && w.keys('twitter') === '쉼', [w.last('twitter', 0), w.last('twitter', 1)]);

    list(w); app.pump(); app.stat('twitter#0', 9, 9);
    w.run('stopTwitter()'); list(w);            // 백엔드가 [중지] 를 처리하기 전에 다시 눌렀다
    app.pump();
    check('14 [중지] 의 답이 새 목록의 시작 뒤에 와도 새 줄을 멈춘 것으로 읽지 않는다', w.states('twitter') === 'running running' && w.row('twitter', 0) === '0 0 차례 기다리는 중', [w.states('twitter'), w.row('twitter', 0)]);
});

// ── 15. 받아들여지지 않은 시작
scene(15, () => {
    const app = makeApp(), w = twitter(app, ['aaa', 'bbb']), other = twitter(app, ['ccc', 'ddd'], '#window=twitter');
    app.refuse = cfg => cfg.target === 'aaa';
    list(w); app.pump();
    check('15 거절된 줄은 오류로 끝난다 · 나머지는 받는다', w.states('twitter') === 'error running' && w.last('twitter', 0) === 'error 0 0' && w.keys('twitter') === '받는 중', [w.states('twitter'), w.last('twitter', 0)]);
    app.refuse = () => true;
    w.run('stopTwitter()'); app.pump(); app.end('twitter#1', '완료');
    single(w, 'zed');
    check('15 하나씩 받기도 누른 순간에는 도는 것으로 보인다', w.keys('twitter') === '받는 중');
    app.pump();
    check('15 거절되면 곧 풀리고 오류로 보인다', w.keys('twitter') === '쉼' && w.shown() === '0 0 오류', [w.keys('twitter'), w.shown()]);
    app.refuse = null;
    list(other); app.pump();
    app.stat('twitter#0', 40, 40); app.stat('twitter#1', 41, 41);
    w.run("startPlatformMulti('twitter', platformTargets.twitter)"); app.pump();   // 다른 창의 목록이 같은 열쇠로 돌고 있다 — 백엔드는 '이미 수집 중' 이라며 그 판의 셈만 보낸다
    check('15 다른 창의 목록이 도는 자리면 이 창의 줄은 오류로 끝난다 — 남의 셈을 이 대상의 것으로 적지 않는다', w.states('twitter') === 'error error' && w.last('twitter', 0) === 'error 0 0' && w.keys('twitter') === '받는 중',
          [w.states('twitter'), w.last('twitter', 0), w.keys('twitter')]);
    app.end('twitter#0', '완료'); app.end('twitter#1', '완료'); app.pass(1000);
    check('15 그 판들의 끝도 이 창에는 적히지 않는다', w.last('twitter', 0) === 'error 0 0' && other.last('twitter', 0) === 'done 40 40' && other.keys('twitter') === '쉼', [w.last('twitter', 0), other.last('twitter', 0)]);
});

// ── 16. 기록 칸 — 남의 이름 · 글에 든 태그는 글자 그대로, 앱이 쓰는 꾸밈만 살린다
scene(16, () => {
    const app = makeApp(), w = twitter(app, ['<b/onmouseover=a()>zed']), last = () => w.run("$id('twitter-log').lastElementChild");
    const bad = ['<b/onmouseover=a()>x</b>', '<a href=&#106;avascript:a()>x</a>', '<img src=x onerror=a()>', '<svg/onload=a()>', '<b><i style="x">y</i></b>', '<!--x--><b>y</b>', '</div><script>a()</script>', '<img src=x onerror=a() ', '<B CLASS=x>y</B>'];
    const plain = bad.filter(s => { w.run(`appendLog(${J('이름: ' + s)}, 'info', 'twitter')`); const l = last(); return l.children.length === 2 && l.children[1].children.length === 0 && l.textContent.endsWith('이름: ' + s); });
    check('16 태그가 든 이름은 글자 그대로 보인다', plain.length === bad.length, bad.filter(s => !plain.includes(s)));
    w.run("appendLog('<b>굵게</b> · <code>x</code> · A &lt;b&gt; &amp; B & C<br>끝', 'info', 'twitter')");
    check('16 앱이 쓰는 꾸밈과 바꿔 둔 글자는 그대로', last().children[1].children.map(e => e.tagName).join() === 'B,CODE,BR' && last().textContent.endsWith('굵게 · x · A <b> & B & C끝'), last().innerHTML);
    list(w); app.pump(); app.stat('twitter#0', 1, 1, '<b/onclick=a()>받는 중'); app.end('twitter#0', '오류'); app.pass(1000);
    const box = w.box('twitter'), marks = w.run("Array.from($id('twitter-log').querySelectorAll('*')).concat($id('twitter-multi-progress').querySelectorAll('*')).filter(e => Object.keys(e.attrs).some(k => k.startsWith('on') && k !== 'onclick') || (e.tagName === 'B' && Object.keys(e.attrs).length)).length");
    check('16 여럿 받기의 기록 · 진행 상자에서도 이름은 글자다', marks === 0 && box.includes('1. <b/onmouseover=a()>zed') && count(w.log('twitter-log'), '<b/onmouseover=a()>zed — 오류') === 1, [marks, box, w.log('twitter-log')]);
    w.run("updatePlatformTargetNickname && platformTargets.twitter.push({ target: 'yyy', enabled: true, accountIdx: 'all' }); updatePlatformTargetNickname('twitter', 1, '<img src=x onerror=a()>')");
    check('16 별명도', last().querySelectorAll('img').length === 0 && last().textContent.includes('<img src=x onerror=a()>'), last().innerHTML);
});

// ── 17. 정리하기 탭의 칸에 적는 중에 수집이 끝나면 — 자동 정리는 그 칸을 마친 뒤에. ★ 예전에는 시작하며 칸을 놓게 해, 반쯤 적은 '정리할 곳' 으로 파일을 두었다
scene(17, () => {
    const app = makeApp(), w = twitter(app, ['aaa']), root = "$id('org-root')";
    const runs = () => w.val("CALLS.filter(c => c[0] === 'organizeRun').map(c => JSON.parse(c[1]).rules.map(r => r.dest).join())");
    w.run("window.organizeAfterCollection = _realOrganize; $id('organize-auto').checked = true; switchTab('organize'); organizeSetRoot('/D/old'); CALLS.length = 0");
    w.run(`${root}.key('/D/ne')`);
    w.run("onCollectionEnded('twitter', false); pass(2000)");
    check('17 적는 중이면 시작하지 않는다 · 칸을 놓게 하지 않는다', runs().length === 0 && w.run(`document.activeElement === ${root}`) && w.run('organizeConf.root') === '/D/old', [runs(), w.run('organizeConf.root')]);
    check('17 기다린다고 한 번 알린다', count(w.log('organize-log'), '적던 칸을 마치면') === 1, w.log('organize-log'));
    w.run("onCollectionEnded('bluesky', false); pass(60000)");
    check('17 저장하지 않은 글이 있으면 오래 걸려도 기다린다', runs().length === 0, runs());
    w.run(`${root}.key('/D/new'); ${root}.blur(); pass(1000)`);
    check('17 칸을 떠나면 다 적은 곳으로 정리한다', runs().length === 1 && runs()[0].includes('/D/new'), runs());
    w.run("organizeEvent(JSON.stringify({ ev: 'done', rules: 1 })); pass(1000); CALLS.length = 0");
    w.run(`${root}.focus(); onCollectionEnded('twitter', false); pass(5000)`);
    const early = runs().length;
    w.run('pass(30000)');
    check('17 눌러만 두고 떠난 칸은 30초까지만 기다린다', early === 0 && runs().length === 1, [early, runs()]);
});

// ── 18. 고르기의 값
scene(18, () => {
    const app = makeApp(), w = app.open();
    const has = (id, v) => w.val(`Array.from($id('${id}').options).map(o => o.value)`).includes(v);
    check('18 블루스카이 유형에서 도우미가 모르는 넷을 뺐다', ['known_followers', 'lists', 'feeds', 'starter_packs'].every(v => !has('bsky-type', v)) && has('bsky-type', 'blocks'));
    check("18 Asked 의 방법은 'api' 가 맨 앞 · 기본", w.val("$id('asked-method').value") === 'api' && w.val("$id('asked-method').options[0].value") === 'api', w.val("$id('asked-method').value"));
    w.run(`restoreFormData(${J(J({ 'bsky-type': 'lists', 'asked-method': 'chrome', 'twitter-type': 'media' }))})`);
    check('18 메뉴에 없는 저장된 값은 첫 항목으로(빈칸이 아니라) · 있는 값은 그대로', w.val("[$id('bsky-type').value, $id('asked-method').value, $id('twitter-type').value]").join() === w.val("$id('bsky-type').options[0].value") + ',chrome,media',
          w.val("[$id('bsky-type').value, $id('asked-method').value, $id('twitter-type').value]"));
    w.run('CALLS.length = 0; saveFormDataToBackend(); pass(200)');
    const saves = w.val('CALLS').filter(c => c[0] === 'saveFormData').map(c => c[1]);
    check('18 고친 값은 다음 저장에 간다 — 그것만', saves.length === 1 && saves[0].includes(w.val("$id('bsky-type').options[0].value")) && !saves[0].includes('twitter-type'), saves);
    w.run(`applyFormPatch(${J(J({ 'bsky-type': 'feeds' }))})`);
    check('18 다른 창이 보낸 것도 마찬가지', w.val("$id('bsky-type').selectedIndex") === 0, w.val("$id('bsky-type').selectedIndex"));
    w.run("accounts.bluesky = [{ name: 'b' }]; platformTargets.bluesky = [{ target: 'aaa', enabled: true, accountIdx: 'all' }]; $id('bsky-type').value = 'blocks'; renderPlatformTargetList('bluesky'); $id('bsky-target-list').querySelector('.batch-target-item button, .batch-target-item .tl-exp') ; 1");
    const sel = w.val("(s => s ? [s.value, s.options[s.selectedIndex] ? s.options[s.selectedIndex].textContent.trim() : ''] : null)(Array.from($id('bsky-target-list').querySelectorAll('.batch-target-item select')).find(s => Array.from(s.options).some(o => o.value === 'likes')))");
    check("18 탭에만 있는 유형을 물려받은 줄의 메뉴는 그 글을 보인다(빈칸이 아니라)", !!sel && sel[0] === 'blocks' && sel[1] === w.val("Array.from($id('bsky-type').options).find(o => o.value === 'blocks').textContent.trim()"), sel);
});

// ── 19. 찾아보기 · 붙여넣기 · 디스크 고르기 — 누른 창의 이름을 함께 보내 그 창에만 답이 온다. 받은 경로는 사람이 친 것처럼 저장된다
scene(19, () => {
    const app = makeApp(), w = app.open();
    w.run("CALLS.length = 0; browsePath('twitter'); browseFolder('pixiv'); pasteToField('twitter-cookie')");
    check('19 이 창의 이름을 함께 보낸다', w.val('CALLS.every(c => c[c.length - 1] === window._winId)') && w.val('CALLS.map(c => c.slice(0, -1).join(" "))').join() === 'browsePath twitter,browsePath pixiv,pasteToField twitter-cookie', w.val('CALLS'));
    w.run("CALLS.length = 0; setPath('twitter', '/D/new place'); pass(300)");
    check('19 받은 경로가 곧바로 저장된다', w.run("$id('twitter-path').value") === '/D/new place' && w.val('CALLS').some(c => c[0] === 'saveFormData' && c[1].includes('/D/new place')), w.val('CALLS'));
});

// ── 20. 대상 칸의 글 → 이름. 백엔드(core/TargetName.h)와 같은 표로 본다 — 둘이 어긋나면 목록에는 들어간 대상을 수집기가 못 읽거나, 같은 대상이 두 번 들어간다
scene(20, () => {
    const app = makeApp(), w = app.open(), off = [];
    PAGE.targets.forEach(([p, typed, want]) => {
        const got = w.val(`_targetFromText(${J(p)}, ${J(typed)})`);
        if (got.replace(/^@+/, '') !== want) off.push([p, typed, got, want]);
    });
    check('20 대상 칸의 글 → 이름: 백엔드와 같다(표 ' + PAGE.targets.length + '줄)', PAGE.targets.length > 50 && !off.length, off);
    w.run("accounts.fanbox = [{ name: 'f' }]; platformTargets.tumblr = []; $id('tumblr-target').value = 'https://www.tumblr.com/foo foo.tumblr.com foo https://www.tumblr.com/bar/123'; addPlatformTarget('tumblr')");
    check('20 꼴이 다른 같은 대상은 목록에 한 번만', w.val('platformTargets.tumblr.map(t => t.target)').join() === 'foo,bar', w.val('platformTargets.tumblr.map(t => t.target)'));
});

const errors = OPENED.map(w => w.val('ERRORS')).filter(e => e.length);
check('화면 스크립트 오류 없음(창 ' + OPENED.length + '개)', errors.length === 0, errors.slice(0, 4));
print('END ' + COUNT);
