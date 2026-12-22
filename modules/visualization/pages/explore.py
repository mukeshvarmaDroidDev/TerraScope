"""Explore page: ready-made places to analyse.

Each function below shows one group. To add saved user analyses later, write a
show_saved_analyses() function and call it at the end of this file.
"""
from html import escape

import streamlit as st

from modules.integration.datasets import PRACTICE, PREPARED, list_study_areas
from modules.visualization import theme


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
show_prepared_areas()
show_demo()
