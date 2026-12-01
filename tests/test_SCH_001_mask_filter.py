"""SCH-001: visibility windows are computed above the station's configured elevation mask.

The configured mask is azimuth-dependent (CR-02): max(flat mask, terrain horizon at that azimuth). Every 1 s
sample inside each computed pass must be >= that mask, for flat parts of 0, 5, 10 and 15 deg; at least one
known pair must have passes.
Notional system · self-directed practice.
"""
import pytest

from src import passes as passmod, terrain

MASKS = (0, 5, 10, 15)
PAIRS = {"N41599": ("POGO", "HULA"), "N47933": ("POGO", "HULA")}


@pytest.fixture(scope="module")
def by_mask(ctx):
    start, hours = ctx["params"].horizon_start, ctx["run"]["horizon_hours"]
    out = {}
    for mask in MASKS:
        sats = {k: ctx["sats"][k] for k in PAIRS}
        stations = [s for s in ctx["stations"] if s.id in {"POGO", "HULA"}]
        out[mask] = passmod.compute_passes(sats, stations, ctx["ts"], start, hours, mask, ctx["horizons"])
    return out


@pytest.mark.parametrize("mask", MASKS)
def test_SCH_001_no_sample_below_mask(ctx, by_mask, mask):
    stations = {s.id: s for s in ctx["stations"]}
    psl = by_mask[mask]
    assert psl, f"no passes computed at mask {mask}"
    for p in psl:
        st = stations[p.station_id]
        epochs = list(range(p.aos, p.los + 1))
        alt, az, _ = (ctx["sats"][p.sat_id] - passmod._topos(st)).at(passmod._times(ctx["ts"], epochs)).altaz()
        limit = mask if not ctx["horizons"] else terrain.mask_at(mask, ctx["horizons"][st.id], az.degrees)
        margin = alt.degrees - limit
        assert margin.min() >= -1e-9, (f"{p.sat_id}-{p.station_id} pass {p.aos}..{p.los} is "
                                       f"{-margin.min():.4f} deg below the mask (flat part {mask})")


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


def test_evidence_sch001(ctx, by_mask, evidence):
    kind = "terrain mask max(flat, horizon(az))" if ctx["horizons"] else "flat mask"
    lines = [f"SCH-001 mask filter ({kind}): passes for N41599 and N47933 at POGO and HULA",
             "flat_mask_deg,passes,total_pass_seconds"]
    for m in MASKS:
        lines.append(f"{m},{len(by_mask[m])},{sum(p.los - p.aos for p in by_mask[m])}")
    lines.append("result: see results.xml (test_SCH_001_no_sample_below_mask checks every 1 s sample against the mask)")
    evidence("sch001.txt", "\n".join(lines))
