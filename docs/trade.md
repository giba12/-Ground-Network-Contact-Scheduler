# Trade study and decisions — Notional system · self-directed practice

(Trade study scoring to be added in the SE phase. This file currently records the satellite selection only.)

## Real satellite set — selection (Start-up guide step 3)

- Source: CelesTrak GP, GROUP=active, FORMAT=json (https://celestrak.org/NORAD/elements/gp.php?GROUP=active&FORMAT=json)
- Snapshot file: `data/gp_active_20261122.json`, downloaded 2026-11-22 (UTC); frozen to `config/satellites_real.json`
- Filter: inclination 97.0–98.5°, mean motion 14.9–15.25 rev/day, eccentricity < 0.002
- Selection rule: 6 satellites with EPOCH within 3 days before 2026-11-23T00:00Z; two groups of three
  with near-identical RA of ascending node, mean motion and inclination; the two planes about 180° apart in RAAN
  (mirrors the generated two-plane design, 550 km / 97.6°); named, non-constellation satellites preferred.

| Plane | NORAD ID | Name | Epoch (UTC) | Incl (°) | Mean motion (rev/day) | RAAN (°) | Alt (km, approx) |
|---|---|---|---|---|---|---|---|
| A | 41599 | CARTOSAT-2C | 2026-11-21T20:53 | 97.43 | 15.1928 | 23.5 | 508 |
| A | 41948 | CARTOSAT-2D | 2026-11-21T20:04 | 97.49 | 15.1921 | 22.5 | 508 |
| A | 42767 | CARTOSAT-2E | 2026-11-21T20:30 | 97.47 | 15.1926 | 23.2 | 508 |
| B | 47933 | GRUS-1C | 2026-11-21T21:05 | 97.51 | 14.9896 | 203.5 | 570 |
| B | 47934 | GRUS-1B | 2026-11-21T20:38 | 97.51 | 14.9902 | 203.6 | 570 |
| B | 47936 | GRUS-1D | 2026-11-21T21:17 | 97.52 | 14.9901 | 203.8 | 570 |

Note: planes A and B are at different altitudes (508 vs 570 km), so they drift relative to each other; the 24 h horizon is unaffected.
