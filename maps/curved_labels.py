"""
Printed-geologic-map lettering, shared by the geology maps: letterspaced
PT Serif set glyph by glyph along smooth curves, plus a boxed callout with an
arrow to a ringed point. The style rules are in ../CLAUDE.md ("Geologic map
labeling").

Every function takes a cartopy GeoAxes whose limits are already final (set
them first; letters are sized in points from the axes' current scale).
Coordinates are (lon, lat). Text runs from the first path point to the last.
"""

import math
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.font_manager as fm
import numpy as np
from matplotlib.patches import FancyBboxPatch, PathPatch, Polygon
from matplotlib.textpath import TextPath
from matplotlib.transforms import Affine2D
from scipy.interpolate import make_interp_spline

FONT_DIR = Path("/usr/share/fonts/truetype/google-fonts")
FONTS = {k: fm.FontProperties(fname=str(FONT_DIR / f"PT_Serif-Web-{v}.ttf"))
         for k, v in {"bold": "Bold", "italic": "BoldItalic", "regular": "Regular"}.items()}
INK, PAPER, DEEP = "#1b1712", "#fdfaf0", "#0c1230"
EM = 100  # glyph outlines are built at this size, then scaled
EDGE_PAD_PT = 3


def meters_per_point(ax):
    y0, y1 = ax.get_ylim()
    height_in = ax.get_position().height * ax.figure.get_figheight()
    return (y1 - y0) / (height_in * 72)


def to_map(ax, lonlats):
    p = np.asarray(lonlats, float)
    return ax.projection.transform_points(ccrs.PlateCarree(), p[:, 0], p[:, 1])[:, :2]


def _arc_length(xy):
    return np.r_[0, np.cumsum(np.hypot(*np.diff(xy, axis=0).T))]


def _advance(text, prop):
    """Width of text including trailing space, with the font's kerning."""
    end = lambda s: TextPath((0, 0), s, size=EM, prop=prop).get_extents().x1
    return end(text + "|") - end("|") if text else 0.0


def curved_text(ax, text, path, size, tracking=0.12, font="bold", light=False, offset=0.0, color=None,
                strong=False, zorder=60):
    """Center text on a smooth curve through path. tracking (letterspacing)
    and offset (a parallel shift, + is above the text) are in ems. light=True is pale
    lettering for dark areas; color overrides the letter color;
    strong=True thickens the outline, for labels over busy relief, hatching or saturated color. Raises ValueError if the text is longer than
    its path or any letter would leave the map frame."""
    prop, mpp = FONTS[font], meters_per_point(ax)
    pts = to_map(ax, path)
    u = _arc_length(pts)
    curve = make_interp_spline(u, pts, k=min(3, len(pts) - 1))(np.linspace(0, u[-1], 3000))
    tangent = np.gradient(curve, axis=0)
    tangent /= np.hypot(*tangent.T)[:, None]
    curve = curve + offset * size * mpp * np.c_[-tangent[:, 1], tangent[:, 0]]
    s = _arc_length(curve)
    at = lambda d: np.array([np.interp(d, s, curve[:, 0]), np.interp(d, s, curve[:, 1])])

    pre = [_advance(text[:i], prop) for i in range(len(text) + 1)]
    scale, gap = size / EM * mpp, tracking * size * mpp
    length = pre[-1] * scale + gap * (len(text) - 1)
    if length > s[-1]:
        raise ValueError(f"{text!r} is {length / s[-1] - 1:.0%} longer than its path")
    start = (s[-1] - length) / 2

    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    pad = EDGE_PAD_PT * mpp
    fill, halo = (PAPER, DEEP) if light else (INK, PAPER)
    fill = color or fill
    halo_style = dict(lw=5.5, alpha=0.92) if strong else dict(lw=2.6, alpha=0.62)
    for i, ch in enumerate(text):
        if ch == " ":
            continue
        width = pre[i + 1] - pre[i]
        mid = start + pre[i] * scale + gap * i + width * scale / 2
        x, y = at(mid)
        dx, dy = at(mid + size * mpp / 2) - at(mid - size * mpp / 2)
        glyph = (Affine2D().translate(-width / 2, 0).scale(scale).rotate(math.atan2(dy, dx)).translate(x, y)
                 .transform_path(TextPath((0, 0), ch, size=EM, prop=prop)))
        box = glyph.get_extents()
        if box.x0 < x0 + pad or box.x1 > x1 - pad or box.y0 < y0 + pad or box.y1 > y1 - pad:
            raise ValueError(f"{text!r} runs off the map at {ch!r}")
        ax.add_patch(PathPatch(glyph, fc="none", ec=halo, joinstyle="round", zorder=zorder, **halo_style))
        ax.add_patch(PathPatch(glyph, fc=fill, ec="none", zorder=zorder + 1))


def callout(ax, title, detail, point, box_center, width_pt=168, height_pt=42, zorder=68):
    """Two-line note on a translucent panel, with an arrow to a ringed point.
    The arrow leaves from whichever side of the panel faces the point.
    Raises ValueError if the text doesn't fit the panel."""
    mpp = meters_per_point(ax)
    (px, py), (bx, by) = to_map(ax, [point, box_center])
    w, h = width_pt * mpp, height_pt * mpp
    renderer = ax.figure.canvas.get_renderer()

    tail = np.array([bx + math.copysign(w / 2, px - bx), by - 0.08 * h])
    v = np.array([px, py]) - tail
    dist = np.hypot(*v)
    v /= dist
    n = np.array([-v[1], v[0]])
    tip, shaft, half, head = dist - 10 * mpp, 1.5 * mpp, 6.5 * mpp, 15 * mpp
    outline = [tail + v * a + n * b for a, b in
               ((0, shaft), (tip - head * 0.85, shaft), (tip - head, half), (tip, 0),
                (tip - head, -half), (tip - head * 0.85, -shaft), (0, -shaft))]
    ax.add_patch(Polygon(outline, fc=INK, ec=PAPER, lw=4, joinstyle="round", zorder=zorder))
    ax.add_patch(Polygon(outline, fc=INK, ec="none", zorder=zorder + 1))

    ax.add_patch(FancyBboxPatch((bx - w / 2, by - h / 2), w, h, boxstyle=f"round,pad=0,rounding_size={5 * mpp}",
                                fc=PAPER, ec=INK, lw=1, alpha=0.80, zorder=zorder + 2))
    for text, prop, size, dy in ((title, FONTS["bold"], 13, 0.19), (detail, FONTS["regular"], 12, -0.21)):
        t = ax.text(bx, by + dy * h, text, fontproperties=prop, fontsize=size, color=INK,
                    ha="center", va="center", zorder=zorder + 4)
        text_pt = t.get_window_extent(renderer).width / ax.figure.dpi * 72
        if text_pt > width_pt - 8:
            raise ValueError(f"{text!r} needs a wider callout box ({text_pt + 16:.0f} pt)")

    ring = dict(marker="o", ls="none", ms=11, mfc="none")
    ax.plot([px], [py], mec=PAPER, mew=4.2, zorder=zorder + 7, **ring)
    ax.plot([px], [py], mec=INK, mew=1.8, zorder=zorder + 8, **ring)
    ax.plot([px], [py], "o", ms=3, color=INK, zorder=zorder + 8)
