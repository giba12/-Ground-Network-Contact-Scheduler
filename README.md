# Mini A — Ground-Network Contact Scheduler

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
python -m pytest --junitxml=results.xml     # 92 tests, about 1 minute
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

An interactive, dependency-free web page in `presentation/` replays the verified results: ten scenes,
stepped with the arrow keys (or 1–0), with a shared clock for the map and the Gantt charts. Every scene carries
the notional / self-directed labels. Browsers block data loading from `file://`, so serve the folder:

```bash
python3 -m http.server 8000 --directory presentation     # then open http://localhost:8000
```

| Scene | Shows |
|---|---|
| 1 Overview | The problem, the inputs, and what this page is and is not |
| 2 Map | Ground tracks, station visibility circles (radius from mask and altitude), live satellite positions, approximate day/night |
| 3 Passes | Every pass as time against maximum elevation, passes per day against the expected range |
| 4 Contention | One Gantt row per antenna: passes, contacts, turnaround, overlapping passes |
| 5 Algorithms | The decision log replayed one event at a time, earliest-start and priority-weighted side by side |
| 6 S2 outage | Frozen, moved and lost contacts, and the replan time against the 10 s limit |
| 7 S3 anomaly | The preemption chain and the contacts that changed |
| 8 Metrics | Fulfilment, utilization against the 70 % GAO line, preemptions, cross-checked against the Python metrics |
| 9 Sensitivity | Fulfilment against mask and turnaround over the 144-run grid |
| 10 V&V | The generated RVTM |

Data: `presentation/data/` holds `bundle.json` and `timing.json` (copied from `out/`), `grid.json`
(`tools/run_grid.py`: mask {0, 5, 10, 15°} × turnaround {60, 120, 300 s} × algorithm × scenario × satellite
set, byte-identical on every run) and the Natural Earth 110m coastline (public domain, see
`data/MANIFEST.md`). `timing.json` is a wall-clock measurement and changes with every run.

Not built yet: the what-if mode itself (continuous parameters and station moves in the browser), the polar sky
plot, the request-load and station-latitude sensitivity, and the terrain mask. In verified mode only the default
configuration and the grid points exist.

### JavaScript scheduler port

`presentation/scheduler.js` is a line-for-line port of `src/scheduler.py` (`schedule`, `replan`, `insert`, plus
`planCsv` and `metrics`). It is pure and uses integer seconds only, so the plan does not depend on input order.
It is not yet wired into the page: the what-if mode also needs passes computed in the browser (satellite.js),
which is not built.

The port is tested for byte-identical output with Python (the brief's golden-file test):

```bash
python tools/make_golden.py                       # Python scheduler -> presentation/test/golden.json
node --test presentation/test/scheduler.test.js   # Node 18+, no dependencies
```

`golden.json` holds the scheduler inputs and SHA-256 hashes of the Python outputs (plan CSV bytes, decision log,
unfulfilled list) for all 144 grid points, the default configuration of both satellite sets, and 80 seeded
randomized cases that exercise preemption, outage and re-placement far more than the real data does (the real S1
plan has no preemptions). The test also has known-answer tests that mirror the Python ones, boundary tests at
exactly t₀ and t_a, and a cross-check of the metrics against `bundle.json`. Any difference blocks the what-if mode.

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
- **Verification:** all 10 requirements have passing tests (92 of 92). See `trace/rvtm.csv`.

Utilization is far below the GAO 70 % reference line. The notional load of 80 requests does not oversubscribe
POGO. DD-5 in `docs/requirements.md` allows tuning it, with the change recorded.

## Layout

```
README.md
docs/       conops.md requirements.md trade.md
model/      papyrus_spec.md (SysML content to draw; the exported SVGs are not yet made)
config/     run.yaml stations.yaml requests.yaml satellites_real.json satellites_generated.yaml
src/        model.py config.py passes.py scheduler.py report.py cli.py
tests/      test_SCH_001_*.py … test_SCH_010_*.py, conftest.py, synth.py
tools/      fetch_ephemeris.py fetch_gp.py freeze_sats.py make_generated_sats.py gen_requests.py make_rvtm.py compare_algorithms.py run_grid.py make_golden.py
data/       de421.bsp, CelesTrak snapshot, MANIFEST.md
trace/      rvtm.csv, evidence/
out/        generated plans and bundle.json
presentation/ index.html core.js scenes.js style.css scheduler.js data/ test/   (presentation, JS scheduler port)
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
- The presentation's what-if mode (the JavaScript scheduler port exists and is tested, but needs satellite.js
  for in-browser passes and a UI), the sky plot, and the request-load and station-latitude sensitivity. The
  verified-mode presentation (10 scenes) is built but has only been checked in headless Edge, not by a person
  clicking through it or in other browsers.

Out of scope: RF link budget, antenna slew dynamics, command content, telemetry processing and operator data.
