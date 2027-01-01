#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""X(트위터)가 바뀌었는지 본다 — 로그인 없이, 앱이 쓰는 코드(resources/tools) 그대로.

    python3 -B akashi/check_x.py            # 10초쯤. 통과면 0, 고장이면 1
    python3 -B akashi/check_x.py --files    # 공개 파일만(손님 요청 두 번을 빼고)

X 는 몇 주마다 요청 번호 · 플래그 · 서명 재료를 바꾼다. 앱을 고치기 전 · 내기 전에 돌려 무엇이 바뀌었는지 먼저 안다.

  1  서명      공개 화면(x.com/i/jf/)에서 x-client-transaction-id 를 만들 수 있나
  2  요청 번호  앱이 쓰는 작업을 앱의 방법으로 모두 찾나. 바닥값(x_session.Endpoint)과 다른 것은 알리기만 한다
  3  플래그    X 의 웹 앱이 새로 적은 플래그가 앱에 빠져 있나(알리기만 한다 — 2026-12 의 X 는 빠져도 답한다)
  4  손님 요청  로그인하지 않은 방문자의 자격으로 X 의 공식 계정을 두 번 묻는다: 사용자 조회 · 글 목록의 모양이 앱이 읽는 그대로인가

★ 계정 · 쿠키 · 토큰은 쓰지 않는다. 그래서 검색 · 북마크 · 좋아요 · 팔로워처럼 로그인해야 답하는 것은 '번호를 찾는가' 까지만 본다.
"""
from __future__ import annotations

import argparse
import asyncio
import importlib.util
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
CH = Path(__file__).resolve().parent.parent
TOOLS = CH / "resources" / "tools"
sys.path.insert(0, str(TOOLS))
for app in sorted((CH / "build").glob("*.app")):   # 서명 라이브러리는 번들 파이썬에만 있다(unit_xweb 과 같다)
    for sp in app.glob("Contents/Resources/python_env/lib/python3.*/site-packages"):
        sys.path.append(str(sp))

import httpx  # noqa: E402

USES = ["SearchTimeline", "UserByScreenName", "UserTweets", "Likes", "Bookmarks", "Followers", "Following", "TweetDetail",
        "UserHighlightsTweets", "Favoriters", "Retweeters", "ListLatestTweetsTimeline"]
OP = re.compile(r'queryId:"([\w-]+)",operationName:"(\w+)",operationType:"\w+",metadata:\{featureSwitches:\[([^\]]*)\]')


class Keep(httpx.AsyncHTTPTransport):
    """받은 것을 그대로 넘기면서 자바스크립트 본문만 따로 모은다 — 플래그를 보려고 같은 파일을 두 번 받지 않게"""

    def __init__(self):
        super().__init__(retries=2)
        self.js = []

    async def handle_async_request(self, request):
        r = await super().handle_async_request(request)
        if request.url.path.endswith(".js") and r.status_code == 200:
            await r.aread()
            self.js.append(r)
        return r


async def look(args):
    import x_session as xs
    spec = importlib.util.spec_from_file_location("twitter_daemon_check_x", TOOLS / "twitter_daemon.py")
    td = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(td)
    bad = []

    def say(ok, what, detail=""):
        print(("  ✔ " if ok else "  ✘ ") + what + (f" — {detail}" if detail else ""))
        if not ok:
            bad.append(what)

    class Guest(xs.Client):
        token = ""

        @property
        def _base_headers(self):
            h = dict(super()._base_headers)
            h.pop("X-Twitter-Auth-Type", None)   # 로그인한 것이 아니다
            h["x-guest-token"] = self.token
            return h

    keep = Keep()
    g = Guest()
    g.http = httpx.AsyncClient(transport=keep, follow_redirects=True, timeout=25)
    head = {"User-Agent": g._user_agent, "Accept-Language": "en-US,en;q=0.9"}

    signed, (ids, err) = await asyncio.gather(g.client_transaction.init(g.http, head), td.fetch_current_hashes(g.http, g._user_agent))
    say(signed, "서명", g.client_transaction.reason)
    ids = ids or {}
    lack = [n for n in USES if n not in ids]
    say(not lack and not err, f"요청 번호 {len(USES) - len(lack)}/{len(USES)}", err or ("못 찾음: " + ", ".join(lack) if lack else ""))
    floor = {v.rsplit("/", 1)[-1]: v.split("/")[-2] for k, v in vars(xs.Endpoint).items() if isinstance(v, str) and k != "BASE" and not k.startswith("_")}
    moved = [n for n in ids if n in floor and floor[n] != ids[n]]
    if moved:
        print("    · 바닥값과 다른 번호(앱은 스스로 새 번호를 씁니다):", ", ".join(f"{n} {ids[n]}" for n in moved))
    flags = {n: set(re.findall(r'"([^"]+)"', fs)) for r in keep.js for _, n, fs in OP.findall(r.text) if n in USES}
    new = {f for n, fs in flags.items() for f in fs - set(xs.USER_FEATURES if n == "UserByScreenName" else xs.FEATURES)}
    print("    · 앱에 없는 새 플래그:", ", ".join(sorted(new)) or "없음")

    if not args.files and signed and "UserByScreenName" in ids:
        td.apply_hashes_to_endpoint(xs.Endpoint, ids)
        r = await g.http.post("https://api.x.com/1.1/guest/activate.json", headers={"authorization": xs.BEARER, **head})
        g.token = (r.json() or {}).get("guest_token", "") if r.status_code == 200 else ""
        say(bool(g.token), "손님 표", f"HTTP {r.status_code}")
        if g.token:
            u = await td.handle_command(g, {"action": "user_by_screen_name", "screen_name": "X"}, xs.Endpoint, xs.FEATURES, xs.USER_FEATURES, xs.flatten_params)
            me = (((u.get("body") or {}) if isinstance(u.get("body"), dict) else {}).get("data") or {}).get("user", {}).get("result", {})
            say(u.get("status") == 200 and bool(me.get("rest_id")) and bool((me.get("core") or {}).get("screen_name") or (me.get("legacy") or {}).get("screen_name")),
                "사용자 조회", f"HTTP {u.get('status')}")
            await asyncio.sleep(2)
            t = await td.handle_command(g, {"action": "user_tweets", "user_id": me.get("rest_id") or "783214", "count": 20}, xs.Endpoint, xs.FEATURES, xs.USER_FEATURES, xs.flatten_params)
            posts = []

            def walk(o):
                if isinstance(o, dict):
                    if o.get("__typename") == "Tweet" and o.get("rest_id"):
                        posts.append(o)
                    for v in o.values():
                        walk(v)
                elif isinstance(o, list):
                    for v in o:
                        walk(v)
            walk(t.get("body"))
            whole = [p for p in posts if (p.get("legacy") or {}).get("full_text") is not None and (p.get("legacy") or {}).get("created_at")
                     and ((((p.get("core") or {}).get("user_results") or {}).get("result") or {}).get("core") or {}).get("screen_name")]
            say(t.get("status") == 200 and bool(posts) and len(whole) == len(posts), "글 목록", f"HTTP {t.get('status')}, 글 {len(posts)}개 가운데 {len(whole)}개를 앱이 읽는 모양 그대로")
    await g.http.aclose()
    print("통과" if not bad else "고장: " + ", ".join(bad))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", action="store_true", help="공개 파일만 본다(손님 요청 없음)")
    args = ap.parse_args()
    d = tempfile.mkdtemp(prefix="check-x-")   # 데몬이 해시 캐시를 적는 곳 — 사용자의 자료 폴더를 건드리지 않는다
    os.environ["HANISHIKI_DATA_DIR"] = d
    try:
        return asyncio.run(asyncio.wait_for(look(args), 120))
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
