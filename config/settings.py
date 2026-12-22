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
    3: "Agricultural change",
    4: "Water gain",
    5: "Water loss",
    NODATA_CLASS: "No data",
}
CHANGE_CLASS_IDS = [1, 2, 3, 4, 5]
CLASS_COLORS = {1: "#d1495b", 2: "#7b3fa0", 3: "#e0a100", 4: "#2a78d6", 5: "#0f8f7a"}

APP_TITLE = "TerraScope"
MAX_DISPLAY_SIZE = 1000  # longest image side drawn on screen, in pixels

# Shown on page 1 of the PDF report. Empty values appear as "To be added".
PROJECT_INFO = {
    "Project": APP_TITLE,
    "Team": "",
    "College": "",
    "Team members": "",
}

# Shown in the app and in the PDF report.
LIMITATIONS = [
    "Changes smaller than about 10 m cannot be seen reliably.",
    "Bare soil and buildings look alike, so urban expansion may be too high.",
    "Images from different seasons can show normal crop cycles as change.",
    "The app shows what changed, not why.",
    "Environmental indicators are estimates, not field measurements.",
]
