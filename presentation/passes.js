/* Notional system · self-directed practice.
 *
 * Pass computation in the browser, for the what-if mode. NOT VERIFIED: the Python/skyfield passes are the
 * system of record.
 *
 * Instead of running SGP4 in the browser, it reuses the SGP4 positions that the Python run already wrote to
 * bundle.json (latitude, longitude, height every 30 s). They are converted to Earth-fixed coordinates and
 * interpolated to 1 s with a cubic Hermite curve; the elevation seen from any station position is then plain
 * geometry (WGS84, no refraction, same as skyfield's altaz). Because the elevation is known for every whole
 * second, a pass is simply a run of seconds at or above the mask, which is the definition in the requirements:
 * AOS and LOS are whole seconds and a pass never contains a sub-mask second.
 *
 * Measured against the Python passes by presentation/test/passes.test.js (SCH-002 style, limit +/-5 s).
 * Limits: the track covers the horizon only, so a pass touching the horizon edge is clipped as in Python;
 * the last 30 s of the track are extrapolated; a satellite set other than the two stored ones needs new
 * positions from Python.
 */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.BrowserPasses = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const A = 6378.137, E2 = 0.00669437999014, D = Math.PI / 180;     // WGS84 semi-major axis (km), e^2

  /** Earth-fixed position (km) of a geodetic latitude, longitude (deg) and height (km). */
  function ecef(latDeg, lonDeg, hKm) {
    const phi = latDeg * D, lam = lonDeg * D, s = Math.sin(phi), c = Math.cos(phi), n = A / Math.sqrt(1 - E2 * s * s);
    return [(n + hKm) * c * Math.cos(lam), (n + hKm) * c * Math.sin(lam), (n * (1 - E2) + hKm) * s];
  }

  /**
   * samples: [[lat, lon, height_km], ...] every stepS seconds from the horizon start.
   * Returns a Float64Array of x,y,z (km) for every whole second 0..horizonS.
   */
  function buildTrack(samples, stepS, horizonS) {
    const n = samples.length, P = samples.map((s) => ecef(s[0], s[1], s[2])), M = new Array(n);
    for (let i = 0; i < n; i++) {
      const a = P[Math.max(0, i - 1)], b = P[Math.min(n - 1, i + 1)], dt = (Math.min(n - 1, i + 1) - Math.max(0, i - 1)) * stepS;
      M[i] = [(b[0] - a[0]) / dt, (b[1] - a[1]) / dt, (b[2] - a[2]) / dt];
    }
    const acc = [0, 1, 2].map((k) => (P[n - 1][k] - 2 * P[n - 2][k] + P[n - 3][k]) / (stepS * stepS));   // for the last 30 s
    const out = new Float64Array(3 * (horizonS + 1)), last = (n - 1) * stepS;
    for (let t = 0; t <= horizonS; t++) {
      for (let k = 0; k < 3; k++) {
        let v;
        if (t >= last) { const dt = t - last; v = P[n - 1][k] + M[n - 1][k] * dt + 0.5 * acc[k] * dt * dt; }
        else {
          const i = Math.floor(t / stepS), u = (t - i * stepS) / stepS, u2 = u * u, u3 = u2 * u;
          v = (2 * u3 - 3 * u2 + 1) * P[i][k] + (u3 - 2 * u2 + u) * stepS * M[i][k] + (-2 * u3 + 3 * u2) * P[i + 1][k] + (u3 - u2) * stepS * M[i + 1][k];
        }
        out[3 * t + k] = v;
      }
    }
    return out;
  }

  /** Elevation (deg) of the track above the station's local horizon, for every whole second. */
  function elevationSeries(track, st) {
    const phi = st.lat_deg * D, lam = st.lon_deg * D, s0 = ecef(st.lat_deg, st.lon_deg, st.alt_m / 1000);
    const ux = Math.cos(phi) * Math.cos(lam), uy = Math.cos(phi) * Math.sin(lam), uz = Math.sin(phi), n = track.length / 3;
    const out = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      const dx = track[3 * i] - s0[0], dy = track[3 * i + 1] - s0[1], dz = track[3 * i + 2] - s0[2];
      out[i] = Math.asin((dx * ux + dy * uy + dz * uz) / Math.sqrt(dx * dx + dy * dy + dz * dz)) / D;
    }
    return out;
  }

  /** Local frame at a station: position and the geodetic up, east and north unit vectors. */
  function stationFrame(st) {
    const phi = st.lat_deg * D, lam = st.lon_deg * D;
    return { p: ecef(st.lat_deg, st.lon_deg, st.alt_m / 1000),
      up: [Math.cos(phi) * Math.cos(lam), Math.cos(phi) * Math.sin(lam), Math.sin(phi)],
      east: [-Math.sin(lam), Math.cos(lam), 0], north: [-Math.sin(phi) * Math.cos(lam), -Math.sin(phi) * Math.sin(lam), Math.cos(phi)] };
  }

  /** Azimuth (deg clockwise from north, 0 to 360) and elevation (deg) of the track at whole second i. */
  function skyAt(track, frame, i) {
    const dx = track[3 * i] - frame.p[0], dy = track[3 * i + 1] - frame.p[1], dz = track[3 * i + 2] - frame.p[2];
    const dot = (v) => dx * v[0] + dy * v[1] + dz * v[2], r = Math.sqrt(dx * dx + dy * dy + dz * dz);
    let az = Math.atan2(dot(frame.east), dot(frame.north)) / D;
    if (az < 0) az += 360;
    return { az, el: Math.asin(dot(frame.up) / r) / D };
  }

  /** [[t, az, el], ...] for seconds from..to (inclusive, offsets from the horizon start), every stepS seconds and at `to`. */
  function skyPath(track, st, from, to, stepS) {
    const frame = stationFrame(st), out = [];
    for (let i = from; i <= to; i += stepS) { const s = skyAt(track, frame, i); out.push([i, s.az, s.el]); }
    if ((to - from) % stepS) { const s = skyAt(track, frame, to); out.push([to, s.az, s.el]); }
    return out;
  }

  /** Runs of whole seconds with elevation >= mask. A one-second run is dropped, as in the Python passes. */
  function findPasses(series, mask, start, satId, stationId) {
    const out = [], n = series.length, lim = typeof mask === "number" ? () => mask : (k) => mask[k];   // constant or per-second mask
    let i = 0;
    while (i < n) {
      if (series[i] < lim(i)) { i++; continue; }
      let j = i, best = i;
      while (j + 1 < n && series[j + 1] >= lim(j + 1)) { j++; if (series[j] > series[best]) best = j; }
      if (j - i >= 1) out.push({ sat_id: satId, station_id: stationId, aos: start + i, tca: start + best, los: start + j, max_el_deg: Math.round(series[best] * 100) / 100 });
      i = j + 1;
    }
    return out;
  }

  /**
   * opts: {tracks: {satId: Float64Array}, start, stations: [{id, lat_deg, lon_deg, alt_m, mask_deg}],
   *        maskOverride (number or null), cache (Map, optional; reuse it to skip recomputing elevations)}.
   * Returns passes sorted by (aos, station_id, sat_id), the order of the Python passes.
   */
  /** Terrain horizon at an azimuth: linear interpolation, periodic over 360 degrees (src/terrain.py horizon_at). */
  function horizonAt(profile, azDeg) {
    const n = profile.length, x = (((azDeg % 360) + 360) % 360) / (360 / n), f = Math.floor(x), t = x - f;
    return profile[f % n] * (1 - t) + profile[(f + 1) % n] * t;
  }

  /** Per-second mask max(flat mask, terrain horizon at that second's azimuth), from an azimuth series. */
  function maskSeries(azSeries, flatMask, profile) {
    const out = new Float64Array(azSeries.length);
    for (let i = 0; i < out.length; i++) out[i] = Math.max(flatMask, horizonAt(profile, azSeries[i]));
    return out;
  }

  /** Azimuth (deg) for every whole second. */
  function azimuthSeries(track, st) {
    const frame = stationFrame(st), n = track.length / 3, out = new Float64Array(n);
    for (let i = 0; i < n; i++) out[i] = skyAt(track, frame, i).az;
    return out;
  }

  /**
   * Optional opts.horizons: {stationId: [terrain horizon deg per degree of azimuth]} applies the terrain mask
   * (change note CR-02) to those stations: mask(az) = max(flat mask, horizon(az)). maskOverride still sets the flat part.
   */
  function computePasses(opts) {
    const cache = opts.cache || new Map(), out = [];
    for (const st of opts.stations) {
      const mask = opts.maskOverride === null || opts.maskOverride === undefined ? st.mask_deg : Number(opts.maskOverride);
      const profile = opts.horizons && opts.horizons[st.id];
      for (const satId of Object.keys(opts.tracks).sort()) {
        const key = [opts.tracks[satId].length, satId, st.lat_deg, st.lon_deg, st.alt_m].join("|") + "|" + (opts.trackTag || "");
        if (!cache.has(key)) cache.set(key, elevationSeries(opts.tracks[satId], st));
        let lim = mask;
        if (profile) {
          if (!cache.has(key + "|az")) cache.set(key + "|az", azimuthSeries(opts.tracks[satId], st));
          lim = maskSeries(cache.get(key + "|az"), mask, profile);
        }
        out.push(...findPasses(cache.get(key), lim, opts.start, satId, st.id));
      }
    }
    out.sort((a, b) => a.aos - b.aos || (a.station_id < b.station_id ? -1 : a.station_id > b.station_id ? 1 : 0) || (a.sat_id < b.sat_id ? -1 : a.sat_id > b.sat_id ? 1 : 0));
    return out;
  }

  return { ecef, buildTrack, elevationSeries, stationFrame, skyAt, skyPath, findPasses, computePasses, horizonAt, maskSeries, azimuthSeries };
});
