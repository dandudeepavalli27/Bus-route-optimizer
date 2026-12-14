"""Integration tests on the real processed GTFS data (skipped if not processed yet)."""
import random

import networkx as nx
import pytest

from src import config

pytestmark = pytest.mark.skipif(not (config.PROCESSED_DIR / "edges.parquet").exists(),
                                reason="run `python -m scripts.preprocess` first")


@pytest.fixture(scope="module")
def net():
    from src.pipeline import load_processed
    from src.route_planner import Network
    return Network(load_processed())


def test_graph_sizes_match_processed_tables(net):
    assert net.graph.n_nodes == net.data["stops"]["stop_id"].nunique()
    assert net.graph.n_edges == len(net.data["edges"])


def test_all_edge_weights_non_negative(net):
    for m in net.graph.meta.values():
        assert m["dist_km"] is None or m["dist_km"] >= 0
        assert m["time_min"] is None or m["time_min"] >= 0


def test_bfs_and_dijkstra_match_networkx_on_real_graph(net):
    G = nx.DiGraph()
    for (u, v), m in net.graph.meta.items():
        G.add_edge(u, v, weight=m["dist_km"])
    rng = random.Random(2026)
    nodes = [n for n in net.graph.nodes if net.graph.adj.get(n)]
    checked = 0
    while checked < 30:
        s, t = rng.sample(nodes, 2)
        b = net.plan([s], [t], "bfs")
        d = net.plan([s], [t], "dijkstra_dist")
        if nx.has_path(G, s, t):
            assert b.metrics["n_edges"] == nx.shortest_path_length(G, s, t)
            assert d.metrics["distance_km"] == pytest.approx(nx.dijkstra_path_length(G, s, t), rel=1e-9)
            assert d.metrics["distance_km"] <= b.metrics["distance_km"] + 1e-9
            assert d.metrics["n_edges"] >= b.metrics["n_edges"]
            checked += 1
        else:
            assert b.status == d.status == "no_path"


def test_planner_edge_cases(net):
    any_stop = next(n for n in net.graph.nodes if net.graph.adj.get(n))
    assert net.plan([any_stop], [any_stop], "bfs").status == "same"
    assert net.plan(["NOT_A_STOP"], [any_stop], "bfs").status == "invalid"
    assert net.plan([], [any_stop], "dijkstra_dist").status == "invalid"
    unserved = net.stops.loc[~net.stops["served"], "stop_id"].iloc[0]
    assert net.plan([any_stop], [unserved], "bfs").status == "no_path"


def test_cross_operator_requires_walking(net):
    best = net.stops[(net.stops.operator == "BEST") & net.stops.served].stop_id.iloc[0]
    tmt = net.stops[(net.stops.operator == "TMT") & net.stops.served].stop_id.iloc[0]
    r = net.plan([best], [tmt], "bfs")
    assert r.status == "no_path" and "walking" in r.message


def test_legs_cover_path_exactly(net):
    g = net.groups
    src = g[g.name == "Hutatma Chowk"].iloc[0].stop_ids
    dst = g[g.name == "Mumbai Central Depot"].iloc[0].stop_ids
    for algo in ("bfs", "dijkstra_dist", "dijkstra_time", "transfer"):
        p = net.plan(list(src), list(dst), algo)
        assert p.status == "ok"
        joined = [p.legs[0].stops[0]]
        for lg in p.legs:
            assert lg.stops[0] == joined[-1]
            joined += lg.stops[1:]
            if lg.kind == "bus":  # every route listed really serves every edge of the leg
                for a, b in zip(lg.stops, lg.stops[1:]):
                    assert set(lg.route_ids) <= set(net.graph.meta[(a, b)]["routes"])
        assert joined == p.path
    t = net.plan(list(src), list(dst), "transfer").metrics["boardings"]
    for algo in ("bfs", "dijkstra_dist"):
        assert t <= net.plan(list(src), list(dst), algo).metrics["boardings"]
