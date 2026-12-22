"""Connects the workspace to outside services: place search, image search, Earth Engine.

It never invents dates, cloud values or images. If a service is not available,
it raises ImageryError with a message for the user.
"""
import importlib
import math
import os
import re
import threading
import time
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
import rasterio
import requests
from pyproj import Geod
from rasterio.features import geometry_mask
from rasterio.warp import transform_geom

# Earth Engine sends at most 32 MB per direct download. Five decimal bands of
# Earth Engine sends at most 32 MB at once. 9 x 9 km with 5 bands of 64-bit numbers fits.
MAX_SIDE_KM = 9
MIN_SIDE_KM = 0.5

# Place search uses the free OpenStreetMap service. Its rules: at most one request
# per second for the whole app, a real app name, no search while typing, and keep
# results. Policy: https://operations.osmfoundation.org/policies/nominatim/
PLACE_URL = "https://nominatim.openstreetmap.org/search"
APP_NAME = "TerraScope/1.0 (https://github.com/mukeshvarmaDroidDev/TerraScope)"
_place_lock = threading.Lock()
_last_place_request = 0.0

# A public list of Sentinel-2 images. It needs no account.
SCENE_URL = "https://earth-search.aws.element84.com/v1/search"


class ImageryError(Exception):
    """A service or download failed. The message is safe to show to the user."""


def fetch_json(method: str, url: str, **options):
    try:
        response = requests.request(method, url, timeout=20, headers={"User-Agent": APP_NAME}, **options)
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError) as error:
        raise ImageryError("The online service did not answer. Check the internet connection and "
                           "try again.") from error


# ---------------------------------------------------------------- places
@lru_cache(maxsize=200)
def search_places(query: str) -> tuple[dict, ...]:
    """Find places by name, or read coordinates such as '17.70, 83.25' (latitude first)."""
    global _last_place_request
    match = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)\s*", query)
    if match:
        lat, lon = float(match[1]), float(match[2])
        if abs(lat) > 85 or abs(lon) > 180:
            raise ImageryError("Write coordinates as latitude, longitude. For example: 17.70, 83.25")
        return ({"name": f"{lat:.4f}, {lon:.4f}",
                 "bounds": [[lat - 0.05, lon - 0.05], [lat + 0.05, lon + 0.05]]},)
    with _place_lock:
        time.sleep(max(0.0, 1.1 - (time.monotonic() - _last_place_request)))
        try:
            found = fetch_json("GET", PLACE_URL, params={"q": query, "format": "jsonv2", "limit": 5})
        finally:
            _last_place_request = time.monotonic()
    places = []
    for item in found:
        south, north, west, east = (float(value) for value in item["boundingbox"])
        places.append({"name": item["display_name"], "bounds": [[south, west], [north, east]]})
    return tuple(places)


# ---------------------------------------------------------------- the selected area
def area_details(geometry: dict) -> dict:
    """Size and position of the drawn shape, measured on the round Earth."""
    ring = geometry["coordinates"][0]
    lons, lats = [point[0] for point in ring], [point[1] for point in ring]
    earth = Geod(ellps="WGS84")
    west, south, east, north = min(lons), min(lats), max(lons), max(lats)
    middle = (south + north) / 2
    return {
        "bbox": (west, south, east, north),
        "area_ha": abs(earth.polygon_area_perimeter(lons, lats)[0]) / 10_000,
        "width_km": earth.inv(west, middle, east, middle)[2] / 1000,
        "height_km": earth.inv(west, south, west, north)[2] / 1000,
    }


def area_problem(details: dict) -> str | None:
    """Why this area cannot be downloaded, or None if it is fine."""
    size = f"{details['width_km']:.1f} x {details['height_km']:.1f} km"
    if max(details["width_km"], details["height_km"]) > MAX_SIDE_KM:
        return f"The area is too large ({size}). The limit is {MAX_SIDE_KM} x {MAX_SIDE_KM} km."
    if min(details["width_km"], details["height_km"]) < MIN_SIDE_KM:
        return f"The area is too small ({size}). Each side needs at least {MIN_SIDE_KM} km."
    return None


# ---------------------------------------------------------------- available images
def search_scenes(bbox: tuple, start: date, end: date, max_cloud: int) -> list[dict]:
    """Real Sentinel-2 images that touch the area, oldest first."""
    answer = fetch_json("POST", SCENE_URL, json={
        "collections": ["sentinel-2-l2a"], "bbox": list(bbox), "limit": 100,
        "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z",
        "query": {"eo:cloud_cover": {"lte": max_cloud}}})
    scenes = []
    for item in answer.get("features", []):
        details = item["properties"]
        scenes.append({
            "id": item["id"], "date": details["datetime"][:10],
            "cloud": details.get("eo:cloud_cover"),
            "thumbnail": item.get("assets", {}).get("thumbnail", {}).get("href"),
        })
    return sorted(scenes, key=lambda scene: (scene["date"], scene["id"]))


# ---------------------------------------------------------------- Earth Engine (Member 2)
def _load_downloader():
    """Member 2's download function. Raises ImageryError if it cannot be used yet."""
    try:
        module = importlib.import_module("modules.data.gee_acquisition")
    except ModuleNotFoundError as error:
        if error.name == "modules.data.gee_acquisition":
            raise ImageryError("Live download is not connected yet. Member 2's module is pending.") from error
        raise ImageryError("Live download needs one more step on this computer: "
                           "pip install -r requirements-gee.txt") from error
    if not hasattr(module, "download_sentinel2_pair"):
        raise ImageryError("Live download is not connected yet. Member 2's function is missing.")
    return module.download_sentinel2_pair


def live_download_problem() -> str | None:
    """Why live download cannot run, or None if it is ready."""
    try:
        _load_downloader()
    except ImageryError as error:
        return str(error)
    return None


def utm_crs(bbox: tuple) -> str:
    """The metre-based map system for this place."""
    zone = min(60, math.floor((bbox[0] + bbox[2]) / 2 / 6 + 30) + 1)
    return f"EPSG:{(326 if (bbox[1] + bbox[3]) / 2 >= 0 else 327)}{zone:02d}"


def download_pair(geometry: dict, before: tuple[date, date], after: tuple[date, date], folder: Path) -> dict:
    """Download both images with Member 2's function and keep only the drawn shape."""
    download = _load_downloader()
    bbox = area_details(geometry)["bbox"]
    # Earth Engine leaves out the end date, so ask for one day more.
    periods = [(str(start), str(end + timedelta(days=1))) for start, end in (before, after)]
    try:
        details = download(bbox, *periods, output_dir=folder, crs=utm_crs(bbox),
                           project_id=os.environ.get("GEE_PROJECT") or os.environ.get("EE_PROJECT"))
        paths = Path(details["before_file"]), Path(details["after_file"])
        for path in paths:
            keep_inside(path, geometry)
    except Exception as error:
        raise ImageryError(f"The Earth Engine download failed: {error}") from error
    return {"before_path": paths[0], "after_path": paths[1], "details": details}


def keep_inside(path: Path, geometry: dict) -> None:
    """Mark every pixel outside the drawn shape as no data, so it is never counted."""
    with rasterio.open(path) as src:
        profile, image, names = src.profile, src.read(), src.descriptions
        shape = transform_geom("EPSG:4326", src.crs, geometry)
        outside = geometry_mask([shape], out_shape=src.shape, transform=src.transform)
    if np.issubdtype(image.dtype, np.floating):
        nodata = np.nan
        if profile.get("nodata") is not None:
            image[image == profile["nodata"]] = np.nan
    else:
        nodata = profile["nodata"] if profile.get("nodata") is not None else 0
    image[:, (image == 0).all(axis=0)] = nodata  # Earth Engine can write hidden pixels as zeros
    image[:, outside] = nodata
    profile.update(nodata=nodata)
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(image)
        dst.descriptions = names
