"""Creates SYNTHETIC files so every member can test without waiting for others.

Run from the project root:   python tests/make_test_data.py

These are drawn patterns, NOT satellite images. Never present them as results.
They are placed in the open sea so they cannot be mistaken for a real area.
"""
import csv
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterio.warp import Resampling, calculate_default_transform, reproject, transform

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # find config/
from config.settings import BANDS, NODATA_CLASS, PROCESSED_DIR  # noqa: E402

TEST_DIR = PROCESSED_DIR / "test_data"
CRS = "EPSG:32645"
SIZE = 400                 # raw images are 400 x 400 pixels of 10 m
SHIFT_X, SHIFT_Y = 20, 10  # the "after" photo starts 20 px right and 10 px down

# Typical reflectance for B02, B03, B04, B08, B11
SURFACES = {
    "forest": (0.03, 0.06, 0.04, 0.40, 0.16),
    "crop": (0.05, 0.10, 0.07, 0.34, 0.20),
    "bare": (0.12, 0.17, 0.23, 0.29, 0.36),
    "urban": (0.16, 0.18, 0.20, 0.23, 0.30),
    "water": (0.06, 0.07, 0.04, 0.02, 0.01),
}
WORLDCOVER = {"forest": 10, "crop": 40, "bare": 60, "urban": 50, "water": 80}


def grid(col=0, row=0):
    """Transform of an image whose top-left corner is at this column and row."""
    return from_origin(400_000 + col * 10, 1_700_000 - row * 10, 10, 10)


def write(name, bands, where, nodata, descriptions=None, crs=CRS):
    with rasterio.open(TEST_DIR / name, "w", driver="GTiff", crs=crs, transform=where,
                       count=bands.shape[0], height=bands.shape[1], width=bands.shape[2],
                       dtype=bands.dtype, nodata=nodata) as dst:
        dst.write(bands)
        if descriptions:
            dst.descriptions = descriptions


def make_test_data() -> Path:
    TEST_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(0)  # fixed seed: everyone gets identical files
    world = (SIZE + SHIFT_Y, SIZE + SHIFT_X)

    # 1. Land cover before, then the changes and their correct codes.
    before = np.full(world, "forest", dtype="<U6")
    before[:, 220:] = "crop"
    before[280:370, 40:170] = "water"
    after, truth = before.copy(), np.zeros(world, dtype="uint8")
    for rows, cols, surface, code in [
        (slice(60, 150), slice(60, 160), "bare", 1),    # forest cleared
        (slice(60, 130), slice(280, 380), "urban", 2),  # farmland built on: 2 beats 3
        (slice(200, 270), slice(260, 340), "bare", 3),  # farmland cleared
        (slice(320, 360), slice(280, 360), "water", 4), # water gain
        (slice(280, 310), slice(40, 170), "bare", 5),   # water loss
    ]:
        after[rows, cols], truth[rows, cols] = surface, code

    # 2. Reflectance x 10000 with some noise.
    def picture(cover):
        bands = np.zeros((len(BANDS), *world))
        for surface, values in SURFACES.items():
            bands[:, cover == surface] = np.array(values)[:, None]
        bands *= rng.normal(1.0, 0.05, bands.shape)
        return np.clip(bands * 10_000, 1, 10_000).astype("uint16")

    before_dn, after_dn = picture(before), picture(after)
    after_dn[:, 10:40, 20:80] = 0  # missing corner, like a masked cloud

    # 3. Raw pair for Member 2: same size, but NOT covering the same place.
    write("before_raw.tif", before_dn[:, :SIZE, :SIZE], grid(), 0, BANDS)
    write("after_raw.tif", after_dn[:, SHIFT_Y:, SHIFT_X:], grid(SHIFT_X, SHIFT_Y), 0, BANDS)

    # 4. Correct aligned pair for Member 3: only the area both photos cover.
    rows, cols = slice(SHIFT_Y, SIZE), slice(SHIFT_X, SIZE)
    overlap = grid(SHIFT_X, SHIFT_Y)
    pair = [dn[:, rows, cols].astype("float32") / 10_000 for dn in (before_dn, after_dn)]
    invalid = (after_dn[:, rows, cols] == 0).any(axis=0)
    for name, image in zip(("before_aligned.tif", "after_aligned.tif"), pair):
        image[:, invalid] = np.nan
        write(name, image, overlap, np.nan, BANDS)

    # 5. Correct change map for Member 4.
    change_map = truth[rows, cols].copy()
    change_map[invalid] = NODATA_CLASS
    write("change_map.tif", change_map[None], overlap, NODATA_CLASS)

    # 6. Cropland map in latitude/longitude, like the real WorldCover files.
    cover = np.vectorize(WORLDCOVER.get)(before).astype("uint8")
    height, width = world
    left, top = grid().c, grid().f
    where, new_width, new_height = calculate_default_transform(
        CRS, "EPSG:4326", width, height, left, top - height * 10, left + width * 10, top)
    lonlat = np.zeros((new_height, new_width), dtype="uint8")
    reproject(cover, lonlat, src_transform=grid(), src_crs=CRS, dst_transform=where,
              dst_crs="EPSG:4326", dst_nodata=0, resampling=Resampling.nearest)
    write("cropland.tif", lonlat[None], where, 0, crs="EPSG:4326")

    # 7. 240 labelled points, 40 per code. 12 are wrong on purpose, so the
    #    correct overall accuracy against change_map.tif is exactly 0.95.
    points = []
    for code in range(6):
        found = np.argwhere(change_map == code)
        points += [(r, c, code) for r, c in found[rng.choice(len(found), 40, replace=False)]]
    labels = [(code + 1) % 6 if i % 20 == 0 else code for i, (_, _, code) in enumerate(points)]
    xs, ys = rasterio.transform.xy(overlap, [p[0] for p in points], [p[1] for p in points])
    lons, lats = transform(CRS, "EPSG:4326", xs, ys)
    with open(TEST_DIR / "reference.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["longitude", "latitude", "category_code"])
        writer.writerows((f"{lon:.7f}", f"{lat:.7f}", label)
                         for lon, lat, label in zip(lons, lats, labels))
    return TEST_DIR


if __name__ == "__main__":
    folder = make_test_data()
    print(f"Created in {folder}:")
    for path in sorted(folder.iterdir()):
        print(" ", path.name)
