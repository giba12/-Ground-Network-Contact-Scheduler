/* Notional system · self-directed practice.
 * Core of the presentation: data loading, shared clock, scene navigation and small DOM/SVG helpers.
 * Verified mode only: every number shown is a stored output of the Python scheduler (data/*.json).
 * No libraries, no network access at run time. */
"use strict";
const Presentation = (() => {
  const P = {
    scenes: [], data: null, T0: 0, t: 0, playing: false, speed: 900, current: -1, active: null,
    HORIZON: 86400, SAT_COLORS: ["var(--sat0)", "var(--sat1)", "var(--sat2)", "var(--sat3)", "var(--sat4)", "var(--sat5)"],
  };
  const NS = "http://www.w3.org/2000/svg";

  // ---- DOM helpers (text goes in as text nodes, never as HTML) --------------------------------
  function fill(e, attrs, kids) {
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") e.setAttribute("class", v);
      else if (k.startsWith("on") && typeof v === "function") e.addEventListener(k.slice(2), v);
      else e.setAttribute(k, v === true ? "" : v);
    }
    for (const c of kids.flat(Infinity)) {
      if (c === null || c === undefined || c === false) continue;
      e.append(c.nodeType ? c : document.createTextNode(String(c)));
    }
    return e;
  }
  P.h = (tag, attrs, ...kids) => fill(document.createElement(tag), attrs, kids);
  P.sv = (tag, attrs, ...kids) => fill(document.createElementNS(NS, tag), attrs, kids);

  // ---- time and number formatting -------------------------------------------------------------
  const iso = (s) => (s ? Date.parse(s) / 1000 : null);
  P.iso = iso;
  P.hhmm = (t) => new Date(t * 1000).toISOString().slice(11, 16);
  P.hms = (t) => new Date(t * 1000).toISOString().slice(11, 19) + "Z";
  P.dt = (t) => new Date(t * 1000).toISOString().slice(0, 10) + " " + P.hms(t);
  P.pct = (x) => (Math.round(x * 10) / 10).toFixed(1) + " %";
  P.satColor = (satId) => P.SAT_COLORS[P.satIndex[satId] % 6];
  P.css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  // ---- data -----------------------------------------------------------------------------------
  async function getJSON(path) {
    const r = await fetch(path);
    if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
    return r.json();
  }

  function prepare(b, grid) {
    P.T0 = iso(b.meta.horizon_start);
    P.satIds = b.meta.satellites.map((s) => s.sat_id).sort();
    P.satIndex = Object.fromEntries(P.satIds.map((s, i) => [s, i]));
    P.satName = Object.fromEntries(b.meta.satellites.map((s) => [s.sat_id, s.name]));
    P.stations = b.meta.stations;
    P.station = Object.fromEntries(b.meta.stations.map((s) => [s.id, s]));
    for (const p of b.passes) { p.a = iso(p.aos); p.t = iso(p.tca); p.l = iso(p.los); }
    const prepContacts = (rows) => rows.forEach((c) => { c.s = iso(c.start); c.e = iso(c.end); });
    const prepLog = (rows) => rows.forEach((e) => { e.s = iso(e.start); e.e = iso(e.end); });
    for (const k of Object.keys(b.contacts)) { prepContacts(b.contacts[k]); prepLog(b.decision_log[k]); }
    for (const k of Object.keys(b.requests)) b.requests[k].forEach((r) => { r.ws = iso(r.window_start); r.we = iso(r.window_end); });
    const det = grid.default_detail.algorithms;
    for (const alg of Object.keys(det)) for (const k of Object.keys(det[alg])) { prepContacts(det[alg][k].contacts); prepLog(det[alg][k].decision_log); }
    P.reqById = {};
    for (const k of Object.keys(b.requests)) { P.reqById[k] = Object.fromEntries(b.requests[k].map((r) => [r.req_id, r])); }
    P.pass = b.passes;
  }

  // ---- clock ----------------------------------------------------------------------------------
  const $ = (id) => document.getElementById(id);
  function setTime(t, fromSlider) {
    P.t = Math.max(0, Math.min(P.HORIZON, t));
    if (!fromSlider) $("clock").value = P.t;
    $("clock-label").textContent = P.dt(P.T0 + P.t);
    if (P.active && P.active.draw) P.active.draw(P.T0 + P.t);
  }
  P.setTime = setTime;
  let last = 0;
  function tick(now) {
    if (P.playing) {
      const dt = Math.min(0.1, (now - last) / 1000);
      let t = P.t + dt * P.speed;
      if (t >= P.HORIZON) { t = P.HORIZON; setPlaying(false); }
      setTime(t);
    }
    last = now;
    requestAnimationFrame(tick);
  }
  function setPlaying(on) { P.playing = on; $("play").textContent = on ? "⏸" : "▶"; }
  P.setPlaying = setPlaying;

  // ---- scenes ---------------------------------------------------------------------------------
  function show(i) {
    i = Math.max(0, Math.min(P.scenes.length - 1, i));
    const sc = P.scenes[i];
    P.current = i;
    setPlaying(false);
    if (P.active && P.active.destroy) P.active.destroy();
    const stage = $("stage");
    stage.replaceChildren();
    P.active = { draw: null };
    try { sc.mount(stage, P.active); } catch (e) { stage.append(P.h("div", { class: "card error" }, P.h("h3", {}, "This scene failed to draw"), String(e && e.stack || e))); console.error(e); }
    $("scene-title").textContent = `${i + 1}/${P.scenes.length} · ${sc.title}`;
    const pill = document.querySelector(".pill.mode");
    pill.textContent = sc.verified === false ? "Not verified · what-if" : "Verified mode";
    pill.classList.toggle("nv", sc.verified === false);
    pill.title = sc.verified === false ? "Computed live in the browser by the JavaScript port; not the Python system of record"
      : "Results are stored outputs of the Python scheduler, not computed in the browser";
    document.querySelectorAll("#scenes button").forEach((b, j) => b.setAttribute("aria-current", j === i ? "true" : "false"));
    $("clockbar").hidden = !sc.clock;
    if (sc.clock) setTime(P.t);
    history.replaceState(null, "", `#${i + 1}`);
    stage.focus({ preventScroll: true });
  }
  P.show = show;

  P.start = async function start() {
    const stage = $("stage");
    try {
      const [bundle, grid, coast, timing, ephGen, horizons] = await Promise.all([
        getJSON("data/bundle.json"), getJSON("data/grid.json"), getJSON("data/coastline_110m.geojson"), getJSON("data/timing.json"),
        getJSON("data/ephemeris_generated.json"), getJSON("data/horizons.json")]);
      P.data = { bundle, grid, coast, timing, ephGen, horizons };
      P.profiles = Object.fromEntries(Object.entries(horizons.stations).map(([id, h]) => [id, h.horizon_deg]));   // terrain horizon per degree of azimuth
      prepare(bundle, grid);
    } catch (e) {
      const file = location.protocol === "file:";
      stage.append(P.h("div", { class: "card error" }, P.h("h3", {}, "Could not load the data files"),
        P.h("p", {}, String(e)),
        file ? P.h("p", {}, "Browsers block data loading from file:// pages. From the project folder run: ",
          P.h("code", {}, "python3 -m http.server 8000 --directory presentation"), " and open http://localhost:8000.") : null));
      return;
    }
    const nav = $("scenes");
    P.scenes.forEach((s, i) => nav.append(P.h("button", { type: "button", onclick: () => show(i), title: s.title }, `${i + 1}. ${s.short}`)));
    $("play").addEventListener("click", () => { if (P.t >= P.HORIZON) setTime(0); setPlaying(!P.playing); });
    $("clock").addEventListener("input", (e) => setTime(Number(e.target.value), true));
    $("clock").addEventListener("change", (e) => e.target.blur());
    $("speed").addEventListener("change", (e) => { P.speed = Number(e.target.value); e.target.blur(); });
    document.addEventListener("keydown", (e) => {
      if (/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName) || e.altKey || e.ctrlKey || e.metaKey) return;
      if (e.key === "ArrowRight") { show(P.current + 1); e.preventDefault(); }
      else if (e.key === "ArrowLeft") { show(P.current - 1); e.preventDefault(); }
      else if (/^[0-9]$/.test(e.key)) { show(e.key === "0" ? 9 : Number(e.key) - 1); }
      else if (e.key === " " && P.scenes[P.current].clock) { setPlaying(!P.playing); e.preventDefault(); }
    });
    const start = Number((location.hash || "#1").slice(1)) - 1;
    show(Number.isFinite(start) ? start : 0);
    requestAnimationFrame(tick);
    window.addEventListener("resize", () => { if (P.active && P.active.resize) P.active.resize(); });
  };

  // ---- shared drawing: Gantt (one row per antenna) --------------------------------------------
  // opts: {w0, w1, passes, contacts, ghost, mark(cid)->{stroke,fill}, extra(svg,x,rowY), width, stations}
  P.gantt = function gantt(opts) {
    const W = opts.width || 1100, L = 56, R = 12, rowH = 66, top = 22;
    const stations = opts.stations || P.stations.map((s) => s.id);
    const H = top + stations.length * rowH + 6;
    const x = (t) => L + ((t - opts.w0) / (opts.w1 - opts.w0)) * (W - L - R);
    const svg = P.sv("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": "Gantt chart, one row per antenna" });
    const defs = P.sv("defs", {}, P.sv("pattern", { id: "hatch", width: 5, height: 5, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" },
      P.sv("rect", { width: 5, height: 5, fill: "none" }), P.sv("line", { x1: 0, y1: 0, x2: 0, y2: 5, stroke: "var(--muted)", "stroke-width": 2 })));
    svg.append(defs);
    const span = opts.w1 - opts.w0, step = span > 8 * 3600 ? 3600 * 2 : span > 3 * 3600 ? 1800 : 600;
    for (let t = Math.ceil(opts.w0 / step) * step; t <= opts.w1; t += step) {
      svg.append(P.sv("line", { x1: x(t), x2: x(t), y1: top - 4, y2: H - 6, stroke: "var(--line)", "stroke-width": 1 }));
      svg.append(P.sv("text", { x: x(t), y: 12, "text-anchor": "middle", "font-size": 11, class: "muted" }, P.hhmm(t)));
    }
    stations.forEach((sid, i) => {
      const y0 = top + i * rowH, ta = opts.turnaround && opts.turnaround[sid] !== undefined ? opts.turnaround[sid] : P.station[sid].turnaround_s;
      svg.append(P.sv("text", { x: 6, y: y0 + 34, "font-size": 13, "font-weight": 600 }, sid));
      svg.append(P.sv("line", { x1: L, x2: W - R, y1: y0 + rowH - 2, y2: y0 + rowH - 2, stroke: "var(--line)" }));
      const ps = (opts.passes || []).filter((p) => p.station_id === sid && p.l > opts.w0 && p.a < opts.w1).sort((a, b) => a.a - b.a);
      for (const p of ps) {
        const x1 = Math.max(L, x(p.a)), x2 = Math.min(W - R, x(p.l));
        svg.append(P.sv("rect", { x: x1, y: y0 + 4, width: Math.max(1, x2 - x1), height: 16, rx: 2, fill: P.satColor(p.sat_id), opacity: 0.28, stroke: P.satColor(p.sat_id), "stroke-opacity": 0.6 },
          P.sv("title", {}, `${P.satName[p.sat_id]} pass ${P.hms(p.a)}–${P.hms(p.l)}, max elevation ${p.max_el_deg}°`)));
      }
      // contention: time where two passes at this station overlap (only one antenna)
      for (let a = 0; a < ps.length; a++) for (let c = a + 1; c < ps.length && ps[c].a < ps[a].l; c++) {
        const s0 = Math.max(ps[a].a, ps[c].a), s1 = Math.min(ps[a].l, ps[c].l);
        svg.append(P.sv("rect", { x: Math.max(L, x(s0)), y: y0 + 21, width: Math.max(1, Math.min(W - R, x(s1)) - Math.max(L, x(s0))), height: 4, fill: "var(--bad)", opacity: 0.75 },
          P.sv("title", {}, `Overlapping passes ${P.satName[ps[a].sat_id]} / ${P.satName[ps[c].sat_id]}: one antenna`)));
      }
      const draw = (list, ghost) => list.filter((c) => c.station === sid && c.e > opts.w0 && c.s < opts.w1).forEach((c) => {
        const x1 = Math.max(L, x(c.s)), x2 = Math.min(W - R, x(c.e)), mk = (opts.mark && opts.mark(c, ghost)) || {};
        if (!ghost) svg.append(P.sv("rect", { x: x2, y: y0 + 28, width: Math.max(0, Math.min(W - R, x(c.e + ta)) - x2), height: 18, fill: "url(#hatch)", opacity: 0.45 }));
        svg.append(P.sv("rect", { x: x1, y: y0 + 28, width: Math.max(2, x2 - x1), height: 18, rx: 2,
          fill: ghost ? "none" : (mk.fill || P.satColor(c.satellite)), stroke: mk.stroke || (ghost ? "var(--muted)" : "none"),
          "stroke-width": mk.stroke ? 2 : 1, "stroke-dasharray": ghost ? "3 2" : null },
          P.sv("title", {}, `${c.request_id} · ${P.satName[c.satellite]} · ${sid} ${P.hms(c.s)}–${P.hms(c.e)}${ghost ? " (earlier plan)" : ""}`)));
      });
      if (opts.ghost) draw(opts.ghost, true);
      draw(opts.contacts || [], false);
      if (opts.extra) opts.extra(svg, x, y0, sid);
    });
    const head = P.sv("line", { x1: -10, x2: -10, y1: top - 4, y2: H - 6, stroke: "var(--ink)", "stroke-width": 1.5 });
    svg.append(head);
    svg.setHead = (t) => { const px = x(t); head.setAttribute("x1", px); head.setAttribute("x2", px); head.style.display = t >= opts.w0 && t <= opts.w1 ? "" : "none"; };
    svg.xOf = x;
    return svg;
  };
  P.gLegend = () => P.h("div", { class: "legend" },
    P.h("span", {}, P.h("i", { style: "background:var(--sat0);opacity:.3" }), "pass (colour = satellite)"),
    P.h("span", {}, P.h("i", { style: "background:var(--bad)" }), "two passes overlap (one antenna)"),
    P.h("span", {}, P.h("i", { style: "background:var(--sat0)" }), "contact"),
    P.h("span", {}, P.h("i", { style: "background:repeating-linear-gradient(45deg,var(--muted) 0 2px,transparent 2px 5px);opacity:.6" }), "turnaround"));
  return P;
})();
