"""Terrain horizon mask at run time (optional, CR-02). Notional system · self-directed practice.

config/horizons.json holds, per station, the terrain horizon angle at every whole degree of azimuth (clockwise
from north). With `terrain_mask: true` in config/run.yaml the elevation mask of that station at azimuth az is
max(flat mask, horizon(az)). Off by default.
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
