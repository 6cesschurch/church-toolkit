"""도구함을 쓸 폴더에 놓는다. 파이썬만 있으면 된다(더 깔 것이 없다).

    python3 tools/install.py 쓸폴더

- 쓸 폴더의 .claude/skills(클로드)와 .agents/skills(Codex, Antigravity)에 스킬을, 맨 위에 안내 글 셋을, 예시/에 지어낸 교회의 보기를 놓는다.
- 다시 돌리면 새 판으로 바뀐다. 도구함의 스킬 폴더만 갈아 끼우고, 우리교회/와 만든 파일과 다른 스킬은 건드리지 않는다.
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOMES = (".claude", ".agents")
NOTES = ("README.md", "AGENTS.md", "CLAUDE.md", "LICENSE")
SKIP = {".DS_Store"}


def skills():
    return sorted(d.name for d in (ROOT / "skills").iterdir() if (d / "SKILL.md").is_file())


def layout():
    """(원본 파일, 쓸 폴더 안의 자리)들. 글꼴은 처음 쓸 때 받으므로 뺀다."""
    for n in NOTES:
        yield ROOT / n, n
    for f in sorted((ROOT / "skills").rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts and ".pytest_cache" not in f.parts and f.name not in SKIP and f.suffix not in (".otf", ".ttf"):
            for home in HOMES:
                yield f, f"{home}/skills/{f.relative_to(ROOT / 'skills').as_posix()}"
    for f in sorted((ROOT / "examples").rglob("*")):
        if f.is_file() and f.name not in SKIP:
            yield f, f"예시/{f.relative_to(ROOT / 'examples').as_posix()}"


def install(to: Path) -> int:
    to = to.expanduser().resolve()
    if to == ROOT or ROOT in to.parents:
        raise SystemExit("도구함을 받아 둔 폴더 안에는 놓지 않는다. 쓸 폴더를 따로 정한다.")
    to.mkdir(parents=True, exist_ok=True)
    # 옛 판의 파일이 남지 않게 도구함의 스킬 폴더만 비운다. 내려받아 둔 글꼴은 남긴다.
    for home in HOMES:
        for name in skills():
            old = to / home / "skills" / name
            if old.is_dir():
                for f in sorted(old.rglob("*"), reverse=True):
                    if f.is_file() and f.suffix not in (".otf", ".ttf"):
                        f.unlink()
                    elif f.is_dir() and not any(f.iterdir()):
                        f.rmdir()
    n = 0
    for src, rel in layout():
        dst = to / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        n += 1
    return n


def main():
    if len(sys.argv) != 2:
        raise SystemExit("쓰는 법: python3 tools/install.py 쓸폴더")
    to = Path(sys.argv[1])
    n = install(to)
    print(f"도구함을 놓았다: {to.expanduser().resolve()} ({n}개 파일, 스킬 {', '.join(skills())})")
    print("이 폴더를 연 대화에서 '처음 설정 해 줘'라고 말하면 된다. 우리교회/ 폴더가 이미 있으면 설정은 그대로다.")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
