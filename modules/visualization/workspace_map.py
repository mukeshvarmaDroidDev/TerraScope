"""Puts the interactive map (workspace_map.js) on a page.

It uses Leaflet for the map, Leaflet-Geoman for drawing and our own globe.js for
the opening flight to India. All are stored in static/, so only the background
map needs the internet.
"""
from pathlib import Path

import streamlit as st

from config.settings import CHANGE_CLASS_IDS, CLASS_COLORS, CLASSES

HERE = Path(__file__).resolve().parent


def _tool(name: str, icon: str, title: str) -> str:
    return (f'<button type="button" data-tool="{name}" title="{title}" aria-label="{title}">'
            f'<span class="ico">{icon}</span></button>')


HTML = f"""
<div class="tsm">
  <div class="tsm-map"></div>
  <div class="tsm-split" hidden>
    <span class="tsm-old">Before</span><span class="tsm-new">After</span>
    <div class="tsm-line" role="slider" tabindex="0" aria-label="Compare before and after"></div>
  </div>
  <div class="tsm-box tsm-tools">
    {_tool("in", "add", "Zoom in")}{_tool("out", "remove", "Zoom out")}<hr>
    {_tool("rectangle", "rectangle", "Draw a rectangle")}{_tool("polygon", "polyline", "Draw a polygon")}
    {_tool("edit", "edit", "Edit the area")}{_tool("clear", "delete", "Clear the area")}
  </div>
  <div class="tsm-box tsm-hint" hidden></div>
  <div class="tsm-box tsm-layers">
    <button type="button" aria-expanded="true"><span class="ico">layers</span>Layers<span class="ico">unfold_more</span></button>
    <div class="tsm-body"></div>
  </div>
  <div class="tsm-box tsm-bar">Move over the map to see coordinates</div>
  <div class="tsm-box tsm-demo" hidden></div>
  <canvas class="tsm-globe" role="img" aria-label="The Earth, moving closer to India. Click to skip." hidden></canvas>
</div>
"""

_component = st.components.v2.component(
    "terrascope_map", html=HTML, css=(HERE / "workspace_map.css").read_text(encoding="utf-8"),
    js=(HERE / "workspace_map.js").read_text(encoding="utf-8"), isolate_styles=False)


def show_map(aoi: dict | None, can_draw: bool, focus: dict | None, result: dict | None,
             demo: str | None) -> dict | None:
    """Draw the map and return the area the user has selected, as GeoJSON or None."""
    classes = [{"id": c, "name": CLASSES[c], "color": CLASS_COLORS[c]} for c in CHANGE_CLASS_IDS]
    answer = _component(
        key="workspace_map", default={"aoi": aoi}, on_aoi_change=lambda: None,
        data={"aoi": aoi, "canDraw": can_draw, "focus": focus, "result": result,
              "classes": classes, "demo": demo})
    return answer.aoi
