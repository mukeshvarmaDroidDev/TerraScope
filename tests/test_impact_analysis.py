"""Tests for Member 4: modules/analysis/impact_analysis.py."""

from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from config.settings import NODATA_CLASS, PROCESSED_DIR
from modules.analysis.impact_analysis import analyze_changes
from tests.make_test_data import make_test_data

TEST_DATA_DIR = PROCESSED_DIR / "test_data"


@pytest.fixture(scope="module")
def synthetic_data_dir() -> Path:
    change_map = TEST_DATA_DIR / "change_map.tif"
    reference_csv = TEST_DATA_DIR / "reference.csv"
    if not (change_map.exists() and reference_csv.exists()):
        make_test_data()
    return TEST_DATA_DIR


def _write_map(path: Path, array: np.ndarray, crs: str = "EPSG:32645", pixel_size: float = 10.0) -> None:
    transform = from_origin(400_000, 1_700_000, pixel_size, pixel_size)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=array.shape[0],
        width=array.shape[1],
        count=1,
        dtype="uint8",
        crs=crs,
        transform=transform,
        nodata=NODATA_CLASS,
    ) as dst:
        dst.write(array, 1)


def test_synthetic_areas_and_validation(synthetic_data_dir: Path) -> None:
    result = analyze_changes(
        synthetic_data_dir / "change_map.tif",
        synthetic_data_dir / "reference.csv",
    )

    assert result["area_ha"][1] == pytest.approx(90.0)
    assert result["area_ha"][2] == pytest.approx(70.0)
    assert result["area_ha"][3] == pytest.approx(56.0)
    assert result["area_ha"][4] == pytest.approx(32.0)
    assert result["area_ha"][5] == pytest.approx(39.0)
    assert result["total_changed_ha"] == pytest.approx(287.0)
    assert result["total_changed_m2"] == pytest.approx(2_870_000.0)

    # Plain Python types check
    assert type(result["total_changed_ha"]) is float
    assert all(type(v) is int for v in result["pixel_counts"].values())

    # Required indicators
    indicator_names = {ind["name"] for ind in result["indicators"]}
    assert {"Vegetation loss", "Urban expansion", "Total changed area"}.issubset(indicator_names)

    # Validation check
    val = result["validation"]
    assert val is not None
    assert val["sample_count"] == 240
    assert val["overall_accuracy"] == pytest.approx(0.95)
    assert val["labels"] == [0, 1, 2, 3, 4, 5]
    assert len(val["confusion_matrix"]) == 6


def test_no_csv_returns_areas_and_none_validation(synthetic_data_dir: Path) -> None:
    result = analyze_changes(synthetic_data_dir / "change_map.tif", None)
    assert result["validation"] is None
    assert result["total_changed_ha"] == pytest.approx(287.0)
    assert len(result["limitations"]) > 0


def test_broken_csv_returns_areas_and_none_validation(synthetic_data_dir: Path, tmp_path: Path) -> None:
    bad_csv = tmp_path / "broken.csv"
    bad_csv.write_text("wrong_col1,wrong_col2\n1,2\n", encoding="utf-8")

    result = analyze_changes(synthetic_data_dir / "change_map.tif", bad_csv)
    assert result["validation"] is None
    assert result["total_changed_ha"] == pytest.approx(287.0)
    assert any("missing required column" in msg.lower() for msg in result["limitations"])


def test_points_outside_map_are_skipped(synthetic_data_dir: Path, tmp_path: Path) -> None:
    outside_csv = tmp_path / "outside.csv"
    outside_csv.write_text(
        "longitude,latitude,category_code\n0.0,0.0,1\n10.0,10.0,2\n",
        encoding="utf-8",
    )

    result = analyze_changes(synthetic_data_dir / "change_map.tif", outside_csv)
    assert result["validation"] is None
    assert result["total_changed_ha"] == pytest.approx(287.0)
    assert any("outside" in msg.lower() or "no usable" in msg.lower() for msg in result["limitations"])


def test_unknown_code_raises_value_error(tmp_path: Path) -> None:
    bad_map = tmp_path / "unknown_code.tif"
    _write_map(bad_map, np.array([[0, 1], [9, 2]], dtype="uint8"))

    with pytest.raises(ValueError, match="Unknown category code"):
        analyze_changes(bad_map)


def test_non_metre_crs_raises_value_error(tmp_path: Path) -> None:
    geo_map = tmp_path / "geo.tif"
    _write_map(geo_map, np.array([[0, 1], [2, 3]], dtype="uint8"), crs="EPSG:4326", pixel_size=0.001)

    with pytest.raises(ValueError, match="projected in metres"):
        analyze_changes(geo_map)


def test_missing_file_raises_file_not_found() -> None:
    with pytest.raises(FileNotFoundError):
        analyze_changes("data/processed/test_data/does_not_exist.tif")