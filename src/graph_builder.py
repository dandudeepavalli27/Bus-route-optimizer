"""Graph construction from validated GTFS data.

Construction policy (documented in the About page and the report)
-----------------------------------------------------------------
1. Nodes are GTFS stops (one node per unique ``stop_id``).
2. A *directed* edge u -> v exists only if at least one GTFS trip visits stop u
   and then stop v consecutively (ordered by ``stop_sequence``). Buses run in a
   direction, so v -> u is added only if some trip actually runs that way.
3. Repeated observations of the same (u, v) pair across trips/routes are merged
   into ONE edge. Metadata keeps: the set of route_ids, the number of trips,
   the Haversine distance between the two stops and the median scheduled
   travel time between them.
4. Self-loops (a trip listing the same stop twice in a row) are dropped and
   counted. Stops are never connected merely because they are close.
5. Optional walking-transfer edges are a separate, explicitly labelled edge
   type (kind = "walk") that the user must switch on.

Weights: BFS ignores weights. Dijkstra uses either straight-line distance (km)
between consecutive stops or the median scheduled time (minutes). Both are
non-negative by construction (negative timetable differences are clipped to 0
and reported).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import config
from .geo import haversine_km, haversine_km_vec


def gtfs_time_to_seconds(series: pd.Series) -> pd.Series:
    """Convert GTFS HH:MM:SS (hours may exceed 24) to seconds; NaN if invalid."""
    parts = series.astype(str).str.strip().str.split(":", expand=True)
    if parts.shape[1] < 3:
        return pd.Series(np.nan, index=series.index)
    h = pd.to_numeric(parts[0], errors="coerce")
    m = pd.to_numeric(parts[1], errors="coerce")
    s = pd.to_numeric(parts[2], errors="coerce")
    return h * 3600 + m * 60 + s


def build_edges(stop_times: pd.DataFrame, trips: pd.DataFrame, stops: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Derive merged directed edges from consecutive stops of each trip.

    Returns (edges, stats). ``stops`` must contain stop_id, lat, lon, coord_valid.
    """
    stats: dict = {}
    st = stop_times[["trip_id", "stop_id", "stop_sequence"] + (
        ["arrival_time"] if "arrival_time" in stop_times.columns else [])].copy()
    st["seq"] = pd.to_numeric(st["stop_sequence"], errors="coerce")
    bad_seq = st["seq"].isna()
    stats["stop_times_rows"] = int(len(st))
    stats["stop_times_bad_sequence"] = int(bad_seq.sum())
    known_stop = st["stop_id"].isin(set(stops["stop_id"]))
    known_trip = st["trip_id"].isin(set(trips["trip_id"]))
    stats["stop_times_unknown_stop"] = int((~known_stop).sum())
    stats["stop_times_unknown_trip"] = int((~known_trip).sum())
    st = st[~bad_seq & known_stop & known_trip]
    dup = st.duplicated(["trip_id", "seq"])
    stats["stop_times_duplicate_sequence"] = int(dup.sum())
    st = st[~dup].sort_values(["trip_id", "seq"], kind="mergesort")

    if "arrival_time" in st.columns:
        st["t"] = gtfs_time_to_seconds(st["arrival_time"])
    else:
        st["t"] = np.nan

    nxt_trip = st["trip_id"].shift(-1)
    pairs = pd.DataFrame({
        "trip_id": st["trip_id"].values,
        "u": st["stop_id"].values,
        "v": st["stop_id"].shift(-1).values,
        "dt": (st["t"].shift(-1) - st["t"]).values,
    })[(st["trip_id"].values == nxt_trip.values)]
    stats["consecutive_pairs"] = int(len(pairs))
    self_loop = pairs["u"] == pairs["v"]
    stats["self_loops_dropped"] = int(self_loop.sum())
    pairs = pairs[~self_loop]
    neg = pairs["dt"] < 0
    stats["negative_time_differences_clipped"] = int(neg.sum())
    pairs.loc[neg, "dt"] = 0

    trip_route = trips.set_index("trip_id")["route_id"]
    pairs["route_id"] = pairs["trip_id"].map(trip_route)

    grouped = pairs.groupby(["u", "v"], sort=True)
    edges = grouped.agg(
        n_trips=("trip_id", "size"),
        time_min=("dt", "median"),
    ).reset_index()
    routes_per_edge = grouped["route_id"].agg(lambda s: "|".join(sorted(set(s.dropna()))))
    edges["routes"] = routes_per_edge.values
    edges["n_routes"] = edges["routes"].str.count(r"\|") + (edges["routes"].str.len() > 0)
    edges["time_min"] = edges["time_min"] / 60.0

    coords = stops.drop_duplicates("stop_id").set_index("stop_id")
    lat_u = edges["u"].map(coords["lat"])
    lon_u = edges["u"].map(coords["lon"])
    lat_v = edges["v"].map(coords["lat"])
    lon_v = edges["v"].map(coords["lon"])
    ok = edges["u"].map(coords["coord_valid"]).fillna(False).astype(bool) & \
        edges["v"].map(coords["coord_valid"]).fillna(False).astype(bool)
    edges["dist_km"] = np.where(ok, haversine_km_vec(lat_u, lon_u, lat_v, lon_v), np.nan)
    edges["kind"] = "bus"
    edges["operator"] = edges["u"].str.split("_").str[0]
    stats["unique_directed_edges"] = int(len(edges))
    stats["edges_missing_distance"] = int(edges["dist_km"].isna().sum())
    stats["edges_missing_time"] = int(edges["time_min"].isna().sum())
    stats["long_hops_over_km"] = config.LONG_HOP_KM
    stats["long_hops"] = int((edges["dist_km"] > config.LONG_HOP_KM).sum())
    stats["duplicate_observations_merged"] = int(len(pairs) - len(edges))
    return edges, stats


def route_patterns(stop_times: pd.DataFrame, trips: pd.DataFrame) -> pd.DataFrame:
    """For every route, the stop sequence of its longest trip (for map display)."""
    st = stop_times[["trip_id", "stop_id", "stop_sequence"]].copy()
    st["seq"] = pd.to_numeric(st["stop_sequence"], errors="coerce")
    st = st.dropna(subset=["seq"])
    counts = st.groupby("trip_id").size().rename("n").reset_index()
    counts = counts.merge(trips[["trip_id", "route_id"]], on="trip_id")
    best = counts.sort_values(["route_id", "n", "trip_id"], ascending=[True, False, True]) \
        .drop_duplicates("route_id")
    sub = st[st["trip_id"].isin(best["trip_id"])].sort_values(["trip_id", "seq"])
    seqs = sub.groupby("trip_id")["stop_id"].agg(list)
    best["stop_ids"] = best["trip_id"].map(lambda t: "|".join(seqs.get(t, [])))
    return best[["route_id", "trip_id", "n", "stop_ids"]].rename(
        columns={"trip_id": "sample_trip_id", "n": "n_stops"})


def build_stop_groups(stops: pd.DataFrame, radius_m: float = config.STOP_GROUP_RADIUS_M) -> pd.Series:
    """Group stops with the same normalised name that lie within ``radius_m``.

    Uses union-find over same-name pairs. Returns a Series stop_id -> group_id.
    Groups never merge stops with different names, so no new connections are
    implied — grouping is only a selection convenience (multi-source search).
    """
    s = stops[stops["coord_valid"]].copy()
    s["norm"] = s["stop_name"].fillna("").str.lower().str.replace(r"[^a-z0-9]+", " ", regex=True).str.strip()
    parent: dict[str, str] = {sid: sid for sid in stops["stop_id"]}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for _, grp in s.groupby("norm"):
        if len(grp) < 2:
            continue
        ids = grp["stop_id"].tolist()
        lat = grp["lat"].to_numpy()
        lon = grp["lon"].to_numpy()
        for i in range(len(ids)):
            d = haversine_km_vec(lat[i], lon[i], lat[i + 1:], lon[i + 1:]) * 1000
            for j in np.nonzero(d <= radius_m)[0]:
                a, b = find(ids[i]), find(ids[i + 1 + j])
                if a != b:
                    parent[b] = a
    return pd.Series({sid: find(sid) for sid in stops["stop_id"]}, name="group_id")


# ============================================================== in-memory graph
@dataclass
class TransitGraph:
    """Adjacency-list graph used by the manually implemented algorithms."""

    nodes: dict[str, dict]
    adj: dict[str, list[str]] = field(default_factory=dict)
    meta: dict[tuple[str, str], dict] = field(default_factory=dict)
    _wcache: dict = field(default_factory=dict, repr=False)

    # ----------------------------------------------------------- construction
    @classmethod
    def from_frames(cls, stops: pd.DataFrame, edges: pd.DataFrame) -> "TransitGraph":
        nodes = {}
        for r in stops.drop_duplicates("stop_id").itertuples(index=False):
            nodes[r.stop_id] = {
                "name": r.stop_name if isinstance(r.stop_name, str) else f"(unnamed stop {r.stop_id})",
                "lat": float(r.lat) if r.coord_valid else None,
                "lon": float(r.lon) if r.coord_valid else None,
                "operator": str(r.stop_id).split("_")[0],
            }
        g = cls(nodes=nodes, adj={n: [] for n in nodes})  # every stop is a node, even if unserved
        for r in edges.itertuples(index=False):
            g.add_edge(
                r.u, r.v,
                dist_km=None if pd.isna(r.dist_km) else float(r.dist_km),
                time_min=None if pd.isna(r.time_min) else float(r.time_min),
                routes=tuple(x for x in str(r.routes).split("|") if x),
                n_trips=int(r.n_trips), kind=r.kind,
            )
        g.sort_adjacency()
        return g

    def add_edge(self, u, v, dist_km=None, time_min=None, routes=(), n_trips=0, kind="bus"):
        if u not in self.nodes or v not in self.nodes:
            raise KeyError(f"Edge references unknown stop: {u} -> {v}")
        key = (u, v)
        if key in self.meta:  # merge policy: union routes, add trips, keep min weights
            m = self.meta[key]
            m["routes"] = tuple(sorted(set(m["routes"]) | set(routes)))
            m["n_trips"] += n_trips
            for k, val in (("dist_km", dist_km), ("time_min", time_min)):
                if val is not None and (m[k] is None or val < m[k]):
                    m[k] = val
            if kind == "bus":
                m["kind"] = "bus"
        else:
            self.adj.setdefault(u, []).append(v)
            self.adj.setdefault(v, [])
            self.meta[key] = {"dist_km": dist_km, "time_min": time_min,
                              "routes": tuple(routes), "n_trips": n_trips, "kind": kind}
        self._wcache.clear()

    def sort_adjacency(self):
        for u in self.adj:
            self.adj[u].sort()
        self._wcache.clear()

    # ------------------------------------------------------------------ query
    @property
    def n_nodes(self):
        return len(self.nodes)

    @property
    def n_edges(self):
        return len(self.meta)

    def neighbors(self, u):
        return self.adj.get(u, [])

    def weighted_adj(self, metric: str = "dist_km") -> dict[str, list[tuple[str, float]]]:
        """Adjacency with weights. Edges lacking the weight are *excluded* (reported)."""
        if metric in self._wcache:
            return self._wcache[metric]
        out = {}
        for u, vs in self.adj.items():
            lst = []
            for v in vs:
                w = self.meta[(u, v)][metric]
                if w is not None:
                    lst.append((v, float(w)))
            out[u] = lst
        self._wcache[metric] = out
        return out

    def path_distance_km(self, path: list[str]) -> float | None:
        total = 0.0
        for a, b in zip(path, path[1:]):
            d = self.meta.get((a, b), {}).get("dist_km")
            if d is None:
                return None
            total += d
        return total

    def path_time_min(self, path: list[str]) -> float | None:
        total = 0.0
        for a, b in zip(path, path[1:]):
            m = self.meta.get((a, b), {})
            if m.get("kind") == "walk":
                total += m["dist_km"] / 4.8 * 60  # documented walking speed 4.8 km/h
                continue
            t = m.get("time_min")
            if t is None:
                return None
            total += t
        return total

    # ------------------------------------------------------- walking edges
    def with_walking_edges(self, radius_m: float, cross_operator_only: bool = True) -> tuple["TransitGraph", int]:
        """Return a copy with explicit, bidirectional walking-transfer edges.

        A walk edge joins two stops within ``radius_m`` straight-line metres that
        are NOT already joined by a bus edge. With ``cross_operator_only`` (the
        default) walks are only added between stops of *different* operators,
        i.e. they serve purely as interchanges between city networks.
        Weight = straight-line distance; time = distance at 4.8 km/h.
        This is an assumption, clearly labelled as such in the UI.
        """
        g = TransitGraph(nodes=self.nodes,
                         adj={u: list(vs) for u, vs in self.adj.items()},
                         meta={k: dict(m) for k, m in self.meta.items()})
        pts = [(sid, n["lat"], n["lon"]) for sid, n in self.nodes.items() if n["lat"] is not None]
        ids = np.array([p[0] for p in pts])
        lat = np.array([p[1] for p in pts])
        lon = np.array([p[2] for p in pts])
        order = np.argsort(lat)
        ids, lat, lon = ids[order], lat[order], lon[order]
        dlat = radius_m / 111_320.0
        added = 0
        j0 = 0
        for i in range(len(ids)):
            while lat[j0] < lat[i] - dlat:
                j0 += 1
            j1 = np.searchsorted(lat, lat[i] + dlat, side="right")
            cand = np.arange(max(j0, i + 1), j1)
            if not len(cand):
                continue
            d = haversine_km_vec(lat[i], lon[i], lat[cand], lon[cand]) * 1000
            for j in cand[d <= radius_m]:
                a, b = ids[i], ids[j]
                if cross_operator_only and self.nodes[a]["operator"] == self.nodes[b]["operator"]:
                    continue
                dist = float(haversine_km(lat[i], lon[i], lat[j], lon[j]))
                for x, y in ((a, b), (b, a)):
                    if (x, y) not in g.meta:
                        g.add_edge(x, y, dist_km=dist, time_min=dist / 4.8 * 60,
                                   routes=("WALK",), n_trips=0, kind="walk")
                        added += 1
        g.sort_adjacency()
        return g, added

    # ------------------------------------------- route-expanded (transfer) graph
    def transfer_expanded_adj(self) -> dict:
        """Route-expanded graph for transfer-aware Dijkstra.

        Nodes: plain stops ``s`` and ride states ``(s, route_id)``.
          s -> (s, r)        board route r at s      weight = BOARDING_PENALTY
          (s, r) -> s        alight                   weight = 0
          (u, r) -> (v, r)   ride r from u to v       weight = dist_km
          u -> v (walk)      walk edge (if present)   weight = dist_km
        Minimising total weight therefore minimises the number of boardings
        first, then distance. Transfers = boardings - 1.
        """
        key = "__transfer__"
        if key in self._wcache:
            return self._wcache[key]
        adj: dict = defaultdict(list)
        serving: dict[str, set] = defaultdict(set)
        for (u, v), m in self.meta.items():
            d = m["dist_km"] if m["dist_km"] is not None else 0.0
            if m["kind"] == "walk":
                adj[u].append((v, d))
                continue
            for r in m["routes"]:
                adj[(u, r)].append(((v, r), d))
                serving[u].add(r)
                serving[v].add(r)
        for s, rs in serving.items():
            for r in sorted(rs):
                adj[s].append(((s, r), config.BOARDING_PENALTY))
                adj[(s, r)].append((s, 0.0))
        adj = dict(adj)
        self._wcache[key] = adj
        return adj
