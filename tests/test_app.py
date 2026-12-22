"""Tests for the app and the dataset finder. Run: python -m pytest"""
import json
import shutil
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from config.settings import CHANGE_CLASS_IDS, CLASSES
from make_test_data import make_test_data
from modules.integration import datasets, pipeline, placeholders

APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture(autouse=True)
def only_placeholders(monkeypatch):
    """Same result whether or not the other members' modules are finished."""
    monkeypatch.setattr(pipeline, "load_function", lambda name: (getattr(placeholders, name), True))


@pytest.fixture
def raw_dir(tmp_path):
    """A fake data/raw folder with one complete area and one incomplete area."""
    source = make_test_data()
    area = tmp_path / "raw" / "my_town"
    area.mkdir(parents=True)
    shutil.copy(source / "after_aligned.tif", area / "2024-01-01_2024-02-28.tif")
    shutil.copy(source / "before_aligned.tif", area / "2019-01-01_2019-02-28.tif")
    shutil.copy(source / "cropland.tif", area / "cropland.tif")
    (area / "2019-01-01_2019-02-28.json").write_text(json.dumps({"scene_count": 7}))
    (area / "area.json").write_text(json.dumps({"name": "My Town", "source": "Test"}))
    (tmp_path / "raw" / "only_one").mkdir()
    shutil.copy(source / "before_aligned.tif",
                tmp_path / "raw" / "only_one" / "2019-01-01_2019-02-28.tif")
    return tmp_path / "raw"


def start_app():
    app = AppTest.from_file(APP, default_timeout=60).run()
    assert not app.exception
    return app


def run_button(app):
    return next(button for button in app.button if button.label == "Run analysis")


def test_finds_only_complete_areas_in_date_order(raw_dir):
    areas = datasets.list_study_areas(raw_dir)
    assert list(areas) == ["My Town"]
    images = areas["My Town"]["images"]
    assert [image["start"] for image in images] == [date(2019, 1, 1), date(2024, 1, 1)]
    assert images[0]["metadata"] == {"scene_count": 7}
    assert areas["My Town"]["cropland"].name == "cropland.tif"


def test_broken_area_file_does_not_hide_images(raw_dir):
    (raw_dir / "my_town" / "area.json").write_text("{not json")
    assert list(datasets.list_study_areas(raw_dir)) == ["my_town"]


def test_start_page_lists_every_category_and_disappears_after_a_run():
    app = start_app_with_practice()
    assert any(title.value == "See how the land has changed" for title in app.title)
    page = " ".join(text.value for text in app.markdown)
    assert all(CLASSES[class_id] in page for class_id in CHANGE_CLASS_IDS)
    app = run_button(app).click().run()
    assert all(title.value != "See how the land has changed" for title in app.title)


def test_practice_run_is_clearly_labelled():
    app = run_button(start_app_with_practice()).click().run()
    assert not app.exception
    assert any("not real" in error.value for error in app.error)
    assert any("Practice data" in info.value for info in app.info)
    assert any("Not validated" in info.value for info in app.info)


def start_app_with_practice():
    app = start_app()
    next(radio for radio in app.radio if radio.label == "Images").set_value("Practice data").run()
    return app


def test_prepared_area_run(raw_dir, monkeypatch):
    monkeypatch.setattr(datasets.list_study_areas, "__defaults__", (raw_dir,))
    app = run_button(start_app()).click().run()
    assert not app.exception
    assert app.header[0].value == "My Town"
    assert any("per year" in metric.label for metric in app.metric)


def test_failed_run_shows_message_and_no_old_result(monkeypatch):
    app = run_button(start_app_with_practice()).click().run()

    def broken(*args):
        raise ValueError("test error")
    monkeypatch.setattr(placeholders, "prepare_images", broken)
    app = run_button(app).click().run()
    assert not app.exception
    assert any("test error" in error.value for error in app.error)
    assert not app.header


def test_no_category_selected_does_not_crash():
    app = run_button(start_app_with_practice()).click().run()
    app.button_group(key="categories").set_value([]).run()
    assert not app.exception


@pytest.mark.parametrize("page", ["Project status", "How it works"])
def test_other_pages_open(page):
    app = start_app()
    next(radio for radio in app.radio if radio.label == "Page").set_value(page).run()
    assert not app.exception and app.header
