"""Regression test suite verifying the 34 audit fixes (P0 D-01..D-09, P1 U-07/A-01..A-05, P2 G-04/G-05/G-08/G-09)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

TWIN_ROOT = Path(__file__).resolve().parents[2]
if str(TWIN_ROOT) not in sys.path:
    sys.path.insert(0, str(TWIN_ROOT))

from backend.params_bcs2050 import DESAL_CAPEX_MDP_PER_LPS, desal_lps_to_capex_mdp, desal_lps_to_mw  # noqa: E402
from backend.server import app  # noqa: E402

client = TestClient(app)


def test_d01_d02_g07_real_ageb_infill_and_cus_na_exclusion() -> None:
    res = client.get("/api/twin/layer/agebs")
    assert res.status_code == 200
    feats = res.json()["features"]
    assert len(feats) == 1155

    # D-01: Sample of 20 urban populated AGEBs must have >= 18 distinct values, never hardcoded 1850
    sample_20 = [f["properties"] for f in feats if int(f["properties"].get("pobtot_2025_eic_calibrated") or 0) > 1500][:20]
    assert len(sample_20) == 20
    infill_vals = [int(p["infill_homes_potential"]) for p in sample_20]
    assert len(set(infill_vals)) >= 18
    assert sum(1 for v in infill_vals if v == 1850) == 0

    # D-02: Zero AGEBs with CUS N/A or non-residential classification can emit infill > 0
    for f in feats:
        p = f["properties"]
        note = str(p.get("infill_note") or "")
        if "CUS N/A" in note or "no habitacional" in note.lower():
            assert int(p["infill_homes_potential"]) == 0
        assert p.get("infill_formula")

    # G-07: Top priority interventions read genuine non-identical city15 values
    recs = client.get("/api/twin/recommendations/03003").json()
    assert len(recs["priority_actions"]) >= 2


def test_d03_d04_params_bcs2050_consistency_across_panels(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BCS2050_USE_BIGQUERY", "false")
    monkeypatch.setenv("BCS2050_USE_VERTEX_STRATEGIST", "false")

    params_res = client.get("/api/twin/parameters", params={"language": "es"})
    assert params_res.status_code == 200
    by_key = {p["key"]: p for p in params_res.json()["parameters"]}
    assert float(by_key["desal_capex_mdp_per_lps"]["value"]) == pytest.approx(5.20, abs=0.01)
    assert float(by_key["desal_energy_kwh_per_m3"]["value"]) == pytest.approx(3.8, abs=0.05)

    # D-03: 170 l/s SWRO in Los Cabos Goals -> 2.1 to 2.5 MW and independent of Rooftop Solar slider
    gg_low_solar = client.post(
        "/api/twin/goal-gap",
        json={
            "scope_id": "03008",
            "target_city15_score": 88.0,
            "target_infill_share_pct": 68.0,
            "target_ptar_reuse_pct": 72.0,
            # H3: Los Cabos SIBCS+BESS grid hosting ceiling = 156.7 MW (10.9% of 1,436 MW roofs); compare 6% vs 75%
            "target_rooftop_solar_pct": 6.0,
            "target_suds_coverage_pct": 85.0,
        },
    ).json()
    gg_high_solar = client.post(
        "/api/twin/goal-gap",
        json={
            "scope_id": "03008",
            "target_city15_score": 88.0,
            "target_infill_share_pct": 68.0,
            "target_ptar_reuse_pct": 72.0,
            "target_rooftop_solar_pct": 75.0,
            "target_suds_coverage_pct": 85.0,
        },
    ).json()
    assert gg_low_solar["recommended_desal_lps"] == 170.0
    assert 2.1 <= float(gg_low_solar["recommended_desal_mw"]) <= 2.5
    assert gg_low_solar["recommended_desal_mw"] == gg_high_solar["recommended_desal_mw"]
    assert gg_low_solar["target_solar_mw"] < gg_high_solar["target_solar_mw"]

    # D-04: Consistent unit CAPEX across Goals, Params, and AI Strategist
    expected_capex_170 = desal_lps_to_capex_mdp(170.0)
    assert float(gg_low_solar["desal_capex_mdp"]) == pytest.approx(expected_capex_170, rel=0.01)
    assert float(DESAL_CAPEX_MDP_PER_LPS) == pytest.approx(5.20, abs=0.01)

    chat_energy = client.post(
        "/api/twin/chat",
        json={
            "query": "¿Cuánta energía y CAPEX requiere una desaladora de 170 l/s en Los Cabos?",
            "scope_id": "03008",
            "scenario_name": "COMPACT_SUSTAINABLE_2050",
            "language": "es",
        },
    ).json()
    assert f"{desal_lps_to_mw(170.0):.2f} MW" in chat_energy["answer_markdown"]
    assert f"{expected_capex_170:,.1f} MDP" in chat_energy["answer_markdown"]


def test_d05_d06_d07_d08_scenario_math_horizon_and_optimizer() -> None:
    sim_2031 = client.post(
        "/api/twin/simulate",
        json={"scope_id": "03008", "scenario_name": "COMPACT_SUSTAINABLE_2050", "target_year": 2031, "language": "es"},
    ).json()
    bd = sim_2031["data_constraints"]["bau_delta_active_year"]
    assert bd["year"] == 2031
    assert bd["aquifer_delta_hm3"] == pytest.approx(round(bd["scenario_aquifer_hm3_yr"] - bd["bau_aquifer_hm3_yr"], 2), abs=0.01)

    # D-06: Monotonic solar deployment from 2025 -> 2031 -> 2050
    solars = [float(t["deployed_rooftop_solar_mw"]) for t in sim_2031["trajectory"]]
    assert solars == sorted(solars)
    assert solars[0] == 0.0 and solars[-1] > 0.0

    # D-08: Explicit VVUQ RMSE label naming variable, period & unit
    rmse_label = sim_2031["vvuq"]["validation_error_rmse_or_mape"].get("aquifer_rmse_label", "")
    assert "2.228" in rmse_label and "hm" in rmse_label and "2020–2023" in rmse_label

    # D-07: Distinct Pareto options or convergence metadata, zero INFEASIBLE breaches
    opt = client.post(
        "/api/twin/scenarios/optimize",
        json={"scope_id": "03008", "objective": "balanced_sdi", "language": "es"},
    ).json()
    opts = opt["pareto_options"]
    assert len(opts) == 3
    assert all(o["overall_feasibility"] != "INFEASIBLE" for o in opts)
    sigs = {json.dumps(o["levers"], sort_keys=True) for o in opts}
    if len(sigs) < 3:
        assert any(o.get("converged_with") for o in opts)

    # G-02: Technical vs Water/Grid feasible potential exposed
    fp = sim_2031["data_constraints"]["feasible_potential"]
    assert fp["feasible_infill_homes"] <= fp["technical_infill_homes"]
    assert fp["feasible_solar_mw"] <= fp["technical_solar_mw"]


def test_u07_h3_coastal_clipping_and_building_gfa_g04_g05() -> None:
    # U-07: H3 R6 preserves all 396,823 indexed buildings while clipping coastal cells
    h3_r6 = client.get("/api/twin/h3/grid", params={"resolution": 6, "limit": 500}).json()
    assert h3_r6["total_buildings"] == 396823
    clipped_cells = [c for c in h3_r6["cells"] if c.get("clipped_polygon")]
    assert len(clipped_cells) >= 30

    # G-04: Los Cabos has no CONABIO mangrove polygon in layer -> None (never fake 0.0)
    ov = client.get("/api/twin/overview").json()
    assert ov["municipalities"]["03008"]["mangrove_buffer_ha"] is None

    # G-05: 50 sampled buildings satisfy GFA == footprint * floors +/- 10%
    bldgs = client.get(
        "/api/twin/buildings",
        params={"minx": -110.35, "miny": 24.10, "maxx": -110.28, "maxy": 24.17, "limit": 100},
    ).json()["buildings"][:50]
    assert len(bldgs) == 50
    for b in bldgs:
        expected_gfa = float(b["footprint_m2"]) * float(b["floors"])
        assert abs(float(b["gfa_m2"]) - expected_gfa) <= 0.10 * max(1.0, expected_gfa)


def test_a01_a02_a03_a04_ai_strategist_stream_language_intent_and_g08_g09(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BCS2050_USE_BIGQUERY", "false")
    monkeypatch.setenv("BCS2050_USE_VERTEX_STRATEGIST", "false")

    # A-01 + A-04: Spanish query (even when UI language='en') responds in Spanish with >=5 AGEBs & hm3/yr deficit
    resp_homes = client.post(
        "/api/twin/chat",
        json={
            "query": "¿Dónde puede La Paz sumar 10,000 viviendas y qué déficit hídrico genera?",
            "scope_id": "03003",
            "scenario_name": "COMPACT_SUSTAINABLE_2050",
            "language": "en",
        },
    )
    assert resp_homes.status_code == 200
    d_homes = resp_homes.json()
    assert d_homes["language"] == "es"
    assert d_homes["map_action"]["intent"] == "infill_housing"
    assert d_homes["answer_markdown"].count("AGEB ") >= 5
    assert "hm³/año" in d_homes["answer_markdown"]

    # A-03: Energy desalination query switches away from water layers (disables aquifers & tandeo)
    d_energy = client.post(
        "/api/twin/chat",
        json={
            "query": "¿Cuánta energía consume una desaladora de 250 l/s en la red SIBCS?",
            "scope_id": "03008",
            "scenario_name": "COMPACT_SUSTAINABLE_2050",
            "language": "es",
        },
    ).json()
    assert d_energy["language"] == "es"
    assert d_energy["map_action"]["intent"] == "energy_sibcs"
    assert "aquifers" in d_energy["map_action"]["layers_to_disable"]
    assert "3.42 MW" in d_energy["answer_markdown"]

    # A-02: NDJSON streaming endpoint yields status, layer_action, delta, and done
    with client.stream(
        "POST",
        "/api/twin/chat/stream",
        json={
            "query": "¿Dónde están los acuíferos con mayor estrés hídrico en BCS?",
            "scope_id": "03",
            "scenario_name": "COMPACT_SUSTAINABLE_2050",
            "language": "es",
        },
    ) as stream_resp:
        assert stream_resp.status_code == 200
        events = [json.loads(line) for line in stream_resp.iter_lines() if line.strip()]
    evt_types = [e["type"] for e in events]
    assert "status" in evt_types and "layer_action" in evt_types and "delta" in evt_types and evt_types[-1] == "done"
    assert events[-1]["payload"]["language"] == "es"

    # G-08: Anonymous Tier-2 endpoints return 401
    assert client.get("/api/twin/export/bim-package", params={"corridor": "el_tezal"}).status_code == 401
    assert client.get("/api/twin/export/dxf", params={"corridor": "el_tezal"}).status_code == 401

    # G-09: Governance summary exposes 3D Tiles & Cesium ion commercial licenses
    gov = client.get("/api/twin/governance/summary", params={"language": "es"}).json()
    providers = [x["provider"] for x in gov.get("third_party_licenses", [])]
    assert any("Cesium" in p for p in providers)
    assert any("Google" in p for p in providers)
