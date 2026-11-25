"""Download the elevation tiles around each station (for the optional terrain mask, CR-02).

Notional system · self-directed practice.

    python tools/fetch_dem.py [--radius-km 20]

Source: AWS Terrain Tiles, "terrarium" PNG encoding (a public mosaic of NED, SRTM, ArcticDEM/PGC and other
public elevation data):
    https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png
The service names the underlying dataset of each tile in a response header; those names are recorded in
data/dem/manifest.json so the resolution of the data behind each station's horizon is visible.

Zoom per station is chosen so that a pixel is about 20-40 m, and so that the tiles come from a high-resolution
dataset: at 76.5 N the zoom-10 tile is built only from ETOPO1 (about 1.8 km resolution), the zoom-11 tiles from
a 5 m polar mosaic. Tiles are downloaded once into data/dem/ (git-ignored) and reused; run time never fetches.
"""
import argparse
import json
import math
import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src import config  # noqa: E402

URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
ZOOM = {"POGO": 11, "BOSS": 12, "HULA": 12}
EARTH_R_KM = 6371.0


def tile_xy(lat, lon, z):
    n = 2 ** z
    return (lon + 180.0) / 360.0 * n, (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n


def tiles_for(lat, lon, z, radius_km):
    """All tile indices whose area intersects the square around the station with half-width radius_km."""
    dlat = math.degrees(radius_km / EARTH_R_KM)
    dlon = dlat / max(math.cos(math.radians(lat)), 1e-6)
    x0, y1 = tile_xy(lat - dlat, lon - dlon, z)       # y grows southwards
    x1, y0 = tile_xy(lat + dlat, lon + dlon, z)
    return [(x, y) for y in range(int(math.floor(y0)), int(math.floor(y1)) + 1)
            for x in range(int(math.floor(x0)), int(math.floor(x1)) + 1)]


def fetch(url, path):
    req = urllib.request.Request(url, headers={"User-Agent": "mini-a-contact-scheduler/1.0 (self-directed practice)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read()
        sources = r.headers.get("x-amz-meta-x-imagery-sources", "")
    if not body.startswith(b"\x89PNG"):
        raise RuntimeError(f"{url}: not a PNG")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(body)
    return len(body), sources


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=os.path.join(ROOT, "config"))
    p.add_argument("--out", default=os.path.join(ROOT, "data", "dem"))
    p.add_argument("--radius-km", type=float, default=20.0)
    a = p.parse_args(argv)

    manifest_path = os.path.join(a.out, "manifest.json")
    manifest = json.load(open(manifest_path)) if os.path.exists(manifest_path) else {}
    for st in config.load_stations(a.config):
        z = ZOOM[st.id]
        tiles = tiles_for(st.lat_deg, st.lon_deg, z, a.radius_km)
        entry = manifest.setdefault(st.id, {})
        entry.update({"zoom": z, "radius_km": a.radius_km, "tiles": len(tiles), "url": URL})
        sizes, sources = entry.get("sizes", {}), set(entry.get("sources", []))
        done = 0
        for x, y in tiles:
            path = os.path.join(a.out, st.id, str(z), str(x), f"{y}.png")
            key = f"{z}/{x}/{y}"
            if os.path.exists(path) and key in sizes:
                continue
            size, src = fetch(URL.format(z=z, x=x, y=y), path)
            sizes[key] = size
            sources.update(s.strip() for s in src.split(",") if s.strip())
            done += 1
            time.sleep(0.15)                     # be polite to the public bucket
        entry["sizes"], entry["sources"] = sizes, sorted(sources)
        entry["bytes"] = sum(sizes.values())
        entry["downloaded_utc"] = time.strftime("%Y-%m-%d", time.gmtime())
        print(f"{st.id}: zoom {z}, {len(tiles)} tiles ({done} new), {entry['bytes'] / 1e6:.1f} MB; sources: "
              f"{', '.join(entry['sources'])}", file=sys.stderr)
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
        f.write("\n")
    print(f"total {sum(m['bytes'] for m in manifest.values()) / 1e6:.1f} MB in {a.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
