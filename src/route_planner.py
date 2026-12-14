"""High-level route planning on top of the manual BFS / Dijkstra implementations.

Handles stop-group selection (multi-source / multi-target search), edge cases,
metrics and the conversion of a stop path into human-readable bus legs.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import pandas as pd

from . import config
from .bfs import bfs
from .dijkstra import dijkstra
from .graph_builder import TransitGraph
from .result import SearchResult

ALGORITHMS = {
    "bfs": "BFS — fewest edges (unweighted)",
    "dijkstra_dist": "Dijkstra — shortest distance (km)",
    "dijkstra_time": "Dijkstra — shortest scheduled time (min)",
    "transfer": "Transfer-aware Dijkstra — fewest bus boardings",
}
ALGO_SHORT = {"bfs": "BFS", "dijkstra_dist": "Dijkstra (km)",
              "dijkstra_time": "Dijkstra (time)", "transfer": "Fewest boardings"}


@dataclass
class Leg:
    kind: str           # "bus" or "walk"
    route_ids: list     # all routes that can ride the whole leg
    start: str
    end: str
    stops: list
    dist_km: float | None
    time_min: float | None


@dataclass
class PlanResult:
    algorithm: str
    status: str          # ok | same | no_path | invalid
    message: str
    path: list = field(default_factory=list)
    legs: list = field(default_factory=list)
    metrics: dict = field(default_factory=dict)
    search: SearchResult | None = None
    sources: list = field(default_factory=list)
    targets: list = field(default_factory=list)


class Network:
    """Everything the UI needs: data tables, graphs, stop groups and helpers."""

    def __init__(self, data: dict):
        self.data = data
        self.stops: pd.DataFrame = data["stops"]
        self.routes: pd.DataFrame = data["routes"]
        self.graph = TransitGraph.from_frames(self.stops, data["edges"])
        self._graphs: dict = {(False, 0, True): self.graph}
        self.route_info = {r.route_id: r for r in self.routes.itertuples(index=False)}
        self.stop_index = self.stops.set_index("stop_id")
        self.groups = self._build_group_table()
        self.component = self._weak_components(self.graph)

    # ------------------------------------------------------------- groups
    def _build_group_table(self) -> pd.DataFrame:
        s = self.stops[self.stops["served"]].copy()
        agg = s.groupby("group_id").agg(
            name=("stop_name", "first"), stop_ids=("stop_id", list),
            operators=("operator", lambda x: "/".join(sorted(set(x)))),
            lat=("lat", "mean"), lon=("lon", "mean"),
            n_trips=("n_trips", "sum"), n_stops=("stop_id", "size"),
            routes=("route_names", lambda x: ", ".join(sorted({r for v in x for r in v.split(", ") if r}))),
        ).reset_index()
        agg["routes_short"] = agg["routes"].str.split(", ").str[:6].str.join(", ")
        dup = agg["name"].str.lower().duplicated(keep=False)
        agg["label"] = agg["name"] + "  ·  " + agg["operators"]
        agg.loc[dup, "label"] = agg.loc[dup, "label"] + "  ·  routes " + agg.loc[dup, "routes_short"]
        still = agg["label"].duplicated(keep=False)
        agg.loc[still, "label"] = agg.loc[still, "label"] + "  ·  (" + \
            agg.loc[still, "lat"].round(4).astype(str) + ", " + agg.loc[still, "lon"].round(4).astype(str) + ")"
        agg.loc[agg["n_stops"] > 1, "label"] += "  [" + agg["n_stops"].astype(str) + " bays]"
        return agg.sort_values(["n_trips"], ascending=False).reset_index(drop=True)

    def group_stops(self, group_id: str) -> list[str]:
        row = self.groups[self.groups["group_id"] == group_id]
        return list(row.iloc[0]["stop_ids"]) if len(row) else []

    def find_groups(self, text: str, limit: int = 10) -> pd.DataFrame:
        m = self.groups["name"].str.contains(text, case=False, regex=False)
        return self.groups[m].head(limit)

    # -------------------------------------------------------------- graph
    def get_graph(self, walk: bool = False, radius_m: int = config.WALK_DEFAULT_RADIUS_M,
                  cross_operator_only: bool = True) -> TransitGraph:
        key = (bool(walk), int(radius_m) if walk else 0, bool(cross_operator_only) if walk else True)
        if key not in self._graphs:
            g, n = self.graph.with_walking_edges(radius_m, cross_operator_only)
            g.walk_edges_added = n
            self._graphs[key] = g
        return self._graphs[key]

    @staticmethod
    def _weak_components(g: TransitGraph) -> dict:
        """Weakly connected components via BFS on the undirected view (manual)."""
        und: dict = {u: set() for u in g.nodes}
        for (u, v) in g.meta:
            und[u].add(v)
            und[v].add(u)
        comp, cid = {}, 0
        for s in g.nodes:
            if s in comp:
                continue
            q = deque([s])
            comp[s] = cid
            while q:
                u = q.popleft()
                for v in und[u]:
                    if v not in comp:
                        comp[v] = cid
                        q.append(v)
            cid += 1
        return comp

    # -------------------------------------------------------------- labels
    def name(self, node) -> str:
        if isinstance(node, tuple):
            node = node[0]
        n = self.graph.nodes.get(node)
        return n["name"] if n else str(node)

    def route_label(self, route_id: str) -> str:
        if route_id == "WALK":
            return "Walk"
        r = self.route_info.get(route_id)
        if r is None:
            return route_id
        return f"{r.agency_id} {r.route_short_name}"

    def route_long(self, route_id: str) -> str:
        r = self.route_info.get(route_id)
        return r.route_long_name if r is not None else ""

    # ---------------------------------------------------------------- plan
    def plan(self, sources: list[str], targets: list[str], algorithm: str = "bfs",
             walk: bool = False, radius_m: int = config.WALK_DEFAULT_RADIUS_M,
             cross_operator_only: bool = True, record: bool = False,
             max_record_steps: int = 5000) -> PlanResult:
        sources = [s for s in dict.fromkeys(sources or [])]
        targets = [t for t in dict.fromkeys(targets or [])]
        res = PlanResult(algorithm=algorithm, status="invalid", message="", sources=sources, targets=targets)
        if algorithm not in ALGORITHMS:
            res.message = f"Unknown algorithm '{algorithm}'."
            return res
        if not sources or not targets:
            res.message = "Please select both a source and a destination stop."
            return res
        bad = [x for x in sources + targets if x not in self.graph.nodes]
        if bad:
            res.message = f"Invalid stop id(s): {', '.join(bad[:5])}."
            return res
        g = self.get_graph(walk, radius_m, cross_operator_only)
        if not hasattr(g, "_incoming"):
            g._incoming = {v for (_, v) in g.meta}
        has_incoming = g._incoming
        if not set(sources) & set(targets) and not any(t in has_incoming for t in targets):
            res.status = "no_path"
            res.message = ("The destination stop is never reached by any trip in the GTFS data "
                           "(no incoming connection), so no route can end there.")
            return res
        no_edges_src = [x for x in sources if not g.adj.get(x)]
        if len(no_edges_src) == len(sources) and not set(sources) & set(targets):
            res.status = "no_path"
            res.message = ("The source stop has no outgoing trip connection in the GTFS data "
                           "(it is never followed by another stop on any trip), so no route can start there.")
            return res

        label = self.name
        if algorithm == "bfs":
            sr = bfs(g.adj, sources, set(targets), record=record, max_record_steps=max_record_steps, label=label)
        elif algorithm in ("dijkstra_dist", "dijkstra_time"):
            metric = "dist_km" if algorithm == "dijkstra_dist" else "time_min"
            unit = " km" if metric == "dist_km" else " min"
            sr = dijkstra(g.weighted_adj(metric), sources, set(targets), record=record,
                          max_record_steps=max_record_steps, label=label, unit=unit)
        else:
            sr = dijkstra(g.transfer_expanded_adj(), sources, set(targets), record=record,
                          max_record_steps=max_record_steps, label=label)
        res.search = sr

        if not sr.found:
            res.status = "no_path" if "Unknown" not in sr.message else "invalid"
            res.message = sr.message + self._disconnect_hint(sources, targets, walk)
            res.metrics = self._metrics(g, [], sr, algorithm)
            return res

        if algorithm == "transfer":
            path, legs = self._expanded_to_legs(g, sr.path)
        else:
            path = sr.path
            legs = self.path_to_legs(g, path)
        res.path, res.legs = path, legs
        res.status = "same" if len(path) == 1 else "ok"
        res.message = sr.message if algorithm != "transfer" else (
            "Source and destination are the same stop." if len(path) == 1 else
            f"Route found with {sum(1 for lg in legs if lg.kind == 'bus')} bus boarding(s).")
        res.metrics = self._metrics(g, path, sr, algorithm, legs)
        return res

    def _disconnect_hint(self, sources, targets, walk) -> str:
        cs = {self.component.get(s) for s in sources}
        ct = {self.component.get(t) for t in targets}
        if cs & ct:
            return (" The two stops are in the same network component, but the directed trip "
                    "sequences do not lead from the source to the destination.")
        ops_s = {self.graph.nodes[s]["operator"] for s in sources}
        ops_t = {self.graph.nodes[t]["operator"] for t in targets}
        hint = " The stops belong to different, unconnected parts of the bus network."
        if ops_s != ops_t and not walk:
            hint += (f" Source is served by {'/'.join(sorted(ops_s))}, destination by "
                     f"{'/'.join(sorted(ops_t))}. These operators share no stop IDs, so switch on "
                     "'walking transfers' to allow explicit, labelled walking interchanges.")
        return hint

    def _metrics(self, g, path, sr, algorithm, legs=None) -> dict:
        m = {
            "algorithm": ALGO_SHORT[algorithm],
            "path_found": bool(path),
            "n_stops": len(path) if path else None,
            "n_edges": len(path) - 1 if path else None,
            "distance_km": g.path_distance_km(path) if path else None,
            "sched_time_min": g.path_time_min(path) if path else None,
            "visited_nodes": sr.visited_count,
            "discovered_nodes": sr.discovered_count,
            "edges_explored": sr.edges_explored,
            "queue_peak": sr.queue_peak,
            "time_ms": sr.time_ms,
            "boardings": None, "walk_edges": None,
        }
        if path and legs is not None:
            m["boardings"] = sum(1 for lg in legs if lg.kind == "bus")
            m["walk_edges"] = sum(1 for a, b in zip(path, path[1:]) if g.meta[(a, b)]["kind"] == "walk")
        return m

    # ---------------------------------------------------------------- legs
    def path_to_legs(self, g: TransitGraph, path: list[str]) -> list[Leg]:
        """Describe a stop path as the minimum number of single-route legs.

        Greedy "ride as far as possible": at each position choose the route
        that covers the longest run of consecutive path edges. For covering a
        fixed sequence with contiguous runs this greedy choice is optimal.
        It describes THIS path; it does not search for a different path with
        fewer transfers (that is what the transfer-aware algorithm does).
        """
        legs: list[Leg] = []
        i, n = 0, len(path) - 1
        while i < n:
            m0 = g.meta[(path[i], path[i + 1])]
            if m0["kind"] == "walk":
                legs.append(self._leg(g, "walk", ["WALK"], path[i:i + 2]))
                i += 1
                continue
            best_j, best_routes = i, set(m0["routes"])
            current = set(m0["routes"])
            j = i
            while j + 1 < n:
                nm = g.meta[(path[j + 1], path[j + 2])]
                if nm["kind"] == "walk":
                    break
                inter = current & set(nm["routes"])
                if not inter:
                    break
                current = inter
                j += 1
                best_j, best_routes = j, current
            legs.append(self._leg(g, "bus", sorted(best_routes), path[i:best_j + 2]))
            i = best_j + 1
        return legs

    def _leg(self, g, kind, routes, stops) -> Leg:
        return Leg(kind=kind, route_ids=routes, start=stops[0], end=stops[-1], stops=list(stops),
                   dist_km=g.path_distance_km(stops), time_min=g.path_time_min(stops))

    def _expanded_to_legs(self, g, xpath):
        """Convert a path in the route-expanded graph back to stops + legs."""
        stops, legs = [], []
        cur_route, seg = None, []

        def push(s):
            if not stops or stops[-1] != s:
                stops.append(s)

        for node in xpath:
            if isinstance(node, tuple):          # riding state (stop, route)
                s, r = node
                if cur_route is None:
                    cur_route, seg = r, [s]
                elif seg[-1] != s:
                    seg.append(s)
                push(s)
            else:                                # plain stop
                if cur_route is not None:        # alighting ends a bus leg
                    if len(seg) > 1:
                        legs.append(self._leg(g, "bus", [cur_route], seg))
                    cur_route, seg = None, []
                elif stops and stops[-1] != node:  # plain -> plain = walk edge
                    legs.append(self._leg(g, "walk", ["WALK"], [stops[-1], node]))
                push(node)
        # add alternative routes that also cover each leg
        for lg in legs:
            if lg.kind == "bus":
                common = None
                for a, b in zip(lg.stops, lg.stops[1:]):
                    rs = set(g.meta[(a, b)]["routes"])
                    common = rs if common is None else common & rs
                lg.route_ids = [lg.route_ids[0]] + sorted((common or set()) - {lg.route_ids[0]})
        return stops, legs
