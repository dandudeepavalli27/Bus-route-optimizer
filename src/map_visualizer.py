"""Interactive Folium maps of the real network, routes and search states.

Route segments are drawn as straight lines between consecutive stops because
the GTFS feed has no shapes.txt (no road geometry). Every segment drawn is an
edge that exists in the graph (bus trip sequence or labelled walking edge).
"""
from __future__ import annotations

import html

import folium
from branca.element import Element, MacroElement, Template
from folium.plugins import FastMarkerCluster, Fullscreen, MiniMap

from . import config

MUMBAI_CENTER = (19.08, 72.90)
CLUSTER_CSS = """<style>
.marker-cluster-small, .marker-cluster-medium, .marker-cluster-large { background-color: rgba(34,211,238,0.25) !important; }
.marker-cluster-small div { background-color: rgba(34,211,238,0.75) !important; }
.marker-cluster-medium div { background-color: rgba(59,130,246,0.80) !important; }
.marker-cluster-large div { background-color: rgba(129,140,248,0.85) !important; }
.marker-cluster div span { color: #04111f; font-weight: 700; font-family: Inter, sans-serif; }
.leaflet-container { background: #111418; }
</style>"""
PATH_COLORS = {"bfs": "#f59e0b", "dijkstra_dist": "#22d3ee", "dijkstra_time": "#a78bfa", "transfer": "#34d399"}


def base_map(center=MUMBAI_CENTER, zoom=11, height_hint=None) -> folium.Map:
    m = folium.Map(location=center, zoom_start=zoom, tiles=None, control_scale=True, prefer_canvas=True)
    folium.TileLayer(config.DARK_TILES, name="Dark (Esri)", attr=config.DARK_TILES_ATTR, max_zoom=19,
                     max_native_zoom=16).add_to(m)
    folium.TileLayer(config.LIGHT_TILES, name="Light (Esri)", attr=config.DARK_TILES_ATTR, max_zoom=19,
                     max_native_zoom=16).add_to(m)
    folium.TileLayer("OpenStreetMap", name="OpenStreetMap").add_to(m)
    Fullscreen(position="topright").add_to(m)
    MiniMap(toggle_display=True, position="bottomleft",
            tile_layer=folium.TileLayer(config.DARK_TILES, attr=config.DARK_TILES_ATTR)).add_to(m)
    m.get_root().header.add_child(Element(CLUSTER_CSS))
    return m


def add_network_stops(m, stops, name="GTFS bus stops", show=True):
    """Clustered markers for thousands of stops (rendered client-side, fast)."""
    s = stops[stops["coord_valid"]]
    data = [[float(r.lat), float(r.lon), html.escape(f"{r.stop_name}"),
             config.OPERATOR_COLORS.get(r.operator, "#e2e8f0"), r.operator, r.stop_id,
             html.escape(r.route_names or "—"), int(r.n_trips)]
            for r in s.itertuples(index=False)]
    callback = """
    function (row) {
        var m = L.circleMarker(new L.LatLng(row[0], row[1]),
            {radius: 5, color: row[3], fillColor: row[3], fillOpacity: 0.85, weight: 1});
        m.bindTooltip('<b>' + row[2] + '</b><br>' + row[4] + ' · ' + row[5]);
        m.bindPopup('<b>' + row[2] + '</b><br>Operator: ' + row[4] + '<br>Stop ID: ' + row[5] +
                    '<br>Routes: ' + row[6] + '<br>Scheduled trips (all service days): ' + row[7]);
        return m;
    }"""
    fg = folium.FeatureGroup(name=name, show=show)
    FastMarkerCluster(data, callback=callback, options={"disableClusteringAtZoom": 16,
                                                        "chunkedLoading": True}).add_to(fg)
    fg.add_to(m)
    return m


def add_opencity(m, opencity, show=False):
    if opencity is None:
        return m
    stops = opencity[(opencity["layer"] == "stop") & opencity["lat"].notna()]
    data = [[float(r.lat), float(r.lon), html.escape(str(r.name)), str(r.oc_key)] for r in stops.itertuples(index=False)]
    cb = """function (row) { var m = L.circleMarker(new L.LatLng(row[0], row[1]),
            {radius: 4, color: '#f8fafc', fillColor:'#f8fafc', fillOpacity: 0.6, weight: 1});
            m.bindTooltip('OpenCity: ' + row[2] + ' (' + row[3] + ')'); return m; }"""
    fg = folium.FeatureGroup(name="OpenCity stops (supplementary)", show=show)
    FastMarkerCluster(data, callback=cb).add_to(fg)
    fg.add_to(m)
    dep = opencity[opencity["layer"] == "depot"]
    fg2 = folium.FeatureGroup(name="BEST depots (OpenCity)", show=True)
    for r in dep.itertuples(index=False):
        addr = getattr(r, "ADDRESS", "") or ""
        folium.Marker([r.lat, r.lon], tooltip=f"Depot: {r.name}",
                      popup=folium.Popup(f"<b>{html.escape(str(r.name))}</b><br>{html.escape(str(addr))}", max_width=260),
                      icon=folium.Icon(color="darkblue", icon="bus", prefix="fa")).add_to(fg2)
    fg2.add_to(m)
    return m


def add_visited(m, net, nodes, name="Visited by algorithm", color="#64748b", limit=4000):
    fg = folium.FeatureGroup(name=name, show=True)
    for n in list(nodes)[:limit]:
        nd = net.graph.nodes.get(n[0] if isinstance(n, tuple) else n)
        if nd and nd["lat"] is not None:
            folium.CircleMarker([nd["lat"], nd["lon"]], radius=2.5, color=color, fill=True,
                                fill_opacity=0.6, weight=0, tooltip=nd["name"]).add_to(fg)
    fg.add_to(m)


def add_plan(m, net, plan, color=None, name=None, show_stops=True, offset=0.0):
    """Draw a planned route: legs as coloured polylines, stops in order, start/end pins."""
    if not plan or not plan.path:
        return m
    color = color or PATH_COLORS.get(plan.algorithm, "#22d3ee")
    fg = folium.FeatureGroup(name=name or f"Route — {plan.metrics.get('algorithm', '')}", show=True)
    for li, lg in enumerate(plan.legs, start=1):
        pts = [(net.graph.nodes[s]["lat"] + offset, net.graph.nodes[s]["lon"] + offset) for s in lg.stops
               if net.graph.nodes[s]["lat"] is not None]
        if len(pts) < 2:
            continue
        routes = ", ".join(dict.fromkeys(net.route_label(r) for r in lg.route_ids[:4]))
        tip = f"Leg {li}: {routes} — {net.name(lg.start)} → {net.name(lg.end)} ({len(lg.stops) - 1} edges)"
        if lg.kind == "walk":
            folium.PolyLine(pts, color="#e2e8f0", weight=4, opacity=0.9, dash_array="6 8", tooltip=tip).add_to(fg)
        else:
            folium.PolyLine(pts, color="#020617", weight=9, opacity=0.6).add_to(fg)
            folium.PolyLine(pts, color=color, weight=5, opacity=0.95, tooltip=tip).add_to(fg)
    if show_stops:
        for i, s in enumerate(plan.path):
            nd = net.graph.nodes[s]
            if nd["lat"] is None:
                continue
            folium.CircleMarker([nd["lat"] + offset, nd["lon"] + offset], radius=4, color="#f8fafc", weight=1.5,
                                fill=True, fill_color=color, fill_opacity=1,
                                tooltip=f"#{i} {nd['name']} ({s})").add_to(fg)
    a, b = net.graph.nodes[plan.path[0]], net.graph.nodes[plan.path[-1]]
    if a["lat"] is not None:
        folium.Marker([a["lat"], a["lon"]], tooltip=f"Source: {a['name']}",
                      icon=folium.Icon(color="green", icon="play", prefix="fa")).add_to(fg)
    if b["lat"] is not None:
        folium.Marker([b["lat"], b["lon"]], tooltip=f"Destination: {b['name']}",
                      icon=folium.Icon(color="red", icon="flag-checkered", prefix="fa")).add_to(fg)
    fg.add_to(m)
    return m


def add_endpoints(m, net, sources, targets):
    for ids, col, icon, lab in ((sources, "green", "play", "Source"), (targets, "red", "flag-checkered", "Destination")):
        for s in ids[:20]:
            nd = net.graph.nodes.get(s)
            if nd and nd["lat"] is not None:
                folium.Marker([nd["lat"], nd["lon"]], tooltip=f"{lab}: {nd['name']} ({s})",
                              icon=folium.Icon(color=col, icon=icon, prefix="fa")).add_to(m)


def add_route_pattern(m, net, route_id, pattern_ids, color="#f472b6"):
    pts, names = [], []
    for s in pattern_ids:
        nd = net.graph.nodes.get(s)
        if nd and nd["lat"] is not None:
            pts.append((nd["lat"], nd["lon"]))
            names.append(nd["name"])
    fg = folium.FeatureGroup(name=f"Route {net.route_label(route_id)}", show=True)
    if len(pts) >= 2:
        folium.PolyLine(pts, color=color, weight=5, opacity=0.95,
                        tooltip=f"{net.route_label(route_id)} — {net.route_long(route_id)}").add_to(fg)
    for i, (p, nm) in enumerate(zip(pts, names), start=1):
        folium.CircleMarker(p, radius=4, color="#fff", weight=1, fill=True, fill_color=color, fill_opacity=1,
                            tooltip=f"{i}. {nm}").add_to(fg)
    fg.add_to(m)
    return pts


def fit(m, net, nodes, pad=0.01):
    pts = [(net.graph.nodes[n]["lat"], net.graph.nodes[n]["lon"]) for n in nodes
           if n in net.graph.nodes and net.graph.nodes[n]["lat"] is not None]
    if pts:
        lats, lons = [p[0] for p in pts], [p[1] for p in pts]
        m.fit_bounds([[min(lats) - pad, min(lons) - pad], [max(lats) + pad, max(lons) + pad]])


def add_legend(m, items: list[tuple[str, str, str]], title="Legend"):
    """items: (color, label, style) where style in {'dot','line','dash'}."""
    rows = []
    for color, label, style in items:
        if style == "line":
            sw = f"<span style='display:inline-block;width:22px;height:4px;background:{color};margin-right:8px;vertical-align:middle;border-radius:2px'></span>"
        elif style == "dash":
            sw = f"<span style='display:inline-block;width:22px;border-top:3px dashed {color};margin-right:8px;vertical-align:middle'></span>"
        else:
            sw = f"<span style='display:inline-block;width:11px;height:11px;background:{color};border-radius:50%;margin-right:8px;vertical-align:middle'></span>"
        rows.append(f"<div style='margin:3px 0'>{sw}{html.escape(label)}</div>")
    tpl = """{% macro html(this, kwargs) %}
    <div style="position: fixed; bottom: 28px; right: 14px; z-index: 9999; background: rgba(7,15,31,0.92);
                color: #e2e8f0; padding: 10px 14px; border-radius: 12px; border: 1px solid #1e3a66;
                font: 12px Inter, sans-serif; box-shadow: 0 6px 24px rgba(0,0,0,.4);">
      <div style="font-weight:700;margin-bottom:4px;color:#22d3ee">""" + html.escape(title) + """</div>
      """ + "".join(rows) + """
    </div>{% endmacro %}"""
    el = MacroElement()
    el._template = Template(tpl)
    m.get_root().add_child(el)
    return m


def finish(m):
    folium.LayerControl(collapsed=True).add_to(m)
    return m
