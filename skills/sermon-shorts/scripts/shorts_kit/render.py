"""ffmpeg로 구간을 잘라 9:16 세로 영상으로 만들고 자막을 입힌다."""

from __future__ import annotations

import platform
import shutil
import statistics
import subprocess
from pathlib import Path

from dataclasses import replace

from . import ff
from .fonts import FONT_DIR, manifest, missing
from .look import BOXES, DEFAULT_LOOK, Look
from .models import Clip, Transcript
from .subtitles import H, W, build_ass, group_words

DEFAULT_FONT = {
    "Darwin": "Apple SD Gothic Neo",
    "Windows": "Malgun Gothic",  # 맑은 고딕
}.get(platform.system(), "Noto Sans CJK KR")


def find_speaker(src: Path, start: float, end: float, samples: int = 24) -> tuple[float, float] | None:
    """구간에서 프레임을 뽑아 얼굴 가운데(가로, 세로 0~1)를 찾는다. 못 찾으면 None."""
    try:
        import cv2
    except ImportError:
        return None

    # 얼굴을 못 찾는다고 영상이 안 나오면 안 된다. 찾는 길이 없으면 가운데로 자른다.
    if not hasattr(cv2, "CascadeClassifier"):
        return None
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    cap = cv2.VideoCapture(str(src))
    xs: list[float] = []
    ys: list[float] = []
    try:
        for i in range(samples):
            t = start + (end - start) * (i + 0.5) / samples
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
            ok, frame = cap.read()
            if not ok:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6, minSize=(40, 40))
            if len(faces):
                # 가장 큰 얼굴 = 설교자라고 가정
                x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
                xs.append((x + w / 2) / frame.shape[1])
                ys.append((y + h / 2) / frame.shape[0])
    finally:
        cap.release()
    if len(xs) < max(3, samples // 4):
        return None
    return statistics.median(xs), statistics.median(ys)


def pick_accent(src: Path, start: float, end: float, samples: int = 6) -> str | None:
    """구간의 화면에서 가장 많이 보이는 진한 색의 빛깔을 골라, 글자로 읽히는 어두운 색으로 돌려준다.

    이름표의 강조색을 무대 색과 맞추는 데 쓴다. 진한 색이 거의 없는 화면이면 None.
    """
    try:
        import cv2
    except ImportError:
        return None
    cap = cv2.VideoCapture(str(src))
    bins = [0.0] * 18
    seen = total = 0
    try:
        for i in range(samples):
            cap.set(cv2.CAP_PROP_POS_MSEC, (start + (end - start) * (i + 0.5) / samples) * 1000)
            ok, frame = cap.read()
            if not ok:
                continue
            small = cv2.resize(frame, (160, 90), interpolation=cv2.INTER_AREA)
            hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV).reshape(-1, 3)
            total += len(hsv)
            for h, sat, val in hsv[(hsv[:, 1] > 110) & (hsv[:, 2] > 70)]:
                bins[int(h) // 10 % 18] += float(sat)
                seen += 1
    finally:
        cap.release()
    if not total or seen < total * 0.03:
        return None
    hue = max(range(18), key=lambda k: bins[k]) * 10 + 5
    import numpy as np

    b, g, r = cv2.cvtColor(np.uint8([[[hue, 184, 158]]]), cv2.COLOR_HSV2BGR)[0][0]
    return f"#{int(r):02X}{int(g):02X}{int(b):02X}"


def find_speaker_x(src: Path, start: float, end: float, width: int, samples: int = 24) -> float | None:
    found = find_speaker(src, start, end, samples)
    return found[0] if found else None


def _even(v: float) -> int:
    return max(2, int(v) // 2 * 2)


def crop_rect(src_w: int, src_h: int, box_w: int, box_h: int, face: tuple[float, float] | None, zoom: float, face_at: float = 0.0, face_x: float = 0.5) -> tuple[int, int, int, int]:
    """원본에서 잘라 낼 네모. 얼굴을 찾았을 때만 당겨 찍고, 얼굴이 위에서 3분의 1쯤에 오게 한다."""
    z = max(1.0, zoom) if face else 1.0
    ch = src_h / z
    cw = ch * box_w / box_h
    if cw > src_w:
        cw, ch = src_w, src_w * box_h / box_w
    cw, ch = _even(cw), _even(ch)
    cx, cy = face or (0.5, 0.5)
    at = face_at or (0.36 if box_h > box_w else 0.42)
    x = max(0, min(src_w - cw, round(cx * src_w - face_x * cw)))
    y = max(0, min(src_h - ch, round(cy * src_h - at * ch))) if z > 1.0 else max(0, (src_h - ch) // 2)
    return cw, ch, x, y


def _motion(look: Look, duration: float, beats: list[tuple[float, float]], w: int, h: int) -> str:
    """천천히 다가가기와 훅 당기기. 프레임마다 크기를 다시 셈하고 가운데를 잘라 낸다."""
    terms = []
    if look.push > 0 and duration > 0:
        terms.append(f"{look.push:g}*t/{duration:.3f}")
    if look.beat > 0 and beats:
        terms.append(f"{look.beat:g}*(" + "+".join(f"between(t,{a:.2f},{b:.2f})" for a, b in beats[:16]) + ")")
    if not terms:
        return ""
    f = "(1+" + "+".join(terms) + ")"
    return f",scale=w='2*trunc({w}*{f}/2)':h='2*trunc({h}*{f}/2)':eval=frame:flags=bicubic,crop={w}:{h}"


def _finish(look: Look) -> str:
    out = ""
    if (look.saturation, look.contrast, look.brightness) != (1.0, 1.0, 0.0):
        out += f",eq=saturation={look.saturation:g}:contrast={look.contrast:g}:brightness={look.brightness:g}"
    if look.shade > 0:
        # 아래 절반에 옅은 검정을 열 겹 겹쳐 아래로 갈수록 어둡게 한다.
        steps, top = 10, H * 0.48
        a = min(1.0, look.shade) * 0.09
        for i in range(steps):
            y = int(top + (H - top) * i / steps)
            if look.shade_at == "top":
                out += f",drawbox=x=0:y=0:w={W}:h={H - y}:color=black@{a:.3f}:t=fill"
            else:
                out += f",drawbox=x=0:y={y}:w={W}:h={H - y}:color=black@{a:.3f}:t=fill"
    if look.vignette > 0:
        out += f",vignette=angle={0.2 + 0.5 * min(1.0, look.vignette):.2f}"
    if look.grain > 0:
        out += f",noise=alls={min(20, look.grain)}:allf=t"
    return out


def _video_filter(
    layout: str, src_w: int, src_h: int, center_x: float, panel: str = "#101418", *,
    look: Look | None = None, face: tuple[float, float] | None = None, duration: float = 0.0,
    beats: list[tuple[float, float]] | None = None, mask_in: str = "",
) -> str:
    look = look or DEFAULT_LOOK
    if layout == "blur":
        # 원본 가로 화면을 가운데 두고, 위아래는 같은 영상을 흐리게 채운다
        return (
            f"[0:v]split[a][b];"
            f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:3,eq=brightness=-0.08[bg];"
            f"[b]scale={W}:-2:flags=lanczos[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[v0]"
        )
    if layout not in BOXES:
        raise ValueError(f"알 수 없는 레이아웃: {layout}")
    bx, by, bw, bh = BOXES[layout]
    cw, ch, x, y = crop_rect(src_w, src_h, bw, bh, face or ((center_x, 0.5) if center_x != 0.5 else None), look.zoom, look.face_at, look.face_x if face else 0.5)
    if not face:
        x = max(0, min(src_w - cw, round(center_x * src_w - cw / 2)))
    fg = f"crop={cw}:{ch}:{x}:{y},scale={bw}:{bh}:flags=lanczos{_motion(look, duration, beats or [], bw, bh)}"
    if (bw, bh) == (W, H):
        return f"[0:v]{fg},setsar=1[v0]"
    if look.backdrop == "blur":
        # 바탕은 같은 영상을 작게 줄여 흐리고 어둡게 한 것. 무대 색과 저절로 맞는다.
        fw, fh, _, fy = crop_rect(src_w, src_h, W, H, None, 1.0)
        fx = max(0, min(src_w - fw, round((face[0] if face else center_x) * src_w - fw / 2)))
        dim = max(0.1, min(1.0, look.backdrop_dim))
        head = (
            f"[0:v]split[s0][s1];[s0]crop={fw}:{fh}:{fx}:{fy},scale=136:240,gblur=sigma=7,scale={W}:{H}:flags=bicubic,"
            f"eq=saturation=1.12,colorchannelmixer=rr={dim:g}:gg={dim:g}:bb={dim:g}[bg];[s1]{fg}[fg];"
        )
    else:
        head = f"color=c=0x{panel.lstrip('#')[:6]}:s={W}x{H}:r=30[bg];[0:v]{fg}[fg];"
    if mask_in:
        return head + f"[{mask_in}]format=gray[mk];[fg][mk]alphamerge[fga];[bg][fga]overlay={bx}:{by}:shortest=1,setsar=1[v0]"
    return head + f"[bg][fg]overlay={bx}:{by}:shortest=1,setsar=1[v0]"


def _beats(groups: list, clip_start: float) -> list[tuple[float, float]]:
    """두 묶음 걸러 두 묶음씩 당겨 찍는 때."""
    out = []
    for i in range(2, len(groups), 4):
        last = groups[min(i + 1, len(groups) - 1)]
        out.append((groups[i][0].start - clip_start, last[-1].end - clip_start))
    return out


# 쇼츠 권장 음량(-14 LUFS)으로 맞춘다
LOUD = "loudnorm=I=-14:TP=-1.5:LRA=11"


def has_audio(src: Path) -> bool:
    return ff.info(Path(src))["audio"]


def _esc(path: Path) -> str:
    """필터 글 안에 적는 경로."""
    return str(path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'").replace(",", "\\,")


def render_clip(
    src: Path,
    clip: Clip,
    transcript: Transcript,
    out_path: Path,
    src_size: tuple[int, int],
    layout: str | None = None,
    font: str = DEFAULT_FONT,
    show_hook: bool = True,
    look: Look | None = None,
    meta=None,
) -> Path:
    from . import overlay

    look = look or DEFAULT_LOOK
    if layout and layout != look.layout:
        look = replace(look, layout=layout)
    layout = look.layout
    meta = meta or overlay.Meta()
    if "auto" in (look.hook_accent, look.sub_accent, look.wave):
        # 강조색을 그 구간의 화면에서 고른다. 못 고르면 짙은 붉은색.
        picked = pick_accent(src, clip.start, clip.end) or "#9E2B2F"
        look = replace(look, **{k: picked for k in ("hook_accent", "sub_accent", "wave") if getattr(look, k) == "auto"})

    out_path = out_path.resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ass_path = out_path.with_suffix(".ass")
    words = transcript.words_in(clip.start, clip.end)
    ass_path.write_text(build_ass(clip, words, font, show_hook, look), encoding="utf-8")

    # 얹을 그림: 영상 네모의 가림판, 재생 중 내내 얹는 것, 처음에만 띄우는 표지
    inputs: list[str] = []

    def add(img, tag: str) -> str:
        path = out_path.with_suffix(f".{tag}.png")
        img.save(path)
        inputs.extend(["-loop", "1", "-framerate", "30", "-t", f"{clip.duration:.3f}", "-i", path.name])
        return f"{len(inputs) // 8}:v"

    hook = clip.hook if show_hook else ""
    box_mask = overlay.mask(look)
    mask_in = add(box_mask, "mask") if box_mask else ""
    play = overlay.play_art(look, hook, meta, show_hook)
    cover = overlay.cover_art(look, hook, meta)
    until = min(look.cover_sec, clip.duration) if cover else 0.0

    src_w, src_h = src_size
    face = find_speaker(src, clip.start, clip.end) if layout in BOXES else None
    beats = _beats(group_words(words, max_chars=look.sub_chars), clip.start) if look.beat > 0 else []
    vf = (
        _video_filter(layout, src_w, src_h, face[0] if face else 0.5, look.panel, look=look, face=face, duration=clip.duration, beats=beats, mask_in=mask_in)
        + f";[v0]format=yuv420p{_finish(look)}[v1]"
    )
    cur = "v1"
    if play:
        fade = f",fade=t=in:st={max(0.0, until - 0.3):.2f}:d=0.3:alpha=1" if cover else ""
        vf += f";[{add(play, 'play')}]format=rgba{fade}[pa];[{cur}][pa]overlay=0:0:format=auto[v2]"
        cur = "v2"
    # 받아 둔 글꼴이 있으면 그 폴더에서 찾게 한다. 없으면 그 컴퓨터의 글꼴로 나온다.
    fonts = f":fontsdir={_esc(FONT_DIR)}" if len(missing()) < len(manifest()) else ""
    vf += f";[{cur}]ass={ass_path.name}{fonts}[v3]"
    cur = "v3"
    if cover:
        vf += f";[{add(cover, 'cover')}]format=rgba,fade=t=out:st={max(0.0, until - 0.3):.2f}:d=0.3:alpha=1[ca];[{cur}][ca]overlay=0:0:format=auto[v4]"
        cur = "v4"
    audio = ["-map", "0:a:0?", "-af", LOUD]
    if look.wave and has_audio(src):
        # 소리에 맞춰 움직이는 막대. 검은 바탕을 빼고 얹는다. 음량 맞추기가 소리의 형식을 바꾸면
        # 막대가 그려지지 않아서 막대 쪽 형식을 따로 고정한다.
        vf += (
            f";[0:a]asplit[a0][a1];[a0]{LOUD}[a];[a1]aresample=16000,aformat=sample_fmts=s16:channel_layouts=mono,dynaudnorm=f=150:g=5,volume=4,showwaves=s=26x48:mode=cline:scale=sqrt:rate=30:colors=0x{look.wave.lstrip('#')[:6]},"
            # 작게 그려 크게 늘리면 굵은 막대가 되고, 검은 줄을 그어 막대 사이를 띄운다.
            f"scale=416:96:flags=neighbor,drawgrid=w=16:h=96:t=6:c=black,format=rgba,colorkey=0x000000:0.12:0.0[wv];"
            f"[{cur}][wv]overlay={(W - 416) // 2}:1640:shortest=1[v5]"
        )
        cur, audio = "v5", ["-map", "[a]"]
    vf += f";[{cur}]format=yuv420p[v]"
    cmd = [
        ff.exe(), "-hide_banner", "-loglevel", "error", "-y",
        "-ss", f"{clip.start:.3f}", "-t", f"{clip.duration:.3f}", "-i", str(Path(src).resolve()),
        *inputs,
        "-filter_complex", vf,
        "-map", "[v]", *audio,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30",
        # 필름 알갱이 같은 모양은 그대로 두면 파일이 수백 MB가 된다. 쇼츠에 넉넉한 만큼에서 막는다.
        "-maxrate", "10M", "-bufsize", "20M",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart",
        str(out_path),
    ]
    # ass 필터 경로 이스케이프 문제를 피하려고 자막 파일이 있는 폴더에서 실행
    subprocess.run(cmd, check=True, cwd=ass_path.parent)
    return out_path
