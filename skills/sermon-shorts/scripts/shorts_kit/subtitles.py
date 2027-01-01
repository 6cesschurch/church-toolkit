"""단어 타임스탬프로 쇼츠용 ASS 자막을 만든다. 모양은 Look의 값에서 온다."""

from __future__ import annotations

from .look import DEFAULT_LOOK, H, W, Look, ass_color
from .models import Clip, Word

__all__ = ["W", "H", "build_ass", "chunk_words", "group_words", "fit_size", "two_lines"]


def _ts(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _escape(text: str) -> str:
    return text.replace("\\", "＼").replace("{", "(").replace("}", ")").replace("\n", " ")


def group_words(words: list[Word], max_chars: int = 14, max_gap: float = 0.6, max_len: float = 2.8) -> list[list[Word]]:
    """단어를 화면 한 번 분량으로 묶는다. 띄어쓰기 기준 글자 수, 쉼, 문장 끝에서 끊는다."""
    groups: list[list[Word]] = []
    cur: list[Word] = []

    def flush() -> None:
        if cur:
            groups.append(list(cur))
            cur.clear()

    for w in words:
        if not w.text:
            continue
        if cur:
            text_len = len(" ".join(x.text for x in cur)) + 1 + len(w.text)
            if (
                text_len > max_chars
                or w.start - cur[-1].end > max_gap
                or w.end - cur[0].start > max_len
            ):
                flush()
        cur.append(w)
        if w.text.endswith((".", "?", "!")):
            flush()
    flush()
    return groups


def chunk_words(words: list[Word], max_chars: int = 14, max_gap: float = 0.6, max_len: float = 2.8) -> list[tuple[float, float, str]]:
    return [(g[0].start, g[-1].end, " ".join(w.text for w in g)) for g in group_words(words, max_chars, max_gap, max_len)]


def fit_size(text: str, size: int, width: int) -> int:
    """글자가 화면 밖으로 나가지 않는 크기. ASS의 글자 크기는 줄 높이라서 한글 한 자의 폭은 그 0.8배쯤이다."""
    units = 0.8 * sum(1.0 if ord(ch) > 0x2E80 else 0.33 if ch == " " else 0.58 for ch in text)
    return size if units * size <= width else max(24, int(width / units))


def two_lines(text: str) -> str:
    """처음에만 크게 띄우는 제목은 가운데쯤의 빈칸에서 두 줄로 나눈다. 짧으면 그대로 둔다."""
    spaces = [i for i, ch in enumerate(text) if ch == " "]
    if len(text) < 9 or not spaces:
        return text
    cut = min(spaces, key=lambda i: abs(i - len(text) / 2))
    return text[:cut] + "\\N" + text[cut + 1 :]


def _rows(group: list[Word], per_row: int) -> list[str]:
    """단어 사이에 넣을 것: 빈칸 또는 줄바꿈. 한 줄이 per_row 글자를 넘으면 줄을 바꾼다."""
    seps, row = [], 0
    for i, w in enumerate(group):
        if i == 0:
            seps.append("")
            row = len(w.text)
        elif per_row > 0 and row + 1 + len(w.text) > per_row:
            seps.append("\\N")
            row = len(w.text)
        else:
            seps.append(" ")
            row += 1 + len(w.text)
    return seps


def _style(name: str, font: str, size: int, fg: str, edge: str, edge_w: float, shadow: float, box: str, align: int, margin_v: int, angle: float = 0, margin_l: int = 60, spacing: float = 0) -> str:
    # 상자가 있으면 BorderStyle 3: 테두리 색이 상자 색이 되고 테두리 굵기가 안쪽 여백이 된다.
    border, outline = (3, ass_color(box)) if box else (1, ass_color(edge))
    return (
        f"Style: {name},{font},{size},{ass_color(fg)},{ass_color(fg)},{outline},&H64000000,-1,0,0,0,100,100,{spacing:g},{angle:g},"
        f"{border},{edge_w:g},{shadow:g},{align},{margin_l},60,{margin_v},1"
    )


def _c(color: str) -> str:
    """글 안에서 색을 바꾸는 표시에 쓰는 값 (&HBBGGRR&)."""
    return "&H" + ass_color(color)[4:] + "&"


def _shape(color: str, path: str, tags: str = "") -> str:
    return f"{{\\an7\\pos(0,0)\\bord0\\shad0\\c{_c(color)}{tags}\\p1}}{path}{{\\p0}}"


def _two_tone(text: str, accent: str) -> str:
    """두 줄 제목의 둘째 줄에만 색을 입힌다."""
    if not accent or accent == "auto" or "\\N" not in text:
        return text
    first, rest = text.split("\\N", 1)
    return f"{first}\\N{{\\c{_c(accent)}}}{rest}"


def build_ass(clip: Clip, words: list[Word], font: str, show_hook: bool = True, look: Look | None = None) -> str:
    look = look or DEFAULT_LOOK
    sub_font = look.font or font
    hook_font = look.hook_font or sub_font
    hook_box = look.hook_bg if look.hook_mode == "band" else ""
    hook_text = _escape(clip.hook or "")
    if look.hook_mode in ("intro", "label"):
        hook_text = two_lines(hook_text)
    hook_size = min(fit_size(part, look.hook_size, W - (340 if look.hook_mode == "label" else 200)) for part in hook_text.split("\\N"))
    top = look.sub_at == "top"
    left = look.sub_align == "left"
    chip = look.sub_mode == "chip"
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{_style("Sub", sub_font, look.sub_size, look.sub_fg, look.sub_edge, look.sub_edge_w, look.sub_shadow, look.sub_box, (7 if left else 8) if top else (1 if left else 2), look.sub_y, look.sub_angle, 84 if left else 60, look.sub_spacing)}
{_style("Chip", sub_font, look.sub_size, look.sub_fg, "#000000", max(8, look.sub_size * 0.12), 0, look.sub_accent, (7 if left else 8) if top else (1 if left else 2), look.sub_y, 0, 84 if left else 60)}
{_style("Hook", hook_font, hook_size, look.hook_fg, "#000000", 18 if hook_box else look.hook_edge_w, 0 if hook_box or not look.hook_edge_w else 2, hook_box, 7 if look.hook_mode == "tag" else 8, look.hook_y, look.hook_angle, 96)}
Style: Shape,{sub_font},20,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events: list[str] = []
    whole = f"{_ts(0)},{_ts(clip.duration)}"
    if look.bar:
        y = 0 if look.bar_at == "top" else H - 12
        grow = f"\\fscx0\\t(0,{int(clip.duration * 1000)},\\fscx100)"
        events.append(f"Dialogue: 3,{whole},Shape,,0,0,0,,{_shape(look.bar, f'm 0 {y} l {W} {y} {W} {y + 12} 0 {y + 12}', grow)}")
    if show_hook and hook_text and look.hook_mode in ("band", "plain", "intro", "tag", "label"):  # 나머지는 그림으로 얹는다
        if look.hook_mode == "intro":
            events.append(f"Dialogue: 2,{_ts(0)},{_ts(min(2.6, clip.duration))},Hook,,0,0,0,,{{\\an5\\fad(0,250)}}{_two_tone(hook_text, look.hook_accent)}")
        elif look.hook_mode == "label":
            n = hook_text.count("\\N") + 1
            x1, x2, y1, r = 120, W - 120, look.hook_y, 36
            y2 = y1 + round(n * hook_size * 1.22) + 96
            k = round(r * 0.45)
            path = (
                f"m {x1 + r} {y1} l {x2 - r} {y1} b {x2 - k} {y1} {x2} {y1 + k} {x2} {y1 + r} l {x2} {y2 - r} "
                f"b {x2} {y2 - k} {x2 - k} {y2} {x2 - r} {y2} l {x1 + r} {y2} b {x1 + k} {y2} {x1} {y2 - k} {x1} {y2 - r} "
                f"l {x1} {y1 + r} b {x1} {y1 + k} {x1 + k} {y1} {x1 + r} {y1}"
            )
            events.append(f"Dialogue: 1,{whole},Shape,,0,0,0,,{_shape(look.hook_bg or '#FFFFFF', path)}")
            events.append(f"Dialogue: 2,{whole},Hook,,0,0,0,,{{\\an7\\pos({x1 + 50},{y1 + 46})}}{hook_text}")
        elif look.hook_mode == "tag":
            y, h = look.hook_y, hook_size
            events.append(f"Dialogue: 2,{whole},Shape,,0,0,0,,{_shape(look.hook_bg or look.hook_fg, f'm 70 {y + 4} l 78 {y + 4} 78 {y + h} 70 {y + h}')}")
            events.append(f"Dialogue: 2,{whole},Hook,,0,0,0,,{hook_text}")
        else:
            events.append(f"Dialogue: 2,{whole},Hook,,0,0,0,,{hook_text}")

    groups = group_words(words, max_chars=look.sub_chars)
    fg, accent, chip_fg = _c(look.sub_fg), _c(look.sub_accent), _c(look.sub_chip_fg)
    width = W - (170 if left else 140)
    # 표지가 떠 있는 동안에는 자막을 쉰다.
    wait = look.cover_sec if look.cover and show_hook and hook_text else 0.0
    glow = ""
    if look.sub_glow > 0:
        a = f"&H{round(255 * (1 - 0.85 * min(1.0, look.sub_glow))):02X}&"
        glow = f"{{\\c&H000000&\\3c&H000000&\\1a{a}\\3a{a}\\bord{max(3, look.sub_size // 14)}\\blur{max(6, look.sub_size // 7)}\\shad0}}"
    for i, g in enumerate(groups):
        start = max(g[0].start - clip.start, wait)
        e = g[-1].end - clip.start
        if e <= start:
            continue
        # 다음 것이 나오기 직전까지 띄워서 깜빡임을 줄인다 (최대 0.5초 연장)
        nxt = groups[i + 1][0].start - clip.start if i + 1 < len(groups) else clip.duration
        end = max(min(max(e, start + 0.4), nxt, e + 0.5), start + 0.3)
        seps = _rows(g, look.sub_rows)
        rows = "".join(s + w.text for s, w in zip(seps, g)).split("\\N")
        size = min(fit_size(r, look.sub_size, width) for r in rows)
        pre = f"{{\\fs{size}}}" if size != look.sub_size else ""

        def line(render) -> str:
            return pre + "".join(s + render(k, w) for k, (s, w) in enumerate(zip(seps, g)))

        if glow and not chip:
            events.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Sub,,0,0,0,,{pre}{glow}" + "".join(s + _escape(w.text) for s, w in zip(seps, g)))
        if look.sub_mode == "pop":
            pre += "{\\fscx86\\fscy86\\t(0,90,\\fscx100\\fscy100)}"
        if look.sub_mode in ("word", "chip", "build", "pop") and not (look.sub_mode == "pop" and len(g) == 1):
            for k, w in enumerate(g):
                a = start if k == 0 else max(start, w.start - clip.start)
                b = end if k == len(g) - 1 else max(start, g[k + 1].start - clip.start)
                if b <= a:
                    continue
                when = f"{_ts(a)},{_ts(b)}"
                if chip:
                    # 아래 층: 글자는 감추고 말하는 단어의 상자만 보인다. 위 층: 글자.
                    under = line(lambda j, x: ("{\\1a&HFF&\\3a&H00&\\4a&HFF&}" if j == k else "{\\alpha&HFF&}") + _escape(x.text))
                    over = line(lambda j, x: (f"{{\\c{chip_fg}\\bord0\\shad0}}" if j == k else f"{{\\c{fg}\\r}}" + (pre or "")) + _escape(x.text) + ("{\\r}" + pre if j == k else ""))
                    events.append(f"Dialogue: 0,{when},Chip,,0,0,0,,{under}")
                    events.append(f"Dialogue: 1,{when},Sub,,0,0,0,,{over}")
                elif look.sub_mode == "build":
                    # 말한 데까지만 보이고, 아직 말하지 않은 단어는 자리만 차지한다.
                    events.append(
                        f"Dialogue: 1,{when},Sub,,0,0,0,,"
                        + line(lambda j, x: (f"{{\\alpha&H00&\\c{accent}}}" if j == k else f"{{\\alpha&H00&\\c{fg}}}" if j < k else "{\\alpha&HFF&}") + _escape(x.text))
                    )
                else:
                    events.append(
                        f"Dialogue: 1,{when},Sub,,0,0,0,,"
                        + line(lambda j, x: (f"{{\\c{accent}}}" if j == k else f"{{\\c{fg}}}") + _escape(x.text))
                    )
            continue
        events.append(f"Dialogue: {1 if glow else 0},{_ts(start)},{_ts(end)},Sub,,0,0,0,,{line(lambda j, x: _escape(x.text))}")
    return header + "\n".join(events) + "\n"
