"""Terrain horizon mask at run time (CR-02, approved 2026-11-30). Notional system · self-directed practice.

config/horizons.json holds, per station, the terrain horizon angle at every whole degree of azimuth (clockwise
from north). With `terrain_mask: true` in config/run.yaml (the configured default) the elevation mask of a station
at azimuth az is max(flat mask, horizon(az)). Set it to false for the flat-mask comparison runs.
"""
import json
import os

import numpy as np


def load_horizons(config_dir):
    """{station_id: np.array of horizon angles (deg), one per az_step_deg}; empty if there is no file."""
    path = os.path.join(config_dir, "horizons.json")
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        doc = json.load(f)
    return {sid: np.array(s["horizon_deg"], dtype=np.float64) for sid, s in doc["stations"].items()}


def horizons_for(run, config_dir):
    """The horizons that apply to a run: the profiles when `terrain_mask` is true in run.yaml, else None.

    A run configured for terrain without a horizons file is an error, never a silent fall back to the flat mask.
    """
    if not run.get("terrain_mask"):
        return None
    horizons = load_horizons(config_dir)
    if not horizons:
        raise FileNotFoundError(f"terrain_mask is true but {os.path.join(config_dir, 'horizons.json')} is missing; "
                                "run tools/fetch_dem.py and tools/make_horizons.py")
    return horizons


def horizon_at(profile, az_deg):
    """Horizon angle at the given azimuth(s): linear interpolation, periodic over 360 degrees."""
    step = 360.0 / len(profile)
    x = np.asarray(az_deg, dtype=np.float64) % 360.0 / step
    i = np.floor(x).astype(int) % len(profile)
    t = x - np.floor(x)
    return profile[i] * (1.0 - t) + profile[(i + 1) % len(profile)] * t


def mask_at(flat_mask_deg, profile, az_deg):
    """Elevation mask (deg) of a station at the given azimuth(s) with the terrain horizon applied."""
    return np.maximum(float(flat_mask_deg), horizon_at(profile, az_deg))
