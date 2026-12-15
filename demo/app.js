/* Every Minute Counts: 3D map demo.
 * Data: window.EMC_DATA, written by scripts/06_build_demo.py.
 * Libraries: deck.gl (layers, camera) on a MapLibre basemap. No build step.
 */
(() => {
  const D = window.EMC_DATA;
  if (!D) {
    document.body.insertAdjacentHTML("beforeend",
      '<div style="position:absolute;inset:0;display:grid;place-items:center;color:#fff;font:16px Inter,sans-serif;text-align:center;padding:40px">' +
      "No data yet. Run <code>python scripts/06_build_demo.py --city sf</code> and reload.</div>");
    return;
  }
  const {ColumnLayer, ScatterplotLayer, PathLayer, PolygonLayer, ArcLayer, TripsLayer, IconLayer, SimpleMeshLayer} = deck;
  const $ = (id) => document.getElementById(id);
  const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const THR = D.threshold;
  // Basemap: OpenStreetMap vector tiles from OpenFreeMap (free, no key). One style holds a dark
  // theme (3D story, compare) and a "city" theme (street map with 3D buildings); setTheme()
  // switches between them by toggling layer visibility.
  const TILES = "https://tiles.openfreemap.org/planet";
  const FONT = ["Noto Sans Regular"];
  const ROADS = ["motorway", "trunk", "primary", "secondary", "tertiary", "minor", "service"];
  const roadW = (k) => ["interpolate", ["exponential", 1.6], ["zoom"], 11, 0.4 * k, 14, 2 * k, 17, 9 * k];
  function buildStyle() {
    const L = [];
    const add = (o) => L.push({source: "omt", ...o});
    L.push({id: "bg", type: "background", paint: {"background-color": "#07080d"}});
    // dark theme
    add({id: "d-water", type: "fill", "source-layer": "water", paint: {"fill-color": "#0c1424"}});
    add({id: "d-park", type: "fill", "source-layer": "park", paint: {"fill-color": "#0d1813", "fill-opacity": 0.9}});
    add({id: "d-roads", type: "line", "source-layer": "transportation",
         filter: ["in", ["get", "class"], ["literal", ["motorway", "trunk", "primary", "secondary"]]],
         paint: {"line-color": "#1b2030", "line-width": roadW(0.8)}});
    // city theme
    add({id: "c-landcover", type: "fill", "source-layer": "landcover",
         filter: ["in", ["get", "class"], ["literal", ["grass", "wood", "farmland"]]],
         paint: {"fill-color": "#9cc08a", "fill-opacity": 0.8}});
    add({id: "c-park", type: "fill", "source-layer": "park", paint: {"fill-color": "#6f9a5c", "fill-opacity": 0.9}});
    add({id: "c-water", type: "fill", "source-layer": "water", paint: {"fill-color": "#9db6e3"}});
    add({id: "c-rail", type: "line", "source-layer": "transportation", filter: ["==", ["get", "class"], "rail"],
         paint: {"line-color": "#b8b0a5", "line-width": 1.2, "line-dasharray": [3, 2]}});
    add({id: "c-roads", type: "line", "source-layer": "transportation",
         filter: ["in", ["get", "class"], ["literal", ROADS]], layout: {"line-cap": "round", "line-join": "round"},
         paint: {"line-color": ["match", ["get", "class"], ["motorway", "trunk"], "#e8c79a", ["primary", "secondary"], "#e6dccd", "#f3eee6"],
                 "line-width": ["interpolate", ["exponential", 1.6], ["zoom"], ...[[11, 0.4], [14, 2], [17, 9]].flatMap(([z, w]) =>
                   [z, ["match", ["get", "class"], ["motorway", "trunk"], 1.6 * w, ["primary", "secondary"], 1.2 * w, 0.7 * w]])]}});
    add({id: "c-building-3d", type: "fill-extrusion", "source-layer": "building", minzoom: 13,
         paint: {"fill-extrusion-color": ["interpolate", ["linear"], ["get", "render_height"], 0, "#b9bcc4", 60, "#9ea3ae", 200, "#8a909d"],
                 "fill-extrusion-height": ["get", "render_height"], "fill-extrusion-base": ["get", "render_min_height"],
                 "fill-extrusion-opacity": 0.95}});
    add({id: "c-road-labels", type: "symbol", "source-layer": "transportation_name", minzoom: 14,
         filter: ["in", ["get", "class"], ["literal", ["primary", "secondary", "tertiary", "trunk"]]],
         layout: {"symbol-placement": "line", "text-field": ["get", "name"], "text-font": FONT, "text-size": 11},
         paint: {"text-color": "#6b6258", "text-halo-color": "#f4f1ec", "text-halo-width": 1.5}});
    // labels for both themes
    add({id: "l-place", type: "symbol", "source-layer": "place",
         filter: ["in", ["get", "class"], ["literal", ["suburb", "neighbourhood", "quarter"]]],
         layout: {"text-field": ["get", "name"], "text-font": FONT, "text-size": 12, "text-transform": "uppercase",
                  "text-letter-spacing": 0.08, "text-max-width": 8},
         paint: {"text-color": "#8e96ad", "text-halo-color": "#07080d", "text-halo-width": 1.2}});
    return {version: 8, sources: {omt: {type: "vector", url: TILES}},
            glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
            light: {anchor: "viewport", color: "#ffffff", intensity: 0.35}, layers: L};
  }
  // every view sits on the real city; its colors follow the time of day (see updateSky)
  const THEMES = {
    dark: {bg: "#0a0f1f", on: ["c-"], labels: true, label: ["#c3cbe6", "#0a0f1f"]},
    compare: {bg: "#0a0f1f", on: ["c-"], labels: true, label: ["#c3cbe6", "#0a0f1f"]},
    city: {bg: "#0a0f1f", on: ["c-"], labels: true, label: ["#c3cbe6", "#0a0f1f"]},
  };
  let theme = "dark";
  function setTheme(t) {
    theme = t;
    if (!map.getLayer("bg")) { map.once("styledata", () => setTheme(theme)); return; }   // style not parsed yet
    const th = THEMES[t];
    map.setPaintProperty("bg", "background-color", th.bg);
    for (const l of map.getStyle().layers) {
      if (l.id === "bg" || !/^(d|c|l)-/.test(l.id)) continue;
      const show = l.id.startsWith("l-") ? th.labels : th.on.some((p) => l.id.startsWith(p));
      map.setLayoutProperty(l.id, "visibility", show ? "visible" : "none");
    }
    map.setPaintProperty("l-place", "text-color", th.label[0]);
    map.setPaintProperty("l-place", "text-halo-color", th.label[1]);
    lastSky = null;
  }

  // ---------- colors: diverging red <-> gray <-> blue on the chance of reaching a call in time
  const RED = [255, 79, 99], MID = [91, 94, 107], BLUE = [70, 180, 255];
  const mix = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * t));
  const covColor = (c) => (c < 0.5 ? mix(RED, MID, c / 0.5) : mix(MID, BLUE, (c - 0.5) / 0.5));
  const DEMAND_LO = [48, 40, 110], DEMAND_HI = [186, 170, 255];   // one hue, dark -> light
  const css = (c, a = 1) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;
  const pct = (v, d = 1) => (v == null ? "–" : (100 * v).toFixed(d) + "%");

  // ---------- data prep
  const zones = D.zones.map(([lon, lat, calls, nb], i) => ({i, position: [lon, lat], calls, nb}));
  const maxCalls = Math.max(...zones.map((z) => z.calls));
  const sites = D.sites.map(([lon, lat, st, sid], i) => ({i, position: [lon, lat], station: !!st, sid}));
  const S = Object.fromEntries(D.scenarios.map((s) => [s.key, s]));
  const keys = D.scenarios.map((s) => s.key);
  const CUR = "current";
  const OPT = keys.find((k) => k.startsWith("optimized") && k.endsWith("_p" + D.n_stations)) ||
              keys.find((k) => k.startsWith("optimized"));
  const FAIR = keys.find((k) => k.startsWith("fair"));
  const SMALL = keys.find((k) => k.startsWith("optimized") && k !== OPT);
  const nbPolys = (D.neighborhoods || []).flatMap((n) => n.rings.map((r) => ({name: n.name, ring: r})));
  const nbCenter = {};
  zones.forEach((z) => {
    if (!z.nb) return;
    const c = (nbCenter[z.nb] ||= [0, 0, 0]);
    c[0] += z.position[0] * (z.calls + 1); c[1] += z.position[1] * (z.calls + 1); c[2] += z.calls + 1;
  });
  for (const k in nbCenter) nbCenter[k] = [nbCenter[k][0] / nbCenter[k][2], nbCenter[k][1] / nbCenter[k][2]];

  // day of calls per scenario: [t, lat, lon, site, response, travel, p3, wait, service]
  const day = {};
  for (const k of keys) {
    day[k] = (D.day_calls[k] || []).map(([t, lat, lon, site, resp, travel, p3, wait, service]) => {
      const from = sites[site].position, to = [lon, lat];
      const arrive = t + resp, leave = arrive - travel;
      return {t, to, from, site, resp, travel, p3, arrive, leave,
              busyFrom: t + (wait || 0), busyTo: arrive + (service ?? 45),
              path: arc(from, to), ts: null};
    });
    day[k].forEach((c) => { c.ts = c.path.map((_, j) => c.leave + (c.travel * j) / (c.path.length - 1)); });
  }
  function arc(a, b, n = 12) {          // gently curved path from a to b (looks like a route, not a ruler)
    const dx = b[0] - a[0], dy = b[1] - a[1];
    const nx = -dy * 0.18, ny = dx * 0.18;
    const pts = [];
    for (let j = 0; j <= n; j++) {
      const t = j / n, bend = 4 * t * (1 - t);
      pts.push([a[0] + dx * t + nx * bend, a[1] + dy * t + ny * bend]);
    }
    return pts;
  }

  // ---------- state
  const state = {
    scenario: CUR, mode: "cov",        // mode: demand | cov | moves | fair | live
    cols: true, nb: true, sites: true, colGrow: 0, flat: 1,
    simT: 7 * 60, playing: false, speed: 15, chapter: -1, tour: false, view: "3d", target: null, focus: null,
  };
  let zoneCov = S[CUR].zone_cov;

  // ---------- camera
  const HOME = {longitude: D.center[0] + 0.005, latitude: D.center[1] - 0.012, zoom: 11.7, pitch: 52, bearing: -18};
  const map = new maplibregl.Map({
    container: "map", style: buildStyle(), center: [HOME.longitude, HOME.latitude], zoom: 10.6, pitch: 0,
    bearing: 0, maxPitch: 70, attributionControl: false,
  });
  map.addControl(new maplibregl.AttributionControl({compact: true,
    customAttribution: '<a href="https://openfreemap.org">OpenFreeMap</a> © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}));
  map.once("styledata", () => setTheme(theme));
  // deck.gl draws inside the map (interleaved), so blocks can sit under the 3D buildings
  const overlay = new deck.MapboxOverlay({interleaved: true, layers: [], getTooltip});
  map.addControl(overlay);
  const deckgl = overlay;
  function fly(view, ms = 2600) {
    const v = {...HOME, ...view};
    map.flyTo({center: [v.longitude, v.latitude], zoom: v.zoom, pitch: v.pitch, bearing: v.bearing,
               duration: REDUCED ? 0 : ms, curve: 1.6, essential: true});
    if (view.spin) map.once("moveend", () => spin(v));
  }
  function spin(v) {                    // slow orbit until the user grabs the map
    if (REDUCED) return;
    map.easeTo({bearing: map.getBearing() + 60, duration: 90000, easing: (t) => t});
  }
  const TOP = {depthCompare: "always", depthWriteEnabled: false};   // icons and trails never hide behind buildings

  // ---------- layers
  function layers(now) {
    if (!$("intro").classList.contains("gone")) return layers3d(now);   // landing page: the 3D blocks over the night city
    if (state.view === "map") return layersMap(now);
    if (state.view === "compare") return layersCompare(now);
    return layers3d(now);
  }
  function layers3d(now) {
    const sc = S[state.scenario];
    const selected = new Set(sc.sites);
    const L = [];
    if (state.nb && nbPolys.length) {
      const fairMode = state.mode === "fair";
      L.push(new PolygonLayer({
        id: "nb-fill", data: nbPolys, getPolygon: (d) => d.ring, stroked: false, filled: true, pickable: fairMode,
        getFillColor: (d) => {
          if (!fairMode) return [0, 0, 0, 0];
          const v = sc.nbhd[d.name]?.[0];
          return v == null ? [0, 0, 0, 0] : [...covColor(v), v < 0.6 ? 110 : 40];
        },
        updateTriggers: {getFillColor: [state.scenario, fairMode]},
        transitions: {getFillColor: 900},
      }));
      L.push(new PathLayer({
        id: "nb-line", data: nbPolys, getPath: (d) => d.ring, getColor: [180, 190, 255, fairMode ? 120 : 50],
        widthUnits: "pixels", getWidth: 1, updateTriggers: {getColor: fairMode},
      }));
    }
    if (state.cols) {
      const demand = state.mode === "demand";
      L.push(new ColumnLayer({
        id: "zones", data: zones, diskResolution: 4, angle: 45, radius: 300, extruded: true, pickable: true,
        coverage: 0.86, getPosition: (d) => d.position,
        getElevation: (d) => Math.sqrt(d.calls / maxCalls) * 2000,
        elevationScale: state.colGrow * state.flat,
        getFillColor: (d) => demand
          ? [...mix(DEMAND_LO, DEMAND_HI, Math.sqrt(d.calls / maxCalls)), 235]
          : [...covColor(zoneCov[d.i]), 235],
        material: {ambient: 0.55, diffuse: 0.6, shininess: 40, specularColor: [90, 100, 140]},
        updateTriggers: {getFillColor: [demand, state.scenario]},
        transitions: {getFillColor: {duration: 1100}},
        opacity: state.mode === "live" ? 0.35 : state.mode === "fair" ? 0.7 : 0.95,
      }));
    }
    if (state.sites) {
      const pulse = (Math.sin(now / 420) + 1) / 2;
      const busy = state.mode === "live" ? busyUnits() : new Set();
      const shown = sites.filter((s) => selected.has(s.i));
      // removed stations (in "moves" and "fair" chapters): hollow red rings
      if (["moves", "fair"].includes(state.mode) && state.scenario !== CUR) {
        const removed = S[CUR].sites.filter((i) => !selected.has(i)).map((i) => sites[i]);
        L.push(new ScatterplotLayer({
          id: "removed", data: removed, getPosition: (d) => d.position, stroked: true, filled: false,
          radiusUnits: "pixels", getRadius: 7, lineWidthUnits: "pixels", getLineWidth: 2,
          getLineColor: [...RED, 200], pickable: true,
        }));
        const added = shown.filter((s) => !s.station);
        L.push(new ArcLayer({
          id: "moves", data: pairMoves(removed, added), getSourcePosition: (d) => d[0].position,
          getTargetPosition: (d) => d[1].position, getSourceColor: [...RED, 220], getTargetColor: [...BLUE, 255],
          getWidth: 2.5, getHeight: 0.6, widthUnits: "pixels",
        }));
      }
      L.push(new ColumnLayer({          // light pillar above each ambulance
        id: "pillars", data: shown, diskResolution: 12, radius: 30, extruded: true,
        getPosition: (d) => d.position, getElevation: 1400, elevationScale: state.colGrow * state.flat,
        getFillColor: (d) => busy.has(d.i) ? [255, 181, 71, 200] : (d.station ? [235, 240, 255, 230] : [120, 210, 255, 240]),
        updateTriggers: {getFillColor: [busy.size, ...busy]}, material: false,
      }));
      L.push(new ScatterplotLayer({
        id: "glow", data: shown, getPosition: (d) => d.position, radiusUnits: "pixels",
        getRadius: (d) => busy.has(d.i) ? 7 : 9 + 7 * pulse,
        getFillColor: (d) => busy.has(d.i) ? [255, 181, 71, 70] : (d.station ? [220, 230, 255, 60 - 40 * pulse] : [70, 180, 255, 90 - 60 * pulse]),
        updateTriggers: {getRadius: [now, busy.size], getFillColor: [now, busy.size]},
      }));
      L.push(new ScatterplotLayer({
        id: "sites", data: shown, getPosition: (d) => d.position, radiusUnits: "pixels", getRadius: 4.5,
        stroked: true, lineWidthUnits: "pixels", getLineWidth: 1.5, getLineColor: [10, 12, 20, 255],
        getFillColor: (d) => busy.has(d.i) ? [255, 181, 71, 255] : (d.station ? [245, 247, 255, 255] : [120, 210, 255, 255]),
        pickable: true, updateTriggers: {getFillColor: [busy.size, ...busy]},
      }));
    }
    if (state.mode === "live") {
      const T = state.simT;
      const calls = day[state.scenario];
      L.push(new TripsLayer({
        id: "trips", data: calls, getPath: (d) => d.path, getTimestamps: (d) => d.ts,
        getColor: (d) => (d.resp <= THR ? BLUE : RED), widthUnits: "pixels", capRounded: true,
        jointRounded: true, trailLength: 8, currentTime: T, fadeTrail: true, getWidth: 5,
      }));
      const active = calls.filter((c) => c.t <= T && T <= c.arrive + 25);
      const linked = calls.filter((c) => c.busyFrom <= T && T <= Math.min(c.busyTo, c.arrive + 40));
      L.push(new ArcLayer({        // ambulance -> call, while it is on the way or on scene
        id: "links", data: linked, getSourcePosition: (d) => d.from, getTargetPosition: (d) => d.to,
        getSourceColor: (d) => [255, 181, 71, 200],
        getTargetColor: (d) => (T < d.arrive ? [255, 255, 255, 230] : [...(d.resp <= THR ? BLUE : RED), 230]),
        getWidth: 2, widthUnits: "pixels", getHeight: 0.35, updateTriggers: {getTargetColor: T},
      }));
      L.push(new ScatterplotLayer({
        id: "calls", data: active, getPosition: (d) => d.to, radiusUnits: "pixels", stroked: true, filled: true,
        lineWidthUnits: "pixels",
        getRadius: (d) => (T < d.arrive ? 7 + 5 * ((T - d.t) % 2) / 2 : 7 + Math.min(26, (T - d.arrive) * 1.6)),
        getFillColor: (d) => (T < d.arrive ? [255, 255, 255, 230] : [...(d.resp <= THR ? BLUE : RED), Math.max(0, 200 - (T - d.arrive) * 9)]),
        getLineColor: (d) => (T < d.arrive ? [255, 255, 255, 120] : [...(d.resp <= THR ? BLUE : RED), Math.max(0, 255 - (T - d.arrive) * 10)]),
        getLineWidth: 1.5, updateTriggers: {getRadius: T, getFillColor: T, getLineColor: T},
      }));
    }
    return L;
  }
  function pairMoves(removed, added) {    // each new site paired with the nearest dropped station
    const out = [], used = new Set();
    for (const a of added) {
      let best = null, bd = Infinity;
      for (const r of removed) {
        if (used.has(r.i)) continue;
        const d = (a.position[0] - r.position[0]) ** 2 + (a.position[1] - r.position[1]) ** 2;
        if (d < bd) { bd = d; best = r; }
      }
      if (best) { used.add(best.i); out.push([best, a]); }
    }
    return out;
  }
  function busyUnits() {
    const T = state.simT, out = new Set();
    for (const c of day[state.scenario]) if (c.busyFrom <= T && T < c.busyTo) out.add(c.site);
    return out;
  }

  function getTooltip({object, layer}) {
    if (!object) return null;
    const sc = S[state.scenario];
    if (layer.id === "cmp-zones") {
      const z = object, a = S[CUR].zone_cov[z.i], b = S[state.target].zone_cov[z.i];
      return {html: `<div class="tt-title">${esc(z.nb || "Block")}</div>${z.calls.toLocaleString()} calls in 2025<br>` +
        `Reached in ${THR} min: ${pct(a, 0)} today → <b>${pct(b, 0)}</b> with ${esc(S[state.target].title)}`};
    }
    if (layer.id === "cmp-nb") {
      const a = S[CUR].nbhd[object.name] || [], b = S[state.target].nbhd[object.name] || [];
      return {html: `<div class="tt-title">${esc(object.name)}</div>Simulated, reached in ${THR} min:<br>` +
        `${pct(a[0], 0)} today → <b>${pct(b[0], 0)}</b> with ${esc(S[state.target].title)}`};
    }
    if (["map-parked", "cmp-icons", "cmp-removed"].includes(layer.id)) {
      const what = object.station ? `Fire station ${esc(object.sid)}` : "New site (not a station today)";
      const note = layer.id === "cmp-removed" ? "Loses its ambulance" : object.kind === "added" ? "Gets an ambulance"
        : object.kind === "kept" ? "Keeps its ambulance" : S[state.scenario].title;
      return {html: `<div class="tt-title">${what}</div>${note}`};
    }
    if (layer.id === "zones" || layer.id === "map-zones") {
      const z = object;
      return {html: `<div class="tt-title">${z.nb || "Zone"}</div>${z.calls.toLocaleString()} calls in 2025<br>` +
        `Chance of reaching a call in ${THR} min: <b>${pct(zoneCov[z.i], 0)}</b>`};
    }
    if (layer.id === "sites" || layer.id === "removed") {
      const s = object;
      const what = s.station ? `Fire station ${s.sid}` : "New site (not a station today)";
      return {html: `<div class="tt-title">${what}</div>${layer.id === "removed" ? "Dropped in this placement" : sc.title}`};
    }
    if (layer.id === "nb-fill") {
      const v = sc.nbhd[object.name] || [];
      const c = S[CUR].nbhd[object.name] || [];
      return {html: `<div class="tt-title">${object.name}</div>Reached in ${THR} min: <b>${pct(v[0], 0)}</b><br>` +
        `Today's stations: ${pct(c[0], 0)} · ${(v[2] || 0).toLocaleString()} calls`};
    }
    return null;
  }


  // ---------- street map mode: real streets, flat blocks, little ambulances
  const AMB_SVG = (body, light) => "data:image/svg+xml;charset=utf-8," + encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">
      <rect x="18" y="6" width="28" height="52" rx="7" fill="${body}" stroke="#1b2333" stroke-width="3"/>
      <rect x="21" y="10" width="22" height="9" rx="3" fill="#9fb4cc"/>
      <rect x="20" y="21" width="24" height="5" rx="2" fill="${light}"/>
      <rect x="29" y="31" width="6" height="18" fill="#e5383b"/><rect x="23" y="37" width="18" height="6" fill="#e5383b"/>
    </svg>`);
  const ICON_FREE = {url: AMB_SVG("#ffffff", "#2f80ff"), width: 64, height: 64, anchorY: 32};
  const ICON_BUSY = {url: AMB_SVG("#ffd28a", "#ff5a36"), width: 64, height: 64, anchorY: 32};
  const ICON_NEW = {url: AMB_SVG("#d9f0ff", "#2f80ff"), width: 64, height: 64, anchorY: 32};
  const cellPoly = (z) => {
    const dy = 240 / 111320, dx = 240 / (111320 * Math.cos((z.position[1] * Math.PI) / 180));
    const [x, y] = z.position;
    return [[x - dx, y - dy], [x + dx, y - dy], [x + dx, y + dy], [x - dx, y + dy]];
  };
  zones.forEach((z) => (z.poly = cellPoly(z)));
  const heading = (a, b) => (Math.atan2((b[0] - a[0]) * Math.cos((a[1] * Math.PI) / 180), b[1] - a[1]) * 180) / Math.PI;

  function movingAmbulances(T) {      // where each dispatched ambulance is right now
    const out = [];
    for (const c of day[state.scenario]) {
      if (T < c.leave || T > Math.min(c.busyTo, c.arrive + 20)) continue;
      if (T >= c.arrive) { out.push({position: c.to, angle: 0, onScene: true, c}); continue; }
      const f = (T - c.leave) / Math.max(c.travel, 1e-6), n = c.path.length - 1;
      const j = Math.min(n - 1, Math.floor(f * n)), u = f * n - j;
      const a = c.path[j], b = c.path[j + 1];
      out.push({position: [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u], angle: -heading(a, b), c});
    }
    return out;
  }


  // ---------- a small 3D ambulance (meters, nose pointing north), built from boxes
  function ambulanceMesh() {
    const W = [246, 247, 250], R = [214, 36, 46], G = [30, 42, 62], K = [22, 22, 26], Y = [255, 196, 64];
    const boxes = [   // [cx, cy, cz, sx, sy, sz, color]
      [0, -0.7, 1.75, 2.3, 4.4, 2.6, W],           // patient box
      [0, 2.2, 1.35, 2.2, 1.7, 1.8, W],            // cab
      [0, 3.06, 1.75, 2.0, 0.06, 0.75, G],         // windshield
      [1.16, 2.2, 1.8, 0.04, 1.1, 0.6, G], [-1.16, 2.2, 1.8, 0.04, 1.1, 0.6, G],   // side windows
      [1.16, -0.7, 1.35, 0.04, 4.4, 0.32, R], [-1.16, -0.7, 1.35, 0.04, 4.4, 0.32, R],   // red stripes
      [1.11, 2.2, 1.0, 0.04, 1.7, 0.25, R], [-1.11, 2.2, 1.0, 0.04, 1.7, 0.25, R],
      [0, -2.92, 1.75, 2.1, 0.04, 0.6, R],         // back stripe
      [0, -0.7, 3.06, 0.32, 1.5, 0.04, R], [0, -0.7, 3.06, 1.5, 0.32, 0.04, R],    // cross on the roof
      [-0.45, 1.6, 3.15, 0.8, 0.35, 0.28, [255, 40, 50]], [0.45, 1.6, 3.15, 0.8, 0.35, 0.28, [40, 110, 255]],  // light bar
      [0.9, 3.12, 0.85, 0.4, 0.04, 0.22, Y], [-0.9, 3.12, 0.85, 0.4, 0.04, 0.22, Y],  // headlights
      ...[[1.08, 1.9], [-1.08, 1.9], [1.08, -1.9], [-1.08, -1.9]].map(([x, y]) => [x, y, 0.42, 0.34, 0.9, 0.84, K]),
    ];
    const P = [], N = [], C = [], I = [];
    const faces = [[0, 0, 1], [0, 0, -1], [1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]];
    for (const [cx, cy, cz, sx, sy, sz, col] of boxes) {
      for (const n of faces) {
        const [a, b] = n[0] ? [[0, 1, 0], [0, 0, 1]] : n[1] ? [[0, 0, 1], [1, 0, 0]] : [[1, 0, 0], [0, 1, 0]];
        const base = P.length / 3;
        for (const [u, v] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
          P.push(cx + (n[0] + a[0] * u + b[0] * v) * sx / 2, cy + (n[1] + a[1] * u + b[1] * v) * sy / 2,
                 cz + (n[2] + a[2] * u + b[2] * v) * sz / 2);
          N.push(...n); C.push(...col.map((c) => c / 255));
        }
        I.push(base, base + 1, base + 2, base, base + 2, base + 3);
      }
    }
    return {attributes: {POSITION: {value: new Float32Array(P), size: 3}, NORMAL: {value: new Float32Array(N), size: 3},
            COLOR_0: {value: new Float32Array(C), size: 3}}, indices: {value: new Uint16Array(I), size: 1}};
  }
  const AMB_MESH = ambulanceMesh();
  const ambScale = () => {          // ~30 px long at any zoom, real size when zoomed far in
    const mpp = (78271.52 / 2 ** map.getZoom()) * Math.cos((map.getCenter().lat * Math.PI) / 180);
    return Math.max(1, (30 * mpp) / 7.4);
  };

  function layersMap(now) {
    const sc = S[state.scenario], T = state.simT, pulse = (Math.sin(now / 380) + 1) / 2;
    const live = state.playing || state.mode === "live" || $("live").classList.contains("on");
    const busy = live ? busyUnits() : new Set();
    const scale = ambScale(), flash = Math.floor(now / 260) % 2;
    const L = [];
    if (state.cols) {
      L.push(new PolygonLayer({
        id: "map-zones", data: zones, getPolygon: (d) => d.poly, pickable: true, stroked: true, filled: true,
        beforeId: "c-rail",      // under the streets, buildings and labels: the real city stays readable
        getFillColor: (d) => [...covColor(zoneCov[d.i]), 70 + Math.round(110 * Math.sqrt(d.calls / maxCalls))],
        getLineColor: [255, 255, 255, 120], lineWidthUnits: "pixels", getLineWidth: 0.5,
        updateTriggers: {getFillColor: state.scenario}, transitions: {getFillColor: 900},
      }));
    }
    if (state.nb && nbPolys.length) {
      L.push(new PathLayer({id: "map-nb", data: nbPolys, getPath: (d) => d.ring, getColor: [40, 50, 90, 130],
        widthUnits: "pixels", getWidth: 1.5, beforeId: "c-building-3d"}));
    }
    if (state.sites) {
      const shown = sites.filter((s) => sc.sites.includes(s.i));
      L.push(new ScatterplotLayer({
        id: "map-halo", parameters: TOP, data: shown, getPosition: (d) => d.position, radiusUnits: "pixels",
        getRadius: (d) => (busy.has(d.i) ? 10 : 14 + 8 * pulse),
        getFillColor: (d) => (busy.has(d.i) ? [255, 160, 60, 50] : [47, 128, 255, 70 - 50 * pulse]),
        updateTriggers: {getRadius: [now, busy.size], getFillColor: [now, busy.size]},
      }));
      const home = shown.filter((d) => !busy.has(d.i));
      L.push(new SimpleMeshLayer({     // parked ambulances, each nosed a little differently
        id: "map-parked", data: home, mesh: AMB_MESH, sizeScale: scale, pickable: true,
        getPosition: (d) => d.position, getOrientation: (d) => [0, (d.i * 47) % 360, 0],
        getColor: (d) => (d.station ? [255, 255, 255] : [215, 238, 255]),
        material: {ambient: 0.55, diffuse: 0.6, shininess: 60, specularColor: [255, 255, 255]},
      }));
    }
    if (live) {
      const calls = day[state.scenario];
      const active = calls.filter((c) => c.t <= T && T <= c.arrive + 25);
      L.push(new TripsLayer({
        id: "map-trips", parameters: TOP, data: calls, getPath: (d) => d.path, getTimestamps: (d) => d.ts,
        getColor: (d) => (d.resp <= THR ? [47, 128, 255] : [229, 56, 59]), widthUnits: "pixels", getWidth: 4,
        capRounded: true, jointRounded: true, trailLength: 10, currentTime: T, fadeTrail: true,
      }));
      L.push(new ScatterplotLayer({
        id: "map-calls", parameters: TOP, data: active, getPosition: (d) => d.to, radiusUnits: "pixels", stroked: true,
        lineWidthUnits: "pixels", getLineWidth: 2,
        getRadius: (d) => (T < d.arrive ? 6 + 4 * ((T - d.t) % 2) / 2 : 6 + Math.min(24, (T - d.arrive) * 1.5)),
        getFillColor: (d) => (T < d.arrive ? [229, 56, 59, 200] : [...(d.resp <= THR ? [47, 128, 255] : [229, 56, 59]), Math.max(0, 150 - (T - d.arrive) * 7)]),
        getLineColor: (d) => (T < d.arrive ? [255, 255, 255, 255] : [...(d.resp <= THR ? [47, 128, 255] : [229, 56, 59]), Math.max(0, 255 - (T - d.arrive) * 10)]),
        updateTriggers: {getRadius: T, getFillColor: T, getLineColor: T},
      }));
      const moving = movingAmbulances(T);
      L.push(new ScatterplotLayer({    // glow under each ambulance on a call
        id: "map-moving-glow", parameters: TOP, data: moving, getPosition: (d) => d.position, radiusUnits: "pixels",
        getRadius: (d) => (d.onScene ? 16 + 6 * pulse : 14) * (1.6 - 0.6 * daylight(T)),
        getFillColor: (d) => (d.onScene ? [255, 170, 60, 90 + 90 * (1 - daylight(T))] : [255, 70, 70, 70 + 90 * (1 - daylight(T))]),
        updateTriggers: {getRadius: now, getFillColor: now},
      }));
      L.push(new SimpleMeshLayer({
        id: "map-moving", data: moving, mesh: AMB_MESH, sizeScale: scale, pickable: false,
        getPosition: (d) => d.position, getOrientation: (d) => [0, d.angle, 0], getColor: [255, 255, 255],
        material: {ambient: 0.6, diffuse: 0.6, shininess: 60, specularColor: [255, 255, 255]},
        updateTriggers: {getOrientation: T},
      }));
      L.push(new ScatterplotLayer({    // flashing red / blue lights on the roof
        id: "map-sirens", parameters: TOP, data: moving.flatMap((d) => [{...d, k: 0}, {...d, k: 1}]),
        getPosition: (d) => [d.position[0], d.position[1], 3.3 * scale], radiusUnits: "pixels",
        getRadius: (d) => (d.k === flash ? 7 : 3), getFillColor: (d) => (d.k ? [70, 140, 255, d.k === flash ? 240 : 120] : [255, 50, 60, d.k === flash ? 240 : 120]),
        updateTriggers: {getRadius: flash, getFillColor: flash},
      }));
    }
    return L;
  }

  // ---------- compare mode: today's stations vs a chosen placement, change by area
  const DOWN = [229, 72, 77], ZERO = [70, 72, 84], UP = [64, 170, 255];
  const deltaColor = (d) => (d < 0 ? mix(ZERO, DOWN, Math.min(1, -d / 0.25)) : mix(ZERO, UP, Math.min(1, d / 0.25)));
  function layersCompare(now) {
    const tgt = S[state.target], cur = S[CUR];
    const L = [];
    const zd = (i) => tgt.zone_cov[i] - cur.zone_cov[i];
    L.push(new PolygonLayer({
      id: "cmp-zones", data: zones, getPolygon: (d) => d.poly, pickable: true, stroked: false, filled: true,
      beforeId: "l-place",
      getFillColor: (d) => [...deltaColor(zd(d.i)), Math.abs(zd(d.i)) < 0.02 ? 50 : 190],
      updateTriggers: {getFillColor: state.target}, transitions: {getFillColor: 800},
    }));
    if (nbPolys.length) {
      L.push(new PolygonLayer({
        id: "cmp-nb", beforeId: "l-place", data: nbPolys, getPolygon: (d) => d.ring, pickable: true, filled: true, stroked: true,
        getFillColor: (d) => (d.name === state.focus ? [255, 255, 255, 40] : [0, 0, 0, 0]),
        getLineColor: (d) => (d.name === state.focus ? [255, 255, 255, 255] : [200, 210, 255, 70]),
        lineWidthUnits: "pixels", getLineWidth: (d) => (d.name === state.focus ? 3 : 1),
        updateTriggers: {getFillColor: state.focus, getLineColor: state.focus, getLineWidth: state.focus},
      }));
    }
    const tset = new Set(tgt.sites), cset = new Set(cur.sites);
    const kept = cur.sites.filter((i) => tset.has(i)).map((i) => sites[i]);
    const removed = cur.sites.filter((i) => !tset.has(i)).map((i) => sites[i]);
    const added = tgt.sites.filter((i) => !cset.has(i)).map((i) => sites[i]);
    const pulse = (Math.sin(now / 400) + 1) / 2;
    L.push(new ArcLayer({
      id: "cmp-moves", parameters: TOP, data: pairMoves(removed, added), getSourcePosition: (d) => d[0].position,
      getTargetPosition: (d) => d[1].position, getSourceColor: [...DOWN, 230], getTargetColor: [...UP, 255],
      getWidth: 2.5, widthUnits: "pixels", getHeight: 0.5,
    }));
    L.push(new ScatterplotLayer({
      id: "cmp-removed", parameters: TOP, data: removed, getPosition: (d) => d.position, filled: false, stroked: true,
      radiusUnits: "pixels", getRadius: 9, lineWidthUnits: "pixels", getLineWidth: 2.5, getLineColor: [...DOWN, 255], pickable: true,
    }));
    L.push(new ScatterplotLayer({
      id: "cmp-added-halo", parameters: TOP, data: added, getPosition: (d) => d.position, radiusUnits: "pixels",
      getRadius: 12 + 8 * pulse, getFillColor: [...UP, 90 - 60 * pulse], updateTriggers: {getRadius: now, getFillColor: now},
    }));
    L.push(new IconLayer({
      id: "cmp-icons", parameters: TOP, data: [...kept.map((s) => ({...s, kind: "kept"})), ...added.map((s) => ({...s, kind: "added"}))],
      getPosition: (d) => d.position, sizeUnits: "pixels", getSize: (d) => (d.kind === "added" ? 28 : 22),
      getIcon: (d) => (d.kind === "added" ? ICON_NEW : ICON_FREE), getColor: (d) => [255, 255, 255, d.kind === "kept" ? 200 : 255],
      billboard: false, pickable: true,
    }));
    return L;
  }

  function compareSummary() {
    const tgt = S[state.target], cur = S[CUR];
    const tset = new Set(tgt.sites), cset = new Set(cur.sites);
    const kept = cur.sites.filter((i) => tset.has(i)).length;
    const rows = Object.keys(cur.nbhd).map((n) => {
      const a = cur.nbhd[n][0], b = tgt.nbhd[n]?.[0];
      return {n, a, b, d: b == null || a == null ? 0 : b - a, calls: cur.nbhd[n][2]};
    }).filter((r) => r.a != null && r.b != null);
    return {kept, moved: cur.sites.length - kept, added: tgt.sites.filter((i) => !cset.has(i)).length,
            better: rows.filter((r) => r.d > 0.01).length, worse: rows.filter((r) => r.d < -0.01).length, rows};
  }
  function renderCompare() {
    const tgt = S[state.target], cur = S[CUR], sm = compareSummary();
    const box = $("cmp-target");
    box.innerHTML = keys.filter((k) => k !== CUR).map((k) =>
      `<button class="${k === state.target ? "on" : ""}" data-k="${k}">${esc(S[k].title)}</button>`).join("");
    box.querySelectorAll("button").forEach((b) => (b.onclick = () => { state.target = b.dataset.k; renderCompare(); }));
    const ds = tgt.kpi.sim - cur.kpi.sim, de = tgt.kpi.static - cur.kpi.static, dw = tgt.kpi.worst - cur.kpi.worst;
    const sign = (v, d = 1) => `${v >= 0 ? "+" : "−"}${Math.abs(100 * v).toFixed(d)}`;
    $("cmp-kpis").innerHTML = [
      ["Simulated, reached in " + THR + " min", pct(cur.kpi.sim), pct(tgt.kpi.sim), ds],
      ["Expected (static model)", pct(cur.kpi.static), pct(tgt.kpi.static), de],
      ["Worst neighborhood", pct(cur.kpi.worst, 0), pct(tgt.kpi.worst, 0), dw],
    ].map(([l, a, b, d]) => `<div class="cmp-row"><span>${l}</span><span>${a}</span><span>${b}</span>` +
      `<span class="${d >= 0 ? "up" : "down"}">${sign(d)} pts</span></div>`).join("");
    $("cmp-moves").innerHTML = `<b>${sm.kept}</b> of ${cur.sites.length} stations kept · <b>${sm.moved}</b> ambulances moved` +
      (tgt.sites.length !== cur.sites.length ? ` · fleet ${cur.sites.length} → ${tgt.sites.length}` : "") +
      `<br><span class="up">${sm.better} neighborhoods better</span> · <span class="down">${sm.worse} worse</span>`;
    const rows = sm.rows.sort((x, y) => (state.cmpSort === "today" ? x.a - y.a : state.cmpSort === "name" ? x.n.localeCompare(y.n) : y.d - x.d));
    const maxAbs = Math.max(0.05, ...rows.map((r) => Math.abs(r.d)));
    $("cmp-list").innerHTML = rows.map((r) => {
      const w = (50 * Math.abs(r.d)) / maxAbs;
      return `<div class="cmp-nb ${r.n === state.focus ? "focus" : ""}" data-n="${esc(r.n)}" title="${esc(r.n)}: ${pct(r.a, 0)} today, ${pct(r.b, 0)} with ${esc(tgt.title)}">` +
        `<span class="name">${esc(r.n)}</span><span class="v">${pct(r.a, 0)}</span><span class="v">${pct(r.b, 0)}</span>` +
        `<span class="dbar"><i style="${r.d >= 0 ? `left:50%;width:${w}%;background:${css(UP)}` : `left:${50 - w}%;width:${w}%;background:${css(DOWN)}`}"></i></span>` +
        `<span class="v ${r.d >= 0 ? "up" : "down"}">${sign(r.d, 0)}</span></div>`;
    }).join("");
    $("cmp-list").querySelectorAll(".cmp-nb").forEach((el) => (el.onclick = () => {
      state.focus = state.focus === el.dataset.n ? null : el.dataset.n;
      if (state.focus && nbCenter[state.focus]) fly({longitude: nbCenter[state.focus][0], latitude: nbCenter[state.focus][1], zoom: 13.2, pitch: 0, bearing: 0}, 1600);
      renderCompare();
    }));
  }
  function esc(t) { return String(t).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c])); }

  function setView(v) {
    state.view = v;
    document.body.dataset.view = v;
    document.querySelectorAll("#view-seg button").forEach((b) => b.classList.toggle("on", b.dataset.v === v));
    setTheme(v === "map" ? "city" : v === "compare" ? "compare" : "dark");
    if (v === "3d") { fly(HOME); return; }
    if (state.tour) explore();
    if (v === "map") {
      fly({longitude: -122.408, latitude: 37.781, zoom: 14.2, pitch: 62, bearing: -28}, 3000);   // downtown, SoMa, Tenderloin
      setScenario(state.scenario);
      if (!state.sawDawn) { state.sawDawn = true; state.simT = 4.5 * 60; togglePlay(true); }   // start before sunrise
      lastSky = null;
    } else {
      state.target ||= OPT || keys.find((k) => k !== CUR);
      fly({longitude: D.center[0] + 0.01, latitude: D.center[1], zoom: 12, pitch: 0, bearing: 0}, 2000);
      renderCompare();
    }
    renderLegend();
  }

  // ---------- story
  const cur = S[CUR].kpi, opt = S[OPT]?.kpi, fair = S[FAIR]?.kpi, small = S[SMALL]?.kpi;
  const worstName = cur.worst_name;
  const chapters = [
    {title: "Where the calls are", mode: "demand", scenario: CUR,
     view: {zoom: 11.9, pitch: 58, bearing: 20, spin: true},
     text: `Each tower is a 500 m block of the city. Its height is how many medical 911 calls came from it in 2025 ` +
       `(<b>${D.test_calls.toLocaleString()}</b> in total). Most calls pile up in a few blocks downtown, ` +
       `in the Tenderloin, SoMa and the Mission.`},
    {title: `Today: ${D.n_stations} fire stations`, mode: "cov", scenario: CUR,
     view: {zoom: 11.7, pitch: 50, bearing: -15},
     text: `Now each block is colored by the chance that an ambulance from the nearest station gets there within ` +
       `<b>${THR} minutes</b>: <span style="color:${css(BLUE)}">blue</span> is likely, ` +
       `<span style="color:${css(RED)}">red</span> is unlikely. Our model expects <b>${pct(cur.static)}</b> of calls reached ` +
       (D.real_test_share ? `(the real 2025 number for urgent calls was <b>${pct(D.real_test_share)}</b>, so the model is close).` : ".")},
    opt && {title: "Move the ambulances, not add them", mode: "moves", scenario: OPT,
     view: {zoom: 11.8, pitch: 48, bearing: 10},
     text: `Same number of ambulances, but placed by an exact integer program. Red rings are stations that lose their ` +
       `ambulance; the arcs show where it moves to. Expected coverage goes from <b>${pct(cur.static)}</b> to ` +
       `<b>${pct(opt.static)}</b>.`},
    fair && {title: "Nobody left behind", mode: "fair", scenario: FAIR,
     view: {longitude: (nbCenter[worstName] || D.center)[0], latitude: (nbCenter[worstName] || D.center)[1] - 0.01,
            zoom: 11.9, pitch: 45, bearing: -25},
     text: `Maximizing the city-wide total can ignore quiet corners. Today the worst neighborhood, <b>${worstName}</b>, ` +
       `gets only <b>${pct(cur.worst, 0)}</b> of calls reached in time. Requiring a minimum for every neighborhood lifts the ` +
       `worst one to <b>${pct(fair.worst, 0)}</b> for a small cost overall (<b>${pct(fair.static)}</b> expected).`},
    small && {title: `Fewer, smarter: ${small.p} ambulances`, mode: "moves", scenario: SMALL,
     view: {zoom: 11.6, pitch: 55, bearing: -35},
     text: `With good placement, just <b>${small.p}</b> ambulances ${small.static >= cur.static ? "match" : "come close to"} ` +
       `today's ${D.n_stations} on paper (<b>${pct(small.static)}</b> vs <b>${pct(cur.static)}</b> expected). ` +
       `But a smaller fleet is busier: once ambulances are tied up on calls, the simulation reaches only ` +
       `<b>${pct(small.sim)}</b> in time, against <b>${pct(cur.sim)}</b> for today's stations.`},
    {title: "A day of calls, replayed", mode: "live", scenario: OPT || CUR,
     view: {zoom: 12.4, pitch: 45, bearing: 15},
     text: `This is ${fmtDay(D.day)}${D.day_busiest ? ", the busiest day of 2025," : ""} replayed call by call. Each call takes the nearest ` +
       `<b>free</b> ambulance (<span style="color:#ffb547">amber</span> = busy). Trails are ambulances driving: ` +
       `<span style="color:${css(BLUE)}">blue</span> arrived within ${THR} min, <span style="color:${css(RED)}">red</span> late. ` +
       `Switch placements below while it plays.`},
    {title: "Explore", mode: "cov", scenario: OPT || CUR, view: {zoom: 11.7, pitch: 50, bearing: -18},
     text: `Pick a placement at the bottom, hover blocks and neighborhoods, or press play to run the day. ` +
       `The simulated numbers on the right include busy ambulances; the expected ones don't. ` +
       `Placement matters, but so does having spare ambulances.`},
  ].filter(Boolean);

  function fmtDay(s) {
    const d = new Date(s + "T12:00:00");
    return d.toLocaleDateString("en-US", {weekday: "long", month: "long", day: "numeric"});
  }

  function goChapter(i) {
    i = Math.max(0, Math.min(chapters.length - 1, i));
    state.chapter = i;
    const ch = chapters[i];
    $("ch-num").textContent = `Chapter ${i + 1} of ${chapters.length}`;
    $("ch-title").innerHTML = ch.title.split(" ").map((w, j) => `<span class="w" style="--d:${j}">${esc(w)}</span>`).join(" ");
    $("ch-text").innerHTML = ch.text;
    const el = $("chapter"); el.classList.remove("swap"); void el.offsetWidth; el.classList.add("swap");
    [...$("story-progress").children].forEach((b, j) => b.classList.toggle("on", j <= i));
    $("btn-next").textContent = i >= chapters.length - 2 ? "Explore →" : "Next →";
    setMode(ch.mode);
    setScenario(ch.scenario);
    fly(ch.view);
    if (ch.mode === "live" && !state.playing) { state.simT = 4.5 * 60; togglePlay(true); }   // watch the sun come up
  }
  function setMode(m) {
    state.mode = m;
    $("live").classList.toggle("on", m === "live" || state.chapter === chapters.length - 1);
    if (m !== "live" && state.playing && state.chapter !== chapters.length - 1) togglePlay(false);
    renderLegend();
  }

  // ---------- scenario switching + panel
  const segBtns = {};
  keys.forEach((k) => {
    const b = document.createElement("button");
    b.textContent = S[k].title; b.role = "tab";
    b.onclick = () => setScenario(k);
    segBtns[k] = b; $("scenario-seg").appendChild(b);
  });
  function setScenario(k) {
    state.scenario = k;
    zoneCov = S[k].zone_cov;
    Object.entries(segBtns).forEach(([kk, b]) => { b.classList.toggle("on", kk === k); b.ariaSelected = kk === k; });
    renderKpis(); renderNbhd(); renderCurve();
  }

  const tweens = {};
  function tween(id, to, fmt, ms = 1100) {
    const el = $(id), from = tweens[id] ?? to * 0.6, t0 = performance.now();
    tweens[id] = to;
    if (REDUCED) { el.textContent = fmt(to); return; }
    const step = (now) => {
      const t = Math.min(1, (now - t0) / ms), e = 1 - Math.pow(1 - t, 3);
      el.textContent = fmt(from + (to - from) * e);
      if (t < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }
  function renderKpis() {
    const s = S[state.scenario], k = s.kpi;
    $("kpi-title").textContent = s.title;
    tween("kpi-sim", 100 * k.sim, (v) => v.toFixed(1));
    const hero = document.querySelector(".hero-num");
    hero.classList.remove("flash"); void hero.offsetWidth; hero.classList.add("flash");
    tween("kpi-static", 100 * k.static, (v) => v.toFixed(1) + "%");
    tween("kpi-p90", k.p90, (v) => v.toFixed(1) + " min");
    tween("kpi-worst", 100 * k.worst, (v) => v.toFixed(0) + "%");
    tween("kpi-busy", 100 * k.nearest_busy, (v) => v.toFixed(0) + "%");
    $("kpi-worst-name").textContent = `worst neighborhood: ${k.worst_name}`;
    const dot = k.sim >= cur.sim ? BLUE : RED;
    $("kpi-dot").style.background = css(dot); $("kpi-dot").style.boxShadow = `0 0 12px ${css(dot)}`;
    if (state.scenario === CUR) {
      $("kpi-delta").innerHTML = D.real_test_share
        ? `<span class="muted">Real 2025, urgent calls, first unit: <b style="color:var(--text)">${pct(D.real_test_share)}</b></span>` : "";
    } else {
      const d = 100 * (k.sim - cur.sim), w = 100 * (k.worst - cur.worst);
      const chip = (v, unit, label) => `<span class="chip ${v >= 0 ? "up" : "down"}">${v >= 0 ? "▲" : "▼"} ${Math.abs(v).toFixed(1)}${unit}</span>${label}`;
      $("kpi-delta").innerHTML = chip(d, " pts", "vs today &nbsp; ") + chip(w, " pts", "worst nbhd");
    }
  }

  function renderNbhd() {
    const s = S[state.scenario], c = S[CUR];
    const names = Object.keys(c.nbhd).filter((n) => s.nbhd[n]?.[0] != null)
      .sort((a, b) => c.nbhd[a][0] - c.nbhd[b][0]).slice(0, 10);
    const box = $("nbhd");
    if (!box.children.length) {
      box.innerHTML = names.map((n) => `<div class="bar" data-n="${n}"><span class="name" title="${n}">${n}</span>` +
        `<span class="track"><span class="fill"></span><span class="ref"></span></span><span class="val"></span></div>`).join("");
    }
    [...box.children].forEach((row) => {
      const n = row.dataset.n, v = s.nbhd[n]?.[0] ?? 0, r = c.nbhd[n]?.[0] ?? 0;
      row.querySelector(".fill").style.width = `${100 * v}%`;
      row.querySelector(".fill").style.background = css(covColor(v));
      row.querySelector(".ref").style.left = `calc(${100 * r}% - 1px)`;
      row.querySelector(".val").textContent = pct(v, 0);
      row.title = `${n}: ${pct(v, 0)} with ${s.title}, ${pct(r, 0)} today`;
    });
  }

  function renderCurve() {
    const el = $("curve");
    const pts = D.curve.filter((d) => d.static != null);
    if (!pts.length) { $("card-curve").style.display = "none"; return; }
    const W = el.clientWidth || 320, H = 140, m = {l: 34, r: 10, t: 8, b: 22};
    const ps = pts.map((d) => d.p), all = pts.flatMap((d) => [d.static, d.sim]).concat([D.current_static, D.current_sim]).filter((v) => v != null);
    const x0 = Math.min(...ps, D.n_stations) - 2, x1 = Math.max(...ps, D.n_stations) + 2;
    const y0 = Math.floor(Math.min(...all) * 20) / 20, y1 = Math.min(1, Math.ceil(Math.max(...all) * 20) / 20);
    const X = (v) => m.l + ((v - x0) / (x1 - x0)) * (W - m.l - m.r), Y = (v) => m.t + (1 - (v - y0) / (y1 - y0)) * (H - m.t - m.b);
    const line = (arr, key) => arr.filter((d) => d[key] != null).map((d, i) => `${i ? "L" : "M"}${X(d.p)},${Y(d[key])}`).join("");
    const yStep = y1 - y0 > 0.3 ? 0.1 : 0.05;
    const yt = []; for (let v = Math.ceil(y0 / yStep - 1e-9) * yStep; v <= y1 + 1e-9; v += yStep) yt.push(v);
    const sel = S[state.scenario].kpi.p;
    el.innerHTML = `<svg viewBox="0 0 ${W} ${H}">
      <g class="grid">${yt.map((v) => `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}"/>`).join("")}</g>
      <g class="axis">${yt.map((v) => `<text x="${m.l - 6}" y="${Y(v) + 3}" text-anchor="end">${Math.round(v * 100)}%</text>`).join("")}
        ${ps.map((p) => `<text x="${X(p)}" y="${H - 6}" text-anchor="middle">${p}</text>`).join("")}</g>
      <line x1="${X(sel)}" x2="${X(sel)}" y1="${m.t}" y2="${H - m.b}" stroke="rgba(255,255,255,.25)" stroke-dasharray="3 3"/>
      <path d="${line(pts, "static")}" fill="none" stroke="${css(BLUE)}" stroke-width="2"/>
      <path d="${line(pts, "sim")}" fill="none" stroke="#b9a8ff" stroke-width="2" stroke-dasharray="5 4"/>
      ${pts.map((d) => `<circle cx="${X(d.p)}" cy="${Y(d.static)}" r="4" fill="${css(BLUE)}" stroke="#0b0d14" stroke-width="2" data-tip="${d.p} optimized: ${pct(d.static)} expected${d.sim != null ? ", " + pct(d.sim) + " simulated" : ""}"/>`).join("")}
      ${pts.filter((d) => d.sim != null).map((d) => `<circle cx="${X(d.p)}" cy="${Y(d.sim)}" r="4" fill="#b9a8ff" stroke="#0b0d14" stroke-width="2" data-tip="${d.p} optimized: ${pct(d.sim)} simulated"/>`).join("")}
      <rect x="${X(D.n_stations) - 5}" y="${Y(D.current_static) - 5}" width="10" height="10" rx="2" fill="#fff" stroke="#0b0d14" stroke-width="2" data-tip="Today's ${D.n_stations} stations: ${pct(D.current_static)} expected"/>
      ${D.current_sim != null ? `<rect x="${X(D.n_stations) - 5}" y="${Y(D.current_sim) - 5}" width="10" height="10" rx="2" fill="none" stroke="#fff" stroke-width="2" data-tip="Today's ${D.n_stations} stations: ${pct(D.current_sim)} simulated"/>` : ""}
    </svg><div class="tip" style="display:none"></div>
    <div class="legend-row"><span><i style="background:${css(BLUE)}"></i>optimized, expected</span>
      <span><i style="background:#b9a8ff"></i>optimized, simulated</span><span>▪ today's stations (filled = expected, hollow = simulated)</span></div>`;
    const tip = el.querySelector(".tip");
    el.querySelectorAll("[data-tip]").forEach((c) => {
      c.addEventListener("mouseenter", () => {
        tip.textContent = c.dataset.tip; tip.style.display = "block";
        const r = c.getBoundingClientRect(), b = el.getBoundingClientRect();
        tip.style.left = `${r.left - b.left + r.width / 2}px`; tip.style.top = `${r.top - b.top}px`;
      });
      c.addEventListener("mouseleave", () => { tip.style.display = "none"; });
    });
  }

  function renderLegend() {
    const lg = $("legend");
    if (state.view === "compare") {
      lg.innerHTML = `<span>worse</span><span class="ramp" style="background:linear-gradient(90deg,${css(DOWN)},${css(ZERO)},${css(UP)})"></span><span>better</span>`;
    } else if (state.mode === "demand" && state.view === "3d") {
      lg.innerHTML = `<span>fewer calls</span><span class="ramp" style="background:linear-gradient(90deg,${css(DEMAND_LO)},${css(DEMAND_HI)})"></span><span>more</span>`;
    } else {
      lg.innerHTML = `<span>late</span><span class="ramp" style="background:linear-gradient(90deg,${css(RED)},${css(MID)},${css(BLUE)})"></span><span>in ${THR} min</span>`;
    }
  }

  function renderTable() {
    const rows = D.scenarios.map((s) => `<tr><td>${s.title}</td><td>${s.kpi.p}</td><td>${pct(s.kpi.static)}</td><td>${pct(s.kpi.sim)}</td>` +
      `<td>${s.kpi.p90.toFixed(1)} min</td><td>${s.kpi.worst_name} (${pct(s.kpi.worst, 0)})</td><td>${pct(s.kpi.nearest_busy, 0)}</td><td>${pct(s.kpi.util, 0)}</td></tr>`);
    $("table").innerHTML = `<tr><th>Placement</th><th>Ambulances</th><th>Expected in ${THR} min</th><th>Simulated</th>` +
      `<th>90th pct time</th><th>Worst neighborhood</th><th>Nearest busy</th><th>Utilization</th></tr>` + rows.join("") +
      (D.methods?.length ? `<tr><th colspan="8" style="text-align:left;padding-top:18px">Methods for ${S[OPT]?.kpi.p ?? ""} ambulances (expected coverage, mean over seeds)</th></tr>` +
        D.methods.map((m) => `<tr><td>${m.method}</td><td></td><td>${pct(m.cov)}</td><td></td><td colspan="2">${m.runtime.toFixed(1)} s, ${m.method === "ilp" ? "exact solve" : m.evals.toLocaleString() + " placements scored"}</td><td></td><td></td></tr>`).join("") : "");
  }

  // ---------- live clock
  function togglePlay(on = !state.playing) {
    state.playing = on;
    $("btn-play").textContent = on ? "❚❚" : "▶";
    if (on && state.mode !== "live") setMode("live");
  }
  function updateLive() {
    const T = state.simT, calls = day[state.scenario];
    let n = 0, done = 0, ok = 0;
    for (const c of calls) {
      if (c.t <= T) n++;
      if (c.arrive <= T) { done++; if (c.resp <= THR) ok++; }
    }
    const h = Math.floor(T / 60) % 24, mi = Math.floor(T % 60);
    $("clock").textContent = `${String(h).padStart(2, "0")}:${String(mi).padStart(2, "0")}`;
    $("scrub").value = T;
    $("live-calls").textContent = n;
    $("live-ontime").textContent = done ? `${Math.round((100 * ok) / done)}%` : "–";
    $("live-busy").textContent = `${busyUnits().size}/${S[state.scenario].sites.length}`;
  }


  // ---------- day and night on the street map, driven by the replay clock
  // daylight 0 (night) .. 1 (day); sunrise ~6:00 and sunset ~20:00 (early May in SF)
  const daylight = (T) => {
    const h = (T / 60) % 24, ramp = (x, a, b) => Math.min(1, Math.max(0, (x - a) / (b - a)));
    return ramp(h, 5.2, 7.2) * (1 - ramp(h, 19.2, 21.0));
  };
  const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const toHex = (c) => "#" + c.map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
  const PAL = {   // [night, day]
    bg: ["#0a0f1f", "#efebe4"], water: ["#071630", "#9db6e3"], park: ["#0f2418", "#6f9a5c"], land: ["#13281b", "#9cc08a"],
    rail: ["#2a3045", "#b8b0a5"], major: ["#d49a45", "#e8c79a"], mid: ["#4a4f66", "#e6dccd"], minor: ["#262b3d", "#f3eee6"],
    b0: ["#1b2133", "#b9bcc4"], b1: ["#222a40", "#9ea3ae"], b2: ["#2a3350", "#8a909d"],
    label: ["#c3cbe6", "#5d564d"], halo: ["#0a0f1f", "#efebe4"], rlabel: ["#9aa3c0", "#6b6258"],
  };
  const DUSK = hex("#ff9a62");
  let lastSky = null;
  function applySky(dl) {
    const warm = 4 * dl * (1 - dl);                        // strongest half way through dawn and dusk
    const c = (k, w = 0) => toHex(mix(mix(hex(PAL[k][0]), hex(PAL[k][1]), dl), DUSK, w * warm));
    const set = (layer, prop, v) => map.getLayer(layer) && map.setPaintProperty(layer, prop, v);
    set("bg", "background-color", c("bg", 0.35));
    set("c-water", "fill-color", c("water", 0.25));
    set("c-park", "fill-color", c("park", 0.1));
    set("c-landcover", "fill-color", c("land", 0.1));
    set("c-rail", "line-color", c("rail"));
    set("c-roads", "line-color", ["match", ["get", "class"], ["motorway", "trunk"], c("major"),
                                  ["primary", "secondary"], c("mid"), c("minor")]);
    set("c-building-3d", "fill-extrusion-color", ["interpolate", ["linear"], ["get", "render_height"],
                                                   0, c("b0", 0.3), 60, c("b1", 0.3), 200, c("b2", 0.3)]);
    set("c-road-labels", "text-color", c("rlabel")); set("c-road-labels", "text-halo-color", c("halo"));
    set("l-place", "text-color", c("label")); set("l-place", "text-halo-color", c("halo"));
    map.setLight({anchor: "viewport", intensity: 0.15 + 0.3 * dl,
                  color: toHex(mix([150, 170, 255], mix([255, 255, 255], DUSK, warm * 0.8), dl))});
    document.body.classList.toggle("night", dl < 0.35);
  }
  function updateSky() {
    const dl = daylight(state.simT), h = (state.simT / 60) % 24;
    $("sky").className = "sky " + (dl > 0.85 ? "day" : dl > 0.05 ? "dusk" : "night");
    $("sky").title = dl > 0.85 ? "Day" : dl > 0.05 ? (h < 12 ? "Sunrise" : "Sunset") : "Night";
    if (!map.getLayer("bg")) return;
    // the clock drives the light whenever it is on screen; otherwise (story chapters, compare) it is night
    const clockOn = state.mode === "live" || $("live").classList.contains("on");
    const onIntro = !$("intro").classList.contains("gone");
    const target = state.view === "compare" || !clockOn || onIntro ? 0 : dl;
    const q = Math.round(target * 60) / 60;
    if (q !== lastSky) { lastSky = q; applySky(q); }
  }

  // ---------- main loop
  let last = performance.now();
  function frame(now) {
    const dt = Math.min(100, now - last); last = now;
    if (state.colGrow < 1) state.colGrow = Math.min(1, state.colGrow + dt / (REDUCED ? 1 : 2200));
    const flatTarget = state.mode === "live" ? 0.3 : 1;     // lower the towers so the calls stand out
    state.flat += (flatTarget - state.flat) * Math.min(1, dt / 350);
    if (state.playing) {
      state.simT += (dt / 1000) * state.speed;
      if (state.simT >= 1440) state.simT = 0;
    }
    if (state.mode === "live" || $("live").classList.contains("on")) updateLive();
    updateSky();
    deckgl.setProps({layers: layers(now)});
    requestAnimationFrame(frame);
  }

  // ---------- wiring
  chapters.forEach((_, i) => {
    const b = document.createElement("i"); b.title = `Chapter ${i + 1}`; b.onclick = () => goChapter(i);
    $("story-progress").appendChild(b);
  });
  $("btn-next").onclick = () => (state.chapter >= chapters.length - 2 ? explore() : goChapter(state.chapter + 1));
  $("btn-prev").onclick = () => goChapter(state.chapter - 1);
  $("btn-play").onclick = () => togglePlay();
  $("scrub").oninput = (e) => { state.simT = +e.target.value; if (state.mode !== "live") setMode("live"); };
  $("speed").querySelectorAll("button").forEach((b) => b.onclick = () => {
    state.speed = +b.dataset.speed;
    $("speed").querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
  });
  $("t-columns").onchange = (e) => (state.cols = e.target.checked);
  $("t-nbhd").onchange = (e) => (state.nb = e.target.checked);
  $("t-sites").onchange = (e) => (state.sites = e.target.checked);
  $("btn-table").onclick = () => { renderTable(); $("table-modal").classList.remove("hidden"); };
  $("btn-close-table").onclick = () => $("table-modal").classList.add("hidden");
  addEventListener("keydown", (e) => {
    if (state.tour && e.key === "ArrowRight") $("btn-next").click();
    if (state.tour && e.key === "ArrowLeft") $("btn-prev").click();
    if (e.key === " " && e.target.tagName !== "BUTTON") { e.preventDefault(); togglePlay(); }
    if (e.key === "Escape") $("btn-close-table").click();
  });
  addEventListener("resize", renderCurve);

  function explore() {                  // free mode: no story card, every control available
    state.tour = false;
    $("story").classList.add("hidden");
    $("toggles").classList.remove("hidden");
    $("btn-mode").textContent = "Tour";
    state.chapter = chapters.length - 1;
    setMode("cov");
    setScenario(state.scenario === CUR ? (OPT || CUR) : state.scenario);
    $("live").classList.add("on");
    if (state.view === "3d") fly(HOME);
  }
  function tour(i = 0) {
    if (state.view !== "3d") setView("3d");
    state.tour = true;
    $("story").classList.remove("hidden");
    $("toggles").classList.add("hidden");
    $("btn-mode").textContent = "Explore";
    goChapter(i);
  }
  function start(withTour) {
    $("intro").classList.add("gone");
    ["brand", "panel", "dock", "viewbar", "compare-panel"].forEach((id) => $(id).classList.remove("hidden"));
    document.body.dataset.view = state.view;
    withTour ? tour(0) : explore();
  }
  $("btn-mode").onclick = () => (state.tour ? explore() : tour(0));
  document.querySelectorAll("#view-seg button").forEach((b) => (b.onclick = () => setView(b.dataset.v)));
  document.querySelectorAll("#cmp-sort button").forEach((b) => (b.onclick = () => {
    state.cmpSort = b.dataset.s;
    document.querySelectorAll("#cmp-sort button").forEach((x) => x.classList.toggle("on", x === b));
    renderCompare();
  }));
  $("btn-skip").onclick = explore;
  $("btn-tour").onclick = () => start(true);
  $("btn-explore").onclick = () => start(false);
  $("intro-calls").textContent = `all ${D.test_calls.toLocaleString()} calls from 2025`;
  $("brand-day").textContent = `${D.test_calls.toLocaleString()} calls in 2025`;
  $("clock-day").textContent = fmtDay(D.day);

  setScenario(CUR); renderLegend();
  state.mode = "demand";
  // landing page: the whole city as 3D blocks, slowly turning
  fly({zoom: 11.7, pitch: 55, bearing: 20, spin: true}, 4000);
  requestAnimationFrame(frame);
  window.__emc = {state, goChapter, setScenario, togglePlay, map};   // handy from the browser console
})();
