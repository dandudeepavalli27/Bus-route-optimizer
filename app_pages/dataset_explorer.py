import pandas as pd
import plotly.express as px
import streamlit as st

from src import config, ui

net = ui.get_network()
ui.sidebar_settings()
d = net.data
meta = d["meta"]

ui.hero("Transparency first", "Dataset Explorer",
        "Inspect the raw files, columns, missing values, duplicates, coordinate checks and the OpenCity ↔ GTFS "
        "matching. Problem records are flagged and explained, never silently discarded.")


def search_table(df: pd.DataFrame, key: str, cols_filter: dict | None = None, height=420):
    if df is None:
        st.info("Not available in dataset.")
        return
    c = st.columns([3] + [2] * len(cols_filter or {}))
    q = c[0].text_input("Search (any column)", key=f"q_{key}", placeholder="type to filter…")
    view = df
    for i, (col, label) in enumerate((cols_filter or {}).items(), start=1):
        vals = sorted(view[col].dropna().astype(str).unique())
        pick = c[i].multiselect(label, vals, key=f"f_{key}_{col}")
        if pick:
            view = view[view[col].astype(str).isin(pick)]
    if q:
        mask = view.astype(str).apply(lambda s: s.str.contains(q, case=False, regex=False)).any(axis=1)
        view = view[mask]
    st.caption(f"{len(view):,} of {len(df):,} rows")
    st.dataframe(view.head(5000), width="stretch", height=height, hide_index=True)


tabs = st.tabs(["📁 Files", "🚏 GTFS stops", "🛣️ GTFS routes", "🧾 Trips & stop_times", "🏙️ OpenCity",
                "🔗 Matching", "✅ Quality report", "🕸️ Graph edges"])

with tabs[0]:
    st.markdown(f"**GTFS source:** `{meta['gtfs_source']}` ({meta['gtfs_kind']}) · "
                f"**OpenCity source:** `{meta.get('opencity_source')}` · processed {meta['processed_at']}")
    inv = pd.DataFrame(meta["file_inventory"])
    inv["size_MB"] = (inv["size_bytes"].fillna(0) / 1e6).round(2)
    inv["rows"] = inv["file"].map(lambda f: meta["profiles"].get(f, {}).get("rows"))
    inv["columns"] = inv["file"].map(lambda f: ", ".join(meta["profiles"].get(f, {}).get("columns", [])))
    inv["status"] = inv["present"].map({True: "✅ present", False: "— not in feed"})
    st.dataframe(inv[["file", "role", "status", "rows", "size_MB", "columns"]], hide_index=True,
                 width="stretch")
    ui.note("<b>Missing optional files:</b> shapes.txt (no road geometry → straight segments), "
            "calendar_dates.txt (no holiday exceptions), frequencies.txt and transfers.txt. The application "
            "works without them and states these limitations wherever relevant.")
    st.markdown("**Missing values and duplicate rows per GTFS file**")
    prof = [{"file": f, "rows": p.get("rows"), "duplicate_rows": p.get("duplicate_rows"),
             "missing_values": sum(p.get("missing_values", {}).values()), "encoding": p.get("encoding")}
            for f, p in meta["profiles"].items()]
    st.dataframe(pd.DataFrame(prof), hide_index=True, width="stretch")
    if d.get("agency") is not None:
        st.markdown("**agency.txt** (operators in the feed)")
        st.dataframe(d["agency"], hide_index=True, width="stretch")
    if d.get("feed_info") is not None:
        st.markdown("**feed_info.txt**")
        st.dataframe(d["feed_info"], hide_index=True, width="stretch")

with tabs[1]:
    s = d["stops"]
    k = st.columns(5)
    k[0].metric("Stop records", f"{len(s):,}")
    k[1].metric("Unique stop IDs", f"{s['stop_id'].nunique():,}")
    k[2].metric("Unique stop names", f"{s['stop_name'].nunique():,}")
    k[3].metric("Invalid coordinates", f"{(~s['coord_valid']).sum():,}")
    k[4].metric("Not served by trips", f"{(~s['served']).sum():,}")
    cols = ["stop_id", "stop_name", "stop_lat", "stop_lon", "operator", "n_routes", "n_trips", "route_names",
            "served", "coord_valid", "shares_coordinates", "group_id"] + (["opencity_match"] if "opencity_match" in s else [])
    search_table(s[cols], "stops", {"operator": "Operator", "served": "Served"})
    st.caption("stop_lat / stop_lon are the original strings from stops.txt; numeric copies are used for maths.")

with tabs[2]:
    r = d["routes"]
    k = st.columns(3)
    k[0].metric("Routes", f"{r['route_id'].nunique():,}")
    k[1].metric("route_type values", ", ".join(sorted(r["route_type"].astype(str).unique())) if "route_type" in r else "—")
    k[2].metric("Unique short names", f"{r['route_short_name'].nunique():,}")
    search_table(r, "routes", {"agency_id": "Operator"})

with tabs[3]:
    t = d["trips"]
    k = st.columns(3)
    k[0].metric("Trips", f"{len(t):,}")
    k[1].metric("Service patterns (calendar)", f"{t['service_id'].nunique():,}" if "service_id" in t else "—")
    k[2].metric("stop_times rows", f"{meta['graph_stats']['stop_times_rows']:,}")
    tc = t.merge(d["routes"][["route_id", "agency_id"]], on="route_id").groupby("agency_id").size().reset_index(name="trips")
    fig = px.bar(tc, x="agency_id", y="trips", color="agency_id", color_discrete_map=config.OPERATOR_COLORS,
                 title="Trips per operator")
    fig.update_layout(height=280, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(color="#cbd5e1"), showlegend=False)
    st.plotly_chart(fig, width="stretch")
    search_table(t, "trips", {"direction_id": "Direction"} if "direction_id" in t else None, height=320)
    st.markdown("**stop_times.txt** — first 2,000 rows (the full 3.1 M-row file is processed in the pipeline)")
    st.dataframe(d["stop_times_sample"], width="stretch", height=260, hide_index=True)
    if d.get("calendar") is not None:
        st.markdown("**calendar.txt**")
        st.dataframe(d["calendar"], width="stretch", hide_index=True)

with tabs[4]:
    oc = d.get("opencity")
    if oc is None:
        st.warning("OpenCity dataset not found in data/opencity/. The app runs on GTFS alone.")
    else:
        p = meta["opencity_profile"]
        k = st.columns(4)
        k[0].metric("Placemark records", f"{len(oc):,}")
        k[1].metric("Stop records", f"{p['records_by_layer'].get('stop', 0):,}")
        k[2].metric("Depot records", f"{p['records_by_layer'].get('depot', 0):,}")
        k[3].metric("Unique stop names", f"{oc.loc[oc.layer == 'stop', 'name'].nunique():,}")
        st.caption("Columns: " + ", ".join(p.get("columns", [])) + ". Constant contact columns (helpline, "
                   "Twitter, website, app links) are summarised rather than repeated: " +
                   "; ".join(f"{k}={v}" for k, v in p.get("constant_columns", {}).items()))
        search_table(oc, "oc", {"layer": "Layer"})

with tabs[5]:
    mt = d.get("matches")
    if mt is None:
        st.info("Matching statistics unavailable without the OpenCity dataset.")
    else:
        vc = mt["status"].value_counts().reset_index()
        vc.columns = ["status", "records"]
        a, b = st.columns([2, 3])
        with a:
            fig = px.pie(vc, names="status", values="records", hole=0.55, title="OpenCity → GTFS match status",
                         color_discrete_sequence=["#22d3ee", "#f59e0b", "#ef4444", "#a78bfa"])
            fig.update_layout(height=320, paper_bgcolor="rgba(0,0,0,0)", font=dict(color="#cbd5e1"))
            st.plotly_chart(fig, width="stretch")
        with b:
            gb = d["stops"][d["stops"]["operator"] == "BEST"]
            cover = gb["opencity_match"].mean() * 100 if "opencity_match" in gb else 0
            ui.note(f"<b>Method:</b> OpenCity OBJECTIDs are not GTFS IDs, so matching uses location + name. "
                    f"<b>matched</b> = a GTFS BEST stop within {config.MATCH_RADIUS_M} m with name similarity "
                    f"≥ {config.MATCH_NAME_SIMILARITY}; <b>location_only</b> = a GTFS stop within "
                    f"{config.COORD_ONLY_RADIUS_M} m but different name; <b>unmatched</b> = neither. "
                    f"Depots are facilities and are not matched. <br><b>{cover:.1f}%</b> of GTFS BEST stops are "
                    "confirmed by at least one OpenCity record. GTFS values are never overwritten.")
            dist = mt.loc[mt.status == "matched", "distance_m"]
            st.write(f"Matched pairs: median distance **{dist.median():.1f} m**, 95th percentile "
                     f"**{dist.quantile(0.95):.1f} m**.")
        view = st.radio("Show", ["matched", "location_only", "unmatched", "depot (not matched)", "all"], horizontal=True)
        sub = mt if view == "all" else mt[mt["status"] == view]
        search_table(sub, f"match_{view}")
        dups = mt[(mt.status == "matched") & mt["gtfs_stop_id"].duplicated(keep=False)].sort_values("gtfs_stop_id")
        with st.expander(f"GTFS stops matched by more than one OpenCity record ({dups['gtfs_stop_id'].nunique():,} stops)"):
            st.dataframe(dups, width="stretch", hide_index=True, height=300)
        b = d["stops"][(d["stops"]["operator"] == "BEST") & ~d["stops"].get("opencity_match", False)]
        with st.expander(f"GTFS BEST stops with no OpenCity match ({len(b):,})"):
            st.dataframe(b[["stop_id", "stop_name", "stop_lat", "stop_lon", "n_routes"]], width="stretch",
                         hide_index=True, height=300)

with tabs[6]:
    q = d["quality"].copy()
    q["severity"] = q["severity"].map({"info": "ℹ️ info", "warning": "⚠️ warning", "error": "⛔ error"})
    st.dataframe(q, hide_index=True, width="stretch", height=620)
    st.download_button("Download quality report (CSV)", d["quality"].to_csv(index=False).encode(),
                       "data_quality_report.csv", "text/csv")

with tabs[7]:
    e = d["edges"].copy()
    gs = meta["graph_stats"]
    k = st.columns(4)
    k[0].metric("Consecutive stop pairs", f"{gs['consecutive_pairs']:,}")
    k[1].metric("Unique directed edges", f"{gs['unique_directed_edges']:,}")
    k[2].metric("Self-loops dropped", f"{gs['self_loops_dropped']:,}")
    k[3].metric(f"Hops > {config.LONG_HOP_KM} km (flagged)", f"{gs['long_hops']:,}")
    e["u_name"] = e["u"].map(net.stop_index["stop_name"])
    e["v_name"] = e["v"].map(net.stop_index["stop_name"])
    e["long_hop"] = e["dist_km"] > config.LONG_HOP_KM
    search_table(e[["u", "u_name", "v", "v_name", "operator", "n_trips", "n_routes", "dist_km", "time_min",
                    "long_hop", "routes"]], "edges", {"operator": "Operator", "long_hop": "Long hop"})
