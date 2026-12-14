import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import config, ui
from src.fares import CLASS_LABEL, STATUS_LABEL, anchor_fare, fare_for, journey_fare, load_fares, slab_fare
from src.route_planner import ALGO_SHORT

net = ui.get_network()
opts = ui.sidebar_settings()
F = load_fares()

ui.hero("Fares · tickets · passes", "Fare Centre",
        "Estimate what a journey costs on BEST, TMT, NMMT, KDMT and VVMT. The GTFS feed has no fare files, so "
        "fares come from published fare charts stored in <code>data/fares.json</code>, each labelled "
        "<b>official</b>, <b>indicative</b> or <b>proxy</b>.")

tab_trip, tab_calc, tab_chart, tab_src = st.tabs(["🎫  Journey fare", "🧮  Quick calculator", "📈  Fare charts",
                                                  "📚  Sources & status"])

with tab_trip:
    c1, c2 = st.columns(2)
    with c1:
        src = ui.stop_picker(net, "src", "Source stop", default_name="Hutatma Chowk")
    with c2:
        dst = ui.stop_picker(net, "dst", "Destination stop", default_name="Mumbai Central Depot")
    fopts = ui.fare_settings()
    rt = st.toggle("Return journey (×2)", key="fare_return")
    plans = {a: net.plan(src, dst, a, **opts) for a in ALGO_SHORT}
    rows = []
    for a, p in plans.items():
        jf = journey_fare(net, p, **fopts) if p.path else None
        tot = None if jf is None or jf.total is None else jf.total * (2 if rt else 1)
        rows.append({"Route option": ALGO_SHORT[a], "Boardings": p.metrics.get("boardings"),
                     "Distance (km)": None if p.metrics.get("distance_km") is None else round(p.metrics["distance_km"], 2),
                     "Sched. time (min)": None if p.metrics.get("sched_time_min") is None else round(p.metrics["sched_time_min"]),
                     "Estimated fare (₹)": tot, "Fare basis": STATUS_LABEL.get(jf.worst_status, "") if jf else "",
                     "_a": a})
    df = pd.DataFrame(rows)
    ok = df.dropna(subset=["Estimated fare (₹)"])
    if ok.empty:
        st.error(plans["bfs"].message)
    else:
        cheapest = ok.sort_values(["Estimated fare (₹)", "Boardings"]).iloc[0]
        left, right = st.columns([3, 2])
        with right:
            best_plan = plans[cheapest["_a"]]
            ui.render_ticket(net, best_plan, journey_fare(net, best_plan, **fopts), fopts,
                             title="CHEAPEST OPTION" + (" · ONE WAY" if rt else ""))
        with left:
            st.markdown(f"#### Cheapest option: **{cheapest['Route option']}** — ₹{cheapest['Estimated fare (₹)']:g}"
                        + (" (return)" if rt else ""))
            st.dataframe(df.drop(columns="_a"), hide_index=True, width="stretch")
            ui.note("Every boarding buys a new ticket, so a route with fewer bus changes is often cheaper even when it "
                    "is a little longer. That is why the transfer-aware search usually wins on fare.")
            best_total = sum(l.fare for l in journey_fare(net, best_plan, **fopts).legs
                             if l.operator == "BEST" and l.fare) * (2 if rt else 1)
            daily = F["operators"]["BEST"].get("daily_pass")
            if daily and best_total >= daily:
                st.info(f"BEST fares on this trip add up to ₹{best_total:g}, which is at least the BEST daily pass price "
                        f"(₹{daily}). A daily pass may be cheaper; check its conditions with BEST.")

with tab_calc:
    a, b, c, d = st.columns(4)
    op = a.selectbox("Operator", list(F["operators"]), key="qc_op")
    cls = b.radio("Bus type", ["non_ac", "ac"], format_func=CLASS_LABEL.get, horizontal=True, key="qc_cls")
    km = c.number_input("Distance (km)", 0.1, 120.0, 7.5, 0.5, key="qc_km")
    pax = d.radio("Passenger", ["adult", "child"], horizontal=True, key="qc_pax",
                  format_func=lambda x: "Adult" if x == "adult" else "Child (5–12)")
    proxy = st.toggle("Use BEST slabs as proxy when no table exists", True, key="qc_proxy")
    fare, status, note = fare_for(op, cls, km, pax, proxy)
    k = st.columns(3)
    with k[0]:
        ui.card("Estimated fare", "—" if fare is None else f"₹{fare:g}", f"{op} · {CLASS_LABEL[cls]} · {km:g} km")
    with k[1]:
        ui.card("Fare basis", STATUS_LABEL.get(status, status), F["operators"][op]["name"])
    with k[2]:
        ui.card("Per km", "—" if not fare else f"₹{fare / km:.2f}", "average for this distance")
    if note:
        ui.note(note)

with tab_chart:
    kms = [x / 2 for x in range(1, 121)]
    fig = go.Figure()
    styles = {("BEST", "non_ac"): ("#22d3ee", "solid"), ("BEST", "ac"): ("#3b82f6", "solid"),
              ("NMMT", "ac"): ("#34d399", "dash"), ("TMT", "ac"): ("#a78bfa", "dash")}
    for (o, cl), (col, dash) in styles.items():
        t = F["operators"][o]["classes"][cl]
        ys = [slab_fare(t, x) if "slabs" in t else anchor_fare(t, x) for x in kms]
        fig.add_trace(go.Scatter(x=kms, y=ys, mode="lines", line=dict(color=col, dash=dash, width=3, shape="hv"),
                                 name=f"{o} {CLASS_LABEL[cl]} ({t['status']})"))
    fig.update_layout(title="Fare vs distance (solid = official table, dashed = indicative)", height=460,
                      xaxis_title="Distance (km)", yaxis_title="Fare (₹)", paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(color="#cbd5e1"),
                      legend=dict(bgcolor="rgba(7,15,31,0.8)"))
    fig.update_xaxes(gridcolor="#1e3a66")
    fig.update_yaxes(gridcolor="#1e3a66")
    st.plotly_chart(fig, width="stretch")
    best = F["operators"]["BEST"]["classes"]
    tbl = pd.DataFrame({"Up to (km)": [s[0] for s in best["non_ac"]["slabs"]],
                        "BEST Non-AC (₹)": [s[1] for s in best["non_ac"]["slabs"]],
                        "BEST AC (₹)": [s[1] for s in best["ac"]["slabs"]]})
    st.markdown(f"**BEST fare chart** (effective {F['operators']['BEST']['effective']}). Beyond 50 km: +₹5 per 5 km. "
                f"Children 5–12 pay half. Daily pass ₹{F['operators']['BEST']['daily_pass']}.")
    st.dataframe(tbl, hide_index=True, width="stretch")

with tab_src:
    rows = []
    for o, info in F["operators"].items():
        for cl in ("non_ac", "ac"):
            t = info["classes"].get(cl, {"status": "unavailable"})
            rows.append({"Operator": o, "Bus type": CLASS_LABEL[cl], "Status": STATUS_LABEL[t["status"]],
                         "Details": t.get("note", "Full slab table" if t["status"] == "official" else "")})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    for o, info in F["operators"].items():
        st.markdown(f"**{o} — {info['name']}:** " + "; ".join(info.get("sources", [])))
    ui.note(f"Fare tables were last reviewed on {F['last_reviewed']}. To update a fare, edit "
            "<code>data/fares.json</code>. No restart of the data pipeline is needed. Toll surcharges, luggage and "
            "special services are not modelled. " + config.DISCLAIMER)
