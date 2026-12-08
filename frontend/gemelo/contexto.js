/* Gemelo digital La Paz — capas de contexto del Paso 1 y contrato de evidencia (paquete 2.2). */
window.Contexto = (function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const ES = {
    OFFICIAL_AGENCY: "Oficial", INSTITUTIONAL: "Institucional", COMMUNITY_REFERENCE: "Comunitaria", USER_SUPPLIED: "Usuario",
    MEASUREMENT: "Medición", SURVEY_ESTIMATE: "Encuesta", ADMINISTRATIVE_RECORD: "Registro administrativo",
    MODEL_ESTIMATE: "Estimación de modelo", SCENARIO_ASSUMPTION: "Supuesto de escenario",
    STATUTORY_INSTRUMENT: "Instrumento legal", STATISTICAL_GEOGRAPHY: "Geografía estadística", INVENTORY: "Inventario",
    ADVISORY_ANALYSIS: "Análisis orientativo", SYNTHETIC_ASSUMPTION: "Supuesto sintético",
    UNREVIEWED: "Sin revisar", CHECKED: "Revisado", INDEPENDENTLY_VALIDATED: "Validado", INSTITUTIONALLY_ISSUED: "Emitido por la institución",
  };
  const CLASE_LEGAL = { STATUTORY_INSTRUMENT: "legal", ADVISORY_ANALYSIS: "orientativo" };
  const CLASE_REV = { UNREVIEWED: "sinrev", CHECKED: "rev", INDEPENDENTLY_VALIDATED: "rev", INSTITUTIONALLY_ISSUED: "ofi" };
  const CAPAS = [
    { id: "tandeo", nombre: "Tandeo SAPA La Paz", archivo: "contexto_tandeo.geojson", lid: "03-003_agua_tandeo-colonias_sapa-lapaz_20261207",
      desc: "Días de servicio al mes: rojo pocos · naranja ~8 · amarillo ~15 · azul diario · gris sin red" },
    { id: "uga", nombre: "POERBCS 2026 · UGA", archivo: "contexto_uga.geojson", lid: "03-003_ordenamiento_ordenamiento-ecologico-uga_gob-bcs_20261027",
      desc: "Verde oscuro protección · verde preservación · beige aprovechamiento sustentable" },
    { id: "acuiferos", nombre: "Acuíferos (DOF 2023)", archivo: "contexto_acuiferos.geojson", lid: "03-003_agua_acuiferos_conagua_20231109",
      desc: "Rojo: acuífero en déficit · azul: con disponibilidad" },
    { id: "red", nombre: "Red vial INEGI 2025", archivo: "contexto_red_vial.pmtiles", lid: "03-003_movilidad_red-vial_inegi_2025",
      desc: "Calles y caminos (base de la accesibilidad v0.2)" },
  ];
  const COL_POL = ["match", ["get", "pol"], "PT", "#2f7d4f", "PR", "#5aa36b", "CO", "#9cc79a", "RE", "#c7a35a", "AS", "#e0c98f", "#cfcfcf"];
  let map, EV = {}, CRIT = null, cargadas = {};

  const fichaEv = (lid) => {
    const e = EV[lid];
    if (!e) return '<span class="ev sinrev">Sin contrato</span>';
    return `<span class="ev ${CLASE_LEGAL[e.papel_legal] || ""}">${ES[e.papel_legal]}</span>` +
      `<span class="ev">${ES[e.origen]} · ${ES[e.tipo_valor]}</span><span class="ev ${CLASE_REV[e.estado_revision] || ""}">${ES[e.estado_revision]}</span>`;
  };

  async function cargar(c) {
    if (cargadas[c.id]) return true;
    const url = new URL("data/" + c.archivo, location.href).href;
    const antes = (map.getStyle().layers.find((l) => l.id === "esc-cambio") || {}).id;
    try {
      if (c.id === "red") {
        map.addSource("ctx-red", { type: "vector", url: "pmtiles://" + url });
        map.addLayer({ id: "ctx-red", type: "line", source: "ctx-red", "source-layer": "red_vial",
          paint: { "line-color": "#3b3b3b", "line-opacity": 0.55, "line-width": ["interpolate", ["linear"], ["zoom"], 10, 0.4, 15, 1.6] } });
      } else {
        const r = await fetch(url);
        if (!r.ok) throw new Error(c.archivo);
        map.addSource("ctx-" + c.id, { type: "geojson", data: await r.json() });
        let fill;
        if (c.id === "tandeo") fill = ["case", ["get", "sin_red"], "#9e9e9e", ["interpolate", ["linear"], ["get", "n_dias"], 0, "#d7301f", 8, "#fc8d59", 15, "#fdcc8a", 31, "#2c7fb8"]];
        if (c.id === "uga") fill = COL_POL;
        if (c.id === "acuiferos") fill = ["case", ["get", "deficit"], "#c0392b", "#2e86c1"];
        map.addLayer({ id: "ctx-" + c.id, type: "fill", source: "ctx-" + c.id,
          paint: { "fill-color": fill, "fill-opacity": c.id === "acuiferos" ? 0.18 : 0.5 } }, antes);
        map.addLayer({ id: "ctx-" + c.id + "-borde", type: "line", source: "ctx-" + c.id,
          paint: { "line-color": "#222", "line-width": c.id === "tandeo" ? 0.4 : 1.2, "line-opacity": 0.6 } }, antes);
      }
      cargadas[c.id] = true;
      return true;
    } catch (e) {
      console.error(e);
      return false;
    }
  }
  function visible(c, si) {
    for (const id of ["ctx-" + c.id, "ctx-" + c.id + "-borde"]) if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", si ? "visible" : "none");
  }

  function pintarPanel() {
    $("#capas").innerHTML = CAPAS.map((c) => `
      <div class="capa"><label><input type="checkbox" data-id="${c.id}"> <b>${c.nombre}</b></label>
        <div class="nota">${c.desc}</div><div>${fichaEv(c.lid)}</div></div>`).join("") +
      `<div class="capa"><b>Recomendación del motor 0.1</b><div>${fichaEv("03-003_planeacion_recomendacion-h3r9_twin_20261203")}</div></div>`;
    $("#capas").querySelectorAll("input").forEach((el) => el.addEventListener("change", async () => {
      const c = CAPAS.find((x) => x.id === el.dataset.id);
      if (el.checked && !(await cargar(c))) { el.checked = false; alert("No se encontró " + c.archivo + ". ¿Corriste exportar_contexto_web.py?"); return; }
      visible(c, el.checked);
    }));
    const filas = Object.values(EV).sort((a, b) => (a.tema + a.layer_id).localeCompare(b.tema + b.layer_id));
    $("#fuentes").innerHTML = `<p class="nota">${filas.length} capas vigentes del piloto. Clasificación con el mismo vocabulario del gemelo de Iván (contrato de evidencia).</p>` +
      filas.map((e) => `<div class="fuente"><b>${e.tema}</b> · ${e.layer_id} <span class="nota">${e.version} · ${e.zona}</span>
        <div>${fichaEv(e.layer_id)}</div>${e.nota ? `<div class="nota">${e.nota}</div>` : ""}
        <div class="nota">${e.autor || e.fuente} · corte ${e.fecha_corte || "—"}${e.n_features ? ` · ${(+e.n_features).toLocaleString("es-MX")} registros` : ""}</div></div>`).join("");
  }

  async function popupUga(p, lngLat) {
    if (!CRIT) { try { CRIT = await (await fetch("data/contexto_criterios.json")).json(); } catch (e) { CRIT = {}; } }
    const esp = (p.esp || "").split(",").filter(Boolean);
    const lista = esp.slice(0, 12).map((k) => `<li><b>${k}</b> ${CRIT[k] ? CRIT[k][1].slice(0, 160) + (CRIT[k][1].length > 160 ? "…" : "") : ""}</li>`).join("");
    return `<h4>UGA ${p.nombre_uga}</h4><div>Política: <b>${p.politica}</b></div>
      <div class="nota">${p.n_gen} criterios generales · ${p.n_esp} específicos</div>
      ${lista ? `<ul class="crit">${lista}</ul>${esp.length > 12 ? `<div class="nota">… y ${esp.length - 12} más</div>` : ""}` : '<div class="nota">Criterios específicos pendientes de revisión manual.</div>'}
      <div class="nota">Zonificación:</div><div>${fichaEv(CAPAS[1].lid)}</div>
      <div class="nota">Criterios (extracción automática del decreto):</div><div>${fichaEv("03_ordenamiento_uga-criterios-poerbcs_gob-bcs_20260121")}</div>`;
  }

  // Devuelve true si el clic cayó en una capa de contexto visible (y abre su ficha).
  async function atiende(e) {
    const ids = ["ctx-tandeo", "ctx-uga", "ctx-acuiferos"].filter((id) => map.getLayer(id) && map.getLayoutProperty(id, "visibility") !== "none");
    if (!ids.length) return false;
    const f = map.queryRenderedFeatures(e.point, { layers: ids })[0];
    if (!f) return false;
    const p = f.properties;
    let html;
    if (f.layer.id === "ctx-tandeo") html = `<h4>${p.nombre}</h4><div>Días de servicio: <b>${p.dias}</b></div>
      ${p.horario ? `<div>Horario: <b>${p.horario}</b></div>` : ""}<div>Fuente de agua: ${p.suministro}</div><div>${fichaEv(CAPAS[0].lid)}</div>`;
    if (f.layer.id === "ctx-uga") html = await popupUga(p, e.lngLat);
    if (f.layer.id === "ctx-acuiferos") html = `<h4>Acuífero ${p.nombre} (${p.clave})</h4>
      <div>Disponibilidad media anual: <b style="color:${p.deficit === true || p.deficit === "true" ? "#c0392b" : "#2e86c1"}">${(+p.disponibilidad_hm3).toFixed(2)} hm³</b>
      ${p.deficit === true || p.deficit === "true" ? "(déficit)" : ""}</div><div>${fichaEv(CAPAS[2].lid)}</div>`;
    new maplibregl.Popup({ maxWidth: "340px" }).setLngLat(e.lngLat).setHTML(html).addTo(map);
    return true;
  }

  async function iniciar(m) {
    map = m;
    try { (await (await fetch("data/evidencia.json")).json()).forEach((e) => { if (!EV[e.layer_id] || e.zona === "gold") EV[e.layer_id] = e; }); } catch (e) { console.warn("sin evidencia.json"); }
    pintarPanel();
    for (const id of ["ctx-tandeo", "ctx-uga", "ctx-acuiferos"]) {
      map.on("mouseenter", id, () => (map.getCanvas().style.cursor = "pointer"));
      map.on("mouseleave", id, () => (map.getCanvas().style.cursor = ""));
    }
    map.on("click", (e) => {
      if (map.queryRenderedFeatures(e.point, { layers: ["esc-fill"] }).length) return; // lo atiende el popup del motor
      atiende(e);
    });
  }
  return { iniciar, atiende };
})();
