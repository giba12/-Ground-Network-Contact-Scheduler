"""Metrics and export: plan CSV and bundle.json. Notional system · self-directed practice.

Output is stable: ISO-8601 UTC strings ending in Z, sorted keys, LF newlines, integer-based
percentages (rounded half up to 0.1). The plan CSV and the bundle contacts come from the same rows.
No wall-clock value is written to the bundle (SCH-009); timings go to out/timing.json.
"""
import csv
import json
import os
import subprocess
from datetime import datetime, timezone

LABEL = "Notional system · self-directed practice"
STATION_NOTE = ("Station coordinates are public reference data for Satellite Control Network sites "
                "(CR-01), not surveyed antenna positions. Flat mask, turnaround, single antenna and "
                "requests are notional; the terrain horizon (CR-02) is computed from public elevation data "
                "around those coordinates and is illustrative.")
CSV_COLUMNS = ["satellite", "station", "start", "end", "request_id"]


def iso(e):
    return datetime.fromtimestamp(e, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if e is not None else None


def contact_rows(result):
    """The rows shared by the plan CSVs (plan_S1.csv ...) and bundle.json."""
    return [{"satellite": c.sat_id, "station": c.station_id, "start": iso(c.start),
             "end": iso(c.end), "request_id": c.req_id} for c in result.contacts]


def write_plan_csv(path, result):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(contact_rows(result))


def _pct10(n, d):
    """n/d as a percentage rounded half up to 0.1, using integers only."""
    return 0.0 if d == 0 else ((2000 * n + d) // (2 * d)) / 10


def metrics(result, requests, stations, params):
    by_id = {r.req_id: r for r in requests}
    placed = {c.req_id for c in result.contacts}
    p1 = [r for r in requests if r.priority == 1]
    util = {}
    for st in stations:
        secs = sum(c.end - c.start for c in result.contacts if c.station_id == st.id)
        util[st.id] = _pct10(secs, params.horizon_s)
    by_reason = {}
    for u in result.unfulfilled:
        by_reason[u.reason] = by_reason.get(u.reason, 0) + 1
    return {
        "requests_total": len(requests),
        "fulfilled": len(placed & set(by_id)),
        "fulfilled_pct": _pct10(len(placed & set(by_id)), len(requests)),
        "priority1_total": len(p1),
        "priority1_fulfilled": sum(1 for r in p1 if r.req_id in placed),
        "priority1_fulfilled_pct": _pct10(sum(1 for r in p1 if r.req_id in placed), len(p1)),
        "utilization_pct": util,
        "preemption_count": sum(1 for e in result.log
                                if e.event == "preempted" and (e.reason or "").startswith("PREEMPTED_BY")),
        "unfulfilled": [{"req_id": u.req_id, "reason": u.reason} for u in result.unfulfilled],
        "unfulfilled_by_reason": dict(sorted(by_reason.items())),
    }


def outage_summary(base, replanned, params):
    """S2: how many contacts moved or were lost after t0. The replan time limit is 10 s (SCH-006).

    `moved` and `lost` cover every base contact the replan could change: those starting at or after t0, and a
    contact in progress on the failed station at t0, which replan() aborts and returns to the queue.
    """
    t0, fs = params.outage_t0, params.outage_station
    after = [c for c in base.contacts if c.start >= t0]
    aborted = [c for c in base.contacts if c.station_id == fs and c.start < t0 < c.end]
    changeable = {c.req_id: c for c in after + aborted}
    new = {c.req_id: c for c in replanned.contacts}
    affected = sum(1 for c in base.contacts if c.station_id == fs and c.end > t0)
    return {
        "station": fs, "t0": iso(t0),
        "contacts_after_t0_in_base_plan": len(after),
        "affected_by_outage": affected,
        "moved": sum(1 for r, c in changeable.items() if r in new and new[r] != c),
        "lost": sum(1 for r in changeable if r not in new),
        "replan_time_limit_s": 10,
    }


def _event_rows(result):
    return [{"seq": e.seq, "event": e.event, "req_id": e.req_id, "sat_id": e.sat_id,
             "station_id": e.station_id, "start": iso(e.start), "end": iso(e.end), "reason": e.reason}
            for e in result.log]


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _git_commit():
    """Short commit of the project repository, whatever the current directory is."""
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                              text=True, check=True, cwd=ROOT).stdout.strip()
    except Exception:
        return "unknown"


def write_bundle(path, *, run, sat_info, records, tle, requests, anomaly, passes_, tracks,
                 results, summaries, stations, params, rvtm_rows):
    """results/summaries: dicts keyed by 'S1', 'S2', 'S3'."""
    sats_meta = [{"sat_id": f"N{r['NORAD_CAT_ID']}", "name": r["OBJECT_NAME"],
                  "norad_id": r["NORAD_CAT_ID"], "epoch": r["EPOCH"],
                  "tle": tle[f"N{r['NORAD_CAT_ID']}"]} for r in records]
    all_reqs = {"S1": requests, "S2": requests, "S3": list(requests) + [anomaly]}
    bundle = {
        "schema_version": 1,
        "meta": {
            "labels": [LABEL],
            "station_reference_data_note": STATION_NOTE,
            "satellite_set": sat_info,
            "satellites": sats_meta,
            "stations": [{"id": s.id, "lat_deg": s.lat_deg, "lon_deg": s.lon_deg, "alt_m": s.alt_m,
                          "mask_deg": s.mask_deg, "turnaround_s": s.turnaround_s} for s in stations],
            "seed": run["seed"],
            "git_commit": _git_commit(),
            "horizon_start": iso(params.horizon_start),
            "horizon_hours": run["horizon_hours"],
            "ephemeris_step_s": run["sample_step_s"],
            "grid_point": {"algorithm": run["algorithm"],
                           "mask_deg_override": run.get("mask_deg_override"),
                           "turnaround_s_override": run.get("turnaround_s_override"),
                           "terrain_mask": bool(run.get("terrain_mask", False)),
                           "satellite_set": run["satellite_set"]},
            "scenarios": run.get("scenarios", {}),
            "replan_time_limit_s": 10,
        },
        "ephemeris": tracks,
        "passes": [{"sat_id": p.sat_id, "station_id": p.station_id, "aos": iso(p.aos), "tca": iso(p.tca),
                    "los": iso(p.los), "max_el_deg": p.max_el_deg} for p in passes_],
        "requests": {k: [{"req_id": r.req_id, "sat_id": r.sat_id, "priority": r.priority,
                          "min_duration_s": r.min_duration_s, "window_start": iso(r.window_start),
                          "window_end": iso(r.window_end)} for r in v] for k, v in all_reqs.items()},
        "contacts": {k: contact_rows(v) for k, v in results.items()},
        "decision_log": {k: _event_rows(v) for k, v in results.items()},
        "metrics": {k: dict(m) for k, m in summaries.items()},
        "rvtm": rvtm_rows,
    }
    with open(path, "w") as f:
        json.dump(bundle, f, sort_keys=True, ensure_ascii=False, indent=None, separators=(",", ":"))
        f.write("\n")


def read_rvtm(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))
