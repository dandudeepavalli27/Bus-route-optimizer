# 🚌 Mumbai Transport Corporation · RaahiRoute
### मुंबई परिवहन महामंडळ: Smart Mumbai City Bus Route Optimizer

**Smart Mumbai City Bus Route Optimizer Using BFS and Dijkstra's Shortest Path Algorithms**
BTech CSE (AI & ML) final-year project.

RaahiRoute turns a real GTFS timetable for the Mumbai Metropolitan Region into a directed graph and plans bus routes between stops. It uses **manually implemented** Breadth-First Search and Dijkstra's algorithm, animates both step by step on a real map, and compares their results.

> Timetable data only. RaahiRoute does **not** provide live bus tracking, live arrivals, real-time traffic or ticket booking.
>
> **Branding note:** *Mumbai Transport Corporation (MTC)* is a fictional brand created for this academic project. It is not affiliated with BEST, TMT, NMMT, KDMT, VVMT, MMRDA or the Government of Maharashtra. Fares shown are estimates, not tickets.

---

## 1. Objectives
1. Build a validated transport graph from real GTFS data. Edges come only from real trip sequences.
2. Implement BFS (fewest edges) and Dijkstra (least total weight) from scratch.
3. Visualise each algorithm step by step, using states recorded during the real run.
4. Compare the algorithms on the same query and explain why their results differ.
5. Validate stop locations against a second, independent dataset (OpenCity).
6. Report data quality openly, so that no record is silently discarded.

## 2. Features
| Page | What it does |
|---|---|
| 📊 Home Dashboard | Live statistics: stops, routes, trips, nodes, edges, components, data-quality status, charts |
| 🗺️ Interactive Bus Map | All 11,689 stops (clustered) from real coordinates, OpenCity depots layer, trace any of 2,171 routes, click a stop to set source/destination, legend, reset |
| 🧭 Route Planner | Source/destination pickers, 4 algorithms, metrics, **estimated fare + ticket-style fare card**, journey legs, Folium map, CSV export, **Google Maps / Apple Maps hand-off**, intercity hand-off |
| 🎫 Fare Centre | Journey fare for all 4 route options (cheapest highlighted), return trips, child fares, AC/non-AC, quick km calculator, fare-vs-distance charts, sources and status of every fare table |
| 🌊 BFS Visualizer | Play / Pause / Next / Previous / Reset / speed / steps-per-frame, FIFO queue, explored edges, local graph view, pseudocode, O(V+E) |
| ⚡ Dijkstra Visualizer | Priority queue, tentative distances, every relaxation (old → new), settled nodes, final path, O((V+E) log V) |
| ⚖️ Algorithm Comparison | Side-by-side table, 6 bar charts, overlaid map, auto-generated explanation, batch experiment on random pairs |
| 🗂️ Dataset Explorer | Files, columns, rows, missing values, duplicates, coordinate checks, searchable tables, OpenCity↔GTFS matching, quality report (CSV) |
| ℹ️ About | Graph-construction rules, algorithm table, honest scope, attribution |

### Beyond the minimum
- **Five city networks**: the feed covers BEST (Mumbai), TMT (Thane), NMMT (Navi Mumbai), KDMT (Kalyan-Dombivli) and VVMT (Vasai-Virar). Cross-city trips work through optional, explicitly labelled **walking-transfer edges**.
- **Transfer-aware Dijkstra**: a separate route-expanded graph whose nodes are (stop, route) pairs. It *really* minimises bus boardings. BFS and Dijkstra are never described as transfer-minimising.
- **Dijkstra on scheduled time**: the median travel minutes between consecutive stops, taken from `stop_times.txt`.
- **Stop groups**: same-name bays within 300 m form one choice, searched with multi-source BFS/Dijkstra.
- **Fare estimation** (`src/fares.py`, `data/fares.json`): one ticket per bus leg. BEST uses its official slab table (w.e.f. 9 May 2025: non-AC ₹10–60, AC ₹12–65 up to 50 km, +₹5 per further 5 km, children 5–12 half, daily pass ₹75). TMT AC and NMMT AC are *indicative* (interpolated from published anchor fares). Operators without a complete published table are estimated with BEST slabs as a clearly labelled *proxy*, which can be switched off.
- **Google Maps / Apple Maps deep links**: open the same trip, or any intercity trip, in those apps. Their results are clearly labelled as coming from Google/Apple.

## 3. Technology stack
Python 3.11 · Streamlit · Pandas · NumPy · PyArrow (cache) · Folium + streamlit-folium · Plotly · NetworkX (**tests only**, for independent verification) · Pytest. BFS, Dijkstra and Haversine are written by hand.

## 4. Datasets, attribution and licence
| Dataset | Role | Contents (as inspected) |
|---|---|---|
| **GTFS ZIP**, published by *BLRTransit* (`feed_info.txt`, valid 20 Nov 2026 – 19 May 2027) | **Primary** | agency (5), stops (11,689), routes (2,171), trips (105,072), stop_times (3,147,619), calendar (25 patterns), feed_info. **Not present:** shapes, calendar_dates, frequencies, transfers |
| **OpenCity: Mumbai BEST Bus Stops and Depots** (KML) | Supplementary | 6,243 stop placemarks + 24 depot placemarks; fields OBJECTID, BEST_BUS_S, ADDRESS, BUS_DEPOT_, WARD, contact columns |

- GTFS operator data © the respective transport undertakings (BEST, TMT, NMMT, KDMT, VVMT). Check the publisher (blrtransit.com) for the licence terms that apply to your use.
- OpenCity (opencity.in) publishes datasets under open licences. Confirm the exact licence on the dataset page before redistributing.
- Map tiles © Esri (World Dark/Light Gray Canvas) and © OpenStreetMap contributors.

## 5. Installation on Windows (step by step for beginners)

All commands go in the **VS Code terminal**. Open the project folder in VS Code (*File → Open Folder…*), then open a terminal with *Terminal → New Terminal*. It opens as **PowerShell**, in the project folder.

**Step 1: check Python (3.11 recommended)**
```powershell
py --version
```
If this fails, install Python 3.11 from python.org and tick **"Add python.exe to PATH"**.

**Step 2: create a virtual environment**
```powershell
py -3.11 -m venv .venv
```

**Step 3: activate it (PowerShell)**
```powershell
.\.venv\Scripts\Activate.ps1
```
If you see *"running scripts is disabled on this system"*, run this once and then activate again:
```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```
When activation works, the prompt starts with `(.venv)`.

**Step 4: install the packages**
```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

**Step 5: place the datasets**
```
Mumbai_Bus_Route_Optimizer/
└── data/
    ├── gtfs/       ← put the GTFS .zip here (any name ending in .zip)
    └── opencity/   ← put the OpenCity .kml here (optional)
```
The project already ships with a processed cache in `data/processed/`, so the app starts instantly. After changing the raw files, rebuild the cache (about 25 s):
```powershell
python -m scripts.preprocess
```

**Step 6: run the app**
```powershell
streamlit run app.py
```
Your browser opens at **http://localhost:8501**. To stop the app, press `Ctrl + C` in the terminal.

**Step 7: run the tests**
```powershell
python -m pytest -v
```

**Shortcut:** double-click `setup_windows.bat` once, then use `run_app.bat` (start the app) and `run_tests.bat` (run the tests).

### Troubleshooting
| Problem | Fix |
|---|---|
| `py` / `python` not recognised | Reinstall Python and tick *Add to PATH*, then restart VS Code |
| `Activate.ps1 cannot be loaded` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `ModuleNotFoundError: streamlit` | The venv is not active: run `.\.venv\Scripts\Activate.ps1`, then `pip install -r requirements.txt` |
| "Dataset problem: No GTFS ZIP…" | Put the `.zip` in `data\gtfs\`, then run `python -m scripts.preprocess` |
| Map area is blank or grey | Map tiles load from the internet. Check your connection or firewall. Markers and routes still show |
| Port 8501 already in use | `streamlit run app.py --server.port 8502` |
| `pip` fails building pandas/pyarrow | You are probably on Python 3.14+ or 32-bit Python. Install 64-bit Python 3.11 |

## 6. Algorithms and graph construction
**Graph construction** (`src/graph_builder.py`)
1. Nodes = GTFS stops.
2. A directed edge *u → v* exists only if some trip visits *u* and then *v* consecutively, ordered by `stop_sequence`.
3. Repeated (u, v) observations are merged into one edge. Metadata keeps the route set, the trip count, the Haversine distance and the median scheduled minutes.
4. Self-loops are dropped (560 found). Stops are never joined just because they are close.
5. Walking edges are optional, OFF by default, labelled `kind="walk"`, and drawn dashed.

**BFS** (`src/bfs.py`) uses a FIFO queue and level-order exploration. It returns the fewest-edges path. Time **O(V + E)**, space **O(V)**.

**Dijkstra** (`src/dijkstra.py`) uses a binary min-heap with lazy deletion. It returns the minimum total weight (km or minutes) and rejects negative weights. Time **O((V + E) log V)**, space **O(V + E)**.

**Transfer-aware Dijkstra** (`graph_builder.transfer_expanded_adj`) works on a graph with nodes *s* and *(s, route)*. Boarding costs 10,000 and riding costs km, so the result has the fewest boardings first, then the shortest distance.

## 7. Results (actual outputs; see `reports/`)
**200 random reachable stop pairs, seed 42** (`python -m scripts.run_benchmarks`)

| Metric | Value |
|---|---|
| Pairs where BFS's path is longer in km than Dijkstra's | 83.5 % |
| Mean extra distance of the BFS path | 2.72 km (max 46.3 km) |
| Mean extra edges of the Dijkstra path | 4.75 |
| Median run time: BFS / Dijkstra / transfer-aware | 1.77 ms / 3.16 ms / 34.1 ms |
| Mean bus boardings: BFS path / Dijkstra path / transfer-aware | 9.22 / 9.26 / **3.33** |
| Invariants held for all pairs | Dijkstra km ≤ BFS km; BFS edges ≤ Dijkstra edges; transfer-aware boardings ≤ both |

**Showcase query: Hutatma Chowk → Mumbai Central Depot**

| | BFS | Dijkstra (km) | Fewest boardings |
|---|---|---|---|
| Edges | 8 | 11 | 21 |
| Distance | 4.555 km | 4.477 km | 6.275 km |
| Boardings | 3 | 2 | 1 |

**Tests:** 68 passed (`reports/test_results.txt`).

## 8. Application screenshots
Captured in a sandbox without internet access, so the basemap is a plain dark placeholder. On your machine the map shows full street tiles. Replace these with your own screenshots before submission if you like.

| | |
|---|---|
| ![Dashboard](assets/screenshots/01_dashboard.png) | ![Bus map](assets/screenshots/02_bus_map.png) |
| ![Route planner](assets/screenshots/03_route_planner.png) | ![BFS](assets/screenshots/04_bfs_visualizer.png) |
| ![Dijkstra](assets/screenshots/05_dijkstra_visualizer.png) | ![Comparison](assets/screenshots/06_comparison.png) |
| ![Matching](assets/screenshots/07_dataset_explorer.png) | ![Quality](assets/screenshots/07b_quality.png) |
| ![Fare Centre](assets/screenshots/09_fare_centre.png) | ![Fare charts](assets/screenshots/09b_fare_charts.png) |

## 9. Folder structure
```
Mumbai_Bus_Route_Optimizer/
├── app.py                    # entry point (st.navigation, theme, logo)
├── requirements.txt          # pinned, tested on Python 3.11 (Windows wheels verified)
├── setup_windows.bat  run_app.bat  run_tests.bat
├── .streamlit/config.toml    # dark navy theme
├── data/
│   ├── gtfs/                 # GTFS ZIP (primary)
│   ├── opencity/             # OpenCity KML (supplementary)
│   ├── fares.json            # published fare tables + sources (edit to update fares)
│   └── processed/            # cached Parquet + meta.json (auto-built)
├── src/
│   ├── config.py             # paths, thresholds, branding
│   ├── data_loader.py        # safe ZIP/KML reading, encoding fallback
│   ├── data_validator.py     # coordinate/duplicate checks, quality report
│   ├── stop_matcher.py       # OpenCity ↔ GTFS matching (name + location)
│   ├── graph_builder.py      # edges, TransitGraph, walking & transfer graphs
│   ├── pipeline.py           # end-to-end processing + caching
│   ├── geo.py                # Haversine (manual)
│   ├── result.py             # SearchResult dataclass
│   ├── bfs.py                # manual BFS (+ recorded steps)
│   ├── dijkstra.py           # manual Dijkstra (+ recorded steps)
│   ├── route_planner.py      # Network, planning, edge cases, journey legs
│   ├── map_visualizer.py     # Folium maps
│   ├── algorithm_visualizer.py  # step animation (Plotly)
│   ├── metrics.py            # dashboard stats, comparison explanations
│   ├── fares.py              # fare engine (slabs, anchors, proxy, per-leg tickets)
│   ├── external_maps.py      # Google / Apple Maps deep links
│   └── ui.py                 # CSS, cards, stop pickers, cached loading
├── app_pages/                # the 9 Streamlit pages
├── tests/                    # 68 pytest tests (unit + real-data integration + fares)
├── scripts/                  # preprocess.py, run_benchmarks.py
├── reports/                  # test results, benchmark CSV/JSON, data-quality outputs
├── docs/                     # project report (DOCX), presentation (PPTX), viva Q&A
└── assets/                   # logo and screenshots
```
*Why `app_pages/` and not `pages/`?* Streamlit treats a folder called `pages/` as an old-style multipage app, which conflicts with the modern `st.navigation` sidebar used here.

## 10. Known limitations
- No `shapes.txt`: route lines are straight between stops, and distances are straight-line (Haversine), not road distance.
- The service calendar is not filtered by day or time. All 25 service patterns are merged into one network.
- Scheduled times are timetable medians. They are not live and include no waiting time.
- Operators share no stop IDs, so cross-city trips need the walking-transfer assumption.
- OpenCity covers BEST only, so TMT/NMMT/KDMT/VVMT stops cannot be cross-validated.
- Fares are estimates. Real fares follow operator fare stages along road distance. Only BEST has a complete published table here; TMT/NMMT AC are interpolated, and the rest use a BEST-slab proxy. Toll surcharges, luggage and passes beyond the BEST daily pass are not modelled. Update `data/fares.json` when fares change.
