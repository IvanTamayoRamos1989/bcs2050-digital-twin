"""Aino.world-style Natural Language Prompt-to-Map Spatial Engine for BCS2050 Digital Twin.

Translates plain-English and plain-Spanish spatial questions into executable map visualizations:
filtered GeoJSON highlight overlays, automated layer toggles, 3D metric selection, camera framing,
dynamic map legends, and factual summary context grounded in the active geospatial store.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from typing import Any

from shapely.geometry import mapping, shape

from backend.domain_calculators import compute_clinic_access_comparison
from backend.h3_engine import get_h3_grid
from backend.live_feeds import get_live_telemetry_summary
from backend.params_bcs2050 import (
    DESAL_CAPEX_MDP_PER_LPS,
    DESAL_ENERGY_KWH_PER_M3,
    PERSONS_PER_DWELLING,
    WATER_DOTACION_L_HAB_DAY,
    desal_lps_to_capex_mdp,
    desal_lps_to_mw,
    homes_to_water_demand_hm3_yr,
)
from backend.scenario_lab import get_playbook_spec, optimize_feasible_scenarios
from backend.simulation_bridge import run_twin_simulation
from backend.spatial_store import load_layer_geojson

MAX_HIGHLIGHT_BYTES = 320 * 1024

_ES_HINT_WORDS = {
    "donde", "cual", "cuales", "cuanto", "cuanta", "cuantos", "cuantas", "vivienda", "viviendas",
    "agua", "energia", "desalacion", "desaladora", "acuifero", "acuiferos", "puede", "pueden",
    "sumar", "agregar", "muestrame", "muestra", "ver", "que", "como", "deficit", "protegida",
    "protegidas", "zonas", "zona", "ciudad", "red", "techo", "techos", "para", "sobre", "riesgo",
    "riesgos", "inundacion", "inundaciones", "resiliencia", "hidrico", "hidrica", "tandeo",
    "subestacion", "subestaciones", "cuales", "tiene", "tienen", "necesita", "genera", "consumo",
    "consume", "costo", "inversion", "habitantes", "densidad", "arroyo", "arroyos", "sin", "por",
}

_EN_HINT_WORDS = {
    "where", "which", "what", "how", "much", "many", "show", "display", "why", "homes",
    "housing", "water", "stressed", "stress", "protected", "land", "energy", "power", "grid",
    "desalination", "aquifer", "aquifers", "can", "add", "with", "without", "for", "the", "are",
    "about", "risk", "flood", "solar", "rooftop", "deficit", "cost", "investment", "needed",
    "density", "neighborhood", "substation", "substations", "most", "top", "least", "urban",
}


def detect_query_language(question: str, fallback: str = "es") -> str:
    """Detect whether the user prompt is in Spanish ('es') or English ('en') (A-01)."""
    raw = (question or "").strip()
    fb = "en" if str(fallback).strip().lower().startswith("en") else "es"
    if not raw:
        return fb

    has_es_chars = any(ch in raw.lower() for ch in ("á", "é", "í", "ó", "ú", "ñ", "ü", "¿", "¡"))
    es_score = 3 if has_es_chars else 0
    en_score = 0

    norm = unicodedata.normalize("NFKD", raw.lower())
    ascii_low = "".join(ch for ch in norm if not unicodedata.combining(ch))
    words = re.findall(r"[a-z]+", ascii_low)
    for w in words:
        if w in _ES_HINT_WORDS:
            es_score += 2
        elif w in _EN_HINT_WORDS:
            en_score += 2

    if es_score > en_score:
        return "es"
    if en_score > es_score:
        return "en"
    return fb

GEO_FOCUS_MAP: list[tuple[tuple[str, ...], str, str, dict[str, Any]]] = [
    (
        ("cabo san lucas", "cabo", "cabos", "los cabos", "el tezal", "tezal", "san lucas"),
        "03008",
        "Los Cabos",
        {"lon": -109.9167, "lat": 22.905, "zoom": 11.4, "pitch": 48.0, "bearing": -12.0},
    ),
    (
        ("san jose del cabo", "san josé del cabo", "san jose", "san josé"),
        "03008",
        "San José del Cabo",
        {"lon": -109.698, "lat": 23.062, "zoom": 11.6, "pitch": 48.0, "bearing": -14.0},
    ),
    (
        ("todos santos",),
        "03003",
        "Todos Santos",
        {"lon": -110.226, "lat": 23.449, "zoom": 12.2, "pitch": 46.0, "bearing": -10.0},
    ),
    (
        ("sierra de la laguna", "sierra laguna", "la laguna"),
        "03003",
        "Sierra de la Laguna",
        {"lon": -109.96, "lat": 23.55, "zoom": 10.2, "pitch": 58.0, "bearing": -18.0},
    ),
    (
        ("la paz", "lapaz", "malecon", "malecón", "tandeo"),
        "03003",
        "La Paz",
        {"lon": -110.3128, "lat": 24.1426, "zoom": 11.4, "pitch": 48.0, "bearing": -15.0},
    ),
    (
        ("loreto", "bahia de loreto", "bahía de loreto"),
        "03009",
        "Loreto",
        {"lon": -111.3489, "lat": 26.0127, "zoom": 11.4, "pitch": 48.0, "bearing": -12.0},
    ),
    (
        ("comondu", "comondú", "ciudad constitucion", "ciudad constitución", "santo domingo"),
        "03001",
        "Comondú",
        {"lon": -111.6703, "lat": 25.0322, "zoom": 10.6, "pitch": 45.0, "bearing": -8.0},
    ),
    (
        ("mulege", "mulegé", "santa rosalia", "santa rosalía", "guerrero negro", "vizcaino", "vizcaíno"),
        "03002",
        "Mulegé",
        {"lon": -112.2676, "lat": 27.3396, "zoom": 9.8, "pitch": 46.0, "bearing": -10.0},
    ),
]

MUN_BBOXES: dict[str, tuple[float, float, float, float]] = {
    "03008": (-110.25, 22.80, -109.40, 23.70),
    "03003": (-111.20, 23.25, -109.65, 25.10),
    "03009": (-111.75, 25.45, -111.00, 26.55),
    "03001": (-112.60, 24.25, -110.80, 26.50),
    "03002": (-115.25, 26.30, -111.50, 28.20),
}

DEFAULT_STATE_CAM = {"lon": -111.45, "lat": 25.10, "zoom": 6.6, "pitch": 45.0, "bearing": -12.0}

ALL_THEMATIC_LAYERS: tuple[str, ...] = (
    "h3Grid",
    "agebs",
    "zoning",
    "aquifers",
    "tandeo",
    "waterNetworkLc",
    "powerGrid",
    "services",
    "transit",
    "poer",
    "anps",
    "corridorArcs",
    "plannedProjects",
    "airTraffic",
    "marineTraffic",
    "arroyosRivers",
    "hazardAtlas",
    "parksPublicSpace",
    "landTenure",
    "mobilityArterials",
    "airportsPortsMarinas",
    "coastalEcosystems",
    "culturalHeritage",
    "wasteManagement",
)

_MUNI_NAMES_BY_CODE: dict[str, str] = {
    "03001": "Comondú",
    "03002": "Mulegé",
    "03003": "La Paz",
    "03008": "Los Cabos",
    "03009": "Loreto",
}


def _strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", (text or "").lower()) if not unicodedata.combining(ch)
    )


def _mentions_statewide_bcs(q_norm: str) -> bool:
    return any(
        tok in q_norm
        for tok in (
            "baja california sur",
            "todo bcs",
            "toda bcs",
            "en bcs",
            "in bcs",
            "all bcs",
            "across bcs",
            "statewide",
            "todo el estado",
            "nivel estatal",
            "toda la peninsula",
        )
    )


def _detect_all_geo_focuses(q_low: str, scope_id: str | None = None) -> list[tuple[str, str, dict[str, Any]]]:
    q_norm = _strip_accents(q_low)
    matches: list[tuple[str, str, dict[str, Any]]] = []
    seen_codes: set[str] = set()
    for keywords, mcode, label, cam in GEO_FOCUS_MAP:
        if mcode in seen_codes:
            continue
        if any(_strip_accents(k) in q_norm for k in keywords):
            seen_codes.add(mcode)
            matches.append((mcode, label, cam))
    if not matches and _mentions_statewide_bcs(q_norm):
        return []
    if not matches and scope_id and scope_id in MUN_BBOXES:
        fallback_cams = {m: (l, c) for _, m, l, c in GEO_FOCUS_MAP if m == scope_id}
        lbl, cam = fallback_cams.get(scope_id, (scope_id, DEFAULT_STATE_CAM))
        matches.append((scope_id, lbl, cam))
    return matches


def _detect_geo_focus(q_low: str, scope_id: str) -> tuple[str | None, str | None, dict[str, Any] | None]:
    q_norm = _strip_accents(q_low)
    for keywords, mcode, label, cam in GEO_FOCUS_MAP:
        if any(_strip_accents(k) in q_norm for k in keywords):
            return mcode, label, cam
    if _mentions_statewide_bcs(q_norm):
        return None, "Baja California Sur", DEFAULT_STATE_CAM
    if scope_id in MUN_BBOXES:
        fallback_cams = {m: c for _, m, _, c in GEO_FOCUS_MAP if m == scope_id}
        return scope_id, None, fallback_cams.get(scope_id)
    return None, None, None


def _compute_camera_from_features(
    features: list[dict[str, Any]],
    fallback: dict[str, Any],
) -> dict[str, Any]:
    minx, miny, maxx, maxy = float("inf"), float("inf"), float("-inf"), float("-inf")
    for feat in features:
        try:
            b = shape(feat["geometry"]).bounds
            minx = min(minx, b[0])
            miny = min(miny, b[1])
            maxx = max(maxx, b[2])
            maxy = max(maxy, b[3])
        except Exception:
            continue
    if not all(math.isfinite(v) for v in (minx, miny, maxx, maxy)):
        return dict(fallback)
    span = max(abs(maxx - minx), abs(maxy - miny), 0.04)
    if span > 4.2:
        zoom = 6.5
    elif span > 2.2:
        zoom = 7.4
    elif span > 1.0:
        zoom = 8.6
    elif span > 0.35:
        zoom = 10.2
    elif span > 0.12:
        zoom = 11.6
    else:
        zoom = 12.6
    return {
        "lon": round((minx + maxx) * 0.5, 4),
        "lat": round((miny + maxy) * 0.5, 4),
        "zoom": zoom,
        "pitch": 46.0,
        "bearing": -12.0,
    }


def _in_bbox(feat: dict[str, Any], bbox: tuple[float, float, float, float]) -> bool:
    try:
        b = shape(feat["geometry"]).bounds
        return not (b[2] < bbox[0] or b[0] > bbox[2] or b[3] < bbox[1] or b[1] > bbox[3])
    except Exception:
        return False


def _fit_geojson_size(features: list[dict[str, Any]], max_bytes: int = MAX_HIGHLIGHT_BYTES) -> dict[str, Any]:
    """Ensure highlight GeoJSON stays snappy for inline chat JSON responses."""
    fc = {"type": "FeatureCollection", "features": features}
    raw = json.dumps(fc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(raw) <= max_bytes:
        return fc

    for tol in (0.0012, 0.003, 0.006):
        shrunk: list[dict[str, Any]] = []
        for f in features:
            try:
                g = shape(f["geometry"]).simplify(tol, preserve_topology=True)
                if g.is_empty:
                    g = shape(f["geometry"])
                shrunk.append({"type": "Feature", "geometry": mapping(g), "properties": f.get("properties") or {}})
            except Exception:
                shrunk.append(f)
        cand = {"type": "FeatureCollection", "features": shrunk}
        if len(json.dumps(cand, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) <= max_bytes:
            return cand

    # Final cap safeguard
    return {"type": "FeatureCollection", "features": shrunk[:120]}


def _tag_feat(
    feat: dict[str, Any],
    *,
    fill: list[int],
    line: list[int],
    title: str,
    detail: str,
) -> dict[str, Any]:
    props = dict(feat.get("properties") or {})
    props["_ai_color"] = fill
    props["_ai_line_color"] = line
    props["_ai_title"] = title
    props["_ai_detail"] = detail
    return {"type": "Feature", "geometry": feat["geometry"], "properties": props}


def _feature_center(feat: dict[str, Any]) -> tuple[float, float] | None:
    props = feat.get("properties") or {}
    if props.get("centroid_lon") is not None and props.get("centroid_lat") is not None:
        return float(props["centroid_lon"]), float(props["centroid_lat"])
    try:
        pt = shape(feat["geometry"]).centroid
        if math.isfinite(pt.x) and math.isfinite(pt.y):
            return round(float(pt.x), 5), round(float(pt.y), 5)
    except Exception:
        return None
    return None


def detect_synthetic_water_query(query: str) -> dict[str, Any] | None:
    """AI03 / UX07: Parse explicit synthetic water-demand calculation requests separately from map queries."""
    q = _strip_accents((query or "").lower())
    wants_map = any(k in q for k in ("muestra", "mapa", "capa", "infill", "ageb", "edad", "show map", "compara"))
    has_units = ("vivienda" in q or "hogar" in q or "home" in q or "viv" in q) and (
        "l/hab" in q or "litros" in q or "perdida" in q or "loss" in q or "dotacion" in q or "m3" in q or "hm3" in q
    )
    if wants_map or not has_units:
        return None
    m_dw = re.search(r"([\d,\.]+)\s*(?:viviendas|hogares|homes|viv)\b", q)
    m_ppd = re.search(r"([\d\.]+)\s*(?:hab/viv|personas/viv|people/home|hab\s*por\s*viv)", q)
    m_lpd = re.search(r"([\d\.]+)\s*(?:l/hab/dia|l/hab/d|litros|l/person/day|l/hab)", q)
    m_loss = re.search(r"([\d\.]+)\s*%\s*(?:de\s*)?(?:perdidas|loss|fugas)?", q)
    if not m_dw:
        return None
    dwellings = float(m_dw.group(1).replace(",", ""))
    ppd = float(m_ppd.group(1)) if m_ppd else 3.1
    lpd = float(m_lpd.group(1)) if m_lpd else 240.0
    loss = float(m_loss.group(1)) if m_loss else 30.0
    return {
        "dwellings": dwellings,
        "persons_per_dwelling": ppd,
        "liters_per_person_day": lpd,
        "loss_pct_on_supply": loss,
    }


def _finalize_map_action(action: dict[str, Any] | None) -> dict[str, Any] | None:
    if not action:
        return None
    allowed_munis = set(str(c) for c in (action.get("requested_municipality_codes") or []) if c)
    hl = action.get("highlight_geojson")
    feats = list((hl or {}).get("features") or []) if isinstance(hl, dict) else []
    if allowed_munis and feats:
        # AI04: Enforce requested municipality set before rendering, ranking or totals
        filtered_feats = []
        for f in feats:
            props = f.get("properties") or {}
            fc = str(props.get("municipality_code") or "")
            if not fc or fc in allowed_munis:
                filtered_feats.append(f)
        if len(filtered_feats) != len(feats):
            feats = filtered_feats
            hl = {**hl, "features": feats}
            action["highlight_geojson"] = hl
    if feats:
        raw_count = int(action.get("matched_count") or len(feats))
        if raw_count != len(feats):
            action["total_matched_count"] = raw_count
        action["matched_count"] = len(feats)

    intent = str(action.get("intent") or "")
    enabled = list(action.get("layers_to_enable") or [])
    if intent not in {"reset_map", "none"} and enabled:
        explicit_disable = set(action.get("layers_to_disable") or [])
        auto_disable = [l for l in ALL_THEMATIC_LAYERS if l not in enabled]
        action["layers_to_disable"] = list(dict.fromkeys([*auto_disable, *explicit_disable]))
        action.setdefault("reset_thematic_layers", True)

    if not action.get("target_scope_id"):
        req_codes = list(action.get("requested_municipality_codes") or [])
        if len(req_codes) == 1:
            action["target_scope_id"] = req_codes[0]
        elif len(req_codes) >= 2:
            action["target_scope_id"] = "03"
        elif action.get("fly_to") == DEFAULT_STATE_CAM:
            action["target_scope_id"] = "03"

    if "cited_locations" not in action:
        cited: list[dict[str, Any]] = []
        seen: set[str] = set()
        for feat in feats:
            props = feat.get("properties") or {}
            loc_id = str(
                props.get("cvegeo_ageb")
                or props.get("facility_id")
                or props.get("aquifer_code")
                or props.get("_ai_title")
                or ""
            )
            if not loc_id or loc_id in seen:
                continue
            center = _feature_center(feat)
            if not center:
                continue
            seen.add(loc_id)
            title = str(
                props.get("_ai_title")
                or props.get("facility_name")
                or (f"AGEB {loc_id}" if props.get("cvegeo_ageb") else loc_id)
            )
            muni = str(
                props.get("municipality_name")
                or _MUNI_NAMES_BY_CODE.get(str(props.get("municipality_code") or ""), "")
            )
            detail = str(props.get("_ai_detail") or "")
            cited.append(
                {
                    "id": loc_id,
                    "label": title,
                    "municipality": muni,
                    "detail": detail,
                    "lon": center[0],
                    "lat": center[1],
                    "zoom": 13.8 if (props.get("cvegeo_ageb") or props.get("facility_id")) else 10.6,
                }
            )
            if len(cited) >= 6:
                break
        action["cited_locations"] = cited
    return action


def resolve_spatial_map_action(
    *,
    query: str,
    scope_id: str = "03",
    language: str = "es",
) -> dict[str, Any] | None:
    """Resolve an Aino.world-style spatial prompt into executable map layers, highlights & camera."""
    return _finalize_map_action(
        _resolve_spatial_map_action_raw(query=query, scope_id=scope_id, language=language)
    )


def _resolve_spatial_map_action_raw(
    *,
    query: str,
    scope_id: str = "03",
    language: str = "es",
) -> dict[str, Any] | None:
    q_low = (query or "").strip().lower()
    if not q_low:
        return None
    if detect_synthetic_water_query(query) is not None:
        return None
    q_ascii = _strip_accents(q_low)
    detected_lang = detect_query_language(query, fallback=language)
    is_en = detected_lang == "en"
    all_focuses = _detect_all_geo_focuses(q_low, scope_id)
    allowed_muni_codes: tuple[str, ...] = tuple(dict.fromkeys(f[0] for f in all_focuses))
    if len(all_focuses) >= 2:
        muni_code, muni_label, muni_cam = None, " · ".join(f[1] for f in all_focuses), DEFAULT_STATE_CAM
    else:
        muni_code, muni_label, muni_cam = _detect_geo_focus(q_low, scope_id)
    q_low = q_ascii

    # 0. Reset / Clear map filter
    if any(p in q_low for p in ("reset map", "clear filter", "clear map", "clear highlight", "limpiar mapa", "restablecer mapa", "quitar filtro")):
        return {
            "intent": "reset_map",
            "title": "Map Filters Cleared" if is_en else "Filtros Limpios",
            "subtitle": "Default Digital Twin state restored" if is_en else "Vista base del Gemelo Digital restablecida",
            "matched_count": 0,
            "clear_highlight": True,
            "fly_to": DEFAULT_STATE_CAM,
            "analysis_context": {"action": "cleared_active_spatial_highlights"},
        }

    # 0b. Uber H3 Hexagonal Grid visualization
    if any(p in q_low for p in ("uber h3", "h3", "hex", "hexagon", "hexagonal", "hexágono", "hexagono", "malla hexagonal")):
        metric_key = "city_science_index"
        metric_label = "City Science Index"
        if any(k in q_low for k in ("solar", "pv", "photovoltaic", "fotovoltaic")):
            metric_key = "solar_mw"
            metric_label = "Rooftop Solar (MW)"
        elif any(k in q_low for k in ("flood", "surge", "coastal", "risk", "inundac", "marea")):
            metric_key = "surge_exposed_pct"
            metric_label = "Surge <6m Exposure (%)"
        elif any(k in q_low for k in ("infill", "housing", "vivienda")):
            metric_key = "infill_homes_potential"
            metric_label = "2050 Infill Homes"
        elif any(k in q_low for k in ("15", "walk", "proxim")):
            metric_key = "city15_score"
            metric_label = "15-Minute City"
        elif any(k in q_low for k in ("densit", "densidad", "pop")):
            metric_key = "density_hab_ha_2025"
            metric_label = "Population Density (hab/ha)"

        res = 7 if muni_code else 6
        grid = get_h3_grid(resolution=res, mun_code=muni_code, limit=800)
        cells = list(grid.get("cells") or [])
        cells.sort(key=lambda c: float(c.get(metric_key) or 0.0), reverse=True)
        top_cells = cells[:6]
        return {
            "intent": "uber_h3_grid",
            "title": (
                f"Uber H3 Res {res} · {metric_label}" + (f" · {muni_label}" if muni_label else "")
                if is_en
                else f"Malla Uber H3 Res {res} · {metric_label}" + (f" · {muni_label}" if muni_label else "")
            ),
            "subtitle": f"{grid['count']} hex cells ({grid['hex_avg_area_km2']} km²/hex) · {grid['total_buildings']:,} 3D buildings",
            "matched_count": grid["count"],
            "layers_to_enable": ["h3Grid"],
            "layers_to_disable": ["agebs"],
            "active_metric": metric_key,
            "h3_resolution": res,
            "fly_to": muni_cam or DEFAULT_STATE_CAM,
            "legend": [
                {"label": f"Low {metric_label}", "color": "#440154"},
                {"label": "Mid", "color": "#21918C"},
                {"label": f"High {metric_label}", "color": "#FDE725"},
            ],
            "analysis_context": {
                "h3_resolution": res,
                "hex_cells_count": grid["count"],
                "hex_avg_area_km2": grid["hex_avg_area_km2"],
                "total_buildings": grid["total_buildings"],
                "total_solar_mw": grid["total_solar_mw"],
                "active_metric": metric_key,
                "top_hex_hotspots": [
                    {
                        "h3_index": c["h3_index"],
                        "city": c["city_name"],
                        "buildings_count": c["buildings_count"],
                        "solar_mw": c["solar_mw"],
                        "city_science_index": c["city_science_index"],
                        metric_key: c.get(metric_key),
                    }
                    for c in top_cells
                ],
            },
        }

    # 0c. Best-Practice / Data-Bounded Scenario Testing & Pareto Optimization
    q_ascii = q_low.replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u")
    scenario_triggers = (
        "singapore",
        "tucson",
        "water loop",
        "ciclo hidrico",
        "paris",
        "barcelona",
        "superblock",
        "superzana",
        "copenhagen",
        "hermosillo",
        "sponge",
        "esponja",
        "las vegas",
        "cape town",
        "tourism cap",
        "turismo bajo capacidad",
        "freiburg",
        "abu dhabi",
        "solar microgrid",
        "microrred",
        "stress test",
        "sin limites",
        "unbounded",
        "optimize",
        "optimiz",
        "pareto",
        "best feasible",
        "mejor escenario",
        "test scenario",
        "probar escenario",
    )
    if any(p in q_ascii for p in scenario_triggers):
        target_scope = muni_code or scope_id
        cam = muni_cam or DEFAULT_STATE_CAM
        is_opt = any(k in q_ascii for k in ("optimize", "optimiz", "pareto", "best feasible", "mejor escenario"))
        if is_opt:
            obj = (
                "max_water"
                if any(w in q_ascii for w in ("water", "agua", "aquifer", "acuif"))
                else ("low_capex" if any(c in q_ascii for c in ("capex", "fiscal", "budget", "presupuesto", "cheap", "bajo")) else "balanced_sdi")
            )
            opt = optimize_feasible_scenarios(scope_id=target_scope, objective=obj, language="en" if is_en else "es")
            best = next((p for p in opt["pareto_options"] if p["objective"] == opt["selected_objective"]), opt["pareto_options"][0])
            return {
                "intent": "scenario_optimize",
                "title": f"{best['title']} · {opt['scope_name']}",
                "subtitle": f"SDI {best['sdi_score_2050']} · Aquifer {best['aquifer_balance_2050_hm3']:+.1f} hm³ · CAPEX {best['scenario_capex_25yr_mdp']:,.0f} MDP",
                "matched_count": opt["candidates_evaluated"],
                "layers_to_enable": ["h3Grid", "aquifers"],
                "fly_to": cam,
                "scenario_action": {
                    "open_scenarios_tab": True,
                    "scope_id": target_scope,
                    "enforce_data_limits": True,
                    "optimize_objective": obj,
                    "custom_levers": opt["recommended_levers"],
                },
                "analysis_context": {
                    "scope": opt["scope_name"],
                    "objective": obj,
                    "candidates_evaluated": opt["candidates_evaluated"],
                    "recommended": best,
                    "pareto_options": opt["pareto_options"],
                },
            }

        pb_id = "BP_SINGAPORE_TUCSON_WATER_LOOP"
        if any(k in q_ascii for k in ("paris", "barcelona", "superblock", "superzana", "15-min", "15 min", "vienna")):
            pb_id = "BP_PARIS_BARCELONA_15MIN_SUPERZANA"
        elif any(k in q_ascii for k in ("copenhagen", "hermosillo", "sponge", "esponja", "cyclone", "ciclon")):
            pb_id = "BP_COPENHAGEN_HERMOSILLO_SPONGE_ARROYO"
        elif any(k in q_ascii for k in ("las vegas", "cape town", "tourism", "hotel", "turismo")):
            pb_id = "BP_LAS_VEGAS_CAPE_TOWN_TOURISM_CAP"
        elif any(k in q_ascii for k in ("freiburg", "abu dhabi", "solar", "microgrid", "microrred", "sibcs")):
            pb_id = "BP_FREIBURG_ABU_DHABI_SOLAR_MICROGRID"
        elif any(k in q_ascii for k in ("stress test", "sin limites", "unbounded")):
            pb_id = "BP_UNCONSTRAINED_STRESS_CONTROL"

        enforce = not any(k in q_ascii for k in ("stress test", "sin limites", "unbounded", "without limits"))
        sim = run_twin_simulation(
            scope_id=target_scope,
            playbook_id=pb_id,
            enforce_data_limits=enforce,
            target_year=2050,
            language="en" if is_en else "es",
        )
        pb_spec = get_playbook_spec(pb_id) or {}
        dc = sim.get("data_constraints") or {}
        snap = sim.get("active_year_snapshot") or {}
        return {
            "intent": "scenario_best_practice",
            "title": f"{sim['scenario_meta']['title']} · {sim['scope_name']}",
            "subtitle": f"SDI {snap.get('sdi_score_100')} · {dc.get('overall_feasibility')} ({dc.get('feasible_score_pct')}%)",
            "matched_count": len(dc.get("subsystem_checks") or []),
            "layers_to_enable": list(pb_spec.get("recommended_layers") or ["h3Grid"]),
            "fly_to": cam,
            "scenario_action": {
                "open_scenarios_tab": True,
                "scope_id": target_scope,
                "playbook_id": pb_id,
                "enforce_data_limits": enforce,
            },
            "analysis_context": {
                "scope_name": sim["scope_name"],
                "playbook": dc.get("active_playbook"),
                "overall_feasibility": dc.get("overall_feasibility"),
                "clamped_levers": dc.get("clamped_levers"),
                "exceeded_levers": dc.get("exceeded_levers"),
                "snapshot_2050": snap,
                "subsystem_checks": dc.get("subsystem_checks"),
                "bau_delta_2050": dc.get("bau_delta_2050"),
            },
        }

    # 1.0 Coastal Ecosystems (Mangroves, Ramsar Wetlands, Coral Reefs, Desert Oases - H9)
    if any(p in q_low for p in (
        "manglar", "mangrove", "humedal", "wetland", "ramsar", "arrecife", "coral", "oasis",
        "ecosistema costero", "ecosistemas costeros"
    )):
        eco_fc = load_layer_geojson("coastal_ecosystems")
        feats = eco_fc.get("features") or []
        if muni_code and muni_code in MUN_BBOXES:
            scoped = [f for f in feats if _in_bbox(f, MUN_BBOXES[muni_code])]
            if scoped:
                feats = scoped

        tagged: list[dict[str, Any]] = []
        by_type: dict[str, dict[str, Any]] = {}
        total_ha = 0.0
        for f in feats[:180]:
            p = f.get("properties") or {}
            etype = str(p.get("eco_type") or "coastal_habitat")
            aha = float(p.get("area_ha") or 0.0)
            total_ha += aha
            bucket = by_type.setdefault(etype, {"count": 0, "area_ha": 0.0})
            bucket["count"] += 1
            bucket["area_ha"] = round(bucket["area_ha"] + aha, 1)
            fill = [20, 184, 166, 175] if "mangr" in etype.lower() else [56, 189, 248, 165]
            line = [15, 118, 110, 235]
            tagged.append(
                _tag_feat(
                    f,
                    fill=fill,
                    line=line,
                    title=str(p.get("name") or etype),
                    detail=f"{etype} · {aha:,.1f} ha · {p.get('source') or 'SEMARNAT/CONABIO'}",
                )
            )
        hl_fc = _fit_geojson_size(tagged)
        shown_count = len(hl_fc.get("features") or [])
        cam = _compute_camera_from_features(tagged, muni_cam or DEFAULT_STATE_CAM)
        return {
            "intent": "coastal_ecosystems",
            "title": "Mangroves, Ramsar Wetlands & Coastal Ecosystems" if is_en else "Manglares, Humedales Ramsar y Ecosistemas Costeros",
            "subtitle": f"{len(feats)} polígonos ({round(total_ha):,} ha)" + (f" · {muni_label}" if muni_label else "") if not is_en else f"{len(feats)} polygons ({round(total_ha):,} ha)" + (f" · {muni_label}" if muni_label else ""),
            "matched_count": shown_count,
            "total_matched_count": len(feats),
            "layers_to_enable": ["coastalEcosystems", "anps"],
            "layers_to_disable": ["aquifers", "hazardAtlas", "powerGrid"],
            "fly_to": cam,
            "legend": [
                {"label": "SEMARNAT Mangroves / Wetlands" if is_en else "Manglares / Humedales SEMARNAT", "color": "#14B8A6"},
                {"label": "Coral Reefs & Desert Oases" if is_en else "Arrecifes de Coral y Oasis", "color": "#38BDF8"},
            ],
            "highlight_geojson": hl_fc,
            "analysis_context": {
                "total_ecosystem_polygons": len(feats),
                "total_area_ha": round(total_ha, 1),
                "breakdown_by_eco_type": by_type,
                "scope": muni_label or "Baja California Sur",
            },
        }

    # 1. Protected Land / Conservation / ANPs / POER
    if any(p in q_low for p in (
        "protected", "protection", "conservation", "anp", "poer", "national park", "biosphere",
        "naturaleza", "protegid", "áreas naturales", "areas naturales", "conservacion", "conservación", "reserva de la biosfera"
    )):
        anps_fc = load_layer_geojson("anps")
        feats = anps_fc.get("features") or []
        if muni_code and muni_code in MUN_BBOXES:
            scoped = [f for f in feats if _in_bbox(f, MUN_BBOXES[muni_code])]
            if scoped:
                feats = scoped

        tagged: list[dict[str, Any]] = []
        total_ha = 0.0
        top_items: list[dict[str, Any]] = []
        for f in feats:
            p = f.get("properties") or {}
            area_ha = float(p.get("area_ha") or 0.0)
            total_ha += area_ha
            cls = str(p.get("area_class") or "")
            is_vol = "ADVC" in cls or "VOLUNTARY" in cls.upper()
            fill = [52, 211, 153, 145] if is_vol else [16, 185, 129, 155]
            line = [6, 95, 70, 235]
            name = str(p.get("area_name") or "Protected Area")
            cat = str(p.get("cat_manejo") or cls or "CONANP ANP")
            tagged.append(_tag_feat(f, fill=fill, line=line, title=name, detail=f"{cat} · {area_ha:,.0f} ha"))
            top_items.append({"name": name, "category": cat, "area_ha": round(area_ha, 1)})

        top_items.sort(key=lambda x: -x["area_ha"])
        cam = _compute_camera_from_features(tagged, muni_cam or DEFAULT_STATE_CAM)
        return {
            "intent": "protected_land",
            "title": "Protected Land & Conservation Areas" if is_en else "Áreas Naturales Protegidas y POER",
            "subtitle": f"{len(tagged)} CONANP ANPs · {round(total_ha):,} ha" + (f" · {muni_label}" if muni_label else ""),
            "matched_count": len(tagged),
            "layers_to_enable": ["anps", "poer", "coastalEcosystems"],
            "layers_to_disable": ["aquifers", "hazardAtlas", "landTenure"],
            "fly_to": cam,
            "legend": [
                {"label": "CONANP Federal Reserves / Parks" if is_en else "ANPs Federales CONANP", "color": "#10B981"},
                {"label": "Voluntary Conservation (ADVC)" if is_en else "Conservación Voluntaria (ADVC)", "color": "#34D399"},
                {"label": "POERBCS Ecological UGAs" if is_en else "UGAs Ecológicas POERBCS", "color": "#84CC16"},
            ],
            "highlight_geojson": _fit_geojson_size(tagged),
            "analysis_context": {
                "matched_protected_polygons": len(tagged),
                "total_area_ha": round(total_ha, 1),
                "largest_protected_areas": top_items[:8],
                "layers_activated": ["anps (76)", "poer_ugas (1,990)", "coastal_ecosystems (955)"],
            },
        }

    # 1b. Quantitative Infill Housing & Water Demand (A-04, A-05 - evaluated before Water Stress)
    if any(p in q_low for p in (
        "infill", "housing", "homes", "vivienda", "viviendas", "zonificación", "zonificacion",
        "densidad", "cus", "cos", "sumar ", "habitacional"
    )):
        agebs = load_layer_geojson("agebs").get("features") or []
        if muni_code:
            scoped = [f for f in agebs if str((f.get("properties") or {}).get("municipality_code") or "") == muni_code]
            if scoped:
                agebs = scoped
        eligible = [
            f
            for f in agebs
            if not bool((f.get("properties") or {}).get("in_anp"))
            and int((f.get("properties") or {}).get("infill_homes_potential") or 0) > 0
        ]
        if not eligible:
            eligible = agebs
        ranked = sorted(eligible, key=lambda f: -float((f.get("properties") or {}).get("infill_homes_potential") or 0.0))[:30]

        m_homes = re.search(r"(\d[\d,\.]{2,})\s*(?:viviendas?|homes?|dwellings?|casas?)", q_low)
        requested_homes = 10_000
        if m_homes:
            digits = re.sub(r"[^\d]", "", m_homes.group(1))
            if digits.isdigit() and int(digits) >= 50:
                requested_homes = int(digits)
        water_demand_hm3 = homes_to_water_demand_hm3_yr(requested_homes)
        eq_swro_lps = round(water_demand_hm3 / 0.031536, 1)
        eq_swro_mw = desal_lps_to_mw(eq_swro_lps)
        eq_swro_capex_mdp = desal_lps_to_capex_mdp(eq_swro_lps)

        tagged = []
        top_items = []
        total_infill = 0
        for f in ranked:
            p = f.get("properties") or {}
            inf = int(p.get("infill_homes_potential") or 0)
            total_infill += inf
            c15 = p.get("city15_score")
            detail = (
                f"Infill Potential: +{inf:,} homes · 15-Min Score: {c15} [MODELED]"
                if is_en
                else f"Potencial Infill: +{inf:,} viv · 15-Min: {c15} [MODELADO]"
            )
            tagged.append(
                _tag_feat(
                    f,
                    fill=[16, 185, 129, 170],
                    line=[255, 255, 255, 235],
                    title=f"AGEB {p.get('cvegeo_ageb')} · {p.get('municipality_name')}",
                    detail=detail,
                )
            )
            top_items.append(
                {
                    "ageb": p.get("cvegeo_ageb"),
                    "municipality": p.get("municipality_name"),
                    "infill_homes": inf,
                    "city15_score": c15,
                    "water_demand_hm3_yr": homes_to_water_demand_hm3_yr(inf),
                }
            )
        cam = muni_cam or _compute_camera_from_features(tagged, DEFAULT_STATE_CAM)
        return {
            "intent": "infill_housing",
            "title": "Priority 2050 Infill Housing Capacity" if is_en else "Capacidad Prioritaria de Vivienda Infill 2050",
            "subtitle": (
                f"Top {len(tagged)} AGEBs (+{total_infill:,} homes) · +{requested_homes:,} demand = {water_demand_hm3:.2f} hm³/yr"
                if is_en
                else f"Top {len(tagged)} AGEBs (+{total_infill:,} viv.) · {requested_homes:,} viv. = {water_demand_hm3:.2f} hm³/año"
            ),
            "matched_count": len(tagged),
            "layers_to_enable": ["agebs", "buildings3d", "zoning"],
            "layers_to_disable": ["aquifers", "tandeo", "waterNetworkLc", "anps", "poer", "hazardAtlas", "powerGrid"],
            "active_challenge": "housing_land",
            "active_metric": "infill_homes_potential",
            "fly_to": cam,
            "legend": [
                {"label": "Top Infill Potential AGEBs" if is_en else "AGEBs Alto Potencial Infill", "color": "#10B981"},
                {"label": "PMDU Zoning Envelopes (CUS/COS)" if is_en else "Zonificación PMDU (CUS/COS)", "color": "#FF9F0A"},
            ],
            "highlight_geojson": _fit_geojson_size(tagged),
            "analysis_context": {
                "requested_homes": requested_homes,
                "water_demand_hm3_yr": water_demand_hm3,
                "dotacion_l_hab_day": WATER_DOTACION_L_HAB_DAY,
                "persons_per_dwelling": PERSONS_PER_DWELLING,
                "equivalent_swro_lps": eq_swro_lps,
                "equivalent_swro_mw": eq_swro_mw,
                "equivalent_swro_capex_mdp": eq_swro_capex_mdp,
                "top_infill_agebs": top_items[:10],
                "combined_top30_infill_homes": total_infill,
            },
        }

    # 1c. SIBCS Grid, Substations, Desalination Energy & Solar PV (A-03, A-05)
    if (
        any(
            p in q_low
            for p in (
                "solar", "photovoltaic", "rooftop pv", "renewable", "power grid", "substation",
                "sibcs", "energía", "energia", "eléctric", "electric", "subestación", "subestacion",
                "megawatt", "kwh", "desaladora", "desalacion", "desalación", "desalination",
            )
        )
        or re.search(r"\b\d+(?:\.\d+)?\s*(?:l\/s|lps|mw)\b", q_low)
    ) and not any(w in q_low for w in ("water stress", "estres hidrico", "estrés hídrico", "tandeo", "aquifer", "acuifero", "acuífero")):
        agebs = load_layer_geojson("agebs").get("features") or []
        if muni_code:
            scoped = [f for f in agebs if str((f.get("properties") or {}).get("municipality_code") or "") == muni_code]
            if scoped:
                agebs = scoped
        ranked = sorted(agebs, key=lambda f: -float((f.get("properties") or {}).get("solar_mw") or 0.0))[:30]

        swro_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:l\/s|lps|litros\s*por\s*segundo)", q_low)
        swro_lps = float(swro_match.group(1)) if swro_match else None
        swro_metrics = (
            {
                "swro_lps": swro_lps,
                "swro_mw": desal_lps_to_mw(swro_lps),
                "swro_capex_mdp": desal_lps_to_capex_mdp(swro_lps),
                "desal_energy_kwh_per_m3": DESAL_ENERGY_KWH_PER_M3,
                "desal_capex_mdp_per_lps": DESAL_CAPEX_MDP_PER_LPS,
            }
            if swro_lps is not None
            else None
        )

        tagged = []
        top_items = []
        total_mw = 0.0
        for f in ranked:
            p = f.get("properties") or {}
            mw = float(p.get("solar_mw") or 0.0)
            total_mw += mw
            tagged.append(
                _tag_feat(
                    f,
                    fill=[245, 158, 11, 175],
                    line=[254, 240, 138, 240],
                    title=f"AGEB {p.get('cvegeo_ageb')} · {p.get('municipality_name')}",
                    detail=f"Solar PV: {mw:.2f} MW · 3D Bldgs: {int(p.get('buildings_3d_count') or 0):,}",
                )
            )
            top_items.append({"ageb": p.get("cvegeo_ageb"), "municipality": p.get("municipality_name"), "solar_mw": round(mw, 2)})
        cam = muni_cam or _compute_camera_from_features(tagged, DEFAULT_STATE_CAM)
        subtitle_str = (
            f"SWRO {swro_lps:.0f} l/s = {swro_metrics['swro_mw']:.2f} MW · {swro_metrics['swro_capex_mdp']:,.1f} MDP"
            if swro_metrics
            else (
                f"SIBCS grid & top {len(tagged)} AGEBs ({total_mw:.1f} MW peak potential)"
                if is_en
                else f"Red SIBCS y top {len(tagged)} AGEBs ({total_mw:.1f} MW potencial en techos)"
            )
        )
        return {
            "intent": "energy_sibcs",
            "title": "SIBCS Power Grid, Substations & Solar" if is_en else "Red Eléctrica SIBCS, Subestaciones y Solar",
            "subtitle": subtitle_str,
            "matched_count": len(tagged),
            "layers_to_enable": ["powerGrid", "agebs", "plannedProjects", "buildings3d"],
            "layers_to_disable": ["aquifers", "tandeo", "waterNetworkLc", "anps", "poer", "hazardAtlas"],
            "active_challenge": "water_energy_climate",
            "active_metric": "solar_mw",
            "fly_to": cam,
            "legend": [
                {"label": "SIBCS Transmission & Substations" if is_en else "Red y Subestaciones SIBCS", "color": "#FACC15"},
                {"label": "High Rooftop Solar AGEBs (MW)" if is_en else "AGEBs Alto Potencial Solar (MW)", "color": "#F59E0B"},
            ],
            "highlight_geojson": _fit_geojson_size(tagged),
            "analysis_context": {
                "top_solar_agebs": top_items[:8],
                "combined_top30_mw": round(total_mw, 1),
                "swro_metrics": swro_metrics,
            },
        }

    # 2. Water-Stressed Areas / Aquifer Deficit / Tandeo / Rationing
    if any(p in q_low for p in (
        "water stress", "water stressed", "water deficit", "aquifer", "tandeo", "rationing",
        "scarcity", "overexploited", "agua", "estrés hídrico", "estres hidrico", "déficit hídrico",
        "deficit hidrico", "escasez", "acuífero", "acuifero", "sequía", "sequia", "morada", "desal"
    )):
        aq_fc = load_layer_geojson("aquifers")
        feats = aq_fc.get("features") or []
        stressed: list[dict[str, Any]] = []
        top_items: list[dict[str, Any]] = []
        total_deficit = 0.0
        for f in feats:
            p = f.get("properties") or {}
            dma = float(p.get("dma_2023_hm3") or 0.0)
            if dma <= 0.0:
                total_deficit += min(0.0, dma)
                is_critical = dma < -5.0
                fill = [220, 38, 38, 175] if is_critical else [245, 158, 11, 160]
                line = [255, 255, 255, 235] if is_critical else [120, 53, 15, 220]
                code = str(p.get("aquifer_code") or "")
                name = str(p.get("aquifer_name") or "Aquifer")
                exp_pct = p.get("exploitation_ratio_pct")
                detail = f"DMA 2023: {dma:+.3f} hm³/yr" + (f" · Exploit: {exp_pct}%" if exp_pct is not None else "")
                stressed.append(_tag_feat(f, fill=fill, line=line, title=f"Aquifer {code} · {name}", detail=detail))
                top_items.append({"code": code, "name": name, "dma_2023_hm3": round(dma, 3), "veda": p.get("veda_status")})

        top_items.sort(key=lambda x: x["dma_2023_hm3"])
        cam = muni_cam or DEFAULT_STATE_CAM
        return {
            "intent": "water_stress",
            "title": "Water-Stressed Aquifers & Rationing" if is_en else "Zonas con Estrés Hídrico (CONAGUA)",
            "subtitle": (
                f"{len(stressed)}/40 no-surplus aquifers · Tandeo + Purple-Line active"
                if is_en
                else f"{len(stressed)}/40 acuíferos sin disponibilidad · Tandeo y Línea Morada"
            ),
            "matched_count": len(stressed),
            "layers_to_enable": ["aquifers", "tandeo", "waterNetworkLc"],
            "layers_to_disable": ["anps", "poer", "hazardAtlas", "landTenure", "powerGrid"],
            "active_challenge": "water_energy_climate",
            "active_metric": "carrying_resilience_score",
            "fly_to": cam,
            "legend": [
                {"label": "Severe Deficit (< -5 hm³/yr)" if is_en else "Déficit Severo (< -5 hm³/año)", "color": "#DC2626"},
                {"label": "Deficit / Zero Surplus (<= 0 hm³)" if is_en else "Déficit / Sin Disponibilidad", "color": "#F59E0B"},
                {"label": "La Paz Tandeo Sectors (280)" if is_en else "Sectores Tandeo La Paz (280)", "color": "#F43F5E"},
            ],
            "highlight_geojson": _fit_geojson_size(stressed),
            "analysis_context": {
                "stressed_aquifers_count": len(stressed),
                "combined_deficit_hm3_yr": round(total_deficit, 2),
                "most_stressed_aquifers": top_items[:8],
                "layers_activated": ["aquifers (22 deficit/zero-availability)", "tandeo (280 La Paz rationing zones)", "water_network_lc (3,614 Los Cabos pipes & purple line)"],
            },
        }

    # 3. Flood, Surge & Cyclone Risk Zones (X-32 + H9 tr100)
    if any(p in q_low for p in (
        "flood", "hurricane", "cyclone", "storm surge", "surge", "arroyo", "heatwave", "hazard", "inundacion",
        "huracan", "marea", "tormenta", "riesgo", "calor", "ciclon", "+6m", "6m", "tr100", "tr 100", "tr=100", "pluvial", "deslizamiento"
    )):
        haz_fc = load_layer_geojson("hazard_atlas")
        feats = haz_fc.get("features") or []
        if muni_code and muni_code in MUN_BBOXES:
            scoped = [f for f in feats if _in_bbox(f, MUN_BBOXES[muni_code])]
            if scoped:
                feats = scoped
        priority_order = {"flood_tr100": 0, "storm_surge": 1, "heatwave": 2, "erosion_site": 3, "cyclone_basin": 4}
        feats_sorted = sorted(feats, key=lambda f: priority_order.get(str((f.get("properties") or {}).get("hazard_type")), 5))[:180]

        agebs_all = load_layer_geojson("agebs").get("features") or []
        if muni_code:
            scoped_agebs = [f for f in agebs_all if str((f.get("properties") or {}).get("municipality_code") or "") == muni_code]
            if scoped_agebs:
                agebs_all = scoped_agebs
        surge_agebs = sorted(
            [
                f
                for f in agebs_all
                if int((f.get("properties") or {}).get("surge_exposed_buildings") or 0) > 0
                or float((f.get("properties") or {}).get("surge_exposed_pct") or 0.0) > 0.0
            ],
            key=lambda f: (
                float((f.get("properties") or {}).get("surge_exposed_pct") or 0.0),
                int((f.get("properties") or {}).get("surge_exposed_buildings") or 0),
            ),
            reverse=True,
        )[:12]

        tagged = []
        top_surge_items = []
        for f in surge_agebs:
            p = f.get("properties") or {}
            pct = round(float(p.get("surge_exposed_pct") or 0.0), 1)
            bld = int(p.get("surge_exposed_buildings") or 0)
            pop = int(p.get("pobtot_2025_eic_calibrated") or 0)
            top_surge_items.append(
                {
                    "ageb": p.get("cvegeo_ageb"),
                    "municipality": p.get("municipality_name"),
                    "surge_exposed_pct": pct,
                    "surge_exposed_buildings": bld,
                    "population_2025": pop,
                }
            )
            tagged.append(
                _tag_feat(
                    f,
                    fill=[234, 88, 12, 175],
                    line=[255, 255, 255, 235],
                    title=f"AGEB {p.get('cvegeo_ageb')} · {p.get('municipality_name')}",
                    detail=(
                        f"Surge <6m: {pct:.1f}% · {bld:,} bldgs · Pop {pop:,}"
                        if is_en
                        else f"Marea <6m: {pct:.1f}% · {bld:,} edificios · {pop:,} hab"
                    ),
                )
            )

        counts_by_type: dict[str, int] = {}
        for f in feats_sorted:
            p = f.get("properties") or {}
            ht = str(p.get("hazard_type") or "hazard")
            counts_by_type[ht] = counts_by_type.get(ht, 0) + 1
            if ht == "flood_tr100":
                fill, line = [220, 38, 38, 165], [255, 255, 255, 220]
            elif ht == "storm_surge":
                fill, line = [234, 88, 12, 160], [255, 255, 255, 210]
            else:
                fill, line = [245, 158, 11, 125], [180, 83, 9, 200]
            tagged.append(
                _tag_feat(
                    f,
                    fill=fill,
                    line=line,
                    title=str(p.get("name") or ht),
                    detail=f"{ht} · {p.get('severity') or p.get('source') or ''}",
                )
            )
        hl_fc = _fit_geojson_size(tagged)
        shown_count = len(hl_fc.get("features") or [])
        cam = muni_cam or _compute_camera_from_features(tagged, DEFAULT_STATE_CAM)
        return {
            "intent": "flood_hazard",
            "title": "Flood, Surge & Climate Hazards" if is_en else "Atlas de Riesgos, Marea de Tormenta e Inundación Tr=100",
            "subtitle": f"{shown_count} zonas y polígonos de riesgo" + (f" · {muni_label}" if muni_label else "") if not is_en else f"{shown_count} hazard zones & AGEBs" + (f" · {muni_label}" if muni_label else ""),
            "matched_count": shown_count,
            "layers_to_enable": ["agebs", "hazardAtlas", "arroyosRivers", "buildings3d"],
            "layers_to_disable": ["anps", "poer", "aquifers"],
            "active_challenge": "water_energy_climate",
            "active_metric": "surge_exposed_pct",
            "fly_to": cam,
            "legend": [
                {"label": "Flood Hazard Tr=100" if is_en else "Inundación Tr=100", "color": "#DC2626"},
                {"label": "Coastal Storm Surge (<6m)" if is_en else "Marea de Tormenta (<6m)", "color": "#EA580C"},
                {"label": "Arroyo Flash-Flood Channels" if is_en else "Cauces de Arroyos", "color": "#0091B2"},
            ],
            "highlight_geojson": hl_fc,
            "analysis_context": {
                "matched_hazard_features": shown_count,
                "breakdown_by_hazard_type": counts_by_type,
                "top_surge_agebs": top_surge_items[:10],
                "scope": muni_label or "Baja California Sur",
            },
        }

    # 4. Real-Time Air & Marine Traffic
    if any(p in q_low for p in (
        "air traffic", "flight", "aircraft", "plane", "marine traffic", "vessel", "ship", "ais", "ads-b",
        "vuelo", "avión", "avion", "barco", "buque", "tráfico aéreo", "trafico aereo", "tráfico marítimo", "trafico maritimo"
    )):
        live = get_live_telemetry_summary()
        air = live.get("aircraft") or {}
        mar = live.get("marine") or {}
        air_list = air.get("aircraft") or []
        mar_list = mar.get("vessels") or []
        cam = DEFAULT_STATE_CAM
        if air_list:
            cam = {"lon": float(air_list[0]["lon"]), "lat": float(air_list[0]["lat"]), "zoom": 7.4, "pitch": 46.0, "bearing": -10.0}
        elif mar_list:
            cam = {"lon": float(mar_list[0]["lon"]), "lat": float(mar_list[0]["lat"]), "zoom": 8.2, "pitch": 46.0, "bearing": -10.0}
        return {
            "intent": "live_traffic",
            "title": "Real-Time Air & Marine Traffic" if is_en else "Tráfico Aéreo y Marítimo en Vivo",
            "subtitle": f"{len(air_list)} ADS-B flights · {len(mar_list)} AIS vessels",
            "matched_count": len(air_list) + len(mar_list),
            "layers_to_enable": ["airTraffic", "marineTraffic", "airportsPortsMarinas"],
            "fly_to": cam,
            "legend": [
                {"label": f"Live Flights ADS-B ({len(air_list)})" if is_en else f"Vuelos ADS-B ({len(air_list)})", "color": "#F59E0B"},
                {"label": f"Live Ships AIS ({len(mar_list)})" if is_en else f"Buques AIS ({len(mar_list)})", "color": "#007AFF"},
            ],
            "analysis_context": {
                "live_aircraft_count": len(air_list),
                "sample_flights": air_list[:6],
                "live_vessels_count": len(mar_list),
                "sample_vessels": mar_list[:6],
                "air_source": air.get("source"),
                "marine_source": mar.get("source"),
            },
        }

    # 5. Social Lag / Vulnerability (CONEVAL IRS)
    if any(p in q_low for p in (
        "social lag", "poverty", "vulnerable", "vulnerability", "coneval", "rezago", "marginacion", "marginación", "pobreza"
    )):
        agebs = load_layer_geojson("agebs").get("features") or []
        if muni_code:
            scoped = [f for f in agebs if str((f.get("properties") or {}).get("municipality_code") or "") == muni_code]
            if scoped:
                agebs = scoped
        ranked = sorted(agebs, key=lambda f: -float((f.get("properties") or {}).get("irs_score_2025_eic_calibrated") or -9.0))[:30]
        tagged = []
        top_items = []
        for f in ranked:
            p = f.get("properties") or {}
            irs = float(p.get("irs_score_2025_eic_calibrated") or 0.0)
            deg = str(p.get("irs_degree_2025_eic_calibrated") or "")
            tagged.append(
                _tag_feat(
                    f,
                    fill=[213, 94, 0, 175],
                    line=[255, 255, 255, 230],
                    title=f"AGEB {p.get('cvegeo_ageb')} · {p.get('municipality_name')}",
                    detail=f"IRS: {irs:.2f} ({deg}) · Pop 2025: {int(p.get('pobtot_2025_eic_calibrated') or 0):,}",
                )
            )
            top_items.append({"ageb": p.get("cvegeo_ageb"), "municipality": p.get("municipality_name"), "irs": round(irs, 3), "degree": deg})
        cam = muni_cam or _compute_camera_from_features(tagged, DEFAULT_STATE_CAM)
        return {
            "intent": "social_lag",
            "title": "Highest CONEVAL Social Lag (IRS)" if is_en else "Mayor Rezago Social CONEVAL (IRS)",
            "subtitle": f"Top {len(tagged)} vulnerable AGEBs highlighted",
            "matched_count": len(tagged),
            "layers_to_enable": ["agebs", "services"],
            "active_challenge": "housing_land",
            "active_metric": "irs_score_2025_eic_calibrated",
            "fly_to": cam,
            "legend": [{"label": "Priority Social Vulnerability AGEBs" if is_en else "AGEBs Prioritarios Rezago Social", "color": "#D55E00"}],
            "highlight_geojson": _fit_geojson_size(tagged),
            "analysis_context": {"top_social_lag_agebs": top_items[:8], "scope": muni_label or "BCS State"},
        }

    # 6. Rooftop Solar Potential & SIBCS Energy
    if any(p in q_low for p in ("solar", "photovoltaic", "rooftop pv", "renewable", "power grid", "substation", "energía", "energia", "eléctric", "electric", "subestación")):
        agebs = load_layer_geojson("agebs").get("features") or []
        if muni_code:
            scoped = [f for f in agebs if str((f.get("properties") or {}).get("municipality_code") or "") == muni_code]
            if scoped:
                agebs = scoped
        ranked = sorted(agebs, key=lambda f: -float((f.get("properties") or {}).get("solar_mw") or 0.0))[:30]
        tagged = []
        top_items = []
        total_mw = 0.0
        for f in ranked:
            p = f.get("properties") or {}
            mw = float(p.get("solar_mw") or 0.0)
            total_mw += mw
            tagged.append(
                _tag_feat(
                    f,
                    fill=[245, 158, 11, 175],
                    line=[254, 240, 138, 240],
                    title=f"AGEB {p.get('cvegeo_ageb')} · {p.get('municipality_name')}",
                    detail=f"Rooftop Solar: {mw:.2f} MW · 3D Bldgs: {int(p.get('buildings_3d_count') or 0):,}",
                )
            )
            top_items.append({"ageb": p.get("cvegeo_ageb"), "municipality": p.get("municipality_name"), "solar_mw": round(mw, 2)})
        cam = muni_cam or _compute_camera_from_features(tagged, DEFAULT_STATE_CAM)
        return {
            "intent": "rooftop_solar",
            "title": "Top Rooftop Solar PV Corridors" if is_en else "Zonas de Mayor Potencial Solar en Techos",
            "subtitle": f"Top {len(tagged)} AGEBs · {total_mw:.1f} MW peak potential",
            "matched_count": len(tagged),
            "layers_to_enable": ["agebs", "powerGrid", "plannedProjects", "buildings3d"],
            "active_challenge": "water_energy_climate",
            "active_metric": "solar_mw",
            "fly_to": cam,
            "legend": [
                {"label": "High Rooftop Solar AGEBs (MW)" if is_en else "AGEBs Alto Potencial Solar", "color": "#F59E0B"},
                {"label": "SIBCS Transmission & Substations" if is_en else "Red Eléctrica SIBCS", "color": "#FACC15"},
            ],
            "highlight_geojson": _fit_geojson_size(tagged),
            "analysis_context": {"top_solar_agebs": top_items[:8], "combined_top30_mw": round(total_mw, 1)},
        }

    # 6b. Direct Essential Facility Point Layer (Hospitals, Schools, Primary Clinics)
    is_comparative_or_15m = any(
        w in q_low
        for w in (
            "15-min", "15 min", "walkable", "caminable", "compara", "compare",
            "peor", "worst", "deficit", "underserved", "carencia", "rezago", "desierto",
        )
    )
    want_hospitals = ("hospital" in q_low or "hospitales" in q_low) and not is_comparative_or_15m
    want_schools = any(k in q_low for k in ("school", "schools", "escuela", "escuelas", "universidad", "primaria", "secundaria")) and not is_comparative_or_15m
    want_clinics = any(k in q_low for k in ("clinic", "clinics", "clinica", "clinicas", "centro de salud")) and not is_comparative_or_15m
    if want_hospitals or want_schools or want_clinics:
        svc_feats = load_layer_geojson("services").get("features") or []
        req_codes = allowed_muni_codes or ((muni_code,) if muni_code else ())
        if req_codes:
            svc_feats = [f for f in svc_feats if str((f.get("properties") or {}).get("municipality_code") or "") in req_codes]
        if want_hospitals:
            matched = [f for f in svc_feats if (f.get("properties") or {}).get("sector") == "HEALTH_HOSPITAL"]
            matched.sort(key=lambda f: -float((f.get("properties") or {}).get("hospital_beds") or 0.0))
            fill, line = [239, 68, 68, 240], [255, 255, 255, 255]
            intent_id = "hospitals_layer"
            title_txt = (
                f"Hospitals in {muni_label or 'Baja California Sur'}"
                if is_en
                else f"Hospitales en {muni_label or 'Baja California Sur'}"
            )
            legend_lbl = "Official Hospitals (DENUE/SSA)" if is_en else "Hospitales Oficiales (DENUE/SSA)"
            legend_hex = "#EF4444"
            ftype = "hospitals"
        elif want_schools:
            matched = [f for f in svc_feats if (f.get("properties") or {}).get("sector") == "EDUCATION_SCHOOL"]
            matched.sort(key=lambda f: -float((f.get("properties") or {}).get("school_pupils") or 0.0))
            matched = matched[:150]
            fill, line = [37, 99, 235, 235], [255, 255, 255, 255]
            intent_id = "schools_layer"
            title_txt = (
                f"Schools in {muni_label or 'Baja California Sur'}"
                if is_en
                else f"Escuelas en {muni_label or 'Baja California Sur'}"
            )
            legend_lbl = "Schools (SEP / DENUE)" if is_en else "Escuelas (SEP / DENUE)"
            legend_hex = "#2563EB"
            ftype = "schools"
        else:
            matched = [
                f
                for f in svc_feats
                if (f.get("properties") or {}).get("sector") in {"HEALTH_HOSPITAL", "HEALTH_CLINIC_OUTPATIENT"}
                and (f.get("properties") or {}).get("is_primary_clinic")
            ]
            matched.sort(key=lambda f: -float((f.get("properties") or {}).get("consultorios") or 0.0))
            matched = matched[:150]
            fill, line = [225, 29, 72, 235], [255, 255, 255, 255]
            intent_id = "clinics_layer"
            title_txt = (
                f"Primary Health Clinics in {muni_label or 'Baja California Sur'}"
                if is_en
                else f"Clínicas de Primer Nivel en {muni_label or 'Baja California Sur'}"
            )
            legend_lbl = "Primary Health Units (DENUE/SSA)" if is_en else "Unidades Médicas Primarias (DENUE/SSA)"
            legend_hex = "#E11D48"
            ftype = "clinics"

        tagged: list[dict[str, Any]] = []
        by_muni: dict[str, int] = {}
        top_facilities: list[dict[str, Any]] = []
        for f in matched:
            p = f.get("properties") or {}
            mc = str(p.get("municipality_code") or "")
            mname = _MUNI_NAMES_BY_CODE.get(mc, mc or "BCS")
            by_muni[mname] = by_muni.get(mname, 0) + 1
            beds = int(p.get("hospital_beds") or 0)
            pupils = int(p.get("school_pupils") or 0)
            cons = int(p.get("consultorios") or 0)
            cap_str = (
                f"{beds} camas" if beds > 0 else (f"{pupils} alumnos" if pupils > 0 else (f"{cons} consultorios" if cons > 0 else p.get("scian_name", "")))
            )
            detail_str = " · ".join(x for x in (p.get("localidad_name"), mname, cap_str) if x)
            tf = _tag_feat(
                f,
                fill=fill,
                line=line,
                title=str(p.get("facility_name") or ftype.title()),
                detail=detail_str,
            )
            tf["properties"]["municipality_name"] = mname
            tagged.append(tf)
            if len(top_facilities) < 15:
                top_facilities.append(
                    {
                        "name": p.get("facility_name"),
                        "municipality": mname,
                        "municipality_code": mc,
                        "locality": p.get("localidad_name"),
                        "hospital_beds": beds,
                        "consultorios": cons,
                        "school_pupils": pupils,
                        "scian_name": p.get("scian_name"),
                    }
                )
        target_scope = req_codes[0] if len(req_codes) == 1 else "03"
        cam = DEFAULT_STATE_CAM if target_scope == "03" else (muni_cam or _compute_camera_from_features(tagged, DEFAULT_STATE_CAM))
        return {
            "intent": intent_id,
            "requested_municipality_codes": list(req_codes),
            "target_scope_id": target_scope,
            "title": title_txt,
            "subtitle": (
                f"{len(tagged)} official facilities · {muni_label or 'All 5 BCS municipalities'}"
                if is_en
                else f"{len(tagged)} equipamientos oficiales · {muni_label or '5 municipios de BCS'}"
            ),
            "matched_count": len(tagged),
            "layers_to_enable": ["services"],
            "active_challenge": "urban_form_15m",
            "fly_to": cam,
            "legend": [{"label": legend_lbl, "color": legend_hex}],
            "highlight_geojson": _fit_geojson_size(tagged),
            "analysis_context": {
                "facility_type": ftype,
                "total_count": len(tagged),
                "by_municipality": by_muni,
                "top_facilities": top_facilities,
            },
        }

    # 7. 15-Minute City & Essential Services (X-31 + AI04 immutable muni set + REG10 clinic-specific metrics)
    if any(p in q_low for p in (
        "15-min", "15 min", "walkable", "school", "clinic", "hospital", "service", "servicio",
        "caminable", "escuela", "salud", "equipamiento", "desierto", "cuidado", "clinica"
    )):
        agebs = load_layer_geojson("agebs").get("features") or []
        req_codes = allowed_muni_codes or ((muni_code,) if muni_code else ())
        if req_codes:
            agebs = [f for f in agebs if str((f.get("properties") or {}).get("municipality_code") or "") in req_codes]
        want_deficit = any(
            w in q_low
            for w in (
                "low", "lack", "deficit", "underserved", "worst", "poor", "poorest",
                "bajo", "carencia", "menor", "peor", "peores", "rezago", "desierto",
                "lejos", "deficiente", "faltante", "sin acceso",
            )
        )
        pool = (
            [f for f in agebs if int((f.get("properties") or {}).get("pobtot_2025_eic_calibrated") or 0) >= 100]
            if want_deficit
            else agebs
        ) or agebs

        # If comparing multiple municipalities, take balanced top entries inside each requested municipality
        if len(req_codes) >= 2:
            per_limit = max(1, 30 // len(req_codes))
            ranked = []
            for mc in req_codes:
                sub = [f for f in pool if str((f.get("properties") or {}).get("municipality_code") or "") == mc]
                sub_sorted = sorted(
                    sub,
                    key=lambda f: (
                        -float((f.get("properties") or {}).get("nearest_health_m") or 0.0)
                        if want_deficit
                        else float((f.get("properties") or {}).get("city15_score") or 0.0) * -1.0
                    ),
                )[:per_limit]
                ranked.extend(sub_sorted)
        else:
            ranked = sorted(
                pool,
                key=lambda f: float((f.get("properties") or {}).get("city15_score") or 0.0) * (1 if want_deficit else -1),
            )[:30]

        clinic_cmp = compute_clinic_access_comparison(req_codes or ("03003", "03008"))
        tagged = []
        top_items = []
        for f in ranked:
            p = f.get("properties") or {}
            c15 = float(p.get("city15_score") or 0.0)
            fill = [239, 68, 68, 175] if want_deficit else [14, 165, 233, 170]
            nh = p.get("nearest_health_m")
            nh_txt = f" · Salud {int(nh):,} m" if nh is not None else ""
            tagged.append(
                _tag_feat(
                    f,
                    fill=fill,
                    line=[255, 255, 255, 230],
                    title=f"AGEB {p.get('cvegeo_ageb')} · {p.get('municipality_name')}",
                    detail=f"15-Min Score: {c15:.1f}/100{nh_txt} · CSI: {p.get('city_science_index')}",
                )
            )
            top_items.append(
                {
                    "ageb": p.get("cvegeo_ageb"),
                    "municipality_code": p.get("municipality_code"),
                    "municipality": p.get("municipality_name"),
                    "city15_score": round(c15, 1),
                    "nearest_health_m": nh,
                    "population_2025": int(p.get("pobtot_2025_eic_calibrated") or 0),
                }
            )
        cam = muni_cam or _compute_camera_from_features(tagged, DEFAULT_STATE_CAM)
        scope_title_suffix = f" ({muni_label})" if muni_label else ""
        return {
            "intent": "walkable_15m_deficit" if want_deficit else "walkable_15m",
            "requested_municipality_codes": list(req_codes),
            "scope_header": muni_label or "Estado BCS",
            "title": (
                ("Worst 15-Min & Clinic Access" if want_deficit else "Top 15-Minute Walkable Zones") + scope_title_suffix
                if is_en
                else ("Peor Acceso a Clínicas y Servicios" if want_deficit else "Mejores Zonas Ciudad 15-Min") + scope_title_suffix
            ),
            "subtitle": (
                f"{len(tagged)} AGEBs en {muni_label or 'BCS'} + Clínicas verificadas y Transporte"
                if not is_en
                else f"{len(tagged)} AGEBs in {muni_label or 'BCS'} + Verified Clinics & Transit"
            ),
            "matched_count": len(tagged),
            "layers_to_enable": ["agebs", "services", "transit"],
            "active_challenge": "urban_form_15m",
            "active_metric": "city15_score",
            "fly_to": cam,
            "legend": [
                {
                    "label": (
                        ("Worst Access / Underserved" if is_en else "Peor Acceso a Clínicas")
                        if want_deficit
                        else ("High 15-Min Accessibility" if is_en else "Alta Accesibilidad 15-Min")
                    ),
                    "color": "#EF4444" if want_deficit else "#0EA5E9",
                }
            ],
            "highlight_geojson": _fit_geojson_size(tagged),
            "analysis_context": {
                "mode": "underserved" if want_deficit else "highest",
                "requested_municipality_codes": list(req_codes),
                "clinic_access_comparison": clinic_cmp,
                "agebs": top_items[:10],
            },
        }

    # 8. Infill Housing / Zoning / Density
    if any(p in q_low for p in ("infill", "housing", "zoning", "density", "vivienda", "zonificación", "zonificacion", "densidad", "cus", "cos", "crecimiento")):
        agebs = load_layer_geojson("agebs").get("features") or []
        if muni_code:
            scoped = [f for f in agebs if str((f.get("properties") or {}).get("municipality_code") or "") == muni_code]
            if scoped:
                agebs = scoped
        ranked = sorted(agebs, key=lambda f: -float((f.get("properties") or {}).get("infill_homes_potential") or 0.0))[:30]
        tagged = []
        top_items = []
        total_infill = 0
        for f in ranked:
            p = f.get("properties") or {}
            inf = int(p.get("infill_homes_potential") or 0)
            total_infill += inf
            tagged.append(
                _tag_feat(
                    f,
                    fill=[16, 185, 129, 170],
                    line=[255, 255, 255, 235],
                    title=f"AGEB {p.get('cvegeo_ageb')} · {p.get('municipality_name')}",
                    detail=f"Infill Potential: +{inf:,} homes · 15m Score: {p.get('city15_score')}",
                )
            )
            top_items.append({"ageb": p.get("cvegeo_ageb"), "municipality": p.get("municipality_name"), "infill_homes": inf})
        cam = muni_cam or _compute_camera_from_features(tagged, DEFAULT_STATE_CAM)
        return {
            "intent": "infill_housing",
            "title": "Priority 2050 Infill Housing Capacity" if is_en else "Capacidad Prioritaria de Vivienda Infill 2050",
            "subtitle": f"Top {len(tagged)} AGEBs (+{total_infill:,} homes)" + (f" · {muni_label}" if muni_label else ""),
            "matched_count": len(tagged),
            "layers_to_enable": ["agebs", "buildings3d", "zoning"],
            "active_challenge": "housing_land",
            "active_metric": "infill_homes_potential",
            "fly_to": cam,
            "legend": [
                {"label": "Top Infill Potential AGEBs" if is_en else "AGEBs Alto Potencial Infill", "color": "#10B981"},
                {"label": "PMDU Zoning Envelopes (CUS/COS)" if is_en else "Zonificación PMDU", "color": "#FF9F0A"},
            ],
            "highlight_geojson": _fit_geojson_size(tagged),
            "analysis_context": {"top_infill_agebs": top_items[:8], "combined_top30_infill_homes": total_infill},
        }

    # 9. Land Tenure / Ejidos / Reserves
    if any(p in q_low for p in ("ejido", "tenure", "land reserve", "agrarian", "ran ", "tenencia", "reserva territorial", "reservas territoriales")):
        lt_feats = load_layer_geojson("land_tenure").get("features") or []
        tagged = [
            _tag_feat(
                f,
                fill=[52, 199, 89, 155] if (f.get("properties") or {}).get("tenure_type") == "territorial_reserve" else [217, 119, 6, 125],
                line=[255, 255, 255, 210],
                title=str((f.get("properties") or {}).get("name") or "Land Tenure"),
                detail=f"{(f.get('properties') or {}).get('municipality') or 'BCS'} · {(f.get('properties') or {}).get('legal_regime') or ''}",
            )
            for f in lt_feats
        ]
        return {
            "intent": "land_tenure",
            "title": "Ejidos (RAN) & Territorial Reserves" if is_en else "Ejidos (RAN) y Reservas Territoriales",
            "subtitle": f"{len(tagged)} agrarian & reserve polygons",
            "matched_count": len(tagged),
            "layers_to_enable": ["landTenure"],
            "fly_to": muni_cam or DEFAULT_STATE_CAM,
            "legend": [
                {"label": "Urban Territorial Reserves" if is_en else "Reservas Territoriales", "color": "#34C759"},
                {"label": "Agrarian Ejidos (RAN)" if is_en else "Núcleos Agrarios (Ejidos)", "color": "#D97706"},
            ],
            "highlight_geojson": _fit_geojson_size(tagged),
            "analysis_context": {"land_tenure_count": len(tagged)},
        }

    # 10. Coastal Ecosystems (Mangroves, Ramsar, Coral Reefs, Oases)
    if any(p in q_low for p in ("mangrove", "ramsar", "reef", "coral", "wetland", "oasis", "manglar", "arrecife", "humedal")):
        eco_feats = (load_layer_geojson("coastal_ecosystems").get("features") or [])[:250]
        tagged = [
            _tag_feat(
                f,
                fill=[0, 199, 190, 165],
                line=[13, 148, 136, 220],
                title=str((f.get("properties") or {}).get("name") or "Coastal Ecosystem"),
                detail=f"{str((f.get('properties') or {}).get('eco_type') or '').upper()}",
            )
            for f in eco_feats
        ]
        return {
            "intent": "coastal_ecosystems",
            "title": "Mangroves, Ramsar & Coastal Ecosystems" if is_en else "Manglares, Ramsar y Arrecifes",
            "subtitle": f"{len(tagged)} blue-carbon & marine ecosystems",
            "matched_count": len(tagged),
            "layers_to_enable": ["coastalEcosystems", "anps"],
            "fly_to": muni_cam or DEFAULT_STATE_CAM,
            "legend": [{"label": "Mangroves / Ramsar / Reefs" if is_en else "Manglares / Ramsar / Arrecifes", "color": "#00C7BE"}],
            "highlight_geojson": _fit_geojson_size(tagged),
            "analysis_context": {"coastal_ecosystems_highlighted": len(tagged)},
        }

    # 11. Parks & Beach Access
    if any(p in q_low for p in ("park", "beach", "public space", "plaza", "parque", "playa", "espacio público", "espacio publico")):
        pk_feats = load_layer_geojson("parks_public_space").get("features") or []
        if muni_code and muni_code in MUN_BBOXES:
            scoped = [f for f in pk_feats if _in_bbox(f, MUN_BBOXES[muni_code])]
            if scoped:
                pk_feats = scoped
        pk_feats = pk_feats[:260]
        tagged = [
            _tag_feat(
                f,
                fill=[6, 182, 212, 215] if (f.get("properties") or {}).get("space_type") == "beach_access" else [34, 197, 94, 175],
                line=[255, 255, 255, 220],
                title=str((f.get("properties") or {}).get("name") or "Park / Beach Access"),
                detail=f"{(f.get('properties') or {}).get('space_type') or ''} · {(f.get('properties') or {}).get('municipality') or 'BCS'}",
            )
            for f in pk_feats
        ]
        return {
            "intent": "parks_beaches",
            "title": "Public Parks & Beach Access" if is_en else "Parques y Acceso Público a Playas",
            "subtitle": f"{len(tagged)} civic green & coastal access features",
            "matched_count": len(tagged),
            "layers_to_enable": ["parksPublicSpace"],
            "fly_to": muni_cam or DEFAULT_STATE_CAM,
            "legend": [
                {"label": "Urban Parks & Plazas" if is_en else "Parques y Plazas", "color": "#22C55E"},
                {"label": "Public Beach Access" if is_en else "Accesos a Playas", "color": "#06B6D4"},
            ],
            "highlight_geojson": _fit_geojson_size(tagged),
            "analysis_context": {"parks_and_beaches_highlighted": len(tagged)},
        }

    # 12. Cultural Heritage & Jesuit Missions
    if any(p in q_low for p in ("mission", "unesco", "heritage", "archaeological", "mision", "misión", "patrimonio", "arqueolog")):
        ch_feats = load_layer_geojson("cultural_heritage").get("features") or []
        tagged = [
            _tag_feat(
                f,
                fill=[217, 119, 6, 220],
                line=[255, 255, 255, 235],
                title=str((f.get("properties") or {}).get("name") or "Cultural Heritage"),
                detail=f"{str((f.get('properties') or {}).get('heritage_type') or '').upper()}",
            )
            for f in ch_feats
        ]
        return {
            "intent": "cultural_heritage",
            "title": "Missions, UNESCO & Heritage Sites" if is_en else "Misiones, UNESCO y Patrimonio Cultural",
            "subtitle": f"{len(tagged)} patrimony sites across BCS",
            "matched_count": len(tagged),
            "layers_to_enable": ["culturalHeritage"],
            "fly_to": muni_cam or DEFAULT_STATE_CAM,
            "legend": [{"label": "Missions / UNESCO / Archaeology" if is_en else "Misiones / UNESCO / Arqueología", "color": "#D97706"}],
            "highlight_geojson": _fit_geojson_size(tagged),
            "analysis_context": {"heritage_sites_count": len(tagged)},
        }

    # 13. 3D Terrain & Elevation Contours
    if any(p in q_low for p in ("terrain", "elevation", "contour", "mountain", "topography", "slope", "sierra", "relieve", "curvas de nivel", "topografía", "topografia", "elevación", "elevacion")):
        return {
            "intent": "terrain_topography",
            "title": "3D Terrain Relief & Contours" if is_en else "Modelo de Terreno 3D y Curvas de Nivel",
            "subtitle": "Copernicus DEM + 5,724 contour lines (0–2,050 m ASL)",
            "matched_count": 5724,
            "layers_to_enable": ["topographyContours"],
            "terrain_3d_enabled": True,
            "terrain_exaggeration": 2.0,
            "basemap_mode": "terrain",
            "fly_to": muni_cam or {"lon": -109.96, "lat": 23.55, "zoom": 10.2, "pitch": 58.0, "bearing": -18.0},
            "legend": [
                {"label": "Coastal Datum (0–10 m)" if is_en else "Cota Costera (0–10 m)", "color": "#0284C7"},
                {"label": "Mid Slopes (50–250 m)" if is_en else "Laderas Medias (50–250 m)", "color": "#9A7B56"},
                {"label": "Sierra Peaks (600–2,050 m)" if is_en else "Cumbres Sierra (600–2,050 m)", "color": "#9A3412"},
            ],
            "analysis_context": {"elevation_range_m": "0 to 2,050 m ASL (Sierra de la Laguna)", "contours_count": 5724},
        }

    # 14. Pure City Focus Fly-To if a city was named without specific layer keyword
    if muni_cam and any(v in q_low for v in ("show", "fly", "go to", "zoom", "muestra", "ver", "enfoca", "ir a")):
        return {
            "intent": "city_focus",
            "title": f"{muni_label or 'BCS'} 3D Focus",
            "subtitle": "Real 3D Terrain & Buildings" if is_en else "Terreno 3D y Edificios",
            "matched_count": 1,
            "fly_to": muni_cam,
            "analysis_context": {"focused_city": muni_label},
        }

    return None
