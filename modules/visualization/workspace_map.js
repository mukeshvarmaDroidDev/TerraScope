/* The workspace map. Python sends data; this file draws it and sends back the drawn shape.

   data.aoi       the selected area (GeoJSON) or null
   data.focus     {id, bounds}: move the map there once, when id changes
   data.result    pictures of the last analysis, or null
   data.classes   [{id, name, color}] for the legend
   data.demo      text of the demo label, or null                                         */

const BASEMAPS = {
  Satellite: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    { attribution: "Background: Esri, Maxar, Earthstar Geographics", maxZoom: 18 }],
  Streets: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    { attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors', maxZoom: 19 }],
  "No background": null,
};
const SHAPE = { color: "#ffd24a", weight: 2.5, fillOpacity: 0.06 };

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

  const find = selector => root.querySelector(selector);
  const map = L.map(find(".tsm-map"), { zoomControl: false, minZoom: 3, worldCopyJump: true }).setView([21, 79], 5);
  L.control.scale({ position: "bottomright", imperial: false }).addTo(map);
  map.attributionControl.setPrefix('<a href="https://leafletjs.com">Leaflet</a>');
  root.map = map;
  const land = flyToIndia(root, map);           // the opening flight; land() ends it early
  new ResizeObserver(() => map.invalidateSize({ animate: false })).observe(root);
  ["before", "after", "change"].forEach((name, i) => { map.createPane(name).style.zIndex = 410 + i * 10; });
  map.getPane("change").style.pointerEvents = "none";

  // ---- background
  let base = null;
  const setBase = name => {
    base?.remove(); base = null;
    if (BASEMAPS[name]) base = L.tileLayer(...BASEMAPS[name]).addTo(map).bringToBack();
  };
  setBase("Satellite");

  // ---- drawing the area
  let shape = null, shapeText = "null";
  map.pm.setGlobalOptions({ allowSelfIntersection: false, pathOptions: SHAPE, templineStyle: SHAPE, hintlineStyle: { ...SHAPE, dashArray: "5 5" } });
  const tool = name => find(`[data-tool="${name}"]`);
  const stopTools = () => { map.pm.disableDraw(); shape?.pm.disable(); refreshTools(); };
  const refreshTools = () => {
    const drawing = map.pm.globalDrawModeEnabled() ? map.pm.Draw.getActiveShape() : null;
    tool("rectangle").classList.toggle("on", drawing === "Rectangle");
    tool("polygon").classList.toggle("on", drawing === "Polygon");
    tool("edit").classList.toggle("on", !!shape?.pm.enabled());
    tool("edit").disabled = tool("clear").disabled = !shape;
    const hint = find(".tsm-hint");
    hint.hidden = !(drawing || root.data.canDraw && !shape || shape?.pm.enabled());
    hint.textContent = drawing === "Rectangle" ? "Click one corner, then the opposite corner."
      : drawing === "Polygon" ? "Click each corner. Click the first one again to finish."
      : shape?.pm.enabled() ? "Drag the corners. Press the edit tool again to finish."
      : "Zoom to your place, then draw the area with the rectangle or polygon tool.";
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
  map.on("pm:create", event => { setShape(event.layer); sendShape(); });
  map.on("pm:drawstart pm:drawend", () => setTimeout(refreshTools));
  const draw = name => { const active = map.pm.Draw.getActiveShape(); stopTools(); if (active !== name) map.pm.enableDraw(name); };
  const actions = {
    in: () => map.zoomIn(), out: () => map.zoomOut(),
    rectangle: () => draw("Rectangle"), polygon: () => draw("Polygon"),
    edit: () => { const on = shape.pm.enabled(); stopTools(); if (!on) shape.pm.enable({ allowSelfIntersection: false }); else sendShape(); refreshTools(); },
    clear: () => { stopTools(); setShape(null); sendShape(); },
  };
  root.querySelectorAll("[data-tool]").forEach(button => button.onclick = () => actions[button.dataset.tool]());

  // ---- status bar
  map.on("mousemove", ({ latlng }) => { const p = latlng.wrap(); find(".tsm-bar").textContent = `${p.lat.toFixed(5)}, ${p.lng.toFixed(5)}`; });

  // ---- result pictures and the layer panel
  const layers = { before: null, after: null, classes: {} };
  let split = null, resultId = null;           // split = position of the compare line, 0 to 1
  const clip = () => {                          // cut both images at the line
    const top = map.containerPointToLayerPoint([0, 0]), end = map.containerPointToLayerPoint(map.getSize());
    const x = top.x + (split ?? 0) * map.getSize().x;
    const cut = (name, left, right) => { map.getPane(name).style.clip = split === null ? "" : `rect(${top.y}px,${right}px,${end.y}px,${left}px)`; };
    cut("before", top.x, x); cut("after", x, end.x);
    find(".tsm-split").hidden = split === null;
    if (split !== null) {
      find(".tsm-line").style.left = split * 100 + "%";
      find(".tsm-old").style.right = (1 - split) * 100 + 3 + "%"; find(".tsm-new").style.left = split * 100 + 3 + "%";
    }
  };
  map.on("move zoomend resize", clip);
  const line = find(".tsm-line");
  line.onpointerdown = event => { line.setPointerCapture(event.pointerId); map.dragging.disable(); };
  line.onpointermove = event => {
    if (!line.hasPointerCapture(event.pointerId)) return;
    const box = root.getBoundingClientRect();
    split = Math.min(0.98, Math.max(0.02, (event.clientX - box.left) / box.width)); clip();
  };
  line.onpointerup = () => map.dragging.enable();
  line.onkeydown = event => {
    const step = { ArrowLeft: -0.03, ArrowRight: 0.03 }[event.key];
    if (step) { event.preventDefault(); split = Math.min(0.98, Math.max(0.02, split + step)); clip(); }
  };

  const show = (layer, visible) => { if (layer) visible ? layer.addTo(map) : layer.remove(); };
  const element = (tag, properties = {}, ...children) => { const node = Object.assign(document.createElement(tag), properties); node.append(...children); return node; };
  const check = (text, layer, on, type = "checkbox", swatch = null, name = "") => {
    const input = element("input", { type, checked: on, name });
    const label = element("label", {}, input);
    if (swatch) { const box = element("span", { className: "tsm-swatch" }); box.style.background = swatch; label.append(box); }
    label.append(text);
    return [label, input];
  };
  const panel = result => {
    const body = find(".tsm-body");
    body.replaceChildren();
    if (result) {
      if (layers.before && layers.after) {
        body.append(element("h4", { textContent: "Satellite images" }));
        const [a, before] = check("Before", 0, false), [b, after] = check("After", 0, true);
        before.onchange = () => show(layers.before, before.checked); after.onchange = () => show(layers.after, after.checked);
        const compare = element("button", { className: "tsm-compare", textContent: "Compare before and after" });
        compare.onclick = () => {
          split = split === null ? 0.5 : null; compare.classList.toggle("on", split !== null);
          compare.textContent = split === null ? "Compare before and after" : "Stop comparing";
          before.checked = split !== null; after.checked = true; before.disabled = after.disabled = split !== null;
          show(layers.before, before.checked); show(layers.after, true); clip();
        };
        body.append(a, b, compare);
      }
      body.append(element("h4", { textContent: "Detected changes" }));
      root.data.classes.forEach(({ id, name, color }) => {
        if (result.skipped.includes(id)) { body.append(element("label", { textContent: `${name}: not analysed` })); return; }
        const [label, input] = check(name, 0, true, "checkbox", color);
        input.onchange = () => show(layers.classes[id], input.checked);
        body.append(label);
      });
      const strength = element("input", { type: "range", min: 10, max: 100, value: 75, ariaLabel: "Strength of the change colours" });
      const apply = () => { map.getPane("change").style.opacity = strength.value / 100; };
      strength.oninput = apply; apply();
      body.append(element("h4", { textContent: "Colour strength" }), strength);
    }
    body.append(element("h4", { textContent: "Background" }));
    Object.keys(BASEMAPS).forEach(name => {
      const [label, input] = check(name, 0, name === (root.baseName || "Satellite"), "radio", null, "tsm-base");
      input.onchange = () => { root.baseName = name; setBase(name); };
      body.append(label);
    });
  };
  const toggle = find(".tsm-layers > button");
  toggle.onclick = () => { const body = find(".tsm-body"); body.hidden = !body.hidden; toggle.ariaExpanded = String(!body.hidden); };
  if (root.clientWidth < 600) toggle.click();

  // ---- called every time Python sends new data
  let focusId = null;
  root.update = data => {
    const text = JSON.stringify(data.aoi ?? null);
    if (text !== shapeText) {                   // the area was changed by Python
      shapeText = text; stopTools();
      setShape(data.aoi ? L.geoJSON(data.aoi, { style: SHAPE, pmIgnore: false }).getLayers()[0].addTo(map) : null);
    }
    ["rectangle", "polygon", "edit", "clear"].forEach(name => { tool(name).hidden = !data.canDraw; });
    find(".tsm-tools hr").hidden = !data.canDraw;
    if (data.result?.id !== resultId || !resultId && !find(".tsm-body").children.length) {
      resultId = data.result?.id;
      [layers.before, layers.after, ...Object.values(layers.classes)].forEach(layer => layer?.remove());
      layers.before = layers.after = null; layers.classes = {}; split = null; clip();
      if (data.result) {
        const { bounds, images, classes } = data.result;
        const add = (url, pane) => L.imageOverlay(url, bounds, { pane });
        if (images.before) { layers.before = add(images.before, "before"); layers.after = add(images.after, "after").addTo(map); }
        for (const [id, url] of Object.entries(classes)) layers.classes[id] = add(url, "change").addTo(map);
      }
      panel(data.result);
    }
    find(".tsm-demo").hidden = !data.demo; find(".tsm-demo").textContent = data.demo || "";
    if (data.focus && data.focus.id !== focusId) {
      focusId = data.focus.id; land();
      // leave room for the toolbar on the left and the layer panel on the right
      const wide = root.clientWidth > 700;
      map.fitBounds(data.focus.bounds, { paddingTopLeft: [wide ? 60 : 20, 20], paddingBottomRight: [wide ? 255 : 20, 50], maxZoom: 16 });
    }
    refreshTools();
  };
}

/* Start with the whole Earth, fly to India, then fade into the real map.
   Skipped when the user already has a place, an area or a result to look at. */
function flyToIndia(root, map) {
  const canvas = root.querySelector(".tsm-globe"), { focus, aoi, result } = root.data;
  if (focus || aoi || result) return () => {};
  let globe = null, landed = false;
  const land = () => {
    if (landed) return;
    landed = true; clearTimeout(limit);
    globe?.finish();
    root.classList.remove("flying"); canvas.classList.add("away");
    setTimeout(() => { globe?.stop(); canvas.hidden = true; }, 1000);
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
