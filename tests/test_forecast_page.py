"""Tests for the Forecast page and the saved monthly history. No internet is used."""
import pytest
from streamlit.testing.v1 import AppTest

from config.settings import PROJECT_ROOT
from modules.data import time_series
from modules.integration import datasets, imagery
from modules.visualization import theme
from tests.test_prediction import make_series

SQUARE = {"type": "Polygon", "coordinates": [[[83.35, 17.78], [83.38, 17.78], [83.38, 17.80], [83.35, 17.80], [83.35, 17.78]]]}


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
    assert any("Draw an area" in item.value for item in open_forecast().info)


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
