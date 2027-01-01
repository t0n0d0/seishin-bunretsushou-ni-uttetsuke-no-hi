#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""창 크기를 기억하는 일 — 켜고 끄기를 여러 번(격리 사본, 네트워크 없음).

    python3 akashi/tests/window_size.py          # 혼자(사본을 다섯 번 띄운다 — 약 3분)

핸드폰 크기 배치로 바꾼 판(r59)의 규칙. 살피는 것:
  1 옛 판의 넓은 창이 저장돼 있어도 처음 한 번은 375×812 로 연다 · 그 자리에서 옛 크기를 지우고 '열었다' 를 적는다
    (끄기 전에 강제 종료돼도 다음에 넓은 창으로 돌아가지 않게)
  2 끄면 크기가 저장되고, 다시 켜면 그 크기 · 그 자리로 연다
  3 Qt 가 거절하는 저장값(외장 화면에서 저장 — 화면 폭이 크게 다르다)이면 크기만 되살려 화면 안 가운데에 둔다
    (예전엔 '저장된 것 없음' 으로 쳐서 핸드폰 크기로 열리고, 닫을 때 그 크기가 저장됐다)
  4 그 크기가 화면보다 크면 화면에 맞춘다
창의 진짜 자리는 화면의 window.screenX · outerWidth 로 읽는다(배율과 상관없는 값). 설정은 가짜 홈의 것이다.
★ 옛 판이 남긴 설정은 사본을 한 번 보통으로 띄웠다 끈 뒤에 적는다 — 이 시험이 사본 폴더를 손수 만들면 iso.py 의 표식이 없어 '우리 것이 아닌
  폴더' 로 보고 띄우지 않는다(그래서 이 시험은 처음에 한 번도 돌지 못했다).
"""
from __future__ import annotations

import base64
import json
import struct
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _common as C  # noqa: E402
from lib import paths  # noqa: E402  (_common 이 akashi 를 길에 넣는다)

BOX = "[screenX, screenY, outerWidth, outerHeight, screen.availLeft||0, screen.availTop||0, screen.availWidth, screen.availHeight, screen.width]"


def geometry(x: int, y: int, w: int, h: int, screen_w: int) -> str:
    """QWidget::saveGeometry 의 꼴(3.0) — 다른 화면에서 저장한 것을 지어낸다. QRect 는 왼쪽 · 위 · 오른쪽 · 아래(끝 포함)"""
    r = struct.pack(">4i", x, y, x + w - 1, y + h - 1)
    return base64.b64encode(struct.pack(">IHH", 0x1D9D0CB, 3, 0) + r + r + struct.pack(">iBBi", 0, 0, 0, screen_w) + r).decode()


def main() -> int:
    check = C.Checks()
    LX = paths.LINUX      # Wayland 의 창은 제 자리를 모른다(늘 0,0) · 1px 테두리를 스스로 그린다 · 화면의 80% 를 넘게 연 창은 GNOME 이 스스로 최대화한다
    cfg = paths.data_dir(C.ISO / "home") / paths.CONFIG_NAME

    def conf() -> dict:
        return json.loads(cfg.read_text("utf-8"))

    def write(**kv) -> None:
        cfg.parent.mkdir(parents=True, exist_ok=True)
        o = conf() if cfg.exists() else {}
        work = C.ISO / "tmp" / "work"
        work.mkdir(parents=True, exist_ok=True)
        o.setdefault("tempDir", str(work))
        o.update(kv)
        cfg.write_text(json.dumps({k: v for k, v in o.items() if v is not None}, ensure_ascii=False), "utf-8")   # None 이면 그 칸을 뺀다

    def box(p) -> dict:
        v = p.eval(BOX, retry=True)
        return dict(zip(("x", "y", "w", "h", "ax", "ay", "aw", "ah", "sw"), v))

    def inside(b: dict) -> bool:
        return (b["x"] >= b["ax"] - 1 and b["y"] >= b["ay"] - 1 and b["x"] + b["w"] <= b["ax"] + b["aw"] + 1
                and b["y"] + b["h"] <= b["ay"] + b["ah"] + 1)

    def quit_app() -> bool:
        """정상 종료(⌘Q 와 같은 길) — 끝날 때까지"""
        C.iso_stop(wipe=False)
        t0 = time.time()
        while C.iso_alive() and time.time() - t0 < 30:
            time.sleep(0.3)
        return not C.iso_alive()

    try:
        if not C.iso_start():      # 표식 있는 사본 폴더를 iso.py 가 만들게(위 ★)
            return 2
        check("준비 — 빈 사본을 띄웠다 끈다", quit_app())
        # ── 1. 옛 판의 넓은 창 ── 옛 판의 설정에는 창 크기 칸이 따로 없고 핸드폰 크기로 '열었다' 는 표시도 없다
        with_ext = geometry(200, 120, 1400, 860, 1680)
        write(windowGeometry=with_ext, windowSize=None, phoneLayoutV1=False)
        if not C.iso_start(wipe_first=False):
            return 2
        now = conf()
        check("1 켜자마자 옛 크기를 지우고 '열었다' 를 적는다(강제 종료에도 남게)", now.get("windowGeometry") == "" and now.get("phoneLayoutV1") is True,
              {k: now.get(k) for k in ("windowGeometry", "phoneLayoutV1", "windowSize")})
        with C.page() as p:
            time.sleep(1.0)
            b = box(p)
            check("1 처음 한 번은 핸드폰 크기로 연다", (b["w"], b["h"]) == (375, min(812, b["ah"] - 120 if LX else b["ah"])) and inside(b), b)
            check("1 화면 안쪽도 375 — 배율 1.0", p.eval("innerWidth", retry=True) == (373 if LX else 375), p.eval("[innerWidth, devicePixelRatio]"))
            p.eval("saveConfig()")       # 화면이 설정을 저장해도 옛 크기가 되살아나지 않는다
            time.sleep(1.0)
            check("1 화면이 설정을 저장한 뒤에도 옛 크기는 없다", conf().get("windowGeometry") == "", conf().get("windowGeometry"))
        # ── 2. 끄고 다시 ──
        check("2 끄기", quit_app())
        now = conf()
        check("2 끌 때 크기를 적는다", now.get("windowSize") == [b["w"], b["h"]] and bool(now.get("windowGeometry")),
              {k: now.get(k) for k in ("windowGeometry", "windowSize")})
        # 사용자가 넓혀 둔 창 — 이 화면에서 저장한 꼴
        wide = (b["ax"] + 60, b["ay"] + 40, min(1180, b["aw"] - 80), min(760, b["ah"] - 80)) if not LX else (0, 0, 900, 600)
        write(windowGeometry=geometry(*wide, b["sw"]), windowSize=list(wide[2:]))
        if not C.iso_start(wipe_first=False):
            return 2
        with C.page() as p:
            time.sleep(1.0)
            b2 = box(p)
            check("2 다시 켜면 저장한 크기 · 자리 그대로(핸드폰 크기는 한 번뿐)", (b2["x"], b2["y"], b2["w"], b2["h"]) == wide, (b2, wide))
        check("2 끄기", quit_app())
        check("2 그대로 저장된다", conf().get("windowSize") == list(wide[2:]), conf().get("windowSize"))
        # ── 3. 외장 화면에서 저장한 것 ──
        size = [min(1180, b["aw"] - 40), min(700, b["ah"] - 40)] if not LX else [940, 610]
        write(windowGeometry=geometry(1900, 300, *size, 3840), windowSize=size)
        if not C.iso_start(wipe_first=False):
            return 2
        with C.page() as p:
            time.sleep(1.0)
            b3 = box(p)
            mid = (abs((b3["x"] + b3["w"] / 2) - (b3["ax"] + b3["aw"] / 2)), abs((b3["y"] + b3["h"] / 2) - (b3["ay"] + b3["ah"] / 2)))
            check("3 되살리지 못한 저장값 — 크기는 그대로 · 화면 안 가운데에", [b3["w"], b3["h"]] == size and inside(b3) and (LX or max(mid) <= 20), (b3, size, mid))
        check("3 끄기", quit_app())
        # ── 4. 화면보다 큰 크기 ──
        write(windowGeometry=geometry(1900, 300, 3000, 1900, 3840), windowSize=[3000, 1900])
        if not C.iso_start(wipe_first=False):
            return 2
        with C.page() as p:
            time.sleep(1.0)
            b4 = box(p)
            check("4 화면보다 크면 화면에 맞춘다", inside(b4) and b4["w"] >= b4["aw"] - 2 and b4["h"] >= b4["ah"] - 40, b4)
            errs = C.page_errors(p)
            check("화면 JS 오류 없음", not errs, errs[:3])
    finally:
        C.keep_log("window_size_app.log")
        C.iso_stop()
    return check.summary()


if __name__ == "__main__":
    sys.exit(main())
