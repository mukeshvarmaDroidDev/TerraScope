"""Tests for place search, image search, areas and live download. No internet is used."""
import shutil
import sys
import types
from datetime import date
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.warp import transform_bounds
from streamlit.testing.v1 import AppTest

from make_test_data import make_test_data
from modules.integration import imagery, pipeline, placeholders
from modules.integration.imagery import ImageryError

APP = str(Path(__file__).resolve().parent.parent / "app.py")
PERIODS = (date(2019, 1, 1), date(2019, 2, 28)), (date(2024, 1, 1), date(2024, 2, 28))


def box(west, south, east, north):
    return {"type": "Polygon", "coordinates": [[[west, south], [east, south], [east, north],
                                                [west, north], [west, south]]]}


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    imagery.search_places.cache_clear()
    monkeypatch.setattr(imagery.time, "sleep", lambda seconds: None)


@pytest.fixture
def practice_box():
    """An area in the middle of the practice images, in degrees."""
    with rasterio.open(make_test_data() / "before_aligned.tif") as src:
        west, south, east, north = src.bounds
        return box(*transform_bounds(src.crs, "EPSG:4326", west + 500, south + 500, east - 500, north - 500))


@pytest.fixture
def fake_earth_engine(monkeypatch):
    """Stands in for Member 2's module, with the same function name and arguments."""
    calls = []

    def download_sentinel2_pair(bbox, before_dates, after_dates, output_dir="data/raw", *,
                                crs="EPSG:32644", scale=10, project_id=None):
        calls.append({"bbox": bbox, "before": before_dates, "after": after_dates, "crs": crs})
        folder, details = Path(output_dir), {"dataset": "FAKE"}
        for name in ("before", "after"):
            shutil.copy(make_test_data() / f"{name}_aligned.tif", folder / f"{name}_raw.tif")
            details[f"{name}_file"] = str(folder / f"{name}_raw.tif")
        return details

    module = types.ModuleType("modules.data.gee_acquisition")
    module.download_sentinel2_pair = download_sentinel2_pair
    monkeypatch.setitem(sys.modules, "modules.data.gee_acquisition", module)
    return calls


# ---------------------------------------------------------------- places
def test_coordinates_are_read_without_the_internet(monkeypatch):
    monkeypatch.setattr(imagery, "fetch_json", lambda *a, **k: pytest.fail("must not go online"))
    south_west, north_east = imagery.search_places("17.70, 83.25")[0]["bounds"]
    assert south_west[0] < 17.70 < north_east[0] and south_west[1] < 83.25 < north_east[1]
    with pytest.raises(ImageryError, match="latitude, longitude"):
        imagery.search_places("95, 83")


def test_place_search_asks_once_and_keeps_the_answer(monkeypatch):
    calls = []

    def fake(method, url, **options):
        calls.append(options["params"]["q"])
        return [{"display_name": "Town, India", "boundingbox": ["17.6", "17.8", "83.1", "83.4"]}]
    monkeypatch.setattr(imagery, "fetch_json", fake)
    for _ in range(3):
        assert imagery.search_places("Town")[0]["bounds"] == [[17.6, 83.1], [17.8, 83.4]]
    assert calls == ["Town"]


def test_no_internet_gives_a_clear_message(monkeypatch):
    def broken(*args, **options):
        raise imagery.requests.ConnectionError("no network")
    monkeypatch.setattr(imagery.requests, "request", broken)
    with pytest.raises(ImageryError, match="internet connection"):
        imagery.search_places("Town")


# ---------------------------------------------------------------- the area
def test_area_is_measured_on_the_round_earth():
    details = imagery.area_details(box(83.2, 17.6, 83.3, 17.7))
    assert details["width_km"] == pytest.approx(10.61, abs=0.02)
    assert details["height_km"] == pytest.approx(11.07, abs=0.02)
    assert details["area_ha"] == pytest.approx(11_744, abs=5)
    assert imagery.area_problem(details) is None


@pytest.mark.parametrize("east, message", [(83.5, "too large"), (83.201, "too small")])
def test_area_limits(east, message):
    assert message in imagery.area_problem(imagery.area_details(box(83.2, 17.6, east, 17.65)))


@pytest.mark.parametrize("bbox, crs", [
    ((83.2, 17.6, 83.3, 17.7), "EPSG:32644"), ((77.5, 12.9, 77.6, 13.0), "EPSG:32643"),
    ((-60, -10, -59.9, -9.9), "EPSG:32721")])
def test_map_system_fits_the_place(bbox, crs):
    assert imagery.utm_crs(bbox) == crs


# ---------------------------------------------------------------- images
def test_scenes_keep_the_real_dates_and_cloud_values(monkeypatch):
    sent = {}

    def fake(method, url, **options):
        sent.update(options["json"])
        return {"features": [
            {"id": "B", "properties": {"datetime": "2019-02-05T05:01:02Z", "eo:cloud_cover": 12.5}, "assets": {}},
            {"id": "A", "properties": {"datetime": "2019-01-06T05:01:02Z"},
             "assets": {"thumbnail": {"href": "https://example.com/a.jpg"}}}]}
    monkeypatch.setattr(imagery, "fetch_json", fake)
    scenes = imagery.search_scenes((83, 17, 83.1, 17.1), *PERIODS[0], 40)
    assert [scene["date"] for scene in scenes] == ["2019-01-06", "2019-02-05"]
    assert [scene["cloud"] for scene in scenes] == [None, 12.5]  # unknown stays unknown
    assert sent["datetime"] == "2019-01-01T00:00:00Z/2019-02-28T23:59:59Z"


def test_missing_download_module_is_explained(monkeypatch):
    def missing(name):
        raise ModuleNotFoundError(name=name)
    monkeypatch.setattr(imagery.importlib, "import_module", missing)
    assert "pending" in imagery.live_download_problem()


def test_download_includes_the_last_day_and_hides_pixels_outside(fake_earth_engine, practice_box, tmp_path):
    found = imagery.download_pair(practice_box, *PERIODS, tmp_path)
    assert fake_earth_engine[0]["before"] == ("2019-01-01", "2019-03-01")
    assert fake_earth_engine[0]["crs"] == "EPSG:32645"
    with rasterio.open(found["before_path"]) as src:
        image = src.read()
        assert src.descriptions == ("B02", "B03", "B04", "B08", "B11")
    assert np.isnan(image[:, 5, 5]).all() and np.isfinite(image[:, 195, 190]).all()
    inside = np.isfinite(image[0]).sum() / 100  # pixels to hectares
    assert inside == pytest.approx(imagery.area_details(practice_box)["area_ha"], rel=0.02)


# ---------------------------------------------------------------- through the app
def test_drawn_area_goes_all_the_way_to_a_result(fake_earth_engine, practice_box, monkeypatch):
    monkeypatch.setattr(pipeline, "load_function", lambda name: (getattr(placeholders, name), True))
    app = AppTest.from_file(APP, default_timeout=60)
    app.session_state["aoi"] = practice_box
    app.run()
    assert any(" ha, " in caption.value for caption in app.caption)
    next(button for button in app.button if button.label == "Run analysis").click().run()
    assert not app.exception and not [e for e in app.error if "not real" not in e.value]
    assert app.header[0].value == "My study area"
    assert len(fake_earth_engine) == 1


def test_failed_download_shows_the_reason(practice_box, monkeypatch):
    module = types.ModuleType("modules.data.gee_acquisition")

    def download_sentinel2_pair(*args, **options):
        raise ValueError("No Sentinel-2 scenes found")
    module.download_sentinel2_pair = download_sentinel2_pair
    monkeypatch.setitem(sys.modules, "modules.data.gee_acquisition", module)
    app = AppTest.from_file(APP, default_timeout=60)
    app.session_state["aoi"] = practice_box
    app.run()
    next(button for button in app.button if button.label == "Run analysis").click().run()
    assert not app.exception
    assert any("No Sentinel-2 scenes found" in error.value for error in app.error)
