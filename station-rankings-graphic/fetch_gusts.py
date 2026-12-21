"""Pull today's peak wind gusts for a region preset from api.weather.gov and
write a station-rankings card JSON (see README.md, "Fetching peak gusts").

    python fetch_gusts.py                       # columbia-basin, today so far
    python fetch_gusts.py --preset columbia-basin --date 2026-12-21 -o gusts.json
    python build_graphic.py gusts.json

Station picking (CLAUDE.md, "Station rankings card: picking stations"):
- stations in the preset's counties only (from each station's NWS county);
- each station's peak is the larger of its reported gusts and the METAR
  "PK WND" remark, which catches peaks between the 5-minute obs;
- for today, stations that could make the card are also checked against
  MesoWest's station table ("Max Since 0:00" gust), which fills the gaps
  api.weather.gov has in some mesonet feeds (e.g. PacifiCorp);
- one station per 10 miles: walking from strongest to weakest, a station
  within 10 miles of one already listed is skipped;
- equal (whole mph) speeds: airports, then other government, then ski
  areas, then utilities, then other, then amateur (CWOP/APRS); still tied,
  the station closer to KPSC wins.
"""
import argparse
import concurrent.futures as cf
import csv
import html
import json
import math
import os
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
API = "https://api.weather.gov"
HEADERS = {"User-Agent": "(ingallswx.com, contact@ingallswx.com)", "Accept": "application/geo+json"}
TZ = ZoneInfo("America/Los_Angeles")
KPSC = (46.2647, -119.1190)
SPACING_MI = 10.0
PK_WND = re.compile(r"\bPK WND (\d{3})(\d{2,3})/(\d{2})?(\d{2})\b")

# (rank in ties, label) by data provider; first match wins.
CLASSES = [
    (0, "NWS", ["ASOS", "AWOS"]),
    (1, "RAWS", ["RAWS"]),
    (1, "ODOT", ["ODOT"]),
    (1, "WSDOT", ["WA DOT"]),
    (1, "ITD", ["ITD"]),
    (1, "USBR", ["AGRIMET"]),
    (1, "USDA-ARS", ["CPCRC"]),
    (1, "Hanford", ["HMMN"]),
    (1, "NRCS", ["SNOTEL", "SCAN"]),
    (1, "NOAA", ["CRN", "HADS", "NOS", "WFO"]),
    (2, "NWAC", ["NWAVAL", "AVALANCHE"]),
    (3, "PacifiCorp", ["PACIFICORP"]),
    (3, "Avista", ["AVISTA"]),
    (3, "PGE", ["PGN"]),
    (5, "CWOP", ["APRSWXNET"]),
]
AMATEUR_ID = re.compile(r"^([CDEFG]\d{4}|AX\d{3}|APRS_)")


def classify(sid, providers):
    p = " ".join(providers).upper()
    if re.fullmatch(r"K[A-Z0-9]{3}", sid):
        return 0, "NWS"
    for rank, label, keys in CLASSES:
        if any(k in p for k in keys):
            return rank, label
    if AMATEUR_ID.match(sid):
        return 5, "CWOP"
    return 4, (providers[-1].split(":")[-1] if providers else "Other")


def miles(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 3958.8 * math.asin(math.sqrt(h))


def get(url, **params):
    for attempt in range(4):
        try:
            r = requests.get(url, params=params or None, headers=HEADERS, timeout=60)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return None
        except requests.RequestException:
            pass
    return None


def preset_stations(preset):
    out = []
    url = f"{API}/stations?state={','.join(preset['states'])}&limit=500"
    while url:
        j = get(url)
        if not j or not j["features"]:
            break
        for f in j["features"]:
            p = f["properties"]
            county = (p.get("county") or "").rsplit("/", 1)[-1]
            if county not in preset["counties"]:
                continue
            lon, lat = f["geometry"]["coordinates"]
            out.append(dict(id=p["stationIdentifier"], name=p["name"], lat=lat, lon=lon,
                            elev_m=(p.get("elevation") or {}).get("value"), county=county,
                            providers=p.get("dataProviders") or [p.get("provider") or ""]))
        url = j.get("pagination", {}).get("next")
    return out


def to_mph(q):
    v = (q or {}).get("value")
    if v is None:
        return None
    unit = q.get("unitCode", "")
    if unit.endswith("km_h-1"):
        return v / 1.609344
    if unit.endswith("m_s-1"):
        return v * 2.236936
    if unit.endswith("kn") or unit.endswith("kt"):
        return v * 1.150779
    return v / 1.609344


def peak_gust(station, start, end):
    j = get(f"{API}/stations/{station['id']}/observations",
            start=start.strftime("%Y-%m-%dT%H:%M:%SZ"), end=end.strftime("%Y-%m-%dT%H:%M:%SZ"), limit=500)
    best = None
    for f in (j or {}).get("features", []):
        p = f["properties"]
        t = datetime.fromisoformat(p["timestamp"])
        g = to_mph(p.get("windGust"))
        if g is not None and (best is None or g > best[0]):
            best = (g, t)
        m = PK_WND.search(p.get("rawMessage") or "")
        if m:
            mph = int(m.group(2)) * 1.150779
            hh = int(m.group(3)) if m.group(3) else t.hour
            pt = t.replace(hour=hh, minute=int(m.group(4)), second=0)
            if pt > t:  # minute-only remark from the previous hour
                pt -= timedelta(hours=1)
            if pt >= start and (best is None or mph > best[0]):
                best = (mph, pt)
    return best


MESOWEST = "https://mesowest.utah.edu/cgi-bin/droman/meso_table_mesodyn.cgi"
MW_GUST = re.compile(r"\nWind Gust\n[^\n]*\n([\d.]+) at (\d{1,2}):(\d{2})\n")
MW_DATE = re.compile(r"Most Recent Weather Conditions at: (\d{2})/(\d{2})/(\d{4})")
MW_MARGIN_MPH = 15  # check MesoWest for stations within this much of the cutoff


def mesowest_max_today(sid, day):
    """(mph, local datetime) of today's peak gust from MesoWest's station
    table ("Max Since 0:00"), or None. Only meaningful for today."""
    try:
        r = requests.get(MESOWEST, params=dict(stn=sid, unit=0, time="LOCAL", day1=0, hour1="00",
                                               hours=24, past=0, order=1),
                         headers={"User-Agent": HEADERS["User-Agent"]}, timeout=60)
    except requests.RequestException:
        return None
    if r.status_code != 200 or "Max Since 0:00" not in r.text:
        return None
    text = html.unescape(re.sub(r"<[^>]+>", "\n", r.text))
    text = "\n" + "\n".join(l.strip() for l in text.splitlines() if l.strip()) + "\n"
    d = MW_DATE.search(text)
    m = MW_GUST.search(text)
    if not d or not m or (int(d.group(3)), int(d.group(1)), int(d.group(2))) != (day.year, day.month, day.day):
        return None
    t = datetime(day.year, day.month, day.day, int(m.group(2)), int(m.group(3)), tzinfo=TZ)
    return float(m.group(1)), t


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preset", default="columbia-basin")
    ap.add_argument("--date", help="local date, YYYY-MM-DD (default today); window is 00:00 to now or 24:00")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--all-csv", help="also write every station's peak, rank order and skip reason here")
    ap.add_argument("-o", "--output", help="card JSON path (default examples/<preset>-gusts-<date>.json)")
    args = ap.parse_args()

    presets = json.load(open(os.path.join(HERE, "presets.json")))
    preset = presets[args.preset]
    with open(os.path.join(HERE, "station_names.csv"), newline="") as f:
        names = {r["id"].strip(): r["name"].strip() for r in csv.DictReader(f) if r.get("id")}

    now = datetime.now(TZ)
    day = datetime.strptime(args.date, "%Y-%m-%d").date() if args.date else now.date()
    start_l = datetime(day.year, day.month, day.day, tzinfo=TZ)
    end_l = min(now, start_l + timedelta(days=1))
    start, end = start_l.astimezone(timezone.utc), end_l.astimezone(timezone.utc)

    stations = preset_stations(preset)
    print(f"{len(stations)} stations in {args.preset}; fetching obs {start_l:%Y-%m-%d %H:%M}-{end_l:%H:%M} {end_l:%Z}")
    with cf.ThreadPoolExecutor(8) as ex:
        peaks = list(ex.map(lambda s: peak_gust(s, start, end), stations))

    if day == now.date():
        known = sorted((pk[0] for pk in peaks if pk), reverse=True)
        floor = (known[args.limit - 1] if len(known) >= args.limit else 0) - MW_MARGIN_MPH
        # stations near the cutoff, plus stations api.weather.gov gave no gust for
        check = [i for i, (s, pk) in enumerate(zip(stations, peaks))
                 if (pk is None or pk[0] >= floor) and not re.fullmatch(r"K[A-Z0-9]{3}", s["id"])]
        print(f"checking {len(check)} stations against MesoWest (gusts >= {floor:.0f} mph or none)")
        with cf.ThreadPoolExecutor(4) as ex:
            mw = list(ex.map(lambda i: mesowest_max_today(stations[i]["id"], day), check))
        for i, m in zip(check, mw):
            if m and (peaks[i] is None or m[0] > peaks[i][0] + 0.5):
                old = f"{peaks[i][0]:.0f}" if peaks[i] else "none"
                if m[0] >= floor + MW_MARGIN_MPH - 5:
                    print(f"  MesoWest {stations[i]['id']:7s} {m[0]:.0f} mph at {m[1]:%H:%M} (api.weather.gov: {old})")
                peaks[i] = (m[0], m[1], "MesoWest")
    else:
        print("past date: MesoWest's daily max only covers today, so it isn't checked")

    rows = []
    for s, pk in zip(stations, peaks):
        if not pk:
            continue
        rank, label = classify(s["id"], s["providers"])
        rows.append(dict(s, mph=round(pk[0]), time=pk[1], cls=rank, source=label,
                         via=pk[2] if len(pk) > 2 else "api.weather.gov",
                         d_psc=miles((s["lat"], s["lon"]), KPSC)))
    rows.sort(key=lambda r: (-r["mph"], r["cls"], r["d_psc"]))

    picked = []
    for r in rows:
        if len(picked) == args.limit:
            r["status"] = "below cutoff"
            continue
        near = next((p for p in picked if miles((r["lat"], r["lon"]), (p["lat"], p["lon"])) < SPACING_MI), None)
        if near:
            d = miles((r["lat"], r["lon"]), (near["lat"], near["lon"]))
            r["status"] = f"within {d:.1f} mi of {near['id']}"
            print(f"  skip {r['id']:7s} {r['mph']:3d} {r['name']} ({d:.1f} mi from {near['id']})")
            continue
        r["status"] = "listed"
        picked.append(r)

    if args.all_csv:
        with open(args.all_csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "name", "county", "source", "mph", "time", "via", "status"])
            for r in rows:
                w.writerow([r["id"], r["name"], preset["counties"][r["county"]], r["source"], r["mph"],
                            r["time"].astimezone(TZ).strftime("%H:%M"), r["via"], r["status"]])

    entries = []
    for r in picked:
        name = names.get(r["id"]) or re.sub(r"^[A-Z]{1,2}\d{4} ", "", r["name"]).title()  # drop CWOP "DW5434 " prefix
        ft = f"{round(r['elev_m'] * 3.28084 / 10) * 10:,} ft · " if r["elev_m"] is not None else ""
        t = r["time"].astimezone(TZ)
        entries.append({"name": name, "id": r["id"],
                        "detail": f"{preset['counties'][r['county']]} · {r['source']} · {ft}{t:%H:%M %Z}",
                        "value": r["mph"]})
        print(f"{r['id']:7s} {r['mph']:3d} mph  {t:%H:%M}  {r['source']:10s} {name}")

    end_txt = "24:00" if end_l == start_l + timedelta(days=1) else f"{end_l:%H:%M}"
    card = {
        "metric": "wind_gust", "units": "mph",
        "kicker": preset["kicker"],
        "title": "Peak Wind Gusts Today" if day == now.date() else "Peak Wind Gusts",
        "subtitle": f"Strongest gusts 00:00\u2013{end_txt} {end_l:%Z} · {start_l:%A, %B} {start_l.day}",
        "footer": "Source: NWS + MesoWest" if any(r["via"] == "MesoWest" for r in picked) else "Source: NWS",
        "scale_note": "",
        "entries": entries,
    }
    out = args.output or os.path.join(HERE, "examples", f"{args.preset}-gusts-{day}.json")
    with open(out, "w") as f:
        json.dump(card, f, indent=2, ensure_ascii=False)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
