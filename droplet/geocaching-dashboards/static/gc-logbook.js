// Geocaching Logbook -- a year in review from a My Finds Pocket Query.
// Loaded by widget-logbook.html after gc-common.js. Ported from the
// geocaching-dashboard repo's geocaching_logbook.html (v1.0.9).
(function () {
  "use strict";
  var G = window.GCW, root = document.getElementById("gc-logbook");
  if (!G || !root) return;
  var esc = G.esc, fmtInt = G.fmtInt, plural = G.plural;

  // Leaflet is needed as soon as there's a map to draw: start loading it now.
  var libs = Promise.all([G.loadLib("leafletCss"), G.loadLib("leaflet")]);
  libs.catch(function () { /* reported when a file is loaded */ });
  var state = { xml: null, all: [], year: null, stats: null, built: false, chart: null, map: null, markers: null, fit: true };

  var shell = G.buildShell({
    root: root,
    title: "Geocaching Logbook",
    subtitle: "Your year of geocaching, from a My Finds Pocket Query.",
    fields: [{ key: "year", label: "Year", type: "select" }].concat(G.commonFields()),
    helpTitle: "How to use the Geocaching Logbook",
    helpHtml: G.HELP_COMMON +
      "<h3>3. Explore</h3><ul><li>Pick the <b>Year</b> to review. It starts on your latest year.</li>" +
      "<li>Click a dot on the map for the cache, its type and the day you found it.</li>" +
      "<li>The image button saves a square summary card to share; on a phone it opens the share sheet.</li></ul>" +
      G.HELP_SETTINGS +
      "<h3>Notes</h3><ul><li>Locationless caches have no spot on the map, but they still count everywhere else.</li>" +
      "<li>Home is optional. With it, “furthest east/west” is measured from home, and the map centers on your side of the date line.</li></ul>",
    emptyHtml: "Load your Pocket Query to see your year: finds by month, big days and streaks, cache types, a D/T grid, a map, and a summary to share.",
    onFile: function (xml) {
      state.xml = xml;
      parse();
      if (!state.all.length) {
        shell.setStatus("No finds found in that file. Use the My Finds Pocket Query, which includes your Found it logs.", true);
        return;
      }
      state.year = null; state.fit = true;
      return libs.then(function () {
        render();
        shell.setStatus("Loaded " + plural(state.all.length, "find") + " from " + state.all[0].year + " to " + state.all[state.all.length - 1].year + ".");
      }, function () { throw new Error("The map library didn't load. Check your connection and reload the page."); });
    },
    onChange: function (key) {
      if (!state.xml) return;
      if (key === "offset") parse();
      if (key === "year") state.year = +shell.inputs.year.value;
      if (key === "year" || key === "offset" || key === "homeLat" || key === "homeLon") state.fit = true;
      render();
    },
    onTheme: function () { if (state.built) render(); },
    onSave: function () { if (state.stats) saveCard(state.stats); }
  });

  function parse() { state.all = G.parseFinds(state.xml, G.readCommon(shell).offset); }

  function fillYears() {
    var years = Array.from(new Set(state.all.map(function (f) { return f.year; }))).sort(function (a, b) { return b - a; });
    if (!state.year || years.indexOf(state.year) < 0) state.year = years[0];
    var sel = shell.inputs.year;
    sel.innerHTML = years.map(function (y) { return '<option value="' + y + '"' + (y === state.year ? " selected" : "") + ">" + y + "</option>"; }).join("");
    sel.disabled = false;
  }

  // ---------- the numbers ----------
  function compute(year, settings) {
    var all = state.all, finds = all.filter(function (f) { return f.year === year; });
    var located = finds.filter(function (f) { return !f.locationless; });
    var s = { year: year, finds: finds, located: located, total: finds.length, settings: settings };
    var dayCounts = G.countBy(finds, function (f) { return f.ymd; });
    s.dates = Array.from(dayCounts.keys()).sort();
    s.days = s.dates.length;
    s.monthly = new Array(12).fill(0);
    finds.forEach(function (f) { s.monthly[+f.ymd.slice(5, 7) - 1]++; });
    s.peakMonth = s.monthly.indexOf(Math.max.apply(null, s.monthly));

    s.types = G.countBy(finds, function (f) { return f.cacheType; });
    s.containers = G.countBy(finds, function (f) { return f.container; });
    s.countries = G.countBy(finds, function (f) { return f.country; });
    s.regions = G.countBy(finds, function (f) { return f.country + "::" + G.regionName(f.country, f.state); });

    var dVals = finds.filter(function (f) { return f.difficulty !== null; }), tVals = finds.filter(function (f) { return f.terrain !== null; });
    s.avgD = dVals.length ? dVals.reduce(function (a, f) { return a + f.difficulty; }, 0) / dVals.length : null;
    s.avgT = tVals.length ? tVals.reduce(function (a, f) { return a + f.terrain; }, 0) / tVals.length : null;
    s.dt = [];
    for (var i = 0; i < 9; i++) s.dt.push(new Array(9).fill(0));
    finds.forEach(function (f) {
      if (f.difficulty === null || f.terrain === null) return;
      var r = Math.round((f.difficulty - 1) * 2), c = Math.round((f.terrain - 1) * 2);
      if (r >= 0 && r < 9 && c >= 0 && c < 9) s.dt[r][c]++;
    });

    // travel, as the crow flies, in find order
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
      if (m > 0 && (!s.bigTravelDay || m > s.bigTravelDay.m)) s.bigTravelDay = { date: d, m: m };
    });

    s.streak = G.longestStreak(s.dates);
    s.topDays = G.sortedEntries(dayCounts).slice(0, 5).map(function (e) {
      var places = G.sortedEntries(G.countBy(finds.filter(function (f) { return f.ymd === e[0]; }), G.placeName));
      return { date: e[0], count: e[1], where: places.map(function (p) { return p[0]; }).slice(0, 2).join("; ") };
    });
    // busiest 7-day window
    s.bigWeek = null;
    s.dates.forEach(function (start) {
      var c = 0;
      for (var k = 0; k < 7; k++) c += dayCounts.get(G.addDays(start, k)) || 0;
      if (!s.bigWeek || c > s.bigWeek.count) s.bigWeek = { start: start, end: G.addDays(start, 6), count: c };
    });

    s.tough = finds.filter(function (f) { return f.difficulty !== null && f.terrain !== null; })
      .sort(function (a, b) { return (b.difficulty + b.terrain) - (a.difficulty + a.terrain) || b.terrain - a.terrain || a.timeMs - b.timeMs; })
      .slice(0, 5);

    // extremes; east/west are measured from home (or the middle of the year's finds)
    s.refLon = settings.home ? settings.home.lon : G.circularMeanLon(located.map(function (f) { return f.lon; }));
    var ex = { n: null, s: null, e: null, w: null, hi: null, lo: null };
    located.forEach(function (f) {
      if (!ex.n || f.lat > ex.n.lat) ex.n = f;
      if (!ex.s || f.lat < ex.s.lat) ex.s = f;
      var d = G.wrapDeltaLon(f.lon, s.refLon);
      if (!ex.e || d > G.wrapDeltaLon(ex.e.lon, s.refLon)) ex.e = f;
      if (!ex.w || d < G.wrapDeltaLon(ex.w.lon, s.refLon)) ex.w = f;
      if (f.elevationM !== null) {
        if (!ex.hi || f.elevationM > ex.hi.elevationM) ex.hi = f;
        if (!ex.lo || f.elevationM < ex.lo.elevationM) ex.lo = f;
      }
    });
    if (settings.home) {
      located.forEach(function (f) {
        var m = G.haversine(settings.home.lat, settings.home.lon, f.lat, f.lon);
        if (!ex.far || m > ex.farM) { ex.far = f; ex.farM = m; }
      });
    }
    s.ex = ex;

    // milestones: every 100th find of the year, and lifetime numbers crossed this year
    s.yearMilestones = [];
    for (var m = 100; m <= finds.length; m += 100) s.yearMilestones.push({ n: m, f: finds[m - 1] });
    s.lifeMilestones = finds.filter(function (f) { return f.n === 1 || f.n === 100 || f.n === 500 || f.n % 1000 === 0; });

    s.grandTotal = all.length;
    s.firstYear = all[0].year;
    s.mostRecent = finds.length ? finds[finds.length - 1].ymd : null;
    s.topCountry = G.sortedEntries(s.countries)[0] || null;
    var tr = G.sortedEntries(s.regions)[0];
    s.topRegion = tr ? { country: tr[0].split("::")[0], name: tr[0].split("::")[1], count: tr[1] } : null;
    return s;
  }

  // ---------- page skeleton (built once, so the map survives re-renders) ----------
  function build() {
    shell.results.innerHTML =
      '<div class="gcw-secthead"><h2 data-k="headline"></h2><span data-k="headsub"></span></div>' +
      '<div class="gcw-tiles" data-k="tiles"></div>' +
      '<div class="gcw-grid">' +
        '<div class="gcw-card s6"><h3>Big moments</h3><ul class="gcw-list" data-k="moments"></ul></div>' +
        '<div class="gcw-card s6"><h3>Where you cached</h3><div class="gcw-sub2">Top countries</div><div data-k="countries"></div>' +
          '<div class="gcw-sub2" style="margin-top:14px">Top regions</div><div data-k="regions"></div></div>' +
      "</div>" +
      '<div class="gcw-secthead"><h2>Activity and style</h2></div>' +
      '<div class="gcw-grid">' +
        '<div class="gcw-card s8"><h3>Finds by month <small data-k="ylab"></small></h3><div class="gcw-plot"><canvas data-k="monthly" role="img"></canvas></div><div data-k="monthlyTable"></div><div class="gcw-cap" data-k="peak"></div></div>' +
        '<div class="gcw-card s4"><h3>Cache types</h3><div data-k="types"></div></div>' +
        '<div class="gcw-card s6"><h3>Container sizes</h3><div data-k="containers"></div></div>' +
        '<div class="gcw-card s6"><h3>Difficulty and terrain</h3><div data-k="dt"></div><div class="gcw-cap" data-k="dtcap"></div></div>' +
      "</div>" +
      '<div class="gcw-secthead"><h2 data-k="maptitle"></h2><span data-k="mapsub"></span></div>' +
      '<div class="gcw-grid">' +
        '<div class="gcw-card s7"><div class="gcw-maptools">' + G.basemapSelect() + '<button type="button" class="gcw-btn small" data-k="fit">Fit to finds</button></div>' +
          '<div class="gcw-map" data-k="map" aria-label="Map of the year\'s finds"></div><div class="gcw-legend" data-k="legend"></div></div>' +
        '<div class="gcw-card s5"><h3>Places</h3><div class="gcw-scroll" style="max-height:560px;overflow-y:auto" data-k="places"></div></div>' +
      "</div>" +
      '<div class="gcw-secthead"><h2>Highlights and challenges</h2></div>' +
      '<div class="gcw-grid">' +
        '<div class="gcw-card s6"><h3>Busiest days</h3><div class="gcw-scroll" data-k="days"></div></div>' +
        '<div class="gcw-card s6"><h3>Toughest finds</h3><div class="gcw-scroll" data-k="tough"></div></div>' +
        '<div class="gcw-card s12"><h3>Extremes and fun facts</h3><ul class="gcw-list" data-k="extremes"></ul></div>' +
        '<div class="gcw-card s12"><h3 data-k="captitle"></h3><div class="gcw-caption" data-k="caption"></div>' +
          '<div class="gcw-copyrow"><button type="button" class="gcw-btn small" data-k="copy">Copy text</button><span class="gcw-hint" data-k="copied"></span></div></div>' +
      "</div>";
    shell.results.hidden = false;
    shell.empty.hidden = true;
    state.built = true;
    var sel = shell.results.querySelector(".gcw-basemap");
    state.map = G.makeMap(el("map"), sel);
    el("fit").addEventListener("click", fitMap);
    el("copy").addEventListener("click", function () {
      var t = el("caption").textContent, done = function (ok) { el("copied").textContent = ok ? "Copied." : "Select the text and copy it."; };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(t).then(function () { done(true); }, function () { done(false); });
      else done(false);
    });
  }
  function el(k) { return shell.results.querySelector('[data-k="' + k + '"]'); }

  // ---------- rendering ----------
  function render() {
    fillYears();
    var settings = G.readCommon(shell), units = shell.units;
    var s = state.stats = compute(state.year, settings);
    if (!state.built) build();
    shell.saveBtn.disabled = false;
    var who = settings.user ? " for " + settings.user : "";
    shell.title.textContent = s.year + " Geocaching Logbook" + who;
    shell.sub.innerHTML = "Most recent find included: <b>" + esc(s.mostRecent || "—") + "</b> &middot; " +
      plural(s.grandTotal, "find") + " since " + s.firstYear;
    el("headline").textContent = s.year + " at a glance";
    el("headsub").textContent = "";

    var tc = s.topCountry, tr = s.topRegion;
    el("tiles").innerHTML =
      tile("hero", "Finds in " + s.year, fmtInt(s.total), "on " + plural(s.days, "caching day")) +
      tile("", "Countries", fmtInt(s.countries.size), tc ? G.withFlag(tc[0]) + " (" + fmtInt(tc[1]) + ")" : "") +
      tile("", "Regions", fmtInt(s.regions.size), tr ? tr.name + " (" + fmtInt(tr.count) + ")" : "") +
      tile("", "Travel", G.fmtDistance(s.travel, units), "as the crow flies, find to find") +
      tile("", "Longest streak", plural(s.streak.len, "day"), s.streak.len > 1 ? s.streak.start + " to " + s.streak.end : "");

    // big moments
    var big = s.topDays[0], items = [];
    if (s.streak.len > 1) items.push(["🔥", "Longest streak: <b>" + plural(s.streak.len, "day") + "</b> <span class=dim>" + s.streak.start + " to " + s.streak.end + "</span>"]);
    if (big) items.push(["📅", "Biggest day: <b>" + plural(big.count, "find") + "</b> <span class=dim>" + big.date + "</span>"]);
    if (s.bigWeek && s.bigWeek.count > (big ? big.count : 0)) items.push(["🗓️", "Biggest week: <b>" + plural(s.bigWeek.count, "find") + "</b> <span class=dim>" + s.bigWeek.start + " to " + s.bigWeek.end + "</span>"]);
    items.push(["📈", "Peak month: <b>" + G.MONTHS_LONG[s.peakMonth] + "</b> <span class=dim>" + plural(s.monthly[s.peakMonth], "find") + "</span>"]);
    if (s.avgD !== null) items.push(["🎯", "Average D/T: <b>" + s.avgD.toFixed(2) + " / " + s.avgT.toFixed(2) + "</b>"]);
    s.lifeMilestones.forEach(function (f) {
      items.push(["🏆", (f.n === 1 ? "Your <b>first find</b>" : "Find <b>#" + fmtInt(f.n) + "</b>") + ": " + esc(f.name) + " " + G.codeLink(f.code) + " <span class=dim>" + f.ymd + "</span>"]);
    });
    s.yearMilestones.forEach(function (m) { items.push(["🏁", "<b>" + ordinal(m.n) + "</b> find of " + s.year + " <span class=dim>" + m.f.ymd + "</span>"]); });
    el("moments").innerHTML = items.map(li).join("");

    el("countries").innerHTML = G.meterList(G.sortedEntries(s.countries).slice(0, 5).map(function (e) {
      return { name: e[0], html: esc(G.withFlag(e[0])), count: e[1] };
    }), s.total);
    el("regions").innerHTML = G.meterList(G.sortedEntries(s.regions).slice(0, 5).map(function (e) {
      var p = e[0].split("::");
      return { name: p[1], html: esc((G.countryFlag(p[0]) ? G.countryFlag(p[0]) + " " : "") + p[1]), count: e[1] };
    }), s.total);

    // monthly chart
    el("ylab").textContent = String(s.year);
    var cv = el("monthly");
    cv.setAttribute("aria-label", "Finds by month in " + s.year + ", peaking in " + G.MONTHS_LONG[s.peakMonth]);
    el("monthlyTable").innerHTML = G.srTable("Finds by month, " + s.year, ["Month", "Finds"], s.monthly.map(function (v, i) { return [G.MONTHS_LONG[i], fmtInt(v)]; }));
    el("peak").innerHTML = "Peak month: <b>" + G.MONTHS_LONG[s.peakMonth] + "</b> (" + plural(s.monthly[s.peakMonth], "find") + ")";
    G.loadLib("chart").then(function () {
      if (state.chart) state.chart.destroy();
      state.chart = G.columnChart(cv, root, G.MONTHS, s.monthly, function (i) { return G.MONTHS_LONG[i] + " " + s.year; });
    }).catch(chartFailed);

    // types and containers
    el("types").innerHTML = G.meterList(G.topWithOther(s.types, 7, "Other types").map(function (r) {
      if (!r.other) r.color = G.cacheTypeColor(r.name);
      return r;
    }), s.total);
    el("containers").innerHTML = G.meterList(G.sortedEntries(s.containers).map(function (e) { return { name: e[0], count: e[1] }; }), s.total);

    // D/T grid
    el("dt").innerHTML = dtGrid(s.dt);
    el("dtcap").innerHTML = s.avgD !== null ? "Average difficulty <b>" + s.avgD.toFixed(2) + "</b>, terrain <b>" + s.avgT.toFixed(2) + "</b>. " +
      "Filled " + fmtInt(s.dt.reduce(function (a, r) { return a + r.filter(Boolean).length; }, 0)) + " of the 81 D/T combinations this year." : "";

    // map
    el("maptitle").textContent = s.year + " find map";
    el("mapsub").textContent = plural(s.located.length, "find") + " on the map" + (s.total > s.located.length ? " (" + (s.total - s.located.length) + " locationless)" : "");
    drawMap(s);
    el("places").innerHTML = placesTable(s);

    // highlights
    el("days").innerHTML = '<table class="gcw-table"><thead><tr><th>Date</th><th class="num">Finds</th><th>Where</th></tr></thead><tbody>' +
      s.topDays.map(function (d) { return '<tr><td class="nw">' + d.date + '</td><td class="num"><b>' + fmtInt(d.count) + '</b></td><td class="dim">' + esc(d.where) + "</td></tr>"; }).join("") + "</tbody></table>";
    el("tough").innerHTML = '<table class="gcw-table"><thead><tr><th>Cache</th><th class="num">D/T</th><th>Where</th></tr></thead><tbody>' +
      s.tough.map(function (f) {
        return "<tr><td><b>" + esc(f.name) + '</b><div class="dim">' + G.codeLink(f.code) + " &middot; " + f.ymd + '</div></td><td class="num"><b>' +
          f.difficulty.toFixed(1) + " / " + f.terrain.toFixed(1) + '</b></td><td class="dim">' + esc(G.placeName(f)) + "</td></tr>";
      }).join("") + "</tbody></table>";
    el("extremes").innerHTML = extremes(s, units).map(li).join("");

    el("captitle").textContent = s.year + " summary";
    el("caption").textContent = caption(s, settings, units);
    el("copied").textContent = "";
  }

  function tile(kind, label, value, sub) {
    return '<div class="gcw-tile ' + kind + '"><div class="gcw-tl">' + esc(label) + '</div><div class="gcw-tv">' + esc(value) + "</div>" +
      (sub ? '<div class="gcw-ts">' + esc(sub) + "</div>" : "") + "</div>";
  }
  function li(x) { return '<li><span class="ic" aria-hidden="true">' + x[0] + "</span><span>" + x[1] + "</span></li>"; }
  function ordinal(n) { var s = ["th", "st", "nd", "rd"], v = n % 100; return fmtInt(n) + (s[(v - 20) % 10] || s[v] || s[0]); }
  function chartFailed() { el("peak").innerHTML += " <span class=dim>(The chart library didn't load.)</span>"; }

  function dtGrid(dt) {
    var max = Math.max.apply(null, dt.map(function (r) { return Math.max.apply(null, r); }).concat([1]));
    var ramp = G.RAMP[G.isDark() ? "dark" : "light"];
    var steps = ["1", "1.5", "2", "2.5", "3", "3.5", "4", "4.5", "5"];
    var h = '<table class="gcw-dt"><caption class="gcw-sr">Finds by difficulty (rows) and terrain (columns)</caption><thead><tr><th scope="col"><span class="gcw-sr">Difficulty</span>D \\ T</th>' +
      steps.map(function (t) { return '<th scope="col">' + t + "</th>"; }).join("") + "</tr></thead><tbody>";
    dt.forEach(function (row, r) {
      h += '<tr><th scope="row">' + steps[r] + "</th>";
      row.forEach(function (c, k) {
        var title = "D" + steps[r] + "/T" + steps[k] + ": " + plural(c, "find");
        if (!c) { h += '<td class="z" title="' + title + '">0</td>'; return; }
        // log scale, so a single find still shows next to hundreds
        var bin = Math.min(5, Math.floor(6 * Math.log(c + 1) / Math.log(max + 1.0001)));
        h += '<td title="' + title + '" style="background:' + ramp[bin] + ";color:" + G.inkOn(ramp[bin]) + '">' + fmtInt(c) + "</td>";
      });
      h += "</tr>";
    });
    return h + '</tbody></table><div class="gcw-axisl">Rows: difficulty &middot; columns: terrain</div>';
  }

  function placesTable(s) {
    var rows = G.sortedEntries(s.countries).map(function (e) {
      var subs = G.sortedEntries(G.countBy(s.finds.filter(function (f) { return f.country === e[0]; }), function (f) { return G.regionName(f.country, f.state); }));
      var txt = subs.map(function (x) { return x[0] + " (" + fmtInt(x[1]) + ")"; });
      var list = txt.length > 12 ? txt.slice(0, 10).join(", ") + ", +" + (txt.length - 10) + " more" : txt.join(", ");
      if (subs.length === 1 && subs[0][0] === e[0]) list = "—";
      return '<tr><td class="nw"><b>' + esc(G.withFlag(e[0])) + '</b></td><td class="dim">' + esc(list) + '</td><td class="num"><b>' + fmtInt(e[1]) + "</b></td></tr>";
    });
    return '<table class="gcw-table"><thead><tr><th>Country</th><th>Regions</th><th class="num">Finds</th></tr></thead><tbody>' + rows.join("") + "</tbody></table>";
  }

  function extremes(s, units) {
    var ex = s.ex, out = [], home = s.settings.home;
    var where = function (f) { return esc(f.name) + " " + G.codeLink(f.code) + ' <span class="dim">' + esc(G.placeName(f)) + "</span>"; };
    if (ex.n) out.push(["⬆️", "Furthest north: <b>" + G.fmtLat(ex.n.lat) + "</b> &middot; " + where(ex.n)]);
    if (ex.s) out.push(["⬇️", "Furthest south: <b>" + G.fmtLat(ex.s.lat) + "</b> &middot; " + where(ex.s)]);
    var from = home ? " of home" : "";
    if (ex.e) out.push(["➡️", "Furthest east" + from + ": <b>" + G.fmtLon(ex.e.lon) + "</b> &middot; " + where(ex.e)]);
    if (ex.w) out.push(["⬅️", "Furthest west" + from + ": <b>" + G.fmtLon(ex.w.lon) + "</b> &middot; " + where(ex.w)]);
    if (ex.far) out.push(["📍", "Furthest from home: <b>" + G.fmtDistance(ex.farM, units) + "</b> &middot; " + where(ex.far)]);
    if (s.bigTravelDay) out.push(["🚗", "Most ground covered in a day: <b>" + G.fmtDistance(s.bigTravelDay.m, units) + '</b> <span class="dim">' + s.bigTravelDay.date + "</span>"]);
    if (ex.hi && ex.lo && ex.hi !== ex.lo) {
      out.push(["⛰️", "Highest: <b>" + G.fmtElevation(ex.hi.elevationM, units) + "</b> &middot; " + where(ex.hi)]);
      out.push(["🌊", "Lowest: <b>" + G.fmtElevation(ex.lo.elevationM, units) + "</b> &middot; " + where(ex.lo)]);
    }
    return out;
  }

  function caption(s, settings, units) {
    var big = s.topDays[0], tc = s.topCountry;
    var lines = ["📓 " + s.year + " Geocaching Logbook" + (settings.user ? " for " + settings.user : ""),
      "• " + plural(s.total, "find") + " on " + plural(s.days, "caching day"),
      "• " + plural(s.countries.size, "country", "countries") + " and " + plural(s.regions.size, "region") + (tc ? " (top: " + tc[0] + ", " + fmtInt(tc[1]) + ")" : ""),
      "• Peak month: " + G.MONTHS_LONG[s.peakMonth] + " (" + fmtInt(s.monthly[s.peakMonth]) + ")"];
    if (s.streak.len > 1) lines.push("• Longest streak: " + plural(s.streak.len, "day") + " (" + s.streak.start + " to " + s.streak.end + ")");
    if (big) lines.push("• Biggest day: " + plural(big.count, "find") + " (" + big.date + ")");
    lines.push("• Traveled " + G.fmtDistance(s.travel, units) + " as the crow flies");
    return lines.join("\n");
  }

  // ---------- map ----------
  function drawMap(s) {
    var L = window.L, map = state.map;
    map.gcwSetBase();
    if (state.markers) map.removeLayer(state.markers);
    state.markers = L.layerGroup().addTo(map);
    var stroke = G.isDark() ? "#121417" : "rgba(0,0,0,0.6)";
    var byType = new Map();
    s.located.forEach(function (f) {
      var color = G.cacheTypeColor(f.cacheType);
      byType.set(f.cacheType, (byType.get(f.cacheType) || 0) + 1);
      L.circleMarker([f.lat, G.wrapLonToRef(f.lon, s.refLon)], { radius: 5.5, weight: 1, color: stroke, fillColor: color, fillOpacity: 0.95 })
        .bindPopup("<b>" + esc(f.name) + "</b><br>" + G.codeLink(f.code) + " &middot; " + esc(f.cacheType) +
          "<br>" + esc(G.placeName(f)) + "<br>Found " + f.ymd + " &middot; find #" + fmtInt(f.n))
        .addTo(state.markers);
    });
    el("legend").innerHTML = G.sortedEntries(byType).map(function (e) {
      return '<span><span class="gcw-dot" style="background:' + G.cacheTypeColor(e[0]) + '"></span>' + esc(e[0]) + " (" + fmtInt(e[1]) + ")</span>";
    }).join("");
    if (state.fit) { state.fit = false; setTimeout(fitMap, 0); }
  }
  function fitMap() {
    var s = state.stats, map = state.map;
    if (!s || !map) return;
    map.invalidateSize();
    if (!s.located.length) { map.setView([30, 0], 2); return; }
    var b = window.L.latLngBounds(s.located.map(function (f) { return [f.lat, G.wrapLonToRef(f.lon, s.refLon)]; }));
    map.fitBounds(b.pad(0.08), { maxZoom: 13, animate: false });
  }

  // ---------- summary image ----------
  function saveCard(s) {
    var units = shell.units, settings = s.settings, tc = s.topCountry, tr = s.topRegion, big = s.topDays[0];
    var toughest = s.tough[0];
    G.exportCard({
      title: s.year + " Geocaching Logbook",
      sub: (settings.user ? settings.user + " · " : "") + "Most recent find " + (s.mostRecent || "—"),
      hero: { label: "Finds in " + s.year, value: fmtInt(s.total), sub: "on " + plural(s.days, "caching day") },
      stats: [
        { label: "Countries", value: fmtInt(s.countries.size), sub: tc ? tc[0] + " (" + fmtInt(tc[1]) + ")" : "" },
        { label: "Regions", value: fmtInt(s.regions.size), sub: tr ? tr.name + " (" + fmtInt(tr.count) + ")" : "" },
        { label: "Travel", value: G.fmtDistance(s.travel, units), sub: "as the crow flies" },
        { label: "Longest streak", value: plural(s.streak.len, "day"), sub: s.streak.len > 1 ? s.streak.start + " to " + s.streak.end : "" },
        { label: "Biggest day", value: big ? plural(big.count, "find") : "—", sub: big ? big.date : "" },
        { label: "Average D/T", value: s.avgD !== null ? s.avgD.toFixed(1) + " / " + s.avgT.toFixed(1) : "—",
          sub: toughest ? "Toughest find: D" + toughest.difficulty + " / T" + toughest.terrain : "" }
      ],
      extra: { h: 250, draw: function (ctx, x, y, w, h) {
        G.drawBars(ctx, x, y, w, h, s.monthly, G.MONTHS.map(function (m) { return m.charAt(0); }), "Finds by month");
      } },
      fileName: "geocaching-logbook-" + s.year + (settings.user ? "-" + G.slug(settings.user) : "") + ".png"
    });
  }

})();
