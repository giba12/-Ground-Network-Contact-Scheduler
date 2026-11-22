# tools/fetch_ephemeris.py — Notional system · self-directed practice
from skyfield.api import Loader
load = Loader("data")
ts = load.timescale()
eph = load("de421.bsp")
print(ts.now().utc_iso(), eph)
