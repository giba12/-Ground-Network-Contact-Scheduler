"""SCH-002: AOS and LOS agree with an independent reference within +/-5 s.

Reference = brute-force 1 s elevation search over the whole horizon (no root finding), for
N41599-POGO and N47933-HULA. The scheduler's passes come from skyfield's find_events.
Notional system · self-directed practice.
"""
from datetime import datetime, timezone

import numpy as np
import pytest
from skyfield.api import wgs84

from src import passes as passmod

TOLERANCE_S = 5
PAIRS = [("N41599", "POGO"), ("N47933", "HULA")]


def reference_intervals(sat, station, ts, start, hours):
    """(aos, los) integer epochs from a 1 s sweep: first and last second at or above the mask."""
    n = int(hours * 3600)
    d = datetime.fromtimestamp(start, timezone.utc)
    t = ts.utc(d.year, d.month, d.day, d.hour, d.minute, d.second + np.arange(n + 1))
    topos = wgs84.latlon(station.lat_deg, station.lon_deg, elevation_m=station.alt_m)
    el = (sat - topos).at(t).altaz()[0].degrees
    up = np.concatenate(([False], el >= station.mask_deg, [False]))
    edges = np.flatnonzero(up[1:] != up[:-1])
    out = []
    for first, after_last in zip(edges[0::2], edges[1::2]):
        aos, los = start + int(first), start + int(after_last) - 1
        if los - aos >= 1:                 # compute_passes drops sub-second passes
            out.append((aos, los))
    return out


@pytest.fixture(scope="module")
def deltas(ctx):
    start, hours = ctx["params"].horizon_start, ctx["run"]["horizon_hours"]
    stations = {s.id: s for s in ctx["stations"]}
    rows = []
    for sat_id, st_id in PAIRS:
        ref = reference_intervals(ctx["sats"][sat_id], stations[st_id], ctx["ts"], start, hours)
        mine = sorted((p for p in ctx["passes"] if p.sat_id == sat_id and p.station_id == st_id),
                      key=lambda p: p.aos)
        rows.append((sat_id, st_id, ref, mine))
    return rows


@pytest.mark.parametrize("idx", range(len(PAIRS)))
def test_SCH_002_pass_count_matches_reference(deltas, idx):
    sat_id, st_id, ref, mine = deltas[idx]
    assert mine, f"{sat_id}-{st_id}: no passes to compare"
    assert len(mine) == len(ref), f"{sat_id}-{st_id}: {len(mine)} passes vs {len(ref)} in the reference"


@pytest.mark.parametrize("idx", range(len(PAIRS)))
def test_SCH_002_aos_los_within_5_s(deltas, idx):
    sat_id, st_id, ref, mine = deltas[idx]
    for n, ((r_aos, r_los), p) in enumerate(zip(ref, mine)):
        assert abs(p.aos - r_aos) <= TOLERANCE_S, f"{sat_id}-{st_id} pass {n}: AOS off by {p.aos - r_aos} s"
        assert abs(p.los - r_los) <= TOLERANCE_S, f"{sat_id}-{st_id} pass {n}: LOS off by {p.los - r_los} s"


def test_SCH_002_record_deltas(deltas, evidence):
    rows, worst = ["pair,pass_index,aos_delta_s,los_delta_s"], 0
    for sat_id, st_id, ref, mine in deltas:
        for n, ((r_aos, r_los), p) in enumerate(zip(ref, mine)):
            da, dl = p.aos - r_aos, p.los - r_los
            worst = max(worst, abs(da), abs(dl))
            rows.append(f"{sat_id}-{st_id},{n},{da},{dl}")
    evidence("sch002_deltas.csv", "\n".join(rows))
    assert worst <= TOLERANCE_S
