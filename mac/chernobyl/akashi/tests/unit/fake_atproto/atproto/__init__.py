# -*- coding: utf-8 -*-
"""가짜 atproto — unit_bluesky.py · bluesky_check.py 가 PYTHONPATH 앞에 두어 진짜 꾸러미 대신 불러오게 한다. 네트워크 없음 · 기다림(time.sleep) 없음.

FAKE_BSKY 의 state.json 을 읽어 답하고, 물은 것을 requests.jsonl 에 적는다. 글은 새것부터:
  {"id": "p9", "at": ms, "kind": "post" | "reply" | "repost", "wrote": ms(쓴 때 — 없으면 at), "img": 주소,
   "text" · "lang" · "name" · "handle"(글쓴이 — 없으면 대상 자신) · "n": 답글 수 · "embed": {"$type": "app.bsky.embed.video#view", …}(진짜 응답의 모양 그대로)}
사람은 {"did", "handle", "name", "desc", "avatar", "banner"}.
state: page(한 쪽의 수) · me(로그인한 계정의 did — 계정마다 다르면 dids {계정: did}) · shape("feed" 대신 쓸 이름) · profile(프로필의 칸을 바꿈) ·
  목록  feed · likes · search(글) · followers · follows · blocks · mutes(사람 — 없으면 빈 목록) · notifications · convos · threads {글 id: [답글 …("replies" 로 이어진다)]}
  아래의 <목록> 은 위 이름에 profile · thread 를 더한 것:
  fail_<목록> {"page": 몇 번째 물음(1부터 · 0 이면 늘 · 여럿이면 목록) 또는 "from": 몇 번째부터 늘 또는 "id": 그 글을 물을 때마다,
    "msg": 글, "code": 서버가 준 번호(있으면 SDK 의 오류 모양으로), "error": 이름, "blank": 글 없는 시간 초과}
  kill_<목록>_page(그 물음에서 스스로 죽는다 — 앱의 중지 = SIGKILL) · hold_<목록>_page(state 에서 지울 때까지 기다린다 — 중지 단추를 누를 틈) ·
  quit_<목록>_page(그 물음에 앱이 그만두라고 한다) · blank_<목록> [번호 …](그 물음에는 커서만 있는 빈 쪽 — 걸러진 글만 든 쪽)
  no_space {"file": 이름의 일부, "from": 몇 번째 저장부터, "to": 몇 번째까지} — 디스크가 찬 것처럼 쓰다 만 조각을 두고 실패한다 · fetch_timeout 초 ·
  deep {글 id: 단 수} — 그 글에 한 줄로 이어진 긴 대화 · bad_login {계정: 몇 번째 로그인부터 실패하나}
  dead_session 번호(앞 판의 로그인이 그 번호로 거절된다 — 401 만료 · 503 바쁨). 로그인은 logins.jsonl 에 [계정, "password" | "session"] 로 적는다
"""
import io
import json
import os
import re
import signal
import sys
import time
from datetime import datetime, timezone
from types import SimpleNamespace as N

_sleep = time.sleep
time.sleep = lambda s: None      # 수집기의 쉬는 시간(1~2초)
ROOT = os.environ["FAKE_BSKY"]
_asked, _logins = {}, {}


def _state():
    with open(os.path.join(ROOT, "state.json"), encoding="utf-8") as f:
        return json.load(f)


def _note(**k):
    with open(os.path.join(ROOT, "requests.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(k) + "\n")


def _iso(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat().replace("+00:00", "Z")


def _set_up():
    """도우미를 시험에 맞춘다 — 그림은 이 컴퓨터의 서버(http://127.0.0.1)에서도 받게 하고, 디스크가 찬 것을 흉내 낸다. 도우미에는 시험용 구멍을 두지 않는다."""
    st, m = _state(), sys.modules.get("__main__")
    if hasattr(m, "WEB_URL"):
        m.WEB_URL = re.compile(m.WEB_URL.pattern + r"|http://127\.0\.0\.1:\d+/\S*")
    if "fetch_timeout" in st and hasattr(m, "FETCH_TIMEOUT"):
        m.FETCH_TIMEOUT = st["fetch_timeout"]
    if "no_space" in st:
        import openpyxl
        real, seen, want = openpyxl.Workbook.save, [0], st["no_space"]

        def save(self, filename):
            if want["file"] in os.path.basename(str(filename)):
                seen[0] += 1
                if want.get("from", 1) <= seen[0] <= want.get("to", 10**9):
                    with open(filename, "wb") as f:
                        f.write(b"PK half")
                    raise OSError(28, "No space left on device")
            return real(self, filename)
        openpyxl.Workbook.save = save


class SdkError(Exception):
    """SDK 의 오류 — 서버의 답을 response 에 담는다. 글은 0.0.71 처럼 응답 머리까지 통째로 든다(ratelimit-… 은 어느 답에나 있다)."""

    def __init__(self, code, error, message):
        super().__init__("Response(success=False, status_code=%d, content=XrpcError(error='%s', message='%s'), headers={'ratelimit-limit': '3000', "
                         "'ratelimit-remaining': '2990'})" % (code, error, message))
        self.response = N(success=False, status_code=code, content=N(error=error, message=message), headers={"ratelimit-limit": "3000"})


class InvokeTimeoutError(Exception):
    """SDK 의 시간 초과 — 글이 비어 있다."""


class Loose:
    """SDK 가 모르는 종류를 담는 것(atproto 의 DotDict 흉내) — 없는 칸은 None, items 는 칸이 아니라 사전의 메서드, 이름은 두 가지로 읽힌다."""

    def __init__(self, d):
        self.__dict__["_d"] = {k: _view(v) for k, v in d.items()}

    def __getitem__(self, k):
        v = self._d.get(k)
        return v if v is not None else self._d.get(re.sub(r"_(.)", lambda m: m[1].upper(), k))

    __getattr__ = __getitem__

    def __contains__(self, k):
        return k in self._d

    def items(self):
        return self._d.items()

    def keys(self):
        return self._d.keys()


KNOWN = {"app.bsky.embed.images#view", "app.bsky.embed.gallery#view", "app.bsky.embed.gallery#viewImage", "app.bsky.embed.video#view", "app.bsky.embed.external#view",
         "app.bsky.embed.record#view", "app.bsky.embed.recordWithMedia#view"}


def _view(o):
    """응답의 JSON → SDK 가 만드는 모양. 모르는 $type 은 Loose."""
    if isinstance(o, list):
        return [_view(x) for x in o]
    if not isinstance(o, dict):
        return o
    kind = o.get("$type")
    if kind is not None and kind not in KNOWN:
        return Loose(o)
    return N(**{("py_type" if k == "$type" else k): _view(v) for k, v in o.items()})


def _who(x, me):
    if x.get("handle"):
        return N(handle=x["handle"], did=x.get("did", "did:" + x["handle"]), display_name=x.get("name"))
    if x.get("kind") == "repost" or x.get("by"):
        return N(handle="other.bsky.social", did="did:other", display_name=x.get("name", "남"))
    return N(handle=me.handle, did=me.did, display_name=x.get("name", me.display_name))


def _post(x, me):
    who = _who(x, me)
    ref = N(parent=N(uri="at://did:other/app.bsky.feed.post/root")) if x.get("kind") == "reply" else None
    wrote = _iso(x.get("wrote", x["at"]))
    if x.get("loose"):           # SDK 가 읽지 못한 기록(새 첨부가 든 글)
        rec = Loose({"$type": "app.bsky.feed.post", "langs": ["ko"], "createdAt": wrote, **({"text": x["text"]} if x.get("text") else {})})
    else:
        rec = N(text=x.get("text", "글 " + x["id"]), langs=[x["lang"]] if x.get("lang") else ["ko"], created_at=None if x.get("undated") else wrote, reply=ref)
    embed = _view(x["embed"]) if x.get("embed") else N(images=[N(fullsize=x["img"])]) if x.get("img") else None
    return N(uri="at://%s/app.bsky.feed.post/%s" % (who.did, x["id"]), cid="c" + x["id"][:20], author=who, record=rec, embed=embed, like_count=1, repost_count=0,
             reply_count=x.get("n", 0), indexed_at=_iso(x["at"] if x.get("kind") != "repost" else x.get("wrote", x["at"])))


def _item(x, me):
    return N(post=_post(x, me), reason=N(indexed_at=_iso(x["at"])) if x.get("kind") == "repost" else None,
             reply=N(parent=N(author=N(handle="other.bsky.social"), uri="at://did:other/app.bsky.feed.post/root")) if x.get("kind") == "reply" else None)


def _person(x, me):
    return N(did=x.get("did"), handle=x.get("handle"), display_name=x.get("name"), description=x.get("desc"), avatar=x.get("avatar"), banner=x.get("banner"))


def _notice(x, me):
    return N(uri=x["uri"], reason=x.get("reason", "like"), is_read=False, author=N(handle=x.get("handle", "aaa.bsky.social"), display_name=x.get("name", "가")),
             record=N(text=x.get("text", "")), indexed_at=_iso(x.get("at", 0)))


def _convo(x, me):
    return N(id=x["id"], members=[N(handle=h, display_name=x.get("name", "")) for h in x.get("members", [])], last_message=N(text=x.get("text", "")), updated_at=_iso(x.get("at", 0)))


def _me():
    return N(handle="tgt.bsky.social", did="did:tgt", display_name="대상")


def _ask(name, who="", **k):
    """물음 하나를 적고, state 가 시키는 탈을 낸다."""
    st = _state()
    _asked[name] = n = _asked.get(name, 0) + 1
    _note(what=name, who=who, **k)
    if st.get("kill_%s_page" % name) == n:
        os.kill(os.getpid(), signal.SIGKILL)
    while _state().get("hold_%s_page" % name) == n:
        _sleep(0.1)
    if st.get("quit_%s_page" % name) == n:
        sys.stdin = io.TextIOWrapper(os.fdopen(_quit_pipe(), "rb"))
    f = st.get("fail_" + name) or {}
    page = f.get("page", -1)
    if page == 0 or n in (page if isinstance(page, list) else [page]) or n >= f.get("from", 10**9) or ("id" in f and k.get("uri", "").endswith("/" + f["id"])):
        if f.get("blank"):
            raise InvokeTimeoutError from OSError(f.get("msg", "The read operation timed out"))
        if f.get("code"):
            raise SdkError(f["code"], f.get("error", "InternalServerError"), f.get("msg", ""))
        raise RuntimeError(f["msg"])
    return st, n


def _quit_pipe():
    r, w = os.pipe()
    os.write(w, b'{"action":"quit"}\n')
    return r


def _serve(name, cursor, who="", make=_item, field=None, only=None):
    st, n = _ask(name, who, cursor=cursor)
    rows = [x for x in st.get(name, []) if only is None or only(x)]
    at, page = int(str(cursor or "0").split("b")[0]), int(st.get("page", 10))
    if n in st.get("blank_" + name, []):
        return N(**{field or name: [], "cursor": "%db%d" % (at, n)})
    return N(**{field or name: [make(x, _me()) for x in rows[at:at + page]], "cursor": str(at + page) if at + page < len(rows) else None})


class Client:
    def __init__(self):
        def listed(name, make, field=None):
            return lambda p=None: _serve(name, (p or {}).get("cursor"), self._name(), make, field)
        self.app = N(bsky=N(feed=N(get_actor_likes=lambda p: _serve("likes", p.get("cursor"), self._name(), field=_state().get("shape", "feed")),
                                   search_posts=listed("search", _post, "posts"), get_post_thread=self._thread),
                            graph=N(get_blocks=listed("blocks", _person), get_mutes=listed("mutes", _person)),
                            notification=N(list_notifications=listed("notifications", _notice))))
        self.chat = N(bsky=N(convo=N(list_convos=self._no_chat)))

    def _name(self):
        return getattr(getattr(self, "me", None), "handle", "")

    def _no_chat(self, p=None):      # 쪽지를 채팅 서버로 보내지 않고 계정 서버에 물었다
        _note(what="convos", who=self._name(), cursor=None)
        raise SdkError(501, "MethodNotImplemented", "Method Not Implemented")

    def with_bsky_chat_proxy(self):
        c = Client()
        c.me = self.me
        c.chat = N(bsky=N(convo=N(list_convos=lambda p=None: _serve("convos", (p or {}).get("cursor"), self._name(), _convo))))
        return c

    def login(self, login=None, password=None, session_string=None):
        handle = session_string.split(":")[1] if session_string else login
        with open(os.path.join(ROOT, "logins.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps([handle, "session" if session_string else "password"]) + "\n")
        _logins[handle] = _logins.get(handle, 0) + 1
        if session_string and _state().get("dead_session"):
            raise SdkError(_state()["dead_session"], "ExpiredToken", "Token has expired")
        if _logins[handle] >= _state().get("bad_login", {}).get(handle, 10**9):
            raise SdkError(401, "AuthenticationRequired", "Invalid identifier or password")
        self.me = N(did=_state().get("dids", {}).get(handle, _state().get("me", "did:tgt")), handle=handle)

    def export_session_string(self):
        return "kept:%s:secret" % self.me.handle

    def get_profile(self, actor):
        st, _ = _ask("profile", self._name(), actor=actor) if "fail_profile" in _state() or "quit_profile_page" in _state() else (_state(), 0)
        return N(**{**dict(did="did:tgt", handle=actor, display_name="대상", posts_count=1, followers_count=1, follows_count=1, avatar="", banner="",
                           description="", created_at="", indexed_at=""), **st.get("profile", {})})

    def get_author_feed(self, actor, limit, cursor=None, filter=""):
        return _serve("feed", cursor, self._name(), field=_state().get("shape", "feed"), only=(lambda x: x.get("kind") != "reply") if filter == "posts_no_replies" else None)

    def get_followers(self, actor, limit=None, cursor=None):
        return _serve("followers", cursor, self._name(), _person)

    def get_follows(self, actor, limit=None, cursor=None):
        return _serve("follows", cursor, self._name(), _person)

    def _thread(self, p):
        st, _ = _ask("thread", self._name(), uri=p["uri"])
        me, pid = _me(), p["uri"].split("/")[-1]

        def nest(rows):              # 되부르지 않고 엮는다 — 아주 깊은 대화도 시험한다
            top = N(replies=[])
            todo = [(top, rows)]
            while todo:
                up, xs = todo.pop()
                for x in xs:
                    node = N(post=_post(x, me), replies=[])
                    up.replies.append(node)
                    todo.append((node, x.get("replies", [])))
            return top.replies
        root = next((x for x in st.get("feed", []) if x["id"] == pid), {"id": pid, "at": 0})
        deep = st.get("deep", {}).get(pid)
        node = N(post=_post(root, me), replies=nest(st.get("threads", {}).get(pid, [])))
        at = node
        for i in range(deep or 0):
            nxt = N(post=_post(dict(id="%s-d%d" % (pid, i), at=1766000000000 + i, by=1), me), replies=[])
            at.replies.append(nxt)
            at = nxt
        return N(thread=node)


_set_up()
