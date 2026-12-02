"""Regression & acceptance test suite for Round-3 Digital Twin UX & Intelligence fixes (X-01..X-40)."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

TWIN_ROOT = Path(__file__).resolve().parents[2]
if str(TWIN_ROOT) not in sys.path:
    sys.path.insert(0, str(TWIN_ROOT))

from backend.ai_strategist import _extract_gemini_stream_delta, answer_strategist_chat_grounded  # noqa: E402
from backend.realtime_traffic import RealtimeTrafficHub  # noqa: E402
from backend.scenario_lab import list_best_practice_playbooks  # noqa: E402
from backend.server import app  # noqa: E402
from workers.physics_engines.arroyo_flood_sfincs import run_arroyo_flood_sfincs  # noqa: E402

client = TestClient(app)


def test_x02_simulation_and_optimizer_cached_fast_repeat() -> None:
    payload = {
        "scope_id": "03008",
        "scenario_name": "COMPACT_SUSTAINABLE_2050",
        "target_year": 2050,
        "custom_levers": {"infill_share_pct": 64, "ptar_reuse_target_pct": 70},
        "enforce_data_limits": True,
        "language": "es",
    }
    r1 = client.post("/api/twin/simulate", json=payload)
    assert r1.status_code == 200
    t0 = time.perf_counter()
    r2 = client.post("/api/twin/simulate", json=payload)
    elapsed = time.perf_counter() - t0
    assert r2.status_code == 200
    assert r2.json()["sdi_score_2050"] == r1.json()["sdi_score_2050"]
    assert elapsed < 1.0

    opt1 = client.post("/api/twin/scenarios/optimize", json={"scope_id": "03008", "objective": "balanced_sdi", "language": "es"})
    assert opt1.status_code == 200
    t1 = time.perf_counter()
    opt2 = client.post("/api/twin/scenarios/optimize", json={"scope_id": "03008", "objective": "balanced_sdi", "language": "es"})
    opt_elapsed = time.perf_counter() - t1
    assert opt2.status_code == 200
    assert len(opt2.json()["pareto_options"]) == 3
    assert opt_elapsed < 1.0


def test_x04_service_desert_card_consolidated_and_enriched() -> None:
    res = client.get("/api/twin/recommendations/03003?language=es")
    assert res.status_code == 200
    cards = res.json()["priority_actions"]
    desert = next((c for c in cards if c["id"] == "REC-EQUITY-02"), None)
    assert desert is not None
    assert desert.get("buildings_3d_count", 0) >= 15
    assert desert.get("population_2025", 0) >= 800
    assert isinstance(desert.get("nearest_health"), dict)
    assert "lon" in desert["nearest_health"] and "lat" in desert["nearest_health"]
    assert isinstance(desert.get("nearest_transit"), dict)
    assert "lon" in desert["nearest_transit"] and "lat" in desert["nearest_transit"]


def test_x26_spanish_spelling_no_superzana() -> None:
    bp = list_best_practice_playbooks("03", language="es")
    titles = " | ".join(p["title"] for p in bp["playbooks"])
    assert "Superzana" not in titles
    assert "Supermanzana" in titles


def test_x30_x31_comparative_clinic_worst_access_query() -> None:
    res = client.post(
        "/api/twin/chat",
        json={
            "query": "Compara La Paz y Los Cabos: ¿cuál tiene peor acceso a clínicas?",
            "scope_id": "03003",
            "scenario_name": "COMPACT_SUSTAINABLE_2050",
            "language": "es",
        },
    )
    assert res.status_code == 200
    body = res.json()
    ans = body["answer_markdown"]
    assert "La Paz" in ans and "Los Cabos" in ans
    assert "79.6" in ans or "79" in ans
    ma = body["map_action"]
    assert ma["intent"] == "walkable_15m_deficit"
    assert "Peor" in ma["title"] or "Worst" in ma["title"]
    # X-34 exact count identity & X-36 cited_locations
    hl_feats = (ma.get("highlight_geojson") or {}).get("features") or []
    assert ma["matched_count"] == len(hl_feats)
    assert len(body.get("cited_locations") or []) >= 2


def test_x32_storm_surge_colonias_ranking() -> None:
    body = answer_strategist_chat_grounded(
        query="¿Qué colonias o zonas están más expuestas a marea de tormenta <6m en Los Cabos?",
        scope_id="03008",
        scenario_name="COMPACT_SUSTAINABLE_2050",
        language="es",
    )
    ans = body["answer_markdown"]
    assert "%" in ans
    assert "AGEB" in ans
    assert len(body.get("cited_locations") or []) >= 3


def test_x33_streaming_delta_preserves_whitespace() -> None:
    chunk = SimpleNamespace(text=" across ")
    assert _extract_gemini_stream_delta(chunk) == " across "
    chunk2 = SimpleNamespace(
        text=None,
        candidates=[
            SimpleNamespace(
                content=SimpleNamespace(parts=[SimpleNamespace(text=" is now", thought=False)])
            )
        ],
    )
    assert _extract_gemini_stream_delta(chunk2) == " is now"


def test_x40_sfincs_p95_and_marine_cap_metadata() -> None:
    sf = run_arroyo_flood_sfincs(
        {"city_slug": "cabo_san_lucas", "return_period_yr": 100, "suds_coverage_pct": 20.0, "slr_m": 0.25}
    )
    summary = sf["summary"]
    assert "p95_depth_m" in summary
    assert 0.0 <= float(summary["max_depth_m"]) <= 6.0
    assert float(summary["p95_depth_m"]) <= float(summary["max_depth_m"])

    hub = RealtimeTrafficHub()
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    hub._vessels_map = {
        f"345000{i:03d}": {
            "mmsi": f"345000{i:03d}",
            "name": f"VESSEL {i}",
            "type": "Cargo",
            "lon": -110.3 + (i % 10) * 0.01,
            "lat": 24.1 + (i // 10) * 0.01,
            "sog": 10.0,
            "corridor_zone": "bcs_waters",
            "last_seen_at": now_iso,
        }
        for i in range(260)
    }
    mar_res = hub.get_marine_overlay()
    assert mar_res is not None
    mar, _meta = mar_res
    assert mar["total_detected"] == 260
    assert mar["capped"] is True
    assert mar["count"] == mar["cap_limit"] == 250
