import random

import networkx as nx
import pytest

from src.bfs import bfs

GRAPH = {  # directed, unweighted
    "A": ["B", "C"], "B": ["D"], "C": ["D", "E"], "D": ["F"], "E": ["F"], "F": [],
    "X": ["Y"], "Y": [],  # separate component
}


def test_shortest_number_of_edges():
    r = bfs(GRAPH, "A", "F")
    assert r.found and r.cost == 3 and len(r.path) == 4
    assert r.path[0] == "A" and r.path[-1] == "F"
    for a, b in zip(r.path, r.path[1:]):
        assert b in GRAPH[a]  # every hop is a real edge


def test_deterministic_tie_break():
    # A->B->D->F and A->C->D->F tie; adjacency order makes B first.
    assert bfs(GRAPH, "A", "F").path == ["A", "B", "D", "F"]


def test_disconnected_returns_no_fake_path():
    r = bfs(GRAPH, "A", "Y")
    assert not r.found and r.path == [] and r.cost is None
    assert "No path" in r.message


def test_direction_is_respected():
    assert not bfs(GRAPH, "F", "A").found


def test_same_source_and_destination():
    r = bfs(GRAPH, "C", "C")
    assert r.found and r.path == ["C"] and r.cost == 0


def test_invalid_stop_id():
    r = bfs(GRAPH, "A", "NOPE")
    assert not r.found and "Unknown" in r.message


def test_empty_inputs():
    assert not bfs(GRAPH, [], "A").found


def test_multi_source_and_target():
    r = bfs(GRAPH, ["B", "E"], {"F", "Y"})
    assert r.found and r.cost == 1 and r.path == ["E", "F"]


def test_recorded_states_come_from_execution():
    r = bfs(GRAPH, "A", "F", record=True)
    assert r.steps[0]["type"] == "init"
    assert r.steps[-1]["type"] == "found"
    dequeued = [s["current"] for s in r.steps[1:]]
    assert dequeued == sorted(r.visited_at, key=r.visited_at.get)
    assert r.visited_count == len(dequeued)


def test_matches_networkx_on_random_graphs():
    rng = random.Random(7)
    for _ in range(40):
        n = rng.randint(5, 40)
        G = nx.gnp_random_graph(n, 0.12, seed=rng.randint(0, 10**6), directed=True)
        adj = {u: sorted(G.successors(u)) for u in G.nodes}
        s, t = rng.sample(list(G.nodes), 2)
        r = bfs(adj, s, t)
        if nx.has_path(G, s, t):
            assert r.found and r.cost == nx.shortest_path_length(G, s, t)
        else:
            assert not r.found
