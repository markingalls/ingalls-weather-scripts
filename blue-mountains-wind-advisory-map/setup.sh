#!/bin/bash
# Run once when a Claude Code cloud session starts. Installs the Python
# packages, plus the two fonts: Poppins (titles, labels) and DejaVu Sans
# Mono (the advisory text; see README for why).
set -e
cd "$(dirname "$0")"

pip install -r requirements.txt

mkdir -p /usr/share/fonts/truetype/google-fonts
for f in Poppins-Regular Poppins-SemiBold; do
  if [ ! -f "/usr/share/fonts/truetype/google-fonts/${f}.ttf" ]; then
    curl -sSL -o "/usr/share/fonts/truetype/google-fonts/${f}.ttf" \
      "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/${f}.ttf"
  fi
done
if [ ! -f /usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf ]; then
  apt-get update && apt-get install -y fonts-dejavu-core
fi
