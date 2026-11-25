/* Notional system · self-directed practice.
 *
 * What-if runner: browser passes (passes.js) + the JavaScript scheduler port (scheduler.js).
 * NOT VERIFIED: results are computed live in the browser and are labelled as such on the page. The Python
 * scheduler and its stored results are the system of record.
 *
 * What agrees with Python, measured (see test/passes.test.js and test/whatif.test.js):
 *   - the scheduler port is byte-identical to Python for the same passes (test/scheduler.test.js);
 *   - browser passes are within 1 s of the Python passes (limit 5 s);
 *   - so a plan from browser passes serves the same requests at the same stations as the Python plan, with
 *     contact start times at most 1 s different.
 * What has no Python counterpart: generated requests (the PRNG differs from Python's random.Random, so a seed
 * here is not the committed seed 20261123), moved stations, and mask or turnaround values off the grid.
 */
(function (root, factory) {
  "use strict";
  const api = factory(typeof module === "object" && module.exports ? require("./scheduler.js") : root.ContactScheduler,
    typeof module === "object" && module.exports ? require("./passes.js") : root.BrowserPasses);
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.WhatIf = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (CS, BP) {
  "use strict";

  // ---- seeded request generator (distributions follow DD-5 in docs/requirements.md) ------------------
  const DURATIONS = [120, 180, 240, 300, 360, 420], WIDTHS_H = [2, 4, 6, 8], HORIZON = 86400;

  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a = (a + 0x6d2b79f5) >>> 0;
      let t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  /**
   * opts: {n, seed, p1, p2 (fractions, the rest is priority 3), satIds, start}.
   * Priorities are placed in exact proportion and shuffled; satellite uniform; minimum duration from
   * {120..420 s}; window width from {2, 4, 6, 8} h; window start on a whole minute inside the horizon.
   */
  function generateRequests(opts) {
    const rnd = mulberry32(opts.seed), n = opts.n, pick = (a) => a[Math.floor(rnd() * a.length)];
    const c1 = Math.round(n * opts.p1), c2 = Math.min(n - c1, Math.round(n * opts.p2));
    const pr = [].concat(Array(c1).fill(1), Array(c2).fill(2), Array(n - c1 - c2).fill(3));
    for (let i = pr.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [pr[i], pr[j]] = [pr[j], pr[i]]; }
    return pr.map((priority, i) => {
      const width = pick(WIDTHS_H) * 3600, sat = pick(opts.satIds), dur = pick(DURATIONS);
      const ws = opts.start + Math.floor(rnd() * ((HORIZON - width) / 60 + 1)) * 60;
      return { req_id: "R" + String(i + 1).padStart(3, "0"), sat_id: sat, priority, min_duration_s: dur, window_start: ws, window_end: ws + width };
    });
  }

  // ---- one what-if run ----------------------------------------------------------------------------------
  const now = () => (typeof performance !== "undefined" ? performance.now() : Date.now());

  /**
   * cfg: {algorithm, maskOverride (number|null), turnaroundOverride (number|null),
   *       stations: [{id, lat_deg, lon_deg, alt_m, mask_deg, turnaround_s}], requests,
   *       outage: {station, t0}, anomaly: {t, sat_id, priority, min_duration_s, width_s}, passes (optional override)}
   * env: {tracks, start, cache, tag}
   * Returns {passes, requests, anomaly, results: {S1, S2, S3}, metrics: {S1, S2, S3}, ms: {passes, schedule}}.
   */
  function run(cfg, env) {
    const t0 = now();
    const passes = cfg.passes || BP.computePasses({ tracks: env.tracks, start: env.start, stations: cfg.stations, maskOverride: cfg.maskOverride, horizons: cfg.horizons || null, cache: env.cache, trackTag: env.tag });
    const t1 = now();
    const stations = cfg.stations.map((s) => ({ id: s.id, turnaround_s: s.turnaround_s }));
    const common = { algorithm: cfg.algorithm, horizon_start: env.start, horizon_s: HORIZON, turnaround_s_override: cfg.turnaroundOverride === undefined ? null : cfg.turnaroundOverride };
    const p1 = Object.assign({ outage_station: null, outage_t0: null, anomaly_t: null }, common);
    const p2 = Object.assign({}, p1, { outage_station: cfg.outage.station, outage_t0: cfg.outage.t0 });
    const p3 = Object.assign({}, p1, { anomaly_t: cfg.anomaly.t });
    const a = cfg.anomaly, anomaly = { req_id: "A001", sat_id: a.sat_id, priority: a.priority, min_duration_s: a.min_duration_s, window_start: a.t, window_end: a.t + a.width_s };
    const s1 = CS.schedule(passes, cfg.requests, stations, p1);
    const s2 = CS.replan(s1, passes, cfg.requests, stations, p2);
    const s3 = CS.insert(s1, passes, cfg.requests, stations, p3, anomaly);
    const t2 = now();
    const reqs3 = cfg.requests.concat([anomaly]);
    return {
      passes, requests: cfg.requests, anomaly, results: { S1: s1, S2: s2, S3: s3 },
      metrics: { S1: CS.metrics(s1, cfg.requests, stations, p1), S2: CS.metrics(s2, cfg.requests, stations, p2), S3: CS.metrics(s3, reqs3, stations, p3) },
      ms: { passes: t1 - t0, schedule: t2 - t1 },
    };
  }

  return { generateRequests, mulberry32, run, DURATIONS, WIDTHS_H };
});
