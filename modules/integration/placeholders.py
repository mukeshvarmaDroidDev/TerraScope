"""TEMPORARY stand-ins for Members 2, 3 and 4. They do NOT analyse anything.

The pipeline uses them only while a real function is missing. They follow
docs/INTEGRATION_CONTRACT.md, so real modules can replace them directly.
"""
from pathlib import Path

import numpy as np
import rasterio

from config.settings import BANDS, CHANGE_CLASS_IDS, CLASSES, LASTING_CLASS_IDS, NODATA_CLASS


def prepare_images(before_path, after_path, output_dir) -> dict:
    """Member 2 placeholder: copies two images that ALREADY line up. No alignment."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    images = []
    with rasterio.open(before_path) as first, rasterio.open(after_path) as second:
        if first.count != len(BANDS) or second.count != len(BANDS):
            raise ValueError(f"Each image needs {len(BANDS)} bands: {', '.join(BANDS)}.")
        if (first.crs, first.transform, first.shape) != (second.crs, second.transform, second.shape):
            raise ValueError("The images do not line up. Member 2's module is needed.")
        for src in (first, second):
            image = src.read(masked=True).astype("float32").filled(np.nan)
            if np.issubdtype(np.dtype(src.dtypes[0]), np.integer):
                image = image / 10_000  # integers store reflectance x 10000
            images.append(image)
        crs, transform, width, height = first.crs, first.transform, first.width, first.height

    # A pixel must be usable on both dates, otherwise we cannot compare it.
    valid = np.isfinite(images[0]).all(axis=0) & np.isfinite(images[1]).all(axis=0)
    paths = [output_dir / "before_aligned.tif", output_dir / "after_aligned.tif"]
    for image, path in zip(images, paths):
        image[:, ~valid] = np.nan
        with rasterio.open(path, "w", driver="GTiff", width=width, height=height,
                           count=len(BANDS), dtype="float32", crs=crs,
                           transform=transform, nodata=np.nan) as dst:
            dst.write(image)
            dst.descriptions = BANDS

    return {
        "before_path": paths[0], "after_path": paths[1],
        "crs": crs.to_string() if crs else "", "transform": list(transform)[:6],
        "width": width, "height": height,
        "bands": list(BANDS), "missing_bands": [],
        "valid_pixels": int(valid.sum()), "total_pixels": width * height,
        "warnings": [],
    }


def detect_changes(before_path, after_path, output_path, cropland_path=None) -> dict:
    """Member 3 placeholder: draws five fixed squares and ignores the images."""
    with rasterio.open(before_path) as src:
        valid = src.dataset_mask() > 0
        profile = {"crs": src.crs, "transform": src.transform}
        height, width = src.shape

    class_map = np.zeros((height, width), dtype="uint8")
    side = max(1, min(height, width // 5) // 2)
    top = (height - side) // 2
    for i, class_id in enumerate(CHANGE_CLASS_IDS):
        left = (2 * i + 1) * width // 10 - side // 2
        class_map[top:top + side, left:left + side] = class_id
    class_map[~valid] = NODATA_CLASS

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(output_path, "w", driver="GTiff", width=width, height=height,
                       count=1, dtype="uint8", nodata=NODATA_CLASS, **profile) as dst:
        dst.write(class_map, 1)

    counts = {class_id: int((class_map == class_id).sum()) for class_id in CLASSES}
    return {
        "change_map_path": output_path, "pixel_counts": counts,
        "categories": dict(CLASSES), "method": "PLACEHOLDER: fixed squares, not a real result",
        "thresholds": {}, "uncertain_pixels": 0,
        "skipped_categories": [], "metadata": {}, "warnings": [],
    }


def analyze_changes(change_map_path, reference_labels_path=None) -> dict:
    """Member 4 placeholder: counts pixels. Never returns an accuracy score."""
    with rasterio.open(change_map_path) as src:
        class_map = src.read(1)
        pixel_m2 = abs(src.transform.a * src.transform.e)

    counts = {class_id: int((class_map == class_id).sum()) for class_id in CLASSES}
    land = {class_id: n for class_id, n in counts.items() if class_id != NODATA_CLASS}
    total = max(1, sum(land.values()))
    area_m2 = {class_id: n * pixel_m2 for class_id, n in land.items()}
    percent = {class_id: 100 * n / total for class_id, n in land.items()}
    changed_m2 = sum(area_m2[class_id] for class_id in LASTING_CLASS_IDS)

    def share(name, value):
        return {"name": name, "value": value, "unit": "% of valid area",
                "explanation": "Pixels in this category divided by valid pixels, x 100."}

    limitations = ["Placeholder analysis: only pixel counting."]
    if reference_labels_path is not None:
        limitations.append("Accuracy was not calculated: Member 4's module is not connected.")
    return {
        "pixel_counts": counts, "area_m2": area_m2,
        "area_ha": {class_id: m2 / 10_000 for class_id, m2 in area_m2.items()},
        "percent": percent,
        "total_changed_m2": changed_m2, "total_changed_ha": changed_m2 / 10_000,
        "indicators": [
            share("Vegetation loss", percent[1]),
            share("Urban expansion", percent[2]),
            share("Total changed area", sum(percent[c] for c in LASTING_CLASS_IDS)),
        ],
        "validation": None, "limitations": limitations,
    }
