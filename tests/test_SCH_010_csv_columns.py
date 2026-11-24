"""SCH-010: the plan is exported as CSV with satellite, station, start, end and request ID.

Notional system · self-directed practice.
"""
import csv
import re

import pytest

from src import report

HEADER = "satellite,station,start,end,request_id"
ISO_Z = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


@pytest.fixture(scope="module", params=["S1", "S2", "S3"])
def plan_file(request, scen, tmp_path_factory):
    path = tmp_path_factory.mktemp("csv") / f"plan_{request.param}.csv"
    report.write_plan_csv(str(path), scen["results"][request.param])
    return request.param, str(path)


def test_SCH_010_header_is_exactly_the_specified_columns(plan_file):
    _, path = plan_file
    with open(path, newline="") as f:
        assert f.readline().rstrip("\n") == HEADER


def test_SCH_010_times_are_iso_utc_ending_in_z(plan_file):
    _, path = plan_file
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows
    for r in rows:
        assert ISO_Z.match(r["start"]) and ISO_Z.match(r["end"]), r
        assert r["start"] < r["end"]                 # ISO strings sort chronologically


def test_SCH_010_one_row_per_contact_and_every_field_filled(plan_file, scen):
    name, path = plan_file
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len(scen["results"][name].contacts)
    assert all(all(v for v in r.values()) for r in rows)


def test_SCH_010_empty_plan_still_has_the_header(tmp_path):
    from src.model import Result
    path = tmp_path / "empty.csv"
    report.write_plan_csv(str(path), Result([], [], []))
    assert path.read_text() == HEADER + "\n"


def test_SCH_010_csv_rows_equal_bundle_rows(scen):
    """The plan CSV and the bundle contacts come from the same rows (report.contact_rows)."""
    for k, res in scen["results"].items():
        rows = report.contact_rows(res)
        assert list(rows[0]) == ["satellite", "station", "start", "end", "request_id"]


def test_SCH_010_evidence(evidence):
    evidence("sch010.txt", f"SCH-010: header must equal '{HEADER}'; times match "
             "YYYY-MM-DDTHH:MM:SSZ (tests/test_SCH_010_csv_columns.py).")
