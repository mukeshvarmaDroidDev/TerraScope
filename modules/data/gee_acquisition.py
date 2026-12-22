"""
Member 2 — Google Earth Engine Acquisition Module
File: modules/data/gee_acquisition.py

Downloads two Sentinel-2 Level-2A (COPERNICUS/S2_SR_HARMONIZED) median
composites covering the same area across the same months in two different years.

Note: Requires prior `earthengine authenticate` and a valid GEE project ID
passed via argument or the GEE_PROJECT environment variable. No credentials
are stored in this file.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import ee
import requests

DATASET_ID = "COPERNICUS/S2_SR_HARMONIZED"
GEE_BANDS: List[str] = ["B2", "B3", "B4", "B8", "B11"]
TARGET_BANDS: List[str] = ["B02", "B03", "B04", "B08", "B11"]
SCL_MASK_CLASSES: List[int] = [0, 1, 3, 8, 9, 10]
DEFAULT_SCALE_METERS = 10


def initialize_ee(project_id: Optional[str] = None) -> None:
    """Initialize Earth Engine using a local auth token and project ID."""
    proj = project_id or os.environ.get("GEE_PROJECT")
    if proj:
        ee.Initialize(project=proj)
    else:
        ee.Initialize()


def build_bbox(
    center_lon: float, center_lat: float, size_km: float = 3.0
) -> Tuple[float, float, float, float]:
    """
    Create a rough square bounding box (min_lon, min_lat, max_lon, max_lat)
    centered on (center_lon, center_lat).
    """
    import math

    half_km = size_km / 2.0
    lat_offset = half_km / 111.32
    lon_offset = half_km / (111.32 * max(math.cos(math.radians(center_lat)), 0.1))
    return (
        center_lon - lon_offset,
        center_lat - lat_offset,
        center_lon + lon_offset,
        center_lat + lat_offset,
    )


def _mask_s2_scl(image: ee.Image) -> ee.Image:
    """Mask SCL classes 0, 1, 3, 8, 9, 10 and keep target bands scaled to reflectance."""
    scl = image.select("SCL")
    invalid = (
        scl.eq(SCL_MASK_CLASSES[0])
        .Or(scl.eq(SCL_MASK_CLASSES[1]))
        .Or(scl.eq(SCL_MASK_CLASSES[2]))
        .Or(scl.eq(SCL_MASK_CLASSES[3]))
        .Or(scl.eq(SCL_MASK_CLASSES[4]))
        .Or(scl.eq(SCL_MASK_CLASSES[5]))
    )
    valid_mask = invalid.Not()
    return (
        image.select(GEE_BANDS, TARGET_BANDS)
        .updateMask(valid_mask)
        .toFloat()
        .divide(10000.0)
    )


def _download_image(
    image: ee.Image,
    region: ee.Geometry,
    out_path: Path,
    crs: str,
    scale: int = DEFAULT_SCALE_METERS,
) -> None:
    """Download a small Earth Engine image directly as a GeoTIFF."""
    url = image.getDownloadURL(
        {
            "region": region,
            "scale": scale,
            "crs": crs,
            "format": "GEO_TIFF",
            "bands": TARGET_BANDS,
        }
    )
    resp = requests.get(url, timeout=180)
    resp.raise_for_status()
    out_path.write_bytes(resp.content)


def download_sentinel2_pair(
    bbox: Tuple[float, float, float, float],
    before_dates: Tuple[str, str],
    after_dates: Tuple[str, str],
    output_dir: str | Path = "data/raw",
    *,
    crs: str = "EPSG:32644",
    scale: int = DEFAULT_SCALE_METERS,
    project_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Download earlier and later Sentinel-2 L2A median composites as GeoTIFFs.

    Returns a metadata dictionary and saves it to <output_dir>/metadata.json.
    """
    initialize_ee(project_id)

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    region = ee.Geometry.Rectangle(list(bbox))

    before_col = (
        ee.ImageCollection(DATASET_ID)
        .filterBounds(region)
        .filterDate(before_dates[0], before_dates[1])
    )
    after_col = (
        ee.ImageCollection(DATASET_ID)
        .filterBounds(region)
        .filterDate(after_dates[0], after_dates[1])
    )

    before_count = int(before_col.size().getInfo())
    after_count = int(after_col.size().getInfo())

    if before_count == 0 or after_count == 0:
        raise ValueError(
            f"No Sentinel-2 scenes found (before={before_count}, after={after_count}). "
            "Expand the date range or check the bounding box."
        )

    before_img = before_col.map(_mask_s2_scl).median().clip(region)
    after_img = after_col.map(_mask_s2_scl).median().clip(region)

    before_path = out_dir / "before_raw.tif"
    after_path = out_dir / "after_raw.tif"

    _download_image(before_img, region, before_path, crs=crs, scale=scale)
    _download_image(after_img, region, after_path, crs=crs, scale=scale)

    metadata: Dict[str, Any] = {
        "dataset": DATASET_ID,
        "before_dates": list(before_dates),
        "after_dates": list(after_dates),
        "before_scene_count": before_count,
        "after_scene_count": after_count,
        "bbox_epsg4326": list(bbox),
        "crs": crs,
        "resolution_meters": scale,
        "bands": TARGET_BANDS,
        "scl_masked_classes": SCL_MASK_CLASSES,
        "cloud_free_verified": False,
        "before_file": str(before_path),
        "after_file": str(after_path),
    }

    (out_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


if __name__ == "__main__":
    # 3 x 3 km smoke test (replace center coords for your real study area in Step 4)
    test_bbox = build_bbox(center_lon=83.30, center_lat=17.70, size_km=3.0)
    meta = download_sentinel2_pair(
        bbox=test_bbox,
        before_dates=("2023-01-01", "2023-03-31"),
        after_dates=("2025-01-01", "2025-03-31"),
        output_dir="data/raw",
        crs="EPSG:32644",
        scale=10,
    )
    print(json.dumps(meta, indent=2))