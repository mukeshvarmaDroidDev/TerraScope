# Integration Contract: TerraScope

**Version:** 1.5 (changes since 1.3 are waiting for team approval, see section 12)

This file is the single source of truth for how the modules communicate.
If code and this file disagree, fix the code or agree on a new version of this file.

## 1. Rules for everyone

- Modules exchange **GeoTIFF files** plus a **Python dictionary** describing them.
- Use the exact function names, dictionary keys and category codes below.
- Edit only the files you own. Work on your own branch.
- Accept paths as `str` or `pathlib.Path`. Return paths as `pathlib.Path`.
- Return plain Python values (`int`, `float`, `str`, `list`, `dict`), not NumPy numbers.
- Never invent imagery, bands, results or accuracy scores. Use `None` when a value is not available.

## 2. Ownership

| Member | Files | Responsibility |
|---|---|---|
| 1 | `app.py`, `config/settings.py`, `modules/integration/pipeline.py`, `modules/visualization/dashboard.py`, `modules/reporting/report_generator.py` | Application, pipeline, dashboard, report |
| 2 | `modules/data/gee_acquisition.py`, `modules/data/preprocessing.py`, `requirements-gee.txt` | Google Earth Engine download, alignment, metadata |
| 3 | `modules/detection/change_detection.py` | Change detection and change map |
| 4 | `modules/analysis/impact_analysis.py` | Areas, impact indicators, validation |

## 3. Category codes

| Code | Name | Meaning | Dashboard display |
|---|---|---|---|
| 0 | No change | Valid pixel with no change in a supported category | Transparent |
| 1 | Vegetation loss | Non-farm vegetation became bare or sparse | `#d1495b` red |
| 2 | Urban expansion | Other land became buildings or roads | `#7b3fa0` purple |
| 3 | Different crop stage | Farmland that was greener or less green, or lost plants beside fields. Not counted in the total, because crops change every season | `#e0a100` amber |
| 4 | Water gain | Land became water | `#2a78d6` blue |
| 5 | Water loss | Water became land | `#0f8f7a` teal |
| 255 | No data | Not usable on one or both dates (cloud, missing data) | Light grey, labelled "No data" |

- The dashboard always shows a legend with names, not only colours.
- Code 255 is never counted as changed or unchanged land.
- **Uncertain pixels:** if something changed but the category is unclear, write `0` and count the pixel in `uncertain_pixels`. Do not force a category. The dashboard shows this count.
- **Water direction:** gain (4) and loss (5) are separate codes because they have opposite environmental meanings.
- **Agriculture:** spectral values alone cannot reliably tell crops from other vegetation. Use a cropland map such as ESA WorldCover if available. Otherwise do not assign code 3, and say so in `warnings`.

## 4. Raster specifications

### Input images (`data/raw/`)

```text
data/raw/<area>/2019-01-01_2019-02-28.tif     one image per date range: <start>_<end>
data/raw/<area>/2019-01-01_2019-02-28.json    details of that image, section 11
data/raw/<area>/2024-01-01_2024-02-28.tif
data/raw/<area>/2024-01-01_2024-02-28.json
data/raw/<area>/area.json                     {"name": "...", "source": "..."}
data/raw/<area>/cropland.tif                  optional, section 11
data/raw/<area>/reference_2019-01-01_2024-01-01.csv    optional labels, section 5.3 (the two start dates)
```

Use images from the same season. Otherwise normal crop cycles look like change.

### Aligned images (Member 2 output)

| Property | Requirement |
|---|---|
| Format | GeoTIFF, `float32`, surface reflectance from 0 to 1 |
| Band order | B02 (blue), B03 (green), B04 (red), B08 (near infrared), B11 (shortwave infrared) |
| Band names | Written in each band's description, e.g. `"B02"` |
| CRS | Projected, in metres (the local UTM zone). Never EPSG:4326, because areas would be wrong |
| Pixel size | 10 m. B11 is 20 m originally and is resampled to 10 m |
| NoData | `NaN`, set as the file's nodata value. A pixel invalid on either date is `NaN` in **both** files |
| Grid | Both files have identical CRS, transform, width and height |

**Same dimensions do not mean aligned.** Two 1000 x 1000 images can cover different places, or be shifted by a few pixels. Then the same row and column is a different spot on the ground and creates false change. Always compare CRS **and** transform **and** dimensions.

**Missing bands:** leave the band out, list it in `missing_bands`, and keep the rest in order. Never fill it with zeros or a copy of another band. Because positions can shift, find bands by description, not by number.

**Sentinel-2 offset:** L2A products from January 2022 onwards (processing baseline 04.00+) have an extra offset of -1000 in their stored values. The Earth Engine collection we use (`COPERNICUS/S2_SR_HARMONIZED`) already corrects this, so do **not** correct it again. Correct it only for images downloaded manually from another source.

### Change map (Member 3 output)

GeoTIFF, one band, `uint8`, nodata `255`, only the codes in section 3, and exactly the same CRS, transform and dimensions as the aligned images. Never resample it with averaging; use nearest neighbour.

## 5. Function interfaces

### 5.1 Member 2

```python
def prepare_images(before_path, after_path, output_dir) -> dict
```

Writes `before_aligned.tif` and `after_aligned.tif` into `output_dir`.

| Key | Type | Meaning |
|---|---|---|
| `before_path` | `Path` | Aligned earlier image |
| `after_path` | `Path` | Aligned later image |
| `crs` | `str` | e.g. `"EPSG:32644"` |
| `transform` | `list[float]` | Six values `[a, b, c, d, e, f]` from the rasterio transform |
| `width`, `height` | `int` | Size in pixels |
| `bands` | `list[str]` | Bands in the files, in order |
| `missing_bands` | `list[str]` | Expected but unavailable; `[]` if none |
| `valid_pixels` | `int` | Pixels usable on both dates |
| `total_pixels` | `int` | `width * height` |
| `warnings` | `list[str]` | Messages for the user; `[]` if none |

### 5.2 Member 3

```python
def detect_changes(before_path, after_path, output_path, cropland_path=None) -> dict
```

Receives the **aligned** images. Writes the change map to `output_path`.

| Key | Type | Meaning |
|---|---|---|
| `change_map_path` | `Path` | The change map |
| `pixel_counts` | `dict[int, int]` | Code to pixels, for all seven codes, including zeros |
| `categories` | `dict[int, str]` | Code to name, from section 3 |
| `method` | `str` | Short plain description of the method |
| `thresholds` | `dict[str, float]` | Every threshold used, e.g. `{"ndvi_drop": 0.2}` |
| `uncertain_pixels` | `int` | Changed, but category unclear |
| `skipped_categories` | `list[int]` | Codes not analysed, e.g. `[3]`; `[]` if none |
| `metadata` | `dict[str, str]` | Other details, e.g. indices used |
| `warnings` | `list[str]` | Messages for the user |

### 5.3 Member 4

```python
def analyze_changes(change_map_path, reference_labels_path=None) -> dict
```

| Key | Type | Meaning |
|---|---|---|
| `pixel_counts` | `dict[int, int]` | Counted from the change map, all seven codes |
| `area_m2` | `dict[int, float]` | Codes 0 to 5 |
| `area_ha` | `dict[int, float]` | `area_m2 / 10000` |
| `percent` | `dict[int, float]` | Share of valid pixels (0 to 100), codes 0 to 5 |
| `total_changed_m2` | `float` | Sum of codes 1 to 5 |
| `total_changed_ha` | `float` | Sum of codes 1 to 5 |
| `indicators` | `list[dict]` | See below; at least the three in section 11 |
| `validation` | `dict` or `None` | `None` when there is no usable reference data |
| `limitations` | `list[str]` | Shown in the dashboard and the report |

Pixel area comes from the file's transform (`abs(a * e)`), never a fixed 100 m2.

Each **indicator**:

```python
{"name": str, "value": float | str, "unit": str, "explanation": str}
```

`explanation` states the formula or assumption. Indicators are estimates, not field measurements.

**Validation** dictionary:

| Key | Type | Meaning |
|---|---|---|
| `overall_accuracy` | `float` | 0 to 1 |
| `labels` | `list[int]` | Row and column order of the matrix |
| `confusion_matrix` | `list[list[int]]` | Rows = reference, columns = predicted |
| `per_class` | `dict[int, dict]` | `{"precision", "recall", "f1", "support"}`; a score is `None` if it cannot be calculated |
| `sample_count` | `int` | Labelled points used |

**Reference labels** are a CSV made by a person looking at the images, not by our own algorithm:

```csv
longitude,latitude,category_code
83.2185,17.6868,1
```

Coordinates are EPSG:4326 and codes are 0 to 5. Include "no change" points. Skip points outside the map or on code 255. Aim for 100 to 200 points.

## 6. Data flow

| Step | Owner | Receives | Passes on |
|---|---|---|---|
| 1. Select area and dates | 1 | User choice | Two raw image paths |
| 2. Acquire images from Earth Engine (before the demo) | 2 | Area box, date ranges | Files in `data/raw/<area>/` |
| 3. Preprocess and align | 2 | Raw paths, `output_dir` | Two aligned GeoTIFFs + dict 5.1 |
| 4. Detect changes and write map | 3 | Aligned paths, `output_path` | `change_map.tif` + dict 5.2 |
| 5. Areas, impact, validation | 4 | Change map path, optional CSV path | Dict 5.3 |
| 6. Dashboard | 1 | All files and dicts | Interactive view |
| 7. Report | 1 | Same results, area, dates, source | PDF |

Member 1 creates one folder per run, `data/processed/<run_id>/`, for steps 3 and 4, so runs never overwrite each other.

```python
prepared = prepare_images(raw_before, raw_after, run_dir)
changes = detect_changes(prepared["before_path"], prepared["after_path"], run_dir / "change_map.tif", cropland_path)
analysis = analyze_changes(changes["change_map_path"], reference_csv)
```

## 7. Error handling

Modules **raise** exceptions with a clear message. They do not return error dictionaries, print errors, call `sys.exit()` or use Streamlit. The pipeline catches exceptions and shows the message with the name of the failed step.

| Situation | What the module does |
|---|---|
| Missing input file | `FileNotFoundError` with the path |
| File cannot be read as an image | `ValueError` |
| No CRS or transform | `ValueError`; never guess a location |
| Images do not overlap | `ValueError` |
| Different CRS, size or grid | Member 2 aligns them. Members 3 and 4 raise `ValueError` |
| Band needed by one category is missing | Skip that category and add a warning |
| Bands missing so nothing can be detected | `ValueError` listing them |
| Some invalid pixels | Keep as nodata and continue |
| No valid pixels on both dates | `ValueError` |
| Unknown code in the change map | `ValueError` listing the codes |
| Output folder missing | Create it |
| Reference CSV missing or invalid | `validation = None`, add the reason to `limitations`, still return areas |

If steps 3 or 4 fail, the run stops. If step 5 fails, the dashboard still shows the change map with a warning.

## 8. Not in version 1

- Radar images (Sentinel-1) and estimated NDVI under cloud.
- Saved analyses for each user.

## 9. Before you merge

- [ ] Function name, arguments and all dictionary keys match section 5.
- [ ] Output opens in rasterio with the correct CRS, transform and nodata.
- [ ] Pixel counts for all seven codes add up to `width * height`.
- [ ] At least one test passes, and one missing-file case raises the right error.
- [ ] Runs on Windows and macOS (`pathlib` only, files closed with `with`).

## 10. Approval and changes

To change this file, tell all members, agree, update the version, then change the code.

| Version | Approved by | On behalf of | Date |
|---|---|---|---|
| 1.3 | Member 1 (Team Lead) | Members 1, 2, 3 and 4 | 2026-12-22 |

This is a team approval recorded by the Team Lead. Members 2, 3 and 4 have not signed individually.

## 11. Clarifications (v1.1)

If this section conflicts with an earlier one, this section wins.

### Raw images (Member 2)

- One GeoTIFF per date range, with bands in the order B02, B03, B04, B08, B11 and named in the band descriptions.
- Integer files: reflectance x 10000, nodata `0`. Float files: reflectance 0 to 1, nodata `NaN`.
- Before saving to `data/raw/`: set cloud and cloud-shadow pixels to nodata. `prepare_images` does not do this.
- Unnamed bands: if there are exactly five, assume the order above and add a warning. Otherwise raise `ValueError`.
- Maximum size: 1500 x 1500 pixels (15 x 15 km), to stay within Earth Engine download limits.

### Earth Engine acquisition (Member 2)

```python
def acquire_image(area_name, bbox, start_date, end_date, project_id, max_cloud_percent=40) -> dict
def acquire_cropland(area_name, bbox, project_id) -> Path
```

- Run from the command line before the demo. The app never calls Earth Engine, so other members do not need an account or `requirements-gee.txt`.
- `bbox` is `(min_lon, min_lat, max_lon, max_lat)` in EPSG:4326. Dates are `YYYY-MM-DD` and both days are included.
- `acquire_image` returns `image_path` (`Path`), `metadata_path` (`Path`), `scene_count` (`int`), `valid_percent` (`float`), `warnings` (`list[str]`).
- Each image is the median of the cloud-masked scenes in its date range. Masked SCL classes: 0, 1, 3, 8, 9, 10.
- The same `bbox` always gives the same 10 m UTM grid, so both dates line up.
- B11 is 20 m. It is resampled to 10 m (bilinear) in each scene before the median. This adds no real detail.
- Earth Engine names bands `B2`, `B3`, `B4`, `B8`, `B11`. Save them as `B02`, `B03`, `B04`, `B08`, `B11`.
- No scenes, or under 50% valid pixels: `ValueError`. From 50% to 80%: add a warning.
- The `.json` beside each image holds: `dataset`, `start_date`, `end_date`, `scene_count`, `scene_dates`, `max_cloud_percent`, `masked_scl_classes`, `compositing`, `b11_resampling`, `bbox`, `crs`, `valid_percent`. The dashboard and report use it if it exists.
- `acquire_cropland` saves ESA WorldCover 2021 as `cropland.tif`.
- Sign in with `earthengine authenticate`. Pass the project ID with `--project` or `EE_PROJECT`. Never put credentials in code, logs, metadata or Git.
- Images are shared through Google Drive, not Git.

### Alignment (Member 2)

- Target grid: the earlier image's CRS and pixel positions at 10 m, cropped to the area both images cover.
- If the earlier image is not in a UTM CRS, reproject it to its local UTM zone first.
- Use bilinear resampling for image bands.
- If a band is missing from one image, leave it out of both outputs.
- A pixel is invalid if any remaining band is nodata on either date.

### Category priority (Member 3, and anyone labelling points)

If a pixel fits several categories, use the first match:

1. Water appeared: `4`. Water disappeared: `5`
2. Became buildings or roads: `2`
3. Lasting change on land mapped as cropland: `3`
4. Lost other vegetation: `1`

Vegetation gain and other unsupported changes are `0` and are not counted as uncertain.

### Cropland decisions (Member 3)

- Without a cropland map, farmland loss is counted as category 1. Add this exact warning: "Vegetation loss may include farmland."
- With a cropland map, one map shows farmland in one year only. State that year in `warnings` as a limitation.

### Updated Member 3 interface

```python
def detect_changes(before_path, after_path, output_path, cropland_path=None) -> dict
```

- `cropland_path` is an ESA WorldCover GeoTIFF where value `40` is cropland. Match it to the image grid with nearest neighbour.
- File location: `data/raw/<area>/cropland.tif`. Member 1 passes it in if it exists.
- Without it, skip category 3.
- New return key: `skipped_categories: list[int]`, e.g. `[3]`, or `[]` if none. The dashboard shows these as "Not analysed", not 0 ha.

### Analysis (Member 4)

- Always return at least these indicators, as a percentage of valid area: vegetation loss, urban expansion, total changed area.
- Any other indicator, such as carbon, must cite the source of its factor in `explanation`.
- Do not calculate yearly rates. Member 1 does this, because only the app knows the dates.
- `labels` is always `[0, 1, 2, 3, 4, 5]`.
- Convert CSV points to the map's CRS with pyproj and `always_xy=True`, so longitude and latitude are not swapped.

### Shared code and test files

- Import codes and bands from `config.settings` (`BANDS`, `CLASSES`, `NODATA_CLASS`). Do not copy them.
- Run all commands from the project root.
- Member 1 provides `tests/make_test_data.py`, which creates synthetic files in `data/processed/test_data/`: `before_raw.tif`, `after_raw.tif`, `before_aligned.tif`, `after_aligned.tif`, `change_map.tif`, `cropland.tif`, `reference.csv`.
- Synthetic files are for testing only. Never present them as real results.
- Test files: `tests/test_preprocessing.py`, `tests/test_change_detection.py`, `tests/test_impact_analysis.py`.

## 12. Version history

| Version | Change |
|---|---|
| 1.0 | First draft |
| 1.1 | Added section 11 and the cropland decisions |
| 1.2 | Split water into Water gain (4) and Water loss (5). Renamed codes 0, 2 and 255. Removed `water_gain_pixels` and `water_loss_pixels`, which are no longer needed |
| 1.3 | Added Earth Engine acquisition, date-range file names and image metadata. Image limit is now 1500 x 1500. The 2022 offset is no longer corrected by us. Sections 5.2, 5.3 and 6 now match section 11. Renamed the app to TerraScope |
| 1.4 | Added live download from the map workspace, section 13 |
| 1.5 | Added the monthly history and the forecast, section 14. Small patches are removed in change detection |

## 13. Live download from the workspace (v1.4)

If this section conflicts with an earlier one, this section wins. It describes the function that Member 2 has written, which replaces `acquire_image` for the app.

```python
def download_sentinel2_pair(bbox, before_dates, after_dates, output_dir="data/raw", *,
                            crs="EPSG:32644", scale=10, project_id=None) -> dict
```

- `bbox` is `(min_lon, min_lat, max_lon, max_lat)`. Each dates value is `(start, end)` as `YYYY-MM-DD`. The end day is not included, so Member 1 passes one day more.
- The result must contain `before_file` and `after_file`: paths of two GeoTIFFs with named bands and reflectance from 0 to 1. All other keys are shown to the user as image details.
- Member 1 (`modules/integration/imagery.py`) chooses the UTM zone, chooses `scale` (10 m, or larger pixels for areas above about 12 km, so the download stays below 32 MB), and sets every pixel outside the drawn shape to nodata. After that, the normal pipeline runs unchanged.
- The app works without this module. It then shows that live download is pending.
- The Google project comes from `GEE_PROJECT`. No credentials in code, logs or Git.

## 14. Monthly history and forecast (v1.5)

If this section conflicts with an earlier one, this section wins. The Team Lead wrote these parts for the whole team. The other members should read them before the presentation.

```python
# modules/data/time_series.py            needs an Earth Engine login
def get_monthly_series(geometry, start_year=2019, end_year=None, project_id=None, on_progress=...) -> list[dict]

# modules/prediction/forecast.py         needs only NumPy
def predict(series, name, months_ahead=24) -> dict

# modules/prediction/evaluate.py
def check_forecast(series, name, predict, hide_months=24) -> dict
```

**One row of the series**, oldest first, one row per complete month:

| Key | Type | Meaning |
|---|---|---|
| `month` | `str` | For example `"2019-01"` |
| `vegetation_ha`, `water_ha`, `built_bare_ha` | `float` or `None` | Hectares. `None` if less than 60% of the area was clear |
| `clear_percent` | `float` | Share of the area without cloud |
| `rain_mm` | `float` or `None` | Rain of the month |

**`predict` returns** `forecast` (rows with `month`, `value`, `low`, `high`), `trend_per_year`, `method`, `warnings`. It raises `ValueError` if there are fewer than 36 usable months.

**`check_forecast` returns** `average_error_ha`, `average_error_percent`, `simple_error_ha`, `better_than_simple`, `inside_range_percent`, `months_tested`, `compared`, `warnings`. It raises `ValueError` if fewer than 6 months can be compared.

- The app calls `imagery.get_history(geometry, library)`. It returns `rows`, `source` and `saved`. It uses Earth Engine first and the open archive second.
- An unknown value is always `None`. It is never filled in or guessed.
- The page always shows: "Estimate based on past trends. Not a certain prediction."
- Change detection gives patches below 5 pixels the category around them, before counting. New key in `thresholds`: `min_patch_pixels`.
