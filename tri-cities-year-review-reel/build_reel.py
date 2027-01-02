"""
Year-in-review "year clock" reels: 1080x1920 MP4s in the style of
tri-cities-equal-temp-reel, one per piece. A hand runs clockwise from Jan 1
and uncovers one wedge per day; the finished wheel then holds with the year's
summary.

    python3 build_reel.py                 # every piece
    python3 build_reel.py high precip     # just these
    python3 build_reel.py --still         # final frame of each, PNG only

Pieces: high, low, mean, records, precip, sun
"""
import argparse
import calendar
import importlib.util
import json
import os
import subprocess
from datetime import date

import matplotlib
matplotlib.use("Agg")
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.patches import Circle, Wedge

HERE = os.path.dirname(os.path.abspath(__file__))
# Layout, fonts, ink and the temperature color table come straight from the
# first reel, so the two can't drift apart.
_spec = importlib.util.spec_from_file_location(
    "equal_temp", os.path.join(HERE, "..", "tri-cities-equal-temp-reel", "build_reel.py"))
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)
X, Y, WF, HF = S.X, S.Y, S.WF, S.HF
INK, INK2, RULE, BG = S.INK, S.INK_SECONDARY, S.RULE, S.BG
W_PX, H_PX, DPI = S.W_PX, S.H_PX, S.DPI

PIECES = ["high", "low", "mean", "records", "precip", "sun"]
STATION = "Pasco / Tri-Cities Airport, Washington"

# "Nothing happened" gray: dry days and near-normal temperatures. Not white, so
# those days still read as filled-in slices.
CALM = "#e3e4e5"
# Departure colors: same stops, in deg F, as tri-cities-jja/build_calendar.py,
# with the gray in place of white at normal
DEP_CMAP = LinearSegmentedColormap.from_list("dep", [
    (0.000, "#5b2c83"), (0.250, "#3f6fb3"), (0.500, CALM),
    (0.667, "#e5822a"), (0.833, "#c0272d"), (1.000, "#6e1423")])
DEP_NORM = Normalize(-15, 15, clip=True)
RAIN_CMAP = LinearSegmentedColormap.from_list(
    "rain", [(0, CALM), (0.02, "#cfe3d1"), (0.10, "#a3d5ab"), (0.30, "#4fb286"), (0.54, "#1f8a99"), (0.78, "#1f5fa8"), (1, "#33307f")])
SUN_CMAP = LinearSegmentedColormap.from_list(
    "sun", ["#5d6878", "#a9b0b8", "#f6e6a8", "#f8c437", "#ee8f00"])
SUN_MAX = 16.0      # longest day is 15.8 h
GROUP = {"hot": "#c8291f", "cold": "#2563b0", "precip": "#23894a"}
GROUP_NAME = {"hot": "Hot", "cold": "Cold", "precip": "Precip"}


def day_label(iso):
    d = date.fromisoformat(iso)
    return f"{d:%b} {d.day}"


def signed(v, digits=1):
    return f"{'+' if v > 0 else '−' if v < 0 else ''}{abs(v):.{digits}f}"


def vs_normal(diff, unit, hi="above", lo="below"):
    if abs(diff) < 0.05:
        return "right at normal"
    return f"{abs(diff):.1f}{unit} {hi if diff > 0 else lo} normal"


class Piece:
    """One reel. Subclasses fill in the wheel, the scale and the words."""
    title = subtitle = credit = ""
    def __init__(self, year, sun):
        self.y = year
        self.year = year["year"]
        self.days = year["days"]
        self.n = len(self.days)
        self.sun = sun
        self.month = np.array([int(d["date"][5:7]) for d in self.days])
        self.prepare()

    def col(self, name):
        return np.array([np.nan if d[name] is None else d[name] for d in self.days], float)

    def prepare(self): ...
    def draw_days(self, ax): ...          # uncovered by the hand
    def draw_scale(self, fig): ...
    def stops(self): return []            # [(day index, seconds)] where the hand pauses
    def readout(self, i, stop=None): ...  # -> (big text, color, small text); i = last day shown
    def final(self): ...
    def tally(self, fig, i): ...          # per-state extras in the lower strip

    def slices(self, ax, colors):
        """One full center-to-rim slice per day; None leaves the day white."""
        for i, c in enumerate(colors):
            if c is None:
                continue
            # run half a day under the next slice, which paints over it: no
            # pale seams between slices. Not when the next day is blank.
            over = 0.5 if i + 1 < self.n and colors[i + 1] is not None else 0
            ax.add_patch(Wedge((0, 0), 1, 90 - (i + 1 + over) * 360 / self.n, 90 - i * 360 / self.n,
                               facecolor=c, edgecolor="none", lw=0, zorder=2))

    def extreme(self, vals, upto, biggest=True):
        v = vals[:upto + 1]
        k = int(np.nanargmax(v) if biggest else np.nanargmin(v))
        return v[k], day_label(self.days[k]["date"])

    def extreme_all(self, vals, biggest=True):
        """Year's extreme with every date it happened on (up to 2 listed)."""
        v = np.nanmax(vals) if biggest else np.nanmin(vals)
        on = [day_label(self.days[k]["date"]) for k in np.flatnonzero(vals == v)]
        return v, " & ".join(on) if len(on) <= 2 else f"{on[0]} and {len(on) - 1} other days"

    # ---------- frames ----------
    def figure(self, full, i=None, stop=None, final=False):
        fig = plt.figure(figsize=(S.FIG_W, S.FIG_H), dpi=DPI)
        fig.patch.set_facecolor(BG)
        for y, t in zip((0.892, 0.862), self.title):
            fig.text(X(0.07), Y(y), t, fontproperties=S.f_bold, fontsize=19, color=INK)
        for y, t in zip((0.836, 0.820), self.subtitle):
            fig.text(X(0.07), Y(y), t, fontproperties=S.f_reg, fontsize=8.6, color=INK2)

        w = WF(0.86)
        ax = fig.add_axes([0.5 - w / 2, Y(0.335), w, w * S.FIG_W / S.FIG_H])
        ax.set(xlim=(-1.06, 1.06), ylim=(-1.06, 1.06), aspect="equal")
        ax.axis("off")
        ax.add_patch(Circle((0, 0), 1, facecolor=S.PIE_FACE, edgecolor="none", zorder=1))
        if full:
            self.draw_days(ax)
        for m in range(1, 13):
            a = int(np.argmax(self.month == m))
            nd = calendar.monthrange(self.year, m)[1]
            t = np.deg2rad(90 - a * 360 / self.n)
            ax.plot([0, np.cos(t)], [0, np.sin(t)], color=INK, lw=0.9, zorder=4, solid_capstyle="butt")
            t = np.deg2rad(90 - (a + nd / 2) * 360 / self.n)
            ax.text(0.72 * np.cos(t), 0.72 * np.sin(t), S.MONTH_ABBR[m - 1], ha="center", va="center",
                    fontproperties=S.f_med, fontsize=12.5, color=INK, zorder=8,
                    path_effects=[pe.withStroke(linewidth=3, foreground="white")])
        ax.add_patch(Circle((0, 0), 1, facecolor="none", edgecolor=INK, lw=1.3, zorder=6))
        ax.add_patch(Circle((0, 0), 0.018, facecolor=INK, edgecolor="none", zorder=6))

        self.draw_scale(fig)
        if i is not None or final:
            i = self.n - 1 if final else i
            big, color, small = self.final() if final else self.readout(i, stop)
            fig.text(0.5, Y(0.293), big, ha="center", va="center", fontproperties=S.f_bold, fontsize=30,
                     color=color, path_effects=[pe.withStroke(linewidth=1.2, foreground=color)])
            fig.text(0.5, Y(0.241), small, ha="center", va="center", fontproperties=S.f_med,
                     fontsize=10.5, color=INK, linespacing=1.3)
        self.tally(fig, -1 if i is None else i)

        fig.text(0.5, Y(0.104), self.credit, ha="center", fontproperties=S.f_reg, fontsize=7, color=INK2)
        logo = plt.imread(os.path.join(HERE, "..", "assets", "ingalls_weather_logo.png"))
        lw = WF(0.11)
        lax = fig.add_axes([0.5 - lw / 2, Y(0.028), lw, lw * S.FIG_W / S.FIG_H * logo.shape[0] / logo.shape[1]])
        lax.imshow(logo)
        lax.axis("off")
        fig.canvas.draw()
        # wheel geometry in pixels, for the hand and the uncovering mask
        c = ax.transData.transform((0, 0))
        self.center = (c[0], H_PX - c[1])
        self.radius = ax.transData.transform((1, 0))[0] - c[0]
        img = np.asarray(fig.canvas.buffer_rgba())[:, :, :3].copy()
        plt.close(fig)
        return img

    def bar(self, fig, lo, hi, colors, ticks, fmt):
        cax = fig.add_axes([X(0.09), Y(0.172), WF(0.82), HF(0.026)])
        cax.imshow(colors(np.linspace(lo, hi, 512))[None], aspect="auto", extent=[lo, hi, 0, 1])
        cax.set(xlim=(lo, hi), ylim=(0, 1), yticks=[], xticks=ticks)
        cax.set_xticklabels([fmt(t) for t in ticks], fontproperties=S.f_reg, fontsize=8.5, color=INK)
        cax.tick_params(axis="x", color=RULE, length=3)
        for s in cax.spines.values():
            s.set(edgecolor=RULE, linewidth=0.6)
        return cax

    def bar_mark(self, cax, v, text):
        cax.axvline(v, color=INK, lw=1.1)
        cax.text(v, 1.12, text, ha="center", va="bottom", fontproperties=S.f_reg, fontsize=7.5, color=INK2)


class Temp(Piece):
    """Highs or lows: a full slice per day in the temperature's color."""
    def prepare(self):
        self.key, word = {"high": ("maxt", "high"), "low": ("mint", "low")}[self.name]
        self.word = word
        self.v, self.norm = self.col(self.key), self.col(self.key + "_normal")
        self.title = (f"Tri-Cities {self.year}", f"Daily {word.title()} Temperatures")
        self.subtitle = (f"Each slice is one day, colored by its {word} temperature", STATION)
        self.credit = "Data: NWS / NCEI via ACIS — Ingalls Weather"

    def draw_days(self, ax):
        self.slices(ax, [S.temp_color(v) if np.isfinite(v) else None for v in self.v])

    def draw_scale(self, fig):
        lo, hi = 5 * np.floor((np.nanmin(self.v) - 1) / 5), 5 * np.ceil((np.nanmax(self.v) + 1) / 5)
        cax = self.bar(fig, lo, hi, S.temp_color, [t for t in range(-50, 131, 10) if lo <= t <= hi], lambda t: f"{t}°F")
        n = np.nanmean(self.norm)
        self.bar_mark(cax, n, f"1991–2020 average {self.word} {n:.1f}°F")

    def readout(self, i, stop=None):
        m = self.month == self.month[i]
        a = np.nanmean(self.v[m])
        hot = self.name == "high"
        v, d = self.extreme(self.v, i, hot)
        return (f"{a:.0f}°F", S.temp_color(a),
                f"{calendar.month_name[self.month[i]]} average {self.word} (normal {np.nanmean(self.norm[m]):.0f}°F)\n"
                f"{'Hottest' if hot else 'Coldest'} so far: {v:.0f}°F on {d}")

    def final(self):
        a = np.nanmean(self.v)
        h, hd = self.extreme_all(self.v, True)
        c, cd = self.extreme_all(self.v, False)
        names = ("Hottest", "Coolest high") if self.name == "high" else ("Warmest low", "Coldest")
        return (f"{a:.1f}°F", S.temp_color(a),
                f"{self.year} average {self.word}, {vs_normal(a - np.nanmean(self.norm), '°F')}\n"
                f"{names[0]}: {h:.0f}°F, {hd}  •  {names[1]}: {c:.0f}°F, {cd}")


class Mean(Piece):
    """Daily mean minus normal: a full slice per day in the departure's color."""
    title_word = "Warmer or Cooler Than Normal"

    def prepare(self):
        self.v = self.col("avgt") - self.col("avgt_normal")
        self.title = (f"Tri-Cities {self.year}", self.title_word)
        self.subtitle = ("Daily mean temperature compared with the 1991–2020 normal", STATION)
        self.credit = "Data: NWS / NCEI 1991–2020 normals via ACIS — Ingalls Weather"

    def color(self, v):
        return DEP_CMAP(DEP_NORM(v))

    def draw_days(self, ax):
        self.slices(ax, [self.color(v) if np.isfinite(v) else None for v in self.v])

    def draw_scale(self, fig):
        self.bar(fig, -15, 15, self.color, range(-15, 16, 5), lambda t: "Normal" if t == 0 else f"{signed(t, 0)}°F")

    def readout(self, i, stop=None):
        m = self.month == self.month[i]
        a = np.nanmean(self.v[m])
        w, wd = self.extreme(self.v, i)
        return (f"{signed(a)}°F", self.ink(a),
                f"{calendar.month_name[self.month[i]]} compared with normal\n"
                f"Most above normal so far: {signed(w, 0)}°F on {wd}")

    def ink(self, a):
        """Text color: warm or cool, never the scale's pale middle."""
        return "#c0272d" if a > 0.05 else "#3f6fb3" if a < -0.05 else INK

    def final(self):
        a = np.nanmean(self.v)
        w, wd = self.extreme_all(self.v)
        c, cd = self.extreme_all(self.v, False)
        n = int((self.v > 0).sum())
        return (f"{signed(a)}°F", self.ink(a),
                f"{self.year} compared with normal  •  {n} of {self.n} days were warmer\n"
                f"Warmest: {signed(w, 0)}°F, {wd}  •  Coolest: {signed(c, 0)}°F, {cd}")


class Records(Piece):
    """Each record day as a slice: red hot, blue cold, green precip."""
    STOP_S = 2.2
    upto = 999      # last day drawn; render() steps it so each record pops in whole

    def prepare(self):
        self.rec = self.y["records"]
        idx = {d["date"]: i for i, d in enumerate(self.days)}
        for r in self.rec:
            r["i"] = idx[r["date"]]
        self.title = (f"Tri-Cities {self.year}", "Daily Weather Records")
        self.subtitle = (f"Days that set or tied a record, in data back to {self.y['first_year']}", "Tri-Cities Area climate record (now Pasco / Tri-Cities Airport)")
        self.credit = "Data: NWS / NCEI via ACIS — Ingalls Weather"

    def value(self, r):
        return f"{r['value']:.2f}\"" if r["group"] == "precip" else f"{r['value']:.0f}°F"

    def draw_days(self, ax):
        for r in self.rec:
            if r["i"] > self.upto:
                continue
            c = GROUP[r["group"]]
            ax.add_patch(Wedge((0, 0), 1, 90 - (r["i"] + 1) * 360 / self.n, 90 - r["i"] * 360 / self.n,
                               facecolor=c, edgecolor=c, lw=0.4, zorder=5))
            t = np.deg2rad(90 - (r["i"] + 0.5) * 360 / self.n)
            ax.add_patch(Circle((np.cos(t), np.sin(t)), 0.026, facecolor=c, edgecolor="white", lw=0.8, zorder=9))

    def stops(self):
        return [(r["i"], self.STOP_S) for r in self.rec]

    def readout(self, i, stop=None):
        if stop is None:
            return calendar.month_name[self.month[i]], INK, ""
        r = next(r for r in self.rec if r["i"] == stop)
        yrs = " and ".join(map(str, r["old_years"][-2:]))
        old = f"{r['old_value']:.2f}\"" if r["group"] == "precip" else f"{r['old_value']:.0f}°F"
        how = f"Ties {old} in {yrs}" if r["tied"] else f"Old record: {old} in {yrs}"
        return self.value(r), GROUP[r["group"]], f"{r['words']}{' tied' if r['tied'] else ''}, {day_label(r['date'])}\n{how}"

    def final(self):
        n = len(self.rec)
        cold = any(r["group"] == "cold" for r in self.rec)
        return (f"{n} records", INK, f"{sum(r['tied'] for r in self.rec)} tied, {sum(not r['tied'] for r in self.rec)} broken"
                + ("" if cold else f"\nNo cold records in {self.year}"))

    def tally(self, fig, i):
        for k, g in enumerate(("hot", "cold", "precip")):
            x = X(0.2 + 0.3 * k)
            n = sum(r["group"] == g and r["i"] <= min(i, self.upto) for r in self.rec)
            fig.text(x, Y(0.181), str(n), ha="center", va="center", fontproperties=S.f_bold, fontsize=22, color=GROUP[g])
            fig.text(x, Y(0.155), GROUP_NAME[g], ha="center", va="center", fontproperties=S.f_med, fontsize=9.5, color=GROUP[g])


class Precip(Piece):
    """A full slice per day, gray (dry) to dark blue (half an inch)."""
    def prepare(self):
        self.v, self.norm = self.col("pcpn"), self.col("pcpn_normal")
        self.title = (f"Tri-Cities {self.year}", "Daily Precipitation")
        self.subtitle = ("Darker slices are wetter days, gray is dry (rain and melted snow)", STATION)
        self.credit = "Data: NWS / NCEI via ACIS — Ingalls Weather"

    def color(self, v):
        return RAIN_CMAP(np.clip(np.asarray(v) / 0.5, 0, 1))

    def draw_days(self, ax):
        self.slices(ax, [self.color(v) if np.isfinite(v) else None for v in self.v])

    def draw_scale(self, fig):
        self.bar(fig, 0, 0.5, self.color, [0, .1, .2, .3, .4, .5], lambda t: f'{t:g}"')

    def readout(self, i, stop=None):
        m = self.month == self.month[i]
        return (f'{np.nansum(self.v[m]):.2f}"', "#1f5fa8",
                f"{calendar.month_name[self.month[i]]} total (normal {np.nansum(self.norm[m]):.2f}\")\n"
                f"Year so far: {np.nansum(self.v[:i + 1]):.2f}\"")

    def final(self):
        t, n = np.nansum(self.v), np.nansum(self.norm)
        w, wd = self.extreme_all(self.v)
        return (f'{t:.2f}"', "#1f5fa8",
                f"{self.year} total, {100 * t / n:.0f}% of the {n:.2f}\" normal\n"
                f"Wettest: {w:.2f}\", {wd}  •  {int((self.v > 0).sum())} days with 0.01\" or more")


class Sun(Piece):
    """A full slice per day, gray (no sun) to deep gold (16 hours)."""

    def prepare(self):
        by = {d["date"]: d for d in self.sun["days"]}
        self.v = np.array([np.nan if by[d["date"]]["sun_h"] is None else by[d["date"]]["sun_h"] for d in self.days], float)
        self.light = np.array([by[d["date"]]["daylight_h"] for d in self.days])
        self.title = (f"Tri-Cities {self.year}", "Daily Sunshine Hours")
        self.subtitle = ("Each slice is one day, colored by its hours of sunshine", "Estimated from satellite at the Tri-Cities Airport, Pasco")
        self.credit = "Data: NOAA GOES-18 solar radiation — Ingalls Weather"

    def color(self, h):
        return SUN_CMAP(np.asarray(h) / SUN_MAX)

    def draw_days(self, ax):
        self.slices(ax, [self.color(v) if np.isfinite(v) else None for v in self.v])

    def draw_scale(self, fig):
        self.bar(fig, 0, SUN_MAX, self.color, range(0, 17, 4), lambda t: f"{t} h")

    def readout(self, i, stop=None):
        m = (self.month == self.month[i]) & np.isfinite(self.v)
        return (f"{self.v[m].mean():.1f} hours", "#d98a00",
                f"{calendar.month_name[self.month[i]]} average per day\n"
                f"{100 * self.v[m].sum() / self.light[m].sum():.0f}% of possible sunshine")

    def final(self):
        # rounded: it's an estimate
        ok = np.isfinite(self.v)
        sunny = int((self.v[ok] >= 0.9 * self.light[ok]).sum())
        none = int((self.v[ok] < 0.5).sum())
        return (f"~{round(np.nansum(self.v), -2):,.0f} hours", "#d98a00",
                f"{self.year} total, about {100 * self.v[ok].sum() / self.light[ok].sum():.0f}% of possible sunshine\n"
                f"{sunny} days sunny nearly all day  •  {none} days with almost no sun")


CLASSES = {"high": Temp, "low": Temp, "mean": Mean, "records": Records, "precip": Precip, "sun": Sun}


def timeline(piece, fps, sweep_s, lead_s, hold_s):
    """[(days uncovered, stop or None, final?)] per frame."""
    fr = [(0.0, None, False)] * round(lead_s * fps)
    pos, per = 0.0, sweep_s * fps / piece.n
    for i, secs in piece.stops():
        fr += [(x, None, False) for x in np.linspace(pos, i + 1, max(2, round((i + 1 - pos) * per)) + 1)[1:]]
        fr += [(i + 1.0, i, False)] * round(secs * fps)
        pos = i + 1.0
    fr += [(x, None, False) for x in np.linspace(pos, piece.n, round((piece.n - pos) * per) + 1)[1:]]
    return fr + [(float(piece.n), None, True)] * round(hold_s * fps)


def render(piece, out, args):
    final = piece.figure(True, final=True)
    still = os.path.splitext(out)[0] + ".png"
    plt.imsave(still, final)
    if args.still:
        print(f"saved {still}")
        return
    empty = piece.figure(False)
    full = piece.figure(True)
    cx, cy = piece.center
    yy, xx = np.mgrid[0:H_PX, 0:W_PX]
    dx, dy = xx + 0.5 - cx, cy - (yy + 0.5)
    rr = np.hypot(dx, dy)
    ang = np.mod(np.arctan2(dx, dy), 2 * np.pi)        # clockwise from 12
    wheel = rr < piece.radius * 1.06
    top, bot = int(cy - piece.radius * 1.06), int(cy + piece.radius * 1.06) + 1
    ink = np.array([int(INK[k:k + 2], 16) for k in (1, 3, 5)], float)
    lower = {}                                          # words below the wheel, per state

    frames = timeline(piece, args.fps, args.sweep_seconds, args.lead_seconds, args.hold_seconds)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W_PX}x{H_PX}", "-r", str(args.fps), "-i", "-", "-c:v", "libx264", "-preset", "medium",
           "-crf", "17", "-pix_fmt", "yuv420p", "-profile:v", "high", "-threads", "2", "-movflags", "+faststart", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    sl = slice(top, bot)
    E, F, A, R, Wm = (a[sl].astype(float) for a in (empty, full, ang, rr, wheel))
    for x, stop, last in frames:
        if last:
            p.stdin.write(final.tobytes())
            continue
        frame = empty.copy()
        if x > 0:
            i = min(int(np.ceil(x)) - 1, piece.n - 1)
            words = piece.readout(i, stop)
            pops = hasattr(piece, "rec")            # records appear whole, not uncovered
            reached = int(x) - 1 if pops else 0     # last fully passed day
            n_rec = sum(r["i"] <= reached for r in piece.rec) if pops else 0
            key = (words[0], words[2], n_rec)
            if key not in lower:
                if pops:
                    piece.upto = reached
                lower[key] = piece.figure(pops, i, stop)
            frame[bot:] = lower[key][bot:]
            a = x / piece.n * 2 * np.pi
            show = np.clip((a - A) * R + 0.5, 0, 1) * Wm
            if x >= piece.n:
                show = Wm
            f = lower[key][sl].astype(float) if pops else E + (F - E) * show[..., None]
            # the hand
            ddx, ddy = dx[sl], dy[sl]
            along = ddx * np.sin(a) + ddy * np.cos(a)
            off = np.abs(ddx * np.cos(a) - ddy * np.sin(a))
            hand = np.clip(2.1 - off, 0, 1) * (along > 0) * (along < piece.radius)
            if stop is None:
                f += (ink - f) * hand[..., None]
            frame[sl] = f.round().astype(np.uint8)
        p.stdin.write(frame.tobytes())
    p.stdin.close()
    if p.wait():
        raise SystemExit("ffmpeg failed")
    print(f"saved {out} ({len(frames) / args.fps:.1f} s)", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pieces", nargs="*", metavar="piece", help=f"any of: {', '.join(PIECES)} (default: all)")
    ap.add_argument("--year", type=int, default=2026)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--sweep-seconds", type=float, default=15.0, help="time for the hand to go around")
    ap.add_argument("--lead-seconds", type=float, default=0.6, help="empty wheel at the start")
    ap.add_argument("--hold-seconds", type=float, default=4.0, help="finished wheel at the end")
    ap.add_argument("--still", action="store_true", help="only the finished wheel, as PNG")
    args = ap.parse_args()
    for p in args.pieces:
        if p not in PIECES:
            ap.error(f"unknown piece {p!r}; choose from {', '.join(PIECES)}")
    load = lambda n: json.load(open(os.path.join(HERE, "data", f"{n}_{args.year}.json")))
    os.makedirs(os.path.join(HERE, "output"), exist_ok=True)
    for name in args.pieces or PIECES:
        cls = CLASSES[name]
        piece = cls.__new__(cls)
        piece.name = name
        piece.__init__(load("year"), load("sunshine") if name == "sun" else None)
        render(piece, os.path.join(HERE, "output", f"tri_cities_{args.year}_{PIECES.index(name) + 1}_{name}.mp4"), args)


if __name__ == "__main__":
    main()
