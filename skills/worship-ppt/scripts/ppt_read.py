#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["python-pptx>=1.0"]
# ///
"""PPT의 장마다 무엇이 들어 있는지 적는다. 자리표를 만들 때 쓴다.

    ppt_read.py 예배.pptx [1-40]

글1, 글2는 그 장에서 글이 든 상자의 차례(표의 칸도 센다), 그림1은 그림의 차례다.
한 줄 안에서 크기, 굵기, 색이 갈리는 곳은 ¦ 로 나눠 보인다.
"""
import sys

from pptx import Presentation
from pptx.oxml.ns import qn

P14 = "{http://schemas.microsoft.com/office/powerpoint/2010/main}"


def bodies(sld):
    """글 상자(표의 칸 포함)를 문서 차례대로."""
    return [e for e in sld.iter(qn("p:txBody"), qn("a:txBody"))]


def pictures(sld):
    return list(sld.iter(qn("p:pic")))


def look(run):
    """눈에 보이는 서식만. 파워포인트는 한글과 숫자를 잘게 나눠 두므로 글꼴과 언어는 보지 않는다."""
    pr = run.find(qn("a:rPr"))
    if pr is None:
        return ()
    fill = pr.find(qn("a:solidFill"))
    return (pr.get("sz"), pr.get("b") in ("1", "true"), pr.get("u"), pr.get("baseline") or "0",
            "" if fill is None or not len(fill) else fill[0].get("val"))


def groups(p):
    """한 줄의 글 조각을 서식이 같은 것끼리 묶는다."""
    out = []
    for r in p.findall(qn("a:r")):
        t = r.find(qn("a:t")).text or ""
        if out and (look(out[-1][-1]) == look(r) or not t.strip()):
            out[-1].append(r)
        else:
            out.append([r])
    return out


def lines(body):
    return [["".join(r.find(qn("a:t")).text or "" for r in g) for g in groups(p)] for p in body.findall(qn("a:p"))]


def plain(body):
    return "\n".join("".join(x) for x in lines(body))


def sections(prs):
    """슬라이드 id -> 구역 이름"""
    out = {}
    for s in prs.part._element.iter(P14 + "section"):
        for i in s.iter(P14 + "sldId"):
            out[i.get("id")] = s.get("name")
    return out


def main():
    prs = Presentation(sys.argv[1])
    a, b = 1, len(prs.slides)
    if len(sys.argv) > 2:
        x = sys.argv[2].split("-")
        a, b = int(x[0]), int(x[-1])
    sec = sections(prs)
    print(f"모두 {len(prs.slides)}장, 크기 {prs.slide_width / 360000:.1f} x {prs.slide_height / 360000:.1f} cm")
    last = None
    for n, s in enumerate(prs.slides, 1):
        if not a <= n <= b:
            continue
        name = sec.get(str(s.slide_id))
        if name != last:
            print(f"\n== 구역: {name}")
            last = name
        el = s._element
        more = []
        if s.has_notes_slide and s.notes_slide.notes_text_frame and s.notes_slide.notes_text_frame.text.strip():
            more.append("발표자 노트 있음")
        if el.get("show") == "0":
            more.append("숨긴 장")
        if any("hlinksldjump" in (h.get("action") or "") for h in el.iter(qn("a:hlinkClick"))):
            more.append("다른 장으로 가는 단추")
        print(f"#{n}  " + ", ".join(more))
        for i, body in enumerate(bodies(el), 1):
            t = " / ".join("¦".join(x) for x in lines(body))
            if t.strip(" /"):
                print(f"   글{i}: {t}")
        for i, pic in enumerate(pictures(el), 1):
            ext = next(pic.iter(qn("a:ext")), None)
            size = next((e for e in pic.iter(qn("a:ext")) if e.get("cx")), ext)
            if size is not None and size.get("cx"):
                w = int(size.get("cx")) / prs.slide_width * 100
                h = int(size.get("cy")) / prs.slide_height * 100
                print(f"   그림{i}: 화면의 가로 {w:.0f}%, 세로 {h:.0f}%")


if __name__ == "__main__":
    for o in (sys.stdout, sys.stderr):  # 윈도우의 창은 한글 코드(cp949)라 일부 글자에서 멈춘다
        o.reconfigure(encoding="utf-8", errors="replace")
    main()
