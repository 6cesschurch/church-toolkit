#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["python-pptx>=1.0", "pillow>=10", "pypdfium2>=4"]
# ///
"""자리표와 이번 주 내용으로 예배 PPT를 만든다. 원본 양식은 고치지 않는다.

    ppt_build.py 예배-자리표.json 예배.json 결과.pptx

자리표와 내용의 모양은 SKILL.md에 적혀 있다.
"""
import copy
import json
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.opc.packuri import PackURI
from pptx.oxml.ns import qn
from pptx.slide import Slide
from pptx.util import Pt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ppt_read import P14, bodies, groups, pictures, plain, sections  # noqa: E402

ASK = "확인 필요"
RED = "D02050"
R_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
DATED = re.compile(r"\d+\s*[월일시장절호]|\d+:\d+")


def fail(msg):
    raise SystemExit("멈춤: " + msg)


# ---------------------------------------------------------------- 글
def run_color(run, color):
    pr = run.find(qn("a:rPr"))
    if pr is None:
        pr = etree.SubElement(run, qn("a:rPr"))
        run.insert(0, pr)
    for tag in ("a:noFill", "a:solidFill", "a:gradFill", "a:blipFill", "a:pattFill"):
        for e in pr.findall(qn(tag)):
            pr.remove(e)
    fill = etree.Element(qn("a:solidFill"))
    etree.SubElement(fill, qn("a:srgbClr")).set("val", color)
    ln = pr.find(qn("a:ln"))
    pr.insert(0 if ln is None else 1, fill)


def set_text(body, value, color=None):
    """글을 바꾼다. i번째 줄은 양식의 i번째 줄 서식을 따르고, 모자라면 마지막 줄을 따른다."""
    old = body.findall(qn("a:p"))
    styled = [i for i, p in enumerate(old) if p.findall(qn("a:r"))]
    rows = value if isinstance(value, list) else str(value).split("\n")
    made = []
    for i, line in enumerate(rows):
        pieces = line if isinstance(line, list) else [line]
        if styled:
            near = [k for k in styled if k >= i] or styled[-1:]
            base = copy.deepcopy(old[near[0]])
        else:
            base = copy.deepcopy(old[0])
        runs = []
        for g in groups(base):  # 같은 서식의 조각은 가장 긴 것 하나로 모은다
            best = max(g, key=lambda r: len(r.find(qn("a:t")).text or ""))
            whole = "".join(r.find(qn("a:t")).text or "" for r in g)
            for r in g:
                if r is not best:
                    base.remove(r)
            best.find(qn("a:t")).text = whole
            runs.append(best)
        for e in list(base):
            if e.tag in (qn("a:br"), qn("a:fld")):
                base.remove(e)
        if not any(pieces):
            if runs and base.find(qn("a:endParaRPr")) is None and runs[0].find(qn("a:rPr")) is not None:
                end = copy.deepcopy(runs[0].find(qn("a:rPr")))  # 빈 줄도 글자 크기만큼 자리를 차지하게
                end.tag = qn("a:endParaRPr")
                base.append(end)
            for r in runs:
                base.remove(r)
            made.append(base)
            continue
        if not runs:
            end = base.find(qn("a:endParaRPr"))
            r = etree.Element(qn("a:r"))
            if end is not None:
                pr = copy.deepcopy(end)
                pr.tag = qn("a:rPr")
                r.append(pr)
            etree.SubElement(r, qn("a:t"))
            if end is not None:
                end.addprevious(r)
            else:
                base.append(r)
            runs = [r]
        if len(pieces) == 1:  # 서식이 갈리면 가장 긴 글의 서식을 쓴다
            runs_kept = [max(runs, key=lambda r: len(r.find(qn("a:t")).text or ""))]
        else:
            runs_kept = runs[: len(pieces)]
            while len(runs_kept) < len(pieces):
                r = copy.deepcopy(runs_kept[-1])
                runs_kept[-1].addnext(r)
                runs_kept.append(r)
        for r in runs:
            if not any(r is k for k in runs_kept):
                base.remove(r)
        for r, t in zip(runs_kept, pieces):
            r.find(qn("a:t")).text = str(t)
            if color:
                run_color(r, color)
        made.append(base)
    for p in old:
        body.remove(p)
    for p in made:
        body.append(p)


# ---------------------------------------------------------------- 그림
def soffice():
    for c in (shutil.which("soffice"), "/Applications/LibreOffice.app/Contents/MacOS/soffice",
              r"C:\Program Files\LibreOffice\program\soffice.exe"):
        if c and Path(c).exists():
            return c
    return None


def to_pptx(path, tmp):
    """옛 .ppt를 .pptx로 바꾼다."""
    app = soffice()
    if not app:
        fail(f"{path.name}을 읽으려면 LibreOffice가 필요하다. 파워포인트에서 .pptx로 저장해서 주어도 된다")
    work = Path(tempfile.mkdtemp(dir=tmp))
    shutil.copy(path, work / "in.ppt")
    subprocess.run([app, "--headless", f"-env:UserInstallation={(work / 'u').as_uri()}", "--convert-to", "pptx",
                    "--outdir", str(work), str(work / "in.ppt")], check=True, capture_output=True)
    return work / "in.pptx"


def resize(el, k, dx, dy):
    """다른 크기의 장을 비율을 지켜 줄이거나 늘린다."""
    for shp in el.find(qn("p:cSld")).find(qn("p:spTree")):
        x = next((e for path in ("p:spPr/a:xfrm", "p:grpSpPr/a:xfrm", "p:xfrm")
                  if (e := shp.find("/".join(qn(t) for t in path.split("/")))) is not None), None)
        if x is None:
            continue
        off, ext = x.find(qn("a:off")), x.find(qn("a:ext"))
        if off is not None and ext is not None:
            off.set("x", str(int(int(off.get("x")) * k + dx)))
            off.set("y", str(int(int(off.get("y")) * k + dy)))
            ext.set("cx", str(int(int(ext.get("cx")) * k)))
            ext.set("cy", str(int(int(ext.get("cy")) * k)))
    if abs(k - 1) > 0.01:
        for e in el.iter(qn("a:rPr"), qn("a:defRPr"), qn("a:endParaRPr")):
            if e.get("sz"):
                e.set("sz", str(max(int(int(e.get("sz")) * k), 100)))
        for e in el.iter(qn("a:bodyPr")):
            for a in ("lIns", "tIns", "rIns", "bIns"):
                if e.get(a):
                    e.set(a, str(int(int(e.get(a)) * k)))


def bring_in(prs, path, take, tmp):
    """악보 PPT의 장을 고칠 수 있는 채로 들여온다. 배경은 우리 양식의 것을 쓰고, 절을 오가는 단추는 살린다."""
    src = Presentation(str(to_pptx(path, tmp) if path.suffix.lower() == ".ppt" else path))
    k = min(prs.slide_width / src.slide_width, prs.slide_height / src.slide_height)
    dx, dy = (prs.slide_width - src.slide_width * k) / 2, (prs.slide_height - src.slide_height * k) / 2
    pairs = [(s, take()) for s in src.slides]
    twin = {id(s.part): n for s, n in pairs}
    for s, n in pairs:
        el = n._element
        tree = el.find(qn("p:cSld")).find(qn("p:spTree"))
        for e in list(tree)[2:]:
            tree.remove(e)
        for tag in ("p:timing", "p:transition"):
            for e in el.findall(qn(tag)):
                el.remove(e)
        for e in list(s._element.find(qn("p:cSld")).find(qn("p:spTree")))[2:]:
            tree.append(copy.deepcopy(e))
        swap = {}
        for rid, rel in s.part.rels.items():
            if rel.is_external:
                swap[rid] = n.part.relate_to(rel._target, rel.reltype, is_external=True)
            elif rel.reltype.endswith("/slide") and id(rel.target_part) in twin:
                swap[rid] = n.part.relate_to(twin[id(rel.target_part)].part, rel.reltype)
            elif rel.reltype.endswith(("/image", "/media", "/audio", "/video")):
                part = rel.target_part
                if not getattr(part, "_moved", False):  # 양식의 그림과 이름이 겹치지 않게
                    part.partname = PackURI(f"/ppt/media/in{uuid.uuid4().hex[:12]}.{part.partname.ext}")
                    part._moved = True
                swap[rid] = n.part.relate_to(part, rel.reltype)
        for e in list(tree.iter()):
            if not isinstance(e.tag, str):
                continue
            for a, v in list(e.attrib.items()):
                if a.startswith(R_NS) and v:
                    if v in swap:
                        e.set(a, swap[v])
                    elif e.getparent() is not None:
                        e.getparent().remove(e)
                        break
        resize(el, k, dx, dy)
    return [n for _, n in pairs]


def to_images(path, tmp):
    """그림은 그대로, PDF는 쪽마다 그림으로."""
    path = Path(path)
    if not path.exists():
        fail(f"악보 파일이 없다: {path}")
    kind = path.suffix.lower()
    if kind in (".png", ".jpg", ".jpeg"):
        return [path]
    work = Path(tempfile.mkdtemp(dir=tmp))
    if kind != ".pdf":
        fail(f"악보로 쓸 수 없는 파일이다: {path.name} (png, jpg, pdf, ppt, pptx)")
    import pypdfium2
    out = []
    pdf = pypdfium2.PdfDocument(str(path))
    for i in range(len(pdf)):
        page = pdf[i]
        scale = 1920 / max(page.get_width(), 1)
        f = work / f"{i + 1}.png"
        page.render(scale=scale).to_pil().convert("RGB").save(f)
        out.append(f)
    return out


def place(slide, prs, image, spot, only=False):
    """spot이 숫자면 그 그림의 자리에, 'full'이면 장 전체에 비율을 지켜 놓는다."""
    el = slide._element
    if spot == "full":
        box = (0, 0, prs.slide_width, prs.slide_height)
        tree = el.find(qn("p:cSld")).find(qn("p:spTree"))
        for e in list(tree)[2:]:
            tree.remove(e)
        before = None
    else:
        pics = pictures(el)
        if not 1 <= spot <= len(pics):
            fail(f"자리표에 적힌 그림{spot}이 양식에 없다")
        old = pics[spot - 1]
        x = old.find(qn("p:spPr")).find(qn("a:xfrm"))
        box = (int(x.find(qn("a:off")).get("x")), int(x.find(qn("a:off")).get("y")),
               int(x.find(qn("a:ext")).get("cx")), int(x.find(qn("a:ext")).get("cy")))
        before = old
    pic = slide.shapes.add_picture(str(image), 0, 0)
    k = min(box[2] / pic.width, box[3] / pic.height)
    w, h = int(pic.width * k), int(pic.height * k)
    pic.left, pic.top, pic.width, pic.height = box[0] + (box[2] - w) // 2, box[1] + (box[3] - h) // 2, w, h
    if before is not None:
        before.addprevious(pic._element)
        before.getparent().remove(before)
        if only:  # 절을 오가는 단추처럼 곡마다 다른 것을 걷는다
            tree = el.find(qn("p:cSld")).find(qn("p:spTree"))
            for e in list(tree)[2:]:
                if e is not pic._element:
                    tree.remove(e)


def note_missing(slide, prs, text):
    tree = slide._element.find(qn("p:cSld")).find(qn("p:spTree"))
    for e in list(tree)[2:]:
        tree.remove(e)
    b = slide.shapes.add_textbox(prs.slide_width // 20, prs.slide_height * 2 // 5, prs.slide_width * 9 // 10, prs.slide_height // 5)
    b.text_frame.word_wrap = True
    b.text_frame.text = text
    r = b.text_frame.paragraphs[0].runs[0]
    r.font.size, r.font.bold = Pt(36), True
    run_color(r._r, RED)


# ---------------------------------------------------------------- 장
def used_rids(el):
    return {v for e in el.iter() if isinstance(e.tag, str) for k, v in e.attrib.items() if k.startswith(R_NS)}


def drop_links(slide, rid):
    for e in list(slide._element.iter()):
        if isinstance(e.tag, str) and any(k.startswith(R_NS) and v == rid for k, v in e.attrib.items()):
            e.getparent().remove(e)


def duplicate(prs, src_slide, pristine):
    new = prs.slides.add_slide(src_slide.slide_layout)
    el = new._element
    for e in list(el):
        el.remove(e)
    for k, v in pristine.attrib.items():
        el.set(k, v)
    for e in pristine:
        el.append(copy.deepcopy(e))
    swap = {}
    for rid in used_rids(el):
        rel = src_slide.part.rels.get(rid) if hasattr(src_slide.part.rels, "get") else src_slide.part.rels[rid]
        if rel is None:
            continue
        if rel.is_external:
            swap[rid] = new.part.relate_to(rel._target, rel.reltype, is_external=True)
        elif not rel.reltype.endswith("/slide"):
            swap[rid] = new.part.relate_to(rel.target_part, rel.reltype)
    for e in list(el.iter()):
        if not isinstance(e.tag, str):
            continue
        for k, v in list(e.attrib.items()):
            if k.startswith(R_NS) and v:
                if v in swap:
                    e.set(k, swap[v])
                elif e.getparent() is not None:
                    e.getparent().remove(e)
                    break
    return Slide(el, new.part)  # 처음 것은 지운 틀을 붙들고 있다


def expand(items):
    """{"keep": "1-4"} 를 한 장씩 푼다."""
    for it in items:
        if "keep" in it:
            ks = it["keep"] if isinstance(it["keep"], list) else [it["keep"]]
            for k in ks:
                a = str(k).split("-")
                for n in range(int(a[0]), int(a[-1]) + 1):
                    yield {"keep": n, "section": it.get("section")}
        else:
            yield it


def build(map_path, week_path, out_path):
    map_path, week_path = Path(map_path).resolve(), Path(week_path).resolve()
    smap = json.loads(map_path.read_text("utf-8"))
    week = json.loads(week_path.read_text("utf-8"))
    form = map_path.parent / smap["form"]
    if Path(out_path).resolve() == form.resolve():
        fail("결과를 양식 위에 덮어쓸 수 없다")
    prs = Presentation(str(form))
    src = list(prs.slides)
    sec_of = sections(prs)
    sec_name = [sec_of.get(str(s.slide_id)) for s in src]
    parts = smap["parts"]
    pristine, notes_dropped = {}, 0

    def check(n):
        if not 1 <= n <= len(src):
            fail(f"양식에 {n}번 장이 없다 (모두 {len(src)}장)")

    plan = list(expand(week["slides"]))
    for it in plan:
        if "part" in it and it["part"] not in parts:
            fail(f"자리표에 없는 이름: {it['part']}. 있는 것: {', '.join(parts)}")
        n = it["keep"] if "keep" in it else parts[it["part"]]["slide"]
        check(n)
        pristine.setdefault(n, copy.deepcopy(src[n - 1]._element))

    final, ask, same, tmp = [], [], [], Path(tempfile.mkdtemp())
    used = set()

    def take(n):
        if n not in used:
            used.add(n)
            return src[n - 1]
        return duplicate(prs, src[n - 1], pristine[n])

    try:
        for it in plan:
            if "keep" in it:
                n = it["keep"]
                final.append((take(n), it.get("section") or sec_name[n - 1]))
                texts = [plain(b) for b in bodies(pristine[n])]
                same.append((len(final), n, " / ".join(t for t in texts if t.strip())))
                continue
            part, n = parts[it["part"]], parts[it["part"]]["slide"]
            fields, where = part.get("fields", {}), it.get("section") or sec_name[n - 1]
            extra = set(it) - set(fields) - {"part", "section", "images", "title"}
            if extra:
                fail(f"'{it['part']}'에 없는 칸: {', '.join(sorted(extra))}. 있는 칸: {', '.join(fields)}")
            images = [None]
            if "image" in part:
                images = []
                for f in it.get("images") or []:
                    f = week_path.parent / f
                    if f.suffix.lower() in (".ppt", ".pptx"):
                        if not f.exists():
                            fail(f"악보 파일이 없다: {f}")
                        images.append(f)
                    else:
                        images += to_images(f, tmp)
                images = images or [None]
            for image in images:
                if image is not None and Path(image).suffix.lower() in (".ppt", ".pptx"):
                    got = bring_in(prs, Path(image), lambda: duplicate(prs, src[n - 1], pristine[n]), tmp)
                    final += [(g, where) for g in got]
                    continue
                s = take(n)
                final.append((s, where))
                at = len(final)
                if s.has_notes_slide:  # 지난주 노트가 따라가지 않게
                    for rid, rel in list(s.part.rels.items()):
                        if rel.reltype.endswith("/notesSlide"):
                            s.part.rels.pop(rid)
                            notes_dropped += 1
                bs = bodies(s._element)
                touched = set()
                for name, k in fields.items():
                    if not 1 <= k <= len(bs):
                        fail(f"'{it['part']}'의 {name}: 양식 {n}번 장에 글{k}이 없다")
                    touched.add(k)
                    v = it.get(name)
                    if v is None:
                        ask.append((at, f"{it['part']}의 {name}"))
                        set_text(bs[k - 1], ASK, RED)
                    else:
                        set_text(bs[k - 1], v)
                if "image" in part:
                    if image is None:
                        t = it.get("title") or it["part"]
                        ask.append((at, f"그림: {t}"))
                        note_missing(s, prs, f"[그림 넣을 자리] {t}")
                    else:
                        place(s, prs, image, part["image"], part.get("only"))
                if part.get("image") != "full" and not part.get("only") and not ("image" in part and image is None):
                    left = [plain(b) for i, b in enumerate(bs, 1) if i not in touched and plain(b).strip()]
                    if left:
                        same.append((at, n, " / ".join(left)))

        # 차례를 맞추고 쓰지 않은 장을 지운다
        lst = prs.slides._sldIdLst
        by_part = {prs.part.related_part(e.rId): e for e in lst}
        keep_parts = [s.part for s, _ in final]
        keep_set = {id(p) for p in keep_parts}
        for p, e in by_part.items():
            lst.remove(e)
            if id(p) not in keep_set:
                prs.part.rels.pop(e.rId)
        for p in keep_parts:
            lst.append(by_part[p])
        dead = 0
        for s, _ in final:
            live = used_rids(s._element)
            for rid, rel in list(s.part.rels.items()):
                if rel.is_external or rel.reltype.endswith(("/slideLayout", "/notesSlide")):
                    continue
                if rel.reltype.endswith("/slide") and id(rel.target_part) not in keep_set:
                    drop_links(s, rid)
                    s.part.rels.pop(rid)
                    dead += 1
                elif rid not in live:
                    s.part.rels.pop(rid)
        root = prs.part._element
        for e in root.findall(qn("p:custShowLst")):
            root.remove(e)
        for box in list(root.iter(P14 + "sectionLst")):
            for e in list(box):
                box.remove(e)
            last, holder = object(), None
            for s, name in final:
                if name != last:
                    sec = etree.SubElement(box, P14 + "section")
                    sec.set("name", name or "예배")
                    sec.set("id", "{" + str(uuid.uuid4()).upper() + "}")
                    holder, last = etree.SubElement(sec, P14 + "sldIdLst"), name
                etree.SubElement(holder, P14 + "sldId").set("id", by_part[s.part].get("id"))
        pkg = prs.part.package
        for rid, rel in list(pkg._rels.items()):  # 지난주 첫 장이 그려진 작은 그림
            if rel.reltype.endswith("/thumbnail"):
                pkg._rels.pop(rid)
        prs.part.rename_slide_parts([e.rId for e in lst])  # 장 파일 이름을 차례대로 다시 붙인다
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        prs.save(str(out_path))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"만들었다: {out_path} ({len(final)}장)")
    print(f"\n[확인 필요] {len(ask)}곳")
    for at, t in ask:
        print(f"  {at}번 장: {t}")
    print("\n[양식 그대로인 글] 지난 내용이 아닌지 본다. !는 날짜나 장절처럼 보이는 것")
    for at, n, t in same:
        if t:
            print(f"  {'!' if DATED.search(t) else ' '} {at}번 장(양식 {n}번): {' '.join(t.split())[:90]}")
    rest = [n for n in range(1, len(src) + 1) if n not in used]
    if rest:
        spans = []
        for n in rest:
            if spans and spans[-1][1] == n - 1:
                spans[-1][1] = n
            else:
                spans.append([n, n])
        print("\n[쓰지 않은 양식 장] " + ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in spans))
    if dead:
        print(f"\n없어진 장으로 가는 단추 {dead}개의 연결을 풀었다")
    if notes_dropped:
        print(f"내용을 바꾼 장의 지난 발표자 노트 {notes_dropped}개를 뺐다")
    return final


if __name__ == "__main__":
    for o in (sys.stdout, sys.stderr):  # 윈도우의 창은 한글 코드(cp949)라 일부 글자에서 멈춘다
        o.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    build(*sys.argv[1:])
