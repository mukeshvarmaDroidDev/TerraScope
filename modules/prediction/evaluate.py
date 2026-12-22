"""Checks honestly how good the prediction is.

We hide the last months, predict them from the earlier ones, and compare with what
really happened. A prediction is only useful if it beats a very simple guess.
"""
from modules.prediction.forecast import month_number

MIN_TESTED = 6


def check_forecast(series: list[dict], name: str, predict, hide_months: int = 24) -> dict:
    """Compare predictions with real values that the predictor has never seen.

    predict     a function like modules.prediction.forecast.predict
    The simple guess is the value of the same month in the last year we may look at.
    """
    past, hidden = series[:-hide_months], series[-hide_months:]
    if not past:
        raise ValueError("There are not enough months to test the prediction.")
    predicted = {row["month"]: row for row in predict(past, name, hide_months)["forecast"]}
    last_seen = {}
    for row in past:
        if row[name] is not None:
            last_seen[month_number(row["month"]) % 12] = row[name]

    errors, simple_errors, inside, real_values, compared = [], [], 0, [], []
    for row in hidden:
        real, estimate = row[name], predicted.get(row["month"])
        simple = last_seen.get(month_number(row["month"]) % 12)
        if real is None or simple is None or estimate is None or estimate["value"] is None:
            continue
        errors.append(abs(estimate["value"] - real))
        simple_errors.append(abs(simple - real))
        inside += estimate["low"] <= real <= estimate["high"]
        real_values.append(real)
        compared.append({"month": row["month"], "real": real, "estimate": estimate["value"]})
    if len(errors) < MIN_TESTED:
        raise ValueError(f"Only {len(errors)} months can be compared. At least {MIN_TESTED} are needed.")

    count = len(errors)
    error, simple_error, average = sum(errors) / count, sum(simple_errors) / count, sum(real_values) / count
    warnings = []
    if error >= simple_error:
        warnings.append("The prediction was not better than simply repeating the last known year. Do not rely on it here.")
    if inside / count < 0.6:
        warnings.append("Many real values were outside the likely range. The land changed more than its past suggested.")
    return {"average_error_ha": round(error, 2),
            "average_error_percent": round(100 * error / average, 1) if average > 0.5 else None,
            "simple_error_ha": round(simple_error, 2), "better_than_simple": error < simple_error,
            "inside_range_percent": round(100 * inside / count, 1), "months_tested": count,
            "compared": compared, "warnings": warnings}
