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

Data types. Draw records as «block» (a «valueType» cannot own fields). Use one «valueType» `Time`
(unit: s, integer Unix seconds, UTC) for every time field. Data-type fields follow `src/model.py`
(snake_case); block properties and operations stay camelCase. The code's `Event` is called `DecisionEvent` here.

| Type | Fields |
|---|---|
| Station | `id`, `lat_deg`, `lon_deg`, `alt_m`, `mask_deg`, `turnaround_s`, `antennas = 1` |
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
- Optional sixth block, `Orchestrator` (the code's `cli.py`), with the five blocks above as parts, if you want
  the wiring visible. SE-4 asks for the five blocks as a minimum, so adding it is allowed.
- `Propagator` → `StationCatalog` (dependency, reads positions and masks).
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
| StationCatalog | supports SCH-001 and SCH-003 (mask and turnaround values) |

## 2. Activity diagram: one scheduling cycle

Swimlanes: Scheduler, Propagator, RequestQueue, PlanReport.

1. Initial node → **Load config** (run.yaml, stations, satellites, requests).
2. Propagator: **Compute passes** (round AOS up, LOS down, to whole seconds).
3. RequestQueue: **Order requests** by the selected algorithm (DD-2).
4. Loop for each request in order:
   1. Scheduler: **Log `considered`**.
   2. **Find free slot** among candidate passes (respecting turnaround).
   3. Decision *slot found?*
      - Yes → **Place contact**, log `placed`.
      - No → decision *algorithm = priority-weighted and a strictly lower-priority contact blocks a slot?*
        - Yes → **Preempt** (log `preempted`), **Place contact** (log `placed`), put the displaced request in the retry queue.
        - No → **Reject**, log `rejected` with a reason code.
5. Retry queue: for each displaced request, **find another slot**: placed again (log `re-placed`) or rejected
   (log `rejected`, reason `PREEMPTED`).
6. PlanReport: **Compute metrics** (fulfilled %, utilization, preemption count, unfulfilled with reasons).
7. PlanReport: **Write `plan.csv` and `bundle.json`** → Activity final.

Optional Mermaid sketch of the same flow (for your own reference, not part of the deliverable):

```mermaid
flowchart TD
  A[Load config] --> B[Compute passes]
  B --> C[Order requests]
  C --> D{More requests?}
  D -- yes --> E[Log considered / find free slot]
  E --> F{Slot found?}
  F -- yes --> G[Place, log placed]
  F -- no --> H{Lower-priority blocker and priority-weighted?}
  H -- yes --> I[Preempt, place, queue displaced]
  H -- no --> J[Reject with reason code]
  G --> D
  I --> D
  J --> D
  D -- no --> K[Re-place displaced requests]
  K --> L[Compute metrics]
  L --> M[Write plan.csv and bundle.json]
```

## 3. Papyrus steps

1. Open the project you created in Phase 0 (SysML 1.6). Create a package `ContactScheduler`.
2. Add a Block Definition Diagram; create the five blocks and the data types above, then add the associations.
3. Add an Activity under `Scheduler` named `ScheduleOneCycle`, create the four partitions (swimlanes), then the
   actions, decisions and flows above.
4. Export each diagram to SVG (right-click diagram → Export, or File → Export) into `model/`.
5. Add the label "Notional system · self-directed practice" as a comment or text box on each diagram.
