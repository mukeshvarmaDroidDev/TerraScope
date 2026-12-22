from pathlib import Path
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from modules.data.preprocessing import prepare_images


def _write_synthetic_tif(path: Path, data: np.ndarray, crs: str, transform) -> None:
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=data.shape[1],
        width=data.shape[2],
        count=data.shape[0],
        dtype=data.dtype,
        crs=crs,
        transform=transform,
    ) as dst:
        dst.write(data)
        dst.descriptions = ("B02", "B03", "B04", "B08", "B11")


def test_prepare_images_aligns_crs_and_dimensions(tmp_path: Path) -> None:
    before_path = tmp_path / "before.tif"
    after_path = tmp_path / "after.tif"
    out_dir = tmp_path / "processed"

    before_data = np.full((5, 100, 100), 0.2, dtype=np.float32)
    before_data[0, 0, 0] = np.nan  # one invalid pixel
    _write_synthetic_tif(
        before_path,
        before_data,
        crs="EPSG:32644",
        transform=from_origin(742420.0, 1960000.0, 10.0, 10.0),
    )

    after_data = np.full((5, 90, 90), 0.3, dtype=np.float32)
    _write_synthetic_tif(
        after_path,
        after_data,
        crs="EPSG:32644",
        transform=from_origin(742420.0, 1960000.0, 12.0, 12.0),
    )

    result = prepare_images(str(before_path), str(after_path), str(out_dir))

    assert Path(result["before_path"]).exists()
    assert Path(result["after_path"]).exists()
    assert result["crs"] == "EPSG:32644"
    assert result["bands"] == ["B02", "B03", "B04", "B08", "B11"]
    assert 0 < result["valid_pixels"] < result["total_pixels"]


def test_prepare_images_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises((FileNotFoundError, rasterio.errors.RasterioIOError)):
        prepare_images(
            str(tmp_path / "missing_before.tif"),
            str(tmp_path / "missing_after.tif"),
            str(tmp_path / "processed"),
        )