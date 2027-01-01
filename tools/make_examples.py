# /// script
# requires-python = ">=3.10"
# dependencies = ["python-pptx>=1.0", "python-docx>=1.1", "pillow>=10"]
# ///
"""지어낸 교회의 예시 자료를 만든다. 실제 교회의 이름과 자료는 쓰지 않는다."""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills/church-bulletin/scripts"))
from kit import Kit  # noqa: E402

OUT = ROOT / "examples"
FORM, WEEK, LAST = OUT / "우리교회/양식", OUT / "이번주", OUT / "지난주"
NAVY, GOLD, CREAM = "24405C", "B98A3A", "F7F3EA"


def deck():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)

    def slide(bg):
        s = prs.slides.add_slide(prs.slide_layouts[6])
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = RGBColor.from_string(bg)
        return s

    def text(s, box, lines, size, color, bold=False, align=PP_ALIGN.CENTER):
        b = s.shapes.add_textbox(*[Inches(v) for v in box])
        b.text_frame.word_wrap = True
        for i, l in enumerate(lines):
            p = b.text_frame.paragraphs[0] if i == 0 else b.text_frame.add_paragraph()
            p.alignment = align
            for t, c, z in l if isinstance(l, list) else [(l, color, size)]:
                r = p.add_run()
                r.text = t
                r.font.size, r.font.bold = Pt(z), bold
                r.font.color.rgb = RGBColor.from_string(c)

    def title(head, lines):
        s = slide(CREAM)
        bar = s.shapes.add_shape(1, 0, Inches(6.9), prs.slide_width, Inches(.6))
        bar.fill.solid()
        bar.fill.fore_color.rgb = RGBColor.from_string(NAVY)
        bar.line.fill.background()
        text(s, (1, .7, 11.3, 1), [head], 28, GOLD)
        text(s, (1, 2.6, 11.3, 2.4), lines, 54, NAVY, True)
        return s

    L = PP_ALIGN.LEFT
    s = slide(NAVY)
    text(s, (1, 2.8, 11.3, 1.6), ["주일 예배"], 66, "FFFFFF", True)
    title("찬양", ["10장 지난주 찬송"])
    s = slide("FFFFFF")
    s.shapes.add_picture(str(score("지난주 찬송 1절", LAST / "지난주악보.png")), Inches(.6), Inches(.5), Inches(12.1))
    title("대표기도", ["지난주 기도자"])
    s = slide(CREAM)
    text(s, (.8, .4, 11.7, .9), ["교회 소식"], 30, GOLD)
    text(s, (.8, 1.5, 11.7, 5), [[("1. 지난주 소식", "9A3B1E", 34)], "", "지난주에 알린 내용입니다."], 30, NAVY, False, L)
    title("성경 말씀", ["창세기 1:1-3"])
    s = slide(CREAM)
    text(s, (.8, .4, 11.7, .9), ["창세기 1:1-3"], 28, GOLD, False, L)
    text(s, (.8, 1.5, 11.7, 5), [[("1", GOLD, 22), (" 지난주 본문이 있던 자리", NAVY, 34)]], 34, NAVY, False, L)
    title("말씀", ["지난주 설교 제목"])
    s = slide("00A650")
    text(s, (.5, 6.2, 12.3, 1), ["지난주 자막"], 32, "FFFFFF", True)
    s.notes_slide.notes_text_frame.text = "지난주 발표자 노트"
    s = slide(NAVY)
    text(s, (1, 2.8, 11.3, 1.6), ["평안히 가십시오"], 60, "FFFFFF", True)
    prs.save(FORM / "예배.pptx")


def score(name, path):
    """연습용 가짜 악보. 실제 곡이 아니다."""
    im = Image.new("RGB", (1600, 800), "white")
    d = ImageDraw.Draw(im)
    for top in (180, 520):
        for i in range(5):
            d.line((60, top + i * 18, 1540, top + i * 18), fill="black", width=3)
        for j in range(12):
            y = top + 72 - (j * 5 % 8) * 9
            d.ellipse((150 + j * 115, y - 10, 178 + j * 115, y + 10), fill="black")
            d.line((176 + j * 115, y, 176 + j * 115, y - 62), fill="black", width=4)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


def bulletin():
    k = Kit(size=(1400, 990), width_mm=297, columns=[(50, 670), (730, 1350)], top=40)
    k.text("주일예배", size=30, bold=True, color=NAVY)
    k.rule(GOLD, 4)
    k.text("2000년 1월 2일   제 1권 1호", size=17, before=8, after=8)
    rows = [["찬양", "10장 지난주 찬송"], ["기도", "지난주 기도자"], ["성경", "창세기 1:1-3"], ["말씀", "지난주 설교 제목\n지난주 설교자"], ["축도", "지난주 설교자"]]
    k.table(rows, [150, 460], [56, 56, 56, 84, 56], fill={(i, 0): NAVY for i in range(5)}, color={(i, 0): "FFFFFF" for i in range(5)},
            bold={(3, 1)}, size=20)
    k.text("헌금", size=24, bold=True, color=NAVY, before=26, after=8)
    tabs = [12 + 110 * i for i in range(1, 4)]
    k.table([["주일헌금", "지난일\t지난이\t지난삼\t지난사\n지난오"], ["감사헌금", "지난육"], [None, None]], [150, 460], [64, 36, 180],
            fill={(i, 0): "E9DFC8" for i in range(3)}, size=17, border=None, aligns={1: "left"}, tabs=tabs, indent=12, valign="top")
    k.next_column()
    k.text("교회 소식", size=30, bold=True, color=NAVY)
    k.rule(GOLD, 4)
    k.text("1. 지난주 소식", size=20, bold=True, color="9A3B1E", before=14)
    k.text("지난주에 알린 내용입니다.", size=18, left=20)
    k.text("2. 지난주 표", size=20, bold=True, color="9A3B1E", before=14, after=6)
    k.table([["기관", "날짜"], ["지난 모임", "1월 9일"]], [200, 260], [34, 34], size=17, left=20, border="333333", bold={(0, 0), (0, 1)})
    k.text("예배 시간은 주일 오전 11시입니다.", size=17, before=30, color="666666")
    k.save(FORM / "주보.docx")


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf-8")


def main():
    for p in (FORM, WEEK, LAST):
        p.mkdir(parents=True, exist_ok=True)
    deck()
    bulletin()
    score("이번 주 찬송", WEEK / "예시악보.png")
    dump(OUT / "우리교회/교회.json", {
        "교회": "예시교회", "글꼴": "맑은 고딕",
        "예배PPT": {"양식": "양식/예배.pptx", "자리표": "양식/예배-자리표.json"},
        "주보": {"양식": "양식/주보.docx", "자리표": "양식/주보-자리표.json", "원본": "워드"},
        "악보": {"방식": "기존 악보", "폴더": "악보", "없을 때": "묻기"},
        "예배": [{"이름": "주일예배", "시간": "오전 11:00"}]})
    dump(FORM / "예배-자리표.json", {"form": "예배.pptx", "parts": {
        "찬양 표지": {"slide": 2, "fields": {"제목": 3}}, "악보": {"slide": 3, "image": 1, "only": True},
        "기도": {"slide": 4, "fields": {"이름": 3}}, "광고": {"slide": 5, "fields": {"글": 2}},
        "말씀 표지": {"slide": 6, "fields": {"장절": 3}}, "본문": {"slide": 7, "fields": {"장절": 1, "글": 2}},
        "설교": {"slide": 8, "fields": {"제목": 3}}, "자막": {"slide": 9, "fields": {"글": 1}}}})
    dump(WEEK / "예배.json", {"slides": [
        {"keep": 1}, {"part": "찬양 표지", "제목": "20장 이번 주 찬송"}, {"part": "악보", "images": ["예시악보.png"]},
        {"part": "기도", "이름": "김하늘 집사"}, {"part": "광고", "글": "1. 여름 수련회\n\n7월 20일부터 사흘 동안 있습니다.\n문의: 이바다 집사"},
        {"part": "광고", "글": "2. 새가족 환영\n\n예배 뒤 1층에서 만나요."}, {"part": "말씀 표지", "장절": "누가복음 17:11-12"},
        {"part": "본문", "장절": "누가복음 17:11-12", "글": [["11", " 여기에 붙여 넣은 본문이 놓입니다."], ["12", " 다음 절도 그대로 놓입니다."]]},
        {"part": "설교", "제목": "감사를 배우는 시간"}, {"part": "자막", "글": "첫째 구절"}, {"part": "자막", "글": "둘째 구절"}, {"keep": 10}]})
    dump(FORM / "주보-자리표.json", {
        "form": "주보.docx", "pages": 1, "fit": {"table": "t2", "row": -1},
        "fields": {"날짜와 호수": "p3", "예배 순서": {"table": "t1"}, "헌금": {"table": "t2", "first": 1, "last": 2},
                   "소식": {"from": "p26", "to": "t3", "styles": {"제목": "p26", "글": "p27", "표": "t3"}}}})
    dump(WEEK / "주보.json", {
        "날짜와 호수": "2000년 7월 9일   제 1권 28호",
        "예배 순서": [["찬양", "20장 이번 주 찬송"], ["기도", "김하늘 집사"], ["성경", "누가복음 17:11-12"],
                  ["말씀", "감사를 배우는 시간\n박나무 목사"], ["봉헌", "다 같이"], ["축도", "박나무 목사"]],
        "헌금": [["주일헌금", {"이름들": ["김하늘", "이바다", "박나무", "최구름", "정노을", "강이슬", "무명 3"], "한줄": 4}],
               ["십일조", {"이름들": ["김하늘", "이바다"], "한줄": 4}], ["감사헌금", {"이름들": ["최구름"], "한줄": 4}]],
        "소식": [["제목", "1. 여름 수련회"], ["글", "7월 20일부터 사흘 동안 있습니다."], ["글", "문의: 이바다 집사"],
               ["제목", "2. 기관 모임"], ["표", [["기관", "날짜"], ["청년부", "7월 16일"], ["교사회", "7월 23일"]]]]})


if __name__ == "__main__":
    main()
