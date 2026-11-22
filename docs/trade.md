# Trade study and decisions — Notional system · self-directed practice

Draft of 2026-11-22 for review.

## 1. Algorithm trade study (SE-5)

**Question.** Which placement algorithm should the scheduler implement: earliest-start greedy (ES) or
priority-weighted greedy with preemption (PW)? Both are defined in `docs/requirements.md` (DD-2, DD-3).

**Criteria and weights (fixed before scoring).**

| Criterion | Weight |
|---|---|
| Priority-1 requests fulfilled (%) | 0.4 |
| All requests fulfilled (%) | 0.3 |
| Explainability of each decision to an operator | 0.2 |
| Runtime for a 24 h horizon | 0.1 |

**Scoring scale.** 1 (poor) to 5 (best). Scores below are estimates made *before any code exists*; section 2 says
how they will be checked against measured results.

| Criterion (weight) | ES | PW | Reasoning |
|---|---|---|---|
| Priority-1 fulfilled (0.4) | 2 | 5 | ES ignores priority except as a tie-break, so early low-priority requests can occupy the scarce BOSS and HULA passes. PW places priority 1 first and can displace lower-priority contacts. |
| All fulfilled (0.3) | 4 | 4 | Both are greedy and non-optimal. PW's preemption can cost some low-priority requests but re-placement recovers most. |
| Explainability (0.2) | 4 | 3 | ES's rule is one sentence ("first come, first placed"). PW's decisions are still logged event by event (`considered`, `placed`, `preempted`, `re-placed`, `rejected`), but a preemption chain needs more words. |
| Runtime (0.1) | 5 | 4 | Both are sorts plus slot searches over a few hundred passes. PW adds a retry pass. Neither is near the 10 s replan limit. |

| | ES | PW |
|---|---|---|
| Weighted score | 0.4×2 + 0.3×4 + 0.2×4 + 0.1×5 = **3.3** | 0.4×5 + 0.3×4 + 0.2×3 + 0.1×4 = **4.2** |

**Sensitivity.** PW minus ES is 3·w(priority-1) − w(explainability) − w(runtime). At the fixed weights this is
1.2 − 0.2 − 0.1 = +0.9. PW stays ahead as long as 3·w(priority-1) exceeds the
explainability and runtime weights together (0.3 here), that is, unless the priority-1 weight falls below
0.1 with the others unchanged.

**Decision TS-01.** Implement priority-weighted greedy with preemption (PW). Earliest-start greedy is also
implemented, as the comparison and as the `algorithm` toggle in `config/run.yaml`, because the presentation
extension compares the two.

## 2. Confirmation after implementation

The scores above are estimates. After software step 4, run both algorithms on S1, S2 and S3 with the same seed
and record in this section: priority-1 fulfilled %, all fulfilled %, runtime, and a sample decision-log
excerpt. If the measured results contradict the scores, record the revised scores and the resulting decision as
a new entry; do not edit the estimates above. The decision log is also the evidence for the explainability
criterion, which would otherwise rest on assertion.

| Measured (to fill in) | ES | PW |
|---|---|---|
| Priority-1 fulfilled % | | |
| All fulfilled % | | |
| Runtime, 24 h (s) | | |
| Preemptions | n/a | |

## 3. Real satellite set — selection (Start-up guide step 3)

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
