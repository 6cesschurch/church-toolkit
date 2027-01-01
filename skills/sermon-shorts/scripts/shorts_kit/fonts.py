"""쇼츠에 쓰는 글꼴. 파일은 저장소 밖에 두고 fonts/fonts.json에 적힌 주소에서 받아 확인한다."""

from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from functools import lru_cache
from pathlib import Path

FONT_DIR = Path(os.environ.get("SHORTS_FONTS") or Path(__file__).resolve().parents[2] / "fonts")


@lru_cache
def manifest() -> list[dict]:
    p = FONT_DIR / "fonts.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def font_path(family: str) -> Path | None:
    """글꼴 이름("Pretendard ExtraBold")에 맞는 파일. 받아 둔 것이 없으면 None."""
    for f in manifest():
        if f["family"] == family and (FONT_DIR / f["file"]).exists():
            return FONT_DIR / f["file"]
    return None


def missing() -> list[str]:
    return [f["family"] for f in manifest() if not (FONT_DIR / f["file"]).exists()]


def _trust():
    """일부 파이썬은 컴퓨터의 인증서를 찾지 못한다. 함께 받은 인증서 묶음을 쓴다."""
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def fetch() -> list[str]:
    """없는 글꼴을 받는다. 적어 둔 SHA-256과 다르면 버리고 멈춘다."""
    got = []
    for f in manifest():
        dest = FONT_DIR / f["file"]
        if dest.exists():
            continue
        with urllib.request.urlopen(f["url"], timeout=120, context=_trust()) as r:  # noqa: S310 - 주소는 fonts.json에 적어 둔 것만
            data = r.read()
        if hashlib.sha256(data).hexdigest() != f["sha256"]:
            raise RuntimeError(f"{f['file']}: 받은 파일이 적어 둔 것과 달라요")
        dest.write_bytes(data)
        got.append(f["family"])
    return got
