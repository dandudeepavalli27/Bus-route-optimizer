import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.data_validator import QualityReport, validate_stops  # noqa: E402
from src.graph_builder import TransitGraph, build_edges  # noqa: E402


@pytest.fixture
def tiny_gtfs():
    """A small, hand-made GTFS-like network used ONLY for unit tests.

    Stops A..F (operator X) and P (operator Y). Trips:
      t1 (route R1): A -> B -> C -> D      (sequences deliberately unsorted)
      t2 (route R1): A -> B -> C -> D      (duplicate observations, merged)
      t3 (route R2): A -> E -> D           (fewer edges but longer distance)
      t4 (route R3): D -> D -> F           (contains a self-loop)
    """
    stops = pd.DataFrame({
        "stop_id": ["X_A", "X_B", "X_C", "X_D", "X_E", "X_F", "Y_P"],
        "stop_name": ["A", "B", "C", "D", "E", "F", "P"],
        "stop_lat": ["19.000", "19.001", "19.002", "19.003", "19.050", "19.004", "19.0031"],
        "stop_lon": ["72.800", "72.800", "72.800", "72.800", "72.850", "72.800", "72.8001"],
    })
    trips = pd.DataFrame({"route_id": ["R1", "R1", "R2", "R3"], "trip_id": ["t1", "t2", "t3", "t4"]})
    stop_times = pd.DataFrame({
        "trip_id": ["t1"] * 4 + ["t2"] * 4 + ["t3"] * 3 + ["t4"] * 3,
        "stop_id": ["X_C", "X_A", "X_D", "X_B", "X_A", "X_B", "X_C", "X_D", "X_A", "X_E", "X_D",
                    "X_D", "X_D", "X_F"],
        "stop_sequence": ["3", "1", "4", "2", "1", "2", "3", "4", "1", "2", "3", "1", "2", "3"],
        "arrival_time": ["08:04:00", "08:00:00", "08:06:00", "08:02:00", "24:00:00", "24:01:00", "24:02:00",
                         "24:03:00", "09:00:00", "09:10:00", "09:20:00", "10:00:00", "10:00:00", "10:05:00"],
    })
    rep = QualityReport()
    vstops = validate_stops(stops, rep)
    edges, stats = build_edges(stop_times, trips, vstops)
    graph = TransitGraph.from_frames(vstops, edges)
    return {"stops": vstops, "trips": trips, "stop_times": stop_times, "edges": edges,
            "stats": stats, "graph": graph, "report": rep}
