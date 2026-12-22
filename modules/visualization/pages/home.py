"""Homepage. It works even when no team module is connected."""
from pathlib import Path

import numpy as np
import streamlit as st

from config.settings import APP_TITLE, CHANGE_CLASS_IDS, CLASSES, NODATA_CLASS
from modules.integration.datasets import PRACTICE, practice_files
from modules.integration.pipeline import load_function
from modules.reporting.report_generator import format_area, format_indicator
from modules.visualization import images, theme

CAPABILITIES = [
    ("compare", "Satellite image comparison", "Compare imagery from two different dates."),
    ("layers", "Land transformation detection",
     "Identify changes in vegetation, urban areas, agriculture and water bodies."),
    ("map", "Geographic visualisation", "Explore detected changes on interactive maps."),
    ("square_foot", "Area analysis", "Calculate affected areas in hectares and percentages."),
    ("eco", "Environmental insights",
     "Understand vegetation loss, urban expansion and water changes through measurable indicators."),
    ("description", "Downloadable reports", "Get a structured PDF report with your analysis results."),
]
CATEGORY_TEXT = {
    0: "The land looks the same on both dates.",
    1: "Forest or other plants were cleared.",
    2: "Land became buildings or roads.",
    3: "Farmland changed in a lasting way.",
    4: "Land became water, such as a new reservoir.",
    5: "Water became land, such as a shrinking lake.",
}
STEPS = [
    ("Select", "Choose an area and satellite imagery from two dates."),
    ("Prepare", "The images are aligned, so each pixel shows the same spot."),
    ("Detect", "Each pixel is compared and given one change category."),
    ("Measure", "Affected areas are calculated and turned into insights."),
]
REASONS = [
    "Makes satellite analysis easier to understand",
    "Turns satellite data into clear, readable results",
    "Combines maps and numbers in one place",
    "Provides reports you can download and share",
    "Shows its limitations and whether results were validated",
]


def show_hero() -> None:
    with st.container(key="hero"):
        left, right = st.columns([1.05, 1], gap="medium", vertical_alignment="center")
        with left, st.container(key="hero_text"):
            st.title("See How Our Land Is Changing.", anchor=False)
            st.markdown("Turn satellite imagery into meaningful insights. Detect land transformations, "
                        "measure affected areas, and understand environmental changes across different "
                        "time periods.")
            with st.container(horizontal=True, gap="small"):
                with st.container(key="hero_start", width="content"):
                    st.page_link(theme.WORKSPACE, label="Start Exploring")
                with st.container(key="hero_how", width="content"):
                    st.page_link(theme.METHODOLOGY, label="Explore How It Works")
        with right:
            earth = Path(__file__).resolve().parent.parent / "earth.html"
            st.iframe(earth.read_text(encoding="utf-8"), height=480)


def show_capabilities() -> None:
    theme.section(f"What {APP_TITLE} gives you",
                  "Everything you need to go from two satellite images to a clear answer.")
    st.html('<div class="ts-grid">' + "".join(
        f'<div class="ts-item">{theme.icon(icon)}<h3>{title}</h3><p>{text}</p></div>'
        for icon, title, text in CAPABILITIES) + "</div>")


def show_categories() -> None:
    theme.section("What it can detect", "Every pixel is given exactly one of these six categories.")
    st.html('<div class="ts-classes">' + "".join(
        f'<div class="ts-class"><i style="background:{theme.class_color(class_id)}"></i>'
        f"<b>{CLASSES[class_id]}</b><p>{text}</p></div>" for class_id, text in CATEGORY_TEXT.items())
        + f'</div><p class="ts-note">{theme.color_dot(NODATA_CLASS)}: pixels hidden by cloud or missing '
        "from an image. They are left out of all area calculations.</p>")


def show_steps() -> None:
    theme.section("How it works")
    st.html('<ol class="ts-steps">' + "".join(
        f'<li class="ts-step"><span>{number}</span><h3>{title}</h3><p>{text}</p></li>'
        for number, (title, text) in enumerate(STEPS, 1)) + "</ol>")


@st.cache_data(show_spinner="Preparing the demo")
def load_demo() -> dict:
    """Pictures and numbers for the preview, made from our synthetic practice files.

    The map is the known answer that belongs to the drawn pattern. It does not
    come from change detection, so the preview works before Member 3's module
    exists. The numbers are calculated from that map by the analysis function.
    """
    files = practice_files()
    before, after = images.read_rgb_pair(files["before"], files["after"])
    class_map = images.read_class_map(files["change_map"])

    # Colours on a pale background, so that unchanged land stays quiet.
    overlay = images.color_overlay(class_map, CHANGE_CLASS_IDS)
    picture = np.full((*class_map.shape, 3), 232, dtype="uint8")
    picture[overlay[..., 3] == 255] = overlay[..., :3][overlay[..., 3] == 255]
    picture[class_map == NODATA_CLASS] = 150

    analyze, _ = load_function("analyze_changes")
    return {"before": before, "after": after, "map": picture, "analysis": analyze(files["change_map"])}


def show_preview() -> None:
    theme.section("What you receive", "An example of the results for one area.")
    with st.container(key="preview"):
        st.html(f'<div class="ts-demo">{theme.DEMO_LABEL}<small>These images are a drawn test pattern, '
                "and the map shows its known answer. They are not satellite images or detection "
                "results.</small></div>")
        try:
            demo = load_demo()
        except Exception:  # the homepage must open even if the demo cannot be made
            st.info("The demo preview is not available right now. The rest of the app still works.")
            return

        for column, key, caption in zip(st.columns(3), ("before", "after", "map"),
                                        ("Before", "After", "Change map")):
            column.image(demo[key], caption=caption, width="stretch")

        result = {"analysis": demo["analysis"], "changes": {"skipped_categories": []}}
        left, right = st.columns([1.15, 1], gap="large")
        rows = "".join(f"<tr><th scope='row'>{theme.color_dot(c)}</th><td>{format_area(result, c)}</td></tr>"
                       for c in CHANGE_CLASS_IDS)
        left.html(f'<table class="ts-rows">{rows}<tr><th scope="row"><b>Total changed</b></th>'
                  f"<td>{demo['analysis']['total_changed_ha']:,.1f} ha</td></tr></table>")
        indicators = "".join("<tr><th scope='row'>{}</th><td>{}</td></tr>".format(*format_indicator(item))
                             for item in demo["analysis"]["indicators"][:5])
        right.html(f'<table class="ts-rows">{indicators}</table>')
        if right.button("Try the demo in the app", icon=":material/science:"):
            st.session_state["image_source"] = PRACTICE
            st.switch_page(theme.WORKSPACE)


def show_reasons() -> None:
    st.html(f'<div class="ts-why"><h2>Why {APP_TITLE}?</h2><ul>' + "".join(
        f"<li>{theme.icon('check')}<span>{reason}</span></li>" for reason in REASONS) + "</ul></div>")


def show_call_to_action() -> None:
    with st.container(key="cta"):
        st.header("Ready to Explore What's Changing?", anchor=False)
        st.markdown("Bring two satellite images of the same place, or start with the demo.")
        with st.container(key="cta_start", width="content"):
            st.page_link(theme.WORKSPACE, label="Start Your Analysis")


show_hero()
show_capabilities()
show_categories()
show_steps()
show_preview()
show_reasons()
show_call_to_action()
