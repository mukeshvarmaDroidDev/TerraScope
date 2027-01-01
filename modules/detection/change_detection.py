"""Rule-based satellite land-change detection for TerraScope (Member 3)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.errors import RasterioError
from rasterio.features import sieve
from rasterio.transform import Affine, array_bounds
from rasterio.warp import reproject, transform_bounds

from config.settings import BANDS, CHANGE_CLASS_IDS, CLASSES, NODATA_CLASS

# --- Category codes (from config.settings.CLASSES) ---
CODE_NO_CHANGE = 0
CODE_VEG_LOSS = 1
CODE_URBAN = 2
CODE_AGRI = 3
CODE_WATER_GAIN = 4
CODE_WATER_LOSS = 5
CODE_INVALID = int(NODATA_CLASS)
ALL_CODES = tuple(int(code) for code in sorted(CLASSES.keys()))

# --- Named thresholds (re-check on real Sentinel-2 images) ---
EPS = 1e-6
WATER_NDWI_THRESHOLD = 0.0
WATER_DELTA_THRESHOLD = 0.15
URBAN_NDBI_MIN = 0.0
URBAN_NDBI_DELTA = 0.15
URBAN_MAX_NDVI = 0.30
URBAN_BLUE_RED_RATIO = 0.65  # Splits practice bare soil (~0.52) from urban (~0.80)
AGRI_NDVI_DELTA = 0.20
VEG_BEFORE_MIN_NDVI = 0.35
VEG_LOSS_NDVI_DELTA = 0.20
MIN_FARM_HA = 10.0  # The farmland map also marks patches inside cities. Real fields lie together
# The farmland map misses field edges and small plots. Lost plants there are probably crops if both are true:
NEAR_FARM_M, NEAR_FARM_SHARE = 250.0, 0.25  # there are fields close by
FARM_REGION_M, FARM_REGION_SHARE = 1000.0, 0.50  # it is farming country, not open land inside a city
MIN_PATCH_PIXELS = 5  # Smaller patches (below 0.05 ha at 10 m) are mostly noise

DEFAULT_THRESHOLDS: dict[str, float] = {
    "epsilon": float(EPS),
    "water_ndwi_threshold": float(WATER_NDWI_THRESHOLD),
    "water_delta_threshold": float(WATER_DELTA_THRESHOLD),
    "urban_ndbi_min": float(URBAN_NDBI_MIN),
    "urban_ndbi_delta": float(URBAN_NDBI_DELTA),
    "urban_max_ndvi": float(URBAN_MAX_NDVI),
    "urban_blue_red_ratio": float(URBAN_BLUE_RED_RATIO),
    "agri_ndvi_delta": float(AGRI_NDVI_DELTA),
    "veg_before_min_ndvi": float(VEG_BEFORE_MIN_NDVI),
    "veg_loss_ndvi_delta": float(VEG_LOSS_NDVI_DELTA),
    "min_farm_ha": float(MIN_FARM_HA),
    "near_farm_m": float(NEAR_FARM_M),
    "near_farm_share": float(NEAR_FARM_SHARE),
    "farm_region_m": float(FARM_REGION_M),
    "farm_region_share": float(FARM_REGION_SHARE),
    "min_patch_pixels": float(MIN_PATCH_PIXELS),
}

# --- Cropland metadata and warnings ---
CROPLAND_CLASS_VALUE = 40  # ESA WorldCover cropland class
CROPLAND_YEAR = "2021"
NO_CROPLAND_WARNING = "Vegetation loss may include farmland."
CROPLAND_YEAR_WARNING = (
    f"Cropland mask is from {CROPLAND_YEAR}; farmland gained or converted "
    "in other years may be misclassified."
)


def _require_file(path: Path, label: str) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"{label} file not found: {path}")


def _validate_georeference(ds: rasterio.DatasetReader, label: str) -> None:
    if ds.crs is None:
        raise ValueError(f"{label} has no CRS: {ds.name}")
    if ds.transform is None or ds.transform.determinant == 0:
        raise ValueError(f"{label} has no valid transform: {ds.name}")


def _check_same_grid(
    before_ds: rasterio.DatasetReader,
    after_ds: rasterio.DatasetReader,
) -> None:
    if before_ds.crs != after_ds.crs:
        raise ValueError(f"CRS mismatch: {before_ds.crs} vs {after_ds.crs}")
    if before_ds.width != after_ds.width or before_ds.height != after_ds.height:
        raise ValueError(
            f"Size mismatch: ({before_ds.height}, {before_ds.width}) "
            f"vs ({after_ds.height}, {after_ds.width})"
        )
    if not np.allclose(
        tuple(before_ds.transform),
        tuple(after_ds.transform),
        rtol=0.0,
        atol=1e-6,
    ):
        raise ValueError(
            f"Transform mismatch: {before_ds.transform} vs {after_ds.transform}"
        )


def _find_band_indices(ds: rasterio.DatasetReader) -> dict[str, int]:
    """Find 1-based band numbers by band description, never by position."""
    expected = set(BANDS)
    found: dict[str, int] = {}
    for idx, desc in enumerate(ds.descriptions or (), start=1):
        if desc:
            name = desc.strip().upper()
            if name in expected and name not in found:
                found[name] = idx
    return found


def _read_bands(
    ds: rasterio.DatasetReader,
    band_indices: dict[str, int],
    names: list[str],
) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """Read bands as float32 and build a combined invalid-pixel mask."""
    bands: dict[str, np.ndarray] = {}
    invalid = np.zeros((ds.height, ds.width), dtype=bool)
    for name in names:
        arr = ds.read(band_indices[name], masked=True).astype(np.float32)
        data = np.ma.filled(arr, np.nan)
        invalid |= np.ma.getmaskarray(arr) | ~np.isfinite(data)
        bands[name] = data
    return bands, invalid


def _safe_normalized_diff(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    denom = a + b
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(np.abs(denom) > EPS, (a - b) / denom, np.nan)


def _safe_ratio(numerator: np.ndarray, denominator: np.ndarray) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(np.abs(denominator) > EPS, numerator / denominator, np.nan)


def _load_cropland_mask(
    cropland_path: Path,
    dst_crs: Any,
    dst_transform: Any,
    height: int,
    width: int,
) -> np.ndarray:
    """Match the cropland raster to the image grid with nearest neighbour."""
    try:
        with rasterio.open(cropland_path) as src:
            _validate_georeference(src, "Cropland mask")
            src_data = src.read(1)
            dst_data = np.zeros((height, width), dtype=src_data.dtype)
            reproject(
                source=src_data,
                destination=dst_data,
                src_transform=src.transform,
                src_crs=src.crs,
                src_nodata=src.nodata,
                dst_transform=dst_transform,
                dst_crs=dst_crs,
                dst_nodata=0,
                resampling=Resampling.nearest,
            )
    except RasterioError as exc:
        raise ValueError(
            f"Could not read cropland mask as a raster image ({cropland_path}): {exc}"
        ) from exc
    return dst_data == CROPLAND_CLASS_VALUE


def _land_around(cropland_path: Path, crs: Any, transform: Any, height: int, width: int) -> int:
    """How many pixels the cropland raster continues on every side of the image, up to 1 km."""
    try:
        with rasterio.open(cropland_path) as src:
            _validate_georeference(src, "Cropland mask")
            for margin in range(round(FARM_REGION_M / abs(transform.a)), 0, -1):
                wider = array_bounds(height + 2 * margin, width + 2 * margin, transform * Affine.translation(-margin, -margin))
                west, south, east, north = transform_bounds(crs, src.crs, *wider)
                if (west >= src.bounds.left and south >= src.bounds.bottom
                        and east <= src.bounds.right and north <= src.bounds.top):
                    return margin
    except RasterioError:
        pass  # the next step explains what is wrong with the file
    return 0


def _share_around(mask: np.ndarray, radius: int) -> np.ndarray:
    """Share of True pixels in the square around every pixel. Land outside the image is left out."""
    height, width = mask.shape
    sums = np.zeros((height + 1, width + 1), dtype=np.int32)
    sums[1:, 1:] = mask.cumsum(axis=0, dtype=np.int32).cumsum(axis=1)
    top = np.clip(np.arange(height) - radius, 0, height)[:, None]
    bottom = np.clip(np.arange(height) + radius + 1, 0, height)[:, None]
    left = np.clip(np.arange(width) - radius, 0, width)[None, :]
    right = np.clip(np.arange(width) + radius + 1, 0, width)[None, :]
    inside = sums[bottom, right] - sums[top, right] - sums[bottom, left] + sums[top, left]
    return inside / ((bottom - top) * (right - left))


def _write_change_map(
    output_path: Path,
    result: np.ndarray,
    crs: Any,
    transform: Any,
) -> None:
    height, width = result.shape
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        output_path,
        "w",
        driver="GTiff",
        height=height,
        width=width,
        count=1,
        dtype="uint8",
        crs=crs,
        transform=transform,
        nodata=CODE_INVALID,
        compress="lzw",
    ) as dst:
        dst.write(result, 1)


def detect_changes(
    before_path: str | Path,
    after_path: str | Path,
    output_path: str | Path,
    cropland_path: str | Path | None = None,
) -> dict[str, Any]:
    """Detect rule-based land changes between two aligned Sentinel-2 GeoTIFFs."""
    before_file = Path(before_path)
    after_file = Path(after_path)
    out_file = Path(output_path)
    crop_file = Path(cropland_path) if cropland_path is not None else None

    _require_file(before_file, "Before image")
    _require_file(after_file, "After image")
    if crop_file is not None:
        _require_file(crop_file, "Cropland mask")

    try:
        with rasterio.open(before_file) as before_ds, rasterio.open(after_file) as after_ds:
            _validate_georeference(before_ds, "Before image")
            _validate_georeference(after_ds, "After image")
            _check_same_grid(before_ds, after_ds)

            height, width = int(before_ds.height), int(before_ds.width)
            crs, transform = before_ds.crs, before_ds.transform

            before_idx = _find_band_indices(before_ds)
            after_idx = _find_band_indices(after_ds)
            common_bands = [b for b in BANDS if b in before_idx and b in after_idx]

            before_bands, before_invalid = _read_bands(before_ds, before_idx, common_bands)
            after_bands, after_invalid = _read_bands(after_ds, after_idx, common_bands)
    except RasterioError as exc:
        raise ValueError(f"Could not read input images as raster GeoTIFFs: {exc}") from exc

    warnings_list: list[str] = []
    skipped: set[int] = set()
    invalid = before_invalid | after_invalid

    common_set = set(common_bands)
    missing_bands = [b for b in BANDS if b not in common_set]
    if missing_bands:
        warnings_list.append(
            f"Missing required bands in one or both images: {', '.join(missing_bands)}."
        )

    has_ndwi = {"B03", "B08"} <= common_set
    has_ndvi = {"B04", "B08"} <= common_set
    has_ndbi = {"B11", "B08"} <= common_set
    has_blue_red = {"B02", "B04"} <= common_set

    # Skip categories whose required bands or masks are missing
    if not has_ndwi:
        skipped.update((CODE_WATER_GAIN, CODE_WATER_LOSS))
        warnings_list.append("Skipped water gain/loss (4, 5): requires B03 and B08.")
    if not has_ndvi:
        skipped.add(CODE_VEG_LOSS)
        warnings_list.append("Skipped vegetation loss (1): requires B04 and B08.")
    if not (has_ndbi and has_ndvi and has_blue_red):
        skipped.add(CODE_URBAN)
        warnings_list.append(
            "Skipped urban expansion (2): requires B02, B04, B08, and B11."
        )

    if crop_file is None:
        skipped.add(CODE_AGRI)
        warnings_list.append(NO_CROPLAND_WARNING)
    else:
        warnings_list.append(CROPLAND_YEAR_WARNING)
        if not has_ndvi:
            skipped.add(CODE_AGRI)
            warnings_list.append("Skipped agricultural change (3): requires B04 and B08.")

    if all(code in skipped for code in CHANGE_CLASS_IDS):
        missing_str = ", ".join(missing_bands) if missing_bands else "none"
        raise ValueError(
            f"No change categories can be detected; missing bands: {missing_str}."
        )

    # Calculate spectral indices safely
    indices_used: list[str] = []
    before_ndwi = after_ndwi = delta_ndwi = None
    if has_ndwi:
        before_ndwi = _safe_normalized_diff(before_bands["B03"], before_bands["B08"])
        after_ndwi = _safe_normalized_diff(after_bands["B03"], after_bands["B08"])
        delta_ndwi = after_ndwi - before_ndwi
        invalid |= ~np.isfinite(before_ndwi) | ~np.isfinite(after_ndwi)
        indices_used.append("NDWI")

    before_ndvi = after_ndvi = delta_ndvi = None
    if has_ndvi:
        before_ndvi = _safe_normalized_diff(before_bands["B08"], before_bands["B04"])
        after_ndvi = _safe_normalized_diff(after_bands["B08"], after_bands["B04"])
        delta_ndvi = after_ndvi - before_ndvi
        invalid |= ~np.isfinite(before_ndvi) | ~np.isfinite(after_ndvi)
        indices_used.append("NDVI")

    before_ndbi = after_ndbi = delta_ndbi = None
    if has_ndbi:
        before_ndbi = _safe_normalized_diff(before_bands["B11"], before_bands["B08"])
        after_ndbi = _safe_normalized_diff(after_bands["B11"], after_bands["B08"])
        delta_ndbi = after_ndbi - before_ndbi
        invalid |= ~np.isfinite(before_ndbi) | ~np.isfinite(after_ndbi)
        indices_used.append("NDBI")

    after_blue_red = None
    if has_blue_red and CODE_URBAN not in skipped:
        # Keep dark water valid if B04 == 0; only skip the urban test on that pixel
        after_blue_red = _safe_ratio(after_bands["B02"], after_bands["B04"])
        indices_used.append("B02/B04")

    if np.all(invalid):
        raise ValueError("No valid pixels available on both dates.")

    cropland_mask: np.ndarray | None = None
    if crop_file is not None and CODE_AGRI not in skipped:
        # A small area can lie inside a large field, so also look at the farmland around it
        margin = _land_around(crop_file, crs, transform, height, width)
        farms = _load_cropland_mask(crop_file, crs, transform * Affine.translation(-margin, -margin),
                                    height + 2 * margin, width + 2 * margin)
        smallest = round(MIN_FARM_HA * 10_000 / abs(transform.a * transform.e))
        smallest = min(smallest, farms.size - 1)  # the filter must be smaller than the image
        if smallest > 1:
            farms &= sieve(farms.astype(np.uint8), smallest, connectivity=8) == 1
        image_part = np.s_[margin:margin + height, margin:margin + width]
        cropland_mask = farms[image_part]

    # First-match priority: water (4/5) -> urban (2) -> agriculture (3) -> veg loss (1)
    result = np.full((height, width), CODE_NO_CHANGE, dtype=np.uint8)
    assigned = invalid.copy()

    # 1. Water gain (4) or water loss (5)
    if (
        CODE_WATER_GAIN not in skipped
        and before_ndwi is not None
        and after_ndwi is not None
        and delta_ndwi is not None
    ):
        water_gain = (
            ~assigned
            & (before_ndwi < WATER_NDWI_THRESHOLD)
            & (after_ndwi >= WATER_NDWI_THRESHOLD)
            & (delta_ndwi >= WATER_DELTA_THRESHOLD)
        )
        result[water_gain] = CODE_WATER_GAIN
        assigned |= water_gain

        water_loss = (
            ~assigned
            & (before_ndwi >= WATER_NDWI_THRESHOLD)
            & (after_ndwi < WATER_NDWI_THRESHOLD)
            & (delta_ndwi <= -WATER_DELTA_THRESHOLD)
        )
        result[water_loss] = CODE_WATER_LOSS
        assigned |= water_loss

    # 2. Urban expansion (2) with B02/B04 filter to reject bare soil
    urban_spectral_match = np.zeros((height, width), dtype=bool)
    if (
        CODE_URBAN not in skipped
        and after_ndbi is not None
        and delta_ndbi is not None
        and after_ndvi is not None
        and after_blue_red is not None
    ):
        urban_spectral_match = (
            (after_ndbi >= URBAN_NDBI_MIN)
            & (delta_ndbi >= URBAN_NDBI_DELTA)
            & (after_ndvi <= URBAN_MAX_NDVI)
        )
        if after_ndwi is not None:  # dark sea has the same NDBI values as buildings
            urban_spectral_match &= after_ndwi < WATER_NDWI_THRESHOLD
        urban = (
            ~assigned
            & urban_spectral_match
            & np.isfinite(after_blue_red)
            & (after_blue_red >= URBAN_BLUE_RED_RATIO)
        )
        result[urban] = CODE_URBAN
        assigned |= urban

    # 3. Different crop stage (3) — cropland value 40 only
    if (
        CODE_AGRI not in skipped
        and cropland_mask is not None
        and delta_ndvi is not None
    ):
        agri = ~assigned & cropland_mask & (np.abs(delta_ndvi) >= AGRI_NDVI_DELTA)
        result[agri] = CODE_AGRI
        assigned |= agri

    # 4. Vegetation loss (1)
    if (
        CODE_VEG_LOSS not in skipped
        and before_ndvi is not None
        and delta_ndvi is not None
    ):
        veg_loss = (
            ~assigned
            & (before_ndvi >= VEG_BEFORE_MIN_NDVI)
            & (delta_ndvi <= -VEG_LOSS_NDVI_DELTA)
        )
        result[veg_loss] = CODE_VEG_LOSS
        if cropland_mask is not None:  # field edges and plots that the farmland map misses
            probably_crops = veg_loss.copy()
            for distance, share in ((NEAR_FARM_M, NEAR_FARM_SHARE), (FARM_REGION_M, FARM_REGION_SHARE)):
                radius = max(1, round(distance / abs(transform.a)))
                probably_crops &= _share_around(farms, radius)[image_part] >= share
            result[probably_crops] = CODE_AGRI
        assigned |= veg_loss

    # Changed but unclear pixels stay 0 and are counted (vegetation gain is excluded)
    uncertain_mask = urban_spectral_match & ~assigned
    if before_ndvi is not None and delta_ndvi is not None:
        uncertain_mask |= (
            ~assigned
            & (delta_ndvi <= -VEG_LOSS_NDVI_DELTA)
            & (before_ndvi < VEG_BEFORE_MIN_NDVI)
        )
    if after_ndwi is not None:  # NDVI also moves on open water, which means nothing there
        uncertain_mask &= after_ndwi < WATER_NDWI_THRESHOLD
    uncertain_pixels = int(np.sum(uncertain_mask))

    # Give tiny patches the category of their surroundings. Missing pixels stay missing.
    if result.size > MIN_PATCH_PIXELS:
        result = sieve(result, MIN_PATCH_PIXELS, mask=~invalid, connectivity=8)
    result[invalid] = CODE_INVALID
    _write_change_map(out_file, result, crs, transform)

    pixel_counts = {int(code): int(np.sum(result == code)) for code in ALL_CODES}
    categories = {int(code): str(name) for code, name in CLASSES.items()}
    skipped_categories = sorted(int(code) for code in skipped)

    metadata: dict[str, str] = {
        "indices_used": ", ".join(indices_used),
        "bands_used": ", ".join(common_bands),
        "missing_bands": ", ".join(missing_bands) if missing_bands else "none",
        "priority_order": "4/5 (water) -> 2 (urban) -> 3 (agriculture) -> 1 (vegetation loss)",
        "pixel_size_m": f"{abs(float(transform.a)):.2f}x{abs(float(transform.e)):.2f}",
        "cropland_used": "yes" if cropland_mask is not None else "no",
        "cropland_class_value": str(CROPLAND_CLASS_VALUE) if cropland_mask is not None else "none",
        "cropland_year": CROPLAND_YEAR if cropland_mask is not None else "none",
    }

    return {
        "change_map_path": out_file,
        "pixel_counts": pixel_counts,
        "categories": categories,
        "method": (
            "Rule-based Sentinel-2 spectral index thresholds (NDVI, NDBI, NDWI) "
            "with a later-date B02/B04 bare-soil filter and optional cropland mask."
        ),
        "thresholds": dict(DEFAULT_THRESHOLDS),
        "uncertain_pixels": uncertain_pixels,
        "skipped_categories": skipped_categories,
        "metadata": metadata,
        "warnings": warnings_list,
    }