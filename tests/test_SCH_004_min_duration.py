"""SCH-004: every contact lasts at least its request's minimum duration.

Notional system · self-directed practice.
"""
import pytest

from src import scheduler
from synth import mk_pass, params, req, station


def test_SCH_004_pass_shorter_than_minimum_is_rejected_pass_too_short():
    res = scheduler.schedule([mk_pass(0, 100)], [req("R1", dur=120)], [station()], params())
    assert res.contacts == []
    assert [(u.req_id, u.reason) for u in res.unfulfilled] == [("R1", "PASS_TOO_SHORT")]


def test_SCH_004_pass_exactly_the_minimum_is_accepted():
    res = scheduler.schedule([mk_pass(0, 120)], [req("R1", dur=120)], [station()], params())
    assert [(c.start, c.end) for c in res.contacts] == [(0, 120)]


def test_SCH_004_window_overlap_shorter_than_minimum_is_rejected():
    """The pass is long, but the request window only overlaps it for 100 s."""
    res = scheduler.schedule([mk_pass(0, 5000)], [req("R1", dur=120, window_start=0, window_end=100)],
                             [station()], params())
    assert res.contacts == []
    assert res.unfulfilled[0].reason == "PASS_TOO_SHORT"


@pytest.mark.parametrize("name", ["S1", "S2", "S3"])
def test_SCH_004_all_real_contacts_meet_minimum(scen, name):
    by_id = {r.req_id: r for r in scen["requests"][name]}
    result = scen["results"][name]
    assert result.contacts
    for c in result.contacts:
        assert c.end - c.start >= by_id[c.req_id].min_duration_s, c


def test_SCH_004_contacts_last_exactly_the_minimum(scen):
    """DD-1: a contact is exactly min_duration_s, so SCH-004 is an equality in practice."""
    by_id = {r.req_id: r for r in scen["requests"]["S1"]}
    assert all(c.end - c.start == by_id[c.req_id].min_duration_s for c in scen["results"]["S1"].contacts)


def test_SCH_004_evidence(scen, evidence):
    n = sum(len(scen["results"][k].contacts) for k in ("S1", "S2", "S3"))
    evidence("sch004.txt", f"SCH-004: {n} contacts across S1-S3 checked against their minimum duration; "
             "short-pass requests are tested for PASS_TOO_SHORT (result in results.xml).")
