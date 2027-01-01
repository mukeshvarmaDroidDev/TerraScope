# Methods

How TerraScope measures change, how it makes the forecast, and what it cannot do. Every number here comes from the code.

## 1. The satellite images

| Question | Answer |
|---|---|
| Satellite | Sentinel-2 (European Space Agency), level L2A |
| Size of one pixel | 10 m x 10 m. For areas above about 12 km the app uses larger pixels |
| Bands used | B02 blue, B03 green, B04 red, B08 near infrared, B11 shortwave infrared |
| Clouds | Cloud, cloud shadow and bad pixels are removed with the SCL layer (classes 0, 1, 3, 8, 9, 10) |
| Several images in one period | We take the **median** (middle value) of every pixel. One cloudy or strange image then has little effect |

The sharp photos in the app (Esri World Imagery) are **only for looking**. They are never used to measure.

## 2. The three indices

An index compares two bands. The result is between -1 and 1.

| Index | Formula | High value means |
|---|---|---|
| NDVI | (B08 - B04) / (B08 + B04) | Green, healthy plants |
| NDWI | (B03 - B08) / (B03 + B08) | Open water |
| NDBI | (B11 - B08) / (B11 + B08) | Buildings or bare ground |

Why it works: healthy leaves reflect much near-infrared light and absorb red light. Water absorbs near infrared. Concrete and soil reflect much shortwave infrared.

## 3. Change detection rules

File: `modules/detection/change_detection.py`. The rules are checked in this order, and the first match wins.

| Order | Category | Rule |
|---|---|---|
| 1 | Water gain (4) | NDWI was below 0 and is now 0 or more, and it rose by at least 0.15 |
| 1 | Water loss (5) | NDWI was 0 or more and is now below 0, and it fell by at least 0.15 |
| 2 | Urban expansion (2) | NDBI is 0 or more and rose by at least 0.15, NDVI is 0.30 or less, and blue / red is 0.65 or more |
| 3 | Different crop stage (3) | The pixel is in at least 10 ha of connected farmland on the ESA WorldCover 2021 map (for a small area, the land around it counts too), and NDVI changed by at least 0.20. Not counted in the total |
| 4 | Vegetation loss (1) | NDVI was 0.35 or more and fell by at least 0.20 |
| 5 | Different crop stage (3) | Vegetation loss where at least 25% of the land within 250 m and at least 50% within 1 km is farmland |
| | No change (0) | Nothing above matches |

- **Why blue / red?** Bare red soil has little blue. Buildings are greyer. This separates many of them, but not all.
- **Why rule 5?** The farmland map misses field edges and small plots, so harvested crops there looked like lost plants. With only the 250 m test, real building sites on open land in Bengaluru were hidden. The 1 km test keeps them. "Within" means a square around the pixel.
- **Uncertain pixels:** something changed but no category fits clearly. They are written as "No change" and counted separately.
- **Tiny patches:** patches smaller than 5 pixels (0.05 ha) take the category around them, because most of them are noise. This is done before anything is counted.
- **Without a farmland map**, category 3 is shown as "Not analysed" and not as 0.

## 4. Measuring the area

`area in hectares = number of pixels x pixel width x pixel height / 10,000`

One 10 m pixel is 0.01 ha. The share is `changed pixels / usable pixels`. Missing pixels are never counted as "changed" or "unchanged".

## 5. Accuracy

A person labels about 100 points without seeing our answer (`tools/label_points.py`). The app then compares:

- **Overall accuracy:** share of the labelled points that we got right.
- **Precision:** when we say "vegetation loss", how often is it true?
- **Recall:** of all real vegetation loss, how much did we find?
- **F1:** one number that combines precision and recall.

Rare categories get more points than their real share. Otherwise we would have almost no points for them. So the overall number describes the points, not the whole area.

**Until the points are labelled, the app says "Not validated".**

## 6. Monthly history

File: `modules/data/time_series.py`. For every month since January 2019, Google Earth Engine makes one median image and measures:

| Group | Rule |
|---|---|
| Water | NDWI is 0 or more |
| Plants | not water, and NDVI is 0.35 or more |
| Built-up or bare | everything else |

- `hectares = share of the clear pixels x whole area`. So a cloud does not look like a loss.
- If less than 60% of the area is clear, the month stays **empty**. We never fill it in.
- If a sea or lake is almost gone for one month only (less than 25% of the month before and after), haze or glare hid it. That month stays **empty** too. Floods stay, because they are real.
- Rain comes from CHIRPS. It is shown to help explain a month. The forecast does not use it.

It works for **any place**. There are two ways, with the same rules:

| Way | When | Difference |
|---|---|---|
| Google Earth Engine | If the app has a login for it | All images of the month, 10 m pixels, with rain |
| Open archive | Without a login, or if Earth Engine fails | The 3 clearest days of the month, 20 m pixels, without rain |

The two ways give slightly different numbers. The page always names the source.

With Earth Engine, the calculation runs on Google's computers. Only the numbers are sent to us. About 95 months took about 30 seconds for an area of 891 ha.

## 7. Forecast

File: `modules/prediction/forecast.py`.

`estimate = normal value of that calendar month + yearly trend x years ahead`

1. **Yearly trend.** Compare every January with every other January, every February with every other February, and so on. Each comparison gives a change per year. The trend is the **median** of all of them. This is called the Theil-Sen method. One strange year cannot spoil it.
2. **Normal value of a month.** Move all old values to today's level with the trend, then take the median of all Januaries, all Februaries, and so on.
3. **Likely range.** Hide each old value once and estimate it from the other years. The range is wide enough for 80% of those errors. It becomes wider for later months.

**Why not a neural network?** We have about 95 values per area. A neural network needs thousands and would learn the noise. Our method needs no training, runs at once, and everybody in the team can explain it.

## 8. Is the forecast any good?

File: `modules/prediction/evaluate.py`. We hide the last 24 months, predict them from the earlier months only, and compare with reality. We also compare with a very simple method: repeat the last known year.

Result for the saved Rushikonda area (891 ha, measured on 23 December 2026, plants):

| | Average error |
|---|---|
| Our estimate | 82.5 ha (17% of the real area) |
| Repeat the last known year | 95.2 ha |
| Our estimate, 2025 only | 23 ha |
| Our estimate, 2026 only | 150 ha |

- 54% of the real values were inside the likely range. The aim is 80%, so **the range was too narrow here**.
- The reason is 2026. Plants were far below normal: 7 of the 11 months were the lowest of all years since 2019. The rain of the year was normal (1,194 mm until November).
- The satellite shows **that** the land changed. It does not show **why**. Do not claim a reason without another source.

What this teaches: the method is useful when the land follows its past. When a real change happens, the forecast is wrong, and the large error itself is a signal that something changed.

## 9. Limits

- Changes smaller than about 10 m cannot be seen reliably.
- Bare soil and buildings look alike. Urban expansion can be too high or too low. In Rushikonda, comparison with sharp photos suggests that we count too little.
- "Built-up or bare" in the monthly history is one group for the same reason.
- Haze and thin cloud can remain after the cloud removal. One month alone proves nothing. Look at several.
- If clouds cover mostly one kind of land, the share of that month is a little wrong. Example: water in June 2021 (1 ha instead of about 16 ha).
- Different seasons look different. Always compare the same months.
- The forecast does not know plans, laws, new projects, fires or floods.
- Farmland comes from a map of 2021.

## 10. Sources

- Sentinel-2 L2A: contains modified Copernicus Sentinel data, through Google Earth Engine (`COPERNICUS/S2_SR_HARMONIZED`) or the open archive of Element 84 on AWS
- Farmland: ESA WorldCover 2021
- Rain: CHIRPS Daily, Climate Hazards Center, UC Santa Barbara (`UCSB-CHG/CHIRPS/DAILY`)
- Sharp photos: Esri World Imagery and its Wayback archive
- Streets and place search: OpenStreetMap contributors
