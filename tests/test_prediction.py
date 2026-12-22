"""Tests for the monthly series, the prediction and its check. No internet is used."""
import math
from datetime import date

import numpy as np
import pytest

from modules.data import time_series
from modules.prediction.evaluate import check_forecast
from modules.prediction.forecast import month_number, month_text, predict, yearly_view


def make_series(years=8, trend=-3.0, season=20.0, noise=0.0, start=2019, cloudy=(), seed=1):
    """Plants with a known season and a known yearly trend. The whole area is always 300 ha."""
    random, rows = np.random.default_rng(seed), []
    for number in range(years * 12):
        month = number % 12
        plants = 150 + trend * number / 12 + season * math.sin(2 * math.pi * month / 12) + random.normal(0, noise)
        row = {"month": month_text(start * 12 + number), "vegetation_ha": plants, "water_ha": 10.0,
               "built_bare_ha": 290 - plants, "clear_percent": 95.0, "rain_mm": 1.0}
        if month + 1 in cloudy:
            row.update(vegetation_ha=None, water_ha=None, built_bare_ha=None, clear_percent=20.0)
        rows.append(row)
    return rows


# ---------------------------------------------------------------- monthly series
def test_clouds_do_not_look_like_a_loss():
    clear = time_series.make_row("2024-01", 1_000_000, 1_000_000, 400_000, 100_000, 5.0)
    cloudy = time_series.make_row("2024-02", 1_000_000, 700_000, 280_000, 70_000, 5.0)
    assert clear["vegetation_ha"] == cloudy["vegetation_ha"] == 40
    assert clear["water_ha"] == cloudy["water_ha"] == 10
    assert clear["built_bare_ha"] == cloudy["built_bare_ha"] == 50


def test_a_cloudy_month_stays_empty():
    row = time_series.make_row("2024-07", 1_000_000, 500_000, 400_000, 0, None)
    assert row["clear_percent"] == 50
    assert [row[name] for name in (*time_series.AREAS, "rain_mm")] == [None] * 4
    assert time_series.make_row("2024-08", 1_000_000, 0, 0, 0, 9.0)["vegetation_ha"] is None


def test_only_complete_months_are_measured():
    months = time_series.months_between(2025, 2026, today=date(2026, 3, 15))
    assert (months[0], months[-1], len(months)) == (date(2025, 1, 1), date(2026, 2, 1), 14)
    assert time_series.next_month(date(2025, 12, 1)) == date(2026, 1, 1)


def test_saving_and_loading_keeps_empty_values(tmp_path):
    rows = [time_series.make_row("2024-01", 1e6, 1e6, 4e5, 1e5, None), time_series.make_row("2024-07", 1e6, 1e5, 0, 0, 3.0)]
    time_series.save_series(rows, tmp_path / "series.csv")
    assert time_series.load_series(tmp_path / "series.csv") == rows


# ---------------------------------------------------------------- prediction
def test_known_season_and_trend_are_continued():
    truth = make_series(years=10)
    result = predict(truth[:96], "vegetation_ha", 24)
    assert result["trend_per_year"] == pytest.approx(-3, abs=0.01)
    assert result["forecast"][0]["month"] == "2027-01"
    for row, real in zip(result["forecast"], truth[96:]):
        assert row["value"] == pytest.approx(real["vegetation_ha"], abs=0.1)


def test_one_strange_year_does_not_spoil_the_trend():
    series = make_series()
    for row in series[36:48]:
        row["vegetation_ha"] -= 60
    assert predict(series, "vegetation_ha")["trend_per_year"] == pytest.approx(-3, abs=1.0)


def test_range_gets_wider_and_stays_possible():
    rows = predict(make_series(noise=6, trend=-20), "vegetation_ha", 60)["forecast"]
    same_month = rows[0], rows[36]
    assert same_month[1]["high"] - same_month[1]["low"] >= same_month[0]["high"] - same_month[0]["low"] or same_month[1]["low"] == 0
    assert all(0 <= row["low"] <= row["value"] <= row["high"] <= 300.01 for row in rows)


def test_always_cloudy_months_get_no_estimate():
    result = predict(make_series(cloudy=(7, 8)), "vegetation_ha", 12)
    values = {row["month"][-2:]: row["value"] for row in result["forecast"]}
    assert values["07"] is None and values["08"] is None and values["01"] is not None
    assert "July, August" in result["warnings"][0]


def test_too_little_data_gives_a_clear_reason():
    with pytest.raises(ValueError, match="at least 36"):
        predict(make_series(years=2), "vegetation_ha")


def test_yearly_view_uses_the_same_season_only():
    series = make_series()
    rows = yearly_view(series, predict(series, "vegetation_ha")["forecast"], "vegetation_ha")
    assert [row["year"] for row in rows] == list(range(2019, 2029))
    assert [row["estimated"] for row in rows[-3:]] == [False, True, True]
    assert rows[-1]["value"] == pytest.approx(rows[0]["value"] - 27, abs=0.3)


# ---------------------------------------------------------------- the honest check
def test_check_never_shows_the_hidden_months_to_the_predictor():
    seen = []

    def spy(series, name, months):
        seen.extend(row["month"] for row in series)
        return predict(series, name, months)
    result = check_forecast(make_series(noise=2), "vegetation_ha", spy)
    assert max(seen) == "2024-12" and result["months_tested"] == 24
    assert result["better_than_simple"] and result["inside_range_percent"] > 60


def test_check_reports_a_bad_prediction():
    def bad(series, name, months):
        start = month_number(series[-1]["month"]) + 1
        return {"forecast": [{"month": month_text(start + i), "value": 0, "low": 0, "high": 1} for i in range(months)]}
    result = check_forecast(make_series(), "vegetation_ha", bad)
    assert not result["better_than_simple"] and result["inside_range_percent"] == 0 and len(result["warnings"]) == 2


def test_check_needs_enough_real_values():
    with pytest.raises(ValueError, match="can be compared"):
        check_forecast(make_series(cloudy=range(1, 11)), "water_ha", lambda *a: {"forecast": []})
