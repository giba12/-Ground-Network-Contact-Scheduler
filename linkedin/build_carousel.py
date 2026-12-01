"""LinkedIn carousel: a slide-per-page version of the presentation, built from its stored results.

Notional system · self-directed practice.

    python3 linkedin/build_carousel.py            # writes linkedin/carousel.html
    python3 linkedin/build_carousel.py --pdf      # also prints linkedin/mini-a-carousel.pdf (Edge or Chrome)
    python3 linkedin/build_carousel.py --compact --pdf    # five slides: linkedin/mini-a-carousel-compact.pdf

Standard library only. Every number on a slide is read or counted from presentation/data/, results.xml
or trace/, so rebuild after `python run_all.py`. Slides are 1080 x 1350 px (4:5).
"""
import argparse
import csv
import html
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "presentation", "data")
W, H = 1080, 1350

# Dark steps of the dataviz reference palette.
SURFACE, INK, INK2, MUTED, LINE = "#1a1a19", "#f0efec", "#c3c2b7", "#929188", "#383835"
BLUE, ORANGE, CRIT = "#3987e5", "#d95926", "#e66767"
ORDINAL = ["#9ec5f4", "#5598e7", "#256abf"]        # one hue, three steps (turnaround)


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


B, G, COAST, TIMING = (load(n) for n in ("bundle.json", "grid.json", "coastline_110m.geojson", "timing.json"))
STATIONS = {s["id"]: s for s in B["meta"]["stations"]}
M = B["metrics"]
T0 = B["meta"]["horizon_start"]
TERRAIN = B["meta"]["grid_point"]["terrain_mask"]
if not TERRAIN:
    sys.exit("the carousel describes the terrain-aware mask (CR-02), but presentation/data was built with terrain off")


def sec(iso):
    """Seconds from the horizon start (all times are on 23 Nov or the horizon end)."""
    day, clock = iso.rstrip("Z").split("T")
    h, m, s = (int(x) for x in clock.split(":"))
    return (int(day[-2:]) - int(T0[8:10])) * 86400 + h * 3600 + m * 60 + s


def esc(s):
    return html.escape(str(s))


def text(x, y, s, size=28, fill=INK2, anchor="start", weight=400, extra=""):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}" {extra}>{esc(s)}</text>')


def rect(x, y, w, h, fill, rx=0, extra=""):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" {extra}/>'


def bar_up(x, y_base, w, h, fill):
    """Column with a 4 px rounded data end, square on the baseline."""
    r = min(4, h, w / 2)
    top = y_base - h
    return (f'<path fill="{fill}" d="M{x:.1f},{y_base:.1f}V{top + r:.1f}Q{x:.1f},{top:.1f} {x + r:.1f},{top:.1f}'
            f'H{x + w - r:.1f}Q{x + w:.1f},{top:.1f} {x + w:.1f},{top + r:.1f}V{y_base:.1f}Z"/>')


def svg(w, h, parts, label):
    return f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{esc(label)}">{"".join(parts)}</svg>'


# ---- globe (orthographic projection) ------------------------------------------------------------
def globe(size, lat0=38.0, lon0=-105.0):
    R = size / 2 - 4
    c = size / 2
    la0, lo0 = math.radians(lat0), math.radians(lon0)

    def proj(lat, lon):
        la, lo = math.radians(lat), math.radians(lon) - lo0
        z = math.sin(la0) * math.sin(la) + math.cos(la0) * math.cos(la) * math.cos(lo)
        x = math.cos(la) * math.sin(lo)
        y = math.cos(la0) * math.sin(la) - math.sin(la0) * math.cos(la) * math.cos(lo)
        return c + R * x, c - R * y, z >= 0

    def lines(coords, stroke, width, opacity=1.0, dash=""):
        out, run = [], []
        for lat, lon in coords:
            x, y, front = proj(lat, lon)
            if front:
                run.append(f"{x:.1f},{y:.1f}")
            else:
                if len(run) > 1:
                    out.append(run)
                run = []
        if len(run) > 1:
            out.append(run)
        d = " ".join("M" + " L".join(r) for r in out)
        return (f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="{width}" opacity="{opacity}" '
                f'stroke-dasharray="{dash}" stroke-linejoin="round"/>')

    parts = [f'<circle cx="{c}" cy="{c}" r="{R}" fill="#21211f" stroke="{LINE}" stroke-width="2"/>']
    for lat in range(-60, 90, 30):
        parts.append(lines([(lat, lon) for lon in range(-180, 181, 3)], LINE, 1))
    for lon in range(-180, 180, 30):
        parts.append(lines([(lat, lon) for lat in range(-90, 91, 3)], LINE, 1))
    for feat in COAST["features"]:
        geo = feat["geometry"]
        segs = [geo["coordinates"]] if geo["type"] == "LineString" else geo["coordinates"]
        for seg in segs:
            parts.append(lines([(p[1], p[0]) for p in seg], MUTED, 1.6))
    # ground tracks: the first 100 minutes (about one orbit) of one satellite per plane
    step = B["meta"]["ephemeris_step_s"]
    n = 100 * 60 // step
    for sat in ("N41599", "N47933"):
        parts.append(lines([(p[0], p[1]) for p in B["ephemeris"][sat][:n]], BLUE, 3, 0.85))
    # station visibility circles at the mean altitude of the six satellites
    alts = [p[2] for track in B["ephemeris"].values() for p in track[::60]]
    alt = sum(alts) / len(alts)
    for sid, s in STATIONS.items():
        mask = math.radians(s["mask_deg"])
        rad = math.acos(6371.0 / (6371.0 + alt) * math.cos(mask)) - mask
        la1, lo1 = math.radians(s["lat_deg"]), math.radians(s["lon_deg"])
        ring = []
        for az in range(0, 361, 3):
            a = math.radians(az)
            la2 = math.asin(math.sin(la1) * math.cos(rad) + math.cos(la1) * math.sin(rad) * math.cos(a))
            lo2 = lo1 + math.atan2(math.sin(a) * math.sin(rad) * math.cos(la1),
                                   math.cos(rad) - math.sin(la1) * math.sin(la2))
            ring.append((math.degrees(la2), math.degrees(lo2)))
        parts.append(lines(ring, ORANGE, 3.5))
        x, y, _ = proj(s["lat_deg"], s["lon_deg"])
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="10" fill="{ORANGE}" stroke="{SURFACE}" stroke-width="3"/>')
        parts.append(text(x, y - 20, sid, 30, INK, "middle", 700,
                          f'paint-order="stroke" stroke="{SURFACE}" stroke-width="8"'))
    return svg(size, size, parts, "Globe with three ground stations, their visibility circles and two ground tracks")


# ---- Gantt: three antennas over one 6 h window --------------------------------------------------
def gantt(w, hours):
    L, w0, w1 = 130, hours[0] * 3600, hours[1] * 3600
    row, top = 150, 46
    x = lambda t: L + (t - w0) / (w1 - w0) * (w - L - 6)
    parts = []
    for h in range(hours[0], hours[1] + 1):
        parts.append(f'<line x1="{x(h * 3600):.1f}" x2="{x(h * 3600):.1f}" y1="{top - 8}" y2="{top + 3 * row}" stroke="{LINE}"/>')
        parts.append(text(x(h * 3600), 24, f"{h:02d}:00", 24, MUTED, "end" if h == hours[1] else "middle"))
    clip = lambda a, b: (max(x(w0), x(a)), min(x(w1), x(b)))
    for i, sid in enumerate(STATIONS):
        y = top + i * row
        parts.append(text(0, y + 78, sid, 32, INK, weight=700))
        passes = [p for p in B["passes"] if p["station_id"] == sid and sec(p["los"]) > w0 and sec(p["aos"]) < w1]
        lanes = []                                   # stack overlapping passes in separate lanes
        for p in sorted(passes, key=lambda p: sec(p["aos"])):
            a, b = sec(p["aos"]), sec(p["los"])
            lane = next((k for k, end in enumerate(lanes) if end <= a), len(lanes))
            lanes[lane:lane + 1] = [b]
            p["_lane"] = lane
        step = min(22, 66 / max(1, len(lanes)))
        for p in passes:
            a, b = clip(sec(p["aos"]), sec(p["los"]))
            parts.append(rect(a, y + 10 + p["_lane"] * step, max(2, b - a), step - 4, MUTED, 3, 'opacity="0.55"'))
        for k in B["contacts"]["S1"]:
            s, e = sec(k["start"]), sec(k["end"])
            if k["station"] == sid and e > w0 and s < w1:
                a, b = clip(s, e)
                ta = STATIONS[sid]["turnaround_s"]
                ta_a, ta_b = clip(e, e + ta)
                parts.append(rect(ta_a, y + 92, max(0, ta_b - ta_a), 36, "url(#hatch)"))
                parts.append(rect(a, y + 92, max(3, b - a), 36, BLUE, 3))
        parts.append(f'<line x1="0" x2="{w}" y1="{y + row - 6}" y2="{y + row - 6}" stroke="{LINE}"/>')
    defs = (f'<defs><pattern id="hatch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<line x1="0" y1="0" x2="0" y2="7" stroke="{INK2}" stroke-width="2.5"/></pattern></defs>')
    return svg(w, top + 3 * row + 4, [defs] + parts, f"Passes, contacts and turnaround per antenna, {hours[0]:02d}:00 to {hours[1]:02d}:00 UTC")


# ---- charts -------------------------------------------------------------------------------------
def grouped_columns(w, h, groups, series, colors, ymax, ticks, label, value_size=32):
    """groups: [(label, [value per series], [text per series])]"""
    L, base, top = 70, h - 56, 20
    y = lambda v: base - v / ymax * (base - top)
    parts = []
    for t in ticks:
        parts.append(f'<line x1="{L}" x2="{w}" y1="{y(t):.1f}" y2="{y(t):.1f}" stroke="{LINE}"/>')
        parts.append(text(L - 14, y(t) + 8, t, 24, MUTED, "end"))
    gw = (w - L) / len(groups)
    bw = min(110, (gw - 50) / len(series))
    for i, (name, values, labels) in enumerate(groups):
        x0 = L + i * gw + (gw - bw * len(series) - 2 * (len(series) - 1)) / 2
        for j, v in enumerate(values):
            x = x0 + j * (bw + 2)
            parts.append(bar_up(x, base, bw, base - y(v), colors[j]))
            parts.append(text(x + bw / 2, y(v) - 12, labels[j], value_size, INK, "middle", 600))
        parts.append(text(L + i * gw + gw / 2, h - 14, name, 28, INK2, "middle"))
    parts.append(f'<line x1="{L}" x2="{w}" y1="{base}" y2="{base}" stroke="{MUTED}" stroke-width="2"/>')
    return svg(w, h, parts, label)


def legend(items):
    return '<div class="legend">' + "".join(
        f'<span><i style="background:{c}"></i>{esc(n)}</span>' for n, c in items) + "</div>"


def tiles(items):
    return '<div class="tiles">' + "".join(
        f'<div class="tile"><b>{esc(v)}</b><span>{esc(k)}</span></div>' for v, k in items) + "</div>"


# ---- facts --------------------------------------------------------------------------------------
def alg_counts(alg, sc):
    """(fulfilled, requests, priority-1 fulfilled, priority-1 requests) for one algorithm and scenario."""
    served = {c["request_id"] for c in G["default_detail"]["algorithms"][alg][sc]["contacts"]}
    reqs = B["requests"][sc]
    p1 = [r["req_id"] for r in reqs if r["priority"] == 1]
    return len(served), len(reqs), len(served & set(p1)), len(p1)


def test_counts():
    root = ET.parse(os.path.join(ROOT, "results.xml")).getroot()
    suite = root if root.tag == "testsuite" else root.find("testsuite")
    total = int(suite.get("tests"))
    bad = sum(int(suite.get(k, 0)) for k in ("failures", "errors", "skipped"))
    rows = B["rvtm"]
    return total, bad, len(rows), sum(r["result"] == "PASS" for r in rows), len({r["Req ID"] for r in rows})


def worst_delta():
    with open(os.path.join(ROOT, "trace", "evidence", "sch002_deltas.csv"), encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return len(rows), max(abs(int(r[k])) for r in rows for k in ("aos_delta_s", "los_delta_s"))


# ---- slides -------------------------------------------------------------------------------------
def decision_steps():
    """The decision-log events added by the priority-1 request, one list item each."""
    chain = [e for e in B["decision_log"]["S3"] if e["seq"] > len(B["decision_log"]["S1"])]
    req = {r["req_id"]: r for r in B["requests"]["S3"]}
    sentences = {
        "considered": lambda e: f'{e["req_id"]} arrives: priority {req[e["req_id"]]["priority"]}, needs {req[e["req_id"]]["min_duration_s"]} s',
        "preempted": lambda e: f'{e["req_id"]} (priority {req[e["req_id"]]["priority"]}) gives up its slot at {e["station_id"]}',
        "placed": lambda e: f'{e["req_id"]} takes {e["station_id"]} at {e["start"][11:19]} UTC',
        "re-placed": lambda e: f'{e["req_id"]} moves to {e["station_id"]} at {e["start"][11:19]} UTC',
        "rejected": lambda e: f'{e["req_id"]} has no other slot. Reason: {e["reason"]}',
    }
    return "".join(f'<li class="step"><code>{e["seq"]} · {e["event"]}</code><span>{esc(sentences[e["event"]](e))}</span></li>'
                    for e in chain)


def slides():
    s1, s2, s3 = M["S1"], M["S2"], M["S3"]
    npass = len(B["passes"])
    per_station = {sid: sum(p["station_id"] == sid for p in B["passes"]) for sid in STATIONS}
    nreq, nsat = s1["requests_total"], len(B["meta"]["satellites"])
    out = []

    # 1 cover
    out.append(("", "Who gets the antenna?",
                f"A ground-network contact scheduler: {nsat} satellites, {len(STATIONS)} stations, "
                f"{nreq} requests, 24 hours.",
                f'<div class="center">{globe(800)}</div>',
                "Orange: station visibility circles at the flat mask. Blue: one orbit from each of two satellite "
                "planes. Station coordinates are public reference data.", "Swipe →"))

    # 2 problem
    rows = "".join(
        f'<tr><td><b>{sid}</b></td><td>{s["mask_deg"]:g}°</td><td>{s["turnaround_s"]} s</td>'
        f'<td class="n">{per_station[sid]}</td></tr>' for sid, s in STATIONS.items())
    out.append(("The problem", "One antenna per station. Not every request fits.",
                "Each request asks for a minimum contact time with one satellite, inside a time window.",
                tiles([(nsat, "low-Earth-orbit satellites"), (npass, "passes in 24 h"), (nreq, "contact requests")]) +
                '<table><thead><tr><th>Station</th><th>Flat mask</th><th>Turnaround</th><th class="n">Passes</th></tr></thead>'
                f"<tbody>{rows}</tbody></table>"
                '<ul><li><b>Priority 1:</b> emergency or launch support</li><li><b>Priority 2:</b> health check</li>'
                "<li><b>Priority 3:</b> non-critical</li></ul>",
                "Terrain raises a mask where hills block the view. Orbits: CelesTrak snapshot. Coordinates and terrain: "
                "public data. Flat masks, turnaround, antenna count and requests: notional.", ""))

    # 3 contention (a window in which all three stations have passes and contacts)
    window = (14, 20)
    why = s1["unfulfilled_by_reason"]
    out.append(("The routine day", f'{s1["fulfilled"]} of {nreq} requests get a contact',
                f"Six hours of the plan, {window[0]:02d}:00 to {window[1]:02d}:00 UTC, one row per antenna.",
                legend([("Pass (satellite in view)", "#6d6c66"), ("Scheduled contact", BLUE)])
                .replace("</div>", f'<span><i class="hatch"></i>Turnaround</span></div>')
                + f'<div class="center">{gantt(952, window)}</div>'
                + f'<p class="lead">Why the other {nreq - s1["fulfilled"]} were not served:</p>'
                + tiles([(why.get("ANTENNA_CONFLICT", 0), "antenna already taken"),
                         (why.get("PASS_TOO_SHORT", 0), "every pass too short"),
                         (why.get("NO_PASS_IN_WINDOW", 0), "no pass in the window")]),
                "Every unserved request is reported with a reason code. Times in UTC.", ""))

    # 4 algorithms
    es = [alg_counts("earliest_start", k) for k in ("S1", "S2", "S3")]
    pw = [alg_counts("priority_weighted", k) for k in ("S1", "S2", "S3")]
    names = ["Routine day", "Station outage", "Urgent request"]
    groups = [(n, [100 * a[2] / a[3], 100 * b[2] / b[3]], [f"{a[2]}/{a[3]}", f"{b[2]}/{b[3]}"])
              for n, a, b in zip(names, es, pw)]
    same = all(a[0] == b[0] for a, b in zip(es, pw))
    sub = ("Both algorithms served the same number of requests. Priority-weighted served more priority-1 requests."
           if same else "Priority-weighted served more of the priority-1 requests.")
    totals = "".join(f'<tr><td>{n}</td><td class="n">{a[0]}/{a[1]}</td><td class="n">{b[0]}/{b[1]}</td></tr>'
                     for n, a, b in zip(names, es, pw))
    out.append(("Trade study", "Which rule should decide?", sub,
                '<p class="lead">Priority-1 requests served (%)</p>'
                + legend([("Earliest start first", ORANGE), ("Priority-weighted, can preempt", BLUE)])
                + grouped_columns(952, 500, groups, ["es", "pw"], [ORANGE, BLUE], 100, [0, 25, 50, 75, 100],
                                  "Priority-1 requests served by algorithm and scenario")
                + '<table class="compact"><thead><tr><th>All requests served</th><th class="n">Earliest start</th>'
                  f'<th class="n">Priority-weighted</th></tr></thead><tbody>{totals}</tbody></table>',
                "One request set (fixed seed), one real-orbit satellite set. Not a general result.", ""))

    # 5 outage
    o = s2["outage"]
    base = {c["request_id"]: c for c in B["contacts"]["S1"]}
    new = {c["request_id"] for c in B["contacts"]["S2"]}
    lost = [k for k, c in base.items() if k not in new]
    lost_here = sum(base[k]["station"] == o["station"] for k in lost)
    count = lambda sc, sid: sum(c["station"] == sid for c in B["contacts"][sc])
    groups = [(sid, [count("S1", sid), count("S2", sid)], [count("S1", sid), count("S2", sid)]) for sid in STATIONS]
    ms = TIMING["S2_replan_s"] * 1000
    out.append(("Station outage", f'{o["station"]} goes down at {o["t0"][11:16]} UTC',
                f'The scheduler keeps earlier contacts and replans the rest in about {max(1, round(ms))}\u00a0ms '
                f'(limit: {o["replan_time_limit_s"]}\u00a0s).',
                tiles([(o["affected_by_outage"], f'{o["station"]} contacts affected'),
                       (o["moved"], "moved to another station"), (o["lost"], "contacts lost in total")])
                + '<p class="lead">Contacts per station over the day</p>'
                + legend([("Routine plan", MUTED), ("After the outage", BLUE)])
                + grouped_columns(952, 450, groups, ["s1", "s2"], [MUTED, BLUE], 45, [0, 15, 30, 45],
                                  "Contacts per station before and after the outage"),
                f'Lost: {lost_here} at {o["station"]} with nowhere to go, plus {len(lost) - lost_here} elsewhere that '
                f'gave way to higher priority. Total served: {s1["fulfilled"]} → {s2["fulfilled"]}.', ""))

    # 6 urgent request
    steps = decision_steps()
    out.append(("Urgent request", "A priority-1 request arrives at noon",
                "No slot is free, so a lower-priority contact is preempted. The log records every step.",
                f'<ol class="steps">{steps}</ol>'
                + tiles([(f'{s3["priority1_fulfilled"]}/{s3["priority1_total"]}', "priority-1 requests served"),
                         (s3["preemption_count"], "preemption")]),
                "Excerpt from the scheduler's decision log.", ""))

    # 7 sensitivity
    pts = {(p["mask_deg"], p["turnaround_s"]): p for p in G["points"]
           if p["satellite_set"] == "real" and p["algorithm"] == "priority_weighted" and p["scenario"] == "S1"}
    masks, tas = G["axes"]["mask_deg"], G["axes"]["turnaround_s"]
    groups = [(f"{m:g}° mask", [pts[m, t]["fulfilled"] for t in tas], [pts[m, t]["fulfilled"] for t in tas]) for m in masks]
    hi, lo = pts[masks[0], tas[1]], pts[masks[-1], tas[1]]
    out.append(("Sensitivity", "The elevation mask matters more than turnaround",
                f'At {tas[1]} s turnaround, raising the mask from {masks[0]:g}° to {masks[-1]:g}° takes requests served '
                f'from {hi["fulfilled"]} to {lo["fulfilled"]} of {nreq}.',
                f'<p class="lead">Requests served, out of {nreq}</p>'
                + legend([(f"{t} s turnaround", c) for t, c in zip(tas, ORDINAL)])
                + grouped_columns(952, 640, groups, tas, ORDINAL, 80, [0, 20, 40, 60, 80],
                                  "Requests served by elevation mask and turnaround", 28),
                "Routine day, real-orbit set, priority-weighted. One flat mask for all three stations, raised by terrain "
                "where higher.", ""))

    # 8 verification
    total, bad, nreqtests, npassed, nids = test_counts()
    ncross, worst = worst_delta()
    items = [
        (f"{npassed}/{nreqtests}", f"requirement test cases pass, covering all {nids} requirements"),
        (f"{worst} s", f"largest pass-time difference over {ncross} passes against an independent 1\u00a0s search, "
                       "terrain included, on the same propagator (limit ±5\u00a0s)"),
        (len(G["points"]), "parameter-grid runs where the browser port of the scheduler is tested for byte-identical "
                           "output against Python"),
    ]
    checks = "".join(f'<div class="check"><b>{esc(v)}</b><span>{esc(k)}</span></div>' for v, k in items)
    out.append(("Verification", "Show the evidence",
                "The traceability matrix is generated from test results, not written by hand.",
                f'<div class="checks">{checks}</div>',
                f"Python test run: {total} tests, {bad} failures, errors or skips." if bad == 0
                else f"Python test run: {total} tests, {bad} not passing.", ""))

    # 9 limits
    util = s1["utilization_pct"]
    out.append(("Limits", "What this does not show",
                "It is a practice project, and the numbers only mean something inside its assumptions.",
                '<ul class="big">'
                "<li>Flat masks, turnaround, antenna count and requests are notional. The terrain horizon is illustrative.</li>"
                "<li>One request set from a fixed seed, over one 24 h horizon.</li>"
                f'<li>Load is light: utilization is {util["POGO"]} % at POGO, {util["BOSS"]} % at BOSS and '
                f'{util["HULA"]} % at HULA, far below the 70 % GAO reference line.</li>'
                "<li>No RF link budget, antenna slew or telemetry.</li>"
                "<li>No operator data. Not affiliated with or endorsed by any government or operator.</li></ul>"
                '<p class="lead">Built with Python, skyfield and sgp4, plus a dependency-free web presentation.</p>',
                "Sources: CelesTrak GP data; public station coordinates; AWS Terrain Tiles; Natural Earth; "
                "GAO\u201123\u2011105505.", ""))
    return out


def compact_slides():
    """The same story in five slides: inputs on the cover, both disruptions together, evidence with limits."""
    full = slides()
    s1, s2, s3 = M["S1"], M["S2"], M["S3"]
    nreq, nsat = s1["requests_total"], len(B["meta"]["satellites"])
    out = []

    # 1 cover with the inputs
    out.append(("", "Who gets the antenna?",
                "A ground-network contact scheduler, with one antenna at each of three stations and a 24-hour plan.",
                f'<div class="center">{globe(660)}</div>'
                + tiles([(nsat, "satellites"), (len(B["passes"]), "passes in 24 h"), (nreq, "contact requests")]),
                "Orange: visibility circles at the flat mask (terrain raises it where hills block the view). Blue: sample "
                "orbits. Coordinates are public data; flat masks, turnaround and requests are notional.", "Swipe →"))

    # 2 algorithms
    es = [alg_counts("earliest_start", k) for k in ("S1", "S2", "S3")]
    pw = [alg_counts("priority_weighted", k) for k in ("S1", "S2", "S3")]
    names = ["Routine day", "Station outage", "Priority-1 arrival"]
    groups = [(n, [100 * a[2] / a[3], 100 * b[2] / b[3]], [f"{a[2]}/{a[3]}", f"{b[2]}/{b[3]}"])
              for n, a, b in zip(names, es, pw)]
    if all(a[0] == b[0] for a, b in zip(es, pw)):
        sub = (f"Both rules serve the same totals: {pw[0][0]}/{pw[0][1]} on the routine day, {pw[1][0]}/{pw[1][1]} "
               f"in the outage, {pw[2][0]}/{pw[2][1]} with the late arrival.")
    else:
        sub = f"On the routine day, priority-weighted serves {pw[0][0]} of {pw[0][1]} requests."
    why = s1["unfulfilled_by_reason"]
    out.append(("Trade study", "Priority-weighted serves more priority-1 requests", sub,
                '<p class="lead">Priority-1 requests served (%)</p>'
                + legend([("Earliest start first", ORANGE), ("Priority-weighted, can preempt", BLUE)])
                + grouped_columns(952, 600, groups, ["es", "pw"], [ORANGE, BLUE], 100, [0, 25, 50, 75, 100],
                                  "Priority-1 requests served by algorithm and scenario"),
                f'Routine-day misses: {why.get("ANTENNA_CONFLICT", 0)} antenna taken, {why.get("PASS_TOO_SHORT", 0)} '
                f'passes too short, {why.get("NO_PASS_IN_WINDOW", 0)} no pass in window. One request set, one '
                "satellite set: not a general result.", ""))

    # 3 outage and priority-1 arrival
    o = s2["outage"]
    ms = max(1, round(TIMING["S2_replan_s"] * 1000))
    out.append(("Replanning", "Two tests: a station outage and a priority-1 request",
                "The scheduler keeps earlier contacts, replans the rest and logs its decisions.",
                f'<p class="lead">{o["station"]} down from {o["t0"][11:16]} UTC</p>'
                + tiles([(o["affected_by_outage"], f'{o["station"]} contacts affected'),
                         (o["moved"], "moved to another station"), (o["lost"], "contacts lost in total")])
                + f'<p class="note">Requests served: {s1["fulfilled"]} → {s2["fulfilled"]}. Replanned in about '
                  f'{ms}\u00a0ms (limit {o["replan_time_limit_s"]}\u00a0s).</p>'
                + f'<p class="lead">Priority-1 request at {B["meta"]["scenarios"]["S3"]["anomaly_t"][11:16]} UTC</p>'
                + f'<ol class="steps">{decision_steps()}</ol>',
                "Two separate scenarios, each starting from the routine plan. Steps are from the decision log.", ""))

    # 4 sensitivity (as in the full deck)
    out.append(full[6])

    # 5 evidence and limits
    total, bad, nreqtests, npassed, nids = test_counts()
    ncross, worst = worst_delta()
    util = s1["utilization_pct"]
    run = f"{total} Python tests, {bad} failures, errors or skips." if bad == 0 else f"{bad} of {total} tests not passing."
    out.append(("Evidence and limits", "What is verified, and what is not",
                "The traceability matrix is generated from test results.",
                tiles([(f"{npassed}/{nreqtests}", f"requirement test cases pass ({nids} requirements)"),
                       (f"{worst} s", f"largest pass-time gap vs a 1 s search, same propagator, {ncross} passes"),
                       (len(G["points"]), "grid runs testing that the browser port matches Python")])
                + '<p class="lead">Limits</p><ul class="big">'
                  "<li>Flat masks, turnaround, antennas and requests are notional; terrain is illustrative.</li>"
                  "<li>One request set from a fixed seed, over one 24 h horizon.</li>"
                  f'<li>Light load: no station exceeds {max(util.values())} % use (GAO reference line: 70 %).</li>'
                  "<li>No RF link budget, antenna slew, telemetry or operator data.</li>"
                  "<li>Not affiliated with or endorsed by any government or operator.</li></ul>",
                f"{run} Sources: CelesTrak; public station coordinates; AWS Terrain Tiles; Natural Earth; "
                "GAO\u201123\u2011105505.", ""))
    return out


CSS = f"""
@page {{ size: {W}px {H}px; margin: 0; }}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{ background: {SURFACE}; color: {INK}; -webkit-print-color-adjust: exact; print-color-adjust: exact;
  font-family: "Segoe UI", system-ui, -apple-system, Roboto, sans-serif; }}
.slide {{ width: {W}px; height: {H}px; padding: 56px 64px 44px; display: flex; flex-direction: column;
  overflow: hidden; break-after: page; }}
.slide:last-child {{ break-after: auto; }}
header {{ display: flex; justify-content: space-between; align-items: center; font-size: 23px; color: {INK2}; }}
.pill {{ border: 2px solid {LINE}; border-radius: 99px; padding: 6px 20px; font-weight: 600; }}
.kicker {{ color: {BLUE}; font-weight: 700; font-size: 28px; margin-top: 34px; }}
h1 {{ font-size: 58px; line-height: 1.12; font-weight: 700; margin-top: 8px; }}
.cover h1 {{ font-size: 82px; margin-top: 40px; }}
.sub {{ font-size: 32px; line-height: 1.35; color: {INK2}; margin-top: 16px; }}
main {{ flex: 1; min-height: 0; display: flex; flex-direction: column; justify-content: center; gap: 28px; }}
footer {{ display: flex; justify-content: space-between; align-items: flex-end; gap: 24px; border-top: 2px solid {LINE};
  padding-top: 20px; font-size: 22px; line-height: 1.4; color: {MUTED}; }}
footer .swipe {{ color: {INK}; font-size: 30px; font-weight: 700; white-space: nowrap; }}
footer .num {{ white-space: nowrap; }}
.center {{ display: flex; justify-content: center; }}
svg {{ display: block; font-family: inherit; }}
.tiles {{ display: flex; gap: 20px; }}
.tile {{ flex: 1; border: 2px solid {LINE}; border-radius: 16px; padding: 18px 24px; }}
.tile b {{ display: block; font-size: 64px; line-height: 1.1; }}
.tile span {{ display: block; font-size: 25px; color: {INK2}; margin-top: 4px; }}
main .lead:first-child {{ margin-top: 24px; }}
.lead {{ font-size: 30px; color: {INK}; font-weight: 600; }}
.legend {{ display: flex; gap: 36px; flex-wrap: wrap; font-size: 26px; color: {INK2}; }}
.legend span {{ display: flex; align-items: center; gap: 12px; }}
.legend i {{ width: 28px; height: 20px; border-radius: 4px; display: inline-block; }}
.legend i.hatch {{ background: repeating-linear-gradient(45deg, {INK2} 0 3px, transparent 3px 8px); }}
table {{ width: 100%; border-collapse: collapse; font-size: 30px; }}
th {{ text-align: left; color: {MUTED}; font-weight: 600; font-size: 24px; padding: 8px 0; }}
td {{ border-top: 2px solid {LINE}; padding: 18px 0; }}
table.compact td {{ padding: 9px 0; font-size: 27px; }}
th.n, td.n {{ text-align: right; }}
ul {{ list-style: none; font-size: 30px; line-height: 1.7; color: {INK2}; }}
ul b {{ color: {INK}; }}
ul.big {{ font-size: 34px; line-height: 1.4; }}
ul.big li {{ border-top: 2px solid {LINE}; padding: 22px 0; color: {INK}; }}
.steps {{ list-style: none; display: flex; flex-direction: column; gap: 20px; }}
.step {{ border-left: 6px solid {BLUE}; padding: 8px 0 8px 28px; }}
.step code {{ display: block; font: 600 25px Consolas, ui-monospace, monospace; color: {MUTED}; }}
.step span {{ display: block; font-size: 33px; line-height: 1.35; margin-top: 4px; }}
.note {{ font-size: 28px; color: {INK2}; }}
.dense main {{ gap: 20px; }}
.dense .steps {{ gap: 12px; }}
.dense .step {{ padding: 2px 0 2px 24px; }}
.dense .step code {{ font-size: 22px; }}
.dense .step span {{ font-size: 29px; margin-top: 0; }}
.dense ul.big {{ font-size: 29px; }}
.dense ul.big li {{ padding: 14px 0; }}
.checks {{ display: flex; flex-direction: column; gap: 24px; }}
.check {{ border: 2px solid {LINE}; border-radius: 16px; padding: 30px 36px; }}
.check b {{ display: block; font-size: 80px; line-height: 1.1; }}
.check span {{ display: block; font-size: 31px; line-height: 1.35; color: {INK2}; margin-top: 8px; }}
"""


def render_html(deck, dense=False):
    pages = []
    for i, (kicker, title, sub, body, foot, swipe) in enumerate(deck, 1):
        right = f'<span class="swipe">{swipe}</span>' if swipe else f'<span class="num">{i} / {len(deck)}</span>'
        pages.append(
            f'<section class="slide{" cover" if i == 1 else ""}{" dense" if dense else ""}"><header><span>Mini A · Contact Scheduler</span>'
            '<span class="pill">Notional system · self-directed practice</span></header>'
            + (f'<div class="kicker">{esc(kicker)}</div>' if kicker else "")
            + f'<h1>{esc(title)}</h1><p class="sub">{esc(sub)}</p><main>{body}</main>'
            f"<footer><span>{esc(foot)}</span>{right}</footer></section>")
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f"<title>Mini A — Ground-Network Contact Scheduler</title><style>{CSS}</style></head><body>"
            + "".join(pages) + "</body></html>"), len(deck)


def find_browser():
    for name in ("chromium", "chromium-browser", "google-chrome", "msedge"):
        if shutil.which(name):
            return shutil.which(name)
    for path in ("/mnt/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
                 "/mnt/c/Program Files/Google/Chrome/Application/chrome.exe",
                 r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"):
        if os.path.exists(path):
            return path
    return None


def print_pdf(src, dest):
    browser = find_browser()
    if not browser:
        sys.exit(f"no Chrome or Edge found; open {src} and print to PDF with background graphics on")
    windows = browser.startswith("/mnt/")                      # a Windows browser called from WSL
    path = lambda p: subprocess.check_output(["wslpath", "-w", p], text=True).strip() if windows else p
    with tempfile.TemporaryDirectory() as profile:
        cmd = [browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
               f"--print-to-pdf={path(dest)}", path(src)]
        if not windows:
            cmd.insert(1, f"--user-data-dir={profile}")
        if os.path.exists(dest):
            os.remove(dest)
        subprocess.run(cmd, check=True, capture_output=True, timeout=180)
    if not os.path.exists(dest):
        sys.exit("the browser did not write the PDF")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--pdf", action="store_true")
    p.add_argument("--compact", action="store_true", help="five-slide version")
    a = p.parse_args(argv)
    doc, n = render_html(compact_slides() if a.compact else slides(), a.compact)
    suffix = "-compact" if a.compact else ""
    out = os.path.join(HERE, f"carousel{suffix}.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(doc)
    print(f"wrote {out} ({n} slides)")
    if a.pdf:
        pdf = os.path.join(HERE, f"mini-a-carousel{suffix}.pdf")
        print_pdf(out, pdf)
        print(f"wrote {pdf} ({os.path.getsize(pdf) / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
