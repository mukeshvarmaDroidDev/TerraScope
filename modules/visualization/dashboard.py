"""The full result below the map. The workspace calls show_results()."""
import re
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.settings import CHANGE_CLASS_IDS, CLASS_COLORS, CLASSES
from modules.reporting.report_generator import (create_report, format_area, format_indicator,
                                                list_indicators, list_totals)
from modules.visualization import theme


@st.cache_data(max_entries=5, show_spinner=False)
def load_report(run_dir: str, _result: dict, _context: dict) -> bytes:
    """Build the PDF once per run. Streamlit ignores names that start with _ as keys."""
    return create_report(_result, _context)


@st.fragment
def show_results(result: dict, context: dict) -> None:
    """result: from run_pipeline(). context: what the user selected (see pages/workspace.py).

    Lazy loading: only the open tab is calculated and drawn. A fragment is a part of
    the page that runs alone, so a click in here does not draw the map again.
    """
    st.header(context["area_name"], anchor="full-result")
    st.caption(f"{context['before_label']}  compared with  {context['after_label']}  \n{context['source']}")
    if context.get("newest"):
        newest = context["newest"]
        st.caption(f"Newest satellite image of this place: **{newest['date']}** ({newest['cloud'] or 0:.0f}% cloud). "
                   "Sentinel-2 passes about every 5 days.")
    show_real_or_not(result, context)
    summary, charts, trust, export = st.tabs(["Summary", "Statistics", "Reliability", "Export"],
                                             on_change="rerun", key="result_tabs")
    if summary.open:
        with summary:
            show_summary(result)
    if charts.open:
        with charts:
            show_statistics(result, context)
    if trust.open:
        with trust:
            show_validation(result, context)
            show_details(result, context)
    with export:  # cheap to draw: the files are made only when a button is clicked
        show_downloads(result, context)


def show_real_or_not(result: dict, context: dict) -> None:
    """Always visible above the tabs, so nobody mistakes a test for a real result."""
    if "detect_changes" in result["placeholders"]:
        st.error("**The change map is not real.** Change detection is not connected, "
                 "so the app drew fixed squares.", icon=":material/warning:")
    elif result["placeholders"]:
        st.warning(f"Temporary placeholder used for: {', '.join(result['placeholders'])}.",
                   icon=":material/construction:")
    if context["is_practice"]:
        st.info("Practice data: a drawn pattern, not a satellite image.", icon=":material/science:")


def show_summary(result: dict) -> None:
    analysis = result["analysis"]
    if analysis is None:
        st.warning("The areas could not be calculated. The map is still available. "
                   "See Reliability for the reason.")
        return
    for column, (label, value) in zip(st.columns(3), list_totals(result)):
        column.metric(label, value)

    rows = ""
    for class_id in CHANGE_CLASS_IDS:
        area = format_area(result, class_id)
        analysed = class_id not in result["changes"]["skipped_categories"]
        share = f"{analysis['percent'][class_id]:.2f}%" if analysed else ""
        rows += (f'<tr><th scope="row">{theme.color_dot(class_id)}<small>{share}</small></th>'
                 f"<td>{area}</td></tr>")
    st.html(f'<table class="ts-rows">{rows}</table>')
    st.page_link(theme.FORECAST, label="See every month since 2019 and the forecast", icon=":material/timeline:")


def show_statistics(result: dict, context: dict) -> None:
    if result["analysis"] is None:
        st.info("No statistics, because the areas could not be calculated.")
        return
    skipped = result["changes"]["skipped_categories"]
    options = [class_id for class_id in CHANGE_CLASS_IDS if class_id not in skipped]
    chosen = st.pills("Categories in the chart and table", options, default=options,
                      selection_mode="multi", format_func=CLASSES.get, key="categories")
    show_areas(result, sorted(chosen))
    show_indicators(result, context)


def show_areas(result: dict, chosen: list[int]) -> None:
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
        marker={"color": [CLASS_COLORS[c] for c in chosen], "line": {"color": "#aab4bd", "width": 1}}, width=0.6,
        text=[f"{area:,.1f}" for area in table["Area (ha)"]], textposition="outside",
        cliponaxis=False, hovertemplate="%{y}: %{x:,.1f} ha<extra></extra>"))
    figure.update_layout(
        height=70 + 40 * len(chosen), margin={"l": 0, "r": 45, "t": 8, "b": 0},
        xaxis={"title": "Hectares", "rangemode": "tozero"}, yaxis={"autorange": "reversed"})
    left, right = st.columns([1, 1.5], gap="large", vertical_alignment="center")
    with left:
        show_pie(table, chosen)
    right.plotly_chart(figure, width="stretch", config={"displayModeBar": False})
    st.dataframe(table, hide_index=True, width="stretch", column_config={
        "Area (ha)": st.column_config.NumberColumn(format="%.1f"),
        "Share of valid area (%)": st.column_config.NumberColumn("Share (%)", format="%.2f")})


def show_pie(table: pd.DataFrame, chosen: list[int]) -> None:
    """How the changed area is divided over the categories."""
    total = table["Area (ha)"].sum()
    if total == 0:
        st.info("No change was found in these categories.")
        return
    figure = go.Figure(go.Pie(
        labels=table["Category"], values=table["Area (ha)"], hole=0.6, sort=False, direction="clockwise",
        marker={"colors": [CLASS_COLORS[c] for c in chosen], "line": {"color": "#07090c", "width": 3}},
        texttemplate="%{percent:.0%}", textposition="outside", hovertemplate="%{label}: %{value:,.1f} ha<extra></extra>"))
    figure.update_layout(
        height=300, margin={"l": 30, "r": 30, "t": 30, "b": 10}, legend={"orientation": "h", "y": -0.08},
        annotations=[{"text": f"<b>{total:,.0f} ha</b><br>changed", "showarrow": False, "font": {"size": 18}}])
    st.plotly_chart(figure, width="stretch", config={"displayModeBar": False}, key="pie")


def show_indicators(result: dict, context: dict) -> None:
    st.subheader("Environmental indicators", anchor=False)
    for item in list_indicators(result, context):
        st.metric(*format_indicator(item), help=item["explanation"])
    st.caption("Indicators are estimates from land change, not field measurements.")


def show_validation(result: dict, context: dict) -> None:
    st.subheader("Accuracy", anchor=False)
    validation = result["analysis"]["validation"] if result["analysis"] else None
    if validation is None:
        if context.get("has_reference"):
            st.info("**Not validated.** The labelled points could not be used. See the notes below.")
        else:
            st.info("**Not validated** – reference labels were not provided.")
        return
    left, right = st.columns(2)
    left.metric("Overall accuracy", f"{validation['overall_accuracy']:.1%}")
    right.metric("Labelled points", validation["sample_count"])
    st.caption("Labelled by a person who did not see our result. This is the share of the labelled points that we got right. "
               "Rare categories have more points than their real share, so it is not the accuracy of the whole area.")
    names = [CLASSES[label] for label in validation["labels"]]
    st.markdown('**Per category** ("None" means it could not be calculated)')
    scores = pd.DataFrame([validation["per_class"].get(label, {}) for label in validation["labels"]])
    scores.insert(0, "category", names)
    st.dataframe(scores, hide_index=True, width="stretch", column_config={
        name: st.column_config.NumberColumn(format="%.2f") for name in ("precision", "recall", "f1")})
    st.markdown("**Confusion matrix:** rows are the true category, columns are our result")
    st.dataframe(pd.DataFrame(validation["confusion_matrix"], index=names, columns=names), width="stretch")


def show_details(result: dict, context: dict) -> None:
    prepared, changes = result["prepared"], result["changes"]
    st.subheader("Warnings and limitations", anchor=False)
    for message in result["warnings"]:
        st.warning(message)
    for text in (result["analysis"] or {}).get("limitations", []):
        st.markdown(f"- {text}")
    st.subheader("Method and data", anchor=False)
    st.markdown(changes["method"])
    valid = 100 * prepared["valid_pixels"] / prepared["total_pixels"]
    st.markdown(f"- Usable pixels on both dates: {valid:.1f}%\n"
                f"- Uncertain pixels: {changes['uncertain_pixels']:,} (changed, but the category was unclear)\n"
                f"- Bands: {', '.join(prepared['bands'])}\n- CRS: {prepared['crs']}")
    if changes["thresholds"]:
        with st.expander("Thresholds"):
            st.dataframe(pd.DataFrame(changes["thresholds"].items(), columns=["Name", "Value"]),
                         hide_index=True, width="stretch")
    for name, metadata in context["metadata"].items():
        if metadata:
            with st.expander(f"{name} image details"):
                st.json(metadata)


def show_downloads(result: dict, context: dict) -> None:
    if result["analysis"] is None:
        st.warning("No PDF report: the area analysis failed, so a report would be misleading.")
    else:
        area = re.sub(r"[^A-Za-z0-9]+", "_", context["area_name"]).strip("_") or "area"
        st.download_button("Download report (PDF)", lambda: load_report(str(result["run_dir"]), result, context),
                           file_name=f"TerraScope_{area}.pdf", mime="application/pdf",
                           type="primary", width="stretch")
    st.download_button("Download change map (GeoTIFF)",
                       lambda: Path(result["changes"]["change_map_path"]).read_bytes(),
                       file_name="terrascope_change_map.tif", mime="image/tiff", width="stretch")
