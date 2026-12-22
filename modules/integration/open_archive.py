"""Reads satellite data from open archives on the internet. No account or key is needed.

   Sentinel-2 images   the public "sentinel-cogs" archive (the same ESA images as Earth Engine)
   Farmland map        ESA WorldCover 2021

The files are huge, but they are "cloud optimised": we can read only the small part
that covers the selected area. That keeps every download fast.
"""
import math
import os
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import certifi
import numpy as np
import rasterio
from PIL import Image, ImageFilter
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds, transform_geom

from config.settings import BANDS
from modules.data import time_series

BAND_FILES = dict(zip(BANDS, ("blue", "green", "red", "nir", "swir16")))  # names used by the archive
HIDDEN = [0, 1, 3, 8, 9, 10]  # no data, broken, cloud shadow, cloud, cloud, thin cloud (as Member 2 uses)
MAX_SCENES = 3                # the clearest images of a period; each one is a download of about 10 to 30 MB
READERS = 24                  # files read at the same time
WORLDCOVER = ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
              "ESA_WorldCover_10m_2021_v200_{tile}_Map.tif")


def fast_reading() -> rasterio.Env:
    """Settings for reading parts of files over the internet."""
    os.environ.setdefault("CURL_CA_BUNDLE", certifi.where())
    return rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="2", GDAL_HTTP_RETRY_DELAY="1",
                        GDAL_HTTP_TIMEOUT="60", GDAL_HTTP_CONNECTTIMEOUT="10", VSI_CACHE=True, GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES")


def make_grid(bbox: tuple, crs: str, scale: int) -> dict:
    """The pixels we want. Edges sit on whole multiples of the pixel size, like the original images."""
    left, bottom, right, top = transform_bounds("EPSG:4326", crs, *bbox)
    left, top = math.floor(left / scale) * scale, math.ceil(top / scale) * scale
    return {"crs": crs, "transform": from_origin(left, top, scale, scale),
            "width": max(1, math.ceil((right - left) / scale)), "height": max(1, math.ceil((top - bottom) / scale))}


def read_part(address: str, grid: dict, smooth: bool = False, bands=1, picture: bool = False) -> np.ndarray:
    """Read one part of a file. picture is only for looking: smoother, and never used to measure."""
    with fast_reading(), rasterio.open(address) as src:
        how = Resampling.cubic if picture else Resampling.bilinear if smooth else Resampling.nearest
        with WarpedVRT(src, resampling=how, src_nodata=0, nodata=0, **grid) as part:
            return part.read(bands)


def read_scene(scene: dict, grid: dict, pool: ThreadPoolExecutor) -> dict:
    """Start reading one image: five bands and the cloud map. Returns the running jobs."""
    files = scene["files"]
    jobs = {band: pool.submit(read_part, files[name], grid, band == "B11") for band, name in BAND_FILES.items()}
    jobs["cloud map"] = pool.submit(read_part, files["scl"], grid)
    return jobs


def choose_scenes(scenes: list[dict]) -> list[dict]:
    complete = [scene for scene in scenes if all(name in scene["files"] for name in (*BAND_FILES.values(), "scl"))]
    return sorted(complete, key=lambda scene: scene["cloud"] if scene["cloud"] is not None else 101)[:MAX_SCENES]


def make_image(scenes: list[dict], grid: dict, path: Path, pool: ThreadPoolExecutor) -> list[dict]:
    """One clear image from several: the middle value (median) of every pixel, without clouds."""
    chosen = choose_scenes(scenes)
    running = [(scene, read_scene(scene, grid, pool)) for scene in chosen]
    layers, used = [], []
    for scene, jobs in running:
        try:
            parts = {name: job.result() for name, job in jobs.items()}
        except rasterio.errors.RasterioError:
            continue  # one unreadable image must not stop the others
        values = np.stack([parts[band] for band in BANDS]).astype("float32")
        hidden = np.isin(parts["cloud map"], HIDDEN) | (values == 0).any(axis=0)
        values = np.clip(values / 10_000 + scene["offset"], 0.0001, None)
        values[:, hidden] = np.nan
        if not hidden.all():
            layers.append(values)
            used.append(scene)
    if not layers:
        raise ValueError("No clear Sentinel-2 image was found for one of the periods. Choose a longer period.")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # pixels that are cloudy in every image stay empty
        image = np.nanmedian(np.stack(layers), axis=0).astype("float32")
    with rasterio.open(path, "w", driver="GTiff", count=len(BANDS), dtype="float32", nodata=np.nan,
                       compress="deflate", **grid) as dst:
        dst.write(image)
        dst.descriptions = BANDS
    return used


def download_pair(bbox: tuple, before_scenes: list, after_scenes: list, folder: Path, crs: str, scale: int) -> dict:
    """Make both images at the same time. The result looks like the one of Member 2's function."""
    grid, folder = make_grid(bbox, crs, scale), Path(folder)
    paths = folder / "before_raw.tif", folder / "after_raw.tif"
    with ThreadPoolExecutor(READERS) as pool, ThreadPoolExecutor(2) as makers:
        jobs = [makers.submit(make_image, scenes, grid, path, pool)
                for scenes, path in zip((before_scenes, after_scenes), paths)]
        used = [job.result() for job in jobs]
    describe = lambda scenes: [f"{scene['date']} (cloud {scene['cloud']:.0f}%)" for scene in sorted(scenes, key=lambda s: s["date"])]
    return {"before_file": str(paths[0]), "after_file": str(paths[1]), "dataset": "Sentinel-2 L2A, public archive sentinel-cogs",
            "method": "Median of the clearest images, clouds removed", "before_images": describe(used[0]),
            "after_images": describe(used[1]), "resolution_meters": scale, "crs": crs}


# ---------------------------------------------------------------- monthly history
MONTH_BANDS = ("green", "red", "nir", "scl")  # enough to tell plants, water and the rest apart
DAYS_PER_MONTH = 3    # the clearest days of each month
MONTH_PIXEL = 20      # metres; the archive holds a small copy of each image in this size, so reading is fast


def clearest_days(scenes: list[dict]) -> list[list[dict]]:
    """Group the images of one month by day. One day can have several files side by side."""
    days = {}
    for scene in scenes:
        if all(name in scene["files"] for name in MONTH_BANDS):
            days.setdefault(scene["date"], []).append(scene)
    cloud = lambda day: sum(100 if scene["cloud"] is None else scene["cloud"] for scene in day) / len(day)
    return sorted(days.values(), key=cloud)[:DAYS_PER_MONTH]


def measure_month(month: str, scenes: list[dict], grid: dict, inside: np.ndarray, pool: ThreadPoolExecutor) -> dict:
    """One row of the history, with the same rules as the Earth Engine version (time_series.py)."""
    layers = []
    jobs = [[(scene, {name: pool.submit(read_part, scene["files"][name], grid) for name in MONTH_BANDS})
             for scene in day] for day in clearest_days(scenes)]
    for day in jobs:
        layer = np.full((3, *inside.shape), np.nan, "float32")
        for scene, parts in day:
            try:
                *bands, clouds = (parts[name].result() for name in MONTH_BANDS)
            except rasterio.errors.RasterioError:
                continue  # one unreadable image must not stop the others
            values = np.stack(bands).astype("float32")
            hidden = np.isin(clouds, HIDDEN) | (values == 0).any(axis=0)
            values = np.clip(values / 10_000 + scene["offset"], 0.0001, None)
            values[:, hidden] = np.nan
            layer = np.where(np.isfinite(layer), layer, values)
        layers.append(layer)
    pixel = grid["transform"].a ** 2
    total = float(inside.sum()) * pixel
    if not layers:
        return time_series.make_row(month, total, 0, 0, 0, None)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # pixels that are cloudy on every day stay empty
        green, red, nir = np.nanmedian(np.stack(layers), axis=0)
    clear = np.isfinite(green) & inside
    water = clear & ((green - nir) / (green + nir) >= time_series.WATER_NDWI)
    plants = clear & ~water & ((nir - red) / (nir + red) >= time_series.VEGETATION_NDVI)
    return time_series.make_row(month, total, *(float(part.sum()) * pixel for part in (clear, plants, water)), None)


def monthly_series(geometry: dict, bbox: tuple, crs: str, size_m2: float, months: dict, on_progress) -> list[dict]:
    """Measure every month. months is {"2019-01": [images]}. Rain is not in this archive, so it is None."""
    scale = max(MONTH_PIXEL, math.ceil(math.sqrt(size_m2 / 100_000)))
    grid = make_grid(bbox, crs, scale)
    shape = transform_geom("EPSG:4326", crs, geometry)
    inside = ~geometry_mask([shape], (grid["height"], grid["width"]), grid["transform"])
    if not inside.any():  # a very thin shape: no pixel centre is inside
        inside[:] = True
    rows = []
    with ThreadPoolExecutor(READERS) as pool, ThreadPoolExecutor(8) as makers:
        jobs = [makers.submit(measure_month, month, scenes, grid, inside, pool) for month, scenes in months.items()]
        for number, job in enumerate(jobs, 1):
            row = job.result()
            for name in time_series.AREAS:  # use the exact size of the shape, not the counted pixels
                if row[name] is not None:
                    row[name] = round(row[name] * size_m2 / (float(inside.sum()) * scale ** 2), 2)
            rows.append(row)
            on_progress(number, len(jobs))
    return rows


def preview(scene: dict, bbox: tuple, size: int = 1000) -> dict:
    """A picture of exactly the selected area on one date, and how much of it is free of cloud."""
    left, bottom, right, top = transform_bounds("EPSG:4326", "EPSG:3857", *bbox)
    step = max(right - left, top - bottom) / size
    grid = {"crs": "EPSG:3857", "transform": from_origin(left, top, step, step),
            "width": max(1, round((right - left) / step)), "height": max(1, round((top - bottom) / step))}
    picture = Image.fromarray(np.moveaxis(read_part(scene["files"]["visual"], grid, bands=[1, 2, 3], picture=True), 0, -1))
    clouds = read_part(scene["files"]["scl"], grid)
    return {"picture": np.asarray(picture.filter(ImageFilter.UnsharpMask(radius=2, percent=70, threshold=2))),
            "clear": float(100 * (1 - np.isin(clouds, HIDDEN).mean()))}


def previews(scenes: list[dict], bbox: tuple) -> list[dict]:
    """The scenes that could be read, each with its picture."""
    def attempt(scene):
        try:
            return {**scene, **preview(scene, bbox)}
        except (rasterio.errors.RasterioError, KeyError):
            return None
    with ThreadPoolExecutor(12) as pool:
        return [scene for scene in pool.map(attempt, scenes) if scene and scene["picture"].any()]


def farmland(bbox: tuple, path: Path) -> Path:
    """Save the ESA WorldCover map of the area. Value 40 means cropland (contract, section 4)."""
    west, south, east, north = bbox
    lats = range(math.floor(south / 3) * 3, math.floor(north / 3) * 3 + 1, 3)
    lons = range(math.floor(west / 3) * 3, math.floor(east / 3) * 3 + 1, 3)
    step = max(1 / 12_000, (east - west) / 3000, (north - south) / 3000)  # about 10 m, coarser for large areas
    grid = {"crs": "EPSG:4326", "transform": from_origin(west, north, step, step),
            "width": math.ceil((east - west) / step), "height": math.ceil((north - south) / step)}
    tiles = [f"{'N' if lat >= 0 else 'S'}{abs(lat):02d}{'E' if lon >= 0 else 'W'}{abs(lon):03d}" for lat in lats for lon in lons]
    result, found = np.zeros((grid["height"], grid["width"]), "uint8"), 0
    with ThreadPoolExecutor(8) as pool:
        for job in [pool.submit(read_part, WORLDCOVER.format(tile=tile), grid) for tile in tiles[:40]]:
            try:
                part = job.result()
            except rasterio.errors.RasterioError:
                continue  # there is no file for squares that are only sea
            result, found = np.maximum(result, part), found + 1
    if not found:
        raise ValueError("The farmland map could not be read.")
    with rasterio.open(path, "w", driver="GTiff", count=1, dtype="uint8", nodata=0, compress="deflate", **grid) as dst:
        dst.write(result, 1)
    return path
