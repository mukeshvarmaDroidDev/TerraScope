"""Tests for the app and the dataset finder. Run: python -m pytest"""
import json
import shutil
from datetime import date
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from config.settings import CHANGE_CLASS_IDS, CLASSES
from make_test_data import make_test_data
from modules.integration import datasets, pipeline, placeholders

PAGES = "modules/visualization/pages/"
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


def open_page(name):
    app = AppTest.from_file(APP, default_timeout=60).run()
    app.switch_page(f"{PAGES}{name}.py").run()
    assert not app.exception
    return app


def start_app():
    return open_page("workspace")


def html_of(app):
    """All HTML and Markdown text of the page."""
    return " ".join([item.proto.body for item in app.get("html")] + [item.value for item in app.markdown])


def run_button(app):
    return next(button for button in app.button if button.label == "Run analysis")


def open_tab(app, name):
    """The results load only the open tab, so open it first, like a user."""
    app.session_state["result_tabs"] = name
    return app.run()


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


def test_home_page_lists_every_category_and_disappears_after_a_run():
    app = open_page("home")
    assert app.title[0].value == "See How Our Land Is Changing."
    page = html_of(app)
    assert all(CLASSES[class_id] in page for class_id in [0, *CHANGE_CLASS_IDS, 255])
    app = run_button(start_app_with_practice()).click().run()
    assert all(title.value != "See How Our Land Is Changing." for title in app.title)


def test_home_page_labels_the_demo_and_shows_calculated_areas():
    page = html_of(open_page("home"))
    assert "DEMO DATA – NOT REAL-WORLD RESULTS" in page
    for area in ("90.0 ha", "70.0 ha", "56.0 ha", "32.0 ha", "39.0 ha", "231.0 ha"):
        assert area in page


def test_home_page_opens_even_if_the_demo_cannot_be_made(monkeypatch):
    def broken(*args):
        raise ValueError("test error")
    monkeypatch.setattr(datasets, "practice_files", broken)
    st.cache_data.clear()
    app = open_page("home")
    assert not app.exception
    assert any("not available" in info.value for info in app.info)
    assert app.header[-1].value == "Ready to Explore What's Changing?"


def test_demo_button_opens_the_workspace_with_practice_data():
    app = open_page("home")
    next(button for button in app.button if button.label == "Try the demo in the app").click().run()
    assert not app.exception
    assert next(radio for radio in app.radio if radio.label == "Images").value == "Practice data"


def test_explore_page_opens_a_prepared_area(raw_dir, monkeypatch):
    monkeypatch.setattr(datasets.list_study_areas, "__defaults__", (raw_dir,))
    app = open_page("explore")
    assert "My Town" in html_of(app)
    next(button for button in app.button if button.label == "Analyse this area").click().run()
    assert not app.exception
    assert app.selectbox(key="study_area").value == "My Town"


def test_result_is_kept_when_visiting_another_page():
    app = run_button(start_app_with_practice()).click().run()
    app.switch_page(PAGES + "about.py").run()
    app.switch_page(PAGES + "workspace.py").run()
    assert app.header[0].value == "Practice area"


def test_practice_run_is_clearly_labelled():
    app = run_button(start_app_with_practice()).click().run()
    assert not app.exception
    assert any("not real" in error.value for error in app.error)
    assert any("Practice data" in info.value for info in app.info)
    assert not any("Not validated" in info.value for info in app.info)  # this tab is not loaded yet
    assert any("Not validated" in info.value for info in open_tab(app, "Reliability").info)


def start_app_with_practice():
    app = start_app()
    next(radio for radio in app.radio if radio.label == "Images").set_value("Practice data").run()
    return app


def test_prepared_area_run(raw_dir, monkeypatch):
    monkeypatch.setattr(datasets.list_study_areas, "__defaults__", (raw_dir,))
    app = start_app()
    next(radio for radio in app.radio if radio.label == "Images").set_value("Prepared area").run()
    app = open_tab(run_button(app).click().run(), "Statistics")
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
    app = open_tab(run_button(start_app_with_practice()).click().run(), "Statistics")
    app.button_group(key="categories").set_value([]).run()
    assert not app.exception


@pytest.mark.parametrize("name, words", [
    ("explore", "Explore"), ("methodology", "How it works"), ("about", "Project status")])
def test_other_pages_open_with_a_footer(name, words):
    app = open_page(name)
    titles = [item.value for item in [*app.title, *app.header]]
    assert words in titles
    assert "A hackathon project" in html_of(app)


def test_the_app_opens_in_the_workspace():
    app = AppTest.from_file(APP, default_timeout=60).run()
    assert not app.exception
    assert next(radio for radio in app.radio if radio.label == "Images").value == "Draw an area"
    assert run_button(app).disabled  # nothing is selected yet


def test_a_place_on_the_explore_page_opens_the_map_there():
    app = open_page("explore")
    app.button(key="open_place_0").click().run()
    assert not app.exception
    assert app.session_state["focus"]["id"] == "place Visakhapatnam"
    assert next(radio for radio in app.radio if radio.label == "Images").value == "Draw an area"


def test_practice_data_never_moves_the_map_to_the_sea():
    app = run_button(start_app_with_practice()).click().run()
    assert "focus" not in app.session_state  # the test pattern has no real place
    next(radio for radio in app.radio if radio.label == "Images").set_value("Draw an area").run()
    assert not app.exception
    assert "analysis" not in app.session_state  # no test result next to a real place


def test_prepared_area_is_hidden_when_there_is_none(tmp_path, monkeypatch):
    monkeypatch.setattr(datasets.list_study_areas, "__defaults__", (tmp_path,))
    app = AppTest.from_file(str(APP), default_timeout=60).run()
    choice = next(radio for radio in app.radio if radio.label == "Images")
    assert "Prepared area" not in choice.options and choice.value == "Draw an area"


def test_the_online_first_version_points_to_the_new_website(monkeypatch):
    monkeypatch.setattr(type(st.context), "url", "https://terrascope-india.streamlit.app/")
    app = AppTest.from_file(APP, default_timeout=60).run()
    assert not app.exception
    assert app.title[0].value == "TerraScope has a new website"
    old = AppTest.from_file(APP, default_timeout=60)
    old.query_params["old"] = "1"
    old.run()
    assert not old.exception and not old.title
