import pytest

from src.fares import anchor_fare, bus_class, fare_for, journey_fare, load_fares, slab_fare

F = load_fares()
BEST_NA = F["operators"]["BEST"]["classes"]["non_ac"]
BEST_AC = F["operators"]["BEST"]["classes"]["ac"]


@pytest.mark.parametrize("km,fare", [(0.3, 10), (5, 10), (5.01, 15), (10, 15), (19.9, 30), (50, 60), (52, 65), (60, 70)])
def test_best_non_ac_slabs(km, fare):
    assert slab_fare(BEST_NA, km) == fare


@pytest.mark.parametrize("km,fare", [(1, 12), (7, 20), (14, 30), (50, 65), (51, 70)])
def test_best_ac_slabs(km, fare):
    assert slab_fare(BEST_AC, km) == fare


def test_anchor_interpolation_and_caps():
    t = {"anchors": [[2, 10], [40, 65]]}
    assert anchor_fare(t, 1) == 10 and anchor_fare(t, 40) == 65 and anchor_fare(t, 80) == 65
    assert anchor_fare(t, 21) == round(10 + 55 * 19 / 38)


def test_bus_class_detection():
    assert bus_class("BEST", "A-44") == "ac" and bus_class("BEST", "44") == "non_ac"
    assert bus_class("NMMT", "106 AC") == "ac" and bus_class("TMT", "1AC") == "ac"
    assert bus_class("KDMT", "AC-108") == "ac" and bus_class("VVMT", "101") == "non_ac"


def test_child_half_fare_best_only():
    assert fare_for("BEST", "non_ac", 3, "child")[0] == 5
    fare, status, note = fare_for("NMMT", "ac", 3, "child")
    assert status == "indicative" and "not modelled" in note


def test_unavailable_without_proxy_returns_none():
    fare, status, _ = fare_for("VVMT", "non_ac", 4, use_proxy=False)
    assert fare is None and status == "unavailable"
    fare, status, _ = fare_for("VVMT", "non_ac", 4, use_proxy=True)
    assert fare == 10 and status == "proxy"


def test_journey_fare_on_real_plan():
    from src import config
    if not (config.PROCESSED_DIR / "edges.parquet").exists():
        pytest.skip("processed data missing")
    from src.pipeline import load_processed
    from src.route_planner import Network
    net = Network(load_processed())
    g = net.groups
    src = list(g[g.name == "Hutatma Chowk"].iloc[0].stop_ids)
    dst = list(g[g.name == "Mumbai Central Depot"].iloc[0].stop_ids)
    p = net.plan(src, dst, "transfer")
    jf = journey_fare(net, p)
    assert len([l for l in jf.legs if l.status != "walk"]) == p.metrics["boardings"]
    assert jf.complete and jf.total == sum(l.fare for l in jf.legs)
    assert jf.total >= 10  # at least one BEST minimum fare
