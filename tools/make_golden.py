"""Write the golden file that the JavaScript scheduler port is tested against.

Notional system · self-directed practice.

    python tools/make_golden.py [--out presentation/test/golden.json]

The golden file holds, for every grid point of tools/run_grid.py (144) plus the default configuration of both
satellite sets (12), the scheduler's *inputs* (passes, requests, stations, scenario parameters) and SHA-256
hashes of the *outputs* produced by the Python scheduler:

  csv         SHA-256 of the plan CSV bytes written by report.write_plan_csv (the byte-identical criterion)
  log         SHA-256 of the decision log, one line per event
  unfulfilled SHA-256 of the unfulfilled list with reason codes

It also holds randomized synthetic cases (seeded) that exercise preemption, outage and re-placement far more
than the real grid does: the S1 plan on real data has no preemptions at all.

presentation/test/scheduler.test.js recomputes everything with presentation/scheduler.js and compares.
The output has no wall-clock values, so two runs give byte-identical files.
"""
import argparse
import dataclasses
import hashlib
import json
import os
import random
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from skyfield.api import Loader, wgs84  # noqa: E402

from src import config, passes as passmod, report, scheduler, terrain  # noqa: E402
from src.model import EARLIEST_START, PRIORITY_WEIGHTED, Params, Pass, Request, Station  # noqa: E402

MASKS = (0, 5, 10, 15)
TURNAROUNDS = (60, 120, 300)
ALGORITHMS = (EARLIEST_START, PRIORITY_WEIGHTED)
SCENARIOS = ("S1", "S2", "S3")
SETS = ("generated", "real")
N_FUZZ = 80
FUZZ_SEED = 20261123


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


def event_lines(result):
    f = lambda v: "" if v is None else str(v)
    return "".join("|".join([str(e.seq), e.event, e.req_id, e.sat_id, f(e.station_id), f(report.iso(e.start)),
                             f(report.iso(e.end)), f(e.reason)]) + "\n" for e in result.log) or "\n"


def unfulfilled_lines(result):
    return "".join(f"{u.req_id}|{u.reason}\n" for u in result.unfulfilled) or "\n"


def digest(result):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "plan.csv")
        report.write_plan_csv(path, result)
        with open(path, "rb") as f:
            csv_bytes = f.read()
    return {"csv": sha(csv_bytes), "log": sha(event_lines(result)), "unfulfilled": sha(unfulfilled_lines(result)),
            "contacts": len(result.contacts), "unfulfilled_n": len(result.unfulfilled)}


def run(alg, psl, reqs, stations, params2, params3, base_params, anomaly):
    """S1, S2, S3 results for one algorithm."""
    p1 = dataclasses.replace(base_params, algorithm=alg)
    p2 = dataclasses.replace(params2, algorithm=alg, turnaround_s_override=base_params.turnaround_s_override)
    p3 = dataclasses.replace(params3, algorithm=alg, turnaround_s_override=base_params.turnaround_s_override)
    s1 = scheduler.schedule(psl, reqs, stations, p1)
    return {"S1": s1, "S2": scheduler.replan(s1, psl, reqs, stations, p2),
            "S3": scheduler.insert(s1, psl, reqs, stations, p3, anomaly)}


def pass_row(p):
    return [p.sat_id, p.station_id, p.aos, p.tca, p.los, p.max_el_deg]


def req_row(r):
    return [r.req_id, r.sat_id, r.priority, r.min_duration_s, r.window_start, r.window_end]


# ---- randomized synthetic cases ---------------------------------------------------------------------
def make_fuzz(rng, idx):
    stations = [(f"ST{k}", rng.choice([0, 60, 120, 180, 300])) for k in range(rng.randint(1, 3))]
    sats = [f"SAT{k}" for k in range(rng.randint(2, 4))]
    passes = []
    for sat in sats:
        for st, _ in stations:
            for _ in range(rng.randint(0, 4)):
                aos = rng.randrange(0, 30000)
                los = aos + rng.choice(range(100, 900, 50))
                passes.append([sat, st, aos, (aos + los) // 2, los, 45.0])
    requests = []
    for i in range(rng.randint(6, 26)):
        ws = rng.randrange(0, 28000, 60)
        requests.append([f"R{i + 1:03d}", rng.choice(sats), rng.choice([1, 2, 2, 3, 3, 3]), rng.choice([60, 120, 180, 240, 300]),
                         ws, ws + rng.choice([3600, 7200, 14400, 28800])])
    # Half the time put t_a and t0 exactly on a pass start: contacts often start at AOS, so this probes the
    # "starts before t0" boundary that random times almost never hit.
    on_pass = lambda: rng.choice(passes)[2] if passes and rng.random() < 0.5 else rng.randrange(1000, 30000)
    t_a = on_pass()
    anomaly = ["A001", rng.choice(sats), 1, rng.choice([120, 300]), t_a, t_a + rng.choice([3600, 7200])]
    return {"id": idx, "stations": [{"id": s, "turnaround_s": t} for s, t in stations], "passes": passes, "requests": requests,
            "outage_station": rng.choice(stations)[0], "outage_t0": on_pass(), "anomaly": anomaly,
            "anomaly_t": t_a, "turnaround_override": rng.choice([None, None, 0, 120])}


def run_fuzz(case):
    stations = [Station(s["id"], 0.0, 0.0, 0.0, 0.0, s["turnaround_s"]) for s in case["stations"]]
    psl = [Pass(*p) for p in case["passes"]]
    reqs = [Request(*r) for r in case["requests"]]
    anomaly = Request(*case["anomaly"])
    base = Params(algorithm=PRIORITY_WEIGHTED, horizon_start=0, horizon_s=86400, turnaround_s_override=case["turnaround_override"])
    p2 = Params(algorithm=PRIORITY_WEIGHTED, horizon_start=0, horizon_s=86400, outage_station=case["outage_station"],
                outage_t0=case["outage_t0"])
    p3 = Params(algorithm=PRIORITY_WEIGHTED, horizon_start=0, horizon_s=86400, anomaly_t=case["anomaly_t"])
    return {alg: {k: digest(v) for k, v in run(alg, psl, reqs, stations, p2, p3, base, anomaly).items()} for alg in ALGORITHMS}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=os.path.join(ROOT, "config"))
    p.add_argument("--out", default=os.path.join(ROOT, "presentation", "test", "golden.json"))
    a = p.parse_args(argv)

    base_run = config.load_run(a.config)
    stations = config.load_stations(a.config)
    ts = Loader(os.path.join(ROOT, "data")).timescale()
    sets, cases, sky = {}, [], []
    configured = bool(base_run.get("terrain_mask"))
    horizons = terrain.load_horizons(a.config)
    if not horizons:
        raise SystemExit("config/horizons.json is missing; run tools/fetch_dem.py and tools/make_horizons.py")
    for sat_set in SETS:
        run_cfg = dict(base_run, satellite_set=sat_set)
        records, _ = config.load_satellite_records(a.config, run_cfg)
        sats = passmod.build_satellites(records, ts)
        start = config.build_params(run_cfg).horizon_start
        reqs, _ = config.load_requests(a.config, sats.keys())
        anomaly = config.anomaly_request(run_cfg, list(sats.keys()))
        p2, p3 = config.build_params(run_cfg, "S2"), config.build_params(run_cfg, "S3")
        entry = {"requests": [req_row(r) for r in reqs], "anomaly": req_row(anomaly), "passes": {}}
        geom = {}                  # satellite geometry for the terrain sweeps, reused across masks
        for mask in list(MASKS) + [None]:
            psl = passmod.compute_passes(sats, stations, ts, start, run_cfg["horizon_hours"], mask,
                                         horizons if configured else None, geom)
            entry["passes"]["default" if mask is None else str(mask)] = [pass_row(x) for x in psl]
            for turnaround in ([None] if mask is None else list(TURNAROUNDS)):
                base = dataclasses.replace(config.build_params(run_cfg), turnaround_s_override=turnaround)
                for alg in ALGORITHMS:
                    out = run(alg, psl, reqs, stations, p2, p3, base, anomaly)
                    for scen in SCENARIOS:
                        cases.append({"set": sat_set, "mask": mask, "turnaround": turnaround, "algorithm": alg,
                                      "scenario": scen, **digest(out[scen])})
            print(f"{sat_set} mask {mask}: {len(psl)} passes", file=sys.stderr)
        for mask in list(MASKS) + [None]:      # the other mask setting ("alt_*"), for the browser pass test
            other = passmod.compute_passes(sats, stations, ts, start, run_cfg["horizon_hours"], mask,
                                           None if configured else horizons, geom)
            entry["passes"]["alt_" + ("default" if mask is None else str(mask))] = [pass_row(x) for x in other]
        sets[sat_set] = entry
        if sat_set == "real":      # azimuth/elevation from skyfield for the polar sky plot test (psl = default passes)
            for st in stations:
                mine = sorted((p for p in psl if p.station_id == st.id), key=lambda p: (p.max_el_deg, p.aos))
                for p in (mine[-1], mine[0]):            # the highest and the lowest pass at this station
                    topos = wgs84.latlon(st.lat_deg, st.lon_deg, elevation_m=st.alt_m)
                    epochs = sorted(set(list(range(p.aos, p.los + 1, 60)) + [p.los]))
                    alt, az, _ = (sats[p.sat_id] - topos).at(passmod._times(ts, epochs)).altaz()
                    sky.append({"sat_id": p.sat_id, "station_id": st.id, "aos": p.aos, "los": p.los, "max_el_deg": p.max_el_deg,
                                "samples": [[e, round(float(a), 3), round(float(l), 3)] for e, a, l in zip(epochs, az.degrees, alt.degrees)]})

    rng = random.Random(FUZZ_SEED)
    fuzz = []
    while len(fuzz) < N_FUZZ:
        case = make_fuzz(rng, len(fuzz))
        try:
            case["expect"] = run_fuzz(case)
        except KeyError:        # an unplaced request without a reason code: not a valid case, draw another
            continue
        fuzz.append(case)

    grid_points = sum(1 for c in cases if c["mask"] is not None)
    assert grid_points == len(MASKS) * len(TURNAROUNDS) * len(ALGORITHMS) * len(SCENARIOS) * len(SETS) == 144
    doc = {"schema_version": 1, "labels": ["Notional system · self-directed practice"], "terrain_mask": configured,
           "horizon": {"start": config.build_params(base_run).horizon_start, "seconds": 86400},
           "stations": [{"id": s.id, "turnaround_s": s.turnaround_s} for s in stations],
           "scenarios": {"S2": {"outage_station": p2.outage_station, "outage_t0": p2.outage_t0}, "S3": {"anomaly_t": p3.anomaly_t}},
           "sets": sets, "cases": cases, "fuzz": fuzz, "sky": sky}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(doc, f, sort_keys=True, separators=(",", ":"))
        f.write("\n")
    print(f"wrote {a.out}: {len(cases)} cases ({grid_points} grid points, {len(cases) - grid_points} default), "
          f"{len(fuzz)} randomized cases", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
