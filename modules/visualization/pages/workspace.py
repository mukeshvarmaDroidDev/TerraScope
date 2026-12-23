"""Workspace: choose a place and dates on the map, run the pipeline, see the results."""
from datetime import date, datetime

import streamlit as st

from config.settings import BANDS, CHANGE_CLASS_IDS, CLASS_COLORS, CLASSES, PROCESSED_DIR
from modules.integration import accounts, imagery, open_archive
from modules.integration.datasets import (DRAW, PRACTICE, PREPARED, UPLOAD, find_reference,
                                          list_study_areas, period_label, practice_files)
from modules.integration.imagery import ImageryError
from modules.integration.pipeline import PipelineError, run_pipeline
from modules.visualization import images, theme
from modules.reporting.report_generator import format_area, list_totals
from modules.visualization.dashboard import show_results
from modules.visualization.workspace_map import sent_by_map, show_map

PHOTO_LIMIT_KM = 35  # larger areas are drawn from photos without a known date, so we do not show them
FIRST_IMAGE = date(2017, 3, 28)  # first day of the Sentinel-2 collection we use

# Reading pictures again on every click would be slow. A run never changes, so cache them.
load_pictures = st.cache_data(images.area_pictures, max_entries=10, show_spinner="Drawing the pictures")


@st.cache_data(max_entries=20, ttl=3600, show_spinner="Loading pictures of your area")
def load_previews(bbox: tuple, periods: dict, limit: int) -> dict:
    """The clearest images of each period, each cut to exactly the selected area."""
    found = imagery.search_scenes_for(bbox, periods, limit)
    clearest = {name: sorted(scenes, key=lambda scene: scene["cloud"] or 0)[:6] for name, scenes in found.items()}
    return {name: sorted(open_archive.previews(scenes, bbox), key=lambda scene: scene["date"])
            for name, scenes in clearest.items()}

# Each choose_... function below returns the same dictionary, called "selection":
#   ready      True when the user has chosen everything
#   inputs     arguments for run_pipeline()
#   context    names, dates and source, shown with the results
#   preview    an image whose area the map should show before the run (optional)
#   geometry   the drawn area; the images must be downloaded first (only for DRAW)
#
# They are drawn in the bar below the map: "where" is its first column, "when" the second.


def make_context(area_name, source, before, after, metadata=None, is_practice=False) -> dict:
    """before and after are (label, start date or None)."""
    years = (after[1] - before[1]).days / 365.25 if before[1] and after[1] else None
    return {"area_name": area_name, "source": source, "before_label": before[0],
            "after_label": after[0], "years": years, "metadata": metadata or {},
            "is_practice": is_practice, "starts": (before[1], after[1])}


SEASON_WARNING = "The periods start in different months. Seasonal crop changes may look like land change."


def choose_prepared(where, when) -> dict:
    areas = list_study_areas()
    if not areas:
        where.caption("No prepared areas yet. Images go in data/raw/<area>/, see the README.")
        return {"ready": False}
    name = where.selectbox("Study area", list(areas), key="study_area")
    area = areas[name]
    images = area["images"]

    # The last start date cannot be "earlier", because nothing comes after it.
    earlier = [image for image in images if image["start"] < images[-1]["start"]]
    left, right = when.columns(2)
    before = left.selectbox("Before", earlier, format_func=lambda image: image["label"])
    later = [image for image in images if image["start"] > before["start"]]
    after = right.selectbox("After", later, index=len(later) - 1,
                            format_func=lambda image: image["label"])
    if before["start"].month != after["start"].month:
        when.caption(SEASON_WARNING)
    return {
        "ready": True, "preview": before["path"],
        "inputs": {"before_path": before["path"], "after_path": after["path"],
                   "cropland_path": area["cropland"],
                   "reference_path": find_reference(area["folder"], before["start"], after["start"])},
        "context": make_context(name, area["source"], (before["label"], before["start"]),
                                (after["label"], after["start"]),
                                {"Earlier": before["metadata"], "Later": after["metadata"]}),
    }


def choose_upload(where, when) -> dict:
    name = where.text_input("Area name", "Uploaded area")
    limits = {"min_value": date(2015, 6, 1), "max_value": date.today()}
    with when.popover("Choose the images", icon=":material/upload_file:", width="stretch"):
        st.caption(f"One GeoTIFF per date, with 5 bands in this order: {', '.join(BANDS)}.")
        source = st.text_input("Image source", placeholder="For example: Sentinel-2, Copernicus")
        left, right = st.columns(2)
        before_file = left.file_uploader("Earlier image", type=["tif", "tiff"])
        before_date = left.date_input("Earlier date", None, **limits)
        after_file = right.file_uploader("Later image", type=["tif", "tiff"])
        after_date = right.date_input("Later date", None, **limits)
        st.markdown("**Optional files**")
        cropland = st.file_uploader("Cropland map (ESA WorldCover GeoTIFF)", type=["tif", "tiff"])
        labels = st.file_uploader("Labelled points (CSV)", type=["csv"],
                                  help="Columns: longitude, latitude, category_code")

    if not (before_file and after_file and before_date and after_date):
        return {"ready": False}
    if before_date >= after_date:
        when.error("The earlier date must be before the later date.")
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


def choose_practice(where, when) -> dict:
    where.caption("A drawn test pattern. Use it to try the app without satellite images.")
    files = practice_files()
    return {
        "ready": True,
        "inputs": {"before_path": files["before"], "after_path": files["after"],
                   "cropland_path": files["cropland"], "reference_path": files["reference"]},
        "context": make_context("Practice area", "Synthetic test pattern",
                                ("Image 1", None), ("Image 2", None),
                                is_practice=True),
    }


# ---------------------------------------------------------------- draw an area
def on_area() -> None:
    """The user drew, changed or cleared the area on the map."""
    st.session_state["aoi"] = sent_by_map("aoi")
    st.session_state.pop("analysis", None)  # an old result does not belong to the new area
    user = accounts.current_user()
    if user and st.session_state["aoi"]:
        accounts.remember_area_later(user, st.session_state["aoi"], imagery.area_details(st.session_state["aoi"])["area_ha"])


def on_search() -> None:
    request = sent_by_map("search")
    if not request:
        return
    answer = {"query": request["text"], "list": [], "error": None}
    try:
        answer["list"] = list(imagery.search_places(request["text"][:200]))
    except ImageryError as error:
        answer["error"] = str(error)
    st.session_state["places"] = answer


def choose_period(place, label: str, default: tuple, key: str) -> tuple[date, date] | None:
    if key not in st.session_state:  # app.py keeps the user's own dates between pages
        st.session_state[key] = default
    chosen = place.date_input(label, min_value=FIRST_IMAGE,
                              max_value=date.today(), format="DD/MM/YYYY", key=key)
    return chosen if len(chosen) == 2 else None  # the user has picked only the first day so far


def show_scenes(bbox: tuple, periods: dict) -> None:
    """A list of real images. The dates and cloud values come from a public catalogue."""
    limit = st.slider("Show images with cloud up to", 0, 100, 40, format="%d%%")
    if not st.toggle("Show the satellite images of my area", key="list_scenes"):
        return
    try:
        found = load_previews(bbox, periods, limit)
    except ImageryError as error:
        st.error(str(error))
        return
    for name, scenes in found.items():
        st.markdown(f"**{name}:** the {len(scenes)} clearest images" if scenes else f"**{name}:** no images found")
        columns = st.columns(2)
        for number, scene in enumerate(scenes):
            day = date.fromisoformat(scene["date"])
            columns[number % 2].image(scene["picture"], caption=f"{day:%d %b %Y}, {scene['clear']:.0f}% clear", width="stretch",
                                      output_format="JPEG")
    st.caption("Move over a picture and press the corner button to see it large. Sentinel-2 L2A, cut to your area. "
               "One pixel is 10 m, so it cannot show cars or small houses. Use the sharp photos for that.")


def choose_drawn(where, when) -> dict:
    geometry = st.session_state.get("aoi")
    details = imagery.area_details(geometry) if geometry else None
    problem = imagery.area_problem(details) if details else None
    if details is None:
        where.html('<p class="ts-dock-text"><b>No area yet</b><br>Draw one on the map</p>')
    else:
        west, south, east, north = details["bbox"]
        where.html(f'<p class="ts-dock-text"><b>{details["area_ha"]:,.0f} ha</b> '
                   f'<span>{details["width_km"]:.1f} x {details["height_km"]:.1f} km</span><br>'
                   f'{(south + north) / 2:.4f}, {(west + east) / 2:.4f}</p>')
    if problem:
        where.warning(problem)

    earlier, latest = imagery.latest_periods(date.today())
    left, right, more = when.columns([1, 1, 0.45], gap="small", vertical_alignment="bottom")
    before = choose_period(left, "Before", earlier, "before_period")
    after = choose_period(right, "After", latest, "after_period")
    in_order = bool(before and after and before[1] < after[0])
    st.session_state.setdefault("study_name", "My study area")
    with more.popover("More", icon=":material/tune:", width="stretch"):
        name = st.text_input("Name for this study", key="study_name")
        if "service" not in st.session_state:
            st.session_state["service"] = imagery.best_service()
        service = st.radio("Get the images from", [imagery.OPEN_ARCHIVE, imagery.EARTH_ENGINE], key="service",
                           help="Both have the same Sentinel-2 images. Earth Engine needs a Google login and is "
                                "usually faster in India.")
        if details and in_order:
            show_scenes(details["bbox"], {"Before": before, "After": after})
        else:
            st.caption("Draw an area and choose both periods to see the satellite images.")
    if before and after and not in_order:
        when.error("The Before period must end before the After period starts.")
    if not details or not in_order:
        return {"ready": False, "periods": (before, after) if in_order else None}
    if before[0].month != after[0].month:
        when.caption(SEASON_WARNING)
    size = imagery.pixel_size(details)
    if size > 10:
        when.caption(f"Large area: one pixel will be {size} m instead of 10 m, so small changes stay hidden.")
    pending = imagery.live_download_problem() if service == imagery.EARTH_ENGINE else None
    if pending:
        where.info(pending, icon=":material/pending:")
    return {
        "ready": pending is None and problem is None, "geometry": geometry, "periods": (before, after),
        "inputs": {"area": geometry, "before": before, "after": after, "service": service},
        "context": make_context(name or "My study area", f"Sentinel-2 L2A, {service}",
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
                on_progress(f"Getting both images: {inputs['service']}")
                wanted = selection["geometry"], inputs["before"], inputs["after"], PROCESSED_DIR
                try:
                    images_found = imagery.download_pair(*wanted, inputs["service"])
                except ImageryError as error:
                    if inputs["service"] != imagery.EARTH_ENGINE:
                        raise
                    st.caption(str(error))  # say why, then try the source that needs no login
                    on_progress(f"Trying the other source: {imagery.OPEN_ARCHIVE}")
                    images_found = imagery.download_pair(*wanted, imagery.OPEN_ARCHIVE)
                    context["source"] = f"Sentinel-2 L2A, {imagery.OPEN_ARCHIVE}"
                context["metadata"] = {"Download": images_found["details"]}
                context["newest"] = imagery.newest_image(imagery.area_details(selection["geometry"])["bbox"])
                inputs = {key: images_found[key] for key in ("before_path", "after_path")}
                on_progress("Getting the farmland map")
                inputs["cropland_path"] = imagery.get_farmland(selection["geometry"], inputs["before_path"].parent)
            elif "uploads" in selection:  # uploads live in memory; the modules need real files
                folder = new_folder("upload")
                for key, file in selection["uploads"].items():
                    inputs[key] = folder / (key + (".csv" if key == "reference_path" else ".tif"))
                    inputs[key].write_bytes(file.getbuffer())
            result = run_pipeline(**inputs, on_progress=on_progress)
            context["has_reference"] = inputs.get("reference_path") is not None
        except (PipelineError, ImageryError, OSError) as error:
            st.session_state.pop("analysis", None)  # never show an old result after a failure
            status.update(label="Analysis stopped", state="error")
            st.error(str(error))
            return
        status.update(label="Analysis complete", state="complete", expanded=False)
    st.session_state["analysis"] = {"result": result, "selection": selection, "context": context}
    st.toast("Analysis complete", icon=":material/check:")
    save_for_user(selection, result, context)
    st.rerun()  # the bar becomes taller, so draw the page once more


def save_for_user(selection: dict, result: dict, context: dict) -> None:
    """Keep the result for a signed-in user. A problem here must never stop the analysis."""
    user = accounts.current_user()
    if not user or "geometry" not in selection or not result["analysis"]:
        return
    try:
        accounts.save_analysis(user, context["area_name"], selection["inputs"],
                               sum(result["analysis"]["area_ha"].values()), result["analysis"])
        st.toast("Saved in My analyses", icon=":material/bookmark:")
    except accounts.AccountError as error:
        st.toast(str(error), icon=":material/warning:")


# ---------------------------------------------------------------- the page
def middle_day(period) -> str:
    start, end = period
    return str(start + (end - start) / 2)


def has_photos(shape: dict | None) -> bool:
    if shape is None:
        return True
    details = imagery.area_details(shape)
    return max(details["width_km"], details["height_km"]) <= PHOTO_LIMIT_KM


def describe_classes(result: dict | None) -> list[dict]:
    skipped = result["changes"]["skipped_categories"] if result else []
    return [{"id": c, "name": CLASSES[c], "color": CLASS_COLORS[c], "skipped": c in skipped,
             "size": format_area(result, c) if result and result["analysis"] else ""} for c in CHANGE_CLASS_IDS]


def map_data(selection: dict) -> dict:
    """Everything the map needs. The list of fields is in workspace_map.js."""
    saved, drawing = st.session_state.get("analysis"), st.session_state["image_source"] == DRAW
    shape = st.session_state.get("aoi") if drawing else None
    data = {"aoi": shape, "canDraw": drawing, "places": st.session_state.get("places"), "result": None,
            "classes": describe_classes(saved["result"] if saved else None), "area": None, "demo": None,
            "practice": bool(saved and saved["context"]["is_practice"])}
    focus = None
    if saved:
        result, context = saved["result"], saved["context"]
        data["result"] = load_pictures(str(result["prepared"]["before_path"]), str(result["prepared"]["after_path"]),
                                       str(result["changes"]["change_map_path"]))
        focus = {"id": "result " + data["result"]["id"], "bounds": data["result"]["bounds"]}
        if not data["practice"]:  # the test pattern has no real place, so the map must not stay there
            st.session_state["focus"] = focus
        if context["is_practice"] or "detect_changes" in result["placeholders"]:
            data["demo"] = theme.DEMO_LABEL
        starts = context["starts"]
        data["area"] = {"title": context["area_name"], "shape": shape, "pictures": data["result"],
                        "sharp": not context["is_practice"] and has_photos(shape),
                        "periods": {"before": str(starts[0] or date(2019, 1, 31)), "after": str(starts[1] or date.today())},
                        "dates": {when: f"{start:%b %Y}" if start else context[f"{when}_label"]
                                  for when, start in zip(("before", "after"), starts)}}
    elif shape and has_photos(shape):
        periods = selection.get("periods") or imagery.latest_periods(date.today())
        data["area"] = {"title": "Selected area", "shape": shape, "pictures": None, "sharp": True,
                        "periods": {"before": middle_day(periods[0]), "after": middle_day(periods[1])}}
    elif "preview" in selection:
        path = str(selection["preview"])
        st.session_state["focus"] = {"id": "area " + path, "bounds": images.web_grid(path)[3]}
    data["focus"] = focus or st.session_state.get("focus")
    return data


def show_dock() -> dict:
    """The bar below the map: what to compare, where, when, and the Run button."""
    sources = [DRAW, PREPARED, UPLOAD, PRACTICE]
    if not list_study_areas():  # for example online, where no images are stored
        sources.remove(PREPARED)
    if st.session_state.get("image_source") not in sources:
        st.session_state["image_source"] = DRAW
    with st.container(key="dock"):
        what, where, when, run = st.columns([1.35, 0.8, 3.1, 0.75], gap="small", vertical_alignment="center")
        choice = what.radio("Images", sources, key="image_source", horizontal=True)
        choose = {DRAW: choose_drawn, PREPARED: choose_prepared, UPLOAD: choose_upload, PRACTICE: choose_practice}
        selection = choose[choice](where, when)
        if run.button("Run analysis", type="primary", width="stretch", icon=":material/play_arrow:", key="run_analysis",
                      disabled=not selection["ready"]) or (st.session_state.pop("run_again", False) and selection["ready"]):
            with st.container(key="progress"):
                run_analysis(selection)
        saved = st.session_state.get("analysis")
        if saved:
            show_short_result(saved, selection)
    return selection


def show_short_result(saved: dict, selection: dict) -> None:
    """One line with the main numbers. The full result follows below."""
    result = saved["result"]
    with st.container(key="short_result"):
        if any(saved["selection"].get(key) != selection.get(key) for key in ("inputs", "context")):
            st.caption("You changed the selection. Press **Run analysis** to update this result.")
        numbers, chart, buttons = st.columns([1.1, 2.6, 0.75], gap="medium", vertical_alignment="center")
        if result["analysis"]:
            numbers.html('<dl class="ts-numbers">' + "".join(
                f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in list_totals(result)[1:]) + "</dl>")
            chart.html(theme.change_bar(result))
        else:
            numbers.warning("The areas could not be calculated.")
        buttons.markdown("[Full result](#full-result)")
        if buttons.button("Clear result", width="stretch"):
            del st.session_state["analysis"]
            st.rerun()


def main() -> None:
    saved = st.session_state.get("analysis")
    if saved and saved["context"]["is_practice"] and st.session_state.get("image_source") != PRACTICE:
        del st.session_state["analysis"]  # never keep the test pattern next to a real place
    theme.use_full_screen(has_result="analysis" in st.session_state)
    map_place = st.container()  # above the bar, but drawn last because it needs the selection
    selection = show_dock()
    with map_place:
        show_map(map_data(selection), on_area, on_search)
    saved = st.session_state.get("analysis")
    if saved:
        with st.container(key="results"):
            show_results(saved["result"], saved["context"])


main()
