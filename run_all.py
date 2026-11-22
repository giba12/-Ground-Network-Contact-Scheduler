"""tests -> scenarios -> trace/rvtm.csv  (stub; RVTM step is added in Phase 3)."""
import subprocess, sys

steps = [
    [sys.executable, "-m", "pytest", "--junitxml=results.xml", "-q"],
    [sys.executable, "-m", "src.cli", "all", "--config", "config", "--out", "out"],
]
for cmd in steps:
    print("+", " ".join(cmd))
    rc = subprocess.call(cmd)
    if rc not in (0, 5):          # 5 = pytest found no tests
        sys.exit(rc)
