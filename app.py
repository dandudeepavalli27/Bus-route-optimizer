"""RaahiRoute — Smart Mumbai City Bus Route Optimizer (entry point).

Run from the project folder:
    streamlit run app.py
"""
import streamlit as st

from src import config
from src.ui import inject_css

st.set_page_config(page_title=f"{config.ORG_NAME} · {config.APP_NAME}", page_icon=str(config.ROOT_DIR / "assets" / "emblem.svg"),
                   layout="wide", initial_sidebar_state="expanded")
inject_css()

st.logo(str(config.ROOT_DIR / "assets" / "logo.svg"), size="large")

pages = {
    "Overview": [
        st.Page("app_pages/dashboard.py", title="Home Dashboard", icon="📊", default=True),
        st.Page("app_pages/bus_map.py", title="Interactive Bus Map", icon="🗺️"),
        st.Page("app_pages/route_planner.py", title="Route Planner", icon="🧭"),
        st.Page("app_pages/fare_centre.py", title="Fare Centre", icon="🎫"),
    ],
    "Algorithms": [
        st.Page("app_pages/bfs_visualizer.py", title="BFS Visualizer", icon="🌊"),
        st.Page("app_pages/dijkstra_visualizer.py", title="Dijkstra Visualizer", icon="⚡"),
        st.Page("app_pages/comparison.py", title="Algorithm Comparison", icon="⚖️"),
    ],
    "Data & Project": [
        st.Page("app_pages/dataset_explorer.py", title="Dataset Explorer", icon="🗂️"),
        st.Page("app_pages/about.py", title="About Project", icon="ℹ️"),
    ],
}
nav = st.navigation(pages, position="sidebar")
nav.run()

with st.sidebar:
    st.markdown("---")
    st.caption(f"**{config.ORG_NAME}** · {config.ORG_MARATHI}  \n{config.APP_NAME} — {config.APP_TAGLINE}")
    st.caption("Data: GTFS feed for BEST, TMT, NMMT, KDMT and VVMT (via BLRTransit) and OpenCity "
               "Mumbai BEST Bus Stops & Depots. Timetable data only — no live tracking.")
    st.caption(config.DISCLAIMER)
