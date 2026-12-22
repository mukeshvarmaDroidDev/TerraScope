"""Turns GeoTIFF files into pictures for the dashboard and, later, the report."""
import base64
from io import BytesIO

import numpy as np
import rasterio
from PIL import Image
from rasterio.warp import transform

from config.settings import CLASS_COLORS, MAX_DISPLAY_SIZE, NODATA_CLASS


def display_step(height: int, width: int) -> int:
    """Draw every n-th pixel, so large images stay fast. Analysis uses all pixels."""
    return max(1, int(np.ceil(max(height, width) / MAX_DISPLAY_SIZE)))


def read_rgb_pair(before_path, after_path) -> tuple[np.ndarray, np.ndarray]:
    """Natural-colour pictures of both dates, as uint8 (height, width, 3).

    Both use the SAME brightness limits. With separate limits, a field that did
    not change could look different on the two dates.
    """
    images = []
    for path in (before_path, after_path):
        with rasterio.open(path) as src:
            names = list(src.descriptions)
            missing = [band for band in ("B04", "B03", "B02") if band not in names]
            if missing:
                raise ValueError(f"No colour picture: band {', '.join(missing)} is missing.")
            step = display_step(src.height, src.width)
            bands = src.read([names.index(band) + 1 for band in ("B04", "B03", "B02")])
        images.append(np.moveaxis(bands[:, ::step, ::step], 0, -1))

    values = np.concatenate([image[np.isfinite(image)] for image in images])
    low, high = np.percentile(values, [2, 98]) if values.size else (0, 1)

    def stretch(image):
        scaled = np.clip((image - low) / max(high - low, 1e-6), 0, 1)
        picture = (np.nan_to_num(scaled) * 255).astype("uint8")
        picture[~np.isfinite(image).all(axis=2)] = 200  # missing data is light grey
        return picture

    return stretch(images[0]), stretch(images[1])


def read_class_map(path) -> np.ndarray:
    with rasterio.open(path) as src:
        step = display_step(src.height, src.width)
        return src.read(1)[::step, ::step]


def color_overlay(class_map: np.ndarray, class_ids: list[int]) -> np.ndarray:
    """Colour the chosen categories. Everything else stays transparent."""
    overlay = np.zeros((*class_map.shape, 4), dtype="uint8")
    overlay[class_map == NODATA_CLASS] = (150, 150, 150, 160)
    for class_id in class_ids:
        color = CLASS_COLORS[class_id].lstrip("#")
        overlay[class_map == class_id] = [int(color[i:i + 2], 16) for i in (0, 2, 4)] + [255]
    return overlay


def swipe(before: np.ndarray, after: np.ndarray, percent: int) -> np.ndarray:
    """Left part shows 'before', the rest shows 'after', with a white line between."""
    column = round(before.shape[1] * percent / 100)
    picture = after.copy()
    picture[:, :column] = before[:, :column]
    if 0 < column < before.shape[1]:
        picture[:, max(0, column - 1):column + 1] = 255
    return picture


def image_corners(path) -> list[list[float]]:
    """[longitude, latitude] of the four corners: top-left, then clockwise."""
    with rasterio.open(path) as src:
        box = src.bounds
        lons, lats = transform(src.crs, "EPSG:4326",
                               [box.left, box.right, box.right, box.left],
                               [box.top, box.top, box.bottom, box.bottom])
    return [[lon, lat] for lon, lat in zip(lons, lats)]


def to_data_uri(picture: np.ndarray) -> str:
    """A PNG written as text, which is how Plotly accepts a picture on a map."""
    buffer = BytesIO()
    Image.fromarray(picture).save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
