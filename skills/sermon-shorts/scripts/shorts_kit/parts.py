"""예배 순서와 구간을 코드로 한 번 더 거른다. 쇼츠는 설교 범위 안에서만 나온다."""
from __future__ import annotations

from .models import Clip, Part, Transcript

KINDS = {"praise": "찬양", "prayer": "기도", "reading": "성경 봉독", "sermon": "설교", "announcement": "광고",
         "offering": "헌금", "benediction": "축도", "other": "기타"}
MERGE_GAP_SEC = 5.0
EDGE_TOLERANCE_SEC = 0.5


def normalize_parts(parts: list[Part], duration: float) -> list[Part]:
    """시간순 정렬, 영상 길이 안으로 자르기, 겹침 정리, 붙어 있는 같은 순서 합치기."""
    out: list[Part] = []
    for p in sorted(parts, key=lambda p: (p.start, p.end)):
        if p.kind not in KINDS:
            raise ValueError(f"알 수 없는 예배 순서: {p.kind}. 쓸 수 있는 것: {', '.join(KINDS)}")
        start = max(0.0, p.start, out[-1].end if out else 0.0)
        end = min(duration, p.end)
        if end <= start:
            continue
        prev = out[-1] if out else None
        if prev and prev.kind == p.kind and start - prev.end <= MERGE_GAP_SEC:
            prev.end = end
            continue
        out.append(Part(p.kind, start, end, p.note))
    return out


def sermon_ranges(parts: list[Part]) -> list[tuple[float, float]]:
    return [(p.start, p.end) for p in parts if p.kind == "sermon"]


def in_sermon(c: Clip, ranges: list[tuple[float, float]]) -> bool:
    tol = EDGE_TOLERANCE_SEC
    return any(s - tol <= c.start and c.end <= e + tol for s, e in ranges)


def snap(c: Clip, tr: Transcript, pad: float = 0.25) -> Clip:
    """시작과 끝을 실제 단어의 경계에 맞춘다."""
    words = [w for w in tr.words_between(c.start - 1.0, c.end + 1.0) if c.start <= (w.start + w.end) / 2 <= c.end]
    if words:
        c.start = max(0.0, words[0].start - pad)
        c.end = min(tr.duration or words[-1].end + pad, words[-1].end + pad)
    return c
