"""Explore page: ready-made places to analyse.

Each function below shows one group. To add saved user analyses later, write a
show_saved_analyses() function and call it at the end of this file.
"""
from html import escape

import streamlit as st

from modules.integration.datasets import DRAW, PRACTICE, PREPARED, list_study_areas
from modules.visualization import theme


# Name, one fact about the place, and its centre (latitude, longitude).
PLACES = [
    ("Visakhapatnam", "A port city between hills and the sea", 17.70, 83.22),
    ("Amaravati", "The planned capital of Andhra Pradesh, on the Krishna river", 16.51, 80.52),
    ("Polavaram", "A large dam project on the Godavari river", 17.27, 81.65),
    ("Bengaluru", "A big city with many lakes", 12.94, 77.68),
]


def show_places() -> None:
    theme.section("Places to start with", "Open the map at one of these places, then draw your own area.")
    columns = st.columns(2, gap="large")
    for number, (name, text, lat, lon) in enumerate(PLACES):
        with columns[number % 2], st.container(key=f"place_{number}"):
            left, right = st.columns([3, 1], vertical_alignment="center")
            left.html(f'<div class="ts-place"><b>{name}</b><p>{text}</p></div>')
            if right.button("Open map", key=f"open_place_{number}", width="stretch"):
                st.session_state["focus"] = {"id": "place " + name,
                                             "bounds": [[lat - 0.06, lon - 0.06], [lat + 0.06, lon + 0.06]]}
                st.session_state.pop("analysis", None)
                st.session_state.pop("aoi", None)
                open_analysis(DRAW)


def open_analysis(image_source: str, area: str | None = None) -> None:
    st.session_state["image_source"] = image_source
    if area:
        st.session_state["study_area"] = area
    st.switch_page(theme.WORKSPACE)


def show_prepared_areas() -> None:
    theme.section("Study areas", "Places with satellite images that are ready to analyse.")
    areas = list_study_areas()
    if not areas:
        st.info("No study areas have been added yet. You can try the demo below, or draw "
                "your own area in the workspace.")
    for number, (name, area) in enumerate(areas.items()):
        with st.container(border=True):
            left, right = st.columns([4, 1], vertical_alignment="center")
            first, last = area["images"][0]["label"], area["images"][-1]["label"]
            left.html(f"<b>{escape(name)}</b><br>{len(area['images'])} images, from {first} to {last}. "
                      f"Source: {escape(area['source'])}")
            if right.button("Analyse this area", key=f"area_{number}"):
                open_analysis(PREPARED, name)


def show_demo() -> None:
    theme.section("Demo", "Try every feature without satellite images.")
    with st.container(border=True):
        st.html(f'<div class="ts-demo">{theme.DEMO_LABEL}<small>A drawn test pattern, not a satellite '
                "image.</small></div>")
        if st.button("Open the demo", key="open_demo"):
            open_analysis(PRACTICE)


st.title("Explore", anchor=False)
show_places()
show_prepared_areas()
show_demo()
