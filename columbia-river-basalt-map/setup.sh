#!/bin/bash
# Run once when a Claude Code cloud session starts. Installs the Python
# packages, plus the fonts: Poppins (title, legend) and PT Serif (map labels).
set -e
cd "$(dirname "$0")"

pip install -r requirements.txt

FONT_DIR=/usr/share/fonts/truetype/google-fonts
mkdir -p "$FONT_DIR"
for f in poppins/Poppins-Regular ptserif/PT_Serif-Web-Regular ptserif/PT_Serif-Web-Bold ptserif/PT_Serif-Web-BoldItalic; do
  out="$FONT_DIR/$(basename "$f").ttf"
  if [ ! -f "$out" ]; then
    curl -fsSL -o "$out" "https://raw.githubusercontent.com/google/fonts/main/ofl/${f}.ttf"
  fi
done
