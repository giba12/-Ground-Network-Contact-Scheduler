"""SCH-007: each unfulfilled request is reported with exactly one reason code from the defined set.

Notional system · self-directed practice.
"""
import pytest

from src import scheduler
from src.model import REASON_CODES
from synth import mk_pass, params, req, station


@pytest.mark.parametrize("name", ["S1", "S2", "S3"])
def test_SCH_007_every_unfulfilled_request_has_exactly_one_defined_code(scen, name):
    result, requests = scen["results"][name], scen["requests"][name]
    placed = {c.req_id for c in result.contacts}
    missing = {r.req_id for r in requests} - placed
    ids = [u.req_id for u in result.unfulfilled]
    assert sorted(ids) == sorted(missing)                    # exactly the requests not in the plan
    assert len(ids) == len(set(ids))                         # one entry (one code) per request
    assert all(u.reason in REASON_CODES for u in result.unfulfilled)


@pytest.mark.parametrize("name", ["S1", "S2", "S3"])
def test_SCH_007_fulfilled_plus_unfulfilled_equals_total(scen, name):
    result, requests = scen["results"][name], scen["requests"][name]
    assert len(result.contacts) + len(result.unfulfilled) == len(requests)


def test_SCH_007_code_NO_PASS_IN_WINDOW():
    res = scheduler.schedule([mk_pass(0, 500)], [req("R1", window_start=1000, window_end=2000)],
                             [station()], params())
    assert [u.reason for u in res.unfulfilled] == ["NO_PASS_IN_WINDOW"]


def test_SCH_007_code_PASS_TOO_SHORT():
    res = scheduler.schedule([mk_pass(0, 100)], [req("R1", dur=300)], [station()], params())
    assert [u.reason for u in res.unfulfilled] == ["PASS_TOO_SHORT"]


def test_SCH_007_code_ANTENNA_CONFLICT():
    res = scheduler.schedule([mk_pass(0, 500)], [req("R1", priority=1), req("R2", priority=1)],
                             [station()], params())
    assert [(u.req_id, u.reason) for u in res.unfulfilled] == [("R2", "ANTENNA_CONFLICT")]


def test_SCH_007_code_PREEMPTED():
    base = scheduler.schedule([mk_pass(0, 500)], [req("R3", priority=3)], [station()], params())
    res = scheduler.insert(base, [mk_pass(0, 500)], [req("R3", priority=3)], [station()],
                           params(anomaly_t=0), req("A1", priority=1))
    assert [(u.req_id, u.reason) for u in res.unfulfilled] == [("R3", "PREEMPTED")]


def test_SCH_007_code_STATION_OUTAGE():
    passes = [mk_pass(1000, 1600)]
    reqs = [req("R1", dur=300)]
    base = scheduler.schedule(passes, reqs, [station()], params())
    assert len(base.contacts) == 1
    res = scheduler.replan(base, passes, reqs, [station()], params(outage_station="STA", outage_t0=500))
    assert [(u.req_id, u.reason) for u in res.unfulfilled] == [("R1", "STATION_OUTAGE")]


def test_SCH_007_outage_recodes_an_already_unserved_request_that_only_the_failed_station_could_take():
    """R2 lost the antenna to R1 in the base plan. After the outage no station is left for it, so it is not a conflict."""
    stations = [station("A"), station("B")]
    passes = [mk_pass(1000, 1500, station_id="A")]
    reqs = [req("R1"), req("R2")]
    base = scheduler.schedule(passes, reqs, stations, params())
    assert [(u.req_id, u.reason) for u in base.unfulfilled] == [("R2", "ANTENNA_CONFLICT")]
    res = scheduler.replan(base, passes, reqs, stations, params(outage_station="A", outage_t0=500))
    assert [(u.req_id, u.reason) for u in res.unfulfilled] == [("R1", "STATION_OUTAGE"), ("R2", "STATION_OUTAGE")]
    assert [(e.event, e.req_id, e.reason) for e in res.log[len(base.log):]][-1] == ("rejected", "R2", "STATION_OUTAGE")


def test_SCH_007_outage_keeps_the_code_of_a_request_whose_passes_were_already_over():
    stations = [station("A")]
    passes, reqs = [mk_pass(0, 500, station_id="A")], [req("R1"), req("R2")]
    base = scheduler.schedule(passes, reqs, stations, params())
    res = scheduler.replan(base, passes, reqs, stations, params(outage_station="A", outage_t0=1000))
    assert [(u.req_id, u.reason) for u in res.unfulfilled] == [("R2", "ANTENNA_CONFLICT")]


def test_SCH_007_outage_keeps_the_code_when_a_healthy_station_still_has_a_slot():
    stations = [station("A"), station("B")]
    passes = [mk_pass(0, 500, station_id="A"), mk_pass(0, 500, station_id="B")]
    reqs = [req("R1"), req("R2"), req("R3")]
    base = scheduler.schedule(passes, reqs, stations, params())
    res = scheduler.replan(base, passes, reqs, stations, params(outage_station="A", outage_t0=0))
    assert [(u.req_id, u.reason) for u in res.unfulfilled] == [("R1", "ANTENNA_CONFLICT"), ("R3", "ANTENNA_CONFLICT")]


def test_SCH_007_real_outage_plan_reports_station_outage_wherever_only_the_failed_station_is_left(ctx, scen):
    p2, result = scen["p2"], scen["results"]["S2"]
    by_id = {r.req_id: r for r in ctx["requests"]}
    wrong = []
    for u in result.unfulfilled:
        r = by_id[u.req_id]
        left = {p.station_id for p in ctx["passes"] if p.sat_id == r.sat_id
                and min(p.los, r.window_end) - max(p.aos, r.window_start, p2.outage_t0) >= r.min_duration_s}
        if left == {p2.outage_station} and u.reason != "STATION_OUTAGE":
            wrong.append((u.req_id, u.reason))
    assert not wrong


def test_SCH_007_all_five_codes_are_covered_by_this_file():
    covered = {"NO_PASS_IN_WINDOW", "PASS_TOO_SHORT", "ANTENNA_CONFLICT", "PREEMPTED", "STATION_OUTAGE"}
    assert covered == set(REASON_CODES)


def test_evidence_sch007(scen, evidence):
    lines = ["SCH-007: reason-code counts per scenario"]
    for k, r in scen["results"].items():
        counts = {}
        for u in r.unfulfilled:
            counts[u.reason] = counts.get(u.reason, 0) + 1
        lines.append(f"{k}: fulfilled={len(r.contacts)} unfulfilled={len(r.unfulfilled)} {dict(sorted(counts.items()))}")
    evidence("sch007.txt", "\n".join(lines))
