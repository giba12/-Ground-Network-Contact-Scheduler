"""Draw the README figures from the verified data files.

Notional system · self-directed practice.

Writes:
  docs/assets/results-algorithms.svg  priority-1 and overall fulfilment, ES against PW, S1-S3 (grid.json default_points)
  docs/assets/s3-preemption.svg       animated replay of the S3 anomaly on the POGO antenna (bundle.json)

Every number in both figures is read from presentation/data/, so rerun this after `python run_all.py`:

    python tools/make_readme_figures.py
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "presentation" / "data"
OUT = ROOT / "docs" / "assets"

FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,monospace"

# Light and dark steps of the two categorical slots (validated: dataviz reference palette, slots 1 and 2).
THEME = """
  .root{--bg:#ffffff;--ink:#1f2328;--ink2:#59636e;--grid:#d1d9e0;--pw:#257de0;--es:#f47230;--bad:#cf222e;--pass:#257de0}
  @media (prefers-color-scheme: dark){
    .root{--bg:#0d1117;--ink:#e6edf3;--ink2:#9198a1;--grid:#30363d;--pw:#338ced;--es:#e76624;--bad:#f85149;--pass:#338ced}
  }
"""


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# --------------------------------------------------------------------------------------------
# 1. Algorithm comparison: two small multiples, grouped columns
# --------------------------------------------------------------------------------------------
def results_chart(grid: dict) -> str:
    pts = [p for p in grid["default_points"] if p["satellite_set"] == "real"]
    get = {(p["algorithm"], p["scenario"]): p for p in pts}
    scen = ["S1", "S2", "S3"]
    scen_label = {"S1": "S1 routine", "S2": "S2 outage", "S3": "S3 anomaly"}
    algs = [("earliest_start", "Earliest-start greedy (ES)", "es"), ("priority_weighted", "Priority-weighted greedy (PW)", "pw")]
    panels = [
        ("Priority-1 requests served", "priority1_fulfilled_pct", "priority1_fulfilled", "priority1_total"),
        ("All requests served", "fulfilled_pct", "fulfilled", "requests_total"),
    ]

    W, H = 920, 420
    pw_, ph = 380, 230          # plot size per panel
    top, left0 = 132, 60
    gap = 70
    bar, inner = 24, 4          # bar width cap 24 px, 4 px gap between the pair
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" role="img" '
           f'aria-labelledby="t d" class="root" font-family="{FONT}">',
           f"<title id='t'>Priority-weighted scheduling serves more priority-1 requests at no cost to the total</title>",
           "<desc id='d'>" + esc("; ".join(
               f"{scen_label[s]}: priority-1 ES {get[('earliest_start', s)]['priority1_fulfilled_pct']}% vs PW "
               f"{get[('priority_weighted', s)]['priority1_fulfilled_pct']}%, all ES {get[('earliest_start', s)]['fulfilled_pct']}% vs PW "
               f"{get[('priority_weighted', s)]['fulfilled_pct']}%" for s in scen)) + "</desc>",
           f"<style>{THEME}text{{fill:var(--ink)}}.m{{fill:var(--ink2)}}</style>",
           f'<rect width="{W}" height="{H}" rx="12" fill="var(--bg)"/>',
           f'<text x="{left0 - 30}" y="38" font-size="19" font-weight="600">Priority-weighted scheduling protects the urgent work</text>',
           f'<text x="{left0 - 30}" y="62" font-size="13.5" class="m">Same 80 requests, same passes, real satellite set. Only the algorithm differs. '
           f'Values are the verified Python results.</text>']
    # legend (two series: always present)
    lx = left0 - 30
    for _, name, key in algs:
        out.append(f'<rect x="{lx}" y="76" width="12" height="12" rx="3" fill="var(--{key})"/>')
        out.append(f'<text x="{lx + 18}" y="86.5" font-size="13">{name}</text>')
        lx += 18 + len(name) * 7.1 + 26

    for pi, (title, key, num, den) in enumerate(panels):
        x0 = left0 + pi * (pw_ + gap)
        y = lambda v: top + ph - v / 100 * ph
        out.append(f'<text x="{x0}" y="{top - 8}" font-size="14" font-weight="600">{title}</text>')
        for v in (0, 25, 50, 75, 100):
            out.append(f'<line x1="{x0}" x2="{x0 + pw_}" y1="{y(v)}" y2="{y(v)}" stroke="var(--grid)" stroke-width="{1.5 if v == 0 else 1}"/>')
            out.append(f'<text x="{x0 - 8}" y="{y(v) + 4}" font-size="11" text-anchor="end" class="m">{v}%</text>')
        slot = pw_ / len(scen)
        for si, s in enumerate(scen):
            cx = x0 + slot * si + slot / 2
            for ai, (alg, name, k) in enumerate(algs):
                p = get[(alg, s)]
                v = p[key]
                bx = cx - bar - inner / 2 + ai * (bar + inner)
                by = y(v)
                h = top + ph - by
                r = 4
                # rounded data end, square at the baseline
                path = (f"M{bx},{top + ph} V{by + r} Q{bx},{by} {bx + r},{by} H{bx + bar - r} "
                        f"Q{bx + bar},{by} {bx + bar},{by + r} V{top + ph} Z")
                out.append(f'<path d="{path}" fill="var(--{k})"><title>{esc(name)} · {scen_label[s]} · {v}% '
                           f'({p[num]}/{p[den]})</title></path>')
                out.append(f'<text x="{bx + bar / 2}" y="{by - 6}" font-size="11.5" font-weight="600" text-anchor="middle">{round(v)}</text>')
            out.append(f'<text x="{cx}" y="{top + ph + 20}" font-size="12.5" text-anchor="middle">{scen_label[s]}</text>')
    p1 = {s: get[("priority_weighted", s)]["priority1_fulfilled_pct"] - get[("earliest_start", s)]["priority1_fulfilled_pct"] for s in scen}
    out.append(f'<text x="{left0 - 30}" y="{H - 18}" font-size="12.5" class="m">PW serves {min(p1.values()):.0f}–{max(p1.values()):.0f} points more '
               f'priority-1 requests in every scenario with the same total. One seeded request set; see docs/trade.md for limits.</text>')
    out.append("</svg>")
    return "\n".join(out)


# --------------------------------------------------------------------------------------------
# 2. Animated S3 replay on the POGO antenna
# --------------------------------------------------------------------------------------------
def secs(iso: str) -> int:
    return int(datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").timestamp())


def s3_animation(bundle: dict) -> str:
    t0 = secs("2026-11-23T12:00:00Z")
    t1 = t0 + 70 * 60
    reqs = {r["req_id"]: r for r in bundle["requests"]["S3"]}
    passes = [p for p in bundle["passes"] if p["station_id"] == "POGO" and secs(p["los"]) > t0 and secs(p["aos"]) < t1]
    s1 = [c for c in bundle["contacts"]["S1"] if c["station"] == "POGO" and secs(c["end"]) > t0 and secs(c["start"]) < t1]
    s3 = {c["request_id"]: c for c in bundle["contacts"]["S3"] if c["station"] == "POGO"}
    s1_len = len(bundle["decision_log"]["S1"])
    log = bundle["decision_log"]["S3"][s1_len:]          # the S3 events after the S1 plan
    anomaly = s3["A001"]
    victim = next(c for c in s1 if c["request_id"] not in s3)
    turnaround = 180  # POGO, config/stations.yaml

    W, H = 920, 380
    L, R = 110, 890
    x = lambda t: L + (t - t0) / (t1 - t0) * (R - L)
    row_y = 150  # contact row
    DROP = 66    # how far a preempted contact falls, into the unfulfilled lane
    T = 14  # seconds per loop

    css = [THEME, f"""
  text{{fill:var(--ink)}} .m{{fill:var(--ink2)}} .mono{{font-family:{MONO}}}
  .a{{animation-duration:{T}s;animation-iteration-count:infinite;animation-timing-function:ease-in-out;animation-fill-mode:both}}
  @keyframes ta     {{0%,10%{{opacity:0}} 14%,92%{{opacity:1}} 100%{{opacity:0}}}}
  @keyframes card   {{0%,12%{{opacity:0;transform:translateY(-8px)}} 17%,92%{{opacity:1;transform:none}} 100%{{opacity:0}}}}
  @keyframes scan   {{0%,22%{{opacity:0}} 26%,40%{{opacity:1}} 46%,100%{{opacity:0}}}}
  @keyframes victim {{0%,36%{{transform:none;opacity:1}} 40%{{transform:none;opacity:1}} 50%,92%{{transform:translateY({DROP}px);opacity:.9}} 100%{{transform:translateY({DROP}px);opacity:0}}}}
  @keyframes vring  {{0%,32%{{opacity:0}} 36%,48%{{opacity:1}} 52%,100%{{opacity:0}}}}
  @keyframes ghost  {{0%,46%{{opacity:0}} 50%,92%{{opacity:1}} 100%{{opacity:0}}}}
  @keyframes drop   {{0%,52%{{opacity:0;transform:translateY(-70px)}} 60%,92%{{opacity:1;transform:none}} 100%{{opacity:0}}}}
  @keyframes l1 {{0%,22%{{opacity:0}} 25%,92%{{opacity:1}} 100%{{opacity:0}}}}
  @keyframes l2 {{0%,38%{{opacity:0}} 41%,92%{{opacity:1}} 100%{{opacity:0}}}}
  @keyframes l3 {{0%,56%{{opacity:0}} 59%,92%{{opacity:1}} 100%{{opacity:0}}}}
  @keyframes l4 {{0%,68%{{opacity:0}} 71%,92%{{opacity:1}} 100%{{opacity:0}}}}
  @keyframes tag {{0%,68%{{opacity:0}} 72%,92%{{opacity:1}} 100%{{opacity:0}}}}
  @media (prefers-reduced-motion: reduce){{.a{{animation:none!important;opacity:1!important}} .victim{{transform:translateY({DROP}px)}}}}
"""]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" role="img" aria-labelledby="t d" '
           f'class="root" font-family="{FONT}">',
           "<title id='t'>S3: a priority-1 anomaly request preempts a priority-3 contact at POGO</title>",
           f"<desc id='d'>A001 (priority 1) arrives at 12:00Z. The only free-enough pass of its satellite is held by R080 (priority 3). "
           f"The scheduler preempts R080, places A001 at {anomaly['start'][11:19]}Z, finds no other slot for R080 and reports it as PREEMPTED.</desc>",
           "<defs><pattern id='h' width='5' height='5' patternUnits='userSpaceOnUse' patternTransform='rotate(45)'>"
           "<line x1='0' y1='0' x2='0' y2='5' stroke='var(--ink2)' stroke-width='1.6'/></pattern></defs>",
           f"<style>{''.join(css)}</style>",
           f'<rect width="{W}" height="{H}" rx="12" fill="var(--bg)"/>',
           '<text x="24" y="34" font-size="18" font-weight="600">Scenario S3: an urgent request arrives after the plan is built</text>',
           '<text x="24" y="56" font-size="13" class="m">POGO antenna, 12:00–13:10Z, replayed from the verified S3 output. '
           'Faint bars: passes · solid: contacts · hatched: 180 s turnaround.</text>']
    # axis
    for m in range(0, 71, 10):
        t = t0 + m * 60
        out.append(f'<line x1="{x(t)}" x2="{x(t)}" y1="92" y2="{row_y + 40}" stroke="var(--grid)"/>')
        out.append(f'<text x="{x(t)}" y="86" font-size="11" text-anchor="middle" class="m">12:{m:02d}</text>' if m < 60
                   else f'<text x="{x(t)}" y="86" font-size="11" text-anchor="middle" class="m">13:{m - 60:02d}</text>')
    out.append(f'<text x="24" y="{row_y + 14}" font-size="14" font-weight="600">POGO</text>')
    out.append(f'<text x="24" y="{row_y + 30}" font-size="11" class="m">1 antenna</text>')
    out.append(f'<text x="24" y="{row_y + DROP + 15}" font-size="12" class="m">Unfulfilled</text>')
    out.append(f'<line x1="{L}" x2="{R}" y1="{row_y + 48}" y2="{row_y + 48}" stroke="var(--grid)"/>')
    # passes
    for p in passes:
        a, l = max(secs(p["aos"]), t0), min(secs(p["los"]), t1)
        out.append(f'<rect x="{x(a)}" y="{row_y - 34}" width="{x(l) - x(a)}" height="14" rx="3" fill="var(--pass)" opacity=".22">'
                   f'<title>{p["sat_id"]} pass {p["aos"][11:19]}–{p["los"][11:19]}Z</title></rect>')
    # A001's satellite pass highlight
    ap = next(p for p in passes if p["sat_id"] == anomaly["satellite"] and secs(p["aos"]) <= secs(anomaly["start"]) < secs(p["los"]))
    out.append(f'<rect class="a" style="animation-name:scan" x="{x(secs(ap["aos"])) - 3}" y="{row_y - 38}" '
               f'width="{x(secs(ap["los"])) - x(secs(ap["aos"])) + 6}" height="22" rx="5" fill="none" stroke="var(--pw)" stroke-width="2"/>')
    out.append(f'<text class="a" style="animation-name:scan" x="{(x(secs(ap["aos"])) + x(secs(ap["los"]))) / 2}" y="{row_y - 44}" '
               f'font-size="11.5" text-anchor="middle">{anomaly["satellite"]} pass in A001\'s window</text>')

    def contact(c, extra="", fill="var(--ink2)", label=None):
        s, e = secs(c["start"]), secs(c["end"])
        r = reqs.get(c["request_id"], {})
        lab = label or f'{c["request_id"]} · P{r.get("priority", "?")}'
        g = [f'<g {extra}>',
             f'<rect x="{x(e)}" y="{row_y}" width="{x(e + turnaround) - x(e)}" height="22" fill="url(#h)" opacity=".6"/>',
             f'<rect x="{x(s)}" y="{row_y}" width="{x(e) - x(s)}" height="22" rx="4" fill="{fill}"/>',
             f'<text x="{(x(s) + x(e)) / 2}" y="{row_y - 44 if False else row_y + 38}" font-size="11.5" text-anchor="middle">{lab}</text>',
             "</g>"]
        return "\n".join(g)

    for c in s1:
        if c is victim:
            continue
        out.append(contact(c))
    # victim: highlighted, then pushed down to the unfulfilled lane
    vs, ve = secs(victim["start"]), secs(victim["end"])
    out.append(f'<rect x="{x(vs)}" y="{row_y}" width="{x(ve) - x(vs)}" height="22" rx="4" fill="none" stroke="var(--ink2)" '
               f'stroke-dasharray="3 2" class="a" style="animation-name:ghost"/>')
    out.append(f'<g class="a victim" style="animation-name:victim">'
               f'<rect x="{x(vs)}" y="{row_y}" width="{x(ve) - x(vs)}" height="22" rx="4" fill="var(--es)"/>'
               f'<rect class="a" style="animation-name:vring" x="{x(vs) - 4}" y="{row_y - 4}" width="{x(ve) - x(vs) + 8}" height="30" rx="6" '
               f'fill="none" stroke="var(--bad)" stroke-width="2.5"/>'
               f'<text x="{(x(vs) + x(ve)) / 2}" y="{row_y + 38}" font-size="11.5" text-anchor="middle">{victim["request_id"]} · P{reqs[victim["request_id"]]["priority"]}</text>'
               f'<text class="a" style="animation-name:tag" x="{x(ve) + 8}" y="{row_y + 15}" font-size="11.5" font-weight="600" fill="var(--bad)">PREEMPTED · no other slot</text>'
               "</g>")
    # anomaly drops in
    as_, ae = secs(anomaly["start"]), secs(anomaly["end"])
    out.append(f'<g class="a" style="animation-name:drop">'
               f'<rect x="{x(as_)}" y="{row_y}" width="{x(ae) - x(as_)}" height="22" rx="4" fill="var(--pw)" stroke="var(--ink)" stroke-width="1.5"/>'
               f'<text x="{(x(as_) + x(ae)) / 2}" y="{row_y + 38}" font-size="11.5" font-weight="600" text-anchor="middle">A001 · P1</text></g>')
    # t_a line and arrival card
    out.append(f'<g class="a" style="animation-name:ta"><line x1="{x(t0)}" x2="{x(t0)}" y1="92" y2="{row_y + 48}" stroke="var(--bad)" stroke-width="2"/>'
               f'<text x="{x(t0) + 6}" y="104" font-size="11" fill="var(--bad)">t_a 12:00Z</text></g>')
    ar = reqs["A001"]
    out.append(f'<g class="a" style="animation-name:card"><rect x="{x(t0) + 70}" y="96" width="330" height="22" rx="11" fill="none" stroke="var(--pw)" stroke-width="1.5"/>'
               f'<text x="{x(t0) + 84}" y="111.5" font-size="12">Anomaly A001 · priority 1 · {ar["min_duration_s"]} s · window '
               f'{ar["window_start"][11:16]}–{ar["window_end"][11:16]}Z</text></g>')
    # decision log, revealed line by line
    assert len(log) == 4, f"expected 4 S3 events, got {len(log)}"
    lx, ly = L, row_y + DROP + 72
    out.append(f'<text x="{lx}" y="{ly - 8}" font-size="12" font-weight="600">Decision log (bundle.json)</text>')
    for i, e in enumerate(log):
        where = f' {e["station_id"]} {e["start"][11:19]}Z' if e["start"] else ""
        why = f' [{e["reason"]}]' if e["reason"] else ""
        out.append(f'<text class="a mono" style="animation-name:l{i + 1}" x="{lx}" y="{ly + 14 + i * 19}" font-size="12">'
                   f'<tspan class="m">{e["seq"]}</tspan>  <tspan font-weight="600">{e["event"]}</tspan> {esc(e["req_id"] + where + why)}</text>')
    out.append("</svg>")
    return "\n".join(out)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    grid = json.loads((DATA / "grid.json").read_text(encoding="utf-8"))
    bundle = json.loads((DATA / "bundle.json").read_text(encoding="utf-8"))
    (OUT / "results-algorithms.svg").write_text(results_chart(grid) + "\n", encoding="utf-8")
    (OUT / "s3-preemption.svg").write_text(s3_animation(bundle) + "\n", encoding="utf-8")
    print("wrote", OUT / "results-algorithms.svg", OUT / "s3-preemption.svg")


if __name__ == "__main__":
    main()
