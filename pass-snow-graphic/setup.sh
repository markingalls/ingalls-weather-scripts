#!/bin/bash
# One-time setup: Pillow, plus the Roboto font the Canva design uses
# (Google's variable Roboto; build_graphic.py picks Regular/Bold weights).
set -e
pip install -r "$(dirname "$0")/requirements.txt"
mkdir -p /usr/share/fonts/truetype/google-fonts
F="/usr/share/fonts/truetype/google-fonts/Roboto[wdth,wght].ttf"
if [ ! -f "$F" ]; then
  curl -sSL -o "$F" \
    "https://raw.githubusercontent.com/google/fonts/main/ofl/roboto/Roboto%5Bwdth,wght%5D.ttf"
fi
