"""나눠 줄 압축파일을 만든다. 폴더를 열기만 하면 세 회사의 도구가 스킬을 찾는다.

.claude/skills는 클로드, .agents/skills는 Codex와 Antigravity가 본다. 윈도우에서도 풀리도록 바로가기 대신 복사한다.
"""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOP = "사역자-도구함"


def main():
    out = ROOT / "dist" / f"{TOP}.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n in ("README.md", "AGENTS.md", "CLAUDE.md"):
            z.write(ROOT / n, f"{TOP}/{n}")
        for f in sorted((ROOT / "skills").rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts and f.name != ".DS_Store" and f.suffix not in (".otf", ".ttf"):
                for home in (".claude", ".agents"):
                    z.write(f, f"{TOP}/{home}/skills/{f.relative_to(ROOT / 'skills')}")
        for f in sorted((ROOT / "examples").rglob("*")):
            if f.is_file() and f.name != ".DS_Store":
                z.write(f, f"{TOP}/예시/{f.relative_to(ROOT / 'examples')}")
    print(out, len(zipfile.ZipFile(out).namelist()), "개")


if __name__ == "__main__":
    main()
