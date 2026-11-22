# tools/freeze_sats.py — usage: python tools/freeze_sats.py data/gp_active_YYYYMMDD.json ID1 ... ID6
# Notional system · self-directed practice
import json, sys
src, ids = sys.argv[1], {int(x) for x in sys.argv[2:]}
with open(src) as f:
    records = [r for r in json.load(f) if r["NORAD_CAT_ID"] in ids]
assert len(ids) == 6 and len(records) == 6, "expected 6 matching NORAD IDs"
records.sort(key=lambda r: r["NORAD_CAT_ID"])
out = {"label": "Notional system · self-directed practice",
       "source": "https://celestrak.org/NORAD/elements/gp.php?GROUP=active&FORMAT=json",
       "snapshot_file": src, "records": records}
with open("config/satellites_real.json", "w") as f:
    json.dump(out, f, indent=2, sort_keys=True)
