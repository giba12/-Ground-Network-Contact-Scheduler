/* Notional system · self-directed practice.
 *
 * Tests for presentation/whatif.js (what-if runner, NOT VERIFIED) and for how closely it follows the Python
 * results:   node --test presentation/test/whatif.test.js
 *
 * The central measurement: scheduling on *browser* passes serves the same requests at the same stations as
 * scheduling the same inputs on the *Python* passes, with contact starts at most 1 s apart. It is checked at
 * every one of the 156 golden cases. Byte-identical plan files are not expected (a 1 s difference in a pass
 * edge moves a contact start by 1 s); that is why the page labels the what-if mode "not verified".
 */
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const CS = require("../scheduler.js"), BP = require("../passes.js"), W = require("../whatif.js");

const read = (...p) => JSON.parse(fs.readFileSync(path.join(__dirname, ...p), "utf8"));
const golden = read("golden.json"), bundle = read("..", "data", "bundle.json"), gen = read("..", "data", "ephemeris_generated.json");
const H = golden.horizon.seconds, START = golden.horizon.start, STEP = bundle.meta.ephemeris_step_s;
const stations = bundle.meta.stations;
const horizons = Object.fromEntries(Object.entries(read("..", "data", "horizons.json").stations).map(([id, h]) => [id, h.horizon_deg]));
const eph = { real: bundle.ephemeris, generated: Object.fromEntries(gen.satellites.map((s) => [s.sat_id, s.tracks])) };
const tracks = {};
for (const k of Object.keys(eph)) tracks[k] = Object.fromEntries(Object.entries(eph[k]).map(([id, s]) => [id, BP.buildTrack(s, STEP, H)]));
const cache = new Map();
const mkReq = (a) => ({ req_id: a[0], sat_id: a[1], priority: a[2], min_duration_s: a[3], window_start: a[4], window_end: a[5] });
const pyPasses = (set, key) => golden.sets[set].passes[key].map((a) => ({ sat_id: a[0], station_id: a[1], aos: a[2], tca: a[3], los: a[4], max_el_deg: a[5] }));

function cfgFor(c) {
  const set = golden.sets[c.set], anom = mkReq(set.anomaly);
  return { algorithm: c.algorithm, maskOverride: c.mask, turnaroundOverride: c.turnaround, horizons: golden.terrain_mask ? horizons : null,
    stations: stations.map((s) => Object.assign({}, s, { mask_deg: c.mask === null ? s.mask_deg : c.mask })),
    requests: set.requests.map(mkReq), outage: { station: golden.scenarios.S2.outage_station, t0: golden.scenarios.S2.outage_t0 },
    anomaly: { t: anom.window_start, sat_id: anom.sat_id, priority: anom.priority, min_duration_s: anom.min_duration_s, width_s: anom.window_end - anom.window_start } };
}
const env = (set) => ({ tracks: tracks[set], start: START, cache, tag: set });

test("agreement with Python: same requests, same stations, starts within 1 s, at all 156 golden cases", () => {
  const problems = []; let contacts = 0, shifted = 0, worst = 0;
  const memo = new Map();
  for (const c of golden.cases) {
    const key = [c.set, c.mask, c.turnaround, c.algorithm].join("|");
    if (!memo.has(key)) {
      const cfg = cfgFor(c), browser = W.run(cfg, env(c.set));
      const py = W.run(Object.assign({}, cfg, { passes: pyPasses(c.set, c.mask === null ? "default" : String(c.mask)) }), env(c.set));
      memo.set(key, { browser, py });
    }
    const { browser, py } = memo.get(key), a = browser.results[c.scenario], b = py.results[c.scenario];
    const label = `${c.set} mask ${c.mask} turnaround ${c.turnaround} ${c.algorithm} ${c.scenario}`;
    const m = new Map(b.contacts.map((x) => [x.req_id, x]));
    if (a.contacts.length !== b.contacts.length) problems.push(`${label}: ${a.contacts.length} contacts vs ${b.contacts.length}`);
    for (const x of a.contacts) {
      const y = m.get(x.req_id); contacts++;
      if (!y) { problems.push(`${label}: ${x.req_id} served only by the browser plan`); continue; }
      if (y.station_id !== x.station_id) problems.push(`${label}: ${x.req_id} at ${x.station_id} vs ${y.station_id}`);
      const d = Math.abs(y.start - x.start); worst = Math.max(worst, d); if (d) shifted++;
    }
    assert.deepEqual(a.unfulfilled.map((u) => u.req_id), b.unfulfilled.map((u) => u.req_id), `${label}: unfulfilled sets differ`);
  }
  assert.deepEqual(problems.slice(0, 8), []);
  assert.ok(worst <= 1, `start times differ by up to ${worst} s`);
  console.log(`# ${golden.cases.length} cases, ${contacts} contacts, ${shifted} start times shifted by 1 s, worst ${worst} s`);
});

test("the Python-passes run of the runner reproduces the golden plan hashes (the port, end to end)", () => {
  const crypto = require("node:crypto"), sha = (t) => crypto.createHash("sha256").update(t, "utf8").digest("hex");
  const c = golden.cases.find((x) => x.set === "real" && x.mask === null && x.algorithm === CS.PRIORITY_WEIGHTED && x.scenario === "S2");
  const r = W.run(Object.assign(cfgFor(c), { passes: pyPasses("real", "default") }), env("real"));
  assert.equal(sha(CS.planCsv(r.results.S2)), c.csv);
});

test("generator: exact priority mix, valid windows, deterministic per seed, different across seeds", () => {
  const sats = Object.keys(tracks.real).sort(), o = { n: 80, seed: 7, p1: 0.15, p2: 0.35, satIds: sats, start: START };
  const a = W.generateRequests(o), b = W.generateRequests(o), c = W.generateRequests(Object.assign({}, o, { seed: 8 }));
  assert.deepEqual(a, b); assert.notDeepEqual(a, c);
  assert.deepEqual([1, 2, 3].map((p) => a.filter((r) => r.priority === p).length), [12, 28, 40]);
  assert.equal(new Set(a.map((r) => r.req_id)).size, 80);
  for (const r of a) {
    assert.ok(W.DURATIONS.includes(r.min_duration_s) && sats.includes(r.sat_id));
    assert.ok(r.window_start >= START && r.window_end <= START + H && (r.window_start - START) % 60 === 0);
    assert.ok(W.WIDTHS_H.includes((r.window_end - r.window_start) / 3600));
  }
  assert.equal(W.generateRequests(Object.assign({}, o, { n: 0 })).length, 0);
});

test("what-if behaves sensibly: a higher mask cannot add passes; moving a station changes its passes", () => {
  const base = cfgFor(golden.cases.find((x) => x.set === "real" && x.mask === null && x.algorithm === CS.PRIORITY_WEIGHTED));
  const low = W.run(Object.assign({}, base, { maskOverride: 5 }), env("real")), high = W.run(Object.assign({}, base, { maskOverride: 20 }), env("real"));
  assert.ok(high.passes.length < low.passes.length);
  const moved = Object.assign({}, base, { stations: base.stations.map((s) => (s.id === "BOSS" ? Object.assign({}, s, { lat_deg: 10, lon_deg: 20 }) : s)) });
  const m = W.run(moved, env("real")), o = W.run(base, env("real"));
  const cnt = (r, id) => r.passes.filter((p) => p.station_id === id).length;
  assert.notEqual(cnt(m, "BOSS"), cnt(o, "BOSS"));
  assert.equal(cnt(m, "POGO"), cnt(o, "POGO"));     // other stations are unaffected
});

test("a more oversubscribed load fulfils a smaller share", () => {
  const sats = Object.keys(tracks.real).sort(), base = cfgFor(golden.cases.find((x) => x.set === "real" && x.mask === null && x.algorithm === CS.PRIORITY_WEIGHTED));
  const pct = (n) => W.run(Object.assign({}, base, { requests: W.generateRequests({ n, seed: 3, p1: 0.15, p2: 0.35, satIds: sats, start: START }) }), env("real")).metrics.S1.fulfilled_pct;
  assert.ok(pct(20) > pct(200), `${pct(20)} vs ${pct(200)}`);
});
