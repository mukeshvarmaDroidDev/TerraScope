/* The workspace map. Python sends data; this file draws it and sends back what the user did.
   (Python joins area_viewer.js and this file into one script.)

   data.aoi       the selected area (GeoJSON) or null
   data.focus     {id, bounds}: move the map there once, when id changes
   data.places    {query, list, error}: answer of the last place search
   data.result    pictures of the last analysis, or null
   data.classes   [{id, name, color, size, skipped}]
   data.area      what the area viewer shows, or null
   data.demo      text of the demo label, or null
   data.practice  true while the drawn test pattern is shown; it has no real place        */

const ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/";
const BASEMAPS = {
  Satellite: [ESRI + "World_Imagery/MapServer/tile/{z}/{y}/{x}?blankTile=false", { attribution: "Esri, Maxar, Earthstar Geographics", maxZoom: 19, maxNativeZoom: 18 }],
  Streets: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    { attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors', maxZoom: 19 }],
  Terrain: [ESRI + "World_Topo_Map/MapServer/tile/{z}/{y}/{x}?blankTile=false", { attribution: "Terrain: Esri and its data partners", maxZoom: 19, maxNativeZoom: 18 }],
  "No background": null,
};
const SMOOTH = { keepBuffer: 4, updateWhenZooming: false, detectRetina: false };  // keep map pieces around the screen ready
const NAMES = [ESRI + "Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}", ESRI + "Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}"];
const SHAPE = { color: "#ffd24a", weight: 2.5, fillOpacity: 0.06 };

/* A background map. Some places have no photo at the closest zoom steps, for example the sea.
   Then the next coarser piece is stretched, so the map never shows "Map data not yet available". */
function backgroundMap(url, options) {
  const layer = L.tileLayer(url, options);
  layer.createTile = function (coords, done) {
    const box = document.createElement("div"), picture = new Image(), zoom = this._getZoomForUrl();
    let up = 0;
    const load = () => {
      const size = 2 ** up, x = Math.floor(coords.x / size), y = Math.floor(coords.y / size);
      picture.style.cssText = `position:absolute;width:${size * 100}%;height:${size * 100}%;left:${(x * size - coords.x) * 100}%;top:${(y * size - coords.y) * 100}%`;
      picture.src = L.Util.template(url, { x, y, z: zoom - up });
    };
    picture.alt = ""; box.append(picture);
    box.style.cssText = "overflow:hidden;mix-blend-mode:plus-lighter";   // the blend hides thin lines between the pieces
    picture.onload = () => done(null, box);
    picture.onerror = () => { if (up < 9 && zoom - up > 3) { up++; load(); } else done(null, box); };
    load();
    return box;
  };
  return layer;
}

function loadOnce(tag, attributes) {   // our own copies of the map tools, from static/
  const url = attributes.src || attributes.href;
  window.tsLoaded = window.tsLoaded || {};
  return window.tsLoaded[url] ||= new Promise((done, fail) => {
    const node = Object.assign(document.createElement(tag), attributes);
    node.onload = done; node.onerror = fail;
    document.head.append(node);
  });
}

export default async function ({ data, parentElement, setStateValue }) {
  const root = parentElement.querySelector(".tsm");
  root.send = setStateValue;
  root.data = data;
  if (!root.ready) root.ready = build(root);   // build once; later calls only update
  await root.ready;
  root.update(root.data);
}

async function build(root) {
  await Promise.all(["leaflet.css", "leaflet-geoman.css"].map(name =>
    loadOnce("link", { rel: "stylesheet", href: "app/static/" + name })));
  await Promise.all(["leaflet.js", "globe.js"].map(name => loadOnce("script", { src: "app/static/" + name })));
  await loadOnce("script", { src: "app/static/leaflet-geoman.min.js" });

  for (const host of ["server.arcgisonline.com", "wayback.maptiles.arcgis.com", "metadata.maptiles.arcgis.com"])
    document.head.append(Object.assign(document.createElement("link"), { rel: "preconnect", href: "https://" + host }));  // connect early, so the first map pieces come faster

  const find = selector => root.querySelector(selector);
  const map = L.map(find(".tsm-map"), { zoomControl: false, minZoom: 3, worldCopyJump: true }).setView([21, 79], 5);
  L.control.scale({ position: "bottomright", imperial: false }).addTo(map);
  map.attributionControl.setPrefix('<a href="https://leafletjs.com">Leaflet</a>');
  root.map = map;
  // inside the frame of Streamlit's website, a badge covers the bottom right corner: keep the buttons above it
  if (window.self !== window.top) document.querySelector(".stApp")?.style.setProperty("--badge", "2.6rem");
  new ResizeObserver(() => map.invalidateSize({ animate: false })).observe(root);
  map.createPane("change").style.zIndex = 420;
  map.createPane("names").style.zIndex = 430;
  ["change", "names"].forEach(name => { map.getPane(name).style.pointerEvents = "none"; });

  // ---- background
  let base = null, names = null, wantNames = true;
  const setNames = () => {                      // streets and terrain already contain names
    names?.remove(); names = null;
    if (wantNames && root.baseName === "Satellite") names = L.layerGroup(NAMES.map(url => L.tileLayer(url, { pane: "names", maxZoom: 19, maxNativeZoom: 18 }))).addTo(map);
  };
  const setBase = name => {
    const old = base;
    root.baseName = name; base = null;
    if (BASEMAPS[name]) {
      base = backgroundMap(BASEMAPS[name][0], { ...SMOOTH, ...BASEMAPS[name][1] }).addTo(map).bringToBack();
      if (old) { const done = () => old.remove(); base.once("load", done); setTimeout(done, 4000); }  // no black flash
    } else old?.remove();
    setNames();
  };
  setBase("Satellite");
  const viewer = createViewer(root);
  const measure = addMeasure(map, find(".tsm-tools [data-tool=measure]"), find(".tsm-note"));
  const land = flyToIndia(root, map, base);     // the opening flight; land() ends it early

  // ---- drawing the area
  let shape = null, shapeText = "null", freehand = false;
  map.pm.setGlobalOptions({ allowSelfIntersection: false, pathOptions: SHAPE, templineStyle: SHAPE, hintlineStyle: { ...SHAPE, dashArray: "5 5" } });
  const tool = name => find(`.tsm-tools [data-tool="${name}"]`);
  const stopTools = () => { map.pm.disableDraw(); shape?.pm.disable(); setFreehand(false); measure.clear(); refreshTools(); };
  const refreshTools = () => {
    const drawing = freehand ? "Freehand" : map.pm.globalDrawModeEnabled() ? map.pm.Draw.getActiveShape() : null;
    for (const [name, value] of [["rectangle", "Rectangle"], ["polygon", "Polygon"], ["freehand", "Freehand"]]) tool(name).setAttribute("aria-pressed", String(drawing === value));
    tool("edit").setAttribute("aria-pressed", String(!!shape?.pm.enabled()));
    tool("edit").disabled = tool("clear").disabled = !shape;
    const hint = find(".tsm-hint");
    hint.hidden = measure.on || !(drawing || root.data.canDraw && !shape || shape?.pm.enabled());
    hint.textContent = drawing === "Rectangle" ? "Click one corner, then the opposite corner."
      : drawing === "Polygon" ? "Click each corner. Click the first one again to finish."
      : drawing === "Freehand" ? "Hold the mouse button and draw around your area."
      : shape?.pm.enabled() ? "Drag the corners. Press the edit tool again to finish."
      : "Search for a place, then draw around your area with the freehand tool.";
    find(".tsm-view").hidden = !root.data.area || !!drawing;
  };
  const round = value => Math.round(value * 1e6) / 1e6;
  const sendShape = () => {
    const geometry = shape ? shape.toGeoJSON().geometry : null;
    if (geometry) geometry.coordinates = geometry.coordinates.map(ring => ring.map(([lon, lat]) => [round(lon), round(lat)]));
    const text = JSON.stringify(geometry);
    if (text === shapeText) return;
    shapeText = text;
    root.send("aoi", geometry);
  };
  const setShape = layer => {
    shape?.remove(); shape = layer;
    if (shape) { shape.setStyle?.(SHAPE); shape.on("pm:edit pm:update pm:markerdragend", sendShape); }
    refreshTools();
  };
  map.on("pm:create", event => { if (event.shape === "Rectangle" || event.shape === "Polygon") { openNext = true; setShape(event.layer); sendShape(); } });
  map.on("pm:drawstart pm:drawend", () => setTimeout(refreshTools));
  const draw = name => { const active = map.pm.Draw.getActiveShape(), on = map.pm.globalDrawModeEnabled(); stopTools(); if (!on || active !== name) map.pm.enableDraw(name); };

  // freehand: collect points while the button is down, then keep only the ones that matter
  const surface = map.getContainer();
  let trail = null, path = null;
  const setFreehand = on => {
    freehand = on; surface.classList.toggle("tsm-cross", on);
    on ? map.dragging.disable() : map.dragging.enable();
    trail = null; path?.remove(); path = null;
  };
  surface.addEventListener("pointerdown", event => {
    if (!freehand || event.button) return;
    event.preventDefault(); surface.setPointerCapture(event.pointerId);
    trail = [map.mouseEventToContainerPoint(event)];
    path = L.polyline([map.containerPointToLatLng(trail[0])], { ...SHAPE, interactive: false, pmIgnore: true }).addTo(map);
  });
  surface.addEventListener("pointermove", event => {
    if (!trail) return;
    const point = map.mouseEventToContainerPoint(event);
    if (point.distanceTo(trail.at(-1)) < 4) return;
    trail.push(point); path.addLatLng(map.containerPointToLatLng(point));
  });
  surface.addEventListener("pointerup", () => {
    if (!trail) return;
    const points = L.LineUtil.simplify(trail, 1.2).map(point => map.containerPointToLatLng(point));
    setFreehand(false);
    if (points.length < 4) { setFreehand(true); return; }  // only a click: let the user try again
    openNext = true;
    setShape(L.polygon(points, { ...SHAPE, pmIgnore: false }).addTo(map)); sendShape();
  });

  const actions = {
    in: () => map.zoomIn(), out: () => map.zoomOut(),
    rectangle: () => draw("Rectangle"), polygon: () => draw("Polygon"),
    freehand: () => { const on = freehand; stopTools(); setFreehand(!on); refreshTools(); },
    edit: () => { const on = shape.pm.enabled(); stopTools(); if (!on) shape.pm.enable({ allowSelfIntersection: false }); else sendShape(); refreshTools(); },
    clear: () => { stopTools(); setShape(null); sendShape(); },
  };
  for (const [name, action] of Object.entries(actions)) tool(name).onclick = action;
  const toggleMeasure = tool("measure").onclick;
  tool("measure").onclick = () => { map.pm.disableDraw(); shape?.pm.disable(); setFreehand(false); toggleMeasure(); refreshTools(); };

  // ---- status bar
  map.on("mousemove", ({ latlng }) => { const p = latlng.wrap(); find(".tsm-bar").textContent = `${p.lat.toFixed(5)}, ${p.lng.toFixed(5)}`; });

  // ---- place search
  const form = find(".tsm-search"), input = form.querySelector("input"), list = find(".tsm-places");
  let asked = null;
  const goTo = bounds => map.flyToBounds(bounds, { maxZoom: 15, duration: 1.6 });
  form.onsubmit = event => {
    event.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    land();
    const place = text.match(/^(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)$/);
    if (place && Math.abs(place[1]) <= 85 && Math.abs(place[2]) <= 180) {   // coordinates need no search
      list.hidden = true; map.flyTo([+place[1], +place[2]], 14, { duration: 1.6 }); return;
    }
    asked = text; form.classList.add("busy"); list.hidden = true;
    root.send("search", { text, time: Date.now() });
  };
  const showPlaces = places => {
    if (!places || places.query !== asked) return;
    asked = null; form.classList.remove("busy");
    if (places.error || !places.list.length) {
      list.innerHTML = "<p></p>"; list.firstChild.textContent = places.error || "No place found. Try another spelling, or add the state or country.";
      list.hidden = false; return;
    }
    list.replaceChildren(...places.list.map(place => {
      const button = document.createElement("button"), [name, ...rest] = place.name.split(", ");
      button.type = "button"; button.innerHTML = "<b></b><small></small>";
      button.firstChild.textContent = name; button.lastChild.textContent = rest.join(", ");
      button.onclick = () => { list.hidden = true; goTo(place.bounds); };
      return button;
    }), Object.assign(document.createElement("em"), { textContent: "Search: OpenStreetMap contributors" }));
    list.hidden = places.list.length < 2;
    goTo(places.list[0].bounds);
  };
  map.on("click", () => { list.hidden = true; });

  // ---- layer panel
  const layers = {};
  let resultId = null;
  const element = (tag, properties = {}, ...children) => { const node = Object.assign(document.createElement(tag), properties); node.append(...children); return node; };
  const check = (text, on, change, type = "checkbox", swatch = null) => {
    const input = element("input", { type, checked: on, name: type === "radio" ? "tsm-base" : "" });
    input.onchange = () => change(input.checked);
    const label = element("label", {}, input);
    if (swatch) { const box = element("span", { className: "tsm-swatch" }); box.style.background = swatch; label.append(box); }
    label.append(text);
    return label;
  };
  const panel = result => {
    const body = find(".tsm-body");
    body.replaceChildren(element("h4", { textContent: "Background" }));
    Object.keys(BASEMAPS).forEach(name => body.append(check(name, name === root.baseName, () => setBase(name), "radio")));
    body.append(check("Place names", wantNames, on => { wantNames = on; setNames(); }));
    if (!result) return;
    body.append(element("h4", { textContent: "Detected changes" }));
    root.data.classes.forEach(({ id, name, color, skipped }) => {
      if (skipped) { body.append(element("label", { textContent: `${name}: not analysed` })); return; }
      body.append(check(name, true, on => on ? layers[id].addTo(map) : layers[id].remove(), "checkbox", color));
    });
    const strength = element("input", { type: "range", min: 10, max: 100, value: 80, ariaLabel: "Strength of the change colours" });
    const apply = () => { map.getPane("change").style.opacity = strength.value / 100; };
    strength.oninput = apply; apply();
    body.append(element("h4", { textContent: "Colour strength" }), strength);
  };
  const toggle = find(".tsm-layers > button");
  toggle.onclick = () => { const body = find(".tsm-body"); body.hidden = !body.hidden; toggle.ariaExpanded = String(!body.hidden); };
  if (root.clientWidth < 700) toggle.click();

  // ---- the area viewer
  let openNext = false;                         // open the viewer when Python answers
  const openViewer = () => { const { area, classes, demo } = root.data; if (area) viewer.open({ ...area, classes, demo }); };
  find(".tsm-view").onclick = openViewer;

  // ---- called every time Python sends new data
  let focusId = null, first = true, before = null;   // before: the map as it was before the practice result
  root.update = data => {
    const text = JSON.stringify(data.aoi ?? null);
    if (text !== shapeText) {                   // the area was changed by Python
      shapeText = text; stopTools();
      setShape(data.aoi ? L.geoJSON(data.aoi, { style: SHAPE, pmIgnore: false }).getLayers()[0].addTo(map) : null);
    }
    ["rectangle", "polygon", "freehand", "edit", "clear"].forEach(name => { tool(name).hidden = !data.canDraw; });
    if (data.practice && !before) {             // the test pattern has no real place, so show it without a map
      before = { name: root.baseName, center: map.getCenter(), zoom: map.getZoom() };
      setBase("No background");
    } else if (!data.practice && before) {      // back to the map, where the user was
      setBase(before.name); map.setView(before.center, before.zoom, { animate: false });
      before = null; focusId = data.focus?.id ?? null;
    }
    const id = data.result?.id ?? null;
    if (id !== resultId || first) {
      Object.values(layers).forEach(layer => layer.remove());
      Object.keys(layers).forEach(key => delete layers[key]);
      if (data.result) for (const [key, url] of Object.entries(data.result.fill))
        layers[key] = L.imageOverlay(url, data.result.bounds, { pane: "change", className: "tsv-sharp" }).addTo(map);
      panel(data.result);
      if (id && !first) openNext = true;        // a new result: show it at once
      resultId = id;
    }
    find(".tsm-demo").hidden = !data.demo; find(".tsm-demo").textContent = data.demo || "";
    if (data.focus && data.focus.id !== focusId) {
      focusId = data.focus.id; land();
      map.fitBounds(data.focus.bounds, { padding: [60, 60], maxZoom: 16 });
    }
    showPlaces(data.places);
    refreshTools();
    if (openNext && data.area && JSON.stringify(data.area.shape ?? null) === shapeText) { openNext = false; openViewer(); }
    first = false;
  };
}

/* Start with the whole Earth, fly to India, then fade into the real map.
   Skipped when the user already has a place, an area or a result to look at. */
function flyToIndia(root, map, base) {
  const canvas = root.querySelector(".tsm-globe"), { focus, aoi, result } = root.data;
  if (focus || aoi || result) return () => {};
  let globe = null, landed = false;
  const mapReady = new Promise(done => { base.once("load", done); setTimeout(done, 7000); });  // all map pieces are there
  const land = () => {
    if (landed) return;
    landed = true; clearTimeout(limit);
    globe?.finish();
    mapReady.then(() => {
      canvas.classList.add("away");             // a slow fade; both show the same place at the same size
      setTimeout(() => root.classList.remove("flying"), 900);
      setTimeout(() => { globe?.stop(); canvas.hidden = true; }, 2000);
    });
  };
  const limit = setTimeout(land, 12000);        // never keep the user waiting if something fails
  root.classList.add("flying"); canvas.hidden = false;
  canvas.onclick = land;
  canvas.onwheel = land;
  globe = showGlobe(canvas, {
    image: "app/static/earth.webp", seconds: 5,
    from: (width, height) => ({ lon: -30, lat: 10, radius: Math.min(width, height) * 0.4, x: 0, y: 0, flat: 0 }),
    to: () => {                                 // exactly what the Leaflet map shows, so the change is smooth
      const { lat, lng } = map.getCenter(), pixels = 256 * 2 ** map.getZoom() / (2 * Math.PI);
      return { lon: lng, lat, radius: pixels / Math.cos(lat * Math.PI / 180), x: 0, y: 0, flat: 1 };
    },
    onDone: () => setTimeout(land),
  });
  return land;
}
