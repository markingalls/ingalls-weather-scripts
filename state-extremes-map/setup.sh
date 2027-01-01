#!/bin/bash
# One-time setup: Python packages, plus Poppins (not packaged for apt, so it's
# pulled from Google's font repo, same as hermiston-station-graphics).
set -e
pip install -r "$(dirname "$0")/requirements.txt"
mkdir -p /usr/share/fonts/truetype/google-fonts
for f in Poppins-Regular Poppins-SemiBold Poppins-Bold; do
  if [ ! -f "/usr/share/fonts/truetype/google-fonts/${f}.ttf" ]; then
    curl -sSL -o "/usr/share/fonts/truetype/google-fonts/${f}.ttf" \
      "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/${f}.ttf"
  fi
done
