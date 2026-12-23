# User guide

## Compare two dates

1. Open the **Workspace**. The Earth turns and flies to India. Click to skip.
2. Search for a place, or type coordinates such as `17.78, 83.37`.
3. Draw the area. The tools are on the left: freehand, rectangle or polygon. Each side needs at least 0.1 km.
4. A popup shows sharp photos of the area. Close it to continue.
5. In the bar at the bottom, check the **Before** and **After** periods. At the start they are the last 60 days and the same days in 2019. From July to October they are April and May, because of clouds. Use the same months in both years.
6. Press **Run analysis**. It takes about one minute.

### The four choices at the bottom left

| Choice | Meaning |
|---|---|
| Draw an area | Any place in the world. The app gets the images for you |
| Prepared area | Images that are already on this computer. Good for a demo without internet. Hidden when there are none |
| Upload images | Your own two GeoTIFF files |
| Practice data | A drawn pattern to try the app. **Not a real place** |

## The area popup

| Part | What it does |
|---|---|
| Sharp photos | Photos of about 0.5 m. For looking only |
| Measured images | The Sentinel-2 images that were really used |
| Compare | Drag the line. Before is left, After is right |
| Timeline | Plays all photos of the area, oldest first. Choose a speed, or click a picture |
| Set before / Set after | Choose which side changes when you click a picture |
| Natural, Plants, Water, Built-up | Different views of the measured images |
| Coloured buttons at the bottom | Show or hide one category |
| Ruler, palette, label buttons | Measure, match the colours of the photos, show place names |

The date on a photo is the day it was really taken.

## The result

- **Summary:** total area, changed area and every category
- **Statistics:** pie chart, bar chart, table and indicators
- **Reliability:** accuracy, warnings, method and thresholds
- **Export:** PDF report and the change map as GeoTIFF (opens in QGIS)

## Forecast

1. Open **Forecast**, type any place and press **Measure this place**. The app measures a square around the middle of the place. It takes about one minute.
2. Or draw your own area in the workspace, come back, and press **Measure every month since 2019**.
   The example Rushikonda is saved and opens at once.
3. Choose Plants, Water, or Built-up or bare.

| Tab | What it shows |
|---|---|
| Month by month | Real values, then the estimate (dashed line) and the likely range (grey) |
| Year by year | January-February of every year. The easiest way to see a long change |
| Rain | Rain per month |
| How good is it? | The test on the last two years. **Always look here before you trust an estimate** |
| Data | The table, and a CSV download |

A gap in the line is a cloudy month.

## Measure the real accuracy

1. `python tools/label_points.py rushikonda`
2. Open the file it names (in `outputs/`) in Chrome.
3. For each point, decide what happened inside the yellow square. Press the number of the category, or **S** if you are not sure. Your work is saved in the browser.
4. Press **Download the labels**. Put the CSV in `data/raw/rushikonda/`. Do not rename it.
5. In the workspace, choose **Prepared area** and run the analysis. The accuracy is in **Reliability**.

Label honestly. Do not look at our result first. A real 80% is worth more than an invented 99%.

## If something goes wrong

| You see | Do this |
|---|---|
| "Live download needs one more step" | `pip install -r requirements-gee.txt` |
| Earth Engine error 403 | Sign in with the account that owns the project: `earthengine authenticate --force` |
| "could not be calculated" on the Forecast page | Start the app from a window where `GEE_PROJECT` is set |
| No images found | Choose a longer period |
| The map is empty | Check the internet |
| Old page after an update | Stop the app with Ctrl+C, start it again, and reload the page |
