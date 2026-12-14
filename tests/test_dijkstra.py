import math
import random

import networkx as nx
import pytest

from src.bfs import bfs
from src.dijkstra import dijkstra

W = {  # A->B->C->D is 3 edges / 3.0 ; A->D direct is 1 edge / 10.0
    "A": [("B", 1.0), ("D", 10.0)], "B": [("C", 1.0)], "C": [("D", 1.0)], "D": [], "Z": [],
}


def test_minimum_weight_path():
    r = dijkstra(W, "A", "D")
    assert r.found and r.path == ["A", "B", "C", "D"] and math.isclose(r.cost, 3.0)


def test_bfs_and_dijkstra_objectives_differ():
    unweighted = {u: [v for v, _ in vs] for u, vs in W.items()}
    assert bfs(unweighted, "A", "D").path == ["A", "D"]          # fewest edges
    assert dijkstra(W, "A", "D").path == ["A", "B", "C", "D"]    # least weight


def test_unreachable():
    r = dijkstra(W, "A", "Z")
    assert not r.found and r.path == [] and r.cost is None


def test_same_source_destination():
    r = dijkstra(W, "B", "B")
    assert r.found and r.path == ["B"] and r.cost == 0


def test_invalid_stop():
    assert "Unknown" in dijkstra(W, "A", "missing").message


def test_negative_weight_rejected():
    with pytest.raises(ValueError):
        dijkstra({"A": [("B", -1.0)], "B": []}, "A", "B")


def test_zero_weights_allowed():
    r = dijkstra({"A": [("B", 0.0)], "B": [("C", 0.0)], "C": []}, "A", "C")
    assert r.found and r.cost == 0.0


def test_parallel_duplicate_edges_use_cheapest():
    r = dijkstra({"A": [("B", 5.0), ("B", 2.0)], "B": []}, "A", "B")
    assert math.isclose(r.cost, 2.0)


def test_equal_weights_give_bfs_edge_count():
    rng = random.Random(3)
    for _ in range(25):
        G = nx.gnp_random_graph(30, 0.1, seed=rng.randint(0, 10**6), directed=True)
        adj = {u: sorted(G.successors(u)) for u in G}
        wadj = {u: [(v, 1.0) for v in vs] for u, vs in adj.items()}
        s, t = rng.sample(list(G), 2)
        a, b = bfs(adj, s, t), dijkstra(wadj, s, t)
        assert a.found == b.found
        if a.found:
            assert a.cost == len(b.path) - 1 == b.cost


def test_recorded_relaxations_and_settle_order():
    r = dijkstra(W, "A", "D", record=True)
    assert r.steps[0]["type"] == "init" and r.steps[-1]["type"] == "found"
    first = r.steps[1]
    assert first["current"] == "A"
    updated = {v: new for v, w, old, new, act in first["relaxations"] if act == "updated"}
    assert updated == {"B": 1.0, "D": 10.0}
    settled = [s["dist"] for s in r.steps[1:]]
    assert settled == sorted(settled)  # nodes are settled in non-decreasing distance


def test_matches_networkx_on_random_weighted_graphs():
    rng = random.Random(11)
    for _ in range(40):
        G = nx.gnp_random_graph(rng.randint(5, 50), 0.15, seed=rng.randint(0, 10**6), directed=True)
        for u, v in G.edges:
            G[u][v]["weight"] = rng.uniform(0, 5)
        adj = {u: [(v, G[u][v]["weight"]) for v in G.successors(u)] for u in G}
        s, t = rng.sample(list(G), 2)
        r = dijkstra(adj, s, t)
        if nx.has_path(G, s, t):
            assert r.found and math.isclose(r.cost, nx.dijkstra_path_length(G, s, t), rel_tol=1e-9)
        else:
            assert not r.found
