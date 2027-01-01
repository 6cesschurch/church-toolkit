"""파이프라인 단계 사이에서 주고받는 데이터 구조."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Word:
    start: float
    end: float
    text: str


@dataclass
class Segment:
    start: float
    end: float
    text: str
    words: list[Word] = field(default_factory=list)


@dataclass
class Transcript:
    language: str
    duration: float
    segments: list[Segment]

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Transcript":
        data = json.loads(path.read_text(encoding="utf-8"))
        segments = [
            Segment(
                start=s["start"],
                end=s["end"],
                text=s["text"],
                words=[Word(**w) for w in s.get("words", [])],
            )
            for s in data["segments"]
        ]
        return cls(language=data["language"], duration=data["duration"], segments=segments)

    def words_in(self, start: float, end: float) -> list[Word]:
        """구간 안에서 시작해 안에서 끝나는 단어만. 구간의 앞뒤 여백(0.25초)에 걸친 옆 문장의 단어가 자막에 딸려 오지 않게 한다."""
        return [w for w in self.words_between(start, end) if w.start >= start + 0.1 and w.end <= end - 0.1]

    def words_between(self, start: float, end: float) -> list[Word]:
        out: list[Word] = []
        for seg in self.segments:
            if seg.end < start or seg.start > end:
                continue
            if seg.words:
                out.extend(w for w in seg.words if w.end > start and w.start < end)
            else:
                # 단어 타임스탬프가 없으면 구간 전체를 한 덩어리로 취급
                out.append(Word(seg.start, seg.end, seg.text))
        return out


@dataclass
class Clip:
    start: float
    end: float
    title: str
    hook: str
    description: str
    hashtags: list[str]
    reason: str

    @property
    def duration(self) -> float:
        return self.end - self.start


def save_clips(clips: list[Clip], path: Path) -> None:
    path.write_text(
        json.dumps([asdict(c) for c in clips], ensure_ascii=False, indent=2), encoding="utf-8"
    )


def load_clips(path: Path) -> list[Clip]:
    return [Clip(**c) for c in json.loads(path.read_text(encoding="utf-8"))]


@dataclass
class Part:
    """예배 순서 하나 (찬양, 설교 등)의 시간 범위."""

    kind: str
    start: float
    end: float
    note: str = ""


def save_parts(parts: list[Part], path: Path) -> None:
    path.write_text(
        json.dumps([asdict(p) for p in parts], ensure_ascii=False, indent=2), encoding="utf-8"
    )


def load_parts(path: Path) -> list[Part]:
    return [Part(**p) for p in json.loads(path.read_text(encoding="utf-8"))]
