"""Shows the results of one analysis. app.py calls only show_dashboard()."""
import math
import re
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.settings import CHANGE_CLASS_IDS, CLASS_COLORS, CLASSES
from modules.reporting.report_generator import (create_report, format_area, format_indicator,
                                                list_indicators)
from modules.visualization import images

# Every run has its own folder, so a path always means the same picture.
# Caching avoids reading the files again each time a user moves a slider.
load_pictures = st.cache_data(images.read_rgb_pair, max_entries=5, show_spinner=False)
load_class_map = st.cache_data(images.read_class_map, max_entries=5, show_spinner=False)


@st.cache_data(max_entries=5, show_spinner="Preparing the PDF report")
def load_report(run_dir: str, _result: dict, _context: dict) -> bytes:
    """Build the PDF once per run. Streamlit ignores names that start with _ as keys."""
    return create_report(_result, _context)


def color_label(color: str, text: str) -> str:
    """A small coloured square followed by text, as HTML. Use only with our own text."""
    return ('<span style="display:inline-block;width:12px;height:12px;border-radius:2px;'
            f'background:{color};margin-right:6px"></span>{text}')


def show_dashboard(result: dict, context: dict) -> None:
    """result: from run_pipeline(). context: what the user selected (see app.py)."""
    st.header(context["area_name"])
    st.caption(f"{context['before_label']}  compared with  {context['after_label']}. "
               f"Source: {context['source']}")
    show_warnings(result, context)

    if result["analysis"]:
        show_summary(result)
    show_comparison(result, context)
    chosen = choose_categories(result)
    show_map(result, chosen)
    if result["analysis"]:
        show_areas(result, chosen)
        show_indicators(result, context)
        show_validation(result)
    show_details(result, context)
    show_downloads(result, context)


def show_warnings(result: dict, context: dict) -> None:
    if "detect_changes" in result["placeholders"]:
        st.error("**The change map below is not real.** Member 3's module is not connected, "
                 "so the app drew fixed squares to test the layout.", icon="🚧")
    elif result["placeholders"]:
        st.warning(f"Temporary placeholder used for: {', '.join(result['placeholders'])}.", icon="🚧")
    if context["is_practice"]:
        st.info("Practice data: a drawn pattern, not a satellite image.", icon="🧪")
    for message in result["warnings"]:
        st.warning(message)


def show_summary(result: dict) -> None:
    columns = st.columns(len(CHANGE_CLASS_IDS) + 1)
    columns[0].metric("Total changed", f"{result['analysis']['total_changed_ha']:,.1f} ha")
    for column, class_id in zip(columns[1:], CHANGE_CLASS_IDS):
        column.metric(CLASSES[class_id], format_area(result, class_id))


def show_comparison(result: dict, context: dict) -> None:
    st.subheader("Before and after")
    try:
        before, after = load_pictures(str(result["prepared"]["before_path"]),
                                      str(result["prepared"]["after_path"]))
    except ValueError as error:
        st.info(str(error))
        return

    side_by_side, slider = st.tabs(["Side by side", "Slider"])
    with side_by_side:
        left, right = st.columns(2)
        left.image(before, caption=f"Before: {context['before_label']}", width="stretch")
        right.image(after, caption=f"After: {context['after_label']}", width="stretch")
    with slider:
        percent = st.slider("Move right to see more of the earlier image", 0, 100, 50, format="%d%%")
        middle = st.columns([1, 3, 1])[1]
        middle.image(images.swipe(before, after, percent),
                     caption="Left of the white line: before. Right: after.", width="stretch")


def choose_categories(result: dict) -> list[int]:
    st.subheader("Land transformation map")
    skipped = result["changes"]["skipped_categories"]
    options = [class_id for class_id in CHANGE_CLASS_IDS if class_id not in skipped]
    chosen = st.pills("Categories to show on the map, chart and table", options, default=options,
                      selection_mode="multi", format_func=CLASSES.get, key="categories")
    return sorted(chosen)


def show_map(result: dict, chosen: list[int]) -> None:
    path = result["changes"]["change_map_path"]
    class_map = load_class_map(str(path))
    corners = images.image_corners(path)
    lons, lats = [c[0] for c in corners], [c[1] for c in corners]

    left, right = st.columns(2)
    opacity = left.slider("Colour strength", 10, 100, 80, format="%d%%") / 100
    background = right.selectbox("Background", ["Street map", "Plain (works offline)"])

    # The whole world is 360 degrees wide at zoom 0. Each zoom step halves that.
    span = max(max(lons) - min(lons), max(lats) - min(lats), 1e-4)
    figure = go.Figure(go.Scattermap(
        lon=lons + lons[:1], lat=lats + lats[:1], mode="lines",
        line={"color": "#1c2421", "width": 2}, hoverinfo="skip"))
    figure.update_layout(
        height=520, margin={"l": 0, "r": 0, "t": 0, "b": 0}, showlegend=False,
        map={
            "style": "open-street-map" if background == "Street map" else "white-bg",
            "center": {"lon": sum(lons) / 4, "lat": sum(lats) / 4},
            "zoom": min(18, math.log2(360 / span) - 0.3),
            "layers": [{"sourcetype": "image", "coordinates": corners, "opacity": opacity,
                        "source": images.to_data_uri(images.color_overlay(class_map, chosen))}],
        })
    st.plotly_chart(figure, width="stretch", config={"scrollZoom": True})

    items = [color_label(CLASS_COLORS[c], CLASSES[c]) for c in chosen]
    items.append(color_label("#969696", "No data"))
    st.markdown("&emsp;".join(items), unsafe_allow_html=True)
    st.caption("Uncoloured land inside the outline had no detected change.")


def show_areas(result: dict, chosen: list[int]) -> None:
    st.subheader("Changed area")
    if not chosen:
        st.info("Select at least one category to see its area.")
        return
    analysis = result["analysis"]
    table = pd.DataFrame({
        "Category": [CLASSES[c] for c in chosen],
        "Area (ha)": [analysis["area_ha"][c] for c in chosen],
        "Share of valid area (%)": [analysis["percent"][c] for c in chosen],
        "Pixels": [analysis["pixel_counts"][c] for c in chosen],
    })
    figure = go.Figure(go.Bar(
        x=table["Area (ha)"], y=table["Category"], orientation="h",
        marker_color=[CLASS_COLORS[c] for c in chosen], width=0.6,
        text=[f"{area:,.1f}" for area in table["Area (ha)"]], textposition="outside",
        cliponaxis=False, hovertemplate="%{y}: %{x:,.1f} ha<extra></extra>"))
    figure.update_layout(
        height=70 + 48 * len(chosen), margin={"l": 0, "r": 50, "t": 8, "b": 0},
        xaxis={"title": "Hectares", "rangemode": "tozero"}, yaxis={"autorange": "reversed"})
    left, right = st.columns(2)
    left.plotly_chart(figure, width="stretch", config={"displayModeBar": False})
    right.dataframe(table, hide_index=True, width="stretch", column_config={
        "Area (ha)": st.column_config.NumberColumn(format="%.1f"),
        "Share of valid area (%)": st.column_config.NumberColumn(format="%.2f")})


def show_indicators(result: dict, context: dict) -> None:
    st.subheader("Environmental impact indicators")
    indicators = list_indicators(result, context)
    for start in range(0, len(indicators), 4):
        for column, item in zip(st.columns(4), indicators[start:start + 4]):
            column.metric(*format_indicator(item))
            column.caption(item["explanation"])
    st.caption("Indicators are estimates from land change, not field measurements.")


def show_validation(result: dict) -> None:
    st.subheader("Accuracy")
    validation = result["analysis"]["validation"]
    if validation is None:
        st.info("**Not validated.** No accuracy was measured for this result.")
        return
    left, right = st.columns(2)
    left.metric("Overall accuracy", f"{validation['overall_accuracy']:.1%}")
    right.metric("Labelled points used", validation["sample_count"])
    names = [CLASSES[label] for label in validation["labels"]]
    st.markdown('**Per category** ("None" means it could not be calculated)')
    scores = pd.DataFrame([validation["per_class"].get(label, {}) for label in validation["labels"]])
    scores.insert(0, "category", names)
    st.dataframe(scores, hide_index=True, width="stretch", column_config={
        name: st.column_config.NumberColumn(format="%.2f") for name in ("precision", "recall", "f1")})
    st.markdown("**Confusion matrix:** rows are the true category, columns are our result")
    st.dataframe(pd.DataFrame(validation["confusion_matrix"], index=names, columns=names),
                 width="stretch")


def show_details(result: dict, context: dict) -> None:
    prepared, changes = result["prepared"], result["changes"]
    with st.expander("Method, data quality and limitations"):
        st.markdown(f"**Method:** {changes['method']}")
        if changes["thresholds"]:
            st.markdown("**Thresholds:** " + ", ".join(
                f"{name} = {value}" for name, value in changes["thresholds"].items()))
        valid = 100 * prepared["valid_pixels"] / prepared["total_pixels"]
        st.markdown(f"**Usable pixels on both dates:** {valid:.1f}%")
        st.markdown(f"**Uncertain pixels:** {changes['uncertain_pixels']:,} "
                    "(changed, but the category was unclear)")
        st.markdown(f"**Bands:** {', '.join(prepared['bands'])}. **CRS:** {prepared['crs']}")
        for name, metadata in context["metadata"].items():
            if metadata:
                st.markdown(f"**{name} image details**")
                st.json(metadata, expanded=False)
        for text in (result["analysis"] or {}).get("limitations", []):
            st.markdown(f"- {text}")


def show_downloads(result: dict, context: dict) -> None:
    st.subheader("Downloads")
    left, right = st.columns(2)
    if result["analysis"] is None:
        left.warning("No PDF report: the area analysis failed, so a report would be misleading.")
    else:
        area = re.sub(r"[^A-Za-z0-9]+", "_", context["area_name"]).strip("_") or "area"
        left.download_button("Download report (PDF)",
                             load_report(str(result["run_dir"]), result, context),
                             file_name=f"TerraScope_{area}.pdf", mime="application/pdf",
                             type="primary", width="stretch")
    right.download_button("Download change map (GeoTIFF)",
                          Path(result["changes"]["change_map_path"]).read_bytes(),
                          file_name="terrascope_change_map.tif", mime="image/tiff", width="stretch")
