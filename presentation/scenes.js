/* Notional system · self-directed practice.
 * Scenes 1-10. Verified mode: all results are stored outputs of the Python scheduler. */
"use strict";
(() => {
  const P = Presentation, h = P.h, sv = P.sv;
  const RE = 6371;                       // km, mean Earth radius for footprint geometry
  const ALGS = { priority_weighted: "Priority-weighted (PW)", earliest_start: "Earliest-start (ES)" };
  const SHORT = { priority_weighted: "PW", earliest_start: "ES" };
  const B = () => P.data.bundle, G = () => P.data.grid;
  const detail = (alg, scen) => G().default_detail.algorithms[alg][scen];
  // Every verified grid result, with the configured mask (terrain on, CR-02) and with the other setting.
  const gridPoint = (terrainOn, set, mask, turn, alg, scen) => G().points.concat(G().default_points, G().alternate_points)
    .find((p) => p.terrain_mask === terrainOn && p.satellite_set === set && p.mask_deg === mask && p.turnaround_s === turn && p.algorithm === alg && p.scenario === scen);
  /** The configured mask of a station towards an azimuth: the flat mask, raised where the terrain is higher (CR-02). */
  const maskToward = (s, azDeg) => (G().terrain_mask ? Math.max(s.mask_deg, BrowserPasses.horizonAt(P.profiles[s.id], azDeg)) : s.mask_deg);

  // ---- small UI helpers ---------------------------------------------------------------------------
  function seg(options, value, on) {
    const btns = options.map(([v, label]) => h("button", { type: "button", "aria-pressed": String(v === value),
      onclick: () => { btns.forEach((b) => b.setAttribute("aria-pressed", "false")); btns[options.findIndex((o) => o[0] === v)].setAttribute("aria-pressed", "true"); on(v); } }, label));
    return h("div", { class: "seg", role: "group" }, btns);
  }
  function sel(label, options, value, on) {
    const s = h("select", { onchange: (e) => { on(e.target.value); e.target.blur(); } },
      options.map(([v, l]) => h("option", { value: v, selected: String(v) === String(value) }, l)));
    return h("label", {}, label, s);
  }
  const head = (title, sub) => [h("h2", {}, title), h("p", { class: "sub" }, sub)];
  const stat = (value, label, cls) => h("div", { class: "card" }, h("div", { class: "stat " + (cls || "") }, value, h("small", {}, label)));
  const wrapFn = (fn) => (host, act) => fn(host, act);

  // ================================================================================================
  // 1. Overview
  // ================================================================================================
  function overview(host) {
    const b = B(), m = b.meta, dist = (id) => P.station[id];
    host.append(...head("Problem framing: one antenna per site, many requests",
      "A scheduling service takes satellite orbits, station locations and contact requests, and produces a conflict-free 24 h contact plan. This page replays the verified results of the Python scheduler; it does not compute anything in the browser."));
    host.append(h("div", { class: "grid cols3" },
      stat("6", "LEO satellites (" + m.satellite_set.set + " set, CelesTrak snapshot " + (m.satellites[0].epoch || "").slice(0, 10) + ")"),
      stat("3", "ground stations, one antenna each: " + P.stations.map((s) => s.id).join(", ")),
      stat(String(b.requests.S1.length), "synthetic requests, seed " + m.seed + ", priorities 1–3"),
      stat("24 h", "horizon from " + P.dt(P.T0)),
      stat(String(b.passes.length), "passes above the terrain-aware elevation masks"),
      stat(b.rvtm.length ? b.rvtm.filter((r) => r.result === "PASS").length + "/" + b.rvtm.length : "n/a", "verification tests passing (scene 10)")));
    host.append(h("div", { class: "grid cols2", style: "margin-top:12px" },
      h("div", { class: "card" }, h("h3", {}, "Scenes"),
        h("ol", { style: "margin:0;padding-left:20px" }, P.scenes.slice(1).map((s) => h("li", {}, s.title)))),
      h("div", { class: "card" }, h("h3", {}, "What this page is, and is not"),
        h("p", {}, "Scenes 1–10 are verified mode: every figure is a stored output of the Python scheduler (bundle.json, grid.json). Scene 11 is the what-if mode: computed live in the browser by a JavaScript port, clearly labelled not verified, and compared with the Python result wherever one exists."),
        h("p", { class: "note" }, "The elevation mask is terrain-aware (change note CR-02, approved 2026-11-30): towards each azimuth it is the higher of the station's flat mask and the terrain horizon computed from public elevation data. With the notional 5°, 10° and 10° flat masks the effect is small: only POGO loses visibility (about 0.4 %)."),
        h("p", { class: "note" }, "Data produced at git commit " + m.git_commit + ". Station coordinates are public reference data for three Satellite Control Network sites (CR-01); flat mask, turnaround, single antenna and the requests are notional; the terrain horizon is computed around the published coordinates, so it is illustrative."))));
    host.append(h("p", { class: "note" }, "Priority mapping (GAO priority matrix): 1 = emergency or launch support, 2 = health check, 3 = non-critical. Press → to start."));
    void dist;
  }

  // ================================================================================================
  // 2. Ground tracks and visibility circles
  // ================================================================================================
  const hex = (c) => { const m = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(c); return m ? [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)] : [42, 111, 219]; };
  const rad = Math.PI / 180;
  const footprintDeg = (el, hKm) => (Math.acos(RE * Math.cos(el * rad) / (RE + hKm)) / rad) - el;
  /** Initial great-circle bearing (deg, clockwise from north) from a station to a point. */
  const bearingTo = (s, lat, lon) => {
    const f1 = s.lat_deg * rad, f2 = lat * rad, dl = (lon - s.lon_deg) * rad;
    return (Math.atan2(Math.sin(dl) * Math.cos(f2), Math.cos(f1) * Math.sin(f2) - Math.sin(f1) * Math.cos(f2) * Math.cos(dl)) / rad + 360) % 360;
  };

  function mapScene(host, act) {
    const b = B(), W = 1000, H = 500, dpr = window.devicePixelRatio || 1, step = b.meta.ephemeris_step_s;
    const heights = P.satIds.flatMap((s) => b.ephemeris[s].map((r) => r[2]));
    const meanH = heights.reduce((a, c) => a + c, 0) / heights.length;
    const cv = h("canvas", { width: W * dpr, height: H * dpr, style: "width:100%;border:1px solid var(--line);border-radius:10px;background:var(--panel)", role: "img", "aria-label": "World map with satellite ground tracks and station visibility circles" });
    const ctx = cv.getContext("2d"); ctx.scale(dpr, dpr);
    const X = (lon) => ((lon + 180) / 360) * W, Y = (lat) => ((90 - lat) / 180) * H;
    host.append(...head("Ground tracks and station visibility circles",
      `Each shaded region is where a satellite at the mean altitude (${meanH.toFixed(0)} km) is above that station's mask in that direction: the flat mask, pulled in where terrain is higher (CR-02). Radius = arccos(Re·cos el / (Re + h)) − el, with el the mask towards that bearing. Press play to move the satellites.`));
    host.append(cv);
    const readout = h("div", { class: "grid cols3", style: "margin-top:10px" });
    host.append(readout, h("p", { class: "note" }, "Night shading uses a simple solar-position formula (accurate to about a degree); it is a visual aid, not the DE421 ephemeris."));

    // visibility raster (computed once)
    const rc = document.createElement("canvas"); rc.width = 720; rc.height = 360;
    const rctx = rc.getContext("2d"), img = rctx.createImageData(720, 360), [ar, ag, ab] = hex(P.css("--accent"));
    const lam = P.stations.map((s) => footprintDeg(s.mask_deg, meanH));
    const byBearing = P.stations.map((s) => Array.from({ length: 360 }, (_, az) => footprintDeg(maskToward(s, az), meanH)));
    for (let j = 0; j < 360; j++) {
      const lat = 90 - (j + 0.5) / 2;
      for (let i = 0; i < 720; i++) {
        const lon = (i + 0.5) / 2 - 180;
        let inside = false;
        P.stations.forEach((s, k) => {
          const c = Math.sin(lat * rad) * Math.sin(s.lat_deg * rad) + Math.cos(lat * rad) * Math.cos(s.lat_deg * rad) * Math.cos((lon - s.lon_deg) * rad);
          const d = Math.acos(Math.min(1, Math.max(-1, c))) / rad;
          if (d < lam[k] && d < byBearing[k][Math.round(bearingTo(s, lat, lon)) % 360]) inside = true;
        });
        if (inside) { const o = (j * 720 + i) * 4; img.data[o] = ar; img.data[o + 1] = ag; img.data[o + 2] = ab; img.data[o + 3] = 55; }
      }
    }
    rctx.putImageData(img, 0, 0);
    P.stations.forEach((s, k) => readout.append(h("div", { class: "card" }, h("h3", {}, s.id),
      h("div", { class: "note" }, `${s.lat_deg.toFixed(2)}°, ${s.lon_deg.toFixed(2)}° · mask ${s.mask_deg}° · turnaround ${s.turnaround_s} s`),
      h("div", {}, `Footprint radius ${lam[k].toFixed(1)}° (${(lam[k] * rad * RE).toFixed(0)} km)` + (Math.min(...byBearing[k]) < lam[k] - 0.05 ? `, down to ${Math.min(...byBearing[k]).toFixed(1)}° towards terrain` : ", not limited by terrain")), h("div", { class: "note", "data-vis": s.id }, ""))));

    const night = document.createElement("canvas"); night.width = 360; night.height = 180;
    const nctx = night.getContext("2d"), nimg = nctx.createImageData(360, 180);
    const theme = document.documentElement.dataset.theme, dark = theme ? theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches, nAlpha = dark ? 95 : 56;
    function subsolar(t) {
      const jd = t / 86400 + 2440587.5, n = jd - 2451545.0;
      const L = (280.46 + 0.9856474 * n) % 360, g = (357.528 + 0.9856003 * n) % 360 * rad;
      const lam_ = (L + 1.915 * Math.sin(g) + 0.02 * Math.sin(2 * g)) * rad, eps = (23.439 - 4e-7 * n) * rad;
      const dec = Math.asin(Math.sin(eps) * Math.sin(lam_)), ra = Math.atan2(Math.cos(eps) * Math.sin(lam_), Math.cos(lam_));
      const gmst = (280.46061837 + 360.98564736629 * (jd - 2451545.0)) % 360;
      let lon = (ra / rad - gmst) % 360; if (lon > 180) lon -= 360; if (lon < -180) lon += 360;
      return { lat: dec / rad, lon };
    }
    function position(sat, t) {
      const e = b.ephemeris[sat], f = Math.min((t - P.T0) / step, e.length - 1.001), i = Math.max(0, Math.floor(f)), u = f - i;
      const a = e[i], c = e[i + 1]; let d = c[1] - a[1]; if (d > 180) d -= 360; if (d < -180) d += 360;
      let lon = a[1] + u * d; if (lon > 180) lon -= 360; if (lon < -180) lon += 360;
      return { lat: a[0] + u * (c[0] - a[0]), lon, h: a[2] };
    }
    const tracks = P.satIds.map((s) => b.ephemeris[s]);
    act.draw = (t) => {
      ctx.clearRect(0, 0, W, H);
      const sun = subsolar(t);
      for (let j = 0; j < 180; j++) for (let i = 0; i < 360; i++) {
        const lat = 90 - (j + 0.5), lon = i + 0.5 - 180;
        const c = Math.sin(lat * rad) * Math.sin(sun.lat * rad) + Math.cos(lat * rad) * Math.cos(sun.lat * rad) * Math.cos((lon - sun.lon) * rad);
        const o = (j * 360 + i) * 4; nimg.data[o] = 10; nimg.data[o + 1] = 20; nimg.data[o + 2] = 50; nimg.data[o + 3] = c < 0 ? nAlpha : 0;
      }
      nctx.putImageData(nimg, 0, 0); ctx.imageSmoothingEnabled = true; ctx.drawImage(night, 0, 0, W, H);
      ctx.drawImage(rc, 0, 0, W, H);
      ctx.strokeStyle = P.css("--line"); ctx.lineWidth = 1; ctx.beginPath();
      for (let lon = -180; lon <= 180; lon += 60) { ctx.moveTo(X(lon), 0); ctx.lineTo(X(lon), H); }
      for (let lat = -60; lat <= 60; lat += 30) { ctx.moveTo(0, Y(lat)); ctx.lineTo(W, Y(lat)); }
      ctx.stroke();
      ctx.strokeStyle = P.css("--coast"); ctx.lineWidth = 0.9;
      for (const f of P.data.coast.features) { ctx.beginPath(); let prev = null; for (const [lo, la] of f.geometry.coordinates) { if (prev === null || Math.abs(lo - prev) > 180) ctx.moveTo(X(lo), Y(la)); else ctx.lineTo(X(lo), Y(la)); prev = lo; } ctx.stroke(); }
      ctx.strokeStyle = P.css("--track"); ctx.lineWidth = 0.8;
      for (const e of tracks) { ctx.beginPath(); for (let i = 0; i < e.length; i++) { const jump = i > 0 && Math.abs(e[i][1] - e[i - 1][1]) > 180; if (i === 0 || jump) ctx.moveTo(X(e[i][1]), Y(e[i][0])); else ctx.lineTo(X(e[i][1]), Y(e[i][0])); } ctx.stroke(); }
      const visible = Object.fromEntries(P.stations.map((s) => [s.id, []]));
      P.satIds.forEach((id, k) => {
        const p = position(id, t); ctx.fillStyle = P.css(`--sat${k}`);
        ctx.beginPath(); ctx.arc(X(p.lon), Y(p.lat), 5, 0, 2 * Math.PI); ctx.fill(); ctx.strokeStyle = P.css("--panel"); ctx.lineWidth = 1.5; ctx.stroke();
        P.stations.forEach((s, q) => {
          const c = Math.sin(p.lat * rad) * Math.sin(s.lat_deg * rad) + Math.cos(p.lat * rad) * Math.cos(s.lat_deg * rad) * Math.cos((p.lon - s.lon_deg) * rad);
          if (Math.acos(Math.min(1, Math.max(-1, c))) / rad < footprintDeg(maskToward(s, bearingTo(s, p.lat, p.lon)), p.h)) visible[s.id].push(P.satName[id]);
        });
      });
      ctx.font = "600 12px system-ui, sans-serif"; ctx.textBaseline = "middle";
      for (const s of P.stations) {
        ctx.fillStyle = P.css("--ink"); ctx.beginPath(); ctx.rect(X(s.lon_deg) - 4, Y(s.lat_deg) - 4, 8, 8); ctx.fill();
        ctx.fillText(s.id, X(s.lon_deg) + 8, Y(s.lat_deg) - 9);
      }
      readout.querySelectorAll("[data-vis]").forEach((el) => { const v = visible[el.dataset.vis]; el.textContent = v.length ? "In view now: " + v.join(", ") : "No satellite in view now"; });
    };
    host.append(h("div", { class: "legend" }, P.satIds.map((id, k) => h("span", {}, h("i", { style: `background:var(--sat${k})` }), `${P.satName[id]} (${id.slice(1)})`)),
      h("span", {}, h("i", { style: "background:var(--accent);opacity:.35" }), "visible above mask"), h("span", {}, "■ station")));
  }

  // ================================================================================================
  // 3. Passes
  // ================================================================================================
  let passesView = new URLSearchParams(location.search).get("passes") === "elev" ? "elev" : "sky";   // ?passes=elev#3
  let skyTerrain = new URLSearchParams(location.search).get("terrain") !== "0";                        // ?terrain=0#3 compares with the flat mask
  function passesScene(host, act) {
    host.append(...head("Passes: where contacts can exist",
      "Pass times are the Python/skyfield passes above each station's terrain-aware mask, the higher of the flat mask and the terrain horizon (AOS rounds up and LOS down to whole seconds). The sky plot shows where in the sky each pass runs; the elevation view shows when and how high."));
    const body = h("div");
    const show = (v) => { passesView = v; act.draw = null; body.replaceChildren(); (v === "sky" ? skyView : elevationView)(body, act); if (act.draw) act.draw(P.T0 + P.t); };
    host.append(h("div", { class: "controls" }, h("span", {}, "View"), seg([["sky", "Polar sky plot"], ["elev", "Elevation against time"]], passesView, show),
      h("span", {}, "Terrain horizon (CR-02)"), seg([["0", "off"], ["1", "on"]], skyTerrain ? "1" : "0", (v) => { skyTerrain = v === "1"; show(passesView); })), body);
    show(passesView);
  }

  function skyView(host, act) {
    const R = 140, C = 170, W = 340, H = 346, step = 10;
    const tracks = tracksFor("real"), wrap = h("div", { class: "grid cols3" }), markers = [];
    // The scheduler's passes (Python) include the terrain horizon. With it switched off here, flat-mask passes are
    // computed in the browser, for comparison only.
    const flatPasses = skyTerrain ? null : BrowserPasses.computePasses({ tracks, start: P.T0, stations: B().meta.stations, maskOverride: null, horizons: null, cache: WI.elev, trackTag: "real" })
      .map((p) => ({ sat_id: p.sat_id, station_id: p.station_id, a: p.aos, l: p.los, max_el_deg: p.max_el_deg }));
    const passList = flatPasses || P.pass;
    const expect = { POGO: [11, 14], BOSS: [2, 4], HULA: [2, 4] };
    const xy = (az, el) => { const r = R * (90 - Math.max(el, 0)) / 90, a = az * Math.PI / 180; return [C + r * Math.sin(a), C + 4 - r * Math.cos(a)]; };
    for (const s of P.stations) {
      const svg = sv("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `Sky plot of the passes over ${s.id}` });
      for (const el of [0, 30, 60]) svg.append(sv("circle", { cx: C, cy: C + 4, r: R * (90 - el) / 90, fill: "none", stroke: el === 0 ? "var(--muted)" : "var(--line)", "stroke-width": el === 0 ? 1.5 : 1 }));
      svg.append(sv("circle", { cx: C, cy: C + 4, r: R * (90 - s.mask_deg) / 90, fill: "none", stroke: "var(--bad)", "stroke-dasharray": "4 3" }));
      for (const az of [0, 90, 180, 270]) { const [x1, y1] = xy(az, 90), [x2, y2] = xy(az, 0); svg.append(sv("line", { x1, y1, x2, y2, stroke: "var(--line)" })); }
      [["N", 0], ["E", 90], ["S", 180], ["W", 270]].forEach(([t, az]) => { const [x, y] = xy(az, -9); svg.append(sv("text", { x, y: y + 4, "text-anchor": "middle", "font-size": 12, "font-weight": 600 }, t)); });
      for (const el of [30, 60]) svg.append(sv("text", { x: C + 3, y: C + 4 - R * (90 - el) / 90 - 2, "font-size": 9, class: "muted" }, el + "°"));
      const frame = BrowserPasses.stationFrame({ lat_deg: s.lat_deg, lon_deg: s.lon_deg, alt_m: s.alt_m });
      const ps = passList.filter((p) => p.station_id === s.id);
      let terrainNote = null;
      if (skyTerrain) {                                           // the terrain silhouette: the ring between the horizon and the terrain curve
        const prof = P.profiles[s.id], curve = prof.map((hd, i) => xy(i * 360 / prof.length, Math.max(hd, 0)).map((v) => v.toFixed(1)).join(","));
        const ring = `M${C - R},${C + 4} A${R},${R} 0 1 0 ${C + R},${C + 4} A${R},${R} 0 1 0 ${C - R},${C + 4} Z`;
        svg.append(sv("path", { d: `${ring} M${curve.join(" L")} Z`, "fill-rule": "evenodd", fill: "var(--muted)", opacity: 0.45 }, sv("title", {}, `${s.id} terrain horizon`)));
        const hmax = Math.max(...prof), azMax = prof.indexOf(hmax) * 360 / prof.length, flatHit = prof.filter((v) => v > s.mask_deg).length / prof.length;
        terrainNote = `Terrain up to ${hmax.toFixed(1)}° at azimuth ${azMax.toFixed(0)}°; above the ${s.mask_deg}° mask at ${(flatHit * 100).toFixed(0)} % of azimuths.`;
      }
      for (const p of ps) {
        const path = BrowserPasses.skyPath(tracks[p.sat_id], s, p.a - P.T0, p.l - P.T0, step);
        svg.append(sv("polyline", { points: path.map(([, az, el]) => xy(az, el).map((v) => v.toFixed(1)).join(",")).join(" "), fill: "none", stroke: P.satColor(p.sat_id), "stroke-width": 1.6, opacity: 0.6, "stroke-linejoin": "round" },
          sv("title", {}, `${P.satName[p.sat_id]} ${P.hms(p.a)}–${P.hms(p.l)}, max elevation ${p.max_el_deg}°`)));
      }
      const layer = sv("g"); svg.append(layer);
      const readout = h("div", { class: "note" }, "");
      markers.push({ s, frame, layer, readout });
      const perSat = ps.length / P.satIds.length, [lo, hi] = expect[s.id] || [0, 0], ok = perSat >= lo && perSat <= hi;
      const scheduled = P.pass.filter((p) => p.station_id === s.id).length;
      wrap.append(h("div", { class: "card" }, h("h3", {}, s.id), svg, h("div", {}, `${ps.length} passes · ${perSat.toFixed(1)} per satellite per day` + (skyTerrain ? "" : ` · flat mask, for comparison (${scheduled} with terrain)`)),
        h("div", { class: "note " + (ok ? "ok" : "warn") }, `Expected ${lo}–${hi}: ${ok ? "within range" : "outside range"} · mask ${s.mask_deg}° (dashed)`), terrainNote ? h("div", { class: "note" }, terrainNote) : null, readout));
    }
    host.append(wrap, h("div", { class: "legend" }, P.satIds.map((id, k) => h("span", {}, h("i", { style: `background:var(--sat${k})` }), P.satName[id]))));
    host.append(h("p", { class: "note" }, "North is up and azimuth runs clockwise (east to the right); the outer ring is the horizon and the centre is straight overhead. Arcs are drawn from the stored 30 s SGP4 positions, interpolated in the browser, between each pass's AOS and LOS; against skyfield they differ by under 0.02° in azimuth and 0.01° in elevation. Press play to watch the satellites cross." + (skyTerrain ? " Grey is the terrain horizon from public elevation data (20 km radius, around the published station coordinates, so illustrative). With the notional 5°, 10° and 10° flat masks the terrain only matters at POGO; lower the mask in scene 11 to see it everywhere." : " Flat-mask passes are computed in the browser for comparison; the scheduler uses the terrain-aware passes.")));
    act.draw = (t) => {
      const sec = Math.round(t - P.T0);
      for (const m of markers) {
        const here = [];
        m.layer.replaceChildren();
        P.satIds.forEach((id) => {
          const sk = BrowserPasses.skyAt(tracks[id], m.frame, Math.max(0, Math.min(P.HORIZON, sec)));
          if (sk.el < 0) return;
          const [x, y] = xy(sk.az, sk.el), inView = sk.el >= (skyTerrain ? maskToward(m.s, sk.az) : m.s.mask_deg);
          m.layer.append(sv("circle", { cx: x, cy: y, r: inView ? 6 : 4, fill: inView ? P.satColor(id) : "none", stroke: P.satColor(id), "stroke-width": 2 }, sv("title", {}, `${P.satName[id]} az ${sk.az.toFixed(0)}°, el ${sk.el.toFixed(1)}°`)));
          if (inView) here.push(`${P.satName[id]} (az ${sk.az.toFixed(0)}°, el ${sk.el.toFixed(0)}°)`);
        });
        m.readout.textContent = here.length ? "Above the mask now: " + here.join(", ") : "No satellite above the mask now";
      }
    };
  }

  function elevationView(host) {
    const expect = { POGO: [11, 14], BOSS: [2, 4], HULA: [2, 4] }, W = 360, H = 230, L = 34, Bm = 24;
    const wrap = h("div", { class: "grid cols3" });
    for (const s of P.stations) {
      const ps = P.pass.filter((p) => p.station_id === s.id), perSat = ps.length / P.satIds.length, [lo, hi] = expect[s.id] || [0, 0];
      const x = (t) => L + ((t - P.T0) / P.HORIZON) * (W - L - 8), y = (e) => H - Bm - (e / 90) * (H - Bm - 8);
      const svg = sv("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${s.id} passes` });
      for (const e of [0, 30, 60, 90]) { svg.append(sv("line", { x1: L, x2: W - 8, y1: y(e), y2: y(e), stroke: "var(--line)" }), sv("text", { x: L - 4, y: y(e) + 4, "text-anchor": "end", "font-size": 10, class: "muted" }, e + "°")); }
      for (let hr = 0; hr <= 24; hr += 6) svg.append(sv("text", { x: x(P.T0 + hr * 3600), y: H - 8, "text-anchor": "middle", "font-size": 10, class: "muted" }, String(hr).padStart(2, "0")));
      svg.append(sv("line", { x1: L, x2: W - 8, y1: y(s.mask_deg), y2: y(s.mask_deg), stroke: "var(--bad)", "stroke-dasharray": "4 3" }),
        sv("text", { x: W - 10, y: y(s.mask_deg) - 3, "text-anchor": "end", "font-size": 10, fill: "var(--bad)" }, `flat mask ${s.mask_deg}°`));
      for (const p of ps) svg.append(sv("circle", { cx: x(p.t), cy: y(p.max_el_deg), r: 3.6, fill: P.satColor(p.sat_id), opacity: 0.85 }, sv("title", {}, `${P.satName[p.sat_id]} ${P.hms(p.a)}–${P.hms(p.l)} max ${p.max_el_deg}°`)));
      const inRange = perSat >= lo && perSat <= hi;
      wrap.append(h("div", { class: "card" }, h("h3", {}, s.id), svg,
        h("div", {}, `${ps.length} passes · ${perSat.toFixed(1)} per satellite per day`),
        h("div", { class: "note " + (inRange ? "ok" : "warn") }, `Expected ${lo}–${hi} per satellite per day: ${inRange ? "within range" : "outside range"}`)));
    }
    host.append(wrap, h("div", { class: "legend" }, P.satIds.map((id, k) => h("span", {}, h("i", { style: `background:var(--sat${k})` }), P.satName[id]))));
    host.append(h("p", { class: "note" }, "POGO at 76.5° N sees the polar orbiters on most orbits, so it is the high-capacity site; BOSS and HULA are scarce and contested."));
  }

  // ================================================================================================
  // 4. Contention (Gantt)
  // ================================================================================================
  function contentionScene(host, act) {
    const b = B(), windows = [["all", "24 h"], ["0", "00–06"], ["1", "06–12"], ["2", "12–18"], ["3", "18–24"]];
    host.append(...head("Contention: one antenna per station",
      "One row per antenna. Faint bars are passes, solid bars are the S1 plan's contacts, hatching is turnaround. Where two passes overlap at one station (red), only one can be served."));
    const holder = h("div", { class: "card" });
    let win = "all", svg = null;
    const render = () => {
      const w0 = P.T0 + (win === "all" ? 0 : Number(win) * 6 * 3600), w1 = win === "all" ? P.T0 + P.HORIZON : w0 + 6 * 3600;
      svg = P.gantt({ w0, w1, passes: b.passes, contacts: b.contacts.S1 });
      holder.replaceChildren(svg); svg.setHead(P.T0 + P.t);
    };
    act.draw = (t) => svg && svg.setHead(t);
    host.append(h("div", { class: "controls" }, h("span", {}, "Window"), seg(windows, win, (v) => { win = v; render(); })), holder, P.gLegend());
    const m = b.metrics.S1;
    host.append(h("div", { class: "grid cols3", style: "margin-top:12px" },
      P.stations.map((s) => stat(P.pct(m.utilization_pct[s.id]), `${s.id} utilization (${b.contacts.S1.filter((c) => c.station === s.id).length} contacts, ${b.passes.filter((p) => p.station_id === s.id).length} passes)`))));
    render();
  }

  // ================================================================================================
  // 5. Algorithm step-through
  // ================================================================================================
  function algorithmScene(host, act) {
    let scen = "S1", step = 0, timer = null;
    host.append(...head("Algorithm step-through: the decision log, one event at a time",
      "Both algorithms see the same passes and requests. Earliest-start orders by window start and never preempts; priority-weighted orders by priority and may displace strictly lower-priority contacts."));
    const slider = h("input", { type: "range", min: 0, max: 0, value: 0, step: 1, "aria-label": "Log step", style: "flex:1;min-width:220px", oninput: (e) => { step = Number(e.target.value); update(); }, onchange: (e) => e.target.blur() });
    const label = h("output", {}), playBtn = h("button", { type: "button", class: "btn", onclick: () => { if (timer) stop(); else { if (step >= maxStep()) step = 0; timer = setInterval(() => { step++; if (step >= maxStep()) stop(); update(); }, 90); playBtn.textContent = "⏸"; } } }, "▶");
    const stop = () => { clearInterval(timer); timer = null; playBtn.textContent = "▶"; };
    act.destroy = stop;
    const logs = () => ({ earliest_start: detail("earliest_start", scen).decision_log, priority_weighted: detail("priority_weighted", scen).decision_log });
    const maxStep = () => Math.max(logs().earliest_start.length, logs().priority_weighted.length);
    const panels = {};
    const cols = h("div", { class: "grid cols2" });
    for (const alg of ["earliest_start", "priority_weighted"]) {
      const counts = h("div", { class: "note" }), cur = h("div", { style: "min-height:3.2em" }), list = h("div", { class: "log" });
      panels[alg] = { counts, cur, list };
      cols.append(h("div", { class: "card" }, h("h3", {}, ALGS[alg]), counts, cur, list));
    }
    const evText = (e) => `#${e.seq} ${e.event} ${e.req_id}` + (e.station_id ? ` ${e.station_id} ${P.hhmm(e.s)}–${P.hhmm(e.e)}` : "") + (e.reason ? ` [${e.reason}]` : "");
    function update() {
      slider.max = maxStep(); slider.value = step; label.textContent = `step ${step} of ${maxStep()}`;
      for (const alg of Object.keys(panels)) {
        const log = logs()[alg], seen = log.slice(0, step), p = panels[alg], c = {};
        seen.forEach((e) => { c[e.event] = (c[e.event] || 0) + 1; });
        p.counts.textContent = ["placed", "re-placed", "rejected", "preempted"].map((k) => `${k} ${c[k] || 0}`).join(" · ");
        const e = seen[seen.length - 1];
        p.cur.replaceChildren(...(e ? (() => { const r = P.reqById[scen === "S3" ? "S3" : "S1"][e.req_id]; return [
          h("span", { class: "badge ev-" + e.event }, e.event), " ", h("b", {}, e.req_id), e.station_id ? ` at ${e.station_id} ${P.hhmm(e.s)}–${P.hhmm(e.e)}Z` : "", e.reason ? " — " + e.reason : "",
          r ? h("div", { class: "note" }, `priority ${r.priority} · needs ${r.min_duration_s} s · window ${P.hhmm(r.ws)}–${P.hhmm(r.we)}Z · ${P.satName[r.sat_id]}`) : null]; })() : [h("span", { class: "note" }, "Before the first event")]));
        p.list.replaceChildren(...seen.slice(-9).reverse().map((x, i) => h("div", { class: i === 0 ? "cur" : "" }, evText(x))));
      }
    }
    host.append(h("div", { class: "controls" },
      sel("Scenario", [["S1", "S1 routine plan"], ["S2", "S2 outage replan"], ["S3", "S3 anomaly insert"]], scen, (v) => { stop(); scen = v; step = v === "S1" ? 0 : detail("priority_weighted", "S1").decision_log.length; update(); }),
      playBtn, h("button", { type: "button", class: "btn", onclick: () => { stop(); step = Math.max(0, step - 1); update(); } }, "◀ step"),
      h("button", { type: "button", class: "btn", onclick: () => { stop(); step = Math.min(maxStep(), step + 1); update(); } }, "step ▶"), slider, label), cols);
    host.append(h("p", { class: "note" }, "For S2 and S3 the log continues the S1 log, so the replay starts at the first event of the new scenario. Events shown are a prefix of the stored decision log; the final state of each is in the metrics scene."));
    update();
  }

  // ================================================================================================
  // 6. S2 outage
  // ================================================================================================
  function outageScene(host, act) {
    const sc = B().meta.scenarios.S2, fs = sc.outage_station, t0 = P.iso(sc.outage_t0);
    let alg = "priority_weighted", svgEl = null;
    host.append(...head(`S2 — station outage: ${fs} unavailable from ${P.hhmm(t0)}Z`,
      "Contacts that started before t₀ are frozen. A contact in progress on the failed station is aborted and its request returns to the queue. The scheduler replans the rest without the station."));
    const body = h("div"), holder = h("div", { class: "card" });
    function render() {
      const s1 = detail(alg, "S1"), s2 = detail(alg, "S2"), m1 = Object.fromEntries(s1.contacts.map((c) => [c.request_id, c])), m2 = Object.fromEntries(s2.contacts.map((c) => [c.request_id, c]));
      const old = s1.contacts.filter((c) => c.s >= t0), affected = s1.contacts.filter((c) => c.station === fs && c.e > t0);
      const aborted = s1.contacts.filter((c) => c.station === fs && c.s < t0 && c.e > t0);
      const changeable = old.concat(aborted);     // same set as report.outage_summary: after t0, plus an aborted in-progress contact
      const moved = changeable.filter((c) => m2[c.request_id] && (m2[c.request_id].station !== c.station || m2[c.request_id].s !== c.s));
      const lost = changeable.filter((c) => !m2[c.request_id]);
      const movedSet = new Set(moved.map((c) => c.request_id)), lostSet = new Set(lost.map((c) => c.request_id));
      const ghost = s1.contacts.filter((c) => movedSet.has(c.request_id) || lostSet.has(c.request_id) || aborted.includes(c));
      svgEl = P.gantt({ w0: P.T0, w1: P.T0 + P.HORIZON, contacts: s2.contacts, ghost, mark: (c, g) => (!g && movedSet.has(c.request_id) ? { stroke: "var(--ink)" } : null),
        extra: (svg, x, y0, sid) => { if (sid === fs) svg.append(sv("rect", { x: x(t0), y: y0 + 2, width: x(P.T0 + P.HORIZON) - x(t0), height: 58, fill: "url(#hatch)", opacity: 0.25 }, sv("title", {}, `${fs} unavailable`))); if (sid === P.stations[0].id) svg.append(sv("line", { x1: x(t0), x2: x(t0), y1: 18, y2: 205, stroke: "var(--bad)", "stroke-width": 2 }), sv("text", { x: x(t0) + 4, y: 20, "font-size": 11, fill: "var(--bad)" }, "t₀")); } });
      holder.replaceChildren(svgEl, h("div", { class: "legend" }, h("span", {}, h("i", { style: "background:var(--sat2)" }), "S2 contact (colour = satellite)"), h("span", {}, h("i", { style: "border:2px solid var(--ink)" }), "moved to a new slot"), h("span", {}, h("i", { style: "border:1px dashed var(--muted)" }), "earlier (S1) position of a moved, lost or aborted contact"), h("span", {}, "hatched band: station unavailable")));
      const rt = P.data.timing.S2_replan_s, unfulfilled = s2.unfulfilled.reduce((a, u) => { a[u.reason] = (a[u.reason] || 0) + 1; return a; }, {});
      const pw = B().metrics.S2.outage, check = alg === "priority_weighted" ? (pw.moved === moved.length && pw.lost === lost.length && pw.affected_by_outage === affected.length) : null;
      body.replaceChildren(h("div", { class: "grid cols3" },
        stat(String(old.length), "contacts after t₀ in the original plan"), stat(String(affected.length), `affected: on ${fs} and ending after t₀ (${aborted.length} in progress)`, "warn"),
        stat(String(moved.length), "moved to another slot or station"), stat(String(lost.length), "lost: request not placed again", lost.length ? "bad" : ""),
        stat(`${(rt * 1000).toFixed(1)} ms`, `replan time against the 10 s limit (SCH-006), ${(rt / 10 * 100).toFixed(3)} % of it`, "ok"),
        stat(`${s2.contacts.length}/${B().requests.S2.length}`, "requests fulfilled after the replan")),
        h("p", { class: "note", style: "margin-top:8px" }, "Unfulfilled after replan: " + Object.entries(unfulfilled).map(([k, v]) => `${k} ${v}`).join(", ") + ". " + (check === null ? "" : check ? "Counts match the Python outage summary in bundle.json." : "WARNING: counts differ from the Python outage summary.")),
        h("p", { class: "note" }, "Replan time was measured once on the machine that produced the data (out/timing.json) and is not part of the deterministic bundle. The outage station and t₀ are fixed to the verified scenario; other values need the what-if mode."));
      void m1;
    }
    act.draw = (t) => svgEl && svgEl.setHead(t);
    host.append(h("div", { class: "controls" }, h("span", {}, "Algorithm"), seg(Object.entries(SHORT).map(([k, v]) => [k, v]), alg, (v) => { alg = v; render(); act.draw(P.T0 + P.t); })), holder, body);
    render(); act.draw(P.T0 + P.t);
  }

  // ================================================================================================
  // 7. S3 anomaly
  // ================================================================================================
  function anomalyScene(host, act) {
    const sc = B().meta.scenarios.S3, ta = P.iso(sc.anomaly_t), aid = sc.req_id;
    let alg = "priority_weighted", svgEl = null;
    host.append(...head(`S3 — priority-1 anomaly contact inserted at ${P.hhmm(ta)}Z`,
      `Request ${aid} arrives when the plan exists: priority 1, ${sc.min_duration_s} s, window ${P.hhmm(ta)}–${P.hhmm(P.iso(sc.window_end))}Z. Contacts that started before it stay frozen. If no slot is free it may preempt a strictly lower-priority contact, which then tries another pass.`));
    const holder = h("div", { class: "card" }), body = h("div", { class: "grid cols2", style: "margin-top:12px" });
    function render() {
      const s1 = detail(alg, "S1"), s3 = detail(alg, "S3"), n1 = s1.decision_log.length;
      const m1 = Object.fromEntries(s1.contacts.map((c) => [c.request_id, c])), m3 = Object.fromEntries(s3.contacts.map((c) => [c.request_id, c]));
      const changed = [...new Set([...Object.keys(m1), ...Object.keys(m3)])].filter((r) => { const a = m1[r], c = m3[r]; return !a || !c || a.station !== c.station || a.s !== c.s; }).sort();
      const chain = s3.decision_log.slice(n1), why = Object.fromEntries(s3.unfulfilled.map((u) => [u.req_id, u.reason]));
      const sat = P.satIds[sc.sat_index], w0 = ta - 1800, w1 = ta + 3.5 * 3600, set = new Set(changed);
      svgEl = P.gantt({ w0, w1, passes: B().passes.filter((p) => p.sat_id === sat), contacts: s3.contacts, ghost: s1.contacts.filter((c) => set.has(c.request_id)),
        mark: (c, g) => (!g && c.request_id === aid ? { stroke: "var(--ink)" } : !g && set.has(c.request_id) ? { stroke: "var(--warn)" } : null),
        extra: (svg, x, y0, sid) => { if (sid === P.stations[0].id) svg.append(sv("line", { x1: x(ta), x2: x(ta), y1: 18, y2: 205, stroke: "var(--bad)", "stroke-width": 2 }), sv("text", { x: x(ta) + 4, y: 20, "font-size": 11, fill: "var(--bad)" }, "t_a")); } });
      holder.replaceChildren(svgEl, h("div", { class: "legend" }, h("span", {}, `faint bars: passes of ${P.satName[sat]}`), h("span", {}, h("i", { style: "border:2px solid var(--ink)" }), aid), h("span", {}, h("i", { style: "border:2px solid var(--warn)" }), "contact that changed"), h("span", {}, h("i", { style: "border:1px dashed var(--muted)" }), "earlier position")));
      body.replaceChildren(
        h("div", { class: "card" }, h("h3", {}, "Decision chain"),
          h("div", { class: "log" }, chain.map((e) => h("div", {}, h("span", { class: "badge ev-" + e.event }, e.event), " " + e.req_id + (e.station_id ? ` ${e.station_id} ${P.hhmm(e.s)}–${P.hhmm(e.e)}Z` : "") + (e.reason ? ` [${e.reason}]` : "")))),
          h("p", { class: "note", style: "margin-top:8px" }, m3[aid] ? `${aid} was placed at ${m3[aid].station}, ${P.hms(m3[aid].s)}–${P.hms(m3[aid].e)}.` : `${aid} was rejected: ${why[aid]}.`)),
        h("div", { class: "card" }, h("h3", {}, "Contacts that changed"),
          h("table", {}, h("tr", {}, h("th", {}, "Request"), h("th", {}, "Before (S1)"), h("th", {}, "After (S3)")),
            changed.map((r) => h("tr", {}, h("td", {}, r), h("td", {}, m1[r] ? `${m1[r].station} ${P.hhmm(m1[r].s)}Z` : "not in plan"), h("td", {}, m3[r] ? `${m3[r].station} ${P.hhmm(m3[r].s)}Z` : `unfulfilled [${why[r]}]`))))));
    }
    act.draw = (t) => svgEl && svgEl.setHead(t);
    host.append(h("div", { class: "controls" }, h("span", {}, "Algorithm"), seg(Object.entries(SHORT), alg, (v) => { alg = v; render(); act.draw(P.T0 + P.t); })), holder, body);
    render(); act.draw(P.T0 + P.t);
  }

  // ================================================================================================
  // 8. Metrics
  // ================================================================================================
  function metricsFor(alg, scen) {
    const d = detail(alg, scen), reqs = B().requests[scen], pri = Object.fromEntries(reqs.map((r) => [r.req_id, r.priority]));
    const placed = new Set(d.contacts.map((c) => c.request_id)), p1 = reqs.filter((r) => r.priority === 1);
    const util = Object.fromEntries(P.stations.map((s) => [s.id, d.contacts.filter((c) => c.station === s.id).reduce((a, c) => a + (c.e - c.s), 0) / P.HORIZON * 100]));
    void pri;
    return { total: reqs.length, fulfilled: placed.size, all: placed.size / reqs.length * 100, p1: p1.filter((r) => placed.has(r.req_id)).length / p1.length * 100, p1n: p1.filter((r) => placed.has(r.req_id)).length, p1t: p1.length,
      util, pre: d.decision_log.filter((e) => e.event === "preempted" && (e.reason || "").startsWith("PREEMPTED_BY")).length };
  }
  function barChart(groups, o) {
    const W = o.width || 520, H = 230, L = 36, Bm = 34, max = o.max, y = (v) => H - Bm - (v / max) * (H - Bm - 14), gw = (W - L - 8) / groups.length;
    const svg = sv("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": o.title });
    for (let v = 0; v <= max; v += o.tick) svg.append(sv("line", { x1: L, x2: W - 8, y1: y(v), y2: y(v), stroke: "var(--line)" }), sv("text", { x: L - 4, y: y(v) + 4, "text-anchor": "end", "font-size": 10, class: "muted" }, String(v)));
    groups.forEach((g, i) => {
      const bw = Math.min(34, (gw - 14) / g.bars.length), x0 = L + i * gw + (gw - bw * g.bars.length) / 2;
      g.bars.forEach((b, k) => { svg.append(sv("rect", { x: x0 + k * bw, y: y(b.v), width: bw - 3, height: Math.max(0, y(0) - y(b.v)), rx: 2, fill: b.color }, sv("title", {}, `${b.name}: ${b.v.toFixed(1)}`)), sv("text", { x: x0 + k * bw + (bw - 3) / 2, y: y(b.v) - 3, "text-anchor": "middle", "font-size": 10 }, b.v.toFixed(o.dec == null ? 1 : o.dec))); });
      svg.append(sv("text", { x: L + i * gw + gw / 2, y: H - 14, "text-anchor": "middle", "font-size": 11 }, g.label));
    });
    if (o.line) svg.append(sv("line", { x1: L, x2: W - 8, y1: y(o.line.v), y2: y(o.line.v), stroke: "var(--bad)", "stroke-dasharray": "5 3", "stroke-width": 1.5 }), sv("text", { x: W - 10, y: y(o.line.v) - 4, "text-anchor": "end", "font-size": 10, fill: "var(--bad)" }, o.line.label));
    return svg;
  }
  function metricsScene(host) {
    let alg = "priority_weighted";
    host.append(...head("Metrics: fulfilment, utilization and preemptions",
      "Computed in the browser from the stored contacts and decision log of the default configuration, and cross-checked against the metrics the Python scheduler wrote."));
    const body = h("div");
    function render() {
      const sc = ["S1", "S2", "S3"], m = Object.fromEntries(sc.map((s) => [s, metricsFor(alg, s)]));
      const py = B().metrics, ok = alg === "priority_weighted" && sc.every((s) => Math.abs(py[s].fulfilled_pct - m[s].all) < 0.06 && py[s].priority1_fulfilled === m[s].p1n && py[s].preemption_count === m[s].pre);
      const fulf = barChart(sc.map((s) => ({ label: s, bars: [{ v: m[s].all, color: "var(--accent)", name: "all requests" }, { v: m[s].p1, color: "var(--ok)", name: "priority 1" }] })), { max: 100, tick: 25, title: "Fulfilled percent" });
      const util = barChart(sc.map((s) => ({ label: s, bars: P.stations.map((st, i) => ({ v: m[s].util[st.id], color: `var(--sat${[0, 1, 2][i]})`, name: st.id })) })), { max: 80, tick: 20, line: { v: 70, label: "GAO 70 % reference" }, title: "Utilization per station", width: 520 });
      const pre = barChart(sc.map((s) => ({ label: s, bars: [{ v: m[s].pre, color: "var(--warn)", name: "preemptions" }] })), { max: Math.max(6, ...sc.map((s) => m[s].pre)), tick: 2, dec: 0, title: "Preemptions" });
      body.replaceChildren(h("div", { class: "grid cols3" },
        h("div", { class: "card" }, h("h3", {}, "Fulfilled %"), fulf, h("div", { class: "legend" }, h("span", {}, h("i", { style: "background:var(--accent)" }), "all requests"), h("span", {}, h("i", { style: "background:var(--ok)" }), "priority 1"))),
        h("div", { class: "card" }, h("h3", {}, "Utilization % per station"), util, h("div", { class: "legend" }, P.stations.map((st, i) => h("span", {}, h("i", { style: `background:var(--sat${i})` }), st.id)))),
        h("div", { class: "card" }, h("h3", {}, "Preemption count"), pre)),
        h("p", { class: "note", style: "margin-top:8px" }, `S1: ${m.S1.fulfilled}/${m.S1.total} fulfilled, priority 1: ${m.S1.p1n}/${m.S1.p1t}. S2: ${m.S2.fulfilled}/${m.S2.total}. S3: ${m.S3.fulfilled}/${m.S3.total}, priority 1: ${m.S3.p1n}/${m.S3.p1t}. ` + (alg === "priority_weighted" ? (ok ? "Cross-check: matches the Python metrics." : "WARNING: differs from the Python metrics.") : "The Python bundle stores the priority-weighted run only; the earliest-start numbers are recomputed from its stored plan.")),
        h("p", { class: "note" }, "Utilization is far below the 70 % GAO reference line: the notional load of 80 requests does not oversubscribe POGO. The reference line is a labelled benchmark, not a calibration target. In S2 the replan drops POGO's utilization because its contacts after t₀ are lost."));
    }
    host.append(h("div", { class: "controls" }, h("span", {}, "Algorithm"), seg(Object.entries(SHORT), alg, (v) => { alg = v; render(); })), body);
    render();
  }

  // ================================================================================================
  // 9. Sensitivity (the verified grid)
  // ================================================================================================
  function lineChart(o) {
    const W = 520, H = 250, L = 40, R = 14, Tm = 12, Bm = 38, n = o.xs.length;
    const x = (i) => L + (n === 1 ? 0.5 : i / (n - 1)) * (W - L - R), y = (v) => H - Bm - (v / 100) * (H - Bm - Tm);
    const svg = sv("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": o.title });
    for (let v = 0; v <= 100; v += 25) svg.append(sv("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "var(--line)" }), sv("text", { x: L - 4, y: y(v) + 4, "text-anchor": "end", "font-size": 10, class: "muted" }, v + "%"));
    o.xs.forEach((v, i) => svg.append(sv("text", { x: x(i), y: H - 20, "text-anchor": "middle", "font-size": 11 }, String(v))));
    svg.append(sv("text", { x: (L + W - R) / 2, y: H - 4, "text-anchor": "middle", "font-size": 11, class: "muted" }, o.xLabel));
    for (const s of o.series) {
      svg.append(sv("polyline", { points: s.pts.map((v, i) => `${x(i)},${y(v)}`).join(" "), fill: "none", stroke: s.color, "stroke-width": 2.2, "stroke-dasharray": s.dash || null }));
      s.pts.forEach((v, i) => svg.append(sv("circle", { cx: x(i), cy: y(v), r: 3.5, fill: s.color }, sv("title", {}, `${s.name}, ${o.xLabel} ${o.xs[i]}: ${v.toFixed(1)} %`))));
    }
    return svg;
  }
  function sensitivityScene(host) {
    const st = { set: "real", scen: "S1", turn: 120, mask: 10, terrain: G().terrain_mask }, ax = G().axes;
    host.append(...head("Sensitivity: how the result moves with the parameters",
      "All 144 grid points were run by the Python scheduler with the terrain-aware mask: flat mask {0, 5, 10, 15°} × turnaround {60, 120, 300 s} × algorithm × scenario × satellite set. The mask value is the flat part, applied to all three stations. The same grid with terrain off is available for comparison."));
    const body = h("div");
    const pt = (alg, mask, turn) => gridPoint(st.terrain, st.set, mask, turn, alg, st.scen);
    /** Where terrain changes the result for the chosen set and scenario, counted from the stored runs. */
    function terrainEffect() {
      const rows = ax.mask_deg.map((m) => {
        let n = 0, worst = 0;
        for (const turn of ax.turnaround_s) for (const alg of ax.algorithm) {
          const on = gridPoint(true, st.set, m, turn, alg, st.scen), off = gridPoint(false, st.set, m, turn, alg, st.scen), d = on.fulfilled - off.fulfilled;
          if (d !== 0 || on.priority1_fulfilled !== off.priority1_fulfilled) n++;
          if (Math.abs(d) > Math.abs(worst)) worst = d;
        }
        return n ? `${m}°: ${n} of 6 runs differ (largest change ${worst > 0 ? "+" : ""}${worst} fulfilled)` : `${m}°: no difference`;
      });
      return `Terrain against flat for the ${st.set} set, ${st.scen}, by flat mask. ${rows.join("; ")}.`;
    }
    function render() {
      const mk = (xs, get, label, title) => lineChart({ xs, xLabel: label, title, series: ["earliest_start", "priority_weighted"].flatMap((alg) => [
        { name: `${SHORT[alg]} all requests`, color: alg === "priority_weighted" ? "var(--accent)" : "var(--warn)", pts: xs.map((x) => get(alg, x).fulfilled_pct) },
        { name: `${SHORT[alg]} priority 1`, color: alg === "priority_weighted" ? "var(--accent)" : "var(--warn)", dash: "5 4", pts: xs.map((x) => get(alg, x).priority1_fulfilled_pct) }]) });
      const c1 = mk(ax.mask_deg, (a, x) => pt(a, x, st.turn), "elevation mask (°)", "Fulfilled vs mask");
      const c2 = mk(ax.turnaround_s, (a, x) => pt(a, st.mask, x), "turnaround (s)", "Fulfilled vs turnaround");
      const legend = h("div", { class: "legend" }, h("span", {}, h("i", { style: "background:var(--accent)" }), "PW"), h("span", {}, h("i", { style: "background:var(--warn)" }), "ES"), h("span", {}, "solid: all requests · dashed: priority 1"));
      const rows = ax.mask_deg.map((m) => h("tr", {}, h("td", {}, m + "°"), h("td", {}, String(pt("priority_weighted", m, st.turn).passes)), ["earliest_start", "priority_weighted"].map((a) => h("td", {}, `${pt(a, m, st.turn).fulfilled_pct} / ${pt(a, m, st.turn).priority1_fulfilled_pct}`))));
      body.replaceChildren(h("div", { class: "grid cols2" },
        h("div", { class: "card" }, h("h3", {}, `Mask sweep (turnaround ${st.turn} s)`), c1, legend),
        h("div", { class: "card" }, h("h3", {}, `Turnaround sweep (mask ${st.mask}°)`), c2, legend)),
        h("div", { class: "card", style: "margin-top:12px" }, h("h3", {}, `Mask sweep table, ${st.scen}, ${st.set} set, turnaround ${st.turn} s, terrain ${st.terrain ? "on" : "off"}`),
          h("table", {}, h("tr", {}, h("th", {}, "Mask"), h("th", {}, "Passes"), h("th", {}, "ES all % / P1 %"), h("th", {}, "PW all % / P1 %")), rows)),
        h("p", { class: "note", style: "margin-top:8px" }, terrainEffect()),
        h("p", { class: "note" }, "Request load, priority mix and station latitude/longitude are not in the verified grid; try them in the what-if scene. A higher mask means fewer and shorter passes, so fewer requests can be served."));
    }
    host.append(h("div", { class: "controls" },
      sel("Terrain horizon", [["on", "on (configured)"], ["off", "off (comparison)"]], st.terrain ? "on" : "off", (v) => { st.terrain = v === "on"; render(); }),
      sel("Satellite set", ax.satellite_set.map((v) => [v, v]), st.set, (v) => { st.set = v; render(); }),
      sel("Scenario", ax.scenario.map((v) => [v, v]), st.scen, (v) => { st.scen = v; render(); }),
      sel("Turnaround (mask sweep)", ax.turnaround_s.map((v) => [v, v + " s"]), st.turn, (v) => { st.turn = Number(v); render(); }),
      sel("Mask (turnaround sweep)", ax.mask_deg.map((v) => [v, v + "°"]), st.mask, (v) => { st.mask = Number(v); render(); })), body);
    render();
  }

  // ================================================================================================
  // 10. V&V
  // ================================================================================================
  function vvScene(host) {
    const rows = B().rvtm, linkTo = { "SCH-001": 2, "SCH-002": 2, "SCH-003": 3, "SCH-004": 3, "SCH-005": 6, "SCH-006": 5, "SCH-007": 7, "SCH-008": 7 };   // scene index (0-based); SCH-009/010 have no scene
    host.append(...head("V&V: the generated requirements verification matrix",
      "Each requirement's tests are named test_SCH_nnn_*; this table is generated from the pytest results (trace/rvtm.csv), not written by hand. Evidence files are in trace/evidence/."));
    if (!rows.length) { host.append(h("div", { class: "card warn" }, "bundle.json carries no RVTM rows. Run python run_all.py to generate trace/rvtm.csv and rebuild the bundle.")); return; }
    const ids = [...new Set(rows.map((r) => r["Req ID"]))].sort();
    const total = rows.length, pass = rows.filter((r) => r.result === "PASS").length;
    host.append(h("div", { class: "grid cols3", style: "margin-bottom:12px" }, stat(`${pass}/${total}`, "tests passing", pass === total ? "ok" : "bad"), stat(String(ids.length), "requirements, each with at least one test")));
    host.append(h("div", { class: "card" }, h("table", {},
      h("tr", {}, ["Req", "Requirement", "Method", "Tests", "Result", "Evidence", "Scene"].map((c) => h("th", {}, c))),
      ids.map((id) => { const rs = rows.filter((r) => r["Req ID"] === id), p = rs.filter((r) => r.result === "PASS").length, ok = p === rs.length;
        return h("tr", {}, h("td", {}, h("b", {}, id)), h("td", {}, rs[0].text), h("td", {}, rs[0].method), h("td", {}, `${p}/${rs.length}`),
          h("td", {}, h("span", { class: "badge " + (ok ? "ok" : "bad") }, ok ? "PASS" : "NOT VERIFIED")), h("td", {}, h("code", {}, rs[0]["evidence path"] || "—")),
          h("td", {}, id in linkTo ? h("button", { type: "button", class: "btn", onclick: () => P.show(linkTo[id]) }, `scene ${linkTo[id] + 1}`) : "—")); }))));
    host.append(h("p", { class: "note" }, "SCH-009 (byte-identical plans) and SCH-010 (CSV columns) are file properties with no scene of their own; their evidence is in trace/evidence/. The scene button shows where each other requirement is visible."));
  }

  // ================================================================================================
  // 11. What-if (NOT VERIFIED): browser passes + the JavaScript scheduler port
  // ================================================================================================
  const WI = { state: null, tracks: {}, elev: new Map() };
  const fmtH = (s) => `${P.hhmm(P.T0 + s)}Z`;
  const csvText = (rows) => ["satellite,station,start,end,request_id", ...rows.map((c) => [c.satellite, c.station, c.start, c.end, c.request_id].join(","))].join("\n") + "\n";
  const satIdsFor = (set) => (set === "real" ? [...P.satIds] : P.data.ephGen.satellites.map((s) => s.sat_id).sort());

  function wiDefaults() {
    const sc = B().meta.scenarios;
    return { set: "real", algorithm: "priority_weighted", maskOn: false, mask: 10, taOn: false, ta: 180,
      outStation: sc.S2.outage_station, outT0: P.iso(sc.S2.outage_t0) - P.T0,
      anT: P.iso(sc.S3.anomaly_t) - P.T0, anSat: sc.S3.sat_index, anPrio: sc.S3.priority, anDur: sc.S3.min_duration_s,
      reqMode: "committed", n: 80, seed: 1, p1: 15, p2: 35, usePy: false, view: "S1", terrain: G().terrain_mask,
      stations: P.stations.map((s) => ({ id: s.id, lat: s.lat_deg, lon: s.lon_deg, alt: s.alt_m, mask: s.mask_deg, ta: s.turnaround_s })) };
  }
  /** Presets from the URL: ?wi=set:generated,maskOn:1,mask:5,taOn:1,ta:60,algorithm:earliest_start#11 (shareable links). */
  function wiApplyQuery(st) {
    const q = new URLSearchParams(location.search).get("wi");
    if (!q) return;
    for (const kv of q.split(",")) {
      const [k, v] = kv.split(":");
      if (!(k in st) || k === "stations" || v === undefined) continue;
      if (typeof st[k] === "number") { if (Number.isFinite(Number(v))) st[k] = Number(v); }
      else if (typeof st[k] === "boolean") st[k] = v === "1" || v === "true";
      else st[k] = v;
    }
  }
  function tracksFor(set) {
    if (!WI.tracks[set]) {
      const eph = set === "real" ? B().ephemeris : Object.fromEntries(P.data.ephGen.satellites.map((s) => [s.sat_id, s.tracks]));
      WI.tracks[set] = Object.fromEntries(Object.entries(eph).map(([id, s]) => [id, BrowserPasses.buildTrack(s, B().meta.ephemeris_step_s, P.HORIZON)]));
      const genIds = P.data.ephGen.satellites.map((s) => s.sat_id).sort();          // colour = position in sorted order, like the real set
      for (const s of P.data.ephGen.satellites) { if (!(s.sat_id in P.satIndex)) P.satIndex[s.sat_id] = genIds.indexOf(s.sat_id); P.satName[s.sat_id] = s.name; }
    }
    return WI.tracks[set];
  }
  function committedFor(set) {
    const real = [...P.satIds], ids = satIdsFor(set);
    return B().requests.S1.map((r) => ({ req_id: r.req_id, sat_id: ids[real.indexOf(r.sat_id)], priority: r.priority, min_duration_s: r.min_duration_s, window_start: r.ws, window_end: r.we }));
  }
  const unchanged = (st, d) => st.stations.every((s, i) => s.lat === d.stations[i].lat && s.lon === d.stations[i].lon && s.alt === d.stations[i].alt);

  function wiCompute(st) {
    const d = wiDefaults(), ids = satIdsFor(st.set), tracks = tracksFor(st.set);
    const stations = st.stations.map((s) => ({ id: s.id, lat_deg: s.lat, lon_deg: s.lon, alt_m: s.alt, mask_deg: s.mask, turnaround_s: s.ta }));
    const requests = st.reqMode === "committed" ? committedFor(st.set)
      : WhatIf.generateRequests({ n: st.n, seed: st.seed, p1: st.p1 / 100, p2: st.p2 / 100, satIds: ids, start: P.T0 });
    const canPy = st.set === "real" && st.terrain === B().meta.grid_point.terrain_mask && !st.maskOn && unchanged(st, d) && st.stations.every((s, i) => s.mask === d.stations[i].mask);
    const cfg = { algorithm: st.algorithm, horizons: st.terrain ? P.profiles : null, maskOverride: st.maskOn ? st.mask : null, turnaroundOverride: st.taOn ? st.ta : null, stations, requests,
      outage: { station: st.outStation, t0: P.T0 + st.outT0 },
      anomaly: { t: P.T0 + st.anT, sat_id: ids[st.anSat], priority: st.anPrio, min_duration_s: st.anDur, width_s: 7200 } };
    if (st.usePy && canPy) cfg.passes = B().passes.map((p) => ({ sat_id: p.sat_id, station_id: p.station_id, aos: p.a, tca: p.t, los: p.l, max_el_deg: p.max_el_deg }));
    const out = WhatIf.run(cfg, { tracks, start: P.T0, cache: WI.elev, tag: st.set });
    return Object.assign(out, { cfg, canPy, usedPy: !!cfg.passes });
  }

  /** What the verified Python run says for the same settings, or a reason there is none. */
  function wiVerified(st, out) {
    const d = wiDefaults(), ax = G().axes, scens = ["S1", "S2", "S3"];
    const same = (a, b) => a.fulfilled === b.fulfilled && a.p1 === b.p1 && a.pre === b.pre && P.stations.every((s) => a.util[s.id] === b.util[s.id]);
    const reasons = [];
    if (st.reqMode !== "committed") reasons.push("generated requests");
    if (!unchanged(st, d)) reasons.push("moved station");
    if (st.outStation !== d.outStation || st.outT0 !== d.outT0) reasons.push("outage station or time");
    if (st.anT !== d.anT || st.anSat !== d.anSat || st.anPrio !== d.anPrio || st.anDur !== d.anDur) reasons.push("anomaly request");
    if (!st.maskOn && !st.stations.every((s, i) => s.mask === d.stations[i].mask)) reasons.push("per-station mask edited");
    if (!st.taOn && !st.stations.every((s, i) => s.ta === d.stations[i].ta)) reasons.push("per-station turnaround edited");
    let source = null, get = null;
    const onOff = st.terrain ? "on" : "off";
    const stored = (mask, turn) => (sc) => { const p = gridPoint(st.terrain, st.set, mask, turn, st.algorithm, sc); return { fulfilled: p.fulfilled, p1: p.priority1_fulfilled, pre: p.preemption_count, util: p.utilization_pct }; };
    if (!st.maskOn && !st.taOn) {
      source = `the stored default run (${st.set} set, per-station masks and turnarounds, terrain ${onOff})`; get = stored(null, null);
    } else if (st.maskOn && st.taOn) {
      if (!ax.mask_deg.includes(st.mask) || !ax.turnaround_s.includes(st.ta)) reasons.push(`mask ${st.mask}° and turnaround ${st.ta} s are not both grid values`);
      else { source = `grid point (${st.set}, mask ${st.mask}°, turnaround ${st.ta} s, terrain ${onOff})`; get = stored(st.mask, st.ta); }
    } else reasons.push("the verified grid overrides mask and turnaround together");
    if (reasons.length || !get) return { reasons };
    const rows = scens.map((sc) => { const v = get(sc), m = out.metrics[sc], b = { fulfilled: m.fulfilled, p1: m.priority1_fulfilled, pre: m.preemption_count, util: m.utilization_pct }; return { sc, v, b, ok: same(v, b) }; });
    return { source, rows };
  }

  function whatIfScene(host, act) {
    if (!WI.state) { WI.state = wiDefaults(); wiApplyQuery(WI.state); }
    const st = WI.state;
    host.append(h("div", { class: "nv-banner" }, h("b", {}, "NOT VERIFIED. "),
      "Everything on this page is computed live in your browser: passes from the stored 30 s SGP4 positions, then the JavaScript scheduler. The Python scheduler and its stored results remain the system of record. Where a verified Python result exists for the same settings it is shown next to the browser result."));
    host.append(h("p", { class: "sub" }, "Change any setting; every result recomputes. Notional system · self-directed practice: flat mask, turnaround, antenna count and requests are notional; the terrain horizon comes from public elevation data."));
    const panel = h("div", { class: "card panel" }), results = h("div");
    host.append(h("div", { class: "wi" }, panel, results));

    let timer = null;
    const go = () => { clearTimeout(timer); timer = setTimeout(update, 80); };
    act.destroy = () => clearTimeout(timer);
    const range = (label, min, max, step, key, fmt, extra, onTouch) => {
      const out = h("output", {}, fmt(st[key])), inp = h("input", { type: "range", min, max, step, value: st[key], "aria-label": label, oninput: (e) => { st[key] = Number(e.target.value); out.textContent = fmt(st[key]); if (onTouch) onTouch(); go(); }, onchange: (e) => e.target.blur() });
      return h("div", { class: "row" }, h("label", {}, label), inp, out, extra);
    };
    const check = (label, key, onChange) => h("label", { class: "row", style: "gap:6px" }, h("input", { type: "checkbox", checked: st[key], onchange: (e) => { st[key] = e.target.checked; if (onChange) onChange(); go(); e.target.blur(); } }), label);

    const maskCheck = check("override every station's mask", "maskOn"), taCheck = check("override every station's turnaround", "taOn");
    const touch = (key, box) => () => { st[key] = true; box.querySelector("input").checked = true; };
    panel.append(
      h("h3", {}, "Scheduler"),
      h("div", { class: "row" }, h("label", {}, "Algorithm"), seg(Object.entries(SHORT), st.algorithm, (v) => { st.algorithm = v; go(); })),
      h("div", { class: "row" }, h("label", {}, "Satellite set"), seg([["real", "real (CelesTrak)"], ["generated", "generated"]], st.set, (v) => { st.set = v; go(); })),
      h("h3", {}, "Parameters"),
      range("Mask (all)", 0, 25, 1, "mask", (v) => `${v}°`, null, touch("maskOn", maskCheck)), maskCheck,
      range("Turnaround", 0, 600, 30, "ta", (v) => `${v} s`, null, touch("taOn", taCheck)), taCheck,
      check("terrain horizon (CR-02, on by default): max(flat, terrain)", "terrain"),
      h("h3", {}, "Stations (lat°, lon°, mask°, turnaround s)"),
      ...st.stations.map((s) => h("div", { class: "stn" }, h("b", {}, s.id), ...[["lat", -90, 90, 0.5], ["lon", -180, 180, 0.5], ["mask", 0, 45, 1], ["ta", 0, 900, 30]].map(([k, lo, hi, sp]) =>
        h("input", { type: "number", min: lo, max: hi, step: sp, value: s[k], "aria-label": `${s.id} ${k}`, onchange: (e) => { const v = Number(e.target.value); if (Number.isFinite(v)) s[k] = Math.max(lo, Math.min(hi, v)); e.target.value = s[k]; go(); } })))),
      h("h3", {}, "Requests"),
      h("div", { class: "row" }, h("label", {}, "Source"), seg([["committed", "committed 80"], ["generated", "generate"]], st.reqMode, (v) => { st.reqMode = v; go(); })),
      range("Count", 10, 200, 10, "n", (v) => String(v), null), range("Seed", 1, 99, 1, "seed", (v) => String(v), null),
      range("Priority 1", 0, 50, 5, "p1", (v) => `${v} %`, null), range("Priority 2", 0, 60, 5, "p2", (v) => `${v} %`, null),
      h("p", { class: "note" }, "Generated requests use a browser random generator, so seed 1 here is not the committed seed 20261123."),
      h("h3", {}, "S2 outage"),
      h("div", { class: "row" }, h("label", {}, "Station"), sel("", P.stations.map((s) => [s.id, s.id]), st.outStation, (v) => { st.outStation = v; go(); })),
      range("t₀", 0, 86400, 900, "outT0", fmtH, null),
      h("h3", {}, "S3 anomaly"),
      range("Arrives", 0, 82800, 900, "anT", fmtH, null),
      h("div", { class: "row" }, h("label", {}, "Satellite"), sel("", satIdsFor("real").map((s, i) => [i, `#${i + 1} ${P.satName[s]}`]), st.anSat, (v) => { st.anSat = Number(v); go(); }),
        sel("", [[1, "priority 1"], [2, "priority 2"], [3, "priority 3"]], st.anPrio, (v) => { st.anPrio = Number(v); go(); })),
      range("Duration", 120, 420, 60, "anDur", (v) => `${v} s`, null),
      h("h3", {}, "Passes"),
      check("use the stored Python passes (default real configuration only)", "usePy"),
      h("div", { class: "row" }, h("button", { type: "button", class: "btn", onclick: () => { WI.state = null; P.show(P.current); } }, "Reset all settings")));

    function update() {
      let out;
      try { out = wiCompute(st); } catch (e) { results.replaceChildren(h("div", { class: "card error" }, h("h3", {}, "The what-if run failed"), String(e && e.stack || e))); console.error(e); return; }
      const m = out.metrics[st.view], ver = wiVerified(st, out), res = out.results[st.view];
      const gc = res.contacts.map((c) => ({ satellite: c.sat_id, station: c.station_id, request_id: c.req_id, s: c.start, e: c.end }));
      const gp = out.passes.map((p) => ({ sat_id: p.sat_id, station_id: p.station_id, a: p.aos, l: p.los, max_el_deg: p.max_el_deg }));
      const gantt = P.gantt({ w0: P.T0, w1: P.T0 + P.HORIZON, passes: gp, contacts: gc, turnaround: Object.fromEntries(st.stations.map((s) => [s.id, st.taOn ? st.ta : s.ta])), stations: st.stations.map((s) => s.id),
        extra: (svg, x, y0, sid) => { if (st.view === "S2" && sid === st.outStation) svg.append(sv("rect", { x: x(P.T0 + st.outT0), y: y0 + 2, width: Math.max(0, x(P.T0 + P.HORIZON) - x(P.T0 + st.outT0)), height: 58, fill: "url(#hatch)", opacity: 0.25 })); } });
      const s1 = out.results.S1, s2 = out.results.S2, fs = st.outStation, t0 = P.T0 + st.outT0;
      let note = "";
      if (st.view === "S2") {
        const m2 = new Set(out.results.S2.contacts.map((c) => c.req_id)), old = s1.contacts.filter((c) => c.start >= t0), lost = old.filter((c) => !m2.has(c.req_id)).length;
        note = `S2: ${s1.contacts.filter((c) => c.station_id === fs && c.end > t0).length} contacts affected on ${fs}, ${lost} requests lost, ${out.results.S2.unfulfilled.filter((u) => u.reason === "STATION_OUTAGE").length} unfulfilled with STATION_OUTAGE.`;
      } else if (st.view === "S3") {
        const chain = out.results.S3.log.slice(s1.log.length);
        note = "S3 decision chain: " + chain.map((e) => `${e.event} ${e.req_id}${e.reason ? " [" + e.reason + "]" : ""}`).join(" → ");
      }
      const cmp = ver.rows ? h("div", { class: "card", style: "margin-top:12px" }, h("h3", {}, "Against the verified Python result"),
        h("p", { class: "note" }, "Compared with " + ver.source + ". Same requests served and same utilization means the plans agree; contact start times may differ by up to 1 s because browser passes are built from 30 s positions."),
        h("table", {}, h("tr", {}, ["Scenario", "Python: fulfilled / P1 / preempt.", "Browser: fulfilled / P1 / preempt.", "Utilization POGO / BOSS / HULA", "Agree"].map((c) => h("th", {}, c))),
          ver.rows.map((r) => h("tr", {}, h("td", {}, r.sc), h("td", {}, `${r.v.fulfilled} / ${r.v.p1} / ${r.v.pre}`), h("td", {}, `${r.b.fulfilled} / ${r.b.p1} / ${r.b.pre}`),
            h("td", {}, P.stations.map((s) => `${r.b.util[s.id]}${r.b.util[s.id] === r.v.util[s.id] ? "" : " (Python " + r.v.util[s.id] + ")"}`).join(" / ")), h("td", { class: r.ok ? "match" : "differ" }, r.ok ? "✓ same" : "differs")))),
        out.usedPy ? exactPlanCheck(st, out) : null)
        : h("div", { class: "card", style: "margin-top:12px" }, h("h3", {}, "No verified Python result for these settings"), h("p", { class: "note" }, "Changed: " + (ver.reasons.join("; ") || "nothing") + ". Only the default configuration and the grid points (mask 0/5/10/15° with turnaround 60/120/300 s), each with terrain on and off, were run in Python."));

      results.replaceChildren(
        h("div", { class: "controls" }, h("span", {}, "Show"), seg([["S1", "S1 routine"], ["S2", "S2 outage"], ["S3", "S3 anomaly"]], st.view, (v) => { st.view = v; update(); })),
        h("div", { class: "grid cols3" },
          stat(P.pct(m.fulfilled_pct), `requests fulfilled (${m.fulfilled}/${m.requests_total})`), stat(P.pct(m.priority1_fulfilled_pct), `priority 1 (${m.priority1_fulfilled}/${m.priority1_total})`),
          stat(String(m.preemption_count), "preemptions"),
          ...P.stations.map((s) => stat(P.pct(m.utilization_pct[s.id]), `${s.id} utilization · ${out.passes.filter((p) => p.station_id === s.id).length} passes`)),
          stat(`${out.ms.passes.toFixed(0)} + ${out.ms.schedule.toFixed(0)} ms`, out.usedPy ? "passes (stored) + scheduling" : "passes + scheduling, all three scenarios")),
        h("div", { class: "card", style: "margin-top:12px" }, gantt, P.gLegend(), note ? h("p", { class: "note", style: "margin-top:8px" }, note) : null),
        cmp,
        h("p", { class: "note", style: "margin-top:8px" }, "Browser pass accuracy against Python at every mask, both satellite sets: AOS and LOS within 1 s (limit 5 s). Scheduling on those passes serves the same requests at the same stations as Python at all 156 golden cases. See presentation/test/."));
      act.draw = (t) => gantt.setHead(t);
    }
    update();
  }
  function exactPlanCheck(st, out) {
    const rows = ["S1", "S2", "S3"].map((sc) => { const py = detail(st.algorithm, sc).contacts; return [sc, csvText(py) === ContactScheduler.planCsv(out.results[sc])]; });
    return h("p", { class: "note" }, "Using the stored Python passes, the JavaScript plan CSV is byte-identical to Python's: " + rows.map(([sc, ok]) => `${sc} ${ok ? "yes" : "NO"}`).join(", ") + ".");
  }

  const add = (short, title, mount, clock, verified) => P.scenes.push({ short, title, mount: wrapFn(mount), clock: !!clock, verified });
  add("Overview", "Overview and problem framing", overview);
  add("Map", "Ground tracks and visibility circles", mapScene, true);
  add("Passes", "Passes per station: sky plot and elevation", passesScene, true);
  add("Contention", "Contention on each antenna", contentionScene, true);
  add("Algorithms", "Algorithm step-through", algorithmScene);
  add("S2 outage", "S2 — station outage and replan", outageScene, true);
  add("S3 anomaly", "S3 — priority anomaly inserted", anomalyScene, true);
  add("Metrics", "Metrics", metricsScene);
  add("Sensitivity", "Sensitivity over the verified grid", sensitivityScene);
  add("V&V", "Verification and validation", vvScene);
  add("What-if", "What-if (not verified): browser passes and the JavaScript scheduler", whatIfScene, true, false);
})();
