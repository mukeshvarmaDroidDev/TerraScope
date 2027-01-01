"""Tests for TerraScope rule-based land-change detection (Member 3)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from config.settings import BANDS, CLASSES, NODATA_CLASS, PROCESSED_DIR
from modules.detection.change_detection import (
    NO_CROPLAND_WARNING,
    detect_changes,
)

TEST_DATA_DIR = PROCESSED_DIR / "test_data"
BEFORE_TIF = TEST_DATA_DIR / "before_aligned.tif"
AFTER_TIF = TEST_DATA_DIR / "after_aligned.tif"
CROPLAND_TIF = TEST_DATA_DIR / "cropland.tif"
REFERENCE_TIF = TEST_DATA_DIR / "change_map.tif"

EXPECTED_KEYS = {
    "change_map_path",
    "pixel_counts",
    "categories",
    "method",
    "thresholds",
    "uncertain_pixels",
    "skipped_categories",
    "metadata",
    "warnings",
}


def _write_dummy_tif(
    path: Path,
    bands: dict[str, np.ndarray],
    crs: str = "EPSG:32645",
    transform=None,
) -> None:
    if transform is None:
        transform = from_origin(400_000.0, 1_700_000.0, 10.0, 10.0)
    names = list(bands.keys())
    height, width = bands[names[0]].shape
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=height,
        width=width,
        count=len(names),
        dtype="float32",
        crs=crs,
        transform=transform,
        nodata=np.nan,
    ) as dst:
        for idx, name in enumerate(names, start=1):
            dst.write(bands[name].astype(np.float32), idx)
            dst.set_band_description(idx, name)


def test_accuracy_against_reference(tmp_path: Path) -> None:
    out_path = tmp_path / "pred_change_map.tif"
    summary = detect_changes(BEFORE_TIF, AFTER_TIF, out_path, cropland_path=CROPLAND_TIF)

    assert any("2021" in w for w in summary["warnings"])

    with rasterio.open(REFERENCE_TIF) as ref_ds, rasterio.open(out_path) as pred_ds:
        ref = ref_ds.read(1)
        pred = pred_ds.read(1)

    valid = ref != NODATA_CLASS
    assert np.any(valid), "Reference map has no valid pixels."
    overall_acc = float(np.mean(pred[valid] == ref[valid]))
    assert overall_acc >= 0.95, f"Overall valid accuracy too low: {overall_acc:.4f}"

    for cls in (1, 2, 3, 4, 5):
        ref_pos = (ref == cls) & valid
        pred_pos = (pred == cls) & valid
        tp = int(np.sum(ref_pos & pred_pos))
        ref_count = int(np.sum(ref_pos))
        pred_count = int(np.sum(pred_pos))

        assert ref_count > 0, f"Class {cls} missing from reference map."
        assert pred_count > 0, f"Class {cls} was never predicted."

        recall = tp / ref_count
        precision = tp / pred_count
        assert recall >= 0.90, f"Class {cls} recall too low: {recall:.4f}"
        assert precision >= 0.90, f"Class {cls} precision too low: {precision:.4f}"


def test_without_cropland_skips_category_3(tmp_path: Path) -> None:
    out_path = tmp_path / "pred_no_crop.tif"
    summary = detect_changes(BEFORE_TIF, AFTER_TIF, out_path, cropland_path=None)

    assert summary["skipped_categories"] == [3]
    assert NO_CROPLAND_WARNING in summary["warnings"]
    assert summary["pixel_counts"][3] == 0

    with rasterio.open(out_path) as ds:
        data = ds.read(1)
    assert int(np.sum(data == 3)) == 0


def test_pixel_counts_metadata_and_contract_types(tmp_path: Path) -> None:
    out_path = tmp_path / "nested" / "pred_counts.tif"
    summary = detect_changes(BEFORE_TIF, AFTER_TIF, out_path, cropland_path=CROPLAND_TIF)

    assert set(summary.keys()) == EXPECTED_KEYS
    assert isinstance(summary["change_map_path"], Path)
    assert summary["change_map_path"] == out_path
    assert type(summary["method"]) is str
    assert type(summary["uncertain_pixels"]) is int
    assert all(type(c) is int for c in summary["skipped_categories"])
    assert all(type(w) is str for w in summary["warnings"])
    assert all(type(k) is str and type(v) is float for k, v in summary["thresholds"].items())
    assert all(type(k) is str and type(v) is str for k, v in summary["metadata"].items())
    assert all(type(k) is int and type(v) is str for k, v in summary["categories"].items())
    assert summary["categories"] == CLASSES

    with rasterio.open(BEFORE_TIF) as src, rasterio.open(out_path) as dst:
        data = dst.read(1)
        assert dst.dtypes == ("uint8",)
        assert dst.count == 1
        assert dst.nodata == NODATA_CLASS
        assert dst.crs == src.crs
        assert dst.transform == src.transform
        assert dst.width == src.width and dst.height == src.height
        total_pixels = dst.width * dst.height

    counts = summary["pixel_counts"]
    assert set(counts.keys()) == set(CLASSES.keys())
    assert all(type(k) is int and type(v) is int for k, v in counts.items())
    assert sum(counts.values()) == total_pixels
    for code in CLASSES:
        assert counts[code] == int(np.sum(data == code))


def test_missing_file_raises_file_not_found(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.tif"
    out_path = tmp_path / "out.tif"

    with pytest.raises(FileNotFoundError):
        detect_changes(missing, AFTER_TIF, out_path)
    with pytest.raises(FileNotFoundError):
        detect_changes(BEFORE_TIF, missing, out_path)
    with pytest.raises(FileNotFoundError):
        detect_changes(BEFORE_TIF, AFTER_TIF, out_path, cropland_path=missing)


def test_mismatched_grids_raise_value_error(tmp_path: Path) -> None:
    arr = np.full((4, 4), 0.2, dtype=np.float32)
    bands = {name: arr for name in BANDS}

    base = tmp_path / "base.tif"
    diff_crs = tmp_path / "diff_crs.tif"
    diff_transform = tmp_path / "diff_transform.tif"
    diff_size = tmp_path / "diff_size.tif"
    out_path = tmp_path / "out.tif"

    _write_dummy_tif(base, bands, crs="EPSG:32645")
    _write_dummy_tif(diff_crs, bands, crs="EPSG:4326")
    _write_dummy_tif(
        diff_transform,
        bands,
        crs="EPSG:32645",
        transform=from_origin(400_020.0, 1_700_000.0, 10.0, 10.0),
    )
    small = {name: np.full((3, 3), 0.2, dtype=np.float32) for name in BANDS}
    _write_dummy_tif(diff_size, small, crs="EPSG:32645")

    for bad in (diff_crs, diff_transform, diff_size):
        with pytest.raises(ValueError):
            detect_changes(base, bad, out_path)


def test_reordered_bands_read_by_description(tmp_path: Path) -> None:
    # Reverse band order; forest -> bare must still detect class 1
    forest = {"B02": 0.03, "B03": 0.06, "B04": 0.04, "B08": 0.40, "B11": 0.16}
    bare = {"B02": 0.12, "B03": 0.17, "B04": 0.23, "B08": 0.29, "B11": 0.36}

    before_bands = {b: np.full((2, 2), forest[b], dtype=np.float32) for b in reversed(BANDS)}
    after_bands = {b: np.full((2, 2), bare[b], dtype=np.float32) for b in reversed(BANDS)}

    before = tmp_path / "before_rev.tif"
    after = tmp_path / "after_rev.tif"
    out_path = tmp_path / "out_rev.tif"

    _write_dummy_tif(before, before_bands)
    _write_dummy_tif(after, after_bands)

    summary = detect_changes(before, after, out_path)
    assert summary["pixel_counts"][1] == 4


def test_missing_b11_and_zero_division(tmp_path: Path) -> None:
    arr = np.array([[0.0, 0.3], [0.2, 0.4]], dtype=np.float32)
    bands = {"B02": arr, "B03": arr, "B04": arr, "B08": arr}

    before = tmp_path / "before_no_b11.tif"
    after = tmp_path / "after_no_b11.tif"
    out_path = tmp_path / "out_no_b11.tif"

    _write_dummy_tif(before, bands)
    _write_dummy_tif(after, bands)

    summary = detect_changes(before, after, out_path)
    assert 2 in summary["skipped_categories"]
    assert any("B11" in w for w in summary["warnings"])

    with rasterio.open(out_path) as dst:
        data = dst.read(1)
    assert data[0, 0] == NODATA_CLASS


def test_missing_essential_band_raises_value_error(tmp_path: Path) -> None:
    arr = np.full((2, 2), 0.2, dtype=np.float32)
    bands = {"B02": arr, "B03": arr, "B04": arr, "B11": arr}  # B08 missing

    before = tmp_path / "before_no_b08.tif"
    after = tmp_path / "after_no_b08.tif"
    _write_dummy_tif(before, bands)
    _write_dummy_tif(after, bands)

    with pytest.raises(ValueError, match="B08"):
        detect_changes(before, after, tmp_path / "out.tif")


def test_unreadable_file_and_all_nan_raise_value_error(tmp_path: Path) -> None:
    bad = tmp_path / "bad.tif"
    bad.write_bytes(b"not a geotiff")
    with pytest.raises(ValueError):
        detect_changes(bad, AFTER_TIF, tmp_path / "out_bad.tif")

    nan_arr = np.full((2, 2), np.nan, dtype=np.float32)
    bands = {name: nan_arr for name in BANDS}
    before_nan = tmp_path / "before_nan.tif"
    after_nan = tmp_path / "after_nan.tif"
    _write_dummy_tif(before_nan, bands)
    _write_dummy_tif(after_nan, bands)

    with pytest.raises(ValueError):
        detect_changes(before_nan, after_nan, tmp_path / "out_nan.tif")


def test_sea_is_never_urban_expansion(tmp_path: Path) -> None:
    """Values measured in the sea near Visakhapatnam, where 23% of an area was wrongly urban."""
    before = {"B02": 0.08, "B03": 0.0747, "B04": 0.05, "B08": 0.0352, "B11": 0.0155}
    after = {"B02": 0.05, "B03": 0.0411, "B04": 0.02, "B08": 0.0059, "B11": 0.00855}
    for name, values in (("before", before), ("after", after)):
        _write_dummy_tif(tmp_path / f"{name}.tif", {band: np.full((20, 20), value) for band, value in values.items()})
    summary = detect_changes(tmp_path / "before.tif", tmp_path / "after.tif", tmp_path / "map.tif")
    assert summary["pixel_counts"][0] == 400
    assert summary["uncertain_pixels"] == 0


def test_tiny_farmland_patches_in_a_city_are_not_farms(tmp_path: Path) -> None:
    green = {"B02": 0.03, "B03": 0.06, "B04": 0.05, "B08": 0.30, "B11": 0.20}
    dry = {"B02": 0.05, "B03": 0.08, "B04": 0.10, "B08": 0.25, "B11": 0.22}
    for name, values in (("before", green), ("after", dry)):
        _write_dummy_tif(tmp_path / f"{name}.tif", {band: np.full((60, 60), value) for band, value in values.items()})
    crops = np.zeros((60, 60), dtype=np.uint8)
    crops[2:17, 2:17] = 40    # 225 pixels: 2.25 ha
    crops[20:55, 20:55] = 40  # 1225 pixels: 12.25 ha
    with rasterio.open(tmp_path / "before.tif") as src:
        place = {"crs": src.crs, "transform": src.transform}
    with rasterio.open(tmp_path / "crops.tif", "w", driver="GTiff", height=60, width=60, count=1, dtype="uint8", **place) as dst:
        dst.write(crops, 1)
    summary = detect_changes(tmp_path / "before.tif", tmp_path / "after.tif", tmp_path / "map.tif", tmp_path / "crops.tif")
    assert summary["pixel_counts"][3] == 1225
    assert summary["pixel_counts"][1] == 3600 - 1225


@pytest.mark.parametrize(("farm_rows", "expected"), [(150, 3), (40, 1)])
def test_lost_plants_beside_fields_are_crops_only_in_farming_country(tmp_path: Path, farm_rows: int, expected: int) -> None:
    """A strip the farmland map misses. With few fields around, as in a city, it stays vegetation loss."""
    green = {"B02": 0.03, "B03": 0.06, "B04": 0.05, "B08": 0.30, "B11": 0.20}
    dry = {"B02": 0.05, "B03": 0.08, "B04": 0.10, "B08": 0.25, "B11": 0.22}
    after = {band: np.full((200, 200), value) for band, value in green.items()}
    for band, value in dry.items():
        after[band][farm_rows:farm_rows + 5] = value  # the strip beside the fields
    _write_dummy_tif(tmp_path / "before.tif", {band: np.full((200, 200), value) for band, value in green.items()})
    _write_dummy_tif(tmp_path / "after.tif", after)
    crops = np.zeros((200, 200), dtype=np.uint8)
    crops[:farm_rows] = 40
    with rasterio.open(tmp_path / "before.tif") as src:
        place = {"crs": src.crs, "transform": src.transform}
    with rasterio.open(tmp_path / "crops.tif", "w", driver="GTiff", height=200, width=200, count=1, dtype="uint8", **place) as dst:
        dst.write(crops, 1)
    summary = detect_changes(tmp_path / "before.tif", tmp_path / "after.tif", tmp_path / "map.tif", tmp_path / "crops.tif")
    assert summary["pixel_counts"][expected] == 1000
    assert summary["pixel_counts"][0] == 39_000


@pytest.mark.parametrize("side", [10, 11, 20, 31, 32, 33])
@pytest.mark.parametrize(("field_around", "expected"), [(True, 3), (False, 1)])
def test_small_area_uses_the_farmland_around_it(tmp_path: Path, side: int, field_around: bool, expected: int) -> None:
    """From 0.1 x 0.1 km. Inside a large field it is farmland, on a small marked patch in a city it is not."""
    green = {"B02": 0.03, "B03": 0.06, "B04": 0.05, "B08": 0.30, "B11": 0.20}
    dry = {"B02": 0.05, "B03": 0.08, "B04": 0.10, "B08": 0.25, "B11": 0.22}
    for name, values in (("before", green), ("after", dry)):
        _write_dummy_tif(tmp_path / f"{name}.tif", {band: np.full((side, side), value) for band, value in values.items()})
    with rasterio.open(tmp_path / "before.tif") as src:
        crs, transform = src.crs, src.transform
    crops = np.full((side + 200, side + 200), 40 if field_around else 0, dtype=np.uint8)
    crops[100:110, 100:110] = 40  # 1 ha
    with rasterio.open(tmp_path / "crops.tif", "w", driver="GTiff", height=side + 200, width=side + 200, count=1,
                       dtype="uint8", crs=crs, transform=transform * transform.translation(-100, -100)) as dst:
        dst.write(crops, 1)
    summary = detect_changes(tmp_path / "before.tif", tmp_path / "after.tif", tmp_path / "map.tif", tmp_path / "crops.tif")
    assert summary["pixel_counts"][expected] == side * side


def test_small_area_without_farmland_around_it_still_works(tmp_path: Path) -> None:
    green = {"B02": 0.03, "B03": 0.06, "B04": 0.05, "B08": 0.30, "B11": 0.20}
    for name in ("before", "after"):
        _write_dummy_tif(tmp_path / f"{name}.tif", {band: np.full((10, 10), value) for band, value in green.items()})
    with rasterio.open(tmp_path / "before.tif") as src:
        place = {"crs": src.crs, "transform": src.transform}
    with rasterio.open(tmp_path / "crops.tif", "w", driver="GTiff", height=10, width=10, count=1, dtype="uint8", **place) as dst:
        dst.write(np.full((10, 10), 40, dtype=np.uint8), 1)
    summary = detect_changes(tmp_path / "before.tif", tmp_path / "after.tif", tmp_path / "map.tif", tmp_path / "crops.tif")
    assert summary["pixel_counts"][0] == 100
