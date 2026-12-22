"""Connects the team's modules: preprocess -> detect -> analyse -> validate."""
import importlib

import numpy as np
import rasterio
from rasterio.crs import CRS
from rasterio.warp import Resampling, reproject

from config.settings import BANDS, CLASSES, NODATA_CLASS
from modules.integration import placeholders

# function name: (file that should contain it, owner)
TEAM_FUNCTIONS = {
    "preprocess_pair": ("modules.data.preprocessing", "Member 2"),
    "detect_changes": ("modules.detection.change_detection", "Member 3"),
    "analyze_impact": ("modules.analysis.impact_analysis", "Member 4"),
    "validate": ("modules.analysis.impact_analysis", "Member 4"),
}


class PipelineError(Exception):
    """A step failed. The message is safe to show to the user."""


def load_function(name: str):
    """Return (function, is_placeholder). Broken files raise, so bugs stay visible."""
    module_name, owner = TEAM_FUNCTIONS[name]
    try:
        module = importlib.import_module(module_name)
    except Exception as error:
        if isinstance(error, ModuleNotFoundError) and error.name == module_name:
            return getattr(placeholders, name), True
        raise PipelineError(f"{owner}'s file could not be loaded: {error}") from error
    if hasattr(module, name):
        return getattr(module, name), False
    return getattr(placeholders, name), True


# --- Contract checks: catch a wrong return value where it happens ---
def need_keys(result, keys):
    if not isinstance(result, dict):
        raise ValueError("must return a dict")
    missing = [k for k in keys if k not in result]
    if missing:
        raise ValueError(f"result is missing {missing}")


def check_data(data):
    need_keys(data, ["before", "after", "valid_mask", "crs", "transform"])
    shape = data["before"].shape
    if len(shape) != 3 or shape[0] != len(BANDS) or data["after"].shape != shape:
        raise ValueError("'before' and 'after' must both be (5, height, width)")
    if data["valid_mask"].shape != shape[1:] or data["valid_mask"].dtype != bool:
        raise ValueError("'valid_mask' must be a bool array (height, width)")
    if not data["valid_mask"].any():
        raise ValueError("no pixel is usable on both dates")
    if not data["crs"] or not CRS.from_user_input(data["crs"]).is_projected:
        raise ValueError("images need a CRS in metres (UTM), or areas will be wrong")


def check_changes(changes, data):
    need_keys(changes, ["class_map", "indices"])
    if changes["class_map"].shape != data["valid_mask"].shape:
        raise ValueError("'class_map' size does not match the images")
    unknown = set(np.unique(changes["class_map"]).tolist()) - set(CLASSES)
    if unknown:
        raise ValueError(f"unknown class ids {sorted(unknown)}")


def check_impact(impact):
    need_keys(impact, ["area_table", "indicators"])
    columns = {"class_id", "class_name", "pixels", "area_ha", "percent"}
    missing = columns - set(impact["area_table"].columns)
    if missing:
        raise ValueError(f"'area_table' is missing columns {sorted(missing)}")


def check_validation(validation):
    if validation is not None:
        need_keys(validation, ["overall_accuracy", "per_class", "confusion_matrix"])


def read_reference(path, data):
    """Read the hand-labelled map and place it on the same grid as our result."""
    output = np.full(data["valid_mask"].shape, NODATA_CLASS, dtype="uint8")
    with rasterio.open(path) as src:
        reproject(rasterio.band(src, 1), output,
                  dst_transform=data["transform"], dst_crs=data["crs"],
                  dst_nodata=NODATA_CLASS, resampling=Resampling.nearest)
    return output


def run_pipeline(before_path=None, after_path=None, bbox=None, reference_path=None) -> dict:
    """Run everything. With no image paths, it uses the synthetic test pattern.

    Preprocessing and detection errors stop the run. If impact or validation
    fails, the map is still useful, so we continue and add a warning.
    """
    used, warnings = [], []

    def step(name, check, *args):
        function, is_placeholder = load_function(name)
        try:
            result = function(*args)
            check(result)
        except Exception as error:
            raise PipelineError(f"{name} ({TEAM_FUNCTIONS[name][1]}) failed: {error}") from error
        if is_placeholder:
            used.append(name)
        return result

    is_demo = before_path is None and after_path is None
    if is_demo:
        data = placeholders.demo_data()
    elif before_path is None or after_path is None:
        raise PipelineError("Please provide both images.")
    else:
        data = step("preprocess_pair", check_data, before_path, after_path, bbox)

    changes = step("detect_changes", lambda r: check_changes(r, data), data)

    impact = validation = None
    try:
        impact = step("analyze_impact", check_impact, data, changes)
    except PipelineError as error:
        warnings.append(str(error))

    if reference_path is not None:
        try:
            reference = read_reference(reference_path, data)
            validation = step("validate", check_validation, changes["class_map"], reference)
        except Exception as error:
            warnings.append(f"Validation skipped: {error}")

    return {"data": data, "changes": changes, "impact": impact, "validation": validation,
            "is_demo": is_demo, "placeholders": used, "warnings": warnings}