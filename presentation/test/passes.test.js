/* Notional system · self-directed practice.
 *
 * Tests for presentation/passes.js (browser pass computation for the what-if mode, NOT VERIFIED).
 *
 *   node --test presentation/test/passes.test.js
 *
 * The browser passes are compared with the Python/skyfield passes stored in golden.json, for both satellite
 * sets and for mask overrides 0, 5, 10, 15 degrees and the per-station default: the same +/-5 s criterion as
 * SCH-002. The tolerance is a requirement, not a fitted number; the measured deltas are printed.
 */
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const BP = require("../passes.js");

const read = (...p) => JSON.parse(fs.readFileSync(path.join(__dirname, ...p), "utf8"));
const golden = read("golden.json"), bundle = read("..", "data", "bundle.json"), gen = read("..", "data", "ephemeris_generated.json");
const STEP = bundle.meta.ephemeris_step_s, START = golden.horizon.start, H = golden.horizon.seconds;
const stations = bundle.meta.stations;
const TOL = 5;

const ephemeris = {
  real: bundle.ephemeris,
  generated: Object.fromEntries(gen.satellites.map((s) => [s.sat_id, s.tracks])),
};
const tracks = {};
for (const set of Object.keys(ephemeris)) {
  tracks[set] = Object.fromEntries(Object.entries(ephemeris[set]).map(([id, samples]) => [id, BP.buildTrack(samples, STEP, H)]));
}
const cache = new Map();

function compare(set, key) {
  const mask = key === "default" ? null : Number(key);
  const js = BP.computePasses({ tracks: tracks[set], start: START, stations, maskOverride: mask, cache, trackTag: set });
  const py = golden.sets[set].passes[key].map((a) => ({ sat_id: a[0], station_id: a[1], aos: a[2], tca: a[3], los: a[4], max_el_deg: a[5] }));
  // pair passes per (satellite, station) in time order
  const pair = (list) => { const m = new Map(); for (const p of list) { const k = p.sat_id + "|" + p.station_id; if (!m.has(k)) m.set(k, []); m.get(k).push(p); } return m; };
  const a = pair(js), b = pair(py), problems = []; let worst = 0, n = 0;
  for (const k of new Set([...a.keys(), ...b.keys()])) {
    const x = a.get(k) || [], y = b.get(k) || [];
    if (x.length !== y.length) { problems.push(`${k}: ${x.length} browser passes vs ${y.length} Python passes`); continue; }
    x.forEach((p, i) => {
      n++;
      const d = Math.max(Math.abs(p.aos - y[i].aos), Math.abs(p.los - y[i].los));
      worst = Math.max(worst, d);
      if (d > TOL) problems.push(`${k} pass ${i}: AOS/LOS off by ${d} s`);
    });
  }
  return { js: js.length, py: py.length, worst, n, problems };
}

for (const set of ["real", "generated"]) {
  for (const key of ["default", "0", "5", "10", "15"]) {
    test(`${set} set, mask ${key === "default" ? "per station" : key + "°"}: browser passes agree with Python within ${TOL} s`, (t) => {
      const r = compare(set, key);
      t.diagnostic(`${r.js} browser passes, ${r.py} Python passes, worst AOS/LOS delta ${r.worst} s over ${r.n} pairs`);
      assert.deepEqual(r.problems.slice(0, 8), []);
      assert.equal(r.js, r.py);
    });
  }
}

test("geometry: a satellite straight overhead is at 90 degrees, one on the far side is below the horizon", () => {
  const st = { lat_deg: 40, lon_deg: -100, alt_m: 0 };
  const over = BP.ecef(40, -100, 500), far = BP.ecef(-40, 80, 500);
  const mk = (p) => Float64Array.from(p);
  assert.ok(Math.abs(BP.elevationSeries(mk(over), st)[0] - 90) < 1e-6);
  assert.ok(BP.elevationSeries(mk(far), st)[0] < -60);
});

test("findPasses: one-second runs are dropped, and the maximum is the time of closest approach", () => {
  const s = Float64Array.from([0, 6, 7, 9, 8, 0, 6, 0]);
  const p = BP.findPasses(s, 5, 1000, "SAT", "STA");
  assert.deepEqual(p.map((x) => [x.aos, x.tca, x.los, x.max_el_deg]), [[1001, 1003, 1004, 9]]);
});
