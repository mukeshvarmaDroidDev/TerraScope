"""
Member 2 — Satellite Data Preprocessing Module
File: modules/data/preprocessing.py

Aligns two satellite GeoTIFFs (earlier and later dates) onto the exact same
10 m grid, CRS, transform, size, extent, band order, and nodata mask.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import rasterio
from rasterio.crs import CRS
from rasterio.enums import Resampling
from rasterio.transform import Affine
from rasterio.warp import reproject, transform_bounds

TARGET_BAND_ORDER: List[str] = ["B02", "B03", "B04", "B08", "B11"]
DEFAULT_RESOLUTION: float = 10.0  # meters


def _check_file(path: Path, label: str) -> None:
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"{label} image not found: {path}")


def _get_band_names(src: rasterio.DatasetReader) -> List[str]:
    desc = src.descriptions
    if desc and all(d is not None and str(d).strip() != "" for d in desc):
        return [str(d).strip() for d in desc]
    if src.count == len(TARGET_BAND_ORDER):
        return list(TARGET_BAND_ORDER)
    return [f"band_{i + 1}" for i in range(src.count)]


def _compute_overlap_grid(
    src_before: rasterio.DatasetReader,
    src_after: rasterio.DatasetReader,
    resolution: float = DEFAULT_RESOLUTION,
    target_crs: Optional[CRS] = None,
) -> Tuple[CRS, Affine, int, int]:
    if src_before.crs is None or src_after.crs is None:
        raise ValueError("Both images must have a valid CRS.")

    dst_crs = target_crs or src_before.crs

    # Transform both bounding boxes into the destination CRS
    b_bounds = transform_bounds(src_before.crs, dst_crs, *src_before.bounds)
    a_bounds = transform_bounds(src_after.crs, dst_crs, *src_after.bounds)

    # Intersection: (left, bottom, right, top)
    left = max(b_bounds[0], a_bounds[0])
    bottom = max(b_bounds[1], a_bounds[1])
    right = min(b_bounds[2], a_bounds[2])
    top = min(b_bounds[3], a_bounds[3])

    if left >= right or bottom >= top:
        raise ValueError(
            "Images do not spatially overlap. "
            f"Before bounds: {b_bounds}, After bounds: {a_bounds}"
        )

    width = int(np.floor((right - left) / resolution))
    height = int(np.floor((top - bottom) / resolution))

    if width <= 0 or height <= 0:
        raise ValueError(
            f"Overlap area is smaller than 1 pixel at {resolution} m resolution "
            f"(computed {height}x{width})."
        )

    dst_transform = Affine(resolution, 0.0, left, 0.0, -resolution, top)
    return dst_crs, dst_transform, width, height


def _reproject_raster(
    src: rasterio.DatasetReader,
    dst_crs: CRS,
    dst_transform: Affine,
    width: int,
    height: int,
    band_indices: List[int],
) -> np.ndarray:
    out = np.full((len(band_indices), height, width), np.nan, dtype=np.float32)

    for out_idx, src_idx in enumerate(band_indices):
        raw = src.read(src_idx).astype(np.float32)

        # Convert source nodata and non-finite values to NaN
        if src.nodata is not None and not np.isnan(src.nodata):
            raw[raw == float(src.nodata)] = np.nan
        raw[~np.isfinite(raw)] = np.nan
        if np.issubdtype(np.dtype(src.dtypes[src_idx - 1]), np.integer):
            raw = raw / 10000.0  # whole numbers store reflectance x 10000

        reproject(
            source=raw,
            destination=out[out_idx],
            src_transform=src.transform,
            src_crs=src.crs,
            src_nodata=np.nan,
            dst_transform=dst_transform,
            dst_crs=dst_crs,
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )

    out[~np.isfinite(out)] = np.nan
    return out


def _write_tif(
    path: Path,
    data: np.ndarray,
    crs: CRS,
    transform: Affine,
    band_names: List[str],
) -> None:
    count, height, width = data.shape
    profile = {
        "driver": "GTiff",
        "height": height,
        "width": width,
        "count": count,
        "dtype": "float32",
        "crs": crs,
        "transform": transform,
        "nodata": float("nan"),
        "compress": "deflate",
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(data)
        for i, name in enumerate(band_names, start=1):
            dst.set_band_description(i, name)


def prepare_images(
    before_path: str | Path,
    after_path: str | Path,
    output_dir: str | Path = "data/processed",
) -> Dict[str, Any]:
    """
    Prepare two satellite images so they share the exact same CRS, transform,
    size, extent, band order, and nodata mask.

    Returns
    -------
    dict with keys:
        before_path, after_path, crs, transform, width, height,
        band_names, valid_percent
    """
    before_p = Path(before_path)
    after_p = Path(after_path)
    out_dir = Path(output_dir)

    _check_file(before_p, "Before")
    _check_file(after_p, "After")
    out_dir.mkdir(parents=True, exist_ok=True)

    with rasterio.open(before_p) as src_before, rasterio.open(after_p) as src_after:
        dst_crs, dst_transform, width, height = _compute_overlap_grid(
            src_before, src_after, resolution=DEFAULT_RESOLUTION
        )

        # Match bands cleanly (use common count without inventing missing bands)
        band_count = min(src_before.count, src_after.count)
        band_indices = list(range(1, band_count + 1))

        before_names = _get_band_names(src_before)[:band_count]
        after_names = _get_band_names(src_after)[:band_count]
        band_names = (
            before_names
            if before_names == after_names
            else [f"band_{i + 1}" for i in range(band_count)]
        )

        before_arr = _reproject_raster(
            src_before, dst_crs, dst_transform, width, height, band_indices
        )
        after_arr = _reproject_raster(
            src_after, dst_crs, dst_transform, width, height, band_indices
        )

    # Shared nodata mask: invalid in either image -> NaN in both
    shared_valid = np.all(np.isfinite(before_arr), axis=0) & np.all(
        np.isfinite(after_arr), axis=0
    )
    before_arr[:, ~shared_valid] = np.nan
    after_arr[:, ~shared_valid] = np.nan

    before_out = out_dir / "before.tif"
    after_out = out_dir / "after.tif"

    _write_tif(before_out, before_arr, dst_crs, dst_transform, band_names)
    _write_tif(after_out, after_arr, dst_crs, dst_transform, band_names)

    total_pixels = height * width

    return {
        "before_path": before_out,
    "after_path": after_out,
    "crs": dst_crs.to_string(),
    "transform": list(dst_transform)[:6],
    "width": int(width),
    "height": int(height),
    "bands": list(band_names),
    "missing_bands": [b for b in TARGET_BAND_ORDER if b not in band_names],
    "valid_pixels": int(np.sum(shared_valid)),
    "total_pixels": int(total_pixels),
    "warnings": [],
        
    }


if __name__ == "__main__":
    import json

    result = prepare_images(
        "data/raw/sample_before.tif",
        "data/raw/sample_after.tif",
        "data/processed",
    )
    print(json.dumps(result, indent=2))