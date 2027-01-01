#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10,<3.14"
# dependencies = [
#   "faster-whisper>=1.1",
#   "mlx-whisper; sys_platform == 'darwin' and platform_machine == 'arm64'",
#   "opencv-python-headless>=4.9,<5",
#   "pillow>=11",
#   "imageio-ffmpeg>=0.5",
#   "numpy",
#   "certifi",
# ]
# ///
"""설교 영상에서 세로 쇼츠를 만든다. 교회가 가진 원본 영상 파일만 받는다(링크는 받지 않는다).

    shorts.py transcribe 영상.mp4 작업폴더      # 받아쓰기. 받아쓰기.txt를 읽고 parts.json과 clips.json을 쓴다
    shorts.py check 작업폴더                    # 구간을 단어 경계에 맞추고, 설교 밖이거나 길이가 안 맞는 것을 알린다
    shorts.py samples 작업폴더                  # 이 영상으로 모양마다 견본 한 장씩, 그리고 모음.jpg
    shorts.py render 작업폴더 --look label --church 우리교회 --kind "주일 설교" --date 2000-07-09 --passage "시편 23편"
    shorts.py fonts                             # 자막과 제목 글꼴 받기 (처음 한 번)

parts.json과 clips.json의 모양은 SKILL.md에 있다.
"""
import argparse
import dataclasses
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shorts_kit import ff  # noqa: E402
from shorts_kit.models import Transcript, load_clips, load_parts, save_clips, save_parts  # noqa: E402
from shorts_kit.parts import KINDS, in_sermon, normalize_parts, sermon_ranges, snap  # noqa: E402

MIN_SEC, MAX_SEC = 20, 90


def fail(msg):
    raise SystemExit("멈춤: " + msg)


def clock(t):
    m, s = divmod(int(t), 60)
    return f"{m}:{s:02d}"


def state(d):
    p = d / "state.json"
    if not p.exists():
        fail(f"{d}에 state.json이 없다. 먼저 transcribe를 한다")
    return json.loads(p.read_text("utf-8"))


def audio_array(src):
    """소리를 16kHz 한 줄로 뽑는다. 받아쓰기 부품이 ffmpeg를 따로 찾지 않게 직접 넘긴다."""
    import numpy as np
    raw = subprocess.run([ff.exe(), "-hide_banner", "-loglevel", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000",
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0


def cmd_transcribe(a):
    from shorts_kit import transcribe as T
    if "://" in a.source:
        fail("링크는 받지 않는다. 교회가 가진 원본 영상 파일을 쓴다")
    src = Path(a.source).expanduser().resolve()
    if not src.exists():
        fail(f"영상 파일이 없다: {src}")
    d = Path(a.dir).resolve()
    d.mkdir(parents=True, exist_ok=True)
    info = ff.info(src)
    if not info["audio"]:
        fail("영상에 소리가 없다")
    (d / "state.json").write_text(json.dumps({"source": str(src), **info}, ensure_ascii=False, indent=2), "utf-8")
    out = d / "transcript.json"
    if out.exists() and not a.fresh:
        print("받아쓰기가 이미 있다. 다시 하려면 --fresh")
        tr = Transcript.load(out)
    else:
        print(f"받아쓰기를 시작한다. 영상 {clock(info['duration'])}. 처음에는 받아쓰기 모델(1.5GB쯤)을 받느라 더 걸린다", flush=True)
        backend = T._pick_backend("auto")
        tr = T.transcribe(audio_array(src) if backend == "mlx" else src, backend=backend)
        tr.duration = tr.duration or info["duration"]
        tr.save(out)
    lines = [f"[{s.start:.1f}-{s.end:.1f}s | {clock(s.start)}] {s.text}" for s in tr.segments]
    (d / "받아쓰기.txt").write_text("\n".join(lines), "utf-8")
    print(f"받아쓰기 {len(lines)}줄: {d / '받아쓰기.txt'}")
    print("이것을 읽고 parts.json(예배 순서)과 clips.json(쇼츠 구간)을 쓴 뒤 check를 한다")


def checked(d, write=True):
    """구간을 다듬고 거른다. 남은 구간과 뺀 까닭."""
    st, tr = state(d), Transcript.load(d / "transcript.json")
    for n in ("parts.json", "clips.json"):
        if not (d / n).exists():
            fail(f"{n}이 없다. 받아쓰기.txt를 읽고 쓴다")
    try:
        parts = normalize_parts(load_parts(d / "parts.json"), tr.duration or st["duration"])
    except ValueError as e:
        fail(str(e))
    ranges = sermon_ranges(parts)
    if not ranges:
        fail("parts.json에 설교(sermon) 범위가 없다. 쇼츠는 설교에서만 만든다")
    keep, dropped = [], []
    raw = []
    for c0 in load_clips(d / "clips.json"):
        # 파일에는 쓴 시각을 그대로 둔다. 맞춘 시각을 적으면 볼 때마다 여백만큼 앞뒤로 늘어난다.
        c = snap(dataclasses.replace(c0), tr)
        if not in_sermon(c, ranges):
            dropped.append((c, "설교 범위 밖이다(찬양, 기도, 광고는 쓰지 않는다)"))
        elif not MIN_SEC <= c.duration <= MAX_SEC:
            dropped.append((c, f"길이가 {c.duration:.0f}초다({MIN_SEC}~{MAX_SEC}초만)"))
        elif any(c.start < o.end and o.start < c.end for o in keep):
            dropped.append((c, "앞의 구간과 겹친다"))
        else:
            keep.append(c)
            raw.append(c0)
    if write:
        save_parts(parts, d / "parts.json")
        save_clips(raw, d / "clips.json")
    return st, tr, parts, keep, dropped


def mended(d, tr):
    """fixes.json의 고침을 얹는다. 원문은 그대로 두고 만들 때마다 얹는다."""
    from shorts_kit import captions
    p = d / "fixes.json"
    if not p.exists():
        return None
    try:
        fixes = json.loads(p.read_text("utf-8"))
        assert isinstance(fixes, list) and all(isinstance(f, dict) for f in fixes)
    except (ValueError, AssertionError):
        fail("fixes.json을 읽지 못했다. [{\"line\": 줄 번호, \"wrong\": \"...\", \"right\": \"...\", \"sure\": true}] 모양으로 쓴다")
    return captions.apply(tr, fixes)


def lines_of(tr, c):
    """구간에 드는 받아쓰기 줄. (줄 번호, 그 줄의 단어 가운데 구간에 드는 것의 글)"""
    out = []
    for n, s in enumerate(tr.segments, 1):
        if s.end < c.start or s.start > c.end:
            continue
        text = " ".join(w.text for w in s.words if w.start >= c.start + 0.1 and w.end <= c.end - 0.1)
        if text:
            out.append((n, text))
    return out


def cmd_check(a):
    d = Path(a.dir).resolve()
    st, tr, parts, keep, dropped = checked(d)
    raw = {n: t for c in keep for n, t in lines_of(tr, c)}
    results = mended(d, tr)
    print("예배 순서:")
    for p in parts:
        print(f"  {clock(p.start)}~{clock(p.end)} {KINDS[p.kind]}" + (f" ({p.note})" if p.note else ""))
    print(f"\n남은 구간 {len(keep)}개:")
    for i, c in enumerate(keep, 1):
        print(f"  {i}. {clock(c.start)}~{clock(c.end)} ({c.duration:.0f}초) {c.title}")
        for n, text in lines_of(tr, c):
            print(f"     {n}. {text}" + (f"   <- 받아 적은 글: {raw[n]}" if raw.get(n, text) != text else ""))
    if dropped:
        print(f"\n뺀 구간 {len(dropped)}개:")
        for c, why in dropped:
            print(f"  {clock(c.start)}~{clock(c.end)} {c.title}: {why}")
    if results is None:
        print("\n자막을 아직 살피지 않았다. 위의 줄을 읽고 잘못 들은 말을 fixes.json에 적는다(고칠 것이 없으면 []).")
    else:
        names = {"fixed": "고쳤다", "doubt": "바꾸지 않았다(사용자에게 묻는다)", "skipped": "버렸다"}
        print(f"\n자막의 고침 {len(results)}개:")
        for r in results:
            print(f"  {r.line}줄 {r.wrong} -> {r.right or '?'}: {names[r.state]}" + (f", {r.why}" if r.why else ""))
    if not keep:
        sys.exit(2)


def meta_of(a):
    from shorts_kit.overlay import Meta
    return Meta(church=a.church or "", kind=a.kind or "", date=a.date or "", passage=a.passage or "")


def need_fonts():
    from shorts_kit.fonts import fetch, missing
    if missing():
        print("글꼴을 받는다", flush=True)
        try:
            fetch()
        except Exception as e:  # 글꼴이 없어도 그 컴퓨터의 글꼴로 나온다
            print(f"글꼴을 받지 못했다({e}). 이 컴퓨터의 글꼴로 만든다")


def frame(mp4, t, out, size="540:960"):
    subprocess.run([ff.exe(), "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t}", "-i", str(mp4), "-frames:v", "1",
                    "-vf", f"scale={size}", "-q:v", "3", str(out)], check=True)


def cmd_samples(a):
    from PIL import Image, ImageDraw, ImageFont
    from shorts_kit.fonts import font_path
    from shorts_kit.look import LOOK_DRAFTS
    from shorts_kit.render import render_clip
    d = Path(a.dir).resolve()
    st, tr, _, keep, _ = checked(d, write=False)
    if not keep:
        fail("쓸 구간이 없다. check를 먼저 본다")
    mended(d, tr)
    need_fonts()
    first = keep[0]
    clip = dataclasses.replace(first, start=first.start + a.at, end=min(first.end, first.start + a.at + 6))
    dest = d / "견본"
    dest.mkdir(exist_ok=True)
    made = []
    with tempfile.TemporaryDirectory() as tmp:
        for x in LOOK_DRAFTS:
            if a.only and x["key"] not in a.only:
                continue
            mp4 = Path(tmp) / f"{x['key']}.mp4"
            render_clip(Path(st["source"]), clip, tr, mp4, (st["width"], st["height"]), look=x["look"], meta=meta_of(a))
            frame(mp4, 4.2, dest / f"{x['key']}.jpg")
            if x["look"].cover:
                frame(mp4, 1.0, dest / f"{x['key']}-표지.jpg")
            made.append(x)
            print(f"  {x['key']}: {x['name']}", flush=True)
    w, h, cols = 270, 480, 5
    rows = -(-len(made) // cols)
    sheet = Image.new("RGB", (cols * (w + 10) + 10, rows * (h + 44) + 10), "#E3E9EF")
    fp = font_path("Pretendard SemiBold")
    font = ImageFont.truetype(str(fp), 20) if fp else ImageFont.load_default(20)
    draw = ImageDraw.Draw(sheet)
    for i, x in enumerate(made):
        px, py = 10 + (i % cols) * (w + 10), 10 + (i // cols) * (h + 44)
        sheet.paste(Image.open(dest / f"{x['key']}.jpg").resize((w, h)), (px, py))
        draw.text((px + 2, py + h + 8), f"{x['name']} ({x['key']})" if fp else x['key'], fill="#18212B", font=font)
    sheet.save(dest / "모음.jpg", quality=88)
    print(f"견본: {dest / '모음.jpg'}")


def cmd_render(a):
    from shorts_kit.look import START_LOOK, draft
    from shorts_kit.render import DEFAULT_FONT, render_clip
    d = Path(a.dir).resolve()
    st, tr, _, keep, dropped = checked(d)
    for c, why in dropped:
        print(f"뺐다: {clock(c.start)}~{clock(c.end)} {c.title}: {why}")
    if not keep:
        fail("만들 구간이 없다")
    results = mended(d, tr)
    if results is None:
        print("알림: 자막을 살피지 않았다(fixes.json이 없다). 받아 적은 글 그대로 나간다")
    need_fonts()
    try:
        look = draft(a.look) if a.look else START_LOOK
    except ValueError as e:
        fail(str(e))
    lines = ["# 쇼츠 후보 (초안)\n", "올리기 전에 끝까지 보고, 설교자의 뜻과 다르게 들리지 않는지 확인한다.\n"]
    for i, c in enumerate(keep, 1):
        out = d / f"쇼츠-{i:02d}.mp4"
        print(f"[{i}/{len(keep)}] {c.title} ({c.duration:.0f}초)", flush=True)
        render_clip(Path(st["source"]), c, tr, out, (st["width"], st["height"]), font=DEFAULT_FONT,
                    show_hook=not a.no_hook, look=look, meta=meta_of(a))
        for junk in d.glob(f"쇼츠-{i:02d}.*"):
            if junk.suffix in (".ass", ".png"):
                junk.unlink()
        frame(out, min(4.2, c.duration / 2), d / f"쇼츠-{i:02d}.jpg")
        lines.append(f"## {i}. {c.title}\n- 파일: 쇼츠-{i:02d}.mp4 ({c.duration:.0f}초, 원본 {clock(c.start)}부터)\n- 위쪽 문구: {c.hook}\n"
                     f"- 고른 까닭: {c.reason}\n- 설명: {c.description}\n- 해시태그: {' '.join('#' + h for h in c.hashtags)}\n")
    if results:
        lines.append("## 자막에서 고친 말\n")
        lines += [f"- {r.wrong} → {r.right}" for r in results if r.state == "fixed"]
        doubts = [f"- {r.wrong} ({r.why})" for r in results if r.state == "doubt"]
        if doubts:
            lines += ["\n## 잘못 들은 것 같지만 그대로 둔 말 (들어 보고 확인)\n", *doubts]
        lines.append("")
    (d / "확인.md").write_text("\n".join(lines), "utf-8")
    print(f"만들었다: {d}\n쇼츠-번호.jpg로 한 장면을 보고, 확인.md를 사용자에게 알린다")


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("transcribe")
    t.add_argument("source")
    t.add_argument("dir")
    t.add_argument("--fresh", action="store_true")
    sub.add_parser("check").add_argument("dir")
    for name in ("samples", "render"):
        s = sub.add_parser(name)
        s.add_argument("dir")
        for o in ("church", "kind", "date", "passage"):
            s.add_argument(f"--{o}")
        if name == "samples":
            s.add_argument("--at", type=float, default=0.0)
            s.add_argument("--only", nargs="*", default=[])
        else:
            s.add_argument("--look")
            s.add_argument("--no-hook", action="store_true")
    sub.add_parser("fonts")
    a = p.parse_args()
    if a.cmd == "fonts":
        from shorts_kit.fonts import fetch, missing
        got = fetch()
        print(f"받은 글꼴 {len(got)}개" + (f", 아직 없는 것: {missing()}" if missing() else ""))
    else:
        {"transcribe": cmd_transcribe, "check": cmd_check, "samples": cmd_samples, "render": cmd_render}[a.cmd](a)


if __name__ == "__main__":
    for o in (sys.stdout, sys.stderr):  # 윈도우의 창은 한글 코드(cp949)라 일부 글자에서 멈춘다
        o.reconfigure(encoding="utf-8", errors="replace")
    main()
