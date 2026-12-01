"""SCH-001 and SCH-002 with the terrain mask (change note CR-02, approved 2026-11-30, the configured default).

Notional system · self-directed practice.

Covers: the PNG tile decoder and terrarium elevation, the horizon computation on a synthetic wall, the horizons
file, and the terrain-aware passes (every second above the azimuth-dependent mask, never more visibility than the
flat mask, and agreement with the flat-mask path when the terrain is flat).
"""
import json
import os
import struct
import zlib

import numpy as np
import pytest

from conftest import CONFIG_DIR, ROOT
from src import dem, passes as passmod, terrain


# ---- PNG decoder, against an independent encoder written here --------------------------------------------
def _png(rgb, filters):
    """Encode an (h, w, 3) uint8 image with the given PNG filter type for each row (reference implementation)."""
    h, w, _ = rgb.shape
    bpp, raw, prev = 3, b"", np.zeros(w * 3, dtype=int)
    for y in range(h):
        cur, ft, out = rgb[y].reshape(-1).astype(int), filters[y % len(filters)], []
        for i in range(w * 3):
            a = cur[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            pred = {0: 0, 1: a, 2: b, 3: (a + b) // 2}.get(ft)
            if ft == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
            out.append((cur[i] - pred) % 256)
        raw += bytes([ft]) + bytes(out)
        prev = cur
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def test_SCH_001_terrain_png_decoder_handles_all_filter_types():
    rng = np.random.default_rng(1)
    img = rng.integers(0, 256, size=(11, 9, 3), dtype=np.uint8)
    for filters in ([0], [1], [2], [3], [4], [0, 1, 2, 3, 4]):
        assert np.array_equal(dem.decode_png(_png(img, filters)), img), filters


def test_SCH_001_terrain_terrarium_elevation_formula():
    rgb = np.array([[[128, 0, 0], [128, 100, 128], [127, 255, 255]]], dtype=np.uint8)      # 0 m, 100.5 m, about -0.004 m
    assert dem.terrarium_elevation(rgb)[0].tolist() == pytest.approx([0.0, 100.5, -1 / 256], abs=1e-9)


def test_SCH_001_terrain_mosaic_samples_pixel_centres_and_interpolates():
    a, b = np.full((256, 256), 10.0), np.full((256, 256), 30.0)
    m = dem.Mosaic({(5, 7): a, (6, 7): b}, 3)
    x, y = 5 * 256 + 100.5, 7 * 256 + 100.5                                  # centre of a pixel in the first tile
    lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * y / (256 * 8)))))
    lon = x / (256 * 8) * 360 - 180
    assert float(m.sample(lat, lon)) == pytest.approx(10.0)
    xs = 6 * 256 - 0.5 + 0.5                                                 # halfway between the last pixel of tile 1 and the first of tile 2
    lon2 = (xs) / (256 * 8) * 360 - 180
    assert float(m.sample(lat, lon2)) == pytest.approx(20.0)
    assert np.isnan(m.sample(lat, lon - 30.0))                               # outside the tiles


def test_SCH_001_terrain_horizon_of_a_wall():
    """A 100 m wall 1 km north of an observer at the same height: about 5.7 degrees to the north, none east or south."""
    lat0, lon0 = 40.0, -100.0
    wall_lat = lat0 + np.degrees(1000.0 / dem.EARTH_R_M)
    sample = lambda lat, lon: np.where(np.asarray(lat) >= wall_lat, 100.0, 0.0)
    az, hor = dem.horizon_profile(sample, lat0, lon0, 0.0, radius_km=5.0)

    def expected(wall_m):
        """The wall is first seen at the first sample at or beyond it (50 m, then every 30 m), with Earth's curvature."""
        d = 50.0 + 30.0 * np.ceil((wall_m - 50.0) / 30.0)
        return np.degrees(np.arctan2(100.0 - d ** 2 / (2 * dem.EARTH_R_M), d))
    assert hor[0] == pytest.approx(expected(1000.0), abs=0.02)             # 5.65 deg: the 30 m step costs about 0.06 deg here
    assert hor[45] == pytest.approx(expected(1000.0 / np.cos(np.radians(45))), abs=0.1)
    assert hor[90] < 0.1 and hor[180] < 0.1 and hor[270] < 0.1


def test_SCH_001_terrain_horizon_interpolation_is_periodic():
    prof = np.array([0.0, 10.0, 0.0, 0.0])                                  # 90 degree spacing
    assert terrain.horizon_at(prof, 45.0) == pytest.approx(5.0)
    assert terrain.horizon_at(prof, 315.0) == pytest.approx(0.0)
    assert terrain.horizon_at(prof, 360.0 + 90.0) == pytest.approx(10.0)
    assert terrain.mask_at(5.0, prof, 90.0) == pytest.approx(10.0) and terrain.mask_at(12.0, prof, 90.0) == pytest.approx(12.0)


# ---- the horizons file -----------------------------------------------------------------------------------
def test_SCH_001_terrain_horizons_file_is_complete_and_sane():
    with open(os.path.join(CONFIG_DIR, "horizons.json")) as f:
        doc = json.load(f)
    assert set(doc["stations"]) == {"POGO", "BOSS", "HULA"} and doc["az_step_deg"] == 1.0
    for sid, s in doc["stations"].items():
        h = np.array(s["horizon_deg"])
        assert len(h) == 360 and np.isfinite(h).all() and h.min() > -10 and h.max() < 45, sid
        assert s["sources"] and s["tiles"] > 0


def test_SCH_001_terrain_site_height_agrees_with_the_independent_usgs_value_at_boss():
    """data/MANIFEST.md records 163.567 m from the USGS Elevation Point Query Service for New Boston."""
    with open(os.path.join(CONFIG_DIR, "horizons.json")) as f:
        boss = json.load(f)["stations"]["BOSS"]
    assert abs(boss["site_height_m"] - 163.567) < 6.0, boss["site_height_m"]


# ---- terrain-aware passes ----------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def terrain_passes(ctx):
    horizons = terrain.load_horizons(CONFIG_DIR)
    return passmod.compute_passes(ctx["sats"], ctx["stations"], ctx["ts"], ctx["params"].horizon_start,
                                  ctx["run"]["horizon_hours"], None, horizons)


def _pair_lists(passes):
    out = {}
    for p in passes:
        out.setdefault((p.sat_id, p.station_id), []).append(p)
    return out


def test_SCH_001_terrain_is_configured_and_applied_to_the_scheduler_passes(ctx, terrain_passes):
    """The approved default: terrain_mask is on in run.yaml and the passes the scheduler receives use it."""
    assert ctx["run"]["terrain_mask"] is True and ctx["horizons"]
    assert ctx["passes"] == terrain_passes


def test_SCH_001_terrain_a_missing_horizons_file_is_an_error_not_a_silent_flat_mask(tmp_path):
    assert terrain.horizons_for({"terrain_mask": False}, str(tmp_path)) is None
    with pytest.raises(FileNotFoundError):
        terrain.horizons_for({"terrain_mask": True}, str(tmp_path))


def test_SCH_001_terrain_mask_never_adds_visibility(ctx, flat_passes, terrain_passes):
    """Each terrain pass lies inside a flat-mask pass of the same pair, and the total visible time cannot grow."""
    flat = _pair_lists(flat_passes)
    for p in terrain_passes:
        assert any(f.aos - 1 <= p.aos and p.los <= f.los + 1 for f in flat[(p.sat_id, p.station_id)]), p
    for sid in ("POGO", "BOSS", "HULA"):
        t = sum(p.los - p.aos for p in terrain_passes if p.station_id == sid)
        f = sum(p.los - p.aos for p in flat_passes if p.station_id == sid)
        assert t <= f + 40, (sid, t, f)             # a few seconds of slack for the two methods' AOS/LOS rounding


def test_SCH_001_terrain_no_sample_below_the_azimuth_dependent_mask(ctx, terrain_passes):
    horizons = terrain.load_horizons(CONFIG_DIR)
    stations = {s.id: s for s in ctx["stations"]}
    checked = 0
    for p in [x for x in terrain_passes if x.station_id == "POGO"]:          # POGO is where the terrain bites
        st = stations[p.station_id]
        epochs = list(range(p.aos, p.los + 1))
        alt, az, _ = (ctx["sats"][p.sat_id] - passmod._topos(st)).at(passmod._times(ctx["ts"], epochs)).altaz()
        mask = terrain.mask_at(st.mask_deg, horizons[st.id], az.degrees)
        assert (alt.degrees >= mask - 1e-9).all(), p
        checked += len(epochs)
    assert checked > 10000


def test_SCH_001_terrain_the_terrain_is_actually_applied_at_pogo(flat_passes, terrain_passes):
    """At least one POGO pass is shorter than its flat-mask counterpart: the mask is not silently ignored."""
    flat = {(p.sat_id, p.aos): p for p in flat_passes if p.station_id == "POGO"}
    shorter = [p for p in terrain_passes if p.station_id == "POGO"
               and any(f.aos - 1 <= p.aos and p.los <= f.los + 1 and (p.los - p.aos) < (f.los - f.aos) - 2 for f in flat.values() if f.sat_id == p.sat_id)]
    assert shorter


def test_SCH_002_terrain_sweep_matches_the_event_finder_when_the_terrain_is_flat(ctx, flat_passes):
    """The terrain path (1 s sweep) and the flat path (root finding) agree to the second on a flat horizon."""
    flat_zero = {s.id: np.zeros(360) for s in ctx["stations"]}
    sweep = passmod.compute_passes(ctx["sats"], [s for s in ctx["stations"] if s.id in ("BOSS", "HULA")], ctx["ts"],
                                   ctx["params"].horizon_start, ctx["run"]["horizon_hours"], None, flat_zero)
    ref = [p for p in flat_passes if p.station_id in ("BOSS", "HULA")]
    a, b = _pair_lists(sweep), _pair_lists(ref)
    assert a.keys() == b.keys() and len(sweep) == len(ref)
    worst = 0
    for k in a:
        assert len(a[k]) == len(b[k]), k
        for x, y in zip(a[k], b[k]):
            worst = max(worst, abs(x.aos - y.aos), abs(x.los - y.los))
    assert worst <= 1, worst


def test_SCH_001_terrain_a_constant_profile_equals_a_flat_mask_of_that_value(ctx):
    sts = [s for s in ctx["stations"] if s.id == "BOSS"]
    const = {"BOSS": np.full(360, 20.0)}
    a = passmod.compute_passes(ctx["sats"], sts, ctx["ts"], ctx["params"].horizon_start, 24, 0, const)
    b = passmod.compute_passes(ctx["sats"], sts, ctx["ts"], ctx["params"].horizon_start, 24, 20)
    assert len(a) == len(b)
    assert max(max(abs(x.aos - y.aos), abs(x.los - y.los)) for x, y in zip(a, b)) <= 1


def test_SCH_001_terrain_passes_use_plain_python_numbers(terrain_passes):
    """Plan files and JSON must not see numpy integers (a bug found while writing the golden file)."""
    for p in terrain_passes:
        assert type(p.aos) is int and type(p.tca) is int and type(p.los) is int and type(p.max_el_deg) is float
