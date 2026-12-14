import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src import config, metrics, ui

net = ui.get_network()
ui.sidebar_settings()
S = metrics.dashboard_stats(net)
meta = net.data["meta"]

ui.hero("Mumbai Metropolitan Region · GTFS timetable network", "Network Dashboard",
        "Every number on this page is calculated from the processed datasets at load time. "
        "Nodes are GTFS stops; directed edges are consecutive stops on real scheduled trips.")

c = st.columns(4)
with c[0]:
    ui.card("Valid bus stops", f"{S['valid_stops']:,}", f"{S['served_stops']:,} served by ≥1 trip")
with c[1]:
    ui.card("Routes", f"{S['routes']:,}", f"{S['agencies']} operators in agency.txt")
with c[2]:
    ui.card("Trips", f"{S['trips']:,}", f"{S['stop_times_rows']:,} stop_times rows")
with c[3]:
    ui.card("Stop groups", f"{S['stop_groups']:,}", "same-name bays within 300 m")
st.write("")
c = st.columns(4)
with c[0]:
    ui.card("Graph nodes", f"{S['nodes']:,}", f"{S['isolated_nodes']:,} without any edge")
with c[1]:
    ui.card("Directed edges", f"{S['edges']:,}", f"avg out-degree {S['avg_out_degree']:.2f}")
with c[2]:
    ui.card("Weakly connected parts", f"{S['components'] - S['isolated_nodes']:,}",
            f"largest {S['largest_component']:,} stops · +{S['isolated_nodes']} isolated stops")
with c[3]:
    q = net.data["quality"]
    warn = int((q["severity"] == "warning").sum())
    ui.card("Data quality checks", f"{len(q)}", f"{warn} warning(s) · 0 errors" if warn else "no warnings")

st.write("")
status = [ui.pill("GTFS processed", "ok"),
          ui.pill(f"OpenCity: {meta.get('opencity_source') or 'missing'}", "ok" if meta.get("opencity_source") else "warn"),
          ui.pill(f"Processed {meta['processed_at']} in {meta['processing_seconds']} s", ""),
          ui.pill("shapes.txt not in feed → straight segments", "warn"),
          ui.pill("calendar_dates.txt not in feed", "warn")]
fi = net.data.get("feed_info")
if fi is not None and len(fi):
    status.append(ui.pill(f"Feed valid {fi.iloc[0]['feed_start_date']} – {fi.iloc[0]['feed_end_date']}", ""))
st.markdown("".join(status), unsafe_allow_html=True)

ops = metrics.operator_table(net)
palette = config.OPERATOR_COLORS
layout = dict(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(color="#cbd5e1"),
              margin=dict(l=10, r=10, t=40, b=10), height=330)

st.markdown("### Network by operator")
a, b = st.columns(2)
with a:
    long = ops.melt(id_vars="operator", value_vars=["stops", "routes", "edges"], var_name="metric")
    fig = px.bar(long, x="operator", y="value", color="metric", barmode="group",
                 color_discrete_sequence=["#22d3ee", "#3b82f6", "#a78bfa"], title="Stops, routes and graph edges")
    fig.update_layout(**layout)
    st.plotly_chart(fig, width="stretch")
with b:
    fig = px.pie(ops, names="operator", values="trips", hole=0.6, color="operator", color_discrete_map=palette,
                 title="Share of scheduled trips")
    fig.update_layout(**layout)
    st.plotly_chart(fig, width="stretch")

st.markdown("### Stops and connectivity")
a, b = st.columns([3, 2])
with a:
    s = net.stops[net.stops["coord_valid"]]
    fig = go.Figure()
    for op, grp in s.groupby("operator"):
        fig.add_trace(go.Scattermap(lat=grp["lat"], lon=grp["lon"], mode="markers", name=op,
                                    text=grp["stop_name"], hoverinfo="text",
                                    marker=dict(size=4, color=palette.get(op, "#e2e8f0"), opacity=0.85)))
    fig.update_layout(**{**layout, "height": 430}, title="All GTFS stops by operator (real coordinates)",
                      map=config.plotly_dark_map(dict(lat=19.15, lon=72.97), 9.0),
                      legend=dict(bgcolor="rgba(7,15,31,0.8)", x=0.01, y=0.98))
    st.plotly_chart(fig, width="stretch")
with b:
    deg = pd.Series(S["out_deg"]).reindex(list(net.graph.nodes), fill_value=0)
    vc = deg.value_counts().sort_index().reset_index()
    vc.columns = ["out_degree", "stops"]
    fig = px.bar(vc, x="out_degree", y="stops", title="Out-degree distribution (next distinct stops)",
                 color_discrete_sequence=["#22d3ee"])
    fig.update_layout(**{**layout, "height": 210})
    st.plotly_chart(fig, width="stretch")
    sizes = sorted(S["comp_sizes"].values(), reverse=True)[:10]
    fig = go.Figure(go.Bar(x=[f"#{i + 1}" for i in range(len(sizes))], y=sizes, marker_color="#3b82f6"))
    fig.update_layout(title="Largest weakly connected components (stops)", **{**layout, "height": 210})
    fig.update_yaxes(type="log")
    st.plotly_chart(fig, width="stretch")

st.markdown("### Graph overview")
a, b = st.columns([2, 3])
with a:
    st.markdown("**Busiest interchange stops (most routes)**")
    st.dataframe(metrics.hub_stops(net), hide_index=True, width="stretch", height=380)
with b:
    r = net.routes.copy()
    fig = px.histogram(r, x="n_stops", color="agency_id", nbins=50, color_discrete_map=palette,
                       title="Route length (stops on the longest trip of each route)")
    fig.update_layout(**{**layout, "height": 380}, barmode="stack")
    st.plotly_chart(fig, width="stretch")

ui.note("<b>Why are there several components?</b> The five operators use separate stop IDs, so their "
        "networks meet only if walking transfers are switched on (sidebar). Within BEST, some stops are "
        "only reachable in one direction because trips are directional.")
