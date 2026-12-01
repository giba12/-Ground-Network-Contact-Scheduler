"""Compare earliest-start (ES) and priority-weighted (PW) greedy on S1, S2 and S3.

Notional system · self-directed practice.

Reproduces the measured tables in docs/trade.md (sections 2 and 2.1). Everything except `algorithm` is
taken from config/, so both columns see the same passes, requests and scenarios.

    python tools/compare_algorithms.py                      # both satellite sets
    python tools/compare_algorithms.py --set generated      # one set: real | generated | both
    python tools/compare_algorithms.py --runs 100 --json out/compare.json

Runtime is the median of --runs calls of the scheduler alone with passes already computed (the same basis
as SCH-006). It is the only value that varies between runs; every other number is deterministic.
"""
import argparse
import dataclasses
import json
import os
import statistics
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from skyfield.api import Loader  # noqa: E402

from src import config, passes as passmod, report, scheduler, terrain  # noqa: E402
from src.model import EARLIEST_START, PRIORITY_WEIGHTED  # noqa: E402

ALGORITHMS = (EARLIEST_START, PRIORITY_WEIGHTED)
SHORT = {EARLIEST_START: "ES", PRIORITY_WEIGHTED: "PW"}
SCENARIOS = ("S1", "S2", "S3")


def _median_time(fn, runs):
    times = []
    for _ in range(runs):
        t = time.perf_counter()
        result = fn()
        times.append(time.perf_counter() - t)
    return result, statistics.median(times)


def compare(satellite_set, config_dir, runs):
    run = config.load_run(config_dir)
    run["satellite_set"] = satellite_set
    stations = config.load_stations(config_dir)
    records, _ = config.load_satellite_records(config_dir, run)
    ts = Loader(os.path.join(ROOT, "data")).timescale()
    sats = passmod.build_satellites(records, ts)
    base = config.build_params(run)
    psl = passmod.compute_passes(sats, stations, ts, base.horizon_start, run["horizon_hours"],
                                 run.get("mask_deg_override"), terrain.horizons_for(run, config_dir))
    reqs, _ = config.load_requests(config_dir, sats.keys())
    anomaly = config.anomaly_request(run, list(sats.keys()))

    out = {"satellite_set": satellite_set, "passes": len(psl), "terrain_mask": bool(run.get("terrain_mask")), "algorithms": {}}
    for alg in ALGORITHMS:
        p1 = dataclasses.replace(base, algorithm=alg)
        p2 = dataclasses.replace(config.build_params(run, "S2"), algorithm=alg)
        p3 = dataclasses.replace(config.build_params(run, "S3"), algorithm=alg)
        s1, t1 = _median_time(lambda: scheduler.schedule(psl, reqs, stations, p1), runs)
        s2, t2 = _median_time(lambda: scheduler.replan(s1, psl, reqs, stations, p2), runs)
        s3, t3 = _median_time(lambda: scheduler.insert(s1, psl, reqs, stations, p3, anomaly), runs)
        rows = {}
        for name, res, rq, pp, t in (("S1", s1, reqs, p1, t1), ("S2", s2, reqs, p2, t2),
                                      ("S3", s3, list(reqs) + [anomaly], p3, t3)):
            m = report.metrics(res, rq, stations, pp)
            rows[name] = {
                "fulfilled": m["fulfilled"], "total": m["requests_total"], "fulfilled_pct": m["fulfilled_pct"],
                "p1_fulfilled": m["priority1_fulfilled"], "p1_total": m["priority1_total"],
                "p1_pct": m["priority1_fulfilled_pct"], "preemptions": m["preemption_count"],
                "utilization_pct": m["utilization_pct"], "unfulfilled_by_reason": m["unfulfilled_by_reason"],
                "log_events": len(res.log), "runtime_s": t,
            }
        by_id = {r.req_id: r for r in reqs}
        rows["S1_priority1_missed"] = [{"req_id": u.req_id, "reason": u.reason} for u in s1.unfulfilled
                                       if by_id[u.req_id].priority == 1]
        rows["S3_log"] = [{"seq": e.seq, "event": e.event, "req_id": e.req_id, "station": e.station_id,
                           "reason": e.reason} for e in s3.log if e.seq > s1.log[-1].seq
                          and (e.req_id == anomaly.req_id or e.event in ("preempted", "re-placed")
                               or e.reason == "PREEMPTED")]
        out["algorithms"][alg] = rows
    return out


def _cell(r, key):
    if key == "p1":
        return f"{r['p1_pct']} ({r['p1_fulfilled']}/{r['p1_total']})"
    if key == "all":
        return f"{r['fulfilled_pct']} ({r['fulfilled']}/{r['total']})"
    if key == "rt":
        return f"{r['runtime_s']:.4f}"
    return str(r[key])


def render(result):
    a = result["algorithms"]
    head = [f"{SHORT[alg]} {s}" for s in SCENARIOS for alg in ALGORITHMS]
    mask = "terrain mask" if result["terrain_mask"] else "flat mask"
    lines = [f"### satellite_set: {result['satellite_set']} ({result['passes']} passes, {mask})", "",
             "| Measured | " + " | ".join(head) + " |", "|---|" + "---|" * len(head)]
    for label, key in (("Priority-1 fulfilled % ", "p1"), ("All fulfilled %", "all"),
                       ("Runtime, 24 h (s)", "rt"), ("Preemptions", "preemptions"),
                       ("Decision-log events", "log_events")):
        cells = [_cell(a[alg][s], key) for s in SCENARIOS for alg in ALGORITHMS]
        lines.append(f"| {label.strip()} | " + " | ".join(cells) + " |")
    lines.append("")
    for alg in ALGORITHMS:
        missed = ", ".join(f"{m['req_id']} ({m['reason']})" for m in a[alg]["S1_priority1_missed"]) or "none"
        lines.append(f"- {SHORT[alg]} S1 priority-1 requests not fulfilled: {missed}")
    lines += ["", "S3 decision-log excerpt:", "", "| algorithm | seq | event | request | station | reason |",
              "|---|---|---|---|---|---|"]
    for alg in ALGORITHMS:
        for e in a[alg]["S3_log"]:
            lines.append(f"| {SHORT[alg]} | {e['seq']} | {e['event']} | {e['req_id']} | "
                         f"{e['station'] or ''} | {e['reason'] or ''} |")
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--set", choices=["real", "generated", "both"], default="both", dest="which")
    p.add_argument("--config", default=os.path.join(ROOT, "config"))
    p.add_argument("--runs", type=int, default=30, help="timing repeats; the median is reported")
    p.add_argument("--json", metavar="PATH", help="also write the raw results as JSON")
    a = p.parse_args(argv)
    if a.runs < 1:
        p.error("--runs must be at least 1")

    sets = ["real", "generated"] if a.which == "both" else [a.which]
    results = [compare(s, a.config, a.runs) for s in sets]
    print("\n\n".join(render(r) for r in results))
    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        with open(a.json, "w") as f:
            json.dump(results, f, indent=2, sort_keys=True)
            f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
