"""Forecast page: every month since 2019, and an estimate for the next two years."""
import io

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.settings import PROCESSED_DIR
from modules.data.time_series import load_series
from modules.integration import datasets, imagery
from modules.prediction.evaluate import check_forecast
from modules.prediction.forecast import predict, yearly_view
from modules.visualization import theme

KINDS = {  # column: (name, colour, one sentence)
    "vegetation_ha": ("Plants", "#5fae4a", "Land with clearly green plants: trees, bushes, grass and growing crops."),
    "water_ha": ("Water", "#4fa3d9", "Open water: sea, rivers, lakes and tanks."),
    "built_bare_ha": ("Built-up or bare", "#ef8a47", "Everything else: buildings, roads, rock and bare soil. "
                      "The satellite cannot separate these reliably each month."),
}
DISCLAIMER = "Estimate based on past trends. Not a certain prediction."
SETTINGS = {"displayModeBar": False}


# ---------------------------------------------------------------- which area
def choose_series() -> tuple[str, list[dict]] | None:
    """Return the name and the monthly rows of the chosen area, or None."""
    sample, drawn = datasets.SAMPLE_HISTORY, st.session_state.get("aoi")
    options = ([sample["name"]] if sample["path"].exists() else []) + (["My drawn area"] if drawn else [])
    if not options:
        st.info("Draw an area in the workspace first. Then come back to this page.", icon=":material/draw:")
        st.page_link(theme.WORKSPACE, label="Open workspace", icon=":material/map:")
        return None
    left, right = st.columns([1.4, 1], vertical_alignment="bottom")
    choice = left.radio("Area", options, horizontal=True)
    if not drawn:
        right.caption("To use your own area, draw it in the workspace first.")
    if choice == sample["name"]:
        return choice, read_sample(str(sample["path"]))
    details = imagery.area_details(drawn)
    problem = imagery.area_problem(details)
    if problem:
        st.warning(problem)
        return None
    st.caption(f"Your area: {details['area_ha']:,.0f} ha")
    histories = st.session_state.setdefault("histories", {})
    key = str(drawn)
    if key not in histories and st.button("Measure every month since 2019", type="primary", icon=":material/timeline:"):
        bar = st.progress(0.0, "Asking Google Earth Engine. This takes about one minute.")
        try:
            histories[key] = imagery.get_history(
                drawn, PROCESSED_DIR, lambda done, total: bar.progress(done / total, f"Year {done} of {total} is ready"))["rows"]
        except imagery.ImageryError as error:
            st.error(str(error))
        bar.empty()
    return (choice, histories[key]) if key in histories else None


@st.cache_data
def read_sample(path: str) -> list[dict]:
    return load_series(path)


# ---------------------------------------------------------------- calculate, with a clear reason if it is impossible
@st.cache_data(show_spinner=False)
def calculate(series: list[dict], name: str) -> dict:
    answer = {"forecast": None, "test": None, "reasons": []}
    for key, action in (("forecast", lambda: predict(series, name)), ("test", lambda: check_forecast(series, name, predict))):
        try:
            answer[key] = action()
        except ValueError as error:
            answer["reasons"].append(str(error))
    return answer


# ---------------------------------------------------------------- charts
def style(figure, height: int, title: str) -> None:
    figure.update_layout(height=height, margin={"l": 0, "r": 10, "t": 34, "b": 0}, hovermode="x unified",
                         legend={"orientation": "h", "y": 1.12, "x": 0}, yaxis={"title": title, "gridcolor": "#222b34"},
                         xaxis={"showgrid": False})


def month_chart(series: list[dict], name: str, forecast: list[dict]) -> go.Figure:
    label, color, _ = KINDS[name]
    figure = go.Figure()
    future = [row for row in forecast if row["value"] is not None]
    months = [row["month"] for row in forecast]  # with None, so the line breaks at months without an estimate
    if future:
        figure.add_bar(x=[row["month"] for row in future], base=[row["low"] for row in future],
                       y=[row["high"] - row["low"] for row in future], name="Likely range",
                       marker={"color": "rgba(238,242,244,0.2)", "line": {"width": 0}},
                       customdata=[[row["low"], row["high"]] for row in future],
                       hovertemplate="likely %{customdata[0]:,.0f} to %{customdata[1]:,.0f} ha<extra></extra>")
    figure.add_scatter(x=[row["month"] for row in series], y=[row[name] for row in series], mode="lines+markers",
                       connectgaps=False, line={"color": color, "width": 2}, marker={"size": 6}, name=f"{label}, measured",
                       hovertemplate="measured %{y:,.0f} ha<extra></extra>")
    if future:
        figure.add_scatter(x=months, y=[row["value"] for row in forecast], mode="lines", name="Estimate",
                           line={"color": "#ffffff", "width": 2, "dash": "dash"},
                           hovertemplate="estimate %{y:,.0f} ha<extra></extra>")
    style(figure, 380, "Hectares")
    figure.update_layout(bargap=0.15)
    figure.update_xaxes(type="date", hoverformat="%B %Y")
    return figure


def year_chart(rows: list[dict], color: str) -> go.Figure:
    figure = go.Figure()
    for estimated, name in ((False, "Measured"), (True, "Estimate")):
        part = [row for row in rows if row["estimated"] == estimated]
        if not part:
            continue
        figure.add_bar(
            x=[str(row["year"]) for row in part], y=[row["value"] for row in part], name=name, width=0.6,
            marker={"color": "rgba(255,255,255,0.10)" if estimated else color, "line": {"color": "#ffffff" if estimated else color, "width": 1.5}},
            text=[f"{row['value']:,.0f}" for row in part], textposition="inside", insidetextanchor="start",
            error_y={"type": "data", "symmetric": False, "array": [row["high"] - row["value"] for row in part],
                     "arrayminus": [row["value"] - row["low"] for row in part], "color": "#ffffff"} if estimated else None,
            hovertemplate="%{y:,.1f} ha<extra></extra>")
    style(figure, 340, "Hectares")
    figure.update_xaxes(type="category")
    return figure


def rain_chart(series: list[dict]) -> go.Figure:
    figure = go.Figure(go.Bar(x=[row["month"] for row in series], y=[row["rain_mm"] for row in series],
                              marker={"color": "#4fa3d9"}, hovertemplate="%{y:,.0f} mm<extra></extra>"))
    style(figure, 300, "Rain per month (mm)")
    figure.update_xaxes(type="date", hoverformat="%B %Y")
    return figure


# ---------------------------------------------------------------- the parts of the page
def show_numbers(series: list[dict], name: str, answer: dict, years: list[dict]) -> None:
    label = KINDS[name][0]
    now = next((row for row in reversed(series) if row[name] is not None), None)
    one, two, three, four = st.columns(4)
    if now:
        one.metric(f"{label} in {pd.Timestamp(now['month']):%B %Y}", f"{now[name]:,.0f} ha", help="The last month with a clear view.")
    if answer["forecast"]:
        two.metric("Trend per year", f"{answer['forecast']['trend_per_year']:+,.1f} ha")
        future = [row for row in years if row["estimated"]]
        if future:
            three.metric(f"Estimate for January-February {future[-1]['year']}", f"{future[-1]['value']:,.0f} ha",
                         help=f"Likely between {future[-1]['low']:,.0f} and {future[-1]['high']:,.0f} ha")
    if answer["test"]:
        four.metric("Average error in our test", f"{answer['test']['average_error_ha']:,.1f} ha",
                    help="We hid the last two years, predicted them, and compared.")


def show_test(answer: dict, name: str) -> None:
    test = answer["test"]
    if test is None:
        st.info("The estimate could not be tested. " + " ".join(answer["reasons"]))
        return
    st.markdown("We hid the last 24 months, predicted them from the earlier months only, and compared the result "
                "with what the satellite really measured.")
    simple = "Repeat the last known year"
    table = pd.DataFrame({"Method": ["Our estimate", simple],
                          "Average error (ha)": [test["average_error_ha"], test["simple_error_ha"]]})
    st.dataframe(table, hide_index=True, width="stretch",
                 column_config={"Average error (ha)": st.column_config.NumberColumn(format="%.1f")})
    if test["better_than_simple"]:
        st.success("Our estimate was better than the simple method.", icon=":material/check:")
    percent = f" That is {test['average_error_percent']:.0f}% of the real area." if test["average_error_percent"] is not None else ""
    st.markdown(f"- Months compared: {test['months_tested']}. Cloudy months cannot be compared.\n"
                f"- Average error: {test['average_error_ha']:,.1f} ha.{percent}\n"
                f"- {test['inside_range_percent']:.0f}% of the real values were inside the likely range. The aim is 80%.")
    by_year = {}
    for row in test["compared"]:
        by_year.setdefault(row["month"][:4], []).append(abs(row["real"] - row["estimate"]))
    st.markdown("- Average error per year: " + ", ".join(f"**{year}:** {sum(errors) / len(errors):,.0f} ha ({len(errors)} month{'s' if len(errors) > 1 else ''})"
                                                         for year, errors in by_year.items())
                + ". A year with a much larger error means that the land did not follow its past trend.")
    for text in test["warnings"]:
        st.warning(text)
    figure = go.Figure()
    months = [row["month"] for row in test["compared"]]
    figure.add_scatter(x=months, y=[row["real"] for row in test["compared"]], mode="markers", name="Measured",
                       marker={"color": KINDS[name][1], "size": 10}, hovertemplate="measured %{y:,.0f} ha<extra></extra>")
    figure.add_scatter(x=months, y=[row["estimate"] for row in test["compared"]], mode="markers", name="Our estimate",
                       marker={"color": "#ffffff", "size": 10, "symbol": "diamond-open", "line": {"width": 2}},
                       hovertemplate="estimate %{y:,.0f} ha<extra></extra>")
    style(figure, 300, "Hectares")
    figure.update_xaxes(type="date", hoverformat="%B %Y")
    st.plotly_chart(figure, width="stretch", config=SETTINGS)


def to_csv(series: list[dict]) -> bytes:
    text = io.StringIO()
    pd.DataFrame(series).to_csv(text, index=False)
    return text.getvalue().encode()


@st.fragment
def show_series(area: str, series: list[dict]) -> None:
    name = st.segmented_control("What to show", list(KINDS), default="vegetation_ha", required=True,
                                format_func=lambda key: KINDS[key][0], key="forecast_kind")
    st.caption(KINDS[name][2])
    answer = calculate(series, name)
    forecast = answer["forecast"]["forecast"] if answer["forecast"] else []
    years = yearly_view(series, forecast, name)
    show_numbers(series, name, answer, years)
    if forecast:
        st.warning("  \n".join([f"**{DISCLAIMER}**", *answer["forecast"]["warnings"]]), icon=":material/info:")
    else:
        st.info("There is no estimate. " + " ".join(answer["reasons"]))

    # Only the open tab is drawn
    month, year, rain, test, data = st.tabs(["Month by month", "Year by year", "Rain", "How good is it?", "Data"],
                                            on_change="rerun", key="forecast_tabs")
    if month.open:
        with month:
            st.plotly_chart(month_chart(series, name, forecast), width="stretch", config=SETTINGS)
            empty = sum(row[name] is None for row in series)
            st.caption(f"Gaps are cloudy months: {empty} of {len(series)}. We leave them empty and never fill them in.")
    if year.open:
        with year:
            st.markdown("The average of January and February, every year. These months are usually clear, and using the "
                        "same season removes the normal change between rain and dry months.")
            if years:
                st.plotly_chart(year_chart(years, KINDS[name][1]), width="stretch", config=SETTINGS)
            else:
                st.info("January and February were always cloudy here.")
    if rain.open:
        with rain:
            if any(row["rain_mm"] is not None for row in series):
                st.plotly_chart(rain_chart(series), width="stretch", config=SETTINGS)
            st.caption("Rain comes from CHIRPS. It helps to explain a green or dry month. It is not used in the estimate.")
    if test.open:
        with test:
            show_test(answer, name)
    if data.open:
        with data:
            st.dataframe(pd.DataFrame(series), hide_index=True, width="stretch")
            st.download_button("Download the monthly data (CSV)", lambda: to_csv(series), file_name="terrascope_monthly.csv", mime="text/csv")
            if answer["forecast"]:
                st.markdown(f"**Method:** {answer['forecast']['method']}")
            st.caption("Areas: Sentinel-2 L2A (Copernicus), one median image per month, calculated with Google Earth Engine. "
                       "Rain: CHIRPS. Hectares are the share of the clear pixels x the whole area.")


st.html("<style>.stMainBlockContainer { padding-top: 5rem; } .stMainBlockContainer h1 { font-size: 2.6rem; padding: 0 0 0.6rem; }</style>")
st.title("Forecast", anchor=False)
st.markdown("Every month since 2019, measured by satellite, and what the next two years look like **if the past trend continues**.")
chosen = choose_series()
if chosen:
    show_series(*chosen)
