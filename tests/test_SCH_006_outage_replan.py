"""SCH-006: after a station outage is declared the scheduler replans within 10 s.

Timed test (80 requests, 6 satellites, 3 stations, passes already computed), plus the replan
rules from the definitions: nothing on the failed station at or after t0, executed contacts
unchanged. Notional system · self-directed practice.
"""
import time

import pytest

from src import report, scheduler
from synth import mk_pass, params, req, station

LIMIT_S = 10.0


def test_SCH_006_replan_within_10_s(ctx, scen):
    s1 = scen["results"]["S1"]
    t = time.perf_counter()
    scheduler.replan(s1, ctx["passes"], ctx["requests"], ctx["stations"], scen["p2"])
    elapsed = time.perf_counter() - t
    assert len(ctx["requests"]) == 80 and len(ctx["sats"]) == 6 and len(ctx["stations"]) == 3
    assert elapsed <= LIMIT_S, f"replan took {elapsed:.3f} s"


def test_SCH_006_no_contact_on_failed_station_after_t0(scen):
    p2, s2 = scen["p2"], scen["results"]["S2"]
    on_failed = [c for c in s2.contacts if c.station_id == p2.outage_station]
    assert not [c for c in on_failed if c.end > p2.outage_t0], "contact on the failed station after t0"
    assert not [c for c in on_failed if c.start >= p2.outage_t0]


def test_SCH_006_executed_contacts_unchanged(scen):
    p2, s1, s2 = scen["p2"], scen["results"]["S1"], scen["results"]["S2"]
    t0, failed = p2.outage_t0, p2.outage_station
    executed = [c for c in s1.contacts
                if c.start < t0 and not (c.station_id == failed and c.end > t0)]   # in-progress is aborted
    assert executed, "scenario has no executed contacts to protect"
    kept = set(s2.contacts)
    assert all(c in kept for c in executed)


def test_SCH_006_in_progress_contact_on_failed_station_is_aborted_and_replaced_elsewhere():
    """A contact running on the failed station at t0 is aborted and its request returns to the queue."""
    stations = [station("A"), station("B")]
    passes = [mk_pass(0, 2000, station_id="A"), mk_pass(1000, 2000, station_id="B")]
    reqs = [req("R1", dur=500, window_end=3000)]
    base = scheduler.schedule(passes, reqs, stations, params())
    assert [(c.station_id, c.start, c.end) for c in base.contacts] == [("A", 0, 500)]
    res = scheduler.replan(base, passes, reqs, stations, params(outage_station="A", outage_t0=300))   # 0 < 300 < 500: in progress
    assert [(c.station_id, c.start) for c in res.contacts] == [("B", 1000)]
    assert [(e.event, e.reason) for e in res.log[len(base.log):]] == [("preempted", "STATION_OUTAGE"), ("re-placed", None)]


def test_SCH_006_in_progress_contact_with_no_alternative_is_reported_station_outage():
    stations = [station("A"), station("B")]
    passes = [mk_pass(0, 2000, station_id="A")]
    reqs = [req("R1", dur=500)]
    base = scheduler.schedule(passes, reqs, stations, params())
    res = scheduler.replan(base, passes, reqs, stations, params(outage_station="A", outage_t0=300))
    assert res.contacts == []
    assert [(u.req_id, u.reason) for u in res.unfulfilled] == [("R1", "STATION_OUTAGE")]


def test_SCH_006_real_plan_in_progress_count_is_recorded(scen):
    """On the real S1 plan no contact is in progress at t0 (the page says so); the synthetic tests above cover that case."""
    p2, s1 = scen["p2"], scen["results"]["S1"]
    assert [c for c in s1.contacts if c.station_id == p2.outage_station and c.start < p2.outage_t0 < c.end] == []


def test_SCH_006_nothing_new_is_placed_before_t0(scen):
    p2, s1, s2 = scen["p2"], scen["results"]["S1"], scen["results"]["S2"]
    base = set(s1.contacts)
    assert all(c in base for c in s2.contacts if c.start < p2.outage_t0)


def test_SCH_006_synthetic_outage_moves_contact_to_other_station_and_freezes_the_past():
    stations = [station("A"), station("B")]
    passes = [mk_pass(0, 600, station_id="A"), mk_pass(1000, 1600, station_id="A"),
              mk_pass(1200, 1800, station_id="B")]
    reqs = [req("R1", dur=300, window_end=700), req("R2", dur=300, window_start=900, window_end=2000)]
    base = scheduler.schedule(passes, reqs, stations, params())
    assert {(c.req_id, c.station_id) for c in base.contacts} == {("R1", "A"), ("R2", "A")}
    res = scheduler.replan(base, passes, reqs, stations, params(outage_station="A", outage_t0=800))
    by = {c.req_id: c for c in res.contacts}
    assert by["R1"].station_id == "A"                       # started before t0: frozen
    assert by["R2"].station_id == "B" and by["R2"].start >= 800
    assert not res.unfulfilled


def test_evidence_sch006(scen, evidence):
    s1, s2, p2 = scen["results"]["S1"], scen["results"]["S2"], scen["p2"]
    evidence("sch006.txt",
             f"SCH-006: outage at {p2.outage_station} t0={p2.outage_t0}; replan {scen['replan_s'] * 1000:.2f} ms "
             f"(limit {LIMIT_S:.0f} s); contacts S1={len(s1.contacts)} S2={len(s2.contacts)}")


def test_SCH_006_outage_summary_counts_an_aborted_in_progress_contact_as_moved():
    """An in-progress contact that replan() aborts and re-places elsewhere counts as moved (not silently dropped)."""
    stations = [station("A"), station("B")]
    passes = [mk_pass(0, 2000, station_id="A"), mk_pass(1000, 2000, station_id="B")]
    reqs = [req("R1", dur=500, window_end=3000)]
    p2 = params(outage_station="A", outage_t0=300)
    base = scheduler.schedule(passes, reqs, stations, params())
    s = report.outage_summary(base, scheduler.replan(base, passes, reqs, stations, p2), p2)
    assert (s["contacts_after_t0_in_base_plan"], s["affected_by_outage"], s["moved"], s["lost"]) == (0, 1, 1, 0)


def test_SCH_006_outage_summary_counts_an_aborted_in_progress_contact_as_lost():
    stations = [station("A"), station("B")]
    passes = [mk_pass(0, 2000, station_id="A")]
    reqs = [req("R1", dur=500)]
    p2 = params(outage_station="A", outage_t0=300)
    base = scheduler.schedule(passes, reqs, stations, params())
    s = report.outage_summary(base, scheduler.replan(base, passes, reqs, stations, p2), p2)
    assert (s["affected_by_outage"], s["moved"], s["lost"]) == (1, 0, 1)


def test_SCH_006_unknown_outage_station_is_an_error():
    """A typo in the outage station must not turn the replan into a silent no-op."""
    stations = [station("A")]
    passes, reqs = [mk_pass(0, 2000, station_id="A")], [req("R1", dur=500)]
    base = scheduler.schedule(passes, reqs, stations, params())
    with pytest.raises(ValueError, match="not a configured station"):
        scheduler.replan(base, passes, reqs, stations, params(outage_station="NOPE", outage_t0=300))
    with pytest.raises(ValueError, match="outage_t0"):
        scheduler.replan(base, passes, reqs, stations, params(outage_station="A"))
