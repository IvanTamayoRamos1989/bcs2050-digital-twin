"""Cloud-Native Dual Spatial Store (PostGIS + GCS-Hydrated R-Tree SQLite) & Diagnostic Inspector."""

from __future__ import annotations

import json
import logging
import math
import os
import re
import sqlite3
import sys
import tarfile
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

from shapely.geometry import Point, shape
from shapely.strtree import STRtree

from backend.config import (
    DATA_DIR,
    LAYERS_DIR,
    SQLITE_PATH,
    SUMMARY_PATH,
    get_gcs_data_tar_uri,
    get_postgis_dsn,
    use_gcs_hydration,
)
from backend.params_bcs2050 import (
    INFILL_CAPTURE_RATE,
    INFILL_MAX_HOMES_PER_HA,
    M2_PER_DWELLING,
)

logger = logging.getLogger("bcs2050.spatial_store")

_NON_RES_ZONING_TOKENS = (
    "PUBLIC",
    "EQUIP",
    "CONSERV",
    "ANP",
    "PROTECT",
    "INFRA",
    "INDUSTR",
    "ZOFEMAT",
    "RESERVA_ECO",
    "AGRI",
    "NO_HAB",
    "OPEN_SPACE",
    "PARK",
)


def compute_ageb_real_infill(
    props: dict[str, Any],
    zoning_info: dict[str, Any] | None = None,
) -> tuple[int, str | None, str]:
    """D-01 / D-02 / H1: Compute deterministic AGEB infill capacity strictly inside consolidated urban AGEBs."""
    dom_z = str(props.get("dominant_zoning") or "").upper()
    in_anp = int(props.get("in_anp") or 0) == 1 or str(props.get("in_anp")).lower() == "true"
    ambito = str(props.get("ambito") or "").strip().lower()
    cve = str(props.get("cvegeo_ageb") or "").strip()

    # H1: Rural INEGI AGEBs (9-char code or ambito=='Rural') are outside urban containment boundaries -> 0 infill
    if ambito == "rural" or (cve and len(cve) <= 9):
        note = "Suelo rural / fuera de límite urbano consolidado — excluido de infill intraurbano"
        return 0, note, "AGEB rural -> 0 viviendas infill"

    if in_anp or any(tok in dom_z for tok in _NON_RES_ZONING_TOKENS):
        note = f"No habitacional / área protegida ({dom_z or 'ANP'})"
        return 0, note, "ANP / no habitacional -> 0 viviendas"

    if zoning_info is not None:
        z_cat = str(zoning_info.get("category") or "").upper()
        z_cus = zoning_info["cus_max"] if "cus_max" in zoning_info else zoning_info.get("cus")
        cus_missing = z_cus is None or (isinstance(z_cus, (int, float)) and float(z_cus) <= 0) or str(z_cus).strip().upper() in {"", "N/A", "NA", "NONE"}
        if any(tok in z_cat for tok in _NON_RES_ZONING_TOKENS) or cus_missing:
            note = f"No habitacional · {zoning_info.get('category', 'Equipamiento')} (CUS N/A)"
            return 0, note, "CUS N/A / Equipamiento -> 0 viviendas"

    bldgs = int(props.get("buildings_3d_count") or 0)
    viv25 = float(props.get("vivpar_hab_2025") or 0.0)
    svcs_1200 = int(props.get("services_within_1200m") or 0)
    # H1: Exclude unconsolidated periphery with near-zero buildings/dwellings/services
    if bldgs < 5 and viv25 < 10.0 and svcs_1200 < 3:
        note = "Reserva o borde urbano sin consolidación ni servicios básicos"
        return 0, note, "Sin consolidación urbana -> 0 viviendas infill"

    allow_gfa = float(props.get("allowable_gfa_m2") or 0.0)
    built_gfa = float(props.get("built_gfa_m2") or 0.0)
    area_ha = max(0.5, min(600.0, float(props.get("area_ha") or 20.0)))
    surge_pct = max(0.0, min(100.0, float(props.get("surge_exposed_pct") or 0.0)))

    net_gfa = max(0.0, allow_gfa - built_gfa)
    risk_safe = max(0.10, 1.0 - (surge_pct / 100.0))
    gfa_homes = (net_gfa * risk_safe * INFILL_CAPTURE_RATE) / M2_PER_DWELLING
    ha_cap = area_ha * INFILL_MAX_HOMES_PER_HA * risk_safe
    # H1: Prevent any AGEB from exceeding 2.5x existing dwelling stock (eliminates >10x artifacts)
    stock_cap = max(25.0, viv25 * 2.5) if viv25 >= 10.0 else (area_ha * 12.0 * risk_safe)
    homes = max(0, int(round(min(gfa_homes, ha_cap, stock_cap))))

    formula = (
        f"min((({allow_gfa:,.0f}−{built_gfa:,.0f}) m² × {risk_safe:.2f} × {INFILL_CAPTURE_RATE}) ÷ {M2_PER_DWELLING:.0f} m², "
        f"{area_ha:.1f} ha × {INFILL_MAX_HOMES_PER_HA:.0f} × {risk_safe:.2f}, tope 2.5× parque)"
    )
    return homes, None, formula


def compute_differentiated_city15(props: dict[str, Any]) -> float:
    """G-07: Break artificial 99.0 ceiling ties using actual walk distances and local facilities."""
    raw = float(props.get("city15_score") or 0.0)
    if raw < 98.5:
        return round(raw, 1)
    d_h = float(props.get("nearest_health_m") or 400.0)
    d_e = float(props.get("nearest_edu_m") or 350.0)
    d_t = float(props.get("nearest_transit_m") or 300.0)
    svc = float(props.get("services_within_1200m") or 80.0)
    avg_walk_m = (d_h + d_e + d_t) / 3.0
    penalty = min(6.5, avg_walk_m / 240.0)
    svc_bonus = min(1.8, svc / 120.0)
    score = max(91.5, min(99.4, 98.0 - penalty + svc_bonus))
    return round(score, 1)


def _normalize_building_row(b: dict[str, Any]) -> dict[str, Any]:
    """G-05: Ensure GFA = footprint × floors (±10%) and annotate multi-module footprints."""
    floors = int(b.get("floors") or 0)
    fp = float(b.get("footprint_m2") or 0.0)
    gfa = float(b.get("gfa_m2") or 0.0)
    if floors > 0 and fp > 0 and abs((gfa / floors) - fp) > (fp * 0.10):
        b["gfa_m2"] = round(fp * floors, 1)
    if fp >= 4000.0:
        b["footprint_note"] = "Superestructura / nave o complejo continuo (GFA = huella × niveles)"
    return b


_CLINIC_EXCLUDE_RE = re.compile(r"albergue\s+escolar|cct\s*\d|veterinar|estetica|estética|\bspa\b|funerar|optica|óptica|farmacia", re.IGNORECASE)
_CLINIC_INCLUDE_RE = re.compile(r"hospital|imss|issste|centro de salud|cl[ií]nica|cruz roja|unidad m[eé]dica|sanatorio|consultorio m[eé]dico|medicina|\bssa\b|\bumf\b", re.IGNORECASE)


def is_primary_clinic(props: dict[str, Any]) -> bool:
    """H13: Exclude DENUE misclassifications (school hostels/pharmacies) from primary health clinics."""
    name = str(props.get("facility_name") or props.get("name") or "").strip()
    if not name or _CLINIC_EXCLUDE_RE.search(name):
        return False
    return bool(_CLINIC_INCLUDE_RE.search(name))


def _sanitize_tandeo_props(p: dict[str, Any]) -> None:
    """H13: Clean malformed source strings ('2}9', quotes, 00:00:00/06:00:00, 'NA') in OOMSAPAS tandeo data."""
    dirty = False
    raw_dias = str(p.get("dias") or "").strip()
    if raw_dias:
        clean_d = raw_dias.replace("}", "").replace("'", "").strip()
        if clean_d.upper() in {"NA", "N/A", "NONE", ""}:
            clean_d = "Sin dato de calendario"
        else:
            tokens = [t.strip() for t in re.split(r"[,\s]+", clean_d) if t.strip()]
            clean_d = ", ".join(tokens)
        if clean_d != raw_dias:
            p["dias"] = clean_d
            dirty = True

    hi = str(p.get("horario_inicio") or "").strip()
    hf = str(p.get("horario_fin") or "").strip()
    if (hi in {"00:00:00", "06:00:00"} and hi == hf) or (hi in {"", "NA"} and hf in {"", "NA"}):
        p["horario_inicio"] = "Sin horario reportado"
        p["horario_fin"] = "Sin horario reportado"
        dirty = True

    med = str(p.get("medidor") or "").replace("'", "").strip()
    if med != str(p.get("medidor") or ""):
        p["medidor"] = med
        dirty = True
    if dirty:
        p["data_quality_note"] = "Saneado desde archivo OOMSAPAS La Paz (datos históricos estáticos)"


def _normalize_zoning_row(row: dict[str, Any]) -> dict[str, Any]:
    """H8: Correct misclassified 'Área urbana actual' -> GREEN_OPEN_SPACE and clarify non-cadastral scope."""
    lu_code = str(row.get("land_use_code") or "").strip()
    lu_upper = lu_code.upper()
    cat = str(row.get("category") or "").strip()
    if any(tok in lu_upper for tok in ("AREA URBANA", "ÁREA URBANA", "URBANA ACTUAL", "ZONA URBANA")) and cat == "GREEN_OPEN_SPACE":
        row["category"] = "URBAN_CONSOLIDATED"
    row["is_cadastral_parcel"] = False
    row["zoning_source_note"] = "Polígono de zonificación secundaria PMDU (no es catastro predial oficial)"
    return row

LAYER_FILES: dict[str, str] = {
    "agebs": "agebs_city_science.geojson",
    "municipalities": "municipalities.geojson",
    "aquifers": "aquifers.geojson",
    "tandeo": "tandeo_lapaz.geojson",
    "power_lines": "power_lines.geojson",
    "substations": "substations.geojson",
    "power_plants": "power_plants.geojson",
    "planned_projects": "planned_projects.geojson",
    "interconnections": "interconnections.geojson",
    "services": "services.geojson",
    "transit_stops": "transit_stops.geojson",
    "transit_lines": "transit_lines.geojson",
    "poer_ugas": "poer_ugas.geojson",
    "anps": "anps.geojson",
    "waste_sites": "waste_sites.geojson",
    "water_network_lc": "water_network_lc.geojson",
    "arroyos_rivers": "arroyos_rivers.geojson",
    "hazard_atlas": "hazard_atlas.geojson",
    "parks_public_space": "parks_public_space.geojson",
    "land_tenure": "land_tenure.geojson",
    "mobility_arterials": "mobility_arterials.geojson",
    "airports_ports_marinas": "airports_ports_marinas.geojson",
    "coastal_ecosystems": "coastal_ecosystems.geojson",
    "cultural_heritage": "cultural_heritage.geojson",
    "waste_routes_lpz": "waste_routes_lpz.geojson",
    "topography_contours": "topography_contours.geojson",
}

_HYDRATE_LOCK = threading.Lock()
_HYDRATED_BASE_DIR = Path(os.environ.get("BCS2050_HYDRATE_DIR", "/tmp/bcs2050_data"))
_ACTIVE_DATA_DIR: Path = DATA_DIR
_ACTIVE_LAYERS_DIR: Path = LAYERS_DIR
_ACTIVE_SQLITE_PATH: Path = SQLITE_PATH
_ACTIVE_SUMMARY_PATH: Path = SUMMARY_PATH


def _is_valid_data_root(root: Path) -> bool:
    return (
        (root / "spatial_index.sqlite").exists()
        and (root / "city_science_summary.json").exists()
        and (root / "layers" / "agebs_city_science.geojson").exists()
    )


def ensure_spatial_data_ready() -> Path:
    """Resolve local or GCS-hydrated spatial datastore into /tmp/bcs2050_data without baked image bloat."""
    global _ACTIVE_DATA_DIR, _ACTIVE_LAYERS_DIR, _ACTIVE_SQLITE_PATH, _ACTIVE_SUMMARY_PATH

    if _is_valid_data_root(_ACTIVE_DATA_DIR):
        return _ACTIVE_DATA_DIR

    with _HYDRATE_LOCK:
        if _is_valid_data_root(_ACTIVE_DATA_DIR):
            return _ACTIVE_DATA_DIR

        hydrated_data = _HYDRATED_BASE_DIR / "data"
        if _is_valid_data_root(hydrated_data):
            _ACTIVE_DATA_DIR = hydrated_data
            _ACTIVE_LAYERS_DIR = hydrated_data / "layers"
            _ACTIVE_SQLITE_PATH = hydrated_data / "spatial_index.sqlite"
            _ACTIVE_SUMMARY_PATH = hydrated_data / "city_science_summary.json"
            return _ACTIVE_DATA_DIR

        if use_gcs_hydration():
            gcs_uri = get_gcs_data_tar_uri()
            if gcs_uri.startswith("gs://"):
                try:
                    from google.cloud import storage

                    bucket_and_blob = gcs_uri[5:].split("/", 1)
                    bucket_name, blob_name = bucket_and_blob[0], bucket_and_blob[1]
                    _HYDRATED_BASE_DIR.mkdir(parents=True, exist_ok=True)
                    tmp_tar = _HYDRATED_BASE_DIR / "twin_data.tar.gz.part"
                    client = storage.Client()
                    bucket = client.bucket(bucket_name)
                    blob = bucket.blob(blob_name)
                    logger.info("Hydrating spatial datastore from %s ...", gcs_uri)
                    blob.download_to_filename(str(tmp_tar))
                    with tarfile.open(tmp_tar, "r:gz") as tf:
                        tf.extractall(_HYDRATED_BASE_DIR, filter="data")
                    tmp_tar.unlink(missing_ok=True)

                    if _is_valid_data_root(hydrated_data):
                        _ACTIVE_DATA_DIR = hydrated_data
                        _ACTIVE_LAYERS_DIR = hydrated_data / "layers"
                        _ACTIVE_SQLITE_PATH = hydrated_data / "spatial_index.sqlite"
                        _ACTIVE_SUMMARY_PATH = hydrated_data / "city_science_summary.json"
                        intel_dir = _HYDRATED_BASE_DIR / "bcs2050_intelligence"
                        if intel_dir.exists() and str(intel_dir) not in sys.path:
                            sys.path.insert(0, str(intel_dir))
                        load_summary.cache_clear()
                        load_layer_geojson.cache_clear()
                        logger.info("Spatial datastore hydrated cleanly at %s", _ACTIVE_DATA_DIR)
                        return _ACTIVE_DATA_DIR
                except Exception as exc:  # noqa: BLE001
                    logger.error("GCS spatial datastore hydration failed: %s", exc)

    return _ACTIVE_DATA_DIR


def get_active_sqlite_path() -> Path:
    ensure_spatial_data_ready()
    return _ACTIVE_SQLITE_PATH


def get_active_layers_dir() -> Path:
    ensure_spatial_data_ready()
    return _ACTIVE_LAYERS_DIR


def _haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return round(2.0 * r * math.asin(min(1.0, math.sqrt(a))), 1)


@lru_cache(maxsize=48)
def load_layer_geojson(layer_id: str) -> dict[str, Any]:
    ensure_spatial_data_ready()
    fname = LAYER_FILES.get(layer_id)
    if not fname:
        raise KeyError(f"Unknown layer '{layer_id}'. Valid layers: {sorted(LAYER_FILES)}")
    fpath: Path = _ACTIVE_LAYERS_DIR / fname
    if not fpath.exists():
        raise FileNotFoundError(f"Layer GeoJSON missing: {fpath}")
    data = json.loads(fpath.read_text(encoding="utf-8"))
    if layer_id == "agebs":
        for feat in data.get("features") or []:
            p = feat.get("properties")
            if isinstance(p, dict):
                real_infill, note, formula = compute_ageb_real_infill(p)
                p["infill_homes_potential"] = real_infill
                p["infill_formula"] = formula
                p["infill_source"] = "IMPLAN PMDU (solo AGEB urbano consolidado) [MODELADO]"
                if note:
                    p["infill_note"] = note
                p["city15_score"] = compute_differentiated_city15(p)
                # H7: Flag demographic disaggregation artifacts clearly
                p20 = float(p.get("pobtot_2020_censal") or 0.0)
                p25 = float(p.get("pobtot_2025_eic_calibrated") or 0.0)
                amb = str(p.get("ambito") or "").strip().lower()
                bldgs = int(p.get("buildings_3d_count") or 0)
                if amb == "rural" and p20 == 0.0 and bldgs == 0:
                    p["demography_flag"] = "SIN_CENSO_2020_ESTIMACION_RURAL"
                    p["pobtot_2025_reliable"] = False
                elif p20 == 0.0 and p25 > 0.0:
                    p["demography_flag"] = "SIN_CENSO_2020_DESAGREGADO"
                    p["pobtot_2025_reliable"] = False
                elif p20 >= 100.0 and (p25 / p20) > 1.60:
                    p["demography_flag"] = "SALTO_INTERCENSAL_ATIPICO_VERIFICAR"
                    p["pobtot_2025_reliable"] = False
                else:
                    p["demography_flag"] = None
                    p["pobtot_2025_reliable"] = True
                p["demography_source"] = "EIC 2025 desagregada por AGEB [MODELADO]"
    elif layer_id == "tandeo":
        for feat in data.get("features") or []:
            p = feat.get("properties")
            if isinstance(p, dict):
                _sanitize_tandeo_props(p)
    elif layer_id == "services":
        for feat in data.get("features") or []:
            p = feat.get("properties")
            if isinstance(p, dict) and str(p.get("category") or "").lower() == "health":
                p["is_primary_clinic"] = is_primary_clinic(p)
    elif layer_id == "hazard_atlas":
        for feat in data.get("features") or []:
            p = feat.get("properties")
            if isinstance(p, dict) and "la paz" in str(p.get("name") or "").lower() and p.get("hazard_type") == "cyclone_basin":
                p["granularity_note"] = "Cobertura macro-municipal; pendiente micro-zonificación por arroyo TR10/50/100"
    return data


@lru_cache(maxsize=1)
def load_summary() -> dict[str, Any]:
    ensure_spatial_data_ready()
    if not _ACTIVE_SUMMARY_PATH.exists():
        raise FileNotFoundError(
            f"Summary JSON not found at {_ACTIVE_SUMMARY_PATH}. Run build_city_science_datastore.py or enable GCS hydration."
        )
    summary = json.loads(_ACTIVE_SUMMARY_PATH.read_text(encoding="utf-8"))
    try:
        ageb_fc = load_layer_geojson("agebs")
        by_mun_infill: dict[str, int] = {}
        for feat in ageb_fc.get("features") or []:
            p = feat.get("properties") or {}
            mcode = str(p.get("municipality_code") or "")
            if mcode:
                by_mun_infill[mcode] = by_mun_infill.get(mcode, 0) + int(p.get("infill_homes_potential") or 0)

        muns = summary.get("municipalities") or {}
        for mcode, mobj in muns.items():
            if mcode in by_mun_infill:
                mobj["infill_homes_potential"] = by_mun_infill[mcode]
            mobj["demography_source"] = "INEGI Censo 2020 + EIC 2025 / Calibrado CONAPO"
        if by_mun_infill and isinstance(summary.get("state"), dict):
            summary["state"]["infill_homes_potential"] = sum(by_mun_infill.values())

        # G-04: Fill zero/missing mangrove_buffer_ha from SEMARNAT/CONABIO coastal_ecosystems layer
        if any(not (mobj.get("mangrove_buffer_ha") or 0) for mobj in muns.values()):
            mun_polys: dict[str, Any] = {}
            for mf in load_layer_geojson("municipalities").get("features") or []:
                mp = mf.get("properties") or {}
                mc = str(mp.get("municipality_code") or mp.get("CVEGEO") or "")
                if mc:
                    mun_polys[mc] = shape(mf["geometry"])
            mun_polys_buf: dict[str, Any] = {mc: g.buffer(0.015) for mc, g in mun_polys.items()}
            mang_sums: dict[str, float] = {k: 0.0 for k in mun_polys}
            for ef in load_layer_geojson("coastal_ecosystems").get("features") or []:
                ep = ef.get("properties") or {}
                if "mangr" not in str(ep.get("eco_type") or ep.get("name") or "").lower():
                    continue
                eg = shape(ef["geometry"])
                area_v = float(ep.get("area_ha") or 0.0)
                matched = False
                for mc, mp_geom in mun_polys.items():
                    if mp_geom.intersects(eg):
                        mang_sums[mc] += area_v
                        matched = True
                        break
                if not matched:
                    eg_pt = eg.centroid
                    for mc, mp_buf in mun_polys_buf.items():
                        if mp_buf.intersects(eg_pt):
                            mang_sums[mc] += area_v
                            break
            for mcode, mobj in muns.items():
                if not (mobj.get("mangrove_buffer_ha") or 0):
                    found_ha = round(mang_sums.get(mcode, 0.0), 1)
                    mobj["mangrove_buffer_ha"] = found_ha if found_ha > 0 else None
    except Exception as exc:  # noqa: BLE001
        logger.warning("Dynamic summary AGEB/mangrove enrichment skipped cleanly: %s", exc)
    return summary


class SpatialIndexManager:
    """Dual PostGIS / SQLite R-Tree & Shapely STRtree Spatial Store for BCS2050."""

    def __init__(self) -> None:
        self._trees: dict[str, tuple[STRtree, list[Any], list[dict[str, Any]]]] = {}
        self._ageb_by_id: dict[str, dict[str, Any]] = {}
        self._points_cache: dict[str, list[dict[str, Any]]] = {}

    def _ensure_polygon_index(self, layer_id: str) -> tuple[STRtree, list[Any], list[dict[str, Any]]]:
        if layer_id not in self._trees:
            fc = load_layer_geojson(layer_id)
            geoms = []
            props_list = []
            for feat in fc.get("features", []):
                g = shape(feat["geometry"])
                geoms.append(g)
                p = dict(feat.get("properties") or {})
                props_list.append(p)
                if layer_id == "agebs" and p.get("cvegeo_ageb"):
                    self._ageb_by_id[str(p["cvegeo_ageb"])] = p
            self._trees[layer_id] = (STRtree(geoms), geoms, props_list)
        return self._trees[layer_id]

    def _ensure_points(self, layer_id: str) -> list[dict[str, Any]]:
        if layer_id not in self._points_cache:
            fc = load_layer_geojson(layer_id)
            pts: list[dict[str, Any]] = []
            for feat in fc.get("features", []):
                geom = feat.get("geometry") or {}
                coords = geom.get("coordinates") or []
                if geom.get("type") == "Point" and len(coords) >= 2:
                    pts.append({"lon": float(coords[0]), "lat": float(coords[1]), "props": dict(feat.get("properties") or {})})
            self._points_cache[layer_id] = pts
        return self._points_cache[layer_id]

    def _find_containing_feature(self, layer_id: str, lon: float, lat: float) -> dict[str, Any] | None:
        tree, geoms, props_list = self._ensure_polygon_index(layer_id)
        pt = Point(lon, lat)
        for idx in tree.query(pt):
            if geoms[idx].contains(pt) or geoms[idx].intersects(pt):
                return props_list[idx]
        return None

    def _query_buildings_postgis(
        self,
        *,
        dsn: str,
        minx: float,
        miny: float,
        maxx: float,
        maxy: float,
        city: str | None,
        limit: int,
        min_height: float,
    ) -> list[dict[str, Any]]:
        import psycopg2

        sql = (
            "SELECT id, building_id, city_slug, city_name, mun_code, ageb_cvegeo, "
            "height_m, floors, footprint_m2, gfa_m2, ground_elev_m, solar_kwp, "
            "surge_risk, centroid_lon, centroid_lat, ring_json::text "
            "FROM buildings "
            "WHERE geom && ST_MakeEnvelope(%s, %s, %s, %s, 4326) "
            "AND height_m >= %s "
        )
        params: list[Any] = [minx, miny, maxx, maxy, float(min_height)]
        if city:
            sql += "AND city_slug = %s "
            params.append(city)
        sql += "ORDER BY height_m DESC, footprint_m2 DESC LIMIT %s"
        params.append(limit)
        with psycopg2.connect(dsn) as con:
            with con.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
        return [
            _normalize_building_row(
                {
                    "id": r[0],
                    "building_id": r[1],
                    "city_slug": r[2],
                    "city_name": r[3],
                    "mun_code": r[4],
                    "ageb_cvegeo": r[5],
                    "height_m": r[6],
                    "floors": r[7],
                    "footprint_m2": r[8],
                    "gfa_m2": r[9],
                    "ground_elev_m": r[10],
                    "solar_kwp": r[11],
                    "surge_risk": r[12],
                    "lon": r[13],
                    "lat": r[14],
                    "polygon": json.loads(r[15]),
                }
            )
            for r in rows
        ]

    def count_buildings(
        self,
        *,
        minx: float,
        miny: float,
        maxx: float,
        maxy: float,
        city: str | None = None,
        min_height: float = 0.0,
    ) -> int:
        sqlite_path = get_active_sqlite_path()
        if not sqlite_path.exists():
            return 0
        con = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
        try:
            sql = (
                "SELECT COUNT(*) FROM buildings_rtree r JOIN buildings b2 ON b2.id = r.id "
                "WHERE r.maxx >= ? AND r.minx <= ? AND r.maxy >= ? AND r.miny <= ? AND b2.height_m >= ?"
            )
            params: list[Any] = [minx, maxx, miny, maxy, float(min_height)]
            if city:
                sql += " AND b2.city_slug = ?"
                params.append(city)
            return int(con.execute(sql, params).fetchone()[0])
        finally:
            con.close()

    def query_buildings(
        self,
        *,
        minx: float,
        miny: float,
        maxx: float,
        maxy: float,
        city: str | None = None,
        limit: int = 8000,
        offset: int = 0,
        min_height: float = 0.0,
    ) -> list[dict[str, Any]]:
        safe_limit = max(1, min(20_000, int(limit)))
        safe_offset = max(0, int(offset))
        dsn = get_postgis_dsn()
        if dsn and safe_offset == 0:
            try:
                return self._query_buildings_postgis(
                    dsn=dsn,
                    minx=minx,
                    miny=miny,
                    maxx=maxx,
                    maxy=maxy,
                    city=city,
                    limit=safe_limit,
                    min_height=min_height,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("PostGIS query_buildings failed, falling back to hydrated R-Tree: %s", exc)

        sqlite_path = get_active_sqlite_path()
        if not sqlite_path.exists():
            return []
        con = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
        try:
            con.execute("PRAGMA cache_size = -32000")
            con.execute("PRAGMA temp_store = MEMORY")
            inner_sql = (
                "SELECT b2.id, b2.height_m, b2.footprint_m2 "
                "FROM buildings_rtree r "
                "JOIN buildings b2 ON b2.id = r.id "
                "WHERE r.maxx >= ? AND r.minx <= ? AND r.maxy >= ? AND r.miny <= ? "
                "AND b2.height_m >= ? "
            )
            params: list[Any] = [minx, maxx, miny, maxy, float(min_height)]
            if city:
                inner_sql += "AND b2.city_slug = ? "
                params.append(city)
            inner_sql += "ORDER BY b2.height_m DESC, b2.footprint_m2 DESC LIMIT ? OFFSET ?"
            params.extend([safe_limit, safe_offset])
            sql = (
                "SELECT b.id, b.building_id, b.city_slug, b.city_name, b.mun_code, b.ageb_cvegeo, "
                "b.height_m, b.floors, b.footprint_m2, b.gfa_m2, b.ground_elev_m, b.solar_kwp, "
                "b.surge_risk, b.centroid_lon, b.centroid_lat, b.ring_json "
                f"FROM buildings b JOIN ({inner_sql}) top_b ON b.id = top_b.id "
                "ORDER BY top_b.height_m DESC, top_b.footprint_m2 DESC"
            )
            rows = con.execute(sql, params).fetchall()
        finally:
            con.close()

        return [
            _normalize_building_row(
                {
                    "id": r[0],
                    "building_id": r[1],
                    "city_slug": r[2],
                    "city_name": r[3],
                    "mun_code": r[4],
                    "ageb_cvegeo": r[5],
                    "height_m": r[6],
                    "floors": r[7],
                    "footprint_m2": r[8],
                    "gfa_m2": r[9],
                    "ground_elev_m": r[10],
                    "solar_kwp": r[11],
                    "surge_risk": r[12],
                    "lon": r[13],
                    "lat": r[14],
                    "polygon": json.loads(r[15]),
                }
            )
            for r in rows
        ]

    def query_city_buildings_cesium(self, city_slug: str, limit: int = 3000) -> list[dict[str, Any]]:
        safe_limit = max(100, min(6000, int(limit)))
        dsn = get_postgis_dsn()
        if dsn:
            try:
                import psycopg2

                with psycopg2.connect(dsn) as con:
                    with con.cursor() as cur:
                        cur.execute(
                            "SELECT id, building_id, city_name, height_m, floors, footprint_m2, gfa_m2, "
                            "ground_elev_m, solar_kwp, surge_risk, centroid_lon, centroid_lat, ring_json::text "
                            "FROM buildings WHERE city_slug = %s ORDER BY footprint_m2 * height_m DESC LIMIT %s",
                            (city_slug, safe_limit),
                        )
                        rows = cur.fetchall()
                return [
                    _normalize_building_row(
                        {
                            "id": r[0],
                            "building_id": r[1],
                            "city_name": r[2],
                            "height_m": r[3],
                            "floors": r[4],
                            "footprint_m2": r[5],
                            "gfa_m2": r[6],
                            "ground_elev_m": r[7],
                            "solar_kwp": r[8],
                            "surge_risk": r[9],
                            "lon": r[10],
                            "lat": r[11],
                            "polygon": json.loads(r[12]),
                        }
                    )
                    for r in rows
                ]
            except Exception as exc:  # noqa: BLE001
                logger.warning("PostGIS query_city_buildings_cesium failed cleanly: %s", exc)

        sqlite_path = get_active_sqlite_path()
        if not sqlite_path.exists():
            return []
        con = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
        try:
            rows = con.execute(
                "SELECT id, building_id, city_name, height_m, floors, footprint_m2, gfa_m2, "
                "ground_elev_m, solar_kwp, surge_risk, centroid_lon, centroid_lat, ring_json "
                "FROM buildings WHERE city_slug = ? ORDER BY footprint_m2 * height_m DESC LIMIT ?",
                (city_slug, safe_limit),
            ).fetchall()
        finally:
            con.close()
        return [
            _normalize_building_row(
                {
                    "id": r[0],
                    "building_id": r[1],
                    "city_name": r[2],
                    "height_m": r[3],
                    "floors": r[4],
                    "footprint_m2": r[5],
                    "gfa_m2": r[6],
                    "ground_elev_m": r[7],
                    "solar_kwp": r[8],
                    "surge_risk": r[9],
                    "lon": r[10],
                    "lat": r[11],
                    "polygon": json.loads(r[12]),
                }
            )
            for r in rows
        ]

    def count_zoning(
        self,
        *,
        minx: float,
        miny: float,
        maxx: float,
        maxy: float,
        land_use_category: str | None = None,
    ) -> int:
        sqlite_path = get_active_sqlite_path()
        if not sqlite_path.exists():
            return 0
        con = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
        try:
            sql = (
                "SELECT COUNT(*) FROM zoning_parcels z JOIN zoning_rtree r ON z.id = r.id "
                "WHERE r.maxx >= ? AND r.minx <= ? AND r.maxy >= ? AND r.miny <= ?"
            )
            params: list[Any] = [minx, maxx, miny, maxy]
            if land_use_category:
                sql += " AND UPPER(z.land_use_category_std) = UPPER(?)"
                params.append(land_use_category.strip())
            return int(con.execute(sql, params).fetchone()[0])
        finally:
            con.close()

    def query_zoning(
        self,
        *,
        minx: float,
        miny: float,
        maxx: float,
        maxy: float,
        limit: int = 4500,
        offset: int = 0,
        land_use_category: str | None = None,
    ) -> list[dict[str, Any]]:
        safe_limit = max(1, min(10_000, int(limit)))
        safe_offset = max(0, int(offset))
        dsn = get_postgis_dsn()
        if dsn and safe_offset == 0 and not land_use_category:
            try:
                import psycopg2

                with psycopg2.connect(dsn) as con:
                    with con.cursor() as cur:
                        cur.execute(
                            "SELECT id, zone_id, city_name, mun_code, land_use_code, "
                            "land_use_category_std, cos_max, cus_max, max_levels, area_ha, ring_json::text "
                            "FROM zoning_parcels "
                            "WHERE geom && ST_MakeEnvelope(%s, %s, %s, %s, 4326) "
                            "ORDER BY area_ha DESC LIMIT %s",
                            (minx, miny, maxx, maxy, safe_limit),
                        )
                        rows = cur.fetchall()
                return [
                    _normalize_zoning_row(
                        {
                            "id": r[0],
                            "zone_id": r[1],
                            "city_name": r[2],
                            "mun_code": r[3],
                            "land_use_code": r[4],
                            "category": r[5],
                            "cos_max": r[6],
                            "cus_max": r[7],
                            "max_levels": r[8],
                            "area_ha": r[9],
                            "polygon": json.loads(r[10]),
                        }
                    )
                    for r in rows
                ]
            except Exception as exc:  # noqa: BLE001
                logger.warning("PostGIS query_zoning failed cleanly: %s", exc)

        sqlite_path = get_active_sqlite_path()
        if not sqlite_path.exists():
            return []
        con = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
        try:
            sql = (
                "SELECT z.id, z.zone_id, z.city_name, z.mun_code, z.land_use_code, "
                "z.land_use_category_std, z.cos_max, z.cus_max, z.max_levels, z.area_ha, z.ring_json "
                "FROM zoning_parcels z "
                "JOIN zoning_rtree r ON z.id = r.id "
                "WHERE r.maxx >= ? AND r.minx <= ? AND r.maxy >= ? AND r.miny <= ? "
            )
            params: list[Any] = [minx, maxx, miny, maxy]
            if land_use_category:
                sql += "AND UPPER(z.land_use_category_std) = UPPER(?) "
                params.append(land_use_category.strip())
            sql += "ORDER BY z.area_ha DESC LIMIT ? OFFSET ?"
            params.extend([safe_limit, safe_offset])
            rows = con.execute(sql, params).fetchall()
        finally:
            con.close()
        return [
            _normalize_zoning_row(
                {
                    "id": r[0],
                    "zone_id": r[1],
                    "city_name": r[2],
                    "mun_code": r[3],
                    "land_use_code": r[4],
                    "category": r[5],
                    "cos_max": r[6],
                    "cus_max": r[7],
                    "max_levels": r[8],
                    "area_ha": r[9],
                    "polygon": json.loads(r[10]),
                }
            )
            for r in rows
        ]

    def get_building_by_id(self, building_pk: int) -> dict[str, Any] | None:
        dsn = get_postgis_dsn()
        if dsn:
            try:
                import psycopg2

                with psycopg2.connect(dsn) as con:
                    with con.cursor() as cur:
                        cur.execute(
                            "SELECT id, building_id, city_slug, city_name, mun_code, ageb_cvegeo, height_m, floors, "
                            "footprint_m2, gfa_m2, ground_elev_m, solar_kwp, surge_risk, centroid_lon, centroid_lat "
                            "FROM buildings WHERE id = %s",
                            (building_pk,),
                        )
                        r = cur.fetchone()
                if r:
                    return {
                        "id": r[0],
                        "building_id": r[1],
                        "city_slug": r[2],
                        "city_name": r[3],
                        "mun_code": r[4],
                        "ageb_cvegeo": r[5],
                        "height_m": r[6],
                        "floors": r[7],
                        "footprint_m2": r[8],
                        "gfa_m2": r[9],
                        "ground_elev_m": r[10],
                        "solar_kwp": r[11],
                        "surge_risk": r[12],
                        "lon": r[13],
                        "lat": r[14],
                    }
            except Exception as exc:  # noqa: BLE001
                logger.warning("PostGIS get_building_by_id failed cleanly: %s", exc)

        sqlite_path = get_active_sqlite_path()
        if not sqlite_path.exists():
            return None
        con = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
        try:
            r = con.execute(
                "SELECT id, building_id, city_slug, city_name, mun_code, ageb_cvegeo, height_m, floors, "
                "footprint_m2, gfa_m2, ground_elev_m, solar_kwp, surge_risk, centroid_lon, centroid_lat "
                "FROM buildings WHERE id = ?",
                (building_pk,),
            ).fetchone()
        finally:
            con.close()
        if not r:
            return None
        return _normalize_building_row(
            {
                "id": r[0],
                "building_id": r[1],
                "city_slug": r[2],
                "city_name": r[3],
                "mun_code": r[4],
                "ageb_cvegeo": r[5],
                "height_m": r[6],
                "floors": r[7],
                "footprint_m2": r[8],
                "gfa_m2": r[9],
                "ground_elev_m": r[10],
                "solar_kwp": r[11],
                "surge_risk": r[12],
                "lon": r[13],
                "lat": r[14],
            }
        )

    def inspect_location(
        self,
        *,
        lon: float,
        lat: float,
        building_pk: int | None = None,
        ageb_cvegeo: str | None = None,
    ) -> dict[str, Any]:
        self._ensure_polygon_index("agebs")
        building_info = self.get_building_by_id(building_pk) if building_pk is not None else None
        if building_info and not ageb_cvegeo and building_info.get("ageb_cvegeo"):
            ageb_cvegeo = str(building_info["ageb_cvegeo"])

        ageb_info = self._ageb_by_id.get(ageb_cvegeo) if ageb_cvegeo else None
        if ageb_info is None:
            ageb_info = self._find_containing_feature("agebs", lon, lat)

        aquifer_info = self._find_containing_feature("aquifers", lon, lat)
        tandeo_info = self._find_containing_feature("tandeo", lon, lat)
        poer_info = self._find_containing_feature("poer_ugas", lon, lat)
        anp_info = self._find_containing_feature("anps", lon, lat)
        try:
            tenure_info = self._find_containing_feature("land_tenure", lon, lat)
        except FileNotFoundError:
            tenure_info = None
        try:
            hazard_info = self._find_containing_feature("hazard_atlas", lon, lat)
        except FileNotFoundError:
            hazard_info = None

        zoning_hits = self.query_zoning(minx=lon - 0.0005, miny=lat - 0.0005, maxx=lon + 0.0005, maxy=lat + 0.0005, limit=5)
        zoning_info = None
        if zoning_hits:
            pt = Point(lon, lat)
            for zh in zoning_hits:
                poly = shape({"type": "Polygon", "coordinates": [zh["polygon"]]})
                if poly.contains(pt):
                    zoning_info = {k: v for k, v in zh.items() if k != "polygon"}
                    break
            if zoning_info is None:
                zoning_info = {k: v for k, v in zoning_hits[0].items() if k != "polygon"}

        if isinstance(ageb_info, dict):
            ageb_info = dict(ageb_info)
            real_inf, inf_note, inf_formula = compute_ageb_real_infill(ageb_info, zoning_info=zoning_info)
            ageb_info["infill_homes_potential"] = real_inf
            ageb_info["infill_formula"] = inf_formula
            if inf_note:
                ageb_info["infill_note"] = inf_note

        services = self._ensure_points("services")
        nearest_by_cat: dict[str, list[dict[str, Any]]] = {"health": [], "education": [], "civic": []}
        fallback_health: list[dict[str, Any]] = []
        for s in services:
            cat = str(s["props"].get("category", "civic"))
            d_m = round(_haversine_m(lon, lat, s["lon"], s["lat"]) * 1.28, 0)
            if d_m <= 12000:
                entry = {
                    "name": s["props"].get("facility_name", "Equipamiento"),
                    "sector": s["props"].get("sector", cat),
                    "walk_m": d_m,
                    "walk_min": round(d_m / 80.0, 1),
                }
                if cat == "health":
                    if is_primary_clinic(s["props"]):
                        nearest_by_cat["health"].append(entry)
                    else:
                        fallback_health.append(entry)
                else:
                    nearest_by_cat.setdefault(cat, []).append(entry)
        if not nearest_by_cat["health"] and fallback_health:
            nearest_by_cat["health"] = fallback_health
        for cat in nearest_by_cat:
            nearest_by_cat[cat] = sorted(nearest_by_cat[cat], key=lambda x: x["walk_m"])[:3]

        stops = self._ensure_points("transit_stops")
        nearest_stops = sorted(
            [
                {
                    "name": st["props"].get("name") or st["props"].get("stop_type", "Parada"),
                    "mode": st["props"].get("mode", "bus"),
                    "walk_m": round(_haversine_m(lon, lat, st["lon"], st["lat"]) * 1.28, 0),
                }
                for st in stops
            ],
            key=lambda x: x["walk_m"],
        )[:2]

        substations = self._ensure_points("substations")
        nearest_sub = min(
            [
                {
                    "name": sb["props"].get("name", "Subestación SIBCS"),
                    "voltage": sb["props"].get("voltage", ""),
                    "distance_km": round(_haversine_m(lon, lat, sb["lon"], sb["lat"]) / 1000.0, 2),
                }
                for sb in substations
            ],
            key=lambda x: x["distance_km"],
            default=None,
        )

        h3_info: dict[str, Any] | None = None
        try:
            from backend.h3_engine import inspect_point_h3

            h3_info = inspect_point_h3(lon, lat)
        except Exception as exc:  # noqa: BLE001
            logger.warning("H3 point inspection skipped cleanly: %s", exc)

        from backend.normative_matrix import resolve_normative_rule

        mun_code = str((zoning_info or {}).get("mun_code") or (ageb_info or {}).get("municipality_code") or "03003")
        zoning_matrix = resolve_normative_rule(zoning_info, mun_code=mun_code)

        return {
            "coordinates": {"lon": round(lon, 5), "lat": round(lat, 5)},
            "building": building_info,
            "ageb": ageb_info,
            "h3": h3_info,
            "zoning": zoning_info,
            "zoning_matrix": zoning_matrix,
            "aquifer": aquifer_info,
            "tandeo_lapaz": tandeo_info,
            "poer_uga": poer_info,
            "protected_area": anp_info,
            "ejido_or_reserve": tenure_info,
            "hazard_zone": hazard_info,
            "nearest_services": nearest_by_cat,
            "nearest_transit": nearest_stops,
            "nearest_substation": nearest_sub,
        }


SPATIAL_STORE = SpatialIndexManager()
