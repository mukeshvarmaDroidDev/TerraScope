"""Workspace: choose a place and dates on the map, run the pipeline, see the results."""
from datetime import date, datetime

import streamlit as st

from config.settings import BANDS, PROCESSED_DIR
from modules.integration import imagery
from modules.integration.datasets import (DRAW, PRACTICE, PREPARED, UPLOAD, find_reference,
                                          list_study_areas, period_label, practice_files)
from modules.integration.imagery import ImageryError
from modules.integration.pipeline import PipelineError, run_pipeline
from modules.visualization import images, theme
from modules.visualization.dashboard import load_report, show_results
from modules.visualization.workspace_map import show_map

FIRST_IMAGE = date(2017, 3, 28)  # first day of the Sentinel-2 collection we use

# Reading pictures again on every click would be slow. A run never changes, so cache them.
load_map_layers = st.cache_data(images.map_layers, max_entries=5, show_spinner="Drawing the map")

# Each choose_... function below returns the same dictionary, called "selection":
#   ready      True when the user has chosen everything
#   inputs     arguments for run_pipeline()
#   context    names, dates and source, shown with the results
#   preview    an image whose area the map should show before the run (optional)
#   geometry   the drawn area; the images must be downloaded first (only for DRAW)


def make_context(area_name, source, before, after, metadata=None, is_practice=False) -> dict:
    """before and after are (label, start date or None)."""
    years = (after[1] - before[1]).days / 365.25 if before[1] and after[1] else None
    return {"area_name": area_name, "source": source, "before_label": before[0],
            "after_label": after[0], "years": years, "metadata": metadata or {},
            "is_practice": is_practice}


def warn_about_seasons(before: date, after: date) -> None:
    if before.month != after.month:
        st.warning("These periods start in different months. Seasonal crop changes may look "
                   "like land change.")


def choose_prepared() -> dict:
    areas = list_study_areas()
    if not areas:
        st.caption("No prepared areas yet. Images go in data/raw/<area>/, see the README.")
        return {"ready": False}
    name = st.selectbox("Study area", list(areas), key="study_area")
    area = areas[name]
    images = area["images"]

    # The last start date cannot be "earlier", because nothing comes after it.
    earlier = [image for image in images if image["start"] < images[-1]["start"]]
    before = st.selectbox("Earlier period", earlier, format_func=lambda image: image["label"])
    later = [image for image in images if image["start"] > before["start"]]
    after = st.selectbox("Later period", later, index=len(later) - 1,
                         format_func=lambda image: image["label"])
    warn_about_seasons(before["start"], after["start"])
    return {
        "ready": True, "preview": before["path"],
        "inputs": {"before_path": before["path"], "after_path": after["path"],
                   "cropland_path": area["cropland"],
                   "reference_path": find_reference(area["folder"], before["start"], after["start"])},
        "context": make_context(name, area["source"], (before["label"], before["start"]),
                                (after["label"], after["start"]),
                                {"Earlier": before["metadata"], "Later": after["metadata"]}),
    }


def choose_upload() -> dict:
    st.caption(f"One GeoTIFF per date, with 5 bands in this order: {', '.join(BANDS)}.")
    name = st.text_input("Area name", "Uploaded area")
    source = st.text_input("Image source", placeholder="For example: Sentinel-2, Copernicus")
    limits = {"min_value": date(2015, 6, 1), "max_value": date.today()}
    before_file = st.file_uploader("Earlier image", type=["tif", "tiff"])
    before_date = st.date_input("Earlier date", None, **limits)
    after_file = st.file_uploader("Later image", type=["tif", "tiff"])
    after_date = st.date_input("Later date", None, **limits)
    with st.expander("Optional files"):
        cropland = st.file_uploader("Cropland map (ESA WorldCover GeoTIFF)", type=["tif", "tiff"])
        labels = st.file_uploader("Labelled points (CSV)", type=["csv"],
                                  help="Columns: longitude, latitude, category_code")

    if not (before_file and after_file and before_date and after_date):
        return {"ready": False}
    if before_date >= after_date:
        st.error("The earlier date must be before the later date.")
        return {"ready": False}
    uploads = {"before_path": before_file, "after_path": after_file, "cropland_path": cropland,
               "reference_path": labels}
    uploads = {key: file for key, file in uploads.items() if file is not None}
    return {
        "ready": True, "uploads": uploads,
        "inputs": {key: file.file_id for key, file in uploads.items()},
        "context": make_context(name or "Uploaded area", source or "Not specified",
                                (f"{before_date:%d %b %Y}", before_date),
                                (f"{after_date:%d %b %Y}", after_date)),
    }


def choose_practice() -> dict:
    st.caption("A drawn test pattern. Use it to try the app without satellite images.")
    files = practice_files()
    return {
        "ready": True, "preview": files["before"],
        "inputs": {"before_path": files["before"], "after_path": files["after"],
                   "cropland_path": files["cropland"], "reference_path": files["reference"]},
        "context": make_context("Practice area", "Synthetic test pattern",
                                ("Practice image 1", None), ("Practice image 2", None),
                                is_practice=True),
    }


# ---------------------------------------------------------------- draw an area
def show_place_search() -> None:
    with st.form("place_form", border=False):
        query = st.text_input("Find a place", placeholder="Place name, or 17.70, 83.25")
        searched = st.form_submit_button("Search", icon=":material/search:", width="stretch")
    if searched and query.strip():
        try:
            st.session_state["places"] = imagery.search_places(query.strip())
        except ImageryError as error:
            st.session_state["places"] = ()
            st.error(str(error))
        else:
            if not st.session_state["places"]:
                st.info("No place found. Try another spelling, or add the state or country.")
    places = st.session_state.get("places", ())
    if places:
        number = 0
        if len(places) > 1:
            number = st.selectbox("Results", range(len(places)), format_func=lambda i: places[i]["name"])
        place = places[number]
        st.session_state["focus"] = {"id": "place " + place["name"], "bounds": place["bounds"]}
        st.caption("Search: OpenStreetMap contributors")


def choose_period(label: str, year: int, key: str) -> tuple[date, date] | None:
    chosen = st.date_input(label, (date(year, 1, 1), date(year, 2, 28)), min_value=FIRST_IMAGE,
                           max_value=date.today(), format="DD/MM/YYYY", key=key)
    return chosen if len(chosen) == 2 else None  # the user has picked only the first day so far


def show_scenes(bbox: tuple, periods: dict) -> None:
    """A list of real images. The dates and cloud values come from a public catalogue."""
    limit = st.slider("List images with cloud up to", 0, 100, 40, format="%d%%")
    request = (bbox, tuple(periods.values()), limit)
    if st.button("Check available images", icon=":material/satellite_alt:", width="stretch"):
        try:
            with st.spinner("Asking the image catalogue"):
                found = {name: imagery.search_scenes(bbox, *period, limit) for name, period in periods.items()}
            st.session_state["scenes"] = (request, found)
        except ImageryError as error:
            st.session_state.pop("scenes", None)
            st.error(str(error))
    saved = st.session_state.get("scenes")
    if saved is None or saved[0] != request:
        return
    for name, scenes in saved[1].items():
        days = sorted({scene["date"] for scene in scenes})
        with st.expander(f"{name}: {len(days)} dates" if days else f"{name}: no images found"):
            st.dataframe(scenes, hide_index=True, column_order=["date", "cloud", "thumbnail"], column_config={
                "date": "Date", "cloud": st.column_config.NumberColumn("Cloud", format="%.1f%%"),
                "thumbnail": st.column_config.ImageColumn("Preview")})
    st.caption("Sentinel-2 L2A, from the public Earth Search catalogue. Cloud is measured for the whole "
               "110 km image, not only your area.")


def choose_drawn() -> dict:
    show_place_search()
    st.markdown("**Area**")
    geometry = st.session_state.get("aoi")
    details = imagery.area_details(geometry) if geometry else None
    problem = None
    if details is None:
        st.caption("Draw a rectangle or polygon on the map.")
    else:
        west, south, east, north = details["bbox"]
        st.caption(f"{details['area_ha']:,.0f} ha, {details['width_km']:.1f} x {details['height_km']:.1f} km  \n"
                   f"Latitude {south:.4f} to {north:.4f}  \nLongitude {west:.4f} to {east:.4f}")
        problem = imagery.area_problem(details)
        if problem:
            st.warning(problem)

    st.markdown("**Dates**")
    today = date.today()
    before = choose_period("Before", 2019, "before_period")
    after = choose_period("After", today.year if today.month > 2 else today.year - 1, "after_period")
    if not (details and before and after) or problem:
        return {"ready": False}
    if before[1] >= after[0]:
        st.error("The Before period must end before the After period starts.")
        return {"ready": False}
    warn_about_seasons(before[0], after[0])
    show_scenes(details["bbox"], {"Before": before, "After": after})

    name = st.text_input("Name for this study", "My study area")
    pending = imagery.live_download_problem()
    if pending:
        st.info(pending, icon=":material/pending:")
    return {
        "ready": pending is None, "geometry": geometry,
        "inputs": {"area": geometry, "before": before, "after": after},
        "context": make_context(name or "My study area", "Sentinel-2 (Google Earth Engine)",
                                (period_label(*before), before[0]), (period_label(*after), after[0])),
    }


# ---------------------------------------------------------------- run
def new_folder(kind: str):
    folder = PROCESSED_DIR / f"{kind}_{datetime.now():%Y%m%d_%H%M%S_%f}"
    folder.mkdir(parents=True)
    return folder


def run_analysis(selection: dict) -> None:
    """Run every step and keep the result, so it survives each click on the page."""
    inputs, context = dict(selection["inputs"]), dict(selection["context"])
    with st.status("Starting", expanded=True) as status:
        def on_progress(message):
            status.update(label=message)
            st.write(message)

        try:
            if "geometry" in selection:
                on_progress("Downloading both images from Earth Engine")
                images_found = imagery.download_pair(selection["geometry"], inputs["before"],
                                                     inputs["after"], new_folder("live"))
                context["metadata"] = {"Download": images_found["details"]}
                inputs = {key: images_found[key] for key in ("before_path", "after_path")}
            elif "uploads" in selection:  # uploads live in memory; the modules need real files
                folder = new_folder("upload")
                for key, file in selection["uploads"].items():
                    inputs[key] = folder / (key + (".csv" if key == "reference_path" else ".tif"))
                    inputs[key].write_bytes(file.getbuffer())
            result = run_pipeline(**inputs, on_progress=on_progress)
            context["has_reference"] = inputs.get("reference_path") is not None
            if result["analysis"]:
                on_progress("Creating the report")
                load_report(str(result["run_dir"]), result, context)
        except (PipelineError, ImageryError, OSError) as error:
            st.session_state.pop("analysis", None)  # never show an old result after a failure
            status.update(label="Analysis stopped", state="error")
            st.error(str(error))
            return
        status.update(label="Analysis complete", state="complete", expanded=False)
    st.session_state["analysis"] = {"result": result, "selection": selection, "context": context}


def map_result(result: dict) -> dict:
    layers = load_map_layers(str(result["prepared"]["before_path"]), str(result["prepared"]["after_path"]),
                             str(result["changes"]["change_map_path"]))
    return {**layers, "id": str(result["run_dir"]), "skipped": result["changes"]["skipped_categories"]}


# ---------------------------------------------------------------- the page
def show_controls() -> dict:
    """The left panel. Returns the selection."""
    if "image_source" not in st.session_state:
        st.session_state["image_source"] = DRAW
    choice = st.radio("Images", [DRAW, PREPARED, UPLOAD, PRACTICE], key="image_source")
    st.divider()
    choose = {DRAW: choose_drawn, PREPARED: choose_prepared, UPLOAD: choose_upload, PRACTICE: choose_practice}
    selection = choose[choice]()
    if st.button("Run analysis", type="primary", width="stretch", icon=":material/play_arrow:",
                 disabled=not selection["ready"]):
        run_analysis(selection)
    saved = st.session_state.get("analysis")
    if saved and st.button("Clear results", width="stretch"):
        del st.session_state["analysis"]
        st.rerun()
    return selection


def main() -> None:
    theme.use_full_screen()
    with st.sidebar:
        selection = show_controls()
    saved = st.session_state.get("analysis")
    can_draw = st.session_state["image_source"] == DRAW

    result = demo = None
    if saved:
        result = map_result(saved["result"])
        st.session_state["focus"] = {"id": "result " + result["id"], "bounds": result["bounds"]}
        if saved["context"]["is_practice"] or "detect_changes" in saved["result"]["placeholders"]:
            demo = theme.DEMO_LABEL
    elif "preview" in selection:
        path = str(selection["preview"])
        st.session_state["focus"] = {"id": "area " + path, "bounds": images.web_grid(path)[3]}

    if saved:
        left, right = st.columns([2.5, 1], gap="small")
    else:
        left, right = st.container(), None
    with left:
        aoi = st.session_state.get("aoi")
        drawn = show_map(aoi if can_draw else None, can_draw, st.session_state.get("focus"), result, demo)
        if can_draw and drawn != aoi:
            st.session_state["aoi"] = drawn
            st.rerun()  # the left panel was drawn before the map, so show it again with the new area
    if right:
        with right, st.container(key="results"):
            if any(saved["selection"].get(key) != selection.get(key) for key in ("inputs", "context")):
                st.info("You changed the selection. Press **Run analysis** to update this result.")
            show_results(saved["result"], saved["context"])


main()
