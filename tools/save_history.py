"""Measures the saved example of the Forecast page again. Needs an Earth Engine login.

Start it from the project folder:  python tools/save_history.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from modules.data.time_series import get_monthly_series, save_series
from modules.integration.datasets import SAMPLE_HISTORY

if __name__ == "__main__":
    rows = get_monthly_series(SAMPLE_HISTORY["geometry"], 2019, project_id=os.environ.get("GEE_PROJECT"),
                              on_progress=lambda done, total: print(f"Year {done} of {total}"))
    save_series(rows, SAMPLE_HISTORY["path"])
    print(f"Saved {len(rows)} months in {SAMPLE_HISTORY['path']}")
