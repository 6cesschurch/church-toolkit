"""나눠 줄 압축파일을 만든다. 폴더를 열기만 하면 세 회사의 도구가 스킬을 찾는다.

.claude/skills는 클로드, .agents/skills는 Codex와 Antigravity가 본다. 윈도우에서도 풀리도록 바로가기 대신 복사한다.
놓이는 모양은 tools/install.py와 같다(layout 한 곳에서 정한다).
"""
import zipfile
from pathlib import Path

from install import ROOT, layout

TOP = "사역자-도구함"


def main():
    out = ROOT / "dist" / f"{TOP}.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for src, rel in layout():
            z.write(src, f"{TOP}/{rel}")
    print(out, len(zipfile.ZipFile(out).namelist()), "개")


if __name__ == "__main__":
    main()
