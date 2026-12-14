import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from src import map_visualizer as mv, ui
from src.fares import journey_fare
from src.external_maps import apple_maps_url, google_maps_url
from src.route_planner import ALGO_SHORT, ALGORITHMS

net = ui.get_network()
opts = ui.sidebar_settings()

ui.hero("Plan a journey · estimate the fare", "Route Planner",
        "Pick two stops, choose an algorithm and get the stop sequence, bus legs and map. "
        "Works across BEST, Thane (TMT), Navi Mumbai (NMMT), Kalyan-Dombivli (KDMT) and Vasai-Virar (VVMT) "
        "networks — cross-city trips use the optional walking transfers.")

tab_plan, tab_ext = st.tabs(["🧭  Plan on the bus network", "🌐  Beyond the network — Google / Apple Maps"])

with tab_plan:
    c1, c2 = st.columns(2)
    with c1:
        src = ui.stop_picker(net, "src", "Source stop", default_name="Hutatma Chowk")
    with c2:
        dst = ui.stop_picker(net, "dst", "Destination stop", default_name="Mumbai Central Depot")
    a1, a2, a3 = st.columns([4, 1.2, 1.2])
    with a1:
        algo = st.radio("Algorithm", list(ALGORITHMS), format_func=lambda k: ALGORITHMS[k], horizontal=True,
                        key="planner_algo")
    with a2:
        st.write("")
        go = st.button("🔍 Find route", type="primary", width="stretch")
    with a3:
        st.write("")
        if st.button("⇅ Swap", width="stretch"):
            s, d = st.session_state.get("sel_src"), st.session_state.get("sel_dst")
            ui.set_group("src", d)
            ui.set_group("dst", s)
            st.rerun()

    with st.expander("💳  Fare options", expanded=False):
        fopts = ui.fare_settings()

    if opts["walk"]:
        ui.note(f"Walking transfers ON: explicit walk edges up to {opts['radius_m']} m "
                f"{'between different operators only' if opts['cross_operator_only'] else 'between any nearby stops'}. "
                "Walks are drawn dashed and counted as edges.")

    params = (tuple(src), tuple(dst), algo, tuple(sorted(opts.items())))
    if go or st.session_state.get("planner_params") == params:
        if go or "planner_plan" not in st.session_state:
            st.session_state["planner_plan"] = net.plan(src, dst, algo, **opts)
            st.session_state["planner_params"] = params
        plan = st.session_state["planner_plan"]
        st.session_state["last_plan"] = plan
        m = plan.metrics

        if plan.status == "invalid":
            st.error(plan.message)
        elif plan.status == "no_path":
            st.error("**No route found.** " + plan.message)
            st.caption("No path is invented: an edge exists only where a GTFS trip actually runs between two stops.")
        else:
            if plan.status == "same":
                st.info(plan.message)
            else:
                st.success(f"**{ALGO_SHORT[algo]}:** {plan.message}")
            jf = journey_fare(net, plan, **fopts)
            fare_txt = "—" if jf.total is None else f"₹{jf.total:g}"
            k = st.columns(6)
            k[0].metric("Stops on path", ui.fmt(m["n_stops"]))
            k[1].metric("Graph edges", ui.fmt(m["n_edges"]))
            k[2].metric("Distance (straight-line)", ui.fmt(m["distance_km"], 2, " km"))
            k[3].metric("Scheduled time", ui.fmt(m["sched_time_min"], 0, " min"))
            k[4].metric("Bus boardings", ui.fmt(m["boardings"]))
            k[5].metric("Estimated fare", fare_txt, help="Sum of one ticket per bus leg. See the fare card for "
                                                       "each leg's table status.")
            k = st.columns(6)
            k[0].metric("Run time", ui.fmt(m["time_ms"], 2, " ms"))
            k[1].metric("Visited nodes", ui.fmt(m["visited_nodes"]))
            k[2].metric("Discovered nodes", ui.fmt(m["discovered_nodes"]))
            k[3].metric("Explored edges", ui.fmt(m["edges_explored"]))
            k[4].metric("Peak queue size", ui.fmt(m["queue_peak"]))
            k[5].metric("Walk edges", ui.fmt(m["walk_edges"]))
            if algo == "transfer":
                st.caption("Visited/explored counts for the transfer-aware search refer to the route-expanded "
                           "graph (stop and stop-route states), so they are not directly comparable with BFS.")

            left, right = st.columns([3, 2])
            with left:
                mm = mv.base_map()
                if plan.search is not None:
                    mv.add_visited(mm, net, list(plan.search.visited_at)[:3000])
                mv.add_plan(mm, net, plan)
                mv.fit(mm, net, plan.path)
                mv.add_legend(mm, [("#64748b", "Visited by algorithm", "dot"),
                                   (mv.PATH_COLORS[algo], "Final path", "line"),
                                   ("#e2e8f0", "Walking transfer", "dash"),
                                   ("#22c55e", "Source", "dot"), ("#ef4444", "Destination", "dot")])
                mv.finish(mm)
                st_folium(mm, height=560, use_container_width=True, returned_objects=[], key="planner_map")
            with right:
                ui.render_ticket(net, plan, jf, fopts)
                st.markdown("#### Journey legs")
                st.caption("The path split into the fewest single-route legs (any listed route rides the whole leg).")
                ui.render_legs(net, plan)
                a = net.graph.nodes[plan.path[0]]
                b = net.graph.nodes[plan.path[-1]]
                if a["lat"] is not None and b["lat"] is not None:
                    st.markdown("#### Open this trip elsewhere")
                    l1, l2 = st.columns(2)
                    l1.link_button("Google Maps (transit)", google_maps_url((a["lat"], a["lon"]), (b["lat"], b["lon"])),
                                   width="stretch")
                    l2.link_button("Apple Maps (transit)", apple_maps_url((a["lat"], a["lon"]), (b["lat"], b["lon"])),
                                   width="stretch")
                    st.caption("Opens the external service with the same two stops. Its suggestions come from "
                               "Google/Apple, not from this app.")

            with st.expander(f"Ordered list of all {len(plan.path)} stops", expanded=False):
                g = net.get_graph(**opts)
                rows = []
                cum = 0.0
                for i, s in enumerate(plan.path):
                    if i:
                        e = g.meta[(plan.path[i - 1], s)]
                        cum += e["dist_km"] or 0
                    nd = net.graph.nodes[s]
                    rows.append({"#": i, "Stop": nd["name"], "Stop ID": s, "Operator": nd["operator"],
                                 "Cumulative km": round(cum, 3),
                                 "Edge type": "" if i == 0 else g.meta[(plan.path[i - 1], s)]["kind"],
                                 "Lat": nd["lat"], "Lon": nd["lon"]})
                df = pd.DataFrame(rows)
                st.dataframe(df, hide_index=True, width="stretch")
                st.download_button("Download path as CSV", df.to_csv(index=False).encode(), "route.csv", "text/csv")
    else:
        st.info("Choose stops and press **Find route**.")

with tab_ext:
    st.markdown("#### Intercity or any address — hand off to a full maps service")
    ui.note("This app's own routing covers only the five bus networks in the GTFS feed. For trips between "
            "cities (e.g. Mumbai → Pune) or to any address, these buttons open Google Maps or Apple Maps with "
            "your origin and destination filled in. Routes and timings there are computed by those services, "
            "need internet, and are not part of this project's algorithms.")
    e1, e2, e3 = st.columns([3, 3, 2])
    o = e1.text_input("From (place or address)", "Chhatrapati Shivaji Maharaj Terminus, Mumbai")
    d = e2.text_input("To (place or address)", "Pune Railway Station, Pune")
    mode = e3.selectbox("Mode", ["transit", "driving", "walking"])
    if o.strip() and d.strip():
        b1, b2 = st.columns(2)
        b1.link_button(f"Open in Google Maps ({mode})", google_maps_url(o, d, mode), width="stretch")
        b2.link_button(f"Open in Apple Maps ({mode})", apple_maps_url(o, d, mode), width="stretch")
