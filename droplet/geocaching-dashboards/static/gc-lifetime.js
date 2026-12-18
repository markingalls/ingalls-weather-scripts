// Geocaching Lifetime Stats -- records and a Maidenhead (QTH) grid map from
// a My Finds Pocket Query. Loaded by widget-lifetime.html after gc-common.js.
// Ported from the geocaching-dashboard repo's Lifetime-Stats branch
// (lifetime_stats.html, v2.x.6).
(function () {
  "use strict";
  var G = window.GCW, root = document.getElementById("gc-lifetime");
  if (!G || !root) return;
  var esc = G.esc, fmtInt = G.fmtInt, plural = G.plural;

  var libs = Promise.all([G.loadLib("leafletCss"), G.loadLib("leaflet")]);
  libs.catch(function () { /* reported when a file is loaded */ });
  var state = { xml: null, all: [], stats: null, built: false, chart: null, map: null, layer: null, blank: null, refLon: 0, fit: true };

  var shell = G.buildShell({
    root: root,
    title: "Lifetime Stats",
    subtitle: "Every find you've logged, from a My Finds Pocket Query.",
    fields: G.commonFields(),
    helpTitle: "How to use Lifetime Stats",
    helpHtml: G.HELP_COMMON +
      "<h3>3. Explore</h3><ul><li>The <b>QTH grid map</b> shades each Maidenhead grid square (the locator system ham radio operators use) by how many caches you've found in it. Pick 2-, 4- or 6-character squares.</li>" +
      "<li><b>Outline empty squares</b> draws the squares you haven't found a cache in yet, in the part of the map you're looking at. Zoom in to see 6-character ones.</li>" +
      "<li>The image button saves a square summary card to share; on a phone it opens the share sheet.</li></ul>" +
      G.HELP_SETTINGS +
      "<h3>Notes</h3><ul><li>Home is optional. With it you also get your closest and furthest finds, and how far your cache centroid is from home.</li>" +
      "<li>The cache centroid is the center of mass of your finds, averaged on the globe (the same method Project-GC appears to use). Far-off finds pull it toward them.</li>" +
      "<li>Largest grid cluster: your biggest group of found-in 4-character squares that connect through shared edges. Squares that touch only at a corner don't connect.</li>" +
      "<li>Locationless caches count in the totals, but not on the map or in the distances.</li></ul>",
    emptyHtml: "Load your Pocket Query to see your lifetime records, finds by year and a Maidenhead (QTH) grid map of everywhere you've cached.",
    onFile: function (xml) {
      state.xml = xml;
      parse();
      if (!state.all.length) {
        shell.setStatus("No finds found in that file. Use the My Finds Pocket Query, which includes your Found it logs.", true);
        return;
      }
      state.fit = true;
      return libs.then(function () {
        render();
        shell.setStatus("Loaded " + plural(state.all.length, "find") + ".");
      }, function () { throw new Error("The map library didn't load. Check your connection and reload the page."); });
    },
    onChange: function (key) {
      if (!state.xml) return;
      if (key === "offset") parse();
      render();
    },
    onTheme: function () { if (state.built) render(); },
    onSave: function () { if (state.stats) saveCard(state.stats); }
  });
  function parse() { state.all = G.parseFinds(state.xml, G.readCommon(shell).offset); }

  // ---------- Maidenhead grid squares ----------
  function maidenhead(lat, lon, prec) {
    if (!isFinite(lat) || !isFinite(lon) || lat < -90 || lat > 90 || lon < -180 || lon > 180) return null;
    var A = 65, x = Math.min(lon + 180, 359.999999), y = Math.min(lat + 90, 179.999999);
    var loc = String.fromCharCode(A + Math.floor(x / 20)) + String.fromCharCode(A + Math.floor(y / 10));
    if (prec <= 2) return loc;
    x %= 20; y %= 10;
    loc += Math.floor(x / 2) + "" + Math.floor(y);
    if (prec <= 4) return loc;
    x %= 2; y %= 1;
    return loc + String.fromCharCode(A + Math.floor(x * 12)) + String.fromCharCode(A + Math.floor(y * 24));
  }
  function gridBounds(loc) {
    var A = 65, s = loc.toUpperCase();
    var west = (s.charCodeAt(0) - A) * 20 - 180, south = (s.charCodeAt(1) - A) * 10 - 90, w = 20, h = 10;
    if (s.length >= 4) { west += (s.charCodeAt(2) - 48) * 2; south += s.charCodeAt(3) - 48; w = 2; h = 1; }
    if (s.length >= 6) { west += (s.charCodeAt(4) - A) * (2 / 24); south += (s.charCodeAt(5) - A) / 24; w = 2 / 24; h = 1 / 24; }
    return { south: south, west: west, north: south + h, east: west + w };
  }
  var STEP = { 2: { dLat: 10, dLon: 20 }, 4: { dLat: 1, dLon: 2 }, 6: { dLat: 1 / 24, dLon: 1 / 12 } };
  var TOTAL = { 2: 18 * 18, 4: 18 * 18 * 100, 6: 18 * 18 * 100 * 576 };
  // The color table from the geocache_grid repo (get_color in its notebooks):
  // lower edge of each step, same colors in light and dark.
  var BINS = [1, 5, 10, 25, 50, 75, 100, 250, 500, 1000];
  var GRID_COLORS = ["#fbfbb9", "#d4f1a1", "#b0d8a7", "#7fcdbb", "#41b6c4",
                     "#1d91c0", "#225ea8", "#253494", "#081d58", "#000000"];
  function binOf(n) { var b = 0; for (var i = 0; i < BINS.length; i++) if (n >= BINS[i]) b = i; return b; }

  // Largest set of found 4-character squares joined edge to edge (corners
  // alone don't count). Columns wrap at the dateline; rows stop at the poles.
  function largestCluster(counts) {
    var key = function (x, y) { return x * 180 + y; }, cells = new Map();
    counts.forEach(function (n, g) {
      var x = (g.charCodeAt(0) - 65) * 10 + +g[2], y = (g.charCodeAt(1) - 65) * 10 + +g[3];
      cells.set(key(x, y), { x: x, y: y, n: n });
    });
    var seen = new Set(), best = { squares: 0, finds: 0 };
    cells.forEach(function (c, k) {
      if (seen.has(k)) return;
      var stack = [c], squares = 0, finds = 0;
      seen.add(k);
      while (stack.length) {
        var q = stack.pop(); squares++; finds += q.n;
        [[1, 0], [-1, 0], [0, 1], [0, -1]].forEach(function (d) {
          var y = q.y + d[1]; if (y < 0 || y > 179) return;
          var nk = key((q.x + d[0] + 180) % 180, y), nc = cells.get(nk);
          if (nc && !seen.has(nk)) { seen.add(nk); stack.push(nc); }
        });
      }
      if (squares > best.squares) best = { squares: squares, finds: finds };
    });
    return best.squares ? best : null;
  }

  // Center of mass on the sphere: average the finds as 3D unit vectors and
  // project back to the surface (the usual centroid, which Project-GC's matches).
  function sphericalMean(pts) {
    if (!pts.length) return null;
    var r = Math.PI / 180, x = 0, y = 0, z = 0;
    pts.forEach(function (p) { var c = Math.cos(p.lat * r); x += c * Math.cos(p.lon * r); y += c * Math.sin(p.lon * r); z += Math.sin(p.lat * r); });
    if (Math.hypot(x, y, z) < 1e-9) return null;   // finds spread evenly round the globe: no center
    return { lat: Math.atan2(z, Math.hypot(x, y)) / r, lon: Math.atan2(y, x) / r };
  }

  // ---------- the numbers ----------
  function compute(settings) {
    var all = state.all, s = { settings: settings, total: all.length };
    var located = s.located = all.filter(function (f) { return !f.locationless; });
    var dayCounts = G.countBy(all, function (f) { return f.ymd; });
    s.dates = Array.from(dayCounts.keys()).sort();
    s.days = s.dates.length;
    s.firstYear = all[0].year; s.lastYear = all[all.length - 1].year;
    s.first = all[0]; s.mostRecent = all[all.length - 1].ymd;
    s.years = [];
    for (var y = s.firstYear; y <= s.lastYear; y++) s.years.push(y);
    var byYear = G.countBy(all, function (f) { return f.year; });
    s.yearly = s.years.map(function (yy) { return byYear.get(yy) || 0; });

    s.from365 = G.addDays(s.mostRecent, -364);
    s.last365 = all.filter(function (f) { return f.ymd >= s.from365; }).length;
    s.streak = G.longestStreak(s.dates);
    var bd = G.sortedEntries(dayCounts)[0]; s.bigDay = { date: bd[0], count: bd[1] };
    var bm = G.sortedEntries(G.countBy(all, function (f) { return f.ym; }))[0]; s.bigMonth = { ym: bm[0], count: bm[1] };

    var dayCountries = new Map();
    all.forEach(function (f) { if (!dayCountries.has(f.ymd)) dayCountries.set(f.ymd, new Set()); dayCountries.get(f.ymd).add(f.country); });
    s.mostCountries = null;
    dayCountries.forEach(function (set, d) { if (!s.mostCountries || set.size > s.mostCountries.set.size) s.mostCountries = { date: d, set: set }; });

    function fastest(n) {
      if (all.length < n) return null;
      var best = null;
      for (var i = 0; i + n - 1 < all.length; i++) {
        var days = G.dayNum(all[i + n - 1].ymd) - G.dayNum(all[i].ymd) + 1;
        if (!best || days < best.days) best = { days: days, start: all[i].ymd, end: all[i + n - 1].ymd };
      }
      return best;
    }
    s.fast100 = fastest(100); s.fast1000 = fastest(1000);

    s.travel = 0;
    var byDay = new Map();
    located.forEach(function (f, k) {
      if (k) s.travel += G.haversine(located[k - 1].lat, located[k - 1].lon, f.lat, f.lon);
      if (!byDay.has(f.ymd)) byDay.set(f.ymd, []);
      byDay.get(f.ymd).push(f);
    });
    s.bigTravelDay = null;
    byDay.forEach(function (list, d) {
      var m = 0;
      for (var k = 1; k < list.length; k++) m += G.haversine(list[k - 1].lat, list[k - 1].lon, list[k].lat, list[k].lon);
      if (!s.bigTravelDay || m > s.bigTravelDay.m) s.bigTravelDay = { date: d, m: m };
    });

    var home = settings.home;
    s.refLon = home ? home.lon : G.circularMeanLon(located.map(function (f) { return f.lon; }));
    var ex = {};
    located.forEach(function (f) {
      if (!ex.n || f.lat > ex.n.lat) ex.n = f;
      if (!ex.s || f.lat < ex.s.lat) ex.s = f;
      var d = G.wrapDeltaLon(f.lon, s.refLon);
      if (!ex.e || d > G.wrapDeltaLon(ex.e.lon, s.refLon)) ex.e = f;
      if (!ex.w || d < G.wrapDeltaLon(ex.w.lon, s.refLon)) ex.w = f;
      if (home) {
        var m = G.haversine(home.lat, home.lon, f.lat, f.lon);
        if (!ex.near || m < ex.nearM) { ex.near = f; ex.nearM = m; }
        if (!ex.far || m > ex.farM) { ex.far = f; ex.farM = m; }
      }
    });
    s.ex = ex;
    s.centroid = sphericalMean(located);

    s.countries = G.countBy(all, function (f) { return f.country; });
    s.regions = G.countBy(all, function (f) { return f.country + "::" + G.regionName(f.country, f.state); });
    s.grids = {};
    [2, 4, 6].forEach(function (p) {
      s.grids[p] = G.countBy(located, function (f) { return maidenhead(f.lat, f.lon, p); });
      s.grids[p].delete(null);
    });
    s.cluster = largestCluster(s.grids[4]);
    return s;
  }

  // ---------- page skeleton ----------
  function build() {
    var savedPrec = G.store.get("gridPrec");
    shell.results.innerHTML =
      '<div class="gcw-tiles" data-k="tiles"></div>' +
      '<div class="gcw-grid"><div class="gcw-card s12"><h3><span data-k="yeartitle">Finds by year</span>' +
        '<span class="gcw-seg" role="group" aria-label="Chart" data-k="yearview"><button type="button" data-v="year">Per year</button><button type="button" data-v="total">Cumulative</button></span></h3><div class="gcw-plot"><canvas data-k="yearly" role="img"></canvas></div><div data-k="yearlyTable"></div><div class="gcw-cap" data-k="yearcap"></div></div></div>' +
      '<div class="gcw-secthead"><h2>QTH grid map</h2><span data-k="qthsub"></span></div>' +
      '<div class="gcw-card"><div class="gcw-maptools">' +
        '<div class="gcw-seg" role="group" aria-label="Grid size" data-k="prec">' +
          [2, 4, 6].map(function (p) { return '<button type="button" data-p="' + p + '">' + p + "-character</button>"; }).join("") + "</div>" +
        G.basemapSelect() +
        '<label><input type="checkbox" data-k="blank"> Outline empty squares</label>' +
      "</div>" +
      '<div class="gcw-map" data-k="map" aria-label="Map of Maidenhead grid squares shaded by finds"></div>' +
      '<div class="gcw-legend" data-k="legend"></div><div class="gcw-cap" data-k="qthstatus"></div></div>' +
      '<div class="gcw-secthead"><h2>Records</h2><span>Dates are YYYY-MM-DD</span></div>' +
      '<div class="gcw-card"><div class="gcw-scroll" data-k="records"></div></div>';
    shell.results.hidden = false;
    shell.empty.hidden = true;
    state.built = true;
    state.prec = [2, 4, 6].indexOf(+savedPrec) >= 0 ? +savedPrec : 4;
    el("prec").querySelectorAll("button").forEach(function (b) {
      b.addEventListener("click", function () {
        state.prec = +b.getAttribute("data-p"); G.store.set("gridPrec", String(state.prec)); drawGrids(); drawBlank();
      });
    });
    el("blank").addEventListener("change", drawBlank);
    state.yearView = G.store.get("yearView") === "total" ? "total" : "year";
    el("yearview").querySelectorAll("button").forEach(function (b) {
      b.addEventListener("click", function () {
        state.yearView = b.getAttribute("data-v"); G.store.set("yearView", state.yearView); drawYearly();
      });
    });
    state.map = G.makeMap(el("map"), shell.results.querySelector(".gcw-basemap"));
    state.layer = window.L.layerGroup().addTo(state.map);
    state.blank = window.L.layerGroup().addTo(state.map);
    state.map.on("moveend", function () {
      // keep squares drawn on the copy of the world being looked at
      if (state.stats && Math.abs(state.map.getCenter().lng - state.refLon) > 90) drawGrids();
      drawBlank();
    });
  }
  function el(k) { return shell.results.querySelector('[data-k="' + k + '"]'); }

  function render() {
    var settings = G.readCommon(shell), units = shell.units;
    var s = state.stats = compute(settings);
    if (!state.built) build();
    shell.saveBtn.disabled = false;
    shell.title.textContent = "Lifetime Stats" + (settings.user ? " for " + settings.user : "");
    shell.sub.innerHTML = plural(s.total, "find") + " from " + s.firstYear + " to " + s.lastYear + " &middot; most recent find included: <b>" + esc(s.mostRecent) + "</b>";

    el("tiles").innerHTML =
      tile("hero", "Total finds", fmtInt(s.total), s.firstYear === s.lastYear ? "in " + s.firstYear : s.firstYear + " to " + s.lastYear) +
      tile("", "Caching days", fmtInt(s.days), (s.total / s.days).toFixed(2) + " finds per caching day") +
      tile("", "Countries", fmtInt(s.countries.size), plural(s.regions.size, "region")) +
      tile("", "Longest streak", plural(s.streak.len, "day"), s.streak.len > 1 ? s.streak.start + " to " + s.streak.end : "") +
      tile("", "4-character grids", fmtInt(s.grids[4].size), "of " + fmtInt(TOTAL[4]) + " worldwide");

    drawYearly();

    // map
    state.map.gcwSetBase();
    state.refLon = s.refLon;
    el("qthsub").textContent = plural(s.located.length, "find") + " on the map";
    drawGrids();
    if (state.fit) { state.fit = false; setTimeout(fitMap, 0); } else drawBlank();

    el("records").innerHTML = records(s, units);
  }

  function tile(kind, label, value, sub) {
    return '<div class="gcw-tile ' + kind + '"><div class="gcw-tl">' + esc(label) + '</div><div class="gcw-tv">' + esc(value) + "</div>" +
      (sub ? '<div class="gcw-ts">' + esc(sub) + "</div>" : "") + "</div>";
  }

  // ---------- finds by year: per year (bars) or cumulative (line) ----------
  function drawYearly() {
    var s = state.stats, total = state.yearView === "total", peakI = s.yearly.indexOf(Math.max.apply(null, s.yearly));
    el("yearview").querySelectorAll("button").forEach(function (b) {
      var on = (b.getAttribute("data-v") === "total") === total; b.classList.toggle("active", on); b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    el("yeartitle").textContent = total ? "Lifetime finds" : "Finds by year";
    var run = 0, yearEnd = s.yearly.map(function (n) { return (run += n); });
    if (total) {
      el("yearly").setAttribute("aria-label", "Cumulative finds, " + s.firstYear + " to " + s.lastYear + ", reaching " + fmtInt(s.total));
      el("yearlyTable").innerHTML = G.srTable("Lifetime finds at the end of each year", ["Year", "Total finds"], s.years.map(function (y, i) { return [String(y), fmtInt(yearEnd[i])]; }));
      var marks = [100, 500].concat([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 15, 20, 25, 30, 40, 50].map(function (k) { return k * 1000; }))
        .filter(function (m) { return m <= s.total; }).slice(-1)[0];
      el("yearcap").innerHTML = "Total: <b>" + fmtInt(s.total) + "</b> finds." +
        (marks ? " Find #" + fmtInt(marks) + " on <b>" + esc(state.all[marks - 1].ymd) + "</b>." : "");
    } else {
      el("yearly").setAttribute("aria-label", "Finds by year, " + s.firstYear + " to " + s.lastYear + ", most in " + s.years[peakI]);
      el("yearlyTable").innerHTML = G.srTable("Finds by year", ["Year", "Finds"], s.years.map(function (y, i) { return [String(y), fmtInt(s.yearly[i])]; }));
      el("yearcap").innerHTML = "Best year: <b>" + s.years[peakI] + "</b> (" + plural(s.yearly[peakI], "find") + "). Last 365 days: <b>" + fmtInt(s.last365) + "</b>.";
    }
    G.loadLib("chart").then(function () {
      if (state.chart) state.chart.destroy();
      state.chart = total ? cumulativeChart(el("yearly"), s)
        : G.columnChart(el("yearly"), root, s.years.map(String), s.yearly, function (i) { return String(s.years[i]); });
    }).catch(function () { el("yearcap").innerHTML += " <span class=dim>(The chart library didn't load.)</span>"; });
  }

  // One point per caching day, placed at year + fraction of the year, so the
  // x axis reads in plain years like the bar chart (labels centered in each year).
  function cumulativeChart(canvas, s) {
    var cs = getComputedStyle(root), v = function (k) { return cs.getPropertyValue(k).trim(); };
    var ink = v("--ink"), ink2 = v("--ink2"), font = { family: G.FONT, size: 12 }, line = v("--bar");
    var yearX = function (ymd) {
      var y = +ymd.slice(0, 4), start = G.dayNum(y + "-01-01"), len = G.dayNum((y + 1) + "-01-01") - start;
      return y + (G.dayNum(ymd) - start + 1) / len;
    };
    var perDay = G.countBy(state.all, function (f) { return f.ymd; }), run = 0;
    var pts = [{ x: yearX(s.dates[0]) - 1 / 366, y: 0, d: null }].concat(s.dates.map(function (d) { run += perDay.get(d); return { x: yearX(d), y: run, d: d, n: perDay.get(d) }; }));
    var rgb = line.replace("#", "").match(/../g).map(function (h) { return parseInt(h, 16); });
    var endLabel = {
      id: "gcwEnd",
      afterDatasetsDraw: function (chart) {
        var meta = chart.getDatasetMeta(0), last = meta.data[meta.data.length - 1], ctx = chart.ctx;
        if (!last) return;
        ctx.save(); ctx.fillStyle = ink; ctx.font = "600 12px " + G.FONT; ctx.textAlign = "right"; ctx.textBaseline = "bottom";
        ctx.fillText(fmtInt(s.total), last.x, last.y - 6); ctx.restore();
      }
    };
    return new window.Chart(canvas, {
      type: "line",
      data: { datasets: [{ data: pts, parsing: false, borderColor: line, borderWidth: 2, pointRadius: 0, pointHoverRadius: 4,
        pointHoverBackgroundColor: line, tension: 0, fill: "origin", backgroundColor: "rgba(" + rgb.join(",") + ",0.12)" }] },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false, layout: { padding: { top: 20 } },
        interaction: { mode: "nearest", axis: "x", intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: { displayColors: false, titleFont: { family: G.FONT, weight: "600" }, bodyFont: { family: G.FONT },
            filter: function (it) { return !!it.raw.d; },
            callbacks: { title: function (items) { return items[0].raw.d; },
                         label: function (it) { return fmtInt(it.raw.y) + " lifetime finds (+" + fmtInt(it.raw.n) + " that day)"; } } }
        },
        scales: {
          x: { type: "linear", min: s.firstYear, max: s.lastYear + 1, grid: { display: false }, border: { color: v("--axis") },
               afterBuildTicks: function (axis) { axis.ticks = s.years.map(function (y) { return { value: y + 0.5 }; }); },
               ticks: { color: ink2, font: font, maxRotation: 0, autoSkip: true, autoSkipPadding: 6, callback: function (t) { return String(Math.floor(t)); } } },
          y: { beginAtZero: true, grid: { color: v("--grid") }, border: { display: false },
               ticks: { color: ink2, font: font, precision: 0, maxTicksLimit: 6, callback: function (t) { return t >= 10000 ? (t / 1000) + "K" : fmtInt(t); } } }
        }
      },
      plugins: [endLabel]
    });
  }

  // ---------- QTH map ----------
  function colors() { return GRID_COLORS; }
  function drawGrids() {
    var L = window.L, s = state.stats, map = state.map, prec = state.prec, ramp = colors(), dark = G.isDark();
    el("prec").querySelectorAll("button").forEach(function (b) {
      var on = +b.getAttribute("data-p") === prec; b.classList.toggle("active", on); b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    state.layer.clearLayers();
    var ref = map.getCenter ? map.getCenter().lng : s.refLon;
    if (state.fit) ref = s.refLon;
    state.refLon = ref;
    var counts = s.grids[prec];
    counts.forEach(function (n, grid) {
      var b = gridBounds(grid), w = G.wrapLonToRef(b.west, ref), e = w + (b.east - b.west);
      L.rectangle([[b.south, w], [b.north, e]], {
        color: dark ? "#ffffff" : "#0b0b0b", weight: 0.6, opacity: dark ? 0.35 : 0.45,
        fillColor: ramp[binOf(n)], fillOpacity: 0.65
      }).bindTooltip("<b>" + esc(grid) + "</b><br>" + plural(n, "find"), { sticky: true, direction: "top" }).addTo(state.layer);
    });
    el("legend").innerHTML = "<span>Finds per square:</span>" + BINS.map(function (lo, i) {
      var hi = BINS[i + 1] ? BINS[i + 1] - 1 : null;
      return '<span><span class="gcw-sw" style="background:' + ramp[i] + '"></span>' + (hi === null ? fmtInt(lo) + "+" : lo === hi ? lo : lo + "–" + hi) + "</span>";
    }).join("");
    el("qthstatus").innerHTML = "<b>" + fmtInt(counts.size) + "</b> of " + fmtInt(TOTAL[prec]) + " " + prec + "-character squares (" +
      pct(counts.size, TOTAL[prec], prec === 2 ? 1 : prec === 4 ? 2 : 4) + "%)";
  }
  function drawBlank() {
    var L = window.L, map = state.map, s = state.stats;
    state.blank.clearLayers();
    if (!el("blank").checked || !s) return;
    var prec = state.prec, st = STEP[prec], counts = s.grids[prec], b = map.getBounds();
    var south = Math.max(-90, b.getSouth()), north = Math.min(90, b.getNorth()), west = b.getWest(), east = b.getEast();
    if ((east - west) / st.dLon * (north - south) / st.dLat > 4000) {
      el("qthstatus").innerHTML += ' <span class="dim">&middot; Zoom in to outline empty squares.</span>';
      return;
    }
    var dark = G.isDark(), lat0 = Math.floor((south + 90) / st.dLat) * st.dLat - 90, lon0 = Math.floor(west / st.dLon) * st.dLon;
    for (var lat = lat0; lat < north; lat += st.dLat) {
      for (var lon = lon0; lon < east; lon += st.dLon) {
        var cLon = G.wrapLonToRef(lon + st.dLon / 2, 0), g = maidenhead(lat + st.dLat / 2, cLon, prec);
        if (!g || counts.has(g)) continue;
        L.rectangle([[lat, lon], [lat + st.dLat, lon + st.dLon]], { color: dark ? "#b9b6ad" : "#5a584f", weight: 0.6, opacity: 0.55, fill: false, interactive: false })
          .addTo(state.blank);
      }
    }
  }
  function fitMap() {
    var s = state.stats, map = state.map;
    map.invalidateSize();
    if (!s.located.length) { map.setView([30, 0], 2); return; }
    var b = window.L.latLngBounds(s.located.map(function (f) { return [f.lat, G.wrapLonToRef(f.lon, s.refLon)]; }));
    map.fitBounds(b.pad(0.08), { maxZoom: 11, animate: false });
    drawGrids(); drawBlank();
  }
  function pct(a, b, dec) { return b ? (100 * a / b).toFixed(dec) : "0"; }

  // ---------- records table ----------
  function records(s, units) {
    var ex = s.ex, home = s.settings.home;
    var cache = function (f) { return G.codeLink(f.code) + " " + esc(f.name) + " " + G.countryFlag(f.country); };
    var rel = home ? "" : ' <span class="dim">(relative to the middle of your finds; add home to measure from home)</span>';
    var rows = [
      ["Total finds", plural(s.total, "find") + " on " + plural(s.days, "caching day")],
      ["Average", (s.total / s.days).toFixed(2) + " finds per caching day"],
      ["First find", cache(s.first) + ' <span class="dim">' + s.first.ymd + "</span>"],
      ["Last 365 days", plural(s.last365, "find") + ' <span class="dim">' + s.from365 + " to " + s.mostRecent + "</span>"],
      ["Longest streak", plural(s.streak.len, "day") + " in a row" + (s.streak.len > 1 ? ' <span class="dim">' + s.streak.start + " to " + s.streak.end + "</span>" : "")],
      ["Biggest day", plural(s.bigDay.count, "find") + ' <span class="dim">' + s.bigDay.date + "</span>"],
      ["Biggest month", plural(s.bigMonth.count, "find") + ' <span class="dim">' + G.monthLabel(s.bigMonth.ym) + "</span>"],
      ["Most countries in a day", fmtInt(s.mostCountries.set.size) + " " + Array.from(s.mostCountries.set).map(G.countryFlag).join(" ") + ' <span class="dim">' + s.mostCountries.date + "</span>"],
      ["Fastest 100 finds", s.fast100 ? plural(s.fast100.days, "day") + ' <span class="dim">' + s.fast100.start + " to " + s.fast100.end + "</span>" : "—"],
      ["Fastest 1,000 finds", s.fast1000 ? plural(s.fast1000.days, "day") + ' <span class="dim">' + s.fast1000.start + " to " + s.fast1000.end + "</span>" : "—"],
      ["Distance traveled", G.fmtDistance(s.travel, units) + ' <span class="dim">find to find, as the crow flies</span>'],
      ["Furthest in a single day", s.bigTravelDay ? G.fmtDistance(s.bigTravelDay.m, units) + ' <span class="dim">' + s.bigTravelDay.date + "</span>" : "—"],
      ["Most northerly find", ex.n ? G.fmtLat(ex.n.lat) + " &middot; " + cache(ex.n) : "—"],
      ["Most southerly find", ex.s ? G.fmtLat(ex.s.lat) + " &middot; " + cache(ex.s) : "—"],
      ["Most easterly find", ex.e ? G.fmtLon(ex.e.lon) + " &middot; " + cache(ex.e) + rel : "—"],
      ["Most westerly find", ex.w ? G.fmtLon(ex.w.lon) + " &middot; " + cache(ex.w) + rel : "—"]
    ];
    if (home) {
      rows.push(["Closest find to home", G.fmtDistance(ex.nearM, units) + " &middot; " + cache(ex.near)]);
      rows.push(["Furthest find from home", G.fmtDistance(ex.farM, units) + " &middot; " + cache(ex.far)]);
    }
    if (s.centroid) rows.push(["Cache centroid", G.fmtLat(s.centroid.lat) + " " + G.fmtLon(s.centroid.lon) +
      (home ? ' <span class="dim">' + G.fmtDistance(G.haversine(home.lat, home.lon, s.centroid.lat, s.centroid.lon), units) + " from home</span>" : "")]);
    rows.push(["Countries and regions", plural(s.countries.size, "country", "countries") + ", " + plural(s.regions.size, "region")]);
    if (s.cluster) rows.push(["Largest grid cluster", plural(s.cluster.squares, "square") +
      ' <span class="dim">4-character, joined edge to edge &middot; ' + plural(s.cluster.finds, "find") + "</span>"]);
    [2, 4, 6].forEach(function (p) {
      rows.push([p + "-character QTH grids", fmtInt(s.grids[p].size) + " of " + fmtInt(TOTAL[p]) + ' <span class="dim">(' + pct(s.grids[p].size, TOTAL[p], p === 2 ? 1 : p === 4 ? 2 : 4) + "%)</span>"]);
    });
    return '<table class="gcw-table"><thead><tr><th>Record</th><th>Value</th></tr></thead><tbody>' +
      rows.map(function (r) { return '<tr><td class="k">' + r[0] + "</td><td>" + r[1] + "</td></tr>"; }).join("") + "</tbody></table>";
  }

  // ---------- summary image ----------
  function saveCard(s) {
    var units = shell.units, settings = s.settings;
    G.exportCard({
      title: "Lifetime Geocaching Stats",
      sub: (settings.user ? settings.user + " · " : "") + s.firstYear + " to " + s.lastYear + " · most recent find " + s.mostRecent,
      hero: { label: "Total finds", value: fmtInt(s.total), sub: "on " + plural(s.days, "caching day") },
      stats: [
        { label: "Countries", value: fmtInt(s.countries.size), sub: plural(s.regions.size, "region") },
        { label: "Longest streak", value: plural(s.streak.len, "day"), sub: s.streak.len > 1 ? s.streak.start + " to " + s.streak.end : "" },
        { label: "Biggest day", value: plural(s.bigDay.count, "find"), sub: s.bigDay.date },
        { label: "Distance traveled", value: G.fmtDistance(s.travel, units), sub: "as the crow flies" },
        { label: "Fastest 100 finds", value: s.fast100 ? plural(s.fast100.days, "day") : "—", sub: s.fast100 ? s.fast100.start + " to " + s.fast100.end : "" },
        { label: "4-character grids", value: fmtInt(s.grids[4].size), sub: "of " + fmtInt(TOTAL[4]) + " worldwide" }
      ],
      extra: { h: 250, draw: function (ctx, x, y, w, h) {
        G.drawBars(ctx, x, y, w, h, s.yearly, s.years.map(function (yy) { return "’" + String(yy).slice(2); }), "Finds by year");
      } },
      fileName: "geocaching-lifetime-stats" + (settings.user ? "-" + G.slug(settings.user) : "") + ".png"
    });
  }
})();
