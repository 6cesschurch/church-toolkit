#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10", "pypdfium2>=4"]
# ///
"""PPT나 워드 파일을 그림으로 그려 눈으로 확인한다. LibreOffice가 있어야 한다.

    render.py 결과.pptx 폴더 [--pages 1-40]         # 여러 장을 한 그림(모음.png)으로
    render.py 주보.docx 폴더 --beside 원본.png      # 원본과 위아래로 나란히(나란히.png)

글꼴이 이 컴퓨터에 없으면 비슷한 글꼴로 그려져 줄이 바뀌는 자리가 조금 다를 수 있다.
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def soffice():
    for c in (shutil.which("soffice"), "/Applications/LibreOffice.app/Contents/MacOS/soffice",
              r"C:\Program Files\LibreOffice\program\soffice.exe"):
        if c and Path(c).exists():
            return c
    raise SystemExit("LibreOffice가 없어 미리보기를 그릴 수 없다. 파일을 직접 열어 확인한다.")


def lend_fonts(profile):
    """맥의 LibreOffice는 사용자가 깐 글꼴(~/Library/Fonts)을 못 볼 때가 있어 건네준다."""
    home = Path.home() / "Library/Fonts"
    if sys.platform != "darwin" or not home.is_dir():
        return
    to = profile / "user" / "fonts"
    to.mkdir(parents=True, exist_ok=True)
    for f in home.iterdir():
        if f.suffix.lower() in (".ttf", ".otf", ".ttc"):
            (to / f.name).symlink_to(f)


def to_pdf(src, tmp):
    src, tmp = Path(src), Path(tmp)
    if src.suffix.lower() == ".pdf":
        return src
    f = tmp / ("in" + src.suffix.lower())
    shutil.copy(src, f)
    lend_fonts(tmp / "u")
    subprocess.run([soffice(), "--headless", f"-env:UserInstallation={(tmp / 'u').as_uri()}", "--convert-to", "pdf",
                    "--outdir", str(tmp), str(f)], check=True, capture_output=True)
    out = tmp / "in.pdf"
    if not out.exists():
        raise SystemExit(f"LibreOffice가 이 파일을 열지 못했다: {src.name}")
    return out


def page_count(src):
    import pypdfium2
    with tempfile.TemporaryDirectory() as t:
        pdf = pypdfium2.PdfDocument(str(to_pdf(src, t)))
        n = len(pdf)
        pdf.close()
        return n


def main():
    import pypdfium2
    from PIL import Image, ImageDraw, ImageFont
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--pages")
    ap.add_argument("--beside")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    font = ImageFont.load_default(20)
    with tempfile.TemporaryDirectory() as t:
        pdf = pypdfium2.PdfDocument(str(to_pdf(a.src, t)))
        n = len(pdf)
        x = (a.pages or f"1-{n}").split("-")
        pick = [i for i in range(int(x[0]), int(x[-1]) + 1) if i <= n]
        width = 1600 if a.beside or len(pick) <= 2 else 480
        ims = []
        for i in pick:
            p = pdf[i - 1]
            ims.append(p.render(scale=width / p.get_width()).to_pil().convert("RGB"))
        pdf.close()
    print(f"모두 {n}쪽")
    if a.beside:
        o = Image.open(a.beside).convert("RGB")
        ims, cols, name = [o.resize((width, int(o.height * width / o.width)))] + ims, 1, "나란히.png"
        labels = ["original"] + [f"made p.{i}" for i in pick]
    else:
        cols, name, labels = (1 if width == 1600 else 4), "모음.png", [f"#{i}" for i in pick]
    rows = [ims[i:i + cols] for i in range(0, len(ims), cols)]
    sheet = Image.new("RGB", ((width + 10) * cols, sum(max(i.height for i in r) + 34 for r in rows)), "#cccccc")
    d, y, k = ImageDraw.Draw(sheet), 0, 0
    for r in rows:
        for c, im in enumerate(r):
            d.text((c * (width + 10) + 6, y + 4), labels[k], fill="black", font=font)
            sheet.paste(im, (c * (width + 10), y + 30))
            k += 1
        y += max(i.height for i in r) + 34
    sheet.save(out / name)
    print(out / name)


if __name__ == "__main__":
    for o in (sys.stdout, sys.stderr):  # 윈도우의 창은 한글 코드(cp949)라 일부 글자에서 멈춘다
        o.reconfigure(encoding="utf-8", errors="replace")
    main()
