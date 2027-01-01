"""Ingalls Weather question card: a square post with one big question, the
logo and "Ingalls Weather" on the logo's sage background (see README.md).

    python build_graphic.py "What was your favorite weather event of *2026?*"

*Asterisks* mark the words shown in blue. Lines break automatically at the
largest size that fits; put | in the text to choose the breaks yourself.
"""
import argparse
import functools
import os
import re

from PIL import Image, ImageChops, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
LOGO_PATH = os.path.join(HERE, "..", "assets", "ingalls_weather_logo.png")
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"

# Colors sampled from the logo.
BG = (224, 234, 222)
INK = (15, 48, 56)
ACCENT = (26, 120, 168)

# Layout on a 1080 px square, saved at 2x (2160 px).
S = 2
SIZE = 1080
LEFT, RIGHT = 84, 996
TEXT_TOP, TEXT_BOTTOM = 104, 640  # top of first capitals, last baseline + descenders
MAX_PT, MIN_PT = 126, 56
LEADING = 1.1
TRACKING = -0.025  # of the font size
LOGO_BOX = (60, 40, 870, 930)  # trims the logo file's dark right edge
LOGO_H, LOGO_RIGHT, LOGO_BOTTOM = 352, 1020, 1024
NAME_PT, NAME_BASELINE = 42, 988


def font(name, px):
    path = os.path.join(FONT_DIR, f"Poppins-{name}.ttf")
    if not os.path.exists(path):
        raise SystemExit(f"missing {path} -- run ./setup.sh")
    return ImageFont.truetype(path, px)


def parse(text):
    """Text -> list of forced lines, each a list of words; a word is a list
    of (character, is_accent)."""
    if text.count("*") % 2:
        raise SystemExit("unpaired * -- accent words go between two asterisks")
    lines, accent = [[[]]], False
    for ch in re.sub(r"\s*\|\s*", "|", " ".join(text.split())):
        if ch == "*":
            accent = not accent
        elif ch == "|":
            lines.append([[]])
        elif ch == " ":
            lines[-1].append([])
        else:
            lines[-1][-1].append((ch, accent))
    lines = [[w for w in line if w] for line in lines]
    lines = [line for line in lines if line]
    if not lines:
        raise SystemExit("no text")
    return lines


def join(words):
    out = list(words[0])
    for w in words[1:]:
        out += [(" ", False)] + w
    return out


def positions(chars, f):
    """x of each character (kerned and tracked), plus the line width."""
    xs, x = [], 0.0
    for i, (ch, _) in enumerate(chars):
        xs.append(x)
        if i + 1 < len(chars):
            nxt = chars[i + 1][0]
            x += f.getlength(ch + nxt) - f.getlength(nxt) + TRACKING * f.size
        else:
            x += f.getlength(ch)
    return xs, x


def break_lines(widths, n, k, limit):
    """Split n words into k lines no wider than limit, as evenly as possible;
    the last line may run short. widths(a, b) is the width of words a..b-1.
    Returns [(a, b), ...] or None."""
    best = {0: (0.0, [])}  # words used so far -> (cost, lines)
    for i in range(k):
        last, nxt = i == k - 1, {}
        for a, (cost, lines) in best.items():
            for b in range(a + 1, n + 1):
                w = widths(a, b)
                if w > limit:
                    break
                if last and b < n:
                    continue
                c = cost + (0.25 if last else 1) * (limit - w) ** 2
                if b not in nxt or c < nxt[b][0]:
                    nxt[b] = (c, lines + [(a, b)])
        best = nxt
    return best[n][1] if n in best else None


def layout(forced, manual):
    """(font size, lines): the largest type that fits, in the fewest lines."""
    ref = font("Bold", 1000)
    words = forced[0]

    @functools.lru_cache(maxsize=None)
    def widths(a, b):
        return positions(join(words[a:b]), ref)[1] / 1000

    for pt in range(MAX_PT, MIN_PT - 1, -1):
        limit = (RIGHT - LEFT) / pt
        # Capitals are 0.70 em tall and descenders 0.21 em deep.
        max_lines = int(((TEXT_BOTTOM - TEXT_TOP) / pt - 0.91) / LEADING) + 1
        if manual:
            lines = [join(line) for line in forced]
            if len(lines) <= max_lines and all(positions(c, ref)[1] / 1000 <= limit for c in lines):
                return pt, lines
            continue
        for k in range(1, min(max_lines, len(words)) + 1):
            spans = break_lines(widths, len(words), k, limit)
            if spans:
                return pt, [join(words[a:b]) for a, b in spans]
    raise SystemExit(f"text is too long to fit at {MIN_PT} px type; shorten it"
                     + (" or change the | breaks" if manual else ""))


def paste_logo(img):
    logo = Image.open(LOGO_PATH).convert("RGB").crop(LOGO_BOX)
    h = LOGO_H * S
    w = round(h * logo.width / logo.height)
    logo = logo.resize((w, h), Image.LANCZOS)
    # Fade the edges so the logo's own background melts into the card's.
    fade = round(0.03 * h)
    gx = Image.new("L", (w, 1))
    gx.putdata([min(255, 255 * min(x, w - 1 - x) // fade) for x in range(w)])
    gy = Image.new("L", (1, h))
    gy.putdata([min(255, 255 * min(y, h - 1 - y) // fade) for y in range(h)])
    mask = ImageChops.multiply(gx.resize((w, h)), gy.resize((w, h)))
    img.paste(logo, (LOGO_RIGHT * S - w, LOGO_BOTTOM * S - h), mask)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("text", help="the question; *blue words*, | for a line break")
    p.add_argument("-o", "--output", help="PNG path (default: output/<text>.png)")
    args = p.parse_args()

    forced = parse(args.text)
    pt, lines = layout(forced, "|" in args.text)

    img = Image.new("RGB", (SIZE * S, SIZE * S), BG)
    paste_logo(img)
    d = ImageDraw.Draw(img)
    f = font("Bold", pt * S)
    for i, chars in enumerate(lines):
        y = (TEXT_TOP + 0.70 * pt + i * LEADING * pt) * S
        for (ch, accent), x in zip(chars, positions(chars, f)[0]):
            d.text((LEFT * S + x, y), ch, font=f, fill=ACCENT if accent else INK, anchor="ls")
    d.text((LEFT * S, NAME_BASELINE * S), "Ingalls Weather", font=font("SemiBold", NAME_PT * S),
           fill=INK, anchor="ls")

    slug = re.sub(r"[^a-z0-9]+", "-", re.sub(r"[*'’]", "", args.text.lower())).strip("-")[:60].strip("-")
    out = args.output or os.path.join(HERE, "output", f"{slug or 'question'}.png")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    img.save(out)
    print(f"saved {out} ({pt} px type, {len(lines)} lines)")


if __name__ == "__main__":
    main()
