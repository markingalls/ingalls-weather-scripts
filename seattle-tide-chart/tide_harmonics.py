"""
Astronomical tide prediction from NOAA's published harmonic constituents.

    height(t) = Z0 + sum( f * A * cos(V(t) + u - G) )

A and G (Greenwich phase) come from CO-OPS; V is the equilibrium argument;
f and u are Schureman's (1958) lunar-node corrections, held at their
mid-year value as NOAA does for its tide tables. `python tide_harmonics.py`
checks the result against NOAA's own published extremes for Seattle.
"""
from datetime import datetime, timedelta, timezone

import numpy as np

J2000 = datetime(2000, 1, 1, 12, tzinfo=timezone.utc)
RAD = np.pi / 180


def _astro(t):
    """Mean longitudes (deg): moon s, sun h, lunar perigee p, node N, solar perigee p1."""
    c = (t - J2000).total_seconds() / 86400 / 36525
    return (218.3164591 + 481267.88134236 * c - 0.0013268 * c**2,
            280.46645 + 36000.76983 * c + 0.0003032 * c**2,
            83.3532430 + 4069.0137111 * c - 0.0103238 * c**2,
            125.0445550 - 1934.1361849 * c + 0.0020762 * c**2,
            282.93735 + 1.71953 * c + 0.0004591 * c**2)


def _v(t):
    """Equilibrium argument (deg) per constituent. D = 15 deg per UTC hour."""
    s, h, p, _, p1 = _astro(t)
    D = 15 * (t.hour + t.minute / 60 + t.second / 3600)
    v = {
        "M2": 2*D - 2*s + 2*h, "S2": 2*D, "N2": 2*D - 3*s + 2*h + p,
        "2N2": 2*D - 4*s + 2*h + 2*p, "NU2": 2*D - 3*s + 4*h - p,
        "MU2": 2*D - 4*s + 4*h, "LAM2": 2*D - s + p + 180,
        "L2": 2*D - s + 2*h - p + 180, "T2": 2*D - h + p1,
        "R2": 2*D + h - p1 + 180, "K2": 2*D + 2*h,
        "K1": D + h + 90, "O1": D - 2*s + h - 90, "P1": D - h - 90,
        "Q1": D - 3*s + h + p - 90, "2Q1": D - 4*s + h + 2*p - 90,
        "RHO": D - 3*s + 3*h - p - 90, "J1": D + s + h - p + 90,
        "OO1": D + 2*s + h + 90, "M1": D - s + h + p + 90, "S1": D + 180,
        "M3": 3*D - 3*s + 3*h + 180,
        "MM": s - p, "SSA": 2*h, "SA": h, "MSF": 2*s - 2*h, "MF": 2*s,
    }
    return _compound(v, lambda a, b: a + b, lambda a, n: a * n)


def _compound(x, add, times):
    """Fill in the shallow-water constituents from their parents."""
    m2, s2 = x["M2"], x["S2"]
    x.update({"M4": times(m2, 2), "M6": times(m2, 3), "M8": times(m2, 4),
              "S4": times(s2, 2), "S6": times(s2, 3),
              "MN4": add(m2, x["N2"]), "MS4": add(m2, s2),
              "MK3": add(m2, x["K1"])})
    return x


def _nodal(year):
    """Mid-year (f, u in degrees) per constituent."""
    _, _, p, N, _ = _astro(datetime(year, 7, 2, 12, tzinfo=timezone.utc))
    N = (N % 360)
    if N > 180:
        N -= 360
    N, i, w = N * RAD, 5.145 * RAD, 23.4393 * RAD
    I = np.arccos(np.cos(w) * np.cos(i) - np.sin(w) * np.sin(i) * np.cos(N))
    a = np.arctan(np.cos((w - i) / 2) / np.cos((w + i) / 2) * np.tan(N / 2))
    b = np.arctan(np.sin((w - i) / 2) / np.sin((w + i) / 2) * np.tan(N / 2))
    xi, nu = N - a - b, a - b
    sI, s2I = np.sin(I), np.sin(2 * I)
    nup = np.arctan2(s2I * np.sin(nu), s2I * np.cos(nu) + 0.3347)
    nupp = np.arctan2(sI**2 * np.sin(2 * nu), sI**2 * np.cos(2 * nu) + 0.0727) / 2
    P = p * RAD - xi
    t2 = np.tan(I / 2) ** 2

    f_m2, u_m2 = np.cos(I / 2) ** 4 / 0.9154, 2 * xi - 2 * nu
    f_o1, u_o1 = sI * np.cos(I / 2) ** 2 / 0.3800, 2 * xi - nu
    Q = np.arctan2(0.483 * np.sin(P), np.cos(P))
    R = np.arctan2(np.sin(2 * P), 1 / (6 * t2) - np.cos(2 * P))
    fu = {k: (1.0, 0.0) for k in ("S2", "T2", "R2", "P1", "S1", "SSA", "SA")}
    fu.update({k: (f_m2, u_m2) for k in ("M2", "N2", "2N2", "NU2", "MU2", "LAM2")})
    fu.update({k: (f_o1, u_o1) for k in ("O1", "Q1", "2Q1", "RHO")})
    fu.update({
        "K1": (np.sqrt(0.8965 * s2I**2 + 0.6001 * s2I * np.cos(nu) + 0.1006), -nup),
        "K2": (np.sqrt(19.0444 * sI**4 + 2.7702 * sI**2 * np.cos(2 * nu) + 0.0981), -2 * nupp),
        "J1": (s2I / 0.7214, -nu),
        "OO1": (sI * np.sin(I / 2) ** 2 / 0.0164, -2 * xi - nu),
        "M1": (f_o1 * np.sqrt(2.310 + 1.435 * np.cos(2 * P)), xi - nu + Q - p * RAD),
        "L2": (f_m2 * np.sqrt(1 - 12 * t2 * np.cos(2 * P) + 36 * t2**2), u_m2 - R),
        "M3": (np.cos(I / 2) ** 6 / 0.8758, 1.5 * u_m2),
        "MM": ((2 / 3 - sI**2) / 0.5021, 0.0),
        "MF": (sI**2 / 0.1578, -2 * xi),
        "MSF": (f_m2, -u_m2),
    })
    fu = _compound(fu, lambda a, b: (a[0] * b[0], a[1] + b[1]),
                   lambda a, n: (a[0] ** n, a[1] * n))
    fu["2MK3"] = (fu["M4"][0] * fu["K1"][0], fu["M4"][1] - fu["K1"][1])
    fu["2SM2"] = (f_m2, -u_m2)
    return {k: (f, u / RAD) for k, (f, u) in fu.items()}


def predict(times, constituents, z0):
    """Tide heights at tz-aware UTC `times`, in the constituents' own units.

    constituents: CO-OPS `HarmonicConstituents` list; z0: MSL above datum.
    """
    nodal = {}
    out = []
    for t in times:
        if t.year not in nodal:
            nodal[t.year] = _nodal(t.year)
        fu = nodal[t.year]
        v = _v(t)
        v["2MK3"] = v["M4"] - v["K1"]
        v["2SM2"] = v["S4"] - v["M2"]
        out.append(z0 + sum(
            fu[c["name"]][0] * c["amplitude"]
            * np.cos((v[c["name"]] + fu[c["name"]][1] - c["phase_GMT"]) * RAD)
            for c in constituents if c["amplitude"]))
    return np.array(out)


if __name__ == "__main__":
    from fetch_tide import fetch_datums, fetch_harmonics
    raw, datums = fetch_datums("9447130")
    cons = fetch_harmonics("9447130")
    for kind, pick in (("LAT", np.argmin), ("HAT", np.argmax)):
        want_t = datetime.strptime(raw[f"{kind}date"] + raw[f"{kind}time"],
                                   "%Y%m%d%H:%M").replace(tzinfo=timezone.utc)
        ts = [want_t + timedelta(minutes=6 * k) for k in range(-60, 61)]
        z = predict(ts, cons, datums["MSL"] - datums["MLLW"])
        k = pick(z)
        print(f"{kind}: NOAA {raw[kind] - datums['MLLW']:.2f} ft {want_t:%Y-%m-%d %H:%M}Z"
              f" | computed {z[k]:.2f} ft {ts[k]:%H:%M}Z")
