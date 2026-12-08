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
    }
  };
  var ORDER = ["temp", "wind", "pressure"];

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
            type: "linear", min: d.day_start * 1000, max: d.day_end * 1000,
            grid: { display: false }, border: { color: "#000", width: s },
            title: { display: !narrow, text: "Time", color: INK, font: titleFont },
            ticks: { color: INK2, font: tickFont, maxRotation: 0, autoSkip: false, callback: function (v) { return hm(v / 1000); } },
            afterBuildTicks: function (axis) {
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
            ticks: { color: INK2, font: tickFont, stepSize: def.y.step, callback: function (v) { return String(Math.round(v * 10) / 10); } }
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
              title: function (items) { return items.length ? hm(items[0].parsed.x / 1000) : ""; },
              label: function (item) {
                return item.dataset.label + ": " + item.parsed.y.toFixed(1) + def.unit;
              }
            }
          },
          hcOverlay: {
            scale: s, markers: def.hasData ? def.markers : [], labelBox: def.labelBox,
            labelSize: (narrow ? 10.5 : 12) * s, showLogo: opts.showLogo,
            nowX: d.is_today && def.last ? def.last.x : null,
            hasData: def.hasData, emptyText: d.is_today ? "No observations yet today" : "No observations that day"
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
    ctx.font = "400 24px " + FONT; ctx.fillStyle = INK2; ctx.fillText(subtitle, M, 132);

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

    var name = "hermiston-" + (kind === "temp" ? "temperature" : kind) + "-" + d.date + ".png";
    out.toBlob(function (blob) {
      if (!blob) return;
      var url = URL.createObjectURL(blob), a = document.createElement("a");
      a.href = url; a.download = name; document.body.appendChild(a); a.click(); document.body.removeChild(a);
      setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
    }, "image/png");
  }

  // ---------- page state + rendering ----------
  var KIND_NAMES = { temp: "Temperature", wind: "Wind", pressure: "Pressure" };
  var state = { mode: "current", archive: null, kind: "temp", units: "F" };
  try {
    var savedKind = window.localStorage.getItem("hcKind"); if (KIND_NAMES[savedKind]) state.kind = savedKind;
    var savedUnits = window.localStorage.getItem("hcUnits"); if (savedUnits === "C" || savedUnits === "F") state.units = savedUnits;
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
        '<div class="hc-foot">Ingalls Weather</div>';
      wrap.appendChild(el);
      var card = { el: el, chart: null, narrow: null,
        title: el.querySelector(".hc-title"), sub: el.querySelector(".hc-sub"), stats: el.querySelector(".hc-stats"),
        canvas: el.querySelector("canvas"), msg: el.querySelector(".hc-msg"), btn: el.querySelector(".hc-export") };
      card.btn.addEventListener("click", function () { if (lastData) exportSquare(kind, lastData, lastSubtitle); });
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
      var def = KINDS[kind](d);
      card.title.textContent = def.title;
      card.sub.textContent = lastSubtitle;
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
    var url = API + (key === "today" ? "" : "?date=" + encodeURIComponent(key));
    fetch(url, { mode: "cors" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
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
    "#hc-widget .hc-units { display: inline-flex; border: 1px solid #ccc; border-radius: 6px; overflow: hidden; margin-left: auto; }",
    "#hc-widget .hc-units button { border: 0; background: #f7f6f2; color: #333; font: inherit; font-size: 14px; padding: 6px 14px; cursor: pointer; }",
    "#hc-widget .hc-units button + button { border-left: 1px solid #ccc; }",
    "#hc-widget .hc-units button.active { background: #1a4d7a; color: #fff; font-weight: 600; }",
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
    "#hc-widget .hc-temp-row { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }",
    "#hc-widget .hc-temp-row .hc-tv, #hc-widget .hc-wind-row .hc-tv { font-size: 30px; padding: 9px 13px; }",
    "#hc-widget .hc-wind-row .hc-tv { font-size: 26px; }",
    "#hc-widget .hc-wind-row { display: flex; align-items: center; gap: 14px; }",
    "#hc-widget .hc-wind-col { display: flex; flex-direction: column; gap: 6px; min-width: 0; }",
    "#hc-widget .hc-compass { flex: none; width: 64px; height: 64px; }",
    "#hc-widget .hc-dial { flex: none; width: 150px; height: 140px; }",
    "#hc-widget .hc-uv { display: inline-block; font-weight: 600; font-size: 12px; padding: 1px 7px; border-radius: 5px; margin-left: 4px; }",
    "@container (max-width: 420px) { #hc-widget .hc-tile { padding: 10px 11px; } #hc-widget .hc-tv { font-size: 20px; } #hc-widget .hc-temp-row .hc-tv, #hc-widget .hc-wind-row .hc-tv { font-size: 24px; } #hc-widget .hc-compass { width: 52px; height: 52px; } #hc-widget .hc-dial { width: 124px; height: 116px; } #hc-widget .hc-top-title { font-size: 18px; } }"
  ].join("\n");

  var topEl = null, dash = null;
  function buildTop() {
    var st = document.createElement("style"); st.textContent = DASH_CSS; root.appendChild(st);
    topEl = document.createElement("div"); topEl.className = "hc-top";
    topEl.innerHTML = '<div class="hc-top-text"><h3 class="hc-top-title"></h3><div class="hc-top-sub"></div></div>' +
      '<div class="hc-units" role="group" aria-label="Units"></div>';
    dash = document.createElement("div"); dash.className = "hc-dash"; dash.style.display = "none";
    var first = root.querySelector(".hc-label");
    root.insertBefore(topEl, first); root.insertBefore(dash, first);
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
  function n1(v) { return v === null || v === undefined ? null : Math.round(v * 10) / 10; }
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
  function compassSvg(deg) {
    var ticks = "", i;
    for (i = 0; i < 16; i++) {
      var a = i * 22.5 * Math.PI / 180, r1 = i % 4 ? 26 : 24;
      ticks += '<line x1="' + (32 + r1 * Math.sin(a)).toFixed(1) + '" y1="' + (32 - r1 * Math.cos(a)).toFixed(1) + '" x2="' + (32 + 29 * Math.sin(a)).toFixed(1) + '" y2="' + (32 - 29 * Math.cos(a)).toFixed(1) + '" stroke="#9a978d" stroke-width="' + (i % 4 ? 1 : 1.6) + '"/>';
    }
    // A green line from the center out toward where the wind comes from.
    var ptr = deg === null || deg === undefined ? "" :
      '<g transform="rotate(' + deg + ' 32 32)"><line x1="32" y1="32" x2="32" y2="5" stroke="' + GREEN + '" stroke-width="3" stroke-linecap="round"/></g>' +
      '<circle cx="32" cy="32" r="2.6" fill="' + GREEN + '"/>';
    return '<svg class="hc-compass" viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="29" fill="#fff" stroke="#c9c5b9" stroke-width="1.2"/>' + ticks +
      '<text x="32" y="22.5" text-anchor="middle" font-size="8" font-weight="700" fill="#2b2a26" font-family="Poppins, sans-serif">N</text>' + ptr + "</svg>";
  }
  // Temperature dial: a 270-degree scale, -40..120 F or -40..50 C, whose
  // band and tick marks take their colors from TEMP_TABLE.
  function tempDialSvg(f) {
    var C = metric(), lo = -40, hi = C ? 50 : 120, minor = C ? 5 : 10, major = C ? 20 : 40;
    var cx = 60, cy = 60, R = 50;
    function ang(v) { return (-135 + 270 * (Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo)) * Math.PI / 180; }
    function pt(v, r) { var a = ang(v); return (cx + r * Math.sin(a)).toFixed(2) + " " + (cy - r * Math.cos(a)).toFixed(2); }
    function col(v) { return "rgb(" + interpColor(C ? v + 273.15 : fToK(v), TEMP_TABLE).map(Math.round).join(",") + ")"; }
    var out = "", step = (hi - lo) / 90, v;
    for (v = lo; v < hi - 1e-9; v += step)   // colored band, in short arcs
      out += '<path d="M' + pt(v, R) + " A" + R + " " + R + " 0 0 1 " + pt(Math.min(hi, v + step * 1.08), R) + '" stroke="' + col(v + step / 2) + '" stroke-width="7" fill="none"/>';
    for (v = lo; v <= hi + 1e-9; v += minor) {
      var isMajor = (v - lo) % major === 0 || v === hi || v === 0;
      out += '<path d="M' + pt(v, R - 5) + " L" + pt(v, isMajor ? R - 13 : R - 9) + '" stroke="' + col(v) + '" stroke-width="' + (isMajor ? 2.4 : 1.6) + '" stroke-linecap="round"/>';
      if ((v - lo) % major === 0 || v === 0) {
        var a = ang(v), lx = cx + (R - 20) * Math.sin(a), ly = cy - (R - 20) * Math.cos(a) + 2.6;
        out += '<text x="' + lx.toFixed(1) + '" y="' + ly.toFixed(1) + '" text-anchor="middle" font-size="7.5" fill="#5a584f" font-family="Poppins, sans-serif">' + v + "</text>";
      }
    }
    if (f !== null) {
      var t = C ? (f - 32) * 5 / 9 : f;
      out += '<path d="M' + pt(t, 9) + " L" + pt(t, R - 3) + '" stroke="#2b2a26" stroke-width="2.6" stroke-linecap="round"/>' +
        '<circle cx="' + cx + '" cy="' + cy + '" r="4.5" fill="#2b2a26"/>' +
        '<circle cx="' + pt(t, R).split(" ")[0] + '" cy="' + pt(t, R).split(" ")[1] + '" r="5" fill="' + col(t) + '" stroke="#fff" stroke-width="1.6"/>' +
        '<text x="60" y="104" text-anchor="middle" font-size="17" font-weight="700" fill="#2b2a26" font-family="Poppins, sans-serif">' + (Math.round(t * 10) / 10).toFixed(1) + (C ? "\u00b0C" : "\u00b0F") + "</text>";
    }
    return '<svg class="hc-dial" viewBox="0 0 120 112" role="img" aria-label="' + (f === null ? "Temperature unavailable" : "Temperature dial") + '">' + out + "</svg>";
  }

  function tile(label, body, wide) {
    return '<section class="hc-tile' + (wide ? " wide" : "") + '" aria-label="' + esc(label) + '"><div class="hc-tl">' + esc(label) + "</div>" + body + "</section>";
  }

  function renderDashboard(d) {
    var c = d && d.current;
    var show = state.mode === "current" && d && d.is_today && c;
    dash.style.display = show ? "" : "none";
    topEl.querySelector(".hc-top-title").textContent = show ? "Current Conditions" : "";
    topEl.querySelector(".hc-top-sub").textContent = show
      ? d.station.label + " \u2022 Updated: " + hm(c.epoch) + " PT" + (d.stale ? " \u2022 station data delayed" : "") : "";
    if (!show) { dash.innerHTML = ""; return; }

    var u = tUnit(), su = sUnit();
    var tF = c.temp_c === null ? null : c.temp_c * 9 / 5 + 32;
    var dF = c.dew_c === null ? null : c.dew_c * 9 / 5 + 32;
    var fF = c.feels_c === null ? null : c.feels_c * 9 / 5 + 32;
    function tv(f) { return f === null ? "\u2014" : n1(tConv(f)).toFixed(1) + u; }
    function sv(ms) { return ms === null || ms === undefined ? "\u2014" : n1(sConv(ms * 2.23694)).toFixed(1) + " " + su; }
    var html = "";

    html += tile("Temperature",
      '<div class="hc-temp-row">' + tempDialSvg(tF) +
      '<div class="hc-tline">Feels like <b>' + tv(fF) + "</b><br>Dew point <b>" + tv(dF) + "</b><br>Humidity <b>" + (c.rh === null ? "\u2014" : c.rh + "%") + "</b></div></div>", true);

    var dir = c.dir_deg, card = dir === null || dir === undefined ? "" : DIRS[Math.round(dir / 22.5) % 16];
    html += tile("Wind",
      '<div class="hc-wind-row">' + compassSvg(c.wind_ms > 0 ? dir : null) +
      '<div class="hc-wind-col"><div class="hc-tv"' + (c.wind_ms === null ? "" : chipStyle(chipColors(interpColor(c.wind_ms, WIND_TABLE)))) + ">" +
      (card && c.wind_ms > 0 ? "<small>" + card + "</small> " : "") + sv(c.wind_ms) + "</div>" +
      '<div class="hc-tline">Gust <b>' + sv(c.gust_ms) + "</b> \u2022 Lull <b>" + sv(c.lull_ms) + "</b>" +
      (card && c.wind_ms > 0 ? "<br>From <b>" + card + "</b> (" + Math.round(dir) + "\u00b0)" : c.wind_ms === 0 ? "<br>Calm" : "") + "</div></div></div>", true);

    var trend = c.pressure_trend, arrow = trend === "rising" ? "\u2197" : trend === "falling" ? "\u2198" : trend === "steady" ? "\u2192" : "";
    html += tile("Pressure",
      '<div class="hc-tv"' + (c.slp_mb === null ? "" : chipStyle(chipColors(interpColor(c.slp_mb * 100, PRESSURE_TABLE)))) + ">" +
      (c.slp_mb === null ? "\u2014" : c.slp_mb.toFixed(1) + " <small>mb</small>") + "</div>" +
      '<div class="hc-tline">' + (trend ? arrow + " <b>" + trend.charAt(0).toUpperCase() + trend.slice(1) + "</b>" : "Trend unavailable") +
      (c.slp_change_3h_mb !== null && c.slp_change_3h_mb !== undefined ? "<br>" + (c.slp_change_3h_mb > 0 ? "+" : c.slp_change_3h_mb < 0 ? "\u2212" : "") + Math.abs(c.slp_change_3h_mb).toFixed(1) + " mb in 3 h" : "") + "</div>");

    html += tile("Rain Today",
      '<div class="hc-tv plain">' + rainText(c.rain_today_mm) + "</div>" +
      '<div class="hc-tline">Rate <b>' + rainText(c.rain_rate_mmh, true) + "</b><br>Past hour <b>" + rainText(c.rain_1h_mm) + "</b></div>");

    var uv = c.uv, band = uv === null || uv === undefined ? null : uvBand(uv);
    html += tile("Solar",
      '<div class="hc-tv plain">' + (c.solar_wm2 === null || c.solar_wm2 === undefined ? "\u2014" : Math.round(c.solar_wm2) + " <small>W/m\u00b2</small>") + "</div>" +
      '<div class="hc-tline">UV <b>' + (band ? uv.toFixed(1) + '</b><span class="hc-uv" style="background:' + band[1] + ";color:" + band[2] + '">' + band[0] + "</span>" : "\u2014</b>") +
      (c.lux === null || c.lux === undefined ? "" : "<br>Brightness <b>" + Math.round(c.lux).toLocaleString("en-US") + " lux</b>") + "</div>");

    var ls = c.last_strike_epoch, lsText = "No strikes recorded";
    if (ls) {
      var sameDay = fmtYMD.format(new Date(ls * 1000)) === d.date;
      lsText = "Last strike <b>" + (sameDay ? "" : fmtShort.format(ymdToUTCDate(fmtYMD.format(new Date(ls * 1000)))) + ", ") + hm(ls) + "</b>" +
        (c.last_strike_km !== null && c.last_strike_km !== undefined ? " \u2022 " + distText(c.last_strike_km) : "");
    }
    html += tile("Lightning",
      '<div class="hc-tv plain">' + (c.strikes_3h === null || c.strikes_3h === undefined ? "\u2014" : c.strikes_3h + " <small>strike" + (c.strikes_3h === 1 ? "" : "s") + " in 3 h</small>") + "</div>" +
      '<div class="hc-tline">' + lsText + "</div>");

    dash.innerHTML = html;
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
        state.kind = k;
        try { window.localStorage.setItem("hcKind", k); } catch (e) {}
        renderKindRow();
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
  });

  // Auto-refresh "Current" every 5 minutes while the page stays open. The
  // next fetch is timed to just after the server's 5-minute cache expires
  // (fetched_at + 5 min), so each refresh brings new data rather than the
  // same cached copy. Hidden tabs skip refreshes and catch up when shown.
  var refreshTimer = null;
  function nextDue(data) {
    var now = Date.now(), f = Date.parse(data.fetched_at);
    if (data.stale || isNaN(f)) return now + 60 * 1000;
    return Math.min(now + REFRESH_MS + 5000, Math.max(now + 30 * 1000, f + REFRESH_MS + 5000));
  }
  function scheduleRefresh() {
    clearTimeout(refreshTimer); refreshTimer = null;
    if (state.mode !== "current") return;
    var hit = cache.today, wait = hit ? Math.max(1000, hit.due - Date.now()) : 60 * 1000;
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
