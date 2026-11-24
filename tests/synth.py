"""Builders for synthetic scheduler inputs: no orbit propagation, small integer times.

Notional system · self-directed practice.
"""
from src.model import Params, Pass, Request, Station, PRIORITY_WEIGHTED


def station(sid="STA", turnaround_s=180, mask_deg=5.0):
    return Station(sid, 0.0, 0.0, 0.0, mask_deg, turnaround_s)


def mk_pass(aos, los, sat="SAT", station_id="STA"):
    return Pass(sat, station_id, aos, (aos + los) // 2, los, 45.0)


def req(req_id, priority=2, dur=400, window_start=0, window_end=86400, sat="SAT"):
    return Request(req_id, sat, priority, dur, window_start, window_end)


def params(algorithm=PRIORITY_WEIGHTED, **kw):
    return Params(algorithm=algorithm, horizon_start=0, horizon_s=86400, **kw)
