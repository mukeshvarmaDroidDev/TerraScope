"""Puts the interactive map (workspace_map.js) and the area viewer (area_viewer.js) on a page.

It uses Leaflet for the map, Leaflet-Geoman for drawing and our own globe.js for
the opening flight to India. All are stored in static/, so only the background
map needs the internet. Restart the app after changing a .js or .css file.
"""
from pathlib import Path

import streamlit as st

HERE = Path(__file__).resolve().parent


def _tool(name: str, icon: str, title: str, extra: str = "") -> str:
    return (f'<button type="button" data-tool="{name}" title="{title}" aria-label="{title}" {extra}>'
            f'<span class="ico">{icon}</span></button>')


def _choice(group: str, name: str, label: str) -> str:
    return f'<button type="button" data-{group}="{name}" aria-pressed="false">{label}</button>'


VIEWER = f"""
<div class="tsv-shadow" hidden></div>
<section class="tsv" role="dialog" aria-label="Selected area" hidden>
  <header>
    <b class="tsv-title"></b>
    <span class="tsv-group">{_choice("source", "photo", "Sharp photos")}{_choice("source", "measured", "Measured images")}</span>
    <span class="tsv-group">{_choice("mode", "compare", "Compare")}{_choice("mode", "timeline", "Timeline")}</span>
    <button type="button" class="tsv-close" aria-label="Close"><span class="ico">close</span></button>
  </header>
  <div class="tsv-film">
    <div class="tsv-filmtools">
      {_tool("play", "play_arrow", "Play all photos")}
      <select class="tsv-speed" aria-label="Speed of the slideshow">
        <option value="2200">Slow</option><option value="1300" selected>Normal</option><option value="700">Fast</option></select>
      <span class="tsv-group tsv-choosing" title="Which side does a click on a photo change?">{_choice("choose", "before", "Set before")}{_choice("choose", "after", "Set after")}</span>
    </div>
    <div class="tsv-strip"></div>
  </div>
  <div class="tsv-stage">
    <div class="tsv-map"></div>
    <div class="tsv-line" role="slider" tabindex="0" aria-label="Compare before and after" hidden></div>
    <div class="tsv-tag tsv-old">Before <b></b></div><div class="tsv-tag tsv-new">After <b></b></div>
    <div class="tsv-year" hidden></div>
    <div class="tsv-loading" role="status" hidden>Loading the full photo</div>
    <div class="tsv-tools">
      {_tool("in", "add", "Zoom in")}{_tool("out", "remove", "Zoom out")}{_tool("fit", "fit_screen", "Show the whole area")}
      {_tool("measure", "straighten", "Measure distance and area")}{_tool("match", "palette", "Match the colours of all photos", 'aria-pressed="true"')}
      {_tool("names", "label", "Show place names", 'aria-pressed="true"')}
    </div>
    <div class="tsv-group tsv-views">{_choice("view", "natural", "Natural")}{_choice("view", "plants", "Plants")}{_choice("view", "water", "Water")}{_choice("view", "built", "Built-up")}</div>
    <div class="tsv-legend" hidden></div>
    <div class="tsv-note" hidden></div>
    <div class="tsm-demo tsv-demo" hidden></div>
  </div>
  <footer><div class="tsv-chips"></div><p class="tsv-about"></p></footer>
</section>
<svg width="0" height="0" aria-hidden="true" style="position:absolute"><defs class="tsv-filters"></defs></svg>
"""

HTML = f"""
<div class="tsm">
  <div class="tsm-map"></div>
  <form class="tsm-box tsm-search" role="search">
    <span class="ico">search</span>
    <input type="text" placeholder="Search a place, or 17.70, 83.25" aria-label="Search a place" autocomplete="off">
    <button type="submit" aria-label="Search"><span class="ico">arrow_forward</span></button>
  </form>
  <div class="tsm-box tsm-places" hidden></div>
  <div class="tsm-box tsm-tools">
    {_tool("in", "add", "Zoom in")}{_tool("out", "remove", "Zoom out")}<hr>
    {_tool("freehand", "gesture", "Draw freehand")}{_tool("rectangle", "rectangle", "Draw a rectangle")}
    {_tool("polygon", "polyline", "Draw a polygon")}{_tool("edit", "edit", "Edit the area")}
    {_tool("clear", "delete", "Clear the area")}{_tool("measure", "straighten", "Measure distance and area")}
  </div>
  <div class="tsm-box tsm-hint" hidden></div>
  <div class="tsm-box tsm-note" hidden></div>
  <button type="button" class="tsm-view" hidden><span class="ico">open_in_full</span>View this area</button>
  <div class="tsm-box tsm-layers">
    <button type="button" aria-expanded="true"><span class="ico">layers</span>Layers<span class="ico">unfold_more</span></button>
    <div class="tsm-body"></div>
  </div>
  <div class="tsm-box tsm-bar">Move over the map to see coordinates</div>
  <div class="tsm-box tsm-demo" hidden></div>
  <canvas class="tsm-globe" role="img" aria-label="The Earth, moving closer to India. Click to skip." hidden></canvas>
  {VIEWER}
</div>
"""

KEY = "workspace_map"
_component = st.components.v2.component(
    "terrascope_map", html=HTML, css=(HERE / "workspace_map.css").read_text(encoding="utf-8"),
    js="\n".join((HERE / name).read_text(encoding="utf-8") for name in ("area_viewer.js", "workspace_map.js")),
    isolate_styles=False)


def show_map(data: dict, on_area, on_search) -> None:
    """Draw the map. data is explained at the top of workspace_map.js.

    Streamlit runs on_area or on_search before the page is drawn again, so one click
    needs only one run of the page.
    """
    _component(key=KEY, data=data, default={"aoi": data["aoi"], "search": None},
               on_aoi_change=on_area, on_search_change=on_search)


def sent_by_map(name: str):
    """What the map sent last: "aoi" or "search"."""
    return st.session_state[KEY].get(name)
