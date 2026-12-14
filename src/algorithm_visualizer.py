"""Step-by-step animation of BFS / Dijkstra.

Every frame is derived from the states recorded *during the real algorithm run*
on the real GTFS graph (SearchResult.steps, discovered_at, visited_at). Nothing
is simulated separately from the algorithm.
"""
from __future__ import annotations

import html
import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from . import config, ui
from .bfs import PSEUDOCODE as BFS_PSEUDO
from .dijkstra import PSEUDOCODE as DIJ_PSEUDO

C = {"bg": "#070f1f", "net": "rgba(148,163,184,0.18)", "visited": "#38bdf8", "frontier": "#f59e0b",
     "current": "#ffffff", "src": "#22c55e", "dst": "#ef4444", "path": "#22d3ee",
     "enqueued": "#22d3ee", "skip": "#64748b", "target": "#ef4444", "updated": "#34d399", "kept": "#f59e0b"}


# ------------------------------------------------------------------ state math
def state_at(res, k: int):
    """Visited and frontier node lists after recorded step k."""
    inf = math.inf
    visited = [n for n, s in res.visited_at.items() if s <= k]
    frontier = [n for n, s in res.discovered_at.items() if s <= k and res.visited_at.get(n, inf) > k]
    return visited, frontier


def _coords(net, nodes):
    lat, lon, txt = [], [], []
    for n in nodes:
        nd = net.graph.nodes.get(n)
        if nd and nd["lat"] is not None:
            lat.append(nd["lat"])
            lon.append(nd["lon"])
            txt.append(nd["name"])
    return lat, lon, txt


def map_figure(net, res, k: int, plan, background, algo: str) -> go.Figure:
    step = res.steps[k]
    visited, frontier = state_at(res, k)
    fig = go.Figure()
    fig.add_trace(go.Scattermap(lat=background[0], lon=background[1], mode="markers", hoverinfo="skip",
                                marker=dict(size=3, color=C["net"]), name="Network stops"))
    la, lo, tx = _coords(net, visited)
    fig.add_trace(go.Scattermap(lat=la, lon=lo, mode="markers", text=tx, hoverinfo="text",
                                marker=dict(size=6, color=C["visited"], opacity=0.75),
                                name="Visited / settled" if algo == "dijkstra" else "Visited (dequeued)"))
    la, lo, tx = _coords(net, frontier)
    fig.add_trace(go.Scattermap(lat=la, lon=lo, mode="markers", text=tx, hoverinfo="text",
                                marker=dict(size=7, color=C["frontier"]),
                                name="In priority queue" if algo == "dijkstra" else "In queue (frontier)"))
    # edges examined in this step
    cur = step.get("current")
    if cur is not None:
        cu = net.graph.nodes[cur]
        groups = {}
        items = step.get("neighbors") or [(r[0], r[4]) for r in step.get("relaxations", [])]
        for v, action in items:
            groups.setdefault(action, []).append(v)
        colors = {"enqueued": C["enqueued"], "already visited": C["skip"], "TARGET reached": C["target"],
                  "updated": C["updated"], "kept": C["kept"], "settled": C["skip"]}
        for action, vs in groups.items():
            la, lo = [], []
            for v in vs:
                nv = net.graph.nodes[v]
                la += [cu["lat"], nv["lat"], None]
                lo += [cu["lon"], nv["lon"], None]
            fig.add_trace(go.Scattermap(lat=la, lon=lo, mode="lines", hoverinfo="skip",
                                        line=dict(width=4, color=colors.get(action, "#fff")),
                                        name=f"Edge: {action}"))
        fig.add_trace(go.Scattermap(lat=[cu["lat"]], lon=[cu["lon"]], mode="markers", text=[cu["name"]],
                                    hoverinfo="text", marker=dict(size=16, color=C["current"]), name="Current node"))
    final = step["type"] in ("found", "exhausted") or k == len(res.steps) - 1
    if final and plan is not None and plan.path:
        la, lo, tx = _coords(net, plan.path)
        fig.add_trace(go.Scattermap(lat=la, lon=lo, mode="lines+markers", text=tx, hoverinfo="text",
                                    line=dict(width=6, color=C["path"]), marker=dict(size=7, color=C["path"]),
                                    name="Final path"))
    la, lo, tx = _coords(net, plan.sources if plan else [])
    fig.add_trace(go.Scattermap(lat=la, lon=lo, mode="markers", text=tx, hoverinfo="text",
                                marker=dict(size=14, color=C["src"]), name="Source"))
    la, lo, tx = _coords(net, plan.targets if plan else [])
    fig.add_trace(go.Scattermap(lat=la, lon=lo, mode="markers", text=tx, hoverinfo="text",
                                marker=dict(size=14, color=C["dst"]), name="Destination"))

    # Robust view: source/destination plus the central 90% of explored stops
    # (a few long-hop edges would otherwise zoom the map out to the whole region).
    la, lo, _ = _coords(net, list(plan.sources) + list(plan.targets))
    vla, vlo, _ = _coords(net, list(res.visited_at)[:5000])
    if len(vla) > 20:
        vla, vlo = sorted(vla), sorted(vlo)
        cut = len(vla) // 20
        vla, vlo = vla[cut:len(vla) - cut], vlo[cut:len(vlo) - cut]
    la, lo = la + vla, lo + vlo
    clat, clon = ((max(la) + min(la)) / 2, (max(lo) + min(lo)) / 2) if la else (19.08, 72.9)
    span = max(max(la) - min(la), max(lo) - min(lo), 0.004) if la else 0.3
    # MapLibre world width = 512 * 2**zoom px; map panel is ~600 px wide.
    zoom = max(9.0, min(15.5, math.log2(360 * 600 / (512 * span * 1.5))))
    fig.update_layout(
        map=config.plotly_dark_map(dict(lat=clat, lon=clon), zoom),
        margin=dict(l=0, r=0, t=0, b=0), height=560, paper_bgcolor=C["bg"],
        legend=dict(bgcolor="rgba(7,15,31,0.85)", font=dict(color="#e2e8f0", size=11), x=0.01, y=0.99),
        uirevision=f"{id(res)}",
    )
    return fig


def neighbourhood_figure(net, res, k: int, algo: str) -> go.Figure:
    """Textbook-style node-link view of the current node and the edges it examines."""
    step = res.steps[k]
    cur = step.get("current")
    fig = go.Figure()
    if cur is None:
        fig.add_annotation(text="Initial state — no node processed yet", showarrow=False,
                           font=dict(color="#94a3b8", size=14))
    else:
        if algo == "bfs":
            items = [(v, a, None) for v, a in step.get("neighbors", [])]
        else:
            items = [(r[0], r[4], r) for r in step.get("relaxations", [])]
        items = items[:14]
        n = max(len(items), 1)
        colors = {"enqueued": C["enqueued"], "already visited": C["skip"], "TARGET reached": C["target"],
                  "updated": C["updated"], "kept": C["kept"], "settled": C["skip"]}
        for i, (v, action, r) in enumerate(items):
            ang = 2 * math.pi * i / n + math.pi / 2
            x, y = math.cos(ang), math.sin(ang)
            col = colors.get(action, "#fff")
            fig.add_trace(go.Scatter(x=[0, x], y=[0, y], mode="lines", line=dict(color=col, width=3),
                                     hoverinfo="skip", showlegend=False))
            if r is not None:
                fig.add_annotation(x=x * 0.5, y=y * 0.5, text=f"w={r[1]:.2f}", showarrow=False,
                                   font=dict(color="#e2e8f0", size=10), bgcolor="rgba(7,15,31,0.85)")
            nm = net.name(v)
            sub = action if r is None else (f"{r[2]:.2f}→{r[3]:.2f}" if action == "updated" else action)
            if r is not None and action == "updated" and math.isinf(r[2]):
                sub = f"∞→{r[3]:.2f}"
            fig.add_trace(go.Scatter(x=[x], y=[y], mode="markers+text", marker=dict(size=26, color=col,
                                     line=dict(color="#0b1220", width=2)),
                                     text=[f"{nm[:18]}<br><span style='font-size:9px'>{sub}</span>"],
                                     textposition="bottom center", textfont=dict(color="#e2e8f0", size=10),
                                     hovertext=f"{nm} — {action}", hoverinfo="text", showlegend=False))
        label = net.name(cur)
        extra = f"level {step.get('level')}" if algo == "bfs" else f"d={step.get('dist', 0):.2f}"
        fig.add_trace(go.Scatter(x=[0], y=[0], mode="markers+text", marker=dict(size=40, color="#ffffff",
                                 line=dict(color=C["path"], width=3)), text=[f"<b>{label[:22]}</b><br>{extra}"],
                                 textposition="top center", textfont=dict(color="#f8fafc", size=12),
                                 hoverinfo="skip", showlegend=False))
    fig.update_layout(height=380, margin=dict(l=10, r=10, t=10, b=10), paper_bgcolor="#0f1d36",
                      plot_bgcolor="#0f1d36", xaxis=dict(visible=False, range=[-1.6, 1.6]),
                      yaxis=dict(visible=False, range=[-1.5, 1.6], scaleanchor="x"))
    return fig


# ------------------------------------------------------------------ page renderer
def render(net, algo: str, opts: dict):
    """Render the full visualiser page for algo in {'bfs', 'dijkstra'}."""
    is_bfs = algo == "bfs"
    c1, c2, c3 = st.columns([5, 5, 3])
    with c1:
        src = ui.stop_picker(net, "src", "Source stop", default_name="Hutatma Chowk")
    with c2:
        dst = ui.stop_picker(net, "dst", "Destination stop", default_name="Mumbai Central Depot")
    with c3:
        if is_bfs:
            planner_algo = "bfs"
            st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
            st.caption("Unweighted graph — every edge counts as 1.")
        else:
            w = st.radio("Edge weight", ["Distance (km)", "Scheduled time (min)"], key="vis_weight",
                         horizontal=False)
            planner_algo = "dijkstra_dist" if w.startswith("Distance") else "dijkstra_time"
    max_steps = st.select_slider("Maximum recorded steps", [500, 1000, 2000, 3000, 5000], value=3000,
                                 key=f"maxrec_{algo}",
                                 help="Each dequeue/settle is one step. The algorithm always runs to "
                                      "completion; recording simply stops after this many states.")
    params = (tuple(src), tuple(dst), planner_algo, max_steps, tuple(sorted(opts.items())))
    key = f"vis_{algo}"
    if st.session_state.get(key, {}).get("params") != params:
        plan = net.plan(src, dst, planner_algo, record=True, max_record_steps=max_steps, **opts)
        st.session_state[key] = {"params": params, "plan": plan, "k": 0, "playing": False}
    state = st.session_state[key]
    plan = state["plan"]
    res = plan.search
    if res is None or not res.steps:
        st.warning(plan.message or "Nothing to visualise.")
        return
    if plan.status == "same":
        st.info("Source and destination are the same stop — the path is just that stop (0 edges).")

    bg = _coords(net, [n for n in net.graph.nodes if net.graph.adj.get(n)])
    total = len(res.steps) - 1

    top = st.columns(5)
    top[0].metric("Recorded steps", f"{total:,}")
    top[1].metric("Visited nodes" if is_bfs else "Settled nodes", f"{res.visited_count:,}")
    top[2].metric("Edges explored", f"{res.edges_explored:,}")
    top[3].metric("Path edges", "—" if not plan.path else f"{len(plan.path) - 1}")
    top[4].metric("Result", "Found" if plan.path else "No path")
    if res.steps_truncated:
        st.caption(f"Recording stopped after {max_steps:,} states; the algorithm itself ran to completion "
                   f"({res.visited_count:,} nodes processed). Increase the limit to animate further.")

    cum = [0]
    for s in res.steps[1:]:
        cum.append(cum[-1] + len(s.get("neighbors") or s.get("relaxations") or []))

    playing = state["playing"]
    speed = st.session_state.get(f"speed_{algo}", 4)
    run_every = (1.0 / speed) if playing else None

    @st.fragment(run_every=run_every)
    def player():
        stt = st.session_state[key]
        stride = st.session_state.get(f"stride_{algo}", 1)
        if stt["playing"]:
            stt["k"] = min(total, stt["k"] + stride)
            if stt["k"] >= total:
                stt["playing"] = False
                st.rerun()  # full rerun switches the auto-refresh timer off
        b = st.columns([1, 1, 1.3, 1, 1, 2.2, 2.2])
        if b[0].button("⏮ Reset", key=f"r_{algo}", width="stretch"):
            stt["k"], stt["playing"] = 0, False
        if b[1].button("◀ Prev", key=f"p_{algo}", width="stretch", disabled=stt["k"] == 0):
            stt["k"], stt["playing"] = max(0, stt["k"] - 1), False
        if b[2].button("⏸ Pause" if stt["playing"] else "▶ Play", key=f"pl_{algo}", type="primary",
                       width="stretch"):
            stt["playing"] = not stt["playing"]
            if stt["k"] >= total:
                stt["k"] = 0
            st.rerun()
        if b[3].button("Next ▶", key=f"n_{algo}", width="stretch", disabled=stt["k"] >= total):
            stt["k"], stt["playing"] = min(total, stt["k"] + 1), False
        if b[4].button("End ⏭", key=f"e_{algo}", width="stretch"):
            stt["k"], stt["playing"] = total, False
        b[5].select_slider("Speed (frames/s)", [1, 2, 4, 8, 12], value=speed, key=f"speed_{algo}",
                           on_change=lambda: st.session_state[key].update(playing=False))
        b[6].select_slider("Steps per frame", [1, 2, 5, 10, 25, 50, 100], value=stride, key=f"stride_{algo}")
        k = stt["k"]
        new_k = st.slider("Step", 0, max(total, 1), k, key=f"slider_{algo}_{k}", label_visibility="collapsed")
        if new_k != k:
            stt["k"], stt["playing"] = new_k, False
            k = new_k
        k = min(k, total)
        step = res.steps[k]

        left, right = st.columns([3, 2])
        with left:
            st.plotly_chart(map_figure(net, res, k, plan, bg, algo), width="stretch",
                            config={"scrollZoom": True, "displaylogo": False}, key=f"map_{algo}")
        with right:
            visited, frontier = state_at(res, k)
            cur = step.get("current")
            st.markdown(
                f"<div class='rr-step'><div style='color:#94a3b8;font-size:12px'>STEP {k} / {total} · "
                f"{step['type'].upper()}</div><div style='font-size:18px;font-weight:700;color:#f8fafc;margin-top:4px'>"
                f"{html.escape(net.name(cur)) if cur is not None else 'Initialisation'}</div>"
                f"<div style='color:#94a3b8;font-size:13px;margin-top:2px'>Visited {len(visited):,} · "
                f"{'Queue' if is_bfs else 'PQ'} {step.get('queue_size', step.get('pq_size', 0)):,} · "
                f"Edges explored so far {cum[k]:,}</div></div>", unsafe_allow_html=True)
            st.markdown("##### What is happening in this step?")
            ui.note(html.escape(step["explanation"]))
            if is_bfs:
                q = step.get("queue", [])
                chips = "".join(f"<span>{html.escape(net.name(n)[:26])}</span>" for n in q)
                more = step.get("queue_size", 0) - len(q)
                st.markdown(f"**Queue (front → back)**<div class='rr-queue'>{chips or '<i>empty</i>'}"
                            f"{f' <i>+{more:,} more</i>' if more > 0 else ''}</div>", unsafe_allow_html=True)
                if step.get("neighbors"):
                    st.dataframe(pd.DataFrame([{"Neighbour": net.name(v), "Stop ID": v, "Action": a}
                                               for v, a in step["neighbors"]]),
                                 hide_index=True, width="stretch", height=200)
            else:
                pq = step.get("pq", [])
                st.markdown("**Priority queue (smallest tentative distance first)**")
                st.dataframe(pd.DataFrame([{"Stop": net.name(n), "Tentative": round(d, 3)} for n, d in pq]),
                             hide_index=True, width="stretch", height=180)
                if step.get("relaxations"):
                    st.markdown("**Relaxation checks:** dist[u] + w(u,v) < dist[v] ?")
                    st.dataframe(pd.DataFrame([{
                        "Neighbour": net.name(v), "w(u,v)": round(w, 3),
                        "Current dist[v]": "∞" if math.isinf(old) else round(old, 3),
                        "Candidate": round(step["dist"] + w, 3),
                        "Result": {"updated": "✅ updated", "kept": "kept (not shorter)",
                                   "settled": "already final"}[a]}
                        for v, w, old, new, a in step["relaxations"]]),
                        hide_index=True, width="stretch", height=200)
        g1, g2 = st.columns([3, 2])
        with g1:
            st.markdown("##### Local graph view of this step")
            st.plotly_chart(neighbourhood_figure(net, res, k, algo), width="stretch",
                            config={"displayModeBar": False}, key=f"nb_{algo}")
        with g2:
            if k == total and plan.path:
                st.markdown("##### Final path")
                unit = "" if is_bfs else (" km" if planner_algo == "dijkstra_dist" else " min")
                st.success(f"{len(plan.path) - 1} edges · cost {res.cost:.3f}{unit}" if not is_bfs
                           else f"{len(plan.path) - 1} edges (minimum possible in the unweighted graph)")
                st.dataframe(pd.DataFrame({"#": range(len(plan.path)),
                                           "Stop": [net.name(n) for n in plan.path]}),
                             hide_index=True, width="stretch", height=300)
            elif k == total:
                st.error(plan.message)
            else:
                st.markdown("##### Colour key")
                keys = ([("Enqueued (new)", C["enqueued"]), ("Already visited", C["skip"]),
                         ("Destination", C["target"])] if is_bfs else
                        [("Distance updated", C["updated"]), ("Not shorter (kept)", C["kept"]),
                         ("Already settled", C["skip"])])
                keys += [("Current node", "#ffffff"), ("Frontier", C["frontier"]), ("Visited", C["visited"])]
                st.markdown("".join(f"<div style='margin:4px 0'><span style='display:inline-block;width:12px;"
                                    f"height:12px;border-radius:50%;background:{c};margin-right:8px'></span>{t}</div>"
                                    for t, c in keys), unsafe_allow_html=True)

    player()

    st.markdown("---")
    p1, p2 = st.columns([3, 2])
    with p1:
        st.markdown("##### Pseudocode")
        st.code(BFS_PSEUDO if is_bfs else DIJ_PSEUDO, language="text")
    with p2:
        st.markdown("##### Complexity")
        if is_bfs:
            ui.card("Time", "O(V + E)", "each vertex dequeued once, each edge checked once")
            st.write("")
            ui.card("Space", "O(V)", "visited set, parent map and queue")
        else:
            ui.card("Time", "O((V + E) log V)", "adjacency list + binary heap")
            st.write("")
            ui.card("Space", "O(V + E)", "distances, parents and heap entries (lazy deletion)")
