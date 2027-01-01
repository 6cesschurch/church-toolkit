"""uv run --with pytest --with python-pptx --with python-docx --with pillow --with pypdfium2 --with numpy --with python-hwpx pytest -q"""
import json
import os
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
for d in ("skills/worship-ppt/scripts", "skills/church-bulletin/scripts", "tools", "tests"):
    sys.path.insert(0, str(ROOT / d))
import doc_fill  # noqa: E402
import ppt_build  # noqa: E402
from doc_read import HP, W, Doc  # noqa: E402
from package_check import check  # noqa: E402
from ppt_read import bodies, plain  # noqa: E402
from pptx import Presentation  # noqa: E402

EX = ROOT / "examples"
FORM, WEEK = EX / "우리교회/양식", EX / "이번주"
has_office = pytest.mark.skipif(not ppt_build.soffice(), reason="LibreOffice 없음")


def whole(path):
    """파일 속 모든 글. 노트와 미리보기까지 본다."""
    z = zipfile.ZipFile(path)
    return "".join(z.read(n).decode("utf-16-le" if n.endswith("PrvText.txt") else "utf-8", "ignore")
                   for n in z.namelist() if n.endswith((".xml", ".txt", ".hpf")))


def week(tmp_path, name, change=None):
    d = json.loads((WEEK / name).read_text("utf-8"))
    if change:
        change(d)
    shutil.copy(WEEK / "예시악보.png", tmp_path)
    f = tmp_path / name
    f.write_text(json.dumps(d, ensure_ascii=False), "utf-8")
    return f


def deck(tmp_path, change=None):
    out = tmp_path / "결과.pptx"
    ppt_build.build(FORM / "예배-자리표.json", week(tmp_path, "예배.json", change), out)
    return out, Presentation(out)


def texts(slide):
    return [plain(b) for b in bodies(slide._element) if plain(b).strip()]


# ---------------------------------------------------------------- 예배 PPT
def test_ppt_order_and_nothing_left(tmp_path):
    before = (FORM / "예배.pptx").read_bytes()
    out, prs = deck(tmp_path)
    assert [texts(s)[-1].split("\n")[0] if texts(s) else "그림" for s in prs.slides] == [
        "주일 예배", "20장 이번 주 찬송", "그림", "김하늘 집사", "1. 여름 수련회", "2. 새가족 환영", "누가복음 17:11-12",
        "11 여기에 붙여 넣은 본문이 놓입니다.", "감사를 배우는 시간", "첫째 구절", "둘째 구절", "평안히 가십시오"]
    assert "지난주" not in whole(out)
    assert check(str(out)) == []
    assert (FORM / "예배.pptx").read_bytes() == before


def test_ppt_line_styles_follow_form(tmp_path):
    _, prs = deck(tmp_path)
    ps = [p for p in prs.slides[4].shapes[1].text_frame.paragraphs if p.runs]
    assert [str(p.runs[0].font.color.rgb) for p in ps] == ["9A3B1E", "24405C", "24405C"]
    verse = [p for p in prs.slides[7].shapes[1].text_frame.paragraphs]
    assert [[r.text for r in p.runs] for p in verse][1] == ["12", " 다음 절도 그대로 놓입니다."]
    assert verse[1].runs[0].font.size < verse[1].runs[1].font.size


def test_ppt_missing_is_marked_not_guessed(tmp_path, capsys):
    def change(d):
        del d["slides"][3]["이름"]
        d["slides"][2] = {"part": "악보", "title": "20장"}
    out, prs = deck(tmp_path, change)
    assert "확인 필요" in texts(prs.slides[3])
    assert texts(prs.slides[2]) == ["[그림 넣을 자리] 20장"]
    assert "지난주" not in whole(out)
    said = capsys.readouterr().out
    assert "[확인 필요] 2곳" in said and "4번 장: 기도의 이름" in said


def test_ppt_score_repeats_and_keeps_both(tmp_path):
    def change(d):
        d["slides"][2]["images"] = ["예시악보.png"] * 3
    _, prs = deck(tmp_path, change)
    for i in (2, 3, 4):
        pics = [s for s in prs.slides[i].shapes if s.shape_type == 13]
        assert len(pics) == 1 and pics[0].left >= 0 and pics[0].left + pics[0].width <= prs.slide_width


def test_ppt_full_screen_image_on_copied_slide(tmp_path):
    smap = json.loads((FORM / "예배-자리표.json").read_text("utf-8"))
    smap["parts"]["악보"] = {"slide": 3, "image": "full"}
    shutil.copy(FORM / "예배.pptx", tmp_path)
    (tmp_path / "자리표.json").write_text(json.dumps(smap), "utf-8")
    shutil.copy(WEEK / "예시악보.png", tmp_path)
    w = tmp_path / "w.json"
    w.write_text(json.dumps({"slides": [{"part": "악보", "images": ["예시악보.png"] * 2}]}), "utf-8")
    ppt_build.build(tmp_path / "자리표.json", w, tmp_path / "o.pptx")
    assert [len(s.shapes) for s in Presentation(tmp_path / "o.pptx").slides] == [1, 1]


@pytest.mark.parametrize("bad, word", [
    (lambda d: d["slides"].append({"part": "없는 것"}), "자리표에 없는 이름"),
    (lambda d: d["slides"][3].update({"직분": "집사"}), "없는 칸"),
    (lambda d: d["slides"].append({"keep": 99}), "99번 장이 없다"),
    (lambda d: d["slides"][2].update({"images": ["없음.png"]}), "악보 파일이 없다"),
])
def test_ppt_wrong_input_stops(tmp_path, bad, word):
    with pytest.raises(SystemExit, match=word):
        deck(tmp_path, bad)


def test_ppt_never_overwrites_form(tmp_path):
    with pytest.raises(SystemExit, match="덮어쓸 수 없다"):
        ppt_build.build(FORM / "예배-자리표.json", WEEK / "예배.json", FORM / "예배.pptx")


# ---------------------------------------------------------------- 주보 (워드)
def fill(tmp_path, change=None, smap=None, form=None):
    m = smap or json.loads((FORM / "주보-자리표.json").read_text("utf-8"))
    form = form or FORM / "주보.docx"
    shutil.copy(form, tmp_path / m["form"])
    (tmp_path / "자리표.json").write_text(json.dumps(m, ensure_ascii=False), "utf-8")
    out = tmp_path / ("결과" + form.suffix)
    doc_fill.build(tmp_path / "자리표.json", week(tmp_path, "주보.json", change), out)
    return out


def no_fit():
    m = json.loads((FORM / "주보-자리표.json").read_text("utf-8"))
    del m["fit"]
    return m


def test_bulletin_rows_grow_and_nothing_left(tmp_path):
    out = fill(tmp_path, smap=no_fit())
    d = Doc(out)
    assert [len(d.rows(t)) for t in d.ts] == [6, 4, 3]
    all_ = [d.text(p) for p in d.ps]
    assert "김하늘\t이바다\t박나무\t최구름" in all_ and "정노을\t강이슬\t무명 3" in all_
    assert [x for x in all_ if x.startswith(("1.", "2.", "7월", "문의"))] == [
        "1. 여름 수련회", "7월 20일부터 사흘 동안 있습니다.", "문의: 이바다 집사", "2. 기관 모임", "7월 16일", "7월 23일"]
    assert not [w for w in ("지난주", "지난일", "지난육", "지난 모임", "1월 9일") if w in whole(out)]
    assert check(str(out)) == []


def test_bulletin_new_row_takes_plain_look(tmp_path):
    from docx import Document
    t = Document(fill(tmp_path, smap=no_fit())).tables
    bold = lambda c: bool(c.paragraphs[0].runs[0].bold)
    assert [bold(r.cells[1]) for r in t[0].rows] == [False, False, False, True, False, False]  # 설교 제목만 굵다
    assert [bold(r.cells[0]) for r in t[2].rows] == [True, False, False]  # 머리줄만 굵다


def test_bulletin_missing_is_marked(tmp_path, capsys):
    def change(d):
        d["예배 순서"][1][1] = None
        del d["소식"], d["헌금"]
    out = fill(tmp_path, change, no_fit())
    assert whole(out).count("【확인 필요】") >= 4
    assert "지난" not in whole(out).replace("지난 내용", "")
    assert "소식" in capsys.readouterr().out


def test_bulletin_changes_only_numbers_it_was_given(tmp_path, capsys):
    fill(tmp_path, smap=no_fit())
    assert "주일 오전 11시" in capsys.readouterr().out  # 손대지 않은 날짜와 숫자를 알린다


@pytest.mark.parametrize("bad, word", [
    (lambda d: d["예배 순서"][0].append("더"), "칸이 2개인데"),
    (lambda d: d.update({"없는 칸": "x"}), "자리표에 없는 칸"),
    (lambda d: d["소식"].append(["그림", "x"]), "없는 모양"),
])
def test_bulletin_wrong_input_stops(tmp_path, bad, word):
    with pytest.raises(SystemExit, match=word):
        fill(tmp_path, bad, no_fit())


def test_bulletin_old_shape_text_is_removed(tmp_path):
    """워드 글상자는 옛 모양 쪽에 지난 글이 한 번 더 적혀 있다."""
    src = tmp_path / "글상자.docx"
    mc = "http://schemas.openxmlformats.org/markup-compatibility/2006"
    w = W[1:-1]
    box = (f'<w:p xmlns:w="{w}" xmlns:mc="{mc}" xmlns:wps="urn:x"><w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:txbxContent><w:p><w:r><w:t>지난주 표어</w:t></w:r></w:p>'
           '</w:txbxContent></mc:Choice><mc:Fallback><w:txbxContent><w:p><w:r><w:t>지난주 표어</w:t></w:r></w:p></w:txbxContent></mc:Fallback>'
           '</mc:AlternateContent></w:r></w:p>')
    zi = zipfile.ZipFile(FORM / "주보.docx")
    with zipfile.ZipFile(src, "w") as z:
        for n in zi.namelist():
            b = zi.read(n)
            if n == "word/document.xml":
                b = b.replace(b"<w:body>", b"<w:body>" + box.encode())
            z.writestr(n, b)
    d = doc_fill.Filler(src)
    p = next(p for p in d.ps if d.text(p) == "지난주 표어")
    assert sum(d.text(p) == "지난주 표어" for p in d.ps) == 1
    d.set_text(p, "새 표어")
    d.save(tmp_path / "o.docx")
    assert "지난주 표어" not in whole(tmp_path / "o.docx") and "새 표어" in whole(tmp_path / "o.docx")


@has_office
def test_bulletin_fits_one_page(tmp_path):
    from render import page_count
    assert page_count(fill(tmp_path)) == 1


@has_office
def test_bulletin_spare_row_is_counted_on_the_form(tmp_path):
    m = json.loads((FORM / "주보-자리표.json").read_text("utf-8"))
    m["fit"]["row"] = 3  # 양식의 셋째 줄. 헌금이 세 줄로 늘어 결과에서는 넷째 줄이 된다
    d = Doc(fill(tmp_path, smap=m))
    rules = [r.find(f"{W}trPr/{W}trHeight").get(W + "hRule") for r in d.rows(d.ts[1])]
    assert rules[3] == "exact" and "exact" not in rules[:3]


@has_office
def test_bulletin_overflow_is_told(tmp_path, capsys):
    def change(d):
        d["소식"] += [["글", "길어진 소식입니다."]] * 80
    with pytest.raises(SystemExit) as e:
        fill(tmp_path, change, no_fit())
    assert e.value.code == 2 and "넘쳤다" in capsys.readouterr().out


# ---------------------------------------------------------------- 주보 (한글)
@pytest.fixture(scope="module")
def hwpx(tmp_path_factory):
    from hwpx import HwpxDocument
    f = tmp_path_factory.mktemp("h") / "주보.hwpx"
    doc = HwpxDocument.new()
    for t in ("예시교회 주보", "지난주 날짜", "1. 지난주 소식", "지난주에 알린 글", "끝 문단 11시"):
        doc.add_paragraph(t)
    t = doc.add_table(3, 2)
    for r, row in enumerate([["기관", "날짜"], ["지난주 모임", "1월 9일"], ["지난주 모임2", "1월 16일"]]):
        for c, v in enumerate(row):
            t.set_cell_text(r, c, v)
    doc.save(str(f))
    return f


def test_hwpx(tmp_path, hwpx):
    d = Doc(hwpx)
    at = {d.text(p): d.pid[p] for p in d.ps}
    m = {"form": "주보.hwpx", "fields": {
        "날짜": at["지난주 날짜"], "소식": {"from": at["1. 지난주 소식"], "to": at["지난주에 알린 글"],
                                  "styles": {"제목": at["1. 지난주 소식"], "글": at["지난주에 알린 글"]}},
        "모임": {"table": "t1", "first": 2, "last": 3}}}
    shutil.copy(hwpx, tmp_path / "주보.hwpx")
    (tmp_path / "m.json").write_text(json.dumps(m), "utf-8")
    (tmp_path / "w.json").write_text(json.dumps({
        "날짜": "2000년\t7월 9일", "소식": [["제목", "1. 새 소식"], ["글", "가"], ["글", "나"]],
        "모임": [["청년부", "7월 1일"], ["교사회", "7월 2일"], ["찬양대", "7월 3일"], ["성가대", "7월 4일"]]}), "utf-8")
    out = tmp_path / "o.hwpx"
    doc_fill.build(tmp_path / "m.json", tmp_path / "w.json", out)
    assert "지난주" not in whole(out) and check(str(out)) == []
    n = Doc(out)
    assert [n.text(p) for p in n.ps if n.text(p).strip()][:6] == ["예시교회 주보", "2000년\t7월 9일", "1. 새 소식", "가", "나", "끝 문단 11시"]
    t = n.ts[0]
    assert t.get("rowCnt") == "5"
    assert [c.find(HP + "cellAddr").get("rowAddr") for r in n.rows(t) for c in n.cells(r)] == [str(i) for i in range(5) for _ in "ab"]
    z = zipfile.ZipFile(out)
    assert z.namelist()[0] == "mimetype" and z.infolist()[0].compress_type == zipfile.ZIP_STORED
    from hwpx import HwpxDocument
    assert "교사회" in HwpxDocument.open(str(out)).text.plain()


def test_old_hwp_is_explained(tmp_path):
    f = tmp_path / "a.hwp"
    f.write_bytes(b"x")
    with pytest.raises(SystemExit, match="hwpx"):
        Doc(f)


# ---------------------------------------------------------------- 묶음
def test_score_split(tmp_path):
    from PIL import Image
    from score_split import cut_rows
    im = Image.open(WEEK / "예시악보.png").convert("RGB")
    cuts = cut_rows(im, 1)
    assert len(cuts) == 1 and 260 < cuts[0] < 520


def test_shared_script_is_same():
    a, b = (ROOT / f"skills/{s}/scripts/render.py" for s in ("worship-ppt", "church-bulletin"))
    assert a.read_bytes() == b.read_bytes()


def test_no_real_church_in_bundle():
    words = (Path.home() / ".church-toolkit-private-words").read_text("utf-8").split() if (Path.home() / ".church-toolkit-private-words").exists() else []
    for f in ROOT.rglob("*"):
        if f.is_file() and f.suffix in (".md", ".py", ".json", ".txt"):
            t = f.read_text("utf-8")
            assert not [w for w in words if w in t], f


def test_ppt_blank_line_keeps_height(tmp_path):
    from pptx.oxml.ns import qn
    _, prs = deck(tmp_path)
    blank = prs.slides[4].shapes[1].text_frame.paragraphs[1]._p
    assert not blank.findall(qn("a:r")) and blank.find(qn("a:endParaRPr")) is not None


def test_ppt_score_deck_keeps_verse_buttons(tmp_path):
    """악보 PPT는 장째 들어오고, 절 단추는 들어온 장끼리 이어진다."""
    from pptx.util import Inches
    src = Presentation()  # 4:3
    a, b = (src.slides.add_slide(src.slide_layouts[6]) for _ in "ab")
    for s, other, name in ((a, b, "1절"), (b, a, "2절")):
        s.shapes.add_picture(str(WEEK / "예시악보.png"), 0, 0, src.slide_width)
        t = s.shapes.add_textbox(Inches(1), Inches(6), Inches(2), Inches(1))
        t.text_frame.text = name
        t.click_action.target_slide = other
    src.save(tmp_path / "곡.pptx")

    def change(d):
        d["slides"][2]["images"] = ["곡.pptx", "곡.pptx"]
    out, prs = deck(tmp_path, change)
    got = list(prs.slides)[2:6]
    assert [texts(s) for s in got] == [["1절"], ["2절"]] * 2
    to = [next(x for x in s.shapes if x.has_text_frame).click_action.target_slide.slide_id for s in got]
    assert to == [got[i].slide_id for i in (1, 0, 3, 2)]
    for s in got:
        assert all(0 <= x.left and x.left + x.width <= prs.slide_width + 2 for x in s.shapes)
    assert check(str(out)) == [] and "지난주" not in whole(out)


def test_repeated_row_names_pick_matching_shape(tmp_path):
    """순서지에 '찬양'이 여러 번 나와도 칸 수가 맞고 자리가 가까운 줄의 모양을 따른다."""
    from docx import Document
    d = Document()
    t = d.add_table(4, 3)
    for r in (0, 2):
        t.cell(r, 1).merge(t.cell(r, 2))
    for (r, c), v in {(0, 0): "찬양", (0, 1): "경배", (1, 0): "기도", (1, 1): "가", (1, 2): "나", (2, 0): "성경", (2, 1): "창 1:1",
                      (3, 0): "찬양", (3, 1): "곡1", (3, 2): "곡2"}.items():
        t.cell(r, c).text = v
    d.save(tmp_path / "양식.docx")
    (tmp_path / "자리표.json").write_text(json.dumps({"form": "양식.docx", "fields": {"순서": {"table": "t1"}}}), "utf-8")
    rows = [["찬양", "새 경배"], ["기도", "다", "라"], ["성경", "요 3:16"], ["세례", "집례"], ["찬양", "새1", "새2"]]
    (tmp_path / "주보.json").write_text(json.dumps({"순서": rows}), "utf-8")
    import subprocess
    r = subprocess.run(["uv", "run", str(ROOT / "skills/church-bulletin/scripts/doc_fill.py"), str(tmp_path / "자리표.json"),
                        str(tmp_path / "주보.json"), str(tmp_path / "결과.docx")], capture_output=True, text=True,
                       encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "cp949"})  # 윈도우의 창처럼
    assert r.returncode == 0, r.stdout + r.stderr
    got = [[c.text for c in dict.fromkeys(x.cells)] for x in Document(tmp_path / "결과.docx").tables[0].rows]
    assert got == rows


@pytest.mark.parametrize("script", ["worship-ppt/scripts/ppt_read.py", "church-bulletin/scripts/doc_read.py"])
def test_reading_works_on_korean_windows_console(script, tmp_path):
    import subprocess
    src = next((ROOT / "examples").rglob("*.pptx" if "ppt" in script else "*.docx"))
    r = subprocess.run(["uv", "run", str(ROOT / "skills" / script), str(src)], capture_output=True,
                       env={**os.environ, "PYTHONIOENCODING": "cp949"})
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")


def test_keep_height_squeezes_rows(tmp_path):
    from docx import Document
    from docx.shared import Pt
    d = Document()
    t = d.add_table(4, 2)
    for i, r in enumerate(t.rows):
        r.height = Pt(30)
        r.cells[0].text, r.cells[1].text = f"이름{i}", "글"
    d.save(tmp_path / "양식.docx")
    f = doc_fill.Filler(tmp_path / "양식.docx")
    f.fill_table(f.ts[0], {"keep_height": True}, [[f"새{i}", "글"] for i in range(6)], "순서")
    f.save(tmp_path / "결과.docx")
    high = [r.height.pt for r in Document(tmp_path / "결과.docx").tables[0].rows]
    assert len(high) == 6 and 118 <= sum(high) <= 120
