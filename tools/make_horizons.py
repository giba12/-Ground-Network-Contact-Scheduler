"""Compute each station's terrain horizon profile into config/horizons.json (optional terrain mask, CR-02).

Notional system · self-directed practice.

    python tools/fetch_dem.py            # once: downloads the elevation tiles into data/dem/
    python tools/make_horizons.py        # tiles -> config/horizons.json

Method: for every whole degree of azimuth, march outwards from the station every 30 m to 20 km, read the terrain
height, and keep the largest angle atan2(h - h0 - d^2/(2R), d) (Earth curvature included, no refraction). The
observer height h0 is the terrain height at the station's published coordinates. Those coordinates are public
reference values, not surveyed antenna positions (under 1 km), so the profile is illustrative.
The output is deterministic for the same tiles.
"""
import argparse
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src import config, dem  # noqa: E402

LABEL = "Notional system · self-directed practice"


def load_station_tiles(dem_dir, station_id, z):
    base = os.path.join(dem_dir, station_id, str(z))
    tiles = {}
    for x in os.listdir(base):
        for fn in os.listdir(os.path.join(base, x)):
            with open(os.path.join(base, x, fn), "rb") as f:
                tiles[(int(x), int(fn.split(".")[0]))] = dem.terrarium_elevation(dem.decode_png(f.read()))
    return tiles


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=os.path.join(ROOT, "config"))
    p.add_argument("--dem", default=os.path.join(ROOT, "data", "dem"))
    p.add_argument("--out", default=os.path.join(ROOT, "config", "horizons.json"))
    a = p.parse_args(argv)

    manifest = json.load(open(os.path.join(a.dem, "manifest.json")))
    stations, out = config.load_stations(a.config), {}
    for st in stations:
        m = manifest[st.id]
        mosaic = dem.Mosaic(load_station_tiles(a.dem, st.id, m["zoom"]), m["zoom"])
        h0 = float(mosaic.sample(st.lat_deg, st.lon_deg))
        az, hor = dem.horizon_profile(mosaic.sample, st.lat_deg, st.lon_deg, h0, radius_km=m["radius_km"])
        out[st.id] = {"horizon_deg": [round(float(v), 2) for v in hor], "site_height_m": round(h0, 1), "configured_alt_m": st.alt_m,
                      "zoom": m["zoom"], "radius_km": m["radius_km"], "tiles": m["tiles"], "sources": m["sources"]}
        flat = st.mask_deg
        print(f"{st.id}: site height {h0:.0f} m (configured {st.alt_m:.0f} m); horizon {hor.min():.1f} to {hor.max():.1f} deg; "
              f"{100 * np.mean(hor > flat):.0f} % of azimuths above the {flat:.0f} deg flat mask", file=sys.stderr)
    doc = {"schema_version": 1, "label": LABEL, "az_step_deg": 1.0,
           "source": "AWS Terrain Tiles (terrarium), https://registry.opendata.aws/terrain-tiles/; see data/MANIFEST.md",
           "method": "max over 50 m to radius of atan2(h - h0 - d^2/(2R), d); no refraction; h0 = terrain height at the published station coordinates",
           "stations": out}
    with open(a.out, "w") as f:
        json.dump(doc, f, sort_keys=True, separators=(",", ":"))
        f.write("\n")
    print(f"wrote {a.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
