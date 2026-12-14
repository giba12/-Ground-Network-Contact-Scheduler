# SysML model specification for Papyrus (SE-4)

**Notional system · self-directed practice.** This is the content to draw in Papyrus (SysML 1.6). It exists
because Papyrus is a GUI application; I could not draw the diagrams from here. Export both diagrams as SVG
into `model/` (`bdd.svg`, `activity.svg`) and save the Papyrus project in this folder.

## 1. Block Definition Diagram

Package: `ContactScheduler`. All blocks are «block».

| Block | Properties (values / parts) | Operations |
|---|---|---|
| Scheduler | `params : Params` | `schedule(passes, requests, stations, params) : Result`, `replan(result, outageStation, t0) : Result`, `insert(result, request, t_a) : Result` |
| Propagator | `horizonStart : Time`, `horizonHours : Integer = 24`, `sampleStepS : Integer = 30` | `computePasses(satellites, stations) : Pass[*]`, `sampleTracks(satellites) : Track[*]` |
| StationCatalog | `stations : Station[3]` | `get(stationId) : Station` |
| RequestQueue | `requests : Request[*]` | `ordered(algorithm) : Request[*]` |
| PlanReport | none | `writePlanCsv(result)`, `metrics(result) : Metrics`, `writeBundle(result)` |
| TerrainHorizon | `horizon_deg : Real[360]` per station (azimuth 0 to 359°, clockwise from north) | `horizonsFor(run) : horizons [0..1]`, `maskAt(az) : Real` |

`TerrainHorizon` is added by change note CR-02 (approved 2026-11-30; code `src/terrain.py`, data
`config/horizons.json`). The elevation mask at azimuth az is max(flat mask, horizon(az)). SE-4 asks for the first
five blocks as a minimum.

Data types. Draw records as «block» (a «valueType» cannot own fields). Use one «valueType» `Time`
(unit: s, integer Unix seconds, UTC) for every time field. Data-type fields follow `src/model.py`
(snake_case); block properties and operations stay camelCase. The code's `Event` is called `DecisionEvent` here.

| Type | Fields |
|---|---|
| Station | `id`, `lat_deg`, `lon_deg`, `alt_m`, `mask_deg` (flat part of the mask), `turnaround_s`, `antennas = 1` |
| Pass | `sat_id`, `station_id`, `aos`, `tca`, `los`, `max_el_deg` |
| Request | `req_id`, `sat_id`, `priority`, `min_duration_s`, `window_start`, `window_end` |
| Contact | `req_id`, `sat_id`, `station_id`, `start`, `end` |
| Unfulfilled | `req_id`, `reason : ReasonCode` |
| Result | `contacts : Contact[*]`, `unfulfilled : Unfulfilled[*]`, `log : DecisionEvent[*]` |
| DecisionEvent | `seq`, `event : EventType`, `req_id`, `sat_id`, `station_id`, `start`, `end`, `reason` |
| Params | `algorithm : Algorithm`, `horizon_start`, `horizon_s = 86400`, `turnaround_s_override`, `outage_station`, `outage_t0`, `anomaly_t` |
| Track | `sat_id`, `samples : (lat_deg, lon_deg, height_km)[*]` at `sampleStepS` spacing |
| Metrics | `requests_total`, `fulfilled`, `fulfilled_pct`, `priority1_total`, `priority1_fulfilled`, `priority1_fulfilled_pct`, `utilization_pct` (one per station), `preemption_count`, `unfulfilled : Unfulfilled[*]`, `unfulfilled_by_reason` |

Enumerations (closed sets, DD-4 and TS-01):

| Enumeration | Literals |
|---|---|
| ReasonCode | `NO_PASS_IN_WINDOW`, `PASS_TOO_SHORT`, `ANTENNA_CONFLICT`, `PREEMPTED`, `STATION_OUTAGE` |
| EventType | `considered`, `placed`, `rejected`, `preempted`, `re-placed` |
| Algorithm | `priority_weighted`, `earliest_start` |

Relationships. Every line must be true of the code (see `docs/` and `src/`):
- `Scheduler` does **not** call `Propagator`. `src/scheduler.py` is pure (it imports only `model.py`), and
  `src/cli.py` hands it the passes. Do not draw a Scheduler–Propagator association. Show the coupling as
  dashed dependencies on the data types instead:
  - `Propagator` → `Pass` (produces); `Scheduler` → `Pass` (consumes).
  - `Scheduler` → `Request` and `Station` (consumes); `Scheduler` → `Result` (returns).
  - `PlanReport` → `Result` (consumes).
- Optional extra block, `Orchestrator` (the code's `cli.py`), with the blocks above as parts, if you want
  the wiring visible. SE-4 asks for the five blocks as a minimum, so adding it is allowed.
- `Propagator` → `StationCatalog` (dependency, reads positions and masks).
- `Propagator` → `TerrainHorizon` (dependency, multiplicity 0..1: `passes.py` calls `maskAt` when `terrain_mask`
  is true in `config/run.yaml`, the default). `Orchestrator` loads the horizons and hands them to `Propagator`.
- `StationCatalog` composes `Station[3]`; `RequestQueue` composes `Request[*]`.
- `Result` composes `Contact`, `Unfulfilled` and `DecisionEvent`.
- `bdd_example.svg` in this folder shows this layout (a teaching illustration, not the Papyrus export).
  `sysml_tutorial.md` explains each choice.
- Add a requirements table or diagram with «satisfy» links:

| Block | Satisfies |
|---|---|
| Propagator | SCH-001, SCH-002 |
| Scheduler | SCH-003, SCH-004, SCH-005, SCH-006, SCH-007, SCH-009 |
| RequestQueue | SCH-009 (its ordering ends in a unique ID, DD-2) |
| PlanReport | SCH-008, SCH-010 |
| StationCatalog | supports SCH-001 and SCH-003 (flat mask and turnaround values) |
| TerrainHorizon | SCH-001 (the azimuth-dependent part of the configured mask) |

## 2. Activity diagram: one scheduling cycle

Swimlanes: Orchestrator, Propagator, RequestQueue, Scheduler, PlanReport. `Orchestrator` is the sixth block
(the code's `src/cli.py`); without it, **Load config** has no owner. In the code, `schedule()` does the sorting
itself, so keeping a `RequestQueue` lane for **Order requests** is a modelling choice, not a description of
`src/scheduler.py`.

1. Orchestrator: initial node → **Load config** (run.yaml, stations, satellites, requests, terrain horizons).
2. Propagator: **Compute passes** above the configured mask, at each azimuth max(flat mask, terrain horizon), a
   pass being a run of whole seconds at or above it (AOS and LOS on whole seconds).
3. RequestQueue: **Order requests** by the selected algorithm (DD-2).
4. Loop for each request in order (the retry in 4.5 is **inside** the loop, as `schedule()` calls `drain()`
   after every request):
   1. Scheduler: **Log `considered`**.
   2. **Find free slot**: the earliest (start, `station_id`) among candidate passes long enough for the
      request, respecting turnaround on both sides.
   3. Decision *slot found?*
      - Yes → **Place contact**, log `placed`.
      - No → decision *algorithm is priority-weighted, and a slot exists once some conflicting contacts are
        removed, and **every** conflicting contact is strictly lower priority and not frozen?*
        - Yes → choose the slot that displaces the fewest contacts (then earliest start, then `station_id`).
          For each displaced contact, log `preempted` and add its request to the retry queue. **Place
          contact**, log `placed`.
        - No → **Reject**, log `rejected` with the reason code from the ladder below.
   4. Reason-code ladder (a chain of decisions that always ends in one code): `ANTENNA_CONFLICT` if some usable
      pass was long enough; else `STATION_OUTAGE` if only a failed station's passes were long enough; else
      `PASS_TOO_SHORT` if any pass overlapped the window; else `NO_PASS_IN_WINDOW`. After an outage replan, a
      request that was already unserved changes to `STATION_OUTAGE` if only the failed station is left for it.
   5. Retry queue (runs after every request, not once at the end): take displaced requests in (priority,
      `req_id`) order and **find another slot**: placed again (log `re-placed`) or rejected (log `rejected`,
      reason `PREEMPTED`). Then return to the top of the loop.
6. PlanReport: **Compute metrics** (fulfilled %, utilization, preemption count, unfulfilled with reasons).
7. PlanReport: **Write the plan CSVs (`plan_S1.csv` to `plan_S3.csv`) and `bundle.json`** → Activity final.

Optional Mermaid sketch of the same flow (for your own reference, not part of the deliverable):

```mermaid
flowchart TD
  A[Load config] --> B[Compute passes]
  B --> C[Order requests]
  C --> D{More requests?}
  D -- yes --> E[Log considered / find free slot]
  E --> F{Slot found?}
  F -- yes --> G[Place, log placed]
  F -- no --> H{Priority-weighted and all blockers<br/>strictly lower priority and not frozen?}
  H -- yes --> I[Preempt, place, queue displaced]
  H -- no --> J[Reject with reason code]
  G --> K[Re-place displaced requests]
  I --> K
  J --> K
  K --> D
  D -- no --> L[Compute metrics]
  L --> M[Write plan CSVs and bundle.json]
```

## 3. Papyrus steps

1. Open the project you created in Phase 0 (SysML 1.6). Create a package `ContactScheduler`.
2. Add a Block Definition Diagram; create the five blocks, `TerrainHorizon` and the data types above, then add the
   associations.
3. Add an Activity under `Scheduler` named `ScheduleOneCycle`, create the five partitions (swimlanes), then the
   actions, decisions and flows above.
4. Export each diagram to SVG (right-click diagram → Export, or File → Export) into `model/`.
5. Add the label "Notional system · self-directed practice" as a comment or text box on each diagram.
