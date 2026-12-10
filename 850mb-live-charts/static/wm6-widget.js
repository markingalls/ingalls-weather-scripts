// 850 mb temperature live charts: WM-6 ensemble spread vs. 1991-2020
// climatology, drawn in the visitor's browser. Loaded by widget.html (the
// WordPress Custom HTML block), which supplies the #wm6-widget markup and
// styles. Same look as 850-700-temp-chart/build_chart.py's PNG.
(function () {
  "use strict";

  var CHART_JS_URL = "https://cdn.jsdelivr.net/npm/chart.js@4.6.3/dist/chart.umd.min.js";
  var CHART_JS_SRI = "sha384-15+MaZPOQzB6LgzespevqKOM2SRE6r5627BhWsFOtm0OQQS0adbw35Gsmt3mxPVE";

  var root = document.getElementById("wm6-widget");
  var API = root.getAttribute("data-api");
  var LOGO_URL = root.getAttribute("data-logo");
  var PINNED = root.getAttribute("data-loc");
  var SHOW_BUTTONS = root.getAttribute("data-buttons") !== "0";
  var TZ = "America/Los_Angeles";
  var FONT = "Poppins, -apple-system, 'Segoe UI', Roboto, sans-serif";

  var BG = "#f7f6f2", INK = "#2b2a26", INK2 = "#5a584f";
  var GREEN = "#164f29", CLIMO = "#c9531c", GRID = "rgba(0,0,0,0.25)";
  var BAND = function (a) { return "rgba(22,79,41," + a + ")"; };
  var A_OUTER = 0.14, A_WIDE = 0.28, A_MID = 0.46;   // p01-p99, p10-p90, p25-p75

  // Cities known before the first response arrives (the server sends the
  // same list); slug -> button label.
  var LOCS = [["tricities", "Tri-Cities"], ["hermiston", "Hermiston"], ["portland", "Portland"], ["seattle", "Seattle"],
              ["spokane", "Spokane"], ["eugene", "Eugene"], ["bellingham", "Bellingham"], ["bend", "Bend"],
              ["princegeorge", "Prince George"]];

  var state = { loc: "tricities", units: "C" };
  try {
    var savedLoc = window.localStorage.getItem("wm6Loc"); if (savedLoc) state.loc = savedLoc;
    var savedUnits = window.localStorage.getItem("wm6Units"); if (savedUnits === "C" || savedUnits === "F") state.units = savedUnits;
  } catch (e) {}
  if (PINNED) state.loc = PINNED;
  if (!LOCS.some(function (l) { return l[0] === state.loc; })) state.loc = LOCS[0][0];

  // ---------- units and time (always 24-hour, Pacific) ----------
  function conv(c) { return c === null ? null : state.units === "F" ? c * 9 / 5 + 32 : c; }
  function unit() { return state.units === "F" ? "\u00b0F" : "\u00b0C"; }
  var fmtDay = new Intl.DateTimeFormat("en-US", { timeZone: TZ, month: "short", day: "numeric" });
  var fmtTip = new Intl.DateTimeFormat("en-US", { timeZone: TZ, weekday: "short", month: "short", day: "numeric" });
  var fmtHM = new Intl.DateTimeFormat("en-GB", { timeZone: TZ, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  var fmtParts = new Intl.DateTimeFormat("en-US", { timeZone: TZ, year: "numeric", month: "numeric", day: "numeric", hour: "numeric", hourCycle: "h23" });
  function tipTime(ms) { return fmtTip.format(new Date(ms)) + " " + fmtHM.format(new Date(ms)); }
  function pacificMidnights(minMs, maxMs) {
    // Every local midnight in [minMs, maxMs], found hour by hour (DST-proof).
    var out = [], t = Math.ceil(minMs / 3600000) * 3600000;
    for (; t <= maxMs; t += 3600000) {
      var p = fmtParts.formatToParts(new Date(t)), h = 0;
      p.forEach(function (x) { if (x.type === "hour") h = parseInt(x.value, 10) % 24; });
      if (h === 0) out.push(t);
    }
    return out;
  }
  function initLabel(iso) {   // "2026-12-10 12:00 UTC"
    var d = new Date(iso);
    if (isNaN(d)) return iso;
    return d.toISOString().slice(0, 10) + " " + d.toISOString().slice(11, 16) + " UTC";
  }
  function coordLabel(lat, lon) {
    return (lat >= 0 ? "N" : "S") + Math.abs(lat).toFixed(2) + "\u00b0, " + (lon >= 0 ? "E" : "W") + Math.abs(lon).toFixed(2) + "\u00b0";
  }
  function niceAxis(lo, hi, target) {
    var raw = Math.max(hi - lo, 1e-6) / (target || 6), mag = Math.pow(10, Math.floor(Math.log10(raw)));
    var step = [1, 2, 2.5, 5, 10].map(function (m) { return m * mag; }).filter(function (v) { return v >= raw; })[0];
    if (step < 1) step = 1;
    return { min: Math.floor(lo / step) * step, max: Math.ceil(hi / step) * step, step: step };
  }

  // ---------- chart definition from one API response ----------
  function build(d) {
    var s = d.series, xs = s.t.map(function (t) { return t * 1000; });
    function pts(key) { return xs.map(function (x, i) { return { x: x, y: conv(s[key][i]) }; }); }
    function vals(key) { return s[key].filter(function (v) { return v !== null; }).map(conv); }
    // y-axis fixed to the p10/p90 envelope plus a margin (5 C / 9 F), as
    // the PNG did, so a few p01/p99 outliers don't stretch it.
    var pad = state.units === "F" ? 9 : 5;
    var lo = Math.min.apply(null, vals("p10").concat(vals("climo"))) - pad;
    var hi = Math.max.apply(null, vals("p90").concat(vals("climo"))) + pad;
    var y = niceAxis(lo, hi, 7);
    return {
      title: d.level + " mb Temperature at " + d.label,
      sub: d.model + " Init " + initLabel(d.init) + " \u2022 " + coordLabel(d.lat, d.lon) + (d.stale ? " \u2022 forecast update delayed" : ""),
      xMin: xs[0], xMax: xs[xs.length - 1], y: y,
      fileName: "850mb-" + d.loc + "-" + new Date(d.init).toISOString().slice(0, 13).replace("T", "-") + "z.png",
      // Index order matters for the fills (fill: n = "to dataset n").
      // "order" decides drawing: higher is drawn first (further back).
      datasets: [
        { label: "Ensemble mean", data: pts("mean"), borderColor: GREEN, borderWidth: 2.6, order: 0 },
        { label: "Climo (" + d.climo_period + ")", data: pts("climo"), borderColor: CLIMO, borderWidth: 2, borderDash: [7, 4], order: 1 },
        { label: "p01", data: pts("p01"), borderWidth: 0, order: 4 },
        { label: "p99", data: pts("p99"), borderWidth: 0, backgroundColor: BAND(A_OUTER), fill: 2, order: 4 },
        { label: "p10", data: pts("p10"), borderWidth: 0, order: 3 },
        { label: "10\u201390th percentile", data: pts("p90"), borderWidth: 0, backgroundColor: BAND(A_WIDE), fill: 4, order: 3 },
        { label: "p25", data: pts("p25"), borderWidth: 0, order: 2 },
        { label: "25\u201375th percentile", data: pts("p75"), borderWidth: 0, backgroundColor: BAND(A_MID), fill: 6, order: 2 }
      ],
      raw: s
    };
  }
  var LEGEND_ORDER = [0, 7, 5, 1];

  // ---------- drawing on top of the data: "now" line and logo ----------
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
  var overlayPlugin = {
    id: "w6Overlay",
    beforeDraw: function (chart) {
      var a = chart.chartArea, ctx = chart.ctx;
      ctx.save(); ctx.fillStyle = "#fff"; ctx.fillRect(a.left, a.top, a.right - a.left, a.bottom - a.top); ctx.restore();
    },
    afterDatasetsDraw: function (chart) {
      var o = chart.options.plugins.w6Overlay, a = chart.chartArea, ctx = chart.ctx, s = o.scale;
      ctx.save();
      ctx.beginPath(); ctx.rect(a.left, a.top, a.right - a.left, a.bottom - a.top); ctx.clip();
      var now = Date.now();
      if (now > chart.scales.x.min && now < chart.scales.x.max) {
        var nx = chart.scales.x.getPixelForValue(now);
        ctx.strokeStyle = "#000"; ctx.lineWidth = s; ctx.setLineDash([2 * s, 3 * s]);
        ctx.beginPath(); ctx.moveTo(nx, a.top); ctx.lineTo(nx, a.bottom); ctx.stroke(); ctx.setLineDash([]);
      }
      if (logoImg) {
        var lw = Math.max(26 * s, Math.min(70 * s, (a.right - a.left) * 0.08)), inset = 10 * s;
        var lh = lw * logoImg.naturalHeight / logoImg.naturalWidth;
        ctx.drawImage(logoImg, a.right - inset - lw, a.bottom - inset - lh, lw, lh);
      }
      ctx.restore();
    }
  };

  function chartConfig(def, opts) {
    var s = opts.scale, narrow = opts.narrow;
    var tickFont = { family: FONT, size: Math.round((narrow ? 10 : 11) * s) };
    var titleFont = { family: FONT, size: Math.round((narrow ? 11 : 12.5) * s), weight: "500" };
    var raw = def.raw;
    return {
      type: "line",
      data: { datasets: def.datasets.map(function (ds) {
        return Object.assign({ pointRadius: 0, pointHoverRadius: 0, tension: 0, fill: false }, ds,
          { borderWidth: ds.borderWidth * s, borderDash: ds.borderDash ? ds.borderDash.map(function (v) { return v * s; }) : undefined,
            pointHoverRadius: ds.order === 0 ? 3 * s : 0 });
      }) },
      options: {
        responsive: opts.responsive, maintainAspectRatio: false, animation: false,
        devicePixelRatio: opts.dpr, parsing: false, normalized: true,
        interaction: { mode: "index", intersect: false },
        layout: { padding: { top: 4 * s, right: 8 * s } },
        scales: {
          x: {
            type: "linear", min: def.xMin, max: def.xMax,
            grid: { color: GRID, lineWidth: 0.9 * s }, border: { color: "#000", width: s },
            ticks: { color: INK2, font: tickFont, maxRotation: 0, autoSkip: false,
                     callback: function (v) { return fmtDay.format(new Date(v)); } },
            afterBuildTicks: function (axis) {
              var m = pacificMidnights(def.xMin, def.xMax), every = narrow ? 3 : 2;
              axis.ticks = m.filter(function (_, i) { return i % every === 0; }).map(function (v) { return { value: v }; });
            }
          },
          y: {
            min: def.y.min, max: def.y.max,
            grid: { color: GRID, lineWidth: 0.9 * s }, border: { color: "#000", width: s },
            title: { display: true, text: "850 mb Temperature (" + unit() + ")", color: INK, font: titleFont },
            ticks: { color: INK2, font: tickFont, stepSize: def.y.step }
          }
        },
        plugins: {
          legend: {
            position: "top", align: "start",
            labels: {
              color: INK2, font: { family: FONT, size: Math.round((narrow ? 11 : 12) * s) },
              boxWidth: 22 * s, boxHeight: 10 * s, padding: 10 * s,
              filter: function (item) { return LEGEND_ORDER.indexOf(item.datasetIndex) >= 0; },
              sort: function (a, b) { return LEGEND_ORDER.indexOf(a.datasetIndex) - LEGEND_ORDER.indexOf(b.datasetIndex); },
              generateLabels: function (chart) {
                return Chart.defaults.plugins.legend.labels.generateLabels(chart).map(function (it) {
                  var ds = chart.data.datasets[it.datasetIndex];
                  if (ds.fill !== false) { it.fillStyle = ds.backgroundColor; it.lineWidth = 0; }
                  else { it.fillStyle = ds.borderColor; it.lineWidth = 0; }
                  return it;
                });
              }
            },
            onClick: function () {}
          },
          tooltip: {
            enabled: opts.responsive, displayColors: false,
            filter: function (item) { return item.datasetIndex === 0; },
            callbacks: {
              title: function (items) { return items.length ? tipTime(items[0].parsed.x) : ""; },
              label: function (item) {
                var i = item.dataIndex, u = unit();
                function f(k) { var v = conv(raw[k][i]); return v === null ? "\u2013" : v.toFixed(1); }
                return ["Ensemble mean: " + f("mean") + u,
                        "25\u201375th: " + f("p25") + " to " + f("p75") + u,
                        "10\u201390th: " + f("p10") + " to " + f("p90") + u,
                        "Climo: " + f("climo") + u];
              }
            }
          },
          w6Overlay: { scale: s }
        }
      },
      plugins: [overlayPlugin]
    };
  }

  // ---------- square PNG export (phones: share sheet, computers: download) ----------
  var EXPORT_SIZE = 1080;
  function fitFont(ctx, text, weight, size, maxW) {
    do { ctx.font = weight + " " + size + "px " + FONT; size -= 1; } while (ctx.measureText(text).width > maxW && size > 12);
  }
  function exportSquare(d) {
    var def = build(d), S = EXPORT_SIZE, M = 56;
    var out = document.createElement("canvas"); out.width = S; out.height = S;
    var ctx = out.getContext("2d");
    ctx.fillStyle = BG; ctx.fillRect(0, 0, S, S);
    ctx.textBaseline = "alphabetic"; ctx.textAlign = "left";
    fitFont(ctx, def.title, "700", 42, S - 2 * M); ctx.fillStyle = INK; ctx.fillText(def.title, M, 92);
    fitFont(ctx, def.sub, "400", 24, S - 2 * M); ctx.fillStyle = INK2; ctx.fillText(def.sub, M, 132);

    var top = 160, chartH = S - top - 92, chartW = S - 2 * M + 24;
    var cnv = document.createElement("canvas"); cnv.width = chartW; cnv.height = chartH;
    cnv.style.width = chartW + "px"; cnv.style.height = chartH + "px";
    var holder = document.createElement("div");
    holder.style.cssText = "position:fixed;left:-99999px;top:0;width:" + chartW + "px;height:" + chartH + "px;";
    holder.appendChild(cnv); document.body.appendChild(holder);
    var ch = new Chart(cnv, chartConfig(def, { scale: 1.75, narrow: false, responsive: false, dpr: 1 }));
    ctx.drawImage(cnv, M - 24, top, chartW, chartH);
    ch.destroy(); document.body.removeChild(holder);

    ctx.font = "400 17px " + FONT; ctx.fillStyle = INK2; ctx.textAlign = "center";
    ctx.fillText("WindBorne WeatherMesh-6 (ensemble) / NOAA NCEP\u2013NCAR Reanalysis (climatology)", S / 2, S - 54);
    ctx.font = "400 20px " + FONT; ctx.fillText("Ingalls Weather", S / 2, S - 24);
    saveCanvas(out, def.fileName);
  }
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
    // Built synchronously so the share still counts as part of the tap.
    if (useShareSheet()) {
      try {
        var file = pngFile(out, name);
        if (navigator.canShare({ files: [file] })) {
          navigator.share({ files: [file] }).catch(function (e) {
            if (!e || e.name !== "AbortError") downloadCanvas(out, name);
          });
          return;
        }
      } catch (e) { /* fall through to a download */ }
    }
    downloadCanvas(out, name);
  }

  // ---------- page ----------
  var el = {
    title: root.querySelector(".w6-title"), sub: root.querySelector(".w6-sub"),
    canvas: root.querySelector("canvas"), msg: root.querySelector(".w6-msg"), btn: root.querySelector(".w6-export"),
    locRow: document.getElementById("w6-loc-row"), locLabel: document.getElementById("w6-loc-label"),
    unitRow: document.getElementById("w6-unit-row")
  };
  var chart = null, chartNarrow = null, current = null, cache = {}, refreshTimer = null, seq = 0;

  function button(text, active, onClick) {
    var b = document.createElement("button");
    b.type = "button"; b.className = "w6-btn" + (active ? " active" : ""); b.textContent = text;
    b.addEventListener("click", onClick);
    return b;
  }
  function renderButtons() {
    el.locRow.innerHTML = "";
    el.locRow.style.display = el.locLabel.style.display = SHOW_BUTTONS ? "" : "none";
    LOCS.forEach(function (l) {
      el.locRow.appendChild(button(l[1], l[0] === state.loc, function () {
        if (state.loc === l[0]) return;
        state.loc = l[0];
        try { window.localStorage.setItem("wm6Loc", state.loc); } catch (e) {}
        renderButtons(); load();
      }));
    });
    el.unitRow.innerHTML = "";
    [["C", "\u00b0C"], ["F", "\u00b0F"]].forEach(function (u) {
      el.unitRow.appendChild(button(u[1], u[0] === state.units, function () {
        if (state.units === u[0]) return;
        state.units = u[0];
        try { window.localStorage.setItem("wm6Units", state.units); } catch (e) {}
        renderButtons(); if (current) draw(current);
      }));
    });
  }
  function showMessage(text) {
    el.msg.textContent = text; el.msg.style.display = text ? "flex" : "none";
    if (text) el.btn.disabled = true;
  }
  function draw(d) {
    current = d;
    var def = build(d), narrow = el.canvas.parentNode.clientWidth < 520;
    el.title.textContent = def.title; el.sub.textContent = def.sub;
    if (chart && chartNarrow === narrow) {
      var cfg = chartConfig(def, { scale: 1, narrow: narrow, responsive: true });
      chart.data = cfg.data; chart.options = cfg.options; chart.update("none");
    } else {
      if (chart) chart.destroy();
      chart = new Chart(el.canvas, chartConfig(def, { scale: 1, narrow: narrow, responsive: true }));
      chartNarrow = narrow;
    }
    showMessage(""); el.btn.disabled = false;
  }

  // Copies expire at the server's refresh times (00:50, 03:50, ... UTC);
  // ask again a minute after the next one.
  function nextRefreshMs() {
    var now = new Date(), t = new Date(now);
    t.setUTCMinutes(50, 0, 0); t.setUTCHours(t.getUTCHours() - t.getUTCHours() % 3);
    while (t <= now) t = new Date(t.getTime() + 3 * 3600000);
    return t.getTime() + 60000;
  }
  function load() {
    var loc = state.loc, my = ++seq, hit = cache[loc];
    clearTimeout(refreshTimer);
    refreshTimer = setTimeout(function () { if (!document.hidden) load(); }, Math.max(30000, nextRefreshMs() - Date.now()));
    if (hit && Date.now() < hit.due) { draw(hit.data); return; }
    if (!current || current.loc !== loc) showMessage("Loading forecast\u2026");
    fetch(API + "?loc=" + encodeURIComponent(loc), { mode: "cors" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (d) {
        cache[loc] = { data: d, due: d.stale ? Date.now() + 5 * 60000 : nextRefreshMs() };
        if (my === seq) draw(d);
      })
      .catch(function () {
        if (my !== seq) return;
        if (current && current.loc === loc) return;   // keep what's on screen
        showMessage("The forecast couldn't be loaded right now. Please try again in a few minutes.");
      });
  }
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden && (!cache[state.loc] || Date.now() >= cache[state.loc].due)) load();
  });
  window.addEventListener("resize", function () {
    if (!chart || !current) return;
    var narrow = el.canvas.parentNode.clientWidth < 520;
    if (narrow !== chartNarrow) draw(current);
  });
  el.btn.addEventListener("click", function () { if (current) exportSquare(current); });

  function loadChartJs() {
    if (window.Chart) return Promise.resolve();
    return new Promise(function (resolve, reject) {
      var s = document.createElement("script");
      s.src = CHART_JS_URL; s.integrity = CHART_JS_SRI; s.crossOrigin = "anonymous";
      s.onload = resolve; s.onerror = reject; document.head.appendChild(s);
    });
  }

  renderButtons();
  showMessage("Loading forecast\u2026");
  var fontsReady = document.fonts && document.fonts.load
    ? Promise.all(["400", "500", "700"].map(function (w) { return document.fonts.load(w + " 16px Poppins"); })).catch(function () {})
    : Promise.resolve();
  Promise.all([loadChartJs(), loadLogo(), fontsReady])
    .then(load)
    .catch(function () { showMessage("The chart library didn't load. Please refresh the page."); });
})();
