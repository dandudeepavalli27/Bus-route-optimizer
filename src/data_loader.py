"""Safe loading of the raw datasets.

* GTFS can be supplied as a ZIP (preferred) or as an extracted folder.
* Only files that actually exist are read; nothing is fabricated.
* Text is decoded with an encoding fallback chain (UTF-8-SIG -> UTF-8 -> CP1252 -> Latin-1).
* The OpenCity dataset is a KML file; it is parsed with the standard library.
"""
from __future__ import annotations

import io
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from . import config

ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")
KML_NS = "{http://www.opengis.net/kml/2.2}"


class DatasetError(Exception):
    """Raised with a human-readable message when a dataset cannot be used."""


@dataclass
class GTFSSource:
    path: Path
    kind: str  # "zip" or "folder"
    files: dict[str, int] = field(default_factory=dict)  # name -> size in bytes

    def has(self, name: str) -> bool:
        return name in self.files


def find_gtfs_source(gtfs_dir: Path = config.GTFS_DIR) -> GTFSSource:
    """Locate a GTFS ZIP (or an extracted folder) inside data/gtfs/."""
    gtfs_dir = Path(gtfs_dir)
    if not gtfs_dir.exists():
        raise DatasetError(f"GTFS folder not found: {gtfs_dir}. Create it and place the GTFS ZIP inside.")
    zips = sorted(gtfs_dir.glob("*.zip"))
    if zips:
        return inspect_zip(zips[0])
    if (gtfs_dir / "stops.txt").exists():
        files = {p.name: p.stat().st_size for p in gtfs_dir.glob("*.txt")}
        return GTFSSource(gtfs_dir, "folder", files)
    raise DatasetError(
        f"No GTFS ZIP or stops.txt found in {gtfs_dir}. Copy your GTFS .zip file into this folder."
    )


def inspect_zip(zip_path: Path) -> GTFSSource:
    try:
        with zipfile.ZipFile(zip_path) as zf:
            bad = zf.testzip()
            if bad:
                raise DatasetError(f"ZIP member is corrupted: {bad}")
            files = {}
            for info in zf.infolist():
                if info.is_dir():
                    continue
                name = Path(info.filename).name  # tolerate a nested top-level folder
                if name.endswith(".txt"):
                    files[name] = info.file_size
    except zipfile.BadZipFile as exc:
        raise DatasetError(f"{zip_path.name} is not a valid ZIP file: {exc}") from exc
    return GTFSSource(Path(zip_path), "zip", files)


def _read_bytes(src: GTFSSource, name: str) -> bytes:
    if src.kind == "zip":
        with zipfile.ZipFile(src.path) as zf:
            member = next(i for i in zf.infolist() if Path(i.filename).name == name)
            return zf.read(member)
    return (src.path / name).read_bytes()


def read_gtfs_table(src: GTFSSource, name: str, usecols=None, dtype=str) -> pd.DataFrame | None:
    """Read one GTFS table, returning None if the file is absent.

    All columns are read as strings by default so original values are preserved
    exactly (e.g. leading zeros in route numbers). Numeric conversion happens
    explicitly, and visibly, in the validator.
    """
    if not src.has(name):
        return None
    raw = _read_bytes(src, name)
    last_err = None
    for enc in ENCODINGS:
        try:
            text = raw.decode(enc)
            df = pd.read_csv(
                io.StringIO(text), dtype=dtype, usecols=usecols,
                keep_default_na=False, na_values=[""], skipinitialspace=True,
            )
            df.columns = [c.strip() for c in df.columns]
            df.attrs["encoding"] = enc
            return df
        except UnicodeDecodeError as exc:
            last_err = exc
            continue
        except ValueError as exc:  # usecols mismatch etc.
            raise DatasetError(f"{name}: {exc}") from exc
    raise DatasetError(f"Could not decode {name}: {last_err}")


# --------------------------------------------------------------------------- KML
def find_opencity_file(opencity_dir: Path = config.OPENCITY_DIR) -> Path | None:
    opencity_dir = Path(opencity_dir)
    if not opencity_dir.exists():
        return None
    for pattern in ("*.kml", "*.csv", "*.geojson", "*.json"):
        hits = sorted(opencity_dir.glob(pattern))
        if hits:
            return hits[0]
    return None


def read_opencity_kml(path: Path) -> pd.DataFrame:
    """Parse the OpenCity 'Mumbai Bus Stops and Depots' KML into a table.

    Every Placemark becomes one row. All ExtendedData fields are kept verbatim.
    A `layer` column records whether the record came from the stops layer or
    the depots layer (depots carry BUS_DEPOT_/ADDRESS/WARD fields).
    """
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        raise DatasetError(f"OpenCity KML could not be parsed: {exc}") from exc

    rows = []
    for doc_idx, doc in enumerate(root.iter(KML_NS + "Document")):
        doc_name = (doc.findtext(KML_NS + "name") or f"document_{doc_idx}").strip()
        for pm in doc.iter(KML_NS + "Placemark"):
            rec = {"kml_document": doc_name, "name": (pm.findtext(KML_NS + "name") or "").strip()}
            for sd in pm.iter(KML_NS + "SimpleData"):
                rec[sd.get("name")] = (sd.text or "").strip()
            coord = pm.find(".//" + KML_NS + "coordinates")
            lat = lon = None
            if coord is not None and coord.text:
                parts = coord.text.strip().split(",")
                try:
                    lon, lat = float(parts[0]), float(parts[1])
                except (ValueError, IndexError):
                    pass
            rec["lat"], rec["lon"] = lat, lon
            rows.append(rec)
    if not rows:
        raise DatasetError("OpenCity KML contains no Placemark records.")
    df = pd.DataFrame(rows)
    df["layer"] = "stop"
    if "BUS_DEPOT_" in df.columns:
        df.loc[df["BUS_DEPOT_"].fillna("").str.len() > 0, "layer"] = "depot"
    # Unique key: OBJECTID is only unique *within* a layer.
    df["oc_key"] = df["layer"] + ":" + df.get("OBJECTID", pd.Series(range(len(df)))).astype(str)
    return df
