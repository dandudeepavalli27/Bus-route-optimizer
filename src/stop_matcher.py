"""Match OpenCity BEST stop records to GTFS BEST stops (supplementary validation).

OpenCity OBJECTIDs are NOT assumed to correspond to GTFS stop_ids. Matching uses
coordinates and names only:

* ``matched``          nearest GTFS BEST stop within MATCH_RADIUS_M whose name
                       similarity >= MATCH_NAME_SIMILARITY (best candidate wins)
* ``location_only``    a GTFS BEST stop lies within COORD_ONLY_RADIUS_M but names differ
* ``unmatched``        nothing suitable nearby
Depots are reported separately (they are facilities, not passenger stops).
The result never edits GTFS data; it only annotates it.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

import numpy as np
import pandas as pd

from . import config
from .geo import haversine_km_vec

_ABBREV = {
    "stn": "station", "rd": "road", "opp": "opposite", "nr": "near", "chk": "chowk",
    "hosp": "hospital", "bldg": "building", "w": "west", "e": "east", "jn": "junction",
    "mkt": "market", "ngr": "nagar", "sch": "school", "clg": "college",
}


def normalise_name(name: str) -> str:
    s = str(name or "").lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    toks = [_ABBREV.get(t, t) for t in s.split()]
    return " ".join(toks)


def name_similarity(a: str, b: str) -> float:
    na, nb = normalise_name(a), normalise_name(b)
    if not na or not nb:
        return 0.0
    seq = SequenceMatcher(None, na, nb).ratio()
    ta, tb = set(na.split()), set(nb.split())
    jac = len(ta & tb) / len(ta | tb) if ta | tb else 0.0
    contain = 1.0 if (na in nb or nb in na) else 0.0
    return max(seq, jac, 0.9 * contain)


def match_opencity(opencity: pd.DataFrame, gtfs_stops: pd.DataFrame, operator: str = "BEST") -> pd.DataFrame:
    """Return one row per OpenCity record with match status and best GTFS candidate."""
    g = gtfs_stops[(gtfs_stops["stop_id"].str.startswith(operator + "_")) & gtfs_stops["coord_valid"]]
    g = g.sort_values("lat").reset_index(drop=True)
    glat, glon = g["lat"].to_numpy(), g["lon"].to_numpy()
    gid, gname = g["stop_id"].to_numpy(), g["stop_name"].to_numpy()
    dlat = config.MATCH_RADIUS_M / 111_320.0

    rows = []
    for r in opencity.itertuples(index=False):
        base = {"oc_key": r.oc_key, "oc_name": r.name, "oc_layer": r.layer, "oc_lat": r.lat, "oc_lon": r.lon}
        if r.layer == "depot":
            rows.append({**base, "status": "depot (not matched)", "gtfs_stop_id": None,
                         "gtfs_name": None, "distance_m": None, "name_similarity": None})
            continue
        if r.lat is None or pd.isna(r.lat):
            rows.append({**base, "status": "invalid coordinates", "gtfs_stop_id": None,
                         "gtfs_name": None, "distance_m": None, "name_similarity": None})
            continue
        lo = np.searchsorted(glat, r.lat - dlat)
        hi = np.searchsorted(glat, r.lat + dlat, side="right")
        best = None
        if hi > lo:
            d = haversine_km_vec(r.lat, r.lon, glat[lo:hi], glon[lo:hi]) * 1000
            idx = np.nonzero(d <= config.MATCH_RADIUS_M)[0]
            cands = []
            for k in idx:
                sim = name_similarity(r.name, gname[lo + k])
                cands.append((sim, -d[k], lo + k, d[k]))
            if cands:
                named = [c for c in cands if c[0] >= config.MATCH_NAME_SIMILARITY]
                if named:
                    sim, _, j, dist = max(named)
                    best = ("matched", j, dist, sim)
                else:
                    sim, _, j, dist = max(cands, key=lambda c: c[1])  # nearest
                    if dist <= config.COORD_ONLY_RADIUS_M:
                        best = ("location_only", j, dist, sim)
                    else:
                        best = ("unmatched", j, dist, sim)
        if best is None:
            rows.append({**base, "status": "unmatched", "gtfs_stop_id": None, "gtfs_name": None,
                         "distance_m": None, "name_similarity": None})
        else:
            status, j, dist, sim = best
            rows.append({**base, "status": status, "gtfs_stop_id": gid[j], "gtfs_name": gname[j],
                         "distance_m": round(float(dist), 1), "name_similarity": round(float(sim), 3)})
    out = pd.DataFrame(rows)
    stop_rows = out["oc_layer"] == "stop"
    out["oc_duplicate_name"] = False
    out.loc[stop_rows, "oc_duplicate_name"] = opencity.loc[opencity["layer"] == "stop", "name"] \
        .str.upper().duplicated(keep=False).values
    out["oc_duplicate_coords"] = opencity.duplicated(["lat", "lon"], keep=False).values
    return out
