/* The area viewer: a large window that shows only the selected area.

   Compare    a line inside the area; left of it is Before, right of it is After
   Timeline   a slideshow of every photo of the area, oldest first

   Two kinds of pictures:
     photo      sharp photos (about 0.5 m) from Esri's World Imagery archive. For looking only.
     measured   the Sentinel-2 images (10 m) that the analysis really used.                 */

// One copy of the archive per year: [name of the copy, its list of photo dates].
// The photo inside a copy is often older than the copy, so we always ask for and show its real date.
const ARCHIVE = [["5844", "2014_r21"], ["28163", "2015_r23"], ["18966", "2016_r22"], ["25521", "2017_r19"],
  ["23448", "2018_r17"], ["4756", "2019_r16"], ["29260", "2020_r16"], ["26120", "2021_r17"], ["45134", "2022_r15"],
  ["56102", "2023_r11"], ["16453", "2024_r13"], ["13192", "2025_r12"], ["12718", "2026_r12"]];
const PHOTO_URL = id => `https://wayback.maptiles.arcgis.com/arcgis/rest/services/World_Imagery/WMTS/1.0.0/default028mm/MapServer/tile/${id}/{z}/{y}/{x}`;
const VIEWS = {
  natural: ["Natural", "The image as our eyes would see it. Colours of both dates are matched for viewing."],
  plants: ["Plants", "Plant health (NDVI)", "#7a4b2a,#d9b77c,#d8e29a,#5fae4a,#0c5a2a", "Bare", "Dense plants"],
  water: ["Water", "Open water (NDWI)", "#6b5a45,#cdbf9f,#dff0f2,#4fa3d9,#0b3c8c", "Dry", "Water"],
  built: ["Built-up", "Buildings and bare ground (NDBI)", "#14532d,#8fbf8a,#f0ead6,#ef8a47,#a11d2c", "Plants", "Built or bare"],
};
const dateCache = new Map();

/* A sharp photo as a map layer. It always takes the next finer map pieces (128 instead of
   256 screen pixels each), so photos are crisp on high-resolution screens too. A piece
   that fails is asked for again, so no holes stay in the picture. */
function sharpPhoto(id, options = {}) {
  const layer = L.tileLayer(PHOTO_URL(id), { tileSize: 128, zoomOffset: 1, maxZoom: 19, maxNativeZoom: 17,
    attribution: "Photos: Esri World Imagery, Maxar, Vantor", ...options });
  layer.on("tileerror", ({ tile }) => {
    tile.tries = (tile.tries || 0) + 1;
    if (tile.tries <= 3) { const url = tile.src.split("?")[0]; setTimeout(() => { tile.src = `${url}?try=${tile.tries}`; }, 600 * tile.tries); }
  });
  return layer;
}

async function photoDate(list, [lat, lon], zoom) {
  // the archive has one list per zoom step; both give the same photo we see on screen
  const layer = Math.min(12, Math.max(4, 23 - zoom)), key = `${list}/${layer}/${lat.toFixed(3)}/${lon.toFixed(3)}`;
  if (!dateCache.has(key)) dateCache.set(key, (async () => {
    try { const known = localStorage.getItem("terrascope " + key); if (known) return JSON.parse(known); } catch { /* storage is off */ }
    const point = encodeURIComponent(JSON.stringify({ x: lon, y: lat, spatialReference: { wkid: 4326 } }));
    const url = `https://metadata.maptiles.arcgis.com/arcgis/rest/services/World_Imagery_Metadata_${list}/MapServer/${layer}/query`
      + `?f=json&geometry=${point}&geometryType=esriGeometryPoint&inSR=4326&spatialRel=esriSpatialRelIntersects&outFields=SRC_DATE,SRC_RES&returnGeometry=false`;
    for (let attempt = 0; attempt < 2; attempt++) {
      try {
        const answer = await (await fetch(url, { signal: AbortSignal.timeout(20000) })).json();
        const found = answer.features?.[0]?.attributes, text = String(found?.SRC_DATE ?? "");
        const result = /^\d{8}$/.test(text) ? { day: `${text.slice(0, 4)}-${text.slice(4, 6)}-${text.slice(6)}`, detail: Number(found.SRC_RES) } : null;
        try { if (result) localStorage.setItem("terrascope " + key, JSON.stringify(result)); } catch { /* not important */ }
        return result;
      } catch { /* the service is sometimes slow: try once more */ }
    }
    return null;
  })());
  return dateCache.get(key);
}

const showDay = day => new Date(day + "T00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

function createViewer(root) {
  const box = root.querySelector(".tsv"), find = selector => box.querySelector(selector);
  const map = L.map(find(".tsv-map"), { zoomControl: false, zoomSnap: 0.05, attributionControl: true, minZoom: 9, maxZoom: 19 }).setView([20, 80], 12);
  map.attributionControl.setPrefix(false);
  L.control.scale({ position: "bottomright", imperial: false }).addTo(map);
  ["before", "after", "change", "names", "shade"].forEach((name, i) => { const pane = map.createPane(name); pane.style.zIndex = 410 + i * 10; if (i > 1) pane.style.pointerEvents = "none"; });
  const measure = addMeasure(map, find("[data-tool=measure]"), find(".tsv-note"));

  const names = L.tileLayer(NAMES[1], { pane: "names", maxZoom: 19, maxNativeZoom: 18 }).addTo(map);   // only names: road lines would hide the photo
  let area = null, mode = "compare", source = "photo", view = "natural", split = 0.5, outlines = true, matched = true;
  let frames = [], picked = { before: null, after: null }, choosing = "before", playing = null, current = 0, visit = 0, userPicked = false;
  let active = [], overlays = [];

  // ---- the line, always inside the area
  const corners = () => {
    const to = map.latLngToContainerPoint.bind(map), a = to(area.bounds.getNorthWest()), b = to(area.bounds.getSouthEast());
    return { left: a.x, top: a.y, right: b.x, bottom: b.y };
  };
  const place = () => {
    if (!area) return;
    const { left, top, right, bottom } = corners(), x = left + (right - left) * split;
    const shift = map.containerPointToLayerPoint([0, 0]), size = map.getSize();
    const cut = (name, from, to) => { map.getPane(name).style.clip = `rect(${top + shift.y}px,${to + shift.x}px,${bottom + shift.y}px,${from + shift.x}px)`; };
    const comparing = mode === "compare";
    cut("before", left, comparing ? x : left); cut("after", comparing ? x : left, right);
    const line = find(".tsv-line");
    line.hidden = find(".tsv-old").hidden = find(".tsv-new").hidden = !comparing;
    const upper = Math.max(top, 0), lower = Math.min(bottom, size.y);
    Object.assign(line.style, { left: x + "px", top: upper + "px", height: Math.max(0, lower - upper) + "px" });
    Object.assign(find(".tsv-old").style, { left: Math.max(left, 0) + 10 + "px", top: upper + 10 + "px" });
    Object.assign(find(".tsv-new").style, { right: size.x - Math.min(right, size.x) + 10 + "px", top: upper + 10 + "px" });
  };
  map.on("move zoom zoomend resize viewreset", place);
  const line = find(".tsv-line");
  line.onpointerdown = event => { line.setPointerCapture(event.pointerId); event.preventDefault(); };
  line.onpointermove = event => {
    if (!line.hasPointerCapture(event.pointerId)) return;
    const { left, right } = corners(), frame = find(".tsv-map").getBoundingClientRect();
    split = Math.min(1, Math.max(0, (event.clientX - frame.left - left) / (right - left))); place();
  };
  line.onkeydown = event => {
    const step = { ArrowLeft: -0.03, ArrowRight: 0.03 }[event.key];
    if (step) { event.preventDefault(); event.stopPropagation(); split = Math.min(1, Math.max(0, split + step)); place(); }
  };

  // ---- pictures on the map
  const photoLayer = (frame, pane, opacity = 1) => {
    const layer = sharpPhoto(frame.id, { pane, opacity, bounds: area.bounds, keepBuffer: 1, className: "tsv-smooth" });
    layer.frame = frame;
    layer.on("loading load remove", () => setTimeout(() => {   // say so while a photo on the screen is not complete
      find(".tsv-loading").hidden = !active.some(item => item.isLoading?.() && item.options.opacity > 0);
    }));
    layer.addTo(map);
    return layer;
  };
  const pictureLayer = (url, when) => {         // some pictures are still being made: ask again until they exist
    const layer = L.imageOverlay(url, area.pictures.bounds, { pane: when, attribution: area.demo ? "Drawn test pattern" : "Images: Sentinel-2 (Copernicus)" });
    let tries = 0;
    layer.on("error", () => { if (++tries < 30) setTimeout(() => { if (active.includes(layer)) layer.setUrl(`${url}?try=${tries}`); }, 700); });
    return layer.addTo(map);
  };
  /* The timeline loads only the photo on the screen and the next one. The old photo
     stays visible until the new one is complete, so the screen never flashes. */
  const frameLayer = frame => {
    let layer = active.find(item => item.frame === frame);
    if (!layer) {
      layer = photoLayer(frame, "after", 0); active.push(layer);
      layer.ready = new Promise(done => { layer.once("load", done); setTimeout(done, 12000); });   // complete, or at most 12 seconds
      thumbnail(frame).then(tint);              // its average colour is needed to match the warmth
    }
    return layer;
  };
  const showFrame = () => {
    const wanted = frames[current];
    if (!wanted) return Promise.resolve();
    return frameLayer(wanted).ready.then(() => {
      if (mode !== "timeline" || frames[current] !== wanted) return;
      active.forEach(layer => layer.setOpacity(layer.frame === wanted ? 1 : 0));
      if (frames.length > 1) frameLayer(frames[(current + 1) % frames.length]);
      tint();
    });
  };
  const tint = () => {                          // same warmth for every photo as for the newest one
    const reference = frames.at(-1)?.look;
    active.forEach(layer => {
      const look = layer.frame?.look, node = layer.getContainer?.();
      if (!node) return;
      if (!matched || !look || !reference || look === reference) { node.style.filter = ""; return; }
      const id = `tsv-tint-${layer.frame.id}`;
      let filter = root.querySelector("#" + id);
      if (!filter) {
        filter = document.createElementNS("http://www.w3.org/2000/svg", "filter");
        filter.id = id; filter.setAttribute("color-interpolation-filters", "sRGB");
        const change = document.createElementNS("http://www.w3.org/2000/svg", "feComponentTransfer");
        ["R", "G", "B"].forEach((letter, i) => {
          const gain = Math.min(1.5, Math.max(0.67, reference.spread[i] / look.spread[i]));
          const part = document.createElementNS("http://www.w3.org/2000/svg", "feFunc" + letter);
          part.setAttribute("type", "linear"); part.setAttribute("slope", gain);
          part.setAttribute("intercept", (reference.middle[i] - look.middle[i] * gain) / 255);
          change.append(part);
        });
        filter.append(change); root.querySelector(".tsv-filters").append(filter);
      }
      node.style.filter = `url(#${id})`;
    });
  };
  const draw = () => {
    active.forEach(layer => layer.remove()); active = [];
    if (!area) return;
    if (source === "measured") {
      const pictures = area.pictures.views[view];
      ["before", "after"].forEach(when => active.push(pictureLayer(pictures[when], when)));
    } else if (mode === "timeline") {
      showFrame();
    } else ["before", "after"].forEach(when => { if (picked[when]) active.push(photoLayer(picked[when], when)); });
    tint(); place(); label();
  };
  const label = () => {
    const text = frame => frame.day ? showDay(frame.day) : frame.asked ? "date unknown" : "(finding the date)";
    const measuredDates = area.dates || {};
    find(".tsv-old b").textContent = source === "measured" ? measuredDates.before || "" : picked.before ? text(picked.before) : "";
    find(".tsv-new b").textContent = source === "measured" ? measuredDates.after || "" : picked.after ? text(picked.after) : "";
    find(".tsv-year").hidden = mode !== "timeline" || !frames.length;
    if (frames[current]) find(".tsv-year").textContent = text(frames[current]);
    box.querySelectorAll(".tsv-strip button").forEach((button, i) => {
      const frame = frames[i];
      button.classList.toggle("on", mode === "timeline" ? i === current : frame === picked.before || frame === picked.after);
      button.dataset.role = mode === "timeline" ? "" : frame === picked.before ? "Before" : frame === picked.after ? "After" : "";
    });
    find(".tsv-tools").dataset.source = source; box.dataset.mode = mode; box.dataset.source = source;
    find(".tsv-legend").hidden = source !== "measured" || view === "natural";
    if (source === "measured") {
      const [, title, colors, low, high] = VIEWS[view];
      if (colors) find(".tsv-legend").innerHTML = `<span>${title}</span><small>${low}</small><i style="background:linear-gradient(90deg,${colors})"></i><small>${high}</small>`;
    }
    find(".tsv-about").textContent = area.demo ? "A drawn test pattern. These are not satellite images."
      : source === "measured"
      ? `Measured images: Sentinel-2, one pixel is 10 m. ${view === "natural" ? "Colours are matched for viewing; the analysis uses the original values." : ""}`
      : "Sharp photos are for looking only. The change is measured on Sentinel-2, so dates can differ a little.";
  };

  // ---- the strip of photos
  const thumbnail = frame => frame.small ||= drawThumbnail(frame);   // each one is loaded only once
  const drawThumbnail = async frame => {        // a small picture of the area, joined from map tiles
    const wide = level => map.project(area.bounds.getSouthEast(), level).x - map.project(area.bounds.getNorthWest(), level).x;
    let zoom = 10;                              // the first level with at least as much detail as the small picture
    while (zoom < 18 && wide(zoom) < frame.canvas.width) zoom++;
    const a = map.project(area.bounds.getNorthWest(), zoom), b = map.project(area.bounds.getSouthEast(), zoom);
    const canvas = frame.canvas, pen = canvas.getContext("2d", { willReadFrequently: true });
    const scale = Math.max(canvas.width / (b.x - a.x), canvas.height / (b.y - a.y));
    const x0 = (a.x + b.x) / 2 - canvas.width / scale / 2, y0 = (a.y + b.y) / 2 - canvas.height / scale / 2;
    const jobs = [];
    for (let x = Math.floor(x0 / 256); x * 256 < x0 + canvas.width / scale; x++)
      for (let y = Math.floor(y0 / 256); y * 256 < y0 + canvas.height / scale; y++) jobs.push(new Promise(done => {
        const tile = new Image();
        tile.crossOrigin = "anonymous";
        tile.onload = () => { pen.drawImage(tile, (x * 256 - x0) * scale, (y * 256 - y0) * scale, 256 * scale + 0.7, 256 * scale + 0.7); done(true); };
        tile.onerror = () => done(false);
        tile.src = PHOTO_URL(frame.id).replace("{z}", zoom).replace("{x}", x).replace("{y}", y);
      }));
    if (!(await Promise.all(jobs)).every(Boolean)) return;
    try {                                       // average colour and contrast, for matching the warmth
      const data = pen.getImageData(0, 0, canvas.width, canvas.height).data, sum = [0, 0, 0], square = [0, 0, 0], count = data.length / 4;
      for (let i = 0; i < data.length; i += 4) for (let c = 0; c < 3; c++) { sum[c] += data[i + c]; square[c] += data[i + c] ** 2; }
      const middle = sum.map(value => value / count);
      frame.look = { middle, spread: square.map((value, c) => Math.max(8, Math.sqrt(value / count - middle[c] ** 2))) };
    } catch { /* colours stay as they are */ }
  };
  const nearest = day => frames.reduce((best, frame) => {
    const distance = frame.day ? Math.abs(new Date(frame.day) - new Date(day)) : Infinity;
    return !best || distance < best.distance ? { frame, distance } : best;
  }, null)?.frame;
  const choosePair = () => {
    if (userPicked || !frames.length) return;
    picked.before = nearest(area.periods.before) || frames[0];
    picked.after = nearest(area.periods.after) || frames.at(-1);
    if (picked.before === picked.after) { const i = frames.indexOf(picked.after); picked.before = frames[Math.max(0, i - 1)]; picked.after = frames[Math.max(1, i)] || frames[i]; }
  };
  const seen = new IntersectionObserver(entries => entries.forEach(entry => {   // load a small picture when it comes into view
    if (entry.isIntersecting && entry.target.frame) { seen.unobserve(entry.target); thumbnail(entry.target.frame).then(tint); }
  }), { root: find(".tsv-strip"), rootMargin: "0px 200px" });
  const drawStrip = () => {
    seen.disconnect();
    const strip = find(".tsv-strip");
    strip.replaceChildren(...frames.map((frame, i) => {
      const button = document.createElement("button");
      button.type = "button";
      const text = document.createElement("span");
      text.textContent = frame.day ? new Date(frame.day + "T00:00").toLocaleDateString("en-GB", { month: "short", year: "numeric" }) : frame.asked ? "Date unknown" : "\u2026";
      frame.text = text; button.frame = frame; seen.observe(button);
      button.append(frame.canvas, text);
      button.title = frame.day ? `Photo taken ${showDay(frame.day)}${frame.detail ? `, detail ${frame.detail} m` : ""}` : "The service did not give the photo date";
      button.onclick = () => {
        if (mode === "timeline") { stop(); go(i); return; }
        userPicked = true; picked[choosing] = frame;
        const [a, b] = [picked.before, picked.after];
        if (a?.day && b?.day && a.day > b.day) [picked.before, picked.after] = [b, a];
        draw();
      };
      return button;
    }));
  };
  const loadFrames = async () => {
    const mine = ++visit, middle = area.bounds.getCenter();
    frames = []; userPicked = false; picked = { before: null, after: null }; current = 0;
    root.querySelector(".tsv-filters").replaceChildren();
    if (!area.sharp) { drawStrip(); return; }
    const zoom = Math.round(map.getZoom());
    const all = ARCHIVE.map(([id, list]) => ({ id, list, year: list.slice(0, 4), day: null, asked: false, canvas: Object.assign(document.createElement("canvas"), { width: 304, height: 184 }) }));
    // show everything at once: first guess the pair by year, then correct it when the real dates arrive
    frames = all; current = all.length - 1;
    const guess = when => all.find(frame => frame.year === area.periods[when].slice(0, 4)) || (when === "before" ? all[5] : all.at(-1));
    picked = { before: guess("before"), after: guess("after") };
    drawStrip(); draw();
    [picked.before, picked.after, all.at(-1)].forEach(frame => thumbnail(frame).then(() => { if (mine === visit) tint(); }));   // these first
    await Promise.all(all.map(async frame => {
      const found = await photoDate(frame.list, [middle.lat, middle.lng], zoom);
      frame.asked = true;
      if (found) Object.assign(frame, found);
      if (mine === visit) { if (frame.day) frame.text.textContent = new Date(frame.day + "T00:00").toLocaleDateString("en-GB", { month: "short", year: "numeric" }); label(); }
    }));
    if (mine !== visit) return;
    const days = new Set(), shown = frames[current];   // several copies can hold the same photo: keep one
    let kept = all.filter(frame => !frame.day || !days.has(frame.day) && days.add(frame.day));
    if (days.size) kept = kept.filter(frame => frame.day);
    kept.sort((a, b) => (a.day || a.year).localeCompare(b.day || b.year));
    const same = frame => kept.includes(frame) ? frame : kept.find(other => other.day === frame?.day) || kept.at(-1);
    frames = kept;
    current = Math.max(0, frames.indexOf(same(shown)));
    if (userPicked) picked = { before: same(picked.before), after: same(picked.after) };
    choosePair(); drawStrip(); draw();
    if (frames.length) thumbnail(frames.at(-1)).then(tint);
  };

  // ---- slideshow
  const go = number => {
    current = (number + frames.length) % frames.length;
    const shown = showFrame();
    label();
    box.querySelectorAll(".tsv-strip button")[current]?.scrollIntoView({ block: "nearest", inline: "center", behavior: "smooth" });
    return shown;
  };
  const stop = () => { clearTimeout(playing); playing = null; find("[data-tool=play] .ico").textContent = "play_arrow"; };
  const play = () => {
    if (playing) { stop(); return; }
    if (mode !== "timeline") setMode("timeline");
    if (frames.length < 2) return;
    if (current === frames.length - 1) go(0);
    find("[data-tool=play] .ico").textContent = "pause";
    const next = () => { playing = setTimeout(async () => {   // wait for the photo, then start counting again
      const mine = playing;
      await go(current + 1);
      if (playing === mine) next();
    }, Number(find(".tsv-speed").value)); };
    next();
  };
  find(".tsv-speed").onchange = () => { if (playing) { stop(); play(); } };

  // ---- buttons
  const press = (group, name) => box.querySelectorAll(`[data-${group}]`).forEach(button => button.setAttribute("aria-pressed", String(button.dataset[group] === name)));
  const setMode = name => { if (name === "timeline" && source === "measured") setSource("photo"); stop(); mode = name; press("mode", name); draw(); };
  const setSource = name => { source = name; press("source", name); if (name === "measured" && mode === "timeline") { stop(); mode = "compare"; press("mode", mode); } if (!moved) fit(); draw(); };
  box.querySelectorAll("[data-mode]").forEach(button => button.onclick = () => setMode(button.dataset.mode));
  box.querySelectorAll("[data-source]").forEach(button => button.onclick = () => setSource(button.dataset.source));
  box.querySelectorAll("[data-view]").forEach(button => button.onclick = () => { view = button.dataset.view; press("view", view); draw(); });
  box.querySelectorAll("[data-choose]").forEach(button => button.onclick = () => { choosing = button.dataset.choose; press("choose", choosing); });
  find("[data-tool=play]").onclick = play;
  find("[data-tool=in]").onclick = () => { moved = true; map.zoomIn(1); }; find("[data-tool=out]").onclick = () => { moved = true; map.zoomOut(1); };
  find("[data-tool=fit]").onclick = () => { moved = false; fit(); };
  find("[data-tool=match]").onclick = event => { matched = !matched; event.currentTarget.setAttribute("aria-pressed", String(matched)); tint(); };
  find("[data-tool=names]").onclick = event => { const on = !map.hasLayer(names); on ? names.addTo(map) : names.remove(); event.currentTarget.setAttribute("aria-pressed", String(on)); };
  find(".tsv-close").onclick = () => close();
  const runButton = () => document.querySelector(".st-key-run_analysis button");   // the Run button in the bar below the map
  root.querySelector(".tsv-shadow").onclick = ({ clientX, clientY }) => {
    const place = runButton()?.getBoundingClientRect();     // the user can see that button through the shadow, so a click there must work
    const onRun = place && clientX > place.left && clientX < place.right && clientY > place.top && clientY < place.bottom;
    close();
    if (onRun && !area.pictures) runButton().click();
  };
  box.onkeydown = event => { if (event.key === "Escape") close(); };
  let moved = false;                            // after the user moved the map, keep that view
  map.on("dragstart", () => { moved = true; }); find(".tsv-map").addEventListener("wheel", () => { moved = true; }, { passive: true });
  const fit = () => map.fitBounds(area.bounds, { paddingTopLeft: [60, 14], paddingBottomRight: [60, source === "measured" ? 64 : 20], animate: false });

  // ---- detected changes
  const drawChanges = () => {
    overlays.forEach(layer => layer.remove()); overlays = [];
    const chips = find(".tsv-chips");
    if (!area.pictures) { chips.innerHTML = '<button type="button" class="tsv-run">Run analysis</button><p>to measure what changed here.</p>';
      chips.firstChild.onclick = () => { close(); runButton()?.click(); };
      return;
    }
    const layers = {};
    const refresh = () => {
      overlays.forEach(layer => layer.remove()); overlays = [];
      for (const [id, on] of Object.entries(layers)) if (on)
        overlays.push(L.imageOverlay(area.pictures[outlines ? "line" : "fill"][id], area.pictures.bounds, { pane: "change", opacity: outlines ? 1 : 0.6, className: "tsv-sharp" }).addTo(map));
    };
    const buttons = area.classes.map(({ id, name, color, size, skipped }) => {
      const button = document.createElement("button");
      button.type = "button"; button.disabled = skipped;
      button.innerHTML = `<i style="background:${color}"></i>${name} <b>${size}</b>`;
      layers[id] = !skipped;
      button.setAttribute("aria-pressed", String(!skipped));
      button.onclick = () => { layers[id] = !layers[id]; button.setAttribute("aria-pressed", String(layers[id])); refresh(); };
      return button;
    });
    const style = document.createElement("button");
    style.type = "button"; style.className = "tsv-style";
    const name = () => { style.textContent = outlines ? "Fill the changes" : "Show outlines only"; };
    style.onclick = () => { outlines = !outlines; name(); refresh(); };
    name(); chips.replaceChildren(...buttons, style); refresh();
  };

  let shade = null, before = null;
  const close = () => { stop(); visit++; box.hidden = root.querySelector(".tsv-shadow").hidden = true; measure.clear(); before?.focus?.(); };
  const open = next => {
    before = document.activeElement;
    area = { ...next, bounds: next.shape ? L.geoJSON(next.shape).getBounds() : L.latLngBounds(next.pictures.bounds) };
    box.hidden = root.querySelector(".tsv-shadow").hidden = false;
    find(".tsv-title").textContent = area.title;
    find("[data-source=photo]").disabled = !area.sharp; find("[data-source=measured]").disabled = !area.pictures?.views.natural;
    find(".tsv-demo").hidden = !area.demo; find(".tsv-demo").textContent = area.demo || "";
    stop(); mode = "compare"; split = 0.5; source = area.sharp ? "photo" : "measured"; view = "natural";
    press("mode", mode); press("source", source); press("view", view); press("choose", choosing = "before");
    moved = false; map.invalidateSize({ animate: false }); map.setMaxBounds(null); fit(); map.setMaxBounds(area.bounds.pad(0.6));
    shade?.remove();
    const world = [[-89, -179], [-89, 179], [89, 179], [89, -179]];
    const hole = area.shape ? area.shape.coordinates[0].map(([lon, lat]) => [lat, lon])
      : [area.bounds.getSouthWest(), area.bounds.getNorthWest(), area.bounds.getNorthEast(), area.bounds.getSouthEast()];
    shade = L.polygon([world, hole], { pane: "shade", color: "#ffd24a", weight: 2, fillColor: "#0b0f13", fillOpacity: 0.94, interactive: false, pmIgnore: true }).addTo(map);
    active.forEach(layer => layer.remove()); active = [];
    drawChanges(); drawStrip();
    if (area.sharp) loadFrames(); else { frames = []; draw(); }
    find(".tsv-close").focus({ preventScroll: true });
  };
  new ResizeObserver(() => { if (!box.hidden) { map.invalidateSize({ animate: false }); if (!moved && area) fit(); place(); } }).observe(find(".tsv-map"));
  return { open, close, get isOpen() { return !box.hidden; } };
}

/* Measure a distance: click points, double-click to finish. From three points it also gives the area. */
function addMeasure(map, button, note) {
  let on = false, points = [], line = null, dots = [];
  const earth = 6371008.8;
  const text = () => {
    let length = 0;
    for (let i = 1; i < points.length; i++) length += map.distance(points[i - 1], points[i]);
    let result = length < 1000 ? `${length.toFixed(0)} m` : `${(length / 1000).toFixed(2)} km`;
    if (points.length > 2) {
      const rad = Math.PI / 180;
      let sum = 0;
      points.forEach((p, i) => { const q = points[(i + 1) % points.length]; sum += (q.lng - p.lng) * rad * (2 + Math.sin(p.lat * rad) + Math.sin(q.lat * rad)); });
      result += `, closed shape ${(Math.abs(sum) * earth * earth / 2 / 10000).toFixed(1)} ha`;
    }
    return result;
  };
  const refresh = () => {
    note.hidden = !on && points.length < 2;
    note.textContent = points.length < 2 ? "Click points on the map to measure. Double-click to finish." : text();
    button.setAttribute("aria-pressed", String(on));
  };
  const clear = () => { on = false; points = []; line?.remove(); line = null; dots.forEach(dot => dot.remove()); dots = []; map.getContainer().classList.remove("tsm-cross"); map.doubleClickZoom.enable(); refresh(); };
  const finish = () => { on = false; map.getContainer().classList.remove("tsm-cross"); setTimeout(() => map.doubleClickZoom.enable(), 300); refresh(); };
  map.on("click", event => {
    if (!on) return;
    if (points.length && map.distance(points.at(-1), event.latlng) < 0.5) return;
    points.push(event.latlng);
    dots.push(L.circleMarker(event.latlng, { radius: 4, color: "#fff", fillColor: "#07090c", fillOpacity: 1, weight: 2, pmIgnore: true, interactive: false }).addTo(map));
    line ? line.setLatLngs(points) : line = L.polyline(points, { color: "#fff", weight: 2.5, dashArray: "6 5", pmIgnore: true, interactive: false }).addTo(map);
    refresh();
  });
  map.on("dblclick", () => { if (on) finish(); });
  const start = () => { clear(); on = true; map.doubleClickZoom.disable(); map.getContainer().classList.add("tsm-cross"); refresh(); };
  button.onclick = () => on || points.length ? clear() : start();
  return { clear, get on() { return on; } };
}
