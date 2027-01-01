"""Whisper로 한국어 받아쓰기 (단어 단위 타임스탬프 포함).

애플 실리콘 맥에서는 mlx-whisper(빠름), 그 외에는 faster-whisper를 쓴다.
"""

from __future__ import annotations

import platform
from pathlib import Path

from .models import Segment, Transcript, Word

# 교회 용어를 미리 알려주면 받아쓰기 정확도가 올라간다.
DEFAULT_PROMPT = (
    "주일 설교입니다. 하나님, 예수님, 예수 그리스도, 성령님, 말씀, 은혜, 아멘, "
    "할렐루야, 복음, 십자가, 성도 여러분, 사랑하는 여러분."
)


def _pick_backend(backend: str) -> str:
    if backend != "auto":
        return backend
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        try:
            import mlx_whisper  # noqa: F401

            return "mlx"
        except ImportError:
            pass
    return "faster"


def transcribe(
    media: Path,
    backend: str = "auto",
    model: str | None = None,
    language: str = "ko",
    initial_prompt: str = DEFAULT_PROMPT,
) -> Transcript:
    backend = _pick_backend(backend)
    if backend == "mlx":
        return _transcribe_mlx(media, model or "mlx-community/whisper-large-v3-turbo", language, initial_prompt)
    if backend == "faster":
        return _transcribe_faster(media, model or "large-v3-turbo", language, initial_prompt)
    raise ValueError(f"알 수 없는 받아쓰기 방식: {backend}")


def _transcribe_mlx(media: Path, model: str, language: str, prompt: str) -> Transcript:
    import mlx_whisper

    result = mlx_whisper.transcribe(
        media if not isinstance(media, Path) else str(media),
        path_or_hf_repo=model,
        language=language,
        word_timestamps=True,
        initial_prompt=prompt,
        condition_on_previous_text=False,  # 긴 영상에서 같은 문장 반복(환각) 방지
    )
    segments = []
    for s in result["segments"]:
        words = [Word(float(w["start"]), float(w["end"]), w["word"].strip()) for w in s.get("words", [])]
        segments.append(Segment(float(s["start"]), float(s["end"]), s["text"].strip(), words))
    duration = segments[-1].end if segments else 0.0
    return Transcript(language=language, duration=duration, segments=segments)


def _transcribe_faster(media: Path, model: str, language: str, prompt: str) -> Transcript:
    from faster_whisper import WhisperModel

    wm = WhisperModel(model, device="auto", compute_type="int8")
    seg_iter, info = wm.transcribe(
        str(media),
        language=language,
        word_timestamps=True,
        vad_filter=True,
        initial_prompt=prompt,
        condition_on_previous_text=False,
    )
    segments = []
    for s in seg_iter:
        words = [Word(w.start, w.end, w.word.strip()) for w in (s.words or [])]
        segments.append(Segment(s.start, s.end, s.text.strip(), words))
        if int(s.end) // 300 != int(s.start) // 300:
            print(f"  받아쓰기 {s.end / max(info.duration, 1) * 100:3.0f}%", flush=True)
    return Transcript(language=language, duration=info.duration, segments=segments)
