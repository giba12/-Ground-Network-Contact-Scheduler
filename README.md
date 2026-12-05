<p align="center">
  <img src="docs/assets/banner.svg" alt="Ground-Network Contact Scheduler: conflict-free 24-hour satellite contact plans, requirements-driven and verified by test" width="100%">
</p>

<p align="center">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white">
  <img alt="skyfield + SGP4" src="https://img.shields.io/badge/orbits-skyfield%20%2B%20SGP4-0b3d91">
  <img alt="Requirements verified: 10 of 10" src="https://img.shields.io/badge/requirements%20verified-10%2F10-2ea043">
  <img alt="Requirement tests: 106 of 106 passing" src="https://img.shields.io/badge/requirement%20tests-106%2F106%20passing-2ea043">
  <img alt="Deterministic: byte-identical plans" src="https://img.shields.io/badge/output-byte--identical-8250df">
  <img alt="Front end: zero dependencies" src="https://img.shields.io/badge/front%20end-0%20dependencies-f7df1e?logo=javascript&logoColor=black">
</p>

<p align="center">
  <a href="#plain-english">In plain English</a> ·
  <a href="#recruiters">For recruiters</a> ·
  <a href="#demo">Demo</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#why">Why it's built this way</a> ·
  <a href="#results">Results</a> ·
  <a href="#production">Production impact</a> ·
  <a href="#quick-start">Quick start</a>
</p>

> [!NOTE]
> **Notional system · self-directed practice.** Station coordinates are public reference data for three Satellite
> Control Network sites (change note CR-01). The elevation masks, turnaround times, single antenna per site and all
> contact requests are notional. The terrain horizon is computed from public elevation data and is illustrative.
> This project is not affiliated with or endorsed by any government agency or operator.

---

<a id="plain-english"></a>
## 🛰️ In plain English

Satellites in low Earth orbit can only talk to the ground while they pass over an antenna, usually for **5 to 10
minutes at a time**. Each antenna can serve **one satellite at a time** and needs a few minutes to reset between
contacts. Many teams ask for those few minutes, so the requests compete.

**This project is the scheduler that decides who gets each slot.** It is a bit like booking a shared meeting room
whose doors only open when a satellite flies past. Given the satellites' orbits, the antenna locations and a list
of requests, it:

1. **works out when each satellite is visible** from each antenna over the next 24 hours,
2. **builds a conflict-free plan**, giving urgent (priority-1) work first claim on contested slots,
3. **explains every decision** and gives a reason code for every request it could not serve, and
4. **re-plans in milliseconds** when an antenna goes down or an emergency request arrives.

It was built the way aerospace systems are built: stakeholder needs → requirements → a design trade study → code →
tests that **automatically prove each requirement is met**.

<table>
  <tr>
    <td align="center"><b>6</b><br><sub>real LEO satellites<br>(CelesTrak snapshot)</sub></td>
    <td align="center"><b>3</b><br><sub>ground stations<br>Greenland · New Hampshire · Hawaii</sub></td>
    <td align="center"><b>80</b><br><sub>contact requests<br>3 priority levels</sub></td>
    <td align="center"><b>112</b><br><sub>visibility passes<br>in 24 h</sub></td>
    <td align="center"><b>~3 ms</b><br><sub>to re-plan after an outage<br>(limit: 10 s)</sub></td>
    <td align="center"><b>10 / 10</b><br><sub>requirements verified<br>by automated tests</sub></td>
  </tr>
</table>

---

<a id="recruiters"></a>
## 👔 For recruiters and hiring managers

### The 30-second version (non-technical)

- **What it is:** a working prototype of the software that schedules communication time between satellites and the
  ground antennas that control them. This is a real operational problem: a
  [2023 GAO report (GAO-23-105505)](https://www.gao.gov/products/gao-23-105505) on the U.S. Satellite Control Network
  found network utilization averaging about 75 % over a decade, above the 70 % commercial standard, and described
  15,780 "conflict deletes" (schedule changes forced by conflicts) between January 2021 and June 2022.
- **What it shows:** the full engineering life cycle carried out by one person: defining the problem, writing
  testable requirements, comparing design options with weighted criteria, building the software, proving it works
  and presenting the results to both technical and non-technical audiences.
- **Why it matters:** on the test data, the chosen design served **25–31 percentage points more urgent requests** than
  the simpler alternative, **with no loss in total requests served**, and every decision is traceable and
  repeatable, which is what operators need before they trust automation.
- **How it was run:** as a time-boxed engineering exercise (a planned 8-hour core: 3 h systems engineering, 4 h
  software, 1 h verification), followed by a separately budgeted interactive presentation.

### Skills demonstrated, and where to find the evidence

| Area | What was done | Evidence in this repo |
|---|---|---|
| **Systems engineering** | Stakeholder needs, concept of operations, 10 "shall" requirements checked against INCOSE-style writing rules, formal change notes | [`docs/conops.md`](docs/conops.md), [`docs/requirements.md`](docs/requirements.md) |
| **Trade studies and decisions** | Weighted-criteria trade of two algorithms, scored *before* coding, then confirmed with measured data on two datasets | [`docs/trade.md`](docs/trade.md) |
| **Model-based SE (SysML)** | 15 SysML views: block definition, internal block, activity, sequence, state machine, requirement and parametric | [`model/svg/`](model/svg/README.md) |
| **Software engineering (Python)** | Modular pipeline, pure-function scheduling core, deterministic integer-time design, CLI | [`src/`](src/) |
| **Orbital mechanics** | SGP4 propagation of real TLE/OMM data, acquisition/loss-of-signal computation, terrain-aware elevation masks from elevation tiles | [`src/passes.py`](src/passes.py), [`src/terrain.py`](src/terrain.py), [`src/dem.py`](src/dem.py) |
| **Verification and validation** | 117 pytest tests, named by requirement ID where they verify one; requirements traceability matrix **generated from test results**; evidence files | [`tests/`](tests/), [`trace/rvtm.csv`](trace/rvtm.csv), [`trace/evidence/`](trace/evidence/) |
| **Cross-language verification** | JavaScript port of the scheduler proven **byte-identical** to Python by golden-file hashes: every grid point, both default configurations and 80 randomized cases (236 in all) | [`presentation/test/`](presentation/test/), [`tools/make_golden.py`](tools/make_golden.py) |
| **Data visualization and front end** | 11-scene interactive web presentation with no libraries: maps, polar sky plots, Gantt charts, live what-if mode | [`presentation/`](presentation/) |
| **Technical communication** | Honest labelling (verified against not verified), stated limits, LinkedIn summary for a general audience | this README, [`linkedin/`](linkedin/) |

### For technical reviewers: a 5-minute code tour

1. [`src/scheduler.py`](src/scheduler.py) (~240 lines): the core. No orbit library, no file I/O, integer seconds only.
   Read `schedule()`, then `replan()` (outage) and `insert()` (anomaly).
2. [`tests/test_SCH_003_005_synthetic.py`](tests/test_SCH_003_005_synthetic.py): known-answer tests on synthetic
   passes, possible because the core is pure.
3. [`tools/make_rvtm.py`](tools/make_rvtm.py): turns `pytest --junitxml` output into the traceability matrix.
4. [`presentation/scheduler.js`](presentation/scheduler.js) and
   [`presentation/test/scheduler.test.js`](presentation/test/scheduler.test.js): the line-for-line port and the
   golden-file test that holds it to Python's output.
5. [`docs/trade.md`](docs/trade.md): how the algorithm was chosen and then checked against measured data.

---

<a id="demo"></a>
## 🎬 See it in action

The interactive presentation replays the verified results. Below, six real satellites cross the map while the three
stations' visibility regions (computed from altitude and the terrain-aware elevation mask) show where contact is
possible:

<p align="center">
  <img src="docs/assets/ground-tracks.gif" alt="Animated map: six satellites move along their ground tracks; shaded circles around POGO, BOSS and HULA show where each station can see a satellite" width="100%">
</p>

And this is what the scheduler does when an urgent request arrives after the plan is already built (scenario S3),
replayed from the actual output:

<p align="center">
  <img src="docs/assets/s3-preemption.svg" alt="Animation: a priority-1 request A001 arrives at 12:00Z, displaces priority-3 contact R080 on the POGO antenna, is placed at 12:48:01Z, and R080 is reported unfulfilled with reason PREEMPTED" width="100%">
</p>

<details>
<summary><b>📸 More screenshots from the presentation (click to expand)</b></summary>

| | |
|---|---|
| **Passes:** polar sky plots per station, with the terrain horizon in grey<br><img src="docs/assets/screenshots/03-passes-sky-plots.png" alt="Polar sky plots of every pass at POGO, BOSS and HULA"> | **Contention:** one Gantt row per antenna; red marks overlapping passes<br><img src="docs/assets/screenshots/04-contention-gantt.png" alt="Gantt chart of passes and contacts on each antenna"> |
| **S2 outage:** POGO fails at 06:00Z; the plan is rebuilt in milliseconds<br><img src="docs/assets/screenshots/06-s2-outage-replan.png" alt="Outage scene with frozen, moved and lost contacts"> | **S3 anomaly:** the preemption chain from the decision log<br><img src="docs/assets/screenshots/07-s3-anomaly-preemption.png" alt="Anomaly scene with decision chain"> |
| **Sensitivity:** 144-run parameter grid (mask × turnaround × algorithm × scenario × dataset)<br><img src="docs/assets/screenshots/09-sensitivity-grid.png" alt="Fulfilment against elevation mask and turnaround"> | **V&V:** the generated requirements verification matrix<br><img src="docs/assets/screenshots/10-vv-rvtm.png" alt="Requirements verification table, all passing"> |
| **What-if mode (labelled *not verified*):** change any parameter and the JavaScript port recomputes live, next to the verified Python result<br><img src="docs/assets/screenshots/11-what-if-mode.png" alt="What-if controls and live results"> | |

</details>

Run it locally with `python3 -m http.server 8000 --directory presentation`, open <http://localhost:8000>, and step
through the scenes with ← →.

---

<a id="how-it-works"></a>
## ⚙️ How it works

### Architecture

Python is the system of record. The pipeline is split into separate modules so the scheduling logic can be tested
on its own, without any orbit computation:

```mermaid
flowchart LR
    subgraph IN["Inputs (committed, versioned)"]
        TLE["🛰️ Satellite elements<br/>CelesTrak snapshot or generated"]
        ST["📡 Stations<br/>lat/lon/alt, mask, turnaround"]
        HZ["⛰️ Terrain horizons<br/>from public elevation tiles"]
        RQ["📝 80 requests<br/>priority, duration, window"]
    end

    subgraph CORE["Python service"]
        P["passes.py<br/>SGP4 + skyfield<br/>AOS / TCA / LOS"]
        S["scheduler.py<br/><b>pure core</b><br/>no I/O · integer seconds"]
        R["report.py<br/>metrics · CSV · bundle.json"]
    end

    subgraph OUT["Outputs"]
        CSV["plan_S1..S3.csv"]
        B["bundle.json<br/>passes, contacts,<br/>decision log, metrics"]
    end

    subgraph VV["Verification"]
        T["pytest<br/>test_SCH_001..010"]
        M["make_rvtm.py"]
        RV["rvtm.csv<br/>+ evidence"]
        G["golden-file test<br/>JS ≡ Python"]
    end

    WEB["🌐 presentation/<br/>verified replay + what-if"]

    TLE --> P
    ST --> P
    HZ --> P
    P -- passes --> S
    RQ --> S
    S -- contacts, log --> R
    R --> CSV
    R --> B
    B --> WEB
    T --> M --> RV
    S -. hashed outputs .-> G
    G -. guards .-> WEB
```

### The scheduling cycle

Two algorithms are implemented. **Priority-weighted greedy (PW)** is the default; **earliest-start greedy (ES)**
is the baseline it was traded against.

```mermaid
flowchart TD
    A([Requests + passes]) --> B["Sort requests<br/>PW: priority, window end, ID<br/>ES: window start, priority, ID"]
    B --> C{Next request}
    C --> D["Find candidate slots:<br/>inside a pass ∩ request window,<br/>≥ min duration, turnaround respected"]
    D --> E{Free slot?}
    E -- yes --> F["✅ placed<br/>earliest start, then station ID"]
    E -- no --> G{"PW only: slot held by<br/>strictly lower priority?"}
    G -- yes --> H["⚠️ preempt fewest contacts<br/>queue the displaced requests"]
    H --> F
    G -- no --> I["❌ rejected with one reason code<br/>NO_PASS_IN_WINDOW · PASS_TOO_SHORT<br/>ANTENNA_CONFLICT · STATION_OUTAGE"]
    F --> J{Displaced requests queued?}
    J -- yes --> K["try to re-place<br/>✅ re-placed or ❌ PREEMPTED"]
    J -- no --> C
    K --> C
    I --> C
    C -- done --> L([Plan + metrics + ordered decision log])
```

Every step writes an event (`considered`, `placed`, `rejected`, `preempted`, `re-placed`) to an append-only
**decision log**, so an operator can see exactly why each request ended up where it did.

### Three operational scenarios

| | Scenario | What happens |
|---|---|---|
| **S1** | Routine 24 h plan | Schedule all 80 requests from scratch. |
| **S2** | Station outage | At 06:00Z the busiest station (POGO) goes down. Contacts already executed are frozen, an in-progress contact is aborted, and the rest of the day is re-planned without POGO. |
| **S3** | Priority anomaly | At 12:00Z an emergency priority-1 request arrives. It takes a free slot if one exists; otherwise it preempts the lowest-priority conflicting contact, which then tries to find another slot. |

<details>
<summary><b>Life cycle of a single request (state machine)</b></summary>

```mermaid
stateDiagram-v2
    [*] --> Queued
    Queued --> Considered
    Considered --> Placed: feasible slot found
    Considered --> Unfulfilled: no feasible slot (reason code)
    Placed --> Executed: start time passes t₀ / t_a (frozen)
    Placed --> Preempted: higher-priority request needs the slot
    Placed --> Queued: in-progress contact aborted by outage
    Preempted --> Placed: re-placed elsewhere
    Preempted --> Unfulfilled: no alternative (PREEMPTED)
    Executed --> [*]
    Unfulfilled --> [*]
```

</details>

---

<a id="why"></a>
## 🧭 Why it's built this way

Every major choice traces back to a stakeholder need or a requirement. The reasoning is recorded in the repository,
not just in my head.

| Decision | Why | Where it's recorded |
|---|---|---|
| **Requirements and trade study before code** | Freezing *what* and *which algorithm* first avoids building the wrong thing. The trade was scored before any code existed, then checked against measurements rather than adjusted to fit them. | [`docs/requirements.md`](docs/requirements.md), [`docs/trade.md`](docs/trade.md) |
| **Greedy heuristics, not an optimal solver** | The trade criteria weighted priority-1 service (0.4), total service (0.3), **explainability to an operator (0.2)** and runtime (0.1). A greedy rule an operator can follow step by step, which runs in milliseconds, beat an opaque optimum for this use. | Trade study TS-01 |
| **Pure scheduling core** (no orbit library, no file I/O) | It can be tested with hand-made synthetic passes and known answers, and ported to JavaScript line for line. | [`src/scheduler.py`](src/scheduler.py) |
| **Integer seconds and total ordering** (every sort key ends in a unique ID) | Ties never depend on input order, so identical inputs give **byte-identical plans** (SCH-009). That makes a plan auditable and the port checkable. | Design decisions DD-1, DD-2 |
| **Preempt only strictly lower priority, displacing the fewest contacts** | Protects urgent work (SCH-005) without cascades of churn; displaced work is retried before it is reported lost. | DD-3 |
| **Closed set of five reason codes** | The mission operator needs to know *why* a request failed in order to re-task the same day (SCH-007). | DD-4 |
| **Frozen, dated data snapshots** | Nothing downloads at run time, so results reproduce from a clean clone. Every data source is listed with URL, date and size. | [`data/MANIFEST.md`](data/MANIFEST.md) |
| **Traceability matrix generated from test results** | The RVTM cannot claim a pass that the tests did not produce. Tests are named `test_SCH_00N_*` and mapped automatically. | [`tools/make_rvtm.py`](tools/make_rvtm.py) |
| **Hybrid presentation: verified replay and a labelled what-if mode** | Viewers can explore continuous parameters without the page pretending to be the verified system. A golden-file test blocks the what-if mode if the JavaScript and Python schedulers ever disagree. | Decision D-02 |
| **Formal change control** | Real station coordinates (CR-01) and the terrain-aware mask (CR-02) were scope changes, so each was recorded, assessed and approved before becoming the default. | [`docs/requirements.md`](docs/requirements.md) §1 |

### Systems engineering flow

```mermaid
flowchart LR
    N["Stakeholder needs<br/>operator · scheduler · maintenance"] --> C["ConOps<br/>S1 · S2 · S3"]
    C --> R["Requirements<br/>SCH-001..010"]
    R --> T["Trade study<br/>ES vs PW"]
    T --> D["Design + SysML<br/>15 views"]
    D --> I["Implementation<br/>Python + JS port"]
    I --> V["Tests<br/>117 pytest + Node"]
    V --> M["RVTM<br/>generated"]
    M -. "verifies" .-> R
    V -. "confirms scores" .-> T
    I -. "validates against" .-> C
```

<details>
<summary><b>SysML: requirement traceability and one scheduling cycle (click to expand)</b></summary>

<p align="center"><img src="model/svg/07_req_traceability.svg" alt="SysML requirement diagram: SCH-001 to SCH-010 with satisfy and verify relationships" width="100%"></p>
<p align="center"><img src="model/svg/08_act_schedule_one_cycle.svg" alt="SysML activity diagram of one scheduling cycle" width="100%"></p>

All 15 diagrams are listed in [`model/svg/README.md`](model/svg/README.md). They are drawn by a script
([`model/gen_sysml.py`](model/gen_sysml.py)) from the code and requirements, so they stay in step with both.

</details>

---

<a id="results"></a>
## 📊 Results

<p align="center">
  <img src="docs/assets/results-algorithms.svg" alt="Bar charts: priority-1 requests served, ES 58/42/54 % against PW 83/67/85 % in S1/S2/S3; all requests served equal for both, 74/39/73 %" width="100%">
</p>

| Real satellite set, priority-weighted | S1 routine | S2 POGO outage | S3 anomaly |
|---|---|---|---|
| Requests fulfilled | 59 / 80 (73.8 %) | 31 / 80 (38.8 %) | 59 / 81 (72.8 %) |
| Priority-1 fulfilled | 10 / 12 (83.3 %) | 8 / 12 (66.7 %) | 11 / 13 (84.6 %) |
| Utilization POGO / BOSS / HULA | 11.5 / 3.3 / 1.5 % | 2.1 / 3.4 / 2.1 % | 11.4 / 3.3 / 1.5 % |
| Preemptions | 0 | 5 | 1 |

**Key findings**

- **Priority-weighted wins where it matters.** It serves every priority-1 request that is physically servable in S1.
  The two it misses have passes too short for the requested duration, so no algorithm could serve them.
- **No throughput penalty.** Total fulfilment is identical on the real satellite set and 1–2 requests *higher* on the
  generated set, so the result does not depend on the dataset.
- **Outage resilience is a network-design question.** Losing the high-latitude site (POGO) halves fulfilment,
  because each polar orbiter passes over it about 12 times a day against 3–4 at New Boston and 3 at Kaena Point.
- **Elevation mask matters far more than turnaround.** Across the 144-run grid (S1, real set), raising the mask from 0° to
  15° cuts fulfilment from about 91 % to 49 %, while turnaround from 60 s to 300 s barely moves it.
- **Fast:** re-planning takes about 2–3 ms against the 10 s requirement, over 3,000 times inside the limit.

**Verification:** all 10 requirements pass (106 / 106 requirement tests; see [`trace/rvtm.csv`](trace/rvtm.csv)).
The browser's pass computation agrees with Python's skyfield to within 1 s at every mask, against a ±5 s requirement.

> [!IMPORTANT]
> These results come from one seeded request set (80 requests) and a load that leaves antennas lightly used
> (POGO about 12 %). They demonstrate the method, not a general performance claim. See the limits in
> [`docs/trade.md`](docs/trade.md).

---

<a id="production"></a>
## 🚀 From prototype to production

### Why a production version matters

Satellite ground networks, government and commercial alike, are **shared, oversubscribed and safety-relevant**.
A production-grade version of this scheduler would deliver value in five ways:

| Impact | How this prototype demonstrates it |
|---|---|
| **More mission data, fewer lost contacts** | Smarter placement recovers contacts that conflict deconfliction would otherwise delete. PW served 3 more urgent requests than ES in S1 at no cost to the total. |
| **Faster response to failures** | Re-planning after an outage takes milliseconds instead of a manual deconfliction cycle, so operators can act within the same shift. |
| **Operator trust and auditability** | Every decision is logged with its cause, and identical inputs give byte-identical plans. That is the basis for accrediting and defending an automated schedule. |
| **Better capital decisions** | Sensitivity analysis shows where an investment pays off. Here, a lower elevation mask or an extra high-latitude antenna buys far more capacity than faster turnaround. |
| **Lower verification cost** | Requirements traced automatically to tests make every change re-verifiable in minutes, which matters in regulated and defence environments. |

### What would change for production

| Area | Prototype (now) | Production |
|---|---|---|
| Scale | 6 satellites, 3 single-antenna sites, 80 requests | Hundreds of satellites, multi-antenna sites, hundreds of requests a day |
| Algorithm | Greedy with preemption (explainable, ms runtime) | Greedy as the fast first pass, plus an optimization solver (MILP or CP-SAT) benchmarked against it, with the same explainable log |
| Physics | Elevation mask, terrain horizon, turnaround | Antenna slew dynamics, RF link budget, sun and RF interference keep-outs, maintenance windows |
| Data | Frozen, dated TLE snapshot | Live element-set ingestion with staleness checks; rolling-horizon re-planning |
| Interface | CLI, CSV, static web page | Service API, operator UI with approve and override, integration with mission planning systems |
| Assurance | pytest, generated RVTM, golden-file port test | CI/CD, load and fault-injection testing, security hardening and accreditation |

---

<a id="quick-start"></a>
## ⚡ Quick start

Requires **Python 3.11+**; Node 18+ only for the JavaScript tests.

```bash
git clone https://github.com/giba12/-Ground-Network-Contact-Scheduler.git contact-scheduler
cd contact-scheduler
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
```

Run everything (tests, traceability matrix, three scenarios, 144-point grid and presentation data) with one command:

```bash
python run_all.py
```

Or step by step:

```bash
python -m pytest --junitxml=results.xml          # 117 tests, about 4 minutes
python tools/make_rvtm.py                        # results.xml -> trace/rvtm.csv
python -m src.cli all --config config --out out  # S1-S3 plans, metrics, bundle.json
node --test presentation/test/*.test.js          # JS port vs Python golden file
python3 -m http.server 8000 --directory presentation   # then open http://localhost:8000
```

Switch algorithm (`priority_weighted` or `earliest_start`), satellite set (`real` or `generated`) or the terrain
mask in [`config/run.yaml`](config/run.yaml). Reproduce the trade-study tables with
`python tools/compare_algorithms.py`, and the README figures with `python tools/make_readme_figures.py`.

The **[technical reference](docs/TECHNICAL.md)** documents every input, output, command, presentation scene, the
terrain-mask method and the JavaScript port in full.

---

## 📁 Repository layout

```text
├── src/            Python service: passes.py · scheduler.py · report.py · cli.py · terrain.py · dem.py
├── tests/          117 tests: test_SCH_001_* … test_SCH_010_* by requirement, plus test_cli_paths.py
├── docs/           ConOps · requirements · trade study · technical reference · README figures
├── model/          SysML views (15 SVGs) and the script that draws them
├── config/         stations, satellites (real + generated), requests, run settings, terrain horizons
├── data/           dated CelesTrak snapshot and MANIFEST of every external source
├── trace/          generated RVTM and per-requirement evidence files
├── tools/          data fetch/freeze, request generation, RVTM, grid runs, golden file, figures
├── presentation/   zero-dependency web presentation, JS scheduler port and its tests
├── linkedin/       carousel and post summarising the project for a general audience
└── run_all.py      one command from clean clone to every result
```

---

## 🔎 Status and limitations

**Done:** ConOps, requirements and trade study; trade-study confirmation on both satellite sets; scheduler with
outage and anomaly scenarios, decision log and `bundle.json`; tests for SCH-001 to SCH-010 and the generated RVTM;
terrain-aware mask (CR-02, approved); interactive presentation with a JavaScript port verified against Python.

**Open items, stated plainly:**

- The requirements are drafts awaiting formal approval (only change note CR-02 is approved).
- The SysML views are script-drawn from the code; the Papyrus BDD and activity-diagram export named in the brief
  has not been made.
- The presentation has been checked in headless Edge, not yet by hand in other browsers.
- The hours log (`notes/hours.csv`) has not been filled in.
- Out of scope by design: RF link budget, antenna slew, command content, telemetry processing and operator data.

---

<p align="center">
  <sub><b>Notional system · self-directed practice.</b> Station coordinates are public reference data; masks,
  turnaround, antenna count and requests are notional. Satellite elements: CelesTrak. Coastlines: Natural Earth
  (public domain). Elevation: AWS Terrain Tiles (USGS, NASA SRTM, PGC, NOAA); see <a href="data/MANIFEST.md">data/MANIFEST.md</a>.</sub>
</p>
