#!/usr/bin/env python3
"""Download a highway shield from Wikimedia Commons into assets/shields/.

    python fetch_shield.py US-97            # -> assets/shields/us-97.png
    python fetch_shield.py I-82 WA-410 US-395
    python fetch_shield.py OR-35 --file "OR 35.svg"   # name the Commons file yourself

Commons file names guessed by prefix: I-N -> "I-N.svg", US-N -> "US N.svg",
WA-N -> "WA-N.svg", OR-N -> "OR N.svg", ID-N -> "Idaho N.svg". If a guess is
wrong, look the shield up on its Wikipedia route article and pass --file.
"""
import argparse
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from io import BytesIO
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
UA = {"User-Agent": "pass-snow-graphic/1.0"}
PATTERNS = {"i": "I-{n}.svg", "us": "US {n}.svg", "wa": "WA-{n}.svg",
            "or": "OR {n}.svg", "id": "Idaho {n}.svg"}


def get(url, timeout=60):
    """GET with backoff: Commons answers 429 when hit a few times quickly."""
    for wait in (0, 5, 15, 40):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
    raise SystemExit("Wikimedia keeps answering 429 (too many requests); try again in a minute")


def commons_name(shield):
    m = re.fullmatch(r"([a-z]+)[\s-]*(\w+)", shield.lower())
    if not m or m.group(1) not in PATTERNS:
        raise SystemExit(f"Can't guess the Commons file for {shield!r}; pass --file")
    return PATTERNS[m.group(1)].format(n=m.group(2).upper())


def fetch(shield, filename, size=512):
    q = urllib.parse.urlencode({"action": "query", "titles": f"File:{filename}", "prop": "imageinfo",
                                "iiprop": "url", "iiurlwidth": 960, "format": "json"})
    page = next(iter(json.loads(get(f"https://commons.wikimedia.org/w/api.php?{q}"))["query"]["pages"].values()))
    if "imageinfo" not in page:
        raise SystemExit(f"Commons has no File:{filename} (for {shield}); pass --file")
    im = Image.open(BytesIO(get(page["imageinfo"][0]["thumburl"]))).convert("RGBA")
    # Pad to a square so build_graphic.py can scale it without distortion
    side = max(im.size)
    sq = Image.new("RGBA", (side, side))
    sq.alpha_composite(im, ((side - im.width) // 2, (side - im.height) // 2))
    out = HERE / "assets" / "shields" / (re.sub(r"[^a-z0-9]+", "-", shield.lower()).strip("-") + ".png")
    sq.resize((size, size), Image.LANCZOS).save(out, optimize=True)
    print(f"{shield}: File:{filename} -> {out.relative_to(HERE)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("shields", nargs="+", help="e.g. US-97 I-82 WA-410")
    ap.add_argument("--file", help="exact Commons file name (only with one shield)")
    a = ap.parse_args()
    if a.file and len(a.shields) > 1:
        raise SystemExit("--file goes with a single shield")
    for s in a.shields:
        fetch(s, a.file or commons_name(s))


if __name__ == "__main__":
    main()
