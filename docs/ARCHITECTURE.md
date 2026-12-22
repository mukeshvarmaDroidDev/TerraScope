# Architecture

How the parts of TerraScope work together.

## The big picture

```text
                       the user's browser
          map, area popup, timeline (JavaScript: Leaflet)
                              |
                     Streamlit pages (Python)
                              |
        +---------------------+----------------------+
        |                                            |
  Compare two dates                           Monthly history
  1 get images      imagery.py                1 measure months   time_series.py
  2 check images    input_checks.py           2 forecast         forecast.py
  3 align           preprocessing.py          3 test forecast    evaluate.py
  4 detect change   change_detection.py              |
  5 measure         impact_analysis.py         Forecast page
        |
  results panel and PDF report
```

`pipeline.py` runs steps 2 to 5 in order. It checks every result before the next step starts, so an error gives a clear message instead of a wrong number.

## Folders

| Folder | What is in it |
|---|---|
| `config/` | Shared names, codes, colours and limits |
| `modules/data/` | Satellite download, alignment, monthly history |
| `modules/detection/` | Change detection rules |
| `modules/analysis/` | Areas, indicators, accuracy |
| `modules/prediction/` | Forecast and its test |
| `modules/integration/` | Joins the modules, and connects to outside services |
| `modules/visualization/` | Pages, map, popup, charts, styles |
| `modules/reporting/` | PDF report |
| `static/` | Files the browser needs: Leaflet, globe, font, logo |
| `tools/` | Small programs a team member starts by hand |
| `tests/` | Automatic tests |
| `data/samples/` | One small file with real monthly numbers, so the Forecast page works without a login |
| `data/raw/`, `data/processed/`, `outputs/` | Images and results. **Not in Git** |

## What happens after "Run analysis"

1. The browser sends the drawn shape as GeoJSON.
2. `imagery.py` calculates the size, chooses the map projection (UTM) and the pixel size.
3. Both images are downloaded and cut to the drawn shape. The same area and dates are downloaded only once.
4. The farmland map of the area is read.
5. The pipeline runs.
6. Pictures are made for the map, and the popup opens.

## Why it feels fast (lazy loading)

Lazy loading means: load something only when somebody needs it.

| Part | What we do |
|---|---|
| Result tabs and forecast tabs | Only the open tab is calculated and drawn |
| PDF report and downloads | Made when the button is clicked |
| Plants, Water and Built-up pictures | Made in the background after the first pictures are on the screen |
| Timeline | Loads the photo on the screen and the next one. The old photo stays until the new one is complete |
| Small timeline pictures | Load when they come into view |
| Downloads and monthly history | Saved. A second visit opens at once |
| Clicks in the results | Run only that part of the page, not the map |

Lazy loading changes the speed, not the accuracy. The analysis always uses every pixel.

## Several visitors at the same time

- Every visitor has a private session, so nobody sees another visitor's area.
- Two visitors with the same area wait for one download (a lock).
- Every run writes to its own folder in `data/processed/`.

## Security

- No key or password is in the code or in Git. `.gitignore` blocks the usual file names.
- On a laptop, Earth Engine uses the login of `earthengine authenticate`.
- On a website, the key of a service account is in the private settings of the host.
- Error messages never contain the key.

## Main decisions and why

| Decision | Why |
|---|---|
| Streamlit | The whole team knows Python. One language for everything |
| Rules, not a trained model for change detection | We have no labelled training data, and every result can be explained |
| Sentinel-2 | Free, worldwide, every 5 days, and it has the bands we need |
| Monthly calculation on Google's side | Downloading 95 images would take very long. We only need the numbers |
| Simple statistics for the forecast | Only about 95 values per area. See [METHODS.md](METHODS.md), section 7 |
| Leaflet with our own files in `static/` | Free, needs no key, works if a script website is down |
