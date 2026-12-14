"""Central configuration: paths, branding and tunable constants.

Change APP_NAME / APP_TAGLINE here to rebrand the whole application.
"""
from __future__ import annotations

from pathlib import Path

ORG_NAME = "Mumbai Transport Corporation"
ORG_SHORT = "MTC"
ORG_MARATHI = "मुंबई परिवहन महामंडळ"
ORG_MOTTO = "One region · five networks · every route"
APP_NAME = "RaahiRoute"            # the journey-planner product of the (fictional) corporation
APP_TAGLINE = "Smart Mumbai City Bus Route Optimizer"
DISCLAIMER = ("Mumbai Transport Corporation (MTC) is a fictional brand created for this academic project. "
              "It is not affiliated with BEST, TMT, NMMT, KDMT, VVMT, MMRDA or the Government of Maharashtra. "
              "Fares shown are estimates, not tickets.")
PROJECT_TITLE = (
    "Smart Mumbai City Bus Route Optimizer Using BFS and "
    "Dijkstra's Shortest Path Algorithms"
)

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
GTFS_DIR = DATA_DIR / "gtfs"
OPENCITY_DIR = DATA_DIR / "opencity"
PROCESSED_DIR = DATA_DIR / "processed"
REPORTS_DIR = ROOT_DIR / "reports"

# GTFS files defined by the specification that we look for.
GTFS_REQUIRED_FILES = ["stops.txt", "routes.txt", "trips.txt", "stop_times.txt"]
GTFS_OPTIONAL_FILES = [
    "agency.txt", "calendar.txt", "calendar_dates.txt", "shapes.txt",
    "feed_info.txt", "frequencies.txt", "transfers.txt",
]
GTFS_REQUIRED_COLUMNS = {
    "stops.txt": ["stop_id", "stop_name", "stop_lat", "stop_lon"],
    "routes.txt": ["route_id", "route_short_name", "route_long_name"],
    "trips.txt": ["route_id", "trip_id"],
    "stop_times.txt": ["trip_id", "stop_id", "stop_sequence"],
}

# Generous bounding box for the Mumbai Metropolitan Region (MMR).
# Used only to *flag* suspicious coordinates, never to edit them.
MMR_BBOX = {"lat_min": 18.70, "lat_max": 19.80, "lon_min": 72.60, "lon_max": 73.50}

# Stops that share the same (normalised) name and lie within this distance
# are grouped into one selectable "stop group" (e.g. both sides of a road).
STOP_GROUP_RADIUS_M = 300

# Optional, explicitly labelled walking-transfer edges (OFF by default).
WALK_DEFAULT_RADIUS_M = 250
WALK_MAX_RADIUS_M = 500

# Transfer-aware Dijkstra: cost of one boarding, in km-equivalents.
# Large enough that one fewer boarding always beats any distance saving,
# giving lexicographic (fewest boardings, then shortest distance) order.
BOARDING_PENALTY = 10_000.0

# OpenCity <-> GTFS matching thresholds.
MATCH_RADIUS_M = 150
MATCH_NAME_SIMILARITY = 0.60
COORD_ONLY_RADIUS_M = 40

# Flag consecutive-stop hops longer than this (kept, but reported).
LONG_HOP_KM = 3.0

OPERATOR_COLORS = {
    "BEST": "#22d3ee",
    "TMT": "#a78bfa",
    "NMMT": "#34d399",
    "KDMT": "#fbbf24",
    "VVMT": "#f472b6",
    "WALK": "#94a3b8",
}

# Basemap tiles that need no API key (CARTO now requires one).
DARK_TILES = ("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/"
              "MapServer/tile/{z}/{y}/{x}")
DARK_TILES_ATTR = "Tiles &copy; Esri &mdash; Esri, HERE, Garmin, &copy; OpenStreetMap contributors"
LIGHT_TILES = ("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/"
               "MapServer/tile/{z}/{y}/{x}")


def plotly_dark_map(center: dict, zoom: float) -> dict:
    """Plotly `map` layout using keyless raster tiles under the traces."""
    return dict(style="white-bg", center=center, zoom=zoom,
                layers=[dict(below="traces", sourcetype="raster", source=[DARK_TILES],
                             sourceattribution="© Esri, © OpenStreetMap contributors")])
