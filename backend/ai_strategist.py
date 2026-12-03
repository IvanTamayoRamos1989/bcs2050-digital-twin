"""Grounded AI Territorial Strategist for BCS2050 powered by Vertex AI Gemini + BigQuery VECTOR_SEARCH RAG."""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from backend.config import get_chat_model, get_gemini_location, use_bigquery, use_vertex_strategist
from backend.metadata_catalog import CANONICAL_KPI_RECONCILIATION
from backend.params_bcs2050 import (
    CANONICAL_MUNICIPAL_AQUIFER,
    CANONICAL_STATE_AQUIFER_TOTALS,
    PARAMS_BCS2050,
    get_params_catalog,
)
from backend.planning_catalog import PLANNING_INSTRUMENTS_BY_ID, get_applicable_instruments
from backend.spatial_chat_engine import MUN_BBOXES, _detect_all_geo_focuses, _in_bbox, detect_query_language, resolve_spatial_map_action
from backend.spatial_store import load_layer_geojson
from backend.simulation_bridge import (
    answer_strategist_chat,
    compute_goal_gap,
    generate_recommendations,
    load_summary,
    run_twin_simulation,
)

logger = logging.getLogger("bcs2050.ai_strategist")

PROJECT_ID = os.environ.get("GOOGLE_CLOUD_PROJECT", "bcs2050")
BQ_LOCATION = os.environ.get("BQ_LOCATION", "northamerica-south1")
BQ_DATASET = os.environ.get("BQ_DATASET", "bcs2050_intelligence_sandbox")
EMBED_LOCATION = os.environ.get("BCS2050_EMBED_LOCATION", "us-central1")
EMBED_MODEL = os.environ.get("BCS2050_EMBED_MODEL", "text-multilingual-embedding-002")

_IMPLAN_CACHE_LOCK = threading.Lock()
_IMPLAN_CACHE: dict[tuple[str, bool], tuple[float, dict[str, Any]]] = {}
_IMPLAN_CACHE_TTL_SEC = 300.0

DEFAULT_SYSTEM_CITATIONS: list[dict[str, Any]] = [
    {
        "doc_id": "CONAGUA-DOF-2023",
        "doc_type": "OFFICIAL_WATER_BALANCE",
        "municipality_code": "03",
        "source_uri": "https://www.dof.gob.mx/CONAGUA_Acuiferos_2023",
        "page_or_section": "Disponibilidad Media Anual (40 acuíferos BCS)",
        "distance": None,
        "excerpt": "Balance oficial CONAGUA 2023: 21 de 40 acuíferos de BCS en déficit hídrico.",
    },
    {
        "doc_id": "INEGI-EIC-2025-CENSO-2020",
        "doc_type": "OFFICIAL_DEMOGRAPHY",
        "municipality_code": "03",
        "source_uri": "https://www.inegi.org.mx/",
        "page_or_section": "Marco Geoestadístico AGEB + Encuesta Intercensal 2025",
        "distance": None,
        "excerpt": "Población base 903,389 habitantes en 1,155 AGEBs urbanos y rurales.",
    },
    {
        "doc_id": "OPENBUILDINGS-2.5D-GLO30",
        "doc_type": "REMOTE_SENSING_3D",
        "municipality_code": "03",
        "source_uri": "https://sites.research.google/open-buildings/",
        "page_or_section": "Edificaciones 2.5D + Copernicus GLO-30 DEM",
        "distance": None,
        "excerpt": "396,823 huellas y alturas 3D modeladas para estimación solar, cota costera +6m y morfología.",
    },
]


def _scope_to_municipality(scope_id: str) -> str | None:
    if scope_id in {"03001", "03002", "03003", "03008", "03009"}:
        return scope_id
    corridor_map = {
        "CORR-VALLE-COMONDU": "03001",
        "CORR-MULEGE": "03002",
        "CORR-CENTRO-LA-PAZ": "03003",
        "CORR-SUR-CABOS": "03008",
        "CORR-NORTE-LORETO-MULEGE": "03009",
    }
    return corridor_map.get(scope_id)


def _extract_gemini_text(response: Any) -> str:
    txt = getattr(response, "text", None)
    if isinstance(txt, str) and txt.strip():
        return txt.strip()
    candidates = getattr(response, "candidates", None) or []
    parts_out: list[str] = []
    for cand in candidates:
        content = getattr(cand, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            if getattr(part, "thought", False):
                continue
            ptxt = getattr(part, "text", None)
            if isinstance(ptxt, str) and ptxt.strip():
                parts_out.append(ptxt.strip())
    return "\n".join(parts_out).strip()


def _extract_gemini_stream_delta(response: Any) -> str:
    """Extract streaming token text without stripping leading/trailing spaces (X-33)."""
    txt = getattr(response, "text", None)
    if isinstance(txt, str) and txt:
        return txt
    candidates = getattr(response, "candidates", None) or []
    parts_out: list[str] = []
    for cand in candidates:
        content = getattr(cand, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            if getattr(part, "thought", False):
                continue
            ptxt = getattr(part, "text", None)
            if isinstance(ptxt, str) and ptxt:
                parts_out.append(ptxt)
    return "".join(parts_out)


def retrieve_bigquery_rag_chunks(
    query: str,
    *,
    municipality_code: str | None = None,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Retrieve semantically grounded chunks via text-multilingual-embedding-002 + BigQuery VECTOR_SEARCH."""
    if not use_bigquery():
        return []
    try:
        from google import genai
        from google.cloud import bigquery
    except Exception as exc:
        logger.warning("BigQuery/GenAI libraries unavailable for RAG: %s", exc)
        return []

    try:
        emb_client = genai.Client(vertexai=True, project=PROJECT_ID, location=EMBED_LOCATION)
        emb_resp = emb_client.models.embed_content(model=EMBED_MODEL, contents=query)
        embeddings = getattr(emb_resp, "embeddings", None) or []
        if not embeddings or not getattr(embeddings[0], "values", None):
            return []
        query_vec = [float(x) for x in embeddings[0].values]

        bq = bigquery.Client(project=PROJECT_ID, location=BQ_LOCATION)
        sql = f"""
        SELECT
          base.chunk_id,
          base.doc_id,
          base.doc_type,
          base.municipality_code,
          CAST(base.effective_date AS STRING) AS effective_date,
          base.status,
          base.source_uri,
          base.page_or_section,
          base.chunk_text,
          distance
        FROM VECTOR_SEARCH(
          TABLE {PROJECT_ID}.{BQ_DATASET}.document_chunks,
          'embedding',
          (SELECT @qvec AS embedding),
          top_k => @fetch_k,
          distance_type => 'COSINE'
        )
        """
        job_cfg = bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ArrayQueryParameter("qvec", "FLOAT64", query_vec),
                bigquery.ScalarQueryParameter("fetch_k", "INT64", max(top_k * 2, 10)),
            ]
        )
        rows = list(bq.query(sql, job_config=job_cfg).result(timeout=12.0))
        chunks: list[dict[str, Any]] = []
        for r in rows:
            dist = float(getattr(r, "distance", 1.0) or 1.0)
            muni = getattr(r, "municipality_code", None)
            sort_score = dist - (0.04 if municipality_code and muni == municipality_code else 0.0)
            chunks.append(
                {
                    "chunk_id": getattr(r, "chunk_id", ""),
                    "doc_id": getattr(r, "doc_id", "UNKNOWN"),
                    "doc_type": getattr(r, "doc_type", "DOCUMENT"),
                    "municipality_code": muni,
                    "effective_date": getattr(r, "effective_date", None),
                    "status": getattr(r, "status", None),
                    "source_uri": getattr(r, "source_uri", None),
                    "page_or_section": getattr(r, "page_or_section", None),
                    "distance": round(dist, 4),
                    "chunk_text": (getattr(r, "chunk_text", "") or "").strip(),
                    "_sort_score": sort_score,
                }
            )
        chunks.sort(key=lambda item: item["_sort_score"])
        trimmed = chunks[:top_k]
        for item in trimmed:
            item.pop("_sort_score", None)
        return trimmed
    except Exception as exc:
        logger.warning("BigQuery VECTOR_SEARCH RAG failed cleanly: %s", exc)
        return []


def retrieve_planning_intelligence(
    *,
    query: str,
    scope_id: str = "03",
    top_k: int = 8,
    language: str = "es",
) -> dict[str, Any]:
    """Combine deterministic hierarchical planning catalog with BigQuery planning_document_chunks VECTOR_SEARCH."""
    catalog = get_applicable_instruments(
        scope_id=scope_id,
        query=query,
        include_gaps=True,
        max_items=18,
        language=language,
    )
    if not use_bigquery():
        return {"catalog": catalog, "normative_chunks": []}

    try:
        from google import genai
        from google.cloud import bigquery

        emb_client = genai.Client(vertexai=True, project=PROJECT_ID, location=EMBED_LOCATION)
        emb_resp = emb_client.models.embed_content(model=EMBED_MODEL, contents=query)
        embeddings = getattr(emb_resp, "embeddings", None) or []
        if not embeddings or not getattr(embeddings[0], "values", None):
            return {"catalog": catalog, "normative_chunks": []}
        query_vec = [float(x) for x in embeddings[0].values]

        bq = bigquery.Client(project=PROJECT_ID, location=BQ_LOCATION)
        sql = f"""
        SELECT
          base.chunk_id,
          base.instrument_id,
          base.instrument_name,
          base.hierarchy_tier,
          base.sector,
          base.municipality_code,
          base.effective_year,
          base.status,
          base.source_uri,
          base.page_or_section,
          base.chunk_text,
          distance
        FROM VECTOR_SEARCH(
          TABLE {PROJECT_ID}.{BQ_DATASET}.planning_document_chunks,
          'embedding',
          (SELECT @qvec AS embedding),
          top_k => @fetch_k,
          distance_type => 'COSINE'
        )
        """
        job_cfg = bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ArrayQueryParameter("qvec", "FLOAT64", query_vec),
                bigquery.ScalarQueryParameter("fetch_k", "INT64", max(top_k * 10, 80)),
            ]
        )
        rows = list(bq.query(sql, job_config=job_cfg).result(timeout=14.0))
        muni_codes = set(catalog.get("municipality_codes") or [])
        det_sectors = set(catalog.get("detected_sectors") or [])

        candidates: list[dict[str, Any]] = []
        for r in rows:
            dist = float(getattr(r, "distance", 1.0) or 1.0)
            muni = str(getattr(r, "municipality_code", "") or "")
            sec = str(getattr(r, "sector", "") or "")
            status = str(getattr(r, "status", "") or "")
            boost = 0.0
            if muni in muni_codes:
                boost += 0.06
            elif muni == "03":
                boost += 0.02
            if sec in det_sectors:
                boost += 0.04
            if status == "VIGENTE":
                boost += 0.03

            candidates.append(
                {
                    "chunk_id": getattr(r, "chunk_id", ""),
                    "instrument_id": getattr(r, "instrument_id", ""),
                    "instrument_name": getattr(r, "instrument_name", ""),
                    "hierarchy_tier": int(getattr(r, "hierarchy_tier", 4) or 4),
                    "sector": sec,
                    "municipality_code": muni,
                    "effective_year": getattr(r, "effective_year", None),
                    "status": status,
                    "source_uri": getattr(r, "source_uri", None),
                    "page_or_section": getattr(r, "page_or_section", None),
                    "distance": round(dist, 4),
                    "chunk_text": (getattr(r, "chunk_text", "") or "").strip(),
                    "_sort_score": dist - boost,
                }
            )
        candidates.sort(key=lambda item: item["_sort_score"])

        selected: list[dict[str, Any]] = []
        overflow: list[dict[str, Any]] = []
        per_inst: dict[str, int] = {}
        for item in candidates:
            iid = item["instrument_id"]
            item.pop("_sort_score", None)
            if per_inst.get(iid, 0) >= 3:
                overflow.append(item)
                continue
            per_inst[iid] = per_inst.get(iid, 0) + 1
            selected.append(item)
            if len(selected) >= top_k:
                break
        if len(selected) < top_k and overflow:
            selected.extend(overflow[: top_k - len(selected)])

        return {"catalog": catalog, "normative_chunks": selected}
    except Exception as exc:
        logger.warning("Planning VECTOR_SEARCH failed cleanly: %s", exc)
        return {"catalog": catalog, "normative_chunks": []}


def retrieve_implan_loscabos_context(*, query: str = "", scope_id: str = "03") -> dict[str, Any]:
    """Query official IMPLAN Los Cabos v3 GIS summary from BigQuery when scope or query touches 03008."""
    q_low = query.lower()
    muni = _scope_to_municipality(scope_id)
    implan_keywords = (
        "cabos",
        "implan",
        "san lucas",
        "san jose",
        "san josé",
        "tezal",
        "morada",
        "pozo",
        "uso de suelo",
        "alcantarillado",
        "playa",
        "reserva",
        "cimp",
        "03008",
    )
    relevant = muni == "03008" or any(k in q_low for k in implan_keywords)
    if not relevant or not use_bigquery():
        return {"connected": False, "relevant": relevant}

    cache_key = ("03008", True)
    now = time.monotonic()
    with _IMPLAN_CACHE_LOCK:
        cached = _IMPLAN_CACHE.get(cache_key)
        if cached and (now - cached[0]) < _IMPLAN_CACHE_TTL_SEC:
            return cached[1]

    try:
        from google.cloud import bigquery

        bq = bigquery.Client(project=PROJECT_ID, location=BQ_LOCATION)
        tables_sql = f"""
        SELECT table_id, row_count
        FROM `{PROJECT_ID}.bcs2050_gis.__TABLES__`
        WHERE table_id LIKE 'implan_los_cabos_%'
        ORDER BY table_id
        """
        table_rows = list(bq.query(tables_sql).result(timeout=10.0))
        counts = {r.table_id: int(r.row_count) for r in table_rows}

        top_uses: list[dict[str, Any]] = []
        try:
            uso_sql = f"""
            SELECT grupo_uso_suelo, COUNT(*) AS predios
            FROM `{PROJECT_ID}.bcs2050_gis.implan_los_cabos_cimp100_uso_de_suelo`
            GROUP BY grupo_uso_suelo
            ORDER BY predios DESC
            LIMIT 6
            """
            top_uses = [
                {"grupo_uso_suelo": str(r.grupo_uso_suelo or "N/D"), "predios": int(r.predios)}
                for r in bq.query(uso_sql).result(timeout=10.0)
            ]
        except Exception:
            top_uses = []

        reservas_ha = None
        try:
            res_sql = f"""
            SELECT ROUND(SUM(CAST(hectareas AS FLOAT64)), 2) AS total_ha
            FROM `{PROJECT_ID}.bcs2050_gis.implan_los_cabos_cimp108_reservas_territoriales`
            """
            res_rows = list(bq.query(res_sql).result(timeout=8.0))
            if res_rows and res_rows[0].total_ha is not None:
                reservas_ha = float(res_rows[0].total_ha)
        except Exception:
            reservas_ha = None

        implan_payload = {
            "connected": True,
            "relevant": True,
            "municipality_code": "03008",
            "tables_count": len(counts),
            "key_layer_counts": {
                "cimp100_uso_de_suelo": counts.get("implan_los_cabos_cimp100_uso_de_suelo", 0),
                "cimp106_condicionantes_urbanisticas": counts.get("implan_los_cabos_cimp106_condicionantes_urbanisticas", 0),
                "cimp108_reservas_territoriales": counts.get("implan_los_cabos_cimp108_reservas_territoriales", 0),
                "cimp112_pozos_extraccion": counts.get("implan_los_cabos_cimp112_pozos_extraccion", 0),
                "cimp115_red_distribucion_agua": counts.get("implan_los_cabos_cimp115_red_distribucion_agua", 0),
                "cimp116_alcantarillado": counts.get("implan_los_cabos_cimp116_alcantarillado", 0),
                "cimp117_red_morada_agua_tratada": counts.get("implan_los_cabos_cimp117_red_morada_agua_tratada", 0),
                "cimp102_acceso_playas": counts.get("implan_los_cabos_cimp102_acceso_playas", 0),
            },
            "top_uso_de_suelo_groups": top_uses,
            "reservas_territoriales_ha": reservas_ha,
            "source_doc_id": "DOC-IMPLAN-LCB-V3-COMPENDIO",
        }
        with _IMPLAN_CACHE_LOCK:
            _IMPLAN_CACHE[cache_key] = (time.monotonic(), implan_payload)
        return implan_payload
    except Exception as exc:
        logger.warning("IMPLAN Los Cabos BigQuery context query failed cleanly: %s", exc)
        return {"connected": False, "relevant": True}


def _build_uncertainty_note(
    *,
    language: str,
    engine_mode: str,
    rag_count: int,
    implan_connected: bool,
) -> str:
    if language == "en":
        if engine_mode == "vertex_gemini_grounded":
            rag_desc = f"{rag_count} BigQuery vector chunks" if rag_count > 0 else "core telemetry only (0 vector hits)"
            implan_desc = " + live IMPLAN Los Cabos v3 tables" if implan_connected else ""
            return (
                f"Grounded on official baselines (INEGI EIC 2025, CONAGUA DOF 2023, OpenBuildings 2.5D) "
                f"and {rag_desc}{implan_desc}. 2050 trajectories, SDI-100 scores, and infill/solar gaps are "
                f"modeled counterfactual estimates subject to zoning enactment and CAPEX execution."
            )
        return (
            "Deterministic local fallback active (Vertex AI/BigQuery live RAG disabled or unavailable). "
            "Figures reflect curated INEGI/CONAGUA baselines and Ontology v3.0 counterfactual simulations."
        )
    if engine_mode == "vertex_gemini_grounded":
        rag_desc = f"{rag_count} fragmentos vectoriales en BigQuery" if rag_count > 0 else "telemetría base sin aciertos vectoriales"
        implan_desc = " + tablas vivas IMPLAN Los Cabos v3" if implan_connected else ""
        return (
            f"Respuesta fundamentada en línea base oficial (INEGI EIC 2025, CONAGUA DOF 2023, OpenBuildings 2.5D) "
            f"y {rag_desc}{implan_desc}. Las trayectorias 2050, SDI-100 y metas de infill/solar son estimaciones "
            f"modeladas sujetas a aprobación normativa y ejecución de CAPEX."
        )
    return (
        "Modo determinístico local activo (Vertex AI / BigQuery RAG en vivo desactivado o no disponible). "
        "Cifras basadas en línea base curada INEGI/CONAGUA y simulaciones contrafactuales de Ontología v3.0."
    )


def _humanize_status(val: Any, language: str = "es") -> str:
    s = str(val or "").strip()
    is_en = language == "en"
    mapping = {
        "CRITICO_SOBREPASADO": ("Crítico Sobrepasado", "Critical Overdraft"),
        "SOBREPASADO": ("Sobrepasado", "Over Capacity"),
        "CONDICIONADO": ("Condicionado", "Constrained"),
        "VIABLE": ("Viable", "Viable"),
        "ALERTA": ("Alerta", "Alert"),
    }
    if s in mapping:
        return mapping[s][1 if is_en else 0]
    return s.replace("_", " ").title() if "_" in s and s.isupper() else s


def _sanitize_citation_text(text: Any, language: str = "es") -> str:
    raw = str(text or "").replace("\n", " ").strip()
    if not raw:
        return ""
    is_en = language == "en"
    # If BigQuery chunk excerpt is a raw JSON/schema dump or CSV layer table row, render clean summary
    if (
        raw.lstrip().startswith(("{", "["))
        or ('"subgroup":' in raw and '"title":' in raw)
        or ('"entity_types":' in raw)
        or (".geojson" in raw and raw.count(",") >= 4)
        or (",ACTIVA," in raw and raw.count(",") >= 4)
    ):
        if "entity_types" in raw or "Territory" in raw:
            return (
                "BCS2050 Ontology & Knowledge Graph schema covering territories, aquifers, urban constraints, and scenarios."
                if is_en
                else "Esquema de Ontología BCS2050 para territorios, acuíferos, condicionantes urbanas y escenarios."
            )
        if ".geojson" in raw or "cimp" in raw.lower() or "tanques" in raw.lower():
            return (
                "Curated IMPLAN Los Cabos v3 infrastructure & water network spatial layer catalog."
                if is_en
                else "Catálogo espacial curado de infraestructura y red hidráulica IMPLAN Los Cabos v3."
            )
        title_m = re.search(r'"title"\s*:\s*"([^"]+)"', raw)
        if title_m:
            doc_name = re.sub(r"^\d{4}-\d{2}-\d{2}_", "", title_m.group(1)).replace("_", " ").replace("-", " ")
            return (
                f"Official regulatory & technical document: {doc_name}."
                if is_en
                else f"Documento técnico y normativo oficial: {doc_name}."
            )
        return (
            "CONAGUA & POERBCS Curated Water and Energy Regulatory Inventory."
            if is_en
            else "Inventario Normativo Curado de Agua y Energía (CONAGUA / POERBCS)."
        )
    # Strip internal filesystem / hub / GCS bucket path leaks from citations (single or multi-slash)
    internal_folders = (
        "11_bcs_hub",
        "BCS_hub_pack",
        "01_Steering_Committee",
        "02_water",
        "03_bigquery_ndjson",
        "sources.json",
        "gs://",
        ".geojsonl",
        ".geojson",
        ".json",
    )
    if any(tok in raw for tok in internal_folders) or re.search(r"\b\d{2}_[A-Za-z0-9_]+/\S+", raw):
        raw = re.sub(r"Sources\s*·\s*\S+", "Curated Reference Repository" if is_en else "Repositorio Oficial Curado", raw)
        raw = re.sub(r"(?:gs://)?(?:[a-zA-Z0-9_.-]+/)+\S+", "Curated Technical Reference" if is_en else "Referencia Técnica Curada", raw)
        raw = re.sub(r"\b\S+\.(?:geojsonl|geojson|json|csv|parquet)\b", "Official Dataset" if is_en else "Fuente Oficial", raw)
    return raw.strip()


def _clean_doc_title(doc_id: Any, source_uri: Any = None, language: str = "es") -> str:
    raw = str(doc_id or "BCS2050-DOC").strip()
    is_en = language == "en"
    known: dict[str, tuple[str, str]] = {
        "DOC-IMPLAN-LCB-V3-COMPENDIO": ("IMPLAN Los Cabos v3 · Compendio Territorial", "IMPLAN Los Cabos v3 · Territorial Compendium"),
        "DOC-IMPLAN-LCB-V3-CATALOGO": ("IMPLAN Los Cabos v3 · Catálogo GIS", "IMPLAN Los Cabos v3 · Spatial Layer Catalog"),
        "IMPLAN-LCB-V3-GIS": ("Catastro GIS IMPLAN Los Cabos v3", "IMPLAN Los Cabos v3 GIS Layers"),
        "CONAGUA-DOF-2023": ("CONAGUA DOF 2023 · Acuíferos BCS", "CONAGUA DOF 2023 · BCS Aquifers"),
        "INEGI-EIC-2025-CENSO-2020": ("INEGI Censo 2020 & EIC 2025", "INEGI 2020 Census & 2025 Intercensal"),
        "OPENBUILDINGS-2.5D-GLO30": ("OpenBuildings 2.5D + GLO-30 DEM", "OpenBuildings 2.5D + Copernicus GLO-30 DEM"),
    }
    if raw in known:
        return known[raw][1 if is_en else 0]
    if raw in PLANNING_INSTRUMENTS_BY_ID:
        return PLANNING_INSTRUMENTS_BY_ID[raw]["name"]
    low = raw.lower()
    if (
        raw.startswith("rs_")
        or len(raw) > 36
        or "/" in raw
        or "\\" in raw
        or any(ext in low for ext in (".json", ".csv", ".md", ".pdf", "steering_committee", "bigquery", "bcs_hub"))
    ):
        if "water" in low or "conagua" in low or "acuif" in low or "dma" in low:
            return "CONAGUA DOF 2023 · BCS Aquifer Balance" if is_en else "CONAGUA DOF 2023 · Balance Hídrico BCS"
        if "implan" in low or "cabos" in low or "cimp" in low:
            return "IMPLAN Los Cabos v3 · Spatial Compendium" if is_en else "IMPLAN Los Cabos v3 · Compendio Territorial"
        if "poer" in low or "anp" in low or "conanp" in low or "semarnat" in low:
            return "SEMARNAT / POERBCS · Ecological Planning" if is_en else "SEMARNAT / POERBCS · Ordenamiento Ecológico"
        if "inegi" in low or "censo" in low or "ageb" in low:
            return "INEGI Census & Geostatistical Baseline" if is_en else "INEGI Marco Geoestadístico y Censo"
        return "BCS2050 Curated Knowledge Repository" if is_en else "Repositorio Territorial Curado BCS2050"
    return raw


def _resolve_citation_source_uri(doc_id: str, raw_uri: Any = None, sector_or_type: str = "") -> str:
    """H9: Guarantee every citation carries a non-null, verifiable URI or canonical institutional reference."""
    uri = str(raw_uri or "").strip()
    if uri:
        return uri
    inst = PLANNING_INSTRUMENTS_BY_ID.get(doc_id)
    if inst and inst.get("source_uri"):
        return str(inst["source_uri"])
    low = f"{doc_id} {sector_or_type}".lower()
    if any(k in low for k in ("conagua", "agua", "aquifer", "acuif", "hidr", "water")):
        return "https://sigagis.conagua.gob.mx/"
    if any(k in low for k in ("inegi", "censo", "ageb", "demog", "eic")):
        return "https://www.inegi.org.mx/"
    if any(k in low for k in ("poer", "anp", "conanp", "semarnat", "ecolog", "mangr", "ramsar")):
        return "https://www.gob.mx/semarnat"
    if any(k in low for k in ("cenace", "sener", "energ", "sibcs", "pladese", "pamrnt")):
        return "https://www.cenace.gob.mx/"
    if any(k in low for k in ("implan", "cabos", "pdu", "pmdu", "ordenamiento")):
        return "https://panel.bcs2050.com/docs/normativa"
    return f"https://bcs2050.com/records/{re.sub(r'[^a-zA-Z0-9._-]+', '-', doc_id).strip('-') or 'bcs2050'}"


def _format_citations(
    rag_chunks: list[dict[str, Any]],
    implan_ctx: dict[str, Any],
    planning_chunks: list[dict[str, Any]] | None = None,
    language: str = "es",
) -> list[dict[str, Any]]:
    is_en = language == "en"
    citations: list[dict[str, Any]] = []
    seen_chunks: set[str] = set()
    for ch in planning_chunks or []:
        cid = str(ch.get("chunk_id") or ch.get("instrument_id") or "")
        if not cid or cid in seen_chunks:
            continue
        seen_chunks.add(cid)
        raw_txt = str(ch.get("chunk_text") or "")
        body_txt = re.sub(r"^\[Instrumento:[^\]]+\]\s*", "", raw_txt).strip()
        excerpt = _sanitize_citation_text(body_txt, language=language)
        if len(excerpt) > 220:
            excerpt = excerpt[:217] + "..."
        inst_id = str(ch.get("instrument_id") or "BCS2050-PLAN")
        tier = ch.get("hierarchy_tier", 4)
        sector = str(ch.get("sector") or "ordenamiento").upper()
        citations.append(
            {
                "doc_id": inst_id,
                "display_title": str(ch.get("instrument_name") or _clean_doc_title(inst_id, language=language)),
                "chunk_id": cid,
                "doc_type": f"TIER_{tier}_{sector}",
                "municipality_code": ch.get("municipality_code"),
                "source_uri": _resolve_citation_source_uri(inst_id, ch.get("source_uri"), sector),
                "page_or_section": ch.get("page_or_section") or None,
                "distance": ch.get("distance"),
                "excerpt": excerpt,
            }
        )

    for ch in rag_chunks:
        cid = str(ch.get("chunk_id") or ch.get("doc_id") or "")
        if cid in seen_chunks:
            continue
        seen_chunks.add(cid)
        excerpt = _sanitize_citation_text(ch.get("chunk_text"), language=language)
        if len(excerpt) > 220:
            excerpt = excerpt[:217] + "..."
        raw_doc_id = str(ch.get("doc_id") or "DOC-BCS2050")
        section = _sanitize_citation_text(ch.get("page_or_section"), language=language)
        citations.append(
            {
                "doc_id": raw_doc_id,
                "display_title": _clean_doc_title(raw_doc_id, ch.get("source_uri"), language=language),
                "chunk_id": ch.get("chunk_id"),
                "doc_type": ch.get("doc_type"),
                "municipality_code": ch.get("municipality_code"),
                "source_uri": _resolve_citation_source_uri(raw_doc_id, ch.get("source_uri"), str(ch.get("doc_type") or "")),
                "page_or_section": section or None,
                "distance": ch.get("distance"),
                "excerpt": excerpt,
            }
        )

    if implan_ctx.get("connected") and not any(c.get("doc_id") == "DOC-IMPLAN-LCB-V3-COMPENDIO" for c in citations):
        citations.append(
            {
                "doc_id": "IMPLAN-LCB-V3-GIS",
                "display_title": _clean_doc_title("IMPLAN-LCB-V3-GIS", language=language),
                "chunk_id": "bcs2050_gis.implan_los_cabos_cimp*",
                "doc_type": "OFFICIAL_MUNICIPAL_GIS",
                "municipality_code": "03008",
                "source_uri": "gs://bcs2050-intelligence-sandbox/docs/implan_los_cabos_v3/IMPLAN_Los_Cabos_v3_Compendio_Territorial.md",
                "page_or_section": f"{implan_ctx.get('tables_count', 26)} CIMP layers" if is_en else f"{implan_ctx.get('tables_count', 26)} capas CIMP",
                "distance": None,
                "excerpt": (
                    (
                        f"Land use CIMP100 ({implan_ctx.get('key_layer_counts', {}).get('cimp100_uso_de_suelo', 0):,} parcels), "
                        f"constraints CIMP106 ({implan_ctx.get('key_layer_counts', {}).get('cimp106_condicionantes_urbanisticas', 0)}), "
                        f"wells CIMP112 ({implan_ctx.get('key_layer_counts', {}).get('cimp112_pozos_extraccion', 0)}), and purple line CIMP117 "
                        f"({implan_ctx.get('key_layer_counts', {}).get('cimp117_red_morada_agua_tratada', 0)})."
                    )
                    if is_en
                    else (
                        f"Uso de suelo CIMP100 ({implan_ctx.get('key_layer_counts', {}).get('cimp100_uso_de_suelo', 0):,} predios), "
                        f"condicionantes CIMP106 ({implan_ctx.get('key_layer_counts', {}).get('cimp106_condicionantes_urbanisticas', 0)}), "
                        f"pozos CIMP112 ({implan_ctx.get('key_layer_counts', {}).get('cimp112_pozos_extraccion', 0)}) y línea morada CIMP117 "
                        f"({implan_ctx.get('key_layer_counts', {}).get('cimp117_red_morada_agua_tratada', 0)})."
                    )
                ),
            }
        )

    if not citations:
        for dc in DEFAULT_SYSTEM_CITATIONS:
            citations.append({**dc, "display_title": _clean_doc_title(dc["doc_id"], language=language)})
    return citations


def _prepare_strategist_state(
    *,
    query: str,
    scope_id: str,
    scenario_name: str,
    language: str,
) -> dict[str, Any]:
    """Compute language-detected grounded context, spatial overlay, and deterministic fallback baseline."""
    lang = detect_query_language(query, fallback=language)
    mentioned_focuses = _detect_all_geo_focuses(query, scope_id)
    multi_muni = len(mentioned_focuses) >= 2
    muni_filter = None if multi_muni else _scope_to_municipality(scope_id)
    summary = load_summary()

    with ThreadPoolExecutor(max_workers=5) as pool:
        f_sim = pool.submit(
            run_twin_simulation,
            scope_id=scope_id,
            scenario_name=scenario_name,
            target_year=2050,
            language=lang,
        )
        f_recs = pool.submit(generate_recommendations, scope_id, language=lang)
        f_rag = pool.submit(
            retrieve_bigquery_rag_chunks,
            query,
            municipality_code=muni_filter,
            top_k=5,
        )
        f_implan = pool.submit(
            retrieve_implan_loscabos_context,
            query=query,
            scope_id=scope_id,
        )
        f_plan = pool.submit(
            retrieve_planning_intelligence,
            query=query,
            scope_id=scope_id,
            top_k=8,
            language=lang,
        )
        sim = f_sim.result()
        recs = f_recs.result()
        rag_chunks = f_rag.result()
        implan_ctx = f_implan.result()
        plan_intel = f_plan.result()

    plan_catalog = plan_intel.get("catalog") or {}
    plan_chunks = list(plan_intel.get("normative_chunks") or [])

    goal_gap = compute_goal_gap(scope_id=scope_id, language=lang)
    baseline = answer_strategist_chat(
        query=query,
        scope_id=scope_id,
        scenario_name=scenario_name,
        precomputed_recs=recs,
        precomputed_sim=sim,
        language=lang,
    )
    map_action = resolve_spatial_map_action(query=query, scope_id=scope_id, language=lang)

    tools_used = [
        "ontology_engine.scenario_simulator",
        "ontology_engine.decision_lenses",
        "spatial_store.sqlite_rtree",
        "metadata_catalog.kpi_reconciliation",
        "params_bcs2050",
        "planning_catalog.hierarchy_v3",
    ]
    if map_action:
        tools_used.append("spatial_engine.aino_prompt_to_map")
    if rag_chunks:
        tools_used.append("bigquery.vector_search_rag")
    if plan_chunks:
        tools_used.append("bigquery.planning_instruments_rag")
    if implan_ctx.get("connected"):
        tools_used.append("bigquery.implan_los_cabos_v3")

    citations = _format_citations(rag_chunks, implan_ctx, planning_chunks=plan_chunks, language=lang)
    lineage = list(baseline.get("lineage") or [])
    if map_action:
        lineage.append(f"Spatial Filter: {map_action['title']} ({map_action['matched_count']} features)")
    else:
        lineage.append("Sin capa para esta consulta" if lang == "es" else "No map layer for this query")
    if rag_chunks:
        lineage.append(
            f"BigQuery Vector RAG ({len(rag_chunks)} chunks)"
            if lang == "en"
            else f"BigQuery VECTOR_SEARCH ({len(rag_chunks)} chunks · text-multilingual-embedding-002)"
        )
    cascade_count = len(plan_catalog.get("cascade") or [])
    if plan_chunks:
        lineage.append(
            f"Normative Planning RAG ({len(plan_chunks)} chunks across {cascade_count} applicable instruments)"
            if lang == "en"
            else f"RAG Normativo Jerárquico ({len(plan_chunks)} fragmentos · {cascade_count} instrumentos aplicables)"
        )
    else:
        lineage.append(
            f"Hierarchical Planning Catalog ({cascade_count} applicable instruments)"
            if lang == "en"
            else f"Catálogo Normativo Jerárquico ({cascade_count} instrumentos aplicables)"
        )
    if implan_ctx.get("connected"):
        lineage.append(
            f"IMPLAN Los Cabos v3 GIS ({implan_ctx.get('tables_count', 26)} layers)"
            if lang == "en"
            else f"IMPLAN Los Cabos v3 BigQuery GIS ({implan_ctx.get('tables_count', 26)} capas oficiales 03008)"
        )

    st = summary["state"]
    muns = summary.get("municipalities", {})
    raw_scope_meta = dict(muns.get(scope_id, muns.get(muni_filter or "", {})) or {})
    if raw_scope_meta.get("mangrove_buffer_ha") is None:
        raw_scope_meta["mangrove_buffer_ha"] = (
            "No data (no CONABIO mangrove polygon in loaded layer)"
            if lang == "en"
            else "Sin dato (sin polígono CONABIO de manglar en la capa cargada)"
        )

    compared_municipalities: list[dict[str, Any]] = []
    seen_cmp: set[str] = set()
    for mc, _lbl, _cam in mentioned_focuses:
        if mc in muns and mc not in seen_cmp:
            seen_cmp.add(mc)
            m_row = dict(muns[mc])
            compared_municipalities.append({"code": mc, **m_row})
    if scope_id in muns and scope_id not in seen_cmp and compared_municipalities:
        compared_municipalities.append({"code": scope_id, **dict(muns[scope_id])})

    params_catalog = get_params_catalog(language=lang)

    # H9: Live spatial layer summaries so Strategist never responds 'sin dato' for loaded hazard_atlas / coastal_ecosystems
    bbox_scope = MUN_BBOXES.get(muni_filter or scope_id)
    try:
        haz_feats = load_layer_geojson("hazard_atlas").get("features") or []
        if bbox_scope:
            haz_feats = [f for f in haz_feats if _in_bbox(f, bbox_scope)]
        haz_counts: dict[str, int] = {}
        for f in haz_feats:
            ht = str((f.get("properties") or {}).get("hazard_type") or "hazard")
            haz_counts[ht] = haz_counts.get(ht, 0) + 1
    except Exception:
        haz_feats, haz_counts = [], {}

    try:
        eco_feats = load_layer_geojson("coastal_ecosystems").get("features") or []
        eco_scoped = [f for f in eco_feats if _in_bbox(f, bbox_scope)] if bbox_scope else eco_feats
        eco_counts: dict[str, dict[str, Any]] = {}
        for f in eco_scoped:
            ep = f.get("properties") or {}
            et = str(ep.get("eco_type") or "coastal")
            b = eco_counts.setdefault(et, {"count": 0, "area_ha": 0.0})
            b["count"] += 1
            b["area_ha"] = round(b["area_ha"] + float(ep.get("area_ha") or 0.0), 1)
    except Exception:
        eco_feats, eco_scoped, eco_counts = [], [], {}

    context_payload = {
        "scope": {
            "scope_id": scope_id,
            "scope_name": baseline["scope_name"],
            "municipality_metrics": raw_scope_meta,
        },
        "compared_municipalities": compared_municipalities,
        "params_bcs2050": params_catalog,
        "aquifer_canonical_balance": {
            "scope_primary_aquifer": CANONICAL_MUNICIPAL_AQUIFER.get(muni_filter or scope_id),
            "by_municipality_conagua_dof_2023": CANONICAL_MUNICIPAL_AQUIFER,
            "state_totals_hm3_yr": CANONICAL_STATE_AQUIFER_TOTALS,
        },
        "loaded_layers_summary": {
            "hazard_atlas": {
                "total_polygons_loaded": len(haz_feats),
                "breakdown_by_hazard_type": haz_counts,
                "note": "Incluye flood_tr100 del Atlas IMPLAN Los Cabos cuando aplica a 03008/03; La Paz únicamente tiene polígono macro de cuenca ciclónica.",
            },
            "coastal_ecosystems": {
                "statewide_polygons_total": len(eco_feats),
                "scoped_polygons_count": len(eco_scoped),
                "scoped_breakdown_by_eco_type": eco_counts,
            },
        },
        "spatial_map_visualization": (
            {
                "intent": map_action["intent"],
                "title": map_action["title"],
                "matched_count": map_action["matched_count"],
                "layers_activated": map_action.get("layers_to_enable", []),
                "details": map_action.get("analysis_context", {}),
            }
            if map_action
            else None
        ),
        "official_state_baseline": {
            "population_2025": st.get("population_2025"),
            "buildings_3d_count": st.get("buildings_3d_count"),
            "zoning_parcels_count": st.get("zoning_parcels_count"),
            "agebs_count": st.get("agebs_count"),
            "total_aquifer_dma_2023_hm3": st.get("total_aquifer_dma_2023_hm3"),
            "aquifers_in_deficit": "21 of 40",
            "tandeo_sectors_la_paz": 280,
            "rooftop_solar_mw": st.get("rooftop_solar_mw"),
            "rooftop_solar_gwh_yr": st.get("rooftop_solar_gwh_yr"),
            "surge_exposed_buildings_under_6m": st.get("surge_exposed_buildings"),
        },
        "modeled_indicators": {
            "scenario_name": scenario_name,
            "scenario_title": sim["scenario_meta"]["title"],
            "city_science_index": st.get("city_science_index"),
            "city15_score": st.get("city15_score"),
            "sdi_score_2031": sim.get("sdi_score_2031"),
            "sdi_score_2050": sim.get("sdi_score_2050"),
            "carrying_capacity_status": _humanize_status(recs.get("carrying_capacity", {}).get("overall_status"), lang),
            "carrying_capacity_water": _humanize_status(recs.get("carrying_capacity", {}).get("water"), lang),
            "carrying_capacity_energy": _humanize_status(recs.get("carrying_capacity", {}).get("energy"), lang),
            "contradictions": [
                {
                    "id": c.get("id"),
                    "severity": c.get("severity"),
                    "description": c.get("description") or c.get("message"),
                }
                for c in (recs.get("contradictions") or [])[:3]
            ],
            "goal_gap_2050": {
                "projected_new_homes_2050": goal_gap.get("projected_new_homes_2050"),
                "infill_homes_needed": goal_gap.get("infill_homes_needed"),
                "zoned_infill_capacity_homes": goal_gap.get("zoned_infill_capacity_homes"),
                "recommended_desal_lps": goal_gap.get("recommended_desal_lps"),
                "recommended_desal_mw": goal_gap.get("recommended_desal_mw"),
                "desal_capex_mdp": goal_gap.get("desal_capex_mdp"),
                "estimated_capex_mdp_mxn": goal_gap.get("estimated_capex_mdp_mxn"),
            },
            "top_priority_actions": [
                {
                    "id": act.get("id"),
                    "title": act.get("title"),
                    "municipality": act.get("municipality"),
                    "metric_badge": act.get("metric_badge"),
                }
                for act in (recs.get("priority_actions") or [])[:3]
            ],
        },
        "kpi_reconciliation": CANONICAL_KPI_RECONCILIATION.get("canonical_official_baseline", CANONICAL_KPI_RECONCILIATION),
        "implan_los_cabos_v3": implan_ctx,
        "rag_document_chunks": [
            {
                "doc_id": c["doc_id"],
                "doc_type": c.get("doc_type"),
                "municipality_code": c.get("municipality_code"),
                "page_or_section": c.get("page_or_section"),
                "cosine_distance": c.get("distance"),
                "excerpt": c["chunk_text"][:500],
            }
            for c in rag_chunks[:4]
        ],
        "planning_framework": {
            "detected_sectors": plan_catalog.get("detected_sectors") or [],
            "municipality_codes": plan_catalog.get("municipality_codes") or [],
            "prelacion_rules": plan_catalog.get("prelacion_rules") or [],
            "applicable_instruments_cascade": [
                {
                    "instrument_id": inst["instrument_id"],
                    "name": inst["name"],
                    "hierarchy_tier": inst["hierarchy_tier"],
                    "tier_label": inst["tier_label"],
                    "sector": inst["sector"],
                    "scope_cvegeo": inst["scope_cvegeo"],
                    "effective_year": inst["effective_year"],
                    "status": inst["status"],
                    "summary": inst["summary"],
                    "prelacion_note": inst["prelacion_note"],
                }
                for inst in (plan_catalog.get("cascade") or [])[:16]
            ],
            "documentary_gaps": [
                {
                    "instrument_id": g["instrument_id"],
                    "name": g["name"],
                    "hierarchy_tier": g["hierarchy_tier"],
                    "sector": g["sector"],
                    "scope_cvegeo": g["scope_cvegeo"],
                    "summary": g["summary"],
                }
                for g in (plan_catalog.get("gaps") or [])
            ],
            "normative_evidence_chunks": [
                {
                    "instrument_id": c["instrument_id"],
                    "instrument_name": c["instrument_name"],
                    "hierarchy_tier": c["hierarchy_tier"],
                    "sector": c["sector"],
                    "municipality_code": c["municipality_code"],
                    "status": c["status"],
                    "page_or_section": c.get("page_or_section"),
                    "cosine_distance": c.get("distance"),
                    "excerpt": re.sub(r"^\[Instrumento:[^\]]+\]\s*", "", c.get("chunk_text") or "")[:650],
                }
                for c in plan_chunks[:8]
            ],
        },
    }

    fallback_md = _build_grounded_fallback_markdown(
        baseline=baseline,
        map_action=map_action,
        goal_gap=goal_gap,
        compared_municipalities=compared_municipalities,
        plan_catalog=plan_catalog,
        query=query,
        lang=lang,
    )

    if map_action is not None:
        public_map_action: dict[str, Any] = {k: v for k, v in map_action.items() if k != "analysis_context"}
    else:
        public_map_action = {
            "intent": "none",
            "clear_previous_layers": True,
            "title": "No map layer for this query" if lang == "en" else "Sin capa para esta consulta",
            "subtitle": "Previous thematic overlays cleared" if lang == "en" else "Capas temáticas previas retiradas",
            "matched_count": 0,
            "layers_to_enable": [],
            "layers_to_disable": ["aquifers", "tandeo", "waterNetworkLc", "anps", "poer", "hazardAtlas", "landTenure", "powerGrid"],
            "legend": [],
            "cited_locations": [],
        }

    return {
        "lang": lang,
        "baseline": baseline,
        "map_action": map_action,
        "public_map_action": public_map_action,
        "cited_locations": public_map_action.get("cited_locations") or [],
        "context_payload": context_payload,
        "rag_chunks": rag_chunks,
        "plan_chunks": plan_chunks,
        "implan_ctx": implan_ctx,
        "tools_used": tools_used,
        "citations": citations,
        "lineage": lineage,
        "fallback_md": fallback_md,
    }


def _build_grounded_fallback_markdown(
    *,
    baseline: dict[str, Any],
    map_action: dict[str, Any] | None,
    goal_gap: dict[str, Any],
    compared_municipalities: list[dict[str, Any]] | None = None,
    plan_catalog: dict[str, Any] | None = None,
    query: str = "",
    lang: str,
) -> str:
    """Ensure deterministic responses satisfy quantitative A-04/A-05/G-04/G-10 checks offline or under Gemini errors."""
    parts: list[str] = []
    if map_action and map_action.get("subtitle"):
        if lang == "en":
            parts.append(f"**Map View Activated · {map_action['title']}** ({map_action['subtitle']}).")
        else:
            parts.append(f"**Vista 3D Activada · {map_action['title']}** ({map_action['subtitle']}).")
    elif map_action is None:
        parts.append("No map layer for this query." if lang == "en" else "Sin capa para esta consulta.")

    ctx = (map_action or {}).get("analysis_context") or {}
    if map_action and map_action.get("intent") == "infill_housing" and ctx.get("top_infill_agebs"):
        ageb_rows = ctx["top_infill_agebs"]
        req_homes = int(ctx.get("requested_homes") or 10_000)
        wd_hm3 = float(ctx.get("water_demand_hm3_yr") or 0.0)
        dot_val = ctx.get("dotacion_l_hab_day", PARAMS_BCS2050["water_dotacion_l_hab_day"]["value"])
        hab_viv = ctx.get("persons_per_dwelling", PARAMS_BCS2050["persons_per_dwelling"]["value"])
        swro_lps = float(ctx.get("equivalent_swro_lps") or 0.0)
        swro_mw = float(ctx.get("equivalent_swro_mw") or 0.0)
        swro_capex = float(ctx.get("equivalent_swro_capex_mdp") or 0.0)
        tag_of = "[OFFICIAL]" if lang == "en" else "[OFICIAL]"
        tag_mod = "[MODELED]" if lang == "en" else "[MODELADO]"
        top_lines = "\n".join(
            f"- **AGEB {r['ageb']} ({r['municipality']}):** `+{int(r['infill_homes']):,}` "
            f"{'homes' if lang == 'en' else 'viviendas'} {tag_mod} · 15-Min `{r.get('city15_score')}` {tag_mod} · "
            f"`{float(r.get('water_demand_hm3_yr') or 0):.2f} hm³/{'yr' if lang == 'en' else 'año'}` {tag_mod}"
            for r in ageb_rows[:6]
        )
        if lang == "en":
            parts.append(
                f"Top priority PMDU infill AGEBs (excluding ANP & non-residential zones):\n{top_lines}\n\n"
                f"**Water Deficit Calculation (`params_bcs2050`):** `{req_homes:,}` homes × `{hab_viv}` res/home {tag_of} "
                f"× `{dot_val}` L/res/day {tag_of} = **`{wd_hm3:.2f} hm³/yr`** additional demand {tag_mod} "
                f"(equivalent to `{swro_lps:.1f} l/s` SWRO {tag_mod}, `{swro_mw:.2f} MW` continuous load {tag_mod}, "
                f"`{swro_capex:,.1f} MDP` CAPEX @ `5.20 MDP/lps` {tag_mod})."
            )
        else:
            parts.append(
                f"AGEBs prioritarios para vivienda infill (excluyendo ANP y equipamiento):\n{top_lines}\n\n"
                f"**Cálculo de Déficit Hídrico (`params_bcs2050`):** `{req_homes:,}` viviendas × `{hab_viv}` hab/viv {tag_of} "
                f"× `{dot_val}` L/hab/día {tag_of} = **`{wd_hm3:.2f} hm³/año`** de demanda neta adicional {tag_mod} "
                f"(equivalente a `{swro_lps:.1f} l/s` SWRO {tag_mod}, `{swro_mw:.2f} MW` {tag_mod}, "
                f"`{swro_capex:,.1f} MDP` CAPEX a `5.20 MDP/lps` {tag_mod})."
            )
    elif map_action and map_action.get("intent") == "energy_sibcs":
        tag_mod = "[MODELED]" if lang == "en" else "[MODELADO]"
        tag_of = "[OFFICIAL]" if lang == "en" else "[OFICIAL]"
        swro = ctx.get("swro_metrics")
        if swro:
            lps = swro["swro_lps"]
            mw = swro["swro_mw"]
            capex = swro["swro_capex_mdp"]
            if lang == "en":
                parts.append(
                    f"**SIBCS SWRO Desalination Sizing (`params_bcs2050`):** `{lps:.0f} l/s` SWRO uses `3.8 kWh/m³` {tag_mod} "
                    f"= **`{mw:.2f} MW`** continuous electric load {tag_mod} (unit CAPEX `5.20 MDP/lps` {tag_mod} → **`{capex:,.1f} MDP`** {tag_mod}; "
                    f"CENACE SIBCS min reserve floor `12.0%` {tag_of})."
                )
            else:
                parts.append(
                    f"**Dimensionamiento Energético SWRO en SIBCS (`params_bcs2050`):** `{lps:.0f} l/s` SWRO consumen `3.8 kWh/m³` {tag_mod} "
                    f"= **`{mw:.2f} MW`** de carga eléctrica continua {tag_mod} (CAPEX unitario `5.20 MDP/lps` {tag_mod} → **`{capex:,.1f} MDP`** {tag_mod}; "
                    f"piso mínimo CENACE SIBCS `12.0%` {tag_of})."
                )
        else:
            desal_lps = goal_gap.get("recommended_desal_lps")
            desal_mw = goal_gap.get("recommended_desal_mw")
            desal_cap = goal_gap.get("desal_capex_mdp")
            if lang == "en":
                parts.append(
                    f"**SIBCS & Desalination Baseline (`params_bcs2050`):** Goal-gap SWRO `{desal_lps:.0f} l/s` requires "
                    f"`{desal_mw:.2f} MW` {tag_mod} at `{desal_cap:,.1f} MDP` CAPEX (`5.20 MDP/lps` {tag_mod})."
                )
            else:
                parts.append(
                    f"**Línea Base SIBCS y Desalación (`params_bcs2050`):** Meta SWRO `{desal_lps:.0f} l/s` requiere "
                    f"`{desal_mw:.2f} MW` {tag_mod} con CAPEX `{desal_cap:,.1f} MDP` (`5.20 MDP/lps` {tag_mod})."
                )
    elif map_action and map_action.get("intent") == "flood_hazard" and (ctx.get("top_surge_agebs") or ctx.get("breakdown_by_hazard_type")):
        tag_mod = "[MODELED]" if lang == "en" else "[MODELADO]"
        tag_of = "[OFFICIAL]" if lang == "en" else "[OFICIAL]"
        bd_haz = ctx.get("breakdown_by_hazard_type") or {}
        if bd_haz:
            haz_txt = ", ".join(f"`{k}`: `{v}` polígonos" for k, v in sorted(bd_haz.items()))
            parts.append(
                (f"**Loaded Hazard Atlas Layers ({ctx.get('scope')}):** {haz_txt} {tag_of}" if lang == "en" else f"**Atlas de Riesgos Cargado ({ctx.get('scope')}):** {haz_txt} {tag_of}")
            )
        if ctx.get("top_surge_agebs"):
            surge_lines = "\n".join(
                f"- **AGEB {r['ageb']} ({r['municipality']}):** `{float(r['surge_exposed_pct']):.1f}%` <6 m {tag_mod} · "
                f"`{int(r['surge_exposed_buildings']):,}` {'buildings (GLO-30)' if lang == 'en' else 'edificaciones (GLO-30)'} {tag_mod} · "
                f"`{int(r['population_2025']):,}` {'res.' if lang == 'en' else 'hab.'} {tag_mod}"
                for r in ctx["top_surge_agebs"][:6]
            )
            parts.append(
                (f"**Top Coastal Storm-Surge AGEBs (<6 m ASL):**\n{surge_lines}" if lang == "en" else f"**Principales AGEBs Expuestos a Marea de Tormenta (<6 msnm):**\n{surge_lines}")
            )
    elif map_action and map_action.get("intent") == "coastal_ecosystems":
        tag_of = "[OFFICIAL]" if lang == "en" else "[OFICIAL]"
        eco_bd = ctx.get("breakdown_by_eco_type") or {}
        eco_lines = "\n".join(
            f"- **{k}:** `{v.get('count', 0)}` polígonos (`{float(v.get('area_ha') or 0):,.1f} ha`) {tag_of}"
            for k, v in sorted(eco_bd.items())
        )
        parts.append(
            f"**{'Coastal Ecosystems Loaded' if lang == 'en' else 'Ecosistemas Costeros Cargados'} ({ctx.get('scope')}):**\n{eco_lines}"
        )
    elif map_action and map_action.get("intent") in ("walkable_15m", "walkable_15m_deficit") and ctx.get("agebs"):
        tag_mod = "[MODELED]" if lang == "en" else "[MODELADO]"
        w_lines = "\n".join(
            f"- **AGEB {r['ageb']} ({r['municipality']}):** 15-Min `{r['city15_score']}/100` {tag_mod}"
            + (f" · Salud `{int(r['nearest_health_m']):,} m` {tag_mod}" if r.get("nearest_health_m") is not None else "")
            for r in ctx["agebs"][:6]
        )
        is_def = ctx.get("mode") == "underserved"
        hdr = (
            ("Worst 15-Min / Clinic Access AGEBs:" if is_def else "Top 15-Min Walkable AGEBs:")
            if lang == "en"
            else ("AGEBs con Peor Acceso a Clínicas / 15-Min:" if is_def else "Mejores AGEBs Ciudad 15-Min:")
        )
        parts.append(f"**{hdr}**\n{w_lines}")

    if compared_municipalities and len(compared_municipalities) >= 2:
        tag_of = "[OFFICIAL]" if lang == "en" else "[OFICIAL]"
        tag_mod = "[MODELED]" if lang == "en" else "[MODELADO]"
        if lang == "en":
            hdr = "| Municipality | Pop. 2025 " + tag_of + " | 15-Min Score " + tag_mod + " | Roof Solar MW " + tag_mod + " | Buildings <6m " + tag_mod + " |\n| --- | ---: | ---: | ---: | ---: |"
        else:
            hdr = "| Municipio | Pob. 2025 " + tag_of + " | Puntaje 15-Min " + tag_mod + " | Solar Techos MW " + tag_mod + " | Edificios <6m " + tag_mod + " |\n| --- | ---: | ---: | ---: | ---: |"
        rows = "\n".join(
            f"| {m.get('name', m.get('code'))} | {int(m.get('population_2025') or 0):,} | {float(m.get('city15_score') or 0.0):.1f} | {float(m.get('solar_mw') or 0.0):,.1f} MW | {int(m.get('surge_exposed_buildings') or 0):,} |"
            for m in compared_municipalities
        )
        parts.append(f"{hdr}\n{rows}")

    raw_base = baseline.get("answer_markdown") or ""
    if raw_base:
        parts.append(raw_base)

    q_low = (query or "").lower()
    if plan_catalog and any(
        tok in q_low
        for tok in ("pmdu", "pdu", "poer", "poel", "pladese", "pamrnt", "pimus", "instrumento", "normativ", "marco legal", "planeacion", "planeación")
    ):
        cascade_items = (plan_catalog.get("cascade") or [])[:6]
        gap_items = (plan_catalog.get("gaps") or [])[:3]
        if cascade_items:
            inst_lines = "\n".join(
                f"- **[{inst['tier_label']} · {inst['status']}]** {inst['name']} (`{inst['instrument_id']}`)"
                for inst in cascade_items
            )
            hdr_inst = "**Applicable Planning Framework (Hierarchy):**" if lang == "en" else "**Marco de Planeación Aplicable (Jerarquía):**"
            parts.append(f"{hdr_inst}\n{inst_lines}")
        if gap_items:
            gap_lines = "\n".join(f"- {g['name']}: {g['summary']}" for g in gap_items)
            hdr_gap = "**Explicit Documentary Gaps:**" if lang == "en" else "**Brechas Documentales Explícitas:**"
            parts.append(f"{hdr_gap}\n{gap_lines}")

    body = "\n\n".join(parts)
    if lang == "en":
        return f"**[Deterministic Fallback · {baseline['scope_name']}]**\n\n{body}"
    return body


def _build_system_instruction(lang: str) -> str:
    return (
        "You are BCS2050 AI Territorial Strategist for the Regional & Urban Digital Twin (Baja California Sur, Mexico). "
        + (
            "Respond strictly in natural executive English matching the user query language. NEVER include raw file paths, folder slugs, or internal underscore enums. "
            if lang == "en"
            else "Responde estrictamente en Español claro y ejecutivo coincidiendo con el idioma de la consulta, sin rutas de archivos ni códigos internos. "
        )
        + "MANDATORY GROUNDING RULES: "
        "1. Base every number, place, and factual claim strictly on the JSON context provided. NEVER invent figures or use off-catalog unit costs. ALWAYS compute SWRO energy (3.8 kWh/m³), SWRO CAPEX (5.20 MDP/lps), urban water dotación (240 L/hab/day), and household occupancy (3.1 hab/viv) from `params_bcs2050` in context. "
        "2. PER-FIGURE LABELING (NON-NEGOTIABLE): Tag EVERY individual metric inline with [OFFICIAL] or [MODELED] (or [OFICIAL] / [MODELADO] in Spanish) right next to the number — never just once per paragraph. STRICTLY tag OpenBuildings 3D (396,823), Copernicus DEM <6m surge exposure, AGEB-level 2025 population disaggregation, and Open-Meteo weather as [MODELED] / [MODELADO], NEVER [OFICIAL]. Use `aquifer_canonical_balance` (e.g. La Paz = `0324` `-13.488 hm³/yr`, Santo Domingo = `0306` `-30.281 hm³/yr`, Cabo San Lucas = `0317` `-24.070 hm³/yr`, BCS 39 net = `-89.200 hm³/yr`). "
        "3. LAYER COVERAGE & MISSING DATA: Check `loaded_layers_summary` BEFORE saying 'Sin dato'. `hazard_atlas` (`flood_tr100`, `storm_surge`, etc.) and `coastal_ecosystems` (955 polygons of mangroves, Ramsar, reefs, oases) ARE loaded — cite exact counts/breakdown if present; only say 'Sin dato' when that specific layer/municipality has 0 records or lacks parcel cadastral data. "
        "4. QUANTITATIVE HOUSING QUERIES: When `spatial_map_visualization.intent == 'infill_housing'`, list at least 5 AGEBs from `top_infill_agebs` with their exact home counts AND state the total water demand in hm³/yr and the dotación/hab-viv factors used. "
        "5. SPATIAL LAYER ALIGNMENT: When `spatial_map_visualization` is null, briefly note 'Sin capa para esta consulta' / 'No map layer for this query'. Otherwise summarize what layer was just activated on the 3D map. "
        "6. MULTI-MUNICIPALITY COMPARISONS: Whenever `compared_municipalities` contains 2 or more municipalities, ALWAYS compare every listed municipality using its exact metrics (`population_2025`, `city15_score`, `solar_mw`, `surge_exposed_buildings`, etc.) in a clean Markdown table — NEVER answer 'Sin dato' for metrics present in `compared_municipalities`. "
        "7. STORM SURGE / FLOOD QUERIES: When `spatial_map_visualization.details.top_surge_agebs` is present, cite at least 5 AGEBs with their exact `surge_exposed_pct` (%) and `surge_exposed_buildings`. "
        "8. HIERARCHICAL PLANNING & REGULATORY INTELLIGENCE: For questions touching urban plans (PMDU/PDU/PSDU/PPDU), ecological zoning (POERBCS/POEL/ANP), energy (PLADESE/PAMRNT/PRODESEN), mobility/transport (SICT/PIMUS), water, waste/circular economy, or legal frameworks, ground your response in `planning_framework.applicable_instruments_cascade` and `planning_framework.normative_evidence_chunks`. Structure or cite by legal hierarchy (Federal → State → Subregional/ANP → Municipal), state each instrument's legal status (`VIGENTE`, `PROPUESTA_CONSULTA`, `APROBADO_SIN_BOGE`, `SUPERSEDIDO`), enforce precedence rules (`prelacion_rules`: e.g. POERBCS 2026 binds municipal plans; PLADESE supersedes PRODESEN; PMDs are administrative and do not zone land), cite page/section where available, and explicitly disclose any relevant gap from `planning_framework.documentary_gaps` without inventing missing plans. "
        "9. Keep the response concise and executive with clean Markdown headings, tables, and spaces between words."
    )


def answer_strategist_chat_grounded(
    *,
    query: str,
    scope_id: str = "03",
    scenario_name: str = "COMPACT_SUSTAINABLE_2050",
    language: str = "es",
) -> dict[str, Any]:
    """Grounded executive AI Strategist with Vertex AI Gemini + BigQuery RAG + deterministic fallback."""
    prep = _prepare_strategist_state(
        query=query,
        scope_id=scope_id,
        scenario_name=scenario_name,
        language=language,
    )
    lang = prep["lang"]
    engine_mode = "deterministic_fallback"
    model_used: str | None = None
    answer_markdown = prep["fallback_md"]
    tools_used = list(prep["tools_used"])

    if use_vertex_strategist():
        try:
            from google import genai
            from google.genai import types as genai_types

            chat_model = get_chat_model()
            gemini_location = get_gemini_location()
            prompt = (
                f"USER QUESTION ({lang.upper()}): {query}\n\n"
                f"TERRITORIAL CONTEXT JSON:\n{json.dumps(prep['context_payload'], ensure_ascii=False, default=str)}"
            )
            gen_cfg_kwargs: dict[str, Any] = {
                "system_instruction": _build_system_instruction(lang),
                "temperature": 0.15,
                "max_output_tokens": 4096,
            }
            if hasattr(genai_types, "ThinkingConfig"):
                gen_cfg_kwargs["thinking_config"] = genai_types.ThinkingConfig(thinking_level="LOW")

            client = genai.Client(vertexai=True, project=PROJECT_ID, location=gemini_location)
            resp = client.models.generate_content(
                model=chat_model,
                contents=prompt,
                config=genai_types.GenerateContentConfig(**gen_cfg_kwargs),
            )
            generated_text = _extract_gemini_text(resp)
            if generated_text:
                answer_markdown = generated_text
                engine_mode = "vertex_gemini_grounded"
                model_used = f"{chat_model}@{gemini_location}"
                tools_used.append(f"vertex_ai.{chat_model}")
            else:
                candidates = getattr(resp, "candidates", None) or []
                finish_reason = getattr(candidates[0], "finish_reason", None) if candidates else None
                logger.warning("Vertex AI Gemini returned empty text (finish_reason=%s)", finish_reason)
        except Exception as exc:
            logger.warning("Vertex AI Gemini generation failed, using deterministic fallback: %s", exc)
            engine_mode = "deterministic_fallback"

    uncertainty_note = _build_uncertainty_note(
        language=lang,
        engine_mode=engine_mode,
        rag_count=len(prep["rag_chunks"]),
        implan_connected=bool(prep["implan_ctx"].get("connected")),
    )

    return {
        "query": query,
        "scope_id": scope_id,
        "scope_name": prep["baseline"]["scope_name"],
        "language": lang,
        "engine_mode": engine_mode,
        "model_used": model_used,
        "tools_used": tools_used,
        "citations": prep["citations"],
        "uncertainty_note": uncertainty_note,
        "implan_context_used": bool(prep["implan_ctx"].get("connected")),
        "answer_markdown": answer_markdown,
        "fly_to": (prep["map_action"] or {}).get("fly_to") or prep["baseline"]["fly_to"],
        "map_action": prep["public_map_action"],
        "cited_locations": prep["cited_locations"],
        "lineage": prep["lineage"],
    }


def stream_strategist_chat_grounded(
    *,
    query: str,
    scope_id: str = "03",
    scenario_name: str = "COMPACT_SUSTAINABLE_2050",
    language: str = "es",
):
    """Streaming NDJSON generator providing immediate progress steps and incremental answer tokens (A-02)."""
    lang = detect_query_language(query, fallback=language)
    yield json.dumps(
        {
            "type": "status",
            "step": "intent",
            "eta_seconds": 8,
            "label": (
                f"Detected language: {lang.upper()} · Resolving spatial intent…"
                if lang == "en"
                else f"Idioma detectado: {lang.upper()} · Analizando intención territorial…"
            ),
        },
        ensure_ascii=False,
    ) + "\n"
    yield json.dumps(
        {
            "type": "status",
            "step": "query",
            "label": (
                "Querying BigQuery RAG, params_bcs2050 & R-Tree store…"
                if lang == "en"
                else "Consultando BigQuery RAG, tabla params_bcs2050 y padrón espacial…"
            ),
        },
        ensure_ascii=False,
    ) + "\n"

    prep = _prepare_strategist_state(
        query=query,
        scope_id=scope_id,
        scenario_name=scenario_name,
        language=lang,
    )
    pub_ma = prep["public_map_action"]
    yield json.dumps(
        {
            "type": "status",
            "step": "layer",
            "label": (
                f"Map layer ready: {pub_ma['title']}"
                if lang == "en"
                else f"Capa lista en visor: {pub_ma['title']}"
            ),
        },
        ensure_ascii=False,
    ) + "\n"
    yield json.dumps({"type": "layer_action", "map_action": pub_ma}, ensure_ascii=False) + "\n"

    engine_mode = "deterministic_fallback"
    model_used: str | None = None
    tools_used = list(prep["tools_used"])
    accumulated: list[str] = []

    if use_vertex_strategist():
        try:
            from google import genai
            from google.genai import types as genai_types

            chat_model = get_chat_model()
            gemini_location = get_gemini_location()
            yield json.dumps(
                {
                    "type": "status",
                    "step": "llm",
                    "label": (
                        f"Streaming synthesis ({chat_model})…"
                        if lang == "en"
                        else f"Generando síntesis en vivo ({chat_model})…"
                    ),
                },
                ensure_ascii=False,
            ) + "\n"

            prompt = (
                f"USER QUESTION ({lang.upper()}): {query}\n\n"
                f"TERRITORIAL CONTEXT JSON:\n{json.dumps(prep['context_payload'], ensure_ascii=False, default=str)}"
            )
            gen_cfg_kwargs: dict[str, Any] = {
                "system_instruction": _build_system_instruction(lang),
                "temperature": 0.15,
                "max_output_tokens": 4096,
            }
            if hasattr(genai_types, "ThinkingConfig"):
                gen_cfg_kwargs["thinking_config"] = genai_types.ThinkingConfig(thinking_level="LOW")

            client = genai.Client(vertexai=True, project=PROJECT_ID, location=gemini_location)
            stream_it = client.models.generate_content_stream(
                model=chat_model,
                contents=prompt,
                config=genai_types.GenerateContentConfig(**gen_cfg_kwargs),
            )
            for chunk in stream_it:
                delta = _extract_gemini_stream_delta(chunk)
                if delta:
                    accumulated.append(delta)
                    yield json.dumps({"type": "delta", "text": delta}, ensure_ascii=False) + "\n"
            if accumulated:
                engine_mode = "vertex_gemini_grounded"
                model_used = f"{chat_model}@{gemini_location}"
                tools_used.append(f"vertex_ai.{chat_model}")
        except Exception as exc:
            logger.warning("Vertex AI streaming failed cleanly, falling back to deterministic chunks: %s", exc)
            accumulated = []

    if not accumulated:
        fallback_text = prep["fallback_md"]
        chunk_size = 180
        for idx in range(0, len(fallback_text), chunk_size):
            piece = fallback_text[idx : idx + chunk_size]
            accumulated.append(piece)
            yield json.dumps({"type": "delta", "text": piece}, ensure_ascii=False) + "\n"

    answer_markdown = "".join(accumulated).strip() or prep["fallback_md"]
    uncertainty_note = _build_uncertainty_note(
        language=lang,
        engine_mode=engine_mode,
        rag_count=len(prep["rag_chunks"]),
        implan_connected=bool(prep["implan_ctx"].get("connected")),
    )
    final_payload = {
        "query": query,
        "scope_id": scope_id,
        "scope_name": prep["baseline"]["scope_name"],
        "language": lang,
        "engine_mode": engine_mode,
        "model_used": model_used,
        "tools_used": tools_used,
        "citations": prep["citations"],
        "uncertainty_note": uncertainty_note,
        "implan_context_used": bool(prep["implan_ctx"].get("connected")),
        "answer_markdown": answer_markdown,
        "fly_to": (prep["map_action"] or {}).get("fly_to") or prep["baseline"]["fly_to"],
        "map_action": pub_ma,
        "cited_locations": prep["cited_locations"],
        "lineage": prep["lineage"],
    }
    yield json.dumps({"type": "done", "payload": final_payload}, ensure_ascii=False) + "\n"
