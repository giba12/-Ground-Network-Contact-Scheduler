"""SCH-003 (turnaround) and SCH-005 (priority): known-answer tests on the scheduler alone.

Synthetic passes and requests, small integer times, no orbit propagation.
SCH-003 also has a plan property test over the real S1-S3 plans.
Notional system · self-directed practice.
"""
import pytest

from src import scheduler
from src.model import EARLIEST_START, PRIORITY_WEIGHTED
from synth import mk_pass, params, req, station

TA = 180


def gaps(contacts):
    cs = sorted(contacts, key=lambda c: c.start)
    return [b.start - a.end for a, b in zip(cs, cs[1:])]


# ---- SCH-003 ---------------------------------------------------------------

@pytest.mark.parametrize("alg", [PRIORITY_WEIGHTED, EARLIEST_START])
def test_SCH_003_second_request_rejected_when_only_fits_without_turnaround(alg):
    """Pass of 800 s: 400 + 400 fits only if the turnaround gap is ignored."""
    res = scheduler.schedule([mk_pass(1000, 1800)], [req("R1", dur=400), req("R2", dur=400)],
                             [station(turnaround_s=TA)], params(alg))
    assert len(res.contacts) == 1
    assert [(u.req_id, u.reason) for u in res.unfulfilled] == [("R2", "ANTENNA_CONFLICT")]


@pytest.mark.parametrize("alg", [PRIORITY_WEIGHTED, EARLIEST_START])
def test_SCH_003_contacts_separated_by_at_least_turnaround(alg):
    res = scheduler.schedule([mk_pass(1000, 3000)], [req("R1", dur=400), req("R2", dur=400)],
                             [station(turnaround_s=TA)], params(alg))
    assert len(res.contacts) == 2
    assert gaps(res.contacts) == [TA]      # earliest feasible start: exactly the turnaround


def test_SCH_003_gap_exactly_turnaround_is_allowed_one_second_less_is_not():
    # 400 + 180 + 400 = 980 s fits exactly; 979 s does not.
    ok = scheduler.schedule([mk_pass(0, 980)], [req("R1"), req("R2")], [station(turnaround_s=TA)], params())
    short = scheduler.schedule([mk_pass(0, 979)], [req("R1"), req("R2")], [station(turnaround_s=TA)], params())
    assert len(ok.contacts) == 2
    assert len(short.contacts) == 1


def test_SCH_003_turnaround_is_per_station():
    stations = [station("A", turnaround_s=100), station("B", turnaround_s=300)]
    passes = [mk_pass(0, 5000, station_id="A", sat="S1"), mk_pass(0, 5000, station_id="B", sat="S2")]
    reqs = [req("R1", sat="S1"), req("R2", sat="S1"), req("R3", sat="S2"), req("R4", sat="S2")]
    res = scheduler.schedule(passes, reqs, stations, params())
    for sid, ta in (("A", 100), ("B", 300)):
        assert gaps([c for c in res.contacts if c.station_id == sid]) == [ta]


def test_SCH_003_turnaround_override_is_respected():
    res = scheduler.schedule([mk_pass(0, 5000)], [req("R1"), req("R2")], [station(turnaround_s=TA)],
                             params(turnaround_s_override=600))
    assert gaps(res.contacts) == [600]


@pytest.mark.parametrize("name", ["S1", "S2", "S3"])
def test_SCH_003_plan_property_s1_s3(ctx, scen, name):
    """No plan on the real passes violates the gap on any antenna (this also forbids overlap)."""
    result = scen["results"][name]
    assert result.contacts, f"{name} produced an empty plan"
    for st in ctx["stations"]:
        g = gaps([c for c in result.contacts if c.station_id == st.id])
        assert all(x >= st.turnaround_s for x in g), f"{name} {st.id}: gaps {sorted(g)[:3]} < {st.turnaround_s}"


# ---- SCH-005 ---------------------------------------------------------------

def test_SCH_005_priority_1_placed_priority_3_rejected_when_room_for_one():
    # The low-priority request has the earlier id and the earlier window end; priority still wins.
    reqs = [req("R1", priority=3, window_end=1000), req("R2", priority=1, window_end=5000)]
    res = scheduler.schedule([mk_pass(0, 500)], reqs, [station()], params())
    assert [c.req_id for c in res.contacts] == ["R2"]
    assert [(u.req_id, u.reason) for u in res.unfulfilled] == [("R1", "ANTENNA_CONFLICT")]


def test_SCH_005_lower_priority_goes_to_a_later_pass_when_one_exists():
    reqs = [req("R1", priority=3), req("R2", priority=1)]
    res = scheduler.schedule([mk_pass(0, 500), mk_pass(2000, 2500)], reqs, [station()], params())
    by = {c.req_id: c for c in res.contacts}
    assert by["R2"].start == 0 and by["R1"].start == 2000


def test_SCH_005_equal_priority_resolved_by_req_id():
    reqs = [req("R2", priority=2), req("R1", priority=2)]          # input order reversed on purpose
    res = scheduler.schedule([mk_pass(0, 500)], reqs, [station()], params())
    assert [c.req_id for c in res.contacts] == ["R1"]
    assert [u.req_id for u in res.unfulfilled] == ["R2"]


def test_SCH_005_priority_1_preempts_placed_priority_3():
    """S3 shape: the plan already holds a priority-3 contact; a priority-1 request arrives."""
    p = params(anomaly_t=0)
    stations = [station()]
    base = scheduler.schedule([mk_pass(0, 500)], [req("R3", priority=3)], stations, params())
    assert [c.req_id for c in base.contacts] == ["R3"]
    res = scheduler.insert(base, [mk_pass(0, 500)], [req("R3", priority=3)], stations, p, req("A1", priority=1))
    assert [c.req_id for c in res.contacts] == ["A1"]
    assert [(u.req_id, u.reason) for u in res.unfulfilled] == [("R3", "PREEMPTED")]


def test_SCH_005_a_contact_that_has_started_is_not_taken_by_a_higher_priority_request():
    """The exception in SCH-005: R3 started at 0, so a priority-1 request arriving at 100 cannot displace it."""
    base = scheduler.schedule([mk_pass(0, 500)], [req("R3", priority=3)], [station()], params())
    res = scheduler.insert(base, [mk_pass(0, 500)], [req("R3", priority=3)], [station()], params(anomaly_t=100),
                           req("A1", priority=1))
    assert [c.req_id for c in res.contacts] == ["R3"]
    assert [(u.req_id, u.reason) for u in res.unfulfilled] == [("A1", "ANTENNA_CONFLICT")]


def test_SCH_005_equal_priority_is_never_preempted():
    p = params(anomaly_t=0)
    base = scheduler.schedule([mk_pass(0, 500)], [req("R1", priority=2)], [station()], params())
    res = scheduler.insert(base, [mk_pass(0, 500)], [req("R1", priority=2)], [station()], p,
                           req("A1", priority=2))
    assert [c.req_id for c in res.contacts] == ["R1"]
    assert [(u.req_id, u.reason) for u in res.unfulfilled] == [("A1", "ANTENNA_CONFLICT")]


def test_SCH_005_earliest_start_never_preempts():
    """DD-3: earliest-start greedy does not displace, even for a higher priority."""
    p = params(EARLIEST_START, anomaly_t=0)
    base = scheduler.schedule([mk_pass(0, 500)], [req("R3", priority=3)], [station()], params(EARLIEST_START))
    res = scheduler.insert(base, [mk_pass(0, 500)], [req("R3", priority=3)], [station()], p,
                           req("A1", priority=1))
    assert [c.req_id for c in res.contacts] == ["R3"]
    assert not any(e.event == "preempted" for e in res.log[len(base.log):])


def test_SCH_005_displaced_request_is_replaced_on_another_pass():
    p = params(anomaly_t=0)
    passes = [mk_pass(0, 500), mk_pass(3000, 3500)]
    base = scheduler.schedule(passes, [req("R3", priority=3)], [station()], params())
    # A1's window only covers the first pass, so preemption is its only option; R3 can move.
    res = scheduler.insert(base, passes, [req("R3", priority=3)], [station()], p,
                           req("A1", priority=1, window_end=500))
    by = {c.req_id: c for c in res.contacts}
    assert by["A1"].start == 0 and by["R3"].start == 3000 and not res.unfulfilled
    events = [(e.event, e.req_id) for e in res.log[len(base.log):]]
    assert events == [("considered", "A1"), ("preempted", "R3"), ("placed", "A1"), ("re-placed", "R3")]


def test_evidence_sch003_sch005(evidence):
    evidence("sch003.txt", "SCH-003: turnaround known-answer cases and S1-S3 plan property are in "
             "(see tests/test_SCH_003_005_synthetic.py::test_SCH_003_*; result in results.xml).")
    evidence("sch005.txt", "SCH-005: priority 1 placed over priority 3 with room for one contact; equal "
             "priorities resolved by req_id; priority-1 preemption with re-placement or PREEMPTED are tested in "
             "(tests/test_SCH_003_005_synthetic.py::test_SCH_005_*; result in results.xml).")
