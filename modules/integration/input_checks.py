"""Checks two images before the pipeline starts, and explains problems simply.

Without this, a wrong file would fail deep inside a team module with a message
that only a programmer understands. These checks only read the files. Aligning
and cleaning the images is still Member 2's job.
"""
import filecmp
from pathlib import Path

import numpy as np
import rasterio
from rasterio.errors import RasterioError
from rasterio.warp import transform_bounds

from config.settings import BANDS, MAX_IMAGE_SIZE


class InputError(ValueError):
    """The user's image cannot be used. The message says what to do about it."""


def check_image(path: Path, name: str) -> tuple[float, float, float, float]:
    """Check one image. Returns its (west, south, east, north) in degrees.

    name is how we refer to it in messages, for example "earlier image".
    """
    if not path.is_file():
        raise InputError(f"The {name} was not found: {path}")
    try:
        with rasterio.open(path) as src:
            check_location(src, name)
            check_size(src, name)
            check_bands(src, name)
            check_values(src, name)
            return transform_bounds(src.crs, "EPSG:4326", *src.bounds)
    except RasterioError as error:
        raise InputError(f"The {name} could not be read. It may be damaged, or not a GeoTIFF. "
                         "Please download or export it again.") from error


def check_location(src, name: str) -> None:
    # An image without a location gets the "identity" transform: 1 pixel = 1 unit at 0, 0.
    if src.crs is None or src.transform.is_identity:
        raise InputError(f"The {name} has no map location, so areas cannot be measured. "
                         "Use a GeoTIFF exported from a satellite source, not a screenshot or photo.")


def check_size(src, name: str) -> None:
    if max(src.width, src.height) > MAX_IMAGE_SIZE:
        raise InputError(f"The {name} is too large: {src.width} x {src.height} pixels. The limit is "
                         f"{MAX_IMAGE_SIZE} x {MAX_IMAGE_SIZE}. Please export a smaller area.")


def check_bands(src, name: str) -> None:
    """Bands are found by name. Without any names, there must be exactly five."""
    named = [band for band in src.descriptions if band]
    if named and not set(named) & set(BANDS):
        raise InputError(f"The {name} has none of the bands we need. It has: {', '.join(named)}. "
                         f"We need: {', '.join(BANDS)}.")
    if not named and src.count != len(BANDS):
        raise InputError(f"The {name} has {src.count} band(s) without names. We need {len(BANDS)}, "
                         f"in this order: {', '.join(BANDS)}.")


def check_values(src, name: str) -> None:
    """Whole numbers must be reflectance x 10000, and decimals reflectance 0 to 1."""
    if src.dtypes[0] in ("uint8", "int8"):
        raise InputError(f"The {name} is an ordinary 8-bit picture. We need the original satellite "
                         "values, so choose a data export instead of a preview or colour image.")
    # Reading a small version is fast, and enough to see the scale of the values.
    small = src.read(out_shape=(src.count, min(src.height, 200), min(src.width, 200)), masked=True)
    values = small.compressed()
    values = values[np.isfinite(values)]
    if values.size == 0:
        raise InputError(f"The {name} has no usable pixels. It may be completely covered by cloud.")
    if np.issubdtype(values.dtype, np.floating) and np.percentile(values, 95) > 2:
        raise InputError(f"The {name} has decimal values far above 1. Decimal values must be "
                         "reflectance from 0 to 1. Divide them by 10000, or export whole numbers.")


def check_inputs(before_path, after_path) -> list[str]:
    """Check both images. Raises InputError, or returns warnings for the user."""
    before_path, after_path = Path(before_path), Path(after_path)
    first = check_image(before_path, "earlier image")
    second = check_image(after_path, "later image")

    # Two boxes overlap only if they overlap in both directions.
    overlap = (min(first[2], second[2]) > max(first[0], second[0])
               and min(first[3], second[3]) > max(first[1], second[1]))
    if not overlap:
        raise InputError("The two images show different places, so they cannot be compared. "
                         "Please choose two images of the same area.")
    if filecmp.cmp(before_path, after_path, shallow=False):
        return ["Both images are the same file, so no real change can be found. "
                "Please check that you chose two different dates."]
    return []
