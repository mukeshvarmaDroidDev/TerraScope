"""Checks each member's REAL module against practice files with known answers.

Run: python -m pytest tests/test_team_modules.py -rs

A module that does not exist yet is skipped, with the reason shown. These checks
prove that a module fits the contract and handles the practice files. They do
not prove that it is accurate on real satellite images.
"""
import numpy as np
import pytest
import rasterio

from config.settings import CHANGE_CLASS_IDS
from make_test_data import make_test_data
from modules.integration import pipeline

CORRECT_HECTARES = {1: 90.0, 2: 70.0, 3: 56.0, 4: 32.0, 5: 39.0}


@pytest.fixture(scope="module")
def data():
    return make_test_data()


def real(*names):
    """Return the real functions, or skip the test if one is still a placeholder."""
    functions = []
    for name in names:
        function, is_placeholder = pipeline.load_function(name)
        if is_placeholder:
            pytest.skip(f"{name} ({pipeline.TEAM_FUNCTIONS[name][1]}) is not connected yet")
        functions.append(function)
    return functions if len(functions) > 1 else functions[0]


def read(path, band=None):
    with rasterio.open(path) as src:
        return src.read(band) if band else src.read()


def assert_good_map(path, correct_path):
    """At least 95% of pixels correct, and 90% recall and precision per category."""
    found, correct = read(path, 1), read(correct_path, 1)
    valid = correct != 255
    assert (found[valid] == correct[valid]).mean() >= 0.95
    for code in CHANGE_CLASS_IDS:
        both = ((found == code) & (correct == code)).sum()
        assert both / (correct == code).sum() >= 0.90, f"recall of category {code} is too low"
        assert both / max(1, (found == code).sum()) >= 0.90, f"precision of category {code} is too low"


# ---------------------------------------------------------------- Member 2
def test_member2_aligns_the_raw_images(data, tmp_path):
    result = real("prepare_images")(data / "before_raw.tif", data / "after_raw.tif", tmp_path)
    pipeline.check_prepared(result)
    for key, correct in (("before_path", "before_aligned.tif"), ("after_path", "after_aligned.tif")):
        assert pipeline.read_grid(result[key]) == pipeline.read_grid(data / correct)
        assert np.allclose(read(result[key]), read(data / correct), atol=1e-4, equal_nan=True)


# ---------------------------------------------------------------- Member 3
def test_member3_finds_the_changes(data, tmp_path):
    result = real("detect_changes")(data / "before_aligned.tif", data / "after_aligned.tif",
                                    tmp_path / "map.tif", data / "cropland.tif")
    pipeline.check_changes(result, {"before_path": data / "before_aligned.tif"})
    assert_good_map(result["change_map_path"], data / "change_map.tif")


def test_member3_skips_farmland_without_a_cropland_map(data, tmp_path):
    result = real("detect_changes")(data / "before_aligned.tif", data / "after_aligned.tif",
                                    tmp_path / "map.tif")
    pipeline.check_changes(result, {"before_path": data / "before_aligned.tif"})
    assert 3 in result["skipped_categories"] and result["pixel_counts"][3] == 0
    assert "Vegetation loss may include farmland." in result["warnings"]


# ---------------------------------------------------------------- Member 4
def test_member4_measures_areas_and_accuracy(data):
    result = real("analyze_changes")(data / "change_map.tif", data / "reference.csv")
    for code, hectares in CORRECT_HECTARES.items():
        assert result["area_ha"][code] == pytest.approx(hectares)
        assert result["area_m2"][code] == pytest.approx(hectares * 10_000)
    assert result["total_changed_ha"] == pytest.approx(287.0)
    assert sum(result["percent"].values()) == pytest.approx(100)
    names = [indicator["name"] for indicator in result["indicators"]]
    assert {"Vegetation loss", "Urban expansion", "Total changed area"} <= set(names)
    assert result["validation"]["overall_accuracy"] == pytest.approx(0.95)
    assert result["validation"]["sample_count"] == 240
    assert np.sum(result["validation"]["confusion_matrix"]) == 240


@pytest.mark.parametrize("content", [None, "wrong,columns\n1,2\n", "longitude,latitude,category_code\n0,0,1\n"])
def test_member4_gives_areas_but_no_accuracy_without_usable_points(data, tmp_path, content):
    points = tmp_path / "points.csv"
    if content:
        points.write_text(content)
    result = real("analyze_changes")(data / "change_map.tif", points)
    assert result["validation"] is None and result["limitations"]
    assert result["total_changed_ha"] == pytest.approx(287.0)


# ---------------------------------------------------------------- everyone together
def test_complete_pipeline_with_all_real_modules(data, tmp_path):
    real("prepare_images", "detect_changes", "analyze_changes")
    result = pipeline.run_pipeline(data / "before_raw.tif", data / "after_raw.tif",
                                   data / "cropland.tif", data / "reference.csv", run_dir=tmp_path)
    assert result["placeholders"] == []
    assert result["analysis"] is not None, result["warnings"]
    assert_good_map(result["changes"]["change_map_path"], data / "change_map.tif")
    assert result["analysis"]["validation"]["overall_accuracy"] >= 0.90
