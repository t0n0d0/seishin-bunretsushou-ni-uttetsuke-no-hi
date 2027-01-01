#!/usr/bin/env python3
"""앱 아이콘(PNG)을 hicolor 폴더에 크기마다 만든다 — build-deb.sh 가 부른다.

    make_icons.py <원본 PNG(1024x1024 네모)> <…/share/icons/hicolor>

모양은 icons/com.hanishiki.app.svg 와 같다: 1024 칸에 몸통 896(여백 64), 모서리 208. Pillow 가 있는 파이썬(번들 파이썬)으로 돌린다.
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

SIZES = (16, 22, 24, 32, 48, 64, 128, 256, 512)
CANVAS, BODY, RADIUS = 1024, 896, 208


def master(src):
    art = Image.open(src).convert("RGB")
    if art.size[0] != art.size[1] or art.size[0] < BODY:
        raise SystemExit(f"원본이 {BODY}x{BODY} 이상의 정사각형이 아닙니다: {art.size}")
    art = art.resize((BODY, BODY), Image.Resampling.LANCZOS)
    mask = Image.new("L", (BODY * 4, BODY * 4), 0)                       # 네 배로 그려 줄이면 모서리가 매끈하다
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, BODY * 4 - 1, BODY * 4 - 1), RADIUS * 4, fill=255)
    out = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    out.paste(art, ((CANVAS - BODY) // 2,) * 2, mask.resize((BODY, BODY), Image.Resampling.LANCZOS))
    return out


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    big = master(sys.argv[1])
    for n in SIZES:
        d = Path(sys.argv[2]) / f"{n}x{n}" / "apps"
        d.mkdir(parents=True, exist_ok=True)
        big.resize((n, n), Image.Resampling.LANCZOS).save(d / "com.hanishiki.app.png", optimize=True)
    print("  아이콘 " + " · ".join(map(str, SIZES)))


if __name__ == "__main__":
    main()
