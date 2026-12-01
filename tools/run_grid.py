"""Run the verified parameter grid for the presentation. Notional system · self-directed practice.

Grid (brief, "Proposed grid"): mask {0, 5, 10, 15 deg} x turnaround {60, 120, 300 s} x algorithm
{earliest_start, priority_weighted} x scenario {S1, S2, S3} x satellite set {generated, real} = 144 runs.

The 144 `points` use the mask setting configured in run.yaml (terrain mask on, CR-02: max(flat mask, terrain
horizon)). `default_points` are the same for the per-station masks and turnarounds, and `alternate_points`
repeat both with the other setting (flat mask), for comparison.

Also stores, for the default configuration (per-station masks and turnarounds, real satellite set), the
contacts and decision log of both algorithms, so the presentation can replay them side by side.

    python tools/run_grid.py [--out presentation/data/grid.json]

The output has no wall-clock values, so two runs give byte-identical files (SCH-009 style).
"""
import argparse
import dataclasses
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from skyfield.api import Loader  # noqa: E402

from src import config, passes as passmod, report, scheduler, terrain  # noqa: E402
from src.model import EARLIEST_START, PRIORITY_WEIGHTED  # noqa: E402

MASKS = (0, 5, 10, 15)
TURNAROUNDS = (60, 120, 300)
ALGORITHMS = (EARLIEST_START, PRIORITY_WEIGHTED)
SETS = ("generated", "real")
SCENARIOS = ("S1", "S2", "S3")
LABEL = "Notional system · self-directed practice"


def run_scenarios(alg, psl, reqs, stations, run, anomaly, turnaround):
    """Return {scenario: (Result, requests, Params)} for one algorithm and turnaround override."""
    base = dataclasses.replace(config.build_params(run), algorithm=alg, turnaround_s_override=turnaround)
    p2 = dataclasses.replace(config.build_params(run, "S2"), algorithm=alg, turnaround_s_override=turnaround)
    p3 = dataclasses.replace(config.build_params(run, "S3"), algorithm=alg, turnaround_s_override=turnaround)
    s1 = scheduler.schedule(psl, reqs, stations, base)
    s2 = scheduler.replan(s1, psl, reqs, stations, p2)
    s3 = scheduler.insert(s1, psl, reqs, stations, p3, anomaly)
    return {"S1": (s1, reqs, base), "S2": (s2, reqs, p2), "S3": (s3, list(reqs) + [anomaly], p3)}


def point(sat_set, mask, turnaround, alg, scen, res, rq, params, stations, n_passes):
    m = report.metrics(res, rq, stations, params)
    row = {k: m[k] for k in ("requests_total", "fulfilled", "fulfilled_pct", "priority1_total",
                             "priority1_fulfilled", "priority1_fulfilled_pct", "preemption_count",
                             "utilization_pct", "unfulfilled_by_reason")}
    row.update({"satellite_set": sat_set, "mask_deg": mask, "turnaround_s": turnaround,
                "algorithm": alg, "scenario": scen, "passes": n_passes})
    return row


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=os.path.join(ROOT, "config"))
    p.add_argument("--out", default=os.path.join(ROOT, "presentation", "data", "grid.json"))
    p.add_argument("--ephemeris-out", default=os.path.join(ROOT, "presentation", "data", "ephemeris_generated.json"),
                   help="30 s positions of the generated satellite set, for the what-if page")
    a = p.parse_args(argv)

    base_run = config.load_run(a.config)
    stations = config.load_stations(a.config)
    ts = Loader(os.path.join(ROOT, "data")).timescale()
    points, defaults, alternate, detail = [], [], [], {}
    configured = bool(base_run.get("terrain_mask"))
    horizons = terrain.load_horizons(a.config)
    if not horizons:
        raise SystemExit("config/horizons.json is missing; run tools/fetch_dem.py and tools/make_horizons.py")
    for sat_set in SETS:
        run = dict(base_run, satellite_set=sat_set)
        records, _ = config.load_satellite_records(a.config, run)
        sats = passmod.build_satellites(records, ts)
        start = config.build_params(run).horizon_start
        reqs, _ = config.load_requests(a.config, sats.keys())
        anomaly = config.anomaly_request(run, list(sats.keys()))
        if sat_set == "generated":     # the bundle carries the real set's ephemeris; the what-if page needs this one
            tracks = passmod.sample_tracks(sats, ts, start, run["horizon_hours"], base_run["sample_step_s"])
            eph_generated = {"step_s": base_run["sample_step_s"], "horizon_start": start,
                             "satellites": [{"sat_id": f"N{x['NORAD_CAT_ID']}", "name": x["OBJECT_NAME"],
                                             "tracks": tracks[f"N{x['NORAD_CAT_ID']}"]} for x in records]}
        # The configured mask (terrain on: max(flat, terrain horizon), CR-02) is the verified grid; the other
        # setting is run too, for comparison. The mask axis is the flat part; None = per-station masks with the
        # default turnarounds. Satellite geometry is computed once per set and reused for every mask.
        geom = {}
        for on in (configured, not configured):
            for mask in list(MASKS) + [None]:
                psl = passmod.compute_passes(sats, stations, ts, start, run["horizon_hours"], mask,
                                             horizons if on else None, geom)
                for turnaround in ([None] if mask is None else list(TURNAROUNDS)):
                    for alg in ALGORITHMS:
                        out = run_scenarios(alg, psl, reqs, stations, run, anomaly, turnaround)
                        for scen in SCENARIOS:
                            res, rq, params = out[scen]
                            pt = point(sat_set, mask, turnaround, alg, scen, res, rq, params, stations, len(psl))
                            pt["terrain_mask"] = on
                            if on != configured:
                                alternate.append(pt)
                            elif mask is None:
                                defaults.append(pt)
                            else:
                                points.append(pt)
                        if on == configured and mask is None and sat_set == "real":    # both algorithms, for replay
                            detail[alg] = {
                                scen: {"contacts": report.contact_rows(out[scen][0]),
                                       "decision_log": report._event_rows(out[scen][0]),
                                       "unfulfilled": [{"req_id": u.req_id, "reason": u.reason}
                                                       for u in out[scen][0].unfulfilled]}
                                for scen in SCENARIOS}
                print(f"{sat_set} {'terrain' if on else 'flat'} mask {mask}: {len(psl)} passes", file=sys.stderr)

    assert len(points) == len(MASKS) * len(TURNAROUNDS) * len(ALGORITHMS) * len(SCENARIOS) * len(SETS) == 144
    assert len(defaults) == len(ALGORITHMS) * len(SCENARIOS) * len(SETS) == 12 and len(alternate) == 156 and detail
    doc = {"schema_version": 1, "labels": [LABEL], "seed": base_run["seed"],
           "axes": {"mask_deg": list(MASKS), "turnaround_s": list(TURNAROUNDS),
                    "algorithm": list(ALGORITHMS), "scenario": list(SCENARIOS), "satellite_set": list(SETS)},
           "terrain_mask": configured, "points": points, "default_points": defaults, "alternate_points": alternate,
           "default_detail": {"satellite_set": "real", "algorithms": detail}}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(doc, f, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    print(f"wrote {a.out}: {len(points)} grid points", file=sys.stderr)
    with open(a.ephemeris_out, "w") as f:
        json.dump(eph_generated, f, sort_keys=True, separators=(",", ":"))
        f.write("\n")
    print(f"wrote {a.ephemeris_out}: {len(eph_generated['satellites'])} satellites", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
