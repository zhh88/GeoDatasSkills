# SPDX-License-Identifier: MIT
# Copyright (c) 2026 GeoDatasSkills contributors

from pathlib import Path
import struct
import tempfile
import unittest

from geodataskills import GeoDataIngestionSkill
from geodataskills.detection import detect_source_type


def _classic_tiff(tags: list[int], *, big_endian: bool = False) -> bytes:
    order = ">" if big_endian else "<"
    header = (b"MM" if big_endian else b"II") + struct.pack(order + "H", 42) + struct.pack(order + "I", 8)
    ifd = struct.pack(order + "H", len(tags))
    for tag in tags:
        ifd += struct.pack(order + "HHI", tag, 3, 1) + struct.pack(order + "HH", 0, 0)
    ifd += struct.pack(order + "I", 0)
    return header + ifd


class TiffDetectionTests(unittest.TestCase):
    def test_plain_tiff_is_image_and_geotiff_is_geotiff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plain = Path(tmp) / "photo.tif"
            plain.write_bytes(_classic_tiff([256]))  # ImageWidth only
            geo = Path(tmp) / "dem.TIFF"
            geo.write_bytes(_classic_tiff([256, 34735]))  # + GeoKeyDirectoryTag
            self.assertEqual(detect_source_type(plain), "image")
            self.assertEqual(detect_source_type(geo), "geotiff")

            dataset = GeoDataIngestionSkill().ingest(plain)
            self.assertEqual(dataset.objects[0].source.source_type, "image")
            self.assertEqual(dataset.objects[0].modality[0].modality_type, "image")

    def test_big_endian_tiff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gis.tif"
            path.write_bytes(_classic_tiff([33550], big_endian=True))
            self.assertEqual(detect_source_type(path), "geotiff")

    def test_invalid_or_missing_tiff_falls_back(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / "broken.tif"
            broken.write_bytes(b"not a tiff")
            self.assertEqual(detect_source_type(broken), "image")
        self.assertEqual(detect_source_type("not-downloaded-yet.tif"), "geotiff")
        self.assertEqual(detect_source_type("x.geotiff"), "geotiff")


if __name__ == "__main__":
    unittest.main()
