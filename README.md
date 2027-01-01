# TerraScope

<img src="static/logo_mark.png" alt="TerraScope logo: binoculars with land in one lens and satellite measurement in the other" width="120">

**Try it: https://terrascope-india.onrender.com** (the first analysis can take a minute longer, because the free server sleeps)

**No time? [See a finished example](https://terrascope-india.onrender.com/#example)**

Draw any area on a satellite map, choose two dates, and see what changed on the land, in hectares.

| 2019 | 2026 | What TerraScope found |
|---|---|---|
| ![Rushikonda in 2019](frontend/public/example_before.webp) | ![Rushikonda in 2026](frontend/public/example_after.webp) | ![The changes on the map](docs/images/example_changes.webp) |

Rushikonda, Visakhapatnam. Red: vegetation loss. Purple: urban expansion. Blue and green: water gain and loss. Contains modified Copernicus Sentinel data (2019, 2026).

## What it does

![The TerraScope map with a finished result: 105.9 hectares changed near Rushikonda](docs/images/website.jpg)

- Finds the clearest Sentinel-2 images for both dates and removes clouds
- Detects five kinds of change and measures each one
- Compares both images with a line that you drag over the map
- Shows every month since 2019 in a chart
- Copies a link that opens the same area and dates for somebody else
- Works on a phone
- Makes a PDF report with the image dates and the limits of the result
- Saves places for users who log in with Google. Database rules let everybody see only their own places

**Built with** React, TypeScript, MapLibre and Vite for the website, Python and FastAPI for the API, Rasterio and NumPy for the images, Supabase (PostgreSQL) for accounts, and Docker for hosting.

**Accuracy has not been measured yet.** Every result is an estimate. The images have squares of 10 x 10 metres, so single houses are too small to see.

## Project

| | |
|---|---|
| Problem statement | Satellite image-based land transformation detection |
| Event | IGNITE, 25-hour hackathon, Raghu Engineering College, 22-23 December 2026 |
| Team | Habibis |
| Members | Vegi Thanush (team leader), Mukesh Varma, Kotyada Akhil, Konathala Hari Preeth |

TerraScope compares two satellite images of the same place from different dates. It shows what changed on the land, measures the area in hectares, and gives simple environmental indicators.

It looks for five changes: vegetation loss, urban expansion, agricultural change, water gain and water loss. It also shows every month since 2019 and an estimate for the next two years, with an honest test of that estimate.

## Documentation

| Read this | To learn |
|---|---|
| [User guide](docs/USER_GUIDE.md) | How to use every part of the app |
| [Methods](docs/METHODS.md) | How change and forecast are calculated, the test results, and the limits |
| [Architecture](docs/ARCHITECTURE.md) | How the code is built and why |
| [Deployment](docs/DEPLOYMENT.md) | How to put the app online |
| [Judge questions](docs/JUDGE_QUESTIONS.md) | Short answers for the presentation |
| [Integration contract](docs/INTEGRATION_CONTRACT.md) | Exact function names and return values |
| [Changelog](docs/CHANGELOG.md) | What changed and when |
| [Team guide (PDF)](docs/TerraScope_Team_Guide.pdf) | The first design choices. Written before the map workspace and the forecast |

## Setup

You need Python 3.11 or 3.12, and Git.

**macOS**

```bash
git clone https://github.com/mukeshvarmaDroidDev/TerraScope.git
cd TerraScope
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Windows (PowerShell)**

```powershell
git clone https://github.com/mukeshvarmaDroidDev/TerraScope.git
cd TerraScope
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If Windows blocks the activate command, run `Set-ExecutionPolicy -Scope Process Bypass` in the same window and try again.

## Run

Run these from the project folder, with the environment active.

| Task | Command |
|---|---|
| Start the app | `python -m streamlit run app.py` |
| Run all tests | `python -m pytest` |
| Create practice files | `python tests/make_test_data.py` |
| Label points for the real accuracy | `python tools/label_points.py rushikonda` |
| Measure the saved forecast example again | `python tools/save_history.py` |

### The new website (React and FastAPI)

You also need Node.js 22 or newer. Use two terminals:

```bash
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.app.main:app --reload     # terminal 1, from the project folder
```

```bash
cd frontend
npm install
npm run dev                                         # terminal 2, then open http://localhost:5173
```

The Google login needs `VITE_SUPABASE_URL` and `VITE_SUPABASE_KEY` (the public key) in `frontend/.env.local`. Without them, everything else works.

### The first version (Streamlit)

It is still online at https://terrascope-india.streamlit.app/?old=1. The app opens in the **Workspace**: find a place, draw an area on the map, choose two date ranges and press **Run analysis**.

To try the app without satellite images, choose **Practice data** and press **Run analysis**. Practice data is a drawn pattern, not a satellite image. Reports made from it are marked "TEST REPORT".

## Live download from Google Earth Engine

Optional. Without it, the app uses the open archive. Only the computer that runs the app needs this. You need a Google Cloud project that is registered for Earth Engine.

```bash
pip install -r requirements-gee.txt
earthengine authenticate
export GEE_PROJECT=your-project-id          # macOS
$env:GEE_PROJECT = "your-project-id"        # Windows PowerShell
```

Then start the app from the same window. Never put the project login or keys in Git. Each side of a drawn area needs at least 0.1 km. There is no upper limit, but above about 12 km the app uses pixels larger than 10 m, because Earth Engine sends at most 32 MB at once.

**Check available images** needs no login. It uses the public Earth Search catalogue. Place search uses OpenStreetMap Nominatim, which allows one search per second for the whole app ([policy](https://operations.osmfoundation.org/policies/nominatim/)).

## Add real images yourself

Images are not stored in Git. Put them in this layout and the app will find them:

```text
data/raw/<area>/2019-01-01_2019-02-28.tif               earlier image, <start>_<end>
data/raw/<area>/2024-01-01_2024-02-28.tif               later image
data/raw/<area>/area.json                               optional: {"name": "...", "source": "..."}
data/raw/<area>/cropland.tif                            optional: ESA WorldCover map
data/raw/<area>/reference_2019-01-01_2024-01-01.csv     optional: hand-labelled points
```

Each image must be:

- A GeoTIFF with a map location
- In the band order B02, B03, B04, B08, B11 (Sentinel-2)
- Reflectance x 10000 as whole numbers, or 0 to 1 as decimals
- At most 1500 x 1500 pixels (15 x 15 km)

Use the same months in both years. Otherwise normal crop cycles look like land change.

## How it works

```text
two images -> check -> align -> detect changes -> measure -> dashboard and PDF report
monthly satellite measurements -> forecast -> test on hidden months -> Forecast page
```

| File | Purpose | Owner |
|---|---|---|
| `app.py` | Starts the app and handles the user's choices | Member 1 |
| `config/settings.py` | Shared names, codes, colours and limits | Member 1 |
| `modules/integration/pipeline.py` | Runs every step in order and checks each result | Member 1 |
| `modules/integration/input_checks.py` | Finds unusable images before the analysis starts | Member 1 |
| `modules/integration/accounts.py` | Sign-in and saved analyses (optional, Supabase) | Member 1 |
| `modules/integration/open_archive.py` | Images without a login, exact previews, farmland map | Member 1 |
| `modules/integration/imagery.py` | Place search, image list and the link to Earth Engine | Member 1 |
| `modules/integration/datasets.py` | Finds the study areas in `data/raw/` | Member 1 |
| `modules/integration/placeholders.py` | Temporary stand-ins for unfinished modules | Member 1 |
| `modules/visualization/pages/` | One file per page. `workspace.py` is the main one | Member 1 |
| `modules/visualization/workspace_map.*` | The interactive map (Leaflet) | Member 1 |
| `modules/visualization/area_viewer.js` | The popup of the selected area: compare, timeline, views | Member 1 |
| `static/globe.js` | The turning Earth on the homepage and at the start of the workspace | Member 1 |
| `modules/visualization/dashboard.py` | The results panel | Member 1 |
| `modules/visualization/theme.py`, `images.py` | Design system and pictures | Member 1 |
| `modules/reporting/report_generator.py` | PDF report | Member 1 |
| `modules/data/gee_acquisition.py`, `preprocessing.py` | Satellite download and alignment | Member 2 |
| `modules/data/time_series.py` | Monthly history | Member 1 |
| `modules/prediction/` | Forecast and its test | Member 1 |
| `tools/` | Point labelling and the saved forecast example | Member 1 |
| `modules/detection/change_detection.py` | Change detection | Member 3 |
| `modules/analysis/impact_analysis.py` | Areas, indicators and accuracy | Member 4 |

**Project status** on the About page shows which modules are connected. While a module is missing, a placeholder is used and its output is not real.

## Common problems

| Problem | What to do |
|---|---|
| `No module named ...` | Activate the environment, then run `pip install -r requirements.txt` again |
| `No module named config` | Run the command from the project folder |
| "no map location" | Use the original GeoTIFF, not a screenshot or converted image |
| "too large" | Export a smaller area |
| "different places" | Choose two images of the same area |
| The background map is empty | Check the internet, or choose "No background" in the Layers panel |
| The disk is filling up | Each run can use about 90 MB. Delete old run folders in `data/processed/` |

## Limitations

- Changes smaller than about 10 m cannot be seen reliably.
- Bare soil and buildings look alike, so urban expansion may be too high or too low.
- Images from different seasons can show normal crop cycles as change.
- Real clearing beside or on farmland can be shown as crops. Open land inside a city can be marked as farmland by the farmland map.
- The app shows what changed, not why.
- Environmental indicators are estimates, not field measurements.
- Without hand-labelled points, the accuracy is unknown and shown as "Not validated".
- The forecast only continues the past. It does not know plans, laws, fires or floods.

## Future scope

These are plans. None of them is part of the app today. Each step removes one of the limits above.

| Today | Next step | What it gives |
|---|---|---|
| Accuracy is not measured | People label about 100 points in several places | A real percentage for each category |
| Bare soil looks like buildings | Train a model with those labelled points | More reliable urban expansion |
| Clouds hide the land in the monsoon | Add radar satellites: Sentinel-1 and NISAR (NASA and ISRO) | They see through clouds, day and night |
| Our images start in 2017 | Add the Landsat satellites (30 m pixels) | More than 40 years of history, since 1984 |
| You must open the app to notice a change | Check chosen areas every month by itself | An alert when a month is far below normal |
| The app is only in English | Add Telugu and Hindi | Useful for village and district offices |

## Who did what

| Member | Part |
|---|---|
| Vegi Thanush, team leader | Satellite data and image alignment (`modules/data/`) |
| Mukesh Varma | App, integration, report and forecast |
| Kotyada Akhil | Change detection (`modules/detection/`) |
| Konathala Hari Preeth | Areas, indicators and accuracy (`modules/analysis/`) |

## Use of AI tools

We used an AI assistant, mainly Claude by Anthropic, and we say so openly.

- **What the AI did:** it wrote a large part of the code, the tests, the documentation and the slides, and it helped us to find errors.
- **What the team did:** we chose the problem, the features, the design and the places. We divided the work, set up Earth Engine, GitHub and the website, tested the app and reported what was wrong.
- **What the AI does not do:** no result comes from an AI model. The app uses fixed rules and statistics. No satellite image and no number is generated by AI.

## Open-source software and data

We did not write these. We use them under their licences, with thanks.

| Used for | Name | Licence |
|---|---|---|
| Website | Streamlit | Apache 2.0 |
| Map and drawing | Leaflet, Leaflet-Geoman | BSD 2-Clause, MIT |
| Satellite images | Google Earth Engine Python API | Apache 2.0 |
| Image files and maps | Rasterio, pyproj | BSD 3-Clause, MIT |
| Calculation | NumPy, pandas | BSD 3-Clause, BSD 3-Clause |
| Charts and PDF | Plotly, ReportLab, pypdfium2 | MIT, BSD, BSD 3-Clause / Apache 2.0 |
| Downloads | Requests, certifi | Apache 2.0, MPL 2.0 |
| Sign-in (optional) | Authlib, HTTPX | BSD 3-Clause |
| Tests | pytest | MIT |
| Heading font | Schibsted Grotesk | SIL Open Font License |

| Data | Source |
|---|---|
| Satellite images | Contains modified Copernicus Sentinel data, through Google Earth Engine and the Element 84 open archive |
| Farmland | ESA WorldCover 2021 |
| Rain | CHIRPS, Climate Hazards Center, UC Santa Barbara |
| Sharp photos (only for looking) | Esri World Imagery, Maxar, Vantor |
| Streets and place search | OpenStreetMap contributors |
| Earth on the home page | NASA Blue Marble |

The licence texts of the files in `static/` are in the same folder.
