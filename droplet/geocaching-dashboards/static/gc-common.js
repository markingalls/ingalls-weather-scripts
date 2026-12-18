// Ingalls Weather geocaching dashboards -- shared code.
//
// Loaded by every widget-*.html block (see ../README.md) before the
// dashboard's own script. Everything runs in the visitor's browser: the
// Pocket Query they pick is read here and never leaves their device.
//
// Exposes window.GCW: library loading, styles, the page shell (title bar,
// file loader, help dialog), Pocket Query parsing, formatting helpers,
// map helpers and the square PNG summary-card export.
(function () {
  "use strict";
  if (window.GCW) return;

  // ---------- pinned third-party libraries (jsDelivr, with SRI) ----------
  var LIBS = {
    jszip: { url: "https://cdn.jsdelivr.net/npm/jszip@3.10.1/dist/jszip.min.js",
             sri: "sha384-+mbV2IY1Zk/X1p/nWllGySJSUN8uMs+gUAN10Or95UBH0fpj6GfKgPmgC5EXieXG" },
    leaflet: { url: "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js",
               sri: "sha384-cxOPjt7s7Iz04uaHJceBmS+qpjv2JkIHNVcuOrM+YHwZOmJGBXI00mdUXEq65HTH" },
    leafletCss: { url: "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css",
                  sri: "sha384-sHL9NAb7lN7rfvG5lfHpm643Xkcjzp4jFvuavGOndn6pjVqS6ny56CAt3nsEVT4H" },
    chart: { url: "https://cdn.jsdelivr.net/npm/chart.js@4.6.3/dist/chart.umd.min.js",
             sri: "sha384-15+MaZPOQzB6LgzespevqKOM2SRE6r5627BhWsFOtm0OQQS0adbw35Gsmt3mxPVE" }
  };
  var loading = {};
  function loadLib(name) {
    if (loading[name]) return loading[name];
    var lib = LIBS[name];
    loading[name] = new Promise(function (resolve, reject) {
      var el;
      if (/\.css$/.test(lib.url)) {
        el = document.createElement("link"); el.rel = "stylesheet"; el.href = lib.url;
      } else {
        el = document.createElement("script"); el.src = lib.url; el.async = true;
      }
      el.integrity = lib.sri; el.crossOrigin = "anonymous";
      el.onload = function () { resolve(); };
      el.onerror = function () { loading[name] = null; reject(new Error("Could not load " + name)); };
      document.head.appendChild(el);
    });
    return loading[name];
  }

  var FONT = "Poppins, -apple-system, 'Segoe UI', Roboto, sans-serif";
  var DEFAULT_LOGO = "https://images.ingallswx.com/widget/ingalls_weather_logo.png";
  var CREATOR = "ingallswx";
  var CREATOR_URL = "https://www.geocaching.com/p/?u=" + CREATOR;

  // ---------- small helpers ----------
  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#039;");
  }
  function fmtInt(n) { return Math.round(n || 0).toLocaleString("en-US"); }
  function pad2(n) { return String(n).padStart(2, "0"); }
  function plural(n, one, many) { return fmtInt(n) + " " + (n === 1 ? one : (many || one + "s")); }

  function parseOffsetMinutes(s) {
    var m = String(s || "").trim().match(/^([+-]?)(\d{1,2}):?(\d{2})?$/);
    if (!m) return null;
    var hh = parseInt(m[2], 10), mm = parseInt(m[3] || "0", 10);
    if (hh > 14 || mm > 59) return null;
    return (m[1] === "-" ? -1 : 1) * (hh * 60 + mm);
  }
  function fmtOffset(min) {
    var s = min < 0 ? "-" : "+", a = Math.abs(min);
    return s + pad2(Math.floor(a / 60)) + ":" + pad2(a % 60);
  }
  function ymdFromMs(ms, offsetMin) {
    var d = new Date(ms + offsetMin * 60000);
    return d.getUTCFullYear() + "-" + pad2(d.getUTCMonth() + 1) + "-" + pad2(d.getUTCDate());
  }
  function dayNum(ymd) {
    return Date.UTC(+ymd.slice(0, 4), +ymd.slice(5, 7) - 1, +ymd.slice(8, 10)) / 86400000;
  }
  function addDays(ymd, n) {
    var d = new Date((dayNum(ymd) + n) * 86400000);
    return d.getUTCFullYear() + "-" + pad2(d.getUTCMonth() + 1) + "-" + pad2(d.getUTCDate());
  }
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var MONTHS_LONG = ["January", "February", "March", "April", "May", "June", "July", "August",
                     "September", "October", "November", "December"];
  function monthLabel(ym) { return MONTHS_LONG[+ym.slice(5, 7) - 1] + " " + ym.slice(0, 4); }

  function haversine(lat1, lon1, lat2, lon2) {
    var R = 6371000, r = Math.PI / 180;
    var dLat = (lat2 - lat1) * r, dLon = (lon2 - lon1) * r;
    var a = Math.pow(Math.sin(dLat / 2), 2) + Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.pow(Math.sin(dLon / 2), 2);
    return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  }
  // Longitude difference in [-180, 180).
  function wrapDeltaLon(lon, ref) { return ((lon - ref + 540) % 360) - 180; }
  // The copy of lon closest to ref (so a dateline-crossing set draws together).
  function wrapLonToRef(lon, ref) { return ref + wrapDeltaLon(lon, ref); }
  function circularMeanLon(lons) {
    var x = 0, y = 0;
    lons.forEach(function (l) { x += Math.cos(l * Math.PI / 180); y += Math.sin(l * Math.PI / 180); });
    return lons.length ? Math.atan2(y, x) * 180 / Math.PI : 0;
  }

  // Accepts 46.2, -119.1, "N 46° 12.345", "46 12 20.7 N", "W 119° 08.000'".
  function parseCoord(input, kind) {
    var s = String(input || "").trim();
    if (!s) return null;
    s = s.replace(/[º°]/g, " ").replace(/[′']/g, " ").replace(/[″"]/g, " ").replace(/,/g, " ").replace(/\s+/g, " ").trim().toUpperCase();
    var dm = s.match(/\b([NSEW])\b/), dir = dm ? dm[1] : null;
    var nums = s.replace(/\b[NSEW]\b/g, " ").trim().split(" ").map(parseFloat).filter(isFinite);
    if (!nums.length) return null;
    var abs = Math.abs(nums[0]) + Math.abs(nums[1] || 0) / 60 + Math.abs(nums[2] || 0) / 3600;
    var sign = nums[0] < 0 ? -1 : 1;
    if (dir) sign = (dir === "S" || dir === "W") ? -1 : 1;
    var out = abs * sign, lim = kind === "lat" ? 90 : 180;
    return Math.abs(out) > lim + 1e-6 ? null : out;
  }
  function degMin(v, padDeg) {
    var deg = Math.floor(v), min = (v - deg) * 60;
    if (min >= 59.9995) { deg += 1; min = 0; }
    return String(deg).padStart(padDeg, "0") + "° " + min.toFixed(3).padStart(6, "0");
  }
  function fmtLat(lat) { return isFinite(lat) ? (lat >= 0 ? "N " : "S ") + degMin(Math.abs(lat), 2) : "—"; }
  function fmtLon(lon) { return isFinite(lon) ? (lon >= 0 ? "E " : "W ") + degMin(Math.abs(lon), 3) : "—"; }

  // ---------- countries and flags ----------
  var ISO2 = ("AD,AE,AF,AG,AI,AL,AM,AO,AQ,AR,AS,AT,AU,AW,AX,AZ,BA,BB,BD,BE,BF,BG,BH,BI,BJ,BL,BM,BN,BO,BQ,BR,BS,BT,BV,BW,BY,BZ,CA,CC,CD,CF,CG,CH,CI,CK,CL,CM,CN,CO,CR,CU,CV,CW,CX,CY,CZ,DE,DJ,DK,DM,DO,DZ,EC,EE,EG,EH,ER,ES,ET,FI,FJ,FK,FM,FO,FR,GA,GB,GD,GE,GF,GG,GH,GI,GL,GM,GN,GP,GQ,GR,GS,GT,GU,GW,GY,HK,HM,HN,HR,HT,HU,ID,IE,IL,IM,IN,IO,IQ,IR,IS,IT,JE,JM,JO,JP,KE,KG,KH,KI,KM,KN,KP,KR,KW,KY,KZ,LA,LB,LC,LI,LK,LR,LS,LT,LU,LV,LY,MA,MC,MD,ME,MF,MG,MH,MK,ML,MM,MN,MO,MP,MQ,MR,MS,MT,MU,MV,MW,MX,MY,MZ,NA,NC,NE,NF,NG,NI,NL,NO,NP,NR,NU,NZ,OM,PA,PE,PF,PG,PH,PK,PL,PM,PN,PR,PS,PT,PW,PY,QA,RE,RO,RS,RU,RW,SA,SB,SC,SD,SE,SG,SH,SI,SJ,SK,SL,SM,SN,SO,SR,SS,ST,SV,SX,SY,SZ,TC,TD,TF,TG,TH,TJ,TK,TL,TM,TN,TO,TR,TT,TV,TW,TZ,UA,UG,UM,US,UY,UZ,VA,VC,VE,VG,VI,VN,VU,WF,WS,YE,YT,ZA,ZM,ZW,XK").split(",");
  var normName = function (s) { return String(s || "").trim().toLowerCase().replace(/[\u2019']/g, "'").replace(/[^a-z0-9]+/g, " ").trim(); };
  var ISO_BY_NAME = (function () {
    var map = Object.create(null);
    function add(name, code) { if (name) map[normName(name)] = code; }
    var dn = null;
    try { dn = new Intl.DisplayNames(["en"], { type: "region" }); } catch (e) { /* old browser: aliases only */ }
    ISO2.forEach(function (c) { add(c, c); if (dn) { try { add(dn.of(c), c); } catch (e) { /* skip */ } } });
    var aliases = {
      US: "United States|USA|U.S.A.|United States of America", GB: "United Kingdom|UK|Great Britain|Britain",
      RU: "Russia|Russian Federation", KR: "South Korea|Korea, Republic of", KP: "North Korea|Korea, Democratic People's Republic of",
      CZ: "Czech Republic|Czechia", CI: "Ivory Coast|Cote d'Ivoire|Côte d'Ivoire", SY: "Syria|Syrian Arab Republic",
      VE: "Venezuela|Venezuela, Bolivarian Republic of", BO: "Bolivia|Bolivia, Plurinational State of",
      TZ: "Tanzania|Tanzania, United Republic of", IR: "Iran|Iran, Islamic Republic of", LA: "Laos|Lao People's Democratic Republic",
      MD: "Moldova|Moldova, Republic of", PS: "Palestine|Palestine, State of", VN: "Vietnam|Viet Nam", BN: "Brunei|Brunei Darussalam",
      CV: "Cape Verde|Cabo Verde", SZ: "Swaziland|Eswatini", FM: "Micronesia|Micronesia, Federated States of", XK: "Kosovo",
      PR: "Puerto Rico", MF: "Saint Martin (FR)|St Martin (FR)|Saint Martin", SX: "Sint Maarten (NL)|St Maarten (NL)|Sint Maarten",
      VI: "Virgin Islands (U.S.)|US Virgin Islands|U.S. Virgin Islands", VG: "Virgin Islands (British)|British Virgin Islands",
      CW: "Curaçao|Curacao", RE: "Réunion|Reunion", BQ: "Bonaire|Bonaire, Saint Eustatius and Saba",
      BL: "Saint Barthélemy|St Barthélemy|Saint Barthelemy|St Barthelemy", SJ: "Svalbard and Jan Mayen", AX: "Åland Islands|Aland Islands",
      CC: "Cocos (Keeling) Islands", FK: "Falkland Islands|Falkland Islands (Malvinas)", PN: "Pitcairn Islands|Pitcairn",
      UM: "U.S. Minor Outlying Islands|United States Minor Outlying Islands", HK: "Hong Kong", MO: "Macao|Macau",
      TW: "Taiwan|Taiwan, Province of China", CG: "Congo|Congo (Republic)|Republic of the Congo",
      CD: "DR Congo|Congo (Democratic Republic)|Democratic Republic of the Congo",
      KN: "Saint Kitts and Nevis|St Kitts and Nevis|St. Kitts and Nevis|Saint Kitts & Nevis"
    };
    Object.keys(aliases).forEach(function (c) { aliases[c].split("|").forEach(function (n) { add(n, c); }); });
    return map;
  })();
  function countryFlag(country) {
    var iso = ISO_BY_NAME[normName(country)];
    if (!iso || !/^[A-Z]{2}$/.test(iso)) return "";
    return String.fromCodePoint(0x1F1E6 + iso.charCodeAt(0) - 65, 0x1F1E6 + iso.charCodeAt(1) - 65);
  }
  function withFlag(country) { var f = countryFlag(country); return (f ? f + " " : "") + country; }
  function normCountry(c) { return String(c || "").trim() || "Unknown"; }
  function normState(country, state) {
    var raw = String(state || "").trim(), lc = raw.toLowerCase();
    if (!raw || lc === "none" || lc === "null" || lc === "n/a" || lc === "unknown") return "";
    return lc === normCountry(country).toLowerCase() ? "" : raw;
  }
  function regionName(country, state) { return normState(country, state) || normCountry(country); }
  function placeName(f) {
    var r = normState(f.country, f.state);
    return r ? r + ", " + normCountry(f.country) : normCountry(f.country);
  }

  // Geocaching's own cache-type colors, so cachers recognize them on the map.
  function cacheTypeColor(type) {
    var t = String(type || "").toLowerCase();
    if (t.indexOf("traditional") >= 0) return "#00884e";
    if (t.indexOf("multi") >= 0) return "#e88524";
    if (t.indexOf("earthcache") >= 0 || t.indexOf("earth cache") >= 0) return "#a0d3df";
    if (t.indexOf("webcam") >= 0 || t.indexOf("virtual") >= 0) return "#089cbc";
    if (t.indexOf("lab") >= 0) return "#d1edef";
    if (t.indexOf("project ape") >= 0) return "#151515";
    if (t.indexOf("gps adventures") >= 0 || t.indexOf("event") >= 0 || t.indexOf("cito") >= 0 ||
        t.indexOf("celebration") >= 0 || t.indexOf("block party") >= 0) return "#90191c";
    if (t.indexOf("geocaching hq") >= 0 || t.indexOf("groundspeak hq") >= 0) return "#fac341";
    return "#13518d";   // Mystery/Unknown, Letterbox, Wherigo and anything new
  }

  // ---------- units ----------
  function fmtDistance(m, units) {
    if (!isFinite(m)) return "—";
    var v = units === "imperial" ? m / 1609.344 : m / 1000;
    return v.toLocaleString("en-US", { maximumFractionDigits: v < 100 ? 1 : 0 }) + (units === "imperial" ? " mi" : " km");
  }
  function fmtElevation(m, units) {
    if (!isFinite(m)) return "—";
    return units === "imperial" ? fmtInt(m * 3.28084) + " ft" : fmtInt(m) + " m";
  }

  // ---------- remembered settings (this browser only) ----------
  var store = {
    get: function (k) { try { return window.localStorage.getItem("gc." + k); } catch (e) { return null; } },
    set: function (k, v) {
      try { if (v === null || v === "") window.localStorage.removeItem("gc." + k); else window.localStorage.setItem("gc." + k, v); } catch (e) { /* private mode */ }
    }
  };
  function defaultUnits() {
    var lang = (navigator.language || "en-US");
    return /^en-US$|-LR$|-MM$/i.test(lang) ? "imperial" : "metric";
  }

  // ---------- Pocket Query reading ----------
  function readPocketQuery(file, onStatus) {
    return file.arrayBuffer().then(function (buf) {
      var lower = file.name.toLowerCase();
      var isZip = lower.slice(-4) === ".zip" || (new Uint8Array(buf, 0, 2)[0] === 0x50 && new Uint8Array(buf, 0, 2)[1] === 0x4b);
      if (!isZip) return new TextDecoder("utf-8").decode(buf);
      onStatus("Unzipping " + file.name + "…");
      return loadLib("jszip").then(function () { return window.JSZip.loadAsync(buf); }).then(function (zip) {
        var gpx = [];
        zip.forEach(function (path, entry) { if (!entry.dir && /\.gpx$/i.test(path)) gpx.push(entry); });
        if (!gpx.length) throw new Error("There's no .gpx file inside that zip.");
        // A Pocket Query zip holds the caches GPX and a smaller "-wpts" file; use the biggest.
        return Promise.all(gpx.map(function (e) { return e.async("string"); })).then(function (texts) {
          return texts.reduce(function (a, b) { return b.length > a.length ? b : a; }, "");
        });
      });
    }).then(function (text) {
      if (!text || text.indexOf("<gpx") === -1) throw new Error("That file doesn't look like a Pocket Query (.zip or .gpx).");
      var xml = new DOMParser().parseFromString(text, "text/xml");
      if (xml.getElementsByTagName("parsererror").length) throw new Error("The GPX file couldn't be read (XML error).");
      return xml;
    });
  }

  function child(el, local) { var l = el ? el.getElementsByTagNameNS("*", local) : null; return l && l.length ? l[0] : null; }
  function text(el) { return el && el.textContent ? el.textContent.trim() : ""; }

  function isFindLog(logType, cacheType) {
    var t = logType.toLowerCase();
    if (t === "found it" || t === "attended" || t === "webcam photo taken") return true;
    return t.indexOf("found") >= 0 && t.indexOf("didn't") < 0;
  }

  // One record per found cache, sorted by find time. Dates are shifted by
  // offsetMin (the cacher's UTC offset) before taking the calendar day.
  function parseFinds(xml, offsetMin) {
    var wpts = xml.getElementsByTagNameNS("*", "wpt"), finds = [];
    for (var i = 0; i < wpts.length; i++) {
      var w = wpts[i], gs = child(w, "cache");
      if (!gs) continue;   // additional waypoints, not caches
      var lat = parseFloat(w.getAttribute("lat")), lon = parseFloat(w.getAttribute("lon"));
      var code = text(child(w, "name"));
      var type = text(child(gs, "type")) || "Unknown";
      var foundMs = null, logs = gs.getElementsByTagNameNS("*", "log");
      for (var j = 0; j < logs.length; j++) {
        if (!isFindLog(text(child(logs[j], "type")), type)) continue;
        var t = Date.parse(text(child(logs[j], "date")));
        if (isFinite(t)) { foundMs = t; break; }
      }
      if (foundMs === null) {
        var wt = Date.parse(text(child(w, "time")));
        if (!isFinite(wt)) continue;
        foundMs = wt;
      }
      var ymd = ymdFromMs(foundMs, offsetMin);
      var ele = parseFloat(text(child(w, "ele")));
      var d = parseFloat(text(child(gs, "difficulty"))), tr = parseFloat(text(child(gs, "terrain")));
      var locationless = !isFinite(lat) || !isFinite(lon) || (Math.abs(lat) < 1e-9 && Math.abs(lon) < 1e-9) ||
        /locationless/i.test(type);
      finds.push({
        lat: lat, lon: lon, elevationM: isFinite(ele) ? ele : null, locationless: locationless,
        code: code, name: text(child(gs, "name")) || text(child(w, "urlname")) || code || "Cache",
        cacheType: type, container: text(child(gs, "container")) || "Unknown",
        difficulty: isFinite(d) ? d : null, terrain: isFinite(tr) ? tr : null,
        country: normCountry(text(child(gs, "country"))), state: text(child(gs, "state")),
        ymd: ymdFromMs(foundMs, offsetMin), ym: ymd.slice(0, 7), year: +ymd.slice(0, 4), timeMs: foundMs
      });
    }
    finds.sort(function (a, b) { return a.timeMs - b.timeMs || (a.code < b.code ? -1 : a.code > b.code ? 1 : 0); });
    finds.forEach(function (f, i) { f.n = i + 1; });   // lifetime find number
    return finds;
  }

  // Longest run of consecutive caching days in a sorted list of unique dates.
  function longestStreak(dates) {
    if (!dates.length) return { len: 0, start: null, end: null };
    var best = { len: 1, start: dates[0], end: dates[0] }, len = 1, start = dates[0];
    for (var i = 1; i < dates.length; i++) {
      if (dayNum(dates[i]) === dayNum(dates[i - 1]) + 1) len++;
      else { len = 1; start = dates[i]; }
      if (len > best.len) best = { len: len, start: start, end: dates[i] };
    }
    return best;
  }
  function countBy(list, fn) {
    var m = new Map();
    list.forEach(function (x) { var k = fn(x); m.set(k, (m.get(k) || 0) + 1); });
    return m;
  }
  function sortedEntries(map) { return Array.from(map.entries()).sort(function (a, b) { return b[1] - a[1]; }); }
  function codeLink(code) {
    return /^GC[0-9A-Z]+$/i.test(code)
      ? '<a href="https://coord.info/' + esc(code) + '" target="_blank" rel="noopener">' + esc(code) + "</a>"
      : esc(code);
  }

  // ---------- colors ----------
  // Sequential blue ramps (6 steps, validated as ordinal ramps against the
  // light and dark surfaces), and the single-series bar color.
  var RAMP = {
    light: ["#84b9f3", "#519ced", "#257de0", "#1b64be", "#0f4a96", "#0a2f60"],
    dark: ["#1757ac", "#2370cd", "#338ced", "#6aabf1", "#9dc8f7", "#cce3fd"]
  };
  function inkOn(hex) {
    var n = parseInt(hex.slice(1), 16), c = [n >> 16, (n >> 8) & 255, n & 255].map(function (v) {
      v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2] > 0.3 ? "#0b0b0b" : "#ffffff";
  }

  // ---------- styles ----------
  var P = ".gcw.gcw";   // doubled class: wins over WordPress theme rules like ".entry-content h2"
  var CSS = [
    P + " { --ink:#2b2a26; --ink2:#5a584f; --muted:#7c7a71; --card:#f7f6f2; --line:#e0ddd4; --surface:#fff; --accent:#1a4d7a; --accent2:#1a4d7a; --btn:#f7f6f2; --btnh:#e9e7e0; --btnl:#ccc; --bar:#1d7db0; --track:#e1ebf4; --grid:#e7e7e7; --axis:#c2c2c2; --link:#1a4d7a; --input:#fff; --shadow:0 1px 2px rgba(0,0,0,.04);",
    "  max-width: 1100px; margin: 0 auto; font-family: " + FONT + "; color: var(--ink); font-size: 15px; line-height: 1.45; container-type: inline-size; text-align: left; }",
    P + ".gcw-dark { --ink:#f1efe9; --ink2:#b9b6ad; --muted:#8f8c83; --card:#1d2125; --line:#2e343a; --surface:#121417; --accent:#2f6aa0; --accent2:#9cc4ea; --btn:#1d2125; --btnh:#2a3036; --btnl:#3a4047; --bar:#4f8fc9; --track:#243241; --grid:#303030; --axis:#474747; --link:#9cc4ea; --input:#15181b;",
    "  background: var(--surface); padding: 16px; border-radius: 14px; color-scheme: dark; }",
    P + " *, " + P + " *::before, " + P + " *::after { box-sizing: border-box; }",
    P + " h2, " + P + " h3, " + P + " p { margin: 0; padding: 0; font-family: inherit; color: inherit; text-transform: none; letter-spacing: normal; border: 0; background: none; }",
    P + " a { color: var(--link); text-decoration: underline; text-underline-offset: 2px; box-shadow: none; }",
    P + " button, " + P + " input, " + P + " select { font: inherit; font-size: 14px; color: var(--ink); margin: 0; letter-spacing: normal; text-transform: none; line-height: 1.3; min-height: 0; box-shadow: none; }",
    P + " [hidden], " + P + "[hidden] { display: none !important; }",
    P + " li::before, " + P + " li::after { content: none; display: none; }",
    P + " ul { list-style: disc; } " + P + " ol { list-style: decimal; }",
    // title bar
    P + " .gcw-top { display: flex; align-items: flex-start; gap: 12px; flex-wrap: wrap; margin-bottom: 14px; }",
    P + " .gcw-titles { flex: 1; min-width: 220px; }",
    P + " .gcw-title { font-size: 24px; line-height: 1.2; font-weight: 700; }",
    P + " .gcw-sub { margin-top: 3px; font-size: 13px; color: var(--ink2); }",
    P + " .gcw-tools { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }",
    P + " .gcw-seg { display: inline-flex; border: 1px solid var(--btnl); border-radius: 8px; overflow: hidden; }",
    P + " .gcw-seg button { border: 0; border-radius: 0; background: var(--btn); color: var(--ink); padding: 8px 14px; cursor: pointer; font-size: 14px; }",
    P + " .gcw-seg button + button { border-left: 1px solid var(--btnl); }",
    P + " .gcw-seg button:hover { background: var(--btnh); }",
    P + " .gcw-seg button.active { background: var(--accent); color: #fff; font-weight: 600; }",
    P + " .gcw-icon { width: 40px; height: 40px; display: inline-flex; align-items: center; justify-content: center; border: 1px solid var(--btnl); border-radius: 8px; background: var(--input); color: var(--accent2); cursor: pointer; padding: 0; }",
    P + " .gcw-icon:hover:not(:disabled) { background: var(--btnh); }",
    P + " .gcw-icon:disabled { opacity: .4; cursor: default; }",
    P + " .gcw-icon svg { width: 21px; height: 21px; }",
    P + " .gcw-btn { border: 1px solid var(--btnl); background: var(--btn); color: var(--ink); padding: 8px 14px; border-radius: 6px; cursor: pointer; font-size: 14px; }",
    P + " .gcw-btn:hover { background: var(--btnh); }",
    P + " .gcw-btn.primary { background: var(--accent); border-color: var(--accent); color: #fff; font-weight: 600; }",
    P + " .gcw-btn.primary:hover { filter: brightness(1.1); }",
    P + " .gcw-btn.small { padding: 5px 10px; font-size: 13px; }",
    P + " :focus-visible { outline: 2px solid var(--accent2); outline-offset: 2px; }",
    // loader
    P + " .gcw-card { background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 16px; min-width: 0; box-shadow: var(--shadow); }",
    P + " .gcw-loader { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr); gap: 16px; align-items: start; }",
    P + " .gcw-drop { display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; gap: 8px; min-height: 150px; border: 2px dashed var(--btnl); border-radius: 10px; background: var(--input); padding: 18px; cursor: pointer; transition: border-color .15s, background .15s; }",
    P + " .gcw-drop.over { border-color: var(--accent2); background: var(--btnh); }",
    P + " .gcw-drop strong { font-size: 16px; font-weight: 600; }",
    P + " .gcw-drop input { position: absolute; width: 1px; height: 1px; opacity: 0; pointer-events: none; }",
    P + " .gcw-drop svg { width: 34px; height: 34px; color: var(--accent2); }",
    P + " .gcw-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 12px; }",
    P + " .gcw-field { display: flex; flex-direction: column; gap: 4px; min-width: 0; }",
    P + " .gcw-field.wide { grid-column: 1 / -1; }",
    P + " .gcw-field label { font-size: 12px; text-transform: uppercase; letter-spacing: .07em; color: var(--muted); }",
    P + " .gcw-field input, " + P + " .gcw-field select, " + P + " select.gcw-sel { width: 100%; border: 1px solid var(--btnl); background: var(--input); border-radius: 6px; padding: 8px 10px; height: auto; }",
    P + " select.gcw-sel { width: auto; padding-right: 28px; -webkit-appearance: none; appearance: none; background-image: url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 8'%3E%3Cpath d='M1 1l5 5 5-5' fill='none' stroke='%23888' stroke-width='1.6'/%3E%3C/svg%3E\"); background-repeat: no-repeat; background-position: right 10px center; background-size: 11px 8px; cursor: pointer; }",
    P + " .gcw-field input:disabled, " + P + " .gcw-field select:disabled { opacity: .55; }",
    P + " .gcw-hint { font-size: 12px; color: var(--muted); }",
    P + " .gcw-status { font-size: 13px; color: var(--ink2); min-height: 1.4em; }",
    P + " .gcw-status.err { color: #c0392b; font-weight: 600; }",
    P + ".gcw-dark .gcw-status.err { color: #ff8a80; }",
    P + " .gcw-note { font-size: 12px; color: var(--muted); display: flex; gap: 6px; align-items: center; }",
    P + " .gcw-note svg { width: 14px; height: 14px; flex: none; }",
    P + " .gcw-empty { margin-top: 16px; text-align: center; color: var(--ink2); font-size: 14px; padding: 26px 16px; border: 1px dashed var(--line); border-radius: 10px; }",
    // sections and grid
    P + " .gcw-results { margin-top: 18px; display: flex; flex-direction: column; gap: 14px; }",
    P + " .gcw-secthead { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; flex-wrap: wrap; margin: 10px 2px 0; }",
    P + " .gcw-secthead h2 { font-size: 20px; font-weight: 700; }",
    P + " .gcw-secthead span { font-size: 13px; color: var(--ink2); }",
    P + " .gcw-grid { display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); gap: 14px; }",
    P + " .s3 { grid-column: span 3; } " + P + " .s4 { grid-column: span 4; } " + P + " .s5 { grid-column: span 5; } " + P + " .s6 { grid-column: span 6; } " + P + " .s7 { grid-column: span 7; } " + P + " .s8 { grid-column: span 8; } " + P + " .s12 { grid-column: span 12; }",
    P + " .gcw-card h3 { font-size: 16px; font-weight: 700; margin-bottom: 10px; display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }",
    P + " .gcw-card h3 small { font-size: 13px; font-weight: 400; color: var(--ink2); }",
    P + " .gcw-card h3 .gcw-seg button { font-size: 13px; font-weight: 400; padding: 6px 12px; }",
    P + " .gcw-card h3 .gcw-seg button.active { font-weight: 600; }",
    P + " .gcw-cap { margin-top: 8px; font-size: 13px; color: var(--ink2); }",
    P + " .gcw-cap b { color: var(--ink); font-weight: 600; }",
    // stat tiles
    P + " .gcw-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(135px, 1fr)); gap: 12px; }",
    P + " .gcw-tile { background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px; min-width: 0; display: flex; flex-direction: column; gap: 4px; }",
    P + " .gcw-tile.hero { background: var(--accent); border-color: var(--accent); color: #fff; }",
    P + " .gcw-tl { font-size: 12px; text-transform: uppercase; letter-spacing: .08em; color: var(--muted); }",
    P + " .gcw-tile.hero .gcw-tl { color: rgba(255,255,255,.8); }",
    P + " .gcw-tv { font-size: 32px; font-weight: 700; line-height: 1.1; overflow-wrap: anywhere; }",
    P + " .gcw-tile.hero .gcw-tv { font-size: 44px; }",
    P + " .gcw-ts { font-size: 13px; color: var(--ink2); overflow-wrap: anywhere; }",
    P + " .gcw-tile.hero .gcw-ts { color: rgba(255,255,255,.88); }",
    // list rows ("moments", extremes)
    P + " .gcw-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }",
    P + " .gcw-list li { display: flex; gap: 10px; align-items: baseline; padding: 7px 0; border-bottom: 1px solid var(--line); font-size: 14px; margin: 0; }",
    P + " .gcw-list li:last-child { border-bottom: 0; }",
    P + " .gcw-list li::before { content: none; }",
    P + " .gcw-list .ic { flex: none; width: 1.4em; text-align: center; }",
    P + " .gcw-list b { font-weight: 600; }",
    P + " .gcw-list .dim { color: var(--ink2); }",
    // meter lists
    P + " .gcw-meters { display: flex; flex-direction: column; gap: 8px; }",
    P + " .gcw-meter { display: grid; grid-template-columns: minmax(0, 11em) minmax(40px, 1fr) auto; gap: 10px; align-items: center; font-size: 14px; }",
    P + " .gcw-mname { display: flex; align-items: center; gap: 7px; min-width: 0; overflow-wrap: anywhere; line-height: 1.25; }",
    P + " .gcw-dot { flex: none; width: 10px; height: 10px; border-radius: 50%; box-shadow: 0 0 0 1px rgba(0,0,0,.35); }",
    P + ".gcw-dark .gcw-dot { box-shadow: 0 0 0 1px rgba(255,255,255,.35); }",
    P + " .gcw-mbar { height: 10px; background: var(--track); border-radius: 5px; overflow: hidden; }",
    P + " .gcw-mbar span { display: block; height: 100%; background: var(--bar); border-radius: 0 4px 4px 0; }",
    P + " .gcw-mval { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; font-weight: 600; }",
    P + " .gcw-mval small { font-weight: 400; color: var(--muted); margin-left: 4px; font-size: 12px; }",
    P + " .gcw-sub2 { font-size: 12px; text-transform: uppercase; letter-spacing: .07em; color: var(--muted); margin: 2px 0 8px; }",
    // tables
    P + " .gcw-scroll { overflow-x: auto; -webkit-overflow-scrolling: touch; }",
    P + " table.gcw-table { width: 100%; border-collapse: collapse; font-size: 14px; margin: 0; border: 0; background: none; table-layout: auto; }",
    P + " table.gcw-table th, " + P + " table.gcw-table td { padding: 8px 10px; border: 0; border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; background: none; color: var(--ink); }",
    P + " table.gcw-table th { font-size: 12px; text-transform: uppercase; letter-spacing: .07em; color: var(--muted); font-weight: 600; white-space: nowrap; }",
    P + " table.gcw-table tr:last-child td { border-bottom: 0; }",
    P + " table.gcw-table td.num, " + P + " table.gcw-table th.num { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }",
    P + " table.gcw-table td.k { font-weight: 600; width: 34%; }",
    P + " table.gcw-table td.nw { white-space: nowrap; }",
    P + " table.gcw-table .dim { color: var(--ink2); font-size: 13px; }",
    // D/T grid
    P + " table.gcw-dt { border-collapse: separate; border-spacing: 2px; width: 100%; font-size: 13px; margin: 0; border: 0; table-layout: fixed; }",
    P + " table.gcw-dt th, " + P + " table.gcw-dt td { text-align: center; padding: 0; height: 30px; border: 0; font-variant-numeric: tabular-nums; }",
    P + " table.gcw-dt th { color: var(--muted); font-weight: 600; font-size: 12px; background: none; }",
    P + " table.gcw-dt td { border-radius: 4px; background: var(--surface); color: var(--muted); font-weight: 600; }",
    P + " table.gcw-dt td.z { color: transparent; }",
    P + " .gcw-axisl { font-size: 12px; color: var(--muted); text-align: center; margin-top: 4px; }",
    // charts and maps
    P + " .gcw-plot { position: relative; height: 300px; }",
    P + " .gcw-map { height: 520px; border-radius: 8px; overflow: hidden; border: 1px solid var(--line); background: var(--surface); z-index: 0; }",
    P + " .gcw-maptools { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 10px; }",
    P + " .gcw-maptools label { font-size: 13px; color: var(--ink2); display: inline-flex; align-items: center; gap: 6px; cursor: pointer; }",
    P + " .gcw-maptools input[type=checkbox] { width: 16px; height: 16px; accent-color: var(--accent); }",
    P + " .gcw-legend { display: flex; flex-wrap: wrap; gap: 6px 14px; margin-top: 10px; font-size: 13px; color: var(--ink2); align-items: center; }",
    P + " .gcw-legend span { display: inline-flex; align-items: center; gap: 6px; }",
    P + " .gcw-sw { width: 22px; height: 12px; border-radius: 3px; display: inline-block; box-shadow: inset 0 0 0 1px rgba(0,0,0,.15); }",
    // Leaflet inside a WordPress theme: keep theme image rules off the tiles
    P + " .leaflet-container { font: 13px/1.4 " + FONT + "; background: var(--surface); }",
    P + " .leaflet-container img, " + P + " .leaflet-container svg, " + P + " .leaflet-container canvas { max-width: none !important; max-height: none !important; box-shadow: none !important; border: 0 !important; margin: 0 !important; padding: 0 !important; }",
    P + " .leaflet-container a { color: #1a4d7a; }",
    P + " .leaflet-popup-content { margin: 10px 14px; font-size: 13px; }",
    P + ".gcw-dark .leaflet-control-attribution { background: rgba(18,20,23,.8); color: #b9b6ad; }",
    P + ".gcw-dark .leaflet-control-attribution a { color: #9cc4ea; }",
    P + ".gcw-dark .leaflet-bar a { background: #1d2125; color: #f1efe9; border-bottom-color: #3a4047; }",
    P + ".gcw-dark .leaflet-popup-content-wrapper, " + P + ".gcw-dark .leaflet-popup-tip, " + P + ".gcw-dark .leaflet-tooltip { background: #1d2125; color: #f1efe9; border-color: #3a4047; }",
    P + ".gcw-dark .leaflet-container a.leaflet-popup-close-button { color: #b9b6ad; }",
    P + ".gcw-dark .leaflet-popup-content a { color: #9cc4ea; }",
    P + " .leaflet-popup-content b { font-weight: 600; font-size: 14px; }",
    P + " .gcw-copyrow { display: flex; gap: 10px; align-items: center; margin-top: 10px; flex-wrap: wrap; }",
    P + " .gcw-caption { white-space: pre-wrap; font-size: 15px; line-height: 1.55; background: var(--input); border: 1px solid var(--line); border-radius: 8px; padding: 12px 14px; }",
    P + " .gcw-foot { margin-top: 18px; font-size: 12px; color: var(--muted); text-align: center; }",
    P + " .gcw-foot a { color: inherit; }",
    P + " .gcw-sr { position: absolute !important; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }",
    // help dialog (appended to <body>, so it carries .gcw itself)
    P + ".gcw-modal { position: fixed; inset: 0; z-index: 100000; background: rgba(0,0,0,.5); display: flex; align-items: center; justify-content: center; padding: 16px; max-width: none; margin: 0; border-radius: 0; }",
    P + ".gcw-modal .gcw-dialog { width: min(680px, 100%); max-height: min(86vh, 900px); overflow: auto; background: var(--surface); border-radius: 12px; padding: 20px 22px; box-shadow: 0 20px 60px rgba(0,0,0,.35); }",
    P + ".gcw-modal.gcw-dark { background: rgba(0,0,0,.6); }",
    P + ".gcw-modal .gcw-dialog h2 { font-size: 20px; font-weight: 700; }",
    P + ".gcw-modal .gcw-dialog h3 { font-size: 15px; font-weight: 700; margin: 16px 0 4px; }",
    P + ".gcw-modal .gcw-dialog ul, " + P + ".gcw-modal .gcw-dialog ol { margin: 4px 0 0 20px; padding: 0; }",
    P + ".gcw-modal .gcw-dialog li { margin: 4px 0; font-size: 14px; }",
    P + ".gcw-modal .gcw-dialog code { font-size: 13px; background: var(--card); border: 1px solid var(--line); border-radius: 4px; padding: 0 5px; }",
    P + ".gcw-modal .gcw-dhead { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }",
    // landing page
    P + " .gcw-tools-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; margin-top: 6px; }",
    P + " .gcw-toolcard { display: flex; flex-direction: column; gap: 10px; }",
    P + " .gcw-toolcard .gcw-art { height: 120px; border-radius: 8px; background: var(--surface); border: 1px solid var(--line); display: flex; align-items: center; justify-content: center; color: var(--accent2); }",
    P + " .gcw-toolcard .gcw-art svg { height: 88px; width: auto; }",
    P + " .gcw-toolcard h2 { font-size: 20px; font-weight: 700; }",
    P + " .gcw-toolcard p { font-size: 14px; color: var(--ink2); flex: 1; }",
    P + " .gcw-toolcard ul { margin: 0 0 0 18px; padding: 0; font-size: 14px; color: var(--ink2); }",
    P + " .gcw-toolcard li { margin: 2px 0; }",
    P + " a.gcw-btn { display: inline-block; text-decoration: none; align-self: flex-start; }",
    P + " .gcw-steps { margin: 16px 0 0; }",
    P + " .gcw-steps ol { margin: 6px 0 0 20px; padding: 0; font-size: 14px; }",
    P + " .gcw-steps li { margin: 4px 0; }",
    // narrow widths (the widget's own width, not the window's)
    "@container (max-width: 820px) { " + P + " .s3, " + P + " .s4, " + P + " .s5, " + P + " .s6, " + P + " .s7, " + P + " .s8 { grid-column: span 12; } " + P + " .gcw-loader { grid-template-columns: minmax(0, 1fr); } }",
    "@container (max-width: 560px) { " + P + " .gcw-title { font-size: 20px; } " + P + " .gcw-tools-grid { grid-template-columns: minmax(0, 1fr); } " + P + " .gcw-fields { grid-template-columns: minmax(0, 1fr); } " + P + " .gcw-card { padding: 12px; } " + P + " .gcw-map { height: 400px; } " + P + " .gcw-tv { font-size: 26px; } " + P + " .gcw-tile.hero .gcw-tv { font-size: 36px; } " + P + " .gcw-tile.hero { grid-column: 1 / -1; } " + P + " .gcw-tile { padding: 12px; } " + P + " .gcw-meter { grid-template-columns: minmax(0, 8.5em) minmax(30px, 1fr) auto; font-size: 13px; } " + P + " table.gcw-table { font-size: 13px; } " + P + " table.gcw-table th, " + P + " table.gcw-table td { padding: 7px 6px; } " + P + " .gcw-plot { height: 240px; } }"
  ].join("\n");
  function injectCss() {
    if (document.getElementById("gcw-css")) return;
    var st = document.createElement("style"); st.id = "gcw-css"; st.textContent = CSS;
    document.head.appendChild(st);
  }

  // ---------- icons ----------
  var I = function (body) { return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + body + "</svg>"; };
  var ICONS = {
    image: I('<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M21 15l-5-5L5 21"/>'),
    moon: I('<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>'),
    sun: I('<circle cx="12" cy="12" r="4.5"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
    help: I('<circle cx="12" cy="12" r="10"/><path d="M12 11v6"/><circle cx="12" cy="7.5" r=".6" fill="currentColor"/>'),
    upload: I('<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>'),
    lock: I('<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>'),
    book: '<svg viewBox="0 0 120 90" fill="none" stroke="currentColor" stroke-width="4" stroke-linejoin="round" aria-hidden="true"><path d="M60 18c-12-8-30-9-46-5v62c16-4 34-3 46 5 12-8 30-9 46-5V13c-16-4-34-3-46 5z"/><path d="M60 18v62"/><path d="M24 34h24M24 46h24M72 34h24M72 46h18" stroke-width="3"/><rect x="72" y="56" width="6" height="12" fill="currentColor" stroke="none"/><rect x="81" y="50" width="6" height="18" fill="currentColor" stroke="none"/><rect x="90" y="58" width="6" height="10" fill="currentColor" stroke="none"/></svg>',
    globe: '<svg viewBox="0 0 120 90" fill="none" stroke="currentColor" stroke-width="3" aria-hidden="true"><circle cx="60" cy="45" r="36"/><path d="M24 45h72M60 9c-18 20-18 52 0 72M60 9c18 20 18 52 0 72"/><path d="M30 25h60M30 65h60" stroke-width="2"/><rect x="62" y="27" width="14" height="16" fill="currentColor" opacity=".55" stroke="none"/><rect x="44" y="47" width="14" height="16" fill="currentColor" opacity=".85" stroke="none"/><rect x="62" y="47" width="14" height="16" fill="currentColor" opacity=".3" stroke="none"/></svg>'
  };

  // ---------- theme (light / dark) ----------
  var darkListeners = [];
  function isDark() {
    var s = store.get("dark");
    if (s === "1" || s === "0") return s === "1";
    return !!(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
  }
  function applyTheme(els) { els.forEach(function (el) { if (el) el.classList.toggle("gcw-dark", isDark()); }); }

  // ---------- the page shell ----------
  // opts: { root, title, subtitle, fields: [...], helpHtml, emptyHtml, onFile, onChange, onSave, onUnits, onTheme }
  function buildShell(opts) {
    injectCss();
    var root = opts.root;
    root.classList.add("gcw");
    var units = store.get("units") || defaultUnits();
    root.innerHTML =
      '<div class="gcw-top">' +
        '<div class="gcw-titles"><h2 class="gcw-title"></h2><div class="gcw-sub"></div></div>' +
        '<div class="gcw-tools">' +
          '<div class="gcw-seg" role="group" aria-label="Units"><button type="button" data-u="imperial">mi</button><button type="button" data-u="metric">km</button></div>' +
          '<button type="button" class="gcw-icon gcw-save" disabled title="Save a summary image" aria-label="Save a summary image">' + ICONS.image + "</button>" +
          '<button type="button" class="gcw-icon gcw-darkbtn"></button>' +
          '<button type="button" class="gcw-icon gcw-helpbtn" title="How to use this" aria-label="How to use this">' + ICONS.help + "</button>" +
        "</div>" +
      "</div>" +
      '<div class="gcw-card gcw-loader">' +
        '<div style="display:flex;flex-direction:column;gap:8px;min-width:0">' +
          '<label class="gcw-drop">' + ICONS.upload +
            "<strong>Drop your Pocket Query here</strong>" +
            '<span class="gcw-hint">.zip or .gpx &middot; or <u>choose a file</u></span>' +
            '<input type="file" accept=".zip,.gpx,.xml,application/zip,application/gpx+xml">' +
          "</label>" +
          '<div class="gcw-status" role="status" aria-live="polite"></div>' +
          '<div class="gcw-note">' + ICONS.lock + "<span>Your file is read in this browser. Nothing is uploaded.</span></div>" +
        "</div>" +
        '<div class="gcw-fields"></div>' +
      "</div>" +
      '<div class="gcw-empty"></div>' +
      '<div class="gcw-results" hidden></div>' +
      '<div class="gcw-foot">Made by <a href="' + CREATOR_URL + '" target="_blank" rel="noopener">' + CREATOR + "</a> &middot; Ingalls Weather &middot; Not affiliated with Geocaching HQ</div>";

    var q = function (s) { return root.querySelector(s); };
    var shell = {
      root: root, units: units, results: q(".gcw-results"), empty: q(".gcw-empty"),
      title: q(".gcw-title"), sub: q(".gcw-sub"), saveBtn: q(".gcw-save"), inputs: {},
      setStatus: function (msg, err) { var s = q(".gcw-status"); s.textContent = msg || ""; s.classList.toggle("err", !!err); }
    };
    shell.title.textContent = opts.title;
    shell.sub.innerHTML = opts.subtitle;
    shell.empty.innerHTML = opts.emptyHtml || "";

    // fields
    var fieldsEl = q(".gcw-fields");
    opts.fields.forEach(function (f) {
      var wrap = document.createElement("div");
      wrap.className = "gcw-field" + (f.wide ? " wide" : "");
      var id = root.id + "-" + f.key;
      var input = f.type === "select" ? '<select id="' + id + '" disabled></select>'
        : '<input id="' + id + '" type="text" autocomplete="off" spellcheck="false" placeholder="' + esc(f.placeholder || "") + '">';
      wrap.innerHTML = '<label for="' + id + '">' + esc(f.label) + "</label>" + input + (f.hint ? '<span class="gcw-hint">' + f.hint + "</span>" : "");
      fieldsEl.appendChild(wrap);
      var el = wrap.querySelector("input,select");
      shell.inputs[f.key] = el;
      if (f.store) {
        var saved = store.get(f.store);
        el.value = saved !== null ? saved : (typeof f.value === "function" ? f.value() : (f.value || ""));
      } else if (f.value) el.value = f.value;
      el.addEventListener("change", function () {
        if (f.store) store.set(f.store, el.value.trim());
        if (f.validate) {
          var bad = el.value.trim() !== "" && !f.validate(el.value);
          el.setAttribute("aria-invalid", bad ? "true" : "false");
          el.style.borderColor = bad ? "#c0392b" : "";
          if (bad) { shell.setStatus("“" + el.value + "” isn't a valid " + f.label.toLowerCase() + ".", true); return; }
        }
        opts.onChange(f.key);
      });
    });

    // units
    var segBtns = root.querySelectorAll(".gcw-seg button");
    function syncUnits() {
      segBtns.forEach(function (b) {
        var on = b.getAttribute("data-u") === shell.units;
        b.classList.toggle("active", on); b.setAttribute("aria-pressed", on ? "true" : "false");
        b.title = b.getAttribute("data-u") === "imperial" ? "Miles and feet" : "Kilometers and meters";
      });
    }
    segBtns.forEach(function (b) {
      b.addEventListener("click", function () {
        shell.units = b.getAttribute("data-u"); store.set("units", shell.units); syncUnits(); opts.onChange("units");
      });
    });
    syncUnits();

    // help dialog, kept on <body> so a theme's transformed containers can't trap it
    var modal = document.createElement("div");
    modal.className = "gcw gcw-modal"; modal.hidden = true;
    modal.innerHTML = '<div class="gcw-dialog" role="dialog" aria-modal="true" aria-labelledby="' + root.id + '-help">' +
      '<div class="gcw-dhead"><h2 id="' + root.id + '-help">' + esc(opts.helpTitle || "How to use this") + '</h2><button type="button" class="gcw-btn small gcw-close">Close</button></div>' +
      opts.helpHtml + "</div>";
    document.body.appendChild(modal);
    var lastFocus = null;
    function closeHelp() { modal.hidden = true; if (lastFocus) lastFocus.focus(); }
    q(".gcw-helpbtn").addEventListener("click", function () {
      lastFocus = document.activeElement; applyTheme([modal]); modal.hidden = false; modal.querySelector(".gcw-close").focus();
    });
    modal.querySelector(".gcw-close").addEventListener("click", closeHelp);
    modal.addEventListener("click", function (e) { if (e.target === modal) closeHelp(); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !modal.hidden) closeHelp(); });

    // light / dark
    var darkBtn = q(".gcw-darkbtn");
    function syncDark() {
      applyTheme([root, modal]);
      var d = isDark();
      darkBtn.innerHTML = d ? ICONS.sun : ICONS.moon;
      darkBtn.title = d ? "Light mode" : "Dark mode";
      darkBtn.setAttribute("aria-label", darkBtn.title);
    }
    darkBtn.addEventListener("click", function () {
      store.set("dark", isDark() ? "0" : "1"); syncDark(); if (opts.onTheme) opts.onTheme();
    });
    if (window.matchMedia) {
      var mq = window.matchMedia("(prefers-color-scheme: dark)");
      var follow = function () { if (store.get("dark") === null) { syncDark(); if (opts.onTheme) opts.onTheme(); } };
      if (mq.addEventListener) mq.addEventListener("change", follow);
    }
    syncDark();

    // file picking and dropping
    var drop = q(".gcw-drop"), fileInput = q(".gcw-drop input");
    function take(file) {
      if (!file) return;
      shell.setStatus("Reading " + file.name + "…");
      readPocketQuery(file, shell.setStatus).then(function (xml) {
        shell.setStatus("Crunching " + file.name + "…");
        return opts.onFile(xml, file);
      }).catch(function (e) {
        if (window.console) console.error(e);
        shell.setStatus((e && e.message) || String(e), true);
      });
    }
    fileInput.addEventListener("change", function () { take(fileInput.files && fileInput.files[0]); fileInput.value = ""; });
    ["dragenter", "dragover"].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.add("over"); }); });
    ["dragleave", "drop"].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.remove("over"); }); });
    drop.addEventListener("drop", function (e) { take(e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]); });

    shell.saveBtn.addEventListener("click", function () { opts.onSave(); });

    // Warm up the fonts and logo the PNG export draws with, so the export
    // can run synchronously inside the tap (Safari's share sheet needs that).
    if (document.fonts && document.fonts.load) ["400", "600", "700"].forEach(function (w) { document.fonts.load(w + " 24px Poppins").catch(function () {}); });
    loadLogo(root.getAttribute("data-logo") || DEFAULT_LOGO);
    return shell;
  }

  // ---------- shared common fields ----------
  function commonFields() {
    return [
      { key: "user", label: "Geocaching name", placeholder: "Optional, for the title", store: "user" },
      { key: "offset", label: "UTC offset", placeholder: "-08:00", store: "offset", value: "-08:00",
        validate: function (v) { return parseOffsetMinutes(v) !== null; },
        hint: "Decides which day each find counts on." },
      { key: "homeLat", label: "Home latitude", placeholder: "e.g. N 46° 12.345", store: "homeLat",
        validate: function (v) { return parseCoord(v, "lat") !== null; } },
      { key: "homeLon", label: "Home longitude", placeholder: "e.g. W 119° 08.000", store: "homeLon",
        validate: function (v) { return parseCoord(v, "lon") !== null; } }
    ];
  }
  function readCommon(shell) {
    var off = parseOffsetMinutes(shell.inputs.offset.value);
    var lat = parseCoord(shell.inputs.homeLat.value, "lat"), lon = parseCoord(shell.inputs.homeLon.value, "lon");
    return {
      user: shell.inputs.user.value.trim(),
      offset: off === null ? -480 : off,
      home: (lat !== null && lon !== null) ? { lat: lat, lon: lon } : null
    };
  }

  // ---------- maps ----------
  // Key-free tile services. (CARTO's basemaps, which the original tools
  // used, now answer every request with an "API key required" tile.)
  var ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/";
  var ESRI_ATTR = "Tiles &copy; <a href=\"https://www.esri.com/\">Esri</a>";
  var BASEMAPS = {
    auto: { label: "Auto (light/dark)" },
    light: { label: "Light gray", url: ESRI + "Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
             labels: ESRI + "Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}", attr: ESRI_ATTR + " &mdash; Esri, HERE, Garmin, &copy; OpenStreetMap contributors", maxZoom: 16 },
    dark: { label: "Dark gray", url: ESRI + "Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
            labels: ESRI + "Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}", attr: ESRI_ATTR + " &mdash; Esri, HERE, Garmin, &copy; OpenStreetMap contributors", maxZoom: 16 },
    streets: { label: "Streets", url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
               attr: "&copy; <a href=\"https://www.openstreetmap.org/copyright\">OpenStreetMap</a> contributors", maxZoom: 19 },
    satellite: { label: "Satellite", url: ESRI + "World_Imagery/MapServer/tile/{z}/{y}/{x}",
                 attr: ESRI_ATTR + " &mdash; Esri, Maxar, Earthstar Geographics", maxZoom: 19 }
  };
  function basemapSelect() {
    var saved = store.get("basemap");
    if (!BASEMAPS[saved]) saved = "auto";
    return '<select class="gcw-sel gcw-basemap" aria-label="Base map">' + Object.keys(BASEMAPS).map(function (k) {
      return '<option value="' + k + '"' + (k === saved ? " selected" : "") + ">" + BASEMAPS[k].label + "</option>";
    }).join("") + "</select>";
  }
  // Creates a Leaflet map whose base layer follows the select and the theme.
  // Place labels go in their own pane above the data, and ignore the mouse.
  function makeMap(el, select) {
    var L = window.L;
    var map = L.map(el, { worldCopyJump: false, preferCanvas: true, zoomSnap: 0.25 });
    map.createPane("gcwLabels");
    map.getPane("gcwLabels").style.zIndex = 450;
    map.getPane("gcwLabels").style.pointerEvents = "none";
    map.setView([30, 0], 2);
    var layers = [];
    map.gcwSetBase = function () {
      var key = select.value;
      store.set("basemap", key === "auto" ? null : key);
      if (key === "auto") key = isDark() ? "dark" : "light";
      var b = BASEMAPS[key];
      layers.forEach(function (l) { map.removeLayer(l); });
      layers = [L.tileLayer(b.url, { maxZoom: 19, maxNativeZoom: b.maxZoom, attribution: b.attr, crossOrigin: true }).addTo(map)];
      layers[0].bringToBack();
      if (b.labels) layers.push(L.tileLayer(b.labels, { maxZoom: 19, maxNativeZoom: b.maxZoom, pane: "gcwLabels", crossOrigin: true }).addTo(map));
    };
    select.addEventListener("change", map.gcwSetBase);
    map.gcwSetBase();
    return map;
  }

  // ---------- PNG summary card ----------
  var logoImg = null;
  function loadLogo(url) {
    if (logoImg !== null) return;
    var img = new Image();
    img.crossOrigin = "anonymous";   // keeps the export canvas exportable
    img.onload = function () { logoImg = img; };
    img.onerror = function () { logoImg = false; };
    logoImg = false;
    img.src = url;
  }
  var CARD = { S: 1080, M: 60, BG: "#f7f6f2", INK: "#2b2a26", INK2: "#5a584f", MUTED: "#7c7a71", LINE: "#e0ddd4", ACCENT: "#1a4d7a", BAR: "#1d7db0" };
  function fitFont(ctx, txt, weight, size, maxW) {
    do { ctx.font = weight + " " + size + "px " + FONT; size -= 1; } while (ctx.measureText(txt).width > maxW && size > 10);
  }
  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
  }
  // spec: { title, sub, hero: {label, value, sub}, stats: [{label, value, sub}], cols, extra: {h, draw(ctx, x, y, w, h)}, fileName }
  function exportCard(spec) {
    var S = CARD.S, M = CARD.M, out = document.createElement("canvas");
    out.width = S; out.height = S;
    var ctx = out.getContext("2d");
    ctx.fillStyle = CARD.BG; ctx.fillRect(0, 0, S, S);
    ctx.textBaseline = "alphabetic"; ctx.textAlign = "left";

    var logoW = logoImg ? 104 : 0;
    if (logoImg) ctx.drawImage(logoImg, S - M - logoW, M - 10, logoW, logoW);
    fitFont(ctx, spec.title, "700", 48, S - 2 * M - logoW - 20); ctx.fillStyle = CARD.INK; ctx.fillText(spec.title, M, M + 44);
    fitFont(ctx, spec.sub, "400", 25, S - 2 * M - logoW - 20); ctx.fillStyle = CARD.INK2; ctx.fillText(spec.sub, M, M + 86);

    // hero band
    var y = M + 120, heroH = 170;
    ctx.fillStyle = CARD.ACCENT; roundRect(ctx, M, y, S - 2 * M, heroH, 16); ctx.fill();
    ctx.fillStyle = "rgba(255,255,255,0.82)"; ctx.font = "600 22px " + FONT;
    ctx.fillText(spec.hero.label.toUpperCase(), M + 32, y + 46);
    ctx.fillStyle = "#fff"; fitFont(ctx, spec.hero.value, "700", 92, 520); ctx.fillText(spec.hero.value, M + 30, y + 142);
    var heroValW = ctx.measureText(spec.hero.value).width;
    if (spec.hero.sub) {
      ctx.fillStyle = "rgba(255,255,255,0.9)";
      fitFont(ctx, spec.hero.sub, "400", 28, S - 2 * M - heroValW - 90);
      ctx.fillText(spec.hero.sub, M + 30 + heroValW + 26, y + 140);
    }
    y += heroH + 22;

    // stat boxes
    var cols = spec.cols || 3, gap = 18, extraH = spec.extra ? spec.extra.h + 22 : 0;
    var rows = Math.ceil(spec.stats.length / cols);
    var boxW = (S - 2 * M - gap * (cols - 1)) / cols;
    var boxH = Math.min(170, (S - 74 - y - extraH - gap * (rows - 1)) / rows);
    spec.stats.forEach(function (st, i) {
      var bx = M + (i % cols) * (boxW + gap), by = y + Math.floor(i / cols) * (boxH + gap);
      ctx.fillStyle = "#ffffff"; roundRect(ctx, bx, by, boxW, boxH, 12); ctx.fill();
      ctx.strokeStyle = CARD.LINE; ctx.lineWidth = 2; ctx.stroke();
      ctx.fillStyle = CARD.MUTED; fitFont(ctx, st.label.toUpperCase(), "600", 19, boxW - 40); ctx.fillText(st.label.toUpperCase(), bx + 20, by + 38);
      ctx.fillStyle = CARD.INK; fitFont(ctx, st.value, "700", 44, boxW - 40); ctx.fillText(st.value, bx + 20, by + 38 + Math.min(58, boxH * 0.42));
      if (st.sub) { ctx.fillStyle = CARD.INK2; fitFont(ctx, st.sub, "400", 20, boxW - 40); ctx.fillText(st.sub, bx + 20, by + boxH - 20); }
    });
    y += rows * boxH + (rows - 1) * gap + 22;
    if (spec.extra) spec.extra.draw(ctx, M, y, S - 2 * M, spec.extra.h);

    ctx.font = "400 20px " + FONT; ctx.fillStyle = CARD.INK2; ctx.textAlign = "center";
    ctx.fillText("Ingalls Weather · Geocaching dashboards", S / 2, S - 26);
    saveCanvas(out, spec.fileName);
  }
  // A small column chart for the summary card (months or years).
  function drawBars(ctx, x, y, w, h, values, labels, title) {
    ctx.fillStyle = "#ffffff"; roundRect(ctx, x, y, w, h, 12); ctx.fill();
    ctx.strokeStyle = CARD.LINE; ctx.lineWidth = 2; ctx.stroke();
    ctx.textAlign = "left"; ctx.fillStyle = CARD.MUTED; ctx.font = "600 19px " + FONT;
    ctx.fillText(title.toUpperCase(), x + 20, y + 36);
    var max = Math.max.apply(null, values.concat([1])), peak = values.indexOf(max);
    var left = x + 24, right = x + w - 24, base = y + h - 40, top = y + 76;
    var n = values.length, slot = (right - left) / n, bw = Math.min(40, slot * 0.6);
    var every = Math.ceil(n / 14);   // thin the labels when there are many years
    ctx.strokeStyle = "#c2c2c2"; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(left, base + 0.5); ctx.lineTo(right, base + 0.5); ctx.stroke();
    values.forEach(function (v, i) {
      var cx = left + slot * (i + 0.5), bh = (base - top) * v / max;
      if (v > 0) {
        var r = Math.min(5, bh, bw / 2);
        ctx.fillStyle = CARD.BAR; ctx.beginPath();
        ctx.moveTo(cx - bw / 2, base); ctx.lineTo(cx - bw / 2, base - bh + r); ctx.arcTo(cx - bw / 2, base - bh, cx - bw / 2 + r, base - bh, r);
        ctx.lineTo(cx + bw / 2 - r, base - bh); ctx.arcTo(cx + bw / 2, base - bh, cx + bw / 2, base - bh + r, r); ctx.lineTo(cx + bw / 2, base); ctx.closePath(); ctx.fill();
      }
      ctx.textAlign = "center"; ctx.fillStyle = CARD.INK2; ctx.font = "400 18px " + FONT;
      if (i % every === 0 || i === n - 1) ctx.fillText(labels[i], cx, base + 26);
      if (i === peak && v > 0) { ctx.fillStyle = CARD.INK; ctx.font = "700 20px " + FONT; ctx.fillText(fmtInt(v), cx, base - bh - 8); }
    });
  }

  // Phones and tablets get the share sheet ("Save Image" puts it in Photos);
  // computers download the file. Same approach as the Tempest charts.
  function useShareSheet() {
    var coarse = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
    var iPad = navigator.maxTouchPoints > 1 && /Macintosh/.test(navigator.userAgent);
    return (coarse || iPad) && !!navigator.share && !!navigator.canShare;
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
        var b64 = out.toDataURL("image/png").split(",")[1], bin = atob(b64), bytes = new Uint8Array(bin.length);
        for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        var file = new File([bytes], name, { type: "image/png" });
        if (navigator.canShare({ files: [file] })) {
          navigator.share({ files: [file] }).catch(function (e) { if (!e || e.name !== "AbortError") downloadCanvas(out, name); });
          return;
        }
      } catch (e) { /* fall through to a download */ }
    }
    downloadCanvas(out, name);
  }
  function slug(s) { return String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""); }

  // ---------- meter list (name, bar, count) ----------
  function meterList(rows, total, opt) {
    opt = opt || {};
    var max = Math.max.apply(null, rows.map(function (r) { return r.count; }).concat([1]));
    return '<div class="gcw-meters">' + rows.map(function (r) {
      var pct = total ? Math.round(100 * r.count / total) : 0;
      return '<div class="gcw-meter"><div class="gcw-mname">' + (r.color ? '<span class="gcw-dot" style="background:' + r.color + '"></span>' : "") +
        "<span>" + (r.html || esc(r.name)) + "</span></div>" +
        '<div class="gcw-mbar" role="presentation"><span style="width:' + Math.max(1.5, 100 * r.count / max).toFixed(1) + '%"></span></div>' +
        '<div class="gcw-mval">' + fmtInt(r.count) + (opt.noPct ? "" : "<small>" + (pct < 1 && r.count ? "<1" : pct) + "%</small>") + "</div></div>";
    }).join("") + "</div>";
  }
  // Top n rows of a count map, with the rest folded into "Other".
  function topWithOther(map, n, otherName) {
    var e = sortedEntries(map), top = e.slice(0, n), rest = e.slice(n);
    var rows = top.map(function (x) { return { name: x[0], count: x[1] }; });
    if (rest.length) rows.push({ name: (otherName || "Other") + " (" + rest.length + ")", count: rest.reduce(function (s, x) { return s + x[1]; }, 0), other: true });
    return rows;
  }

  // ---------- landing page ----------
  function initLanding(root) {
    injectCss();
    root.classList.add("gcw");   // always light: no dark mode on the landing page
    var lb = root.getAttribute("data-logbook-url") || "#", lt = root.getAttribute("data-lifetime-url") || "#";
    root.innerHTML =
      '<div class="gcw-top"><div class="gcw-titles"><h2 class="gcw-title">Geocaching Dashboards</h2>' +
      '<div class="gcw-sub">Turn your Geocaching.com finds into charts, maps and a shareable year in review.</div></div></div>' +
      '<div class="gcw-tools-grid">' +
        '<div class="gcw-card gcw-toolcard"><div class="gcw-art">' + ICONS.book + "</div>" +
          "<h2>Geocaching Logbook</h2><p>A year in review, like Spotify Wrapped for your caching: your big days, streaks, favorite places and toughest finds for any year.</p>" +
          "<ul><li>Finds by month, cache types and sizes, D/T grid</li><li>Map of the year's finds</li><li>Square summary image to share</li></ul>" +
          '<a class="gcw-btn primary" href="' + esc(lb) + '">Open the Logbook</a></div>' +
        '<div class="gcw-card gcw-toolcard"><div class="gcw-art">' + ICONS.globe + "</div>" +
          "<h2>Lifetime Stats</h2><p>Every find you've ever logged: records, extremes and how much of the world you've covered.</p>" +
          "<ul><li>Streaks, biggest days and months, fastest 100 and 1,000</li><li>Maidenhead (QTH) grid map of your finds</li><li>Square summary image to share</li></ul>" +
          '<a class="gcw-btn primary" href="' + esc(lt) + '">Open Lifetime Stats</a></div>' +
      "</div>" +
      '<div class="gcw-card gcw-steps"><h3 style="font-size:16px;font-weight:700">What you need</h3><ol>' +
        '<li>A Geocaching.com Premium membership, for <a href="https://www.geocaching.com/pocket/" target="_blank" rel="noopener">Pocket Queries</a>.</li>' +
        "<li>Your <b>My Finds</b> Pocket Query: on the Pocket Queries page, click <b>Add to Queue</b> under “My Finds”, then download the .zip when it’s ready (it’s also emailed to you).</li>" +
        "<li>Open either dashboard and drop the .zip in. It's read in your browser; nothing is uploaded.</li>" +
      "</ol></div>" +
      '<div class="gcw-foot">Made by <a href="' + CREATOR_URL + '" target="_blank" rel="noopener">' + CREATOR + "</a> &middot; Ingalls Weather &middot; Not affiliated with Geocaching HQ</div>";
  }

  // ---------- column chart (Chart.js) ----------
  // One series, so no legend; the tallest column is labeled, the rest are
  // in the tooltip and in the visually hidden table the caller adds.
  function columnChart(canvas, root, labels, values, titleFor) {
    var cs = getComputedStyle(root), v = function (k) { return cs.getPropertyValue(k).trim(); };
    var ink = v("--ink"), ink2 = v("--ink2"), font = { family: FONT, size: 12 };
    var peak = values.indexOf(Math.max.apply(null, values));
    var peakLabel = {
      id: "gcwPeak",
      afterDatasetsDraw: function (chart) {
        if (peak < 0 || !values[peak]) return;
        var el = chart.getDatasetMeta(0).data[peak], ctx = chart.ctx;
        ctx.save(); ctx.fillStyle = ink; ctx.font = "600 12px " + FONT; ctx.textAlign = "center"; ctx.textBaseline = "bottom";
        ctx.fillText(fmtInt(values[peak]), el.x, el.y - 4); ctx.restore();
      }
    };
    return new window.Chart(canvas, {
      type: "bar",
      data: { labels: labels, datasets: [{ data: values, backgroundColor: v("--bar"), hoverBackgroundColor: v("--accent2"),
        borderRadius: { topLeft: 4, topRight: 4, bottomLeft: 0, bottomRight: 0 }, borderSkipped: false,
        maxBarThickness: 24, categoryPercentage: 0.8, barPercentage: 0.9 }] },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false, layout: { padding: { top: 20 } },
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: { displayColors: false, titleFont: { family: FONT, weight: "600" }, bodyFont: { family: FONT },
            callbacks: { title: function (items) { return titleFor(items[0].dataIndex); },
                         label: function (it) { return plural(it.raw, "find"); } } }
        },
        scales: {
          x: { grid: { display: false }, border: { color: v("--axis") }, ticks: { color: ink2, font: font, maxRotation: 0, autoSkipPadding: 6 } },
          y: { beginAtZero: true, grid: { color: v("--grid") }, border: { display: false },
               ticks: { color: ink2, font: font, precision: 0, maxTicksLimit: 6, callback: function (t) { return t >= 10000 ? (t / 1000) + "K" : fmtInt(t); } } }
        }
      },
      plugins: [peakLabel]
    });
  }
  function srTable(caption, head, rows) {
    return '<table class="gcw-sr"><caption>' + esc(caption) + "</caption><thead><tr>" + head.map(function (h) { return "<th>" + esc(h) + "</th>"; }).join("") +
      "</tr></thead><tbody>" + rows.map(function (r) { return "<tr>" + r.map(function (c) { return "<td>" + esc(c) + "</td>"; }).join("") + "</tr>"; }).join("") + "</tbody></table>";
  }

  var HELP_COMMON =
    "<h3>1. Get your Pocket Query</h3><ul>" +
    '<li>On Geocaching.com, open <a href="https://www.geocaching.com/pocket/" target="_blank" rel="noopener">Pocket Queries</a> (Premium only) and click <b>Add to Queue</b> under <b>My Finds</b>.</li>' +
    "<li>Download the .zip when it's ready. Use the .zip as is, or the .gpx inside it.</li></ul>" +
    "<h3>2. Load it</h3><ul><li>Drop the file on the box, or tap it to choose the file.</li>" +
    "<li>It's read in this browser. Nothing is uploaded, and nothing is kept after you leave the page.</li></ul>";
  var HELP_SETTINGS =
    "<h3>Settings</h3><ul>" +
    "<li><b>Geocaching name</b>: optional, for the titles.</li>" +
    "<li><b>UTC offset</b>: shifts each find's logged time before taking its date, e.g. <code>-08:00</code> for Pacific time.</li>" +
    "<li><b>Home</b>: optional. Decimal degrees (<code>46.205</code>, <code>-119.134</code>) or degrees and minutes (<code>N 46° 12.345</code>).</li>" +
    "<li><b>mi / km</b> switches the distances. Your settings are remembered in this browser only.</li></ul>";

  window.GCW = {
    loadLib: loadLib, FONT: FONT, esc: esc, fmtInt: fmtInt, plural: plural, pad2: pad2,
    parseOffsetMinutes: parseOffsetMinutes, fmtOffset: fmtOffset, dayNum: dayNum, addDays: addDays,
    MONTHS: MONTHS, MONTHS_LONG: MONTHS_LONG, monthLabel: monthLabel,
    haversine: haversine, wrapDeltaLon: wrapDeltaLon, wrapLonToRef: wrapLonToRef, circularMeanLon: circularMeanLon,
    parseCoord: parseCoord, fmtLat: fmtLat, fmtLon: fmtLon,
    countryFlag: countryFlag, withFlag: withFlag, normCountry: normCountry, normState: normState, regionName: regionName, placeName: placeName,
    cacheTypeColor: cacheTypeColor, fmtDistance: fmtDistance, fmtElevation: fmtElevation,
    store: store, parseFinds: parseFinds, longestStreak: longestStreak, countBy: countBy, sortedEntries: sortedEntries, codeLink: codeLink,
    RAMP: RAMP, inkOn: inkOn, isDark: isDark, buildShell: buildShell, commonFields: commonFields, readCommon: readCommon,
    basemapSelect: basemapSelect, makeMap: makeMap, exportCard: exportCard, drawBars: drawBars, slug: slug,
    meterList: meterList, topWithOther: topWithOther, columnChart: columnChart, srTable: srTable, HELP_COMMON: HELP_COMMON, HELP_SETTINGS: HELP_SETTINGS
  };

  var landing = document.getElementById("gc-landing");
  if (landing) initLanding(landing);
})();
