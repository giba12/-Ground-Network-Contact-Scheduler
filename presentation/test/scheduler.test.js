/* Notional system · self-directed practice.
 *
 * Tests for presentation/scheduler.js, the JavaScript port of src/scheduler.py.
 *
 *   node --test presentation/test/            (Node 18 or later, no dependencies)
 *
 * 1. Golden test: at every one of the 144 grid points, at the default configuration of both satellite
 *    sets, and on 80 randomized cases, the port's plan CSV, decision log and unfulfilled list hash to the
 *    same SHA-256 as the Python scheduler's. golden.json is written by tools/make_golden.py.
 * 2. Known-answer tests that mirror the Python synthetic tests (turnaround, priority, preemption,
 *    reason codes, utilization) so a failure points at a rule, not just a hash.
 * 3. A cross-check of the metrics against the metrics stored in presentation/data/bundle.json.
 */
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const S = require("../scheduler.js");

const golden = JSON.parse(fs.readFileSync(path.join(__dirname, "golden.json"), "utf8"));
const sha = (text) => crypto.createHash("sha256").update(text, "utf8").digest("hex");
const digest = (result) => ({ csv: sha(S.planCsv(result)), log: sha(S.eventLines(result)), unfulfilled: sha(S.unfulfilledLines(result)) });

const mkPass = (a) => ({ sat_id: a[0], station_id: a[1], aos: a[2], tca: a[3], los: a[4], max_el_deg: a[5] });
const mkReq = (a) => ({ req_id: a[0], sat_id: a[1], priority: a[2], min_duration_s: a[3], window_start: a[4], window_end: a[5] });
const params = (alg, extra) => Object.assign({ algorithm: alg, horizon_start: 0, horizon_s: 86400, turnaround_s_override: null,
  outage_station: null, outage_t0: null, anomaly_t: null }, extra);

/** S1, S2, S3 for one algorithm: the same sequence as tools/make_golden.py `run`. */
function runAll(alg, passes, requests, stations, base, p2extra, p3extra, anomaly) {
  const p1 = params(alg, base), p2 = params(alg, Object.assign({}, base, p2extra)), p3 = params(alg, Object.assign({}, base, p3extra));
  const s1 = S.schedule(passes, requests, stations, p1);
  return { S1: s1, S2: S.replan(s1, passes, requests, stations, p2), S3: S.insert(s1, passes, requests, stations, p3, anomaly) };
}

// ---- 1. golden ------------------------------------------------------------------------------------
function compare(label, got, want, failures) {
  for (const k of ["csv", "log", "unfulfilled"]) if (got[k] !== want[k]) failures.push(`${label}: ${k} differs`);
}

function goldenGroups(filter) {
  const groups = new Map();
  for (const c of golden.cases.filter(filter)) {
    const key = [c.set, c.mask, c.turnaround, c.algorithm].join("|");
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(c);
  }
  return groups;
}

function checkGroups(groups) {
  const failures = []; let n = 0;
  for (const cases of groups.values()) {
    const c0 = cases[0], set = golden.sets[c0.set], passes = set.passes[c0.mask === null ? "default" : String(c0.mask)].map(mkPass);
    const out = runAll(c0.algorithm, passes, set.requests.map(mkReq), golden.stations, { horizon_start: golden.horizon.start, turnaround_s_override: c0.turnaround },
      { outage_station: golden.scenarios.S2.outage_station, outage_t0: golden.scenarios.S2.outage_t0 }, { anomaly_t: golden.scenarios.S3.anomaly_t }, mkReq(set.anomaly));
    for (const c of cases) {
      n++;
      const label = `${c.set} mask ${c.mask} turnaround ${c.turnaround} ${c.algorithm} ${c.scenario}`;
      compare(label, digest(out[c.scenario]), c, failures);
      if (out[c.scenario].contacts.length !== c.contacts) failures.push(`${label}: ${out[c.scenario].contacts.length} contacts, expected ${c.contacts}`);
    }
  }
  return { failures, n };
}

test("golden: all 144 grid points give byte-identical plans to Python", () => {
  const { failures, n } = checkGroups(goldenGroups((c) => c.mask !== null));
  assert.equal(n, 144);
  assert.deepEqual(failures.slice(0, 10), [], `${failures.length} of ${n} grid points differ`);
});

test("golden: the default configuration of both satellite sets (per-station masks) matches", () => {
  const { failures, n } = checkGroups(goldenGroups((c) => c.mask === null));
  assert.equal(n, 12);
  assert.deepEqual(failures.slice(0, 10), [], `${failures.length} of ${n} cases differ`);
});

test("golden: 80 randomized cases exercising preemption, outage and re-placement match", () => {
  const failures = []; let preemptions = 0, replaced = 0, outageRejects = 0;
  assert.equal(golden.fuzz.length, 80);
  for (const f of golden.fuzz) {
    const passes = f.passes.map(mkPass), reqs = f.requests.map(mkReq);
    for (const alg of [S.EARLIEST_START, S.PRIORITY_WEIGHTED]) {
      const out = runAll(alg, passes, reqs, f.stations, { turnaround_s_override: f.turnaround_override },
        { outage_station: f.outage_station, outage_t0: f.outage_t0 }, { anomaly_t: f.anomaly_t }, mkReq(f.anomaly));
      for (const scen of ["S1", "S2", "S3"]) {
        compare(`fuzz ${f.id} ${alg} ${scen}`, digest(out[scen]), f.expect[alg][scen], failures);
        preemptions += out[scen].log.filter((e) => e.event === "preempted").length;
        replaced += out[scen].log.filter((e) => e.event === "re-placed").length;
        outageRejects += out[scen].unfulfilled.filter((u) => u.reason === "STATION_OUTAGE").length;
      }
    }
  }
  assert.deepEqual(failures.slice(0, 10), [], `${failures.length} randomized cases differ`);
  // the randomized set is only a useful test if it reaches the interesting paths
  assert.ok(preemptions > 20 && replaced > 5 && outageRejects > 5, `weak coverage: ${preemptions} preemptions, ${replaced} re-placements, ${outageRejects} outage rejections`);
});

// ---- 2. known-answer tests (mirror tests/test_SCH_*.py) --------------------------------------------
const sta = (id = "STA", ta = 180) => ({ id, turnaround_s: ta });
const pass = (aos, los, sat = "SAT", st = "STA") => ({ sat_id: sat, station_id: st, aos, tca: Math.floor((aos + los) / 2), los, max_el_deg: 45 });
const req = (id, priority = 2, dur = 400, ws = 0, we = 86400, sat = "SAT") => ({ req_id: id, sat_id: sat, priority, min_duration_s: dur, window_start: ws, window_end: we });
const PW = S.PRIORITY_WEIGHTED, ES = S.EARLIEST_START;
const gaps = (cs) => { const s = cs.slice().sort((a, b) => a.start - b.start); return s.slice(1).map((c, i) => c.start - s[i].end); };
const unf = (r) => r.unfulfilled.map((u) => [u.req_id, u.reason]);

test("turnaround: a request that fits only without the gap is rejected (SCH-003)", () => {
  for (const alg of [PW, ES]) {
    const r = S.schedule([pass(1000, 1800)], [req("R1"), req("R2")], [sta()], params(alg));
    assert.equal(r.contacts.length, 1);
    assert.deepEqual(unf(r), [["R2", "ANTENNA_CONFLICT"]]);
  }
});
test("turnaround: exactly the gap is allowed, one second less is not", () => {
  assert.equal(S.schedule([pass(0, 980)], [req("R1"), req("R2")], [sta()], params(PW)).contacts.length, 2);
  assert.equal(S.schedule([pass(0, 979)], [req("R1"), req("R2")], [sta()], params(PW)).contacts.length, 1);
});
test("turnaround: per station, and the override wins", () => {
  const r = S.schedule([pass(0, 5000, "S1", "A"), pass(0, 5000, "S2", "B")],
    [req("R1", 2, 400, 0, 86400, "S1"), req("R2", 2, 400, 0, 86400, "S1"), req("R3", 2, 400, 0, 86400, "S2"), req("R4", 2, 400, 0, 86400, "S2")],
    [sta("A", 100), sta("B", 300)], params(PW));
  assert.deepEqual(gaps(r.contacts.filter((c) => c.station_id === "A")), [100]);
  assert.deepEqual(gaps(r.contacts.filter((c) => c.station_id === "B")), [300]);
  const o = S.schedule([pass(0, 5000)], [req("R1"), req("R2")], [sta()], params(PW, { turnaround_s_override: 600 }));
  assert.deepEqual(gaps(o.contacts), [600]);
});
test("priority: priority 1 beats priority 3 for the only slot; equal priority resolves by req_id (SCH-005)", () => {
  const r = S.schedule([pass(0, 500)], [req("R1", 3, 400, 0, 1000), req("R2", 1, 400, 0, 5000)], [sta()], params(PW));
  assert.deepEqual(r.contacts.map((c) => c.req_id), ["R2"]);
  assert.deepEqual(unf(r), [["R1", "ANTENNA_CONFLICT"]]);
  const e = S.schedule([pass(0, 500)], [req("R2"), req("R1")], [sta()], params(PW));
  assert.deepEqual(e.contacts.map((c) => c.req_id), ["R1"]);
});
test("preemption: priority 1 displaces priority 3, which is re-placed on another pass", () => {
  const passes = [pass(0, 500), pass(3000, 3500)], base = S.schedule(passes, [req("R3", 3)], [sta()], params(PW));
  const r = S.insert(base, passes, [req("R3", 3)], [sta()], params(PW, { anomaly_t: 0 }), req("A1", 1, 400, 0, 500));
  const by = Object.fromEntries(r.contacts.map((c) => [c.req_id, c]));
  assert.equal(by.A1.start, 0); assert.equal(by.R3.start, 3000); assert.deepEqual(r.unfulfilled, []);
  assert.deepEqual(r.log.slice(base.log.length).map((e) => [e.event, e.req_id]), [["considered", "A1"], ["preempted", "R3"], ["placed", "A1"], ["re-placed", "R3"]]);
});
test("preemption: with no alternative the victim ends PREEMPTED; equal priority and earliest-start never preempt", () => {
  const base = S.schedule([pass(0, 500)], [req("R3", 3)], [sta()], params(PW));
  const r = S.insert(base, [pass(0, 500)], [req("R3", 3)], [sta()], params(PW, { anomaly_t: 0 }), req("A1", 1));
  assert.deepEqual(unf(r), [["R3", "PREEMPTED"]]);
  const eq = S.insert(S.schedule([pass(0, 500)], [req("R1", 2)], [sta()], params(PW)), [pass(0, 500)], [req("R1", 2)], [sta()], params(PW, { anomaly_t: 0 }), req("A1", 2));
  assert.deepEqual(unf(eq), [["A1", "ANTENNA_CONFLICT"]]);
  const baseE = S.schedule([pass(0, 500)], [req("R3", 3)], [sta()], params(ES));
  const es = S.insert(baseE, [pass(0, 500)], [req("R3", 3)], [sta()], params(ES, { anomaly_t: 0 }), req("A1", 1));
  assert.deepEqual(es.contacts.map((c) => c.req_id), ["R3"]);
});
test("reason codes: NO_PASS_IN_WINDOW, PASS_TOO_SHORT, STATION_OUTAGE (SCH-007)", () => {
  assert.deepEqual(unf(S.schedule([pass(0, 500)], [req("R1", 2, 400, 1000, 2000)], [sta()], params(PW))), [["R1", "NO_PASS_IN_WINDOW"]]);
  assert.deepEqual(unf(S.schedule([pass(0, 100)], [req("R1", 2, 300)], [sta()], params(PW))), [["R1", "PASS_TOO_SHORT"]]);
  const passes = [pass(1000, 1600)], reqs = [req("R1", 2, 300)], base = S.schedule(passes, reqs, [sta()], params(PW));
  const r = S.replan(base, passes, reqs, [sta()], params(PW, { outage_station: "STA", outage_t0: 500 }));
  assert.deepEqual(unf(r), [["R1", "STATION_OUTAGE"]]);
});
test("reason codes: an outage recodes an unserved request that only the failed station could take (SCH-007)", () => {
  const stations = [sta("A"), sta("B")], passes = [pass(1000, 1500, "SAT", "A")], reqs = [req("R1", 2, 400), req("R2", 2, 400)];
  const base = S.schedule(passes, reqs, stations, params(PW));
  assert.deepEqual(unf(base), [["R2", "ANTENNA_CONFLICT"]]);
  const r = S.replan(base, passes, reqs, stations, params(PW, { outage_station: "A", outage_t0: 500 }));
  assert.deepEqual(unf(r), [["R1", "STATION_OUTAGE"], ["R2", "STATION_OUTAGE"]]);
});
test("outage: executed contacts stay, the rest moves to the healthy station (SCH-006)", () => {
  const stations = [sta("A"), sta("B")];
  const passes = [pass(0, 600, "SAT", "A"), pass(1000, 1600, "SAT", "A"), pass(1200, 1800, "SAT", "B")];
  const reqs = [req("R1", 2, 300, 0, 700), req("R2", 2, 300, 900, 2000)];
  const base = S.schedule(passes, reqs, stations, params(PW));
  const r = S.replan(base, passes, reqs, stations, params(PW, { outage_station: "A", outage_t0: 800 }));
  const by = Object.fromEntries(r.contacts.map((c) => [c.req_id, c]));
  assert.equal(by.R1.station_id, "A"); assert.equal(by.R2.station_id, "B"); assert.ok(by.R2.start >= 800);
});
test("boundary: a contact starting exactly at t0 is not executed, so it can still be displaced (replan)", () => {
  // R1 (priority 1) is lost with station A and needs station B, where R2 (priority 3) starts exactly at t0.
  const stations = [sta("A"), sta("B")], passes = [pass(800, 1200, "SAT", "A"), pass(1000, 1400, "SAT", "B"), pass(1000, 1400, "SAT2", "B")];
  const reqs = [req("R1", 1, 300, 800, 5000, "SAT"), req("R2", 3, 400, 0, 86400, "SAT2")];
  const base = S.schedule(passes, reqs, stations, params(PW));
  assert.deepEqual(base.contacts.map((c) => [c.req_id, c.station_id, c.start]), [["R1", "A", 800], ["R2", "B", 1000]]);
  const r = S.replan(base, passes, reqs, stations, params(PW, { outage_station: "A", outage_t0: 1000 }));
  assert.deepEqual(r.contacts.map((c) => [c.req_id, c.station_id, c.start]), [["R1", "B", 1000]]);
  assert.deepEqual(unf(r), [["R2", "PREEMPTED"]]);
});
test("outage: a contact in progress on the failed station is aborted and re-placed, or reported STATION_OUTAGE", () => {
  const stations = [sta("A"), sta("B")];
  const passes = [pass(0, 2000, "SAT", "A"), pass(1000, 2000, "SAT", "B")], reqs = [req("R1", 2, 500, 0, 3000)];
  const base = S.schedule(passes, reqs, stations, params(PW));
  assert.deepEqual(base.contacts.map((c) => [c.station_id, c.start, c.end]), [["A", 0, 500]]);
  const r = S.replan(base, passes, reqs, stations, params(PW, { outage_station: "A", outage_t0: 300 }));     // 0 < 300 < 500
  assert.deepEqual(r.contacts.map((c) => [c.station_id, c.start]), [["B", 1000]]);
  assert.deepEqual(r.log.slice(base.log.length).map((e) => [e.event, e.reason]), [["preempted", "STATION_OUTAGE"], ["re-placed", null]]);
  const only = [pass(0, 2000, "SAT", "A")], b2 = S.schedule(only, reqs, stations, params(PW));
  assert.deepEqual(unf(S.replan(b2, only, reqs, stations, params(PW, { outage_station: "A", outage_t0: 300 }))), [["R1", "STATION_OUTAGE"]]);
});
test("boundary: a contact on the failed station that ends exactly at t0 is complete and stays", () => {
  const stations = [sta("A"), sta("B")], passes = [pass(800, 1200, "SAT", "A"), pass(1500, 2000, "SAT", "B")], reqs = [req("R1", 2, 300, 800, 5000, "SAT")];
  const base = S.schedule(passes, reqs, stations, params(PW));
  assert.deepEqual(base.contacts.map((c) => [c.station_id, c.start, c.end]), [["A", 800, 1100]]);
  const r = S.replan(base, passes, reqs, stations, params(PW, { outage_station: "A", outage_t0: 1100 }));
  assert.deepEqual(r.contacts, base.contacts);
  assert.ok(!r.log.slice(base.log.length).length, "nothing should have been replanned");
});
test("boundary: a contact starting exactly at t_a is not executed, so it can still be displaced (insert)", () => {
  const passes = [pass(1000, 1400, "SAT", "STA"), pass(1000, 1400, "SAT2", "STA")];
  const base = S.schedule(passes, [req("R3", 3, 400, 0, 86400, "SAT2")], [sta()], params(PW));
  const r = S.insert(base, passes, [req("R3", 3, 400, 0, 86400, "SAT2")], [sta()], params(PW, { anomaly_t: 1000 }), req("A1", 1, 300, 1000, 5000, "SAT"));
  assert.deepEqual(r.contacts.map((c) => [c.req_id, c.start]), [["A1", 1000]]);
  assert.deepEqual(unf(r), [["R3", "PREEMPTED"]]);
});
test("determinism: input order does not change the plan (SCH-009)", () => {
  const set = golden.sets.real, passes = set.passes.default.map(mkPass), reqs = set.requests.map(mkReq);
  const want = digest(S.schedule(passes, reqs, golden.stations, params(PW, { horizon_start: golden.horizon.start })));
  for (let seed = 1; seed <= 3; seed++) {
    let x = seed; const rnd = () => ((x = (x * 1103515245 + 12345) % 2147483648) / 2147483648);
    const shuffle = (a) => { const b = a.slice(); for (let i = b.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [b[i], b[j]] = [b[j], b[i]]; } return b; };
    assert.deepEqual(digest(S.schedule(shuffle(passes), shuffle(reqs), golden.stations, params(PW, { horizon_start: golden.horizon.start }))), want);
  }
});
test("output format: CSV header, ISO times ending in Z, LF only; utilization 4,320 s twice is 10.0 % (SCH-008, SCH-010)", () => {
  const r = S.schedule([pass(0, 20000)], [req("R1", 2, 4320), req("R2", 2, 4320)], [sta()], params(PW));
  const csv = S.planCsv(r);
  assert.equal(csv.split("\n")[0], "satellite,station,start,end,request_id");
  assert.match(csv.split("\n")[1], /^SAT,STA,1970-01-01T00:00:00Z,1970-01-01T01:12:00Z,R1$/);
  assert.ok(!csv.includes("\r") && csv.endsWith("\n") && !csv.includes(".000"));
  assert.equal(S.metrics(r, [req("R1", 2, 4320), req("R2", 2, 4320)], [sta()], params(PW)).utilization_pct.STA, 10.0);
  assert.equal(S.planCsv({ contacts: [], unfulfilled: [], log: [] }), "satellite,station,start,end,request_id\n");
  assert.deepEqual([S.pct10(43, 86400), S.pct10(44, 86400), S.pct10(86400, 86400)], [0.0, 0.1, 100.0]);
});

// ---- 3. metrics against the Python bundle ----------------------------------------------------------
test("metrics: match the Python metrics stored in presentation/data/bundle.json (real set, default, PW)", () => {
  const bundle = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "data", "bundle.json"), "utf8"));
  const set = golden.sets.real, passes = set.passes.default.map(mkPass), reqs = set.requests.map(mkReq), anomaly = mkReq(set.anomaly);
  const out = runAll(PW, passes, reqs, golden.stations, { horizon_start: golden.horizon.start },
    { outage_station: golden.scenarios.S2.outage_station, outage_t0: golden.scenarios.S2.outage_t0 }, { anomaly_t: golden.scenarios.S3.anomaly_t }, anomaly);
  for (const scen of ["S1", "S2", "S3"]) {
    const m = S.metrics(out[scen], scen === "S3" ? reqs.concat([anomaly]) : reqs, golden.stations, params(PW)), py = bundle.metrics[scen];
    for (const k of ["requests_total", "fulfilled", "fulfilled_pct", "priority1_total", "priority1_fulfilled", "priority1_fulfilled_pct", "preemption_count"]) assert.equal(m[k], py[k], `${scen} ${k}`);
    assert.deepEqual(m.utilization_pct, py.utilization_pct, `${scen} utilization`);
  }
});
test("outage: an unknown outage station or a missing t0 is an error, as in Python", () => {
  const passes = [pass(0, 2000, "SAT", "A")], reqs = [req("R1", 2, 500)], stations = [sta("A")];
  const base = S.schedule(passes, reqs, stations, params(PW));
  assert.throws(() => S.replan(base, passes, reqs, stations, params(PW, { outage_station: "NOPE", outage_t0: 300 })), /not a configured station/);
  assert.throws(() => S.replan(base, passes, reqs, stations, params(PW, { outage_station: "A" })), /outage_t0/);
});
