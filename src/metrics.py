"""Statistics computed from the processed data (never hard-coded)."""
from __future__ import annotations

from collections import Counter

import pandas as pd


def dashboard_stats(net) -> dict:
    d = net.data
    stops, routes, trips = d["stops"], d["routes"], d["trips"]
    g = net.graph
    comp_sizes = Counter(net.component.values())
    out_deg = {u: len(v) for u, v in g.adj.items()}
    in_deg = Counter(v for (_, v) in g.meta)
    return {
        "valid_stops": int(stops["coord_valid"].sum()) if stops is not None else None,
        "served_stops": int(stops["served"].sum()) if stops is not None else None,
        "total_stops": int(len(stops)) if stops is not None else None,
        "routes": int(routes["route_id"].nunique()) if routes is not None else None,
        "trips": int(trips["trip_id"].nunique()) if trips is not None else None,
        "agencies": int(d["agency"]["agency_id"].nunique()) if d.get("agency") is not None else None,
        "nodes": g.n_nodes,
        "edges": g.n_edges,
        "isolated_nodes": sum(1 for n in g.nodes if not out_deg.get(n) and not in_deg.get(n)),
        "components": len(comp_sizes),
        "largest_component": max(comp_sizes.values()) if comp_sizes else 0,
        "avg_out_degree": (sum(out_deg.values()) / len(g.nodes)) if g.nodes else None,
        "stop_groups": int(len(net.groups)),
        "stop_times_rows": d["meta"]["graph_stats"].get("stop_times_rows"),
        "comp_sizes": comp_sizes,
        "out_deg": out_deg,
        "in_deg": in_deg,
    }


def operator_table(net) -> pd.DataFrame:
    d = net.data
    s = d["stops"].groupby("operator").agg(stops=("stop_id", "size"), served=("served", "sum"))
    r = d["routes"].groupby("agency_id").size().rename("routes")
    t = d["trips"].merge(d["routes"][["route_id", "agency_id"]], on="route_id").groupby("agency_id").size().rename("trips")
    e = d["edges"].groupby("operator").size().rename("edges")
    out = s.join(r).join(t).join(e).fillna(0).astype(int)
    if d.get("agency") is not None:
        out = out.join(d["agency"].set_index("agency_id")["agency_name"])
    return out.reset_index().rename(columns={"index": "operator"})


def hub_stops(net, top=15) -> pd.DataFrame:
    s = net.stops[net.stops["served"]]
    return s.sort_values("n_routes", ascending=False).head(top)[
        ["stop_name", "operator", "n_routes", "n_trips", "stop_id"]]


def explain_difference(metrics: dict) -> list[str]:
    """Plain-language explanation generated from the ACTUAL numbers of a comparison."""
    b, d = metrics.get("bfs"), metrics.get("dijkstra_dist")
    out = []
    if not b or not d or not b["path_found"] or not d["path_found"]:
        out.append("At least one algorithm found no path, so the routes cannot be compared. "
                   "Both algorithms agree on reachability: if one finds no path, neither can.")
        return out
    if b["n_edges"] < d["n_edges"]:
        out.append(f"BFS uses {b['n_edges']} edges, {d['n_edges'] - b['n_edges']} fewer than Dijkstra "
                   f"({d['n_edges']}). BFS treats every hop as cost 1, so it prefers routes with fewer, "
                   "possibly longer, hops.")
    elif b["n_edges"] == d["n_edges"]:
        out.append(f"Both paths have {b['n_edges']} edges.")
    if b["distance_km"] is not None and d["distance_km"] is not None:
        diff = b["distance_km"] - d["distance_km"]
        if diff > 1e-9:
            out.append(f"Dijkstra's path is {diff:.2f} km shorter ({d['distance_km']:.2f} km vs "
                       f"{b['distance_km']:.2f} km) because it minimises total edge weight (distance).")
        else:
            out.append("Both paths have the same total distance, so here the fewest-edge path is also "
                       "a minimum-distance path.")
    if b["visited_nodes"] != d["visited_nodes"]:
        more = "BFS" if b["visited_nodes"] > d["visited_nodes"] else "Dijkstra"
        out.append(f"{more} processed more nodes on this query ({b['visited_nodes']:,} vs "
                   f"{d['visited_nodes']:,}). This depends on the graph and the query; neither algorithm "
                   "always visits fewer nodes.")
    out.append(f"Measured run times: BFS {b['time_ms']:.2f} ms, Dijkstra {d['time_ms']:.2f} ms. Dijkstra "
               "pays an extra log V factor for heap operations, but timings vary with machine load.")
    fares = {k: v.get("fare") for k, v in metrics.items() if v.get("fare") is not None}
    if len(fares) > 1:
        cheapest = min(fares, key=fares.get)
        names = {"bfs": "BFS", "dijkstra_dist": "Dijkstra (km)", "dijkstra_time": "Dijkstra (time)",
                 "transfer": "fewest-boardings"}
        out.append(f"Estimated fares range from ₹{min(fares.values()):g} to ₹{max(fares.values()):g}. The "
                   f"{names.get(cheapest, cheapest)} route is cheapest because every boarding buys a new ticket.")
    t = metrics.get("transfer")
    if t and t["path_found"]:
        out.append(f"The transfer-aware search needs {t['boardings']} boarding(s) "
                   f"({max(t['boardings'] - 1, 0)} transfer(s)), compared with {b['boardings']} for the BFS "
                   f"path and {d['boardings']} for the Dijkstra path when those paths are split into "
                   "single-route legs.")
    return out
