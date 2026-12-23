# Questions the judges may ask

Short answers in our own words. Details are in [METHODS.md](METHODS.md).

**What does TerraScope do?**
You draw an area and choose two dates. It gets free satellite images, finds what changed, measures it in hectares, and makes a report. It also shows every month since 2019 and an estimate for the next two years.

**Who needs it?**
Local government, environment groups, planners, journalists and farmers' groups. They often need an area in hectares, not only a picture.

**Google Earth already shows old images. What is new?**
Google Earth shows. TerraScope measures. It gives hectares per category, a monthly history, a tested forecast and a report.

**Is the data real?**
Yes. It is Sentinel-2 from the European Space Agency. Practice data is clearly marked and never mixed with real results.

**Which AI model do you use?**
For detection: rules with three scientific indices (NDVI, NDWI, NDBI). For the forecast: a statistical trend method (Theil-Sen). We have no trained neural network, and we say so. We have no labelled training data, and every result of our method can be explained.

**How accurate is it?**
Say only the number that the app shows in **Reliability** after the points are labelled. If it says "Not validated", say: "We have not measured it yet. We compared the result with sharp photos by eye."

**How good is the forecast?**
We hid the last two years and predicted them. For plants in Rushikonda, the average error was 82.5 ha. Repeating the last year gave 95.2 ha. In 2025 the error was only 23 ha. In 2026 it was 150 ha, because the plants fell far below normal. So it works when the land follows its past, and it warns us when it does not.

**Why did the plants fall in 2026?**
The satellite shows that it happened, not why. The rain was normal. We would need local information to explain it.

**Why is the forecast range so wide?**
Because the real values change much from year to year. A narrow range would look better but would be false.

**What if it is cloudy?**
We combine several images and take the middle value. If a month is still too cloudy, we leave it empty.

**Why do you compare January-February?**
Those months are usually clear here. The same season also avoids mistaking normal crop cycles for change.

**Can it confuse bare soil with buildings?**
Yes. This is our weakest category. We use a blue / red rule against it, and we say it openly.

**What is the smallest change you can see?**
About 10 m, one pixel. We ignore patches below 0.05 ha because most are noise.

**What are the sharp photos?**
Esri World Imagery. They help people understand the place. We never measure on them.

**Is this only for Rushikonda?**
No. Type any place in the app. The images and the numbers are made at that moment. Rushikonda is only our saved example.

**How new is the data?**
Sentinel-2 passes about every 5 days. The app shows the date of the newest image.

**Does it work outside India?**
Yes, Sentinel-2 covers almost all land. We tested mainly around Visakhapatnam.

**What does it cost?**
The images and the software are free. Earth Engine is free for non-commercial use.

**What would you do next?**
First we measure our accuracy with labelled points. Then we use those points to train a model for buildings against bare soil. After that we add more satellites, monthly alerts, and Telugu and Hindi. The full list is in the README under "Future scope".

**Why would you add more satellites?**
Each one solves a different problem. Radar satellites (Sentinel-1, and NISAR from NASA and ISRO) see through clouds and at night, so the monsoon months are no longer empty. Landsat has images since 1984, so we could show more than 40 years.

**Why do you not use them already?**
Radar pictures look very different from normal pictures, so they need their own rules and their own test. Landsat pixels are 30 m and ours are 10 m, so the two cannot simply be mixed. We wanted one satellite to work correctly first.

**Who did what?**
Every member should answer for the part they own. See the table in the README. One sentence each is enough: what my part does, how it works, and one thing it cannot do.

**Did you use AI?**
Yes. The event rules ask for openness, so say it first and simply: "We used Claude, an AI assistant, to write a large part of the code, the tests and the documents. We chose the problem and the features, set everything up, tested it and decided what stays. The results do not come from AI. They come from fixed rules that we can explain."

**What did you use that you did not write?**
Open-source libraries such as Streamlit, Leaflet and Rasterio, and free data such as Sentinel-2. The README lists all of them with their licences.
