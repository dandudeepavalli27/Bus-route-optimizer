"""Validation and data-quality reporting.

Policy: records are never silently dropped. Each check *flags* problems, and
the pipeline records how many records were excluded from the graph and why.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import config
from .geo import valid_coordinate


@dataclass
class QualityIssue:
    dataset: str
    check: str
    count: int
    handling: str
    severity: str = "info"  # info | warning | error

    def as_dict(self):
        return self.__dict__.copy()


@dataclass
class QualityReport:
    issues: list[QualityIssue] = field(default_factory=list)

    def add(self, dataset, check, count, handling, severity="info"):
        self.issues.append(QualityIssue(dataset, check, int(count), handling, severity))

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame([i.as_dict() for i in self.issues])


def check_columns(df: pd.DataFrame | None, name: str) -> list[str]:
    """Return the list of required columns missing from a GTFS table."""
    if df is None:
        return list(config.GTFS_REQUIRED_COLUMNS.get(name, []))
    return [c for c in config.GTFS_REQUIRED_COLUMNS.get(name, []) if c not in df.columns]


def table_profile(df: pd.DataFrame | None, name: str) -> dict:
    """Rows, columns, missing values and duplicate rows for one table."""
    if df is None:
        return {"file": name, "available": False}
    return {
        "file": name,
        "available": True,
        "rows": int(len(df)),
        "columns": list(df.columns),
        "missing_values": {c: int(v) for c, v in df.isna().sum().items()},
        "duplicate_rows": int(df.duplicated().sum()),
        "encoding": df.attrs.get("encoding", "n/a"),
    }


def coordinate_flags(lat: pd.Series, lon: pd.Series) -> pd.DataFrame:
    """Classify coordinates: missing / unparseable / out of range / outside MMR."""
    latn = pd.to_numeric(lat, errors="coerce")
    lonn = pd.to_numeric(lon, errors="coerce")
    missing = lat.isna() | lon.isna()
    unparseable = (~missing) & (latn.isna() | lonn.isna())
    valid = np.array([valid_coordinate(a, b) for a, b in zip(latn, lonn)], dtype=bool)
    out_of_range = (~missing) & (~unparseable) & (~valid)
    b = config.MMR_BBOX
    outside_mmr = valid & ~(
        latn.between(b["lat_min"], b["lat_max"]) & lonn.between(b["lon_min"], b["lon_max"])
    )
    return pd.DataFrame({
        "lat_num": latn, "lon_num": lonn, "coord_missing": missing,
        "coord_unparseable": unparseable, "coord_out_of_range": out_of_range,
        "coord_outside_mmr": outside_mmr, "coord_valid": valid,
    })


def validate_stops(stops: pd.DataFrame, report: QualityReport) -> pd.DataFrame:
    """Add numeric lat/lon and validity flags; report problems."""
    flags = coordinate_flags(stops["stop_lat"], stops["stop_lon"])
    out = stops.copy()
    out["lat"] = flags["lat_num"]
    out["lon"] = flags["lon_num"]
    out["coord_valid"] = flags["coord_valid"]
    out["coord_outside_mmr"] = flags["coord_outside_mmr"]
    report.add("GTFS stops", "Missing coordinates", flags["coord_missing"].sum(),
               "Stop kept in tables; excluded from map and from distance weights.")
    report.add("GTFS stops", "Unparseable coordinates", flags["coord_unparseable"].sum(),
               "Stop kept in tables; excluded from map and distance weights.")
    report.add("GTFS stops", "Out-of-range coordinates", flags["coord_out_of_range"].sum(),
               "Treated as missing coordinates.")
    report.add("GTFS stops", "Valid but outside MMR bounding box", flags["coord_outside_mmr"].sum(),
               "Flagged only; value preserved.", "warning" if flags["coord_outside_mmr"].any() else "info")
    dup_ids = out["stop_id"].duplicated(keep="first")
    report.add("GTFS stops", "Duplicate stop_id", dup_ids.sum(),
               "First occurrence kept for the graph; duplicates listed in Dataset Explorer.",
               "warning" if dup_ids.any() else "info")
    out["duplicate_id"] = dup_ids
    dup_coords = out.duplicated(["lat", "lon"], keep=False) & out["coord_valid"]
    report.add("GTFS stops", "Stops sharing identical coordinates", dup_coords.sum(),
               "Kept as separate nodes (different stop_id); shown in Dataset Explorer.")
    out["shares_coordinates"] = dup_coords
    names = out["stop_name"].fillna("").str.strip().str.lower()
    report.add("GTFS stops", "Stop names used by more than one stop_id",
               names.duplicated(keep=False).sum(),
               "Kept; same-name stops within 300 m are grouped for selection (see 'stop groups').")
    report.add("GTFS stops", "Missing stop_name", out["stop_name"].isna().sum(),
               "Displayed as '(unnamed stop <id>)'.")
    return out
