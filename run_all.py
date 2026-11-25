"""tests -> trace/rvtm.csv -> scenarios -> presentation data.

The RVTM is built before the scenarios run so that out/bundle.json carries its rows.
A failing test still produces the RVTM (with FAIL rows) but stops the run afterwards.
The last steps run the verified parameter grid and copy the bundle next to the presentation,
which reads only presentation/data/.
"""
import glob, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
rc_tests = None
steps = [
    ("tests", [sys.executable, "-m", "pytest", "--junitxml=results.xml", "-q"]),
    ("rvtm", [sys.executable, "tools/make_rvtm.py"]),
    ("scenarios", [sys.executable, "-m", "src.cli", "all", "--config", "config", "--out", "out"]),
    ("grid", [sys.executable, "tools/run_grid.py"]),
    ("golden", [sys.executable, "tools/make_golden.py"]),
]
if shutil.which("node"):        # JavaScript port, browser passes and what-if runner against Python (needs Node 18+)
    steps.append(("js-port", ["node", "--test"] + sorted(glob.glob(os.path.join(HERE, "presentation", "test", "*.test.js")))))
else:
    print("note: node not found; skipping the JavaScript port golden test (install Node 18+ to run it)")
for name, cmd in steps:
    print("+", " ".join(cmd))
    rc = subprocess.call(cmd, cwd=HERE)
    if name == "tests":
        rc_tests = rc
        if rc not in (0, 1, 5):   # 1 = some tests failed: still build the RVTM; 5 = no tests found
            sys.exit(rc)
    elif rc != 0:
        sys.exit(rc)

os.makedirs(os.path.join(HERE, "presentation", "data"), exist_ok=True)
for f in ("bundle.json", "timing.json"):
    print("+ copy", f, "-> presentation/data/")
    shutil.copyfile(os.path.join(HERE, "out", f), os.path.join(HERE, "presentation", "data", f))

print("+ copy config/horizons.json -> presentation/data/")
shutil.copyfile(os.path.join(HERE, "config", "horizons.json"), os.path.join(HERE, "presentation", "data", "horizons.json"))

if rc_tests not in (0, 5):
    sys.exit(rc_tests)
