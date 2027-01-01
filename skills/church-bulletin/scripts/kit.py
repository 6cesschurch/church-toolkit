"""그림만 있는 주보를 고칠 수 있는 워드 양식으로 옮길 때 쓰는 도구.

길이와 글자 크기는 모두 원본 그림의 픽셀로 적는다. 그림에서 잰 대로 적으면 된다.
글자 크기는 한글 한 글자의 높이를 잰 값에 1.1을 곱해서 시작하고, 나란히 놓고 한 번 맞춘다.
width_mm은 종이의 가로다: A4 가로 297, A4 세로 210, B4 가로 364, A3 가로 420.

    import sys
    sys.path.insert(0, "이 kit.py가 있는 폴더")
    from kit import Kit
    k = Kit("주보.png", width_mm=364, font="맑은 고딕", columns=[(14, 444), (476, 908), (928, 1356)])
    k.text("주일예배", size=17, bold=True, color="2F5D68")
    k.rule(k.pick(200, 41), 5)
    k.table([["찬 양", "경배와 찬양"]], widths=[71, 337], heights=[28], fill={(0, 0): "4B7D6A"}, color={(0, 0): "FFFFFF"})
    k.next_column()
    k.picture((934, 13, 1372, 450), width=438)
    k.save("주보.docx")

실행: uv run --with python-docx --with pillow python 양식만들기.py
"""
import io

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

ALIGN = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER, "right": WD_ALIGN_PARAGRAPH.RIGHT,
         "both": WD_ALIGN_PARAGRAPH.DISTRIBUTE}
VALIGN = {"top": WD_CELL_VERTICAL_ALIGNMENT.TOP, "center": WD_CELL_VERTICAL_ALIGNMENT.CENTER,
          "bottom": WD_CELL_VERTICAL_ALIGNMENT.BOTTOM}


def el(tag, **kw):
    e = OxmlElement(tag)
    for k, v in kw.items():
        e.set(qn("w:" + k), str(v))
    return e


def put(pr, child, order):
    """워드는 속성의 차례를 따진다. 뒤에 올 것 앞에 끼운다."""
    for old in pr.findall(child.tag):
        pr.remove(old)
    later = {qn("w:" + t) for t in order[order.index(child.tag.split("}")[1]) + 1:]}
    nxt = next((e for e in pr if e.tag in later), None)
    pr.append(child) if nxt is None else nxt.addprevious(child)


TC_ORDER = ["tcW", "gridSpan", "hMerge", "vMerge", "tcBorders", "shd", "noWrap", "tcMar", "textDirection", "tcFitText", "vAlign"]
TBL_ORDER = ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize", "tblW", "jc",
             "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook"]
R_ORDER = ["rStyle", "rFonts", "b", "bCs", "i", "iCs", "caps", "smallCaps", "strike", "color", "spacing", "w", "kern",
           "position", "sz", "szCs", "highlight", "u", "effect", "bdr", "shd", "fitText", "vertAlign", "rtl", "cs", "em", "lang"]


class Kit:
    def __init__(self, image=None, width_mm=297, font="맑은 고딕", columns=None, size=None, top=12, tracking=-0.3, measured=None):
        """image: 원본 그림. 없으면 size=(가로, 세로)로 픽셀 크기를 준다. columns: 단마다 (왼쪽 x, 오른쪽 x).

        measured: 줄여서 본 그림에서 쟀으면 그 그림의 가로 픽셀. 사진은 그래도 원본 크기로 오린다.
        """
        from PIL import Image
        self.im = Image.open(image).convert("RGB") if image else None
        self.w, self.h = self.im.size if self.im else size
        self.zoom = self.w / measured if measured else 1
        self.w, self.h = self.w / self.zoom, self.h / self.zoom
        self.k = width_mm * 72 / 25.4 / self.w
        self.font, self.tracking = font, tracking
        self.doc = Document()
        s = self.doc.sections[0]
        s.page_width, s.page_height = Pt(self.w * self.k), Pt(self.h * self.k)
        s.orientation = 1 if self.w > self.h else 0
        columns = columns or [(40, self.w - 40)]
        s.left_margin, s.right_margin = Pt(columns[0][0] * self.k), Pt(max(self.w - columns[-1][1], 0) * self.k)
        s.top_margin, s.bottom_margin = Pt(top * self.k), Pt(0)
        s.header_distance = s.footer_distance = Pt(0)
        if len(columns) > 1:
            c = s._sectPr.find(qn("w:cols"))
            if c is None:
                c = el("w:cols")
                s._sectPr.append(c)
            for a in list(c.attrib):
                del c.attrib[a]
            c.set(qn("w:num"), str(len(columns)))
            c.set(qn("w:equalWidth"), "0")
            for i, (a, b) in enumerate(columns):
                gap = columns[i + 1][0] - b if i + 1 < len(columns) else 0
                c.append(el("w:col", w=round((b - a) * self.k * 20), space=round(gap * self.k * 20)))
        self._fresh = True

    # ---- 원본에서 읽기
    def pick(self, x, y):
        """그 자리의 색."""
        return "%02X%02X%02X" % self.im.getpixel((int(x * self.zoom), int(y * self.zoom)))

    def crop(self, box):
        b = io.BytesIO()
        self.im.crop(tuple(int(v * self.zoom) for v in box)).save(b, "JPEG", quality=93)
        b.seek(0)
        return b

    # ---- 글
    def _para(self, where):
        if where is None:
            return self.doc.add_paragraph()
        p = where.paragraphs[0]
        if len(where.paragraphs) == 1 and not p.text and not p.runs and not where.tables:
            return p
        return where.add_paragraph()

    def _run(self, p, t, size, bold, color, tracking):
        r = p.add_run(t)
        r.font.size, r.font.bold, r.font.name = Pt(round(size * self.k * 2) / 2), bold, self.font
        pr = r._r.get_or_add_rPr()
        pr.rFonts.set(qn("w:eastAsia"), self.font)
        pr.append(el("w:lang", val="en-US", eastAsia="ko-KR"))
        if color:
            r.font.color.rgb = RGBColor.from_string(color)
        if tracking:
            put(pr, el("w:spacing", val=int(tracking * 20)), R_ORDER)

    def text(self, t, size=12, line=None, bold=False, color=None, align="left", before=0, after=0, left=0, hang=0, right=0,
             tabs=(), where=None, tracking=None):
        """한 문단. **굵게** 표시를 읽는다. hang은 둘째 줄부터 들여 쓰는 폭, tabs는 탭이 멈추는 자리."""
        p = self._para(where)
        f = p.paragraph_format
        f.line_spacing_rule, f.line_spacing = WD_LINE_SPACING.EXACTLY, Pt((line or size * 1.35) * self.k)
        f.space_before, f.space_after = Pt(before * self.k), Pt(after * self.k)
        f.left_indent, f.first_line_indent, f.right_indent = Pt((left + hang) * self.k), Pt(-hang * self.k), Pt(right * self.k)
        p.alignment = ALIGN[align]
        for x in tabs:
            f.tab_stops.add_tab_stop(Pt(x * self.k))
        for i, x in enumerate(t.split("**")):
            if x:
                self._run(p, x, size, bold or i % 2 == 1, color, self.tracking if tracking is None else tracking)
        return p

    def gap(self, px, where=None):
        return self.text("", size=2, line=px, where=where)

    def rule(self, color, px, where=None, right=0):
        """굵은 가로줄. right가 음수면 그만큼 옆 단까지 뻗는다."""
        p = self.gap(2, where)
        p.paragraph_format.right_indent = Pt(right * self.k)
        b = el("w:pBdr")
        b.append(el("w:bottom", val="single", sz=max(int(px * self.k * 8), 2), space=1, color=color))
        pr = p._p.get_or_add_pPr()
        nxt = next((e for e in pr if e.tag in {qn("w:" + t) for t in ("shd", "tabs", "spacing", "ind", "jc", "rPr")}), None)
        pr.append(b) if nxt is None else nxt.addprevious(b)
        return p

    # ---- 표와 상자
    def table(self, rows, widths, heights, merge=(), fill=None, color=None, bold=(), align="center", aligns=None, valign="center",
              size=12, line=None, border="A9B5B0", left=0, pad=3, where=None, exact=False, tabs=(), indent=0, tracking=None):
        """표. 칸은 글, 줄바꿈이 든 글, 또는 None(합친 칸이나 나중에 채울 칸).

        merge: [((0,1),(0,2)), ...], fill와 color: {(줄, 칸): "색"}, aligns: {칸 번호: "left"}, border=None이면 선이 없다.
        left는 표의 바깥 선이 놓이는 자리다(글이 시작하는 자리가 아니다).
        exact=True면 줄 높이를 꼭 지킨다. 매주 글이 늘고 주는 표에는 쓰지 않는다.
        """
        fill, color, aligns = fill or {}, color or {}, aligns or {}
        t = (where or self.doc).add_table(len(rows), len(widths))
        t.autofit = False
        pr = t._tbl.tblPr
        if border:
            b = el("w:tblBorders")
            for n in ("top", "left", "bottom", "right", "insideH", "insideV"):
                b.append(el("w:" + n, val="single", sz=4, space=0, color=border))
            put(pr, b, TBL_ORDER)
        put(pr, el("w:tblInd", w=int(left * self.k * 20), type="dxa"), TBL_ORDER)
        m = el("w:tblCellMar")
        for n in ("left", "right"):
            m.append(el("w:" + n, w=int(pad * self.k * 20), type="dxa"))
        put(pr, m, TBL_ORDER)
        for i, w in enumerate(widths):
            t.columns[i].width = Pt(w * self.k)
        for r, row in enumerate(t.rows):
            row.height = Pt(heights[r] * self.k)
            row.height_rule = WD_ROW_HEIGHT_RULE.EXACTLY if exact else WD_ROW_HEIGHT_RULE.AT_LEAST
            for i, c in enumerate(row.cells):
                c.width = Pt(widths[i] * self.k)
        for a, b in merge:
            t.cell(*a).merge(t.cell(*b))
        for (r, i), v in fill.items():
            put(t.cell(r, i)._tc.get_or_add_tcPr(), el("w:shd", val="clear", color="auto", fill=v), TC_ORDER)
        done = set()
        for r, row in enumerate(rows):
            for i, v in enumerate(row):
                c = t.cell(r, i)
                if c._tc in done:
                    continue
                c.vertical_alignment = VALIGN[valign]
                if v is None:
                    for p in c.paragraphs:
                        p.paragraph_format.line_spacing_rule, p.paragraph_format.line_spacing = WD_LINE_SPACING.EXACTLY, Pt(1)
                    continue
                done.add(c._tc)
                for l in str(v).split("\n"):
                    self.text(l, size, line, (r, i) in bold, color.get((r, i)), aligns.get(i, align), where=c,
                              tabs=tabs if i in aligns else (), left=indent if i in aligns else 0, tracking=tracking)
        return t

    def box(self, width, height, fill=None, border=None, border_px=2, left=0, where=None, valign="center"):
        """한 칸짜리 상자. 돌려받은 칸을 where에 주면 그 안에 놓인다. 다 놓은 뒤 close(칸)을 부른다."""
        t = self.table([[None]], [width], [height], fill={(0, 0): fill} if fill else None, border=None, left=left, where=where,
                       valign=valign, exact=True)
        c = t.cell(0, 0)
        if border:
            b = el("w:tcBorders")
            for n in ("top", "left", "bottom", "right"):
                b.append(el("w:" + n, val="single", sz=max(int(border_px * self.k * 8), 2), space=0, color=border))
            put(c._tc.get_or_add_tcPr(), b, TC_ORDER)
        return c

    def close(self, cell):
        """상자 안의 빈 문단이 자리를 차지하지 않게 줄인다."""
        for p in cell.paragraphs:
            if not p.text and not p.runs:
                p.paragraph_format.space_after = Pt(0)
                if p.paragraph_format.line_spacing is None:  # gap으로 둔 간격은 그대로
                    p.paragraph_format.line_spacing_rule, p.paragraph_format.line_spacing = WD_LINE_SPACING.EXACTLY, Pt(1)

    def picture(self, source, width, where=None, align="left", before=0):
        """source: 원본 그림에서 오려 낼 (왼쪽, 위, 오른쪽, 아래), 또는 사진 파일."""
        p = self._para(where)
        f = p.paragraph_format
        f.space_before, f.space_after, f.line_spacing_rule = Pt(before * self.k), Pt(0), WD_LINE_SPACING.SINGLE
        p.alignment = ALIGN[align]
        pic = p.add_run().add_picture(self.crop(source) if isinstance(source, tuple) else str(source), width=Pt(width * self.k))
        for n in ("distT", "distB", "distL", "distR"):
            pic._inline.set(n, "0")
        return p

    def next_column(self):
        self.gap(1).add_run().add_break(WD_BREAK.COLUMN)

    def next_page(self):
        self.gap(1).add_run().add_break(WD_BREAK.PAGE)

    def save(self, path):
        body = self.doc.element.body
        if body[-2].tag == qn("w:tbl"):  # 표로 끝나면 워드가 큰 빈 줄을 붙인다
            self.gap(1)
        self.doc.save(str(path))
