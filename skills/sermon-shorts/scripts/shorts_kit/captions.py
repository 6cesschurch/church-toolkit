"""자막의 잘못 들은 말을 고친다. 무엇을 무엇으로 고칠지는 읽는 쪽이 적고, 여기서는 다시 검사해 얹는다.

받아 적은 원문(transcript.json)은 고치지 않는다. 고침은 fixes.json에 있고 만들 때마다 얹는다.
sayokai의 규칙을 옮겼다: 문장 부호만 다른 것은 고침이 아니다(띄어쓰기는 여기서는 고친다, 2027-01-01 사용자가 정함), 어느 자리인지 모르면 바꾸지 않는다,
부정하는 말의 수가 달라지면(설교자의 말이 거꾸로 될 수 있다) 바꾸지 않는다, 고침 위에 고침을 얹지 않는다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .models import Transcript, Word

_BARE = re.compile(r"[\s!-/:-@\[-`{-~…·“”‘’、。]+")
_MARKS = re.compile(r"[!-/:-@\[-`{-~…·“”‘’、。]+")
_DENY = re.compile(r"않|못|없|아니|(?<![가-힣])안(?=\s)")


def bare(t: str) -> str:
    return _BARE.sub("", t)


def denials(t: str) -> int:
    return len(_DENY.findall(t))


@dataclass
class Result:
    line: int
    wrong: str
    right: str
    state: str  # fixed, doubt, skipped
    why: str = ""


def apply(tr: Transcript, fixes: list[dict]) -> list[Result]:
    """고침을 받아쓰기에 얹는다(단어의 글만 바꾸고 시각은 그대로). 줄 번호는 받아쓰기.txt의 줄(1부터)이다."""
    out: list[Result] = []
    plans: dict[int, list[tuple[int, int, list[str]]]] = {}
    for f in fixes:
        line, wrong, right = f.get("line"), str(f.get("wrong", "")).strip(), " ".join(str(f.get("right", "")).split())
        r = Result(line if isinstance(line, int) else 0, wrong, right, "skipped")
        out.append(r)
        if not isinstance(line, int) or not 1 <= line <= len(tr.segments) or not wrong:
            r.why = "줄 번호나 wrong이 없다"
            continue
        words = tr.segments[line - 1].words
        text, starts = "", []
        for w in words:
            starts.append(len(text) + (1 if text else 0))
            text += (" " if text else "") + w.text
        at = text.find(wrong)
        if at < 0:
            r.why = "그 줄에 그 글이 없다(띄어쓰기까지 그대로 적는다)"
            continue
        if f.get("sure") is False or not bare(right):
            r.state, r.why = "doubt", "무슨 말인지 헤아리지 못했다"
            continue
        if " ".join(_MARKS.sub("", wrong).split()) == " ".join(_MARKS.sub("", right).split()):
            r.why = "문장 부호만 다르다"
            continue
        if text.find(wrong, at + 1) >= 0:
            r.state, r.why = "doubt", "그 줄에 같은 글이 둘 이상이라 어느 것인지 모른다"
            continue
        if denials(wrong) != denials(right):
            r.state, r.why = "doubt", "부정하는 말이 생기거나 없어져 뜻이 뒤집힐 수 있다"
            continue
        i = max(k for k, s in enumerate(starts) if s <= at)
        j = max(k for k, s in enumerate(starts) if s < at + len(wrong))
        mine = plans.setdefault(line, [])
        if any(i <= b and a <= j for a, b, _ in mine):
            r.why = "앞의 고침과 겹친다"
            continue
        span = text[starts[i]:starts[j] + len(words[j].text)]
        new = (span[:at - starts[i]] + right + span[at - starts[i] + len(wrong):]).split()
        mine.append((i, j, new))
        r.state = "fixed"
    for line, mine in plans.items():
        words = tr.segments[line - 1].words
        for i, j, new in sorted(mine, reverse=True):
            old = words[i:j + 1]
            if len(new) == len(old):
                words[i:j + 1] = [Word(o.start, o.end, t) for o, t in zip(old, new)]
            else:  # 단어 수가 달라지면 그 자리의 시간을 글자 수대로 나눈다
                a, b, total = old[0].start, old[-1].end, sum(len(t) for t in new) or 1
                made, t0 = [], a
                for t in new:
                    t1 = t0 + (b - a) * len(t) / total
                    made.append(Word(t0, t1, t))
                    t0 = t1
                words[i:j + 1] = made
        tr.segments[line - 1].text = " ".join(w.text for w in words)
    return out
