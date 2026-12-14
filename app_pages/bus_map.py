import streamlit as st
from streamlit_folium import st_folium

from src import config, map_visualizer as mv, ui
from src.geo import haversine_km

net = ui.get_network()
opts = ui.sidebar_settings()

ui.hero("Live map of the real network · not live buses", "Interactive Mumbai Bus Map",
        "Explore all GTFS stops from real coordinates, overlay OpenCity depots, trace any route's stop "
        "sequence, and click a stop to use it in the Route Planner.")

c1, c2, c3 = st.columns([3, 3, 2])
with c1:
    ops = sorted(net.stops["operator"].unique())
    chosen = st.multiselect("Operators", ops, default=ops, key="map_ops")
with c2:
    routes = net.routes.sort_values(["agency_id", "route_short_name"])
    rlabels = {r.route_id: f"{r.agency_id} {r.route_short_name} — {r.route_long_name}" for r in routes.itertuples()}
    route_pick = st.selectbox("Trace a route (stop sequence of its longest trip)", ["(none)"] + list(rlabels),
                              format_func=lambda x: x if x == "(none)" else rlabels[x], key="map_route")
with c3:
    show_oc = st.toggle("OpenCity stops layer", value=False, key="map_oc")
    show_plan = st.toggle("Show last planned route", value=True, key="map_plan")
    if st.button("↺ Reset map", width="stretch"):
        for k in ("map_ops", "map_route", "map_oc", "map_click"):
            st.session_state.pop(k, None)
        st.rerun()

m = mv.base_map()
mv.add_network_stops(m, net.stops[net.stops["operator"].isin(chosen)])
mv.add_opencity(m, net.data.get("opencity"), show=show_oc)
legend = [(config.OPERATOR_COLORS[o], f"{o} stops", "dot") for o in chosen if o in config.OPERATOR_COLORS]
legend.append(("#1e3a8a", "BEST depot (OpenCity)", "dot"))
if show_oc:
    legend.append(("#f8fafc", "OpenCity stop", "dot"))

last = st.session_state.get("last_plan")
if route_pick != "(none)":
    pat = net.data["patterns"].set_index("route_id").loc[route_pick, "stop_ids"].split("|")
    pts = mv.add_route_pattern(m, net, route_pick, pat)
    mv.fit(m, net, pat)
    legend.append(("#f472b6", f"Route {net.route_label(route_pick)}", "line"))
elif show_plan and last is not None and last.path:
    if last.search is not None:
        mv.add_visited(m, net, list(last.search.visited_at)[:3000], name="Visited by algorithm")
        legend.append(("#64748b", "Visited by algorithm", "dot"))
    mv.add_plan(m, net, last)
    mv.fit(m, net, last.path)
    legend += [(mv.PATH_COLORS.get(last.algorithm, "#22d3ee"), "Final path stop / segment", "line"),
               ("#e2e8f0", "Walking transfer", "dash"), ("#22c55e", "Source", "dot"), ("#ef4444", "Destination", "dot")]
mv.add_legend(m, legend)
mv.finish(m)

out = st_folium(m, height=640, use_container_width=True, returned_objects=["last_object_clicked"], key="busmap")

clicked = (out or {}).get("last_object_clicked")
if clicked and clicked.get("lat") is not None:
    s = net.stops[net.stops["coord_valid"] & net.stops["served"]]
    d = (s["lat"] - clicked["lat"]) ** 2 + (s["lon"] - clicked["lng"]) ** 2
    row = s.loc[d.idxmin()]
    dist_m = haversine_km(clicked["lat"], clicked["lng"], row["lat"], row["lon"]) * 1000
    if dist_m < 60:
        st.markdown(f"**Selected stop:** {row['stop_name']} · {row['operator']} · `{row['stop_id']}` · "
                    f"routes {row['route_names'] or '—'}")
        b1, b2, _ = st.columns([1, 1, 3])
        if b1.button("Set as source", width="stretch"):
            ui.set_group("src", row["group_id"])
            st.toast(f"Source set to {row['stop_name']}")
        if b2.button("Set as destination", width="stretch"):
            ui.set_group("dst", row["group_id"])
            st.toast(f"Destination set to {row['stop_name']}")

if route_pick != "(none)":
    r = net.route_info[route_pick]
    st.caption(f"{r.agency_id} {r.route_short_name}: {r.route_long_name} · {r.n_trips} scheduled trips · "
               f"{len(pat)} stops on trip {net.data['patterns'].set_index('route_id').loc[route_pick, 'sample_trip_id']}")
ui.note("Segments join consecutive stops of real trips. The feed has no <code>shapes.txt</code>, so lines are "
        "straight between stops rather than following roads. Markers cluster when zoomed out; zoom in to see "
        "individual stops, hover for the name and click for details.")
