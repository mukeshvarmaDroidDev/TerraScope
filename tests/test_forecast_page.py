"""Tests for the Forecast page and the saved monthly history. No internet is used."""
from datetime import date

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from rasterio.warp import transform_bounds, transform_geom
from streamlit.testing.v1 import AppTest

from config.settings import PROJECT_ROOT
from modules.data import time_series
from modules.integration import datasets, imagery, open_archive
from modules.visualization import theme
from tests.test_prediction import make_series

SQUARE = {"type": "Polygon", "coordinates": [[[83.35, 17.78], [83.38, 17.78], [83.38, 17.80], [83.35, 17.80], [83.35, 17.78]]]}


@pytest.fixture(autouse=True)
def earth_engine_without_internet(monkeypatch):
    monkeypatch.setattr(imagery, "best_service", lambda: imagery.EARTH_ENGINE)
    monkeypatch.setattr(imagery, "newest_image", lambda bbox: {"date": "2026-12-20", "cloud": 3.0})


def open_forecast(area=None):
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=60).run()
    if area:
        app.session_state["aoi"] = area
    app.switch_page(theme.FORECAST).run()
    assert not app.exception
    return app


@pytest.fixture
def sample(tmp_path, monkeypatch):
    path = tmp_path / "sample.csv"
    monkeypatch.setitem(datasets.SAMPLE_HISTORY, "path", path)
    return lambda rows: time_series.save_series(rows, path)


def test_page_shows_numbers_and_the_disclaimer_for_every_kind(sample):
    sample(make_series(noise=2, cloudy=(7, 8)))
    app = open_forecast()
    assert any("Not a certain prediction" in item.value for item in app.warning)
    assert [metric.label for metric in app.metric][1:2] == ["Trend per year"] and len(app.metric) == 4
    assert any("16 of 96" in item.value for item in app.caption)  # the empty months are counted
    for tab in ("Year by year", "Rain", "How good is it?", "Data"):
        app.session_state["forecast_tabs"] = tab
        assert not app.run().exception
    app.session_state["forecast_kind"] = "water_ha"
    assert not app.run().exception


def test_page_explains_when_there_is_too_little_data(sample):
    sample(make_series(years=2))
    app = open_forecast()
    assert any("at least 36" in item.value for item in app.info)
    assert not any("Not a certain" in item.value for item in app.warning)


def test_page_without_any_area_asks_for_one(sample):
    assert any("Search for a place" in item.value for item in open_forecast().info)


def test_own_area_is_measured_once_and_saved(sample, monkeypatch, tmp_path):
    calls = []

    def measure(geometry, start, project_id=None, on_progress=None):
        calls.append(geometry)
        on_progress(1, 1)
        return make_series()
    monkeypatch.setattr(time_series, "get_monthly_series", measure)
    monkeypatch.setattr(imagery, "_check_downloader", lambda: None)
    app = open_forecast(SQUARE)
    next(button for button in app.button if button.label.startswith("Measure every month")).click().run()
    assert not app.exception and len(app.metric) == 4
    first, second = (imagery.get_history(SQUARE, tmp_path) for _ in range(2))
    assert not first["saved"] and second["saved"] and len(first["rows"]) == len(second["rows"]) == 96
    assert len(calls) == 2  # once for the page (another folder), once here


def test_a_failed_measurement_gives_a_message(sample, monkeypatch):
    def broken(*args, **options):
        raise RuntimeError("no login")
    monkeypatch.setattr(imagery, "archive_history", broken)
    monkeypatch.setattr(time_series, "get_monthly_series", broken)
    monkeypatch.setattr(imagery, "_check_downloader", lambda: None)
    app = open_forecast(SQUARE)
    next(button for button in app.button if button.label.startswith("Measure every month")).click().run()
    assert not app.exception and any("no login" in item.value for item in app.error)


def test_saved_example_is_complete_and_unchanged_by_us():
    """The example is real satellite data. Every month is there, and unknown months are empty."""
    rows = time_series.load_series(PROJECT_ROOT / "data" / "samples" / "rushikonda_monthly.csv")
    assert [row["month"] for row in rows] == [f"{day:%Y-%m}" for day in time_series.months_between(2019, 2026)][:len(rows)]
    for row in rows:
        areas = [row[name] for name in time_series.AREAS]
        if row["clear_percent"] < time_series.MIN_CLEAR_PERCENT:
            assert areas == [None] * 3
        else:
            assert sum(areas) == pytest.approx(891.4, abs=0.6)


def test_searching_a_place_measures_it_and_selects_it_everywhere(sample, monkeypatch):
    monkeypatch.setattr(imagery, "search_places", lambda text: ({"name": "Amaravati, India", "bounds": [[16.5, 80.5], [16.6, 80.6]]},))
    monkeypatch.setattr(imagery, "engine_history", lambda area, progress: make_series())
    app = open_forecast()
    app.text_input[0].set_value("Amaravati")
    next(button for button in app.button if button.label == "Measure this place").click().run()
    assert not app.exception and len(app.metric) == 4
    assert app.subheader[0].value == "Amaravati"
    details = imagery.area_details(app.session_state["aoi"])
    assert details["width_km"] == pytest.approx(3, abs=0.02) and details["height_km"] == pytest.approx(3, abs=0.02)
    assert any("2026-12-20" in item.value for item in app.caption)


def test_open_archive_is_used_when_earth_engine_fails(monkeypatch, tmp_path):
    def broken(*args):
        raise RuntimeError("quota")
    monkeypatch.setattr(imagery, "engine_history", broken)
    monkeypatch.setattr(imagery, "archive_history", lambda area, progress: make_series())
    assert imagery.get_history(SQUARE, tmp_path)["source"] == imagery.OPEN_ARCHIVE


def test_open_archive_measures_real_files_correctly(tmp_path):
    """Four known quarters: plants, water, bare and cloud. Read through the real reading code."""
    crs, size = "EPSG:32644", 200
    left, top = 750_000, 1_970_000
    west, south, east, north = transform_bounds(crs, "EPSG:4326", left, top - size * 10, left + size * 10, top)
    values = {"green": (600, 900, 1500, 9000), "red": (400, 700, 2000, 9000), "nir": (4000, 300, 2300, 9000), "scl": (4, 6, 5, 9)}
    files = {}
    for name, parts in values.items():
        image = np.zeros((size, size), "uint16")
        for number, value in enumerate(parts):
            image[(number // 2) * 100:(number // 2 + 1) * 100, (number % 2) * 100:(number % 2 + 1) * 100] = value
        files[name] = str(tmp_path / f"{name}.tif")
        with rasterio.open(files[name], "w", driver="GTiff", width=size, height=size, count=1, dtype="uint16", crs=crs,
                           transform=from_origin(left, top, 10, 10)) as dst:
            dst.write(image, 1)
    inner = transform_geom(crs, "EPSG:4326", {"type": "Polygon", "coordinates": [[
        [left, top - 2000], [left + 2000, top - 2000], [left + 2000, top], [left, top], [left, top - 2000]]]})
    scene = {"date": "2024-01-05", "cloud": 5.0, "offset": 0.0, "files": files}
    rows = open_archive.monthly_series(inner, (west, south, east, north), crs, 4_000_000,
                                       {"2024-01": [scene], "2024-02": []}, lambda done, total: None)
    assert rows[0]["clear_percent"] == pytest.approx(75, abs=1)
    for name in time_series.AREAS:  # each kind covers one third of what can be seen: 133 of 400 ha
        assert rows[0][name] == pytest.approx(133.3, abs=3)
    assert rows[1]["vegetation_ha"] is None and rows[1]["clear_percent"] == 0


@pytest.mark.parametrize("today, before, after", [
    (date(2026, 12, 23), (date(2019, 10, 25), date(2019, 12, 23)), (date(2026, 10, 25), date(2026, 12, 23))),
    (date(2026, 8, 10), (date(2019, 4, 1), date(2019, 5, 31)), (date(2026, 4, 1), date(2026, 5, 31))),
    (date(2027, 1, 20), (date(2019, 11, 22), date(2020, 1, 20)), (date(2026, 11, 22), date(2027, 1, 20)))])
def test_first_dates_are_the_latest_ones(today, before, after):
    assert imagery.latest_periods(today) == (before, after)


def test_a_month_without_the_sea_is_empty_but_floods_and_droughts_stay():
    def months(*water):
        return [{"month": f"2024-{number:02d}", "vegetation_ha": 500.0 - ha, "water_ha": ha, "built_bare_ha": 300.0,
                 "clear_percent": 99.0, "rain_mm": None} for number, ha in enumerate(water, 1)]
    measured = months(210.0, 6.6, 207.0)
    cleaned = time_series.without_lost_water(measured)
    assert [row["water_ha"] for row in cleaned] == [210.0, None, 207.0]
    assert cleaned[1]["vegetation_ha"] is None and measured[1]["water_ha"] == 6.6
    for real in (months(50.0, 300.0, 52.0), months(210.0, 20.0, 15.0), months(3.0, 0.1, 3.0)):  # flood, drought, tiny pond
        assert time_series.without_lost_water(real) == real
