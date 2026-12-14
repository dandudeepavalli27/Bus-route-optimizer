"""Reproducible experiment: BFS vs Dijkstra on real stop pairs + showcase queries.

Usage:  python -m scripts.run_benchmarks
Writes reports/benchmark_pairs.csv, reports/showcase_queries.csv, reports/benchmark_summary.json
"""
import json
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from src import config  # noqa: E402
from src.pipeline import load_processed  # noqa: E402
from src.route_planner import ALGO_SHORT, Network  # noqa: E402

SHOWCASE = [  # (source group name, destination group name, walking transfers)
    ("Hutatma Chowk", "Mumbai Central Depot", False),
    ("Electric House Or Colaba Depot", "Borivali Station East", False),
    ("Electric House Or Colaba Depot", "Vashi Bus Stn.", True),
    ("Borivali Station East", "Thane Station Satis (West)", True),
]


def main(n_pairs=200, seed=42):
    net = Network(load_processed())
    rng = random.Random(seed)
    nodes = [s for s in net.graph.nodes if net.graph.adj.get(s)]
    rows, attempts = [], 0
    while len(rows) < n_pairs:
        attempts += 1
        s, t = rng.sample(nodes, 2)
        b = net.plan([s], [t], "bfs")
        if b.status != "ok":
            continue
        d = net.plan([s], [t], "dijkstra_dist")
        tr = net.plan([s], [t], "transfer")
        rows.append({"source": s, "target": t,
                     **{f"bfs_{k}": b.metrics[k] for k in ("n_edges", "distance_km", "visited_nodes", "edges_explored", "time_ms", "boardings")},
                     **{f"dij_{k}": d.metrics[k] for k in ("n_edges", "distance_km", "visited_nodes", "edges_explored", "time_ms", "boardings")},
                     "transfer_boardings": tr.metrics["boardings"], "transfer_time_ms": tr.metrics["time_ms"]})
    df = pd.DataFrame(rows)
    df.to_csv(config.REPORTS_DIR / "benchmark_pairs.csv", index=False)

    show = []
    for a, b, walk in SHOWCASE:
        ga = net.groups[net.groups.name == a]
        gb = net.groups[net.groups.name == b]
        if ga.empty or gb.empty:
            continue
        for algo in ALGO_SHORT:
            p = net.plan(list(ga.iloc[0].stop_ids), list(gb.iloc[0].stop_ids), algo, walk=walk)
            m = p.metrics
            show.append({"source": a, "destination": b, "walking_transfers": walk, "algorithm": ALGO_SHORT[algo],
                         "status": p.status, "edges": m["n_edges"],
                         "distance_km": None if m["distance_km"] is None else round(m["distance_km"], 3),
                         "sched_time_min": None if m["sched_time_min"] is None else round(m["sched_time_min"], 1),
                         "boardings": m["boardings"], "visited_nodes": m["visited_nodes"],
                         "edges_explored": m["edges_explored"], "time_ms": round(m["time_ms"], 3),
                         "legs": " | ".join(f"{', '.join(dict.fromkeys(net.route_label(r) for r in lg.route_ids[:2]))}: "
                                            f"{net.name(lg.start)} -> {net.name(lg.end)}" for lg in p.legs)})
    pd.DataFrame(show).to_csv(config.REPORTS_DIR / "showcase_queries.csv", index=False)

    longer = (df.bfs_distance_km > df.dij_distance_km + 1e-9)
    summary = {
        "pairs": len(df), "attempts": attempts, "seed": seed,
        "reachable_share_of_random_pairs": round(len(df) / attempts, 3),
        "bfs_path_longer_km_share": round(float(longer.mean()), 3),
        "mean_extra_km_bfs": round(float((df.bfs_distance_km - df.dij_distance_km).mean()), 3),
        "max_extra_km_bfs": round(float((df.bfs_distance_km - df.dij_distance_km).max()), 3),
        "mean_extra_edges_dijkstra": round(float((df.dij_n_edges - df.bfs_n_edges).mean()), 2),
        "mean_bfs_edges": round(float(df.bfs_n_edges.mean()), 2),
        "mean_dij_km": round(float(df.dij_distance_km.mean()), 2),
        "median_bfs_ms": round(statistics.median(df.bfs_time_ms), 3),
        "median_dij_ms": round(statistics.median(df.dij_time_ms), 3),
        "median_transfer_ms": round(statistics.median(df.transfer_time_ms), 3),
        "mean_bfs_visited": round(float(df.bfs_visited_nodes.mean()), 1),
        "mean_dij_visited": round(float(df.dij_visited_nodes.mean()), 1),
        "mean_boardings_bfs_path": round(float(df.bfs_boardings.mean()), 2),
        "mean_boardings_dij_path": round(float(df.dij_boardings.mean()), 2),
        "mean_boardings_transfer_aware": round(float(df.transfer_boardings.mean()), 2),
        "dijkstra_never_longer_than_bfs": bool((df.dij_distance_km <= df.bfs_distance_km + 1e-9).all()),
        "bfs_never_more_edges": bool((df.bfs_n_edges <= df.dij_n_edges).all()),
        "transfer_never_more_boardings": bool((df.transfer_boardings <= df[["bfs_boardings", "dij_boardings"]].min(axis=1)).all()),
    }
    (config.REPORTS_DIR / "benchmark_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    print(pd.DataFrame(show).drop(columns=["legs"]).to_string())


if __name__ == "__main__":
    main()
