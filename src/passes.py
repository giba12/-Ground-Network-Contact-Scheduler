"""Pass computation and ephemeris sampling (skyfield). Notional system · self-directed practice.

AOS is rounded up and LOS rounded down to whole UTC seconds, then nudged inward until the
elevation at that exact second is at or above the mask, so a pass never contains a sub-mask
second. TCA is rounded to the nearest second. Passes are clipped to the horizon.
"""
import math
from datetime import datetime, timezone

from skyfield.api import EarthSatellite, wgs84
from sgp4.exporter import export_tle

from .model import Pass

PAD_S = 1800   # search margin so passes straddling the horizon edges are complete


def build_satellites(records, ts):
    """records: OMM dicts. Returns {sat_id: EarthSatellite}, ordered by sat_id."""
    sats = {f"N{r['NORAD_CAT_ID']}": EarthSatellite.from_omm(ts, r) for r in records}
    return dict(sorted(sats.items()))


def _times(ts, epochs):
    return ts.from_datetimes([datetime.fromtimestamp(e, timezone.utc) for e in epochs])


def _topos(st):
    return wgs84.latlon(st.lat_deg, st.lon_deg, elevation_m=st.alt_m)


def elevation_deg(sat, station, ts, epochs):
    """Elevation (degrees) of sat seen from station at integer-second epochs."""
    alt, _az, _dist = (sat - _topos(station)).at(_times(ts, epochs)).altaz()
    return alt.degrees


def compute_passes(sats, stations, ts, start, hours, mask_override=None):
    end = start + int(hours * 3600)
    t0 = ts.from_datetime(datetime.fromtimestamp(start - PAD_S, timezone.utc))
    t1 = ts.from_datetime(datetime.fromtimestamp(end + PAD_S, timezone.utc))
    out = []
    for st in stations:
        mask = st.mask_deg if mask_override is None else float(mask_override)
        for sat_id, sat in sats.items():
            t, ev = sat.find_events(_topos(st), t0, t1, altitude_degrees=mask)
            when = [d.timestamp() for d in t.utc_datetime()]
            cur = {}
            for w, e in zip(when, ev):
                if e == 0:
                    cur = {"aos": w}
                elif e == 1 and "aos" in cur:
                    cur["tca"] = w
                elif e == 2 and "aos" in cur and "tca" in cur:
                    aos, los, tca = math.ceil(cur["aos"]), math.floor(w), round(cur["tca"])
                    for _ in range(8):
                        if elevation_deg(sat, st, ts, [aos])[0] >= mask:
                            break
                        aos += 1
                    for _ in range(8):
                        if elevation_deg(sat, st, ts, [los])[0] >= mask:
                            break
                        los -= 1
                    cur = {}
                    a, l = max(aos, start), min(los, end)
                    if l - a < 1:
                        continue
                    max_el = float(elevation_deg(sat, st, ts, [tca])[0])
                    out.append(Pass(sat_id, st.id, a, tca, l, round(max_el, 2)))
    out.sort(key=lambda p: (p.aos, p.station_id, p.sat_id))
    return out


def sample_tracks(sats, ts, start, hours, step_s):
    """Latitude, longitude (deg) and height above the WGS84 ellipsoid (km) per satellite."""
    epochs = list(range(start, start + int(hours * 3600), step_s))
    t = _times(ts, epochs)
    out = {}
    for sat_id, sat in sats.items():
        g = sat.at(t)
        lat, lon = wgs84.latlon_of(g)
        h = wgs84.height_of(g).km
        out[sat_id] = [[round(float(a), 4), round(float(b), 4), round(float(c), 1)]
                       for a, b, c in zip(lat.degrees, lon.degrees, h)]
    return out


def tle_lines(sats):
    """{sat_id: [line1, line2]} for satellite.js (twoline2satrec)."""
    return {sat_id: list(export_tle(sat.model)) for sat_id, sat in sats.items()}
