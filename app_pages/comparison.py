import random

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from streamlit_folium import st_folium

from src import map_visualizer as mv, metrics, ui
from src.fares import journey_fare
from src.route_planner import ALGO_SHORT

net = ui.get_network()
opts = ui.sidebar_settings()

ui.hero("Same query, different objectives", "Algorithm Comparison",
        "BFS, Dijkstra (distance), Dijkstra (scheduled time) and the transfer-aware search are run on the same "
        "source and destination. All values are measured live.")

c1, c2 = st.columns(2)
with c1:
    src = ui.stop_picker(net, "src", "Source stop", default_name="Hutatma Chowk")
with c2:
    dst = ui.stop_picker(net, "dst", "Destination stop", default_name="Mumbai Central Depot")

params = (tuple(src), tuple(dst), tuple(sorted(opts.items())))
if st.button("⚖️ Run comparison", type="primary") or st.session_state.get("cmp_params") == params:
    if st.session_state.get("cmp_params") != params:
        st.session_state["cmp_plans"] = {a: net.plan(src, dst, a, **opts) for a in ALGO_SHORT}
        st.session_state["cmp_params"] = params
    plans = st.session_state["cmp_plans"]
    M = {a: dict(p.metrics) for a, p in plans.items()}
    fopts = {k: st.session_state.get(f"fare_{n}", d) for k, n, d in
             (("passenger", "passenger", "adult"), ("class_mode", "class", "auto"),
              ("road_factor", "factor", 1.0), ("use_proxy", "proxy", True))}
    for a, p in plans.items():
        M[a]["fare"] = journey_fare(net, p, **fopts).total if p.path else None

    objective = {"bfs": "Minimum edges", "dijkstra_dist": "Minimum distance (km)",
                 "dijkstra_time": "Minimum scheduled time", "transfer": "Fewest boardings, then km"}
    rows = [
        ("Path found", lambda m: "Yes" if m["path_found"] else "No"),
        ("Number of edges", lambda m: ui.fmt(m["n_edges"])),
        ("Total distance (km)", lambda m: ui.fmt(m["distance_km"], 2)),
        ("Scheduled time (min)", lambda m: ui.fmt(m["sched_time_min"], 1)),
        ("Bus boardings", lambda m: ui.fmt(m["boardings"])),
        ("Estimated fare (₹)", lambda m: "—" if m["fare"] is None else f"₹{m['fare']:g}"),
        ("Visited nodes", lambda m: ui.fmt(m["visited_nodes"])),
        ("Explored edges", lambda m: ui.fmt(m["edges_explored"])),
        ("Execution time (ms)", lambda m: ui.fmt(m["time_ms"], 2)),
    ]
    table = pd.DataFrame({"Metric": [r[0] for r in rows] + ["Algorithm objective"]} |
                         {ALGO_SHORT[a]: [f(M[a]) for _, f in rows] + [objective[a]] for a in ALGO_SHORT})
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption("Transfer-aware visited/explored counts are measured on the larger route-expanded graph. Fares use the "
               "options set in the Route Planner / Fare Centre (default: adult, auto bus type).")

    found = [a for a in ALGO_SHORT if M[a]["path_found"]]
    if found:
        df = pd.DataFrame([{"Algorithm": ALGO_SHORT[a], "Edges": M[a]["n_edges"], "Distance (km)": M[a]["distance_km"],
                            "Sched. time (min)": M[a]["sched_time_min"], "Boardings": M[a]["boardings"],
                            "Fare (₹)": M[a]["fare"],
                            "Visited nodes": M[a]["visited_nodes"], "Time (ms)": M[a]["time_ms"]} for a in found])
        colors = {ALGO_SHORT[a]: mv.PATH_COLORS[a] for a in ALGO_SHORT}
        cols = st.columns(3)
        for i, metric in enumerate(["Edges", "Distance (km)", "Boardings", "Fare (₹)", "Sched. time (min)", "Visited nodes"]):
            fig = px.bar(df, x="Algorithm", y=metric, color="Algorithm", color_discrete_map=colors, title=metric,
                         text_auto=".3~f")
            fig.update_layout(showlegend=False, height=260, paper_bgcolor="rgba(0,0,0,0)",
                              plot_bgcolor="rgba(0,0,0,0)", font=dict(color="#cbd5e1"),
                              margin=dict(l=10, r=10, t=40, b=10), xaxis_title=None, yaxis_title=None)
            cols[i % 3].plotly_chart(fig, width="stretch")

        st.markdown("### Route comparison on the map")
        show = st.multiselect("Routes to draw", found, default=[a for a in ("bfs", "dijkstra_dist") if a in found],
                              format_func=lambda a: ALGO_SHORT[a])
        mm = mv.base_map()
        offsets = {"bfs": 0.00012, "dijkstra_dist": 0.0, "dijkstra_time": -0.00012, "transfer": 0.00024}
        for a in show:
            mv.add_plan(mm, net, plans[a], name=ALGO_SHORT[a], show_stops=True, offset=offsets[a])
        if show:
            mv.fit(mm, net, sum((plans[a].path for a in show), []))
        mv.add_legend(mm, [(mv.PATH_COLORS[a], ALGO_SHORT[a], "line") for a in show] +
                      [("#e2e8f0", "Walking transfer", "dash")], title="Routes")
        mv.finish(mm)
        st_folium(mm, height=540, use_container_width=True, returned_objects=[], key="cmp_map")
        st.caption("Paths are offset by a few metres so overlapping segments stay visible.")

        st.markdown("### Why do the results differ?")
        for line in metrics.explain_difference(M):
            st.markdown(f"- {line}")

        with st.expander("Stop sequences side by side"):
            n = max(len(plans[a].path) for a in found)
            seq = pd.DataFrame({ALGO_SHORT[a]: [net.name(s) for s in plans[a].path] + [""] * (n - len(plans[a].path))
                                for a in found})
            st.dataframe(seq, width="stretch", height=400)
    else:
        st.error(plans["bfs"].message)

st.markdown("---")
st.markdown("### Unweighted vs weighted graphs")
a, b = st.columns(2)
with a:
    ui.card("Unweighted graph → BFS", "cost = 1 per edge",
            "A path's cost is its number of edges. A FIFO queue is enough: level-order exploration finds the "
            "fewest-edge path in O(V + E).")
with b:
    ui.card("Weighted graph → Dijkstra", "cost = Σ w(u,v) ≥ 0",
            "Edges carry km or minutes. A min-priority queue is needed to always expand the closest node; "
            "O((V + E) log V) with a binary heap.")
ui.note("Neither algorithm is universally 'better' or 'faster'. They answer different questions. With all "
        "weights equal, Dijkstra returns a path with the same number of edges as BFS.")

with st.expander("🧪 Batch experiment: BFS vs Dijkstra on random stop pairs"):
    n = st.slider("Number of random reachable pairs", 10, 200, 50, 10)
    seed = st.number_input("Random seed", 0, 10_000, 42)
    if st.button("Run experiment"):
        rng = random.Random(int(seed))
        nodes = [s for s in net.graph.nodes if net.graph.adj.get(s)]
        rows, tries = [], 0
        bar = st.progress(0.0)
        while len(rows) < n and tries < n * 20:
            tries += 1
            s, t = rng.sample(nodes, 2)
            pb = net.plan([s], [t], "bfs")
            if pb.status != "ok":
                continue
            pd_ = net.plan([s], [t], "dijkstra_dist")
            rows.append({"bfs_edges": pb.metrics["n_edges"], "dij_edges": pd_.metrics["n_edges"],
                         "bfs_km": pb.metrics["distance_km"], "dij_km": pd_.metrics["distance_km"],
                         "bfs_ms": pb.metrics["time_ms"], "dij_ms": pd_.metrics["time_ms"],
                         "bfs_visited": pb.metrics["visited_nodes"], "dij_visited": pd_.metrics["visited_nodes"]})
            bar.progress(len(rows) / n)
        res = pd.DataFrame(rows)
        st.write(f"{len(res)} reachable pairs found in {tries} attempts (the rest had no directed path).")
        k = st.columns(4)
        k[0].metric("Pairs where BFS path is longer in km", f"{(res.bfs_km > res.dij_km + 1e-9).mean() * 100:.0f}%")
        k[1].metric("Mean extra km of BFS path", f"{(res.bfs_km - res.dij_km).mean():.2f} km")
        k[2].metric("Mean extra edges of Dijkstra path", f"{(res.dij_edges - res.bfs_edges).mean():.1f}")
        k[3].metric("Median time BFS / Dijkstra", f"{res.bfs_ms.median():.1f} / {res.dij_ms.median():.1f} ms")
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=res.dij_km, y=res.bfs_km, mode="markers", marker=dict(color="#22d3ee", size=8),
                                 name="pair"))
        mx = float(max(res.bfs_km.max(), res.dij_km.max()))
        fig.add_trace(go.Scatter(x=[0, mx], y=[0, mx], mode="lines", line=dict(dash="dash", color="#94a3b8"), name="y = x"))
        fig.update_layout(title="Path distance: BFS (y) vs Dijkstra (x) — points never fall below y = x",
                          xaxis_title="Dijkstra km", yaxis_title="BFS km", height=420, paper_bgcolor="rgba(0,0,0,0)",
                          plot_bgcolor="rgba(0,0,0,0)", font=dict(color="#cbd5e1"))
        st.plotly_chart(fig, width="stretch")
