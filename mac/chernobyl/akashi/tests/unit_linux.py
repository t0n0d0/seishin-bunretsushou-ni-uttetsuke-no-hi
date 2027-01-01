#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""우분투판의 도우미 — 맥에 없는 갈래만: Chrome 쿠키(열쇠고리) · 꽂은 디스크 알아보기 · 휴지통 · 확장 속성이 없는 디스크.

    python3 -B akashi/tests/unit_linux.py

마운트 목록 · 열쇠고리 · 속성 오류는 흉내이므로 맥에서도 돈다(몇 초, 앱 · 네트워크 없음). 모든 자료는 지어낸 것이다.
  1 쿠키   v10(고정 열쇠) · v11(열쇠고리) · 빈 열쇠 · 옛 데이터베이스(20) · 다른 계정이면 거절 · 열쇠고리가 잠겨 있을 때 · 모르는 머리(v12)
  2 디스크 /media/<사용자>/<이름> · /mnt · 파일 앱이 붙인 서버 · 빠진 디스크 · FAT/exFAT 의 inode 는 믿지 않는다
  3 휴지통 files + info 한 벌 · 같은 이름 · 아주 긴 이름 · 다른 디스크는 그 디스크의 .Trash-<uid>
  4 속성이 없는 디스크 — 앱의 것만 잃을 수 있고(한 번만 알림) 다른 프로그램의 것은 옮기기를 막는다 · 있는 이름을 덮지 않는다
"""
from __future__ import annotations

import builtins
import errno
import hashlib
import io
import os
import platform
import shutil
import sqlite3
import stat
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _common as C  # noqa: E402

TOOLS = HERE.parent.parent / "resources" / "tools"
WORK = C.work_dir("unit_linux")
shutil.rmtree(WORK, ignore_errors=True)
WORK.mkdir(parents=True)
ok = C.Checks()


def cookies() -> None:
    print("\n▶ 1 Chrome 의 쿠키", flush=True)
    os.environ["HANISHIKI_DATA_DIR"], os.environ["XDG_CONFIG_HOME"] = str(WORK / "data"), str(WORK / "cfg")
    os.environ.pop("CHROME_CONFIG_HOME", None)
    platform.system = lambda: "Linux"
    sys.path.insert(0, str(TOOLS))
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        import twitter_daemon as d
    except ImportError as e:
        print("   (건너뜀 — 이 파이썬에 없는 꾸러미: %s)" % e.name)
        return

    def enc(tag: bytes, pw: bytes, host: str, v: str, with_hash: bool) -> bytes:
        k = hashlib.pbkdf2_hmac("sha1", pw, b"saltysalt", 1, dklen=16)
        p = (hashlib.sha256(host.encode()).digest() if with_hash else b"") + v.encode()
        n = 16 - len(p) % 16
        e = Cipher(algorithms.AES(k), modes.CBC(b" " * 16)).encryptor()
        return tag + e.update(p + bytes([n]) * n) + e.finalize()

    def db(tag: bytes, pw: bytes, tok: str, uid: str, ver: int = 24) -> None:
        p = WORK / "cfg" / "google-chrome" / "Default" / "Cookies"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.unlink(missing_ok=True)
        c = sqlite3.connect(p)
        c.execute("create table meta(key,value)")
        c.execute("insert into meta values('version',?)", (str(ver),))
        c.execute("create table cookies(creation_utc,host_key,top_frame_site_key,name,value,encrypted_value,has_expires,expires_utc)")
        for i, (n, v) in enumerate((("auth_token", tok), ("ct0", "c" + tok), ("twid", "u%3D" + uid))):
            c.execute("insert into cookies values(?,?,?,?,?,?,0,0)", (i, ".x.com", "", n, "", enc(tag, pw, ".x.com", v, ver >= 24)))
        c.commit()
        c.close()

    asked = []

    def ring(t):
        asked.append(t)
        return b"secret", ""

    get = d.extract_chrome_twitter_cookies
    d._linux_keyring_password = ring
    db(b"v10", b"peanuts", "AAA", "1")
    ok("1 v10 — 고정 열쇠로 읽고 열쇠고리는 열지 않는다", get("zz", "1") == ("AAA", "cAAA") and not asked)
    db(b"v11", b"secret", "BBB", "2")
    ok("1 v11 — 열쇠고리의 열쇠로", get("BBB") == ("BBB", "cBBB") and get(None, "2")[0] == "BBB")
    ok("1 열쇠고리는 한 번만 묻는다", len(asked) == 1, asked)
    ok("1 다른 계정의 쿠키면 거절한다", get("zz", "9") == (None, None) and bool(d.LAST_COOKIE_ERROR), d.LAST_COOKIE_ERROR)
    db(b"v11", b"", "CCC", "2", 20)
    ok("1 빈 열쇠 · 옛 데이터베이스(20)", get(None, "2")[0] == "CCC")
    d._CHROME_KEY = None
    d._linux_keyring_password = lambda t: (None, "열쇠고리가 잠겨 있습니다")
    db(b"v11", b"secret", "BBB", "2")
    ok("1 열쇠고리를 못 열면 까닭을 말한다", get("BBB") == (None, None) and "잠겨" in d.LAST_COOKIE_ERROR, d.LAST_COOKIE_ERROR)
    db(b"v12", b"secret", "BBB", "2")
    ok("1 모르는 머리(v12)는 짐작하지 않는다", get("BBB") == (None, None) and bool(d.LAST_COOKIE_ERROR), d.LAST_COOKIE_ERROR)
    shutil.rmtree(WORK / "cfg")
    ok("1 Chrome 이 없으면 까닭을 말한다", get("BBB") == (None, None) and bool(d.LAST_COOKIE_ERROR), d.LAST_COOKIE_ERROR)


MOUNTS = rb"""22 1 8:1 / / rw - ext4 /dev/sda1 rw
40 22 8:17 / /media/user1/My\040Disk rw - exfat /dev/sdb1 rw
41 22 0:50 / /run/user/1000/gvfs rw - fuse.gvfsd-fuse gvfsd-fuse rw
42 22 8:33 / /mnt/nas rw - cifs //a/b rw
"""


def disks_and_trash() -> None:
    sys.path.insert(0, str(TOOLS))
    import organize as o
    o.LINUX = True
    import consolidate as c
    print("\n▶ 2 디스크", flush=True)
    ok("2 합치기도 우분투 갈래로 돈다", c.LINUX and c.XATTR_WHAT.startswith("확장 속성"), c.XATTR_WHAT)
    real = builtins.open
    builtins.open = lambda p, *a, **k: io.BytesIO(MOUNTS) if p == "/proc/self/mountinfo" else real(p, *a, **k)
    try:
        want = {"/media/user1/My Disk/x/y": ("volume", "/media/user1/My Disk"), "/media/user1/Gone/x": ("volume", "/media/user1/Gone"),
                "/media/user1": (None, None), "/mnt/nas/a": ("volume", "/mnt/nas"), "/mnt": (None, None),
                "/run/user/1000/gvfs/smb-share:server=a,share=b/c": ("cloud", "/run/user/1000/gvfs/smb-share:server=a,share=b"),
                "/srv/data/x": (None, None), "/run/media/u/d/x": ("volume", "/run/media/u/d")}
        got = {p: o.lx_mount_top(p) for p in want}
        ok("2 꽂은 디스크 · 서버 · 빠진 디스크를 알아본다", got == want, {p: got[p] for p in want if got[p] != want[p]})
        ok("2 파일 시스템의 종류", o.lx_fstype("/media/user1/My Disk/q") == "exfat" and o._net_mount("/mnt/nas/z") == ("volume", "/mnt/nas"))

        class S:
            st_dev, st_ino = os.makedev(8, 17), 77
        fat = o.ino(S)
        S.st_dev = os.makedev(8, 1)
        ok("2 FAT · exFAT 의 inode 번호는 쓰지 않는다", (fat, o.ino(S)) == (0, 77), (fat, o.ino(S)))
    finally:
        builtins.open = real

    print("\n▶ 3 휴지통", flush=True)
    home = WORK / "home"
    (home / "dl").mkdir(parents=True)
    os.environ["XDG_DATA_HOME"] = str(home / ".local" / "share")
    trash = home / ".local" / "share" / "Trash"

    def mk(p) -> str:
        Path(p).write_bytes(b"x")
        return str(p)

    notes = []
    a = mk(home / "dl" / "그림 1%.jpg")
    t = c.to_trash(a, notes.append)
    ok("3 파일이 휴지통으로 가고 자리를 알려 준다", t == str(trash / "files" / "그림 1%.jpg") == notes[-1] and not os.path.exists(a), t)
    info = (trash / "info" / "그림 1%.jpg.trashinfo").read_text(encoding="utf-8")
    ok("3 되돌릴 자리를 적어 둔다", info.startswith("[Trash Info]\n") and "%25.jpg" in info and "DeletionDate=" in info and c._in_trash(t), info)
    ok("3 같은 이름이 있으면 번호를 붙인다", c.to_trash(mk(a)).endswith("그림 1% (2).jpg"))
    long = home / "dl" / ("가" * 83 + ".jpg")
    t3 = c.to_trash(mk(long))
    ok("3 아주 긴 이름은 줄인다(정보 파일까지 255바이트 안)", len(os.path.basename(t3).encode()) <= 230 and t3.endswith(".jpg") and os.path.exists(c._lx_info_of(t3)))
    ok("3 긴 이름 둘이 겹치지 않는다", c.to_trash(mk(long)) != t3)
    ok("3 휴지통은 나만 본다(0700)", stat.S_IMODE(os.stat(trash).st_mode) == 0o700)
    top = WORK / "usb"
    (top / "tw").mkdir(parents=True)
    f = mk(top / "tw" / "a b.png")
    c._anchor, c.mount_of = (lambda p: "/dev"), (lambda p: str(top))
    t5 = c.to_trash(f)
    ok("3 다른 디스크의 것은 그 디스크의 휴지통에", t5 == str(top / (".Trash-%d" % os.getuid()) / "files" / "a b.png"), t5)
    ok("3 그 디스크 안에서의 자리로 적는다", "Path=tw/a%20b.png\n" in Path(c._lx_info_of(t5)).read_text(encoding="utf-8"))

    print("\n▶ 4 확장 속성이 없는 디스크", flush=True)
    said = []
    o.log = lambda *args: said.append(args)
    saved = getattr(os, "getxattr", None)

    def fail(code):
        def g(p, n, follow_symlinks=True):
            raise OSError(code, "x")
        return g
    try:
        os.getxattr = fail(errno.ENOTSUP)
        left = o._losable({"user.xdg.origin.url": b"1", "user.com.hanishiki.exif": b"1", "user.hanishiki.capsize": b"1", "user.mine": b"2"}, t5)
        ok("4 앱의 속성만 두고 갈 수 있다", left == {"user.mine": b"2"}, left)
        o._losable({"user.xdg.comment": b"1"}, t5)
        ok("4 한 디스크에 한 번만 알린다", len(said) == 1, said)
        os.getxattr = fail(errno.ENODATA)
        left = o._losable({"user.xdg.comment": b"1"}, t5)
        ok("4 속성이 되는 디스크에서는 하나도 잃지 않는다", left == {"user.xdg.comment": b"1"}, left)
    finally:
        if saved is None:
            del os.getxattr
        else:
            os.getxattr = saved
    ok("4 있는 이름을 덮지 않는다", o.publish(mk(WORK / "p1"), str(WORK / "p2")) and not o.publish(mk(WORK / "p1"), str(WORK / "p2")))


def main() -> int:
    cookies()
    disks_and_trash()
    shutil.rmtree(WORK, ignore_errors=True)
    return ok.summary()


if __name__ == "__main__":
    sys.exit(main())
