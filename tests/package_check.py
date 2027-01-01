"""PPT, 워드, 한글 파일 속이 온전한지: 끊긴 연결, 겹친 이름, 목록에 없는 장."""
import posixpath
import re
import sys
import zipfile

from lxml import etree

R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def check(path):
    bad = []
    z = zipfile.ZipFile(path)
    names = z.namelist()
    if len(names) != len(set(names)):
        bad.append("겹친 파일 이름")
    for n in names:
        if n.endswith((".xml", ".rels", ".hpf")):
            etree.fromstring(z.read(n))
    for n in names:
        if not n.endswith(".rels"):
            continue
        base = posixpath.dirname(posixpath.dirname(n))
        ids = set()
        for r in etree.fromstring(z.read(n)):
            ids.add(r.get("Id"))
            if r.get("TargetMode") == "External":
                continue
            t = r.get("Target")
            t = t[1:] if t.startswith("/") else posixpath.normpath(posixpath.join(base, t))
            if t not in names:
                bad.append(f"{n}: 없는 파일 {t}")
        owner = posixpath.join(base, posixpath.basename(n)[:-5])
        if owner in names:
            for e in etree.fromstring(z.read(owner)).iter():
                for k, v in e.attrib.items():
                    if k.startswith(R) and v and v not in ids:
                        bad.append(f"{owner}: 없는 연결 {v}")
    if path.endswith(".pptx"):
        slides = [n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
        pres = etree.fromstring(z.read("ppt/presentation.xml"))
        P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
        P14 = "{http://schemas.microsoft.com/office/powerpoint/2010/main}"
        ids = [e.get("id") for e in pres.iter(P + "sldId")]
        sec = [e.get("id") for e in pres.iter(P14 + "sldId")]
        if len(slides) != len(ids):
            bad.append(f"파일 속 {len(slides)}장, 목록 {len(ids)}장")
        if sec and sec != ids:
            bad.append("구역과 장의 차례가 다르다")
    return bad


if __name__ == "__main__":
    b = check(sys.argv[1])
    print("\n".join(b) or "온전하다")
    sys.exit(bool(b))
