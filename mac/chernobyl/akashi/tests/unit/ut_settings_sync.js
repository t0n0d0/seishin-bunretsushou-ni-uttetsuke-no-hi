// 설정 맞추기(index.html 의 '── Config ──' 조각) 단위 시험 — unit_settings_sync.py 가 그 조각을 makeWindow 안에 넣어 jsc(맥의
// JavaScriptCore)로 돌린다. 화면 · 앱 · 네트워크 없음. 줄마다 '✔ 이름' · '✘ 이름 — 자세히'.
// 검토 15회차(2026-12-23) 19 — 창마다 계정 · 대상 목록을 따로 들고 '자기 것 모두' 를 저장해, 텀블러 창에서 넣은 계정과 대상을 그것을 모르는
//   본 창이 다음 저장에서 지웠다. 이제 창은 달라진 것만 보내고, 남이 저장한 것은 받아서 맞춘다.
// 검토 16회차(2026-12-24) 14 — 정리하기 탭의 계정 표에 적던 '정리할 곳' 이 다른 창의 저장 때문에 반쯤 저장됐다 · 메뉴에서 뺀 유형이 저장돼 있으면 첫 항목으로.

function check(name, ok, detail) {
    print((ok ? '  ✔ ' : '  ✘ ') + name + (ok || detail === undefined ? '' : '  — ' + JSON.stringify(detail)));
}
const J = JSON.stringify, copy = v => JSON.parse(J(v));
const same = (a, b) => J(sorted(a)) === J(sorted(b));   // 열쇠의 차례는 보지 않는다(백엔드는 차례대로 다시 적는다)
const names = a => (a || []).map(x => x.name || x.target);

// ── 1 · 2. 받기 전에는 저장하지 않고, 받은 그대로면 보내지 않는다
{
    const st = makeStore({ accounts: { twitter: [{ name: 'a', auth_token: 't' }] }, platformTargets: { twitter: [{ target: 'x', enabled: true, accountIdx: 'all' }] },
                           naikakukaiInterval: 45, knownStop: 10, quietSkip: true });
    const w = st.open('w1', false);
    w.run("accounts.twitter = []; saveConfig()");
    check('설정을 받기 전에는 저장하지 않는다(빈 목록이 계정을 지우지 않게)', st.saves.length === 0 && names(st.data.accounts.twitter).join() === 'a', st.saves);
    st.load(w);
    st.flush();
    check('설정을 받는다 — 계정 · 대상 · 멈춤 개수 · 간격', names(w.run('accounts').twitter).join() === 'a' && names(w.run('platformTargets').twitter).join() === 'x'
          && w.run('_collectPrefs').knownStop === 10 && w.run('_collectPrefs').quietSkip === true && w.el('naikakukai-interval').value === 45);
    w.run('saveConfig()');
    check('받은 그대로면 아무것도 보내지 않는다', st.saves.length === 0, st.saves);
    w.run("platformTargets.twitter[0].enabled = false; platformTargets.twitter[0].enabled = true; saveConfig()");
    check('껐다 다시 켠 것도(결과가 같으면) 보내지 않는다', st.saves.length === 0, st.saves);
}

// ── 3. 두 창 — 한 창에서 넣은 것을 다른 창이 지우지 않는다(찾아낸 시나리오 그대로)
{
    const st = makeStore({ accounts: { twitter: [{ name: 'tw' }] }, platformTargets: { twitter: [{ target: 'one', enabled: true, accountIdx: 'all' }] } });
    const main = st.open('main'), tum = st.open('tumblr');
    main.drawn.clear();
    tum.run("accounts.tumblr.push({ name: 'blog', token: 'k' }); saveConfig(); platformTargets.tumblr.push({ target: 'cats', enabled: true, accountIdx: 'all' }); saveConfig()");
    main.run("platformTargets.twitter.push({ target: 'two', enabled: true, accountIdx: 'all' }); saveConfig()");   // 텀블러 창의 저장을 아직 받기 전
    st.flush();
    const d = st.data;
    check('텀블러 창에서 넣은 계정 · 대상이 본 창의 저장 뒤에도 남는다', names(d.accounts.tumblr).join() === 'blog' && names(d.platformTargets.tumblr).join() === 'cats'
          && names(d.platformTargets.twitter).join() === 'one,two' && names(d.accounts.twitter).join() === 'tw', d);
    check('두 창이 같은 것을 든다(본 창에 텀블러 · 텀블러 창에 트위터)', [main, tum].every(w => names(w.run('accounts').tumblr).join() === 'blog'
          && names(w.run('platformTargets').tumblr).join() === 'cats' && names(w.run('platformTargets').twitter).join() === 'one,two'));
    check('저장마다 달라진 플랫폼만 간다', st.saves.length === 3 && same(Object.keys(st.saves[0]), ['_from', 'accounts']) && same(Object.keys(st.saves[0].accounts), ['tumblr'])
          && same(Object.keys(st.saves[2].platformTargets), ['twitter']), st.saves);
    const n = st.saves.length;
    main.run('saveConfig()'); tum.run('saveConfig()');
    check('맞춘 뒤에는 어느 창도 다시 보내지 않는다(서로 주고받기를 되풀이하지 않는다)', st.saves.length === n, st.saves.slice(n));
    check('그 목록을 다시 그렸다 — 남이 바꾼 플랫폼만', main.drawn.has('targets:tumblr') && main.drawn.has('accounts:tumblr') && !main.drawn.has('accounts:twitter'), [...main.drawn]);
    tum.run("accounts.tumblr.splice(0, 1); saveConfig()");
    st.flush();
    check('마지막 계정을 지운 것도 전해진다(빈 목록)', main.run('accounts').tumblr.length === 0 && (st.data.accounts.tumblr || []).length === 0 && names(st.data.accounts.twitter).join() === 'tw');
    tum.run("platformTargets.tumblr = []; saveConfig()");
    st.flush();
    check('대상을 모두 지운 것도 전해진다', main.run('platformTargets').tumblr.length === 0 && (st.data.platformTargets.tumblr || []).length === 0
          && names(st.data.platformTargets.twitter).join() === 'one,two', st.data.platformTargets);
}

// ── 4 · 5. 저장이 오가는 중 — 내 저장이 되돌아오기 전에 온 남의 것은 버리고, 그 뒤의 것은 받는다
{
    const st = makeStore({ platformTargets: { twitter: [{ target: 'one', enabled: true }] } });
    const a = st.open('a'), b = st.open('b');
    b.run("platformTargets.twitter.push({ target: 'fromB', enabled: true }); saveConfig()");
    a.run("platformTargets.twitter.push({ target: 'fromA', enabled: true }); saveConfig()");
    st.deliver(a, 1);
    check('내 저장이 가는 중이면 그보다 앞선 남의 것으로 되돌리지 않는다', names(a.run('platformTargets').twitter).join() === 'one,fromA', a.run('platformTargets').twitter);
    st.flush();
    check('끝에는 두 창 · 저장소가 같다(나중에 저장한 것)', [a, b].every(w => same(w.run('platformTargets').twitter, st.data.platformTargets.twitter)), st.data);
    b.run("platformTargets.twitter.push({ target: 'late', enabled: true }); saveConfig()");
    st.flush();
    check('내 저장이 되돌아온 뒤에는 남의 것을 다시 받는다', names(a.run('platformTargets').twitter).join() === names(st.data.platformTargets.twitter).join()
          && names(a.run('platformTargets').twitter).indexOf('late') > 0);
    a.run("saveConfig(); platformTargets.twitter[0].enabled = false; saveConfig(); platformTargets.twitter[0].nickname = 'n'; saveConfig()");
    b.run("platformTargets.bluesky = [{ target: 'b', enabled: true }]; saveConfig()");
    st.flush();
    check('잇달아 저장해도 기다리는 수가 0 으로 돌아온다', a.run("Object.keys(_cfgWait).every(k => _cfgWait[k] === 0)") === true && names(a.run('platformTargets').bluesky).join() === 'b');
}

// ── 6 · 7 · 8. 도는 여럿 받기 — 목록의 물건을 바꿔 끼우지 않고, 아직 저장하지 않은 결과를 지킨다
{
    const st = makeStore({ platformTargets: { twitter: [
        { target: 'p', enabled: true, last: { at: 100, status: 'done' } }, { target: 'q', enabled: true, last: { at: 100, status: 'gone' }, gone: 100 }, { target: 'r', enabled: true }] } });
    const run = st.open('run'), other = st.open('other');
    run.run("window._q = platformTargets.twitter.slice(); const _q = window._q; _q[0].last = { at: 200, status: 'done' }; _q[0].newest = '9'; _q[0].newAt = 9; _q[1].last = { at: 210, status: 'done' }; delete _q[1].gone");
    other.run("var o = platformTargets.twitter; o[0].nickname = '별명'; o[2].enabled = false; o.reverse(); saveConfig()");
    st.flush();
    const r = run.run('platformTargets').twitter;
    check('목록의 차례 · 별명 · 끔은 받는다', names(r).join() === 'r,q,p' && r[2].nickname === '별명' && r[0].enabled === false, r);
    check('도는 판이 쥔 물건 그대로다(결과가 목록에 남는다)', run.run('platformTargets.twitter[2] === window._q[0] && platformTargets.twitter[1] === window._q[1] && platformTargets.twitter[0] === window._q[2]') === true);
    check('아직 저장하지 않은 이번 판의 결과를 옛것으로 덮지 않는다 · 걷은 "없는 계정" 표시도 되살리지 않는다', r[2].last.at === 200 && r[2].newest === '9' && r[1].last.at === 210 && !r[1].gone, r);
    run.run('saveConfig()');
    st.flush();
    const s = st.data.platformTargets.twitter;
    check('그 결과는 다음 저장에 간다 · 다른 창도 받는다', s[2].last.at === 200 && !('gone' in s[1]) && s[2].nickname === '별명' && same(other.run('platformTargets').twitter, s), s);
    other.run("platformTargets.twitter.splice(1, 1); saveConfig()");
    st.flush();
    check('다른 창에서 지운 대상은 여기서도 사라진다 · 남은 것은 같은 물건', names(run.run('platformTargets').twitter).join() === 'r,p'
          && run.run('platformTargets.twitter[1] === window._q[0]') === true);
    other.run("platformTargets.twitter[1].last = { at: 300, status: 'error' }; platformTargets.twitter[1].gone = 300; saveConfig()");
    st.flush();
    check('다른 창의 더 새 결과는 받는다', run.run('platformTargets').twitter[1].last.at === 300 && run.run('platformTargets').twitter[1].gone === 300);
    other.run("platformTargets.twitter.push({ target: 'p', enabled: true, options: { a: 1 } }); saveConfig()");
    st.flush();
    check('이름이 같은 대상이 둘이어도 차례대로 짝짓는다', run.run('platformTargets.twitter[1] === window._q[0]') === true && run.run('platformTargets').twitter[2].options.a === 1);
}

// ── 9. 옛 모양(글자만 적은 대상) — 다듬어 받되, 그것만으로는 저장하지 않는다
{
    const st = makeStore({ platformTargets: { twitter: ['old', { target: 'n' }, null, 7] } });
    const w = st.open('w');
    check('옛 모양의 대상을 다듬는다 · 못 쓰는 항목은 뺀다', same(w.run('platformTargets').twitter, [{ target: 'old', accountIdx: 'all', enabled: true }, { target: 'n', enabled: true }]),
          w.run('platformTargets').twitter);
    w.run('saveConfig()');
    check('다듬은 것만으로는 저장하지 않는다', st.saves.length === 0, st.saves);
}

// ── 10. 불러오기(가져온 설정) — 없는 것은 빈 것이다
{
    const st = makeStore({ accounts: { twitter: [{ name: 'a' }], tumblr: [{ name: 't' }] }, platformTargets: { twitter: [{ target: 'x' }] }, naikakukaiWatches: [{ platform: 'twitter', target: 'w' }],
                           targetGroups: { twitter: { g: {} } }, secondaryPath: '/B', debugLogs: true, naikakukaiOptions: { twitter: { k: 1 } } });
    const a = st.open('a'), b = st.open('b');
    st.data = { accounts: { twitter: [{ name: 'z' }] }, naikakukaiInterval: 30 };
    st.load(a); st.load(b); st.flush();
    check('가져온 설정에 없는 목록은 두 창에서 비워진다', [a, b].every(w => names(w.run('accounts').twitter).join() === 'z' && !w.run('accounts').tumblr.length && !w.run('platformTargets').twitter.length
          && !w.run('naikakukaiWatches').length && J(w.run('targetGroups').twitter) === '{}' && w.run('window')._secondaryPath === '' && w.run('window')._debugLogsEnabled === false
          && J(w.run('naikakukaiOptions')) === '{}'));
    a.run('saveConfig()'); b.run('saveConfig()');
    check('그 뒤의 저장이 옛 목록을 되살리지 않는다', st.saves.length === 0, st.saves);
}

// ── 11 · 12. 하나가 어긋나도 나머지는 받는다 · 그리기가 실패해도 저장이 막히지 않는다
{
    const st = makeStore({ accounts: { twitter: 'broken', bluesky: [{ name: 'b' }] }, platformTargets: 'broken', naikakukaiWatches: [null, 'x', { platform: 'twitter', target: 'w' }], targetGroups: { twitter: [1] },
                           naikakukaiOptions: 'broken', secondaryPath: 5, knownStop: 10 });
    const w = st.open('w', false);
    w.run("renderThrows = true");
    st.load(w); st.flush();
    check('어긋난 값은 빈 것으로 · 나머지는 받는다', w.run('accounts').twitter.length === 0 && names(w.run('accounts').bluesky).join() === 'b' && names(w.run('naikakukaiWatches')).join() === 'w'
          && J(w.run('targetGroups').twitter) === '{}' && w.run('_collectPrefs').knownStop === 10, [w.run('accounts'), w.run('naikakukaiWatches'), w.run('targetGroups')]);
    w.run("accounts.bluesky.push({ name: 'c' }); saveConfig()");
    st.flush();
    check('그리기가 던져도 저장은 된다', names(st.data.accounts.bluesky).join() === 'b,c', st.data.accounts);
}

// ── 13. 하나짜리 설정 — 보조 경로 · 기록 · 멈춤 개수 · 뜸한 계정 · 内閣会
{
    const st = makeStore({ naikakukaiInterval: 30, knownStop: 0 });
    const a = st.open('a'), b = st.open('b');
    a.run("window._secondaryPath = '/NAS/백업'; window._debugLogsEnabled = true; _collectPrefs.knownStop = 25; _collectPrefs.quietSkip = true; naikakukaiWatches.push({ platform: 'niconico', target: 'n1', path: '' }); naikakukaiOptions = { twitter: { mode: 'media' } }; saveConfig()");
    a.el('naikakukai-interval').value = '60';
    a.run('saveConfig()');
    st.flush();
    check('보조 경로(한글) · 기록 · 멈춤 개수 · 뜸한 계정 · 감시 · 간격이 다른 창에도', b.run('window')._secondaryPath === '/NAS/백업' && b.run('window')._debugLogsEnabled === true
          && b.run('_collectPrefs').knownStop === 25 && b.run('_collectPrefs').quietSkip === true && names(b.run('naikakukaiWatches')).join() === 'n1' && b.el('naikakukai-interval').value === 60
          && b.run('naikakukaiOptions').twitter.mode === 'media', st.data);
    check('다른 창의 설정 칸도 새로 보인다', b.el('settings-secondary-path').value === '/NAS/백업' && b.el('settings-debug-logs').checked === true && b.el('settings-quiet-skip').checked === true);
    const n = st.saves.length;
    b.run('saveConfig()');
    check('받은 창은 다시 보내지 않는다', st.saves.length === n, st.saves.slice(n));
    a.run("naikakukaiWatches[0].goneAt = 5; window._w0 = naikakukaiWatches[0]; saveConfig()");
    st.flush();
    b.run("naikakukaiWatches.unshift({ platform: 'twitter', target: 'n1', path: '/x' }); saveConfig()");
    st.flush();
    check('감시는 플랫폼 + 대상으로 짝짓는다(이름만 같은 다른 플랫폼과 섞지 않는다)', a.run('naikakukaiWatches[1] === window._w0') === true && a.run('naikakukaiWatches')[1].goneAt === 5
          && a.run('naikakukaiWatches')[0].platform === 'twitter' && !a.run('naikakukaiWatches')[0].goneAt, a.run('naikakukaiWatches'));
}

// ── 14. 백엔드가 저장소를 직접 고치고 알린 것(계정의 출구) — 이 창이 바꾼 것으로 치지 않는다
{
    const st = makeStore({ accounts: { twitter: [{ name: 'a' }, { name: 'b' }] } });
    const w = st.open('w');
    st.data.accounts.twitter[0].proxy = '일본';
    w.run("_cfgFollow('accounts/twitter', () => { accounts.twitter[0].proxy = '일본'; }); saveConfig()");
    check('백엔드가 고친 것을 따라 고친 뒤에는 보내지 않는다', st.saves.length === 0, st.saves);
    w.run("accounts.twitter[1].name = 'b2'; _cfgFollow('accounts/twitter', () => { accounts.twitter[0].proxy = '한국'; }); saveConfig()");
    check('저장하지 않은 제 것이 있으면 그것까지 보낸다', st.saves.length === 1 && st.saves[0].accounts.twitter[1].name === 'b2' && st.saves[0].accounts.twitter[0].proxy === '한국', st.saves);
}

// ── 15. 고치던 칸 — 다시 그리면 사라지므로 먼저 저장하게 한다
{
    const st = makeStore({ platformTargets: { twitter: [{ target: 'x', enabled: true }] } });
    const a = st.open('a'), b = st.open('b');
    a.focusIn('twitter-target-list', "platformTargets.twitter[0].nickname = '치던 이름'; saveConfig()");
    b.run("platformTargets.twitter.push({ target: 'y', enabled: true }); saveConfig()");
    st.flush();
    check('고치던 칸의 글을 먼저 저장한다(그 목록은 그 뒤 것으로 맞는다)', a.blurred === 1 && st.data.platformTargets.twitter[0].nickname === '치던 이름'
          && same(a.run('platformTargets').twitter, b.run('platformTargets').twitter), [a.blurred, st.data]);
    a.focusIn('twitter-path', "throw new Error('건드리면 안 된다')");
    b.run("platformTargets.twitter[0].enabled = false; saveConfig()");
    st.flush();
    check('목록 밖의 칸은 건드리지 않는다', a.blurred === 1 && a.run('platformTargets').twitter[0].enabled === false, a.blurred);
}

// ── 16. 아직 제 설정을 받지 못한 창 — 남의 저장 알림은 흘려보낸다(곧 통째로 온다)
{
    const st = makeStore({ accounts: { twitter: [{ name: 'a' }] } });
    const a = st.open('a'), late = st.open('late', false);
    a.run("accounts.twitter.push({ name: 'b' }); saveConfig()");
    st.flush();
    check('설정을 받기 전의 창은 조각을 받지 않는다', late.run('accounts').twitter.length === 0 && late.run('_configLoaded') === false);
    st.load(late); st.flush();
    check('제 설정을 받으면 모두 안다', names(late.run('accounts').twitter).join() === 'a,b');
}

// ── 17. 정리하기 탭의 계정 표 — 펼친 줄의 칸에 적는 중이면 그 칸을 떠난 뒤에 다시 그린다. ★ 표를 바꾸면 적던 칸이 사라지며 반쯤 적은 '정리할 곳' 이
//   그 계정의 것으로 저장됐다(텀블러 창에서 대상 하나가 끝날 때마다)
{
    const st = makeStore({ platformTargets: { tumblr: [{ target: 'cats', enabled: true }] } });
    const main = st.open('main'), tum = st.open('tumblr');
    let at = 100;
    const ended = () => { tum.run("platformTargets.tumblr[0].last = { at: " + (++at) + ", status: 'done' }; saveConfig()"); st.flush(); main.tick(); };
    main.run("currentTab = 'organize'");
    main.drawnOrg = 0;
    ended();
    check('정리하기 탭이 열려 있으면 대상 목록이 바뀔 때 계정 표를 다시 그린다', main.drawnOrg === 1, main.drawnOrg);
    const a = main.typeIn('org-accounts');
    main.drawnOrg = 0;
    ended(); ended();
    check('표의 칸에 적는 중이면 그리지 않는다 · 칸을 놓게 하지도 않는다 · 대상 목록은 받는다', main.drawnOrg === 0 && main.blurred === 0
          && main.run('platformTargets').tumblr[0].last.at === at, [main.drawnOrg, main.blurred]);
    a.away();
    check('창만 놓았으면 아직 그 칸이다 — 그리지 않는다', main.drawnOrg === 0, main.drawnOrg);
    a.leave();
    check('그 칸을 떠나면 한 번 그린다', main.drawnOrg === 1, main.drawnOrg);
    main.drawnOrg = 0;
    ended();
    check('그 뒤로는 바로 그린다', main.drawnOrg === 1, main.drawnOrg);
    const b = main.typeIn('org-accounts');
    main.drawnOrg = 0;
    ended();
    main.run("currentTab = 'twitter'");
    b.leave();
    check('그 사이에 다른 탭으로 갔으면 그리지 않는다(탭을 열 때 그린다)', main.drawnOrg === 0, main.drawnOrg);
    main.run("currentTab = 'organize'");
    main.typeIn('org-rules');
    main.drawnOrg = 0;
    ended();
    check('표 밖의 칸에 적는 것은 상관없다', main.drawnOrg === 1 && main.blurred === 0, [main.drawnOrg, main.blurred]);
}

// ── 18. 메뉴에서 뺀 유형(블루스카이의 리스트 · 피드 · 스타터팩 · 공통 팔로워)이 저장돼 있으면 — 대상은 메뉴의 첫 유형, 묶음은 '전역 따름'
{
    const st = makeStore({ platformTargets: { bluesky: [{ target: 'a', enabled: true, options: { type: 'lists', count: 5 } }, { target: 'b', enabled: true, options: { type: 'likes' } },
                                                        { target: 'c', enabled: true, options: { type: 'blocks' } }, { target: 'd', enabled: true }] },
                           targetGroups: { bluesky: { G: { options: { type: 'starter_packs', excel: false }, accountIdx: '1' }, H: { options: { type: 'profile' } } } },
                           naikakukaiWatches: [{ platform: 'bluesky', target: 'w', options: { type: 'feeds', count: 3 } }], naikakukaiOptions: { bluesky: { type: 'lists', media: false }, tumblr: { type: 'photo' } } });
    const w = st.open('w', false), other = st.open('other', false);
    [w, other].forEach(x => { x.el('bsky-type').options = [{ value: 'all', textContent: '전체' }, { value: 'blocks', textContent: '차단 목록' }]; st.load(x); });
    st.flush();
    const t = w.run('platformTargets').bluesky, g = w.run('targetGroups').bluesky;
    check('없어진 유형은 첫 유형으로 · 다른 옵션과 있는 유형은 그대로', t[0].options.type === 'posts' && t[0].options.count === 5 && t[1].options.type === 'likes' && !t[3].options, t);
    check("탭에만 있는 유형('차단 목록')은 없어진 것이 아니다", t[2].options.type === 'blocks', t[2]);
    check("묶음의 없어진 유형은 '전역 따름' 으로 · 나머지는 그대로", !('type' in g.G.options) && g.G.options.excel === false && g.G.accountIdx === '1' && g.H.options.type === 'profile', g);
    check("内閣会의 옵션도 '지금처럼' 으로 · 나머지는 그대로(그 탭의 선택지를 모르면 건드리지 않는다)", same(w.run('naikakukaiWatches')[0].options, { count: 3 })
          && same(w.run('naikakukaiOptions'), { bluesky: { media: false }, tumblr: { type: 'photo' } }), [w.run('naikakukaiWatches'), w.run('naikakukaiOptions')]);
    check('받는 것만으로는 저장하지 않는다', st.saves.length === 0, st.saves);
    w.run('saveConfig()');
    st.flush();
    check('다음 저장이 고친 것을 저장소에 보낸다 — 한 번만', st.saves.length === 1 && st.data.platformTargets.bluesky[0].options.type === 'posts' && !('type' in st.data.targetGroups.bluesky.G.options)
          && !('type' in st.data.naikakukaiOptions.bluesky) && !('type' in st.data.naikakukaiWatches[0].options), st.saves);
    w.run('saveConfig()'); other.run('saveConfig()');
    st.flush();
    check('두 창 모두 다시 보내지 않는다', st.saves.length === 1, st.saves);
}
print('END');
