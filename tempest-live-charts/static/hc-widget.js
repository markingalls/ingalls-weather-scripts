// Hermiston Tempest live charts. Loaded by widget.html (the WordPress
// Custom HTML block), which supplies the #hc-widget markup and styles.
(function () {
  "use strict";

  var CHART_JS_URL = "https://cdn.jsdelivr.net/npm/chart.js@4.6.3/dist/chart.umd.min.js";
  var CHART_JS_SRI = "sha384-15+MaZPOQzB6LgzespevqKOM2SRE6r5627BhWsFOtm0OQQS0adbw35Gsmt3mxPVE";

  var root = document.getElementById("hc-widget");
  var API = root.getAttribute("data-api");
  var LOGO_URL = root.getAttribute("data-logo");
  var TZ = "America/Los_Angeles";
  var ARCHIVE_DAYS = 5;
  var REFRESH_MS = 5 * 60 * 1000;   // matches the server's 5-minute cache
  var MAX_GAP_S = 6 * 60;           // break lines across station outages
  var FONT = "Poppins, -apple-system, 'Segoe UI', Roboto, sans-serif";

  var BG = "#f7f6f2", INK = "#2b2a26", INK2 = "#5a584f";
  var BLUE = "#1d7db0", GREEN = "#164f29", LOW = "#0b3d91", HIGH = "#a3242b";
  var GRID = "rgba(0,0,0,0.25)";

  // ---------- color tables for the "current" chips (same as the old charts) ----------
  var TEMP_TABLE = [[205.54,[20,1,11]],[220.54,[72,2,42]],[223.31,[114,5,69]],[226.08,[156,7,95]],[228.85,[190,31,133]],[231.62,[216,33,184]],[234.38,[224,94,226]],[237.15,[208,143,208]],[239.92,[198,174,206]],[242.71,[177,149,200]],[245.48,[153,122,186]],[248.25,[120,90,160]],[251.03,[95,67,136]],[253.80,[75,44,128]],[256.57,[52,34,130]],[259.27,[44,54,150]],[262.11,[62,73,174]],[264.88,[79,90,198]],[267.14,[90,128,206]],[269.13,[100,165,214]],[271.11,[94,194,212]],[273.10,[40,142,160]],[275.09,[24,105,120]],[279.06,[28,108,79]],[283.03,[39,132,85]],[286.97,[60,150,83]],[289.74,[112,172,91]],[292.51,[159,190,91]],[295.28,[208,200,84]],[298.05,[204,172,70]],[300.82,[212,146,61]],[303.59,[218,121,35]],[306.36,[208,90,31]],[309.13,[216,59,32]],[311.90,[182,32,7]],[314.67,[142,36,19]],[317.44,[102,23,10]],[320.21,[142,15,54]],[322.98,[194,50,94]],[325.75,[216,120,149]],[332.71,[204,16,171]]];
  var DEW_TABLE = [[183,[0,0,0]],[213,[59,35,0]],[253,[66,50,34]],[273,[122,107,95]],[280,[204,201,199]],[283,[108,176,99]],[291,[16,99,16]],[296,[0,64,18]],[301,[143,143,0]],[308,[179,107,0]]];
  var WIND_TABLE = [[0,[101,99,99]],[3.0024,[89,89,89]],[6.0048,[167,157,81]],[9.0072,[124,105,39]],[14.7634,[86,69,13]],[15.6458,[185,140,44]],[24.5494,[225,24,33]],[32.1373,[137,33,33]],[33.9227,[62,0,71]],[44.7728,[165,71,179]],[66.8671,[225,209,227]],[89.2988,[187,199,118]],[134.1071,[223,251,68]]];
  var PRESSURE_TABLE = [[90000,[196,37,160]],[92000,[230,60,160]],[93000.17,[230,132,236]],[94000.22,[206,82,222]],[95000.28,[147,39,160]],[96000.33,[76,2,100]],[97000.39,[111,34,216]],[98000.44,[191,164,220]],[98800.49,[34,60,176]],[99300,[113,160,196]],[99800,[165,197,226]],[100300,[130,204,135]],[100800,[21,126,24]],[101325,[226,219,123]],[101800,[184,114,51]],[102300,[106,12,12]],[102800,[80,53,25]],[103300,[156,86,86]],[104000.78,[124,25,35]],[105000.83,[82,82,82]],[106000.89,[150,145,145]],[108001,[226,220,220]]];

  function interpColor(v, table) {
    if (v <= table[0][0]) return table[0][1];
    if (v >= table[table.length - 1][0]) return table[table.length - 1][1];
    for (var i = 0; i < table.length - 1; i++) {
      var a = table[i], b = table[i + 1];
      if (v >= a[0] && v <= b[0]) {
        var f = (v - a[0]) / (b[0] - a[0]);
        return [0, 1, 2].map(function (k) { return a[1][k] + f * (b[1][k] - a[1][k]); });
      }
    }
    return table[table.length - 1][1];
  }
  function chipColors(rgb) {
    var lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2];
    return { bg: "rgb(" + rgb.map(Math.round).join(",") + ")", fg: lum > 140 ? "#000" : "#fff" };
  }
  var fToK = function (f) { return (f - 32) * 5 / 9 + 273.15; };
  var mphToMs = function (m) { return m * 0.44704; };
  // ---------- units: data arrives in F / mph / mm / km; the C setting shows
  // C, km/h, mm and km. Pressure (mb) and solar (W/m2) never change. ----------
  function metric() { return state.units === "C"; }
  function tConv(f) { return metric() ? (f - 32) * 5 / 9 : f; }
  function tUnit() { return metric() ? "\u00b0C" : "\u00b0F"; }
  function sConv(mph) { return metric() ? mph * 1.609344 : mph; }
  function sUnit() { return metric() ? "km/h" : "mph"; }
  function toK(v) { return metric() ? v + 273.15 : fToK(v); }        // displayed temp -> K
  function toMs(v) { return metric() ? v / 3.6 : mphToMs(v); }       // displayed speed -> m/s
  function convPts(pts, fn) { return pts.map(function (p) { return p.y === null ? p : { x: p.x, y: fn(p.y) }; }); }
  function vals(pts) { return pts.filter(function (p) { return p.y !== null; }).map(function (p) { return p.y; }); }
  var DIRS = ["N","NNE","NE","ENE","E","ESE","SE","SSE","S","SSW","SW","WSW","W","WNW","NW","NNW"];

  // ---------- time helpers (always 24-hour, station time) ----------
  var fmtHM = new Intl.DateTimeFormat("en-GB", { timeZone: TZ, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  var fmtHour = new Intl.DateTimeFormat("en-GB", { timeZone: TZ, hour: "numeric", hourCycle: "h23" });
  var fmtYMD = new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" });
  var fmtLong = new Intl.DateTimeFormat("en-US", { timeZone: "UTC", month: "long", day: "numeric", year: "numeric" });
  var fmtShort = new Intl.DateTimeFormat("en-US", { timeZone: "UTC", month: "short", day: "numeric" });
  var fmtMonth = new Intl.DateTimeFormat("en-US", { timeZone: "UTC", month: "short", year: "numeric" });
  function hm(sec) { return fmtHM.format(new Date(sec * 1000)); }
  function localHour(sec) { return parseInt(fmtHour.format(new Date(sec * 1000)), 10) % 24; }
  function ymdToUTCDate(ymd) { var p = ymd.split("-"); return new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])); }
  function todayYMD() { return fmtYMD.format(new Date()); }
  function archiveDates() {
    var t = ymdToUTCDate(todayYMD()), out = [];
    for (var n = 1; n <= ARCHIVE_DAYS; n++) {
      var d = new Date(t); d.setUTCDate(d.getUTCDate() - n);
      out.push(d.toISOString().slice(0, 10));
    }
    return out;
  }

  // ---------- data helpers ----------
  function series(obs, key) {
    var t = obs.t, v = obs[key], out = [], prev = null;
    for (var i = 0; i < t.length; i++) {
      if (v[i] === null || v[i] === undefined) continue;
      if (prev !== null && t[i] - prev > MAX_GAP_S) out.push({ x: (prev + t[i]) / 2 * 1000, y: null });
      out.push({ x: t[i] * 1000, y: v[i] });
      prev = t[i];
    }
    return out;
  }
  function smooth(pts, window) {
    // centered moving average over real points (nulls are gap markers, kept as-is)
    var real = pts.filter(function (p) { return p.y !== null; }), half = Math.floor(window / 2), sm = {};
    for (var i = 0; i < real.length; i++) {
      var lo = Math.max(0, i - half), hi = Math.min(real.length, i + half + 1), s = 0;
      for (var j = lo; j < hi; j++) s += real[j].y;
      sm[real[i].x] = s / (hi - lo);
    }
    return pts.map(function (p) { return p.y === null ? p : { x: p.x, y: sm[p.x] }; });
  }
  function extreme(pts, cmp) {
    var best = null;
    pts.forEach(function (p) { if (p.y !== null && (best === null || cmp(p.y, best.y))) best = p; });
    return best;
  }
  // Round an axis range out to a whole number of "nice" steps (1, 2, 5, 10, ...)
  // so the end ticks get labels like the rest instead of odd values.
  function niceAxis(lo, hi, target) {
    var raw = Math.max(hi - lo, 1e-6) / (target || 6), mag = Math.pow(10, Math.floor(Math.log10(raw)));
    var step = [1, 2, 2.5, 5, 10].map(function (m) { return m * mag; }).filter(function (v) { return v >= raw; })[0];
    if (step < 1) step = 1;
    return { min: Math.floor(lo / step) * step, max: Math.ceil(hi / step) * step, step: step };
  }
  function lastReal(pts) { for (var i = pts.length - 1; i >= 0; i--) if (pts[i].y !== null) return pts[i]; return null; }

  // ---------- precipitation: daily rain archive + PRISM normals ----------
  // PRISM 1991-2020 daily precipitation normal (in) at the station, Jan 1 ..
  // Dec 31 of a leap year (366 values), from the "Highland Hills
  // Precipitation" page.
  var NORMALS = [0.044, 0.044, 0.043, 0.043, 0.042, 0.041, 0.039, 0.039, 0.038, 0.038, 0.038, 0.039, 0.04, 0.04, 0.041, 0.04, 0.04, 0.04, 0.039, 0.039, 0.038, 0.038, 0.038, 0.038, 0.038, 0.037, 0.036, 0.035, 0.034, 0.034, 0.033, 0.033, 0.032, 0.032, 0.032, 0.031, 0.031, 0.03, 0.03, 0.03, 0.031, 0.031, 0.031, 0.031, 0.031, 0.031, 0.031, 0.031, 0.031, 0.031, 0.031, 0.031, 0.03, 0.029, 0.028, 0.028, 0.027, 0.027, 0.027, 0.027, 0.027, 0.027, 0.027, 0.027, 0.027, 0.027, 0.027, 0.027, 0.026, 0.026, 0.026, 0.025, 0.025, 0.025, 0.025, 0.026, 0.026, 0.027, 0.027, 0.028, 0.028, 0.028, 0.027, 0.027, 0.027, 0.026, 0.026, 0.026, 0.025, 0.025, 0.024, 0.023, 0.023, 0.022, 0.022, 0.022, 0.023, 0.023, 0.024, 0.024, 0.025, 0.025, 0.025, 0.025, 0.026, 0.026, 0.026, 0.026, 0.026, 0.026, 0.026, 0.026, 0.026, 0.025, 0.025, 0.024, 0.025, 0.025, 0.025, 0.025, 0.025, 0.025, 0.024, 0.023, 0.023, 0.023, 0.023, 0.024, 0.025, 0.027, 0.028, 0.029, 0.03, 0.031, 0.032, 0.033, 0.034, 0.034, 0.034, 0.034, 0.034, 0.033, 0.032, 0.031, 0.03, 0.029, 0.028, 0.028, 0.027, 0.027, 0.027, 0.028, 0.029, 0.03, 0.03, 0.03, 0.03, 0.03, 0.029, 0.028, 0.027, 0.025, 0.024, 0.022, 0.02, 0.019, 0.017, 0.015, 0.014, 0.013, 0.012, 0.012, 0.012, 0.012, 0.012, 0.011, 0.011, 0.01, 0.01, 0.01, 0.009, 0.009, 0.008, 0.008, 0.007, 0.007, 0.006, 0.006, 0.005, 0.005, 0.005, 0.005, 0.005, 0.006, 0.006, 0.006, 0.005, 0.005, 0.005, 0.005, 0.004, 0.004, 0.004, 0.003, 0.003, 0.003, 0.003, 0.002, 0.002, 0.002, 0.002, 0.002, 0.002, 0.003, 0.003, 0.003, 0.003, 0.003, 0.004, 0.004, 0.004, 0.005, 0.005, 0.005, 0.005, 0.006, 0.006, 0.006, 0.006, 0.007, 0.007, 0.007, 0.007, 0.007, 0.007, 0.006, 0.006, 0.006, 0.006, 0.006, 0.006, 0.006, 0.006, 0.007, 0.007, 0.007, 0.007, 0.007, 0.007, 0.008, 0.008, 0.008, 0.009, 0.009, 0.01, 0.011, 0.011, 0.012, 0.011, 0.011, 0.011, 0.01, 0.01, 0.01, 0.01, 0.01, 0.01, 0.01, 0.01, 0.01, 0.009, 0.01, 0.01, 0.011, 0.012, 0.013, 0.015, 0.017, 0.018, 0.019, 0.02, 0.022, 0.022, 0.023, 0.024, 0.024, 0.025, 0.025, 0.026, 0.026, 0.026, 0.026, 0.026, 0.026, 0.027, 0.028, 0.03, 0.031, 0.032, 0.033, 0.033, 0.034, 0.034, 0.035, 0.036, 0.037, 0.038, 0.038, 0.037, 0.037, 0.035, 0.034, 0.033, 0.032, 0.031, 0.032, 0.033, 0.033, 0.033, 0.033, 0.033, 0.033, 0.033, 0.034, 0.034, 0.035, 0.035, 0.036, 0.036, 0.036, 0.035, 0.034, 0.033, 0.032, 0.031, 0.031, 0.031, 0.032, 0.032, 0.033, 0.034, 0.035, 0.035, 0.036, 0.035, 0.035, 0.035, 0.035, 0.036, 0.036, 0.036, 0.036, 0.036, 0.036, 0.036, 0.036, 0.037, 0.039, 0.041, 0.043, 0.044, 0.045, 0.045, 0.045, 0.045, 0.044];
  var MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  function normalIn(ms) {   // ms: UTC midnight of a calendar day
    var dt = new Date(ms);
    return NORMALS[Math.round((Date.UTC(2020, dt.getUTCMonth(), dt.getUTCDate()) - Date.UTC(2020, 0, 1)) / 86400000)];
  }
  function todayMs() { var p = todayYMD().split("-"); return Date.UTC(+p[0], +p[1] - 1, +p[2]); }
  function ymd(ms) { var dt = new Date(ms); return { y: dt.getUTCFullYear(), m: dt.getUTCMonth() + 1, d: dt.getUTCDate() }; }

  // The daily series is fetched only while the Precipitation chart is
  // showing, and again after 5 minutes (today's total moves).
  var API_RAIN = API.replace(/\/day$/, "/rain");
  var rain = { data: null, startMs: 0, due: 0, busy: false };
  function ensureRain() {
    if (rain.busy || Date.now() < rain.due) return;
    rain.busy = true;
    fetch(API_RAIN, { mode: "cors", cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (j) {
        rain.data = j; rain.startMs = ymdToUTCDate(j.start).getTime();
        rain.due = Date.now() + (j.pending ? 30 : 300) * 1000;
      })
      .catch(function () { rain.due = Date.now() + 60 * 1000; })
      .then(function () {
        rain.busy = false;
        if (state.kind === "precip") { renderControls(); if (lastData) drawCharts(lastData); }
      });
  }

  // The period picked in the Month / Water Year controls (default: the
  // current month and water year), and what the dropdowns can offer.
  function wyOf(y, m) { return m >= 10 ? y + 1 : y; }
  function precipRange() {
    var t = ymd(todayMs()), s = rain.data ? ymd(rain.startMs) : t;
    return { first: s, today: t };
  }
  function precipPeriod() {
    var R = precipRange(), t = R.today, p = state.precip;
    if (p.kind === "wy") {
      var wy = p.wy || wyOf(t.y, t.m);
      return { kind: "wy", start: { y: wy - 1, m: 10, d: 1 }, end: { y: wy, m: 9, d: 30 }, name: "Water Year " + wy, slug: "wy" + wy };
    }
    var y = p.y || t.y, m = p.m || t.m;
    return { kind: "month", start: { y: y, m: m, d: 1 }, end: { y: y, m: m, d: new Date(Date.UTC(y, m, 0)).getUTCDate() },
             name: MONTH_NAMES[m - 1] + " " + y, slug: y + "-" + (m < 10 ? "0" : "") + m };
  }
  function precipSelect(label, options, value, onChange) {
    var sel = document.createElement("select"); sel.className = "hc-sel"; sel.setAttribute("aria-label", label);
    options.forEach(function (o) {
      var op = document.createElement("option"); op.value = String(o[0]); op.textContent = o[1];
      if (String(o[0]) === String(value)) op.selected = true;
      sel.appendChild(op);
    });
    sel.addEventListener("change", function () { onChange(sel.value); });
    return sel;
  }
  function renderPrecipControls(timeRow, arcRow, arcLbl) {
    var R = precipRange(), t = R.today, f = R.first, p = state.precip;
    [["month", "Month"], ["wy", "Water Year"]].forEach(function (k) {
      var b = document.createElement("button"); b.type = "button";
      b.className = "hc-btn" + (p.kind === k[0] ? " active" : ""); b.textContent = k[1];
      b.setAttribute("aria-pressed", p.kind === k[0] ? "true" : "false");
      b.addEventListener("click", function () { if (p.kind === k[0]) return; p.kind = k[0]; renderControls(); if (lastData) drawCharts(lastData); });
      timeRow.appendChild(b);
    });
    arcLbl.style.display = ""; arcRow.style.display = ""; arcRow.innerHTML = "";
    arcLbl.textContent = p.kind === "wy" ? "Water Year" : "Month";
    function redraw() { renderControls(); if (lastData) drawCharts(lastData); }
    if (p.kind === "wy") {
      var wys = [];
      for (var w = wyOf(t.y, t.m); w >= wyOf(f.y, f.m); w--) {
        var partial = w === wyOf(f.y, f.m) && !(f.m === 10 && f.d === 1);
        wys.push([w, "Water Year " + w + (partial ? " (from " + fmtShort.format(new Date(Date.UTC(f.y, f.m - 1, f.d))) + ")" : "")]);
      }
      arcRow.appendChild(precipSelect("Water year", wys, p.wy || wyOf(t.y, t.m), function (v) { p.wy = +v; redraw(); }));
    } else {
      var y = p.y || t.y, years = [], months = [];
      for (var yy = t.y; yy >= f.y; yy--) years.push([yy, String(yy)]);
      for (var mm = 1; mm <= 12; mm++) {
        if ((y === f.y && mm < f.m) || (y === t.y && mm > t.m)) continue;
        months.push([mm, MONTH_NAMES[mm - 1]]);
      }
      var m = p.m || t.m;
      if (!months.some(function (o) { return o[0] === m; })) { m = months.length ? months[months.length - 1][0] : t.m; p.m = m; }
      arcRow.appendChild(precipSelect("Month", months, m, function (v) { p.m = +v; redraw(); }));
      arcRow.appendChild(precipSelect("Year", years, y, function (v) { p.y = +v; redraw(); }));
    }
  }

  // ---------- per-chart definitions ----------
  // Each returns everything both the on-screen chart and the square export need.
  var KINDS = {
    temp: function (d) {
      var obs = d.obs, temp = convPts(series(obs, "temp_f"), tConv), dew = convPts(series(obs, "dew_f"), tConv);
      var u = tUnit(), pad = metric() ? 2 : 3;
      var all = vals(temp.concat(dew));
      var hi = Math.max.apply(null, vals(temp).concat(d.forecast_high_f != null ? [tConv(d.forecast_high_f)] : []));
      var cur = lastReal(temp), curDew = lastReal(dew);
      var lo = extreme(temp, function (a, b) { return a < b; }), hiPt = extreme(temp, function (a, b) { return a > b; });
      return {
        title: (d.is_today ? "Today's Temperature" : "Temperature") + " \u2014 " + d.station.label,
        yTitle: "Temperature (" + u + ")", unit: u,
        hasData: temp.length > 0,
        y: all.length ? niceAxis(Math.min.apply(null, all) - pad, hi + pad, 8) : niceAxis(0, 10),
        datasets: [
          { label: "Air temperature", data: temp, borderColor: BLUE, backgroundColor: BLUE, borderWidth: 2.6, order: 1 },
          { label: "Dew point", data: dew, borderColor: GREEN, backgroundColor: GREEN, borderWidth: 2.0, order: 2 }
        ],
        markers: [
          lo && { p: lo, color: LOW, text: "Low: " + lo.y.toFixed(1) + u + " at " + hm(lo.x / 1000), prefer: "below" },
          hiPt && { p: hiPt, color: HIGH, text: "High: " + hiPt.y.toFixed(1) + u + " at " + hm(hiPt.x / 1000), prefer: "below" }
        ].filter(Boolean),
        labelBox: false,
        stats: d.is_today && cur ? [
          { label: "Current\nTemperature", value: cur.y.toFixed(1) + u, colors: chipColors(interpColor(toK(cur.y), TEMP_TABLE)) },
          curDew ? { label: "Current\nDew Point", value: curDew.y.toFixed(1) + u, colors: chipColors(interpColor(toK(curDew.y), DEW_TABLE)) }
                 : { label: "Current\nDew Point", value: "N/A", colors: null }
        ] : [],
        last: cur
      };
    },
    wind: function (d) {
      var obs = d.obs, speed = convPts(series(obs, "wind_mph"), sConv), u = sUnit();
      var gust = [];
      obs.t.forEach(function (t, i) { if (obs.gust_mph[i] !== null) gust.push({ x: t * 1000, y: sConv(obs.gust_mph[i]) }); });
      var all = vals(speed.concat(gust));
      var peak = extreme(gust, function (a, b) { return a > b; });
      var cur = lastReal(speed), stats = [];
      if (d.is_today && cur) {
        var lastIdx = -1;
        for (var i = obs.t.length - 1; i >= 0; i--) if (obs.wind_mph[i] !== null) { lastIdx = i; break; }
        var dir = lastIdx >= 0 ? obs.dir_deg[lastIdx] : null;
        var recent = gust.filter(function (p) { return p.x >= cur.x - 5 * 60 * 1000; }).map(function (p) { return p.y; });
        var g = recent.length ? Math.max.apply(null, recent) : null;
        stats.push(dir !== null
          ? { label: "Current\nWind", prefix: DIRS[Math.round(dir / 22.5) % 16], value: cur.y.toFixed(1) + " " + u, colors: chipColors(interpColor(toMs(cur.y), WIND_TABLE)) }
          : { label: "Current\nWind", value: "N/A", colors: null });
        stats.push(g !== null
          ? { label: "Current\nGusts", value: g.toFixed(1) + " " + u, colors: chipColors(interpColor(toMs(g), WIND_TABLE)) }
          : { label: "Current\nGusts", value: "N/A", colors: null });
      }
      return {
        title: (d.is_today ? "Today's Wind" : "Wind") + " \u2014 " + d.station.label,
        yTitle: "Wind Speed (" + u + ")", unit: " " + u,
        hasData: speed.length > 0,
        y: niceAxis(0, all.length ? Math.max(sConv(25), Math.max.apply(null, all) + sConv(3)) : sConv(25), 5),
        datasets: [
          { label: "Wind speed", data: speed, borderColor: BLUE, backgroundColor: BLUE, borderWidth: 2.6, order: 1 },
          { label: "Gust", data: gust, showLine: false, borderColor: GREEN, backgroundColor: GREEN, pointRadius: 1.8, pointHoverRadius: 4, order: 2, pointStyle: "circle" }
        ],
        markers: peak ? [{ p: peak, color: HIGH, text: "Peak Gust: " + peak.y.toFixed(1) + " " + u + " at " + hm(peak.x / 1000), prefer: "above" }] : [],
        labelBox: true,
        stats: stats,
        last: cur
      };
    },
    pressure: function (d) {
      var raw = series(d.obs, "slp_mb"), line = smooth(raw, 15);
      var pv = vals(raw);
      var lo = extreme(raw, function (a, b) { return a < b; }), hi = extreme(raw, function (a, b) { return a > b; });
      var cur = lastReal(raw);
      return {
        title: (d.is_today ? "Today's Sea Level Pressure" : "Sea Level Pressure") + " \u2014 " + d.station.label,
        yTitle: "Sea Level Pressure (mb)", unit: " mb",
        hasData: raw.length > 0,
        y: pv.length ? niceAxis(Math.min.apply(null, pv) - 1.5, Math.max.apply(null, pv) + 1.5) : niceAxis(1010, 1020),
        datasets: [{ label: "Sea level pressure", data: line, borderColor: GREEN, backgroundColor: GREEN, borderWidth: 2.6 }],
        markers: [
          lo && { p: lo, color: LOW, text: "Low: " + lo.y.toFixed(1) + " mb at " + hm(lo.x / 1000), prefer: "above" },
          hi && { p: hi, color: HIGH, text: "High: " + hi.y.toFixed(1) + " mb at " + hm(hi.x / 1000), prefer: "above" }
        ].filter(Boolean),
        labelBox: true,
        legend: false,
        stats: d.is_today && cur ? [{ label: "Current\nPressure", value: cur.y.toFixed(1) + " mb", colors: chipColors(interpColor(cur.y * 100, PRESSURE_TABLE)) }] : [],
        last: cur
      };
    },
    // Cumulative precipitation for a month or water year: the station's
    // daily rain (from /api/tempest/rain) added up, against the PRISM
    // 1991-2020 daily normal added up from the same first day.
    precip: function (d) {
      var P = precipPeriod(), C = metric(), u = C ? " mm" : " in", digits = C ? 1 : 2;
      var cv = function (inch) { return C ? inch * 25.4 : inch; };
      var r = rain.data, label = d.station.label;
      var days = [], t, end = Date.UTC(P.end.y, P.end.m - 1, P.end.d);
      for (t = Date.UTC(P.start.y, P.start.m - 1, P.start.d); t <= end; t += 86400000) days.push(t);
      var vals = days.map(function (ms) {
        if (!r) return null;
        var i = Math.round((ms - rain.startMs) / 86400000);
        return i >= 0 && i < r.rain_mm.length ? r.rain_mm[i] : null;
      });
      var first = -1, last = -1;
      vals.forEach(function (v, i) { if (v !== null && v !== undefined) { if (first < 0) first = i; last = i; } });
      var obs = [], norm = [], ao = 0, an = 0, missing = 0;
      days.forEach(function (ms, i) {
        if (first >= 0 && i >= first) { an += normalIn(ms); norm.push({ x: ms, y: cv(an) }); }
        if (first >= 0 && i >= first && i <= last) {
          if (vals[i] === null || vals[i] === undefined) missing++;
          ao += (vals[i] || 0) / 25.4; obs.push({ x: ms, y: cv(ao) });
        }
      });
      var hasData = last >= 0, o = hasData ? obs[obs.length - 1].y : null, n = hasData ? norm[last - first].y : null;
      var full = norm.length ? norm[norm.length - 1].y : null, pct = n > 0 ? Math.round(o / n * 100) : null;
      var top = Math.max(o || 0, full || 0, C ? 5 : 0.2) * 1.08;
      var step = [0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 2.5, 5, 10, 20, 25, 50, 100].map(function (k) { return C ? k * 5 : k; })
        .filter(function (k) { return top / k <= 7; })[0] || (C ? 250 : 10);
      function f(v) { return v.toFixed(digits); }
      function signed(v) { return (v >= 0 ? "+" : "−") + Math.abs(v).toFixed(digits); }
      var lastMs = hasData ? days[last] : null, isToday = lastMs !== null && lastMs === todayMs();
      var done = end < todayMs(), notes = [], gaps = [], g0 = -1;
      if (hasData) {
        // runs of days with no station data, e.g. "Missing Sep 3 – Sep 5"
        var gEnd = done ? days.length - 1 : last;
        for (var gi = first; gi <= gEnd + 1; gi++) {
          var gap = gi <= gEnd && (vals[gi] === null || vals[gi] === undefined);
          if (gap && g0 < 0) g0 = gi;
          if (!gap && g0 >= 0) {
            gaps.push(fmtShort.format(new Date(days[g0])) + (gi - 1 > g0 ? " – " + fmtShort.format(new Date(days[gi - 1])) : ""));
            g0 = -1;
          }
        }
        if (!done) {
          notes.push("Through " + fmtShort.format(new Date(lastMs)));
          notes.push((P.kind === "wy" ? "Water-year" : "Month") + " normal " + f(full) + u);
        }
        if (gaps.length && rain.data && rain.data.pending) notes.push("Earlier days still loading");
        else if (gaps.length) notes.push("Missing " + (gaps.length > 4 ? gaps.slice(0, 4).join(", ") + " and " + (gaps.length - 4) + " more" : gaps.join(", ")));
      }
      notes.push("Normal: PRISM 1991–2020");
      var pctColors = pct === null ? null : pct < 75 ? { bg: "#8c510a", fg: "#fff" } : pct > 125 ? { bg: "#01665e", fg: "#fff" } : { bg: "#e0ddd4", fg: "#000" };
      return {
        title: P.name + " Precipitation — " + label,
        sub: "Tempest station vs 1991–2020 normal, accumulated" +
          (rain.data ? " • Updated: " + hm(Date.parse(rain.data.fetched_at) / 1000) + " PT" : ""),
        fileName: "hermiston-precipitation-" + P.slug + "-" + (C ? "mm" : "in") + ".png",
        yTitle: "Accumulated Precipitation (" + u.trim() + ")", unit: u, digits: digits,
        hasData: hasData,
        emptyText: !rain.data ? "Loading station rain…" : "No station rain logged for this period",
        x: {
          min: days[0], max: days[days.length - 1], title: "Date",
          fmt: function (v) { return fmtShort.format(new Date(v)); },
          tip: function (v) { return fmtShort.format(new Date(v)); },
          ticks: function (narrow) {
            return days.filter(function (ms) {
              var dt = new Date(ms), dd = dt.getUTCDate(), mm = dt.getUTCMonth() + 1;
              if (P.kind === "month") return (dd - 1) % (narrow ? 7 : 4) === 0;
              return dd === 1 && (narrow ? [10, 1, 4, 7] : [10, 12, 2, 4, 6, 8]).indexOf(mm) >= 0;
            });
          }
        },
        y: { min: 0, max: Math.ceil(top / step - 1e-9) * step, step: step,
             fmt: function (v) { return String(Math.round(v * 100) / 100); } },
        datasets: [
          { label: "Tempest (Highland Hills)", data: obs, borderColor: BLUE, backgroundColor: BLUE, borderWidth: 2.6, order: 1 },
          { label: "1991–2020 normal", data: norm, borderColor: GREEN, backgroundColor: GREEN, borderWidth: 2.0, order: 2 }
        ],
        markers: [],
        labelBox: true,
        caption: notes.join(" • "),
        stats: hasData ? [
          { label: "Station\nTotal", value: f(o) + u, colors: { bg: BLUE, fg: "#fff" } },
          { label: done ? "Average" : "Normal\nto Date", value: f(n) + u, colors: { bg: GREEN, fg: "#fff" } },
          { label: "Percent\nof Normal", value: pct === null ? "N/A" : pct + "%", prefix: signed(o - n) + u, colors: pctColors }
        ] : [],
        last: hasData ? obs[obs.length - 1] : null
      };
    }
  };
  var ORDER = ["temp", "wind", "pressure", "precip"];

  // ---------- Chart.js plugins (drawn on top of the data) ----------
  var logoImg = null;
  function loadLogo() {
    return new Promise(function (resolve) {
      var img = new Image();
      img.crossOrigin = "anonymous";   // keeps the export canvas exportable
      img.onload = function () { logoImg = img; resolve(); };
      img.onerror = function () { resolve(); };
      img.src = LOGO_URL;
    });
  }

  function rectsOverlap(a, b) { return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h; }

  var overlayPlugin = {
    id: "hcOverlay",
    beforeDraw: function (chart) {
      var a = chart.chartArea, ctx = chart.ctx;
      ctx.save(); ctx.fillStyle = "#fff"; ctx.fillRect(a.left, a.top, a.right - a.left, a.bottom - a.top); ctx.restore();
    },
    afterDatasetsDraw: function (chart) {
      var o = chart.options.plugins.hcOverlay, a = chart.chartArea, ctx = chart.ctx, s = o.scale;
      var xs = chart.scales.x, ys = chart.scales.y;
      ctx.save();
      ctx.beginPath(); ctx.rect(a.left, a.top, a.right - a.left, a.bottom - a.top); ctx.clip();

      // dotted "now" line at the last observation (today only)
      if (o.nowX !== null) {
        var nx = xs.getPixelForValue(o.nowX);
        ctx.strokeStyle = "#000"; ctx.lineWidth = s; ctx.setLineDash([2 * s, 3 * s]);
        ctx.beginPath(); ctx.moveTo(nx, a.top); ctx.lineTo(nx, a.bottom); ctx.stroke(); ctx.setLineDash([]);
      }

      // logo: bottom-right unless the data passes through that corner
      var occupied = [];
      if (logoImg && o.showLogo) {
        var lw = Math.max(26 * s, Math.min(70 * s, (a.right - a.left) * 0.08)), inset = 10 * s;
        var r = { x: a.right - inset - lw, y: a.bottom - inset - lw, w: lw, h: lw };
        var pad = 4 * s, hit = false;
        chart.data.datasets.forEach(function (ds) {
          if (hit) return;
          ds.data.forEach(function (p) {
            if (hit || p.y === null) return;
            var px = xs.getPixelForValue(p.x), py = ys.getPixelForValue(p.y);
            if (px >= r.x - pad && px <= r.x + r.w + pad && py >= r.y - pad && py <= r.y + r.h + pad) hit = true;
          });
        });
        if (hit) r.y = a.top + inset;
        ctx.drawImage(logoImg, r.x, r.y, r.w, r.h);
        occupied.push(r);
      }

      // circled extremes with labels that stay inside the plot, off the
      // logo, off each other, and off the data itself where possible
      var dataPx = [];
      chart.data.datasets.forEach(function (ds) {
        ds.data.forEach(function (p) { if (p.y !== null) dataPx.push([xs.getPixelForValue(p.x), ys.getPixelForValue(p.y)]); });
      });
      function coversData(box) {
        for (var k = 0; k < dataPx.length; k++) {
          var q = dataPx[k];
          if (q[0] >= box.x && q[0] <= box.x + box.w && q[1] >= box.y && q[1] <= box.y + box.h) return true;
        }
        return false;
      }
      ctx.font = "700 " + Math.round(o.labelSize) + "px " + FONT;
      ctx.textBaseline = "middle";
      o.markers.forEach(function (m) {
        var px = xs.getPixelForValue(m.p.x), py = ys.getPixelForValue(m.p.y);
        ctx.strokeStyle = m.color; ctx.lineWidth = 2.2 * s;
        ctx.beginPath(); ctx.arc(px, py, 7 * s, 0, Math.PI * 2); ctx.stroke();

        var tw = ctx.measureText(m.text).width, th = o.labelSize * 1.15, gap = 12 * s, boxPad = 3 * s;
        var above = { dy: -(gap + th / 2) }, below = { dy: gap + th / 2 };
        var vert = m.prefer === "above" ? [above, below] : [below, above];
        var cands = [];
        [1, 2.2, 3.6].forEach(function (far) {
          vert.forEach(function (v) {
            var dy = v.dy + (v.dy < 0 ? -1 : 1) * (far - 1) * th;
            cands.push({ x: px + gap, dy: dy }); cands.push({ x: px - gap - tw, dy: dy }); cands.push({ x: px - tw / 2, dy: dy * (far === 1 ? 1.6 : 1) });
          });
        });
        var chosen = null, fallback = null;
        for (var i = 0; i < cands.length; i++) {
          var c = cands[i], box = { x: c.x - boxPad, y: py + c.dy - th / 2 - boxPad, w: tw + 2 * boxPad, h: th + 2 * boxPad };
          var fits = box.x >= a.left && box.x + box.w <= a.right && box.y >= a.top && box.y + box.h <= a.bottom;
          var clear = !occupied.some(function (r) { return rectsOverlap(r, box); });
          if (!(fits && clear)) continue;
          if (!coversData(box)) { chosen = box; break; }
          if (!fallback && i < 6) fallback = box;   // near the point, but over some data
        }
        chosen = chosen || fallback;
        if (!chosen) {   // nothing fit cleanly: clamp the first choice inside the plot
          var c0 = cands[0];
          chosen = { x: c0.x - boxPad, y: py + c0.dy - th / 2 - boxPad, w: tw + 2 * boxPad, h: th + 2 * boxPad };
          chosen.x = Math.min(Math.max(chosen.x, a.left), a.right - chosen.w);
          chosen.y = Math.min(Math.max(chosen.y, a.top), a.bottom - chosen.h);
        }
        occupied.push(chosen);
        var tx = chosen.x + boxPad, ty = chosen.y + chosen.h / 2;
        if (o.labelBox) {
          ctx.fillStyle = "#fff"; ctx.fillRect(chosen.x, chosen.y, chosen.w, chosen.h);
        } else {
          ctx.lineWidth = 4 * s; ctx.strokeStyle = "#fff"; ctx.lineJoin = "round"; ctx.strokeText(m.text, tx, ty);
        }
        ctx.fillStyle = m.color; ctx.fillText(m.text, tx, ty);
      });

      if (!o.hasData) {
        ctx.fillStyle = INK2; ctx.textAlign = "center";
        ctx.font = "500 " + Math.round(13 * s) + "px " + FONT;
        ctx.fillText(o.emptyText, (a.left + a.right) / 2, (a.top + a.bottom) / 2);
      }
      ctx.restore();
    }
  };

  // ---------- chart config, shared by screen and export ----------
  // Tooltip anchor: the first dataset's point (air temperature, wind speed)
  // rather than Chart.js's default average of every hovered series.
  function registerTooltipAnchor() {
    if (Chart.Tooltip.positioners.hcPrimary) return;
    Chart.Tooltip.positioners.hcPrimary = function (items) {
      if (!items.length) return false;
      var it = items.filter(function (i) { return i.datasetIndex === 0; })[0] || items[0];
      return { x: it.element.x, y: it.element.y };
    };
  }

  function chartConfig(def, d, opts) {
    var s = opts.scale, narrow = opts.narrow;
    var tickFont = { family: FONT, size: Math.round((narrow ? 10 : 11) * s) };
    var titleFont = { family: FONT, size: Math.round((narrow ? 11 : 12.5) * s), weight: "500" };
    var stepH = narrow ? 6 : 3;
    return {
      type: "line",
      data: { datasets: def.datasets.map(function (ds) {
        return Object.assign({ pointRadius: 0, pointHoverRadius: 3, tension: 0, spanGaps: false, fill: false }, ds,
          { borderWidth: (ds.borderWidth || 1) * s, pointRadius: (ds.pointRadius || 0) * s });
      }) },
      options: {
        responsive: opts.responsive, maintainAspectRatio: false, animation: false,
        devicePixelRatio: opts.dpr, parsing: false, normalized: true,
        interaction: { mode: "nearest", axis: "x", intersect: false },
        layout: { padding: { top: 4 * s, right: 8 * s } },
        scales: {
          x: {
            type: "linear", min: def.x ? def.x.min : d.day_start * 1000, max: def.x ? def.x.max : d.day_end * 1000,
            grid: def.x ? { color: GRID, lineWidth: 0.9 * s, drawTicks: true } : { display: false }, border: { color: "#000", width: s },
            title: { display: !narrow, text: def.x ? def.x.title : "Time", color: INK, font: titleFont },
            ticks: { color: INK2, font: tickFont, maxRotation: 0, autoSkip: false, callback: function (v) { return def.x ? def.x.fmt(v) : hm(v / 1000); } },
            afterBuildTicks: function (axis) {
              if (def.x) { axis.ticks = def.x.ticks(narrow).map(function (v) { return { value: v }; }); return; }
              var ticks = [];
              for (var t = d.day_start; t <= d.day_end; t += 3600) if (localHour(t) % stepH === 0) ticks.push({ value: t * 1000 });
              axis.ticks = ticks;
            }
          },
          y: {
            min: def.y.min, max: def.y.max,
            grid: { color: GRID, lineWidth: 0.9 * s, drawTicks: true },
            border: { color: "#000", width: s },
            title: { display: true, text: def.yTitle, color: INK, font: titleFont },
            ticks: { color: INK2, font: tickFont, stepSize: def.y.step, callback: function (v) { return def.y.fmt ? def.y.fmt(v) : String(Math.round(v * 10) / 10); } }
          }
        },
        plugins: {
          legend: {
            display: def.legend !== false && def.hasData, position: "top", align: "start",
            labels: { color: INK2, font: { family: FONT, size: Math.round((narrow ? 11 : 12) * s) }, boxWidth: 22 * s, boxHeight: 3 * s, padding: 10 * s }
          },
          tooltip: {
            enabled: opts.responsive, position: "hcPrimary",
            callbacks: {
              title: function (items) { return items.length ? (def.x ? def.x.tip(items[0].parsed.x) : hm(items[0].parsed.x / 1000)) : ""; },
              label: function (item) {
                return item.dataset.label + ": " + item.parsed.y.toFixed(def.digits || 1) + def.unit;
              }
            }
          },
          hcOverlay: {
            scale: s, markers: def.hasData ? def.markers : [], labelBox: def.labelBox,
            labelSize: (narrow ? 10.5 : 12) * s, showLogo: opts.showLogo,
            nowX: d.is_today && def.last && !def.x ? def.last.x : null,
            hasData: def.hasData, emptyText: def.emptyText || (d.is_today ? "No observations yet today" : "No observations that day")
          }
        }
      },
      plugins: [overlayPlugin]
    };
  }

  // ---------- square PNG export ----------
  var EXPORT_SIZE = 1080;
  function fitFont(ctx, text, weight, size, maxW) {
    do { ctx.font = weight + " " + size + "px " + FONT; size -= 1; } while (ctx.measureText(text).width > maxW && size > 12);
  }
  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
  }
  function exportSquare(kind, d, subtitle) {
    var def = KINDS[kind](d), S = EXPORT_SIZE, M = 56;
    var out = document.createElement("canvas"); out.width = S; out.height = S;
    var ctx = out.getContext("2d");
    ctx.fillStyle = BG; ctx.fillRect(0, 0, S, S);
    ctx.textBaseline = "alphabetic"; ctx.textAlign = "left";

    fitFont(ctx, def.title, "700", 42, S - 2 * M); ctx.fillStyle = INK; ctx.fillText(def.title, M, 92);
    ctx.font = "400 24px " + FONT; ctx.fillStyle = INK2; ctx.fillText(def.sub || subtitle, M, 132);

    var top = 160;
    if (def.stats.length) {
      var cy = 222, colW = (S - 2 * M) / def.stats.length;
      def.stats.forEach(function (st, i) {
        var lines = st.label.split("\n");
        ctx.font = "400 24px " + FONT;
        var lw = Math.max.apply(null, lines.map(function (l) { return ctx.measureText(l).width; }));
        ctx.font = "700 38px " + FONT;
        var vw = ctx.measureText(st.value).width, pw = 0;
        if (st.prefix) { ctx.font = "500 24px " + FONT; pw = ctx.measureText(st.prefix).width + 11; }
        var chipW = pw + vw + 32, chipH = 62, gap = 18;
        var startX = M + colW * i + colW / 2 - (lw + gap + chipW) / 2;
        ctx.font = "400 24px " + FONT; ctx.fillStyle = INK; ctx.textAlign = "right"; ctx.textBaseline = "middle";
        ctx.fillText(lines[0], startX + lw, cy - 13); ctx.fillText(lines[1] || "", startX + lw, cy + 14);
        var cx = startX + lw + gap;
        ctx.fillStyle = st.colors ? st.colors.bg : BG; roundRect(ctx, cx, cy - chipH / 2, chipW, chipH, 12); ctx.fill();
        ctx.fillStyle = st.colors ? st.colors.fg : INK2; ctx.textAlign = "left";
        if (st.prefix) { ctx.font = "500 24px " + FONT; ctx.fillText(st.prefix, cx + 16, cy + 1); }
        ctx.font = "700 38px " + FONT; ctx.fillText(st.value, cx + 16 + pw, cy + 2);
      });
      top = 290;
    }
    ctx.textBaseline = "alphabetic"; ctx.textAlign = "left";

    var chartH = S - top - 64, chartW = S - 2 * M + 24;
    var cnv = document.createElement("canvas"); cnv.width = chartW; cnv.height = chartH;
    cnv.style.width = chartW + "px"; cnv.style.height = chartH + "px";
    var holder = document.createElement("div");
    holder.style.cssText = "position:fixed;left:-99999px;top:0;width:" + chartW + "px;height:" + chartH + "px;";
    holder.appendChild(cnv); document.body.appendChild(holder);
    registerTooltipAnchor();
    var ch = new Chart(cnv, chartConfig(def, d, { scale: 1.75, narrow: false, responsive: false, dpr: 1, showLogo: true }));
    ctx.drawImage(cnv, M - 24, top, chartW, chartH);
    ch.destroy(); document.body.removeChild(holder);

    ctx.font = "400 20px " + FONT; ctx.fillStyle = INK2; ctx.textAlign = "center";
    ctx.fillText("Ingalls Weather", S / 2, S - 26);

    saveCanvas(out, def.fileName || "hermiston-" + (kind === "temp" ? "temperature" : kind) + "-" + d.date + ".png");
  }
  // Phones and tablets get the system share sheet, whose "Save Image" puts
  // the picture in Photos; computers download the file. The PNG is built
  // synchronously so the share still counts as part of the tap (Safari
  // refuses a share that starts after an asynchronous step).
  function useShareSheet() {
    var coarse = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
    var iPad = navigator.maxTouchPoints > 1 && /Macintosh/.test(navigator.userAgent);
    return (coarse || iPad) && !!navigator.share && !!navigator.canShare;
  }
  function pngFile(out, name) {
    var b64 = out.toDataURL("image/png").split(",")[1], bin = atob(b64), bytes = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new File([bytes], name, { type: "image/png" });
  }
  function downloadCanvas(out, name) {
    out.toBlob(function (blob) {
      if (!blob) return;
      var url = URL.createObjectURL(blob), a = document.createElement("a");
      a.href = url; a.download = name; document.body.appendChild(a); a.click(); document.body.removeChild(a);
      setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
    }, "image/png");
  }
  function saveCanvas(out, name) {
    if (useShareSheet()) {
      try {
        var file = pngFile(out, name);
        if (navigator.canShare({ files: [file] })) {
          navigator.share({ files: [file] }).catch(function (e) {
            if (!e || e.name !== "AbortError") downloadCanvas(out, name);   // cancelled = do nothing
          });
          return;
        }
      } catch (e) { /* fall through to a download */ }
    }
    downloadCanvas(out, name);
  }

  // ---------- page state + rendering ----------
  var KIND_NAMES = { temp: "Temperature", wind: "Wind", pressure: "Pressure", precip: "Precipitation" };
  var state = { mode: "current", archive: null, kind: "temp", units: "F", fs: false, dark: null, flipped: null,
                precip: { kind: "month", y: null, m: null, wy: null } };   // null: the current month / water year
  try {
    var savedKind = window.localStorage.getItem("hcKind"); if (KIND_NAMES[savedKind]) state.kind = savedKind;
    var savedUnits = window.localStorage.getItem("hcUnits"); if (savedUnits === "C" || savedUnits === "F") state.units = savedUnits;
    var savedDark = window.localStorage.getItem("hcDark"); if (savedDark === "1" || savedDark === "0") state.dark = savedDark === "1";
  } catch (e) {}
  var cache = {};           // date|"today" -> {data, at}
  var cards = {};           // kind -> {el, chart, ...}
  var lastData = null, lastSubtitle = "";

  var ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M21 15l-5-5L5 21"/></svg>';

  function buildCards() {
    var wrap = document.getElementById("hc-cards");
    ORDER.forEach(function (kind) {
      var el = document.createElement("section");
      el.className = "hc-card";
      el.innerHTML = '<div class="hc-head"><div class="hc-titles"><h3 class="hc-title"></h3><div class="hc-sub"></div></div>' +
        '<button type="button" class="hc-export" disabled title="Save square image" aria-label="Save square image">' + ICON + '</button></div>' +
        '<div class="hc-stats"></div><div class="hc-plot"><canvas role="img"></canvas><div class="hc-msg"></div></div>' +
        '<p class="hc-cap" style="display:none"></p><div class="hc-foot">Ingalls Weather</div>';
      wrap.appendChild(el);
      var card = { el: el, chart: null, narrow: null,
        title: el.querySelector(".hc-title"), sub: el.querySelector(".hc-sub"), stats: el.querySelector(".hc-stats"),
        canvas: el.querySelector("canvas"), msg: el.querySelector(".hc-msg"), btn: el.querySelector(".hc-export") };
      card.btn.addEventListener("click", function () { if (lastData) exportSquare(kind, lastData, lastSubtitle); });
      card.cap = el.querySelector(".hc-cap");
      cards[kind] = card;
    });
  }

  function showMessage(text) {
    ORDER.forEach(function (k) {
      var c = cards[k]; c.msg.textContent = text; c.msg.style.display = text ? "flex" : "none";
      if (text) c.btn.disabled = true;
    });
  }

  function renderStats(card, stats) {
    card.stats.innerHTML = "";
    stats.forEach(function (st) {
      var w = document.createElement("div"); w.className = "hc-stat";
      var l = document.createElement("div"); l.className = "hc-stat-label"; l.innerHTML = st.label.replace("\n", "<br>");
      var v = document.createElement("div"); v.className = "hc-chip";
      if (st.prefix) {
        v.style.display = "flex"; v.style.alignItems = "center"; v.style.gap = "0.3em";
        var pre = document.createElement("span"); pre.textContent = st.prefix;
        pre.style.fontWeight = "500"; pre.style.fontSize = "0.62em";
        var val = document.createElement("span"); val.textContent = st.value;
        v.appendChild(pre); v.appendChild(val);
      } else v.textContent = st.value;
      v.style.background = st.colors ? st.colors.bg : "transparent"; v.style.color = st.colors ? st.colors.fg : INK2;
      w.appendChild(l); w.appendChild(v); card.stats.appendChild(w);
    });
  }

  function drawCharts(d) {
    var dateText = fmtLong.format(ymdToUTCDate(d.date));
    var last = d.obs.t.length ? d.obs.t[d.obs.t.length - 1] : null;
    lastSubtitle = d.is_today && last ? dateText + " \u2022 Updated: " + hm(last) + " PT" : dateText;
    if (d.stale) lastSubtitle += " \u2022 station data delayed";
    lastData = d;
    renderDashboard(d);
    ORDER.forEach(function (kind) {
      var card = cards[kind];
      card.el.style.display = kind === state.kind ? "" : "none";
      if (kind !== state.kind) { if (card.chart) { card.chart.destroy(); card.chart = null; } return; }
      if (kind === "precip") ensureRain();
      var def = KINDS[kind](d);
      card.title.textContent = def.title;
      card.sub.textContent = def.sub || lastSubtitle;
      card.cap.textContent = def.caption || ""; card.cap.style.display = def.caption ? "" : "none";
      card.canvas.setAttribute("aria-label", def.title + ", " + lastSubtitle);
      renderStats(card, def.stats);
      card.btn.disabled = !def.hasData;
      var narrow = card.el.clientWidth < 520;
      card.narrow = narrow;
      if (card.chart) card.chart.destroy();
      registerTooltipAnchor();
      card.chart = new Chart(card.canvas, chartConfig(def, d, { scale: 1, narrow: narrow, responsive: true, dpr: window.devicePixelRatio || 1, showLogo: true }));
    });
    showMessage("");
  }

  function load(force) {
    var key = state.mode === "current" ? "today" : state.archive;
    var hit = cache[key];
    var fresh = hit && (key !== "today" || Date.now() < hit.due);
    if (hit) drawCharts(hit.data);
    if (fresh && !force) { scheduleRefresh(); return; }
    if (!hit) showMessage("Loading station data\u2026");
    var url = API + (key === "today" ? (state.fs ? "?live=1" : "") : "?date=" + encodeURIComponent(key));
    function get(mode) {
      return fetch(url, { mode: "cors", cache: mode }).then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); });
    }
    get(key === "today" ? "no-store" : "default")
      .then(function (data) {
        // A past day saved by the browser before the Daily Almanac existed
        // has no "daily" field at all: fetch it again past the browser cache.
        return key !== "today" && !("daily" in data) ? get("reload").catch(function () { return data; }) : data;
      })
      .then(function (data) {
        cache[key] = { data: data, at: Date.now(), due: nextDue(data) };
        var nowKey = state.mode === "current" ? "today" : state.archive;
        if (nowKey === key) drawCharts(data);
      })
      .catch(function () {
        if (!hit) showMessage("Station data is unavailable right now. Please try again in a few minutes.");
        if (key === "today") cache.today = hit ? { data: hit.data, at: hit.at, due: Date.now() + 60 * 1000 } : undefined;
      })
      .then(scheduleRefresh);
  }

  // ---------- current-conditions dashboard + units switch (above the charts) ----------
  // Styles live here rather than in widget.html so the WordPress block
  // doesn't need re-pasting when the dashboard changes.
  var DASH_CSS = [
    "#hc-widget { container-type: inline-size; }",
    "#hc-widget .hc-top { display: flex; align-items: flex-end; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin: 4px 0 10px; }",
    "#hc-widget .hc-top-title { margin: 0; font-size: 21px; line-height: 1.25; font-weight: 700; color: #2b2a26; }",
    "#hc-widget .hc-top-sub { margin-top: 2px; font-size: 13px; color: #5a584f; }",
    "#hc-widget .hc-top-tools { display: flex; align-items: center; gap: 10px; margin-left: auto; }",
    "#hc-widget .hc-units { display: inline-flex; border: 1px solid #ccc; border-radius: 6px; overflow: hidden; }",
    "#hc-widget .hc-center { flex: 1; display: flex; align-items: center; justify-content: center; gap: 14px 20px; flex-wrap: wrap; }",
    "#hc-widget .hc-center.hc-stack { flex-direction: column; }",
    "#hc-widget .hc-units button { border: 0; background: #f7f6f2; color: #333; font: inherit; font-size: 14px; padding: 6px 14px; cursor: pointer; }",
    "#hc-widget .hc-units button + button { border-left: 1px solid #ccc; }",
    "#hc-widget .hc-units button.active { background: #1a4d7a; color: #fff; font-weight: 600; }",
    "#hc-widget .hc-dashwrap { container-type: inline-size; }",
    "#hc-widget .hc-dashwrap.hc-fs { position: fixed; inset: 0; z-index: 2147483000; background: #fff; overflow: auto; padding: clamp(14px, 3vw, 44px); display: flex; flex-direction: column; }",
    "#hc-widget .hc-dashwrap.hc-fs > :first-child { margin-top: auto; }",
    "#hc-widget .hc-dashwrap.hc-fs > :last-child { margin-bottom: auto; }",
    "#hc-widget .hc-dashwrap.hc-fs > * { width: 100%; max-width: 1400px; margin-left: auto; margin-right: auto; }",
    "#hc-widget .hc-dashwrap.hc-fs.hc-dark { background: #121417; color: #f1efe9; }",
    "#hc-widget .hc-dark .hc-top-title { color: #f1efe9; }",
    "#hc-widget .hc-dark .hc-top-sub { color: #a9a69c; }",
    "#hc-widget .hc-dark .hc-tile { background: #1d2125; border-color: #2e343a; }",
    "#hc-widget .hc-dark .hc-tl { color: #8f8c83; }",
    "#hc-widget .hc-dark .hc-tline { color: #b9b6ad; }",
    "#hc-widget .hc-dark .hc-tline b, #hc-widget .hc-dark .hc-tv.plain { color: #f1efe9; }",
    "#hc-widget .hc-dark .hc-units { border-color: #3a4047; }",
    "#hc-widget .hc-dark .hc-units button { background: #1d2125; color: #d6d3cb; }",
    "#hc-widget .hc-dark .hc-units button + button { border-left-color: #3a4047; }",
    "#hc-widget .hc-dark .hc-units button.active { background: #2f6aa0; color: #fff; }",
    "#hc-widget .hc-dark .hc-export { background: #1d2125; border-color: #3a4047; color: #9cc4ea; }",
    "#hc-widget .hc-dark .hc-export:hover:not(:disabled) { background: #2a3036; }",
    "#hc-widget .hc-fs .hc-top-title { font-size: calc(var(--hck, 1) * clamp(20px, 2.6vw, 38px)); }",
    "#hc-widget .hc-fs .hc-top-sub { font-size: calc(var(--hck, 1) * clamp(13px, 1.3vw, 19px)); }",
    "#hc-widget .hc-fs .hc-dash { gap: calc(var(--hck, 1) * clamp(8px, 1.2vw, 18px)); }",
    "#hc-widget .hc-fs .hc-tile { padding: calc(var(--hck, 1) * clamp(10px, 1.4vw, 22px)); gap: calc(var(--hck, 1) * clamp(6px, .8vw, 12px)); }",
    "#hc-widget .hc-fs .hc-tl { font-size: calc(var(--hck, 1) * clamp(12px, 1.1vw, 16px)); }",
    "#hc-widget .hc-fs .hc-tline { font-size: calc(var(--hck, 1) * clamp(13px, 1.35vw, 20px)); }",
    "#hc-widget .hc-fs .hc-tv, #hc-widget .hc-fs .hc-wind-col .hc-tv { font-size: calc(var(--hck, 1) * clamp(22px, 2.9vw, 42px)); }",
    "#hc-widget .hc-fs .hc-dial { width: calc(var(--hck, 1) * clamp(130px, 19vw, 290px)); height: auto; }",
    "#hc-widget .hc-fs .hc-compass { width: calc(var(--hck, 1) * clamp(70px, 10vw, 160px)); height: auto; }",
    "#hc-widget .hc-fs .hc-pdial { width: calc(var(--hck, 1) * clamp(96px, 11vw, 180px)); height: auto; }",
    "#hc-widget .hc-dash { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; margin-bottom: 8px; }",
    "@container (min-width: 640px) { #hc-widget .hc-dash { grid-template-columns: repeat(4, minmax(0, 1fr)); } }",
    "#hc-widget .hc-tile { background: #f7f6f2; border: 1px solid #e0ddd4; border-radius: 10px; padding: 12px 14px; min-width: 0; display: flex; flex-direction: column; gap: 6px; }",
    "#hc-widget .hc-tile.wide { grid-column: span 2; }",
    "#hc-widget .hc-tl { font-size: 12px; text-transform: uppercase; letter-spacing: .08em; color: #666; }",
    "#hc-widget .hc-tv { align-self: flex-start; font-weight: 700; font-size: 24px; line-height: 1; padding: 7px 10px; border-radius: 9px; white-space: nowrap; }",
    "#hc-widget .hc-tv.plain { padding: 7px 0; color: #2b2a26; }",
    "#hc-widget .hc-tv small { font-size: .6em; font-weight: 500; }",
    "#hc-widget .hc-tline { font-size: 13px; color: #5a584f; line-height: 1.35; }",
    "#hc-widget .hc-tline b { color: #2b2a26; font-weight: 600; }",
    "#hc-widget .hc-wind-col .hc-tv { font-size: 26px; padding: 9px 13px; }",
    "#hc-widget .hc-wind-col { display: flex; flex-direction: column; gap: 6px; min-width: 0; }",
    "#hc-widget .hc-compass { flex: none; width: 84px; height: 84px; }",
    "#hc-widget .hc-dial { flex: none; width: 150px; height: 140px; }",
    "#hc-widget .hc-pdial { flex: none; width: 100px; height: 93px; }",
    "#hc-widget select.hc-sel { border: 1px solid #ccc; background: #f7f6f2; color: #333; padding: 8px 30px 8px 12px; border-radius: 6px; font: inherit; font-size: 14px; cursor: pointer; -webkit-appearance: none; appearance: none; background-image: url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 8'%3E%3Cpath d='M1 1l5 5 5-5' fill='none' stroke='%23555' stroke-width='1.6'/%3E%3C/svg%3E\"); background-repeat: no-repeat; background-position: right 11px center; background-size: 11px 8px; }",
    "#hc-widget select.hc-sel:hover { background-color: #e9e7e0; }",
    "#hc-widget .hc-cap { margin: 8px 2px 0; font-size: 12.5px; line-height: 1.45; color: #5a584f; }",
    "#hc-widget .hc-temp { flex-wrap: nowrap; gap: 10px 14px; }",
    // Never overlap: the three temperature dials (and the two wind dials)
    // shrink together when the tile is narrower than their full size.
    "#hc-widget .hc-temp > .hc-dial, #hc-widget .hc-temp > .hc-tcol, #hc-widget .hc-sdials > svg, #hc-widget .hc-wrow > svg { flex: 0 1 auto; min-width: 0; }",
    "#hc-widget .hc-temp > .hc-dial { height: auto; }",
    "#hc-widget .hc-sdials, #hc-widget .hc-wrow { max-width: 100%; }",
    "#hc-widget .hc-tcol { display: flex; flex-direction: column; align-items: center; gap: 4px; min-width: 0; }",
    "#hc-widget .hc-sdials, #hc-widget .hc-wrow { display: flex; align-items: center; justify-content: center; gap: 8px 14px; }",
    "#hc-widget .hc-stack { gap: 6px; }",
    "#hc-widget .hc-stack > .hc-tline, #hc-widget .hc-tcol > .hc-tline { text-align: center; }",
    "#hc-widget .hc-sdial { flex: none; width: 96px; height: auto; }",
    "#hc-widget .hc-wcompass { flex: none; width: 104px; height: auto; }",
    "#hc-widget .hc-wdial { flex: none; width: 150px; height: auto; }",
    "#hc-widget .hc-gdial { flex: none; width: 128px; height: auto; }",
    "#hc-widget .hc-rain { flex: none; width: 100%; max-width: 200px; height: auto; }",
    "#hc-widget .hc-flip { cursor: pointer; -webkit-tap-highlight-color: transparent; user-select: none; -webkit-user-select: none; }",
    "#hc-widget .hc-flip:focus-visible { outline: 2px solid #1a4d7a; outline-offset: 2px; }",
    "#hc-widget .hc-tl.hc-tl-flip { display: flex; justify-content: space-between; align-items: center; gap: 6px; }",
    "#hc-widget .hc-fliphint { font-size: 10px; letter-spacing: .04em; color: #1a4d7a; white-space: nowrap; }",
    "#hc-widget .hc-dark .hc-fliphint { color: #9cc4ea; }",
    "#hc-widget .hc-fs .hc-sdial { width: calc(var(--hck, 1) * clamp(80px, 10.5vw, 170px)); }",
    "#hc-widget .hc-fs .hc-wcompass { width: calc(var(--hck, 1) * clamp(90px, 11vw, 180px)); }",
    "#hc-widget .hc-fs .hc-wdial { width: calc(var(--hck, 1) * clamp(130px, 16vw, 260px)); }",
    "#hc-widget .hc-fs .hc-gdial { width: calc(var(--hck, 1) * clamp(110px, 12vw, 200px)); }",
    "#hc-widget .hc-fs .hc-rain { width: calc(var(--hck, 1) * clamp(150px, 16vw, 260px)); max-width: none; }",
    "#hc-widget .hc-fs .hc-fliphint { font-size: calc(var(--hck, 1) * clamp(10px, .9vw, 14px)); }",
    // Full screen on a tall screen (an iPad in portrait): two columns,
    // Temperature and Wind full width, the four small tiles two by two,
    // everything sized from the width and then fitted to the height.
    "#hc-widget .hc-fs.hc-portrait .hc-dash { grid-template-columns: repeat(2, minmax(0, 1fr)); }",
    "#hc-widget .hc-fs.hc-portrait .hc-top-title { font-size: calc(var(--hck, 1) * clamp(22px, 4.2vw, 46px)); }",
    "#hc-widget .hc-fs.hc-portrait .hc-top-sub { font-size: calc(var(--hck, 1) * clamp(13px, 2vw, 22px)); }",
    "#hc-widget .hc-fs.hc-portrait .hc-dash { gap: calc(var(--hck, 1) * clamp(8px, 1.8vw, 20px)); }",
    "#hc-widget .hc-fs.hc-portrait .hc-tile { padding: calc(var(--hck, 1) * clamp(10px, 2vw, 24px)); gap: calc(var(--hck, 1) * clamp(6px, 1.1vw, 12px)); }",
    "#hc-widget .hc-fs.hc-portrait .hc-tl { font-size: calc(var(--hck, 1) * clamp(12px, 1.7vw, 18px)); }",
    "#hc-widget .hc-fs.hc-portrait .hc-tline { font-size: calc(var(--hck, 1) * clamp(13px, 2.3vw, 26px)); }",
    "#hc-widget .hc-fs.hc-portrait .hc-tv { font-size: calc(var(--hck, 1) * clamp(22px, 4.4vw, 48px)); }",
    "#hc-widget .hc-fs.hc-portrait .hc-fliphint { font-size: calc(var(--hck, 1) * clamp(10px, 1.5vw, 16px)); }",
    "#hc-widget .hc-fs.hc-portrait .hc-dial { width: calc(var(--hck, 1) * clamp(140px, 31vw, 360px)); }",
    "#hc-widget .hc-fs.hc-portrait .hc-sdial { width: calc(var(--hck, 1) * clamp(86px, 19vw, 220px)); }",
    "#hc-widget .hc-fs.hc-portrait .hc-wcompass { width: calc(var(--hck, 1) * clamp(96px, 21vw, 240px)); }",
    "#hc-widget .hc-fs.hc-portrait .hc-wdial { width: calc(var(--hck, 1) * clamp(140px, 32vw, 370px)); }",
    "#hc-widget .hc-fs.hc-portrait .hc-pdial { width: calc(var(--hck, 1) * clamp(100px, 21vw, 240px)); }",
    "#hc-widget .hc-fs.hc-portrait .hc-gdial { width: calc(var(--hck, 1) * clamp(110px, 25vw, 290px)); }",
    "#hc-widget .hc-fs.hc-portrait .hc-rain { width: calc(var(--hck, 1) * clamp(150px, 33vw, 380px)); }",
    "#hc-widget .hc-uv { display: inline-block; font-weight: 600; font-size: 12px; padding: 1px 7px; border-radius: 5px; margin-left: 4px; }",
    "@container (max-width: 420px) { #hc-widget .hc-tile { padding: 10px 11px; } #hc-widget .hc-tv { font-size: 20px; } #hc-widget .hc-wind-col .hc-tv { font-size: 22px; } #hc-widget .hc-compass { width: 64px; height: 64px; } #hc-widget .hc-dial { width: 124px; height: 116px; } #hc-widget .hc-top-title { font-size: 18px; } #hc-widget .hc-temp .hc-dial { width: 118px; height: auto; } #hc-widget .hc-sdial { width: 76px; } #hc-widget .hc-temp { gap: 8px; } #hc-widget .hc-wcompass { width: 88px; } #hc-widget .hc-wdial { width: 128px; } #hc-widget .hc-gdial { width: 112px; } }"
  ].join("\n");

  var topEl = null, dash = null, dashBtn = null, fsBtn = null, darkBtn = null, wrap = null;
  var MOON_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>';
  var SUN_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4.5"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
  // Dark mode applies only in full screen. With no saved choice it follows
  // the device's own light/dark setting.
  function applyTheme() {
    if (state.dark === null) state.dark = !!(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
    var on = state.fs && state.dark;
    wrap.classList.toggle("hc-dark", on);
    darkBtn.style.display = state.fs ? "" : "none";
    darkBtn.innerHTML = state.dark ? SUN_ICON : MOON_ICON;
    darkBtn.title = state.dark ? "Light mode" : "Dark mode";
    darkBtn.setAttribute("aria-label", darkBtn.title);
    if (lastData) renderDashboard(lastData);
  }
  var FS_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 3H5a2 2 0 0 0-2 2v3M21 8V5a2 2 0 0 0-2-2h-3M3 16v3a2 2 0 0 0 2 2h3M16 21h3a2 2 0 0 0 2-2v-3"/></svg>';
  var FS_EXIT_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 3v3a2 2 0 0 1-2 2H3M21 8h-3a2 2 0 0 1-2-2V3M3 16h3a2 2 0 0 1 2 2v3M16 21v-3a2 2 0 0 1 2-2h3"/></svg>';

  // Full screen: the real Fullscreen API where the browser has it for page
  // elements (computers, iPad), otherwise a fixed overlay (iPhone). While
  // full screen, Current refreshes every minute just after HH:MM:00 from the
  // API's live mode, and the screen is kept awake where supported.
  var wakeLock = null, savedOverflow = "";
  function nativeFsElement() { return document.fullscreenElement || document.webkitFullscreenElement || null; }
  function enterFullscreen() {
    state.fs = true;
    wrap.classList.add("hc-fs");
    savedOverflow = document.documentElement.style.overflow;
    document.documentElement.style.overflow = "hidden";
    var req = wrap.requestFullscreen || wrap.webkitRequestFullscreen;
    if (req) { try { var r = req.call(wrap); if (r && r.catch) r.catch(function () {}); } catch (e) {} }
    if (navigator.wakeLock && navigator.wakeLock.request)
      navigator.wakeLock.request("screen").then(function (l) { wakeLock = l; }).catch(function () {});
    updateFsButton();
    applyTheme();
    fitFs();
    load(true);
  }
  function exitFullscreen() {
    if (!state.fs) return;
    state.fs = false;
    wrap.classList.remove("hc-fs");
    document.documentElement.style.overflow = savedOverflow;
    if (nativeFsElement()) { var ex = document.exitFullscreen || document.webkitExitFullscreen; try { var r = ex.call(document); if (r && r.catch) r.catch(function () {}); } catch (e) {} }
    if (wakeLock) { wakeLock.release().catch(function () {}); wakeLock = null; }
    updateFsButton();
    applyTheme();
    fitFs();
    scheduleRefresh();
  }
  // Shrink everything in full screen until it fits the window's height
  // (an iPad in landscape with the browser's bars showing is short).
  var fitting = false;
  function fitFs() {
    if (!wrap || fitting) return;
    fitting = true;
    wrap.style.removeProperty("--hck");
    var portrait = state.fs && wrap.clientHeight > wrap.clientWidth * 1.1;
    wrap.classList.toggle("hc-portrait", portrait);
    if (portrait) {
      // Largest size (from half to 1.8x) that fits without scrolling.
      var fits = function (k) {
        wrap.style.setProperty("--hck", k.toFixed(3));
        return wrap.scrollHeight <= wrap.clientHeight + 1 && wrap.scrollWidth <= wrap.clientWidth + 1;
      };
      var lo = 0.5, hi = 1.8;
      if (fits(hi)) lo = hi;
      else for (var j = 0; j < 9; j++) { var mid = (lo + hi) / 2; if (fits(mid)) lo = mid; else hi = mid; }
      wrap.style.setProperty("--hck", (lo * 0.99).toFixed(3));
    } else if (state.fs) {
      var k = 1;
      for (var i = 0; i < 6 && wrap.scrollHeight > wrap.clientHeight + 1 && k > 0.5; i++) {
        k = Math.max(0.5, k * Math.min(0.97, wrap.clientHeight / wrap.scrollHeight));
        wrap.style.setProperty("--hck", k.toFixed(3));
      }
    }
    fitting = false;
  }
  function updateFsButton() {
    fsBtn.innerHTML = state.fs ? FS_EXIT_ICON : FS_ICON;
    fsBtn.title = state.fs ? "Exit full screen" : "Full screen";
    fsBtn.setAttribute("aria-label", fsBtn.title);
  }
  ["fullscreenchange", "webkitfullscreenchange"].forEach(function (ev) {
    document.addEventListener(ev, function () { if (state.fs && !nativeFsElement() && wrap.classList.contains("hc-fs") && wasNativeFs) exitFullscreen(); wasNativeFs = !!nativeFsElement(); });
  });
  var wasNativeFs = false;
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && state.fs) exitFullscreen(); });
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden && state.fs && !wakeLock && navigator.wakeLock && navigator.wakeLock.request)
      navigator.wakeLock.request("screen").then(function (l) { wakeLock = l; }).catch(function () {});
  });
  function buildTop() {
    var st = document.createElement("style"); st.textContent = DASH_CSS; root.appendChild(st);
    topEl = document.createElement("div"); topEl.className = "hc-top";
    topEl.innerHTML = '<div class="hc-top-text"><h3 class="hc-top-title"></h3><div class="hc-top-sub"></div></div>' +
      '<div class="hc-top-tools"><div class="hc-units" role="group" aria-label="Units"></div>' +
      '<button type="button" class="hc-export" title="Save square image of current conditions" aria-label="Save square image of current conditions">' + ICON + "</button>" +
      '<button type="button" class="hc-export hc-dark-btn" style="display:none"></button>' +
      '<button type="button" class="hc-export hc-fs-btn" title="Full screen" aria-label="Full screen">' + FS_ICON + "</button></div>";
    dash = document.createElement("div"); dash.className = "hc-dash"; dash.style.display = "none";
    dash.addEventListener("click", function (e) { if (e.target.closest && e.target.closest("[data-flip]")) toggleFlip(); });
    dash.addEventListener("keydown", function (e) {
      if ((e.key === "Enter" || e.key === " ") && e.target.getAttribute && e.target.getAttribute("data-flip")) { e.preventDefault(); toggleFlip(); }
    });
    dashBtn = topEl.querySelector(".hc-export"); dashBtn.style.display = "none";
    dashBtn.addEventListener("click", exportDashboard);
    darkBtn = topEl.querySelector(".hc-dark-btn");
    darkBtn.addEventListener("click", function () {
      state.dark = !state.dark;
      try { window.localStorage.setItem("hcDark", state.dark ? "1" : "0"); } catch (e) {}
      applyTheme();
    });
    fsBtn = topEl.querySelector(".hc-fs-btn"); fsBtn.style.display = "none";
    fsBtn.addEventListener("click", function () { if (state.fs) exitFullscreen(); else enterFullscreen(); });
    wrap = document.createElement("div"); wrap.className = "hc-dashwrap";
    wrap.appendChild(topEl); wrap.appendChild(dash);
    root.insertBefore(wrap, root.querySelector(".hc-label"));
    renderUnits();
  }
  function renderUnits() {
    var box = topEl.querySelector(".hc-units"); box.innerHTML = "";
    [["F", "\u00b0F"], ["C", "\u00b0C"]].forEach(function (u) {
      var b = document.createElement("button"); b.type = "button"; b.textContent = u[1];
      b.className = state.units === u[0] ? "active" : "";
      b.setAttribute("aria-pressed", state.units === u[0] ? "true" : "false");
      b.setAttribute("aria-label", u[0] === "F" ? "Fahrenheit, mph, inches, miles" : "Celsius, km/h, millimeters, kilometers");
      b.addEventListener("click", function () {
        if (state.units === u[0]) return;
        state.units = u[0];
        try { window.localStorage.setItem("hcUnits", u[0]); } catch (e) {}
        renderUnits();
        if (lastData) drawCharts(lastData);
      });
      box.appendChild(b);
    });
  }

  function esc(t) { return String(t).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function chipStyle(c) { return c ? ' style="background:' + c.bg + ";color:" + c.fg + '"' : ""; }
  function rainText(mm, rate) {
    if (mm === null || mm === undefined) return "\u2014";
    return metric() ? mm.toFixed(1) + (rate ? " mm/h" : " mm") : (mm / 25.4).toFixed(2) + (rate ? " in/h" : " in");
  }
  function distText(km) { return km === null || km === undefined ? "" : metric() ? Math.round(km) + " km" : Math.round(km / 1.609344) + " mi"; }
  function uvBand(uv) {
    return uv < 3 ? ["Low", "#4eb400", "#000"] : uv < 6 ? ["Moderate", "#f7e400", "#000"] : uv < 8 ? ["High", "#f85900", "#000"]
      : uv < 11 ? ["Very High", "#d8001d", "#fff"] : ["Extreme", "#6b49c8", "#fff"];
  }

  // ---------- dial + compass, as drawing primitives so the page (SVG) and
  // the square export (canvas) draw exactly the same thing ----------
  // Angles are radians clockwise from straight up.
  // Colors for the drawn dial and compass. Dark only in full-screen dark
  // mode; saved images always use the light look.
  var exporting = false;
  function gaugeTheme() {
    return state.fs && state.dark && !exporting
      ? { ink: "#f1efe9", ink2: "#a9a69c", face: "#23282d", rim: "#4a5057", tick: "#7d7a72", ghost: "#6f6c64", dotRing: "#1d2125" }
      : { ink: INK, ink2: INK2, face: "#fff", rim: "#c9c5b9", tick: "#9a978d", ghost: "#a9a598", dotRing: "#fff" };
  }
  // A 270-degree gauge: o = { lo, hi, minor, isMajor(v), isLabel(v), col(v),
  // value, reading, ghost }. ghost is an optional second, gray needle.
  function gaugePrims(o) {
    var cx = 60, cy = 60, R = 50, P = [], lo = o.lo, hi = o.hi, th = gaugeTheme();
    function ang(v) { return (-135 + 270 * (Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo)) * Math.PI / 180; }
    function at(v, r) { var a = ang(v); return [cx + r * Math.sin(a), cy - r * Math.cos(a)]; }
    var step = (hi - lo) / 90, v;
    // Range mode (the daily almanac): the scale outside the day's low..high
    // is faded, so the day's span stands out, with a dot at each end.
    function inRange(x) { return !o.range || (x >= o.range[0] - step / 2 && x <= o.range[1] + step / 2); }
    function fade(c) { return c.replace("rgb(", "rgba(").replace(")", ",0.2)"); }
    for (v = lo; v < hi - 1e-9; v += step)
      P.push({ k: "arc", cx: cx, cy: cy, r: R, a0: ang(v), a1: ang(Math.min(hi, v + step * 1.08)), stroke: inRange(v + step / 2) ? o.col(v + step / 2) : fade(o.col(v + step / 2)), w: 7 });
    for (v = lo; v <= hi + 1e-9; v += o.minor) {
      var major = o.isMajor(v), p1 = at(v, R - 5), p2 = at(v, major ? R - 13 : R - 9);
      P.push({ k: "line", x1: p1[0], y1: p1[1], x2: p2[0], y2: p2[1], stroke: o.col(v), w: major ? 2.4 : 1.6 });
      if (o.isLabel(v)) { var lp = at(v, R - 20), ls = o.labelSize || 7.5; P.push({ k: "text", x: lp[0], y: lp[1] + ls * 0.35, s: String(v), size: ls, weight: 400, fill: th.ink2 }); }
    }
    if (o.ghost !== null && o.ghost !== undefined) {
      var g0 = at(o.ghost, 9), g1 = at(o.ghost, R - 8);
      P.push({ k: "line", x1: g0[0], y1: g0[1], x2: g1[0], y2: g1[1], stroke: th.ghost, w: 1.8 });
    }
    // A second, thinner needle (the wind dial's gust), under the main one.
    if (o.second !== null && o.second !== undefined) {
      var s0 = at(o.second, 9), s1 = at(o.second, R - 3), sd = at(o.second, R);
      P.push({ k: "line", x1: s0[0], y1: s0[1], x2: s1[0], y2: s1[1], stroke: th.ink2, w: 1.4 });
      P.push({ k: "circle", cx: sd[0], cy: sd[1], r: 3.4, fill: o.col(o.second), stroke: th.dotRing, w: 1.2 });
    }
    if (o.value !== null && o.value !== undefined) {
      var t = o.value, n0 = at(t, 9), n1 = at(t, R - 3), dot = at(t, R);
      P.push({ k: "line", x1: n0[0], y1: n0[1], x2: n1[0], y2: n1[1], stroke: th.ink, w: o.needleW || 2.6 });
      P.push({ k: "circle", cx: cx, cy: cy, r: 4.5, fill: th.ink });
      P.push({ k: "circle", cx: dot[0], cy: dot[1], r: 5, fill: o.col(t), stroke: th.dotRing, w: 1.6 });
      // Long readings (100+ degrees, pressures) get a smaller size so they
      // stay clear of the ends of the scale.
      var rs = o.readingSize || (o.reading.length > 6 ? 14 : 17);
      P.push({ k: "text", x: 60, y: o.subReading !== undefined ? 98 : 104, s: o.reading, size: rs, weight: 700, fill: th.ink });
      if (o.subReading) P.push({ k: "text", x: 60, y: 112, s: o.subReading, size: 11, weight: 400, fill: th.ink2 });
      if (o.unitLabel) P.push({ k: "text", x: 60, y: 80, s: o.unitLabel, size: o.unitSize || 8, weight: 500, fill: th.ink2 });
    } else if (o.empty) {
      P.push({ k: "text", x: 60, y: 104, s: o.empty, size: 15, weight: 700, fill: th.ink2 });
    }
    if (o.caption) P.push({ k: "text", x: 60, y: 129, s: o.caption, size: o.captionSize || 13, weight: 500, fill: th.ink2 });
    if (o.range) {
      o.range.forEach(function (x) { var p = at(x, R); P.push({ k: "circle", cx: p[0], cy: p[1], r: 5, fill: o.col(x), stroke: th.dotRing, w: 1.6 }); });
      (o.center || []).forEach(function (t) { P.push({ k: "text", x: 60, y: t.y, s: t.s, size: t.size, weight: t.weight, fill: t.dim ? th.ink2 : th.ink }); });
    }
    return { w: 120, h: o.caption ? 134 : o.subReading !== undefined ? 116 : 112, prims: P };
  }
  // Temperature: -40..120 F or -40..50 C, colored from TEMP_TABLE.
  function dialPrims(f) {
    var C = metric(), major = C ? 20 : 40, t = f === null || f === undefined ? null : (C ? (f - 32) * 5 / 9 : f);
    return gaugePrims({
      lo: -40, hi: C ? 50 : 120, minor: C ? 5 : 10,
      isMajor: function (v) { return (v + 40) % major === 0 || v === (C ? 50 : 120) || v === 0; },
      isLabel: function (v) { return (v + 40) % major === 0 || v === 0; },
      col: function (v) { return "rgb(" + interpColor(C ? v + 273.15 : fToK(v), TEMP_TABLE).map(Math.round).join(",") + ")"; },
      value: t, reading: t === null ? "" : (Math.round(t * 10) / 10).toFixed(1), unitLabel: C ? "\u00b0C" : "\u00b0F", unitSize: 9
    });
  }
  // Almanac versions: the day's low..high, with the high over the low in the middle.
  function rangeCenter(hiText, loText, unit, small) {
    return [{ y: small ? 60 : 57, s: hiText, size: small ? 11 : hiText.length > 6 ? 13 : 16, weight: 700 },
            { y: small ? 74 : 75, s: loText, size: small ? 10 : loText.length > 6 ? 11 : 13, weight: 500, dim: 1 }]
      .concat(unit ? [{ y: 104, s: unit, size: 10, weight: 500, dim: 1 }] : []);
  }
  function tempRangeDialPrims(loF, hiF) {
    var g = dialPrims(null), C = metric();
    if (loF === null || loF === undefined || hiF === null || hiF === undefined) return g;
    var lo = C ? (loF - 32) * 5 / 9 : loF, hi = C ? (hiF - 32) * 5 / 9 : hiF;
    function t(x) { return (Math.round(x * 10) / 10).toFixed(1) + "\u00b0"; }
    return gaugePrims({
      lo: -40, hi: C ? 50 : 120, minor: C ? 5 : 10,
      isMajor: function (v) { return (v + 40) % (C ? 20 : 40) === 0 || v === (C ? 50 : 120) || v === 0; },
      isLabel: function (v) { return (v + 40) % (C ? 20 : 40) === 0 || v === 0; },
      col: function (v) { return "rgb(" + interpColor(C ? v + 273.15 : fToK(v), TEMP_TABLE).map(Math.round).join(",") + ")"; },
      range: [lo, hi], center: rangeCenter(t(hi), t(lo), C ? "\u00b0C" : "\u00b0F")
    });
  }
  function pressureRangeDialPrims(loMb, hiMb) {
    return gaugePrims({
      lo: 950, hi: 1050, minor: 5, labelSize: 6.8,
      isMajor: function (v) { return v % 25 === 0; },
      isLabel: function (v) { return v % 25 === 0; },
      col: function (v) { return "rgb(" + interpColor(v * 100, PRESSURE_TABLE).map(Math.round).join(",") + ")"; },
      range: [loMb, hiMb], center: rangeCenter(hiMb.toFixed(1), loMb.toFixed(1), "mb", true)
    });
  }
  // Pressure (mockup, on with ?pdial=1): 950..1050 mb, colored from
  // PRESSURE_TABLE; the gray needle is where it stood 3 hours ago.
  var PRESSURE_DIAL = !(/[?&]pdial=0(&|$)/.test(window.location.search) || root.getAttribute("data-pressure-dial") === "0");
  function pressureDialPrims(mb, change3h) {
    return gaugePrims({
      lo: 950, hi: 1050, minor: 5, labelSize: 6.8,
      isMajor: function (v) { return v % 25 === 0; },
      isLabel: function (v) { return v % 25 === 0; },
      col: function (v) { return "rgb(" + interpColor(v * 100, PRESSURE_TABLE).map(Math.round).join(",") + ")"; },
      value: mb, reading: mb === null || mb === undefined ? "" : mb.toFixed(1), unitLabel: "mb",
      ghost: mb !== null && mb !== undefined && change3h !== null && change3h !== undefined ? mb - change3h : null
    });
  }
  // Small dials beside the temperature: dew point (DEW_TABLE colors) and
  // relative humidity, each with its name under it.
  function dewDialPrims(f) {
    var C = metric(), t = f === null || f === undefined ? null : (C ? (f - 32) * 5 / 9 : f);
    return gaugePrims({
      lo: C ? -30 : -20, hi: C ? 30 : 80, minor: C ? 5 : 10, labelSize: 10,
      isMajor: function (v) { return C ? v % 10 === 0 : v % 20 === 0; },
      isLabel: function (v) { return C ? ((v % 20) + 20) % 20 === 10 : v % 40 === 0 || v === -20; },
      col: function (v) { return "rgb(" + interpColor(C ? v + 273.15 : fToK(v), DEW_TABLE).map(Math.round).join(",") + ")"; },
      value: t, reading: t === null ? "" : (Math.round(t * 10) / 10).toFixed(1), readingSize: 21, unitLabel: C ? "\u00b0C" : "\u00b0F", unitSize: 11,
      empty: "\u2014", caption: "Dew Point"
    });
  }
  var RH_TABLE = [[0, [150, 90, 20]], [25, [214, 160, 60]], [45, [140, 180, 80]], [65, [40, 150, 120]], [85, [30, 110, 180]], [100, [35, 60, 160]]];
  function rhDialPrims(rh) {
    return gaugePrims({
      lo: 0, hi: 100, minor: 10, labelSize: 10,
      isMajor: function (v) { return v % 50 === 0; },
      isLabel: function (v) { return v % 50 === 0; },
      col: function (v) { return "rgb(" + interpColor(v, RH_TABLE).map(Math.round).join(",") + ")"; },
      value: rh === null || rh === undefined ? null : rh, reading: rh === null || rh === undefined ? "" : String(Math.round(rh)), readingSize: 21, unitLabel: "%", unitSize: 11,
      empty: "\u2014", caption: "Humidity"
    });
  }
  // Wind speedometer: thick needle for the wind, thin one for the gust.
  // 0-60 mph (0-100 km/h) unless a gust needs more.
  function windDialPrims(windMph, gustMph) {
    var C = metric(), w = windMph === null || windMph === undefined ? null : sConv(windMph);
    var g = gustMph === null || gustMph === undefined ? null : sConv(gustMph);
    var top = C ? 100 : 60, lstep = C ? 20 : 10, need = Math.max(w || 0, g || 0);
    if (need > top) { lstep = C ? 40 : 20; top = Math.ceil(need / lstep) * lstep; }
    function one(x) { return (Math.round(x * 10) / 10).toFixed(1); }
    return gaugePrims({
      lo: 0, hi: top, minor: lstep / 2,
      isMajor: function (v) { return v % lstep === 0; },
      isLabel: function (v) { return v % lstep === 0; },
      col: function (v) { return "rgb(" + interpColor(toMs(v), WIND_TABLE).map(Math.round).join(",") + ")"; },
      value: w, reading: w === null ? "" : one(w), readingSize: 19, needleW: 3.6,
      subReading: g === null ? "" : one(g), second: g, unitLabel: sUnit(), empty: "\u2014"
    });
  }
  // Solar radiation, 0-1200 W/m2 unless it reads higher.
  var SOLAR_TABLE = [[0, [110, 110, 110]], [5, [122, 105, 106]], [50, [194, 53, 81]], [100, [199, 66, 81]], [200, [208, 90, 81]], [400, [226, 131, 90]],
    [600, [242, 170, 110]], [800, [255, 208, 141]], [1000, [255, 245, 180]], [1150, [255, 255, 255]]];
  function solarDialPrims(wm2) {
    var top = Math.max(1200, Math.ceil((wm2 || 0) / 300) * 300);
    return gaugePrims({
      lo: 0, hi: top, minor: 100, labelSize: 7,
      isMajor: function (v) { return v % 300 === 0; },
      isLabel: function (v) { return v % 300 === 0; },
      col: function (v) { return "rgb(" + interpColor(v, SOLAR_TABLE).map(Math.round).join(",") + ")"; },
      value: wm2 === null || wm2 === undefined ? null : wm2, reading: wm2 === null || wm2 === undefined ? "" : String(Math.round(wm2)),
      unitLabel: "W/m\u00b2", empty: "\u2014"
    });
  }
  // US EPA AQI, 0-500, in the official category colors.
  var AQI_BANDS = [[50, "Good", [0, 228, 0], "#000"], [100, "Moderate", [255, 255, 0], "#000"], [150, "Unhealthy for Sensitive Groups", [255, 126, 0], "#000"],
    [200, "Unhealthy", [255, 0, 0], "#fff"], [300, "Very Unhealthy", [143, 63, 151], "#fff"], [Infinity, "Hazardous", [126, 0, 35], "#fff"]];
  function aqiBand(v) { for (var i = 0; i < AQI_BANDS.length; i++) if (v <= AQI_BANDS[i][0]) return AQI_BANDS[i]; return AQI_BANDS[AQI_BANDS.length - 1]; }
  function aqiDialPrims(aqi) {
    var has = aqi !== null && aqi !== undefined;
    return gaugePrims({
      lo: 0, hi: 500, minor: 25, labelSize: 7,
      isMajor: function (v) { return [0, 50, 100, 150, 200, 300, 500].indexOf(v) >= 0; },
      isLabel: function (v) { return v % 100 === 0; },
      col: function (v) { return "rgb(" + aqiBand(Math.round(v))[2].join(",") + ")"; },
      value: has ? Math.min(aqi, 500) : null, reading: has ? String(aqi) : "", unitLabel: "AQI", empty: "\u2014"
    });
  }
  // Rain: a tall gauge for today, two smaller ones for the month and the
  // water year. Default tops 0.5 in / 2 in / 10 in (12 / 50 / 250 mm),
  // raised in whole steps when a total goes past them.
  function rainPrims(dayMm, monthMm, wyMm, monthName, wy) {
    var th = gaugeTheme(), C = metric(), P = [];
    var fill = th.face === "#fff" ? BLUE : "#4fa3d9";
    function conv(mm) { return mm === null || mm === undefined ? null : C ? mm : mm / 25.4; }
    // Past the default top: the next round number above the total (in
    // steps of at least ext, and of 1, 2 or 5 x 10^n for big totals).
    function topFor(v, def, ext) {
      if (v === null || v <= def) return def;
      var mag = Math.pow(10, Math.floor(Math.log10(v / 4))), step = Math.max(ext, [1, 2, 5, 10].map(function (k) { return k * mag; }).filter(function (x) { return x >= v / 4; })[0]);
      return Math.ceil(v / step + 1e-9) * step;
    }
    function txt(v) {
      if (v === null) return "\u2014";
      return C ? (v >= 100 ? String(Math.round(v)) : v.toFixed(1)) : v.toFixed(2);
    }
    function tickStep(top) {
      var steps = [0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 2.5, 3, 5, 10, 20, 25, 50, 100, 200, 250, 500];
      for (var i = 0; i < steps.length; i++) { var n = top / steps[i]; if (n <= 6 && Math.abs(n - Math.round(n)) < 1e-6) return steps[i]; }
      return top;
    }
    function num(v) { return String(Math.round(v * 100) / 100).replace(/^0\./, "."); }
    function tube(cx, w, y0, y1, v, top, big, reading, caption) {
      var x = cx - w / 2, h = y1 - y0, step = tickStep(top), k;
      P.push({ k: "rect", x: x, y: y0, rw: w, rh: h, r: 4, fill: th.face, stroke: th.rim, w: 1.2 });
      for (k = step; k < top - 1e-9; k += step) {
        var ty = y1 - h * k / top;
        P.push({ k: "line", x1: x + 1, y1: ty, x2: x + w - 1, y2: ty, stroke: th.rim, w: 0.6, cap: "butt" });
      }
      if (v !== null && v > 0) {
        var fh = Math.max(2, (h - 3) * Math.min(1, v / top));
        P.push({ k: "rect", x: x + 1.5, y: y1 - 1.5 - fh, rw: w - 3, rh: fh, r: 2.5, fill: fill });
      }
      if (big) {
        for (k = 0; k <= top + 1e-9; k += step)
          P.push({ k: "text", x: x - 3, y: y1 - h * k / top + 2.5, s: num(k), size: 7, weight: 400, fill: th.ink2, anchor: "end" });
      } else {
        P.push({ k: "text", x: cx, y: y0 - 3.5, s: num(top), size: 7, weight: 400, fill: th.ink2 });
      }
      P.push({ k: "text", x: cx, y: 113, s: reading, size: big ? 13 : 9.5, weight: 700, fill: th.ink });
      P.push({ k: "text", x: cx, y: 127, s: caption, size: 8.5, weight: 500, fill: th.ink2 });
    }
    var d = conv(dayMm), m = conv(monthMm), y = conv(wyMm);
    var dTop = topFor(d, C ? 12 : 0.5, C ? 5 : 0.25), mTop = topFor(m, C ? 50 : 2, C ? 25 : 1), yTop = topFor(y, C ? 250 : 10, C ? 50 : 5);
    tube(40, 30, 14, 98, d, dTop, true, txt(d), "Today");
    // the unit, sideways, left of today's scale
    P.push({ k: "text", x: 7, y: 56, s: C ? "mm" : "in", size: 8, weight: 500, fill: th.ink2, rotate: -90 });
    tube(88, 18, 14, 98, m, mTop, false, txt(m), monthName);
    tube(130, 18, 14, 98, y, yTop, false, txt(y), "WY " + wy);
    return { w: 152, h: 132, prims: P };
  }
  function compassPrims(deg, opt) {
    var th = gaugeTheme(), P = [{ k: "circle", cx: 32, cy: 32, r: 29, fill: th.face, stroke: th.rim, w: 1.2 }];
    for (var i = 0; i < 16; i++) {
      var a = i * 22.5 * Math.PI / 180, r1 = i % 4 ? 26 : 24;
      P.push({ k: "line", x1: 32 + r1 * Math.sin(a), y1: 32 - r1 * Math.cos(a), x2: 32 + 29 * Math.sin(a), y2: 32 - 29 * Math.cos(a), stroke: th.tick, w: i % 4 ? 1 : 1.6, cap: "butt" });
    }
    P.push({ k: "text", x: 32, y: 16.5, s: "N", size: 8, weight: 700, fill: th.ink });
    if (deg !== null && deg !== undefined) {   // green line from the center toward where the wind comes from
      var r = deg * Math.PI / 180;
      P.push({ k: "line", x1: 32, y1: 32, x2: 32 + 27 * Math.sin(r), y2: 32 - 27 * Math.cos(r), stroke: th.face === "#fff" ? GREEN : "#3fae5f", w: 3 });
      P.push({ k: "circle", cx: 32, cy: 32, r: 2.6, fill: th.face === "#fff" ? GREEN : "#3fae5f" });
    }
    // Degrees under the center dot, drawn over the direction line.
    if (opt && opt.readout) P.push({ k: "text", x: 32, y: 45.5, s: opt.readout, size: 8.5, weight: 700, fill: th.ink, halo: th.face, haloW: 3 });
    return { w: 64, h: 64, prims: P };
  }
  function primsSvg(g, cls, label) {
    var f = function (n) { return (Math.round(n * 100) / 100).toString(); }, out = "";
    g.prims.forEach(function (p) {
      if (p.k === "arc") {
        var x0 = p.cx + p.r * Math.sin(p.a0), y0 = p.cy - p.r * Math.cos(p.a0), x1 = p.cx + p.r * Math.sin(p.a1), y1 = p.cy - p.r * Math.cos(p.a1);
        out += '<path d="M' + f(x0) + " " + f(y0) + " A" + p.r + " " + p.r + " 0 " + (p.a1 - p.a0 > Math.PI ? 1 : 0) + " 1 " + f(x1) + " " + f(y1) + '" stroke="' + p.stroke + '" stroke-width="' + p.w + '" fill="none"/>';
      } else if (p.k === "line") {
        out += '<line x1="' + f(p.x1) + '" y1="' + f(p.y1) + '" x2="' + f(p.x2) + '" y2="' + f(p.y2) + '" stroke="' + p.stroke + '" stroke-width="' + p.w + '" stroke-linecap="' + (p.cap || "round") + '"/>';
      } else if (p.k === "rect") {
        out += '<rect x="' + f(p.x) + '" y="' + f(p.y) + '" width="' + f(p.rw) + '" height="' + f(p.rh) + '" rx="' + f(p.r || 0) + '" fill="' + (p.fill || "none") + '"' + (p.stroke ? ' stroke="' + p.stroke + '" stroke-width="' + p.w + '"' : "") + "/>";
      } else if (p.k === "circle") {
        out += '<circle cx="' + f(p.cx) + '" cy="' + f(p.cy) + '" r="' + p.r + '" fill="' + (p.fill || "none") + '"' + (p.stroke ? ' stroke="' + p.stroke + '" stroke-width="' + p.w + '"' : "") + "/>";
      } else {
        out += '<text x="' + f(p.x) + '" y="' + f(p.y) + '"' + (p.rotate ? ' transform="rotate(' + p.rotate + " " + f(p.x) + " " + f(p.y) + ')"' : "") + ' text-anchor="' + (p.anchor || "middle") + '" font-size="' + p.size + '" font-weight="' + p.weight + '" fill="' + p.fill + '"' +
          (p.halo ? ' stroke="' + p.halo + '" stroke-width="' + (p.haloW || 3) + '" stroke-linejoin="round" paint-order="stroke"' : "") + ' font-family="Poppins, sans-serif">' + esc(p.s) + "</text>";
      }
    });
    return '<svg class="' + cls + '" viewBox="0 0 ' + g.w + " " + g.h + '"' + (label ? ' role="img" aria-label="' + esc(label) + '"' : ' aria-hidden="true"') + ">" + out + "</svg>";
  }
  function primsDraw(ctx, g, x, y, k) {
    ctx.save(); ctx.translate(x, y); ctx.scale(k, k);
    g.prims.forEach(function (p) {
      if (p.k === "arc") {
        ctx.beginPath(); ctx.arc(p.cx, p.cy, p.r, p.a0 - Math.PI / 2, p.a1 - Math.PI / 2);
        ctx.strokeStyle = p.stroke; ctx.lineWidth = p.w; ctx.lineCap = "butt"; ctx.stroke();
      } else if (p.k === "line") {
        ctx.beginPath(); ctx.moveTo(p.x1, p.y1); ctx.lineTo(p.x2, p.y2);
        ctx.strokeStyle = p.stroke; ctx.lineWidth = p.w; ctx.lineCap = p.cap || "round"; ctx.stroke();
      } else if (p.k === "rect") {
        roundRect(ctx, p.x, p.y, p.rw, p.rh, Math.min(p.r || 0, p.rw / 2, p.rh / 2));
        if (p.fill) { ctx.fillStyle = p.fill; ctx.fill(); }
        if (p.stroke) { ctx.strokeStyle = p.stroke; ctx.lineWidth = p.w; ctx.stroke(); }
      } else if (p.k === "circle") {
        ctx.beginPath(); ctx.arc(p.cx, p.cy, p.r, 0, 2 * Math.PI);
        if (p.fill) { ctx.fillStyle = p.fill; ctx.fill(); }
        if (p.stroke) { ctx.strokeStyle = p.stroke; ctx.lineWidth = p.w; ctx.stroke(); }
      } else {
        ctx.font = p.weight + " " + p.size + "px " + FONT; ctx.fillStyle = p.fill;
        ctx.textAlign = p.anchor === "end" ? "right" : p.anchor === "start" ? "left" : "center"; ctx.textBaseline = "alphabetic";
        var tx = p.x, ty = p.y;
        if (p.rotate) { ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.rotate * Math.PI / 180); tx = 0; ty = 0; }
        if (p.halo) { ctx.strokeStyle = p.halo; ctx.lineWidth = p.haloW || 3; ctx.lineJoin = "round"; ctx.strokeText(p.s, tx, ty); }
        ctx.fillText(p.s, tx, ty);
        if (p.rotate) ctx.restore();
      }
    });
    ctx.restore();
  }

  // ---------- dashboard content, shared by the page and the export ----------
  // A "line" is a list of segments: {t} plain, {t, b: 1} bold, {t, badge: [bg, fg]}.
  function dashModel(d) {
    var c = d.current, u = tUnit(), su = sUnit();
    function F(v) { return v === null || v === undefined ? null : v * 9 / 5 + 32; }
    function tv(f) { return f === null || f === undefined ? "\u2014" : (Math.round(tConv(f) * 10) / 10).toFixed(1) + u; }
    function smph(mph) { return mph === null || mph === undefined ? "\u2014" : (Math.round(sConv(mph) * 10) / 10).toFixed(1) + " " + su; }
    function sms(ms) { return ms === null || ms === undefined ? "\u2014" : smph(ms * 2.23694); }
    function N(t) { return { t: t }; }
    function B(t) { return { t: t, b: 1 }; }
    var tF = F(c.temp_c), dF = F(c.dew_c);

    var temps = series(d.obs, "temp_f");
    var hi = extreme(temps, function (a, b) { return a > b; }), lo = extreme(temps, function (a, b) { return a < b; });
    var gusts = [];
    d.obs.t.forEach(function (t, i) { if (d.obs.gust_mph[i] !== null) gusts.push({ x: t * 1000, y: d.obs.gust_mph[i] }); });
    var peak = extreme(gusts, function (a, b) { return a > b; });

    var dir = c.dir_deg, moving = c.wind_ms > 0 && dir !== null && dir !== undefined;
    var card = moving ? DIRS[Math.round(dir / 22.5) % 16] : "";
    var trend = c.pressure_trend, chg = c.slp_change_3h_mb;
    var arrow = trend === "rising" ? "\u2197 " : trend === "falling" ? "\u2198 " : trend === "steady" ? "\u2192 " : "";
    var uv = c.uv, band = uv === null || uv === undefined ? null : uvBand(uv);
    var monthName = fmtMonth.format(ymdToUTCDate(d.date));
    var wy = c.water_year || (+d.date.slice(0, 4) + (+d.date.slice(5, 7) >= 10 ? 1 : 0));
    function strikeCount(n) { return n === null || n === undefined ? "\u2014" : n.toLocaleString("en-US") + (n === 1 ? " strike" : " strikes"); }
    var ls = c.last_strike_epoch, strikeLine = [N("No strikes recorded")];
    if (ls) {
      var lsDay = fmtYMD.format(new Date(ls * 1000));
      strikeLine = [N("Last strike "), B((lsDay === d.date ? "" : fmtShort.format(ymdToUTCDate(lsDay)) + ", ") + hm(ls))];
      if (c.last_strike_km !== null && c.last_strike_km !== undefined) strikeLine.push(N(" \u2022 " + distText(c.last_strike_km)));
    }
    function deg(f) { return (Math.round(tConv(f) * 10) / 10).toFixed(1) + "\u00b0"; }
    var aq = air.data && air.day === d.date ? air.data : null, aqBand = aq && aq.aqi !== null && aq.aqi !== undefined ? aqiBand(aq.aqi) : null;
    // ("aqi" in c: a day response cached from before /api/tempest/aqi existed)
    var airTile = !(c.aqi_available || "aqi" in c) ? null : {
      label: "AQI",
      graphic: aqiDialPrims(aq ? aq.aqi : null), gcls: "hc-gdial",
      lines: aq ? [aqBand ? [{ t: aqBand[1], badge: [chipColors(aqBand[2]).bg, aqBand[3]] }] : [],
                   [N("Max "), B(String(aq.max)), N(" at " + hm(aq.max_epoch))],
                   [N("Min "), B(String(aq.min)), N(" at " + hm(aq.min_epoch))]].filter(function (l) { return l.length; })
        : [[N(air.busy || !air.at ? "Loading\u2026" : "Air quality unavailable")]]
    };
    var rate = c.rain_rate_mmh;
    return {
      live: true,
      title: "Current Conditions",
      sub: d.station.label + " \u2022 Updated: " + hm(c.epoch) + " PT" + (d.stale ? " \u2022 station data delayed" : ""),
      date: fmtLong.format(ymdToUTCDate(d.date)),
      fileName: "hermiston-current-conditions-" + d.date + "-" + hm(c.epoch).replace(":", "") + ".png",
      temp: {
        f: tF,
        dial: dialPrims(tF),
        small: [dewDialPrims(dF), rhDialPrims(c.rh)],
        lines: [
          hi ? [N("H: "), B(deg(hi.y)), N(" at " + hm(hi.x / 1000))] : [N("H: \u2014")],
          lo ? [N("L: "), B(deg(lo.y)), N(" at " + hm(lo.x / 1000))] : [N("L: \u2014")]
        ]
      },
      wind: {
        dir: moving ? dir : null,
        compass: compassPrims(moving ? dir : null, { readout: moving ? Math.round(dir) + "\u00b0" : c.wind_ms === 0 ? "Calm" : "" }),
        speed: windDialPrims(c.wind_ms === null || c.wind_ms === undefined ? null : c.wind_ms * 2.23694,
                             c.gust_ms === null || c.gust_ms === undefined ? null : c.gust_ms * 2.23694),
        lines: [peak ? [N("Peak gust "), B(smph(peak.y)), N(" at " + hm(peak.x / 1000))] : [N("Peak gust \u2014")]]
      },
      tiles: [
        { label: "Pressure",
          dial: PRESSURE_DIAL && c.slp_mb !== null ? pressureDialPrims(c.slp_mb, chg) : null,
          value: { main: c.slp_mb === null ? "\u2014" : c.slp_mb.toFixed(1), small: c.slp_mb === null ? "" : "mb", colors: c.slp_mb === null ? null : chipColors(interpColor(c.slp_mb * 100, PRESSURE_TABLE)) },
          lines: [trend ? [N(arrow), B(trend.charAt(0).toUpperCase() + trend.slice(1))] : [N("Trend unavailable")]]
            .concat(chg !== null && chg !== undefined ? [[N((chg > 0 ? "+" : chg < 0 ? "\u2212" : "") + Math.abs(chg).toFixed(1) + " mb in 3 h")]] : []) },
        { label: "Rain",
          graphic: rainPrims(c.rain_today_mm, c.rain_month_mm, c.rain_wy_mm, monthName.split(" ")[0], wy), gcls: "hc-rain",
          lines: [[N("Rate "), B(rainText(rate, true))]] },
        { label: "Solar",
          graphic: solarDialPrims(c.solar_wm2), gcls: "hc-gdial",
          lines: [band ? [N("UV "), B(uv.toFixed(1)), N(" "), { t: band[0], badge: [band[1], band[2]] }] : [N("UV \u2014")]]
            .concat(c.solar_peak_wm2 === null || c.solar_peak_wm2 === undefined ? [] : [[N("Peak "), B(Math.round(c.solar_peak_wm2) + " W/m\u00b2")]
              .concat(c.solar_peak_wm2 > 0 && c.solar_peak_epoch ? [N(" at " + hm(c.solar_peak_epoch))] : [])]) },
        { label: "Lightning",
          value: { main: c.strikes_3h === null || c.strikes_3h === undefined ? "\u2014" : String(c.strikes_3h), small: c.strikes_3h === null || c.strikes_3h === undefined ? "" : (c.strikes_3h === 1 ? "strike" : "strikes") + " in 3 h" },
          lines: [strikeLine, [N("Today "), B(strikeCount(c.strikes_today))], [N(monthName + " "), B(strikeCount(c.strikes_month))]],
          flip: airTile,
          // Air Quality is the side shown first on a day with no lightning
          airFirst: c.strikes_today === 0 }
      ]
    };
  }

  // Daily almanac for an archive date: the same tiles, with the day's
  // highs, lows, totals and when they happened (24-hour local times).
  function almanacModel(d) {
    var a = d.daily, u = tUnit(), su = sUnit();
    function F(v) { return v === null || v === undefined ? null : v * 9 / 5 + 32; }
    function tv(f) { return f === null || f === undefined ? "\u2014" : (Math.round(tConv(f) * 10) / 10).toFixed(1) + u; }
    function sms(ms) { return ms === null || ms === undefined ? "\u2014" : (Math.round(sConv(ms * 2.23694) * 10) / 10).toFixed(1) + " " + su; }
    function at(ep) { return ep ? [{ t: " at " + hm(ep) }] : []; }
    function N(t) { return { t: t }; }
    function B(t) { return { t: t, b: 1 }; }
    function has(v) { return v !== null && v !== undefined; }
    var dateLong = fmtLong.format(ymdToUTCDate(d.date));
    var monthName = fmtMonth.format(ymdToUTCDate(d.date));
    var wy = a.water_year || (+d.date.slice(0, 4) + (+d.date.slice(5, 7) >= 10 ? 1 : 0));
    var dir = a.wind_dir_deg, card = has(dir) && a.wind_avg_ms > 0 ? DIRS[Math.round(dir / 22.5) % 16] : "";
    var uv = a.uv_max, band = has(uv) ? uvBand(uv) : null;
    var chg = a.slp_change_mb;
    function count(n) { return !has(n) ? "\u2014" : n.toLocaleString("en-US") + (n === 1 ? " strike" : " strikes"); }
    var mb = function (x) { return has(x) ? x.toFixed(1) : "\u2014"; };
    return {
      title: "Daily Almanac",
      sub: d.station.label + " \u2022 " + dateLong + (d.stale ? " \u2022 station data delayed" : ""),
      exportSub: dateLong,
      fileName: "hermiston-daily-almanac-" + d.date + ".png",
      date: dateLong,
      temp: {
        dial: tempRangeDialPrims(F(a.temp_lo_c), F(a.temp_hi_c)),
        lines: [
          [N("High "), B(tv(F(a.temp_hi_c)))].concat(at(a.temp_hi_epoch)),
          [N("Low "), B(tv(F(a.temp_lo_c)))].concat(at(a.temp_lo_epoch)),
          [N("Average "), B(tv(F(a.temp_avg_c)))],
          [N("Dew point "), B(tv(F(a.dew_lo_c))), N(" to "), B(tv(F(a.dew_hi_c)))],
          [N("Humidity "), B(has(a.rh_lo) ? a.rh_lo + "%" : "\u2014"), N(" to "), B(has(a.rh_hi) ? a.rh_hi + "%" : "\u2014")]
        ]
      },
      wind: {
        stack: true,   // compass above the speed, at every width
        dir: card ? dir : null,
        value: { prefix: card ? card + " avg" : "avg", main: sms(a.wind_avg_ms),
                 colors: has(a.wind_avg_ms) ? chipColors(interpColor(a.wind_avg_ms, WIND_TABLE)) : null },
        lines: [
          [N("Peak gust "), B(sms(a.gust_max_ms))].concat(at(a.gust_max_epoch)),
          [N("Highest wind "), B(sms(a.wind_max_ms))].concat(at(a.wind_max_epoch)),
          card ? [N("Mostly from "), B(card), N(" (" + Math.round(dir) + "\u00b0)")] : [N("Mostly calm")]
        ]
      },
      tiles: [
        { label: "Pressure",
          dial: PRESSURE_DIAL && has(a.slp_lo_mb) && has(a.slp_hi_mb) ? pressureRangeDialPrims(a.slp_lo_mb, a.slp_hi_mb) : null,
          value: { main: mb(a.slp_end_mb), small: has(a.slp_end_mb) ? "mb at midnight" : "" },
          lines: [[N("High "), B(mb(a.slp_hi_mb))].concat(at(a.slp_hi_epoch)),
                  [N("Low "), B(mb(a.slp_lo_mb))].concat(at(a.slp_lo_epoch))]
            .concat(has(chg) ? [[N((chg > 0 ? "+" : chg < 0 ? "\u2212" : "") + Math.abs(chg).toFixed(1) + " mb over the day")]] : []) },
        { label: "Rain",
          value: { main: rainText(a.rain_mm) },
          lines: [[N("Max rate "), B(rainText(a.rain_rate_max_mmh, true))].concat(at(a.rain_rate_max_epoch)),
                  [N(monthName + " "), B(rainText(a.rain_month_mm))],
                  [N("WY " + wy + " "), B(rainText(a.rain_wy_mm))]] },
        { label: "Solar",
          value: { main: has(a.solar_peak_wm2) ? String(Math.round(a.solar_peak_wm2)) : "\u2014", small: has(a.solar_peak_wm2) ? "W/m\u00b2 peak" : "" },
          lines: [has(a.solar_peak_epoch) ? [N("Peak at "), B(hm(a.solar_peak_epoch))] : [N("No sunlight recorded")],
                  band ? [N("Max UV "), B(uv.toFixed(1)), N(" "), { t: band[0], badge: [band[1], band[2]] }] : [N("Max UV \u2014")],
                  [N("Total "), B(has(a.insolation_kwhm2) ? a.insolation_kwhm2.toFixed(2) + " kWh/m\u00b2" : "\u2014")]] },
        { label: "Lightning",
          value: { main: has(a.strikes) ? a.strikes.toLocaleString("en-US") : "\u2014", small: a.strikes === 1 ? "strike" : "strikes" },
          lines: (a.strikes ? [
                    [N("Closest "), B(distText(a.closest_strike_km) || "\u2014")].concat(at(a.closest_strike_epoch)),
                    [N("Last strike "), B(hm(a.last_strike_epoch))]
                  ] : [[N("No strikes recorded")]])
            .concat([[N(monthName + " "), B(count(a.strikes_month))]]) }
      ]
    };
  }
  function modelFor(d) {
    if (state.mode === "current" && d && d.is_today && d.current) return dashModel(d);
    if (state.mode === "archive" && d && d.daily) return almanacModel(d);
    return null;
  }

  function valueHtml(v) {
    return '<div class="hc-tv' + (v.colors ? "" : " plain") + '"' + chipStyle(v.colors) + ">" +
      (v.prefix ? "<small>" + esc(v.prefix) + "</small> " : "") + esc(v.main) + (v.small ? " <small>" + esc(v.small) + "</small>" : "") + "</div>";
  }
  function linesHtml(lines) {
    return '<div class="hc-tline">' + lines.map(function (segs) {
      return segs.map(function (g) {
        return g.badge ? '<span class="hc-uv" style="background:' + g.badge[0] + ";color:" + g.badge[1] + '">' + esc(g.t) + "</span>"
          : g.b ? "<b>" + esc(g.t) + "</b>" : esc(g.t);
      }).join("");
    }).join("<br>") + "</div>";
  }
  function tile(label, body, wide) {
    return '<section class="hc-tile' + (wide ? " wide" : "") + '" aria-label="' + esc(label) + '"><div class="hc-tl">' + esc(label) + "</div>" + body + "</section>";
  }

  // Current conditions: dials throughout. A tile with a "flip" side
  // (Lightning <-> Air Quality) turns over when tapped; the choice is kept.
  function graphicTile(t) {
    return '<div class="hc-center hc-stack">' + primsSvg(t.graphic, t.gcls, t.label + " dial") + (t.lines.length ? linesHtml(t.lines) : "") + "</div>";
  }
  function faceHtml(t) {
    return t.graphic ? graphicTile(t) : t.dial ? '<div class="hc-center">' + primsSvg(t.dial, "hc-pdial", t.label + " dial") + linesHtml(t.lines) + "</div>"
      : valueHtml(t.value) + linesHtml(t.lines);
  }
  // state.flipped: null follows the day (AQI first with no lightning today);
  // a tap sets it for the rest of the visit.
  function showingAir(t) { return state.flipped === null ? !!t.airFirst : state.flipped; }
  function shownFace(t) { return t.flip && showingAir(t) ? t.flip : t; }
  function liveHtml(m) {
    var html = "";
    html += tile("Temperature", '<div class="hc-center hc-temp">' + primsSvg(m.temp.dial, "hc-dial", "Temperature dial") +
      '<div class="hc-tcol"><div class="hc-sdials">' + primsSvg(m.temp.small[0], "hc-sdial", "Dew point dial") +
      primsSvg(m.temp.small[1], "hc-sdial", "Humidity dial") + "</div>" + linesHtml(m.temp.lines) + "</div></div>", true);
    html += tile("Wind", '<div class="hc-center hc-stack"><div class="hc-wrow">' + primsSvg(m.wind.compass, "hc-wcompass", "Wind direction") +
      primsSvg(m.wind.speed, "hc-wdial", "Wind speed and gust dial") + "</div>" + linesHtml(m.wind.lines) + "</div>", true);
    m.tiles.forEach(function (t) {
      var f = shownFace(t);
      if (!t.flip) { html += tile(f.label, faceHtml(f)); return; }
      var other = f === t ? t.flip : t;
      html += '<section class="hc-tile hc-flip" data-flip="1" role="button" tabindex="0" aria-label="' + esc(f.label) + ", tap to show " + esc(other.label) + '">' +
        '<div class="hc-tl hc-tl-flip"><span>' + esc(f.label) + '</span><span class="hc-fliphint" aria-hidden="true">\u21c4 ' + esc(other.label) + "</span></div>" +
        faceHtml(f) + "</section>";
    });
    return html;
  }
  function toggleFlip() {
    var t = lastModel && lastModel.tiles && lastModel.tiles.filter(function (x) { return x.flip; })[0];
    state.flipped = !(t ? showingAir(t) : state.flipped);
    if (lastData) renderDashboard(lastData);
    var el = dash.querySelector("[data-flip]"); if (el) el.focus({ preventScroll: true });
  }

  // Air quality comes from its own request, made only while the AQI side
  // is on screen (and again with the dashboard's refreshes while it stays
  // there), so PurpleAir is only asked when someone is looking at it.
  var API_AQI = API.replace(/\/day$/, "/aqi");
  var air = { data: null, day: null, at: 0, due: 0, busy: false };
  function ensureAir(day) {
    if (air.busy || (air.day === day && Date.now() < air.due)) return;
    air.busy = true;
    fetch(API_AQI, { mode: "cors", cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (j) {
        if (j.aqi || air.day !== day) air.data = j.aqi;   // keep the last good reading through a blip
        air.day = day; air.due = Date.now() + (j.aqi ? 110 : 60) * 1000;
      })
      .catch(function () { air.day = air.day || day; air.due = Date.now() + 60 * 1000; })
      .then(function () { air.busy = false; air.at = Date.now(); if (lastData && state.mode === "current") renderDashboard(lastData); });
  }

  var lastModel = null;
  function renderDashboard(d) {
    lastModel = modelFor(d);
    if (lastModel && lastModel.live) lastModel.tiles.forEach(function (t) { if (t.flip && showingAir(t)) ensureAir(d.date); });
    var show = !!lastModel, live = show && state.mode === "current";
    dash.style.display = show ? "" : "none";
    dashBtn.style.display = show ? "" : "none";
    dashBtn.title = live ? "Save square image of current conditions" : "Save square image of the daily almanac";
    dashBtn.setAttribute("aria-label", dashBtn.title);
    fsBtn.style.display = live ? "" : "none";
    if (!live && state.fs) exitFullscreen();
    topEl.querySelector(".hc-top-title").textContent = show ? lastModel.title : "";
    topEl.querySelector(".hc-top-sub").textContent = show ? lastModel.sub : "";
    if (!show) { dash.innerHTML = ""; return; }
    var m = lastModel, html = "";
    if (m.live) { dash.innerHTML = liveHtml(m); fitFs(); return; }
    html += tile("Temperature", '<div class="hc-center">' + primsSvg(m.temp.dial, "hc-dial", "Temperature dial") + linesHtml(m.temp.lines) + "</div>", true);
    html += tile("Wind", '<div class="hc-center' + (m.wind.stack ? " hc-stack" : "") + '">' + primsSvg(compassPrims(m.wind.dir), "hc-compass") +
      '<div class="hc-wind-col">' + valueHtml(m.wind.value) + linesHtml(m.wind.lines) + "</div></div>", true);
    m.tiles.forEach(function (t) {
      html += tile(t.label, t.dial ? '<div class="hc-center">' + primsSvg(t.dial, "hc-pdial", t.label + " dial") + linesHtml(t.lines) + "</div>"
        : valueHtml(t.value) + linesHtml(t.lines));
    });
    dash.innerHTML = html;
    fitFs();
  }

  // ---------- square PNG of the dashboard ----------
  function segsWidth(ctx, segs, size) {
    return segs.reduce(function (w, g) {
      ctx.font = (g.b || g.badge ? 600 : 400) + " " + (g.badge ? size * 0.85 : size) + "px " + FONT;
      return w + ctx.measureText(g.t).width + (g.badge ? size * 0.7 : 0);
    }, 0);
  }
  function drawSegs(ctx, segs, x, y, size) {
    ctx.textAlign = "left"; ctx.textBaseline = "alphabetic";
    segs.forEach(function (g) {
      if (g.badge) {
        ctx.font = "600 " + size * 0.85 + "px " + FONT;
        var w = ctx.measureText(g.t).width + size * 0.6;
        ctx.fillStyle = g.badge[0]; roundRect(ctx, x + size * 0.1, y - size * 0.82, w, size * 1.12, size * 0.25); ctx.fill();
        ctx.fillStyle = g.badge[1]; ctx.fillText(g.t, x + size * 0.4, y - size * 0.02);
        x += w + size * 0.1;
      } else {
        ctx.font = (g.b ? 600 : 400) + " " + size + "px " + FONT; ctx.fillStyle = g.b ? INK : INK2;
        ctx.fillText(g.t, x, y); x += ctx.measureText(g.t).width;
      }
    });
  }
  function drawLines(ctx, lines, x, y, size, lh) { lines.forEach(function (segs, i) { drawSegs(ctx, segs, x, y + i * lh, size); }); }
  function linesWidth(ctx, lines, size) { return Math.max.apply(null, lines.map(function (s) { return segsWidth(ctx, s, size); })); }
  // Draws a value chip (or plain value); returns its width. y is the vertical center.
  function drawValue(ctx, v, x, y, size) {
    var small = size * 0.6, padX = v.colors ? size * 0.38 : 0, w = 0, parts = [];
    if (v.prefix) parts.push([v.prefix + " ", "500 " + small]);
    parts.push([v.main, "700 " + size]);
    if (v.small) parts.push([" " + v.small, "500 " + small]);
    parts.forEach(function (p) { ctx.font = p[1] + "px " + FONT; p.push(ctx.measureText(p[0]).width); w += p[2]; });
    var h = size * 1.5;
    if (v.colors) { ctx.fillStyle = v.colors.bg; roundRect(ctx, x, y - h / 2, w + 2 * padX, h, size * 0.3); ctx.fill(); }
    ctx.fillStyle = v.colors ? v.colors.fg : INK; ctx.textBaseline = "middle"; ctx.textAlign = "left";
    var cx = x + padX;
    parts.forEach(function (p) { ctx.font = p[1] + "px " + FONT; ctx.fillText(p[0], cx, y + size * 0.04); cx += p[2]; });
    ctx.textBaseline = "alphabetic";
    return w + 2 * padX;
  }
  function valueWidth(ctx, v, size) {
    var w = 0;
    if (v.prefix) { ctx.font = "500 " + size * 0.6 + "px " + FONT; w += ctx.measureText(v.prefix + " ").width; }
    ctx.font = "700 " + size + "px " + FONT; w += ctx.measureText(v.main).width;
    if (v.small) { ctx.font = "500 " + size * 0.6 + "px " + FONT; w += ctx.measureText(" " + v.small).width; }
    return w + (v.colors ? size * 0.76 : 0);
  }
  function tileFrame(ctx, x, y, w, h, label) {
    ctx.fillStyle = "#fff"; roundRect(ctx, x, y, w, h, 16); ctx.fill();
    ctx.strokeStyle = "#e0ddd4"; ctx.lineWidth = 2; ctx.stroke();
    ctx.font = "500 19px " + FONT; ctx.fillStyle = "#666"; ctx.textAlign = "left"; ctx.textBaseline = "alphabetic";
    if ("letterSpacing" in ctx) ctx.letterSpacing = "2px";
    ctx.fillText(label.toUpperCase(), x + 24, y + 38);
    if ("letterSpacing" in ctx) ctx.letterSpacing = "0px";
  }
  function exportDashboard() {
    if (!lastModel) return;
    exporting = true;   // saved images always use the light look
    try { drawDashboardExport(modelFor(lastData)); } finally { exporting = false; }
  }
  function drawDashboardExport(m) {
    var S = EXPORT_SIZE, M = 56, G = 18;
    var out = document.createElement("canvas"); out.width = S; out.height = S;
    var ctx = out.getContext("2d");
    ctx.fillStyle = BG; ctx.fillRect(0, 0, S, S);
    var title = m.title + " \u2014 " + lastData.station.label;
    fitFont(ctx, title, "700", 42, S - 2 * M); ctx.fillStyle = INK; ctx.textAlign = "left"; ctx.fillText(title, M, 92);
    ctx.font = "400 24px " + FONT; ctx.fillStyle = INK2;
    ctx.fillText(m.exportSub || m.date + " \u2022 " + m.sub.split(" \u2022 ").slice(1).join(" \u2022 "), M, 132);

    var top = 166, bottom = S - 84, colW = (S - 2 * M - G) / 2;
    var h1 = 330, h2 = (bottom - top - h1 - 2 * G) / 2;
    var x0 = M, x1 = M + colW + G;

    // Temperature and Wind: each group is laid out at a base size, then
    // scaled down if needed and centered in the tile below its label.
    function fitGroup(x, w, gw, gh, draw) {
      var k = Math.min(1, (w - 56) / gw, (h1 - 80) / gh), cy = top + 52 + (h1 - 52) / 2;
      ctx.save(); ctx.translate(x + (w - gw * k) / 2, cy - gh * k / 2); ctx.scale(k, k); draw(); ctx.restore();
    }
    if (m.live) {
      drawLiveExport(ctx, m, { top: top, h1: h1, h2: h2, colW: colW, x0: x0, x1: x1, G: G, fitGroup: fitGroup });
    } else {
      drawAlmanacExport(ctx, m, { top: top, h1: h1, h2: h2, colW: colW, x0: x0, x1: x1, G: G, fitGroup: fitGroup });
    }

    ctx.font = "400 20px " + FONT; ctx.fillStyle = INK2; ctx.textAlign = "center";
    ctx.fillText("Ingalls Weather", S / 2, S - 30);
    if (logoImg) ctx.drawImage(logoImg, S - M - 58, S - 74, 58, 58);
    saveCanvas(out, m.fileName);
  }
  function drawLiveExport(ctx, m, L) {
    var top = L.top, h1 = L.h1, h2 = L.h2, colW = L.colW, x0 = L.x0, x1 = L.x1, G = L.G;
    tileFrame(ctx, x0, top, colW, h1, "Temperature");
    var dial = m.temp.dial, dk = 1.95, dw = dial.w * dk, dh = dial.h * dk;
    var sd = m.temp.small, sk = 1.12, sw = sd[0].w * sk, sh = sd[0].h * sk, sg = 6;
    var lsz = 22, lh = 34, colWd = Math.max(2 * sw + sg, linesWidth(ctx, m.temp.lines, lsz));
    var colH = sh + 16 + lh * (m.temp.lines.length - 1) + lsz * 0.4, gH = Math.max(dh, colH);
    L.fitGroup(x0, colW, dw + 12 + colWd, gH, function () {
      primsDraw(ctx, dial, 0, gH / 2 - dh / 2, dk);
      var cx = dw + 12, t0 = gH / 2 - colH / 2, sx = cx + (colWd - (2 * sw + sg)) / 2;
      primsDraw(ctx, sd[0], sx, t0, sk); primsDraw(ctx, sd[1], sx + sw + sg, t0, sk);
      m.temp.lines.forEach(function (segs, i) {
        drawSegs(ctx, segs, cx + (colWd - segsWidth(ctx, segs, lsz)) / 2, t0 + sh + 16 + lsz * 0.4 + i * lh, lsz);
      });
    });

    tileFrame(ctx, x1, top, colW, h1, "Wind");
    var comp = m.wind.compass, ck = 2.5, cw = comp.w * ck, sp = m.wind.speed, spk = 2.1, spw = sp.w * spk, sph = sp.h * spk;
    var wsz = 22, rowW = cw + 28 + spw, wH = sph + 12 + wsz * 0.4;
    L.fitGroup(x1, colW, rowW, wH, function () {
      primsDraw(ctx, comp, 0, sph / 2 - cw / 2, ck);
      primsDraw(ctx, sp, cw + 28, 0, spk);
      m.wind.lines.forEach(function (segs) { drawSegs(ctx, segs, (rowW - segsWidth(ctx, segs, wsz)) / 2, sph + 12 + wsz * 0.4, wsz); });
    });

    // The four smaller tiles, two per row: the graphic, with any lines beside it
    m.tiles.forEach(function (t0, i) {
      var t = shownFace(t0), tx = i % 2 ? x1 : x0, ty = top + h1 + G + Math.floor(i / 2) * (h2 + G);
      tileFrame(ctx, tx, ty, colW, h2, t.label);
      var g = t.graphic || t.dial;
      if (g) {
        var pk = (h2 - 58) / g.h, pw = g.w * pk;
        var plw = t.lines.length ? linesWidth(ctx, t.lines, 21) : 0, gap = t.lines.length ? 24 : 0, px = tx + (colW - (pw + gap + plw)) / 2;
        primsDraw(ctx, g, px, ty + 48, pk);
        drawLines(ctx, t.lines, px + pw + gap, ty + 48 + g.h * pk / 2 - (t.lines.length - 1) * 31 / 2 + 7, 21, 31);
        return;
      }
      drawValue(ctx, t.value, tx + 24, ty + 84, 38);
      drawLines(ctx, t.lines, tx + 24, ty + 134, 21, Math.min(30, (h2 - 134 - 30) / Math.max(1, t.lines.length - 1)));
    });
  }
  function drawAlmanacExport(ctx, m, L) {
    var top = L.top, h1 = L.h1, h2 = L.h2, colW = L.colW, x0 = L.x0, x1 = L.x1, G = L.G, fitGroup = L.fitGroup;
    tileFrame(ctx, x0, top, colW, h1, "Temperature");
    var dial = m.temp.dial, dk = 2.2, dw = dial.w * dk, dh = dial.h * dk;
    var lsz = 22, lh = 35, lw = linesWidth(ctx, m.temp.lines, lsz), lH = (m.temp.lines.length - 1) * lh;
    fitGroup(x0, colW, dw + 22 + lw, dh, function () {
      primsDraw(ctx, dial, 0, 0, dk);
      drawLines(ctx, m.temp.lines, dw + 22, dh / 2 - lH / 2 + lsz * 0.35, lsz, lh);
    });

    tileFrame(ctx, x1, top, colW, h1, "Wind");
    var comp = compassPrims(m.wind.dir), ck = 2.2, cw = comp.w * ck;
    var vsz = 38, wsz = 21, wlh = 32;
    var colWd = Math.max(valueWidth(ctx, m.wind.value, vsz), linesWidth(ctx, m.wind.lines, wsz));
    var colH = vsz * 1.5 + 16 + (m.wind.lines.length - 1) * wlh + wsz * 0.4;
    var gH = Math.max(cw, colH);
    fitGroup(x1, colW, cw + 24 + colWd, gH, function () {
      primsDraw(ctx, comp, 0, gH / 2 - cw / 2, ck);
      var t0 = gH / 2 - colH / 2;
      drawValue(ctx, m.wind.value, cw + 24, t0 + vsz * 0.75, vsz);
      drawLines(ctx, m.wind.lines, cw + 24, t0 + vsz * 1.5 + 16 + wsz * 0.4, wsz, wlh);
    });

    // The four smaller tiles, two per row
    m.tiles.forEach(function (t, i) {
      var tx = i % 2 ? x1 : x0, ty = top + h1 + G + Math.floor(i / 2) * (h2 + G);
      tileFrame(ctx, tx, ty, colW, h2, t.label);
      if (t.dial) {
        var pk = (h2 - 58) / t.dial.h, pw = t.dial.w * pk;
        var plw = linesWidth(ctx, t.lines, 21), px = tx + (colW - (pw + 24 + plw)) / 2;
        primsDraw(ctx, t.dial, px, ty + 48, pk);
        drawLines(ctx, t.lines, px + pw + 24, ty + 48 + t.dial.h * pk / 2 - (t.lines.length - 1) * 31 / 2 + 7, 21, 31);
        return;
      }
      // Up to three lines under the value; more would squeeze together
      // rather than spill out of the tile.
      drawValue(ctx, t.value, tx + 24, ty + 84, 38);
      drawLines(ctx, t.lines, tx + 24, ty + 134, 21, Math.min(30, (h2 - 134 - 30) / Math.max(1, t.lines.length - 1)));
    });
  }

  function renderKindRow() {
    var row = document.getElementById("hc-kind-row");
    if (!row) {
      var lbl = document.createElement("div"); lbl.className = "hc-label"; lbl.textContent = "Chart";
      row = document.createElement("div"); row.className = "hc-row"; row.id = "hc-kind-row";
      row.setAttribute("role", "group"); row.setAttribute("aria-label", "Chart");
      var first = root.querySelector(".hc-label");
      root.insertBefore(lbl, first); root.insertBefore(row, first);
    }
    row.innerHTML = "";
    ORDER.forEach(function (k) {
      var b = document.createElement("button"); b.type = "button";
      b.className = "hc-btn" + (state.kind === k ? " active" : ""); b.textContent = KIND_NAMES[k];
      b.setAttribute("aria-pressed", state.kind === k ? "true" : "false");
      b.addEventListener("click", function () {
        if (state.kind === k) return;
        var wasPrecip = state.kind === "precip";
        state.kind = k;
        try { window.localStorage.setItem("hcKind", k); } catch (e) {}
        renderKindRow();
        if (k === "precip" || wasPrecip) {
          // Precipitation picks its own month / water year; the dashboard
          // above shows current conditions meanwhile.
          var modeWas = state.mode;
          if (k === "precip") state.mode = "current";
          renderControls();
          if (modeWas !== state.mode) { load(false); return; }
        }
        if (lastData) drawCharts(lastData);
        else ORDER.forEach(function (kk) { cards[kk].el.style.display = kk === k ? "" : "none"; });
      });
      row.appendChild(b);
    });
  }

  function renderControls() {
    var timeRow = document.getElementById("hc-time-row");
    var arcRow = document.getElementById("hc-archive-row"), arcLbl = document.getElementById("hc-archive-label");
    timeRow.innerHTML = "";
    var timeLbl = timeRow.previousElementSibling;
    if (timeLbl) timeLbl.textContent = state.kind === "precip" ? "Period" : "Time";
    if (state.kind === "precip") { renderPrecipControls(timeRow, arcRow, arcLbl); return; }
    arcLbl.textContent = "Archive Date";
    [["current", "Current"], ["archive", "Archive"]].forEach(function (t) {
      var b = document.createElement("button"); b.type = "button";
      b.className = "hc-btn" + (state.mode === t[0] ? " active" : ""); b.textContent = t[1];
      b.addEventListener("click", function () {
        state.mode = t[0];
        var dates = archiveDates();
        if (state.mode === "archive" && dates.indexOf(state.archive) < 0) state.archive = dates[0];
        renderControls(); load(false); scheduleRefresh();
      });
      timeRow.appendChild(b);
    });
    if (state.mode === "archive") {
      arcLbl.style.display = ""; arcRow.style.display = ""; arcRow.innerHTML = "";
      archiveDates().forEach(function (ymd) {
        var b = document.createElement("button"); b.type = "button";
        b.className = "hc-btn" + (state.archive === ymd ? " active" : "");
        b.textContent = fmtShort.format(ymdToUTCDate(ymd));
        b.addEventListener("click", function () { state.archive = ymd; renderControls(); load(false); });
        arcRow.appendChild(b);
      });
    } else {
      arcLbl.style.display = "none"; arcRow.style.display = "none"; arcRow.innerHTML = "";
    }
  }

  // Re-layout charts when a card crosses the narrow/wide breakpoint.
  var resizeTimer = null;
  window.addEventListener("resize", function () {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function () {
      if (!lastData) return;
      var c = cards[state.kind], changed = (c.el.clientWidth < 520) !== c.narrow;
      if (changed) drawCharts(lastData);
    }, 200);
    fitFs();
  });
  if (window.visualViewport) window.visualViewport.addEventListener("resize", fitFs);
  // Safari can report the old size during a rotation: fit again once it settles.
  window.addEventListener("orientationchange", function () { setTimeout(fitFs, 120); setTimeout(fitFs, 500); });
  ["fullscreenchange", "webkitfullscreenchange"].forEach(function (ev) { document.addEventListener(ev, function () { setTimeout(fitFs, 50); }); });
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(fitFs);

  // Auto-refresh "Current" every 5 minutes while the page stays open. The
  // next fetch is timed to just after the server's 5-minute cache expires
  // (fetched_at + 5 min), so each refresh brings new data rather than the
  // same cached copy. Hidden tabs skip refreshes and catch up when shown.
  var refreshTimer = null;
  function nextMinute() { return (Math.floor(Date.now() / 60000) + 1) * 60000 + 1000; }   // HH:MM:01
  function nextDue(data) {
    if (state.fs) return nextMinute();
    var now = Date.now(), f = Date.parse(data.fetched_at);
    if (data.stale || isNaN(f)) return now + 60 * 1000;
    return Math.min(now + REFRESH_MS + 5000, Math.max(now + 30 * 1000, f + REFRESH_MS + 5000));
  }
  function scheduleRefresh() {
    clearTimeout(refreshTimer); refreshTimer = null;
    if (state.mode !== "current") return;
    var hit = cache.today, wait = state.fs ? nextMinute() - Date.now() : hit ? Math.max(1000, hit.due - Date.now()) : 60 * 1000;
    refreshTimer = setTimeout(function () { if (!document.hidden && state.mode === "current") load(false); }, wait);
  }
  document.addEventListener("visibilitychange", function () { if (!document.hidden && state.mode === "current") load(false); });

  function loadChartJs() {
    if (window.Chart) return Promise.resolve();
    return new Promise(function (resolve, reject) {
      var s = document.createElement("script");
      s.src = CHART_JS_URL; s.integrity = CHART_JS_SRI; s.crossOrigin = "anonymous";
      s.onload = resolve; s.onerror = reject; document.head.appendChild(s);
    });
  }

  buildCards();
  buildTop();
  ORDER.forEach(function (k) { cards[k].el.style.display = k === state.kind ? "" : "none"; });
  renderKindRow();
  renderControls();
  showMessage("Loading station data\u2026");
  var fontsReady = document.fonts && document.fonts.load
    ? Promise.all(["400", "500", "700"].map(function (w) { return document.fonts.load(w + " 16px Poppins"); })).catch(function () {})
    : Promise.resolve();
  Promise.all([loadChartJs(), loadLogo(), fontsReady])
    .then(function () { load(false); })
    .catch(function () { showMessage("The chart library didn't load. Please refresh the page."); });
})();
