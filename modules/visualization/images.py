"""Turns GeoTIFF files into pictures for the dashboard and, later, the report."""
import hashlib
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image, ImageFilter
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, calculate_default_transform, reproject, transform_bounds

from config.settings import CLASS_COLORS, MAX_DISPLAY_SIZE, NODATA_CLASS, PROJECT_ROOT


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


# ---------------------------------------------------------------- pictures for the web map
PICTURE_DIR = PROJECT_ROOT / "static" / "generated"  # Streamlit serves static/ to the browser
KEEP_RUNS = 20
_later = ThreadPoolExecutor(1)  # makes the pictures that nobody looks at first
FINER = 2           # draw each 10 m pixel with at least 2 x 2 screen pixels, so edges look smooth
FINEST = 12         # a small area fills the whole screen, so it gets more of them
SMALL_PICTURE = 800 # until its longest side is about this long
MAX_PICTURE = 1800  # longest side of a picture in the area viewer

# Colours of the three index views, from low to high
INDEX_COLORS = {
    "plants": [(-0.1, "#7a4b2a"), (0.15, "#d9b77c"), (0.35, "#d8e29a"), (0.55, "#5fae4a"), (0.8, "#0c5a2a")],
    "water": [(-0.6, "#6b5a45"), (-0.2, "#cdbf9f"), (0.0, "#dff0f2"), (0.2, "#4fa3d9"), (0.6, "#0b3c8c")],
    "built": [(-0.5, "#14532d"), (-0.2, "#8fbf8a"), (0.0, "#f0ead6"), (0.15, "#ef8a47"), (0.4, "#a11d2c")],
}


def web_grid(path, finer: int = 1) -> tuple:
    """Size, position and [[south, west], [north, east]] of a picture for a web map.

    Web maps use their own projection (EPSG:3857). Drawing our UTM image without
    converting it would tilt it slightly against the streets below.
    """
    with rasterio.open(path) as src:
        where, width, height = calculate_default_transform(
            src.crs, "EPSG:3857", src.width, src.height, *src.bounds)
    limit = MAX_DISPLAY_SIZE if finer == 1 else MAX_PICTURE
    factor = max(1 / finer, max(width, height) / limit)
    left, top, right, bottom = where.c, where.f, where.c + where.a * width, where.f + where.e * height
    width, height = int(width / factor), int(height / factor)
    where = from_bounds(left, bottom, right, top, width, height)
    west, south, east, north = transform_bounds("EPSG:3857", "EPSG:4326", left, bottom, right, top)
    return where, width, height, [[south, west], [north, east]]


def to_web(path, bands: list[int], grid: tuple, nodata, smooth: bool = False) -> np.ndarray:
    """Read some bands on the web grid. Never use smooth for category codes: it would mix them."""
    where, width, height, _ = grid
    with rasterio.open(path) as src:
        output = np.full((len(bands), height, width), nodata, dtype=src.dtypes[0])
        reproject(rasterio.band(src, bands), output, dst_transform=where, dst_crs="EPSG:3857", dst_nodata=nodata,
                  resampling=Resampling.cubic if smooth else Resampling.nearest)
    return output


def difference(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Normalised difference, the formula behind NDVI, NDWI and NDBI."""
    with np.errstate(divide="ignore", invalid="ignore"):
        return (a - b) / (a + b)


def match_colors(before: dict, after: dict) -> dict:
    """Give the earlier image the same warmth and brightness as the later one. For viewing only.

    Light and haze differ from day to day. We look at pixels whose plant cover stayed
    the same: they should look the same in both images. For every band we find the
    straight line (gain, offset) that makes them equal and apply it to the whole image.
    """
    plants = [difference(image["B08"], image["B04"]) for image in (before, after)]
    same = np.abs(plants[0] - plants[1]) < 0.06
    matched = dict(before)
    for band in ("B02", "B03", "B04"):
        use = same & np.isfinite(before[band]) & np.isfinite(after[band])
        if use.sum() < 500:
            continue
        old, new = before[band][use], after[band][use]
        gain = np.clip(new.std() / max(old.std(), 1e-6), 0.6, 1.7)
        matched[band] = before[band] * gain + (new.mean() - old.mean() * gain)
    return matched


def natural_picture(image: dict, limits: list) -> np.ndarray:
    layers = [np.clip((image[band] - low) / max(high - low, 1e-6), 0, 1)
              for band, (low, high) in zip(("B04", "B03", "B02"), limits)]
    color = np.dstack(layers) ** (1 / 1.45)
    gray = color.mean(axis=2, keepdims=True)
    return np.clip(gray + (color - gray) * 1.2, 0, 1)  # slightly stronger colours


def index_picture(values: np.ndarray, colors: list) -> np.ndarray:
    points = [point for point, _ in colors]
    parts = np.array([[int(color[i:i + 2], 16) for i in (1, 3, 5)] for _, color in colors]) / 255
    return np.dstack([np.interp(values, points, parts[:, i]) for i in range(3)])


def save_picture(color: np.ndarray, visible: np.ndarray, path: Path, sharpen: bool = True) -> None:
    """Write to a temporary name first, so the browser never gets half a picture."""
    rgba = np.dstack([np.nan_to_num(color) * 255, visible * 255]).astype("uint8")
    picture = Image.fromarray(rgba)
    if sharpen:
        picture = picture.filter(ImageFilter.UnsharpMask(radius=2.2, percent=90, threshold=2))
    unfinished = path.with_suffix(".tmp")
    picture.save(unfinished, "WEBP", quality=86, method=1)
    unfinished.replace(path)


def outline(mask: np.ndarray, size: int) -> np.ndarray:
    """Only the edge of every patch, so the image below stays visible."""
    inner = mask.copy()
    for _ in range(size):
        edge = np.pad(inner, 1)
        inner = inner & edge[:-2, 1:-1] & edge[2:, 1:-1] & edge[1:-1, :-2] & edge[1:-1, 2:]
    return mask & ~inner


def area_pictures(before_path, after_path, change_map_path) -> dict:
    """Save the pictures for the map and the area viewer. Returns their web addresses.

    The natural pictures and the changes are ready when this returns. Plants, water
    and built-up are made afterwards in the background, and the browser asks again
    until they exist. So the user sees the result sooner.
    """
    name = hashlib.sha1(str(change_map_path).encode()).hexdigest()[:16]
    folder = PICTURE_DIR / name
    folder.mkdir(parents=True, exist_ok=True)
    for old in sorted(PICTURE_DIR.iterdir(), key=lambda item: item.stat().st_mtime)[:-KEEP_RUNS]:
        shutil.rmtree(old, ignore_errors=True)

    with rasterio.open(change_map_path) as src:
        side = max(src.width, src.height)
    finer = min(FINEST, max(FINER, round(SMALL_PICTURE / side)))
    close = finer > FINER  # seen from so close, sharpening and strong contrast only add ugly edges
    grid = web_grid(change_map_path, finer=finer)
    address = lambda file: f"app/static/generated/{name}/{file}"
    result = {"id": name, "bounds": grid[3], "views": {}, "fill": {}, "line": {}}

    pair = []
    for path in (before_path, after_path):
        with rasterio.open(path) as src:
            names = list(src.descriptions)
        found = [band for band in ("B02", "B03", "B04", "B08", "B11") if band in names]
        data = to_web(path, [names.index(band) + 1 for band in found], grid, np.nan, smooth=True) if found else []
        pair.append(dict(zip(found, data)))
    before, after = pair
    if all(band in image for band in ("B02", "B03", "B04", "B08") for image in pair):
        visible = [np.isfinite(np.stack(list(image.values()))).all(axis=0) for image in pair]
        land = visible[1] & (difference(after["B03"], after["B08"]) < 0)
        use = land if land.sum() > 0.1 * visible[1].sum() else visible[1]
        limits = [tuple(np.percentile(after[band][use], [1, 99.8 if close else 98.5]) * [0.7, 1]) if use.any() else (0, 1)
                  for band in ("B04", "B03", "B02")]
        natural = [natural_picture(image, limits) for image in (match_colors(before, after), after)]
        formulas = {"plants": ("B08", "B04"), "water": ("B03", "B08"), "built": ("B11", "B08")}
        formulas = {view: bands for view, bands in formulas.items() if all(band in image for band in bands for image in pair)}

        def save_view(view, pictures):
            for when, color, mask in zip(("before", "after"), pictures, visible):
                save_picture(color, mask, folder / f"{view}_{when}.webp", not close)

        def save_indices():
            for view, (a, b) in formulas.items():
                save_view(view, (index_picture(difference(image[a], image[b]), INDEX_COLORS[view]) for image in pair))

        with ThreadPoolExecutor() as pool:  # saving is the slow part, so save both dates at once
            for when, color, mask in zip(("before", "after"), natural, visible):
                pool.submit(save_picture, color, mask, folder / f"natural_{when}.webp", not close)
        _later.submit(save_indices)
        for view in ("natural", *formulas):
            result["views"][view] = {when: address(f"{view}_{when}.webp") for when in ("before", "after")}

    codes = to_web(change_map_path, [1], grid, NODATA_CLASS)[0]
    for class_id in CLASS_COLORS:
        mask = codes == class_id
        for kind, shape in (("fill", mask), ("line", outline(mask, 1))):
            file = f"{kind}_{class_id}.webp"
            Image.fromarray(color_overlay(np.where(shape, class_id, 0), [class_id])).save(folder / file, lossless=True)
            result[kind][class_id] = address(file)
    return result
