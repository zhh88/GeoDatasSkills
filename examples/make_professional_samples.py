# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

"""Generate small synthetic GeoPackage / GeoTIFF / LAS / LAZ samples.

Run from the repository root:

    python examples/make_professional_samples.py

Requires optional packages for the GeoTIFF and point-cloud samples:
``pip install rasterio laspy lazrs numpy``. GeoPackage uses only the standard library.
"""

from __future__ import annotations

import sqlite3
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _gp_point(lng: float, lat: float) -> bytes:
    header = b"GP" + bytes([0, 0x01]) + struct.pack("<i", 4326)
    wkb = b"\x01" + struct.pack("<I", 1) + struct.pack("<dd", lng, lat)
    return header + wkb


def make_geopackage() -> Path:
    target = HERE / "sample_points.gpkg"
    if target.exists():
        target.unlink()
    connection = sqlite3.connect(str(target))
    try:
        connection.executescript(
            """
            CREATE TABLE gpkg_spatial_ref_sys (
                srs_name TEXT NOT NULL, srs_id INTEGER PRIMARY KEY, organization TEXT NOT NULL,
                organization_coordsys_id INTEGER NOT NULL, definition TEXT NOT NULL, description TEXT
            );
            INSERT INTO gpkg_spatial_ref_sys VALUES ('Undefined', -1, 'NONE', -1, 'undefined', 'undefined');
            INSERT INTO gpkg_spatial_ref_sys VALUES ('WGS 84', 4326, 'EPSG', 4326, 'GEOGCS["WGS 84"]', 'WGS 84');
            CREATE TABLE gpkg_contents (
                table_name TEXT NOT NULL PRIMARY KEY, data_type TEXT NOT NULL, identifier TEXT UNIQUE,
                description TEXT DEFAULT '', last_change DATETIME NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                min_x DOUBLE, min_y DOUBLE, max_x DOUBLE, max_y DOUBLE, srs_id INTEGER
            );
            CREATE TABLE gpkg_geometry_columns (
                table_name TEXT NOT NULL, column_name TEXT NOT NULL, geometry_type_name TEXT NOT NULL,
                srs_id INTEGER NOT NULL, z TINYINT NOT NULL, m TINYINT NOT NULL,
                CONSTRAINT pk_geom_cols PRIMARY KEY (table_name, column_name)
            );
            CREATE TABLE points (
                fid INTEGER PRIMARY KEY AUTOINCREMENT, geom BLOB, name TEXT, risk REAL, category TEXT
            );
            """
        )
        rows = [
            ("alpha", 82.0, "risk-area", 120.1201, 30.2501),
            ("beta", 41.0, "normal-area", 120.1210, 30.2514),
            ("gamma", 91.0, "risk-area", 120.1240, 30.2530),
        ]
        for name, risk, category, lng, lat in rows:
            connection.execute(
                "INSERT INTO points (geom, name, risk, category) VALUES (?, ?, ?, ?)",
                (_gp_point(lng, lat), name, risk, category),
            )
        connection.execute(
            "INSERT INTO gpkg_contents (table_name, data_type, identifier, description, min_x, min_y, max_x, max_y, srs_id) "
            "VALUES ('points', 'features', 'points', 'Synthetic sample points', 120.1201, 30.2501, 120.1240, 30.2530, 4326)"
        )
        connection.execute(
            "INSERT INTO gpkg_geometry_columns VALUES ('points', 'geom', 'POINT', 4326, 0, 0)"
        )
        connection.commit()
    finally:
        connection.close()
    return target


def make_geotiff() -> Path:
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    target = HERE / "sample_grid.tif"
    data = (np.arange(64, dtype="float32").reshape(8, 8) + 10.0) * 0.5
    transform = from_origin(120.0, 30.3, 0.01, 0.01)
    with rasterio.open(
        target,
        "w",
        driver="GTiff",
        height=8,
        width=8,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=transform,
        nodata=-9999.0,
    ) as dataset:
        dataset.write(data, 1)
        dataset.set_band_description(1, "elevation")
        dataset.update_tags(source="GeoDatasSkills synthetic sample")
    return target


def make_pointcloud() -> list[Path]:
    import laspy
    import numpy as np
    import pyproj

    header = laspy.LasHeader(point_format=3, version="1.2")
    header.scales = np.array([0.001, 0.001, 0.001])
    header.offsets = np.array([120.0, 30.0, 0.0])
    try:
        header.add_crs(pyproj.CRS.from_epsg(4326))
    except Exception:  # noqa: BLE001 - optional CRS metadata
        pass
    las = laspy.LasData(header)
    las.x = np.array([120.10, 120.11, 120.12, 120.13, 120.14])
    las.y = np.array([30.20, 30.21, 30.22, 30.23, 30.24])
    las.z = np.array([12.0, 13.5, 11.2, 15.0, 14.1])
    las.intensity = np.array([100, 200, 150, 300, 250], dtype=np.uint16)
    las.classification = np.array([2, 2, 5, 2, 5], dtype=np.uint8)

    outputs: list[Path] = []
    las_path = HERE / "sample_cloud.las"
    las.write(las_path)
    outputs.append(las_path)
    laz_path = HERE / "sample_cloud.laz"
    las.write(laz_path)
    outputs.append(laz_path)
    return outputs


WGS84_PRJ = (
    'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],'
    'PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433],AUTHORITY["EPSG","4326"]]'
)


def make_shapefile() -> list[Path]:
    import shapefile

    outputs: list[Path] = []
    points_target = HERE / "sample_points.shp"
    writer = shapefile.Writer(str(points_target), shapeType=shapefile.POINT)
    try:
        writer.field("name", "C", size=40)
        writer.field("risk", "N", decimal=1)
        writer.field("category", "C", size=40)
        for name, risk, category, lng, lat in [
            ("alpha", 82.0, "risk-area", 120.1201, 30.2501),
            ("beta", 41.0, "normal-area", 120.1210, 30.2514),
            ("gamma", 91.0, "risk-area", 120.1240, 30.2530),
        ]:
            writer.point(lng, lat)
            writer.record(name, risk, category)
    finally:
        writer.close()
    points_target.with_suffix(".prj").write_text(WGS84_PRJ, encoding="utf-8")
    points_target.with_suffix(".cpg").write_text("UTF-8", encoding="utf-8")
    outputs.append(points_target)

    polygons_target = HERE / "sample_polygons.shp"
    writer = shapefile.Writer(str(polygons_target), shapeType=shapefile.POLYGON)
    try:
        writer.field("name", "C", size=40)
        writer.field("risk", "N", decimal=1)
        writer.poly([[[120.10, 30.20], [120.10, 30.30], [120.20, 30.30], [120.20, 30.20], [120.10, 30.20]]])
        writer.record("risk district", 75.0)
    finally:
        writer.close()
    polygons_target.with_suffix(".prj").write_text(WGS84_PRJ, encoding="utf-8")
    polygons_target.with_suffix(".cpg").write_text("UTF-8", encoding="utf-8")
    outputs.append(polygons_target)
    return outputs


KML_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
  <Document>
    <name>GeoDatasSkills synthetic sample</name>
    <Placemark id="kml-1">
      <name>Risk zone A</name>
      <description>Synthetic warning point</description>
      <TimeStamp><when>2026-06-20T10:00:00Z</when></TimeStamp>
      <ExtendedData>
        <Data name="risk"><value>82</value></Data>
        <Data name="category"><value>risk-area</value></Data>
      </ExtendedData>
      <Point><coordinates>120.1201,30.2501,12</coordinates></Point>
    </Placemark>
    <Placemark id="kml-2">
      <name>Risk polygon</name>
      <ExtendedData><Data name="risk"><value>75</value></Data></ExtendedData>
      <Polygon>
        <outerBoundaryIs>
          <LinearRing><coordinates>120.10,30.20,0 120.20,30.20,0 120.20,30.30,0 120.10,30.20,0</coordinates></LinearRing>
        </outerBoundaryIs>
      </Polygon>
    </Placemark>
    <Placemark id="kml-3">
      <name>Inspection route</name>
      <LineString><coordinates>120.10,30.20,0 120.12,30.22,0 120.16,30.25,0</coordinates></LineString>
    </Placemark>
    <Placemark id="kml-4">
      <name>Two sensors</name>
      <MultiGeometry>
        <Point><coordinates>120.1201,30.2501,0</coordinates></Point>
        <Point><coordinates>120.1240,30.2530,0</coordinates></Point>
      </MultiGeometry>
    </Placemark>
  </Document>
</kml>
"""


def make_kml() -> list[Path]:
    import zipfile

    kml_target = HERE / "sample_places.kml"
    kml_target.write_text(KML_SAMPLE, encoding="utf-8")
    kmz_target = HERE / "sample_places.kmz"
    with zipfile.ZipFile(kmz_target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("doc.kml", KML_SAMPLE)
    return [kml_target, kmz_target]


def main() -> None:
    print(make_geopackage())
    print(make_geotiff())
    for path in make_pointcloud():
        print(path)
    for path in make_shapefile():
        print(path)
    for path in make_kml():
        print(path)


if __name__ == "__main__":
    main()
