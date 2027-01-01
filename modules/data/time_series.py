"""Measures plants, water and built-up or bare land for every month, with Google Earth Engine.

The calculation runs on Google's computers. We receive only the numbers, not the
images, so 90 months need less internet than one satellite image.
"""
import csv
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

COLUMNS = ["month", "vegetation_ha", "water_ha", "built_bare_ha", "clear_percent", "rain_mm"]
AREAS = COLUMNS[1:4]
WATER_NDWI = 0.0         # the same limits as in modules/detection/change_detection.py
VEGETATION_NDVI = 0.35
MIN_CLEAR_PERCENT = 60   # with more cloud than this, the month stays empty
LAKE_SHARE = 0.05        # a sea or lake covers at least this share of the area
LOST_WATER = 0.25        # less than this part of the usual water, for one month only, is an error
MAX_PIXELS = 200_000     # larger areas are measured with larger pixels
RAIN_DATASET = "UCSB-CHG/CHIRPS/DAILY"


def months_between(start_year: int, end_year: int, today: date | None = None) -> list[date]:
    """The first day of every complete month."""
    today = today or date.today()
    return [date(year, month, 1) for year in range(start_year, end_year + 1) for month in range(1, 13)
            if date(year, month, 1) < today.replace(day=1)]


def next_month(day: date) -> date:
    return date(day.year + day.month // 12, day.month % 12 + 1, 1)


def without_lost_water(rows: list[dict]) -> list[dict]:
    """Empty the months where a sea or lake is gone for one month only. Haze or glare hid it, so no number is right.

    A flood is real, so months with more water stay.
    """
    measured = [index for index, row in enumerate(rows) if all(row[name] is not None for name in AREAS)]
    result = [dict(row) for row in rows]
    for before, index, after in zip(measured, measured[1:], measured[2:]):
        usual = min(rows[before]["water_ha"], rows[after]["water_ha"])
        total = sum(rows[index][name] for name in AREAS)
        if usual >= LAKE_SHARE * total and rows[index]["water_ha"] < LOST_WATER * usual:
            result[index].update(dict.fromkeys(AREAS))
    return result


def make_row(month: str, total: float, clear: float, vegetation: float, water: float,
             rain: float | None) -> dict:
    """Turn square metres into one row of the series.

    Clouds hide a part of the area. We assume the hidden part looks like the visible
    part, so: hectares = share of the visible pixels x whole area. Without this, every
    cloudy month would look like a loss.
    """
    percent = 100 * clear / total if total else 0.0
    row = {"month": month, **dict.fromkeys(AREAS), "clear_percent": round(percent, 1),
           "rain_mm": None if rain is None else round(rain, 1)}
    if percent >= MIN_CLEAR_PERCENT:
        whole = total / 10_000
        row["vegetation_ha"] = round(vegetation / clear * whole, 2)
        row["water_ha"] = round(water / clear * whole, 2)
        row["built_bare_ha"] = round(max(0.0, 1 - (vegetation + water) / clear) * whole, 2)
    return row


def measure_year(region, months: list[date], scale: int) -> list[dict]:
    """Ask Earth Engine for all months of one year in a single request."""
    from modules.data import gee_acquisition  # needs requirements-gee.txt, so only here
    ee = gee_acquisition.ee
    bands = gee_acquisition.TARGET_BANDS
    empty = ee.Image.constant([0] * len(bands)).rename(bands).toFloat().updateMask(0)
    answers = []
    for month in months:
        start, end = str(month), str(next_month(month))
        images = (ee.ImageCollection(gee_acquisition.DATASET_ID).filterBounds(region).filterDate(start, end)
                  .map(gee_acquisition._mask_s2_scl))
        image = images.merge(ee.ImageCollection([empty])).median()  # "empty" keeps months without any image valid
        water = image.normalizedDifference(["B03", "B08"]).gte(WATER_NDWI)
        plants = image.normalizedDifference(["B08", "B04"]).gte(VEGETATION_NDVI).And(water.Not())
        square_metres = ee.Image.pixelArea()
        sizes = (square_metres.rename("total")
                 .addBands(square_metres.updateMask(water.mask()).rename("clear"))
                 .addBands(square_metres.updateMask(plants).rename("vegetation"))
                 .addBands(square_metres.updateMask(water).rename("water"))
                 .reduceRegion(ee.Reducer.sum(), region, scale, maxPixels=1e9, tileScale=4))
        rain_days = ee.ImageCollection(RAIN_DATASET).filterDate(start, end).select("precipitation")
        rain = ee.Algorithms.If(
            rain_days.size().gte((next_month(month) - month).days),  # only complete months
            rain_days.sum().reduceRegion(ee.Reducer.mean(), region.centroid(1).buffer(3000), 5000).get("precipitation"), None)
        answers.append(ee.Dictionary({"sizes": sizes, "rain": rain}))
    rows = []
    for month, answer in zip(months, ee.List(answers).getInfo()):
        sizes = {name: answer["sizes"].get(name) or 0.0 for name in ("total", "clear", "vegetation", "water")}
        rows.append(make_row(f"{month:%Y-%m}", **sizes, rain=answer.get("rain")))
    return rows


def get_monthly_series(geometry: dict, start_year: int = 2019, end_year: int | None = None,
                       project_id: str | None = None, on_progress=lambda done, total: None) -> list[dict]:
    """One row per month, oldest first. An unknown value is None. It is never guessed.

    geometry is a GeoJSON polygon in EPSG:4326. Earth Engine needs a login.
    """
    from modules.data import gee_acquisition
    gee_acquisition.initialize_ee(project_id)
    region = gee_acquisition.ee.Geometry(geometry, None, False)
    size = float(region.area(1).getInfo())
    scale = max(10, math.ceil(math.sqrt(size / MAX_PIXELS)))
    months = months_between(start_year, end_year or date.today().year)
    if not months:
        raise ValueError("There is no complete month in this period.")
    years = [[month for month in months if month.year == year] for year in sorted({month.year for month in months})]
    rows = []
    with ThreadPoolExecutor(4) as pool:  # four years at the same time
        for number, part in enumerate(pool.map(lambda year: measure_year(region, year, scale), years), 1):
            rows += part
            on_progress(number, len(years))
    return rows


# ---------------------------------------------------------------- saving
def save_series(rows: list[dict], path: Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, COLUMNS)
        writer.writeheader()
        writer.writerows([{key: "" if row[key] is None else row[key] for key in COLUMNS} for row in rows])


def load_series(path: Path) -> list[dict]:
    """Read a saved series. An empty cell becomes None."""
    with open(path, newline="", encoding="utf-8") as file:
        return [{key: value if key == "month" else float(value) if value else None for key, value in row.items()}
                for row in csv.DictReader(file)]
