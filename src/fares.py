"""Fare estimation for planned journeys.

The GTFS feed contains no fare files (fare_attributes.txt / fare_rules.txt), so
fares come from published fare tables stored in data/fares.json, each with a
status:

* official     full slab table published by the operator (BEST, w.e.f. 9 May 2025)
* indicative   interpolated between a few published anchor fares (TMT AC, NMMT AC)
* unavailable  no reliable table found; optionally estimated with BEST's slabs
               as a clearly labelled *proxy*

Each bus leg is a separate ticket (no integrated ticketing is assumed). Fare
distance is the leg's distance along consecutive stops (straight-line hops,
because the feed has no shapes.txt), optionally multiplied by a road factor.
All results are ESTIMATES, never tickets.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from . import config

FARES_PATH = config.DATA_DIR / "fares.json"
CLASS_LABEL = {"ac": "AC", "non_ac": "Non-AC"}
STATUS_LABEL = {"official": "Official table", "indicative": "Indicative (interpolated)",
                "proxy": "Proxy (BEST slabs)", "unavailable": "Not available", "walk": "Walk"}


@lru_cache(maxsize=4)
def load_fares(path: str = str(FARES_PATH)) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def bus_class(operator: str, route_short_name: str) -> str:
    """Infer AC / non-AC from the route number as published in routes.txt.

    BEST numbers its AC services with an 'A-' prefix (e.g. A-44); other
    operators append 'AC' (e.g. NMMT '106 AC', TMT '1AC').
    """
    name = str(route_short_name or "").upper().strip()
    if operator == "BEST" and name.startswith("A-"):
        return "ac"
    if re.search(r"(^|[^A-Z])AC($|[^A-Z])|\dAC\b|AC$", name):
        return "ac"
    return "non_ac"


def slab_fare(table: dict, km: float) -> float:
    """Fare from a slab table: first slab whose max_km >= km, then fixed steps."""
    km = max(km, 0.0)
    slabs = table["slabs"]
    for max_km, fare in slabs:
        if km <= max_km + 1e-9:
            return float(fare)
    last_km, last_fare = slabs[-1]
    step = table.get("extra_step_km", 5)
    steps = math.ceil((km - last_km) / step - 1e-9)
    return float(last_fare + steps * table.get("extra_per_step", 0))


def anchor_fare(table: dict, km: float) -> float:
    """Piecewise-linear interpolation between published anchors, rounded to Rs 1.

    Below the first anchor the minimum fare applies; above the last anchor the
    last (maximum) fare applies.
    """
    pts = sorted(table["anchors"])
    if km <= pts[0][0]:
        return float(pts[0][1])
    for (k0, f0), (k1, f1) in zip(pts, pts[1:]):
        if km <= k1:
            return float(round(f0 + (f1 - f0) * (km - k0) / (k1 - k0)))
    return float(pts[-1][1])


@dataclass
class LegFare:
    operator: str
    route_label: str
    bus_class: str
    km: float
    fare: float | None
    status: str
    note: str = ""


@dataclass
class JourneyFare:
    legs: list = field(default_factory=list)
    total: float | None = 0.0
    complete: bool = True            # every bus leg has a fare
    worst_status: str = "official"
    notes: list = field(default_factory=list)


_RANK = {"official": 0, "indicative": 1, "proxy": 2, "unavailable": 3}


def fare_for(operator: str, cls: str, km: float, passenger: str = "adult",
             use_proxy: bool = True, fares: dict | None = None) -> tuple[float | None, str, str]:
    """Return (fare, status, note) for one ride."""
    fares = fares or load_fares()
    op = fares["operators"].get(operator, {})
    table = op.get("classes", {}).get(cls, {"status": "unavailable"})
    status = table.get("status", "unavailable")
    note = table.get("note", "")
    if status == "official":
        fare = slab_fare(table, km)
    elif status == "indicative":
        fare = anchor_fare(table, km)
    elif use_proxy:
        best = fares["operators"]["BEST"]["classes"][cls]
        fare, status = slab_fare(best, km), "proxy"
        note = (note + " " if note else "") + f"Estimated with BEST {CLASS_LABEL[cls]} slabs as a proxy."
    else:
        return None, "unavailable", note or "No published fare table for this operator/class."
    if passenger == "child":
        if "child_factor" in op:
            fare *= op["child_factor"]
        else:
            note = (note + " " if note else "") + "Child concession not modelled for this operator (adult fare shown)."
    return round(fare, 2), status, note.strip()


def journey_fare(net, plan, passenger: str = "adult", class_mode: str = "auto",
                 road_factor: float = 1.0, use_proxy: bool = True) -> JourneyFare:
    """Fare for every bus leg of a plan; walking legs are free."""
    jf = JourneyFare()
    if plan is None or not plan.legs:
        jf.total = None
        jf.complete = False
        return jf
    for lg in plan.legs:
        km = (lg.dist_km or 0.0) * road_factor
        if lg.kind == "walk":
            jf.legs.append(LegFare("WALK", "Walk", "-", km, 0.0, "walk"))
            continue
        rid = lg.route_ids[0]
        info = net.route_info.get(rid)
        op = getattr(info, "agency_id", rid.split("_")[0])
        short = getattr(info, "route_short_name", rid)
        cls = bus_class(op, short) if class_mode == "auto" else class_mode
        fare, status, note = fare_for(op, cls, km, passenger, use_proxy)
        jf.legs.append(LegFare(op, net.route_label(rid), cls, km, fare, status, note))
        if fare is None:
            jf.complete = False
        if _RANK.get(status, 0) > _RANK.get(jf.worst_status, 0):
            jf.worst_status = status
    jf.total = round(sum(l.fare for l in jf.legs if l.fare is not None), 2) if jf.complete else None
    return jf
