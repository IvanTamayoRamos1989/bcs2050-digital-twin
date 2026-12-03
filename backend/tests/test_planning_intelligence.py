"""Unit and integration tests for BCS2050 hierarchical planning & regulatory intelligence."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

TWIN_ROOT = Path(__file__).resolve().parents[2]
if str(TWIN_ROOT) not in sys.path:
    sys.path.insert(0, str(TWIN_ROOT))

from backend import ai_strategist  # noqa: E402
from backend.planning_catalog import (  # noqa: E402
    CANONICAL_SECTORS,
    PLANNING_INSTRUMENTS_BY_ID,
    PLANNING_INSTRUMENTS_CATALOG,
    detect_planning_sectors,
    get_applicable_instruments,
)
from backend.security import RATE_LIMITER  # noqa: E402
from backend.server import app  # noqa: E402

client = TestClient(app)


@pytest.fixture(autouse=True)
def _reset_rate_limiter() -> None:
    RATE_LIMITER.reset()
    yield
    RATE_LIMITER.reset()


def test_catalog_covers_tiers_municipalities_and_sectors() -> None:
    tiers = {int(item["hierarchy_tier"]) for item in PLANNING_INSTRUMENTS_CATALOG}
    assert tiers == {1, 2, 3, 4}

    scopes = {item["scope_cvegeo"] for item in PLANNING_INSTRUMENTS_CATALOG}
    for mcode in ("03", "03001", "03002", "03003", "03008", "03009"):
        assert mcode in scopes

    sectors = {item["sector"] for item in PLANNING_INSTRUMENTS_CATALOG}
    for required in (
        "ordenamiento_territorial",
        "desarrollo_urbano",
        "energia",
        "movilidad_transporte",
        "agua",
        "medio_ambiente_anp",
        "economia_circular_residuos",
    ):
        assert required in sectors
        assert required in CANONICAL_SECTORS

    # Preserve existing graph instrument_ids
    for legacy_id in (
        "inst_prodesen",
        "inst_ley_aguas",
        "inst_pamrnt",
        "INST-FED-PLADESE-2025-2039",
        "inst_veda_1954",
        "INST-FED-PAMRNT-2025-2039",
        "INST-FED-LGEC-2026",
        "INST-FED-PNH-2026-2030",
        "inst_ped",
        "inst_poerbcs",
        "INST-BCS-RESIDUOS-EC-2026",
        "inst_pdu_lapaz",
        "inst_pdu_cabos",
        "inst_poel_cabos",
    ):
        assert legacy_id in PLANNING_INSTRUMENTS_BY_ID


def test_comondu_cascade_and_explicit_gap() -> None:
    res = get_applicable_instruments(scope_id="03001", query="¿Qué PMDU o PDU aplica en Comondú?")
    ids = {i["instrument_id"] for i in res["cascade"]}
    gap_ids = {g["instrument_id"] for g in res["gaps"]}

    assert "INST-MUN-03001-PMDU-2025" in ids
    assert PLANNING_INSTRUMENTS_BY_ID["INST-MUN-03001-PMDU-2025"]["status"] == "VIGENTE"
    assert "inst_poerbcs" in ids
    assert "GAP-MUN-03001-PDU" in gap_ids


def test_la_paz_cascade_and_status_honesty() -> None:
    res = get_applicable_instruments(scope_id="03003", query="Zonificación PDUCP y PMDU en La Paz", max_items=40)
    by_id = {i["instrument_id"]: i for i in res["cascade"]}
    gap_ids = {g["instrument_id"] for g in res["gaps"]}

    for expected_id in (
        "inst_pdu_lapaz",
        "INST-MUN-03003-APSRDU-BARRILES-2024",
        "INST-MUN-03003-APSRDU-TODOS-SANTOS-2024",
        "INST-MUN-03003-PPDU-PLANES-SARGENTO-2024",
        "INST-MUN-03003-PMDU-ACTA-2025",
    ):
        assert expected_id in by_id
    assert by_id["INST-MUN-03003-PMDU-ACTA-2025"]["status"] == "APROBADO_SIN_BOGE"
    assert "GAP-MUN-03003-PMDU-TEXTO" in gap_ids


def test_energy_and_mobility_sector_detection_and_cascade() -> None:
    assert "energia" in detect_planning_sectors("Restricciones de red SIBCS en PLADESE y PAMRNT")
    assert "movilidad_transporte" in detect_planning_sectors("Movilidad, transporte público, carreteras SICT y PIMUS")

    res_en = get_applicable_instruments(scope_id="03", query="PLADESE y PAMRNT para el SIBCS", sectors=["energia"])
    en_ids = {i["instrument_id"] for i in res_en["cascade"]}
    assert "INST-FED-PLADESE-2025-2039" in en_ids
    assert "INST-FED-PAMRNT-2025-2039" in en_ids

    res_mob = get_applicable_instruments(scope_id="03008", query="Transporte público y movilidad en Los Cabos", sectors=["movilidad_transporte"])
    mob_ids = {i["instrument_id"] for i in res_mob["cascade"]}
    mob_gaps = {g["instrument_id"] for g in res_mob["gaps"]}
    assert "INST-FED-SICT-PSICT-2025-2030" in mob_ids
    assert "INST-EST-LEY-MOVILIDAD-BCS-2023" in mob_ids
    assert "INST-EST-LEY-TRANSPORTE-BCS" in mob_ids
    assert "INST-MUN-03008-MANUAL-CALLES-2025" in mob_ids
    assert "GAP-EST-MOVILIDAD-BCS" in mob_gaps
    assert "GAP-MUN-03008-PIMUS" in mob_gaps


def test_fase2_instruments_indexed_and_pnd_enot_gap_closed() -> None:
    expected_fase2_ids = {
        "INST-FED-PND-2025-2030",
        "INST-FED-ENOT-2020-2040",
        "INST-FED-PNOTDU-2021-2024",
        "INST-EST-LEY-MOVILIDAD-BCS-2023",
        "INST-EST-LEY-TRANSPORTE-BCS",
        "INST-ANP-BALANDRA-2015",
        "INST-MUN-03008-MANUAL-CALLES-2025",
        "INST-MUN-03008-REE-ESTERO-SJC-2026",
    }
    assert expected_fase2_ids.issubset(PLANNING_INSTRUMENTS_BY_ID.keys())
    for iid in expected_fase2_ids:
        assert PLANNING_INSTRUMENTS_BY_ID[iid]["gcs_pdf_uri"]
    assert PLANNING_INSTRUMENTS_BY_ID["INST-EST-LDU-BCS"]["effective_year"] == 2025
    assert "GAP-FED-PND-ENOT" not in PLANNING_INSTRUMENTS_BY_ID

    res_lp = get_applicable_instruments(
        scope_id="03003",
        query="PND 2025-2030, ENOT, Balandra y desarrollo urbano en La Paz",
    )
    lp_ids = {i["instrument_id"] for i in res_lp["cascade"]}
    assert "INST-ANP-BALANDRA-2015" in lp_ids
    assert {"INST-FED-PND-2025-2030", "INST-FED-ENOT-2020-2040"} & lp_ids

    res_lc = get_applicable_instruments(
        scope_id="03008",
        query="Estero San José del Cabo conservación humedal",
    )
    lc_ids = {i["instrument_id"] for i in res_lc["cascade"]}
    assert "INST-MUN-03008-REE-ESTERO-SJC-2026" in lc_ids


def test_api_planning_instruments_endpoint() -> None:
    resp = client.get("/api/twin/planning-instruments", params={"scope_id": "03001"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["scope_id"] == "03001"
    assert data["municipality_codes"] == ["03001"]
    assert any(item["instrument_id"] == "INST-MUN-03001-PMDU-2025" for item in data["cascade"])
    assert any(gap["instrument_id"] == "GAP-MUN-03001-PDU" for gap in data["gaps"])
    assert len(data["prelacion_rules"]) >= 4


def test_chat_integrates_planning_intelligence_rag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BCS2050_USE_BIGQUERY", "false")
    monkeypatch.setenv("BCS2050_USE_VERTEX_STRATEGIST", "true")

    fake_catalog = get_applicable_instruments(
        scope_id="03001",
        query="¿Qué establece el PMDU de Comondú y qué instrumentos federales y estatales aplican?",
    )
    fake_plan_intel = {
        "catalog": fake_catalog,
        "normative_chunks": [
            {
                "chunk_id": "INST-MUN-03001-PMDU-2025__abc123",
                "instrument_id": "INST-MUN-03001-PMDU-2025",
                "instrument_name": "Programa Municipal de Desarrollo Urbano (PMDU) de Comondú (Julio 2025, coord. SEDATU)",
                "hierarchy_tier": 4,
                "sector": "desarrollo_urbano",
                "municipality_code": "03001",
                "effective_year": 2025,
                "status": "VIGENTE",
                "source_uri": "gs://bcs2050-lake-bronze/...",
                "page_or_section": "pp. 1–3",
                "distance": 0.1823,
                "chunk_text": "[Instrumento: PMDU Comondú | Nivel: 4] El PMDU de Comondú organiza el desarrollo urbano de Ciudad Constitución, Ciudad Insurgentes y Puerto San Carlos bajo coordinación SEDATU.",
            }
        ],
    }

    captured_prompt: dict[str, str] = {}

    class _FakeModels:
        def generate_content(self, **kwargs):  # type: ignore[no-untyped-def]
            captured_prompt["contents"] = str(kwargs.get("contents", ""))
            return types.SimpleNamespace(
                text=(
                    "A nivel federal rige la LGAHOTDU [OFICIAL], a nivel estatal el POERBCS 2026 [OFICIAL] "
                    "y a nivel municipal el PMDU de Comondú Julio 2025 (pp. 1–3) [OFICIAL], con brecha explícita de PDUs de centro de población."
                )
            )

    class _FakeClient:
        def __init__(self, **kwargs):  # type: ignore[no-untyped-def]
            self.models = _FakeModels()

    import google.genai  # type: ignore[import-untyped]

    monkeypatch.setattr(google.genai, "Client", _FakeClient)

    with (
        patch.object(ai_strategist, "retrieve_bigquery_rag_chunks", return_value=[]),
        patch.object(ai_strategist, "retrieve_implan_loscabos_context", return_value={"connected": False}),
        patch.object(ai_strategist, "retrieve_planning_intelligence", return_value=fake_plan_intel),
    ):
        resp = client.post(
            "/api/twin/chat",
            json={
                "query": "¿Qué establece el PMDU de Comondú y qué instrumentos federales y estatales aplican?",
                "scope_id": "03001",
                "language": "es",
            },
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["engine_mode"] == "vertex_gemini_grounded"
    assert "planning_catalog.hierarchy_v3" in body["tools_used"]
    assert "bigquery.planning_instruments_rag" in body["tools_used"]
    assert any(c["doc_id"] == "INST-MUN-03001-PMDU-2025" and c["page_or_section"] == "pp. 1–3" for c in body["citations"])
    assert "planning_framework" in captured_prompt["contents"]
    assert "GAP-MUN-03001-PDU" in captured_prompt["contents"]
