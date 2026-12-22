"""Methodology page: how the numbers are made. The long version is docs/METHODS.md."""
import pandas as pd
import streamlit as st

from config.settings import CLASSES, LIMITATIONS
from modules.detection import change_detection as rules


def show_table(rows: list[tuple], columns: list[str]) -> None:
    st.dataframe(pd.DataFrame(rows, columns=columns), hide_index=True, width="stretch")


st.title("Methodology", anchor=False)
st.header("How it works", anchor=False)
st.markdown("""
1. **Prepare:** both images are placed on the same grid, and cloudy pixels are left out.
2. **Detect:** each pixel is compared between the two dates and given one category.
3. **Measure:** pixels are counted and turned into hectares.
4. **Check:** if a person has labelled points, the result is compared with them.
""")

st.header("What the satellite sees", anchor=False)
st.markdown("Sentinel-2 measures light that our eyes cannot see. We compare two bands at a time. The result is between -1 and 1.")
show_table([
    ("NDVI", "(near infrared - red) / (near infrared + red)", "Green plants"),
    ("NDWI", "(green - near infrared) / (green + near infrared)", "Open water"),
    ("NDBI", "(shortwave infrared - near infrared) / (sum of both)", "Buildings or bare ground"),
], ["Index", "Formula", "A high value means"])

st.header("The rules", anchor=False)
st.markdown("They are checked from top to bottom. The first match wins. The numbers come directly from the program.")
show_table([  # taken from the detection module, so this page is always correct
    (CLASSES[4], f"NDWI rises above {rules.WATER_NDWI_THRESHOLD:g}, by at least {rules.WATER_DELTA_THRESHOLD:g}"),
    (CLASSES[5], f"NDWI falls below {rules.WATER_NDWI_THRESHOLD:g}, by at least {rules.WATER_DELTA_THRESHOLD:g}"),
    (CLASSES[2], f"NDBI rises by at least {rules.URBAN_NDBI_DELTA:g}, NDVI is at most {rules.URBAN_MAX_NDVI:g}, "
                 f"and blue / red is at least {rules.URBAN_BLUE_RED_RATIO:g}"),
    (CLASSES[3], f"Farmland on the ESA map of {rules.CROPLAND_YEAR}, and NDVI changes by at least {rules.AGRI_NDVI_DELTA:g}"),
    (CLASSES[1], f"NDVI was at least {rules.VEG_BEFORE_MIN_NDVI:g} and falls by at least {rules.VEG_LOSS_NDVI_DELTA:g}"),
], ["Category", "Rule"])
st.markdown(f"Patches smaller than {rules.MIN_PATCH_PIXELS} pixels are mostly noise. They take the category around them.")

st.header("Forecast", anchor=False)
st.markdown("""
**Estimate = normal value of that month + yearly trend.**

- The trend is the middle value of all changes between the same months of different years. One strange year cannot spoil it.
- The likely range is wide enough for 80% of the errors of the past.
- We test it: we hide the last two years, predict them, and compare with what really happened.
- Cloudy months stay empty. We never invent a value.
""")

st.header("Limitations", anchor=False)
st.markdown("\n".join(f"- {text}" for text in [*LIMITATIONS, "The forecast only continues the past. It does not know "
                                                "plans, laws, fires or floods."]))

st.header("Data sources", anchor=False)
show_table([
    ("Sentinel-2 L2A", "All measurements", "Copernicus, European Space Agency"),
    ("WorldCover 2021", "Farmland", "European Space Agency"),
    ("CHIRPS", "Rain on the Forecast page", "Climate Hazards Center, UC Santa Barbara"),
    ("World Imagery", "Sharp photos, only for looking", "Esri and its partners"),
    ("OpenStreetMap", "Street map and place search", "OpenStreetMap contributors"),
], ["Data", "Used for", "Source"])
