"""Member 4: Area calculation, environmental impact indicators, and validation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import rasterio
from pyproj import CRS, Transformer
from rasterio.errors import RasterioIOError
from rasterio.transform import rowcol

from config.settings import CLASSES, LASTING_CLASS_IDS, NODATA_CLASS

VALID_CLASS_IDS = [0, 1, 2, 3, 4, 5]
ALL_CLASS_IDS = sorted(CLASSES.keys())
METRE_UNIT_NAMES = {"metre", "meter", "metres", "meters", "m"}


def _check_projected_metres(crs_raw: Any) -> CRS:
    """Verify the raster has a projected CRS in metres."""
    if crs_raw is None:
        raise ValueError("Change map has no CRS; cannot compute areas.")
    crs = CRS.from_user_input(crs_raw)
    if not crs.is_projected:
        raise ValueError(f"Change map CRS must be projected in metres, got: {crs.to_string()}")
    unit_name = (crs.axis_info[0].unit_name or "").strip().lower() if crs.axis_info else ""
    if unit_name not in METRE_UNIT_NAMES:
        raise ValueError(f"Change map CRS units must be metres, got: '{unit_name}'")
    return crs


def _read_change_map(change_map_path: str | Path) -> tuple[np.ndarray, CRS, Any]:
    """Open and validate the change map GeoTIFF."""
    path = Path(change_map_path)
    if not path.exists():
        raise FileNotFoundError(f"Change map file not found: {path}")

    try:
        with rasterio.open(path) as src:
            if src.transform is None or src.transform.is_identity:
                raise ValueError(f"Change map has no valid geotransform: {path}")
            crs = _check_projected_metres(src.crs)
            data = src.read(1)
            transform = src.transform
    except RasterioIOError as exc:
        raise ValueError(f"File cannot be read as a raster image: {path}") from exc

    return data, crs, transform


def _compute_areas(
    data: np.ndarray,
    transform: Any,
) -> tuple[dict[int, int], dict[int, float], dict[int, float], dict[int, float], float, float]:
    """Count pixels and compute areas (m², ha) and valid-area percentages."""
    unique_codes = {int(v) for v in np.unique(data)}
    unknown = sorted(unique_codes - set(ALL_CLASS_IDS))
    if unknown:
        raise ValueError(f"Unknown category code(s) in change map: {unknown}")

    pixel_counts = {int(code): int(np.sum(data == code)) for code in ALL_CLASS_IDS}
    valid_pixels = sum(pixel_counts[code] for code in VALID_CLASS_IDS)
    if valid_pixels == 0:
        raise ValueError("Change map contains no valid pixels (all pixels are NoData).")

    pixel_area_m2 = float(abs(transform.a * transform.e))
    if pixel_area_m2 <= 0:
        raise ValueError("Change map transform produces a non-positive pixel area.")

    area_m2: dict[int, float] = {}
    area_ha: dict[int, float] = {}
    percent: dict[int, float] = {}

    for code in VALID_CLASS_IDS:
        m2 = float(pixel_counts[code] * pixel_area_m2)
        area_m2[code] = m2
        area_ha[code] = float(m2 / 10_000.0)
        percent[code] = float((pixel_counts[code] / valid_pixels) * 100.0)

    total_changed_m2 = float(sum(area_m2[code] for code in LASTING_CLASS_IDS))
    total_changed_ha = float(total_changed_m2 / 10_000.0)

    return pixel_counts, area_m2, area_ha, percent, total_changed_m2, total_changed_ha


def _build_indicators(area_ha: dict[int, float], percent: dict[int, float]) -> list[dict[str, Any]]:
    """Build transparent environmental indicators directly from calculated areas."""
    total_changed_pct = float(sum(percent[code] for code in LASTING_CLASS_IDS))
    net_water_ha = float(area_ha[4] - area_ha[5])

    return [
        {
            "name": "Vegetation loss",
            "value": round(percent[1], 4),
            "unit": "% of valid area",
            "explanation": "Code 1 pixels divided by total valid pixels (codes 0-5) times 100.",
        },
        {
            "name": "Urban expansion",
            "value": round(percent[2], 4),
            "unit": "% of valid area",
            "explanation": "Code 2 pixels divided by total valid pixels (codes 0-5) times 100.",
        },
        {
            "name": "Total changed area",
            "value": round(total_changed_pct, 4),
            "unit": "% of valid area",
            "explanation": "Sum of changed pixels (codes 1, 2, 4 and 5) divided by total valid pixels times 100.",
        },
        {
            "name": "Different crop stage",
            "value": round(percent[3], 4),
            "unit": "% of valid area",
            "explanation": "Code 3 pixels divided by total valid pixels (codes 0-5) times 100.",
        },
        {
            "name": "Net water change",
            "value": round(net_water_ha, 4),
            "unit": "ha",
            "explanation": "Water gain (code 4, ha) minus water loss (code 5, ha). Positive = net gain.",
        },
    ]


def _validate_against_csv(
    data: np.ndarray,
    crs: CRS,
    transform: Any,
    reference_labels_path: str | Path | None,
) -> tuple[dict[str, Any] | None, list[str]]:
    """Validate change map against a reference CSV (longitude, latitude, category_code)."""
    if reference_labels_path is None:
        return None, ["No reference CSV provided; accuracy metrics are unavailable."]

    csv_path = Path(reference_labels_path)
    if not csv_path.exists():
        return None, [f"Reference CSV not found ({csv_path}); accuracy metrics are unavailable."]

    try:
        df = pd.read_csv(csv_path)
    except Exception as exc:
        return None, [f"Reference CSV could not be read ({exc}); accuracy metrics are unavailable."]

    required_cols = {"longitude", "latitude", "category_code"}
    if not required_cols.issubset(df.columns):
        missing = sorted(required_cols - set(df.columns))
        return None, [f"Reference CSV is missing required column(s): {missing}."]

    df = df.dropna(subset=["longitude", "latitude", "category_code"])
    if df.empty:
        return None, ["Reference CSV has no usable rows; accuracy metrics are unavailable."]

    try:
        lons = df["longitude"].astype(float).to_numpy()
        lats = df["latitude"].astype(float).to_numpy()
        ref_codes = df["category_code"].astype(int).to_numpy()
    except (ValueError, TypeError):
        return None, ["Reference CSV contains non-numeric coordinates or invalid category codes."]

    transformer = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    xs, ys = transformer.transform(lons, lats)

    finite_mask = np.isfinite(xs) & np.isfinite(ys)
    skipped = int(np.sum(~finite_mask))

    if np.any(finite_mask):
        rows, cols = rowcol(transform, xs[finite_mask], ys[finite_mask])
        finite_ref_codes = ref_codes[finite_mask]
    else:
        rows, cols, finite_ref_codes = [], [], []

    height, width = data.shape
    y_true: list[int] = []
    y_pred: list[int] = []

    for r, c, ref_code in zip(rows, cols, finite_ref_codes):
        r_int, c_int, ref_int = int(r), int(c), int(ref_code)
        if not (0 <= r_int < height and 0 <= c_int < width):
            skipped += 1
            continue
        if ref_int not in VALID_CLASS_IDS:
            skipped += 1
            continue
        pred_int = int(data[r_int, c_int])
        if pred_int == NODATA_CLASS:
            skipped += 1
            continue
        y_true.append(ref_int)
        y_pred.append(pred_int)

    notes: list[str] = []
    if skipped > 0:
        notes.append(f"Skipped {skipped} reference point(s) outside the map, on NoData, or with invalid codes.")

    sample_count = len(y_true)
    if sample_count == 0:
        notes.append("No usable reference points fell on valid map pixels; accuracy metrics are unavailable.")
        return None, notes

    # Build 6x6 confusion matrix: rows = reference, columns = predicted
    matrix = [[0 for _ in VALID_CLASS_IDS] for _ in VALID_CLASS_IDS]
    for true_c, pred_c in zip(y_true, y_pred):
        matrix[true_c][pred_c] += 1

    correct = sum(matrix[i][i] for i in VALID_CLASS_IDS)
    overall_accuracy = float(correct / sample_count)

    per_class: dict[int, dict[str, Any]] = {}
    for idx in VALID_CLASS_IDS:
        tp = matrix[idx][idx]
        support = int(sum(matrix[idx]))
        pred_total = int(sum(matrix[row][idx] for row in VALID_CLASS_IDS))

        precision = float(tp / pred_total) if pred_total > 0 else None
        recall = float(tp / support) if support > 0 else None
        if precision is not None and recall is not None and (precision + recall) > 0:
            f1 = float(2.0 * precision * recall / (precision + recall))
        else:
            f1 = None

        per_class[idx] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": support,
        }

    validation = {
        "overall_accuracy": overall_accuracy,
        "labels": list(VALID_CLASS_IDS),
        "confusion_matrix": matrix,
        "per_class": per_class,
        "sample_count": int(sample_count),
    }
    return validation, notes


def analyze_changes(
    change_map_path: str | Path,
    reference_labels_path: str | Path | None = None,
) -> dict[str, Any]:
    """Calculate areas, environmental indicators, and optional CSV validation."""
    data, crs, transform = _read_change_map(change_map_path)
    (
        pixel_counts,
        area_m2,
        area_ha,
        percent,
        total_changed_m2,
        total_changed_ha,
    ) = _compute_areas(data, transform)

    indicators = _build_indicators(area_ha, percent)
    validation, validation_notes = _validate_against_csv(
        data, crs, transform, reference_labels_path
    )

    limitations = [
        "Areas depend on the classification accuracy of the change map.",
        "Indicators are satellite-derived area estimates, not direct field measurements.",
        "Code 255 (No data) pixels are excluded from valid area and percentage calculations.",
    ]
    limitations.extend(validation_notes)

    return {
        "pixel_counts": pixel_counts,
        "area_m2": area_m2,
        "area_ha": area_ha,
        "percent": percent,
        "total_changed_m2": total_changed_m2,
        "total_changed_ha": total_changed_ha,
        "indicators": indicators,
        "validation": validation,
        "limitations": limitations,
    }