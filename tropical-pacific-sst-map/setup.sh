#!/bin/bash
# Run once when a Claude Code cloud session starts.
# cartopy needs GDAL at the system level, which only installs via apt.
apt-get update
apt-get install -y gdal-bin
# Poppins isn't packaged for apt, so it's fetched from google/fonts.
set -e

pip install -r requirements.txt

mkdir -p /usr/share/fonts/truetype/google-fonts
for f in Poppins-Regular Poppins-Medium Poppins-SemiBold Poppins-Bold; do
  if [ ! -f "/usr/share/fonts/truetype/google-fonts/${f}.ttf" ]; then
    curl -sSL -o "/usr/share/fonts/truetype/google-fonts/${f}.ttf" \
      "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/${f}.ttf"
  fi
done
