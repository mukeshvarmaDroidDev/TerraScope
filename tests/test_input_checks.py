"""Tests for bad files, bad values and wrong pairs. Run: python -m pytest"""
from datetime import date
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from streamlit.testing.v1 import AppTest

from config.settings import BANDS, MAX_IMAGE_SIZE
from make_test_data import make_test_data
from modules.integration import pipeline, placeholders

APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture(autouse=True)
def only_placeholders(monkeypatch):
    monkeypatch.setattr(pipeline, "load_function", lambda name: (getattr(placeholders, name), True))


@pytest.fixture(scope="session")
def data():
    return make_test_data()


@pytest.fixture
def make(tmp_path):
    """Returns a function that writes a small image. Change one thing per test."""
    def write(name="image.tif", width=50, height=50, count=5, value=2000, dtype="uint16",
              crs="EPSG:32645", left=400_000, bands=tuple(BANDS), nodata=0):
        path = tmp_path / name
        with rasterio.open(path, "w", driver="GTiff", width=width, height=height, count=count,
                           dtype=dtype, crs=crs, nodata=nodata, compress="deflate",
                           transform=from_origin(left, 1_700_000, 10, 10)) as dst:
            dst.write(np.full((count, height, width), value, dtype=dtype))
            if bands:
                dst.descriptions = bands
        return path
    return write


def run(before, after, tmp_path, **options):
    return pipeline.run_pipeline(before, after, run_dir=tmp_path / "run", **options)


def expect_error(before, after, tmp_path, message):
    """The run must stop with a clear message that does not blame a team member."""
    with pytest.raises(pipeline.PipelineError, match=message) as caught:
        run(before, after, tmp_path)
    assert "Member" not in str(caught.value)
    assert not (tmp_path / "run").exists()  # stopped before any work was done


def test_file_that_is_not_an_image(make, tmp_path):
    fake = tmp_path / "fake.tif"
    fake.write_text("this is not an image")
    expect_error(fake, make(), tmp_path, "earlier image could not be read")


def test_empty_file(make, tmp_path):
    (tmp_path / "empty.tif").touch()
    expect_error(make(), tmp_path / "empty.tif", tmp_path, "later image could not be read")


def test_half_downloaded_file(data, make, tmp_path):
    whole = (data / "before_raw.tif").read_bytes()
    (tmp_path / "half.tif").write_bytes(whole[:len(whole) // 2])
    with pytest.raises(pipeline.PipelineError):
        run(tmp_path / "half.tif", data / "before_raw.tif", tmp_path)


@pytest.mark.filterwarnings("ignore::rasterio.errors.NotGeoreferencedWarning")
def test_image_without_location(make, tmp_path):
    path = tmp_path / "photo.tif"
    with rasterio.open(path, "w", driver="GTiff", width=50, height=50, count=5, dtype="uint16") as dst:
        dst.write(np.full((5, 50, 50), 2000, dtype="uint16"))
    expect_error(path, make(), tmp_path, "no map location")


@pytest.mark.parametrize("change, message", [
    ({"count": 3, "bands": None}, "has 3 band"),
    ({"bands": ("B1", "B2", "B3", "B4", "B5")}, "none of the bands"),
    ({"dtype": "uint8", "value": 100}, "8-bit picture"),
    ({"value": 0}, "no usable pixels"),
    ({"dtype": "float32", "value": 2000, "nodata": np.nan}, "far above 1"),
    ({"width": MAX_IMAGE_SIZE + 1}, "too large"),
    ({"left": 500_000}, "different places"),
])
def test_wrong_image_gives_a_clear_message(make, tmp_path, change, message):
    expect_error(make("good.tif"), make("wrong.tif", **change), tmp_path, message)


def test_largest_allowed_image_passes_the_size_check(make, tmp_path):
    before = make("a.tif", width=MAX_IMAGE_SIZE)
    after = make("b.tif", width=MAX_IMAGE_SIZE, value=2100)
    assert run(before, after, tmp_path)["warnings"] == []


def test_same_file_twice_gives_a_warning(data, tmp_path):
    result = run(data / "before_aligned.tif", data / "before_aligned.tif", tmp_path)
    assert "same file" in result["warnings"][0]


def test_missing_optional_files_do_not_stop_the_run(data, tmp_path):
    result = run(data / "before_aligned.tif", data / "after_aligned.tif", tmp_path,
                 cropland_path=tmp_path / "no.tif", reference_path=tmp_path / "no.csv")
    assert len(result["warnings"]) == 2 and result["analysis"] is not None


# --- The same through the app, as a user would do it ---
def upload(before: bytes, after: bytes):
    app = AppTest.from_file(APP, default_timeout=60).run()
    app.switch_page("modules/visualization/pages/workspace.py").run()
    next(r for r in app.radio if r.label == "Images").set_value("Upload images").run()
    app.file_uploader[0].set_value(("before.tif", before, "image/tiff"))
    app.file_uploader[1].set_value(("after.tif", after, "image/tiff"))
    app.date_input[0].set_value(date(2019, 1, 15))
    app.date_input[1].set_value(date(2024, 1, 15)).run()
    return next(b for b in app.button if b.label == "Run analysis").click().run()


def test_upload_from_start_to_finish(data):
    app = upload((data / "before_aligned.tif").read_bytes(), (data / "after_aligned.tif").read_bytes())
    assert not app.exception
    assert app.header[0].value == "Uploaded area"
    assert "Download report (PDF)" in [button.label for button in app.get("download_button")]


def test_bad_upload_shows_the_message_and_does_not_crash(data):
    app = upload(b"not an image", (data / "after_aligned.tif").read_bytes())
    assert not app.exception
    assert any("could not be read" in error.value for error in app.error)
