import math

import pandas as pd

from src import config
from src.bfs import bfs
from src.dijkstra import dijkstra
from src.geo import haversine_km
from src.graph_builder import build_stop_groups, gtfs_time_to_seconds, route_patterns


def test_edges_only_from_consecutive_trip_stops(tiny_gtfs):
    pairs = set(zip(tiny_gtfs["edges"]["u"], tiny_gtfs["edges"]["v"]))
    assert pairs == {("X_A", "X_B"), ("X_B", "X_C"), ("X_C", "X_D"), ("X_A", "X_E"), ("X_E", "X_D"),
                     ("X_D", "X_F")}


def test_graph_is_directed(tiny_gtfs):
    g = tiny_gtfs["graph"]
    assert ("X_A", "X_B") in g.meta and ("X_B", "X_A") not in g.meta


def test_duplicate_observations_merged_with_metadata(tiny_gtfs):
    e = tiny_gtfs["edges"].set_index(["u", "v"])
    assert e.loc[("X_A", "X_B"), "n_trips"] == 2
    assert e.loc[("X_A", "X_B"), "routes"] == "R1"
    assert math.isclose(e.loc[("X_A", "X_B"), "time_min"], 1.5)  # median of 2 and 1 minutes
    assert tiny_gtfs["stats"]["duplicate_observations_merged"] == 3


def test_self_loop_dropped_and_counted(tiny_gtfs):
    assert tiny_gtfs["stats"]["self_loops_dropped"] == 1
    assert ("X_D", "X_D") not in tiny_gtfs["graph"].meta


def test_distance_weight_is_haversine(tiny_gtfs):
    m = tiny_gtfs["graph"].meta[("X_A", "X_B")]
    assert math.isclose(m["dist_km"], haversine_km(19.000, 72.8, 19.001, 72.8), rel_tol=1e-9)


def test_bfs_vs_dijkstra_on_built_graph(tiny_gtfs):
    g = tiny_gtfs["graph"]
    assert bfs(g.adj, "X_A", "X_D").path == ["X_A", "X_E", "X_D"]
    assert dijkstra(g.weighted_adj("dist_km"), "X_A", "X_D").path == ["X_A", "X_B", "X_C", "X_D"]


def test_unserved_stop_has_no_edges(tiny_gtfs):
    g = tiny_gtfs["graph"]
    assert "Y_P" in g.nodes and not g.neighbors("Y_P")
    assert not bfs(g.adj, "X_A", "Y_P").found


def test_walking_edges_are_explicit_and_labelled(tiny_gtfs):
    g = tiny_gtfs["graph"]
    gw, added = g.with_walking_edges(50, cross_operator_only=True)
    assert added == 2  # X_D <-> Y_P only (different operators, ~15 m apart)
    assert gw.meta[("X_D", "Y_P")]["kind"] == "walk"
    assert ("X_D", "Y_P") not in g.meta  # original graph untouched
    r = bfs(gw.adj, "X_A", "Y_P")
    assert r.found and r.path[-2:] == ["X_D", "Y_P"]


def test_missing_coordinates_excluded_from_weights(tiny_gtfs):
    import src.graph_builder as gb
    from src.data_validator import QualityReport, validate_stops
    st = tiny_gtfs["stops"][["stop_id", "stop_name", "stop_lat", "stop_lon"]].copy()
    st.loc[st.stop_id == "X_E", "stop_lat"] = None
    vs = validate_stops(st, QualityReport())
    edges, stats = gb.build_edges(tiny_gtfs["stop_times"], tiny_gtfs["trips"], vs)
    assert stats["edges_missing_distance"] == 2
    g = gb.TransitGraph.from_frames(vs, edges)
    assert all(v != "X_E" for v, _ in g.weighted_adj("dist_km")["X_A"])  # excluded, not invented
    assert "X_E" in g.adj["X_A"]  # BFS still sees the real connection
    assert g.path_distance_km(["X_A", "X_E", "X_D"]) is None


def test_gtfs_times_beyond_24h():
    s = gtfs_time_to_seconds(pd.Series(["25:30:00", "08:00:05", "bad"]))
    assert s.iloc[0] == 25 * 3600 + 1800 and s.iloc[1] == 8 * 3600 + 5 and math.isnan(s.iloc[2])


def test_transfer_expanded_graph_counts_boardings(tiny_gtfs):
    g = tiny_gtfs["graph"]
    r = dijkstra(g.transfer_expanded_adj(), "X_A", "X_F")
    boardings = sum(1 for a, b in zip(r.path, r.path[1:]) if not isinstance(a, tuple) and isinstance(b, tuple))
    assert r.found and boardings == 2  # R1 (or R2) to D, then R3 to F
    assert config.BOARDING_PENALTY * 2 <= r.cost < config.BOARDING_PENALTY * 3


def test_route_patterns_use_longest_trip(tiny_gtfs):
    p = route_patterns(tiny_gtfs["stop_times"], tiny_gtfs["trips"]).set_index("route_id")
    assert p.loc["R1", "stop_ids"] == "X_A|X_B|X_C|X_D"


def test_stop_groups_join_same_name_nearby_only():
    st = pd.DataFrame({"stop_id": ["a", "b", "c", "d"], "stop_name": ["Station", "Station", "Station", "Other"],
                       "lat": [19.0, 19.001, 19.2, 19.0005], "lon": [72.8, 72.8, 72.8, 72.8],
                       "coord_valid": [True] * 4})
    g = build_stop_groups(st, radius_m=300)
    assert g["a"] == g["b"] and g["a"] != g["c"] and g["d"] not in (g["a"], g["c"])
