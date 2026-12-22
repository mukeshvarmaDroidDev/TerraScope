"""TerraScope: the main application. Start it with: python -m streamlit run app.py"""
from datetime import date, datetime

import streamlit as st

from config.settings import (APP_TITLE, BANDS, CHANGE_CLASS_IDS, CLASS_COLORS, CLASSES,
                             PROCESSED_DIR)
from modules.integration.datasets import find_reference, list_study_areas, practice_files
from modules.integration.pipeline import TEAM_FUNCTIONS, PipelineError, load_function, run_pipeline
from modules.visualization.dashboard import color_label, show_dashboard

PREPARED, UPLOAD, PRACTICE = "Prepared study area", "Upload images", "Practice data"

CATEGORY_EXAMPLES = {
    1: "Forest or other plants were cleared",
    2: "Land became buildings or roads",
    3: "Farmland changed in a lasting way",
    4: "Land became water, such as a new reservoir",
    5: "Water became land, such as a shrinking lake",
}

# Each choose_... function below returns the same dictionary, called "selection":
#   ready      True when the user has chosen everything
#   inputs     arguments for run_pipeline()
#   context    names, dates and source, shown on the dashboard


def make_context(area_name, source, before, after, metadata=None, is_practice=False) -> dict:
    """before and after are (label, start date or None)."""
    years = (after[1] - before[1]).days / 365.25 if before[1] and after[1] else None
    return {"area_name": area_name, "source": source, "before_label": before[0],
            "after_label": after[0], "years": years, "metadata": metadata or {},
            "is_practice": is_practice}


def choose_prepared() -> dict:
    areas = list_study_areas()
    if not areas:
        st.info("No study areas yet. Member 2's images go in data/raw/<area>/. "
                "Until then, use the practice data.")
        return {"ready": False}
    name = st.selectbox("Study area", list(areas))
    area = areas[name]
    images = area["images"]

    # The last start date cannot be "earlier", because nothing comes after it.
    earlier = [image for image in images if image["start"] < images[-1]["start"]]
    before = st.selectbox("Earlier period", earlier, format_func=lambda image: image["label"])
    later = [image for image in images if image["start"] > before["start"]]
    after = st.selectbox("Later period", later, index=len(later) - 1,
                         format_func=lambda image: image["label"])
    if before["start"].month != after["start"].month:
        st.warning("These periods start in different months. Seasonal crop changes may look "
                   "like land change.")
    return {
        "ready": True,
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

    if not (before_file and after_file and before_date and after_date):
        return {"ready": False}
    if before_date >= after_date:
        st.error("The earlier date must be before the later date.")
        return {"ready": False}
    return {
        "ready": True,
        "uploads": {"before_path": before_file, "after_path": after_file},
        "inputs": {"before_path": before_file.file_id, "after_path": after_file.file_id},
        "context": make_context(name or "Uploaded area", source or "Not specified",
                                (f"{before_date:%d %b %Y}", before_date),
                                (f"{after_date:%d %b %Y}", after_date)),
    }


def choose_practice() -> dict:
    st.caption("A drawn test pattern. Use it to try the app without satellite images.")
    files = practice_files()
    return {
        "ready": True,
        "inputs": {"before_path": files["before"], "after_path": files["after"],
                   "cropland_path": files["cropland"], "reference_path": files["reference"]},
        "context": make_context("Practice area", "Synthetic test pattern",
                                ("Practice image 1", None), ("Practice image 2", None),
                                is_practice=True),
    }


def run_analysis(selection: dict) -> None:
    """Run the pipeline and keep the result, so it survives every click on the page."""
    inputs = dict(selection["inputs"])
    with st.status("Starting", expanded=True) as status:
        def on_progress(message):
            status.update(label=message)
            st.write(message)

        try:
            if "uploads" in selection:  # uploads live in memory; the modules need real files
                folder = PROCESSED_DIR / f"upload_{datetime.now():%Y%m%d_%H%M%S_%f}"
                folder.mkdir(parents=True)
                for key, file in selection["uploads"].items():
                    inputs[key] = folder / f"{key}.tif"
                    inputs[key].write_bytes(file.getbuffer())
            result = run_pipeline(**inputs, on_progress=on_progress)
        except (PipelineError, OSError) as error:
            st.session_state.pop("analysis", None)  # never show an old result after a failure
            status.update(label="Analysis stopped", state="error")
            st.error(str(error))
            return
        status.update(label="Analysis complete", state="complete", expanded=False)
    st.session_state["analysis"] = {"result": result, "selection": selection}


def analysis_page(selection: dict, run_clicked: bool) -> None:
    if run_clicked:
        run_analysis(selection)
    saved = st.session_state.get("analysis")
    if saved is None:
        if not run_clicked:
            start_page()
        return
    if any(saved["selection"][key] != selection.get(key) for key in ("inputs", "context")):
        st.info("You changed the selection. Press **Run analysis** to update this result.")
    show_dashboard(saved["result"], saved["selection"]["context"])


def start_page() -> None:
    """The first screen, shown until the user runs an analysis."""
    st.title("See how the land has changed")
    st.markdown("Forests are cleared, towns grow and lakes shrink, often without anyone measuring "
                f"it. {APP_TITLE} compares satellite images of the same place from two dates, then "
                "shows what changed and how large the change is.")

    steps = [("🛰️ Compare", "View the same place before and after, side by side or with a slider."),
             ("📐 Measure", "See each type of change on a map, with its area in hectares."),
             ("🌱 Understand", "Read what the change could mean for the environment.")]
    for column, (title, text) in zip(st.columns(3), steps):
        with column.container(border=True, height="stretch"):
            st.markdown(f"#### {title}")
            st.markdown(text)

    st.subheader("Changes we look for")
    for column, class_id in zip(st.columns(len(CHANGE_CLASS_IDS)), CHANGE_CLASS_IDS):
        column.markdown(color_label(CLASS_COLORS[class_id], f"<b>{CLASSES[class_id]}</b>"),
                        unsafe_allow_html=True)
        column.caption(CATEGORY_EXAMPLES[class_id])

    st.info("**To begin:** choose your images in the sidebar, then press **Run analysis**.",
            icon="👈")


def status_page() -> None:
    st.header("Project status")
    st.markdown("Which team modules are connected. Placeholders let the app run, "
                "but their output is not real.")
    rows = []
    for name, (module, owner) in TEAM_FUNCTIONS.items():
        try:
            status = "🚧 Placeholder" if load_function(name)[1] else "✅ Connected"
        except PipelineError as error:
            status = f"❌ {error}"
        rows.append({"Owner": owner, "Function": name, "File": module.replace(".", "/") + ".py",
                     "Status": status})
    st.dataframe(rows, hide_index=True, width="stretch")


def about_page() -> None:
    st.header("How it works")
    st.markdown("""
1. **Prepare:** both images are placed on the same grid, and cloudy pixels are left out.
2. **Detect:** each pixel is compared between the two dates and given one category.
3. **Measure:** pixels are counted and turned into hectares.
4. **Check:** if a person has labelled points, the result is compared with them.
""")
    st.subheader("Limitations")
    st.markdown("""
- Changes smaller than about 10 m cannot be seen reliably.
- Bare soil and buildings look alike, so urban expansion may be too high.
- Images from different seasons can show normal crop cycles as change.
- The app shows what changed, not why.
- Environmental indicators are estimates, not field measurements.
""")


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, page_icon="🛰️", layout="wide")
    with st.sidebar:
        st.title(f"🛰️ {APP_TITLE}")
        st.caption("Land change from satellite images")
        page = st.radio("Page", ["Analysis", "Project status", "How it works"])
        st.divider()
        has_areas = bool(list_study_areas())
        choice = st.radio("Images", [PREPARED, UPLOAD, PRACTICE], index=0 if has_areas else 2)
        choose = {PREPARED: choose_prepared, UPLOAD: choose_upload, PRACTICE: choose_practice}
        selection = choose[choice]()
        run_clicked = st.button("Run analysis", type="primary", width="stretch",
                                disabled=not selection["ready"] or page != "Analysis")

    if page == "Analysis":
        analysis_page(selection, run_clicked)
    elif page == "Project status":
        status_page()
    else:
        about_page()


main()
