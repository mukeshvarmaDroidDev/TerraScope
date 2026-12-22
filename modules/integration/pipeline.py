"""Connects the team's modules: prepare images -> detect changes -> analyse.

The function names and return values are defined in docs/INTEGRATION_CONTRACT.md.
"""
import importlib
import sys
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import numpy as np
import rasterio

from config.settings import BANDS, CLASSES, NODATA_CLASS, PROCESSED_DIR
from modules.integration import placeholders
from modules.integration.input_checks import InputError, check_inputs

# function name: (file that should contain it, owner)
TEAM_FUNCTIONS = {
    "prepare_images": ("modules.data.preprocessing", "Member 2"),
    "detect_changes": ("modules.detection.change_detection", "Member 3"),
    "analyze_changes": ("modules.analysis.impact_analysis", "Member 4"),
}


class PipelineError(Exception):
    """A step failed. The message is safe to show to the user."""


_pixel_lock = threading.Lock()


@contextmanager
def original_pixel_size(function, image_path):
    """Large areas arrive with pixels above 10 m. Keep that size in Member 2's step.

    prepare_images uses its setting DEFAULT_RESOLUTION (10 m). For a 50 m image that would
    create 25 times more pixels without any new detail. So we change the setting for this
    one call and put the old value back afterwards. The lock makes other visitors wait,
    so nobody gets the pixel size of someone else's area.
    """
    module = sys.modules.get(function.__module__)
    with rasterio.open(image_path) as src:
        size = abs(src.transform.a) if src.crs and src.crs.is_projected else 0
    if not hasattr(module, "DEFAULT_RESOLUTION"):
        yield
        return
    with _pixel_lock:
        old = module.DEFAULT_RESOLUTION
        if size > 10.5:
            module.DEFAULT_RESOLUTION = size
        try:
            yield
        finally:
            module.DEFAULT_RESOLUTION = old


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
def need_keys(result, keys: str) -> None:
    if not isinstance(result, dict):
        raise ValueError("must return a dictionary")
    missing = [key for key in keys.split() if key not in result]
    if missing:
        raise ValueError(f"result is missing {missing}")


def read_grid(path) -> tuple:
    """The three things that must ALL match for two images to line up."""
    with rasterio.open(path) as src:
        return src.crs, src.transform, src.shape


def check_prepared(result) -> None:
    need_keys(result, "before_path after_path crs transform width height bands "
                      "missing_bands valid_pixels total_pixels warnings")
    grid = read_grid(result["before_path"])
    if grid != read_grid(result["after_path"]):
        raise ValueError("aligned images differ in CRS, transform or size")
    if not grid[0] or not grid[0].is_projected:
        raise ValueError("images need a CRS in metres (UTM), or areas will be wrong")
    if result["bands"] != [band for band in BANDS if band in result["bands"]]:
        raise ValueError(f"'bands' must follow the order {BANDS}")
    for key in ("before_path", "after_path"):
        with rasterio.open(result[key]) as src:
            if list(src.descriptions) != result["bands"]:
                raise ValueError(f"band descriptions in {Path(result[key]).name} "
                                 f"must be {result['bands']}")
    if result["valid_pixels"] == 0:
        raise ValueError("no pixel is usable on both dates")


def check_changes(result, prepared) -> None:
    need_keys(result, "change_map_path pixel_counts categories method thresholds "
                      "uncertain_pixels skipped_categories metadata warnings")
    if read_grid(result["change_map_path"]) != read_grid(prepared["before_path"]):
        raise ValueError("the change map does not line up with the images")
    with rasterio.open(result["change_map_path"]) as src:
        if src.dtypes[0] != "uint8" or src.nodata != NODATA_CLASS:
            raise ValueError(f"the change map must be uint8 with nodata {NODATA_CLASS}")
        codes, amounts = np.unique(src.read(1), return_counts=True)
    counted = dict(zip(codes.tolist(), amounts.tolist()))
    unknown = sorted(set(counted) - set(CLASSES))
    if unknown:
        raise ValueError(f"the change map has unknown codes {unknown}")
    if result["pixel_counts"] != {code: counted.get(code, 0) for code in CLASSES}:
        raise ValueError("'pixel_counts' does not match the change map")


def check_analysis(result, changes) -> None:
    need_keys(result, "pixel_counts area_m2 area_ha percent total_changed_m2 "
                      "total_changed_ha indicators validation limitations")
    if result["pixel_counts"] != changes["pixel_counts"]:
        raise ValueError("'pixel_counts' differs from the change map")
    for indicator in result["indicators"]:
        need_keys(indicator, "name value unit explanation")
    if result["validation"] is not None:
        need_keys(result["validation"],
                  "overall_accuracy labels confusion_matrix per_class sample_count")


# --- Running ---
def run_pipeline(before_path, after_path, cropland_path=None, reference_path=None,
                 run_dir=None, on_progress=lambda message: None) -> dict:
    """Run all steps and return their results.

    Keys: run_dir, prepared, changes, analysis, placeholders, warnings.
    If images or detection fail, the run stops with a PipelineError. If the
    analysis fails, the map is still useful, so 'analysis' is None and a
    warning explains why.
    """
    used, warnings = [], []

    on_progress("Checking images")
    try:
        warnings += check_inputs(before_path, after_path)
    except InputError as error:
        raise PipelineError(str(error)) from error

    # These two files are optional, so a missing one must not stop the analysis.
    if cropland_path is not None and not Path(cropland_path).is_file():
        warnings.append("The cropland map was not found, so it was not used.")
        cropland_path = None
    if reference_path is not None and not Path(reference_path).is_file():
        warnings.append("The labelled points were not found, so accuracy was not measured.")
        reference_path = None

    if run_dir is None:  # a new folder per run, so results are never overwritten
        run_dir = PROCESSED_DIR / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)

    def step(name, check, *args):
        function, is_placeholder = load_function(name)
        try:
            with original_pixel_size(function, args[0]):
                result = function(*args)
            check(result)
        except Exception as error:
            raise PipelineError(f"{name} ({TEAM_FUNCTIONS[name][1]}) failed: {error}") from error
        if is_placeholder:
            used.append(name)
        return result

    on_progress("Preparing images")
    prepared = step("prepare_images", check_prepared, before_path, after_path, run_dir)
    warnings += prepared["warnings"]

    on_progress("Detecting changes")
    changes = step("detect_changes", lambda r: check_changes(r, prepared),
                   prepared["before_path"], prepared["after_path"],
                   run_dir / "change_map.tif", cropland_path)
    warnings += changes["warnings"]

    on_progress("Calculating areas and impact")
    analysis = None
    try:
        analysis = step("analyze_changes", lambda r: check_analysis(r, changes),
                        changes["change_map_path"], reference_path)
    except PipelineError as error:
        warnings.append(str(error))

    return {"run_dir": run_dir, "prepared": prepared, "changes": changes,
            "analysis": analysis, "placeholders": used, "warnings": warnings}
