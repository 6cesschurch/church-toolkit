"""표지, 이름표, 알약, 옅은 막을 그림으로 그린다. 굽는 쪽은 이 그림을 영상 위에 얹기만 한다.

자막은 여기서 그리지 않는다(자막은 ASS). 글자 크기는 화면 1080x1920에서의 픽셀이다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from .fonts import font_path
from .look import BOXES, CARD_RADIUS, H, W, Look

FALLBACK = "Pretendard ExtraBold"
META = "Pretendard SemiBold"
# 표지에만 깔리는 막. 제목이 놓이는 쪽을 더 어둡게 한다.
COVER_VEIL = {
    "center": "0:.18 .22:0 .46:0 .86:.82 1:.92",
    "left": "0:.1 .2:0 .44:0 .9:.9 1:.94",
}


@dataclass(frozen=True)
class Meta:
    """제목 곁에 적는 작은 줄. 빈 것은 그리지 않는다."""

    church: str = ""
    kind: str = ""  # "주일 설교"
    date: str = ""  # "2026-12-27"
    passage: str = ""  # "로마서 8장"


def read_meta(raw: dict | None) -> Meta:
    raw = raw or {}
    return Meta(**{k: str(raw[k]).strip()[:40] for k in ("church", "kind", "date", "passage") if raw.get(k)})


def _date(text: str, long: bool = False) -> str:
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", text.strip())
    if not m:
        return text.strip()
    y, mo, d = (int(x) for x in m.groups())
    return f"{y}년 {mo}월 {d}일" if long else f"{y}.{mo:02d}.{d:02d}"


def _join(*parts: str) -> str:
    return " · ".join(p for p in parts if p)


def title_lines(text: str) -> list[str]:
    """제목을 가운데쯤의 빈칸에서 두 줄로 나눈다. 짧으면 한 줄."""
    text = " ".join(text.split())
    spaces = [i for i, ch in enumerate(text) if ch == " "]
    if len(text) < 9 or not spaces:
        return [text] if text else []
    cut = min(spaces, key=lambda i: abs(i - len(text) / 2))
    return [text[:cut], text[cut + 1 :]]


def _rgba(color: str, a: float = 1.0) -> tuple[int, int, int, int]:
    h = color.lstrip("#")
    own = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), round(255 * a * own)


def _mix(a: str, b: str, t: float) -> tuple[int, int, int, int]:
    x, y = _rgba(a), _rgba(b)
    return tuple(round(x[i] + (y[i] - x[i]) * t) for i in range(3)) + (255,)  # type: ignore[return-value]


@lru_cache(maxsize=64)
def _font(family: str, size: int) -> ImageFont.FreeTypeFont:
    path = font_path(family) or font_path(FALLBACK)
    if not path:
        raise RuntimeError("쇼츠 글꼴이 없습니다. `uv run python -m shorts fonts` 로 받아 주세요.")
    return ImageFont.truetype(str(path), size)


def _width(font: ImageFont.FreeTypeFont, text: str, tr: float = 0.0) -> float:
    return sum(font.getlength(ch) for ch in text) + tr * max(0, len(text) - 1)


def _fit(family: str, size: int, lines: list[str], width: float, tr_em: float = 0.0) -> ImageFont.FreeTypeFont:
    """가장 긴 줄이 폭 안에 들 때까지 줄인다."""
    while size > 28:
        f = _font(family, size)
        if max((_width(f, s, tr_em * size) for s in lines), default=0) <= width:
            return f
        size -= 4
    return _font(family, size)


def _draw(layer: Image.Image, x: float, base: float, text: str, font: ImageFont.FreeTypeFont, fill: tuple, tr: float = 0.0) -> float:
    d = ImageDraw.Draw(layer)
    if not tr:
        d.text((x, base), text, font=font, fill=fill, anchor="ls")
        return x + font.getlength(text)
    for ch in text:
        d.text((x, base), ch, font=font, fill=fill, anchor="ls")
        x += font.getlength(ch) + tr
    return x - tr


def _bases(font: ImageFont.FreeTypeFont, top: float, lh: float, n: int) -> list[float]:
    """줄마다의 글자 밑선. top은 첫 줄 상자의 위, lh는 글자 크기에 곱하는 줄 높이."""
    asc, desc = font.getmetrics()
    line = lh * font.size
    return [top + i * line + (line - (asc + desc)) / 2 + asc for i in range(n)]


def _layer() -> Image.Image:
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def _stamp(img: Image.Image, layer: Image.Image, shadow: tuple[int, int, float] | None = None) -> None:
    """글자 층을 얹는다. shadow는 (아래로 밀기, 번짐, 진하기)."""
    if shadow:
        dy, blur, strength = shadow
        a = ImageChops.offset(layer.getchannel("A"), 0, dy).filter(ImageFilter.GaussianBlur(blur / 2))
        dark = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dark.putalpha(a.point(lambda v: round(v * strength)))
        img.alpha_composite(dark)
    img.alpha_composite(layer)


def _veil(img: Image.Image, stops: str, color: str) -> None:
    """위에서 아래로 진하기가 바뀌는 막. stops는 "자리:진하기"를 빈칸으로 이은 것."""
    pts = []
    for part in stops.split():
        try:
            p, a = part.split(":")
            pts.append((float(p), max(0.0, min(1.0, float(a)))))
        except ValueError:
            continue
    if not pts:
        return
    pts.sort()

    def at(t: float) -> float:
        if t <= pts[0][0]:
            return pts[0][1]
        for (p0, a0), (p1, a1) in zip(pts, pts[1:]):
            if t <= p1:
                return a0 + (a1 - a0) * (t - p0) / (p1 - p0) if p1 > p0 else a1
        return pts[-1][1]

    col = Image.new("L", (1, H))
    col.putdata([round(255 * at(y / (H - 1))) for y in range(H)])
    layer = Image.new("RGBA", (W, H), _rgba(color)[:3] + (0,))
    layer.putalpha(col.resize((W, H)))
    img.alpha_composite(layer)


def _round(w: int, h: int, r: int) -> Image.Image:
    """모서리가 둥근 네모의 가림판. 세 배로 그려 줄여서 가장자리를 매끈하게 한다."""
    big = Image.new("L", (w * 3, h * 3), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * 3 - 1, h * 3 - 1), radius=r * 3, fill=255)
    return big.resize((w, h), Image.LANCZOS)


def _panel(img: Image.Image, box: tuple[int, int, int, int], r: int, fill: tuple, shadow: tuple[int, int, float] | None = None, edge: tuple | None = None, edge_w: int = 0) -> None:
    x, y, w, h = box
    m = _round(w, h, r)
    if shadow:
        dy, blur, strength = shadow
        a = Image.new("L", (W, H), 0)
        a.paste(m, (x, y + dy))
        dark = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dark.putalpha(a.filter(ImageFilter.GaussianBlur(blur / 2)).point(lambda v: round(v * strength)))
        img.alpha_composite(dark)
    layer = _layer()
    if edge and edge_w:
        layer.paste(Image.new("RGBA", (w, h), edge), (x, y), m)
        inner = _round(w - 2 * edge_w, h - 2 * edge_w, max(0, r - edge_w))
        hole = Image.new("L", (W, H), 0)
        hole.paste(inner, (x + edge_w, y + edge_w))
        layer.putalpha(ImageChops.subtract(layer.getchannel("A"), hole))
        img.alpha_composite(layer)
        layer = _layer()
        layer.paste(Image.new("RGBA", inner.size, fill), (x + edge_w, y + edge_w), inner)
    else:
        layer.paste(Image.new("RGBA", (w, h), fill), (x, y), m)
    img.alpha_composite(layer)


def mask(look: Look) -> Image.Image | None:
    """영상이 놓이는 네모의 가림판. 카드는 모서리를 둥글게, fade가 있으면 위쪽이 바탕으로 스며든다."""
    if look.layout not in BOXES:
        return None
    _, _, bw, bh = BOXES[look.layout]
    if look.layout == "card":
        m = _round(bw, bh, CARD_RADIUS)
    elif look.layout == "round":
        m = _round(bw, bh, min(bw, bh) // 2)
    elif look.fade > 0 and (bw, bh) != (W, H):
        m = Image.new("L", (bw, bh), 255)
    else:
        return None
    if look.fade > 0:
        n = min(look.fade, bh)
        col = Image.new("L", (1, bh), 255)
        col.putdata([round(255 * min(1.0, y / n)) for y in range(bh)])
        m = ImageChops.multiply(m, col.resize((bw, bh)))
    return m


def _brand(img: Image.Image, church: str, dot: tuple) -> None:
    if not church:
        return
    layer = _layer()
    f = _font("Pretendard ExtraBold", 34)
    ImageDraw.Draw(layer).ellipse((72, 105, 88, 121), fill=dot)
    _draw(layer, 102, _bases(f, 92, 1.2, 1)[0], church, f, (255, 255, 255, 255), -0.3)
    _stamp(img, layer, (2, 10, 0.4))


def _title(layer: Image.Image, lines: list[str], font: ImageFont.FreeTypeFont, top: float, lh: float, tr_em: float, fg: tuple, accent: tuple, x: float | None) -> None:
    """x가 None이면 가운데, 아니면 그 자리에서 왼쪽 맞춤. 둘째 줄은 accent 색."""
    tr = tr_em * font.size
    for i, (s, base) in enumerate(zip(lines, _bases(font, top, lh, len(lines)))):
        _draw(layer, (W - _width(font, s, tr)) / 2 if x is None else x, base, s, font, accent if i else fg, tr)


def cover_art(look: Look, hook: str, meta: Meta) -> Image.Image | None:
    """처음 몇 초 동안 띄우는 표지."""
    lines = title_lines(hook)
    if not look.cover or not lines:
        return None
    img = _layer()
    fg = _rgba(look.hook_fg)
    accent = _rgba(look.hook_accent) if look.hook_accent else fg
    meta_font = look.meta_font or META
    title_font = look.hook_font or FALLBACK

    if look.cover == "top":
        _veil(img, look.veil, look.veil_color)
        layer = _layer()
        line = _join(meta.kind, _date(meta.date))
        if line:
            f = _fit(meta_font, 38, [line], W - 160)
            _draw(layer, (W - _width(f, line, -0.3)) / 2, _bases(f, 160, 1.2, 1)[0], line, f, (255, 255, 255, 204), -0.3)
        f = _fit(title_font, look.hook_size, lines, W - 120, -0.013)
        _title(layer, lines, f, 270 if line else 200, 1.12, -0.013, fg, accent, None)
        _stamp(img, layer, (4, 24, 0.35))
        return img

    _veil(img, COVER_VEIL.get(look.cover, COVER_VEIL["center"]), look.veil_color)
    if look.cover == "left":
        _brand(img, meta.church, (255, 255, 255, 255))
        layer = _layer()
        f = _fit(title_font, look.hook_size, lines, W - 168, -0.03)
        bottom, lh = 1568, 1.24
        top = bottom - len(lines) * lh * f.size
        if meta.kind:
            ef = _font(META, 30)
            ImageDraw.Draw(layer).rectangle((84, top - 53, 168, top - 51), fill=(255, 255, 255, 178))
            _draw(layer, 190, _bases(ef, top - 70, 1.2, 1)[0], meta.kind, ef, (255, 255, 255, 200), 30 * 0.32)
        _title(layer, lines, f, top, lh, -0.03, fg, accent, 84)
        line = _join(meta.passage, _date(meta.date, long=True))
        if line:
            mf = _fit(meta_font, 40, [line], W - 176)
            _draw(layer, 88, _bases(mf, 1600, 1.2, 1)[0], line, mf, (255, 255, 255, 200))
        _stamp(img, layer, (3, 26, 0.55))
        return img

    # center: 아래쪽 가운데에 큰 제목, 짧은 줄, 작은 줄
    _brand(img, meta.church, accent)
    layer = _layer()
    f = _fit(title_font, look.hook_size, lines, W - 120, -0.017)
    bottom, lh = 1478, 1.1
    _title(layer, lines, f, bottom - len(lines) * lh * f.size, lh, -0.017, fg, accent, None)
    line = _join(meta.kind, _date(meta.date))
    if line:
        ImageDraw.Draw(layer).rounded_rectangle((W // 2 - 60, 1520, W // 2 + 60, 1524), radius=2, fill=accent)
        mf = _fit(meta_font, 40, [line], W - 160)
        _draw(layer, (W - _width(mf, line, -0.5)) / 2, _bases(mf, 1556, 1.2, 1)[0], line, mf, (255, 255, 255, 224), -0.5)
    _stamp(img, layer, (8, 30, 0.5))
    return img


def card_bottom(look: Look, hook: str, meta: Meta) -> int:
    """이름표의 아래 끝. 제목 줄 수와 작은 줄이 있는지에 따라 달라진다."""
    lines = title_lines(hook)
    f = _fit(look.hook_font or "Pretendard Black", look.hook_size, lines, W - 128 - 112, -0.038)
    row = 41 + 26 + 2 + 30 if (meta.church or meta.kind or meta.date) else 0
    return round(look.hook_y + 44 + row + len(lines) * 1.16 * f.size + 58)


def play_art(look: Look, hook: str, meta: Meta, show_hook: bool = True) -> Image.Image | None:
    """재생하는 동안 내내 얹는 것: 옅은 막, 그리고 제목이 놓이는 모양(알약, 이름표, 구석 제목)."""
    lines = title_lines(hook) if show_hook else []
    mode = look.hook_mode if lines or look.hook_mode in ("quote", "frame") else "none"
    img = _layer()
    _veil(img, look.veil, look.veil_color)
    fg = _rgba(look.hook_fg)
    accent = _rgba(look.hook_accent) if look.hook_accent and look.hook_accent != "auto" else fg
    meta_font = look.meta_font or META
    title_font = look.hook_font or FALLBACK
    white = (255, 255, 255, 255)

    if look.layout == "round":
        # 둥근 영상의 흰 테와 그림자
        x, y, w, h = BOXES["round"]
        a = Image.new("L", (W, H), 0)
        a.paste(_round(w, h, w // 2), (x, y + 30))
        a = a.filter(ImageFilter.GaussianBlur(35)).point(lambda v: round(v * 0.3))
        hole = Image.new("L", (W, H), 0)
        hole.paste(_round(w, h, w // 2), (x, y))
        dark = Image.new("RGBA", (W, H), (60, 30, 20, 0))
        dark.putalpha(ImageChops.subtract(a, hole))
        img.alpha_composite(dark)
        ring = Image.new("L", (W, H), 0)
        ring.paste(_round(w, h, w // 2), (x, y))
        inner = Image.new("L", (W, H), 0)
        inner.paste(_round(w - 20, h - 20, (w - 20) // 2), (x + 10, y + 10))
        edge = Image.new("RGBA", (W, H), (255, 255, 255, 0))
        edge.putalpha(ImageChops.subtract(ring, inner))
        img.alpha_composite(edge)

    if look.sub_band:
        # 자막 뒤에 화면을 가로지르는 띠. 자막 한 줄의 가운데에 맞춘다.
        mid = (look.sub_y + look.sub_size // 2) if look.sub_at == "top" else H - look.sub_y - look.sub_size // 2
        a = Image.new("L", (W, H), 0)
        ImageDraw.Draw(a).rectangle((0, mid - 72, W, mid + 112), fill=90)
        dark = _layer()
        dark.putalpha(a.filter(ImageFilter.GaussianBlur(20)))
        img.alpha_composite(dark)
        d = ImageDraw.Draw(img)
        d.rectangle((0, mid - 82, W, mid + 82), fill=_rgba(look.sub_band))
        d.rectangle((0, mid - 82, 28, mid + 82), fill=_rgba(look.sub_accent))

    if look.brand == "bottom" and meta.church:
        f = _font(META, 32)
        layer = _layer()
        _draw(layer, (W - _width(f, meta.church, 0.6)) / 2, _bases(f, 1730, 1.2, 1)[0], meta.church, f, (255, 255, 255, 200), 0.6)
        _stamp(img, layer, (2, 10, 0.5))
    elif look.brand == "tag" and (meta.kind or meta.church):
        bold, thin = _font("Pretendard ExtraBold", 34), _font(META, 34)
        x, base = 64, _bases(bold, 100, 1.2, 1)[0]
        layer = _layer()
        if meta.kind:
            tw = round(_width(bold, meta.kind))
            _panel(img, (x, 92, tw + 40, 57), 6, _rgba(look.sub_accent))
            _draw(layer, x + 20, base, meta.kind, bold, white)
            x += tw + 40 + 18
        img.alpha_composite(layer)
        if meta.church:
            layer = _layer()
            _draw(layer, x, base, meta.church, thin, white)
            _stamp(img, layer, (2, 10, 0.5))

    if look.layout == "card" and look.backdrop == "blur":
        # 액자 아래로 떨어지는 그림자. 액자 안쪽은 비워 둔다.
        x, y, w, h = BOXES["card"]
        a = Image.new("L", (W, H), 0)
        a.paste(_round(w, h, CARD_RADIUS), (x, y + 30))
        a = a.filter(ImageFilter.GaussianBlur(40)).point(lambda v: round(v * 0.45))
        hole = Image.new("L", (W, H), 0)
        hole.paste(_round(w, h, CARD_RADIUS), (x, y))
        dark = _layer()
        dark.putalpha(ImageChops.subtract(a, hole))
        img.alpha_composite(dark)

    if mode == "pill":
        size = 40
        while True:
            thin, bold = _font(meta_font, size), _font(look.font or FALLBACK, size)
            head = lines[0] + " " if len(lines) > 1 else ""
            tail = lines[-1]
            tw = _width(thin, head, -0.5) + _width(bold, tail, -0.5)
            if tw <= W - 200 or size <= 28:
                break
            size -= 2
        pw, ph = round(tw + 72), round(size * 1.2 + 32)
        x0 = (W - pw) // 2
        _panel(img, (x0, look.hook_y, pw, ph), ph // 2, (255, 255, 255, 31), edge=(255, 255, 255, 107), edge_w=2)
        layer = _layer()
        base = _bases(thin, look.hook_y + 16, 1.2, 1)[0]
        x = _draw(layer, x0 + 36, base, head, thin, (255, 255, 255, 230), -0.5) if head else x0 + 36
        _draw(layer, x, base, tail, bold, accent if head else (255, 255, 255, 235), -0.5)
        _stamp(img, layer, (1, 8, 0.3))
    elif mode == "card":
        bg = look.hook_bg or "#FBF8F3"
        x0, x1, top = 64, W - 64, look.hook_y
        _panel(img, (x0, top, x1 - x0, card_bottom(look, hook, meta) - top), 44, _rgba(bg), shadow=(24, 60, 0.35))
        layer = _layer()
        y = top + 44
        left, right = " ".join(p for p in (meta.church, meta.kind) if p), _date(meta.date)
        if left or right:
            f = _fit(meta_font, 34, [left + "  " + right], x1 - x0 - 112 - 40, -0.01)
            base, soft = _bases(f, y, 1.2, 1)[0], _mix(look.hook_fg, bg, 0.42)
            if left:
                ImageDraw.Draw(layer).ellipse((x0 + 56, y + 12, x0 + 74, y + 30), fill=accent)
                _draw(layer, x0 + 88, base, left, f, soft, -0.3)
            if right:
                _draw(layer, x1 - 56 - _width(f, right, -0.3), base, right, f, soft, -0.3)
            y += 41 + 26
            ImageDraw.Draw(layer).rectangle((x0 + 56, y, x1 - 56, y + 1), fill=_mix(look.hook_fg, bg, 0.88))
            y += 2 + 30
        f = _fit(look.hook_font or "Pretendard Black", look.hook_size, lines, x1 - x0 - 112, -0.038)
        _title(layer, lines, f, y, 1.16, -0.038, fg, accent, x0 + 56)
        img.alpha_composite(layer)
    elif mode == "corner":
        text = " ".join(lines)
        f = _fit(meta_font, 36, [text], W - 84 - 22 - 84)
        layer = _layer()
        ImageDraw.Draw(layer).rectangle((84, look.hook_y, 86, look.hook_y + 52), fill=(255, 255, 255, 204))
        _draw(layer, 108, _bases(f, look.hook_y, 52 / f.size, 1)[0], text, f, (255, 255, 255, 230))
        _stamp(img, layer, (2, 10, 0.5))
    elif mode == "masthead":
        bg = look.panel
        d = ImageDraw.Draw(img)
        d.rectangle((64, 96, W - 64, 103), fill=fg)
        d.rectangle((64, 112, W - 64, 113), fill=fg)
        top = 150
        if meta.church or meta.kind or meta.date:
            f, soft = _font(META, 30), _mix(look.hook_fg, bg, 0.2)
            base = _bases(f, 138, 1.2, 1)[0]
            layer = _layer()
            if meta.church:
                _draw(layer, 64, base, meta.church, f, soft, 1.2)
            if meta.kind:
                _draw(layer, (W - _width(f, meta.kind, 1.2)) / 2, base, meta.kind, f, soft, 1.2)
            if meta.date:
                right = _date(meta.date)
                _draw(layer, W - 64 - _width(f, right, 1.2), base, right, f, soft, 1.2)
            img.alpha_composite(layer)
            ImageDraw.Draw(img).rectangle((64, 196, W - 64, 197), fill=fg)
            top = 236
        f = _fit(title_font, look.hook_size, lines, W - 128, -0.045)
        layer = _layer()
        _title(layer, lines, f, top, 1.2, -0.045, fg, accent, 64)
        img.alpha_composite(layer)
    elif mode == "lower":
        text = " ".join(lines)
        sub = _join(" ".join(p for p in (meta.church, meta.kind) if p), meta.passage)
        x0, w, top, hgt = 64, W - 128, look.hook_y, 176 if sub else 128
        _panel(img, (x0, top, w, hgt), 10, _rgba(look.hook_bg or "#0E0C0EE0"), shadow=(16, 40, 0.4))
        strip = _layer()
        strip.paste(Image.new("RGBA", (18, hgt), accent), (x0, top), _round(w, hgt, 10).crop((0, 0, 18, hgt)))
        img.alpha_composite(strip)
        f = _fit(title_font, look.hook_size, [text], w - 18 - 72, -0.03)
        layer = _layer()
        _draw(layer, x0 + 18 + 36, _bases(f, top + 26, 1.1, 1)[0], text, f, fg, -0.03 * f.size)
        if sub:
            sf = _fit(meta_font, 32, [sub], w - 18 - 72)
            _draw(layer, x0 + 18 + 36, _bases(sf, top + 26 + 1.1 * f.size + 12, 1.2, 1)[0], sub, sf, (255, 255, 255, 173), -0.3)
        img.alpha_composite(layer)
    elif mode == "quote":
        layer = _layer()
        qf = _font("Noto Serif KR Bold", 340)
        ImageDraw.Draw(layer).text((72, look.sub_y - 190), "\u201c", font=qf, fill=accent, anchor="lt")
        src = _join(meta.kind, meta.passage)
        if src:
            f = _fit(meta_font, 38, ["— " + src], W - 176)
            _draw(layer, 88, _bases(f, look.hook_y, 1.2, 1)[0], "— " + src, f, (255, 255, 255, 184))
        _stamp(img, layer, (3, 20, 0.4))
    elif mode == "marquee":
        text = " ".join(lines)
        f = _fit(title_font, look.hook_size, [text], W - 160, 0.06)
        layer = _layer()
        _draw(layer, (W - _width(f, text, 0.06 * f.size)) / 2, _bases(f, look.hook_y, 1.3, 1)[0], text, f, fg, 0.06 * f.size)
        ImageDraw.Draw(layer).rectangle((W // 2 - 40, look.hook_y + 90, W // 2 + 40, look.hook_y + 91), fill=fg[:3] + (128,))
        foot = _join(meta.church, _date(meta.date))
        if foot:
            mf = _fit(META, 28, [foot], W - 200, 0.3)
            _draw(layer, (W - _width(mf, foot, 0.3 * mf.size)) / 2, _bases(mf, 1700, 1.2, 1)[0], foot, mf, fg[:3] + (128,), 0.3 * mf.size)
        img.alpha_composite(layer)
    elif mode == "frame":
        line, m = (255, 255, 255, 191), 44
        layer = _layer()
        d = ImageDraw.Draw(layer)
        d.rectangle((m, m, m + 1, H - m), fill=line)
        d.rectangle((W - m - 2, m, W - m - 1, H - m), fill=line)
        for y, text, tr in ((m, meta.church, 0.28), (H - m - 2, _date(meta.date), 0.14)):
            f = _fit(META, 32, [text], W - 400, tr)
            tw = _width(f, text, tr * f.size) if text else 0
            gap = tw / 2 + 44 if text else 0
            if text:
                d.rectangle((m, y, W / 2 - gap, y + 1), fill=line)
                d.rectangle((W / 2 + gap, y, W - m - 1, y + 1), fill=line)
                asc, desc = f.getmetrics()
                _draw(layer, (W - tw) / 2, y + 1 + (asc - desc) / 2 - 2, text, f, white, tr * f.size)
            else:
                d.rectangle((m, y, W - m - 1, y + 1), fill=line)
        if lines:
            text = " ".join(lines)
            f = _fit(title_font, look.hook_size, [text], W - 200, -0.02)
            _draw(layer, (W - _width(f, text, -0.02 * f.size)) / 2, _bases(f, look.hook_y, 1.2, 1)[0], text, f, fg, -0.02 * f.size)
        _stamp(img, layer, (2, 12, 0.45))
    elif mode == "marker":
        f = _fit(title_font, look.hook_size, lines, W - 60 - 52 - 80, -0.038)
        tr, row = -0.038 * f.size, round(f.size * 1.2 + 10)
        layer = _layer()
        y = look.hook_y
        for i, s in enumerate(lines):
            w = round(_width(f, s, tr)) + 52
            ImageDraw.Draw(layer).rectangle((60, y, 60 + w, y + row), fill=_rgba("#FFFFFF" if i else (look.hook_bg or "#FFE14A")))
            _draw(layer, 86, _bases(f, y + 2, 1.2, 1)[0], s, f, fg, tr)
            y += row + 10
        if look.hook_angle:
            layer = layer.rotate(look.hook_angle, resample=Image.BICUBIC, center=(60, look.hook_y))
        _stamp(img, layer, (10, 30, 0.3))
    elif mode == "under":
        layer = _layer()
        top_line = " ".join(p for p in (meta.church, meta.kind) if p)
        if top_line:
            mf = _fit(META, 32, [top_line], W - 200, 0.2)
            _draw(layer, (W - _width(mf, top_line, 0.2 * mf.size)) / 2, _bases(mf, 120, 1.2, 1)[0], top_line, mf, _mix(look.hook_fg, look.panel, 0.5), 0.2 * mf.size)
        f = _fit(title_font, look.hook_size, lines, W - 160, -0.038)
        _title(layer, lines, f, look.hook_y, 1.16, -0.038, fg, accent, None)
        img.alpha_composite(layer)
    elif mode == "vertical":
        # 오른쪽을 어둡게 하고 그 위에 세로로 쓴다. 첫 줄이 오른쪽.
        row = Image.new("L", (W, 1))
        row.putdata([round(255 * (0.72 * max(0.0, (x / W - 0.5) / 0.5) ** 1.3)) for x in range(W)])
        dark = Image.new("RGBA", (W, H), _rgba(look.veil_color)[:3] + (0,))
        dark.putalpha(row.resize((W, H)))
        img.alpha_composite(dark)
        longest = max(len(s) for s in lines)
        size = min(look.hook_size, int((1000 - look.hook_y) / max(1, longest) / 1.02))
        f = _font(title_font, max(48, size))
        layer = _layer()
        d = ImageDraw.Draw(layer)
        col = f.size * 1.32
        for i, s in enumerate(lines):
            cx, y = W - 76 - f.size / 2 - i * col, look.hook_y
            for ch in s:
                if ch == " ":
                    y += f.size * 0.45
                    continue
                d.text((cx + (f.size * 0.3 if ch in ",." else 0), y - (f.size * 0.5 if ch in ",." else 0)), ch, font=f, fill=fg, anchor="mt")
                y += f.size * (0.5 if ch in ",." else 1.02)
        side = " ".join(p for p in (meta.church, meta.kind) if p)
        if side:
            mf = _font(meta_font, 34)
            x, y = W - 76 - len(lines) * col - 20, look.hook_y + 6
            d.rectangle((x + 30, y, x + 31, y + sum(34 * (0.5 if ch == " " else 1.22) for ch in side)), fill=(255, 255, 255, 153))
            for ch in side:
                if ch != " ":
                    d.text((x, y), ch, font=mf, fill=(255, 255, 255, 200), anchor="mt")
                y += 34 * (0.5 if ch == " " else 1.22)
        _stamp(img, layer, (4, 24, 0.5))
    return img if img.getbbox() else None
