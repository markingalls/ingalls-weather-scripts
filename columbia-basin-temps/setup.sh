#!/bin/bash
# Run once when a Claude Code cloud session starts.
# cartopy needs GDAL, and cfgrib/eccodes (GRIB2 decoding for hrrr/ecmwf-ifs/
# ecmwf-aifs/rtma) needs libeccodes, both at the system level -- only installs
# via apt, not pip. The Poppins fonts used for titles/labels aren't packaged
# for apt, so they're pulled from google/fonts if missing.
set -e

apt-get update
apt-get install -y gdal-bin libeccodes0 libeccodes-dev

pip install -r requirements.txt

mkdir -p /usr/share/fonts/truetype/google-fonts
for f in Poppins-Regular Poppins-Medium Poppins-SemiBold Poppins-Bold; do
  if [ ! -f "/usr/share/fonts/truetype/google-fonts/${f}.ttf" ]; then
    curl -sSL -o "/usr/share/fonts/truetype/google-fonts/${f}.ttf" \
      "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/${f}.ttf"
  fi
done
