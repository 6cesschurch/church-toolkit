#!/bin/sh
# 모든 테스트. 인자는 pytest에 넘긴다
cd "$(dirname "$0")/.." && exec uv run --no-project --with pytest --with pytest-xdist --with python-pptx --with python-docx --with pillow \
  --with pypdfium2 --with numpy --with python-hwpx --with imageio-ffmpeg --with certifi --with "opencv-python-headless<5" pytest -q -p no:cacheprovider -n 4 tests "$@"
