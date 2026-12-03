"""Automated verification suite for the BCS2050 Digital Twin FastAPI backend and R-Tree datastore."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

TWIN_ROOT = Path(__file__).resolve().parents[2]
if str(TWIN_ROOT) not in sys.path:
    sys.path.insert(0, str(TWIN_ROOT))

from backend.server import app  # noqa: E402

client = TestClient(app)


def test_health_and_overview_real_counts() -> None:
    r = client.get("/api/twin/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["buildings_3d_indexed"] == 396823
    assert data["zoning_parcels_indexed"] == 79515
    assert data["agebs_enriched"] == 1155

    ov = client.get("/api/twin/overview")
    assert ov.status_code == 200
    body = ov.json()
    assert body["state"]["population_2025"] > 900000
    assert isinstance(body["municipalities"]["03003"]["camera"], dict)
    assert isinstance(body["cities"]["la_paz"]["camera"], dict)
    assert len(body["cities"]) == 9


def test_rtree_buildings_and_zoning_latency() -> None:
    t0 = time.perf_counter()
    # Downtown La Paz viewport bounding box
    r = client.get(
        "/api/twin/buildings",
        params={"minx": -110.33, "miny": 24.13, "maxx": -110.29, "maxy": 24.16, "limit": 1500},
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert r.status_code == 200
    payload = r.json()
    assert payload["count"] > 500
    assert elapsed_ms < 500.0
    first = payload["buildings"][0]
    assert first["height_m"] > 0
    assert len(first["polygon"]) >= 4

    zr = client.get(
        "/api/twin/zoning",
        params={"minx": -110.33, "miny": 24.13, "maxx": -110.29, "maxy": 24.16, "limit": 1000},
    )
    assert zr.status_code == 200
    assert zr.json()["count"] > 100


def test_layers_and_point_inspection() -> None:
    ageb_resp = client.get("/api/twin/layer/agebs")
    assert ageb_resp.status_code == 200
    feats = ageb_resp.json()["features"]
    assert len(feats) == 1155
    p0 = feats[0]["properties"]
    assert 0 <= p0["city_science_index"] <= 100
    assert 0 <= p0["city15_score"] <= 100

    # Inspect downtown La Paz
    insp = client.post("/api/twin/inspect", json={"lon": -110.3128, "lat": 24.1426})
    assert insp.status_code == 200
    idata = insp.json()
    assert idata["ageb"] is not None
    assert idata["aquifer"] is not None
    assert idata["nearest_substation"] is not None
    assert len(idata["nearest_services"]["health"]) >= 1


def test_simulation_goal_gap_recommendations_and_chat() -> None:
    sim = client.post(
        "/api/twin/simulate",
        json={"scope_id": "03008", "scenario_name": "COMPACT_SUSTAINABLE_2050", "target_year": 2050},
    )
    assert sim.status_code == 200
    sdata = sim.json()
    assert sdata["sdi_score_2050"] > sdata["sdi_score_2031"]
    assert len(sdata["ageb_deltas"]) > 100

    comp = client.get("/api/twin/scenarios/compare/03")
    assert comp.status_code == 200
    assert "COMPACT_SUSTAINABLE_2050" in comp.json()["scenarios"]

    gg = client.post(
        "/api/twin/goal-gap",
        json={"scope_id": "03", "target_city15_score": 88.0, "target_infill_share_pct": 70.0},
    )
    assert gg.status_code == 200
    assert gg.json()["estimated_capex_mdp_mxn"] > 0

    recs = client.get("/api/twin/recommendations/03")
    assert recs.status_code == 200
    assert len(recs.json()["priority_actions"]) >= 4

    chat = client.post(
        "/api/twin/chat",
        json={"query": "¿Dónde está el déficit de agua y potencial solar en La Paz?", "scope_id": "03003"},
    )
    assert chat.status_code == 200
    assert len(chat.json()["lineage"]) >= 3

    arch = client.get("/api/twin/architecture")
    assert arch.status_code == 200
    assert "commercial_tiers" not in arch.json()
    assert len(arch.json()["top_opensource_engines"]) >= 5

    live = client.get("/api/twin/live/summary")
    assert live.status_code == 200
    assert "weather" in live.json() and "aircraft" in live.json() and "marine" in live.json()


def test_cad_bim_exporters_and_aerial_tours(monkeypatch: pytest.MonkeyPatch) -> None:
    tours_resp = client.get("/api/twin/tours")
    assert tours_resp.status_code == 200
    tdata = tours_resp.json()
    assert any(t["id"] == "el_tezal" for t in tdata["tours"])
    assert "el_tezal" in tdata["corridors"]

    # G-08: Anonymous Tier-2 export requests fail closed with HTTP 401 by default
    anon_dxf = client.get("/api/twin/export/dxf", params={"corridor": "el_tezal"})
    assert anon_dxf.status_code == 401

    monkeypatch.setenv("BCS2050_PLANNER_API_TOKENS", "test-export-token")
    hdrs = {"X-BCS-Planner-Token": "test-export-token"}

    dxf_resp = client.get("/api/twin/export/dxf", params={"corridor": "el_tezal"}, headers=hdrs)
    assert dxf_resp.status_code == 200
    dxf_text = dxf_resp.content.decode("utf-8", errors="ignore")
    assert len(dxf_resp.content) > 10_000
    assert "BCS_BUILDINGS_3D" in dxf_text
    assert "LWPOLYLINE" in dxf_text

    obj_resp = client.get("/api/twin/export/obj3d", params={"corridor": "el_tezal"}, headers=hdrs)
    assert obj_resp.status_code == 200
    obj_text = obj_resp.text
    assert "EPSG:32612" in obj_text
    assert "g BCS_Buildings_3D" in obj_text
    assert "\nv " in obj_text
    assert "\nf " in obj_text

    bim_resp = client.get("/api/twin/export/bim-package", params={"corridor": "el_tezal"}, headers=hdrs)
    assert bim_resp.status_code == 200
    bdata = bim_resp.json()
    assert bdata["iso_19650"]["crs"] == "EPSG:32612"
    assert len(bdata["revit_massing_elements"]) > 0

    ue_resp = client.get("/api/twin/export/unreal-manifest", params={"corridor": "el_tezal"}, headers=hdrs)
    assert ue_resp.status_code == 200
    assert "CesiumGeoreference" in ue_resp.json()

    arch_resp = client.get("/api/twin/architecture")
    assert arch_resp.status_code == 200
    adata = arch_resp.json()
    assert adata["capabilities"]["cad_bim_exporters"] is True
    assert adata["capabilities"]["strict_cors_enabled"] is True
    assert adata["capabilities"]["rate_limiting_enabled"] is True
    assert len(adata["aec_bim_bridge"]) == 4


def test_security_cors_headers_rate_limit_and_optional_rbac(monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.security import RATE_LIMITER

    RATE_LIMITER.reset()
    try:
        # 1. Baseline security headers & strict CORS allowlist
        ok_cors = client.get("/api/twin/health", headers={"Origin": "https://panel.bcs2050.com"})
        assert ok_cors.status_code == 200
        assert ok_cors.headers.get("access-control-allow-origin") == "https://panel.bcs2050.com"
        assert ok_cors.headers.get("x-content-type-options") == "nosniff"
        assert ok_cors.headers.get("x-frame-options") == "SAMEORIGIN"

        bad_cors = client.get("/api/twin/health", headers={"Origin": "https://evil.example.com"})
        assert bad_cors.status_code == 200
        assert "access-control-allow-origin" not in bad_cors.headers

        # 2. Sliding-window heavy-endpoint rate limit (429 + Retry-After + CORS header preserved)
        monkeypatch.setenv("BCS2050_HEAVY_RPM", "3")
        monkeypatch.setenv("BCS2050_PLANNER_API_TOKENS", "test-secret-token")
        RATE_LIMITER.reset()
        for idx in range(3):
            r = client.get(
                "/api/twin/export/unreal-manifest",
                params={"corridor": "el_tezal"},
                headers={
                    "Origin": "https://panel.bcs2050.com",
                    "X-BCS-Planner-Token": "test-secret-token",
                },
            )
            assert r.status_code == 200, f"request {idx + 1} failed unexpectedly: {r.text}"
        blocked = client.get(
            "/api/twin/export/unreal-manifest",
            params={"corridor": "el_tezal"},
            headers={
                "Origin": "https://panel.bcs2050.com",
                "X-BCS-Planner-Token": "test-secret-token",
            },
        )
        assert blocked.status_code == 429
        assert "retry-after" in blocked.headers
        assert blocked.headers.get("access-control-allow-origin") == "https://panel.bcs2050.com"

        # 3. Optional Planner RBAC for export routes
        RATE_LIMITER.reset()
        monkeypatch.setenv("BCS2050_REQUIRE_AUTH_FOR_EXPORTS", "true")
        monkeypatch.setenv("BCS2050_PLANNER_API_TOKENS", "test-secret-token")
        unauth = client.get(
            "/api/twin/export/unreal-manifest",
            params={"corridor": "el_tezal"},
            headers={"Origin": "https://panel.bcs2050.com"},
        )
        assert unauth.status_code == 401
        assert unauth.headers.get("access-control-allow-origin") == "https://panel.bcs2050.com"

        auth_ok = client.get(
            "/api/twin/export/unreal-manifest",
            params={"corridor": "el_tezal"},
            headers={
                "Authorization": "Bearer test-secret-token",
                "Origin": "https://panel.bcs2050.com",
            },
        )
        assert auth_ok.status_code == 200
    finally:
        RATE_LIMITER.reset()


def test_canonical_kpis_and_iso19115_metadata() -> None:
    import json
    from pathlib import Path

    ov = client.get("/api/twin/overview")
    assert ov.status_code == 200
    ov_data = ov.json()
    st = ov_data["state"]
    assert st["population_inegi_2020_official"] == 798447
    assert st["aquifers_bcs_official_count"] == 39
    assert st["aquifers_bcs_no_availability_count"] == 22
    assert st["aquifers_strict_deficit_count"] == 21
    muns_sum = sum(m["population_inegi_2020_official"] for m in ov_data["municipalities"].values())
    assert muns_sum == 798447

    meta_resp = client.get("/api/twin/metadata")
    assert meta_resp.status_code == 200
    meta = meta_resp.json()
    records = meta["records"]
    assert len(records) >= 25
    required_keys = (
        "identifier",
        "title",
        "source_agency",
        "source_url",
        "reference_date",
        "last_updated_utc",
        "update_cadence",
        "crs",
        "data_nature",
        "license_spdx",
        "attribution_text",
    )
    for rec in records:
        for k in required_keys:
            assert rec.get(k), f"Record {rec.get('identifier')} missing required ISO 19115 field {k}"

    panel_cat_path = TWIN_ROOT / "data" / "panel_v2_release" / "catalog_v2_extension.json"
    panel_cat = json.loads(panel_cat_path.read_text(encoding="utf-8"))
    layers = panel_cat["layers"]
    assert len(layers) == 12
    for lyr in layers:
        for k in ("source_agency", "reference_date", "license_spdx", "data_nature", "attribution_text"):
            assert lyr.get(k), f"Panel v2 layer {lyr.get('id')} missing {k}"


def test_public_client_config_endpoint(monkeypatch) -> None:
    monkeypatch.setenv("VITE_GOOGLE_MAPS_API_KEY", "AIzaTestOnly123")
    monkeypatch.setenv("VITE_CESIUM_ION_TOKEN", "eyTestCesiumToken")
    monkeypatch.setenv("VITE_MAPTILER_KEY", "mtTestKey")
    monkeypatch.setenv("BCS2050_PLANNER_API_TOKENS", "super-secret-planner-token")
    anon_res = client.get("/api/twin/client-config")
    assert anon_res.status_code == 200
    assert anon_res.json().get("redacted") is True
    assert "AIzaTestOnly123" not in str(anon_res.json())

    res = client.get("/api/twin/client-config", headers={"Origin": "https://panel.bcs2050.com"})
    assert res.status_code == 200
    assert res.headers.get("cache-control") == "no-store"
    body = res.json()
    assert set(body.keys()) == {"google_maps_api_key", "cesium_ion_token", "maptiler_key"}
    assert body["google_maps_api_key"] == "AIzaTestOnly123"
    assert "super-secret-planner-token" not in str(body)


def test_bilingual_english_endpoints_and_non_empty_contradictions() -> None:
    recs_en = client.get("/api/twin/recommendations/03?language=en")
    assert recs_en.status_code == 200
    rdata = recs_en.json()
    assert len(rdata["contradictions"]) >= 3
    for contra in rdata["contradictions"]:
        assert contra.get("message") and len(contra["message"]) > 15
    assert rdata["decision_lenses"][0]["verdict"] in {"Critical Alert", "Aligned", "Conditional", "At Risk", "Optimal"}

    sim_en = client.post(
        "/api/twin/simulate",
        json={"scope_id": "03", "scenario_name": "BAU_TENDENCIAL", "target_year": 2050, "language": "en"},
    )
    assert sim_en.status_code == 200
    sdata = sim_en.json()
    assert "Baseline" in sdata["scenario_meta"]["title"]
    assert "CONAGUA" in sdata["vvuq"]["legal_disclaimer"]
    assert "Exploratory" in sdata["vvuq"]["legal_disclaimer"]

    arch_en = client.get("/api/twin/architecture?language=en")
    assert arch_en.status_code == 200
    assert "commercial_tiers" not in arch_en.json()
    assert len(arch_en.json()["aec_bim_bridge"]) == 4

    gov_en = client.get("/api/twin/governance/summary?language=en")
    assert gov_en.status_code == 200
    assert "Tier 1" in gov_en.json()["data_classification_tiers"][0]["tier"]

    pins = client.get("/api/twin/participation")
    assert pins.status_code == 200
    assert all(p.get("title_en") and p.get("comment_en") for p in pins.json()["pins"] if p.get("seeded_example"))


def test_uber_h3_grid_hierarchy_and_inspection() -> None:
    import h3

    r5 = client.get("/api/twin/h3/grid?resolution=5")
    r7 = client.get("/api/twin/h3/grid?resolution=7")
    r8 = client.get("/api/twin/h3/grid?resolution=8")
    assert r5.status_code == 200 and r7.status_code == 200 and r8.status_code == 200

    d5, d7, d8 = r5.json(), r7.json(), r8.json()
    assert d5["count"] > 0 and d7["count"] > d5["count"] and d8["count"] >= d7["count"]
    assert all(h3.is_valid_cell(c["h3_index"]) and h3.get_resolution(c["h3_index"]) == 5 for c in d5["cells"])
    assert all(h3.is_valid_cell(c["h3_index"]) and h3.get_resolution(c["h3_index"]) == 7 for c in d7["cells"])
    assert all(h3.is_valid_cell(c["h3_index"]) and h3.get_resolution(c["h3_index"]) == 8 for c in d8["cells"])

    # Hierarchical roll-up conserves total buildings across resolutions 5, 7, and 8
    assert d5["total_buildings"] == d7["total_buildings"] == d8["total_buildings"] == 396823

    r9 = client.get("/api/twin/h3/grid?resolution=9&minx=-110.35&miny=24.10&maxx=-110.28&maxy=24.18")
    assert r9.status_code == 200
    d9 = r9.json()
    assert d9["resolution"] == 9
    assert d9["count"] > 0
    assert all(h3.get_resolution(c["h3_index"]) == 9 for c in d9["cells"])

    top_h8 = d8["cells"][0]["h3_index"]
    cell_resp = client.get(f"/api/twin/h3/cell/{top_h8}")
    assert cell_resp.status_code == 200
    cdata = cell_resp.json()
    assert cdata["h3_index"] == top_h8
    assert len(cdata["k_ring_1_ids"]) == 6
    assert cdata["cell"]["buildings_count"] > 0

    insp = client.post("/api/twin/inspect", json={"lon": -110.3128, "lat": 24.1426})
    assert insp.status_code == 200
    idata = insp.json()
    assert idata["h3"]["h3_res8"]
    assert idata["h3"]["cell_res8"]["resolution"] == 8

    chat_resp = client.post(
        "/api/twin/chat",
        json={"query": "Show me the Uber H3 hexagonal grid in La Paz", "scope_id": "03", "language": "en"},
    )
    assert chat_resp.status_code == 200
    m_act = chat_resp.json().get("map_action") or {}
    assert "h3Grid" in (m_act.get("layers_to_enable") or [])

    # Wide statewide viewport bounds clamp cleanly without HTTP 422
    wide_r8 = client.get("/api/twin/h3/grid?resolution=8&minx=-120.5&miny=21.0&maxx=-106.0&maxy=32.5")
    wide_r9 = client.get("/api/twin/h3/grid?resolution=9&minx=-120.5&miny=21.0&maxx=-106.0&maxy=32.5")
    assert wide_r8.status_code == 200 and wide_r8.json()["count"] > 0
    assert wide_r9.status_code == 200 and wide_r9.json()["count"] > 0

    # GeoJSON and CSV exports return valid polygons and rows
    exp_gj = client.get("/api/twin/h3/export?resolution=7&format=geojson&limit=50")
    assert exp_gj.status_code == 200
    gj_body = exp_gj.json()
    assert gj_body["type"] == "FeatureCollection"
    assert len(gj_body["features"]) > 0
    assert gj_body["features"][0]["geometry"]["type"] == "Polygon"

    exp_csv = client.get("/api/twin/h3/export?resolution=7&format=csv&limit=50")
    assert exp_csv.status_code == 200
    assert "h3_index,resolution,lon,lat" in exp_csv.text

    # Partial custom_levers merges on top of scenario preset instead of resetting other sliders to BAU
    sim_partial = client.post(
        "/api/twin/simulate",
        json={
            "scope_id": "03",
            "scenario_name": "COMPACT_SUSTAINABLE_2050",
            "target_year": 2050,
            "custom_levers": {"infill_share_pct": 80},
            "language": "en",
        },
    )
    assert sim_partial.status_code == 200
    levs = sim_partial.json()["levers"]
    assert levs["infill_share_pct"] == 80
    assert levs["ptar_reuse_target_pct"] >= 65


def test_best_practice_playbooks_and_data_bounded_scenarios() -> None:
    cabos_bp = client.get("/api/twin/scenarios/best-practices/03008?language=en")
    loreto_bp = client.get("/api/twin/scenarios/best-practices/03009?language=en")
    assert cabos_bp.status_code == 200 and loreto_bp.status_code == 200

    dc = cabos_bp.json()
    dl = loreto_bp.json()
    assert len(dc["playbooks"]) == 6
    assert any(pb["id"] == "BP_SINGAPORE_TUCSON_WATER_LOOP" and len(pb["benchmark_plans"]) >= 2 for pb in dc["playbooks"])
    # Loreto's smaller Ramo 33 fiscal envelope yields a tighter SWRO data cap than Los Cabos
    assert dl["lever_bounds"]["desalination_added_lps"]["data_max"] < dc["lever_bounds"]["desalination_added_lps"]["data_max"]

    # Bounded simulation clamps out-of-range SWRO request cleanly
    bounded = client.post(
        "/api/twin/simulate",
        json={
            "scope_id": "03009",
            "scenario_name": "COMPACT_SUSTAINABLE_2050",
            "playbook_id": "BP_SINGAPORE_TUCSON_WATER_LOOP",
            "enforce_data_limits": True,
            "target_year": 2050,
            "custom_levers": {"desalination_added_lps": 600},
            "language": "en",
        },
    )
    assert bounded.status_code == 200
    bdata = bounded.json()
    dc_b = bdata["data_constraints"]
    assert dc_b["enforce_data_limits"] is True
    assert bdata["levers"]["desalination_added_lps"] == dl["lever_bounds"]["desalination_added_lps"]["data_max"]
    assert any(c["key"] == "desalination_added_lps" for c in dc_b["clamped_levers"])
    assert len(dc_b["subsystem_checks"]) == 5
    assert "bau_delta_2050" in dc_b and dc_b["active_playbook"]["id"] == "BP_SINGAPORE_TUCSON_WATER_LOOP"

    # Unconstrained simulation keeps requested 600 lps and flags it under exceeded_levers
    unbounded = client.post(
        "/api/twin/simulate",
        json={
            "scope_id": "03009",
            "scenario_name": "HIGH_GROWTH_TOURISM_STRESS",
            "enforce_data_limits": False,
            "target_year": 2050,
            "custom_levers": {"desalination_added_lps": 600},
            "language": "en",
        },
    )
    assert unbounded.status_code == 200
    udata = unbounded.json()
    assert udata["levers"]["desalination_added_lps"] == 600
    assert any(e["key"] == "desalination_added_lps" for e in udata["data_constraints"]["exceeded_levers"])
    assert udata["data_constraints"]["overall_feasibility"] == "INFEASIBLE"


def test_pareto_optimizer_brief_export_and_chat_scenarios() -> None:
    opt_cabos = client.post(
        "/api/twin/scenarios/optimize",
        json={"scope_id": "03008", "objective": "balanced_sdi", "language": "en"},
    )
    opt_loreto = client.post(
        "/api/twin/scenarios/optimize",
        json={"scope_id": "03009", "objective": "max_water", "language": "en"},
    )
    assert opt_cabos.status_code == 200 and opt_loreto.status_code == 200
    oc = opt_cabos.json()
    ol = opt_loreto.json()
    assert len(oc["pareto_options"]) == 3
    assert oc["candidates_evaluated"] >= 10
    by_obj = {p["objective"]: p for p in oc["pareto_options"]}
    assert {"balanced_sdi", "max_water", "low_capex"}.issubset(by_obj.keys())
    assert by_obj["low_capex"]["scenario_capex_25yr_mdp"] <= by_obj["balanced_sdi"]["scenario_capex_25yr_mdp"] + 1e-6

    # Verify all Loreto optimal levers stay strictly within Loreto's real-data bounds
    loreto_bounds = client.get("/api/twin/scenarios/best-practices/03009?language=en").json()["lever_bounds"]
    for k, v in ol["recommended_levers"].items():
        if k in loreto_bounds:
            assert loreto_bounds[k]["data_min"] - 1e-4 <= float(v) <= loreto_bounds[k]["data_max"] + 1e-4

    # Verify Markdown & JSON Scenario Executive Brief export endpoints
    md_resp = client.post(
        "/api/twin/scenarios/export-brief",
        json={
            "scope_id": "03008",
            "playbook_id": "BP_SINGAPORE_TUCSON_WATER_LOOP",
            "enforce_data_limits": True,
            "target_year": 2050,
            "format": "markdown",
            "language": "en",
        },
    )
    assert md_resp.status_code == 200
    assert "# BCS2050 Data-Bounded Scenario Executive Brief" in md_resp.text
    assert "CONAGUA" in md_resp.text

    json_resp = client.post(
        "/api/twin/scenarios/export-brief",
        json={"scope_id": "03008", "format": "json", "language": "en"},
    )
    assert json_resp.status_code == 200
    assert json_resp.json()["scenario"]["scope_id"] == "03008"

    # Verify Aino-style chat-to-scenario orchestration
    chat_bp = client.post(
        "/api/twin/chat",
        json={"query": "Test the Singapore water loop scenario in Los Cabos limited by real data", "scope_id": "03", "language": "en"},
    )
    assert chat_bp.status_code == 200
    sc_act = (chat_bp.json().get("map_action") or {}).get("scenario_action") or {}
    assert sc_act.get("playbook_id") == "BP_SINGAPORE_TUCSON_WATER_LOOP"
    assert sc_act.get("scope_id") == "03008"
    assert sc_act.get("enforce_data_limits") is True

    chat_opt = client.post(
        "/api/twin/chat",
        json={"query": "Optimize the best feasible 2050 scenario for Loreto", "scope_id": "03", "language": "en"},
    )
    assert chat_opt.status_code == 200
    sc_opt = (chat_opt.json().get("map_action") or {}).get("scenario_action") or {}
    assert sc_opt.get("scope_id") == "03009"
    assert sc_opt.get("optimize_objective") in {"balanced_sdi", "max_water", "low_capex"}
