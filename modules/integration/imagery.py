"""Connects the workspace to outside services: place search, image search, Earth Engine.

It never invents dates, cloud values or images. If a service is not available,
it raises ImageryError with a message for the user.
"""
import hashlib
import importlib
import json
import math
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
import rasterio
import requests
from pyproj import Geod
from rasterio.features import geometry_mask
from rasterio.warp import transform_geom

from config.settings import MAX_IMAGE_SIZE
from modules.data import time_series
from modules.integration import open_archive

MIN_SIDE_KM = 0.1
MIN_AREA_HA = 0.4      # a circle or triangle that is 0.1 km wide is still fine
FARMLAND_SIDE_KM = 2.0  # a smaller area also gets the farmland map around it, to see if it is part of a large field
# Earth Engine sends at most 32 MB at once: 5 bands x 4 bytes x 1.4 million pixels = 28 MB.
# Our own limit for the longest side is MAX_IMAGE_SIZE. A larger area gets larger pixels.
MAX_PIXELS = int(os.environ.get("TERRASCOPE_MAX_PIXELS", 1_400_000))  # a small server can set a lower number

# Place search uses the free OpenStreetMap service. Its rules: at most one request
# per second for the whole app, a real app name, no search while typing, and keep
# results. Policy: https://operations.osmfoundation.org/policies/nominatim/
PLACE_URL = "https://nominatim.openstreetmap.org/search"
APP_NAME = "TerraScope/1.0 (https://github.com/mukeshvarmaDroidDev/TerraScope)"
_place_lock = threading.Lock()
_last_place_request = 0.0
_download_locks = {}

# A public list of Sentinel-2 images. It needs no account.
SCENE_URL = "https://earth-search.aws.element84.com/v1/search"
ARCHIVE_FILES = (*open_archive.BAND_FILES.values(), "scl", "visual")

# Where the two images come from
OPEN_ARCHIVE, EARTH_ENGINE = "Open archive (no login)", "Google Earth Engine"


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
    size = f"{details['width_km']:.2f} x {details['height_km']:.2f} km"
    if min(details["width_km"], details["height_km"]) < MIN_SIDE_KM - 0.005:  # nobody can draw exactly 0.1 km
        return f"The area is too small ({size}). Each side needs at least {MIN_SIDE_KM} km."
    if details["area_ha"] < MIN_AREA_HA:  # for example a drawn line that never goes around anything
        return "The shape is too thin. Draw around the area you want to analyse."
    return None


def pixel_size(details: dict) -> int:
    """Metres per pixel: 10 for a normal area, more for a large one so the download fits."""
    width, height = details["width_km"] * 1000, details["height_km"] * 1000
    return max(10, math.ceil(math.sqrt(width * height / MAX_PIXELS)),
               math.ceil(max(width, height) / (MAX_IMAGE_SIZE - 50)))


# ---------------------------------------------------------------- available images
def search_scenes(bbox: tuple, start: date, end: date, max_cloud: int) -> list[dict]:
    """Real Sentinel-2 images that touch the area, oldest first."""
    answer = fetch_json("POST", SCENE_URL, json={
        "collections": ["sentinel-2-l2a"], "bbox": list(bbox), "limit": 250,
        "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z",
        "query": {"eo:cloud_cover": {"lte": max_cloud}}})
    scenes = []
    for item in answer.get("features", []):
        details = item["properties"]
        scenes.append({
            "id": item["id"], "date": details["datetime"][:10],
            "cloud": details.get("eo:cloud_cover"),
            "files": {name: asset["href"] for name, asset in item.get("assets", {}).items()
                      if name in ARCHIVE_FILES and "href" in asset},
            # Since 2022 ESA adds 1000 to every value. The archive usually removes it again and says so.
            "offset": -0.1 if (float(details.get("s2:processing_baseline") or 0) >= 4
                               and not details.get("earthsearch:boa_offset_applied")) else 0.0,
        })
    return sorted(scenes, key=lambda scene: (scene["date"], scene["id"]))


def search_scenes_for(bbox: tuple, periods: dict, max_cloud: int) -> dict:
    """search_scenes() for several periods at the same time."""
    with ThreadPoolExecutor() as pool:
        jobs = {name: pool.submit(search_scenes, bbox, *period, max_cloud) for name, period in periods.items()}
        return {name: job.result() for name, job in jobs.items()}


# ---------------------------------------------------------------- Earth Engine (Member 2)
def sign_in_server(module) -> None:
    """Sign in with a service account, for the public website.

    On a laptop nothing happens here: Member 2's code uses the login of
    `earthengine authenticate`. A website has no such login, so its private settings
    hold a key for a service account (a Google login made for programs).
    """
    key = os.environ.get("GEE_SERVICE_ACCOUNT")
    if not key:
        return
    try:
        account = json.loads(key)
        login = module.ee.ServiceAccountCredentials(account["client_email"], key_data=key)
        module.ee.Initialize(login, project=os.environ.get("GEE_PROJECT") or account["project_id"])
    except Exception as error:  # never show the key or parts of it
        raise ImageryError("The website could not sign in to Earth Engine. Check the service account "
                           f"settings ({type(error).__name__}).") from None
    module.initialize_ee = lambda project_id=None: None  # already signed in


def _check_downloader():
    """Member 2's module. Raises ImageryError if it cannot be used yet."""
    try:
        module = importlib.import_module("modules.data.gee_acquisition")
    except ModuleNotFoundError as error:
        if error.name == "modules.data.gee_acquisition":
            raise ImageryError("Live download is not connected yet. Member 2's module is pending.") from error
        raise ImageryError("Live download needs one more step on this computer: "
                           "pip install -r requirements-gee.txt") from error
    if not hasattr(module, "download_sentinel2_pair"):
        raise ImageryError("Live download is not connected yet. Member 2's function is missing.")
    return module


def _load_downloader():
    module = _check_downloader()
    sign_in_server(module)
    return module.download_sentinel2_pair


def best_service() -> str:
    """Earth Engine is faster and is used when this computer has a login for it."""
    signed_in = os.environ.get("GEE_PROJECT") or os.environ.get("GEE_SERVICE_ACCOUNT")
    return EARTH_ENGINE if signed_in and live_download_problem() is None else OPEN_ARCHIVE


def live_download_problem() -> str | None:
    """Why live download cannot run, or None if it is ready."""
    try:
        _check_downloader()
    except ImageryError as error:
        return str(error)
    return None


def utm_crs(bbox: tuple) -> str:
    """The metre-based map system for this place."""
    zone = min(60, math.floor((bbox[0] + bbox[2]) / 2 / 6 + 30) + 1)
    return f"EPSG:{(326 if (bbox[1] + bbox[3]) / 2 >= 0 else 327)}{zone:02d}"


def download_pair(geometry: dict, before: tuple[date, date], after: tuple[date, date], library: Path,
                  service: str = EARTH_ENGINE) -> dict:
    """Get both images and keep only the drawn shape.

    service   Earth Engine uses Member 2's function and needs a login. The open archive
              reads the same ESA images without a login.

    The same area and dates give the same folder name, so a second run uses the
    saved images and starts at once.
    """
    # Earth Engine leaves out the end date, so ask for one day more.
    periods = [(str(start), str(end + timedelta(days=1))) for start, end in (before, after)]
    name = hashlib.sha1(json.dumps([geometry, periods, service], sort_keys=True).encode()).hexdigest()[:16]
    folder = Path(library) / f"live_{name}"
    with _download_locks.setdefault(name, threading.Lock()):  # two visitors with the same area: download once
        return _get_pair(geometry, before, after, periods, folder, service)


def _get_pair(geometry, before, after, periods, folder, service) -> dict:
    area = area_details(geometry)
    bbox, scale = area["bbox"], pixel_size(area)
    ready = folder / "ready.json"  # written last, so an interrupted download is never used
    if ready.exists():
        details = json.loads(ready.read_text(encoding="utf-8"))
        return {"before_path": folder / details["files"][0], "after_path": folder / details["files"][1],
                "details": details["details"], "saved": True}

    download = _load_downloader() if service == EARTH_ENGINE else None
    folder.mkdir(parents=True, exist_ok=True)
    try:
        if download:
            details = download(bbox, *periods, output_dir=folder, crs=utm_crs(bbox), scale=scale,
                               project_id=os.environ.get("GEE_PROJECT") or os.environ.get("EE_PROJECT"))
        else:
            scenes = search_scenes_for(bbox, {"before": before, "after": after}, 70)
            details = open_archive.download_pair(bbox, scenes["before"], scenes["after"], folder, utm_crs(bbox), scale)
        paths = Path(details["before_file"]), Path(details["after_file"])
        for path in paths:
            keep_inside(path, geometry)
    except Exception as error:
        advice = " Try a smaller area or shorter periods." if scale > 10 else ""
        raise ImageryError(f"The download from {service} failed: {error}{advice}") from error
    details = {key: value for key, value in details.items() if not key.endswith("_file")}
    ready.write_text(json.dumps({"files": [path.name for path in paths], "details": details}), encoding="utf-8")
    return {"before_path": paths[0], "after_path": paths[1], "details": details, "saved": False}


def archive_history(geometry: dict, on_progress) -> list[dict]:
    """The monthly history from the open archive. No login is needed."""
    area = area_details(geometry)
    months = time_series.months_between(2019, date.today().year)
    found = {f"{month:%Y-%m}": [] for month in months}
    quarters = [month for month in months if month.month in (1, 4, 7, 10)]
    ends = [*quarters[1:], time_series.next_month(months[-1])]
    with ThreadPoolExecutor(6) as pool:
        for scenes in pool.map(lambda pair: search_scenes(area["bbox"], pair[0], pair[1] - timedelta(days=1), 80),
                               zip(quarters, ends)):
            for scene in scenes:
                found[scene["date"][:7]].append(scene)
    return open_archive.monthly_series(geometry, area["bbox"], utm_crs(area["bbox"]), area["area_ha"] * 10_000,
                                       found, on_progress)


def engine_history(geometry: dict, on_progress) -> list[dict]:
    """The monthly history from Earth Engine. It also knows the rain."""
    sign_in_server(_check_downloader())
    return time_series.get_monthly_series(
        geometry, 2019, project_id=os.environ.get("GEE_PROJECT") or os.environ.get("EE_PROJECT"), on_progress=on_progress)


def get_history(geometry: dict, library: Path, on_progress=lambda done, total: None) -> dict:
    """The monthly areas since 2019 for any place. Returns {"rows", "source", "saved"}.

    Earth Engine is used when this computer has a login for it, and the open archive
    otherwise. The numbers are saved. The file name contains the last complete month,
    so a new month gives a new calculation and everything else opens at once.
    """
    last = time_series.months_between(2019, date.today().year)[-1]
    sources = {EARTH_ENGINE: engine_history, OPEN_ARCHIVE: archive_history}
    if best_service() == OPEN_ARCHIVE:
        del sources[EARTH_ENGINE]
    problems = []
    for source, measure in sources.items():
        name = hashlib.sha1(json.dumps([geometry, str(last), source], sort_keys=True).encode()).hexdigest()[:16]
        path = Path(library) / f"history_{name}.csv"
        with _download_locks.setdefault(f"history {name}", threading.Lock()):
            if path.exists():
                return {"rows": time_series.without_lost_water(time_series.load_series(path)), "source": source, "saved": True}
            try:
                rows = measure(geometry, on_progress)
            except Exception as error:  # say why, after the other source was tried too
                problems.append(f"{source}: {error}")
                continue
            if all(row["vegetation_ha"] is None for row in rows):
                problems.append(f"{source}: no clear month was found")
                continue
            time_series.save_series(rows, path)
        return {"rows": time_series.without_lost_water(rows), "source": source, "saved": False}
    raise ImageryError("The monthly history could not be calculated. " + " ".join(problems))


def latest_periods(today: date) -> tuple[tuple[date, date], tuple[date, date]]:
    """The last 60 days, and the same days in 2019. So the first result is always up to date.

    From July to October the last 60 days are mostly cloudy in India. Then we use April and May.
    """
    start, end = today - timedelta(days=59), today
    if today.month in (7, 8, 9, 10):
        start, end = date(today.year, 4, 1), date(today.year, 5, 31)
    if start.year < end.year:  # around New Year: 2019 would need days of 2018, so move one year on
        return (start.replace(year=2019), end.replace(year=2020, day=min(end.day, 28))), (start, end)
    move = lambda day: day.replace(year=2019, day=min(day.day, 28) if day.month == 2 else day.day)
    return (move(start), move(end)), (start, end)


def newest_image(bbox: tuple) -> dict | None:
    """The latest satellite image of this place: {"date", "cloud", ...}, or None."""
    today = date.today()
    try:
        found = search_scenes(bbox, today - timedelta(days=30), today, 100)
    except ImageryError:
        return None
    return found[-1] if found else None


def square_around(bounds: list, side_km: float) -> dict:
    """A square around the middle of a found place, as GeoJSON."""
    lat, lon = ((bounds[0][i] + bounds[1][i]) / 2 for i in (0, 1))
    up = side_km / 2 / 110.574
    across = side_km / 2 / (111.320 * math.cos(math.radians(lat)))
    west, south, east, north = (round(value, 6) for value in (lon - across, lat - up, lon + across, lat + up))
    return {"type": "Polygon", "coordinates": [[[west, south], [east, south], [east, north], [west, north], [west, south]]]}


def get_farmland(geometry: dict, folder: Path) -> Path | None:
    """The farmland map of the area, or None if it cannot be read. It is optional."""
    path = Path(folder) / "cropland.tif"
    if path.exists():
        return path
    try:
        details = area_details(geometry)
        west, south, east, north = details["bbox"]
        x = (east - west) * max(0.0, FARMLAND_SIDE_KM / details["width_km"] - 1) / 2
        y = (north - south) * max(0.0, FARMLAND_SIDE_KM / details["height_km"] - 1) / 2
        return open_archive.farmland((west - x, south - y, east + x, north + y), path)
    except Exception:  # without it the app still works: farmland change is "not analysed"
        path.unlink(missing_ok=True)
        return None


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
