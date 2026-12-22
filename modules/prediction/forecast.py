"""Estimates the coming months: normal value of the calendar month + yearly trend.

Example: Marches are normally 40 ha of plants and the area loses 1 ha per year.
Then the estimate for next March is 39 ha. It means "if things continue like
this". It cannot know about new projects, laws or floods.
"""
import numpy as np

MIN_MONTHS = 36
RANGE_PERCENT = 80  # the range is wide enough for 80% of the errors of the past
AREAS = ("vegetation_ha", "water_ha", "built_bare_ha")
METHOD = ("Normal value of each calendar month plus the yearly trend (Theil-Sen: the median of the "
          "changes between the same months of different years).")


def month_number(text: str) -> int:
    """Months since year 0, so we can calculate with them. '2019-01' becomes 24228."""
    year, month = text.split("-")
    return int(year) * 12 + int(month) - 1


def month_text(number: int) -> str:
    return f"{number // 12}-{number % 12 + 1:02d}"


def yearly_changes(times: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Change per year between every two values of the same calendar month."""
    changes = []
    for month in range(12):
        use = times % 12 == month
        years, found = times[use] / 12, values[use]
        for i in range(len(years)):
            changes += list((found[i + 1:] - found[i]) / (years[i + 1:] - years[i]))
    return np.array(changes)


def predict(series: list[dict], name: str, months_ahead: int = 24) -> dict:
    """Estimate one value ("vegetation_ha", "water_ha" or "built_bare_ha") for the coming months.

    Months without a value are skipped, never filled in. A calendar month that was
    seen in fewer than two years gets None, because nobody knows what is normal for it.
    """
    known = [row for row in series if row[name] is not None]
    if len(known) < MIN_MONTHS:
        raise ValueError(f"A prediction needs at least {MIN_MONTHS} clear months. This area has {len(known)}.")
    times = np.array([month_number(row["month"]) for row in known])
    values = np.array([row[name] for row in known], dtype=float)
    changes = yearly_changes(times, values)
    if not len(changes):
        raise ValueError("A prediction needs the same months from at least two years.")
    trend = float(np.median(changes))

    last = month_number(series[-1]["month"])
    level = values - trend * (times - last) / 12         # every value, moved to today's level
    normal = {month: float(np.median(level[times % 12 == month])) for month in range(12)
              if (times % 12 == month).sum() >= 2}

    # How wrong was this rule in the past? Hide each value once and estimate it from
    # the other years. The errors decide how wide the range is.
    errors = []
    for month in normal:
        same = level[times % 12 == month]
        errors += [abs(same[i] - np.median(np.delete(same, i))) for i in range(len(same))]
    errors = np.array(errors)
    spread = float(np.percentile(errors, RANGE_PERCENT))
    years_seen = max(1.0, (times.max() - times.min()) / 12)
    trend_error = spread / years_seen                    # the trend itself is uncertain too

    total = max(sum(row[area] for area in AREAS) for row in series if all(row[area] is not None for area in AREAS))
    forecast = []
    for step in range(1, months_ahead + 1):
        time, years = last + step, step / 12
        if time % 12 not in normal:
            forecast.append({"month": month_text(time), "value": None, "low": None, "high": None})
            continue
        middle = normal[time % 12] + trend * years
        width = float(np.hypot(spread, trend_error * years))
        value, low, high = (round(float(np.clip(number, 0, total)), 2) for number in (middle, middle - width, middle + width))
        forecast.append({"month": month_text(time), "value": value, "low": low, "high": high})

    warnings = []
    missing = [month for month in range(12) if month not in normal]
    if missing:
        names = ("January February March April May June July August September October November December").split()
        warnings.append("No estimate for " + ", ".join(names[month] for month in missing)
                        + ": these months were cloudy in almost every year.")
    if name == "water_ha":
        warnings.append("Water depends strongly on the rain of each year, so this estimate is weak.")
    if abs(trend) < trend_error:
        warnings.append("The yearly trend is smaller than its own uncertainty. There may be no real trend.")
    return {"forecast": forecast, "trend_per_year": round(trend, 2), "method": METHOD, "warnings": warnings}


def yearly_view(series: list[dict], forecast: list[dict], name: str, months: tuple = (1, 2)) -> list[dict]:
    """January-February average of every year, measured and estimated. Shows change without the seasons."""
    rows = {}
    for source, key, estimated in ((series, name, False), (forecast, "value", True)):
        for row in source:
            year, month = (int(part) for part in row["month"].split("-"))
            if month in months and row[key] is not None:
                entry = rows.setdefault(year, {"year": year, "estimated": estimated, "value": [], "low": [], "high": []})
                entry["value"].append(row[key])
                entry["low"].append(row.get("low", row[key]) if estimated else row[key])
                entry["high"].append(row.get("high", row[key]) if estimated else row[key])
    return [{**row, **{key: round(sum(row[key]) / len(row[key]), 1) for key in ("value", "low", "high")}}
            for _, row in sorted(rows.items())]
