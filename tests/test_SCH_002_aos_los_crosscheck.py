"""SCH-002: AOS and LOS agree with an independent reference within +/-5 s.

Reference = a brute-force 1 s search that shares no geometry code with the scheduler: the satellite position is
taken in the Earth-fixed frame, and elevation and azimuth are computed here from WGS84 station coordinates
(local east, north, up). With the terrain mask configured (CR-02) the reference also interpolates the horizon
profile itself (numpy.interp). Checked for N41599-POGO (where the terrain matters) and N47933-HULA.
Notional system · self-directed practice.
"""
from datetime import datetime, timezone

import numpy as np
import pytest
from skyfield.framelib import itrs

TOLERANCE_S = 5
PAIRS = [("N41599", "POGO"), ("N47933", "HULA")]
WGS84_A_KM, WGS84_E2 = 6378.137, 0.00669437999014


def own_elevation_azimuth(sat, station, t):
    """Elevation and azimuth (deg) from first principles; no skyfield topocentric code."""
    lat, lon = np.radians(station.lat_deg), np.radians(station.lon_deg)
    n = WGS84_A_KM / np.sqrt(1 - WGS84_E2 * np.sin(lat) ** 2)
    h = station.alt_m / 1000.0
    origin = np.array([(n + h) * np.cos(lat) * np.cos(lon), (n + h) * np.cos(lat) * np.sin(lon),
                       (n * (1 - WGS84_E2) + h) * np.sin(lat)])
    east = np.array([-np.sin(lon), np.cos(lon), 0.0])
    north = np.array([-np.sin(lat) * np.cos(lon), -np.sin(lat) * np.sin(lon), np.cos(lat)])
    up = np.array([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)])
    d = sat.at(t).frame_xyz(itrs).km - origin[:, None]
    e, nn, u = east @ d, north @ d, up @ d
    return np.degrees(np.arctan2(u, np.hypot(e, nn))), np.degrees(np.arctan2(e, nn)) % 360.0


def reference_intervals(sat, station, ts, start, hours, profile):
    """(aos, los) integer epochs: first and last second of each run at or above the mask."""
    n = int(hours * 3600)
    d = datetime.fromtimestamp(start, timezone.utc)
    t = ts.utc(d.year, d.month, d.day, d.hour, d.minute, d.second + np.arange(n + 1))
    el, az = own_elevation_azimuth(sat, station, t)
    mask = np.full_like(el, station.mask_deg)
    if profile is not None:
        grid = np.arange(len(profile) + 1) * (360.0 / len(profile))
        mask = np.maximum(mask, np.interp(az, grid, np.append(profile, profile[0])))
    up = np.concatenate(([False], el >= mask, [False]))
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
        profile = ctx["horizons"][st_id] if ctx["horizons"] else None
        ref = reference_intervals(ctx["sats"][sat_id], stations[st_id], ctx["ts"], start, hours, profile)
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
