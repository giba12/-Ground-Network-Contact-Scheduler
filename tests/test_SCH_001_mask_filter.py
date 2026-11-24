"""SCH-001: visibility windows are computed above the station's elevation mask.

Every 1 s elevation sample inside each computed pass must be >= the mask, for masks
0, 5, 10 and 15 deg; at least one known pair must have passes.
Notional system · self-directed practice.
"""
import pytest

from src import passes as passmod

MASKS = (0, 5, 10, 15)
PAIRS = {"N41599": ("POGO", "HULA"), "N47933": ("POGO", "HULA")}


@pytest.fixture(scope="module")
def by_mask(ctx):
    start, hours = ctx["params"].horizon_start, ctx["run"]["horizon_hours"]
    out = {}
    for mask in MASKS:
        sats = {k: ctx["sats"][k] for k in PAIRS}
        stations = [s for s in ctx["stations"] if s.id in {"POGO", "HULA"}]
        out[mask] = passmod.compute_passes(sats, stations, ctx["ts"], start, hours, mask_override=mask)
    return out


@pytest.mark.parametrize("mask", MASKS)
def test_SCH_001_no_sample_below_mask(ctx, by_mask, mask):
    stations = {s.id: s for s in ctx["stations"]}
    psl = by_mask[mask]
    assert psl, f"no passes computed at mask {mask}"
    for p in psl:
        el = passmod.elevation_deg(ctx["sats"][p.sat_id], stations[p.station_id], ctx["ts"],
                                   list(range(p.aos, p.los + 1)))
        assert el.min() >= mask, (f"{p.sat_id}-{p.station_id} pass {p.aos}..{p.los} dips to "
                                  f"{el.min():.4f} deg, below mask {mask}")


def test_SCH_001_known_pairs_have_passes(by_mask):
    seen = {(p.sat_id, p.station_id) for p in by_mask[5]}
    assert ("N41599", "POGO") in seen
    assert ("N47933", "HULA") in seen


def test_SCH_001_passes_are_well_formed(by_mask):
    for p in by_mask[10]:
        assert p.aos <= p.tca <= p.los
        assert p.max_el_deg >= 10


def test_SCH_001_higher_mask_never_adds_visibility(by_mask):
    """A higher mask can only shrink the total time above it."""
    totals = [sum(p.los - p.aos for p in by_mask[m]) for m in MASKS]
    assert totals == sorted(totals, reverse=True), dict(zip(MASKS, totals))


def test_SCH_001_evidence(by_mask, evidence):
    lines = ["SCH-001 mask filter: passes for N41599 and N47933 at POGO and HULA",
             "mask_deg,passes,total_pass_seconds"]
    for m in MASKS:
        lines.append(f"{m},{len(by_mask[m])},{sum(p.los - p.aos for p in by_mask[m])}")
    lines.append("result: every 1 s elevation sample inside every pass >= its mask (see test_SCH_001_no_sample_below_mask)")
    evidence("sch001.txt", "\n".join(lines))
