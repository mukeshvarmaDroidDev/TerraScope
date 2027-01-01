# Changelog

Newest first.

## 1 January 2027: clearer pictures

- The changes now lie half see-through on the sharp map. Before, the Sentinel-2 photo covered the map, and a small area looked blurred
- Before, After and Compare still show the Sentinel-2 photos, drawn more smoothly for small areas. Their detail is 10 x 10 metres, and the page says so
- Phones and other sharp screens load the map photo with twice the detail

## 1 January 2027: small areas

- An area smaller than about 10 ha stopped with "size must be smaller than size of image". Areas down to 0.1 x 0.1 km now work
- For an area under 2 km wide, the farmland map around it is read too, so a small area inside a large field is still seen as farmland
- Sizes below 1 are shown with two decimals

## 1 January 2027: one main website

- The Streamlit address now points to the new website. The first version still opens from there, and when it is started on a computer

## 1 January 2027: example, link preview and field edges

- "See an example" on the home page opens a finished analysis of Rushikonda at once, with its monthly chart and PDF report. It is a real result, saved in `frontend/public/example`
- On a phone the result is directly below the map, and buttons are easier to touch
- When the free server is asleep, the map says so and continues by itself
- New look: a bar with the logo and the pages, a round Earth that flies to India, place names, and the area and dates below the map
- An area that is too large for a useful result is refused with a clear message
- New address: https://terrascope-india.onrender.com. The pages are on a static site that never sleeps
- The place search runs in the visitor's browser, because OpenStreetMap did not answer the shared server any more
- A short break in the internet connection no longer stops a running analysis
- A shared link shows a picture and a title
- "Copy link" gives a link that opens the same area and dates for somebody else
- Month by month: a month in which the sea or a lake is gone is now left empty. At Rushikonda, July 2024 showed 7 ha of water instead of about 210 ha
- Lost plants beside fields are now shown with the crops and not counted as vegetation loss, because the farmland map misses field edges. In the farming area near Nidadavole, vegetation loss went from 13.7 ha to 3.7 ha
- Checked on nine other saved areas, some of them overlapping: real building sites on open land in Bengaluru are still reported, and no city or coast result changed
- Known weakness: real clearing beside farmland can now be shown as crops. The accuracy has still not been measured

## 31 December 2026: online, with a home page

- The new website is online at https://terrascope-5qwx.onrender.com
- A home page explains what TerraScope does, with a real example that visitors can drag. The map is at `/#map`
- Crops are shown separately and no longer counted as change. In a farming area near Nidadavole, 36% of the land was reported as changed, but the fields were only harvested in one image and growing in the other
- Farmland patches smaller than 10 ha are ignored, because the farmland map also marks patches inside cities
- Browsers always ask for the newest page, so visitors do not see an old version after an update
- One `Dockerfile` builds the website and the API. The online server deletes old image folders and refuses new work when it is busy

## 30 December 2026: compare, history and report in the new website

- Compare: drag a line over the map to see the image before and after
- Month by month: a chart of plants, water and other land since 2019
- Download the PDF report, and show or hide each type of change
- The area is locked while a result is shown, so moving the map no longer removes the result
- A drawn line with no area inside is refused with a clear message
- Results are on the right side of the map. On a phone they are below it
- **Wrong result fixed:** open sea could be reported as urban expansion. In one coastal area this was 23% of the whole area. Older results near the sea should be run again
- Log in with Google, save a place and open it again. The new table `saved_places` lets everybody see only their own places

## 29 December 2026: new website and API (in development)

- New API (FastAPI, folder `backend`) and new website (React, folder `frontend`). The Streamlit app still works as before
- Search for a place, draw a rectangle or a free shape, and see its size
- Run analysis: the API works in the background and reports each step. The website shows the before image, the after image and the changes in hectares
- The detection method did not change. Its accuracy has not been measured yet
- Running analyses are kept in memory, so they are lost when the API restarts

## 26 December 2026: phase 0, safety

- Every library has a fixed version in `requirements.txt`, so an update cannot break the app by surprise
- Removed OpenCV and GeoPandas. No code used them

## 23 December 2026: sign-in and saved analyses (optional)

- New page "My analyses": sign in with Google, see saved results, open them again, or delete them. It also lists the areas the user looked at recently. The top bar of every page shows the account, or Log in / Sign up. Guests see a sign-in window after five seconds, once per visit
- The results are saved in Supabase (PostgreSQL). Images are not saved there
- Without the keys the page is hidden and the app works as before. Guests can use everything else
- If the database does not answer, the analysis still works
- New Privacy page, linked at the bottom of the pages

## 23 December 2026: run button and event rules

- The area popup has its own "Run analysis" button. Before, the popup covered the button
- On the public website the bar is higher, so the badge of Streamlit no longer covers the buttons
- Three choices under "Images" are shown one below the other, so no text overlaps
- README: problem statement, team, use of AI tools, open-source software and data

## 23 December 2026: map fixes

- Practice data no longer moves the map to the sea. It is shown without a background map, and the map returns to the old place afterwards
- Where the map service has no photo at a close zoom, a coarser photo is shown, not "Map data not yet available". This also repairs Terrain at close zoom
- "Prepared area" and "Study areas" are hidden when there are none, for example online
- The practice window no longer says that its images come from Sentinel-2
- These changes are only for the display. No measurement changed
- Future scope added to the README, the About page and the judge questions

## 23 December 2026: new logo

- Binoculars: land in one lens, satellite measurement in the other. In the top bar and the browser tab

## 23 December 2026: sharper pictures

- Sharp photos use the next finer map pieces, so they are crisp on high-resolution screens. Failed pieces are loaded again
- "Satellite images of my area" are 1000 pixels instead of 220. The 6 clearest per period are shown
- Timeline pictures have more detail, and the popup says when a photo is still loading
- These changes are only for looking. No measurement changed

## 23 December 2026: live data for any place

- Forecast page: search any place and measure every month since 2019. Rushikonda is now only an example
- Monthly history also works from the open archive, so it needs no login. Earth Engine is used first if there is a login
- The first dates are the last 60 days and the same days in 2019
- The date of the newest satellite image is shown
- `earthengine-api` is in `requirements.txt`, so the online app can use a service account

## 23 December 2026: forecast, faster loading, documentation

**New**
- Forecast page: every month since 2019, two-year estimate, likely range, and a test on hidden months
- `modules/data/time_series.py`, `modules/prediction/forecast.py`, `modules/prediction/evaluate.py`
- `data/samples/rushikonda_monthly.csv`: 95 months of real measurements. September 2023 is empty because of clouds
- `tools/label_points.py`: a page to label points and measure the real accuracy
- `tools/save_history.py`: measures the saved example again
- Documentation: methods, architecture, user guide, deployment, judge questions, this file
- Complete Methodology and About pages

**Changed**
- Timeline pictures are larger and stand out more
- Lazy loading for tabs, PDF, index pictures, timeline and small pictures. See [ARCHITECTURE.md](ARCHITECTURE.md)
- `modules/detection/change_detection.py` (Member 3): patches below 5 pixels are removed. **Old results change.** Rushikonda, January-February 2019 to 2026: vegetation loss 365.3 to 336.4 ha, urban expansion 44.0 to 20.3 ha, total change 7.64% to 6.64%

## 22 and 23 December 2026: new workspace

- Full-screen map, opening flight to India, freehand drawing, place search
- Area popup with compare line and timeline of sharp photos with real dates
- Images without a login (open archive), automatic farmland map
- Safe use by several visitors at the same time

## 22 December 2026: first complete version

- Project structure and integration contract
- Pipeline, dashboard, PDF report, input checks (Member 1)
- Earth Engine download and alignment (Member 2)
- Change detection (Member 3)
- Areas, indicators and validation (Member 4)
