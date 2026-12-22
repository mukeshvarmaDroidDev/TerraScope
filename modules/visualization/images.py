"""Turns GeoTIFF files into pictures for the dashboard and, later, the report."""
import base64
from io import BytesIO

import numpy as np
import rasterio
from PIL import Image
from rasterio.transform import from_bounds
from rasterio.warp import (Resampling, calculate_default_transform, reproject, transform,
                           transform_bounds)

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


# ---------------------------------------------------------------- pictures for the web map
def web_grid(path) -> tuple:
    """Size, position and [[south, west], [north, east]] of a picture for a web map.

    Web maps use their own projection (EPSG:3857). Drawing our UTM image without
    converting it would tilt it slightly against the streets below.
    """
    with rasterio.open(path) as src:
        where, width, height = calculate_default_transform(
            src.crs, "EPSG:3857", src.width, src.height, *src.bounds)
    factor = max(1.0, max(width, height) / MAX_DISPLAY_SIZE)
    left, top, right, bottom = where.c, where.f, where.c + where.a * width, where.f + where.e * height
    width, height = int(width / factor), int(height / factor)
    where = from_bounds(left, bottom, right, top, width, height)
    west, south, east, north = transform_bounds("EPSG:3857", "EPSG:4326", left, bottom, right, top)
    return where, width, height, [[south, west], [north, east]]


def to_web(path, bands: list[int], grid: tuple, nodata) -> np.ndarray:
    """Read some bands on the web grid. Nearest neighbour never mixes category codes."""
    where, width, height, _ = grid
    with rasterio.open(path) as src:
        output = np.full((len(bands), height, width), nodata, dtype=src.dtypes[0])
        reproject(rasterio.band(src, bands), output, dst_transform=where, dst_crs="EPSG:3857",
                  dst_nodata=nodata, resampling=Resampling.nearest)
    return output


def webp_uri(picture: np.ndarray, lossless: bool = False) -> str:
    buffer = BytesIO()
    Image.fromarray(picture).save(buffer, format="WEBP", quality=88, lossless=lossless)
    return "data:image/webp;base64," + base64.b64encode(buffer.getvalue()).decode()


def map_layers(before_path, after_path, change_map_path) -> dict:
    """Everything the workspace map draws after an analysis."""
    grid = web_grid(change_map_path)
    layers = {"bounds": grid[3], "images": {}, "classes": {}}

    names = []
    for path in (before_path, after_path):
        with rasterio.open(path) as src:
            names.append(list(src.descriptions))
    if all(band in found for band in ("B04", "B03", "B02") for found in names):
        pair = [np.moveaxis(to_web(path, [found.index(b) + 1 for b in ("B04", "B03", "B02")], grid, np.nan), 0, -1)
                for path, found in zip((before_path, after_path), names)]
        values = np.concatenate([image[np.isfinite(image)] for image in pair])
        low, high = np.percentile(values, [2, 98]) if values.size else (0, 1)  # same limits for both
        for key, image in zip(("before", "after"), pair):
            visible = np.isfinite(image).all(axis=2)
            color = np.nan_to_num(np.clip((image - low) / max(high - low, 1e-6), 0, 1))
            rgba = np.dstack([color * 255, visible * 255]).astype("uint8")
            layers["images"][key] = webp_uri(rgba)

    codes = to_web(change_map_path, [1], grid, NODATA_CLASS)[0]
    for class_id in CLASS_COLORS:
        overlay = color_overlay(np.where(codes == class_id, codes, 0), [class_id])
        layers["classes"][class_id] = webp_uri(overlay, lossless=True)
    return layers
