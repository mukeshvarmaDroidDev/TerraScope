"""Homepage. It works even when no team module is connected."""
from base64 import b64encode
from pathlib import Path

import numpy as np
import streamlit as st

from config.settings import APP_TITLE, CHANGE_CLASS_IDS, CLASSES, NODATA_CLASS
from modules.integration.datasets import PRACTICE, practice_files
from modules.integration.pipeline import load_function
from modules.reporting.report_generator import format_area, format_indicator
from modules.visualization import images, theme

CAPABILITIES = [
    ("Draw any area", "Search for a place and draw a rectangle or polygon on the satellite map."),
    ("Slide between dates", "Move a line across the map to see the land before and after."),
    ("Measure the change", "Read the affected area in hectares and as a share of the land."),
    ("Understand it", "See vegetation loss, urban growth and water change as simple indicators."),
    ("Know its limits", "Every result says what is uncertain and whether it was checked."),
    ("Share it", "Download a PDF report and the change map."),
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


FACTS = [
    ("Satellite", "Sentinel-2, free for everyone"),
    ("Detail", "One pixel is 10 x 10 metres"),
    ("Categories", "Five kinds of change"),
    ("Result", "Map, hectares and a PDF report"),
]
# For the small pixel pictures: colours of the land before and after.
LAND = {0: ("#4f7a3a", "#4f7a3a"), 1: ("#2f6b34", "#b08a5b"), 2: ("#7d9455", "#9aa0a6"),
        3: ("#a8a045", "#6f8f3f"), 4: ("#a58d62", "#235f94"), 5: ("#235f94", "#b59d74")}


def show_hero() -> None:
    with st.container(key="hero"):
        with st.container(key="hero_earth"):
            earth = Path(__file__).resolve().parent.parent / "earth.html"
            st.iframe(earth.read_text(encoding="utf-8"), height=600)
        with st.container(key="hero_text"):
            st.title("See How Our Land Is Changing.", anchor=False)
            st.markdown("Pick any place on Earth and two dates. TerraScope compares the satellite "
                        "images and shows what changed, where, and how much.")
            with st.container(key="hero_start", width="content"):
                st.page_link(theme.WORKSPACE, label="Start Exploring")
            links = [(theme.WORKSPACE, "Workspace", "Draw an area and run an analysis"),
                     (theme.EXPLORE, "Explore", "Places to start with"),
                     (theme.METHODOLOGY, "How it works", "From two images to one answer")]
            for number, (column, (page, label, text)) in enumerate(zip(st.columns(3, gap="medium"), links)):
                with column, st.container(key=f"hero_link_{number}"):
                    st.html(f"<small>{text}</small>")
                    with st.container(key=f"go_{number}"):
                        st.page_link(page, label=label, icon=":material/arrow_forward:")


def show_introduction() -> None:
    with st.container(key="band_light_intro"):
        facts = "".join(f"<div><dt>{name}</dt><dd>{text}</dd></div>" for name, text in FACTS)
        st.html('<div class="ts-lead"><div><h2>Two images. One clear answer.</h2><p>Forests are cleared, '
                "cities grow and lakes shrink. Satellites photograph all of it every few days, but the images "
                f"are hard to read. {APP_TITLE} turns them into a map and numbers that anyone can "
                f'understand.</p></div><dl class="ts-facts">{facts}</dl></div>')
        st.html('<div class="ts-grid">' + "".join(
            f'<div class="ts-item"><h3>{title}</h3><p>{text}</p></div>'
            for title, text in CAPABILITIES) + "</div>")


def pixel_picture(class_id: int) -> str:
    """A small drawing of 16 x 9 pixels, where a patch in the middle changes. Not real data."""
    random = np.random.default_rng(class_id)
    rows, columns = np.mgrid[0:9, 0:16]
    patch = ((columns - 8) / 5.6) ** 2 + ((rows - 4) / 3.4) ** 2 + random.normal(0, 0.16, rows.shape) < 1
    shade = random.uniform(0, 0.24, rows.shape)

    def squares(color, where):
        return "".join(f'<path d="M{x} {y}h1.03v1.03h-1.03z" fill="{color}"/>'
                       f'<path d="M{x} {y}h1.03v1.03h-1.03z" fill-opacity="{shade[y, x]:.2f}"/>'
                       for y, x in zip(rows[where], columns[where]))

    before, after = LAND[class_id]
    base = squares(before if class_id != 5 else "#7d9455", ~patch) + squares(before, patch)

    def picture(shapes, name):
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 9">{shapes}</svg>'
        return f'<img class="{name}" alt="" src="data:image/svg+xml;base64,{b64encode(svg.encode()).decode()}">'

    return "<div>" + picture(base, "before") + (picture(squares(after, patch), "after") if class_id else "") + "</div>"


def show_categories() -> None:
    with st.container(key="band_dark_categories"):
        theme.section("Every pixel tells what happened", "TerraScope gives each pixel exactly one of these categories.")
        st.html('<div class="ts-classes">' + "".join(
            f'<div class="ts-class">{pixel_picture(class_id)}<b>{theme.color_dot(class_id)}</b>'
            f"<p>{text}</p></div>" for class_id, text in CATEGORY_TEXT.items()) + "</div>")
        st.html(f'<p class="ts-note">{theme.color_dot(NODATA_CLASS)}: pixels hidden by cloud or missing from an '
                "image. They are left out of all area calculations. The pictures above are drawings.</p>")


def show_steps() -> None:
    with st.container(key="band_light_steps"):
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
    with st.container(key="band_dark_preview"):
        theme.section("What you receive", "An example of the results for one area.")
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


def show_call_to_action() -> None:
    with st.container(key="band_dark_end"):
        st.header("Ready to Explore What's Changing?", anchor=False)
        with st.container(key="cta_start", width="content"):
            st.page_link(theme.WORKSPACE, label="Start Your Analysis")


theme.use_full_width()
show_hero()
show_introduction()
show_categories()
show_steps()
show_preview()
show_call_to_action()
