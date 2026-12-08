/* Gemelo digital La Paz — interfaz de escenarios (sitio estático). */
(function () {
  "use strict";
  const T = Motor.TIPOS, C = Motor.CRIT;
  const NOMBRE_C = { C1: "Capacidad", C2: "Agua", C3: "Accesibilidad", C4: "Contexto económico", C5: "Población / déficit", C6: "Riesgo", C7: "Ambiente" };
  const NOMBRE_T = { vivienda: "Vivienda", comercio: "Comercio y servicios", turismo: "Turismo", equipamiento: "Equipamiento" };
  const CATS = [
    ["vivienda", "Vivienda", "#e3a23b"], ["comercio", "Comercio y servicios", "#c4524e"], ["turismo", "Turismo", "#3a8fb7"],
    ["equipamiento", "Equipamiento", "#7b5ea7"], ["conservacion", "Conservación", "#6aa56a"], ["consolidado", "Consolidado", "#8d8d8d"],
    ["agropecuario", "Agropecuario", "#c9b37e"], ["vialidad", "Vialidad", "#bdbdbd"], ["datos_insuficientes", "Datos insuficientes", "#e7e2d6"],
    ["sin_regla_compatibilidad", "Sin regla F1", "#f2c4c4"], ["sin_zonificacion", "Sin zonificación", "#ffffff"],
  ];
  const COLOR = Object.fromEntries(CATS.map((c) => [c[0], c[2]]));
  const NOM_CAT = Object.fromEntries(CATS.map((c) => [c[0], c[1]]));
  const PAISAJ = ["zona de interes paisajistico", "politica aprovechamiento paisajistico"];
  const HA_CELDA = 10.5; // superficie media de una celda H3 r9 (~0.105 km²)
  const LS = "gemelo_lapaz_escenarios";

  let BASE, celdas, meta, esc, resBase, resEsc, fc, map, tipoSel = "vivienda", timer = null;
  const $ = (s) => document.querySelector(s);
  const clon = (o) => JSON.parse(JSON.stringify(o));
  const fmt = (x, d = 2) => (x == null ? "—" : (+x).toFixed(d));
  const toast = (m) => { const t = $("#toast"); t.textContent = m; t.classList.add("ver"); setTimeout(() => t.classList.remove("ver"), 2200); };

  // ------------------------------------------------------------------ escenario <-> motor
  function cfgMotor(e) {
    const compat = clon(e.compat);
    if (e.paisaj) for (const z of PAISAJ) if (compat[z]) Object.assign(compat[z], { cat: "restrictiva", vivienda: false, comercio: false, turismo: false, equipamiento: false });
    return { pesos: e.pesos, umbral: e.umbral, completitud_min: e.completitud_min, compat, mc_corridas: BASE.mc_corridas, mc_alpha: BASE.mc_alpha, semilla: BASE.semilla };
  }
  function nuevoEsc() {
    return { nombre: "", autor: localStorage.getItem("gemelo_autor") || "", notas: "", pesos: clon(BASE.pesos), umbral: BASE.umbral,
      completitud_min: BASE.completitud_min, compat: clon(BASE.compat), paisaj: false };
  }
  function diff(e) {
    const cx = {};
    for (const z in e.compat) {
      const a = e.compat[z], b = BASE.compat[z];
      if (!b || a.cat !== b.cat || T.some((t) => a[t] !== b[t])) cx[z] = [a.cat, ...T.map((t) => (a[t] ? 1 : 0))];
    }
    return { n: e.nombre, a: e.autor, no: e.notas, p: e.pesos, u: e.umbral, k: e.completitud_min, pa: e.paisaj ? 1 : 0, cx };
  }
  function desdeDiff(d) {
    const e = nuevoEsc();
    e.nombre = d.n || ""; e.autor = d.a || e.autor; e.notas = d.no || "";
    if (d.p) for (const t of T) for (const c of C) if (d.p[t] && d.p[t][c] != null) e.pesos[t][c] = +d.p[t][c];
    if (d.u != null) e.umbral = +d.u;
    if (d.k != null) e.completitud_min = +d.k;
    e.paisaj = !!d.pa;
    for (const z in d.cx || {}) {
      const v = d.cx[z];
      e.compat[z] = Object.assign({}, e.compat[z] || {}, { cat: v[0] }, Object.fromEntries(T.map((t, i) => [t, !!v[i + 1]])));
    }
    return e;
  }
  const b64 = (s) => btoa(unescape(encodeURIComponent(s))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const deb64 = (s) => decodeURIComponent(escape(atob(s.replace(/-/g, "+").replace(/_/g, "/"))));

  // ------------------------------------------------------------------ cálculo
  function recalcular() {
    const t0 = performance.now();
    resEsc = Motor.correr(celdas, cfgMotor(esc)).res;
    let cambios = 0;
    for (let i = 0; i < celdas.length; i++) {
      const p = fc.features[i].properties;
      p.reco = resEsc[i].reco;
      p.cambio = resEsc[i].reco !== resBase[i].reco;
      if (p.cambio) cambios++;
    }
    if (map.getSource("esc")) map.getSource("esc").setData(fc);
    pintarResumen(cambios);
    $("#estado").textContent = `${cambios.toLocaleString("es-MX")} celdas cambian frente a v0.1 · cálculo en ${Math.round(performance.now() - t0)} ms`;
  }
  const programar = () => { clearTimeout(timer); timer = setTimeout(recalcular, 250); };

  // ------------------------------------------------------------------ panel: escenario
  function pintarPesos() {
    const w = esc.pesos[tipoSel];
    const s = C.reduce((a, c) => a + (+w[c] || 0), 0) || 1;
    $("#pesos").innerHTML = C.map((c) => `
      <div class="slider"><label>${c} · ${NOMBRE_C[c]} <b>${fmt(w[c])} (${fmt(w[c] / s)})</b></label>
      <input type="range" min="0" max="0.6" step="0.01" value="${w[c]}" data-c="${c}"></div>`).join("");
    $("#pesos").querySelectorAll("input").forEach((el) => el.addEventListener("input", () => {
      esc.pesos[tipoSel][el.dataset.c] = +el.value; pintarPesos(); programar();
    }));
  }
  function pintarEscenario() {
    $("#esc-nombre").value = esc.nombre; $("#esc-autor").value = esc.autor; $("#esc-notas").value = esc.notas;
    $("#umbral").value = esc.umbral; $("#v-umbral").textContent = fmt(esc.umbral);
    $("#compl").value = esc.completitud_min; $("#v-compl").textContent = fmt(esc.completitud_min);
    $("#paisaj").checked = esc.paisaj;
    pintarPesos(); pintarReglas();
  }

  // ------------------------------------------------------------------ panel: reglas F1
  function pintarReglas() {
    const n = {};
    for (const c of celdas) n[c.zu] = (n[c.zu] || 0) + 1;
    const zonas = Object.keys(esc.compat).sort((a, b) => (n[b] || 0) - (n[a] || 0));
    const opts = ["desarrollable", "restrictiva", "vialidad", "agropecuario"];
    $("#reglas").innerHTML = `<table><tr><th>Zona (celdas)</th><th>Categoría</th><th>V</th><th>C</th><th>T</th><th>E</th></tr>` +
      zonas.map((z) => {
        const r = esc.compat[z], b = BASE.compat[z];
        const mod = r.cat !== b.cat || T.some((t) => r[t] !== b[t]);
        return `<tr${mod ? ' style="background:#fff6e0"' : ""}><td title="${b.nota || ""}">${z} <span class="nota">(${n[z] || 0})</span></td>
          <td><select data-z="${z}">${opts.map((o) => `<option${o === r.cat ? " selected" : ""}>${o}</option>`).join("")}</select></td>
          ${T.map((t) => `<td><input type="checkbox" data-z="${z}" data-t="${t}"${r[t] ? " checked" : ""}${r.cat !== "desarrollable" ? " disabled" : ""}></td>`).join("")}</tr>`;
      }).join("") + "</table><p class=\"nota\">V vivienda · C comercio y servicios · T turismo · E equipamiento. Filas en amarillo: cambiadas respecto de v0.1.</p>";
    $("#reglas").querySelectorAll("select").forEach((el) => el.addEventListener("change", () => {
      const r = esc.compat[el.dataset.z]; r.cat = el.value;
      if (r.cat !== "desarrollable") for (const t of T) r[t] = false;
      pintarReglas(); programar();
    }));
    $("#reglas").querySelectorAll("input").forEach((el) => el.addEventListener("change", () => {
      esc.compat[el.dataset.z][el.dataset.t] = el.checked; pintarReglas(); programar();
    }));
  }

  // ------------------------------------------------------------------ panel: resultados
  function pintarResumen(cambios) {
    const rb = Motor.resumen(resBase), re = Motor.resumen(resEsc);
    const filas = CATS.filter(([k]) => rb[k] || re[k]).map(([k, nom, col]) => {
      const a = rb[k] || 0, b = re[k] || 0, d = b - a;
      return `<tr><td><span class="sw" style="background:${col};border:1px solid #ccc"></span>${nom}</td><td class="n">${a.toLocaleString("es-MX")}</td>
        <td class="n">${b.toLocaleString("es-MX")}</td><td class="n ${d > 0 ? "mas" : d < 0 ? "menos" : ""}">${d > 0 ? "+" : ""}${d || ""}</td>
        <td class="n">${Math.round(b * HA_CELDA).toLocaleString("es-MX")}</td></tr>`;
    }).join("");
    const trans = {};
    for (let i = 0; i < celdas.length; i++) if (resEsc[i].reco !== resBase[i].reco) {
      const k = `${NOM_CAT[resBase[i].reco]} → ${NOM_CAT[resEsc[i].reco]}`; trans[k] = (trans[k] || 0) + 1;
    }
    const top = Object.entries(trans).sort((a, b) => b[1] - a[1]).slice(0, 8);
    $("#resumen").innerHTML = `<h3>Celdas zonificadas por recomendación</h3>
      <table><tr><th></th><th class="n">v0.1</th><th class="n">Escenario</th><th class="n">Δ</th><th class="n">ha aprox.</th></tr>${filas}</table>
      <h3>Principales cambios (${cambios.toLocaleString("es-MX")} celdas)</h3>
      ${top.length ? `<table>${top.map(([k, v]) => `<tr><td>${k}</td><td class="n">${v}</td></tr>`).join("")}</table>` : '<p class="nota">Sin cambios: el escenario es igual a la base.</p>'}`;
  }

  // ------------------------------------------------------------------ guardados
  const leer = () => { try { return JSON.parse(localStorage.getItem(LS) || "[]"); } catch (e) { return []; } };
  const escribir = (l) => { try { localStorage.setItem(LS, JSON.stringify(l)); } catch (e) { toast("No se pudo guardar en este navegador"); } };
  function pintarLista() {
    const l = leer();
    $("#lista").innerHTML = l.length ? l.slice().reverse().map((s) => `
      <div class="item"><b>${s.d.n || "(sin nombre)"}</b><span class="nota">${s.d.a || ""} · ${new Date(s.fecha).toLocaleString("es-MX")} · ${s.cambios} celdas cambian</span>
      ${s.d.no ? `<div class="nota">${s.d.no}</div>` : ""}
      <div class="acciones"><button data-id="${s.id}" data-acc="cargar">Abrir</button><button class="sec" data-id="${s.id}" data-acc="link">Enlace</button>
      <button class="sec" data-id="${s.id}" data-acc="borrar">Quitar</button></div></div>`).join("") : '<p class="nota">Aún no hay escenarios guardados.</p>';
    $("#lista").querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
      const l2 = leer(), s = l2.find((x) => x.id === b.dataset.id);
      if (!s) return;
      if (b.dataset.acc === "cargar") { esc = desdeDiff(s.d); pintarEscenario(); recalcular(); toast("Escenario abierto"); }
      if (b.dataset.acc === "link") copiar(enlace(s.d));
      if (b.dataset.acc === "borrar") { escribir(l2.filter((x) => x.id !== s.id)); pintarLista(); }
    }));
  }
  const enlace = (d) => `${location.origin}${location.pathname}#e=${b64(JSON.stringify(d))}`;
  function copiar(txt) { navigator.clipboard.writeText(txt).then(() => toast("Enlace copiado"), () => prompt("Copia el enlace:", txt)); }

  // ------------------------------------------------------------------ mapa
  async function popup(e) {
    if (window.Contexto && await Contexto.atiende(e)) return; // una capa de contexto visible tiene prioridad
    const i = e.features[0].id, c = celdas[i], r = resEsc[i], b = resBase[i];
    const tipos = (r.tipos || []).map((t) => `<tr><td>${NOMBRE_T[t.tipo]}</td><td class="n">${fmt(t.s)}</td><td><span class="barra" style="width:${Math.round(t.s * 80)}px"></span></td></tr>`).join("");
    const ap = (r.aportes || []).slice(0, 3).map((a) => `${NOMBRE_C[a.criterio]} ${fmt(a.aporte)}`).join(" · ");
    new maplibregl.Popup({ maxWidth: "320px" }).setLngLat(e.lngLat).setHTML(`
      <h4>${NOM_CAT[r.reco]}${r.reco !== b.reco ? ` <span class="nota">(v0.1: ${NOM_CAT[b.reco]})</span>` : ""}</h4>
      <div class="nota">${r.motivo} · zona: ${c.zona_uso || c.zu} (${c.instrumento || ""})</div>
      ${tipos ? `<table>${tipos}</table>` : ""}
      ${r.margen != null ? `<div>Margen sobre ${NOMBRE_T[r.segundo]}: <b>${fmt(r.margen)}</b></div>` : ""}
      ${r.robustez != null ? `<div>Robustez: <b>${Math.round(r.robustez * 100)}%</b> de corridas con pesos variados</div>` : ""}
      ${ap ? `<div class="nota">Aportan más: ${ap}</div>` : ""}
      <div class="nota">H3 ${c.h3}</div>`).addTo(map);
  }
  function capas() {
    const primeraEtiqueta = (map.getStyle().layers.find((l) => l.type === "symbol") || {}).id;
    const url = (f) => `pmtiles://${new URL("data/" + f, location.href).href}`;
    const colorReco = ["match", ["get", "reco"], ...CATS.flatMap(([k, , col]) => [k, col]), "#ffffff"];
    map.addSource("pm-reco", { type: "vector", url: url("recomendacion.pmtiles") });
    map.addLayer({ id: "sinzona", type: "fill", source: "pm-reco", "source-layer": "recomendacion",
      filter: ["!", ["has", "zona_uso"]], layout: { visibility: "none" },
      paint: { "fill-color": ["match", ["get", "reco"], "conservacion", "#6aa56a", "#d8d4c8"], "fill-opacity": 0.35, "fill-outline-color": "rgba(0,0,0,0.08)" } }, primeraEtiqueta);
    map.addSource("esc", { type: "geojson", data: fc });
    map.addLayer({ id: "esc-fill", type: "fill", source: "esc", paint: { "fill-color": colorReco, "fill-opacity": 0.62, "fill-outline-color": "rgba(0,0,0,0.15)" } }, primeraEtiqueta);
    map.addLayer({ id: "esc-cambio", type: "line", source: "esc", filter: ["==", ["get", "cambio"], true],
      paint: { "line-color": "#111", "line-width": 1.6 } }, primeraEtiqueta);
    map.addSource("edif", { type: "vector", url: url("edificios.pmtiles") });
    map.addLayer({ id: "edificios", type: "fill-extrusion", source: "edif", "source-layer": "edificios", minzoom: 13,
      paint: { "fill-extrusion-color": ["case", ["get", "excede"], "#b5413c", ["get", "ligera"], "#c9c9c9", "#e4ddd0"],
        "fill-extrusion-height": ["get", "h"], "fill-extrusion-opacity": 0.85 } });
    map.on("click", "esc-fill", popup);
    map.on("mouseenter", "esc-fill", () => (map.getCanvas().style.cursor = "pointer"));
    map.on("mouseleave", "esc-fill", () => (map.getCanvas().style.cursor = ""));
  }
  function leyenda() {
    $("#leyenda").innerHTML = CATS.slice(0, 10).map(([, n, c]) => `<div><span class="sw" style="background:${c};border:1px solid #bbb"></span>${n}</div>`).join("") +
      `<div><span class="sw" style="background:#b5413c"></span>Edificio que excede niveles</div><div class="nota">Contorno negro: cambia vs v0.1</div>`;
  }

  // ------------------------------------------------------------------ arranque
  async function iniciar() {
    const [cfg, cel, met] = await Promise.all(["config.json", "celdas.json", "meta.json"].map((f) =>
      fetch("data/" + f).then((r) => { if (!r.ok) throw new Error(f); return r.json(); })));
    BASE = cfg; meta = met;
    celdas = cel.rows.map((r) => Object.fromEntries(cel.cols.map((c, j) => [c, r[j]])));
    fc = { type: "FeatureCollection", features: celdas.map((c, i) => ({ type: "Feature", id: i, properties: { reco: c.reco_v01, cambio: false },
      geometry: { type: "Polygon", coordinates: [h3.cellToBoundary(c.h3, true)] } })) };
    resBase = Motor.correr(celdas, cfgMotor(nuevoEsc())).res;
    const coinciden = resBase.filter((r, i) => r.reco === celdas[i].reco_v01).length;
    esc = nuevoEsc();
    if (location.hash.startsWith("#e=")) { try { esc = desdeDiff(JSON.parse(deb64(location.hash.slice(3)))); toast("Escenario cargado desde el enlace"); } catch (e) { toast("Enlace de escenario inválido"); } }

    const protocol = new pmtiles.Protocol();
    maplibregl.addProtocol("pmtiles", protocol.tile);
    map = new maplibregl.Map({ container: "mapa", style: "https://tiles.openfreemap.org/styles/positron",
      center: [-110.31, 24.135], zoom: 12, pitch: 45, maxPitch: 70, attributionControl: { compact: true } });
    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-left");
    map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-right");
    map.on("load", () => {
      capas(); leyenda(); recalcular();
      if (window.Contexto) Contexto.iniciar(map);
      $("#cargando").style.display = "none";
    });

    pintarEscenario(); pintarLista();
    $("#criterios").innerHTML = Object.entries(BASE.estado_criterios || {}).map(([k, v]) => `<div><b>${k} ${NOMBRE_C[k]}:</b> ${v}</div>`).join("") +
      `<p>Base v0.1 reproducida en el navegador: <b>${coinciden.toLocaleString("es-MX")} de ${celdas.length.toLocaleString("es-MX")}</b> celdas coinciden con BigQuery.
       Exportado ${new Date(meta.exportado_utc).toLocaleString("es-MX")} · framework ${meta.framework.sha256.slice(0, 12)}.</p>`;

    // eventos
    document.querySelectorAll("nav button").forEach((b) => b.addEventListener("click", () => {
      document.querySelectorAll("nav button, .tab").forEach((x) => x.classList.remove("activo"));
      b.classList.add("activo"); $("#tab-" + b.dataset.tab).classList.add("activo");
    }));
    $("#tipo-sel").addEventListener("change", (e) => { tipoSel = e.target.value; pintarPesos(); });
    $("#pesos-reset").addEventListener("click", () => { esc.pesos = clon(BASE.pesos); pintarPesos(); programar(); });
    $("#umbral").addEventListener("input", (e) => { esc.umbral = +e.target.value; $("#v-umbral").textContent = fmt(esc.umbral); programar(); });
    $("#compl").addEventListener("input", (e) => { esc.completitud_min = +e.target.value; $("#v-compl").textContent = fmt(esc.completitud_min); programar(); });
    $("#paisaj").addEventListener("change", (e) => { esc.paisaj = e.target.checked; programar(); });
    $("#esc-nombre").addEventListener("input", (e) => (esc.nombre = e.target.value));
    $("#esc-autor").addEventListener("input", (e) => { esc.autor = e.target.value; localStorage.setItem("gemelo_autor", esc.autor); });
    $("#esc-notas").addEventListener("input", (e) => (esc.notas = e.target.value));
    $("#b-base").addEventListener("click", () => { esc = nuevoEsc(); pintarEscenario(); recalcular(); history.replaceState(null, "", location.pathname); });
    $("#b-link").addEventListener("click", () => copiar(enlace(diff(esc))));
    $("#b-guardar").addEventListener("click", () => {
      if (!esc.nombre.trim()) { toast("Ponle nombre al escenario"); $("#esc-nombre").focus(); return; }
      const cambios = resEsc.filter((r, i) => r.reco !== resBase[i].reco).length;
      const l = leer(); l.push({ id: Date.now().toString(36), fecha: new Date().toISOString(), d: diff(esc), cambios, resumen: Motor.resumen(resEsc), framework: meta.framework.sha256 });
      escribir(l); pintarLista(); toast("Escenario guardado");
    });
    $("#b-export").addEventListener("click", () => descargar("escenarios_gemelo_lapaz.json", JSON.stringify(leer(), null, 1), "application/json"));
    $("#f-import").addEventListener("change", async (e) => {
      try {
        const nuevos = JSON.parse(await e.target.files[0].text());
        const l = leer(), ids = new Set(l.map((x) => x.id));
        for (const s of [].concat(nuevos)) if (s && s.d && !ids.has(s.id)) l.push(s);
        escribir(l); pintarLista(); toast("Escenarios importados");
      } catch (err) { toast("Archivo no válido"); }
      e.target.value = "";
    });
    $("#b-csv").addEventListener("click", () => {
      const filas = [["h3", "zona", "reco_v01", "reco_escenario", "motivo", "puntaje", "segundo", "margen", "robustez"]];
      resEsc.forEach((r, i) => { if (r.reco !== resBase[i].reco) filas.push([celdas[i].h3, celdas[i].zu, resBase[i].reco, r.reco, r.motivo, fmt(r.s, 4), r.segundo || "", fmt(r.margen, 4), fmt(r.robustez, 3)]); });
      descargar(`cambios_${(esc.nombre || "escenario").replace(/[^\w-]+/g, "_")}.csv`, filas.map((f) => f.map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`).join(",")).join("\n"), "text/csv");
    });
    $("#t-3d").addEventListener("change", (e) => { map.setLayoutProperty("edificios", "visibility", e.target.checked ? "visible" : "none"); if (e.target.checked && map.getPitch() < 20) map.easeTo({ pitch: 50 }); });
    $("#t-cambios").addEventListener("change", (e) => map.setFilter("esc-fill", e.target.checked ? ["==", ["get", "cambio"], true] : null));
    $("#t-sinzona").addEventListener("change", (e) => map.setLayoutProperty("sinzona", "visibility", e.target.checked ? "visible" : "none"));
  }
  function descargar(nombre, txt, tipo) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([txt], { type: tipo })); a.download = nombre; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  iniciar().catch((e) => { $("#cargando").textContent = "No se pudieron cargar los datos (" + e.message + "). ¿Corriste el exportador?"; console.error(e); });
})();
