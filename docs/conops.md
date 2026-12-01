# ConOps — Mini A Ground-Network Contact Scheduler

**Notional system · self-directed practice.** Station coordinates are public reference data (CR-01).
Mask, turnaround, single antenna and all requests are notional. Draft of 2026-11-22 for review.

## 1. Stakeholders and needs (SE-1)

| Stakeholder | Need statement |
|---|---|
| Mission operator | I need each of my requests to receive a contact at least as long as I asked for, and a reason when it cannot, so that I can re-task or escalate the same day. |
| Network scheduler | I need a conflict-free 24 h plan that is identical every time I regenerate it from the same inputs, and a decision trail I can defend, so that I can replan quickly after an outage or an anomaly without re-arguing the result. |
| Station maintenance | I need to declare a station unavailable from a chosen time and see which contacts move, with contacts already executed left untouched, so that maintenance never corrupts work in progress. |

## 2. Operational context

- One scheduling service. Inputs: satellite elements (6 LEO satellites), station list (POGO, BOSS, HULA),
  and a request list. Output: a contact plan, metrics and a decision log.
- Planning horizon: 24 h starting 2026-11-23T00:00:00Z. All times are UTC.
- Each station has one antenna and a notional turnaround time between contacts (POGO 180 s, BOSS 180 s, HULA 240 s).
- Elevation mask: a notional flat mask per station (POGO 5°, BOSS and HULA 10°), raised towards any azimuth where
  the terrain horizon is higher (CR-02). The horizon comes from public elevation data around the published site
  coordinates, so it is illustrative.
- Passes are expected at about 11–14 per satellite per day at POGO (76.5° N) and 2–4 at BOSS (42.9° N) and
  HULA (21.6° N). POGO is therefore the high-capacity site; BOSS and HULA are scarce and contested.
- Requests carry priority 1–3, mapped to the GAO priority-matrix categories: 1 = emergency or launch support,
  2 = health check, 3 = non-critical.

## 3. Scenarios (SE-2)

**S1 — Routine 24 h plan.** The network scheduler loads the satellite set (real or generated), the three
stations and 80 seeded requests (seed 20261123). The service computes every pass above each station's mask (at each azimuth the higher of the flat mask and the terrain horizon, CR-02),
orders the requests by the chosen algorithm, places contacts without antenna conflicts and turnaround violations,
and writes the plan CSVs (`plan_S1.csv` to `plan_S3.csv`), utilization per station, the fulfilled percentage (overall and priority 1), and a reason
code for each unfulfilled request. Expected outcome: most priority-1 requests fulfilled; POGO carries most of
the load; competition at BOSS and HULA produces rejections or preemptions.

**S2 — Station outage mid-plan.** At a declared time t₀ (default 2026-11-23T06:00Z) maintenance reports that a
station is unavailable (default: POGO, the worst case because it carries the most contacts). Contacts that start
before t₀ are frozen as executed; a contact in progress on the failed station is aborted and its request returns
to the queue. The scheduler replans the remaining horizon without the failed station within 10 s. The
operator sees how many contacts moved and which requests became unfulfilled with reason `STATION_OUTAGE`.

**S3 — Priority anomaly contact inserted.** At t_a (default 2026-11-23T12:00Z) a priority-1 anomaly request
arrives for satellite N41599 (minimum 300 s, window 12:00–14:00Z) when the plan already exists. Contacts that
start before t_a stay frozen. If a free slot exists, the request is placed. Otherwise the scheduler preempts the
lowest-priority conflicting contact, then tries to re-place the displaced request on another pass. The decision
log shows the full chain (considered, placed, preempted, re-placed or rejected with a reason code).

## 4. Out of scope (unchanged from the project definition)

RF link budget, antenna slew dynamics, command content, telemetry processing, operator data.
Real station locations are in scope through CR-01; real operator data is not.
