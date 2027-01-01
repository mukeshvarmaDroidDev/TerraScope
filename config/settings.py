"""Shared settings. Agree with the team before changing BANDS or CLASSES."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "outputs"

# Sentinel-2: blue, green, red, near infrared, shortwave infrared
BANDS = ["B02", "B03", "B04", "B08", "B11"]

MAX_IMAGE_SIZE = 1500  # longest side in pixels (15 km), see the integration contract

NODATA_CLASS = 255
CLASSES = {
    0: "No change",
    1: "Vegetation loss",
    2: "Urban expansion",
    3: "Different crop stage",
    4: "Water gain",
    5: "Water loss",
    NODATA_CLASS: "No data",
}
CHANGE_CLASS_IDS = [1, 2, 3, 4, 5]
LASTING_CLASS_IDS = [1, 2, 4, 5]  # counted in the total. Crops are planted and harvested every season, so they are not
CLASS_COLORS = {1: "#d1495b", 2: "#7b3fa0", 3: "#e0a100", 4: "#2a78d6", 5: "#0f8f7a"}

APP_TITLE = "TerraScope"
MAX_DISPLAY_SIZE = 1000  # longest image side drawn on screen, in pixels

# Shown in the app and in the PDF report.
LIMITATIONS = [
    "Changes smaller than about 10 m cannot be seen reliably.",
    "Bare soil and buildings look alike, so urban expansion may be too high.",
    "A small new building on green land can be counted as vegetation loss.",
    "Images from different seasons can show normal crop cycles as change.",
    "Real clearing beside or on farmland can be shown as crops, so check farmland separately.",
    "The app shows what changed, not why.",
    "Environmental indicators are estimates, not field measurements.",
]
