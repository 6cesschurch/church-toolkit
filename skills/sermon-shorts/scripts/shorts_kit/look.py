"""쇼츠의 모양. 모양은 값의 묶음이고, 굽는 코드는 모양의 이름을 모른다.

초안(LOOK_DRAFTS)은 값을 몇 벌 적어 둔 것이다. 말로 고친 모양도 같은 값으로 저장한다
(예배 PPT의 모양과 같은 방식, 결정 0012). 제목은 꼭 있어야 하는 것이 아니다.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace

W, H = 1080, 1920


@dataclass(frozen=True)
class Look:
    # 화면. crop(꽉 채움) / blur(원본 화면 전체 + 흐린 배경) / split(위 제목, 네모 영상, 아래 자막)
    # card(바탕 위에 모서리가 둥근 영상) / cinema(검은 바탕에 가로로 넓은 영상)
    # low(영상을 아래에 두고 위쪽 바탕에 글) / below(위쪽 3분의 1은 종이, 아래에 영상) / round(바탕 위에 둥근 영상)
    layout: str = "crop"
    panel: str = "#101418"  # 영상 밖 바탕색
    backdrop: str = "panel"  # 영상 밖 바탕. panel(단색) / blur(같은 영상을 흐리고 어둡게 깐다. 무대 색과 저절로 맞는다)
    backdrop_dim: float = 0.5  # blur 바탕의 밝기 (0~1)
    fade: int = 0  # low에서 영상 위쪽이 바탕으로 스며드는 높이
    zoom: float = 1.0  # 얼굴 쪽으로 당겨 찍는 정도. 원본의 현수막이나 자막이 잘려 보이면 올린다
    face_x: float = 0.5  # 얼굴이 놓이는 가로 자리. 한쪽에 글을 세울 때 비킨다
    face_at: float = 0.0  # 얼굴이 놓이는 높이(위에서부터의 비율). 0이면 위에서 3분의 1쯤. 머리 위에 글을 두려면 올린다
    push: float = 0.0  # 구간 내내 천천히 다가가는 정도 (0.06이면 6%)
    beat: float = 0.0  # 두 줄마다 한 번씩 훅 당겼다 푸는 정도
    saturation: float = 1.0
    contrast: float = 1.0
    brightness: float = 0.0
    shade: float = 0.0  # 아래쪽을 어둡게 깔아 글자가 읽히게 (0~1)
    shade_at: str = "bottom"  # bottom / top (머리 위에 글을 둘 때)
    vignette: float = 0.0  # 가장자리를 어둡게 (0~1)
    # 위에서 아래로 진하기가 바뀌는 옅은 막. "자리:진하기"를 빈칸으로 잇는다 (자리와 진하기는 0~1)
    veil: str = ""
    veil_color: str = "#080406"
    grain: int = 0  # 필름 알갱이 (0~20)
    bar: str = ""  # 색을 적으면 진행 막대
    bar_at: str = "top"
    wave: str = ""  # 색을 적으면 소리에 맞춰 움직이는 막대 (화면 아래쪽 가운데)
    brand: str = ""  # 교회 이름을 내내 적는 자리. bottom(아래 가운데 작게) / tag(왼쪽 위 꼬리표: 설교 종류와 교회)
    # 자막
    font: str = ""  # 비면 그 컴퓨터의 기본 한글 글꼴
    # line(한 줄씩) / word(말하는 단어만 색) / chip(말하는 단어 뒤에 색 상자) / pop(한 마디씩 크게) / build(말하는 대로 쌓임)
    sub_mode: str = "line"
    sub_size: int = 78
    sub_chars: int = 14  # 한 번에 보이는 글자 수
    sub_rows: int = 0  # 0보다 크면 이 글자 수마다 줄을 바꿔 여러 줄로 쌓는다
    sub_align: str = "center"  # center / left
    sub_fg: str = "#FFFFFF"
    sub_accent: str = "#FFE100"
    sub_chip_fg: str = "#000000"
    sub_edge: str = "#000000"
    sub_edge_w: float = 6
    sub_shadow: float = 2
    sub_glow: float = 0.0  # 테두리 대신 글자 뒤에 번지는 어두운 빛 (0~1)
    sub_spacing: float = 0.0  # 자간
    sub_angle: float = 0.0  # 자막의 기울기
    sub_band: str = ""  # 색을 적으면 자막 뒤에 화면을 가로지르는 띠를 깐다 (왼쪽 끝 토막은 sub_accent)
    sub_box: str = ""  # 색을 적으면 글자 뒤에 상자를 깐다. "#RRGGBB" 또는 "#RRGGBBAA"
    sub_at: str = "bottom"  # bottom / top
    sub_y: int = 560  # sub_at 쪽 끝에서부터
    # 제목(위쪽 문구). none(없음) / band(내내 띠) / plain(내내 글자만) / intro(처음에만 크게) / tag(구석에 작게)
    # label(영상 아래쪽에 걸친 흰 이름표 안에 제목)
    # 그림으로 그려 얹는 것(overlay.py, 이때 hook_size는 화면의 픽셀):
    # pill(맨 위 알약) / card(교회, 날짜, 제목을 적은 이름표) / corner(구석에 가는 줄과 작은 제목)
    # masthead(신문 머리: 굵은 줄, 교회와 날짜, 큰 제목) / lower(방송의 이름 띠) / quote(큰 따옴표와 출처 한 줄)
    # marquee(위 검은 곳에 작은 제목, 아래에 교회와 날짜) / frame(안쪽 가는 줄에 교회와 날짜가 걸린다)
    # marker(줄마다 색 종이를 깐 기운 제목) / under(둥근 영상 아래 제목) / vertical(오른쪽에 세로로 쓴 제목)
    hook_mode: str = "band"
    hook_font: str = ""
    hook_size: int = 86
    hook_fg: str = "#000000"
    hook_bg: str = "#FFE100"  # band의 띠 색, tag의 막대 색, label의 이름표 색
    hook_accent: str = ""  # intro에서 둘째 줄의 색. 비면 첫 줄과 같다
    hook_edge_w: float = 5  # 띠가 없을 때 글자 테두리
    hook_y: int = 240  # 위에서부터
    hook_angle: float = 0
    meta_font: str = ""  # 작은 줄(교회, 날짜, 본문)의 글꼴
    # 표지: 처음 cover_sec초 동안 제목을 크게 띄운다. 그동안 자막은 쉰다. hook_mode와 따로 정한다.
    # center(아래쪽 가운데 큰 제목) / top(머리 위에 큰 제목) / left(왼쪽 아래 제목과 본문)
    cover: str = ""
    cover_sec: float = 2.2


DEFAULT_LOOK = Look()

# 영상이 들어가는 자리 (x, y, 폭, 높이). blur는 따로 만든다.
BOXES: dict[str, tuple[int, int, int, int]] = {
    "crop": (0, 0, W, H),
    "split": (0, 300, W, W),
    "card": (64, 200, 952, 1230),
    "cinema": (0, 500, W, 810),
    "below": (0, 640, W, 1280),
    "round": (130, 230, 820, 820),
    "low": (0, 470, W, 1450),
}
CARD_RADIUS = 52

# 글꼴은 fonts/fonts.json의 것. 자막 크기(sub_size)는 ASS의 줄 높이라서 화면의 글자 크기보다 크다
# (Pretendard는 1.19배, Noto Serif KR은 1.44배).
LOOK_DRAFTS: list[dict] = [
    {
        # 처음에만 큰 두 줄 제목(둘째 줄 색)과 설교, 날짜. 그 뒤에는 제목 없이 짧은 말만 가슴 높이에.
        "key": "cover", "name": "굵은 표지",
        "look": Look(
            zoom=1.2, veil="0:.12 .2:0 .5:0 1:.5", font="Pretendard ExtraBold", sub_size=105, sub_chars=10,
            sub_edge_w=0, sub_shadow=0, sub_glow=1.0, sub_spacing=-2, sub_y=670, cover="center", hook_mode="none",
            hook_font="Black Han Sans", hook_size=176, hook_fg="#FFFFFF", hook_bg="", hook_accent="#FFD64A",
        ),
    },
    {
        # 사람을 아래에 두고 머리 위에 두 줄 자막(말하는 단어만 색). 위쪽은 같은 영상을 흐리게 늘려 채운다. 맨 위에 주제.
        "key": "overhead", "name": "머리 위 말",
        "look": Look(
            layout="low", backdrop="blur", fade=210, zoom=1.6, veil="0:.55 .29:.35 .47:0 .78:0 1:.45",
            veil_color="#140408", font="Pretendard ExtraBold", sub_mode="word", sub_size=105, sub_chars=22,
            sub_rows=11, sub_accent="#FFD64A", sub_edge_w=0, sub_shadow=0, sub_glow=0.5, sub_spacing=-2,
            sub_at="top", sub_y=290, cover="top", hook_mode="pill", hook_font="Black Han Sans", hook_size=150,
            hook_fg="#FFFFFF", hook_bg="", hook_accent="#FFD64A", hook_y=150,
        ),
    },
    {
        # 흐린 영상 바탕 위에 액자, 그 아래에 걸친 종이색 이름표: 교회와 날짜, 두 줄 제목(둘째 줄은 무대에서 가져온 색).
        "key": "label", "name": "이름표",
        "look": Look(
            layout="card", backdrop="blur", backdrop_dim=0.42, zoom=1.5, font="Pretendard ExtraBold", sub_size=79,
            sub_chars=12, sub_edge_w=0, sub_shadow=0, sub_glow=1.0, sub_spacing=-1.5, sub_y=690, hook_mode="card",
            hook_font="Pretendard Black", hook_size=104, hook_fg="#1B1414", hook_bg="#FBF8F3", hook_accent="auto",
            hook_y=1330,
        ),
    },
    {
        # 색을 낮추고 가장자리를 어둡게. 표지는 왼쪽 아래 명조 제목과 본문, 재생 중에는 구석에 작은 제목과 명조 자막.
        "key": "serif", "name": "명조",
        "look": Look(
            zoom=1.2, saturation=0.62, contrast=1.06, brightness=-0.03, vignette=0.5, veil="0:.05 .5:0 1:.55",
            veil_color="#0A0608", font="Noto Serif KR Bold", sub_size=115, sub_chars=13, sub_edge_w=0,
            sub_shadow=0, sub_glow=0.9, sub_spacing=-2.5, sub_y=600, cover="left", hook_mode="corner",
            hook_font="Noto Serif KR Bold", meta_font="Noto Serif KR Medium", hook_size=128, hook_fg="#FFFFFF",
            hook_bg="", hook_y=96,
        ),
    },
]

LOOK_DRAFTS += [
    {
        # 제목 없이 한두 마디만 아주 크게. 말하는 단어에 색, 살짝 기운 글, 위에 진행 막대.
        "key": "pop", "name": "한 마디씩",
        "look": Look(
            zoom=1.2, veil="0:.12 .2:0 .5:0 1:.5", bar="#FFD64A", font="Black Han Sans", sub_mode="pop", sub_size=170,
            sub_chars=6, sub_accent="#FFD64A", sub_edge_w=0, sub_shadow=6, sub_glow=1.0, sub_spacing=-3, sub_angle=3,
            sub_y=560, hook_mode="none",
        ),
    },
    {
        # 두 줄 자막에서 말하는 단어만 흰 상자가 따라간다. 아래에 교회 이름만 작게.
        "key": "chip", "name": "따라가는 상자",
        "look": Look(
            zoom=1.2, veil="0:.12 .2:0 .5:0 1:.5", brand="bottom", font="Pretendard ExtraBold", sub_mode="chip",
            sub_size=102, sub_chars=18, sub_rows=10, sub_accent="#FFFFFF", sub_chip_fg="#111111", sub_edge_w=0,
            sub_shadow=3, sub_spacing=-2, sub_y=600, hook_mode="none",
        ),
    },
    {
        # 위쪽은 종이색 신문 머리: 굵은 줄, 교회와 날짜, 큰 명조 제목. 아래에 영상.
        "key": "headline", "name": "머리기사",
        "look": Look(
            layout="below", panel="#F4EFE6", zoom=1.55, veil="0:0 .7:0 1:.6", font="Pretendard ExtraBold", sub_size=91,
            sub_chars=13, sub_edge_w=0, sub_shadow=0, sub_glow=1.0, sub_spacing=-2, sub_y=270, hook_mode="masthead",
            hook_font="Noto Serif KR Bold", hook_size=132, hook_fg="#17120F", hook_bg="",
        ),
    },
    {
        # 뉴스처럼 아래에 이름 띠: 제목과 교회, 본문. 자막은 그 위에.
        "key": "lower", "name": "방송 자막",
        "look": Look(
            zoom=1.2, veil="0:.12 .2:0 .5:0 1:.5", font="Pretendard ExtraBold", sub_size=100, sub_chars=12,
            sub_edge_w=0, sub_shadow=0, sub_glow=1.0, sub_spacing=-2, sub_y=690, hook_mode="lower",
            hook_font="Pretendard ExtraBold", hook_size=64, hook_fg="#FFFFFF", hook_bg="#0E0C0EE0",
            hook_accent="#FFD64A", hook_y=1400,
        ),
    },
    {
        # 큰 따옴표 아래 왼쪽 맞춤 명조 글이 말하는 대로 쌓인다. 끝에 출처 한 줄.
        "key": "quote", "name": "인용구",
        "look": Look(
            zoom=1.2, veil="0:.25 .4:.35 .78:.88 1:.92", veil_color="#0A0608", font="Noto Serif KR Bold",
            sub_mode="build", sub_size=140, sub_chars=24, sub_rows=9, sub_align="left", sub_accent="#FFD64A",
            sub_edge_w=0, sub_shadow=0, sub_spacing=-4, sub_at="top", sub_y=1040, hook_mode="quote",
            meta_font="Noto Serif KR Medium", hook_fg="#FFFFFF", hook_bg="", hook_accent="#FFD64A", hook_y=1500,
        ),
    },
    {
        # 검은 바탕에 넓은 화면. 위 검은 곳에 작은 제목, 아래 검은 곳에 명조 자막.
        "key": "cinema", "name": "영화",
        "look": Look(
            layout="cinema", panel="#000000", zoom=1.45, push=0.04, saturation=0.8, contrast=1.08, vignette=0.4,
            font="Noto Serif KR SemiBold", sub_size=98, sub_chars=15, sub_fg="#EDE6DA", sub_edge_w=0, sub_shadow=0,
            sub_spacing=-2, sub_at="top", sub_y=1380, hook_mode="marquee", hook_font="Noto Serif KR Medium",
            hook_size=44, hook_fg="#EDE6DA", hook_bg="", hook_y=330,
        ),
    },
    {
        # 화면 안쪽에 가는 흰 줄. 윗줄에 교회 이름, 아랫줄에 날짜가 걸리고 아래에 작은 명조 제목.
        "key": "frame", "name": "가는 테두리",
        "look": Look(
            zoom=1.2, veil="0:.12 .2:0 .5:0 1:.5", font="Pretendard ExtraBold", sub_size=100, sub_chars=12,
            sub_edge_w=0, sub_shadow=0, sub_glow=1.0, sub_spacing=-2, sub_y=680, hook_mode="frame",
            hook_font="Noto Serif KR SemiBold", hook_size=46, hook_fg="#FFFFFF", hook_bg="", hook_y=1640,
        ),
    },
    {
        # 왼쪽 위에 살짝 기운 두 줄 제목. 줄마다 색 종이를 깐다.
        "key": "marker", "name": "형광펜",
        "look": Look(
            zoom=1.2, veil="0:.12 .2:0 .5:0 1:.5", font="Pretendard ExtraBold", sub_size=100, sub_chars=12,
            sub_edge_w=0, sub_shadow=0, sub_glow=1.0, sub_spacing=-2, sub_y=670, hook_mode="marker",
            hook_font="Pretendard Black", hook_size=104, hook_fg="#111111", hook_bg="#FFE14A", hook_y=170,
            hook_angle=2.5,
        ),
    },
    {
        # 자막이 화면을 가로지르는 흰 띠 위에 검은 글자로. 왼쪽 위에 작은 꼬리표.
        "key": "strip", "name": "띠 자막",
        "look": Look(
            zoom=1.2, veil="0:.12 .2:0 .5:0 1:.4", brand="tag", font="Pretendard ExtraBold", sub_size=93, sub_chars=12,
            sub_fg="#111111", sub_accent="#D7322E", sub_edge_w=0, sub_shadow=0, sub_spacing=-2.5, sub_band="#FFFFFF",
            sub_y=520, hook_mode="none",
        ),
    },
    {
        # 밝은 종이 바탕에 둥근 영상. 아래에 제목과 자막, 소리에 맞춰 움직이는 막대.
        "key": "round", "name": "둥근 창",
        "look": Look(
            layout="round", panel="#F3EEE6", zoom=1.9, wave="auto", font="Pretendard ExtraBold", sub_mode="word",
            sub_size=74, sub_chars=14, sub_fg="#4A3F3B", sub_accent="auto", sub_edge_w=0, sub_shadow=0,
            sub_spacing=-1.5, sub_at="top", sub_y=1476, hook_mode="under", hook_font="Pretendard Black",
            hook_size=104, hook_fg="#1B1414", hook_bg="", hook_accent="auto", hook_y=1130,
        ),
    },
    {
        # 오른쪽에 세로로 쓴 명조 제목. 사람은 왼쪽으로 조금 비킨다.
        "key": "vertical", "name": "세로 제목",
        "look": Look(
            zoom=1.2, face_x=0.36, veil="0:0 .55:0 1:.55", veil_color="#0A0608", font="Noto Serif KR Bold",
            sub_size=115, sub_chars=13, sub_edge_w=0, sub_shadow=0, sub_glow=0.9, sub_spacing=-2.5, sub_y=600,
            hook_mode="vertical", hook_font="Noto Serif KR Bold", meta_font="Noto Serif KR Medium", hook_size=108,
            hook_fg="#FFFFFF", hook_bg="", hook_y=170,
        ),
    },
]

# 저장된 모양이 없을 때 쓰는 것
START_LOOK: Look = LOOK_DRAFTS[0]["look"]


def draft(key: str) -> Look:
    for d in LOOK_DRAFTS:
        if d["key"] == key:
            return d["look"]
    raise ValueError(f"모르는 모양: {key}")


def read_look(raw: dict | None) -> Look:
    """저장된 값에서 모양을 읽는다. 모르는 칸은 버리고 빠진 칸은 기본값으로 채운다."""
    if not raw:
        return DEFAULT_LOOK
    known = {f.name for f in fields(Look)}
    kept = {}
    for k, v in raw.items():
        if k not in known or isinstance(v, bool):
            continue
        want = type(getattr(DEFAULT_LOOK, k))
        if want is float and isinstance(v, int):
            v = float(v)
        if isinstance(v, want):
            kept[k] = v
    return replace(DEFAULT_LOOK, **kept)


def look_dict(look: Look) -> dict:
    return asdict(look)


def ass_color(hex_color: str) -> str:
    """#RRGGBB 또는 #RRGGBBAA(뒤 둘은 진하기) → ASS의 &HAABBGGRR (AA는 투명도)."""
    h = hex_color.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    alpha = 255 - int(h[6:8], 16) if len(h) == 8 else 0
    return f"&H{alpha:02X}{b}{g}{r}".upper()
