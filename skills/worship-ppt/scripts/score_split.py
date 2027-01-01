#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10", "numpy>=1.26", "pypdfium2>=4"]
# ///
"""세로로 긴 악보 한 장을 화면에 맞게 몇 단씩 잘라 그림 여러 장으로 만든다. 악보를 고치지 않고 자르기만 한다.

    score_split.py 악보.png 폴더 [--lines 2]          # 오선 2단씩
    score_split.py 악보.pdf 폴더 --cuts 0.28,0.52     # 자를 자리를 직접(쪽 높이를 1로 본다)

오선을 찾지 못하거나 피아노 악보처럼 단이 묶여 있으면 --cuts를 쓴다.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def staves(ink):
    """오선의 (위, 아래) 목록. 가로로 길게 이어진 검은 줄 다섯을 하나로 본다."""
    h, w = ink.shape
    rows = [y for y in range(h) if ink[y].mean() > 0.45]
    lines = []
    for y in rows:
        if lines and y - lines[-1][-1] <= 2:
            lines[-1].append(y)
        else:
            lines.append([y])
    ys = [sum(g) / len(g) for g in lines]
    out, i = [], 0
    while i + 4 < len(ys):
        gap = np.diff(ys[i:i + 5])
        if gap.max() < gap.min() * 1.6 and gap.max() < h * 0.03:
            out.append((ys[i], ys[i + 4]))
            i += 5
        else:
            i += 1
    return out


def trim(im, pad=12):
    a = np.asarray(im.convert("L")) < 200
    if not a.any():
        return None
    y, x = np.where(a.any(1))[0], np.where(a.any(0))[0]
    return im.crop((max(x[0] - pad, 0), max(y[0] - pad, 0), min(x[-1] + pad, im.width), min(y[-1] + pad, im.height)))


def cut_rows(im, per):
    page = np.asarray(im.convert("L")) < 160
    cols = np.where(page.any(0))[0]
    if not len(cols):
        return []
    ink = page[:, cols[0]:cols[-1] + 1]
    st = staves(ink)
    if not st:
        raise SystemExit("오선을 찾지 못했다. --cuts로 자를 자리를 적는다")
    print(f"오선 {len(st)}단")
    cuts, density = [], ink.mean(1)
    for i in range(per, len(st), per):
        a, b = int(st[i - 1][1]) + 2, int(st[i][0]) - 2
        size = (st[i][1] - st[i][0]) / 4
        # 위 단의 가사와 아래 단의 코드 사이: 가장 빈 곳, 비슷하면 아래 단에 가까운 쪽
        zone = density[a:b]
        k = max(int(size), 1)
        soft = np.convolve(zone, np.ones(k) / k, "same")
        blank = np.where(soft <= soft.min() + 0.002)[0]
        cuts.append(a + int(blank[len(blank) // 2]))
    return cuts


def pages(path):
    if path.suffix.lower() == ".pdf":
        import pypdfium2
        pdf = pypdfium2.PdfDocument(str(path))
        for i in range(len(pdf)):
            yield pdf[i].render(scale=3).to_pil().convert("RGB")
    else:
        im = Image.open(path)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            white = Image.new("RGBA", im.size, "white")
            im = Image.alpha_composite(white, im)
        yield im.convert("RGB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--lines", type=int, default=2)
    ap.add_argument("--cuts")
    a = ap.parse_args()
    src, out = Path(a.src), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    for im in pages(src):
        cuts = [int(float(c) * im.height) for c in a.cuts.split(",")] if a.cuts else cut_rows(im, a.lines)
        edge = [0, *cuts, im.height]
        for y0, y1 in zip(edge, edge[1:]):
            piece = trim(im.crop((0, y0, im.width, y1)))
            if piece is None:
                continue
            n += 1
            f = out / f"{src.stem}-{n}.png"
            piece.save(f)
            print(f"{f}  {piece.width}x{piece.height}")


if __name__ == "__main__":
    for o in (sys.stdout, sys.stderr):  # 윈도우의 창은 한글 코드(cp949)라 일부 글자에서 멈춘다
        o.reconfigure(encoding="utf-8", errors="replace")
    main()
