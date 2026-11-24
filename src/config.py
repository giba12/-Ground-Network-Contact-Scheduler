"""Config loading (file I/O lives here, not in the scheduler). Notional system · self-directed practice."""
import json
import os
from datetime import datetime, timezone

import yaml

from .model import Params, Request, Station


def iso_to_epoch(s):
    return int(datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())


def epoch_to_iso(e):
    return datetime.fromtimestamp(e, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_run(config_dir):
    with open(os.path.join(config_dir, "run.yaml")) as f:
        return yaml.safe_load(f)


def load_stations(config_dir):
    with open(os.path.join(config_dir, "stations.yaml")) as f:
        rows = yaml.safe_load(f)["stations"]
    return [Station(r["id"], r["lat_deg"], r["lon_deg"], r["alt_m"], r["mask_deg"], r["turnaround_s"])
            for r in rows]


def load_satellite_records(config_dir, run):
    """Return (records sorted by NORAD id, source info dict) for run['satellite_set']."""
    which = run["satellite_set"]
    if which == "real":
        with open(os.path.join(config_dir, "satellites_real.json")) as f:
            doc = json.load(f)
    elif which == "generated":
        with open(os.path.join(config_dir, "satellites_generated.yaml")) as f:
            doc = yaml.safe_load(f)
    else:
        raise ValueError(f"satellite_set must be real or generated, got {which!r}")
    records = sorted(doc["records"], key=lambda r: r["NORAD_CAT_ID"])
    info = {"set": which, "source": doc.get("source"), "snapshot_file": doc.get("snapshot_file")}
    return records, info


def load_requests(config_dir, sat_ids):
    """requests.yaml refers to satellites by sat_index (0-5, sorted sat_id order) so one file
    serves both satellite sets."""
    with open(os.path.join(config_dir, "requests.yaml")) as f:
        doc = yaml.safe_load(f)
    ids = sorted(sat_ids)
    return [Request(r["req_id"], ids[r["sat_index"]], r["priority"], r["min_duration_s"],
                    iso_to_epoch(r["window_start"]), iso_to_epoch(r["window_end"]))
            for r in doc["requests"]], doc


def build_params(run, scenario=None):
    """One Params value from run.yaml and the scenario name (None, 'S1', 'S2', 'S3')."""
    kw = dict(algorithm=run["algorithm"],
              horizon_start=iso_to_epoch(run["horizon_start"]),
              horizon_s=int(run["horizon_hours"]) * 3600,
              turnaround_s_override=run.get("turnaround_s_override"))
    sc = run.get("scenarios", {})
    if scenario == "S2":
        kw["outage_station"] = sc["S2"]["outage_station"]
        kw["outage_t0"] = iso_to_epoch(sc["S2"]["outage_t0"])
    if scenario == "S3":
        kw["anomaly_t"] = iso_to_epoch(sc["S3"]["anomaly_t"])
    return Params(**kw)


def anomaly_request(run, sat_ids):
    a = run["scenarios"]["S3"]
    t = iso_to_epoch(a["anomaly_t"])
    return Request(a["req_id"], sorted(sat_ids)[a["sat_index"]], a["priority"],
                   a["min_duration_s"], t, iso_to_epoch(a["window_end"]))
