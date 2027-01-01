// 우분투에는 jsc 가 없다 — node 로 jsc 셸의 load · print · readFile · $ 만 흉내 내어 같은 시험을 돌린다.
//   node node_jsc.js <시험.js>      (시험 파일이 있는 폴더에서)
//   새 문맥에서 돌린다: node 의 전역(process · navigator · setTimeout …)이 보이면 화면 조각이 맥에서와 다른 길로 간다.
'use strict';
const fs = require('fs'), vm = require('vm');
function realm() {
    const box = vm.createContext({});
    box.print = (...a) => { fs.writeSync(1, a.map(String).join(' ') + '\n'); };
    box.readFile = (p) => fs.readFileSync(p, 'utf8');
    box.load = (p) => vm.runInContext(fs.readFileSync(p, 'utf8'), box, { filename: p });
    // jsc 셸의 $ — 창 하나를 realm 하나로 흉내 내는 시험(ut_run_state)이 쓴다
    box.$ = { global: vm.runInContext('globalThis', box), createRealm: () => realm().$, evalScript: (code) => vm.runInContext(String(code), box) };
    return box;
}
const box = realm();
try { box.load(process.argv[2]); }
catch (e) { fs.writeSync(2, String((e && e.stack) || e) + '\n'); process.exitCode = 3; }
