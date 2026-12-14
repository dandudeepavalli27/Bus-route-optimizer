import streamlit as st

from src import config, ui

ui.sidebar_settings()
ui.hero("BTech CSE (AI & ML) · Final-year project", f"{config.ORG_NAME} · {config.APP_NAME}", config.PROJECT_TITLE)
ui.note(f"<b>About the brand.</b> {config.DISCLAIMER}")

a, b = st.columns([3, 2])
with a:
    st.markdown("""
### What this project does
RaahiRoute turns a real GTFS timetable for the Mumbai Metropolitan Region into a directed graph and finds bus
routes between stops using **manually implemented** Breadth-First Search and Dijkstra's algorithm. It
visualises both algorithms step by step and compares their results on the same query.

### Graph construction (exact rules)
1. **Nodes** = GTFS stops (`stop_id`).
2. **Directed edge u → v** only if some trip in `stop_times.txt` visits *u* and then *v* consecutively
   (sorted by `stop_sequence`). No edge is created just because two stops are close.
3. Repeated observations of the same (u, v) are **merged into one edge**; metadata keeps the set of routes,
   number of trips, Haversine distance and median scheduled minutes.
4. Self-loops (same stop listed twice in a row) are dropped and counted.
5. **Walking transfers** are optional, OFF by default, drawn dashed, and labelled `kind = walk`.
6. **Stop groups**: same-name stops within 300 m are offered as one choice; the search then starts from all of
   them at once (multi-source, equivalent to a virtual super-source with zero-cost edges).

### Algorithms
| | BFS | Dijkstra | Transfer-aware Dijkstra |
|---|---|---|---|
| Graph | unweighted | weighted, w ≥ 0 | route-expanded graph |
| Minimises | number of edges | total km or scheduled minutes | boardings, then km |
| Data structure | FIFO queue | binary min-heap | binary min-heap |
| Time | O(V + E) | O((V + E) log V) | O((V' + E') log V') |

BFS does **not** minimise distance or transfers; Dijkstra does **not** minimise the number of stops.
The transfer-aware search is a separate graph in which each (stop, route) pair is a node and boarding a
route costs a large penalty, so it really does minimise bus boardings.
""")
with b:
    st.markdown("### Honest scope")
    st.markdown("""
- ✅ Real GTFS timetable graph (5 operators)
- ✅ Real stop coordinates on an interactive map
- ✅ Scheduled times from `stop_times.txt`
- ❌ No live bus tracking or live arrivals
- ❌ No real-time traffic
- ❌ No ticket booking
- ⚠️ No `shapes.txt` → lines are straight between stops; distances are straight-line, not road distance
- ⚠️ Timetable dates are not filtered by day of week (all service patterns are combined)
- 🌐 Google / Apple Maps buttons only *open* those services; their results are not ours
- 🎫 Fares are **estimates** from published fare charts (`data/fares.json`): BEST = official table (w.e.f. 9 May 2025);
  TMT/NMMT AC = indicative (interpolated anchors); others = BEST-slab proxy when enabled
""")
    st.markdown("### Dataset attribution")
    st.markdown("""
**GTFS feed** — published by *BLRTransit* (feed_info.txt, valid 20 Nov 2026 – 19 May 2027), covering
BEST, TMT, NMMT, KDMT and VVMT bus services. Original operator data © the respective transport undertakings.
Please check the publisher (blrtransit.com) for the licence terms that apply to your use.

**Mumbai BEST Bus Stops and Depots** — OpenCity (opencity.in), KML layer `mumbai-best-stops.kml`.
OpenCity publishes its datasets under open licences (commonly ODbL / CC BY); verify the licence on the
dataset's page before redistribution.

**Map tiles** — © Esri (World Dark/Light Gray Canvas), © OpenStreetMap contributors.
""")
    st.markdown("### Tech stack")
    st.markdown("Python 3.11 · Streamlit · Pandas · NumPy · Folium + streamlit-folium · Plotly · NetworkX "
                "(tests only) · Pytest")
