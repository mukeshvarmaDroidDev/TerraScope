"""Shared settings. Agree with the team before changing BANDS or CLASSES."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "outputs"

# Sentinel-2: blue, green, red, near infrared, shortwave infrared
BANDS = ["B02", "B03", "B04", "B08", "B11"]

NODATA_CLASS = 255
CLASSES = {
    0: "No change",
    1: "Vegetation loss",
    2: "Urban expansion",
    3: "Agricultural change",
    4: "Water gain",
    5: "Water loss",
    NODATA_CLASS: "No data",
}
CHANGE_CLASS_IDS = [1, 2, 3, 4, 5]
CLASS_COLORS = {1: "#d1495b", 2: "#7b3fa0", 3: "#e0a100", 4: "#2a78d6", 5: "#0f8f7a"}

APP_TITLE = "TerraScope"
MAX_DISPLAY_SIZE = 1000  # longest image side drawn on screen, in pixels
