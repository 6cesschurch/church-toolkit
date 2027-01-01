#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["lxml>=5"]
# ///
"""워드(.docx)나 한글(.hwpx) 파일의 글과 표를 번호와 함께 적는다. 자리표를 만들 때 쓴다.

    doc_read.py 주보.docx [--empty]

p12는 열두째 문단, t3은 셋째 표, 2행1칸은 그 표의 둘째 줄 첫 칸이다.
한 줄 안에서 크기, 굵기, 색이 갈리는 곳은 ¦ 로 나눠 보인다. 번호는 양식 파일이 바뀌면 달라진다.
"""
import re
import sys
import zipfile
from pathlib import Path

from lxml import etree

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"


class Doc:
    """워드와 한글을 같은 방법으로 다룬다."""

    def __init__(self, path):
        self.path = Path(path)
        kind = self.path.suffix.lower()
        if kind == ".hwp":
            raise SystemExit("옛 한글 파일(.hwp)은 고칠 수 없다. 한글에서 '다른 이름으로 저장'으로 .hwpx를 골라 저장한다.")
        if kind not in (".docx", ".hwpx"):
            raise SystemExit(f"워드(.docx)나 한글(.hwpx) 파일이어야 한다: {self.path.name}")
        self.hwp = kind == ".hwpx"
        ns = HP if self.hwp else W
        self.P, self.T, self.TR, self.TC = ns + "p", ns + "tbl", ns + "tr", ns + "tc"
        self.R, self.TXT = ns + ("run" if self.hwp else "r"), ns + "t"
        self.zip = zipfile.ZipFile(self.path)
        names = self.zip.namelist()
        if self.hwp:
            pick = sorted((n for n in names if re.fullmatch(r"Contents/section\d+\.xml", n)),
                          key=lambda n: int(re.findall(r"\d+", n)[0]))
        else:
            pick = ["word/document.xml"] + sorted(n for n in names if re.fullmatch(r"word/(header|footer)\d*\.xml", n))
        self.trees = {n: etree.fromstring(self.zip.read(n)) for n in pick}
        self.ps, self.ts, self.part_of = [], [], {}
        for n, root in self.trees.items():
            for e in root.iter(self.P, self.T):
                # 워드는 글상자를 새 모양과 옛 모양으로 두 번 적어 둔다. 새 것만 센다
                if any(a.tag == MC + "Fallback" for a in e.iterancestors()):
                    continue
                (self.ps if e.tag == self.P else self.ts).append(e)
        self.pid = {p: f"p{i}" for i, p in enumerate(self.ps, 1)}
        self.tid = {t: f"t{i}" for i, t in enumerate(self.ts, 1)}

    def near(self, e, tag):
        return next((a for a in e.iterancestors() if a.tag == tag), None)

    def runs(self, p):
        """이 문단에 바로 딸린 글 조각(안에 든 글상자와 표의 것은 뺀다)."""
        return [r for r in p.iter(self.R) if self.near(r, self.P) is p]

    def run_text(self, r):
        out = []
        if self.hwp:
            for t in r.findall(self.TXT):
                out.append(t.text or "")
                for c in t:
                    out.append({HP + "tab": "\t", HP + "lineBreak": "\n", HP + "nbSpace": " ", HP + "fwSpace": " "}.get(c.tag, ""))
                    out.append(c.tail or "")
        else:
            for c in r:
                if c.tag == W + "t":
                    out.append(c.text or "")
                elif c.tag == W + "tab":
                    out.append("\t")
                elif c.tag == W + "br" and c.get(W + "type") in (None, "textWrapping"):
                    out.append("\n")
        return "".join(out)

    def look(self, r):
        if self.hwp:
            return r.get("charPrIDRef")
        pr = r.find(W + "rPr")
        if pr is None:
            return ()
        val = lambda t: (lambda e: None if e is None else e.get(W + "val", "1"))(pr.find(W + t))
        return val("sz"), val("b") not in (None, "0", "false"), val("u"), val("vertAlign"), val("color")

    def groups(self, p):
        out = []
        for r in self.runs(p):
            t = self.run_text(r)
            if not t:
                continue
            if out and (self.look(out[-1][-1]) == self.look(r) or not t.strip()):
                out[-1].append(r)
            else:
                out.append([r])
        return out

    def pieces(self, p):
        return ["".join(self.run_text(r) for r in g) for g in self.groups(p)]

    def text(self, p):
        return "".join(self.pieces(p))

    def rows(self, t):
        return [r for r in t.iter(self.TR) if self.near(r, self.T) is t]

    def cells(self, r):
        return [c for c in r.iter(self.TC) if self.near(c, self.TR) is r]

    def cell_ps(self, c):
        return [p for p in c.iter(self.P) if self.near(p, self.TC) is c and self.near(p, self.P) in (None, self.near(c, self.P))]

    # ---- 모양 살피기
    def boxes(self):
        """크기가 정해진 글상자. 글이 늘어도 상자는 늘지 않는다."""
        if self.hwp:
            return [b for root in self.trees.values() for b in root.iter(HP + "drawText")]
        out = []
        for root in self.trees.values():
            for b in root.iter(W + "txbxContent"):
                if any(a.tag == MC + "Fallback" for a in b.iterancestors()):
                    continue
                shape = b.getparent().getparent() if b.getparent() is not None else None
                if shape is not None and any(str(e.tag).endswith("}spAutoFit") for e in shape.iter()):
                    continue  # 글에 맞춰 늘어나는 상자
                out.append(b)
        return out

    def box_width(self, b):
        """상자의 너비(pt). 모르면 None."""
        for a in b.iterancestors():
            if self.hwp:
                sz = a.find(HP + "sz")
                if sz is not None:
                    return int(sz.get("width")) / 100
            else:
                ext = next((e for e in a.iter() if str(e.tag).endswith("}ext") and e.get("cx")), None)
                if ext is not None:
                    return int(ext.get("cx")) / 12700
        return None

    def lines_in(self, b):
        """상자 안의 글이 대략 몇 줄인지. 견주는 데만 쓴다."""
        wide = max((self.box_width(b) or 300) - 14, 20)
        n = 0
        for p in b.iter(self.P):
            size = 10
            if not self.hwp:
                sz = next((e for e in p.iter(W + "sz")), None)
                size = int(sz.get(W + "val")) / 2 if sz is not None else 10
            for line in self.text(p).split("\n"):
                units = sum(1 if ord(c) > 0x1100 else 0.5 for c in line)
                n += max(1, -int(-units * size // wide))
        return n

    def box_text(self, b):
        return " / ".join(t for p in b.iter(self.P) if (t := " ".join(self.text(p).split())))

    def merged(self, t):
        """세로로 합친 칸이 있는 줄 번호."""
        out = []
        for i, r in enumerate(self.rows(t), 1):
            for c in self.cells(r):
                if self.hwp:
                    s = c.find(HP + "cellSpan")
                    n = int(s.get("rowSpan", 1)) if s is not None else 1
                    if n > 1:
                        out += range(i, i + n)
                elif c.find(f"{W}tcPr/{W}vMerge") is not None:
                    out.append(i)
        return sorted(set(out))

    def cautions(self):
        """이 양식에서 조심할 것. 처음 설정 때 사용자에게 알린다."""
        out = []
        chars = sum(len(self.text(p).strip()) for p in self.ps)
        pics = sum(1 for root in self.trees.values() for e in root.iter() if str(e.tag).endswith(("}pic", "}imagedata")))
        if chars < 80 and pics:
            out.append("글이 거의 없고 그림으로 되어 있다. 글을 바꿀 수 없으니 '그림이나 PDF만 있을 때'로 한다")
        if self.boxes():
            out.append(f"크기가 정해진 글상자가 {len(self.boxes())}개 있다. 소식처럼 길이가 달라지는 글이 그 안에 있으면 넘칠 수 있다")
        for t in self.ts:
            m = self.merged(t)
            if m:
                out.append(f"{self.tid[t]}의 {', '.join(map(str, m))}째 줄은 세로로 합친 칸이 있어 줄 수를 늘리거나 줄일 수 없다")
        if not self.hwp and any(next(root.iter(W + "del", W + "ins"), None) is not None for root in self.trees.values()):
            out.append("수정 표시(변경 내용 추적)가 남아 있다. 워드에서 모두 적용한 뒤 다시 받는다. 지운 글이 파일에 남아 있다")
        return out


def show(s):
    return s.replace("\t", "⇥").replace("\n", "⏎")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        raise SystemExit(__doc__)
    d = Doc(args[0])
    spot = {}
    for t in d.ts:
        for i, r in enumerate(d.rows(t), 1):
            for j, c in enumerate(d.cells(r), 1):
                for p in d.cell_ps(c):
                    spot[p] = (t, i, j)
    print(f"문단 {len(d.ps)}개, 표 {len(d.ts)}개   (⇥ 탭, ⏎ 줄 바꿈)")
    for c in d.cautions():
        print("조심: " + c)
    last = None
    for p in d.ps:
        t = d.pieces(p)
        if not "".join(t).strip() and "--empty" not in sys.argv:
            continue
        where = spot.get(p)
        if (where and where[0]) is not last:
            last = where and where[0]
            if last is not None:
                rs = d.rows(last)
                print(f"[{d.tid[last]}: {len(rs)}줄, 줄마다 칸 {', '.join(str(len(d.cells(r))) for r in rs)}]")
            else:
                print("[표 밖]")
        at = f"{where[1]}행{where[2]}칸 " if where else ""
        if any(str(a.tag).endswith(("}txbxContent", "}drawText")) for a in p.iterancestors()):
            at = "글상자 " + at
        print(f"  {d.pid[p]:>5}  {at}{show('¦'.join(t))}")


if __name__ == "__main__":
    for o in (sys.stdout, sys.stderr):  # 윈도우의 창은 한글 코드(cp949)라 일부 글자에서 멈춘다
        o.reconfigure(encoding="utf-8", errors="replace")
    main()
