"""Mini A CLI. Notional system · self-directed practice.

    python -m src.cli passes   --config config --out out     pass counts and smoke checks
    python -m src.cli schedule --config config --out out     S1 plan
    python -m src.cli outage   --config config --out out     S1 plus S2 (outage replan)
    python -m src.cli all      --config config --out out     S1, S2, S3, plan CSVs, bundle.json
"""
import argparse
import json
import os
import sys
import time
from collections import Counter

from skyfield.api import Loader

from . import config, passes as passmod, report, scheduler, terrain

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # project root: data/ and trace/ live here


def _context(config_dir):
    run = config.load_run(config_dir)
    stations = config.load_stations(config_dir)
    records, sat_info = config.load_satellite_records(config_dir, run)
    ts = Loader(os.path.join(ROOT, "data")).timescale()
    sats = passmod.build_satellites(records, ts)
    params = config.build_params(run)
    mask = run.get("mask_deg_override")
    horizons = terrain.horizons_for(run, config_dir)     # CR-02: max(flat mask, terrain horizon) when configured
    psl = passmod.compute_passes(sats, stations, ts, params.horizon_start, run["horizon_hours"], mask, horizons)
    requests, _doc = config.load_requests(config_dir, sats.keys())
    return run, stations, records, sat_info, ts, sats, params, psl, requests


def cmd_passes(config_dir, out_dir):
    run, stations, records, sat_info, ts, sats, params, psl, requests = _context(config_dir)
    c = Counter(p.station_id for p in psl)
    print(f"satellite set: {run['satellite_set']} ({len(sats)} satellites), passes: {len(psl)}")
    override = run.get("mask_deg_override")
    for st in stations:
        mask = st.mask_deg if override is None else override
        print(f"  {st.id}: {c[st.id]} passes, {c[st.id] / len(sats):.1f} per satellite per day "
              f"(mask {mask}°{' with the terrain horizon' if run.get('terrain_mask') else ''})")
    print("expected: POGO about 11-14, BOSS and HULA about 2-4 per satellite per day")


def _summary(name, result, requests, stations, params):
    m = report.metrics(result, requests, stations, params)
    print(f"{name}: fulfilled {m['fulfilled']}/{m['requests_total']} ({m['fulfilled_pct']}%), "
          f"priority-1 {m['priority1_fulfilled']}/{m['priority1_total']} ({m['priority1_fulfilled_pct']}%), "
          f"preemptions {m['preemption_count']}, utilization {m['utilization_pct']}, "
          f"unfulfilled {m['unfulfilled_by_reason']}")
    return m


def run_scenarios(config_dir, out_dir, which=("S1", "S2", "S3")):
    run, stations, records, sat_info, ts, sats, p1, psl, requests = _context(config_dir)
    os.makedirs(out_dir, exist_ok=True)
    results, summaries, timing = {}, {}, {}
    sat_ids = list(sats.keys())

    t = time.perf_counter()
    results["S1"] = scheduler.schedule(psl, requests, stations, p1)
    timing["S1_schedule_s"] = time.perf_counter() - t
    summaries["S1"] = _summary("S1", results["S1"], requests, stations, p1)

    anomaly = None
    if "S2" in which:
        p2 = config.build_params(run, "S2")
        t = time.perf_counter()
        results["S2"] = scheduler.replan(results["S1"], psl, requests, stations, p2)
        timing["S2_replan_s"] = time.perf_counter() - t
        summaries["S2"] = _summary("S2", results["S2"], requests, stations, p2)
        summaries["S2"]["outage"] = report.outage_summary(results["S1"], results["S2"], p2)
        print(f"S2: outage {summaries['S2']['outage']}  replan time {timing['S2_replan_s']:.4f} s (limit 10 s)")
    if "S3" in which:
        p3 = config.build_params(run, "S3")
        anomaly = config.anomaly_request(run, sat_ids)
        t = time.perf_counter()
        results["S3"] = scheduler.insert(results["S1"], psl, requests, stations, p3, anomaly)
        timing["S3_insert_s"] = time.perf_counter() - t
        summaries["S3"] = _summary("S3", results["S3"], list(requests) + [anomaly], stations, p3)
        a = anomaly.req_id
        placed = next((c for c in results["S3"].contacts if c.req_id == a), None)
        print(f"S3: anomaly {a} -> {placed if placed else 'rejected: ' + next(u.reason for u in results['S3'].unfulfilled if u.req_id == a)}")

    for k, res in results.items():
        report.write_plan_csv(os.path.join(out_dir, f"plan_{k}.csv"), res)
    if set(which) == {"S1", "S2", "S3"}:
        rvtm_path = os.path.join(ROOT, "trace", "rvtm.csv")
        rvtm_rows = report.read_rvtm(rvtm_path)
        if not rvtm_rows:
            print(f"warning: {rvtm_path} is missing or empty, so bundle.json carries no RVTM rows; "
                  "run python run_all.py (or pytest and tools/make_rvtm.py) first", file=sys.stderr)
        tracks = passmod.sample_tracks(sats, ts, p1.horizon_start, run["horizon_hours"], run["sample_step_s"])
        report.write_bundle(
            os.path.join(out_dir, "bundle.json"), run=run, sat_info=sat_info, records=records,
            tle=passmod.tle_lines(sats), requests=requests, anomaly=anomaly, passes_=psl,
            tracks=tracks, results=results, summaries=summaries, stations=stations, params=p1,
            rvtm_rows=rvtm_rows)
    with open(os.path.join(out_dir, "timing.json"), "w") as f:
        json.dump(timing, f, indent=2, sort_keys=True)
    print(f"wrote plan CSVs{' and bundle.json' if set(which) == {'S1', 'S2', 'S3'} else ''} to {out_dir}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m src.cli", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["passes", "schedule", "outage", "all"])
    p.add_argument("--config", default=os.path.join(ROOT, "config"))
    p.add_argument("--out", default=os.path.join(ROOT, "out"))
    a = p.parse_args(argv)
    if a.command == "passes":
        cmd_passes(a.config, a.out)
    elif a.command == "schedule":
        run_scenarios(a.config, a.out, ("S1",))
    elif a.command == "outage":
        run_scenarios(a.config, a.out, ("S1", "S2"))
    else:
        run_scenarios(a.config, a.out)


if __name__ == "__main__":
    main()
