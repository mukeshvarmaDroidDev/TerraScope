"""Finds the images a user can choose from. File names: contract, section 4."""
import json
import re
from datetime import date
from pathlib import Path

from config.settings import PROCESSED_DIR, PROJECT_ROOT, RAW_DIR

# The four ways to choose images in the workspace
DRAW, PREPARED = "Draw an area", "Prepared area"
UPLOAD, PRACTICE = "Upload images", "Practice data"

# A monthly history measured with Earth Engine and saved, so the Forecast page works at once.
# It is real data. The file is made with: python tools/save_history.py
SAMPLE_HISTORY = {
    "name": "Rushikonda, Visakhapatnam", "path": PROJECT_ROOT / "data" / "samples" / "rushikonda_monthly.csv",
    "geometry": {"type": "Polygon", "coordinates": [[[83.3573, 17.7801], [83.3878, 17.7801], [83.3878, 17.8050],
                                                     [83.3573, 17.8050], [83.3573, 17.7801]]]},
}

PERIOD_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})$")


def read_json(path: Path) -> dict:
    """Read a JSON file. A missing or broken file gives {} so images still load."""
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
        return content if isinstance(content, dict) else {}
    except (OSError, ValueError):
        return {}


def period_label(start: date, end: date) -> str:
    return f"{start:%d %b %Y} to {end:%d %b %Y}"


def list_images(folder: Path) -> list[dict]:
    """All images named <start>_<end>.tif in one area folder, oldest first."""
    images = []
    for path in folder.iterdir():
        match = PERIOD_NAME.match(path.stem)
        if path.suffix.lower() not in (".tif", ".tiff") or not match:
            continue
        try:
            start, end = (date.fromisoformat(text) for text in match.groups())
        except ValueError:  # e.g. 2024-02-31
            continue
        images.append({"path": path, "start": start, "label": period_label(start, end),
                       "metadata": read_json(path.with_suffix(".json"))})
    return sorted(images, key=lambda image: (image["start"], image["label"]))


def list_study_areas(raw_dir: Path = RAW_DIR) -> dict[str, dict]:
    """Return {area name: details} for every area with images from two dates."""
    areas = {}
    if not raw_dir.exists():
        return areas
    for folder in sorted(path for path in raw_dir.iterdir() if path.is_dir()):
        images = list_images(folder)
        if len({image["start"] for image in images}) < 2:
            continue
        info = read_json(folder / "area.json")
        name = info.get("name") or folder.name
        if name in areas:  # two folders with the same display name
            name = f"{name} ({folder.name})"
        cropland = folder / "cropland.tif"
        areas[name] = {
            "folder": folder, "images": images,
            "source": info.get("source") or "Not specified",
            "cropland": cropland if cropland.exists() else None,
        }
    return areas


def find_reference(folder: Path, before: date, after: date) -> Path | None:
    """Hand-labelled points for these two start dates, if someone made them."""
    path = folder / f"reference_{before}_{after}.csv"
    return path if path.exists() else None


def practice_files() -> dict[str, Path]:
    """Synthetic practice files. They are created the first time they are needed."""
    folder = PROCESSED_DIR / "test_data"
    files = {"before": folder / "before_aligned.tif", "after": folder / "after_aligned.tif",
             "cropland": folder / "cropland.tif", "reference": folder / "reference.csv",
             "change_map": folder / "change_map.tif"}
    if not all(path.exists() for path in files.values()):
        import runpy  # runs our script by its path, like "python tests/make_test_data.py"
        runpy.run_path(str(PROJECT_ROOT / "tests" / "make_test_data.py"))["make_test_data"]()
    return files
