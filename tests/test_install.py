"""쓸 폴더에 놓기: 새 폴더에 놓이는 것, 새 판으로 바꿔도 교회 설정이 남는 것."""
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = {"church-setup", "worship-ppt", "church-bulletin", "sermon-shorts"}


def run(*a):
    return subprocess.run([sys.executable, str(ROOT / "tools" / a[0]), *a[1:]], capture_output=True, text=True, encoding="utf-8")


def test_install_into_new_folder(tmp_path):
    to = tmp_path / "새 폴더"
    r = run("install.py", str(to))
    assert r.returncode == 0, r.stderr
    for home in (".claude", ".agents"):
        assert {d.name for d in (to / home / "skills").iterdir()} == SKILLS
        for s in SKILLS:
            assert (to / home / "skills" / s / "SKILL.md").is_file()
    assert (to / "CLAUDE.md").read_text(encoding="utf-8").strip() == "@AGENTS.md"
    assert (to / "AGENTS.md").is_file() and (to / "README.md").is_file() and (to / "LICENSE").is_file()
    assert not list(to.rglob("*.otf")) and not list(to.rglob("__pycache__"))
    assert not (to / "tests").exists() and not (to / ".git").exists()


def test_update_keeps_church_and_drops_old_files(tmp_path):
    to = tmp_path / "도구함"
    assert run("install.py", str(to)).returncode == 0
    (to / "우리교회").mkdir()
    (to / "우리교회" / "교회.json").write_text("{}", encoding="utf-8")
    (to / ".claude" / "skills" / "남의것").mkdir()
    (to / ".claude" / "skills" / "남의것" / "SKILL.md").write_text("x", encoding="utf-8")
    (to / ".claude" / "skills" / "worship-ppt" / "옛파일.py").write_text("x", encoding="utf-8")
    font = to / ".claude" / "skills" / "sermon-shorts" / "fonts" / "받은글꼴.otf"
    font.write_bytes(b"f")
    assert run("install.py", str(to)).returncode == 0
    assert (to / "우리교회" / "교회.json").read_text(encoding="utf-8") == "{}"
    assert (to / ".claude" / "skills" / "남의것" / "SKILL.md").is_file()
    assert not (to / ".claude" / "skills" / "worship-ppt" / "옛파일.py").exists()
    assert font.is_file()


def test_refuses_inside_the_source(tmp_path):
    r = run("install.py", str(ROOT / "dist" / "x"))
    assert r.returncode != 0 and not (ROOT / "dist" / "x").exists()


def test_zip_has_the_same_layout(tmp_path):
    to = tmp_path / "a"
    assert run("install.py", str(to)).returncode == 0
    assert run("pack.py").returncode == 0
    names = {n.split("/", 1)[1] for n in zipfile.ZipFile(ROOT / "dist" / "사역자-도구함.zip").namelist()}
    assert names == {f.relative_to(to).as_posix() for f in to.rglob("*") if f.is_file()}
