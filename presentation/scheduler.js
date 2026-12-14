/* Notional system · self-directed practice.
 *
 * JavaScript port of src/scheduler.py (the Python scheduler is the system of record).
 * Pure: no DOM, no I/O, no floating-point time. Every decision is an integer comparison and every
 * sort key ends in a unique id, so the plan does not depend on input order (SCH-009).
 *
 * It must produce a plan byte-identical to the Python one; presentation/test/scheduler.test.js checks
 * that against test/golden.json at every grid point and on randomized cases. Any difference blocks the
 * what-if mode (brief, "Verification of the presentation").
 *
 * Data shapes (plain objects, same field names as src/model.py):
 *   Station {id, turnaround_s}            Pass {sat_id, station_id, aos, tca, los, max_el_deg}
 *   Request {req_id, sat_id, priority, min_duration_s, window_start, window_end}
 *   Contact {req_id, sat_id, station_id, start, end}
 *   Params  {algorithm, horizon_start, horizon_s, turnaround_s_override, outage_station, outage_t0, anomaly_t}
 *   Result  {contacts, unfulfilled: [{req_id, reason}], log: [Event]}
 *   Event   {seq, event, req_id, sat_id, station_id, start, end, reason}      (null where absent)
 *
 * API (same signatures as Python):
 *   schedule(passes, requests, stations, params)
 *   replan(base, passes, requests, stations, params)                S2
 *   insert(base, passes, requests, stations, params, newRequest)    S3
 *   planCsv(result), eventLines(result), unfulfilledLines(result), metrics(...) for the golden test and UI.
 */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.ContactScheduler = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const PRIORITY_WEIGHTED = "priority_weighted";
  const EARLIEST_START = "earliest_start";
  const REASON_CODES = ["NO_PASS_IN_WINDOW", "PASS_TOO_SHORT", "ANTENNA_CONFLICT", "PREEMPTED", "STATION_OUTAGE"];

  // ---- comparison helpers: Python compares tuples element by element; so do we --------------------
  const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);          // numbers and ASCII strings
  function cmpTuple(a, b) {
    for (let i = 0; i < a.length; i++) { const c = cmp(a[i], b[i]); if (c !== 0) return c; }
    return 0;
  }
  const byKey = (key) => (x, y) => cmpTuple(key(x), key(y));

  function ordering(algorithm) {
    if (algorithm === EARLIEST_START) return (r) => [r.window_start, r.priority, r.req_id];
    if (algorithm === PRIORITY_WEIGHTED) return (r) => [r.priority, r.window_end, r.req_id];
    throw new Error("unknown algorithm: " + algorithm);
  }

  function group(passes) {
    const out = new Map();
    for (const p of passes) { if (!out.has(p.sat_id)) out.set(p.sat_id, []); out.get(p.sat_id).push(p); }
    return out;
  }

  class State {
    constructor(passes, lostPasses, requests, stations, params, baseLog) {
      this.params = params;
      this.preempt = params.algorithm === PRIORITY_WEIGHTED;
      const ov = params.turnaround_s_override;
      this.ta = new Map(stations.map((s) => [s.id, ov !== null && ov !== undefined ? ov : s.turnaround_s]));
      this.req = new Map(requests.map((r) => [r.req_id, r]));
      this.byStation = new Map(stations.map((s) => [s.id, []]));
      this.contact = new Map();                 // req_id -> Contact
      this.frozen = new Set();                  // req_ids that must not move
      this.victims = new Set();                 // req_ids displaced by priority
      this.retry = [];                          // displaced requests awaiting re-placement
      this.reason = new Map();                  // req_id -> reason code (unfulfilled)
      this.passes = group(passes);
      this.lost = group(lostPasses);
      this.log = (baseLog || []).slice();
      this.seq = this.log.length ? this.log[this.log.length - 1].seq : 0;
    }

    // ---- bookkeeping ----
    add(c) {
      const lst = this.byStation.get(c.station_id);
      lst.push(c);
      lst.sort(byKey((x) => [x.start, x.req_id]));
      this.contact.set(c.req_id, c);
    }
    remove(c) {
      const lst = this.byStation.get(c.station_id);
      lst.splice(lst.indexOf(c), 1);
      this.contact.delete(c.req_id);
    }
    event(name, req, contact, reason) {
      this.seq += 1;
      this.log.push({
        seq: this.seq, event: name, req_id: req.req_id, sat_id: req.sat_id,
        station_id: contact ? contact.station_id : null, start: contact ? contact.start : null,
        end: contact ? contact.end : null, reason: reason === undefined ? null : reason,
      });
    }

    // ---- slot search ----
    candidates(req, tMin) {
      const out = [];
      for (const p of this.passes.get(req.sat_id) || []) {
        const lo = Math.max(p.aos, req.window_start, tMin), hi = Math.min(p.los, req.window_end);
        if (hi - lo >= req.min_duration_s) out.push([lo, hi, p.station_id]);
      }
      out.sort(byKey((c) => [c[0], c[2]]));
      return out;
    }

    firstFit(stationId, lo, hi, dur) {
      const ta = this.ta.get(stationId);
      let s = lo;
      for (const c of this.byStation.get(stationId)) {
        if (c.end + ta <= s) continue;
        if (s + dur + ta <= c.start) break;
        s = c.end + ta;
        if (s + dur > hi) return null;
      }
      return s + dur <= hi ? s : null;
    }

    preemptSearch(req, cands) {
      const dur = req.min_duration_s;
      let best = null;
      for (const [lo, hi, st] of cands) {
        const ta = this.ta.get(st), existing = this.byStation.get(st), starts = new Set([lo]);
        for (const c of existing) if (lo <= c.end + ta && c.end + ta <= hi - dur) starts.add(c.end + ta);
        for (const s of [...starts].sort((a, b) => a - b)) {
          if (s + dur > hi) continue;
          const conf = existing.filter((c) => c.start < s + dur + ta && c.end + ta > s);
          if (!conf.length) continue;
          if (conf.some((c) => this.frozen.has(c.req_id) || this.req.get(c.req_id).priority <= req.priority)) continue;
          const key = [conf.length, s, st];
          if (best === null || cmpTuple(key, best.key) < 0) best = { key, st, s, conf };
        }
      }
      return best;
    }

    /** Return {contact, displaced} (contact null when nothing fits). */
    place(req, tMin, allowPreempt) {
      const cands = this.candidates(req, tMin);
      let best = null;
      for (const [lo, hi, st] of cands) {
        const s = this.firstFit(st, lo, hi, req.min_duration_s);
        if (s !== null && (best === null || cmpTuple([s, st], best) < 0)) best = [s, st];
      }
      if (best !== null) {
        const c = { req_id: req.req_id, sat_id: req.sat_id, station_id: best[1], start: best[0], end: best[0] + req.min_duration_s };
        this.add(c);
        return { contact: c, displaced: [] };
      }
      if (allowPreempt) {
        const found = this.preemptSearch(req, cands);
        if (found !== null) {
          for (const d of found.conf) this.remove(d);
          const c = { req_id: req.req_id, sat_id: req.sat_id, station_id: found.st, start: found.s, end: found.s + req.min_duration_s };
          this.add(c);
          return { contact: c, displaced: found.conf };
        }
      }
      return { contact: null, displaced: [] };
    }

    attempt(req, tMin, successEvent) {
      const { contact, displaced } = this.place(req, tMin, this.preempt);
      if (contact === null) return false;
      for (const d of displaced.slice().sort(byKey((x) => [x.start, x.req_id]))) {
        this.event("preempted", this.req.get(d.req_id), d, "PREEMPTED_BY:" + req.req_id);
        this.victims.add(d.req_id);
        this.retry.push(this.req.get(d.req_id));
      }
      this.event(successEvent, req, contact);
      return true;
    }

    drain(tMin) {
      while (this.retry.length) {
        this.retry.sort(byKey((r) => [r.priority, r.req_id]));
        const r = this.retry.shift();
        if (!this.attempt(r, tMin, "re-placed")) {
          const reason = this.victims.has(r.req_id) ? "PREEMPTED" : this.failReason(r, tMin);
          this.reason.set(r.req_id, reason);
          this.event("rejected", r, null, reason);
        }
      }
    }

    // ---- reason codes ----
    failReason(req, tMin) {
      const overlaps = (passes) => (passes.get(req.sat_id) || []).map(
        (p) => Math.min(p.los, req.window_end) - Math.max(p.aos, req.window_start, tMin));
      const usable = overlaps(this.passes).filter((x) => x > 0), lost = overlaps(this.lost).filter((x) => x > 0), dur = req.min_duration_s;
      if (usable.some((x) => x >= dur)) return "ANTENNA_CONFLICT";
      if (lost.some((x) => x >= dur)) return "STATION_OUTAGE";
      if (usable.length || lost.length) return "PASS_TOO_SHORT";
      return "NO_PASS_IN_WINDOW";
    }

    result() {
      const contacts = [...this.contact.values()].sort(byKey((c) => [c.start, c.station_id, c.req_id]));
      const unfulfilled = [...this.req.keys()].sort().filter((rid) => !this.contact.has(rid)).map((rid) => {
        if (!this.reason.has(rid)) throw new Error("request " + rid + " is unplaced and has no reason code");
        return { req_id: rid, reason: this.reason.get(rid) };
      });
      return { contacts, unfulfilled, log: this.log.slice() };
    }
  }

  // ---- public API --------------------------------------------------------------------------------
  function schedule(passes, requests, stations, params) {
    const st = new State(passes, [], requests, stations, params, []);
    const tMin = params.horizon_start;
    for (const r of requests.slice().sort(byKey(ordering(params.algorithm)))) {
      st.event("considered", r, null);
      if (!st.attempt(r, tMin, "placed")) {
        const reason = st.failReason(r, tMin);
        st.reason.set(r.req_id, reason);
        st.event("rejected", r, null, reason);
      }
      st.drain(tMin);
    }
    return st.result();
  }

  /** S2: station params.outage_station is unavailable from params.outage_t0. */
  function replan(base, passes, requests, stations, params) {
    const fs = params.outage_station, t0 = params.outage_t0;
    if (!stations.some((s) => s.id === fs)) throw new Error("outage_station " + JSON.stringify(fs) + " is not a configured station");
    if (t0 === null || t0 === undefined) throw new Error("outage_t0 is not set");
    const healthy =passes.filter((p) => p.station_id !== fs), lost = passes.filter((p) => p.station_id === fs);
    const st = new State(healthy, lost, requests, stations, params, base.log);
    for (const u of base.unfulfilled) st.reason.set(u.req_id, u.reason);
    const affected = [];
    for (const c of base.contacts) {
      if (c.station_id === fs && c.end > t0) affected.push(c);        // future or in progress: lost
      else {
        st.add(Object.assign({}, c));
        if (c.start < t0) st.frozen.add(c.req_id);                    // executed: frozen
      }
    }
    affected.sort(byKey((c) => [st.req.get(c.req_id).priority, c.req_id]));
    for (const c of affected) {
      st.event("preempted", st.req.get(c.req_id), c, "STATION_OUTAGE");
      st.retry.push(st.req.get(c.req_id));
    }
    st.drain(t0);
    // A request unserved in the base plan keeps its code, unless the outage took the last station that could serve it.
    for (const u of base.unfulfilled) {
      const r = st.req.get(u.req_id);
      if (u.reason !== "STATION_OUTAGE" && st.failReason(r, t0) === "STATION_OUTAGE") {
        st.reason.set(r.req_id, "STATION_OUTAGE");
        st.event("rejected", r, null, "STATION_OUTAGE");
      }
    }
    return st.result();
  }

  /** S3: add newRequest at params.anomaly_t to an existing plan. */
  function insert(base, passes, requests, stations, params, newRequest) {
    const tA = params.anomaly_t;
    const st = new State(passes, [], requests.concat([newRequest]), stations, params, base.log);
    for (const u of base.unfulfilled) st.reason.set(u.req_id, u.reason);
    for (const c of base.contacts) {
      st.add(Object.assign({}, c));
      if (c.start < tA) st.frozen.add(c.req_id);
    }
    st.event("considered", newRequest, null);
    if (!st.attempt(newRequest, tA, "placed")) {
      const reason = st.failReason(newRequest, tA);
      st.reason.set(newRequest.req_id, reason);
      st.event("rejected", newRequest, null, reason);
    }
    st.drain(tA);
    return st.result();
  }

  // ---- output: the same bytes as src/report.py --------------------------------------------------
  const CSV_COLUMNS = ["satellite", "station", "start", "end", "request_id"];
  /** ISO-8601 UTC to whole seconds, ending in Z (report.iso). */
  const iso = (e) => (e === null || e === undefined ? null : new Date(e * 1000).toISOString().replace(".000Z", "Z"));

  /** Plan CSV text: LF newlines, one row per contact in result order (report.write_plan_csv). */
  function planCsv(result) {
    const rows = result.contacts.map((c) => [c.sat_id, c.station_id, iso(c.start), iso(c.end), c.req_id].join(","));
    return [CSV_COLUMNS.join(","), ...rows].join("\n") + "\n";
  }
  /** One line per decision-log event; null fields become empty strings. Used for golden hashes. */
  function eventLines(result) {
    const f = (v) => (v === null || v === undefined ? "" : String(v));
    return result.log.map((e) => [e.seq, e.event, e.req_id, e.sat_id, f(e.station_id), f(iso(e.start)), f(iso(e.end)), f(e.reason)].join("|")).join("\n") + "\n";
  }
  function unfulfilledLines(result) {
    return result.unfulfilled.map((u) => u.req_id + "|" + u.reason).join("\n") + "\n";
  }
  /** Percentage rounded half up to 0.1 using integers only (report._pct10). */
  const pct10 = (n, d) => (d === 0 ? 0.0 : Math.floor((2000 * n + d) / (2 * d)) / 10);

  function metrics(result, requests, stations, params) {
    const placed = new Set(result.contacts.map((c) => c.req_id)), p1 = requests.filter((r) => r.priority === 1);
    const util = {};
    for (const s of stations) util[s.id] = pct10(result.contacts.filter((c) => c.station_id === s.id).reduce((a, c) => a + (c.end - c.start), 0), params.horizon_s);
    const p1Placed = p1.filter((r) => placed.has(r.req_id)).length;
    return {
      requests_total: requests.length, fulfilled: requests.filter((r) => placed.has(r.req_id)).length,
      fulfilled_pct: pct10(requests.filter((r) => placed.has(r.req_id)).length, requests.length),
      priority1_total: p1.length, priority1_fulfilled: p1Placed, priority1_fulfilled_pct: pct10(p1Placed, p1.length),
      utilization_pct: util,
      preemption_count: result.log.filter((e) => e.event === "preempted" && (e.reason || "").startsWith("PREEMPTED_BY")).length,
    };
  }

  return { PRIORITY_WEIGHTED, EARLIEST_START, REASON_CODES, schedule, replan, insert, planCsv, eventLines, unfulfilledLines, metrics, iso, pct10 };
});
