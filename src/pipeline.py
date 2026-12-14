"""Reusable processing pipeline: raw datasets -> validated, cached artifacts.

Run once from the command line (``python -m scripts.preprocess``) or let the app
run it automatically on first launch. Artifacts are written to data/processed/
and reused until the raw files change (fingerprint = file names, sizes, mtimes).
"""
from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

import pandas as pd

from . import config
from .data_loader import (DatasetError, find_gtfs_source, find_opencity_file,
                          read_gtfs_table, read_opencity_kml)
from .data_validator import QualityReport, check_columns, table_profile, validate_stops
from .graph_builder import build_edges, build_stop_groups, route_patterns
from .stop_matcher import match_opencity

PIPELINE_VERSION = 3
TABLES = ["stops", "routes", "trips", "edges", "patterns", "agency", "calendar",
          "feed_info", "opencity", "matches", "quality", "stop_times_sample"]


def _fingerprint(paths: list[Path]) -> str:
    parts = [f"v{PIPELINE_VERSION}"]
    for p in paths:
        if p and Path(p).exists():
            st = Path(p).stat()
            parts.append(f"{Path(p).name}:{st.st_size}:{int(st.st_mtime)}")
    return "|".join(parts)


def processed_is_fresh(out_dir: Path = config.PROCESSED_DIR) -> bool:
    meta_path = Path(out_dir) / "meta.json"
    if not meta_path.exists():
        return False
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        src = find_gtfs_source()
        oc = find_opencity_file()
    except (DatasetError, json.JSONDecodeError):
        # Raw data absent but processed cache present: still usable.
        return all((Path(out_dir) / f"{t}.parquet").exists() for t in ("stops", "edges"))
    return meta.get("fingerprint") == _fingerprint([src.path, oc]) and \
        all((Path(out_dir) / f"{t}.parquet").exists() for t in TABLES if t in meta.get("tables", []))


def run_pipeline(out_dir: Path = config.PROCESSED_DIR, log=print) -> dict:
    t_start = time.perf_counter()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    report = QualityReport()

    # ---------------------------------------------------------------- GTFS
    src = find_gtfs_source()
    log(f"GTFS source: {src.path.name} ({src.kind}); files: {', '.join(sorted(src.files))}")
    missing_required = [f for f in config.GTFS_REQUIRED_FILES if not src.has(f)]
    if missing_required:
        raise DatasetError(f"GTFS is missing required file(s): {', '.join(missing_required)}. "
                           "A route graph cannot be built without them.")
    tables = {}
    for name in config.GTFS_REQUIRED_FILES + config.GTFS_OPTIONAL_FILES:
        if src.has(name):
            log(f"  reading {name} ...")
            tables[name] = read_gtfs_table(src, name)
    for name in config.GTFS_REQUIRED_FILES:
        miss = check_columns(tables[name], name)
        if miss:
            raise DatasetError(f"{name} is missing required column(s): {', '.join(miss)}")

    profiles = {name: table_profile(df, name) for name, df in tables.items()}
    file_inventory = [{"file": f, "size_bytes": src.files.get(f), "present": src.has(f),
                       "role": "required" if f in config.GTFS_REQUIRED_FILES else "optional"}
                      for f in config.GTFS_REQUIRED_FILES + config.GTFS_OPTIONAL_FILES]
    file_inventory += [{"file": f, "size_bytes": s, "present": True, "role": "other"}
                       for f, s in src.files.items()
                       if f not in config.GTFS_REQUIRED_FILES + config.GTFS_OPTIONAL_FILES]

    stops = validate_stops(tables["stops.txt"], report)
    stops["operator"] = stops["stop_id"].str.split("_").str[0]
    routes = tables["routes.txt"].copy()
    trips = tables["trips.txt"].copy()
    stop_times = tables["stop_times.txt"]

    dup_routes = routes["route_id"].duplicated()
    report.add("GTFS routes", "Duplicate route_id", dup_routes.sum(), "First occurrence kept.",
               "warning" if dup_routes.any() else "info")
    routes = routes[~dup_routes]
    dup_trips = trips["trip_id"].duplicated()
    report.add("GTFS trips", "Duplicate trip_id", dup_trips.sum(), "First occurrence kept.",
               "warning" if dup_trips.any() else "info")
    trips = trips[~dup_trips]
    orphan_trips = ~trips["route_id"].isin(routes["route_id"])
    report.add("GTFS trips", "Trips referencing unknown route_id", orphan_trips.sum(),
               "Kept; their edges carry the raw route_id.", "warning" if orphan_trips.any() else "info")

    log("Building directed edges from consecutive stop_times ...")
    edges, gstats = build_edges(stop_times, trips, stops)
    report.add("GTFS stop_times", "Rows with non-numeric stop_sequence", gstats["stop_times_bad_sequence"],
               "Excluded from edge construction.")
    report.add("GTFS stop_times", "Rows referencing unknown stop_id", gstats["stop_times_unknown_stop"],
               "Excluded from edge construction.")
    report.add("GTFS stop_times", "Rows referencing unknown trip_id", gstats["stop_times_unknown_trip"],
               "Excluded from edge construction.")
    report.add("GTFS stop_times", "Duplicate (trip_id, stop_sequence)", gstats["stop_times_duplicate_sequence"],
               "First occurrence kept.")
    report.add("Graph", "Self-loops (same stop twice in a row)", gstats["self_loops_dropped"],
               "Dropped: a self-loop never shortens a path.")
    report.add("Graph", "Negative scheduled time differences", gstats["negative_time_differences_clipped"],
               "Clipped to 0 minutes so Dijkstra weights stay non-negative.")
    report.add("Graph", "Repeated (u,v) observations merged", gstats["duplicate_observations_merged"],
               "Merged into one edge; route set and trip count kept as metadata.")
    report.add("Graph", f"Consecutive-stop hops longer than {config.LONG_HOP_KM} km", gstats["long_hops"],
               "Kept (supported by trip data) but flagged in Dataset Explorer.",
               "warning" if gstats["long_hops"] else "info")

    # Per-stop service summary
    st_small = stop_times[["trip_id", "stop_id"]].merge(trips[["trip_id", "route_id"]], on="trip_id", how="left")
    per_stop = st_small.groupby("stop_id").agg(n_trips=("trip_id", "nunique"), n_routes=("route_id", "nunique"))
    short = routes.set_index("route_id")["route_short_name"]
    route_list = st_small.drop_duplicates(["stop_id", "route_id"]).assign(
        short=lambda d: d["route_id"].map(short).fillna(d["route_id"]))
    route_list = route_list.groupby("stop_id")["short"].agg(lambda s: ", ".join(sorted(set(map(str, s)))[:8]))
    stops = stops.merge(per_stop, left_on="stop_id", right_index=True, how="left")
    stops["route_names"] = stops["stop_id"].map(route_list).fillna("")
    stops[["n_trips", "n_routes"]] = stops[["n_trips", "n_routes"]].fillna(0).astype(int)
    stops["served"] = stops["n_trips"] > 0
    report.add("GTFS stops", "Stops not served by any trip", (~stops["served"]).sum(),
               "Kept in tables and map (grey); they have no edges, so routes to/from them are reported as impossible.")
    stops["group_id"] = stops["stop_id"].map(build_stop_groups(stops))

    route_trips = trips.groupby("route_id").size().rename("n_trips")
    routes = routes.merge(route_trips, left_on="route_id", right_index=True, how="left")
    routes["n_trips"] = routes["n_trips"].fillna(0).astype(int)
    patterns = route_patterns(stop_times, trips)
    routes = routes.merge(patterns[["route_id", "n_stops"]], on="route_id", how="left")

    sample = stop_times.head(2000).copy()

    # ------------------------------------------------------------ OpenCity
    oc_path = find_opencity_file()
    opencity = matches = None
    oc_profile = {"available": False}
    if oc_path is None:
        report.add("OpenCity", "Supplementary dataset missing", 1,
                   "App continues with GTFS only; matching statistics unavailable.", "warning")
    else:
        log(f"OpenCity source: {oc_path.name}")
        if oc_path.suffix.lower() == ".kml":
            opencity = read_opencity_kml(oc_path)
        else:
            opencity = pd.read_csv(oc_path, dtype=str)
        oc_profile = table_profile(opencity, oc_path.name)
        oc_profile["records_by_layer"] = opencity["layer"].value_counts().to_dict()
        n_stop = int((opencity["layer"] == "stop").sum())
        dup_obj = opencity.loc[opencity["layer"] == "stop", "OBJECTID"].duplicated().sum()
        report.add("OpenCity", "Duplicate OBJECTID within stop layer", dup_obj,
                   "Kept; key = layer + OBJECTID.", "warning" if dup_obj else "info")
        cross = len(set(opencity.loc[opencity.layer == "stop", "OBJECTID"]) &
                    set(opencity.loc[opencity.layer == "depot", "OBJECTID"]))
        report.add("OpenCity", "OBJECTIDs reused between stop and depot layers", cross,
                   "Records disambiguated with a layer prefix (e.g. 'depot:3').", "warning" if cross else "info")
        bad = opencity["lat"].isna().sum()
        report.add("OpenCity", "Records with invalid coordinates", bad, "Kept in tables; not matched.")
        report.add("OpenCity", "Duplicate stop names", opencity.loc[opencity.layer == "stop", "name"]
                   .str.upper().duplicated(keep=False).sum(), "Kept; matched individually by location.")
        log(f"Matching {n_stop} OpenCity stops to GTFS BEST stops ...")
        matches = match_opencity(opencity, stops)
        vc = matches["status"].value_counts().to_dict()
        for k, v in vc.items():
            report.add("OpenCity matching", f"Status: {k}", v, "Reported; GTFS data is never modified.")
        best_ids = matches.loc[matches.status == "matched", "gtfs_stop_id"]
        report.add("OpenCity matching", "GTFS stops matched by more than one OpenCity record",
                   best_ids.duplicated(keep=False).sum(), "Reported as possible duplicates.")
        stops["opencity_match"] = stops["stop_id"].isin(set(best_ids))
        keep = [c for c in opencity.columns if c not in ("BEST_APP_1", "TWITTER_HA", "WEBSITE", "BEST_HELP_")]
        oc_profile["constant_columns"] = {c: opencity[c].dropna().unique().tolist()[:2]
                                          for c in ("BEST_HELP_", "TWITTER_HA", "WEBSITE") if c in opencity}
        opencity = opencity[keep]

    # ---------------------------------------------------------------- save
    out = {"stops": stops, "routes": routes, "trips": trips, "edges": edges, "patterns": patterns,
           "agency": tables.get("agency.txt"), "calendar": tables.get("calendar.txt"),
           "feed_info": tables.get("feed_info.txt"), "opencity": opencity, "matches": matches,
           "quality": report.to_frame(), "stop_times_sample": sample}
    saved = []
    for name, df in out.items():
        if df is not None:
            df.reset_index(drop=True).to_parquet(out_dir / f"{name}.parquet", index=False)
            saved.append(name)
    meta = {
        "pipeline_version": PIPELINE_VERSION,
        "processed_at": datetime.now().isoformat(timespec="seconds"),
        "processing_seconds": round(time.perf_counter() - t_start, 1),
        "fingerprint": _fingerprint([src.path, oc_path]),
        "gtfs_source": src.path.name, "gtfs_kind": src.kind,
        "opencity_source": oc_path.name if oc_path else None,
        "file_inventory": file_inventory,
        "profiles": profiles, "opencity_profile": oc_profile,
        "graph_stats": gstats, "tables": saved,
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
    log(f"Done in {meta['processing_seconds']} s. Artifacts in {out_dir}")
    return meta


def load_processed(out_dir: Path = config.PROCESSED_DIR) -> dict:
    out_dir = Path(out_dir)
    meta = json.loads((out_dir / "meta.json").read_text(encoding="utf-8"))
    data = {"meta": meta}
    for t in TABLES:
        p = out_dir / f"{t}.parquet"
        data[t] = pd.read_parquet(p) if p.exists() else None
    return data
