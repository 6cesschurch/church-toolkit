#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["lxml>=5", "pypdfium2>=4", "pillow>=10"]
# ///
"""자리표와 이번 주 내용으로 주보를 만든다. 워드(.docx)와 한글(.hwpx). 원본 양식은 고치지 않는다.

    doc_fill.py 주보-자리표.json 주보.json 결과.docx

자리표와 내용의 모양은 SKILL.md에 적혀 있다.
"""
import copy
import json
import random
import re
import sys
import zipfile
from pathlib import Path

from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from doc_read import HP, MC, W, Doc  # noqa: E402

ASK = "【확인 필요】"
DATED = re.compile(r"\d+\s*[월일시장절호년권]|\d+:\d+|\d+/\d+")
SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def fail(msg):
    raise SystemExit("멈춤: " + msg)


class Filler(Doc):
    def __init__(self, path):
        super().__init__(path)
        self.touched = set()
        self.ask = []
        self.p_at = {f"p{i}": p for i, p in enumerate(self.ps, 1)}
        self.t_at = {f"t{i}": t for i, t in enumerate(self.ts, 1)}

    def at(self, key):
        e = self.p_at.get(key) if key.startswith("p") else self.t_at.get(key)
        if e is None:
            fail(f"양식에 {key}가 없다. 양식 파일이 바뀌었으면 자리표를 다시 만든다")
        return e

    # ---- 글
    def clear_run(self, r):
        for c in list(r):
            if c.tag == self.TXT or (not self.hwp and (
                    c.tag == W + "tab" or (c.tag == W + "br" and c.get(W + "type") in (None, "textWrapping")))):
                r.remove(c)

    def write_run(self, r, text, ask=False):
        self.clear_run(r)
        if self.hwp:
            t = etree.SubElement(r, self.TXT)
            last = None
            for part in re.split(r"([\t\n])", text):
                if part in ("\t", "\n"):
                    last = etree.SubElement(t, HP + ("tab" if part == "\t" else "lineBreak"))
                elif last is None:
                    t.text = (t.text or "") + part
                else:
                    last.tail = part
            return
        for part in re.split(r"([\t\n])", text):
            if part == "\t":
                etree.SubElement(r, W + "tab")
            elif part == "\n":
                etree.SubElement(r, W + "br")
            elif part:
                t = etree.SubElement(r, W + "t")
                t.text = part
                t.set(SPACE, "preserve")
        if ask:
            pr = r.find(W + "rPr")
            if pr is None:
                pr = etree.Element(W + "rPr")
                r.insert(0, pr)
            c = pr.find(W + "color")
            if c is None:
                c = etree.Element(W + "color")
                later = ("spacing", "w", "kern", "position", "sz", "szCs", "highlight", "u", "effect", "bdr", "shd",
                         "fitText", "vertAlign", "rtl", "cs", "em", "lang", "eastAsianLayout", "specVanish", "oMath")
                nxt = next((e for e in pr if e.tag in {W + x for x in later}), None)
                pr.append(c) if nxt is None else nxt.addprevious(c)
            for k in list(c.attrib):
                del c.attrib[k]
            c.set(W + "val", "D02050")

    def set_text(self, p, value, ask=False):
        """문단의 글을 바꾼다. 서식은 그 자리의 것을 따른다. 목록이면 조각마다 차례로 넣는다."""
        self.touched.add(p)
        parts = [str(x) for x in value] if isinstance(value, list) else [str(value)]
        heads = []
        for g in self.groups(p):
            best = max(g, key=lambda r: len(self.run_text(r)))
            for r in g:
                if r is not best:
                    self.clear_run(r)
                    self.drop_if_empty(r)
            heads.append(best)
        if not heads:
            runs = self.runs(p)
            if runs:
                heads = [runs[-1]]
            else:
                r = etree.SubElement(p, self.R)
                if self.hwp:
                    any_run = next((x for x in self.ps if x is not p and self.runs(x)), None)
                    r.set("charPrIDRef", self.runs(any_run)[0].get("charPrIDRef") if any_run is not None else "0")
                else:
                    mark = p.find(f"{W}pPr/{W}rPr")
                    if mark is not None:
                        r.append(copy.deepcopy(mark))
                heads = [r]
        if len(parts) == 1:
            keep = [max(heads, key=lambda r: len(self.run_text(r)))]
        else:
            keep = heads[: len(parts)]
            while len(keep) < len(parts):
                r = copy.deepcopy(keep[-1])
                keep[-1].addnext(r)
                keep.append(r)
        for r in heads:
            if not any(r is k for k in keep):
                self.clear_run(r)
                self.drop_if_empty(r)
        for r, t in zip(keep, parts):
            self.write_run(r, t, ask)
        for box in p.iterancestors(MC + "AlternateContent"):
            for f in box.findall(MC + "Fallback"):  # 지난 글이 옛 모양 쪽에 남지 않게
                box.remove(f)

    def drop_if_empty(self, r):
        if all(c.tag == W + "rPr" for c in r) and r.getparent() is not None:
            r.getparent().remove(r)

    def set_cell(self, c, value, name):
        if isinstance(value, dict) and value.get("그대로"):
            return
        ps = self.cell_ps(c)
        if isinstance(value, dict) and "이름들" in value:  # 이름을 한 줄에 몇씩
            n = int(value.get("한줄", 5))
            xs = value["이름들"]
            value = ["\t".join(xs[i:i + n]) for i in range(0, len(xs), n)] or [""]
        ask = value is None
        rows = [ASK] if ask else value if isinstance(value, list) else str(value).split("\n")
        if ask:
            self.ask.append(name)
        self.set_lines(ps, rows, ask)

    def set_lines(self, ps, rows, ask=False):
        """i번째 줄은 i번째 문단의 서식을 따르고, 모자라면 마지막 문단을 본으로 늘린다."""
        base = copy.deepcopy(ps[-1])
        last = ps[-1]
        for i, row in enumerate(rows):
            if i < len(ps):
                p = ps[i]
            else:
                p = self.scrub(copy.deepcopy(base))
                last.addnext(p)
                last = p
            self.set_text(p, row, ask)
        for p in ps[max(len(rows), 1):]:
            p.getparent().remove(p)
        if not rows:
            self.set_text(ps[0], "")

    def scrub(self, e):
        """복사본에서 겹치면 안 되는 번호를 지운다."""
        for x in e.iter():
            if not isinstance(x.tag, str):
                continue
            for k in list(x.attrib):
                if k.endswith(("}paraId", "}textId")):
                    del x.attrib[k]
            if self.hwp and x.tag == self.T and x.get("id"):
                x.set("id", str(random.randint(10 ** 8, 2 * 10 ** 9)))
        return e

    # ---- 표
    def fill_table(self, t, spec, rows, name):
        have = self.rows(t)
        room = sum(self.row_height(r) for r in have)
        a, b = spec.get("first", 1), spec.get("last", len(have))
        if not 1 <= a <= b <= len(have):
            fail(f"{name}: 표의 줄 {a}-{b}가 양식({len(have)}줄)과 맞지 않는다")
        old = have[a - 1:b]
        if rows is None:
            self.ask.append(f"{name} 전체")
            for r in old:  # 첫 칸의 항목 이름은 두고 내용만 비운다
                cs = self.cells(r)
                label = next((c for c in cs if "".join(self.text(p) for p in self.cell_ps(c)).strip()), None) if len(cs) > 1 else None
                for c in cs:
                    if c is not label and "".join(self.text(p) for p in self.cell_ps(c)).strip():
                        self.set_lines(self.cell_ps(c), [ASK], True)
            return
        if len(rows) != len(old):
            merged = any(c.find(f"{W}tcPr/{W}vMerge") is not None for r in old for c in self.cells(r)) or any(
                int(s.get("rowSpan", 1)) > 1 for r in old for s in r.iter(HP + "cellSpan") if self.near(s, self.TR) is r)
            if merged:
                fail(f"{name}: 세로로 합친 칸이 있는 표라 줄 수를 바꿀 수 없다 (양식 {len(old)}줄, 내용 {len(rows)}줄). "
                     "합친 칸이 없는 줄만 first와 last로 잡거나, 사용자에게 양식에서 줄을 더하고 다시 등록해 달라고 한다")
            base = [copy.deepcopy(r) for r in old]
            tag = lambda x: "".join(str(x).split())
            names = [tag(next((lab for c in self.cells(r) if (lab := "".join(self.text(p) for p in self.cell_ps(c))).strip()), "")) for r in old]
            new = []
            for i, vals in enumerate(rows):
                label = next((tag(v) for v in vals if isinstance(v, str) and v.strip()), "") if vals else ""
                same = [n for n, x in enumerate(names) if label and x == label]
                same = [n for n in same if len(self.cells(base[n])) == len(vals)] or same
                if same:  # 양식에 같은 이름의 줄이 있으면 그 줄의 모양. 여럿이면 칸 수가 맞고 자리가 가까운 것
                    k = min(same, key=lambda n: abs(n - i))
                elif i == 0:
                    k = 0
                elif i == len(rows) - 1 or len(base) < 3:
                    k = len(base) - 1
                else:
                    k = 1
                if len(self.cells(base[k])) != len(vals):
                    k = min((n for n in range(len(base)) if len(self.cells(base[n])) == len(vals)), key=lambda n: abs(n - i), default=k)
                new.append(self.scrub(copy.deepcopy(base[k])))
            for r in new:
                old[0].addprevious(r)
            for r in old:
                r.getparent().remove(r)
            old = new
        for i, (r, vals) in enumerate(zip(old, rows), 1):
            cs = self.cells(r)
            if len(vals) != len(cs):
                fail(f"{name}: {i}번째 줄은 칸이 {len(cs)}개인데 내용은 {len(vals)}개다")
            tall = max(len(self.cell_ps(c)) for c in cs)
            row_name = next((" ".join(v.split()) for v in vals if isinstance(v, str) and v.strip()), f"{i}째 줄")
            for j, (c, v) in enumerate(zip(cs, vals), 1):
                self.set_cell(c, v, f"{name}: {row_name} ({j}째 칸)")
            now = max(len(self.cell_ps(c)) for c in cs)
            h = None if self.hwp else r.find(f"{W}trPr/{W}trHeight")
            if h is not None and now != tall:  # 글이 늘고 준 만큼 줄도 높아지고 낮아진다
                was = int(h.get(W + "val"))
                sp = next((x for c in cs for p in self.cell_ps(c)[-1:] if len(self.cell_ps(c)) == now
                           and (x := p.find(f"{W}pPr/{W}spacing")) is not None and x.get(W + "lineRule") == "exact"), None)
                new_h = was * now / tall if sp is None else was + (now - tall) * int(sp.get(W + "line"))
                h.set(W + "val", str(max(int(new_h), 20)))
                h.set(W + "hRule", "atLeast")
        if self.hwp:
            self.renumber(t)
        elif spec.get("keep_height") and (now := sum(self.row_height(r) for r in self.rows(t))) > room:
            for r in self.rows(t):  # 줄이 늘어난 만큼 모든 줄을 고르게 낮춰 표의 키를 지킨다
                h = r.find(f"{W}trPr/{W}trHeight")
                if h is not None:
                    h.set(W + "val", str(int(self.row_height(r) * room / now)))

    def row_height(self, r):
        h = None if self.hwp else r.find(f"{W}trPr/{W}trHeight")
        return int(h.get(W + "val")) if h is not None else 0

    def renumber(self, t):
        rows, high = self.rows(t), 0
        for i, r in enumerate(rows):
            tall = 0
            for c in self.cells(r):
                ad = c.find(HP + "cellAddr")
                if ad is not None:
                    ad.set("rowAddr", str(i))
                sz = c.find(HP + "cellSz")
                sp = c.find(HP + "cellSpan")
                if sz is not None and (sp is None or int(sp.get("rowSpan", 1)) == 1):
                    tall = max(tall, int(sz.get("height", 0)))
            high += tall
        t.set("rowCnt", str(len(rows)))
        sz = t.find(HP + "sz")
        if sz is not None and high:
            sz.set("height", str(high))

    # ---- 길이가 달라지는 묶음
    def holder(self, e):
        """한글은 표가 문단 안에 들어 있어서 그 문단째 다룬다."""
        return self.near(e, self.P) if self.hwp and e.tag == self.T else e

    def fill_block(self, spec, items, name):
        a, b = self.holder(self.at(spec["from"])), self.holder(self.at(spec["to"]))
        if a.getparent() is not b.getparent():
            fail(f"{name}: from과 to가 같은 칸이나 같은 단 안에 있어야 한다")
        home = a.getparent()
        kids = list(home)
        i, j = kids.index(a), kids.index(b)
        if i > j:
            fail(f"{name}: from이 to보다 뒤에 있다")
        styles = {}
        for k, v in spec["styles"].items():
            e = self.at(v)
            styles[k] = (copy.deepcopy(self.holder(e)), e.tag == self.T)
        if items is None:
            self.ask.append(name)
            first = next(k for k, (_, tb) in styles.items() if not tb)
            items, ask = [[first, ASK]], True
        else:
            ask = False
        made = []
        for it in items:
            style, value = it
            if style not in styles:
                fail(f"{name}: 자리표에 없는 모양 '{style}'. 있는 것: {', '.join(styles)}")
            src, table = styles[style]
            e = self.scrub(copy.deepcopy(src))
            kids[i].addprevious(e)
            if table:
                t = e if e.tag == self.T else next(e.iter(self.T))
                self.fill_table(t, {}, value, name)
            else:
                self.set_text(e, value, ask)
            made.append(e)
        for k in kids[i:j + 1]:
            # 단을 나누는 자리나 쪽 설정이 든 문단은 글만 지운다
            special = any(x.tag in (W + "sectPr", HP + "secPr", HP + "colPr") or
                          (x.tag == W + "br" and x.get(W + "type") in ("page", "column")) for x in k.iter())
            if special:
                self.set_text(k, "")
            else:
                home.remove(k)
        tail = [x for x in home if x.tag != W + "sectPr"]
        if not self.hwp and home.tag == W + "tc" and tail[-1].tag != self.P:
            etree.SubElement(home, W + "p")

    # ---- 저장
    def save(self, out):
        for root in self.trees.values():
            if self.hwp:  # 저장된 줄 배치를 지워 한글이 다시 셈하게 한다
                for e in list(root.iter(HP + "linesegarray")):
                    e.getparent().remove(e)
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for i in self.zip.infolist():
                data = self.zip.read(i.filename)
                if i.filename in self.trees:
                    data = etree.tostring(self.trees[i.filename], xml_declaration=True, encoding="UTF-8", standalone=True)
                elif i.filename == "Preview/PrvText.txt":  # 지난주 글이 남지 않게
                    data = "\n".join(self.text(p) for p in self.trees["Contents/section0.xml"].iter(self.P)).encode("utf-16-le")[:2000]
                elif i.filename == "Preview/PrvImage.png":
                    data = blank_png()
                z.writestr(copy.copy(i), data, zipfile.ZIP_STORED if i.filename == "mimetype" else zipfile.ZIP_DEFLATED)


def blank_png():
    import io

    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (64, 90), "white").save(b, "PNG")
    return b.getvalue()


def set_height(r, pt):
    pr = r.find(W + "trPr")
    if pr is None:
        pr = etree.Element(W + "trPr")
        r.insert(0, pr)
    h = pr.find(W + "trHeight")
    if h is None:
        h = etree.SubElement(pr, W + "trHeight")
    h.set(W + "val", str(int(pt * 20)))
    h.set(W + "hRule", "exact")


def fit(d, r, out, want):
    """남는 자리를 채우는 줄의 높이를 쪽 수가 늘지 않는 만큼으로 맞춘다."""
    from render import page_count

    def ok(pt):
        set_height(r, pt)
        d.save(out)
        return page_count(out) <= want
    lo, hi = 1, 800
    if not ok(lo):
        return False
    while hi - lo > 4:
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if ok(mid) else (lo, mid)
    set_height(r, max(lo - 6, 1))  # 워드에서 조금 길어져도 넘치지 않게 비워 둔다
    d.save(out)
    return True


def build(map_path, week_path, out):
    map_path = Path(map_path).resolve()
    smap, week = json.loads(map_path.read_text("utf-8")), json.loads(Path(week_path).read_text("utf-8"))
    form = map_path.parent / smap["form"]
    if Path(out).resolve() == form.resolve():
        fail("결과를 양식 위에 덮어쓸 수 없다")
    if Path(out).suffix.lower() != form.suffix.lower():
        fail(f"결과도 양식과 같은 형식이어야 한다: {form.suffix}")
    d = Filler(form)
    fields = smap["fields"]
    extra = set(week) - set(fields)
    if extra:
        fail(f"자리표에 없는 칸: {', '.join(sorted(extra))}. 있는 칸: {', '.join(fields)}")
    before = {p: d.text(p) for p in d.ps}
    boxes = [(b, d.lines_in(b)) for b in d.boxes()]
    for spec in fields.values():  # 잘못된 번호는 고치기 전에 알린다
        for k in ([spec] if isinstance(spec, str) else [spec["table"]] if "table" in spec else
                  [spec["from"], spec["to"], *spec["styles"].values()]):
            d.at(k)
    spare = None
    if "fit" in smap and not d.hwp:  # 줄 번호는 채우기 전의 양식을 따른다
        rows, n = d.rows(d.at(smap["fit"]["table"])), smap["fit"]["row"]
        if not 1 <= abs(n) <= len(rows):
            fail(f"fit: 표에 {n}번째 줄이 없다")
        spare = rows[n - 1 if n > 0 else n]
    # 묶음의 본이 다른 칸에서 고쳐지기 전에 묶음부터 한다
    for name, spec in sorted(fields.items(), key=lambda x: isinstance(x[1], str) or "table" in x[1]):
        v = week.get(name)
        if isinstance(spec, str):
            if v is None:
                d.ask.append(name)
            d.set_text(d.at(spec), ASK if v is None else v, v is None)
        elif "table" in spec:
            d.fill_table(d.at(spec["table"]), spec, v, name)
        else:
            d.fill_block(spec, v, name)
    d.save(out)
    print(f"만들었다: {out}")
    print(f"\n[확인 필요] {len(d.ask)}곳" + "".join(f"\n  {x}" for x in d.ask))
    live = {p for root in d.trees.values() for p in root.iter(d.P)}
    print("\n[양식 그대로인 글 가운데 날짜나 숫자가 든 것] 지난 내용이 아닌지 본다")
    for p in d.ps:
        if p in live and p not in d.touched and DATED.search(before[p]):
            print(f"  {d.pid[p]}: {' '.join(before[p].split())[:90]}")
    tight = [(was, now, d.box_text(b)) for b, was in boxes if (now := d.lines_in(b)) > was]
    if tight:
        print("\n[넘칠 수 있는 글상자] 크기가 정해진 상자에 양식보다 글이 많다. 그려서 보거나 열어서 본다")
        for was, now, t in tight:
            print(f"  약 {was}줄에서 {now}줄로: {t[:60]}")
    if d.hwp:
        print("\n한글 파일은 여기서 그려 볼 수 없다. 한글에서 열어 쪽 수와 줄을 확인한다.")
        return
    try:
        from render import page_count
        want = smap.get("pages") or page_count(form)
        if spare is not None:
            fit(d, spare, out, want)
        got = page_count(out)
    except (SystemExit, ImportError) as e:
        print(f"\n쪽 수를 확인하지 못했다: {e}")
        return
    print(f"\n쪽 수: 양식 {want}쪽, 결과 {got}쪽")
    if got > want:
        print("넘쳤다. 글을 줄이거나 나눌 곳을 사용자에게 묻는다.")
        sys.exit(2)


if __name__ == "__main__":
    for o in (sys.stdout, sys.stderr):  # 윈도우의 창은 한글 코드(cp949)라 일부 글자에서 멈춘다
        o.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    build(*sys.argv[1:])
