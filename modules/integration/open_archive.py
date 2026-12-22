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
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds

from config.settings import BANDS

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


def read_part(address: str, grid: dict, smooth: bool = False, bands=1) -> np.ndarray:
    with fast_reading(), rasterio.open(address) as src:
        how = Resampling.bilinear if smooth else Resampling.nearest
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


def preview(scene: dict, bbox: tuple, size: int = 220) -> dict:
    """A picture of exactly the selected area on one date, and how much of it is free of cloud."""
    left, bottom, right, top = transform_bounds("EPSG:4326", "EPSG:3857", *bbox)
    step = max(right - left, top - bottom) / size
    grid = {"crs": "EPSG:3857", "transform": from_origin(left, top, step, step),
            "width": max(1, round((right - left) / step)), "height": max(1, round((top - bottom) / step))}
    picture = read_part(scene["files"]["visual"], grid, True, [1, 2, 3])
    clouds = read_part(scene["files"]["scl"], grid)
    return {"picture": np.moveaxis(picture, 0, -1), "clear": float(100 * (1 - np.isin(clouds, HIDDEN).mean()))}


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
