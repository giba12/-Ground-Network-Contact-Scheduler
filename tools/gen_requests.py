# tools/gen_requests.py — writes config/requests.yaml (run once, then commit the file)
# Notional system · self-directed practice. Parameters follow DD-5 in docs/requirements.md.
# usage: python tools/gen_requests.py config/requests.yaml [N]
import random
import sys
from datetime import datetime, timedelta, timezone

SEED = 20261123
N = int(sys.argv[2]) if len(sys.argv) > 2 else 80
MIX = (0.15, 0.35, 0.50)                     # priority 1 / 2 / 3
DURATIONS = (120, 180, 240, 300, 360, 420)   # s
WIDTHS_H = (2, 4, 6, 8)
N_SATS = 6
HORIZON_S = 86400
T0 = datetime(2026, 11, 23, tzinfo=timezone.utc)


def iso(offset_s):
    return (T0 + timedelta(seconds=offset_s)).strftime("%Y-%m-%dT%H:%M:%SZ")


rng = random.Random(SEED)
counts = [round(N * m) for m in MIX]
counts[2] = N - counts[0] - counts[1]
priorities = [1] * counts[0] + [2] * counts[1] + [3] * counts[2]
rng.shuffle(priorities)

lines = [
    "# config/requests.yaml — Notional system · self-directed practice",
    f"# Synthetic requests, generated once by tools/gen_requests.py (seed {SEED}, N={N}).",
    "# Priority 1 = emergency or launch support, 2 = health check, 3 = non-critical (GAO categories).",
    "# sat_index 0-5 refers to the satellite set's sat_ids in sorted order.",
    "label: Notional system · self-directed practice",
    f"seed: {SEED}",
    "requests:",
]
for i, pr in enumerate(priorities, start=1):
    sat = rng.randrange(N_SATS)
    dur = rng.choice(DURATIONS)
    width = rng.choice(WIDTHS_H) * 3600
    start = rng.randrange(0, HORIZON_S - width + 1, 60)
    lines.append(f"  - {{req_id: R{i:03d}, sat_index: {sat}, priority: {pr}, min_duration_s: {dur}, "
                 f"window_start: \"{iso(start)}\", window_end: \"{iso(start + width)}\"}}")

with open(sys.argv[1], "w") as f:
    f.write("\n".join(lines) + "\n")
print(f"wrote {sys.argv[1]}: {N} requests, priority counts {counts}")
