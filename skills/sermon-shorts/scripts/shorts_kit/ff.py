"""ffmpeg를 찾는다. 컴퓨터에 깔린 것은 자막을 입히지 못할 수 있어 함께 받은 것을 먼저 쓴다."""
import os
import re
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path


@lru_cache
def exe() -> str:
    if os.environ.get("SHORTS_FFMPEG"):
        return os.environ["SHORTS_FFMPEG"]
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        found = shutil.which("ffmpeg")
        if not found:
            raise RuntimeError("ffmpeg를 찾지 못했다")
        return found


def info(path: Path) -> dict:
    """영상의 크기, 길이, 소리가 있는지."""
    err = subprocess.run([exe(), "-hide_banner", "-i", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    size = re.search(r"Video:.*?\b(\d{2,5})x(\d{2,5})\b", err)
    d = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    if not size or not d:
        raise RuntimeError(f"영상으로 읽지 못했다: {path.name}")
    w, h = int(size[1]), int(size[2])
    if re.search(r"rotate\s*:\s*(90|270)|rotation of -?(90|270)", err):
        w, h = h, w
    return {"width": w, "height": h, "duration": int(d[1]) * 3600 + int(d[2]) * 60 + float(d[3]), "audio": "Audio:" in err}
