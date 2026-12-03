"""Regression test suite verifying all 13 findings (H1-H13) and Nivel A deliverables from the Municipal Advisory Audit."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

TWIN_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = TWIN_ROOT.parent
for p in (str(TWIN_ROOT), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from backend.config import get_allowed_origins  # noqa: E402
from backend.metadata_catalog import LABEL_CLASSIFICATION_RULE, build_iso19115_metadata_catalog  # noqa: E402
from backend.scenario_lab import compute_scope_data_limits  # noqa: E402
from backend.server import app  # noqa: E402
from backend.simulation_bridge import generate_recommendations, run_twin_simulation  # noqa: E402
from backend.spatial_store import (  # noqa: E402
    _normalize_zoning_row,
    _sanitize_tandeo_props,
    compute_ageb_real_infill,
    is_primary_clinic,
    load_layer_geojson,
)
from backend.vvuq import compute_trajectory_vvuq  # noqa: E402
from bcs2050_intelligence.ontology_engine.analyzer import analyze_territory_ontology  # noqa: E402
from bcs2050_intelligence.ontology_engine.carrying_capacity import compute_water_metabolism_balance  # noqa: E402
from bcs2050_intelligence.ontology_engine.decision_lenses import evaluate_all_decision_lenses  # noqa: E402

client = TestClient(app)


def test_h1_infill_excludes_rural_and_caps_existing_stock() -> None:
    rural_homes, rural_note, _ = compute_ageb_real_infill(
        {
            "cvegeo_ageb": "030030181",
            "ambito": "Rural",
            "allowable_gfa_m2": 500_000.0,
            "built_gfa_m2": 10_000.0,
            "area_ha": 400.0,
            "vivpar_hab_2025": 40.0,
            "buildings_3d_count": 30,
        }
    )
    assert rural_homes == 0
    assert rural_note is not None

    urban_homes, _, _ = compute_ageb_real_infill(
        {
            "cvegeo_ageb": "0300300010543",
            "ambito": "Urbano",
            "allowable_gfa_m2": 2_000_000.0,
            "built_gfa_m2": 50_000.0,
            "area_ha": 200.0,
            "vivpar_hab_2025": 200.0,
            "buildings_3d_count": 120,
            "surge_exposed_pct": 0.0,
        }
    )
    assert urban_homes <= 500  # capped at 2.5x existing dwelling stock

    recs = generate_recommendations("03003", language="es")
    infill_actions = [a for a in recs["priority_actions"] if "Infill" in a.get("title", "")]
    for act in infill_actions:
        cve = str(act.get("cvegeo") or "")
        if cve:
            assert len(cve) > 9


def test_h2_canonical_aquifer_per_municipality_and_state_total() -> None:
    lp = analyze_territory_ontology("03003", use_bigquery=False)
    assert lp["profile_summary"]["primary_aquifer_code"] == "0324"
    assert float(lp["profile_summary"]["aquifer_dma_hm3"]) == pytest.approx(-13.488, abs=0.01)

    lor = analyze_territory_ontology("03009", use_bigquery=False)
    assert lor["profile_summary"]["primary_aquifer_code"] == "0329"
    assert float(lor["profile_summary"]["aquifer_dma_hm3"]) == pytest.approx(-2.577, abs=0.01)

    mul = analyze_territory_ontology("03002", use_bigquery=False)
    assert mul["profile_summary"]["primary_aquifer_code"] == "0303"
    assert float(mul["profile_summary"]["aquifer_dma_hm3"]) == pytest.approx(-3.128, abs=0.01)

    st = analyze_territory_ontology("03", use_bigquery=False)
    assert float(st["profile_summary"]["aquifer_dma_hm3"]) == pytest.approx(-89.200, abs=0.05)

    ov = client.get("/api/twin/overview").json()
    assert int(ov["state"]["population_2020"]) == 798447
    assert float(ov["state"]["total_aquifer_dma_2023_hm3"]) == pytest.approx(-89.2, abs=0.05)


def test_h3_solar_bounded_by_sibcs_grid_and_bess() -> None:
    lim = compute_scope_data_limits("03008", language="es")
    fp = lim["feasible_potential"]
    assert fp["feasible_solar_mw"] <= fp["feasible_solar_with_bess_mw"]
    assert fp["required_bess_mwh"] >= 0.0

    sim = run_twin_simulation(scope_id="03008", scenario_name="COMPACT_SUSTAINABLE_2050", target_year=2050)
    solar_2050 = float(sim["active_year_snapshot"]["deployed_rooftop_solar_mw"])
    assert solar_2050 <= float(fp["feasible_solar_with_bess_mw"]) + 0.2


def test_h4_incremental_water_metabolism_and_unified_eic_2025_demography() -> None:
    # Incremental lever gains should improve projected balance without double-counting baseline supply
    base_bal = compute_water_metabolism_balance(
        aquifer_dma_hm3=-13.488,
        depletion_rate_hm3_yr=-0.52,
        population=330_954,
        hotel_keys=5_000,
        physical_efficiency_pct=58.0,
        reuse_pct=18.0,
        desalination_lps=0.0,
        baseline_net_demand_hm3=28.0,
        baseline_reuse_pct=18.0,
        baseline_desal_lps=0.0,
        baseline_efficiency_pct=58.0,
    )
    improved_bal = compute_water_metabolism_balance(
        aquifer_dma_hm3=-13.488,
        depletion_rate_hm3_yr=-0.52,
        population=350_000,
        hotel_keys=5_200,
        physical_efficiency_pct=78.0,
        reuse_pct=70.0,
        desalination_lps=150.0,
        baseline_net_demand_hm3=28.0,
        baseline_reuse_pct=18.0,
        baseline_desal_lps=0.0,
        baseline_efficiency_pct=58.0,
    )
    assert float(improved_bal["projected_effective_balance_hm3_yr"]) > float(base_bal["projected_effective_balance_hm3_yr"])

    lim = compute_scope_data_limits("03003", language="es")
    gg = client.post("/api/twin/goal-gap", json={"scope_id": "03003"}).json()
    assert int(lim["data_envelope"]["population_2025"]) == int(gg["population_2025"])
    assert int(lim["data_envelope"]["projected_new_homes_2050"]) == int(gg["projected_new_homes_2050"])


def test_h5_truthful_labels_and_sensorthings_tags() -> None:
    assert {"OFICIAL", "MODELADO", "REFERENCIAL"}.issubset(LABEL_CLASSIFICATION_RULE.keys())
    cat = build_iso19115_metadata_catalog()
    recs_by_id = {x["identifier"]: x for x in cat["records"]}
    assert recs_by_id["topography_contours"]["data_nature"] == "MODELLED_ESTIMATE"

    things = client.get("/FROST-Server/v1.1/Things").json()["value"]
    weather_things = [t for t in things if t.get("properties", {}).get("category") == "weather"]
    assert weather_things
    for wt in weather_things:
        assert "SMN" not in wt["name"]
        assert "Open-Meteo NWP" in wt["name"]
        assert "MODELADO" in wt["properties"]["origin"]

    aquifer_things = [t for t in things if t.get("properties", {}).get("category") == "conagua_aquifer"]
    assert aquifer_things
    for at in aquifer_things:
        assert at["properties"]["feed_status"] == "ESTATICO_DOF_2023"
        assert "OFICIAL" in at["properties"]["origin"]
    lor_aq = next(at for at in aquifer_things if at["properties"].get("municipality_code") == "03009")
    assert lor_aq["properties"]["aquifer_code"] == "0329"


def test_h6_political_lens_bounded_and_wide_vvuq_spread() -> None:
    lenses_cabos = evaluate_all_decision_lenses("03008", use_bigquery=False)
    pol = next(l for l in lenses_cabos if l["lens_id"] == "LENS-02-POLITICAL-FEASIBILITY")
    assert float(pol["score_100"]) <= 68.5
    assert pol["verdict"] == "CONDICIONADO"
    assert "non_algorithmic_disclaimer" in pol

    sim = run_twin_simulation(scope_id="03003", scenario_name="COMPACT_SUSTAINABLE_2050", target_year=2050)
    pt_2050 = sim["trajectory"][-1]
    assert float(pt_2050["sdi_p90"]) - float(pt_2050["sdi_p10"]) >= 10.0

    traj, meta = compute_trajectory_vvuq(
        scope_id="03003",
        scenario_name="COMPACT_SUSTAINABLE_2050",
        levers=sim["levers"],
        trajectory=sim["trajectory"],
        use_bigquery=False,
        custom_levers_used=False,
    )
    assert float(traj[-1]["sdi_p90"]) - float(traj[-1]["sdi_p10"]) >= 10.0
    assert meta["standard"] and meta["engine_family"]


def test_h7_ageb_demographic_anomaly_flags() -> None:
    agebs = load_layer_geojson("agebs")["features"]
    assert len(agebs) == 1155
    props = [f["properties"] for f in agebs]
    assert all("demography_flag" in p and "pobtot_2025_reliable" in p for p in props)
    flagged = [p for p in props if not p.get("pobtot_2025_reliable", True)]
    assert len(flagged) >= 1


def test_h8_and_nivel_a_normative_matrix_and_pre_dictamen() -> None:
    z = _normalize_zoning_row({"land_use_code": "Área urbana actual", "category": "GREEN_OPEN_SPACE"})
    assert z["category"] == "URBAN_CONSOLIDATED"
    assert z["is_cadastral_parcel"] is False

    mat = client.get("/api/twin/normative-matrix").json()
    assert mat["instruments"]["03003"]["legal_status"] == "VIGENTE"
    assert "rechazada" in mat["instruments"]["03008"]["pending_note"].lower()

    payload = {
        "lon": -110.3128,
        "lat": 24.1426,
        "proyecto_nombre": "Conjunto Habitacional Prueba",
        "uso_propuesto": "habitacional",
        "superficie_predio_m2": 1000.0,
        "superficie_desplante_m2": 450.0,
        "superficie_construccion_m2": 900.0,
        "niveles_propuestos": 2,
        "viviendas_propuestas": 6,
        "language": "es",
    }
    pd_res = client.post("/api/twin/pre-dictamen", json=payload)
    assert pd_res.status_code == 200
    body = pd_res.json()
    assert len(body["gates"]) == 6
    assert body["audit"]["folio_hash"].startswith("BCS2050-PD-")
    assert body["instrument"]["legal_status"] == "VIGENTE"

    html_res = client.post("/api/twin/pre-dictamen/html", json=payload)
    assert html_res.status_code == 200
    assert "text/html" in html_res.headers["content-type"]
    assert body["audit"]["folio_hash"] in html_res.text


def test_h9_chat_covers_hazards_coastal_ecosystems_and_non_null_uris(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BCS2050_USE_VERTEX_STRATEGIST", "false")
    monkeypatch.setenv("BCS2050_USE_BIGQUERY", "false")

    q1 = client.post(
        "/api/twin/chat",
        json={"query": "¿Qué zonas de manglar y sitios Ramsar existen en BCS?", "scope_id": "03003", "language": "es"},
    )
    assert q1.status_code == 200
    b1 = q1.json()
    assert "manglar" in b1.get("answer_markdown", "").lower() or "ramsar" in b1.get("answer_markdown", "").lower()
    assert b1.get("citations")
    assert all(c.get("source_uri") is not None for c in b1["citations"])

    q2 = client.post(
        "/api/twin/chat",
        json={"query": "Riesgo de inundación TR100 en Cabo San Lucas", "scope_id": "03008", "language": "es"},
    )
    assert q2.status_code == 200
    b2 = q2.json()
    assert len(b2.get("answer_markdown", "")) > 80
    assert b2.get("citations")
    assert all(c.get("source_uri") is not None for c in b2["citations"])


def test_h10_ogc_real_offset_pagination_and_filters() -> None:
    res = client.get("/ogc/collections/buildings/items", params={"offset": 5000, "limit": 5})
    assert res.status_code == 200
    body = res.json()
    assert body["numberReturned"] == 5
    assert body["numberMatched"] > 5000
    rels = {lnk["rel"] for lnk in body["links"]}
    assert "next" in rels and "prev" in rels

    haz = client.get("/ogc/collections/hazard_atlas/items", params={"hazard_type": "flood_tr100", "limit": 5})
    assert haz.status_code == 200
    assert haz.json()["numberMatched"] >= 1


def test_h11_closed_official_consultation_rejects_pins() -> None:
    r = client.post(
        "/api/twin/participation",
        json={
            "lon": -109.91,
            "lat": 22.89,
            "category": "housing",
            "title": "Prueba El Tezal cerrado",
            "comment": "Intento de envío en periodo oficial cerrado.",
            "pmdu_period": "PMDU-LCB-2026",
            "author_alias": "Tester",
        },
    )
    assert r.status_code == 403

    lst = client.get("/api/twin/participation").json()
    demo_periods = [p for p in lst["pmdu_periods"] if p["status"] == "DEMO_SANDBOX"]
    assert len(demo_periods) >= 1


def test_h12_hardening_docs_commercial_client_config_and_frost_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404

    arch = client.get("/api/twin/architecture").json()
    assert "commercial_tiers" not in arch

    redacted = client.get("/api/twin/client-config")
    assert redacted.status_code == 200
    assert redacted.json().get("redacted") is True

    allowed_origin = get_allowed_origins()[0]
    unredacted = client.get("/api/twin/client-config", headers={"Origin": allowed_origin})
    assert unredacted.status_code == 200
    assert unredacted.json().get("redacted") is not True

    monkeypatch.setenv("BCS2050_REQUIRE_AUTH_FOR_EXPORTS", "true")
    monkeypatch.setenv("BCS2050_PLANNER_API_TOKENS", "test-secret-token")
    unauth = client.post(
        "/FROST-Server/v1.1/Observations",
        json={"Datastream": {"@iot.id": "ds-lapaz-weather-temp"}, "result": 28.5},
    )
    assert unauth.status_code == 401

    health = client.get("/api/twin/health").json()
    gov = client.get("/api/twin/governance/summary").json()
    assert health["capabilities"]["planner_rbac_enforced"] == gov["technical_controls"]["planner_rbac_enforced"]


def test_h13_primary_clinic_filter_and_tandeo_sanitizer() -> None:
    assert is_primary_clinic({"facility_name": "ALBERGUE ESCOLAR RURAL CCT 03DPR012"}) is False
    assert is_primary_clinic({"facility_name": "FARMACIA SIMILARES"}) is False
    assert is_primary_clinic({"facility_name": "HOSPITAL GENERAL JUAN MARIA DE SALVATIERRA"}) is True

    sample = {"dias": "2}9'", "horario_inicio": "00:00:00", "horario_fin": "00:00:00", "medidor": "'SI'"}
    _sanitize_tandeo_props(sample)
    assert "}" not in sample["dias"]
    assert sample["horario_inicio"] == "Sin horario reportado"
    assert sample["medidor"] == "SI"
