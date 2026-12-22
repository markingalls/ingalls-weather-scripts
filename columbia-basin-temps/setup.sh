#!/bin/bash
# Run once when a Claude Code cloud session starts.
# cartopy needs GDAL, and cfgrib/eccodes (GRIB2 decoding for hrrr/ecmwf-ifs/
# ecmwf-aifs) needs libeccodes, both at the system level -- only installs
# via apt, not pip.
set -e

apt-get update
apt-get install -y gdal-bin libeccodes0 libeccodes-dev

pip install -r requirements.txt

# Poppins isn't packaged for apt -- pull it from Google's font repo.
mkdir -p /usr/share/fonts/truetype/google-fonts
for f in Poppins-Regular Poppins-Medium Poppins-SemiBold Poppins-Bold; do
  if [ ! -f "/usr/share/fonts/truetype/google-fonts/${f}.ttf" ]; then
    curl -fsSL -o "/usr/share/fonts/truetype/google-fonts/${f}.ttf" \
      "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/${f}.ttf"
  fi
done
