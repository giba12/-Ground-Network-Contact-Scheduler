# tools/fetch_gp.py — one download, then list sun-synchronous candidates near 500–600 km
# Notional system · self-directed practice
import json
from datetime import datetime, timezone
from skyfield.api import Loader
URL = "https://celestrak.org/NORAD/elements/gp.php?GROUP=active&FORMAT=json"
load = Loader("data")
name = f"gp_active_{datetime.now(timezone.utc):%Y%m%d}.json"
if not load.exists(name):
    load.download(URL, filename=name)
with load.open(name) as f:
    records = json.load(f)
cands = [r for r in records
         if 97.0 <= r["INCLINATION"] <= 98.5
         and 14.9 <= r["MEAN_MOTION"] <= 15.25
         and r["ECCENTRICITY"] < 0.002]
cands.sort(key=lambda r: (round(r["RA_OF_ASC_NODE"]), r["NORAD_CAT_ID"]))
for r in cands:
    print(r["NORAD_CAT_ID"], r["OBJECT_NAME"], r["EPOCH"],
          r["INCLINATION"], r["MEAN_MOTION"], round(r["RA_OF_ASC_NODE"], 1))
