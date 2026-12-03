"""Shared fixtures. Notional system · self-directed practice.

Heavy work (pass computation and the S1-S3 scenarios) is done once per session and shared.
All paths are absolute, so the tests do not depend on the working directory.
"""
import os
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from skyfield.api import Loader  # noqa: E402

from src import config, passes as passmod, scheduler, terrain  # noqa: E402

CONFIG_DIR = os.path.join(ROOT, "config")
EVIDENCE_DIR = os.path.join(ROOT, "trace", "evidence")


@pytest.fixture(autouse=True)
def _cwd_is_project_root(monkeypatch):
    """Tests write relative paths (trace/evidence/...) and expect the project root as working directory."""
    monkeypatch.chdir(ROOT)


@pytest.fixture(scope="session")
def evidence():
    """evidence(name, text): write a file under trace/evidence/ (the RVTM evidence column).

    Functions that only write evidence are named test_evidence_* and not test_SCH_*, so the RVTM does not count
    them as verification tests: they assert nothing."""
    os.makedirs(EVIDENCE_DIR, exist_ok=True)

    def write(name, text):
        with open(os.path.join(EVIDENCE_DIR, name), "w", newline="\n") as f:
            f.write(text if text.endswith("\n") else text + "\n")
        return os.path.join("trace", "evidence", name)

    return write


@pytest.fixture(scope="session")
def ctx():
    """The real-data context as configured (terrain mask on): stations, satellites, passes, 80 requests."""
    run = config.load_run(CONFIG_DIR)
    stations = config.load_stations(CONFIG_DIR)
    records, sat_info = config.load_satellite_records(CONFIG_DIR, run)
    ts = Loader(os.path.join(ROOT, "data")).timescale()
    sats = passmod.build_satellites(records, ts)
    params = config.build_params(run)
    horizons = terrain.horizons_for(run, CONFIG_DIR)
    psl = passmod.compute_passes(sats, stations, ts, params.horizon_start, run["horizon_hours"],
                                 run.get("mask_deg_override"), horizons)
    requests, _ = config.load_requests(CONFIG_DIR, sats.keys())
    return {"run": run, "stations": stations, "records": records, "sat_info": sat_info, "ts": ts,
            "sats": sats, "params": params, "passes": psl, "requests": requests, "horizons": horizons}


@pytest.fixture(scope="session")
def flat_passes(ctx):
    """The same inputs with the flat mask only (no terrain), for comparison tests."""
    return passmod.compute_passes(ctx["sats"], ctx["stations"], ctx["ts"], ctx["params"].horizon_start,
                                  ctx["run"]["horizon_hours"], ctx["run"].get("mask_deg_override"))


@pytest.fixture(scope="session")
def scen(ctx):
    """S1, S2 and S3 results, with the request lists each one was scheduled against."""
    run, stations, psl, reqs = ctx["run"], ctx["stations"], ctx["passes"], ctx["requests"]
    p1 = ctx["params"]
    p2 = config.build_params(run, "S2")
    p3 = config.build_params(run, "S3")
    anomaly = config.anomaly_request(run, list(ctx["sats"].keys()))

    s1 = scheduler.schedule(psl, reqs, stations, p1)
    t = time.perf_counter()
    s2 = scheduler.replan(s1, psl, reqs, stations, p2)
    replan_s = time.perf_counter() - t
    s3 = scheduler.insert(s1, psl, reqs, stations, p3, anomaly)
    return {
        "p1": p1, "p2": p2, "p3": p3, "anomaly": anomaly, "replan_s": replan_s,
        "results": {"S1": s1, "S2": s2, "S3": s3},
        "requests": {"S1": reqs, "S2": reqs, "S3": list(reqs) + [anomaly]},
        "params": {"S1": p1, "S2": p2, "S3": p3},
    }
