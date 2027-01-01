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
from modules.integration import imagery, open_archive, pipeline, placeholders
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
    monkeypatch.setattr(open_archive, "farmland", lambda bbox, path: (_ for _ in ()).throw(ValueError("offline")))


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
    details = imagery.area_details(box(83.2, 17.6, 83.28, 17.68))
    assert details["width_km"] == pytest.approx(8.49, abs=0.02)
    assert details["height_km"] == pytest.approx(8.85, abs=0.02)
    assert details["area_ha"] == pytest.approx(7_516, abs=6)
    assert imagery.area_problem(details) is None


@pytest.mark.parametrize("east, message", [(83.2005, "too small")])
def test_area_limits(east, message):
    assert message in imagery.area_problem(imagery.area_details(box(83.2, 17.6, east, 17.65)))


def test_the_smallest_area_is_a_tenth_of_a_kilometre():
    def problem(metres):
        return imagery.area_problem(imagery.area_details(box(83.2, 17.6, 83.2 + metres / 106_100, 17.6 + metres / 110_670)))
    assert problem(100) is None
    assert problem(97) is None  # shown as 0.10 km
    assert "too small (0.08 x 0.08 km)" in problem(80)


def test_small_areas_get_the_farmland_around_them(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(open_archive, "farmland", lambda bbox, path: asked.append(bbox))
    small, large = box(83.2, 17.6, 83.201, 17.601), box(83.2, 17.6, 83.28, 17.68)
    imagery.get_farmland(small, tmp_path)
    imagery.get_farmland(large, tmp_path)
    around = imagery.area_details(box(*asked[0]))
    assert (around["width_km"], around["height_km"]) == (pytest.approx(2, abs=0.01), pytest.approx(2, abs=0.01))
    assert asked[1] == pytest.approx((83.2, 17.6, 83.28, 17.68))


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
    app.session_state["service"] = imagery.EARTH_ENGINE
    app.run()
    assert any(" ha</b>" in item.proto.body for item in app.get("html"))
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

    def offline(*args, **options):
        raise ImageryError("archive offline")
    monkeypatch.setattr(imagery, "fetch_json", offline)
    app = AppTest.from_file(APP, default_timeout=60)
    app.session_state["aoi"] = practice_box
    app.session_state["service"] = imagery.EARTH_ENGINE
    app.run()
    next(button for button in app.button if button.label == "Run analysis").click().run()
    assert not app.exception
    assert any("No Sentinel-2 scenes found" in caption.value for caption in app.caption)  # Earth Engine's reason
    assert any("archive offline" in error.value for error in app.error)                    # the second source failed too


def test_large_areas_get_larger_pixels_so_the_download_fits():
    small, large = (imagery.area_details(box(83.2, 17.6, 83.2 + side, 17.6 + side)) for side in (0.08, 1.0))
    assert imagery.pixel_size(small) == 10
    assert imagery.area_problem(large) is None
    size = imagery.pixel_size(large)
    assert size > 10
    pixels = large["width_km"] * large["height_km"] * 1e6 / size ** 2
    assert pixels * 5 * 4 < 32 * 1024 * 1024


def test_second_run_of_the_same_area_uses_the_saved_images(fake_earth_engine, practice_box, tmp_path):
    from datetime import date
    periods = (date(2019, 1, 1), date(2019, 2, 28)), (date(2024, 1, 1), date(2024, 2, 28))
    first = imagery.download_pair(practice_box, *periods, tmp_path)
    second = imagery.download_pair(practice_box, *periods, tmp_path)
    assert (first["saved"], second["saved"]) == (False, True)
    assert first["before_path"] == second["before_path"] and len(fake_earth_engine) == 1


def test_website_login_never_shows_the_key(monkeypatch):
    monkeypatch.setenv("GEE_SERVICE_ACCOUNT", '{"client_email": "a@b.c", "private_key": "SECRET"}')
    with pytest.raises(imagery.ImageryError) as error:
        imagery.sign_in_server(types.SimpleNamespace())
    assert "SECRET" not in str(error.value)


# ---------------------------------------------------------------- open archive
@pytest.fixture
def archive(tmp_path):
    """Three small images like those of the archive. Known values, one with a cloud, one bright."""
    grid = {"crs": "EPSG:32644", "transform": rasterio.Affine(10, 0, 700_000, 0, -10, 1_960_000), "width": 60, "height": 50}

    def scene(day, value, cloud=0, offset=0.0):
        folder, files = tmp_path / day, {}
        folder.mkdir()
        for number, name in enumerate([*open_archive.BAND_FILES.values(), "scl", "visual"]):
            data = np.full((50, 60), value + 100 * number, "uint16")
            if name == "scl":
                data[:] = 4
                data[:20, :20] = 9 if cloud else 4
            files[name] = str(folder / f"{name}.tif")
            count = 3 if name == "visual" else 1
            with rasterio.open(files[name], "w", driver="GTiff", count=count, dtype="uint8" if count == 3 else "uint16",
                               nodata=0, **grid) as dst:
                dst.write(np.repeat(np.full((1, 50, 60), 90, "uint8"), 3, 0) if count == 3 else data[None])
        return {"id": day, "date": day, "cloud": cloud, "files": files, "offset": offset}
    west, south, east, north = transform_bounds("EPSG:32644", "EPSG:4326", 700_100, 1_959_600, 700_500, 1_959_950)
    return scene, (west, south, east, north)


def test_archive_image_is_the_median_without_clouds(archive, tmp_path):
    scene, bbox = archive
    scenes = [scene("2019-01-05", 1000), scene("2019-01-15", 9000, cloud=30), scene("2019-01-25", 2000, offset=-0.1)]
    folder = tmp_path / "out"
    folder.mkdir()
    details = open_archive.download_pair(bbox, scenes, scenes[:1], folder, "EPSG:32644", 10)
    with rasterio.open(details["before_file"]) as src:
        assert list(src.descriptions) == ["B02", "B03", "B04", "B08", "B11"] and src.res == (10, 10)
        assert src.transform.c % 10 == 0  # same pixel edges as the original
        blue = src.read(1)
    assert blue[2, 2] == pytest.approx(0.10)    # cloud hidden: median of 0.10 and 0.20 - 0.10
    assert blue[-5, -5] == pytest.approx(0.10)  # median of 0.10, 0.90 and 0.10
    assert len(details["before_images"]) == 3


def test_archive_without_a_clear_image_stops_with_a_reason(archive, tmp_path):
    scene, bbox = archive
    with pytest.raises(ValueError, match="longer period"):
        open_archive.download_pair(bbox, [], [scene("2019-01-05", 1000)], tmp_path, "EPSG:32644", 10)


def test_preview_shows_only_the_selected_area(archive):
    scene, bbox = archive
    found = open_archive.previews([scene("2019-01-05", 1000, cloud=30)], bbox)[0]
    height, width, bands = found["picture"].shape
    assert bands == 3 and max(height, width) == 1000
    assert width / height == pytest.approx(400 / 350, abs=0.05)  # the shape of the area, not of the whole image
    assert 50 < found["clear"] < 95


@pytest.mark.parametrize("baseline, applied, offset", [("02.11", None, 0), ("05.00", True, 0), ("05.00", False, -0.1)])
def test_offset_of_newer_images_is_corrected(monkeypatch, baseline, applied, offset):
    item = {"id": "x", "properties": {"datetime": "2024-01-05T05:00:00Z", "eo:cloud_cover": 3, "s2:processing_baseline": baseline,
                                      "earthsearch:boa_offset_applied": applied}, "assets": {"blue": {"href": "b"}, "other": {"href": "o"}}}
    monkeypatch.setattr(imagery, "fetch_json", lambda *a, **k: {"features": [item]})
    scene = imagery.search_scenes((83, 17, 83.1, 17.1), *PERIODS[1], 50)[0]
    assert scene["offset"] == offset and scene["files"] == {"blue": "b"}


def test_the_app_picks_earth_engine_only_when_it_is_signed_in(fake_earth_engine, monkeypatch):
    monkeypatch.delenv("GEE_PROJECT", raising=False)
    monkeypatch.delenv("GEE_SERVICE_ACCOUNT", raising=False)
    assert imagery.best_service() == imagery.OPEN_ARCHIVE
    monkeypatch.setenv("GEE_PROJECT", "test")
    assert imagery.best_service() == imagery.EARTH_ENGINE


def test_two_visitors_with_the_same_area_download_only_once(fake_earth_engine, practice_box, tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as pool:
        jobs = [pool.submit(imagery.download_pair, practice_box, *PERIODS, tmp_path) for _ in range(4)]
        results = [job.result() for job in jobs]
    assert len(fake_earth_engine) == 1 and sum(not result["saved"] for result in results) == 1
