import zipfile

import pandas as pd
import pytest

from src.data_loader import DatasetError, find_gtfs_source, inspect_zip, read_gtfs_table, read_opencity_kml
from src.data_validator import QualityReport, check_columns, coordinate_flags, validate_stops
from src.geo import haversine_km, valid_coordinate
from src.stop_matcher import match_opencity, name_similarity


def test_haversine_known_distance():
    # ~111.2 km per degree of latitude
    assert abs(haversine_km(19.0, 72.8, 20.0, 72.8) - 111.19) < 0.1
    with pytest.raises(ValueError):
        haversine_km(None, 72.8, 19.0, 72.8)


def test_valid_coordinate():
    assert valid_coordinate(19.07, 72.87)
    assert not valid_coordinate(0, 0) and not valid_coordinate(95, 72) and not valid_coordinate("x", 1)


def test_coordinate_flags():
    f = coordinate_flags(pd.Series(["19.0", None, "abc", "100", "40.7"]),
                         pd.Series(["72.8", "72.8", "72.8", "72.8", "-74.0"]))
    assert f["coord_valid"].tolist() == [True, False, False, False, True]
    assert f["coord_missing"].tolist()[1] and f["coord_unparseable"].tolist()[2]
    assert f["coord_out_of_range"].tolist()[3] and f["coord_outside_mmr"].tolist()[4]


def test_validate_stops_flags_duplicates_without_dropping():
    st = pd.DataFrame({"stop_id": ["1", "1", "2"], "stop_name": ["A", "A", None],
                       "stop_lat": ["19.0", "19.0", "19.1"], "stop_lon": ["72.8", "72.8", "72.9"]})
    rep = QualityReport()
    out = validate_stops(st, rep)
    assert len(out) == 3 and out["duplicate_id"].sum() == 1
    q = rep.to_frame().set_index("check")["count"]
    assert q["Duplicate stop_id"] == 1 and q["Missing stop_name"] == 1


def test_check_columns():
    assert check_columns(pd.DataFrame(columns=["stop_id", "stop_name"]), "stops.txt") == ["stop_lat", "stop_lon"]
    assert check_columns(None, "trips.txt") == ["route_id", "trip_id"]


def _zip(tmp_path, files):
    p = tmp_path / "feed.zip"
    with zipfile.ZipFile(p, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return p


def test_zip_reading_with_bom_and_cp1252(tmp_path):
    p = _zip(tmp_path, {"stops.txt": "﻿stop_id,stop_name,stop_lat,stop_lon\n01,Café,19,72\n".encode("utf-8"),
                        "routes.txt": "route_id,route_short_name,route_long_name\nR,1,Grâce\n".encode("cp1252")})
    src = inspect_zip(p)
    s = read_gtfs_table(src, "stops.txt")
    assert list(s.columns) == ["stop_id", "stop_name", "stop_lat", "stop_lon"]
    assert s.iloc[0]["stop_id"] == "01"  # string preserved, leading zero kept
    r = read_gtfs_table(src, "routes.txt")
    assert r.attrs["encoding"] in ("cp1252", "latin-1") and r.iloc[0]["route_long_name"] == "Grâce"
    assert read_gtfs_table(src, "shapes.txt") is None  # optional file absent -> None, no crash


def test_nested_folder_in_zip(tmp_path):
    p = _zip(tmp_path, {"feed/stops.txt": "stop_id,stop_name,stop_lat,stop_lon\n1,A,19,72\n"})
    assert inspect_zip(p).has("stops.txt")


def test_bad_zip_and_missing_folder(tmp_path):
    bad = tmp_path / "x.zip"
    bad.write_text("not a zip")
    with pytest.raises(DatasetError):
        inspect_zip(bad)
    with pytest.raises(DatasetError):
        find_gtfs_source(tmp_path / "nope")


KML = """<?xml version="1.0" encoding="utf-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"><Folder><Document><name>s</name>
<Placemark><name>STOP ONE</name><ExtendedData><SchemaData>
<SimpleData name="OBJECTID">1</SimpleData></SchemaData></ExtendedData>
<Point><coordinates>72.8000,19.0000,0</coordinates></Point></Placemark>
<Placemark><name>Far Stop</name><ExtendedData><SchemaData>
<SimpleData name="OBJECTID">2</SimpleData></SchemaData></ExtendedData>
<Point><coordinates>72.9000,19.2000,0</coordinates></Point></Placemark>
</Document><Document><name>d</name>
<Placemark><name>Some Depot</name><ExtendedData><SchemaData>
<SimpleData name="OBJECTID">1</SimpleData><SimpleData name="BUS_DEPOT_">Some Depot</SimpleData>
</SchemaData></ExtendedData><Point><coordinates>72.81,19.01,0</coordinates></Point></Placemark>
</Document></Folder></kml>"""


def test_kml_parsing_and_matching(tmp_path):
    p = tmp_path / "oc.kml"
    p.write_text(KML, encoding="utf-8")
    oc = read_opencity_kml(p)
    assert len(oc) == 3 and oc["layer"].tolist() == ["stop", "stop", "depot"]
    assert oc["oc_key"].nunique() == 3  # OBJECTID 1 reused across layers, keys still unique
    gtfs = pd.DataFrame({"stop_id": ["BEST_a"], "stop_name": ["Stop One"], "lat": [19.0003], "lon": [72.8],
                         "coord_valid": [True]})
    m = match_opencity(oc, gtfs).set_index("oc_key")
    assert m.loc["stop:1", "status"] == "matched" and m.loc["stop:1", "gtfs_stop_id"] == "BEST_a"
    assert m.loc["stop:2", "status"] == "unmatched"
    assert m.loc["depot:1", "status"].startswith("depot")


def test_name_similarity():
    assert name_similarity("ANDHERI STN (W)", "Andheri Station (W)") > 0.9
    assert name_similarity("Colaba", "Borivali") < 0.5
