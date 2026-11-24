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

One command runs the tests, builds the RVTM, then runs all three scenarios:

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
tools/      fetch_ephemeris.py fetch_gp.py freeze_sats.py make_generated_sats.py gen_requests.py make_rvtm.py compare_algorithms.py
data/       de421.bsp, CelesTrak snapshot, MANIFEST.md
trace/      rvtm.csv, evidence/
out/        generated plans and bundle.json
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
- The interactive presentation extension (`presentation/`), which is built after Mini A on its own budget.

Out of scope: RF link budget, antenna slew dynamics, command content, telemetry processing and operator data.
