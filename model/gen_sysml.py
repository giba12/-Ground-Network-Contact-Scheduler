#!/usr/bin/env python3
"""Generate the Mini A SysML diagrams as SVG (standard library only).

Notional system · self-directed practice.

Usage:  python model/gen_sysml.py            writes model/svg/*.svg

These are script-drawn views of the design in src/ and docs/. They are not a Papyrus export.
Requirement text is read from docs/requirements.md; everything else is written out below, so update this
file when the code changes.
"""
import math
import os
import re
import textwrap
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "svg")

INK, GREY, WHITE = "#1f2937", "#6b7280", "#ffffff"
BLUE, GREEN, AMBER, RED, ACT, EXT = "#e0ecff", "#e8f4e0", "#fdf0cc", "#fde4e4", "#eaf2ff", "#f0f0f0"
FONT = "Arial, Helvetica, 'DejaVu Sans', sans-serif"


def tw(s, size, bold=False):
    """Conservative text width estimate for a sans-serif font."""
    return len(s) * size * (0.64 if bold else 0.57)


class Node:
    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h
        self.cx, self.cy = x + w / 2, y + h / 2

    def t(self, f=0.5):
        return (self.x + self.w * f, self.y)

    def b(self, f=0.5):
        return (self.x + self.w * f, self.y + self.h)

    def l(self, f=0.5):
        return (self.x, self.y + self.h * f)

    def r(self, f=0.5):
        return (self.x + self.w, self.y + self.h * f)


class Diagram:
    LAYERS = ("bg", "edges", "nodes", "heads", "labels")

    def __init__(self, name, kind, context, title, w, h):
        self.name, self.w, self.h = name, w, h
        self.header = f"{kind} [{context}] {title}"
        self.layer = {k: [] for k in self.LAYERS}

    # ---- primitives -------------------------------------------------------
    def text(self, x, y, s, size=11.5, anchor="middle", bold=False, italic=False, color=INK, layer="nodes"):
        extra = (' font-weight="bold"' if bold else "") + (' font-style="italic"' if italic else "")
        self.layer[layer].append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" '
                                 f'fill="{color}"{extra}>{escape(s)}</text>')

    def rect(self, x, y, w, h, fill=WHITE, rx=0, dash=False, sw=1.3, layer="nodes"):
        d = ' stroke-dasharray="6,4"' if dash else ""
        self.layer[layer].append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
                                 f'fill="{fill}" stroke="{INK}" stroke-width="{sw}"{d}/>')
        return Node(x, y, w, h)

    def line(self, a, b, layer="nodes", dash=False, sw=1.2):
        d = ' stroke-dasharray="6,4"' if dash else ""
        self.layer[layer].append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" '
                                 f'stroke="{INK}" stroke-width="{sw}"{d}/>')

    def poly(self, pts, fill=INK, layer="heads", stroke=INK, closed=True):
        tag = "polygon" if closed else "polyline"
        p = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        self.layer[layer].append(f'<{tag} points="{p}" fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>')

    def circle(self, cx, cy, r, fill=INK, layer="nodes"):
        self.layer[layer].append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="{fill}" '
                                 f'stroke="{INK}" stroke-width="1.3"/>')

    def label(self, x, y, s, size=10.5, anchor="middle", italic=False, bg=True):
        """Label on a white patch; newlines stack downward."""
        for i, ln in enumerate(s.split("\n")):
            yy = y + i * (size + 3)
            if bg and ln:
                w = len(ln) * size * 0.54 + 4
                x0 = {"middle": x - w / 2, "start": x - 2, "end": x - w + 2}[anchor]
                self.layer["labels"].append(f'<rect x="{x0:.1f}" y="{yy - size:.1f}" width="{w:.1f}" '
                                            f'height="{size + 3}" fill="{WHITE}" opacity="0.92"/>')
            self.text(x, yy, ln, size, anchor, italic=italic, layer="labels")

    # ---- edges ------------------------------------------------------------
    @staticmethod
    def _unit(a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1.0
        return dx / n, dy / n

    def arrow(self, tip, frm, style):
        ux, uy = self._unit(frm, tip)
        px, py = -uy, ux
        a = (tip[0] - ux * 10 + px * 4.5, tip[1] - uy * 10 + py * 4.5)
        b = (tip[0] - ux * 10 - px * 4.5, tip[1] - uy * 10 - py * 4.5)
        if style == "open":
            self.poly([a, tip, b], fill="none", closed=False)
        else:
            self.poly([a, tip, b])

    def diamond_end(self, p, q):
        ux, uy = self._unit(p, q)
        px, py = -uy, ux
        self.poly([p, (p[0] + ux * 8 + px * 5, p[1] + uy * 8 + py * 5), (p[0] + ux * 16, p[1] + uy * 16),
                   (p[0] + ux * 8 - px * 5, p[1] + uy * 8 - py * 5)])

    def path(self, *pts, dash=False, head=None, comp=False):
        d = ' stroke-dasharray="6,4"' if dash else ""
        p = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        self.layer["edges"].append(f'<polyline points="{p}" fill="none" stroke="{INK}" stroke-width="1.2"{d}/>')
        if head:
            self.arrow(pts[-1], pts[-2], head)
        if comp:
            self.diamond_end(pts[0], pts[1])

    def dep(self, *pts):
        self.path(*pts, dash=True, head="open")

    def flow(self, *pts):
        self.path(*pts, head="open")

    # ---- SysML shapes -----------------------------------------------------
    def block(self, x, y, w, name, comps=(), stereo="block", fill=BLUE, h=None, dash=False):
        hdr = 40
        need = hdr + sum(20 + 15 * len(lines) for _, lines in comps)
        h = max(h or 0, need)
        assert tw(name, 13, True) <= w - 6, f"{self.name}: name '{name}' too wide for {w}"
        self.rect(x, y, w, h, WHITE, 3, dash)
        self.rect(x, y, w, hdr, fill, 3, dash)
        self.text(x + w / 2, y + 15, f"«{stereo}»", 10.5, color=GREY)
        self.text(x + w / 2, y + 32, name, 13, bold=True)
        yy = y + hdr
        for lab, lines in comps:
            self.line((x, yy), (x + w, yy))
            self.text(x + 8, yy + 13, lab, 9.5, "start", italic=True, color=GREY)
            for i, ln in enumerate(lines):
                assert tw(ln, 11) <= w - 12, f"{self.name}: '{ln}' too wide for {w} in {name}"
                self.text(x + 8, yy + 28 + 15 * i, ln, 11, "start")
            yy += 20 + 15 * len(lines)
        return Node(x, y, w, h)

    def action(self, cx, cy, s, w=180, rake=False, fill=ACT):
        lines = s.split("\n")
        h = max(34, 15 * len(lines) + 16)
        for ln in lines:
            assert tw(ln, 11) <= w - (22 if rake else 8), f"{self.name}: action '{ln}' too wide for {w}"
        n = self.rect(cx - w / 2, cy - h / 2, w, h, fill, 13)
        for i, ln in enumerate(lines):
            self.text(cx - (6 if rake else 0), cy - (len(lines) - 1) * 7.5 + 15 * i + 4, ln, 11)
        if rake:  # call-behaviour symbol
            x, y = cx + w / 2 - 14, cy + h / 2 - 14
            self.line((x, y), (x, y + 9))
            self.line((x - 6, y + 4), (x + 6, y + 4))
            self.line((x - 6, y + 4), (x - 6, y + 9))
            self.line((x + 6, y + 4), (x + 6, y + 9))
        return n

    def decision(self, cx, cy):
        r = 14
        self.poly([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=AMBER, layer="nodes")
        return Node(cx - r, cy - r, 2 * r, 2 * r)

    def initial(self, cx, cy):
        self.circle(cx, cy, 9)
        return Node(cx - 9, cy - 9, 18, 18)

    def final(self, cx, cy):
        self.circle(cx, cy, 12, WHITE)
        self.circle(cx, cy, 6.5)
        return Node(cx - 12, cy - 12, 24, 24)

    def note(self, x, y, w, lines):
        h = 15 * len(lines) + 14
        self.poly([(x, y), (x + w - 10, y), (x + w, y + 10), (x + w, y + h), (x, y + h)], fill="#fffbea",
                  layer="nodes")
        self.line((x + w - 10, y), (x + w - 10, y + 10))
        self.line((x + w - 10, y + 10), (x + w, y + 10))
        for i, ln in enumerate(lines):
            assert tw(ln, 10.5) <= w - 10, f"{self.name}: note '{ln}' too wide for {w}"
            self.text(x + 8, y + 18 + 15 * i, ln, 10.5, "start")
        return Node(x, y, w, h)

    def save(self):
        w, h = self.w, self.h
        tab = tw(self.header, 12.5, True) + 22
        head = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
                f'font-family="{FONT}">',
                f"<title>{escape(self.header)}</title>",
                f'<rect width="{w}" height="{h}" fill="{WHITE}"/>']
        frame = [f'<rect x="8" y="8" width="{w - 16}" height="{h - 16}" fill="none" stroke="{INK}" '
                 f'stroke-width="1.4"/>',
                 f'<polygon points="8,8 {8 + tab},8 {8 + tab},24 {tab - 4},36 8,36" fill="{WHITE}" '
                 f'stroke="{INK}" stroke-width="1.4"/>',
                 f'<text x="16" y="27" font-size="12.5" font-weight="bold" fill="{INK}">{escape(self.header)}</text>',
                 f'<text x="18" y="{h - 18}" font-size="10" font-style="italic" fill="{INK}">'
                 f"Notional system · self-directed practice. Station coordinates are public reference data "
                 f"(CR-01). Script-drawn by model/gen_sysml.py, not a Papyrus export.</text>"]
        body = [item for k in self.LAYERS for item in self.layer[k]]
        os.makedirs(OUT, exist_ok=True)
        path = os.path.join(OUT, self.name + ".svg")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(head + body + frame + ["</svg>", ""]))
        print("wrote", os.path.relpath(path, os.path.dirname(HERE)))


# ======================================================================== 1. package
def pkg_model():
    d = Diagram("01_pkg_model", "pkg", "Model", "ContactScheduler organisation", 900, 600)

    def package(x, y, name, lines, fill):
        d.rect(x, y, 110, 20, fill)
        d.text(x + 55, y + 14, "«package»", 10, color=GREY)
        d.rect(x, y + 20, 240, 90, fill)
        d.text(x + 120, y + 40, name, 13, bold=True)
        for i, ln in enumerate(lines):
            d.text(x + 120, y + 60 + 15 * i, ln, 10.5)
        return Node(x, y + 20, 240, 90)

    ctx = package(40, 60, "Context", ["SchedulingContext (ibd)", "actors and use cases"], EXT)
    req = package(330, 60, "Requirements", ["SCH-001 to SCH-010", "(approved 2026-12-14)"], RED)
    ver = package(620, 60, "Verification", ["test cases test_SCH_*", "parametric constraints"], AMBER)
    data = package(40, 270, "DataTypes", ["data blocks, enumerations", "value type Time"], GREEN)
    struct = package(330, 270, "Structure", ["Orchestrator and its parts", "(bdd, ibd)"], BLUE)
    beh = package(620, 270, "Behaviour", ["activities, sequence,", "state machine"], ACT)
    d.dep(ver.l(), req.r())
    d.label((ver.x + req.x + req.w) / 2, ver.cy - 6, "«verify»")
    d.dep(struct.t(), req.b())
    d.label(struct.cx + 8, 225, "«satisfy»", anchor="start")
    d.dep(ctx.b(), (ctx.cx, 230), (struct.x + 50, 230), (struct.x + 50, struct.y - 20))
    d.label(ctx.cx + 60, 224, "«import»")
    d.dep(struct.l(), data.r())
    d.label((struct.x + data.x + data.w) / 2, struct.cy - 6, "«import»")
    d.dep(beh.l(), struct.r())
    d.label((beh.x + struct.x + struct.w) / 2, struct.cy - 6, "«import»")
    d.dep(ver.t(0.2), (ver.t(0.2)[0], 52), (880, 52), (880, 480), (data.cx, 480), data.b())
    d.label(450, 474, "«import» (constraints bind to data properties)")
    d.save()


# ======================================================================== 2. bdd structure
def bdd_structure():
    d = Diagram("02_bdd_structure", "bdd", "Package", "Structure", 1400, 660)
    W = 195
    xs = [40 + i * (W + 30) for i in range(6)]
    orch = d.block(602, 50, W, "Orchestrator", [("operations", ["main()", "runScenarios()"]),
                                                ("code", ["src/cli.py"])])
    Y = 220
    terr = d.block(xs[0], Y, W, "TerrainHorizon", [("values", ["horizon_deg : Real[360]"]),
                   ("operations", ["horizonsFor(run)", "maskAt(az)"]),
                   ("code", ["terrain.py (CR-02)"])], h=190)
    prop = d.block(xs[1], Y, W, "Propagator", [("values", ["horizonStart : Time", "horizonHours : Integer = 24",
                   "sampleStepS : Integer = 30"]), ("operations", ["computePasses()", "sampleTracks()"]),
                   ("code", ["passes.py"])], h=190)
    cat = d.block(xs[2], Y, W, "StationCatalog", [("parts", ["stations : Station[3]"]),
                  ("operations", ["get(id) : Station"]), ("code", ["config.py, stations.yaml"])], h=190)
    sch = d.block(xs[3], Y, W, "Scheduler", [("values", ["params : Params"]),
                  ("operations", ["schedule() : Result", "replan() : Result", "insert() : Result"]),
                  ("code", ["scheduler.py"])], h=190)
    que = d.block(xs[4], Y, W, "RequestQueue", [("parts", ["requests : Request[*]"]),
                  ("operations", ["ordered(algorithm)"]), ("code", ["config.py, scheduler.py"])], h=190)
    rep = d.block(xs[5], Y, W, "PlanReport", [("operations", ["writePlanCsv()", "metrics() : Metrics",
                  "writeBundle()"]), ("code", ["report.py"])], h=190)
    parts = [terr, prop, cat, sch, que, rep]
    for p in parts:
        d.path(orch.b(), (orch.cx, 195), (p.cx, 195), p.t(), comp=True)
    d.label(terr.cx + 8, 213, "0..1", anchor="start")
    d.dep(prop.l(0.3), terr.r(0.3))
    d.label((prop.x + terr.x + W) / 2, prop.l(0.3)[1] - 5, "«use»", 9)
    d.dep(prop.r(0.3), cat.l(0.3))
    d.label((cat.x + prop.x + W) / 2, prop.l(0.3)[1] - 5, "«use»", 9)

    DY = 530
    ps = d.block(prop.cx - 75, DY, 150, "Pass", fill=GREEN)
    st = d.block(cat.cx - 75, DY, 150, "Station", fill=GREEN)
    rq = d.block(que.cx - 75, DY, 150, "Request", fill=GREEN)
    res = d.block(rep.cx - 75, DY, 150, "Result", fill=GREEN)
    d.dep(prop.b(0.5), (prop.cx, 440), (ps.t(0.3)[0], 440), ps.t(0.3))
    d.label(ps.t(0.3)[0] - 6, 490, "produces", anchor="end")
    for tgt, fs, ft, lvl, lab_dx in ((ps, 0.15, 0.75, 460, 6), (st, 0.35, 0.75, 485, 6),
                                     (rq, 0.65, 0.25, 485, -6), (res, 0.85, 0.25, 460, -6)):
        a, b = sch.b(fs), tgt.t(ft)
        d.dep(a, (a[0], lvl), (b[0], lvl), b)
        verb = "returns" if tgt is res else "consumes"
        d.label(b[0] + lab_dx, 515, verb, anchor="start" if lab_dx > 0 else "end")
    d.path(cat.b(0.3), (cat.b(0.3)[0], 440), (st.t(0.3)[0], 440), st.t(0.3), comp=True)
    d.path(que.b(0.7), (que.b(0.7)[0], 440), (rq.t(0.7)[0], 440), rq.t(0.7), comp=True)
    d.dep(rep.b(0.7), (rep.b(0.7)[0], 440), (res.t(0.7)[0], 440), res.t(0.7))
    d.label(res.t(0.7)[0] + 6, 490, "consumes", anchor="start")
    d.note(40, 60, 350, ["Scheduler and PlanReport call no other part.", "cli.py passes data between the parts. The one",
                         "direct call: Propagator uses TerrainHorizon."])
    d.note(1040, 60, 320, ["TerrainHorizon: terrain mask (CR-02, approved).", "Multiplicity 0..1: used when terrain_mask is", "true in run.yaml, which is the default."])
    d.save()


# ======================================================================== 3. bdd data
def bdd_data():
    d = Diagram("03_bdd_data", "bdd", "Package", "DataTypes", 1180, 730)
    X = [40, 264, 488, 712, 936]
    W = 205

    def data(x, y, name, vals, label="values"):
        return d.block(x, y, W, name, [(label, vals)], fill=GREEN)

    data(X[0], 55 + 10, "Station", ["id : String", "lat_deg : Real", "lon_deg : Real", "alt_m : Real",
         "mask_deg : Real (flat part)", "turnaround_s : Integer", "antennas : Integer = 1"])
    data(X[1], 65, "Pass", ["sat_id : String", "station_id : String", "aos : Time", "tca : Time", "los : Time",
         "max_el_deg : Real"])
    data(X[2], 65, "Request", ["req_id : String", "sat_id : String", "priority : Integer {1..3}",
         "min_duration_s : Integer", "window_start : Time", "window_end : Time"])
    data(X[3], 65, "Params", ["algorithm : Algorithm", "horizon_start : Time", "horizon_s : Integer = 86400",
         "turnaround_s_override [0..1]", "outage_station [0..1]", "outage_t0 : Time [0..1]",
         "anomaly_t : Time [0..1]"])
    data(X[4], 65, "Track", ["sat_id : String", "samples : (lat, lon, km)[*]"])
    d.block(X[0], 300, W, "Time", [("unit", ["s (integer Unix seconds, UTC)"])], stereo="valueType", fill=AMBER)
    res = data(X[1], 300, "Result", ["contacts : Contact[*]", "unfulfilled : Unfulfilled[*]",
               "log : DecisionEvent[*]"], "parts")
    data(X[3], 300, "Metrics", ["requests_total : Integer", "fulfilled : Integer", "fulfilled_pct : Real",
         "priority1_total : Integer", "priority1_fulfilled : Integer", "priority1_fulfilled_pct : Real",
         "utilization_pct : Real[3]", "preemption_count : Integer", "unfulfilled : Unfulfilled[*]",
         "unfulfilled_by_reason [*]"])
    con = data(X[0], 485, "Contact", ["req_id : String", "sat_id : String", "station_id : String",
               "start : Time", "end : Time"])
    unf = data(X[1], 485, "Unfulfilled", ["req_id : String", "reason : ReasonCode"])
    ev = data(X[2], 485, "DecisionEvent", ["seq : Integer", "event : EventType", "req_id : String",
              "sat_id : String", "station_id : String [0..1]", "start : Time [0..1]", "end : Time [0..1]",
              "reason : String [0..1]"])
    for child in (con, unf, ev):
        d.path(res.b(), (res.cx, 455), (child.cx, 455), child.t(), comp=True)
    d.label(con.cx + 6, 478, "0..*", anchor="start")
    d.label(unf.cx + 6, 478, "0..*", anchor="start")
    d.label(ev.cx + 6, 478, "0..*", anchor="start")

    def enum(y, name, lits):
        d.block(X[4], y, W, name, [("literals", lits)], stereo="enumeration", fill=AMBER)

    enum(185, "Algorithm", ["priority_weighted", "earliest_start"])
    enum(315, "EventType", ["considered", "placed", "rejected", "preempted", "re-placed"])
    enum(480, "ReasonCode", ["NO_PASS_IN_WINDOW", "PASS_TOO_SHORT", "ANTENNA_CONFLICT", "PREEMPTED",
                             "STATION_OUTAGE"])
    d.note(712, 640, 430, ["DecisionEvent.reason is free text because it also holds",
                           "values such as PREEMPTED_BY:<req_id>."])
    d.save()


# ======================================================================== 4. ibd context
def ibd_context():
    d = Diagram("04_ibd_context", "ibd", "Block", "SchedulingContext", 1120, 630)

    def part(x, y, w, name, sub, fill=EXT, h=56):
        n = d.rect(x, y, w, h, fill)
        d.text(n.cx, n.cy - 4, name, 12, bold=True)
        d.text(n.cx, n.cy + 14, sub, 10.5)
        return n

    def port(p):
        d.rect(p[0] - 5, p[1] - 5, 10, 10, WHITE, layer="heads")

    def item(a, b):  # item-flow arrowhead pointing along a->b, at the midpoint
        m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        ux, uy = d._unit(a, b)
        d.arrow((m[0] + ux * 5, m[1] + uy * 5), a, "filled")

    d.rect(395, 185, 330, 290, "none", 0, True, layer="bg")
    d.text(403, 465, "system of interest", 10.5, "start", italic=True)
    soi = part(420, 210, 280, "service : Orchestrator", "scheduling service", BLUE, h=230)
    mo = part(180, 55, 220, "missionOperator", "«actor» Mission operator")
    ns = part(450, 55, 220, "networkScheduler", "«actor» Network scheduler")
    sm = part(720, 55, 220, "stationMaintenance", "«actor» Station maintenance")
    for src, x_to, lab in ((mo, 470, "Request[*]"), (ns, 560, "algorithm, scenario"),
                           (sm, 650, "outage: station, t0")):
        a = src.b()
        d.path(a, (a[0], 160), (x_to, 160), (x_to, soi.y))
        port(a)
        port((x_to, soi.y))
        item(a, (a[0], 160))
        d.label(a[0] + 12, 137, lab, anchor="start")
    for y, name, sub, flow in ((230, "orbitSource", "CelesTrak snapshot or generated", "elements [6]"),
                               (320, "stationData", "public coordinates (CR-01)", "Station [3]"),
                               (410, "terrainData", "elevation tiles, offline (CR-02)", "horizons [0..1]")):
        n = part(40, y - 28, 230, name, sub)
        a, b = n.r(), (soi.x, y)
        d.path(a, b)
        port(a)
        port(b)
        item(a, b)
        d.label((a[0] + b[0]) / 2, y - 10, flow)
    users = part(430, 525, 260, "planUsers", "mission operator, network scheduler")
    a, b = soi.b(), users.t()
    d.path(a, b)
    port(a)
    port(b)
    item((a[0], 475), b)
    d.label(a[0] + 12, 495, "plan CSVs, metrics, reason codes, decision log", anchor="start")
    pres = part(870, 297, 210, "presentation", "extension, outside Mini A")
    a, b = (soi.x + soi.w, 325), pres.l()
    d.path(a, b)
    port(a)
    port(b)
    item((725, 325), b)
    d.label((725 + b[0]) / 2, 315, "bundle.json")
    d.save()


# ======================================================================== 5. ibd internal
def ibd_service():
    d = Diagram("05_ibd_service", "ibd", "Block", "Orchestrator data flow", 1120, 610)

    def part(x, y, s, fill=BLUE, dash=False, w=250):
        n = d.rect(x, y, w, 56, fill, dash=dash)
        d.text(n.cx, n.cy + 4, s, 12, bold=True)
        return n

    def port(p):
        d.rect(p[0] - 5, p[1] - 5, 10, 10, WHITE, layer="heads")

    def conn(*pts, dash=False):
        d.path(*pts, dash=dash, head="filled")
        port(pts[0])
        port(pts[-1])

    ter = part(140, 90, "terrain : TerrainHorizon [0..1]")
    cat = part(140, 230, "stationCatalog : StationCatalog")
    que = part(140, 410, "requestQueue : RequestQueue")
    pro = part(500, 120, "propagator : Propagator", w=220)
    sch = part(500, 350, "scheduler : Scheduler", w=220)
    rep = part(830, 350, "planReport : PlanReport", w=220)

    conn(ter.r(), (430, ter.cy), (430, pro.l(0.25)[1]), pro.l(0.25))
    d.label(440, 108, "horizon profile", anchor="start")
    conn(cat.r(0.3), (410, cat.r(0.3)[1]), (410, pro.l(0.75)[1]), pro.l(0.75))
    d.label(418, 205, "Station[3]", anchor="start")
    conn(cat.r(0.75), (440, cat.r(0.75)[1]), (440, sch.l(0.3)[1]), sch.l(0.3))
    d.label(448, 318, "Station[3]", anchor="start")
    conn(que.r(), (440, que.cy), (440, sch.l(0.75)[1]), sch.l(0.75))
    d.label(448, que.cy - 14, "Request[*]", anchor="start")
    conn(pro.b(), sch.t())
    d.label(pro.cx + 10, 265, "Pass[*]", anchor="start")
    conn(sch.r(), rep.l())
    d.label((sch.x + sch.w + rep.x) / 2, sch.cy - 9, "Result")
    conn(pro.r(), (rep.cx, pro.cy), rep.t())
    d.label(rep.cx + 10, 265, "Pass[*], Track[*]", anchor="start")
    # boundary ports on the diagram frame
    conn((pro.cx, 8), pro.t())
    d.label(pro.cx + 10, 65, "satellite elements [6]", anchor="start")
    conn((8, ter.cy), ter.l())
    d.label(74, ter.cy - 9, "horizons.json", 10)
    conn((8, cat.cy), cat.l())
    d.label(74, cat.cy - 9, "stations.yaml", 10)
    conn((8, que.cy), que.l())
    d.label(74, que.cy - 9, "requests.yaml", 10)
    conn((8, 520), (sch.cx, 520), sch.b())
    d.label(150, 512, "Params (from run.yaml)", anchor="start")
    conn(rep.r(), (1112, rep.cy))
    d.label(1095, rep.cy + 48, "plan CSVs,\nbundle.json,\nmetrics", anchor="end")
    d.note(770, 470, 335, ["cli.py carries every item between the parts.", "PlanReport also receives requests, "
                           "stations", "and params (not drawn)."])
    d.save()


# ======================================================================== 6. use cases
def uc_scenarios():
    d = Diagram("06_uc_scenarios", "uc", "Package", "Context scenarios", 980, 580)
    d.rect(275, 50, 665, 490, "none", layer="bg")
    d.text(607, 70, "«subject» Scheduling service", 12, bold=True)

    def actor(cx, cy, name):
        d.circle(cx, cy - 28, 9, WHITE)
        d.line((cx, cy - 19), (cx, cy + 8))
        d.line((cx - 15, cy - 10), (cx + 15, cy - 10))
        d.line((cx, cy + 8), (cx - 12, cy + 26))
        d.line((cx, cy + 8), (cx + 12, cy + 26))
        d.text(cx, cy + 42, name, 11.5, bold=True)
        return Node(cx - 22, cy - 37, 44, 63)

    def case(cx, cy, s):
        rx, ry = 115, 38
        d.layer["nodes"].append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="{ACT}" '
                                f'stroke="{INK}" stroke-width="1.3"/>')
        for i, ln in enumerate(s.split("\n")):
            d.text(cx, cy - 3 + 15 * i, ln, 11.5)
        return Node(cx - rx, cy - ry, 2 * rx, 2 * ry)

    mo = actor(110, 130, "Mission operator")
    ns = actor(110, 300, "Network scheduler")
    sm = actor(110, 460, "Station maintenance")
    s3 = case(440, 125, "S3: Insert priority\nanomaly contact")
    s1 = case(440, 285, "S1: Produce routine\n24 h plan")
    s2 = case(440, 450, "S2: Replan after\nstation outage")
    place = case(800, 195, "Place or preempt\ncontacts")
    reason = case(800, 385, "Report reason codes\nfor unfulfilled requests")
    for a, c in ((mo, s3), (mo, s1), (ns, s3), (ns, s1), (ns, s2), (sm, s2)):
        d.path((a.x + a.w, a.cy), c.l())
    for c in (s3, s1, s2):
        for tgt, f in ((place, 0.3), (reason, 0.7)):
            a, b = c.r(), tgt.l()
            d.dep(a, b)
            d.label(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f + 3, "«include»", 10)
    d.save()


# ======================================================================== 7. requirements
def read_requirements():
    path = os.path.join(HERE, "..", "docs", "requirements.md")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    section = text.split("## 3.", 1)[1].split("## 4.", 1)[0]
    rows = re.findall(r"^\| (SCH-\d{3}) \| (.+?) \| .+? \| (\w+) \|$", section, re.M)
    assert len(rows) == 10, f"expected 10 requirements, found {len(rows)}"
    return rows


def req_traceability():
    rows = read_requirements()
    PITCH, TOP = 92, 55
    d = Diagram("07_req_traceability", "req", "Package", "Requirements: satisfy and verify", 1280,
                TOP + PITCH * 10 + 55)
    reqs = {}
    for i, (rid, text, method) in enumerate(rows):
        y = TOP + i * PITCH
        n = d.rect(400, y, 450, 80, WHITE)
        d.rect(400, y, 450, 22, RED)
        d.text(n.cx, y + 15, f"«requirement» {rid}", 11.5, bold=True)
        d.text(n.x + n.w - 8, y + 15, method, 10, "end", italic=True)
        for j, ln in enumerate(textwrap.wrap(f'Text = "{text}"', 70)):
            d.text(n.x + 10, y + 38 + 14 * j, ln, 11, "start")
        reqs[rid[-3:]] = n

    def row_y(i):
        return TOP + i * PITCH + 40

    def design(name, yc):
        return d.block(40, yc - 20, 170, name)

    terr = design("TerrainHorizon", row_y(0) - 14)
    prop = design("Propagator", row_y(0) + 46)
    sch = design("Scheduler", row_y(4))
    rep = design("PlanReport", row_y(7) + 50)
    que = design("RequestQueue", row_y(9) + 10)
    for blk, targets in ((terr, ["001"]), (prop, ["001", "002"]), (sch, ["003", "004", "005", "006", "007", "009"]),
                         (rep, ["008", "010"]), (que, ["009"])):
        for t in targets:
            a = blk.r()
            f = 0.5
            if t == "009":
                f = 0.3 if blk is sch else 0.75
            b = reqs[t].l(f)
            d.dep(a, b)
            k = 0.3 if blk is que else 0.58
            d.label(a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k + 3, "«satisfy»", 10)

    def test(name, yc):
        return d.block(960, yc - 20, 290, name, stereo="testCase", fill=AMBER)

    tests = [("test_SCH_001_mask_filter", row_y(0) - 22, ["001"]),
             ("test_SCH_001_terrain_mask", row_y(0) + 25, ["001", "002"]),
             ("test_SCH_002_aos_los_crosscheck", row_y(1) + 3, ["002"]),
             ("test_SCH_003_005_synthetic", row_y(2), ["003", "005"]),
             ("test_SCH_004_min_duration", row_y(3), ["004"]),
             ("test_SCH_006_outage_replan", row_y(5), ["006"]),
             ("test_SCH_007_reason_codes", row_y(6), ["007"]),
             ("test_SCH_008_utilization", row_y(7), ["008"]),
             ("test_SCH_009_determinism", row_y(8), ["009"]),
             ("test_SCH_010_csv_columns", row_y(9), ["010"])]
    for name, yc, targets in tests:
        n = test(name, yc)
        for t in targets:
            a, b = n.l(), reqs[t].r()
            d.dep(a, b)
            d.label((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 3, "«verify»", 10)
    d.note(40, 190, 240, ["Requirements approved", "2026-12-14.", "StationCatalog supports",
                          "SCH-001 and SCH-003 with", "flat mask and turnaround."])
    d.save()


# ======================================================================== 8. main activity
def act_schedule():
    d = Diagram("08_act_schedule_one_cycle", "act", "Activity", "ScheduleOneCycle (S1)", 1480, 1040)
    lanes = [(20, 220, ":Orchestrator"), (220, 420, ":Propagator"), (420, 620, ":RequestQueue"),
             (620, 1260, ":Scheduler"), (1260, 1460, ":PlanReport")]
    for x0, x1, name in lanes:
        d.rect(x0, 46, x1 - x0, 962, "none", layer="bg", sw=1)
        d.rect(x0, 46, x1 - x0, 28, EXT, layer="bg", sw=1)
        d.text((x0 + x1) / 2, 65, name, 12, bold=True, layer="bg")
    ini = d.initial(120, 105)
    load = d.action(120, 165, "Load config\n(run, stations,\nrequests, horizons)", 175)
    comp = d.action(320, 230, "Compute passes above\nterrain-aware mask\n(AOS up, LOS down)", 170)
    order = d.action(520, 300, "Order requests by\nalgorithm (DD-2)", 170)
    d.flow(ini.b(), load.t())
    d.flow(load.r(), (320, load.cy), comp.t())
    d.flow(comp.r(), (520, comp.cy), order.t())
    m1 = d.decision(860, 360)
    d.flow(order.r(), (860, order.cy), m1.t())
    d1 = d.decision(860, 420)
    d.flow(m1.b(), d1.t())
    d.label(838, 424, "more requests?", anchor="end")
    cons = d.action(860, 485, "Log 'considered'", 180)
    find = d.action(860, 550, "Find free slot\n(earliest start, station_id)", 200)
    d2 = d.decision(860, 625)
    d.flow(d1.b(), cons.t())
    d.label(868, 450, "[yes]", anchor="start")
    d.flow(cons.b(), find.t())
    d.flow(find.b(), d2.t())
    d.label(860, 656, "slot found?")
    p1 = d.action(740, 755, "Place contact;\nlog 'placed'", 140)
    d.flow(d2.l(), (740, d2.cy), p1.t())
    d.label(800, 618, "[yes]")
    d3 = d.decision(1020, 675)
    d.flow(d2.r(), (1020, d2.cy), d3.t())
    d.label(940, 618, "[no]")
    d.label(1020, 704, "can preempt?")
    pre = d.action(945, 745, "Preempt: log 'preempted'\nfor each; queue victims", 175)
    p2 = d.action(945, 815, "Place contact;\nlog 'placed'", 175)
    d.flow(d3.l(), (945, d3.cy), pre.t())
    d.label(970, 668, "[yes]")
    d.flow(pre.b(), p2.t())
    rc = d.action(1150, 745, "Assign reason code", 165, rake=True)
    rej = d.action(1150, 815, "Log 'rejected'\nwith the code", 165)
    d.flow(d3.r(), (1150, d3.cy), rc.t())
    d.label(1080, 668, "[else]")
    d.flow(rc.b(), rej.t())
    m2 = d.decision(860, 895)
    d.flow(p1.b(), (740, m2.cy), m2.l())
    d.flow(p2.b(), (945, 862), (860, 862), m2.t())
    d.flow(rej.b(), (1150, m2.cy), m2.r())
    drain = d.action(860, 960, "Drain retry queue", 180, rake=True)
    d.flow(m2.b(), drain.t())
    d.flow(drain.l(), (645, drain.cy), (645, m1.cy), m1.l())
    met = d.action(1360, 490, "Compute metrics", 170)
    d.flow(d1.r(), (1360, d1.cy), met.t())
    d.label(930, 413, "[no]")
    wr = d.action(1360, 570, "Write plan CSV and\nbundle.json", 170)
    fin = d.final(1360, 645)
    d.flow(met.b(), wr.t())
    d.flow(wr.b(), fin.t())
    d.note(40, 660, 540, ["Guard 'can preempt?' (DD-3): the algorithm is priority-weighted, a slot exists",
                          "once the conflicting contacts are removed, and every conflicting contact is",
                          "strictly lower priority and not frozen. The slot with the fewest victims wins,",
                          "then the earliest start, then station_id."])
    d.note(40, 760, 540, ["The RequestQueue lane is a modelling choice: in the code, schedule() sorts the",
                          "requests itself. Retry runs inside the loop, after every request.",
                          "In cli.py, requests are loaded just after the passes are computed."])
    d.save()


# ======================================================================== 9. drain
def act_drain():
    d = Diagram("09_act_drain_retry_queue", "act", "Activity", "DrainRetryQueue", 880, 850)
    ini = d.initial(420, 70)
    m1 = d.decision(420, 130)
    d1 = d.decision(420, 195)
    d.flow(ini.b(), m1.t())
    d.flow(m1.b(), d1.t())
    d.label(398, 199, "retry queue empty?", anchor="end")
    fin = d.final(720, 195)
    d.flow(d1.r(), fin.l())
    d.label(560, 188, "[yes]")
    take = d.action(420, 270, "Take next displaced request\n(order: priority, req_id)", 210)
    tryp = d.action(420, 345, "Try to place from t_min\n(may preempt others)", 210)
    d2 = d.decision(420, 420)
    d.flow(d1.b(), take.t())
    d.label(428, 228, "[no]", anchor="start")
    d.flow(take.b(), tryp.t())
    d.flow(tryp.b(), d2.t())
    d.label(420, 452, "placed?")
    vic = d.action(220, 500, "For each new victim:\nlog 'preempted', queue it", 200)
    repl = d.action(220, 575, "Log 're-placed'", 200)
    d.flow(d2.l(), (220, d2.cy), vic.t())
    d.label(310, 413, "[yes]")
    d.flow(vic.b(), repl.t())
    d3 = d.decision(620, 485)
    d.flow(d2.r(), (620, d2.cy), d3.t())
    d.label(525, 413, "[no]")
    d.label(620, 517, "priority victim?")
    pre = d.action(510, 560, "reason =\nPREEMPTED", 140)
    code = d.action(740, 560, "Assign reason code", 160, rake=True)
    d.flow(d3.l(), (510, d3.cy), pre.t())
    d.label(555, 478, "[yes]")
    d.flow(d3.r(), (740, d3.cy), code.t())
    d.label(690, 478, "[no]")
    m3 = d.decision(620, 630)
    d.flow(pre.b(), (510, m3.cy), m3.l())
    d.flow(code.b(), (740, m3.cy), m3.r())
    rej = d.action(620, 690, "Log 'rejected'", 160)
    d.flow(m3.b(), rej.t())
    m4 = d.decision(420, 745)
    d.flow(repl.b(), (220, m4.cy), m4.l())
    d.flow(rej.b(), (620, m4.cy), m4.r())
    d.flow(m4.b(), (420, 790), (60, 790), (60, m1.cy), m1.l())
    d.note(560, 55, 290, ["Called after every request in S1 and S3,", "and after queuing in S2 and S3."])
    d.save()


# ======================================================================== 10. reason code
def act_reason():
    d = Diagram("10_act_assign_reason_code", "act", "Activity", "AssignReasonCode", 840, 760)
    ini = d.initial(280, 65)
    calc = d.action(280, 145, "For each pass of the satellite:\noverlap = min(los, window_end)\n"
                    "− max(aos, window_start, t_min)", 250)
    d.flow(ini.b(), calc.t())
    prev = calc
    codes = []
    for y, q, code in ((240, "usable pass with overlap ≥ min?", "ANTENNA_CONFLICT"),
                       (325, "lost pass with overlap ≥ min?", "STATION_OUTAGE"),
                       (410, "any pass with overlap > 0?", "PASS_TOO_SHORT")):
        n = d.decision(280, y)
        d.flow(prev.b(), n.t())
        if prev is not calc:
            d.label(288, y - 36, "[no]", anchor="start")
        d.label(258, y + 4, q, anchor="end")
        a = d.action(600, y, code, 200, fill=RED)
        d.flow(n.r(), a.l())
        d.label(390, y - 7, "[yes]")
        codes.append(a)
        prev = n
    nop = d.action(280, 500, "NO_PASS_IN_WINDOW", 200, fill=RED)
    d.flow(prev.b(), nop.t())
    d.label(288, 450, "[no]", anchor="start")
    m = d.decision(440, 580)
    for a in codes:
        d.flow(a.r(), (760, a.cy), (760, m.cy), m.r())
    d.flow(nop.b(), (280, m.cy), m.l())
    ret = d.action(440, 645, "Return the one reason code", 220)
    fin = d.final(440, 705)
    d.flow(m.b(), ret.t())
    d.flow(ret.b(), fin.t())
    d.note(480, 55, 340, ["'Lost' passes are those of the failed station.", "The ladder always ends in "
                          "exactly one code", "(supports SCH-007)."])
    d.save()


# ======================================================================== 11. replan
def act_replan():
    d = Diagram("11_act_replan_outage", "act", "Activity", "ReplanAfterOutage (S2)", 880, 1030)
    ini = d.initial(420, 65)
    a1 = d.action(420, 125, "Split passes into healthy\nand lost (failed station)", 260)
    a2 = d.action(420, 200, "Continue the S1 log; keep reasons\nof already unfulfilled requests", 260)
    d.flow(ini.b(), a1.t())
    d.flow(a1.b(), a2.t())
    d.rect(80, 240, 720, 360, "none", 14, True, layer="bg")
    d.text(92, 258, "«iterative»  for each S1 contact", 11, "start", italic=True, layer="bg")
    d1 = d.decision(420, 295)
    d.flow(a2.b(), d1.t())
    d.label(420, 276, "", bg=False)
    d.label(444, 281, "on failed station and end > t0?", anchor="start")
    add = d.action(660, 375, "Add to 'affected'\n(not kept)", 170)
    d.flow(d1.r(), (660, d1.cy), add.t())
    d.label(540, 310, "[yes]")
    keep = d.action(220, 375, "Keep the contact", 170)
    d.flow(d1.l(), (220, d1.cy), keep.t())
    d.label(310, 288, "[no]")
    d2 = d.decision(220, 445)
    d.flow(keep.b(), d2.t())
    d.label(198, 449, "start < t0?", anchor="end")
    frz = d.action(220, 515, "Freeze (executed)", 170)
    d.flow(d2.b(), frz.t())
    d.label(228, 481, "[yes]", anchor="start")
    m = d.decision(420, 565)
    d.flow(d2.r(), (420, d2.cy), m.t())
    d.label(310, 438, "[no]")
    d.flow(frz.b(), (220, m.cy), m.l())
    d.flow(add.b(), (660, m.cy), m.r())
    a3 = d.action(420, 645, "Sort affected by (priority, req_id)", 260)
    a4 = d.action(420, 720, "For each: log 'preempted' with reason\nSTATION_OUTAGE; queue it", 260)
    a5 = d.action(420, 800, "Drain retry queue from t0", 260, rake=True)
    a6 = d.action(420, 880, "Unserved before, and only the failed\nstation left: STATION_OUTAGE", 260)
    fin = d.final(420, 950)
    d.flow(m.b(), a3.t())
    d.flow(a3.b(), a4.t())
    d.flow(a4.b(), a5.t())
    d.flow(a5.b(), a6.t())
    d.flow(a6.b(), fin.t())
    d.note(590, 770, 265, ["Previously unfulfilled requests", "are not retried. Must finish",
                           "within 10 s (SCH-006)."])
    d.save()


# ======================================================================== 12. insert
def act_insert():
    d = Diagram("12_act_insert_anomaly", "act", "Activity", "InsertAnomaly (S3)", 820, 750)
    ini = d.initial(370, 65)
    a1 = d.action(370, 130, "Keep all S1 contacts;\nfreeze those with start < t_a", 240)
    a2 = d.action(370, 205, "Log 'considered' (new request)", 240)
    a3 = d.action(370, 280, "Try to place from t_a\n(may preempt)", 240)
    dec = d.decision(370, 355)
    d.flow(ini.b(), a1.t())
    d.flow(a1.b(), a2.t())
    d.flow(a2.b(), a3.t())
    d.flow(a3.b(), dec.t())
    d.label(370, 387, "placed?")
    v = d.action(170, 440, "For each victim:\nlog 'preempted', queue it", 220)
    p = d.action(170, 515, "Log 'placed'", 220)
    d.flow(dec.l(), (170, dec.cy), v.t())
    d.label(260, 348, "[yes]")
    d.flow(v.b(), p.t())
    c = d.action(570, 440, "Assign reason code", 200, rake=True)
    r = d.action(570, 515, "Log 'rejected'", 200)
    d.flow(dec.r(), (570, dec.cy), c.t())
    d.label(480, 348, "[no]")
    d.flow(c.b(), r.t())
    m = d.decision(370, 575)
    d.flow(p.b(), (170, m.cy), m.l())
    d.flow(r.b(), (570, m.cy), m.r())
    a4 = d.action(370, 635, "Drain retry queue from t_a", 240, rake=True)
    fin = d.final(370, 695)
    d.flow(m.b(), a4.t())
    d.flow(a4.b(), fin.t())
    d.note(520, 60, 240, ["Default: request A001,", "priority 1, satellite N41599,", "300 s, window 12:00–14:00Z."])
    d.save()


# ======================================================================== 13. sequence
def sd_run_all():
    d = Diagram("13_sd_run_all", "sd", "Interaction", "RunAllScenarios (cli all)", 1400, 1060)
    names = ["networkScheduler", ":Orchestrator", ":StationCatalog", ":TerrainHorizon", ":Propagator",
             ":RequestQueue", ":Scheduler", ":PlanReport"]
    xs = dict(zip(["ns", "or", "sc", "th", "pr", "rq", "sh", "rp"], [90, 262, 442, 612, 782, 952, 1122, 1292]))
    for x, n in zip(xs.values(), names):
        d.rect(x - 70, 52, 140, 34, EXT if n == "networkScheduler" else BLUE)
        d.text(x, 73, n, 11.5, bold=True)
        d.line((x, 86), (x, 1015), layer="bg", dash=True, sw=1)

    def call(a, b, y, s):
        x0, x1 = xs[a], xs[b]
        sign = 1 if x1 > x0 else -1
        d.path((x0 + 5 * sign, y), (x1 - 5 * sign, y), head="filled")
        left = min(x0, x1)
        d.label(left + 12, y - 5, s, anchor="start")

    def ret(a, b, y, s):
        x0, x1 = xs[a], xs[b]
        sign = 1 if x1 > x0 else -1
        d.path((x0 + 5 * sign, y), (x1 - 5 * sign, y), dash=True, head="open")
        d.label(min(x0, x1) + 12, y - 5, s, anchor="start", italic=True)

    def activation(k, y0, y1):
        d.rect(xs[k] - 5, y0, 10, y1 - y0, WHITE, layer="edges", sw=1)

    def frame(x0, x1, y0, y1, op, guard):
        d.rect(x0, y0, x1 - x0, y1 - y0, "none", layer="bg")
        d.poly([(x0, y0), (x0 + 40, y0), (x0 + 40, y0 + 10), (x0 + 32, y0 + 18), (x0, y0 + 18)],
               fill=AMBER, layer="bg")
        d.text(x0 + 18, y0 + 13, op, 10.5, bold=True, layer="bg")
        d.label(max(x0 + 48, xs["or"] + 14), y0 + 13, guard, 10, anchor="start")

    activation("or", 115, 990)
    call("ns", "or", 115, "cli all")
    call("or", "sc", 150, "loadStations()")
    activation("sc", 150, 175)
    ret("sc", "or", 175, "Station[3]")
    frame(190, 700, 190, 255, "opt", "[terrain_mask = true]")
    call("or", "th", 223, "horizonsFor(run)")
    activation("th", 223, 243)
    ret("th", "or", 243, "horizons")
    call("or", "pr", 280, "computePasses(satellites, stations, ..., horizons)")
    activation("pr", 280, 362)
    frame(570, 850, 292, 345, "opt", "[horizons given]")
    call("pr", "th", 330, "maskAt(az)")
    ret("pr", "or", 362, "Pass[*]")
    call("or", "rq", 398, "loadRequests()")
    activation("rq", 398, 424)
    ret("rq", "or", 424, "Request[*]")
    call("or", "sh", 460, "schedule(passes, requests, stations, params)")
    activation("sh", 460, 486)
    ret("sh", "or", 486, "Result S1")
    call("or", "rp", 518, "metrics(result, requests, stations, params)")
    activation("rp", 518, 540)
    ret("rp", "or", 540, "Metrics")
    for y0, guard, msg, res in ((558, "[S2]", "replan(S1, ...)", "Result S2"),
                                (682, "[S3]", "insert(S1, ..., anomaly request)", "Result S3")):
        frame(190, 1370, y0, y0 + 112, "opt", guard)
        call("or", "sh", y0 + 40, msg)
        activation("sh", y0 + 40, y0 + 64)
        ret("sh", "or", y0 + 64, res)
        call("or", "rp", y0 + 95, "metrics()")
    frame(190, 1370, 808, 855, "loop", "[each result]")
    call("or", "rp", 843, "writePlanCsv(result)")
    call("or", "pr", 890, "sampleTracks(satellites)")
    activation("pr", 890, 915)
    ret("pr", "or", 915, "Track[*]")
    call("or", "rp", 950, "writeBundle(passes, tracks, results, ...)")
    activation("rp", 950, 968)
    ret("or", "ns", 990, "plan CSVs, bundle.json")
    d.save()


# ======================================================================== 14. state machine
def stm_request():
    d = Diagram("14_stm_request", "stm", "Block", "Request life cycle", 1200, 620)

    def state(cx, cy, w, name, sub=None, fill=ACT):
        n = d.rect(cx - w / 2, cy - 28, w, 56, fill, 14)
        d.text(cx, cy + (-3 if sub else 4), name, 12.5, bold=True)
        if sub:
            d.text(cx, cy + 15, sub, 10)
        return n

    pen = state(150, 290, 150, "Pending")
    sch = state(560, 140, 300, "Scheduled", "has one contact in the plan")
    frz = state(1010, 140, 170, "Frozen", "executed; may not move")
    dis = state(560, 450, 300, "Displaced", "waiting in the retry queue")
    unf = state(1010, 450, 170, "Unfulfilled", "has one reason code", RED)
    ini = d.initial(40, 290)
    d.flow(ini.r(), pen.l())
    d.flow(pen.t(), (pen.cx, sch.cy), sch.l())
    d.label(282, 116, "considered [slot found]\n/ log 'placed'")
    d.flow(pen.b(), (pen.cx, 555), (unf.cx, 555), unf.b())
    d.label(560, 540, "considered [no slot] / log 'rejected'")
    d.flow((450, 168), (450, 422))
    d.label(442, 225, "preempted [by higher\npriority, not frozen]\n/ log 'preempted'", anchor="end")
    d.flow((590, 168), (590, 422))
    d.label(582, 300, "outage [on failed\nstation, end > t0]\n/ log 'preempted'", anchor="end")
    d.flow(dis.r(0.2), (760, dis.r(0.2)[1]), (760, sch.r(0.8)[1]), sch.r(0.8))
    d.label(768, 290, "retry [slot found]\n/ log 're-placed'", anchor="start")
    d.flow(dis.r(0.75), unf.l(0.75))
    d.label(818, 476, "retry [no slot]\n/ log 'rejected'")
    d.flow(sch.r(0.4), frz.l(0.4))
    d.label(818, 114, "scenario time t\n[start < t] / freeze")
    f1, f2 = d.final(1150, 140), d.final(1150, 450)
    d.flow(frz.r(), f1.l())
    d.flow(unf.r(), f2.l())
    d.flow(sch.t(), (sch.cx, 62), (f1.cx, 62), f1.t())
    d.label(860, 58, "run ends")
    d.note(895, 230, 280, ["A priority victim that cannot be re-placed", "gets PREEMPTED; others use the",
                           "reason ladder (diagram 10).", "S2 and S3 do not retry requests that",
                           "were already unfulfilled."])
    d.save()


# ======================================================================== 15. parametric
def par_constraints():
    d = Diagram("15_par_constraints", "par", "Block", "Orchestrator verification constraints", 1200, 830)

    def value(x, y, s):
        n = d.rect(x, y - 17, 290, 34, GREEN)
        d.text(n.cx, y + 4, s, 11)
        return n

    def constraint(y, name, eq, left, right):
        n = d.rect(430, y, 340, 100, AMBER, 12)
        d.text(n.cx, y + 17, f"«constraint» {name}", 11.5, bold=True)
        d.text(n.cx, y + 93, "{" + eq + "}", 11)
        for side, items in (("l", left), ("r", right)):
            for i, (p, v) in enumerate(items):
                py = y + 50 if len(items) == 1 else y + 36 + 32 * i
                px = n.x if side == "l" else n.x + n.w
                d.rect(px - 6, py - 6, 12, 12, WHITE, layer="heads")
                d.text(px + (12 if side == "l" else -12), py + 4, p, 10.5, "start" if side == "l" else "end")
                vn = value(40 if side == "l" else 870, py, v)
                d.path(vn.r() if side == "l" else vn.l(), (px, py))

    constraint(55, "Visibility (SCH-001)", "el(t) ≥ max(flat, hz) for aos ≤ t ≤ los",
               [("flat", "station.mask_deg"), ("hz", "terrain horizon at az(t)")],
               [("el(t)", "elevation at each second of a pass")])
    constraint(175, "Turnaround (SCH-003)", "nextStart ≥ prevEnd + ta",
               [("prevEnd", "previousContact.end"), ("ta", "station.turnaround_s")],
               [("nextStart", "nextContact.start")])
    constraint(295, "Duration (SCH-004, DD-1)", "end − start = dmin",
               [("start", "contact.start"), ("dmin", "request.min_duration_s")], [("end", "contact.end")])
    constraint(415, "Utilization (SCH-008)", "u = round1(100 · sumD / H)",
               [("sumD", "sum of contact durations at station"), ("H", "params.horizon_s")],
               [("u", "metrics.utilization_pct")])
    constraint(535, "FulfilledShare", "p = round1(100 · f / n)",
               [("f", "metrics.fulfilled"), ("n", "metrics.requests_total")], [("p", "metrics.fulfilled_pct")])
    constraint(655, "ReplanTime (SCH-006)", "t ≤ limit", [("t", "timing.S2_replan_s")],
               [("limit", "10 s")])
    d.save()


if __name__ == "__main__":
    for build in (pkg_model, bdd_structure, bdd_data, ibd_context, ibd_service, uc_scenarios,
                  req_traceability, act_schedule, act_drain, act_reason, act_replan, act_insert, sd_run_all,
                  stm_request, par_constraints):
        build()
