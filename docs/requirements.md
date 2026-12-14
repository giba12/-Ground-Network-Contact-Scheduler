# Requirements — Mini A Ground-Network Contact Scheduler

**Notional system · self-directed practice.** Drafted 2026-11-22. **Approved by the project owner
2026-12-14.** Requirements SCH-001 to SCH-010 are frozen; later changes need a recorded change note.
Revised before approval: SCH-005 (its limits are stated), the `ANTENNA_CONFLICT` definition and DD-5.

## 1. Change notes

| ID | Date | Change |
|---|---|---|
| CR-01 | 2026-11-21 | Scope change: real Satellite Control Network station locations (Pituffik/POGO, New Boston/BOSS, Kaena Point/HULA) move from out of scope to in scope, using published reference coordinates. Operator data stays out of scope. Affected: system definition, scope table, Labels row, `config/stations.yaml`. Requirements SCH-001 to SCH-010 are unchanged. Mask, turnaround, antenna count and requests remain notional. |
| CR-02 | 2026-11-25 | **Approved by the project owner 2026-11-30.** Stretch goal from the project brief: a terrain horizon mask, now on by default (`terrain_mask: true` in `config/run.yaml`). A station's elevation mask depends on azimuth: mask(az) = max(flat mask, terrain horizon angle at az), with the horizon profiles in `config/horizons.json`, computed from public elevation tiles (`tools/fetch_dem.py`, `tools/make_horizons.py`). The wording of SCH-001 is not changed: "configured elevation mask" is this azimuth-dependent mask (Definitions, Pass). SCH-002 (±5 s) applies to the terrain-mask passes. Measured effect at the notional flat masks: POGO loses 138 s of 36,462 s of visible time, with 112 passes either way; in S1 and S3 one contact (R005) starts 8 s later; fulfilment, priority-1 fulfilment and utilization are unchanged. At a 0° or 5° flat mask the terrain changes results (up to 10 fewer requests fulfilled on the verified grid). Setting `terrain_mask: false` reproduces the flat-mask behaviour. Affected: Definitions (Pass), `config/run.yaml`, `config/horizons.json`, `src/passes.py`, tests, verification evidence, presentation and model. Limits: the published station coordinates are not surveyed antenna positions (under 1 km), so the horizon is illustrative; the data resolution differs by site; 20 km radius; no refraction; no buildings or antenna structures. |

## 2. Definitions (these fix the meaning of every term used below)

| Term | Definition |
|---|---|
| Horizon | 86,400 s starting 2026-11-23T00:00:00Z. Scheduler decisions use integer seconds only. |
| Pass | One interval during which a satellite is above a station's elevation mask: at each azimuth the higher of the station's flat mask and the terrain horizon (CR-02), or the flat mask alone when `terrain_mask` is false. AOS is rounded up and LOS rounded down to whole seconds, so a pass never includes a sub-mask instant. TCA is rounded to the nearest second. |
| Request | `req_id`, `sat_id`, `priority` (1 highest to 3), `min_duration_s`, `window_start`, `window_end`. |
| Contact | One request satisfied by one interval inside one pass at one station and inside the request window. Its duration is exactly `min_duration_s` (DD-1). |
| Turnaround | Minimum gap in seconds between the end of one contact and the start of the next on the same antenna, set per station. |
| Utilization | (sum of contact durations at a station ÷ 86,400 s) × 100, reported to 0.1 %. Turnaround time is not counted as utilized. |
| Executed contact | A contact whose start precedes the outage time t₀ (S2) or the insertion time t_a (S3). It is frozen. A contact in progress on the failed station at t₀ is aborted and its request returns to the queue. |
| Replan | A new plan for [t₀, end of horizon) with no contacts on the failed station at or after t₀ and every executed contact unchanged. Replan time is the elapsed wall-clock time of the scheduling call, with passes already computed, from outage declaration to plan return. |
| Reason code | One of: `NO_PASS_IN_WINDOW` (no pass overlaps the window), `PASS_TOO_SHORT` (every overlap is shorter than the minimum duration), `ANTENNA_CONFLICT` (at least one feasible slot exists on an available station, but each is held by contacts the request may not displace), `PREEMPTED` (displaced and no alternative slot), `STATION_OUTAGE` (every remaining candidate is on the failed station). |
| Time format | ISO-8601 UTC ending in `Z`, for example `2026-11-23T06:00:00Z`. |
| Priority mapping | 1 = emergency or launch support, 2 = health check, 3 = non-critical (GAO priority-matrix categories). |

## 3. Requirements (SE-3)

| ID | Requirement | Rationale | Method |
|---|---|---|---|
| SCH-001 | The scheduler shall compute the visibility windows of each satellite–station pair over the horizon above that station's configured elevation mask. | Passes define where contacts can exist. The mask is station-specific (POGO 5°, BOSS and HULA 10°) and varied over {0, 5, 10, 15°} in the later grid; the terrain horizon applies on top of it (CR-02). | Test |
| SCH-002 | The scheduler shall compute AOS and LOS times within ±5 s of an independent reference computation. | Contact placement depends on pass edges. A 5 s bound is small against the 120–420 s contacts and comfortably above the 1 s rounding. | Test |
| SCH-003 | The scheduler shall separate consecutive contacts on one antenna by at least the turnaround time of that station. | The antenna cannot start a new contact before it has finished the previous one. Stating it positively also forbids overlap (a negative gap). | Test |
| SCH-004 | The scheduler shall assign each contact a duration not less than the minimum duration of its request. | A shorter contact does not serve the request. | Test |
| SCH-005 | When two requests compete for the same antenna time, the scheduler, using the priority-weighted algorithm, shall assign that time to the request with the higher priority, unless the lower-priority contact has already started. | The operator need is that priority-1 work is not displaced by routine work. A contact that has started is not interrupted, and earliest-start greedy is only the comparison baseline (DD-3). | Test |
| SCH-006 | After a station outage is declared, the scheduler shall replan the remaining horizon within 10 s. | An operator must be able to act on a failure within the same shift without waiting on a batch run. | Test |
| SCH-007 | The scheduler shall report each unfulfilled request with one reason code from the defined set. | The mission operator needs a reason to re-task. | Test |
| SCH-008 | The scheduler shall report the utilization of each station as a percentage of the horizon. | Utilization shows how loaded each site is and is compared with the GAO 70 % reference line. | Test |
| SCH-009 | The scheduler shall produce byte-identical plan files from identical inputs. | A reproducible plan can be audited and ported to JavaScript for the presentation extension. | Test |
| SCH-010 | The scheduler shall export the plan as a CSV file with the columns satellite, station, start, end and request ID. | Downstream users and the presentation read the plan as CSV. | Inspection |

### INCOSE-style writing check

Checked against these characteristics of well-formed requirements (from the INCOSE guidance on writing
requirements; I have not cited rule numbers). This is my self-check, so please review it.

| Check | Result |
|---|---|
| Active voice and "shall" with one subject (the scheduler) | All ten pass. |
| Singular (one requirement per statement) | All pass. SCH-006's condition that the replan excludes the failed station and keeps executed contacts is carried by the defined term "Replan", not by a second clause. |
| Positive form | Starter text for SCH-003 said "shall not assign overlapping contacts"; rewritten positively. |
| Measurable or verifiable | Each states a threshold or an observable property: mask, ±5 s, turnaround gap, minimum duration, priority order, 10 s, reason code, percentage, byte equality, column list. |
| Defined terms, no vague words | "Pass", "contact", "turnaround", "utilization", "replan" and "reason code" are defined above. No "fast", "adequate" or "etc.". |
| No escape clauses or "and/or" | None used. SCH-005's "unless" names one checkable condition (the contact has started), not an open-ended escape. |
| Starter text changed | SCH-001 now says "configured" for each station's mask and names the horizon (the starter said "configurable"); SCH-002 drops "agree with" for a direct ±5 s statement; SCH-003 and SCH-005 reworded; the others are kept close to the starter. Thresholds (±5 s, 10 s) are unchanged. |

## 4. Design decisions that the requirements depend on

| ID | Decision | Why |
|---|---|---|
| DD-1 | A contact lasts exactly `min_duration_s`, placed at the earliest feasible start inside the pass, the window and a free antenna gap (gaps respect turnaround on both sides). | Keeps every decision an integer comparison and makes SCH-004 testable without ambiguity. |
| DD-2 | Priority-weighted order: sort by (priority, `window_end`, `req_id`). Earliest-start order: sort by (`window_start`, priority, `req_id`). Candidate slots are tried in order of (start, `station_id`). | Total orderings end in a unique ID, so ties never depend on input order (SCH-009). |
| DD-3 | Preemption: a request may displace only contacts of strictly lower priority, choosing the slot with the fewest displaced contacts, then the earliest start, then `station_id`. Displaced requests are queued for re-placement in (priority, `req_id`) order. Earliest-start greedy never preempts. | Matches SCH-005 and gives the decision log its `preempted` and `re-placed` events. |
| DD-4 | Five reason codes, defined in section 2. | Closed set, so SCH-007 is checkable. |
| DD-5 | Default load: 80 requests; priority mix 15 % / 35 % / 50 % for priorities 1 / 2 / 3; minimum duration drawn from {120, 180, 240, 300, 360, 420} s; window width from {2, 4, 6, 8} h; satellite uniform. Generated once with `random.Random(20261123)` in a fixed order and committed to `config/requests.yaml`, so the generator is not rerun later. The load is a starting value and may be tuned after the SW-2 pass counts are known; any change is recorded here. | The quantity of work must exceed the capacity of BOSS and HULA to exercise conflicts. The 80 requests total 20,160 s, 23.3 % of one antenna-day, so no station can approach the GAO 70 % line; that line is shown for comparison only. |

## 5. V&V matrix (SE-6)

`trace/rvtm.csv` is generated from test results (`pytest --junitxml=results.xml`, then a script maps
`test_SCH_xxx_*` to the IDs below). This table is the plan, not the evidence.

| Req | Test (file under `tests/`) | Method | Pass criterion | Evidence |
|---|---|---|---|---|
| SCH-001 | `test_SCH_001_mask_filter.py`, `test_SCH_001_terrain_mask.py` | Unit test on computed passes | Every 1 s elevation sample inside each computed pass is ≥ the configured mask at its azimuth (CR-02), for flat parts of 0, 5, 10 and 15°; at least one known pair has passes. | `trace/evidence/sch001.txt` |
| SCH-002 | `test_SCH_002_aos_los_crosscheck.py` | Compare with an independent 1 s search that computes its own elevation, azimuth and horizon interpolation (and with the browser passes) for N41599–POGO and N47933–HULA over 24 h | Largest AOS and LOS difference ≤ 5 s; all deltas recorded. | `trace/evidence/sch002_deltas.csv` |
| SCH-003 | `test_SCH_003_005_synthetic.py` (turnaround case) and a plan property test on S1–S3 | Known-answer test on the scheduler alone | Two requests that would fit only without turnaround are separated by ≥ turnaround or one is rejected; no plan violates the gap. | `trace/evidence/sch003.txt` |
| SCH-004 | `test_SCH_004_min_duration.py` | Unit test | All contacts ≥ minimum duration; a request whose pass overlap is shorter is rejected with `PASS_TOO_SHORT`. | `trace/evidence/sch004.txt` |
| SCH-005 | `test_SCH_003_005_synthetic.py` (priority case) | Known-answer test on the scheduler alone | Priority-weighted: with room for one contact, priority 1 is placed and priority 3 is rejected or re-placed elsewhere; equal priorities resolve by `req_id`; a contact that has started is not displaced. | `trace/evidence/sch005.txt` |
| SCH-006 | `test_SCH_006_outage_replan.py` | Timed test | Replan time ≤ 10 s for 80 requests, 6 satellites, 3 stations; no contact at or after t₀ on the failed station; executed contacts unchanged. | `trace/evidence/sch006.txt` |
| SCH-007 | `test_SCH_007_reason_codes.py` | Unit test | Every request not in the plan has exactly one code from the defined set; each code is produced in a known case, including after an outage; fulfilled plus unfulfilled equals total requests. | `trace/evidence/sch007.txt` |
| SCH-008 | `test_SCH_008_utilization.py` | Known-answer test | One station with two 4,320 s contacts gives 10.0 %. | `trace/evidence/sch008.txt` |
| SCH-009 | `test_SCH_009_determinism.py` | File hash comparison | Two runs give equal SHA-256 for `plan_S1.csv`, `plan_S2.csv`, `plan_S3.csv` and for `bundle.json`. | `trace/evidence/sch009.txt` |
| SCH-010 | `test_SCH_010_csv_columns.py` | Inspection (header check automated) | Header equals `satellite,station,start,end,request_id`; times end in `Z`. | `trace/evidence/sch010.txt` |
