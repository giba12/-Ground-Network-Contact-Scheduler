"""Plain data types shared by all modules. No I/O, no skyfield.

Notional system · self-directed practice.

All times are integer Unix seconds (UTC). Priorities: 1 = highest ... 3.
"""
from dataclasses import dataclass
from typing import List, Optional

PRIORITY_WEIGHTED = "priority_weighted"
EARLIEST_START = "earliest_start"
ALGORITHMS = (PRIORITY_WEIGHTED, EARLIEST_START)

REASON_CODES = (
    "NO_PASS_IN_WINDOW",
    "PASS_TOO_SHORT",
    "ANTENNA_CONFLICT",
    "PREEMPTED",
    "STATION_OUTAGE",
)
EVENTS = ("considered", "placed", "rejected", "preempted", "re-placed")


@dataclass(frozen=True)
class Station:
    id: str
    lat_deg: float
    lon_deg: float
    alt_m: float
    mask_deg: float
    turnaround_s: int


@dataclass(frozen=True)
class Pass:
    sat_id: str
    station_id: str
    aos: int
    tca: int
    los: int
    max_el_deg: float


@dataclass(frozen=True)
class Request:
    req_id: str
    sat_id: str
    priority: int
    min_duration_s: int
    window_start: int
    window_end: int


@dataclass(frozen=True)
class Contact:
    req_id: str
    sat_id: str
    station_id: str
    start: int
    end: int


@dataclass(frozen=True)
class Unfulfilled:
    req_id: str
    reason: str


@dataclass(frozen=True)
class Event:
    seq: int
    event: str
    req_id: str
    sat_id: str
    station_id: Optional[str]
    start: Optional[int]
    end: Optional[int]
    reason: Optional[str]


@dataclass(frozen=True)
class Params:
    """Everything that varies a run, built from run.yaml and the scenario."""
    algorithm: str
    horizon_start: int
    horizon_s: int = 86400
    turnaround_s_override: Optional[int] = None
    outage_station: Optional[str] = None     # S2
    outage_t0: Optional[int] = None          # S2
    anomaly_t: Optional[int] = None          # S3


@dataclass
class Result:
    contacts: List[Contact]
    unfulfilled: List[Unfulfilled]
    log: List[Event]
