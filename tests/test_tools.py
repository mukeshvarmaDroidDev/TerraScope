"""Tests for the tools in tools/."""
import json

import numpy as np

from modules.integration import datasets
from tools import label_points


def test_points_cover_every_category_and_never_missing_pixels():
    codes = np.zeros((100, 100), dtype="uint8")
    codes[:10], codes[10:12], codes[90:] = 1, 4, 255
    points = label_points.choose_points(codes)
    found = [int(codes[point]) for point in points]
    assert len(set(points)) == len(points) == 100
    assert (found.count(0), found.count(1), found.count(4)) == (40, 30, 30)
    assert found != sorted(found) and points == label_points.choose_points(codes)


def test_label_page_does_not_reveal_our_answer(tmp_path, monkeypatch):
    files, folder = datasets.practice_files(), tmp_path / "raw" / "town"
    folder.mkdir(parents=True)
    (folder / "2019-01-01_2019-02-28.tif").write_bytes(files["before"].read_bytes())
    (folder / "2024-01-01_2024-02-28.tif").write_bytes(files["after"].read_bytes())
    monkeypatch.setattr(label_points, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(label_points, "PROJECT_ROOT", tmp_path)
    (tmp_path / "static").mkdir()
    for name in ("leaflet.css", "leaflet.js"):
        (tmp_path / "static" / name).write_text("")
    page = label_points.make_page("town").read_text(encoding="utf-8")
    assert "reference_2019-01-01_2024-01-01.csv" in page
    data = page.split("const DATA = ")[1].split('"classes"')[0]
    assert set(json.loads(data.rstrip(", ") + "}")["points"][0]) == {"lon", "lat", "pictures"}


def test_label_page_for_an_analysis_of_the_website(tmp_path, monkeypatch):
    files = datasets.practice_files()
    (tmp_path / "before_raw.tif").write_bytes(files["before"].read_bytes())
    (tmp_path / "after_raw.tif").write_bytes(files["after"].read_bytes())
    (tmp_path / "ready.json").write_text(json.dumps({"details": {
        "before_images": ["2019-11-04 (cloud 0%)", "2019-11-04 (cloud 1%)"], "after_images": ["2026-11-22 (cloud 3%)"]}}))
    monkeypatch.setattr(label_points, "PROJECT_ROOT", tmp_path)
    (tmp_path / "static").mkdir()
    for name in ("leaflet.css", "leaflet.js"):
        (tmp_path / "static" / name).write_text("")
    page = label_points.make_page("coast", tmp_path).read_text(encoding="utf-8")
    assert "reference_coast_2019-11-04_2026-11-22.csv" in page
    assert 40 <= page.split("const DATA = ")[1].split('"classes"')[0].count('"lon"') <= 53
