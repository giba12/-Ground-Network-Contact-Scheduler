# Technical reference — Mini A Ground-Network Contact Scheduler

> This is the full technical reference: inputs, algorithms, scenarios, every run command, outputs, the presentation,
> the terrain mask and the JavaScript port. For the overview, results and design rationale, start with the
> [project README](../README.md). Paths below are relative to the repository root.

**Notional system · self-directed practice.** Station coordinates are public reference data (CR-01);
mask, turnaround, single antenna and requests are notional.

A scheduling service for a small satellite ground network. It takes satellite orbits, ground-station
locations and contact requests, and produces a conflict-free 24 h contact plan with metrics, a reason code
for every request it could not serve, and an ordered decision log.

| Input | Source |
|---|---|
| 6 LEO satellites | Real: a dated CelesTrak snapshot (CARTOSAT-2C/2D/2E, GRUS-1B/1C/1D). Or generated: two planes of three, 550 km, 97.6°. Switch with `satellite_set` in `config/run.yaml`. |
| 3 ground stations | Public reference coordinates of Satellite Control Network sites: Pituffik (POGO), New Boston (BOSS), Kaena Point (HULA). One antenna each; mask and turnaround are notional. |
| 80 contact requests | Synthetic, generated once with seed 20261123 (`tools/gen_requests.py`) and committed. Priority 1 = emergency or launch support, 2 = health check, 3 = non-critical (GAO priority-matrix categories). |

Horizon: 24 h from 2026-11-23T00:00:00Z. All times are UTC.

## How it works

1. **Passes** (`src/passes.py`, skyfield + sgp4): every satellite–station pass above the station's elevation
   mask. AOS is rounded up and LOS down to whole seconds.
2. **Scheduling** (`src/scheduler.py`): a pure module, with no skyfield and no file I/O, so it can be tested with
   synthetic passes. Every decision is an integer comparison and every sort key ends in a unique ID, so the
   same inputs always give the same plan. A contact lasts exactly the requested minimum and starts at the
   earliest free second inside the pass, the request window and the antenna's turnaround gap.
   - **Priority-weighted greedy** (default): requests are placed in priority order, and a request may displace
     only strictly lower-priority contacts. Displaced requests are re-placed if another slot exists.
   - **Earliest-start greedy**: the comparison baseline. It never preempts. Set `algorithm` in `config/run.yaml`.
3. **Reporting** (`src/report.py`): plan CSV, metrics, and `out/bundle.json` for a later interactive
   presentation.

Every decision is logged as `considered`, `placed`, `rejected`, `preempted` or `re-placed`. A request left
unfulfilled gets one reason code: `NO_PASS_IN_WINDOW`, `PASS_TOO_SHORT`, `ANTENNA_CONFLICT`, `PREEMPTED` or
`STATION_OUTAGE`.

### Scenarios

| | Scenario | Behaviour |
|---|---|---|
| S1 | Routine 24 h plan | Schedule all 80 requests. |
| S2 | Station outage | At 06:00Z POGO goes down. Contacts that started before then are frozen, an in-progress POGO contact is aborted, and the rest are replanned without POGO. |
| S3 | Priority anomaly | At 12:00Z a priority-1 request (A001, N41599, 300 s) arrives. It takes a free slot if one exists, otherwise it preempts the lowest-priority conflicting contact. |

## Setup

Python 3.11 or later.

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
```

The data files are committed or listed in `data/MANIFEST.md`. Nothing is downloaded at run time. Note that
`data/*.bsp` is git-ignored, so a fresh clone needs `python tools/fetch_ephemeris.py` once (it is only needed
for the DE421 ephemeris, which the scheduler itself does not use).

## Run

One command runs the tests, builds the RVTM, runs all three scenarios, runs the 144-point parameter grid and
copies the data the presentation reads:

```bash
python run_all.py
```

Or individually:

```bash
python -m pytest --junitxml=results.xml     # 117 tests, about 4 minutes
python tools/make_rvtm.py                   # results.xml -> trace/rvtm.csv
python -m src.cli all --config config --out out
```

To reproduce the trade-study comparison of the two algorithms (both satellite sets, S1–S3):

```bash
python tools/compare_algorithms.py [--set real|generated|both] [--runs 30] [--json PATH]
```

CLI commands: `passes` (pass counts and smoke check), `schedule` (S1), `outage` (S1 + S2), `all` (S1–S3,
plan CSVs, `bundle.json`).

## Outputs

| File | Content |
|---|---|
| `out/plan_S1.csv`, `plan_S2.csv`, `plan_S3.csv` | Contact plan: `satellite,station,start,end,request_id` |
| `out/bundle.json` | Passes, 30 s ephemeris, requests, contacts, decision logs, metrics and RVTM rows for the presentation (`schema_version` 1) |
| `out/timing.json` | Wall-clock timings (kept out of the bundle so that the bundle is byte-identical across runs) |
| `trace/rvtm.csv` | Requirements verification and traceability matrix, generated from `results.xml` |
| `trace/evidence/` | Evidence files named in the V&V matrix |

`out/`, `results.xml` and `data/*.bsp` are git-ignored; regenerate them with `python run_all.py`.

## Presentation (verified mode)

An interactive, dependency-free web page in `presentation/`: ten scenes that replay the verified results and an
eleventh, clearly labelled "not verified", that recomputes in the browser. Step with the arrow keys (1–0 jump to
scenes 1–10); a shared clock drives the map and the Gantt charts. Every scene carries the notional /
self-directed labels. Browsers block data loading from `file://`, so serve the folder:

```bash
python3 -m http.server 8000 --directory presentation     # then open http://localhost:8000
```

| Scene | Shows |
|---|---|
| 1 Overview | The problem, the inputs, and what this page is and is not |
| 2 Map | Ground tracks, station visibility regions (radius from altitude and the mask in each direction, so terrain pulls them in), live satellite positions, approximate day/night |
| 3 Passes | A polar sky plot per station (azimuth against elevation, with the mask ring and live satellite positions) or every pass as time against maximum elevation (`?passes=elev#3`); passes per day against the expected range |
| 4 Contention | One Gantt row per antenna: passes, contacts, turnaround, overlapping passes |
| 5 Algorithms | The decision log replayed one event at a time, earliest-start and priority-weighted side by side |
| 6 S2 outage | Frozen, moved and lost contacts, and the replan time against the 10 s limit |
| 7 S3 anomaly | The preemption chain and the contacts that changed |
| 8 Metrics | Fulfilment, utilization against the 70 % GAO line, preemptions, cross-checked against the Python metrics |
| 9 Sensitivity | Fulfilment against mask and turnaround over the 144-run grid |
| 10 V&V | The generated RVTM |
| 11 What-if (not verified) | Change algorithm, satellite set, mask, turnaround, station positions, request load, outage and anomaly; see fulfilment, utilization and the Gantt recomputed live, next to the verified Python result where one exists |

Data: `presentation/data/` holds `bundle.json` and `timing.json` (copied from `out/`), `grid.json`
(`tools/run_grid.py`: mask {0, 5, 10, 15°} × turnaround {60, 120, 300 s} × algorithm × scenario × satellite
set, byte-identical on every run), `ephemeris_generated.json` (30 s positions of the generated set, from the same
tool) and the Natural Earth 110m coastline (public domain, see `data/MANIFEST.md`). `timing.json` is a
wall-clock measurement and changes with every run.

The sky-plot arcs come from the same browser geometry as the what-if mode (stored 30 s SGP4 positions,
interpolated); against skyfield, azimuth differs by 0.011° and elevation by 0.002° at worst on the six passes
tested (`presentation/test/passes.test.js`, fixture from `tools/make_golden.py`). The pass times are Python's.

### Terrain horizon mask (change note CR-02, approved 2026-11-30)

The brief's stretch goal: the elevation mask follows the terrain horizon. It is recorded as change note CR-02 in
`docs/requirements.md`, **approved 2026-11-30**, and is **on by default** (`terrain_mask: true` in
`config/run.yaml`). Set it to `false` to reproduce the flat-mask behaviour. At the default masks the S1 to S3
fulfilment, priority-1 and utilization figures are unchanged; one contact (R005) starts 8 s later in S1 and S3.

```bash
python tools/fetch_dem.py        # once: 161 elevation tiles, 15 MB, into data/dem/ (git-ignored)
python tools/make_horizons.py    # tiles -> config/horizons.json (committed, 6.6 KB)
```

- **Method:** for every degree of azimuth, march out from the station every 30 m to 20 km and keep the largest
  angle atan2(h − h₀ − d²/2R, d) (Earth curvature, no refraction, sea level for water). The mask at azimuth az is
  max(flat mask, horizon(az)). A terrain pass is a run of whole seconds at or above that mask, the same definition
  as before. `src/dem.py` (tile decoding and horizon), `src/terrain.py` (the run-time mask), `src/passes.py`.
- **Data:** AWS Terrain Tiles (a mosaic of USGS NED, NASA SRTM, Polar Geospatial Center 5 m and NOAA ETOPO1; per
  station zoom 11, 12, 12; sources listed in `data/MANIFEST.md`). At 76.5° N the zoom-10 tile is ETOPO1 only
  (about 1.8 km resolution), so POGO uses zoom 11, which comes from the 5 m polar mosaic.
- **Check:** the tile pipeline gives BOSS a site height of 166 m against 163.6 m from the independent USGS query.
- **Result with the notional masks (5°, 10°, 10°):** terrain reaches 6.2° at POGO, 9.7° at BOSS and 7.7° at HULA, so
  only POGO is affected (14 % of azimuths; 138 s of 36,462 s visible time lost; same 112 passes). Terrain matters
  when the flat mask is lower: at a 0° mask it removes 11 of 149 passes and fulfilment drops from 77 to 73 requests
  (real set, priority-weighted, turnaround 120 s). `presentation/data/grid.json` holds the terrain grid in `points` and `default_points`, and the flat-mask runs in `alternate_points`.
- **Limits:** the published coordinates are not surveyed antenna positions (under 1 km), so the profile is
  illustrative; the observer height is the DEM height at those coordinates (it differs from the configured
  altitude by 60 m at POGO and 61 m at HULA); data resolution differs by site; 20 km radius; the 30 m march step
  quantizes a nearby obstacle (about 0.06° for a wall at 1 km); no refraction; no buildings or antenna structures.
- **Tests:** `tests/test_SCH_001_terrain_mask.py` (15 tests: PNG decoder against an independent encoder, horizon of
  a synthetic wall, never more visibility than the flat mask, every second above the azimuth-dependent mask, sweep
  equal to the event finder on a flat horizon) and the browser passes in `presentation/test/passes.test.js` agree
  with Python's terrain passes within 1 s at every mask for both satellite sets.
- **On the page:** terrain is on by default in scenes 2, 3, 9 and 11; scene 3 (`?terrain=0#3`), scene 9 and
  scene 11 can switch it off for comparison.

To publish the page somewhere that only admits inline CSS and JavaScript (for example as a Claude artifact), build one
self-contained file with the data beside it: `python tools/build_page.py --out some/dir --title "..."` (run
`python run_all.py` first so `presentation/data/` is current). The stylesheet follows the viewer's explicit
light or dark choice as well as the operating system setting.

### What-if mode (scene 11, not verified)

The what-if mode runs entirely in the browser, with no libraries:

1. **Passes** (`presentation/passes.js`): rather than run SGP4 in the browser, it reuses the SGP4 positions that
   Python already wrote to `bundle.json` (latitude, longitude, height every 30 s), interpolates them to 1 s with a
   cubic curve, and computes the elevation from any station position geometrically. A pass is a run of whole
   seconds at or above the mask. This is what makes the mask, station latitude/longitude and satellite set
   continuous parameters.
2. **Requests**: the committed 80, or generated with a seed and a priority mix following DD-5. The browser random
   generator is not Python's, so a seed there is not seed 20261123.
3. **Scheduling** (`presentation/scheduler.js`): the JavaScript port of `src/scheduler.py`.

How closely it follows Python, measured by `presentation/test/`:

| Check | Result |
|---|---|
| Scheduler port vs Python, same passes | Byte-identical plan CSV, decision log and unfulfilled list at all 144 grid points, the default configuration of both sets and 80 randomized cases |
| Browser passes vs Python passes | Same pass count at every mask 0, 5, 10, 15° and per-station, for both satellite sets; AOS and LOS within 1 s (requirement SCH-002: 5 s) |
| Plan from browser passes vs plan from Python passes | Same requests served at the same stations in all 156 cases; contact start times differ by at most 1 s (35 of 7,998 contacts differ at all) |
| The page, all 96 grid configurations (48 with terrain, 48 flat) and the 8 default ones | Fulfilled, priority-1, preemptions and utilization agree with the stored Python result for S1, S2 and S3 (checked in headless Edge) |

So a browser plan is not byte-identical to Python's when its passes come from the browser, which is why the mode
is labelled "not verified". With "use the stored Python passes" ticked (default real configuration) the page also
shows that the JavaScript plan CSV is byte-identical to Python's for S1, S2 and S3. Settings can be preset in the
URL, for example `?wi=set:generated,maskOn:1,mask:5,taOn:1,ta:60#11`.

### JavaScript scheduler port: tests

`presentation/scheduler.js` is a line-for-line port of `src/scheduler.py` (`schedule`, `replan`, `insert`, plus
`planCsv` and `metrics`). It is pure and uses integer seconds only, so the plan does not depend on input order.

The port is tested for byte-identical output with Python (the brief's golden-file test):

```bash
python tools/make_golden.py                       # Python scheduler -> presentation/test/golden.json
node --test presentation/test/*.test.js           # Node 18+, no dependencies (scheduler, passes, what-if)
```

`golden.json` holds the scheduler inputs and SHA-256 hashes of the Python outputs (plan CSV bytes, decision log,
unfulfilled list) for all 144 grid points, the default configuration of both satellite sets, and 80 seeded
randomized cases that exercise preemption, outage and re-placement far more than the real data does (the real S1
plan has no preemptions). The test also has known-answer tests that mirror the Python ones, boundary tests at
exactly t₀ and t_a, and a cross-check of the metrics against `bundle.json`. Any difference blocks the what-if mode
(brief: "Verification of the presentation").

## Results summary

From the run that produced the current RVTM (priority-weighted algorithm, real satellite set):

| | S1 routine | S2 POGO outage | S3 anomaly |
|---|---|---|---|
| Requests fulfilled | 59/80 (73.8 %) | 31/80 (38.8 %) | 59/81 (72.8 %) |
| Priority 1 fulfilled | 10/12 (83.3 %) | 8/12 (66.7 %) | 11/13 (84.6 %) |
| Utilization POGO / BOSS / HULA | 11.5 / 3.3 / 1.5 % | 2.1 / 3.4 / 2.1 % | 11.4 / 3.3 / 1.5 % |
| Preemptions | 0 | 5 | 1 |

- **Passes:** 112 over the horizon (POGO 73, BOSS 22, HULA 17).
- **S2:** 31 POGO contacts were affected; 8 moved and 28 requests were lost. Replanning took about 2.5 ms against
  the 10 s limit (SCH-006).
- **S3:** A001 was placed at POGO at 12:48:01Z by preempting R080, which could not be re-placed and is
  reported as `PREEMPTED`.
- **Verification:** all 10 requirements have passing tests (106 of 106 requirement tests; the helpers that only write evidence files are not counted). See `trace/rvtm.csv`.

Utilization is far below the GAO 70 % reference line. The notional load of 80 requests does not oversubscribe
POGO. DD-5 in `docs/requirements.md` allows tuning it, with the change recorded.

## Layout

```
README.md
docs/       conops.md requirements.md trade.md TECHNICAL.md assets/ (README figures and screenshots)
model/      papyrus_spec.md sysml_tutorial.md bdd_example.svg gen_sysml.py svg/   (script-drawn SysML views;
            the Papyrus BDD and activity exports are not made)
config/     run.yaml stations.yaml requests.yaml satellites_real.json satellites_generated.yaml
src/        model.py config.py passes.py scheduler.py report.py cli.py terrain.py dem.py
tests/      test_SCH_001_*.py … test_SCH_010_*.py, conftest.py, synth.py
tools/      fetch_ephemeris.py fetch_gp.py freeze_sats.py make_generated_sats.py gen_requests.py make_rvtm.py compare_algorithms.py run_grid.py make_golden.py fetch_dem.py make_horizons.py build_page.py make_readme_figures.py
data/       de421.bsp, CelesTrak snapshot, MANIFEST.md
trace/      rvtm.csv, evidence/
out/        generated plans and bundle.json
presentation/ index.html core.js scenes.js style.css scheduler.js passes.js whatif.js data/ test/   (presentation, JS port)
linkedin/   build_carousel.py, carousel HTML and PDF, post.txt
notes/      hours.csv
```

## Status

Done: ConOps, requirements and trade-study drafts; trade-study confirmation on both satellite sets
(priority-weighted confirmed as the default, TS-01); scheduler with outage and anomaly scenarios, decision log
and `bundle.json`; tests for SCH-001 to SCH-010; generated RVTM.

Not done yet:
- The Papyrus BDD and activity diagrams (SVG export).
- The hours log (`notes/hours.csv`).
- The requirements are drafts awaiting your approval; they are only frozen once approved.
- The presentation (verified scenes 1–10 and the what-if
  scene 11) has only been checked in headless Edge, not by a person clicking through it or in other browsers; the
  what-if controls were exercised through URL presets, not by dragging sliders.
- The what-if mode uses the SGP4 positions stored by Python, not satellite.js, so a new satellite set needs
  positions from Python first. The brief's satellite.js option for the SCH-002 cross-check is not used.

Out of scope: RF link budget, antenna slew dynamics, command content, telemetry processing and operator data.
