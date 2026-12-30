"""Makes a page where a person labels about 100 points, to measure our real accuracy.

    python tools/label_points.py rushikonda                          (an example area, 100 points)
    python tools/label_points.py coast data/processed/live_1234abcd  (any analysis of the website, about 50 points)

Open the page it creates and label the points. For an example area, put the downloaded CSV in
data/raw/<area>/. The next analysis of that area then shows real accuracy numbers.
The page never shows our own answer. Otherwise people would tend to agree with it.
"""
import base64
import io
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.warp import transform

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from config.settings import CHANGE_CLASS_IDS, CLASSES, PROJECT_ROOT, RAW_DIR
from modules.integration.datasets import list_images
from modules.integration.pipeline import run_pipeline
from modules.visualization.images import read_rgb_pair

NO_CHANGE_POINTS, CHANGE_POINTS = 40, 60
CROP = 32  # the small satellite pictures show 32 x 32 pixels = 320 x 320 m


def choose_points(codes: np.ndarray, seed: int = 7, share: float = 1) -> list[tuple[int, int]]:
    """Random pixels from every category, so rare categories are tested too. Then shuffled."""
    random, points = np.random.default_rng(seed), []
    found = [c for c in CHANGE_CLASS_IDS if (codes == c).any()]
    for class_id in [0, *found]:
        rows, columns = np.nonzero(codes == class_id)
        wanted = round(share * (NO_CHANGE_POINTS if class_id == 0 else CHANGE_POINTS / len(found)))
        for i in random.choice(len(rows), min(wanted, len(rows)), replace=False):
            points.append((int(rows[i]), int(columns[i])))
    return [points[i] for i in random.permutation(len(points))]


def crop(picture: np.ndarray, row: int, column: int) -> str:
    """A small satellite picture around the point, as text that fits inside the page."""
    padded = np.pad(picture, ((CROP // 2, CROP // 2), (CROP // 2, CROP // 2), (0, 0)))
    part = Image.fromarray(padded[row:row + CROP, column:column + CROP]).resize((512, 512), Image.LANCZOS)
    file = io.BytesIO()
    part.save(file, "JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(file.getvalue()).decode()


def downloaded_images(folder: Path) -> list[dict]:
    """The two images of an analysis that was made in the website."""
    details = json.loads((folder / "ready.json").read_text(encoding="utf-8"))["details"]
    found = []
    for name in ("before", "after"):
        days = sorted({text[:10] for text in details[f"{name}_images"]})
        found.append({"path": folder / f"{name}_raw.tif", "start": date.fromisoformat(days[0]), "label": ", ".join(days)})
    return found


def make_page(area: str, folder: Path | None = None) -> Path:
    images = downloaded_images(folder) if folder else list_images(RAW_DIR / area)
    before, after = images[0], images[-1]
    cropland = (folder or RAW_DIR / area) / "cropland.tif"
    result = run_pipeline(before["path"], after["path"], cropland if cropland.exists() else None)
    with rasterio.open(result["changes"]["change_map_path"]) as src:
        codes, where, crs = src.read(1), src.transform, src.crs
    pictures = read_rgb_pair(result["prepared"]["before_path"], result["prepared"]["after_path"])
    points = []
    for row, column in choose_points(codes, share=0.5 if folder else 1):
        x, y = where * (column + 0.5, row + 0.5)
        (lon,), (lat,) = transform(crs, "EPSG:4326", [x], [y])
        points.append({"lon": round(lon, 6), "lat": round(lat, 6), "pictures": [crop(p, row, column) for p in pictures]})
    static = PROJECT_ROOT / "static"
    page = (Path(__file__).with_name("label_points.html").read_text(encoding="utf-8")
            .replace("/*LEAFLET_CSS*/", (static / "leaflet.css").read_text(encoding="utf-8"))
            .replace("/*LEAFLET_JS*/", (static / "leaflet.js").read_text(encoding="utf-8"))
            .replace("/*VIEWER_JS*/", (ROOT / "modules/visualization/area_viewer.js").read_text(encoding="utf-8"))
            .replace("/*DATA*/", "const DATA = " + json.dumps({
                "points": points, "classes": {c: name for c, name in CLASSES.items() if c not in result["changes"]["skipped_categories"]}, "file": f"reference_{area + '_' if folder else ''}{before['start']}_{after['start']}.csv",
                "area": area, "labels": [before["label"], after["label"]], "years": [before["start"].year, after["start"].year]}) + ";"))
    path = PROJECT_ROOT / "outputs" / f"label_{area}.html"
    path.parent.mkdir(exist_ok=True)
    path.write_text(page, encoding="utf-8")
    return path


if __name__ == "__main__":
    print("Open this page in Chrome:", make_page(
        sys.argv[1] if len(sys.argv) > 1 else "rushikonda", Path(sys.argv[2]) if len(sys.argv) > 2 else None))
