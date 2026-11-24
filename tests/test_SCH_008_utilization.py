"""SCH-008: utilization per station as a percentage of the horizon, to 0.1 %.

Known-answer test: one station with two 4,320 s contacts gives 10.0 %.
Notional system · self-directed practice.
"""
from decimal import ROUND_HALF_UP, Decimal

import pytest

from src import report, scheduler
from synth import mk_pass, params, req, station


def test_SCH_008_two_4320_s_contacts_give_10_percent():
    stations = [station("A"), station("B")]
    reqs = [req("R1", dur=4320, sat="S1"), req("R2", dur=4320, sat="S1")]
    p = params()
    res = scheduler.schedule([mk_pass(0, 20000, station_id="A", sat="S1")], reqs, stations, p)
    assert sorted(c.end - c.start for c in res.contacts) == [4320, 4320]
    m = report.metrics(res, reqs, stations, p)
    assert m["utilization_pct"] == {"A": 10.0, "B": 0.0}


def test_SCH_008_turnaround_is_not_counted_as_utilized():
    reqs = [req("R1", dur=4320), req("R2", dur=4320)]
    res = scheduler.schedule([mk_pass(0, 20000)], reqs, [station(turnaround_s=180)], params())
    assert res.contacts[1].start - res.contacts[0].end == 180
    assert report.metrics(res, reqs, [station()], params())["utilization_pct"]["STA"] == 10.0


@pytest.mark.parametrize("seconds,expected", [(0, 0.0), (43, 0.0), (44, 0.1), (86400, 100.0), (4320, 5.0)])
def test_SCH_008_rounds_half_up_to_tenth_of_a_percent(seconds, expected):
    """43.2 s is 0.05 %: 43 s rounds down, 44 s rounds up to 0.1."""
    assert report._pct10(seconds, 86400) == expected


@pytest.mark.parametrize("name", ["S1", "S2", "S3"])
def test_SCH_008_real_plans_report_every_station_and_match_hand_calculation(ctx, scen, name):
    result, requests = scen["results"][name], scen["requests"][name]
    m = report.metrics(result, requests, ctx["stations"], scen["params"][name])
    assert set(m["utilization_pct"]) == {s.id for s in ctx["stations"]}
    for st in ctx["stations"]:
        secs = sum(c.end - c.start for c in result.contacts if c.station_id == st.id)
        want = (Decimal(secs) * 100 / Decimal(86400)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        assert m["utilization_pct"][st.id] == float(want), st.id


def test_SCH_008_evidence(ctx, scen, evidence):
    lines = ["SCH-008: utilization % per station (GAO reference line 70 %)"]
    for k in ("S1", "S2", "S3"):
        m = report.metrics(scen["results"][k], scen["requests"][k], ctx["stations"], scen["params"][k])
        lines.append(f"{k}: {m['utilization_pct']}")
    evidence("sch008.txt", "\n".join(lines))
