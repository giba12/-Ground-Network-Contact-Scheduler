"""Generate trace/rvtm.csv (the requirements verification and traceability matrix) from test results.

Notional system · self-directed practice.

    python -m pytest --junitxml=results.xml
    python tools/make_rvtm.py [--results results.xml] [--reqs docs/requirements.md] [--out trace/rvtm.csv]

Nothing in the output is written by hand:
  * requirement text and method come from the requirements table in docs/requirements.md (section 3);
  * the evidence path comes from the V&V matrix in the same file (section 5);
  * the test ID and the result come from the JUnit XML, by mapping each test named test_SCH_nnn_*
    to requirement SCH-nnn.

Columns: Req ID, text, method, test ID, result, evidence path. One row per test; a requirement with
no test gets one row with result "NO TEST", so a gap is visible instead of silently missing.

Exit status: 0 if every requirement has at least one test and every test passed, otherwise 1.
Standard library only.
"""
import argparse
import csv
import os
import re
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLUMNS = ["Req ID", "text", "method", "test ID", "result", "evidence path"]
REQ_ID = re.compile(r"^SCH-\d{3}$")
TEST_NAME = re.compile(r"^test_(SCH_\d{3})_")
BACKTICKED = re.compile(r"`([^`]+)`")


def _cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def read_requirements(path):
    """Return ({req_id: (text, method)}, {req_id: evidence_path}) from the two SCH tables."""
    reqs, evidence = {}, {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.startswith("| SCH-"):
                continue
            cells = _cells(line)
            if not REQ_ID.match(cells[0]):
                continue
            if len(cells) == 4:                    # ID | requirement | rationale | method
                reqs[cells[0]] = (cells[1], cells[3])
            elif len(cells) == 5:                  # ID | test | method | pass criterion | evidence
                m = BACKTICKED.search(cells[4])
                evidence[cells[0]] = m.group(1) if m else ""
    if not reqs:
        raise SystemExit(f"error: no SCH requirement rows found in {path}")
    return reqs, evidence


def _status(case):
    for tag, label in (("failure", "FAIL"), ("error", "ERROR"), ("skipped", "SKIP")):
        if case.find(tag) is not None:
            return label
    return "PASS"


def read_results(path):
    """Return a list of (req_id, test_id, result) for every test named test_SCH_nnn_*."""
    if not os.path.exists(path):
        raise SystemExit(f"error: {path} not found; run: python -m pytest --junitxml={os.path.basename(path)}")
    out = []
    for case in ET.parse(path).getroot().iter("testcase"):
        name = case.get("name", "")
        m = TEST_NAME.match(name)
        if not m:
            continue
        req_id = m.group(1).replace("_", "-")
        module = (case.get("classname") or "").replace(".", "/")
        out.append((req_id, f"{module}.py::{name}" if module else name, _status(case)))
    return out


def build_rows(reqs, evidence, results, root):
    rows, warnings = [], []
    unknown = sorted({r for r, _, _ in results} - set(reqs))
    for r in unknown:
        warnings.append(f"tests are named for {r}, which is not in the requirements table")
    for req_id in sorted(reqs):
        text, method = reqs[req_id]
        ev = evidence.get(req_id, "")
        if ev and not os.path.exists(os.path.join(root, ev)):
            warnings.append(f"{req_id}: evidence file {ev} does not exist; left blank")
            ev = ""
        mine = sorted((t, res) for r, t, res in results if r == req_id)
        if not mine:
            rows.append([req_id, text, method, "", "NO TEST", ev])
        for test_id, res in mine:
            rows.append([req_id, text, method, test_id, res, ev])
    return rows, warnings


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--results", default=os.path.join(ROOT, "results.xml"))
    p.add_argument("--reqs", default=os.path.join(ROOT, "docs", "requirements.md"))
    p.add_argument("--out", default=os.path.join(ROOT, "trace", "rvtm.csv"))
    a = p.parse_args(argv)

    reqs, evidence = read_requirements(a.reqs)
    rows, warnings = build_rows(reqs, evidence, read_results(a.results), ROOT)

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COLUMNS)
        w.writerows(rows)

    for msg in warnings:
        print(f"warning: {msg}", file=sys.stderr)
    verdict = {}
    for r in rows:
        verdict.setdefault(r[0], []).append(r[4])
    print(f"wrote {a.out}: {len(rows)} rows, {len(reqs)} requirements")
    ok = True
    for req_id in sorted(verdict):
        res = verdict[req_id]
        good = all(x == "PASS" for x in res)
        ok &= good
        print(f"  {req_id}: {'PASS' if good else 'NOT VERIFIED'} "
              f"({sum(x == 'PASS' for x in res)}/{len(res)} tests pass)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
