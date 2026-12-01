"""SCH-009: identical inputs give byte-identical plan files.

Two full CLI runs (S1-S3) into separate directories; SHA-256 of every plan CSV and bundle.json
must match. Also: the plan does not depend on the order requests are listed in.
Notional system · self-directed practice.
"""
import hashlib
import os
import random

import pytest

from conftest import CONFIG_DIR
from src import cli, scheduler
from src.report import contact_rows

FILES = ("plan_S1.csv", "plan_S2.csv", "plan_S3.csv", "bundle.json")


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


@pytest.fixture(scope="module")
def two_runs(tmp_path_factory):
    dirs = [str(tmp_path_factory.mktemp(f"run{i}")) for i in (1, 2)]
    for d in dirs:
        cli.run_scenarios(CONFIG_DIR, d)
    return dirs


@pytest.mark.parametrize("name", FILES)
def test_SCH_009_two_runs_are_byte_identical(two_runs, name):
    a, b = (os.path.join(d, name) for d in two_runs)
    assert os.path.getsize(a) > 0
    assert sha256(a) == sha256(b)


def test_SCH_009_plan_csv_uses_lf_newlines_only(two_runs):
    with open(os.path.join(two_runs[0], "plan_S1.csv"), "rb") as f:
        assert b"\r" not in f.read()


def test_SCH_009_bundle_records_the_terrain_setting(two_runs):
    """A plan is only reproducible if its inputs are recorded: the bundle says the terrain mask was on."""
    import json
    with open(os.path.join(two_runs[0], "bundle.json")) as f:
        assert json.load(f)["meta"]["grid_point"]["terrain_mask"] is True


def test_SCH_009_bundle_has_no_wall_clock_values(two_runs):
    """Timings go to timing.json, which is deliberately outside the identical-bytes set."""
    with open(os.path.join(two_runs[0], "bundle.json")) as f:
        assert "replan_s" not in f.read()


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_SCH_009_plan_independent_of_request_and_pass_order(ctx, scen, seed):
    """Every sort key ends in a unique id (DD-2), so input order cannot change the plan."""
    rng = random.Random(seed)
    reqs, psl = list(ctx["requests"]), list(ctx["passes"])
    rng.shuffle(reqs)
    rng.shuffle(psl)
    shuffled = scheduler.schedule(psl, reqs, ctx["stations"], scen["p1"])
    assert contact_rows(shuffled) == contact_rows(scen["results"]["S1"])
    assert [(u.req_id, u.reason) for u in shuffled.unfulfilled] == \
           [(u.req_id, u.reason) for u in scen["results"]["S1"].unfulfilled]


def test_SCH_010_plan_csv_rows_equal_the_bundle_contacts(two_runs):
    """plan_S1..S3.csv and bundle.json contacts come from the same rows (written by one CLI run)."""
    import csv
    import json
    with open(os.path.join(two_runs[0], "bundle.json")) as f:
        bundle = json.load(f)
    for k in ("S1", "S2", "S3"):
        with open(os.path.join(two_runs[0], f"plan_{k}.csv"), newline="") as f:
            rows = list(csv.DictReader(f))
        assert rows and rows == bundle["contacts"][k], k


def test_evidence_sch009(two_runs, evidence):
    lines = ["SCH-009: SHA-256 of two independent runs"]
    for name in FILES:
        h1, h2 = (sha256(os.path.join(d, name)) for d in two_runs)
        lines.append(f"{name} run1={h1} run2={h2} {'EQUAL' if h1 == h2 else 'DIFFER'}")
    evidence("sch009.txt", "\n".join(lines))
