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

**Measured 2026-11-24** with the committed configuration: real satellite set (snapshot 2026-11-22), the 80
requests generated with seed 20261123, mask and turnaround per `config/stations.yaml`, S2 = POGO out from
2026-11-23T06:00Z, S3 = priority-1 request A001 (N41599, 300 s) at 12:00Z. Only `algorithm` differs between
the two columns. Runtime is the median of 30 calls of the scheduler alone, with passes already computed (the
same basis as SCH-006); it excludes the pass computation, which is identical for both algorithms. Reproduce
all tables in sections 2 and 2.1 with `python tools/compare_algorithms.py`; only the runtime row varies
between runs.

**Re-measured 2026-11-30 with the terrain mask on (CR-02, approved).** Every count in sections 2 and 2.1
(fulfilment, priority-1 fulfilment, preemptions, decision-log events and the missed requests) is unchanged for both
satellite sets, so the findings and TS-01 stand. The measurements below were first made with the flat mask; the
runtimes shown are from that first run.

| Measured | ES S1 | PW S1 | ES S2 | PW S2 | ES S3 | PW S3 |
|---|---|---|---|---|---|---|
| Priority-1 fulfilled % | 58.3 (7/12) | **83.3** (10/12) | 41.7 (5/12) | **66.7** (8/12) | 53.8 (7/13) | **84.6** (11/13) |
| All fulfilled % | 73.8 (59/80) | 73.8 (59/80) | 38.8 (31/80) | 38.8 (31/80) | 72.8 (59/81) | 72.8 (59/81) |
| Runtime, 24 h (s) | 0.0034 | 0.0040 | 0.0015 | 0.0024 | 0.0004 | 0.0006 |
| Preemptions | n/a (0) | 0 | n/a (0) | 5 | n/a (0) | 1 |
| Decision-log events | 160 | 160 | 224 | 232 | 162 | 164 |

Findings:

1. **Priority-1 fulfilment** (weight 0.4) strongly favours PW in all three scenarios, by 25 points in S1 and S2
   and 31 in S3. In S1, PW's two missed priority-1 requests (R030, R058) are `PASS_TOO_SHORT`, so no
   algorithm could serve them; PW serves every feasible priority-1 request. ES misses three feasible ones
   (R028, R064, R070, all `ANTENNA_CONFLICT`) because earlier low-priority requests took the slots.
2. **All requests fulfilled** (weight 0.3) is identical: 59/80, 31/80 and 59/81. PW gains priority-1 contacts
   without losing total throughput, because the displaced requests are either re-placed or would have been
   lost to conflicts anyway. This is a small-sample result (one seed, one load) and does not show that the
   totals are equal in general.
3. **In S1, PW does not preempt at all** (0 preemptions). Its advantage there comes purely from placing
   requests in priority order. Preemption matters only in S2 (5) and S3 (1).
4. **Runtime** (weight 0.1): both are milliseconds, over 2000 times under the 10 s replan limit. PW is
   1.2 to 1.6 times slower, which is immaterial at this scale.
5. **Explainability** (weight 0.2) is judged from the log. ES's log for the S3 anomaly is two events and ends
   in a rejection with no cause beyond the conflict. PW's is four events and names the cause of every move.
   Both are complete event by event, but PW's chain takes more words, as estimated.

Decision-log excerpt, S3 (A001 arrives at 12:00Z; sequence numbers continue from the S1 log):

| seq | ES | PW |
|---|---|---|
| 161 | `considered` A001 | `considered` A001 |
| 162 | `rejected` A001, `ANTENNA_CONFLICT` | `preempted` R080 at POGO, reason `PREEMPTED_BY:A001` |
| 163 | | `placed` A001 at POGO, 12:48:01Z |
| 164 | | `rejected` R080, `PREEMPTED` (no alternative slot) |

**Result of the confirmation.** The measured results do not contradict the estimated scores: priority-1 (ES
lower, PW higher), all-fulfilled (equal) and runtime (both fast, PW slightly slower) agree with the scores in
section 1, and the logs support the explainability scores. The estimates stay as written, no revised scores
are needed, and **TS-01 stands: PW is the implemented default**.

Limits of this confirmation: one request set (seed 20261123), one satellite set, and the S1 load leaves
utilization low (POGO 11.5 %), so contention is mostly at BOSS and HULA. The scores are judgments on a 1 to 5
scale, and the explainability score rests on log length rather than on an operator's reading. Section 2.1
repeats the comparison on the generated satellite set to test whether the result depends on the dataset.

### 2.1 Same comparison on the generated satellite set

Measured 2026-11-24. Everything is as above except `satellite_set: generated` (two planes of three, 550 km,
97.6°, `config/satellites_generated.yaml`). The same 80 requests are used, because `requests.yaml` refers to
satellites by sorted index. The generated set gives 111 passes (POGO 73, BOSS 22, HULA 16) against 112 for the
real set.

| Measured | ES S1 | PW S1 | ES S2 | PW S2 | ES S3 | PW S3 |
|---|---|---|---|---|---|---|
| Priority-1 fulfilled % | 58.3 (7/12) | **83.3** (10/12) | 50.0 (6/12) | **66.7** (8/12) | 53.8 (7/13) | **84.6** (11/13) |
| All fulfilled % | 77.5 (62/80) | **78.8** (63/80) | 42.5 (34/80) | **43.8** (35/80) | 76.5 (62/81) | **79.0** (64/81) |
| Runtime, 24 h (s) | 0.0035 | 0.0038 | 0.0020 | 0.0024 | 0.0005 | 0.0006 |
| Preemptions | n/a (0) | 0 | n/a (0) | 4 | n/a (0) | 1 |

Comparison with the real set:

1. **The priority-1 result holds.** PW beats ES by 25.0, 16.7 and 30.8 points in S1, S2 and S3. In S1 the
   priority-1 counts (7/12 and 10/12) are identical to the real set, and so are the requests missed: ES misses
   R028, R064 and R070 (`ANTENNA_CONFLICT`); PW misses R030 and R058, which no algorithm could serve (R030 has
   no pass in its window here, and was a too-short pass in the real set). The two planes are deliberately
   mirrored, so a similar contention pattern at BOSS and HULA is plausible; I did not investigate it further.
2. **Total fulfilment is not equal on this set.** PW is ahead by 1, 1 and 2 requests (1.3, 1.3 and 2.5
   points). Finding 2 in section 2 (equal totals) therefore holds on the real set only. The estimates scored
   both algorithms 4 on this criterion, and a gap of one or two requests in 80 does not call for a revised
   score. It does mean the criterion is not a tie in general, and it favours PW.
3. **Preemption recovers requests more often here.** In S3 the anomaly A001 preempted R023 at POGO, and R023
   was re-placed at BOSS (`re-placed`), so nothing was lost. On the real set the displaced R080 had no
   alternative and ended `PREEMPTED`. In S2, 4 contacts were preempted and 3 requests ended `PREEMPTED`.
4. **Runtime** is again milliseconds for both, with PW slightly slower.

Decision-log excerpt, S3, generated set (PW; ES again rejects A001 with `ANTENNA_CONFLICT` at seq 162):

| seq | PW |
|---|---|
| 161 | `considered` A001 |
| 162 | `preempted` R023 at POGO, `PREEMPTED_BY:A001` |
| 163 | `placed` A001 at POGO |
| 164 | `re-placed` R023 at BOSS |

**Result.** The trade-study result does not depend on the dataset: priority-weighted is ahead on priority-1
fulfilment in all six scenario and set combinations and never behind on total fulfilment. No scores are
revised, and TS-01 stands. The limits above still apply: one request set (seed 20261123), and low utilization
(POGO 12.8 % on this set).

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
