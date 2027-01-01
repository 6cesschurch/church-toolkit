"""설교 쇼츠: 설교 밖은 만들지 않는다, 링크를 받지 않는다, 세로 영상이 나온다."""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills/sermon-shorts/scripts"))
import shorts  # noqa: E402
from shorts_kit import ff  # noqa: E402

WORDS = "하나님은 우리가 넘어진 그 자리에서 다시 시작하게 하십니다 포기하지 마십시오 은혜는 거기서부터 흐릅니다".split()


@pytest.fixture(scope="module")
def work(tmp_path_factory):
    """지어낸 영상 120초: 앞 40초는 찬양, 40~110초는 설교, 끝은 축도."""
    d = tmp_path_factory.mktemp("쇼츠")
    video = d / "예배 영상.mp4"
    subprocess.run([ff.exe(), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=120",
                    "-f", "lavfi", "-i", "sine=f=220:d=120", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(video)], check=True)
    segs = []
    for a in range(0, 120, 10):
        words = [{"start": a + 0.5 + i * 0.7, "end": a + 1.1 + i * 0.7, "text": w} for i, w in enumerate(WORDS)]
        segs.append({"start": a + 0.5, "end": words[-1]["end"], "text": " ".join(WORDS), "words": words})
    (d / "transcript.json").write_text(json.dumps({"language": "ko", "duration": 120.0, "segments": segs}, ensure_ascii=False), "utf-8")
    (d / "state.json").write_text(json.dumps({"source": str(video), **ff.info(video)}, ensure_ascii=False), "utf-8")
    (d / "parts.json").write_text(json.dumps([
        {"kind": "praise", "start": 0, "end": 40, "note": "찬양"}, {"kind": "sermon", "start": 40, "end": 110, "note": ""},
        {"kind": "benediction", "start": 110, "end": 120, "note": ""}]), "utf-8")
    return d


def clip(start, end, title="제목"):
    return {"start": start, "end": end, "title": title, "hook": "다시 시작", "description": "", "hashtags": ["설교"], "reason": ""}


def put(work, clips):
    (work / "clips.json").write_text(json.dumps(clips, ensure_ascii=False), "utf-8")


def test_info_reads_size_and_sound(work):
    st = json.loads((work / "state.json").read_text("utf-8"))
    assert (st["width"], st["height"], st["audio"]) == (640, 360, True) and 119 < st["duration"] < 121


def test_links_are_refused(tmp_path):
    with pytest.raises(SystemExit, match="링크"):
        shorts.cmd_transcribe(SimpleNamespace(source="https://youtu.be/abc", dir=str(tmp_path), fresh=False))


def test_only_sermon_survives(work):
    put(work, [clip(5, 35, "찬양 구간"), clip(30, 65, "찬양에 걸친 구간"), clip(50, 85, "설교"), clip(60, 90, "겹침"), clip(100, 104, "짧음"), clip(108, 119, "축도")])
    _, _, _, keep, dropped = shorts.checked(work)
    assert [c.title for c in keep] == ["설교"]
    why = {c.title: w for c, w in dropped}
    assert "설교 범위 밖" in why["찬양 구간"] and "설교 범위 밖" in why["찬양에 걸친 구간"] and "설교 범위 밖" in why["축도"]
    assert "겹친다" in why["겹침"] and "길이" in why["짧음"]
    assert [c["title"] for c in json.loads((work / "clips.json").read_text("utf-8"))] == ["설교"]


def test_clip_snaps_to_words(work):
    put(work, [clip(50.2, 79.0)])
    _, _, _, keep, _ = shorts.checked(work)
    assert keep[0].start == pytest.approx(50.25) and keep[0].end == pytest.approx(79.05)


def test_no_sermon_stops(work, tmp_path):
    for n in ("transcript.json", "state.json"):
        (tmp_path / n).write_bytes((work / n).read_bytes())
    (tmp_path / "parts.json").write_text(json.dumps([{"kind": "praise", "start": 0, "end": 120, "note": ""}]), "utf-8")
    (tmp_path / "clips.json").write_text(json.dumps([clip(50, 85)]), "utf-8")
    with pytest.raises(SystemExit, match="설교"):
        shorts.checked(tmp_path)


def test_render_makes_vertical_video_with_sound(work):
    put(work, [clip(50, 72)])
    shorts.cmd_render(SimpleNamespace(dir=str(work), look="label", no_hook=False, church="새물결교회", kind="주일 설교", date="2000-07-09", passage="시편 23편"))
    got = ff.info(work / "쇼츠-01.mp4")
    assert (got["width"], got["height"], got["audio"]) == (1080, 1920, True) and 20 < got["duration"] < 24
    assert (work / "쇼츠-01.jpg").exists() and "새물결" not in (work / "확인.md").read_text("utf-8") and "초안" in (work / "확인.md").read_text("utf-8")
    assert not list(work.glob("*.ass")) and not list(work.glob("쇼츠-01.*.png"))


def test_every_look_has_a_sample():
    from shorts_kit.look import LOOK_DRAFTS
    have = {p.stem for p in (ROOT / "skills/sermon-shorts/samples").glob("*.jpg")}
    assert {d["key"] for d in LOOK_DRAFTS} <= have and "모음" in have


def test_neighbour_words_stay_out_of_subtitles(work):
    """구간의 여백(0.25초)에 걸친 앞뒤 문장의 단어는 자막에 넣지 않는다."""
    from shorts_kit.models import Transcript
    tr = Transcript.load(work / "transcript.json")
    words = tr.words_in(50.25, 58.35)  # 열한 번째 단어가 58.1에 끝나고 그다음 단어는 58.2에 시작한다
    assert words[0].text == WORDS[0] and len(words) == 11 and len(tr.words_between(50.25, 58.35)) == 12


def heard(*lines):
    from shorts_kit.models import Segment, Transcript, Word
    segs = []
    for n, line in enumerate(lines):
        ws = [Word(n * 10 + i, n * 10 + i + 0.8, t) for i, t in enumerate(line.split())]
        segs.append(Segment(ws[0].start, ws[-1].end, line, ws))
    return Transcript("ko", 100.0, segs)


def test_caption_fixes_follow_the_rules():
    """잘못 들은 말은 고치되, 어느 것인지 모르거나 뜻이 뒤집히면 바꾸지 않는다. 시각은 그대로다."""
    from shorts_kit import captions
    tr = heard("이 보금이 우리의 보금입니다", "우리가 회귀할 때가 아니었습니다", "하나님 부터 내려오는 단비", "저 수지가 메말라", "주님을 믿습니다", "안나건세 좋습니다")
    before = [(w.start, w.end) for w in tr.segments[1].words]
    got = captions.apply(tr, [
        {"line": 1, "wrong": "보금", "right": "복음", "sure": True},            # 둘이라 모른다
        {"line": 2, "wrong": "회귀할", "right": "회개할", "sure": True},
        {"line": 2, "wrong": "회귀할 때가", "right": "회개할 때는", "sure": True},  # 앞의 고침과 겹친다
        {"line": 3, "wrong": "하나님 부터", "right": "하나님으로부터", "sure": True},  # 두 단어가 하나로
        {"line": 4, "wrong": "저 수지가", "right": "저수지가", "sure": True},       # 띄어쓰기도 고친다
        {"line": 4, "wrong": "메말라", "right": "메말라.", "sure": True},           # 문장 부호만
        {"line": 5, "wrong": "믿습니다", "right": "믿지 않습니다", "sure": True},   # 뜻이 뒤집힌다
        {"line": 6, "wrong": "안나건세", "right": "", "sure": False},
        {"line": 6, "wrong": "없는 글", "right": "있는 글", "sure": True},
        {"line": 99, "wrong": "가", "right": "나", "sure": True},
    ])
    assert [r.state for r in got] == ["doubt", "fixed", "skipped", "fixed", "fixed", "skipped", "doubt", "doubt", "skipped", "skipped"]
    assert [s.text for s in tr.segments] == ["이 보금이 우리의 보금입니다", "우리가 회개할 때가 아니었습니다", "하나님으로부터 내려오는 단비", "저수지가 메말라", "주님을 믿습니다", "안나건세 좋습니다"]
    assert [(w.start, w.end) for w in tr.segments[1].words] == before
    joined = tr.segments[2].words
    assert [w.text for w in joined] == ["하나님으로부터", "내려오는", "단비"] and (joined[0].start, joined[0].end) == (20, 21.8)


def test_check_keeps_written_times_and_original_transcript(work):
    """여러 번 살펴도 구간이 늘어나지 않고, 고침은 받아 적은 원문을 건드리지 않는다."""
    put(work, [clip(50.2, 79.0)])
    (work / "fixes.json").write_text(json.dumps([{"line": 6, "wrong": "넘어진", "right": "쓰러진", "sure": True}], ensure_ascii=False), "utf-8")
    raw = (work / "transcript.json").read_bytes()
    try:
        for _ in range(3):
            _, tr, _, keep, _ = shorts.checked(work)
        assert keep[0].start == pytest.approx(50.25) and json.loads((work / "clips.json").read_text("utf-8"))[0]["start"] == 50.2
        assert [r.state for r in shorts.mended(work, tr)] == ["fixed"] and "쓰러진" in tr.segments[5].text
        assert (work / "transcript.json").read_bytes() == raw
    finally:
        (work / "fixes.json").unlink()
