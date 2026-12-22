"""Tests for Member 1's pipeline. Run from the project root: python -m pytest

Every test uses the placeholders on purpose, so it gives the same result
whether or not the other members' modules are finished.
"""
import csv

import numpy as np
import pytest
import rasterio
from rasterio.warp import transform

from make_test_data import make_test_data
from modules.integration import pipeline, placeholders


@pytest.fixture(scope="session")
def data():
    return make_test_data()


@pytest.fixture(autouse=True)
def only_placeholders(monkeypatch):
    monkeypatch.setattr(pipeline, "load_function", lambda name: (getattr(placeholders, name), True))


def run(data, tmp_path, **options):
    return pipeline.run_pipeline(data / "before_aligned.tif", data / "after_aligned.tif",
                                 run_dir=tmp_path, **options)


def test_full_run(data, tmp_path):
    result = run(data, tmp_path)
    assert result["warnings"] == []
    assert result["placeholders"] == ["prepare_images", "detect_changes", "analyze_changes"]
    assert sum(result["analysis"]["pixel_counts"].values()) == 380 * 390
    assert (tmp_path / "change_map.tif").exists()


def test_no_fake_accuracy(data, tmp_path):
    result = run(data, tmp_path, reference_path=data / "reference.csv")
    assert result["analysis"]["validation"] is None


def test_missing_image(tmp_path):
    with pytest.raises(pipeline.PipelineError, match="not found"):
        pipeline.run_pipeline(tmp_path / "a.tif", tmp_path / "b.tif", run_dir=tmp_path)


def test_same_size_but_shifted_images_are_rejected(data, tmp_path):
    with pytest.raises(pipeline.PipelineError, match="do not line up"):
        pipeline.run_pipeline(data / "before_raw.tif", data / "after_raw.tif", run_dir=tmp_path)


def test_wrong_return_value_names_the_owner(data, tmp_path, monkeypatch):
    monkeypatch.setattr(placeholders, "detect_changes", lambda *args: {"change_map_path": "x"})
    with pytest.raises(pipeline.PipelineError, match="Member 3.*missing"):
        run(data, tmp_path)


def test_analysis_failure_keeps_the_map(data, tmp_path, monkeypatch):
    def broken(*args):
        raise ValueError("test error")
    monkeypatch.setattr(placeholders, "analyze_changes", broken)
    result = run(data, tmp_path)
    assert result["analysis"] is None
    assert "Member 4" in result["warnings"][0]


def test_reference_points_give_known_accuracy(data):
    with rasterio.open(data / "change_map.tif") as src, open(data / "reference.csv") as file:
        points = list(csv.DictReader(file))
        xs, ys = transform("EPSG:4326", src.crs, [float(p["longitude"]) for p in points],
                           [float(p["latitude"]) for p in points])
        predicted = [int(value[0]) for value in src.sample(zip(xs, ys))]
    labels = [int(p["category_code"]) for p in points]
    assert np.mean(np.array(predicted) == labels) == pytest.approx(0.95)


def test_large_pixels_stay_large_and_the_setting_is_put_back(tmp_path):
    """A 40 m image must not become a 10 m image: that would invent detail."""
    from modules.data import preprocessing
    source = make_test_data()
    paths = []
    for name in ("before_aligned.tif", "after_aligned.tif"):
        with rasterio.open(source / name) as src:
            profile, data, names = src.profile, src.read(), src.descriptions
        profile.update(transform=rasterio.Affine(40, 0, profile["transform"].c, 0, -40, profile["transform"].f))
        paths.append(tmp_path / name)
        with rasterio.open(paths[-1], "w", **profile) as dst:
            dst.write(data)
            dst.descriptions = names
    result = pipeline.run_pipeline(*paths, run_dir=tmp_path / "run")
    with rasterio.open(result["changes"]["change_map_path"]) as src:
        assert src.res == (40, 40)
    assert preprocessing.DEFAULT_RESOLUTION == 10
