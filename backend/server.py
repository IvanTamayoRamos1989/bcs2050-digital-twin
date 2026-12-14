"""FastAPI Enterprise Gateway for the BCS2050 State-of-the-Art Digital Twin."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.cad_bim_bridge import (
    CORRIDOR_PRESETS,
    export_civil3d_dxf,
    export_iso19650_bim_package,
    export_unreal_cesium_manifest,
    export_wavefront_obj3d,
    get_cinematic_flythrough_tours,
    resolve_export_bbox,
)
from backend.config import (
    FRONTEND_DIST_DIR,
    enable_realtime_traffic,
    get_3dtiles_tileset_url,
    get_allowed_origins,
    get_planner_api_tokens,
    get_public_client_config,
    get_runtime_capabilities,
    require_auth_for_exports,
)
from backend.ai_strategist import answer_strategist_chat_grounded, stream_strategist_chat_grounded
from backend.domain_calculators import (
    calculate_water_demand_synthetic,
    compare_municipal_investments,
    compute_clinic_access_comparison,
)
from backend.evidence_contract import (
    CASE_STORE,
    TASK_TELEMETRY,
    build_validation_report,
    get_geographic_coverage,
    get_release_manifest,
)
from backend.gis_qa_service import export_analytical_selection
from backend.live_feeds import get_live_telemetry_summary
from backend.realtime_traffic import REALTIME_TRAFFIC_HUB
from backend.metadata_catalog import (
    CANONICAL_KPI_RECONCILIATION,
    LABEL_CLASSIFICATION_RULE,
    build_iso19115_metadata_catalog,
)
from backend.normative_matrix import (
    evaluate_pre_dictamen,
    get_normative_matrix_catalog,
    render_pre_dictamen_html,
)
from backend.ogc_api import router as ogc_router
from backend.params_bcs2050 import CANONICAL_STATE_AQUIFER_TOTALS, get_params_catalog
from backend.planning_catalog import get_applicable_instruments, retrieve_instruments_by_jurisdiction_and_date
from backend.h3_engine import export_h3_grid, get_h3_cell_detail, get_h3_grid, warmup_h3_hierarchy_async
from backend.participation import (
    create_citizen_pin,
    get_governance_summary,
    list_citizen_pins,
    moderate_citizen_pin,
)
from backend.scenario_lab import build_scenario_brief_export, optimize_feasible_scenarios
from backend.security import SecurityAndRateLimitMiddleware, resolve_access_scope
from backend.sensorthings import get_pilot_schemas_catalog, router as sensorthings_router
from backend.simulation_bridge import (
    compare_twin_scenarios,
    compute_goal_gap,
    generate_recommendations,
    get_architecture_catalog,
    list_best_practice_playbooks,
    run_twin_simulation,
)
from backend.spatial_store import (
    LAYER_FILES,
    SPATIAL_STORE,
    ensure_spatial_data_ready,
    load_layer_geojson,
    load_summary,
)


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    ensure_spatial_data_ready()
    warmup_h3_hierarchy_async()
    if enable_realtime_traffic():
        REALTIME_TRAFFIC_HUB.start()
    yield
    if enable_realtime_traffic():
        REALTIME_TRAFFIC_HUB.stop()


_ENABLE_API_DOCS = os.environ.get("BCS2050_ENABLE_API_DOCS", "false").strip().lower() in {"1", "true", "yes"}

app = FastAPI(
    title="BCS2050 Regional & Urban Digital Twin API",
    version="2.0.0",
    description="BCS2050 Regional & Urban Digital Twin API for Baja California Sur",
    lifespan=_lifespan,
    docs_url="/docs" if _ENABLE_API_DOCS else None,
    redoc_url="/redoc" if _ENABLE_API_DOCS else None,
    openapi_url="/openapi.json" if _ENABLE_API_DOCS else None,
)

# Register security/rate-limit and gzip middlewares before CORSMiddleware so CORSMiddleware wraps outermost
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(SecurityAndRateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Prefer", "X-BCS-Planner-Token"],
)


class InspectRequest(BaseModel):
    lon: float
    lat: float
    building_pk: int | None = None
    ageb_cvegeo: str | None = None


class PreDictamenRequest(BaseModel):
    lon: float
    lat: float
    building_pk: int | None = None
    ageb_cvegeo: str | None = None
    proyecto_nombre: str = Field(default="Proyecto Urbano Municipal", max_length=160)
    uso_propuesto: str = Field(default="habitacional", pattern="^(habitacional|mixto|comercial|turistico|equipamiento|industrial)$")
    superficie_predio_m2: float = Field(default=300.0, gt=10.0, le=5_000_000.0)
    superficie_desplante_m2: float = Field(default=180.0, gt=0.0, le=5_000_000.0)
    superficie_construccion_m2: float = Field(default=360.0, gt=0.0, le=10_000_000.0)
    niveles_propuestos: int = Field(default=2, ge=1, le=30)
    viviendas_propuestas: int = Field(default=2, ge=0, le=20_000)
    language: str = Field(default="es", pattern="^(es|en)$")


class SimulateRequest(BaseModel):
    scope_id: str = "03"
    scenario_name: str = "COMPACT_SUSTAINABLE_2050"
    target_year: int = Field(default=2050, ge=2025, le=2050)
    custom_levers: dict[str, Any] | None = None
    enforce_data_limits: bool = False
    playbook_id: str | None = None
    language: str = Field(default="es", pattern="^(es|en)$")


class OptimizeScenarioRequest(BaseModel):
    scope_id: str = "03"
    objective: str = Field(default="balanced_sdi", pattern="^(balanced_sdi|max_water|low_capex)$")
    language: str = Field(default="es", pattern="^(es|en)$")


class ExportBriefRequest(BaseModel):
    scope_id: str = "03"
    scenario_name: str = "COMPACT_SUSTAINABLE_2050"
    target_year: int = Field(default=2050, ge=2025, le=2050)
    custom_levers: dict[str, Any] | None = None
    enforce_data_limits: bool = True
    playbook_id: str | None = None
    format: str = Field(default="markdown", pattern="^(markdown|json)$")
    language: str = Field(default="es", pattern="^(es|en)$")


class GoalGapRequest(BaseModel):
    scope_id: str = "03"
    target_city15_score: float = Field(default=88.0, ge=40.0, le=99.0)
    target_infill_share_pct: float = Field(default=68.0, ge=10.0, le=95.0)
    target_ptar_reuse_pct: float = Field(default=72.0, ge=10.0, le=95.0)
    target_rooftop_solar_pct: float = Field(default=38.0, ge=5.0, le=90.0)
    target_suds_coverage_pct: float = Field(default=85.0, ge=10.0, le=100.0)
    language: str = Field(default="es", pattern="^(es|en)$")


class ChatRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    scope_id: str = "03"
    scenario_name: str = "COMPACT_SUSTAINABLE_2050"
    language: str = Field(default="es", pattern="^(es|en)$")
    active_analysis_id: str | None = None
    selected_feature_context: dict[str, Any] | None = None


class WaterDemandToolRequest(BaseModel):
    dwellings: float | None = Field(default=None, gt=0)
    persons_per_dwelling: float | None = Field(default=3.1, gt=0)
    liters_per_person_day: float | None = Field(default=240.0, gt=0)
    loss_pct_on_supply: float | None = Field(default=30.0, ge=0.0, lt=95.0)
    days_per_year: int = Field(default=365, ge=1, le=366)
    is_synthetic_assumption: bool = True


class InvestmentsCompareRequest(BaseModel):
    alternatives: list[dict[str, Any]]
    discount_rate: float = Field(default=0.10, ge=0.0, le=0.35)
    horizon_years: int = Field(default=25, ge=1, le=60)


class DecisionCaseRequest(BaseModel):
    case_id: str | None = None
    title: str = Field(min_length=2, max_length=160)
    question: str = Field(min_length=2, max_length=2000)
    scope_id: str = "03"
    geography_ids: list[str] | None = None
    scenario_id: str = "BAU_TENDENCIAL"
    analysis_id: str | None = None
    project_assumptions: dict[str, Any] | None = None
    verified_facts: list[dict[str, Any]] | None = None
    alternatives: list[dict[str, Any]] | None = None
    unresolved_items: list[dict[str, Any]] | None = None
    responsible_actors: list[str] | None = None
    next_actions: list[str] | None = None
    conclusion: str = ""
    review_state: str = Field(default="draft", pattern="^(draft|reviewed|issued)$")


class CloseCaseItemRequest(BaseModel):
    item_index: int = Field(ge=0)
    evidence_ref: str = Field(min_length=2, max_length=400)


class RestoreCasesRequest(BaseModel):
    snapshot: dict[str, Any]


class CitizenPinCreateRequest(BaseModel):
    lon: float
    lat: float
    category: str = Field(min_length=2, max_length=40)
    title: str = Field(min_length=3, max_length=140)
    comment: str = Field(min_length=10, max_length=700)
    pmdu_period: str = Field(default="PMDU-LPZ-2026", min_length=3, max_length=40)
    author_alias: str | None = Field(default="Ciudadano BCS", max_length=60)


class CitizenPinModerateRequest(BaseModel):
    action: str = Field(pattern="^(approve|reject)$")
    moderator_note: str = Field(default="", max_length=240)


@app.get("/api/twin/health")
def twin_health() -> dict[str, Any]:
    summary = load_summary()
    sqlite_ok = True
    try:
        cnt_check = len(
            SPATIAL_STORE.query_buildings(minx=-110.33, miny=24.13, maxx=-110.30, maxy=24.16, limit=5)
        )
        sqlite_ok = cnt_check > 0
    except Exception:
        sqlite_ok = False
    tokens_ok = bool(get_planner_api_tokens())
    auth_req = require_auth_for_exports()
    return {
        "status": "ok" if sqlite_ok else "degraded",
        "service": "bcs2050-digital-twin",
        "buildings_3d_indexed": summary["state"]["buildings_3d_count"],
        "zoning_parcels_indexed": summary["state"]["zoning_parcels_count"],
        "agebs_enriched": summary["state"]["agebs_count"],
        "checks": {
            "sqlite_rtree_readable": sqlite_ok,
            "geojson_layers_count": len(LAYER_FILES),
            "planner_rbac_tokens_configured": tokens_ok,
            "planner_rbac_mode": (
                "enforced" if (auth_req and tokens_ok) else ("locked_no_tokens_configured" if auth_req else "disabled")
            ),
            "swagger_docs_exposed": _ENABLE_API_DOCS,
        },
        "capabilities": get_runtime_capabilities(),
    }


@app.get("/api/twin/overview")
def twin_overview() -> dict[str, Any]:
    summary = load_summary()
    state = {
        **summary["state"],
        "population_2020": CANONICAL_KPI_RECONCILIATION["state"]["population_inegi_2020_official"],
        "population_inegi_2020_official": CANONICAL_KPI_RECONCILIATION["state"]["population_inegi_2020_official"],
        "population_2020_urban_agebs": CANONICAL_KPI_RECONCILIATION["state"]["population_2020_urban_agebs"],
        "aquifers_bcs_official_count": CANONICAL_KPI_RECONCILIATION["state"]["aquifers_bcs_official_count"],
        "aquifers_bcs_no_availability_count": CANONICAL_KPI_RECONCILIATION["state"]["aquifers_bcs_no_availability_count"],
        "aquifers_strict_deficit_count": CANONICAL_KPI_RECONCILIATION["state"]["aquifers_strict_deficit_count"],
        "total_aquifer_dma_2023_hm3": CANONICAL_STATE_AQUIFER_TOTALS["bcs_39_net_dma_hm3"],
        "aquifer_dma_40_incl_0228_hm3": CANONICAL_STATE_AQUIFER_TOTALS["polygons_40_incl_0228_hm3"],
        "aquifer_deficit_21_sum_hm3": CANONICAL_STATE_AQUIFER_TOTALS["bcs_21_deficit_sum_hm3"],
    }
    muns_out: dict[str, Any] = {}
    mun_reconcile = CANONICAL_KPI_RECONCILIATION["municipalities"]
    for code, mdata in summary.get("municipalities", {}).items():
        rec = mun_reconcile.get(code) or {}
        off_2020 = rec.get("population_inegi_2020_official", mdata.get("population_2020"))
        muns_out[code] = {
            **mdata,
            "population_2020": off_2020,
            "population_inegi_2020_official": off_2020,
            "population_2020_urban_agebs": mdata.get("population_2020"),
        }
    return {
        **summary,
        "state": state,
        "municipalities": muns_out,
        "canonical_kpis": CANONICAL_KPI_RECONCILIATION,
        "label_rule": LABEL_CLASSIFICATION_RULE,
        "capabilities": get_runtime_capabilities(),
        "layers_available": sorted(LAYER_FILES.keys()),
    }


@app.get("/api/twin/metadata")
def twin_metadata() -> dict[str, Any]:
    return build_iso19115_metadata_catalog()


@app.get("/api/twin/layer/{layer_id}")
def twin_layer(layer_id: str) -> JSONResponse:
    try:
        data = load_layer_geojson(layer_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return JSONResponse(content=data)


@app.get("/api/twin/buildings")
def twin_buildings(
    minx: float = Query(..., ge=-116.5, le=-108.5),
    miny: float = Query(..., ge=22.0, le=28.8),
    maxx: float = Query(..., ge=-116.5, le=-108.5),
    maxy: float = Query(..., ge=22.0, le=28.8),
    city: str | None = Query(default=None),
    limit: int = Query(default=7500, ge=50, le=20000),
    min_height: float = Query(default=0.0, ge=0.0, le=200.0),
) -> dict[str, Any]:
    items = SPATIAL_STORE.query_buildings(
        minx=minx,
        miny=miny,
        maxx=maxx,
        maxy=maxy,
        city=city,
        limit=limit,
        min_height=min_height,
    )
    return {"count": len(items), "buildings": items}


@app.get("/api/twin/buildings/city/{city_slug}")
def twin_city_buildings_cesium(
    city_slug: str,
    limit: int = Query(default=2800, ge=100, le=6000),
) -> dict[str, Any]:
    items = SPATIAL_STORE.query_city_buildings_cesium(city_slug, limit=limit)
    return {"city_slug": city_slug, "count": len(items), "buildings": items}


@app.get("/api/twin/zoning")
def twin_zoning(
    minx: float = Query(..., ge=-116.5, le=-108.5),
    miny: float = Query(..., ge=22.0, le=28.8),
    maxx: float = Query(..., ge=-116.5, le=-108.5),
    maxy: float = Query(..., ge=22.0, le=28.8),
    limit: int = Query(default=4000, ge=50, le=10000),
) -> dict[str, Any]:
    items = SPATIAL_STORE.query_zoning(minx=minx, miny=miny, maxx=maxx, maxy=maxy, limit=limit)
    return {"count": len(items), "parcels": items}


@app.get("/api/twin/h3/grid")
def twin_h3_grid(
    resolution: int = Query(default=7, ge=5, le=9),
    minx: float | None = Query(default=None, ge=-180.0, le=180.0),
    miny: float | None = Query(default=None, ge=-90.0, le=90.0),
    maxx: float | None = Query(default=None, ge=-180.0, le=180.0),
    maxy: float | None = Query(default=None, ge=-90.0, le=90.0),
    mun_code: str | None = Query(default=None),
    limit: int = Query(default=5000, ge=10, le=10000),
) -> dict[str, Any]:
    try:
        return get_h3_grid(
            resolution=resolution,
            minx=minx,
            miny=miny,
            maxx=maxx,
            maxy=maxy,
            mun_code=mun_code,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/twin/h3/export")
def twin_h3_export(
    resolution: int = Query(default=7, ge=5, le=9),
    format: str = Query(default="geojson", pattern="^(geojson|csv)$"),
    minx: float | None = Query(default=None, ge=-180.0, le=180.0),
    miny: float | None = Query(default=None, ge=-90.0, le=90.0),
    maxx: float | None = Query(default=None, ge=-180.0, le=180.0),
    maxy: float | None = Query(default=None, ge=-90.0, le=90.0),
    mun_code: str | None = Query(default=None),
    limit: int = Query(default=3000, ge=10, le=6000),
) -> Response:
    try:
        payload, media_type, filename = export_h3_grid(
            resolution=resolution,
            fmt=format,
            minx=minx,
            miny=miny,
            maxx=maxx,
            maxy=maxy,
            mun_code=mun_code,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(
        content=payload,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/twin/h3/cell/{h3_index}")
def twin_h3_cell(h3_index: str) -> dict[str, Any]:
    try:
        return get_h3_cell_detail(h3_index)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/twin/inspect")
def twin_inspect(req: InspectRequest) -> dict[str, Any]:
    return SPATIAL_STORE.inspect_location(
        lon=req.lon,
        lat=req.lat,
        building_pk=req.building_pk,
        ageb_cvegeo=req.ageb_cvegeo,
    )


@app.get("/api/twin/normative-matrix")
def twin_normative_matrix(mun_code: str | None = Query(default=None)) -> dict[str, Any]:
    return get_normative_matrix_catalog(mun_code=mun_code)


@app.post("/api/twin/pre-dictamen")
def twin_pre_dictamen(req: PreDictamenRequest) -> dict[str, Any]:
    inspect_data = SPATIAL_STORE.inspect_location(
        lon=req.lon,
        lat=req.lat,
        building_pk=req.building_pk,
        ageb_cvegeo=req.ageb_cvegeo,
    )
    return evaluate_pre_dictamen(inspect_data, req.model_dump(), language=req.language)


@app.post("/api/twin/pre-dictamen/html")
def twin_pre_dictamen_html(req: PreDictamenRequest) -> Response:
    inspect_data = SPATIAL_STORE.inspect_location(
        lon=req.lon,
        lat=req.lat,
        building_pk=req.building_pk,
        ageb_cvegeo=req.ageb_cvegeo,
    )
    pd = evaluate_pre_dictamen(inspect_data, req.model_dump(), language=req.language)
    return Response(content=render_pre_dictamen_html(pd), media_type="text/html; charset=utf-8")


@app.post("/api/twin/simulate")
def twin_simulate(req: SimulateRequest, request: Request) -> dict[str, Any]:
    try:
        return run_twin_simulation(
            scope_id=req.scope_id,
            scenario_name=req.scenario_name,
            custom_levers=req.custom_levers,
            target_year=req.target_year,
            language=req.language,
            enforce_data_limits=req.enforce_data_limits,
            playbook_id=req.playbook_id,
            access_scope=resolve_access_scope(request),
        )
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/twin/scenarios/best-practices/{scope_id}")
def twin_best_practice_playbooks(
    scope_id: str,
    language: str = Query(default="es", pattern="^(es|en)$"),
) -> dict[str, Any]:
    try:
        return list_best_practice_playbooks(scope_id=scope_id, language=language)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/twin/scenarios/optimize")
def twin_optimize_scenarios(req: OptimizeScenarioRequest) -> dict[str, Any]:
    try:
        return optimize_feasible_scenarios(
            scope_id=req.scope_id,
            objective=req.objective,
            language=req.language,
        )
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/twin/scenarios/export-brief")
def twin_export_scenario_brief(req: ExportBriefRequest) -> Response:
    try:
        sim = run_twin_simulation(
            scope_id=req.scope_id,
            scenario_name=req.scenario_name,
            custom_levers=req.custom_levers,
            target_year=req.target_year,
            language=req.language,
            enforce_data_limits=req.enforce_data_limits,
            playbook_id=req.playbook_id,
        )
        payload, media_type, filename = build_scenario_brief_export(
            sim,
            fmt=req.format,
            language=req.language,
        )
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(
        content=payload,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/twin/scenarios/compare/{scope_id}")
def twin_compare(scope_id: str) -> dict[str, Any]:
    try:
        return compare_twin_scenarios(scope_id=scope_id)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/twin/goal-gap")
def twin_goal_gap(req: GoalGapRequest) -> dict[str, Any]:
    return compute_goal_gap(
        scope_id=req.scope_id,
        target_city15_score=req.target_city15_score,
        target_infill_share_pct=req.target_infill_share_pct,
        target_ptar_reuse_pct=req.target_ptar_reuse_pct,
        target_rooftop_solar_pct=req.target_rooftop_solar_pct,
        target_suds_coverage_pct=req.target_suds_coverage_pct,
        language=req.language,
    )


@app.get("/api/twin/recommendations/{scope_id}")
def twin_recommendations(
    scope_id: str,
    language: str = Query(default="es", pattern="^(es|en)$"),
) -> dict[str, Any]:
    try:
        return generate_recommendations(scope_id=scope_id, language=language)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/twin/chat")
def twin_chat(req: ChatRequest, request: Request) -> dict[str, Any]:
    return answer_strategist_chat_grounded(
        query=req.query,
        scope_id=req.scope_id,
        scenario_name=req.scenario_name,
        language=req.language,
        active_analysis_id=req.active_analysis_id,
        selected_feature_context=req.selected_feature_context,
        access_scope=resolve_access_scope(request),
    )


@app.post("/api/twin/chat/stream")
def twin_chat_stream(req: ChatRequest, request: Request) -> StreamingResponse:
    gen = stream_strategist_chat_grounded(
        query=req.query,
        scope_id=req.scope_id,
        scenario_name=req.scenario_name,
        language=req.language,
        active_analysis_id=req.active_analysis_id,
        selected_feature_context=req.selected_feature_context,
        access_scope=resolve_access_scope(request),
    )
    return StreamingResponse(
        gen,
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/twin/parameters")
def twin_parameters(
    language: str = Query(default="es", pattern="^(es|en)$"),
) -> dict[str, Any]:
    return get_params_catalog(language=language)


@app.get("/api/twin/planning-instruments")
def twin_planning_instruments(
    scope_id: str = Query(default="03"),
    sector: str | None = Query(default=None),
    include_gaps: bool = Query(default=True),
    query: str = Query(default=""),
    language: str = Query(default="es", pattern="^(es|en)$"),
) -> dict[str, Any]:
    sectors_arg = [sector.strip()] if (sector and sector.strip()) else None
    return get_applicable_instruments(
        scope_id=scope_id,
        query=query,
        sectors=sectors_arg,
        include_gaps=include_gaps,
        max_items=60,
        language=language,
    )


@app.get("/api/twin/architecture")
def twin_architecture(
    language: str = Query(default="es", pattern="^(es|en)$"),
) -> dict[str, Any]:
    return get_architecture_catalog(language=language)


@app.get("/api/twin/client-config")
def twin_client_config(request: Request) -> JSONResponse:
    allowed = set(get_allowed_origins())
    origin = request.headers.get("origin", "").strip()
    referer = request.headers.get("referer", "").strip()
    sec_fetch = request.headers.get("sec-fetch-site", "").strip().lower()
    req_base = str(request.base_url).rstrip("/")
    allowed_with_self = allowed | {req_base, req_base.replace("http://", "https://")}
    ref_ok = any(referer.startswith(orig + "/") or referer == orig for orig in allowed_with_self if orig)
    if sec_fetch == "same-origin" or origin in allowed_with_self or ref_ok:
        content: dict[str, Any] = get_public_client_config()
    else:
        cfg = get_public_client_config()
        content = {
            "redacted": True,
            "configured": {k: bool(v) for k, v in cfg.items()},
        }
    return JSONResponse(
        content=content,
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/twin/live/summary")
def twin_live_summary() -> dict[str, Any]:
    return get_live_telemetry_summary()


@app.get("/api/twin/sensorthings/schemas")
def twin_sensorthings_schemas() -> dict[str, Any]:
    return get_pilot_schemas_catalog()


@app.get("/api/twin/3dtiles/info")
def twin_3dtiles_info() -> dict[str, Any]:
    return {
        "standard": "OGC 3D Tiles 1.1 (glTF 2.0 + EXT_mesh_features + EXT_structural_metadata)",
        "tileset_url": get_3dtiles_tileset_url(),
        "buildings_count": 396823,
        "cities_count": 9,
        "cache_control": "public, max-age=86400",
        "ogc_endpoints": {
            "landing": "/ogc",
            "features": "/ogc/collections",
            "tiles_mvt": "/ogc/collections/{collection_id}/tiles/WebMercatorQuad/{z}/{y}/{x}.mvt",
            "processes": "/ogc/processes",
            "records": "/ogc/collections/records/items",
            "sensorthings": "/FROST-Server/v1.1/Things",
        },
    }


app.include_router(sensorthings_router)
app.include_router(ogc_router)


@app.get("/api/twin/governance/summary")
def twin_governance_summary(
    language: str = Query(default="es", pattern="^(es|en)$"),
) -> dict[str, Any]:
    return get_governance_summary(language=language)


@app.get("/api/twin/participation")
def twin_participation_list(
    pmdu_period: str | None = Query(default=None),
    category: str | None = Query(default=None),
    include_pending: bool = Query(default=False),
) -> dict[str, Any]:
    return list_citizen_pins(
        pmdu_period=pmdu_period,
        category=category,
        include_pending=include_pending,
    )


@app.post("/api/twin/participation", status_code=201)
def twin_participation_create(req: CitizenPinCreateRequest) -> dict[str, Any]:
    try:
        return create_citizen_pin(
            lon=req.lon,
            lat=req.lat,
            category=req.category,
            title=req.title,
            comment=req.comment,
            pmdu_period=req.pmdu_period,
            author_alias=req.author_alias,
        )
    except ValueError as exc:
        msg = str(exc)
        status_code = 403 if ("cerrad" in msg.lower() or "closed" in msg.lower()) else 422
        raise HTTPException(status_code=status_code, detail=msg) from exc


@app.post("/api/twin/participation/{pin_id}/moderate")
def twin_participation_moderate(pin_id: str, req: CitizenPinModerateRequest) -> dict[str, Any]:
    try:
        return moderate_citizen_pin(
            pin_id=pin_id,
            action=req.action,
            moderator_note=req.moderator_note,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        msg = str(exc)
        status_code = 403 if ("cerrad" in msg.lower() or "closed" in msg.lower()) else 422
        raise HTTPException(status_code=status_code, detail=msg) from exc


@app.get("/api/twin/tours")
def twin_tours() -> dict[str, Any]:
    return {
        "tours": get_cinematic_flythrough_tours(),
        "corridors": CORRIDOR_PRESETS,
    }


@app.get("/api/twin/export/dxf")
def twin_export_dxf(
    corridor: str | None = Query(default=None),
    minx: float | None = Query(default=None, ge=-116.5, le=-108.5),
    miny: float | None = Query(default=None, ge=22.0, le=28.8),
    maxx: float | None = Query(default=None, ge=-116.5, le=-108.5),
    maxy: float | None = Query(default=None, ge=22.0, le=28.8),
    label: str | None = Query(default=None),
) -> Response:
    x0, y0, x1, y1, slug, display_label = resolve_export_bbox(corridor, minx, miny, maxx, maxy, label)
    dxf_bytes = export_civil3d_dxf(minx=x0, miny=y0, maxx=x1, maxy=y1, label=display_label)
    return Response(
        content=dxf_bytes,
        media_type="application/dxf",
        headers={"Content-Disposition": f'attachment; filename="{slug}_utm12n_3d.dxf"'},
    )


@app.get("/api/twin/export/obj3d")
def twin_export_obj3d(
    corridor: str | None = Query(default=None),
    minx: float | None = Query(default=None, ge=-116.5, le=-108.5),
    miny: float | None = Query(default=None, ge=22.0, le=28.8),
    maxx: float | None = Query(default=None, ge=-116.5, le=-108.5),
    maxy: float | None = Query(default=None, ge=22.0, le=28.8),
    label: str | None = Query(default=None),
) -> Response:
    x0, y0, x1, y1, slug, display_label = resolve_export_bbox(corridor, minx, miny, maxx, maxy, label)
    obj_bytes = export_wavefront_obj3d(minx=x0, miny=y0, maxx=x1, maxy=y1, label=display_label)
    return Response(
        content=obj_bytes,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{slug}_lumion_unreal_3d.obj"'},
    )


@app.get("/api/twin/export/bim-package")
def twin_export_bim_package(
    corridor: str | None = Query(default=None),
    minx: float | None = Query(default=None, ge=-116.5, le=-108.5),
    miny: float | None = Query(default=None, ge=22.0, le=28.8),
    maxx: float | None = Query(default=None, ge=-116.5, le=-108.5),
    maxy: float | None = Query(default=None, ge=22.0, le=28.8),
    label: str | None = Query(default=None),
) -> JSONResponse:
    x0, y0, x1, y1, slug, display_label = resolve_export_bbox(corridor, minx, miny, maxx, maxy, label)
    pkg = export_iso19650_bim_package(minx=x0, miny=y0, maxx=x1, maxy=y1, label=display_label)
    return JSONResponse(
        content=pkg,
        headers={"Content-Disposition": f'attachment; filename="{slug}_iso19650_bim.json"'},
    )


@app.get("/api/twin/export/unreal-manifest")
def twin_export_unreal_manifest(
    corridor: str | None = Query(default=None),
    minx: float | None = Query(default=None, ge=-116.5, le=-108.5),
    miny: float | None = Query(default=None, ge=22.0, le=28.8),
    maxx: float | None = Query(default=None, ge=-116.5, le=-108.5),
    maxy: float | None = Query(default=None, ge=22.0, le=28.8),
    label: str | None = Query(default=None),
) -> JSONResponse:
    x0, y0, x1, y1, slug, display_label = resolve_export_bbox(corridor, minx, miny, maxx, maxy, label)
    manifest = export_unreal_cesium_manifest(
        corridor_id=corridor,
        minx=x0,
        miny=y0,
        maxx=x1,
        maxy=y1,
        label=display_label,
    )
    return JSONResponse(
        content=manifest,
        headers={"Content-Disposition": f'attachment; filename="{slug}_cesium_unreal.json"'},
    )


@app.get("/api/twin/validation/report")
def twin_validation_report(language: str = Query(default="es", pattern="^(es|en)$")) -> dict[str, Any]:
    return build_validation_report(language=language)


@app.get("/api/twin/coverage/{scope_id}")
def twin_coverage(scope_id: str) -> dict[str, Any]:
    return get_geographic_coverage(scope_id=scope_id)


@app.get("/api/twin/release-manifest")
def twin_release_manifest() -> dict[str, Any]:
    return get_release_manifest()


@app.get("/api/twin/telemetry/tasks")
def twin_task_telemetry() -> dict[str, Any]:
    return TASK_TELEMETRY.summary()


@app.get("/api/twin/instruments/filter")
def twin_instruments_filter(
    municipality_code: str = Query(default="03"),
    query: str = Query(default=""),
    as_of_date: str | None = Query(default=None),
    language: str = Query(default="es", pattern="^(es|en)$"),
) -> dict[str, Any]:
    return retrieve_instruments_by_jurisdiction_and_date(
        municipality_code=municipality_code,
        query=query,
        as_of_date=as_of_date,
        language=language,
    )


@app.post("/api/twin/tools/water-demand")
def twin_tool_water_demand(req: WaterDemandToolRequest) -> dict[str, Any]:
    return calculate_water_demand_synthetic(
        dwellings=req.dwellings,
        persons_per_dwelling=req.persons_per_dwelling,
        liters_per_person_day=req.liters_per_person_day,
        loss_pct_on_supply=req.loss_pct_on_supply,
        days_per_year=req.days_per_year,
        is_synthetic_assumption=req.is_synthetic_assumption,
    )


@app.get("/api/twin/tools/clinic-access")
def twin_tool_clinic_access(
    municipalities: str = Query(default="03003,03008"),
    mode: str = Query(default="walk_transit_hybrid"),
) -> dict[str, Any]:
    codes = [c.strip() for c in municipalities.split(",") if c.strip()]
    return compute_clinic_access_comparison(municipality_codes=codes, mode=mode)


@app.post("/api/twin/tools/investments")
def twin_tool_investments(req: InvestmentsCompareRequest) -> dict[str, Any]:
    return compare_municipal_investments(
        alternatives=req.alternatives,
        discount_rate=req.discount_rate,
        horizon_years=req.horizon_years,
    )


@app.get("/api/twin/export/selection")
def twin_export_selection(
    request: Request,
    collection: str = Query(default="agebs"),
    municipalities: str | None = Query(default=None),
    fmt: str = Query(default="geojson", pattern="^(geojson|csv)$"),
    limit: int = Query(default=1200, ge=1, le=5000),
) -> Response:
    _ = resolve_access_scope(request)
    codes = [c.strip() for c in (municipalities or "").split(",") if c.strip()] or None
    content, media_type, filename = export_analytical_selection(
        collection=collection,
        municipality_codes=codes,
        fmt=fmt,
        limit=limit,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/twin/cases")
def twin_cases_list(request: Request) -> dict[str, Any]:
    scope = resolve_access_scope(request)
    return {"access_scope": scope, "cases": CASE_STORE.list_cases(access_scope=scope)}


@app.post("/api/twin/cases")
def twin_cases_upsert(req: DecisionCaseRequest, request: Request) -> dict[str, Any]:
    scope = resolve_access_scope(request)
    try:
        return CASE_STORE.create_or_update(
            case_id=req.case_id,
            title=req.title,
            question=req.question,
            scope_id=req.scope_id,
            geography_ids=req.geography_ids,
            scenario_id=req.scenario_id,
            analysis_id=req.analysis_id,
            project_assumptions=req.project_assumptions,
            verified_facts=req.verified_facts,
            alternatives=req.alternatives,
            unresolved_items=req.unresolved_items,
            responsible_actors=req.responsible_actors,
            next_actions=req.next_actions,
            conclusion=req.conclusion,
            review_state=req.review_state,
            access_scope=scope,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@app.get("/api/twin/cases/backup")
def twin_cases_backup(request: Request) -> dict[str, Any]:
    scope = resolve_access_scope(request)
    if scope != "admin":
        raise HTTPException(status_code=403, detail="Admin token required for full backup export.")
    return {"snapshot": CASE_STORE.export_snapshot()}


@app.post("/api/twin/cases/restore")
def twin_cases_restore(req: RestoreCasesRequest, request: Request) -> dict[str, Any]:
    scope = resolve_access_scope(request)
    if scope != "admin":
        raise HTTPException(status_code=403, detail="Admin token required for restore.")
    restored = CASE_STORE.restore_snapshot(req.snapshot)
    return {"restored_count": restored}


@app.get("/api/twin/cases/{case_id}")
def twin_case_detail(case_id: str, request: Request) -> dict[str, Any]:
    rec = CASE_STORE.get(case_id, access_scope=resolve_access_scope(request))
    if not rec:
        raise HTTPException(status_code=404, detail="Case not found or outside access scope.")
    return rec


@app.post("/api/twin/cases/{case_id}/close-item")
def twin_case_close_item(case_id: str, req: CloseCaseItemRequest, request: Request) -> dict[str, Any]:
    try:
        return CASE_STORE.close_unresolved_item(
            case_id=case_id,
            item_index=req.item_index,
            evidence_ref=req.evidence_ref,
            access_scope=resolve_access_scope(request),
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (KeyError, IndexError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/twin/cases/{case_id}/reset-assumptions")
def twin_case_reset_assumptions(case_id: str, request: Request) -> dict[str, Any]:
    try:
        return CASE_STORE.reset_assumptions(
            case_id=case_id,
            access_scope=resolve_access_scope(request),
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# Serve compiled React/Cesium frontend when `frontend/dist` exists
if FRONTEND_DIST_DIR.exists():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    cesium_dir = FRONTEND_DIST_DIR / "cesium"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")
    if cesium_dir.exists():
        app.mount("/cesium", StaticFiles(directory=str(cesium_dir)), name="cesium")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str) -> FileResponse:
        if (
            full_path.startswith("api/")
            or full_path.startswith("FROST-Server/")
            or full_path == "ogc"
            or full_path.startswith("ogc/")
            or (not _ENABLE_API_DOCS and full_path in {"docs", "redoc", "openapi.json"})
        ):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        no_store_headers = {
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "Pragma": "no-cache",
        }
        dist_root = FRONTEND_DIST_DIR.resolve()
        candidate: Path = (dist_root / full_path).resolve()
        if full_path and candidate.is_relative_to(dist_root) and candidate.exists() and candidate.is_file():
            if candidate.name == "index.html":
                return FileResponse(str(candidate), headers=no_store_headers)
            return FileResponse(str(candidate))
        return FileResponse(str(dist_root / "index.html"), headers=no_store_headers)
