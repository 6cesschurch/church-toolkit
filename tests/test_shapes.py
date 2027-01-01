"""교회마다 다른 주보 모양. 어느 모양이든 지난 글이 남지 않고, 못 하는 것은 말한다."""
import json
import zipfile

import pytest
from docx import Document
from docx.oxml import parse_xml
from test_tools import check, doc_fill, whole
from doc_read import Doc

NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
      'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
      'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"')


def textbox(doc, lines, x, y, w, h):
    """자리와 크기가 정해진 글상자(pt)."""
    e = lambda v: int(v * 12700)
    ps = "".join(f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>" for t in lines)
    doc.add_paragraph()._p.append(parse_xml(
        f'<w:r {NS}><w:drawing><wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="{x + y + 1}" behindDoc="0" '
        f'locked="0" layoutInCell="1" allowOverlap="1"><wp:simplePos x="0" y="0"/><wp:positionH relativeFrom="page"><wp:posOffset>{e(x)}</wp:posOffset></wp:positionH>'
        f'<wp:positionV relativeFrom="page"><wp:posOffset>{e(y)}</wp:posOffset></wp:positionV><wp:extent cx="{e(w)}" cy="{e(h)}"/><wp:wrapNone/>'
        f'<wp:docPr id="{x + y + 1}" name="b{x}{y}"/><wp:cNvGraphicFramePr/><a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
        f'<wps:wsp><wps:cNvSpPr txBox="1"/><wps:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{e(w)}" cy="{e(h)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></wps:spPr>'
        f'<wps:txbx><w:txbxContent>{ps}</w:txbxContent></wps:txbx><wps:bodyPr/></wps:wsp></a:graphicData></a:graphic></wp:anchor></w:drawing></w:r>'))


def run(tmp_path, form, fields, week, **more):
    (tmp_path / "m.json").write_text(json.dumps({"form": form.name, "fields": fields, **more}), "utf-8")
    (tmp_path / "w.json").write_text(json.dumps(week), "utf-8")
    out = tmp_path / ("o" + form.suffix)
    doc_fill.build(tmp_path / "m.json", tmp_path / "w.json", out)
    assert check(str(out)) == []
    return Doc(out)


def ids(path):
    d = Doc(path)
    return d, {d.text(p): d.pid[p] for p in d.ps}


def test_plain_letter_without_tables(tmp_path):
    """표도 헌금란도 없이 글과 탭으로만 된 한 장짜리."""
    doc = Document()
    for t in ("예시교회", "지난주 1월 2일", "찬송\t지난주 곡", "기도\t지난주 기도자", "알리는 말씀", "지난주 소식 하나", "지난주 소식 둘", "끝"):
        doc.add_paragraph(t)
    f = tmp_path / "f.docx"
    doc.save(f)
    _, at = ids(f)
    d = run(tmp_path, f, {"날짜": at["지난주 1월 2일"], "순서": {"from": at["찬송\t지난주 곡"], "to": at["기도\t지난주 기도자"], "styles": {"줄": at["찬송\t지난주 곡"]}},
                          "소식": {"from": at["지난주 소식 하나"], "to": at["지난주 소식 둘"], "styles": {"글": at["지난주 소식 하나"]}}},
            {"날짜": "7월 9일", "순서": [["줄", "찬송\t20장"], ["줄", "기도\t김하늘"], ["줄", "봉헌\t다 같이"]], "소식": [["글", "새 소식"]]})
    assert [d.text(p) for p in d.ps] == ["예시교회", "7월 9일", "찬송\t20장", "기도\t김하늘", "봉헌\t다 같이", "알리는 말씀", "새 소식", "끝"]


def test_textboxes_everywhere(tmp_path, capsys):
    doc = Document()
    textbox(doc, ["지난주 표어"], 40, 40, 200, 40)
    textbox(doc, ["지난주 소식", "지난주 내용"], 40, 120, 200, 60)
    f = tmp_path / "f.docx"
    doc.save(f)
    d0, at = ids(f)
    assert any("글상자가 2개" in c for c in d0.cautions())
    fields = {"표어": at["지난주 표어"], "소식": {"from": at["지난주 소식"], "to": at["지난주 내용"], "styles": {"제목": at["지난주 소식"], "글": at["지난주 내용"]}}}
    run(tmp_path, f, fields, {"표어": "새 표어", "소식": [["제목", "가"], ["글", "나"]]})
    assert "지난주" not in whole(tmp_path / "o.docx")
    assert "넘칠 수 있는" not in capsys.readouterr().out
    run(tmp_path, f, fields, {"표어": "새 표어", "소식": [["제목", "가"]] + [["글", "길어진 소식입니다 " * 4]] * 5})
    said = capsys.readouterr().out
    assert "넘칠 수 있는 글상자" in said and "새 표어" not in said.split("넘칠 수 있는")[1]


def merged_form(tmp_path):
    doc = Document()
    t = doc.add_table(5, 3)
    for r, row in enumerate([["구분", "순서", "맡은 이"], ["수요예배", "말씀", "지난주 갑"], ["", "찬양", "지난주 을"], ["금요", "기도회", "지난주 병"], ["주일", "저녁", "지난주 정"]]):
        for c, v in enumerate(row):
            t.cell(r, c).text = v
    t.cell(1, 0).merge(t.cell(2, 0))
    f = tmp_path / "f.docx"
    doc.save(f)
    return f


def test_merged_cells(tmp_path):
    f = merged_form(tmp_path)
    d0 = Doc(f)
    assert any("2, 3째 줄은 세로로 합친" in c for c in d0.cautions())
    whole_ = {"표": {"table": "t1", "first": 2, "last": 5}}
    same = [["수요예배", "말씀", "가"], ["", "찬양", "나"], ["금요", "기도회", "다"], ["주일", "저녁", "라"]]
    run(tmp_path, f, whole_, {"표": same})
    assert "지난주" not in whole(tmp_path / "o.docx")
    with pytest.raises(SystemExit, match="세로로 합친 칸"):
        run(tmp_path, f, whole_, {"표": same + [["새벽", "기도", "마"]]})
    d = run(tmp_path, f, {"위": {"table": "t1", "first": 2, "last": 3}, "아래": {"table": "t1", "first": 4, "last": 5}},
            {"위": same[:2], "아래": [["금요", "기도회", "다"], ["주일", "저녁", "라"], ["새벽", "기도", "마"]]})
    assert len(d.rows(d.ts[0])) == 6


def test_whole_table_unknown_keeps_labels(tmp_path):
    d = run(tmp_path, merged_form(tmp_path), {"표": {"table": "t1", "first": 4, "last": 5}}, {})
    got = [[("".join(d.text(p) for p in d.cell_ps(c))) for c in d.cells(r)] for r in d.rows(d.ts[0])][3:]
    assert got == [["금요", "【확인 필요】", "【확인 필요】"], ["주일", "【확인 필요】", "【확인 필요】"]]


def test_columns_header_and_two_pages(tmp_path):
    """단이 나뉘고 머리말에 날짜가 있는 두 쪽짜리."""
    from docx.enum.text import WD_BREAK
    doc = Document()
    doc.sections[0].header.paragraphs[0].text = "지난주 머리말 1월 2일"
    for t in ("지난주 첫 단", "지난주 둘째"):
        doc.add_paragraph(t)
    p = doc.add_paragraph("지난주 셋째")
    p.add_run().add_break(WD_BREAK.PAGE)
    doc.add_paragraph("둘째 쪽")
    f = tmp_path / "f.docx"
    doc.save(f)
    _, at = ids(f)
    d = run(tmp_path, f, {"머리말": at["지난주 머리말 1월 2일"], "첫째": {"from": at["지난주 첫 단"], "to": at["지난주 셋째"], "styles": {"글": at["지난주 첫 단"]}}},
            {"머리말": "7월 9일", "첫째": [["글", "새 글"]]})
    assert "지난주" not in whole(tmp_path / "o.docx")
    assert b'w:type="page"' in zipfile.ZipFile(tmp_path / "o.docx").read("word/document.xml")  # 쪽 나눔은 남는다
    assert "둘째 쪽" in [d.text(p) for p in d.ps]


def test_picture_only_file_is_told(tmp_path):
    from test_tools import WEEK
    doc = Document()
    doc.add_picture(str(WEEK / "예시악보.png"), width=3000000)
    f = tmp_path / "f.docx"
    doc.save(f)
    assert any("그림으로 되어 있다" in c for c in Doc(f).cautions())


def test_hwpx_merged_and_box(tmp_path, capsys):
    from hwpx import HwpxDocument
    from lxml import etree
    from doc_read import HP
    doc = HwpxDocument.new()
    doc.add_paragraph("지난주 상자")
    t = doc.add_table(3, 2)
    for r in range(3):
        for c in range(2):
            t.set_cell_text(r, c, f"지난주 {r}{c}")
    t.merge_cells(0, 0, 1, 0)
    f0, f = tmp_path / "f0.hwpx", tmp_path / "f.hwpx"
    doc.save(str(f0))
    # 글상자를 손으로 넣는다
    zi = zipfile.ZipFile(f0)
    with zipfile.ZipFile(f, "w") as z:
        for i in zi.infolist():
            b = zi.read(i.filename)
            if i.filename == "Contents/section0.xml":
                root = etree.fromstring(b)
                p = next(p for p in root.iter(HP + "p") if "".join(x.text or "" for x in p.iter(HP + "t")) == "지난주 상자")
                run_ = next(r for r in p.findall(HP + "run") if r.find(HP + "t") is not None)
                inner = etree.fromstring(etree.tostring(p))
                run_.remove(run_.find(HP + "t"))
                rect = etree.SubElement(run_, HP + "rect")
                etree.SubElement(rect, HP + "sz", width="20000", height="3000")
                sub = etree.SubElement(etree.SubElement(rect, HP + "drawText"), HP + "subList")
                sub.append(inner)
                b = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
            z.writestr(i, b)
    d0, at = ids(f)
    said = " ".join(d0.cautions())
    assert "글상자가 1개" in said and "세로로 합친" in said
    d = run(tmp_path, f, {"상자": at["지난주 상자"], "표": {"table": "t1"}},
            {"상자": "길어진 표어입니다 " * 10, "표": [["가", "나"], ["다"], ["라", "마"]]})
    assert "지난주" not in whole(tmp_path / "o.hwpx") and "넘칠 수 있는" in capsys.readouterr().out
    assert len(d.rows(d.ts[0])) == 3
