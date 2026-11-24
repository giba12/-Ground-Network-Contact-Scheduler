"""tests -> trace/rvtm.csv -> scenarios.

The RVTM is built before the scenarios run so that out/bundle.json carries its rows.
A failing test still produces the RVTM (with FAIL rows) but stops the run afterwards.
"""
import subprocess, sys

rc_tests = None
steps = [
    ("tests", [sys.executable, "-m", "pytest", "--junitxml=results.xml", "-q"]),
    ("rvtm", [sys.executable, "tools/make_rvtm.py"]),
    ("scenarios", [sys.executable, "-m", "src.cli", "all", "--config", "config", "--out", "out"]),
]
for name, cmd in steps:
    print("+", " ".join(cmd))
    rc = subprocess.call(cmd)
    if name == "tests":
        rc_tests = rc
        if rc not in (0, 1, 5):   # 1 = some tests failed: still build the RVTM; 5 = no tests found
            sys.exit(rc)
    elif rc != 0:
        sys.exit(rc)
if rc_tests not in (0, 5):
    sys.exit(rc_tests)
