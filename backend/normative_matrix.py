"""Municipal Normative Zoning Matrix (PMDU/PDU) & Predio-Level Pre-Dictamen Evaluator (H8, Nivel A #2 & #3).

Provides:
1. Official zoning rule tables for La Paz (PMDU La Paz vigente) and Los Cabos (PDU 2040 2ª Act.
   BOGE 06-05-2013 VIGENTE; explicitly recording that the 3ª Act. 2040 was rejected by the State
   Government in 2025), plus generic statutory defaults for Comondú, Mulegé, and Loreto.
2. Deterministic 6-gate Pre-Dictamen evaluator for a selected point/building/zoning polygon and
   proposed architectural program (uso, m² predio, desplante, construcción, niveles, viviendas),
   returning checklist verdict, SHA-256 verification hash, statutory status, and printable HTML ficha.
"""

from __future__ import annotations

import hashlib
import html
import json
from datetime import datetime, timezone
from typing import Any

from backend.params_bcs2050 import CANONICAL_MUNICIPAL_AQUIFER, WATER_DOTACION_L_HAB_DAY

MUNICIPAL_INSTRUMENT_STATUS: dict[str, dict[str, Any]] = {
    "03003": {
        "municipality": "La Paz",
        "instrument_id": "PMDU-LPZ",
        "instrument_name": "PMDU del Centro de Población de La Paz (Carta Urbana Vigente)",
        "boge_date": "2018-07-10",
        "legal_status": "VIGENTE",
        "pending_note": "Actualización PMDU La Paz en proceso técnico (no publicada en BOGE; no sustituye norma vigente).",
    },
    "03008": {
        "municipality": "Los Cabos",
        "instrument_id": "PDU-LCB-2040-2DA",
        "instrument_name": "PDU 2040 SJC–CSL (2ª Actualización, BOGE 06-05-2013)",
        "boge_date": "2013-05-06",
        "legal_status": "VIGENTE",
        "pending_note": "Nota legal: La 3ª Actualización del PDU 2040 de Los Cabos fue rechazada por el Gobierno del Estado en 2025; rige la 2ª Actualización (2013).",
    },
    "03009": {
        "municipality": "Loreto",
        "instrument_id": "PDU-LOR-2023",
        "instrument_name": "PDU Loreto–Nopoló–Puerto Escondido (Vigente)",
        "boge_date": "2019-11-20",
        "legal_status": "VIGENTE",
        "pending_note": "Sujeto a restricciones ANP Parque Nacional Bahía de Loreto y ZOFEMAT.",
    },
    "03001": {
        "municipality": "Comondú",
        "instrument_id": "PDU-COM-CONSTITUCION",
        "instrument_name": "PDU Ciudad Constitución / Puerto San Carlos",
        "boge_date": "2016-09-15",
        "legal_status": "VIGENTE",
        "pending_note": "Acuífero Santo Domingo (0306) en déficit severo (-30.281 hm³/año); requiere factibilidad CONAGUA/OOMSAPAS.",
    },
    "03002": {
        "municipality": "Mulegé",
        "instrument_id": "PMDU-MUL",
        "instrument_name": "PMDU Mulegé / RB El Vizcaíno",
        "boge_date": "2017-04-20",
        "legal_status": "VIGENTE",
        "pending_note": "Aplican criterios de Reserva de la Biosfera El Vizcaíno y ANP costeras.",
    },
}

# Normative matrix keyed by normalized zone/category tokens
NORMATIVE_MATRIX: dict[str, dict[str, Any]] = {
    "H1": {
        "code": "H1",
        "label_es": "Habitacional Densidad Muy Baja / Unifamiliar",
        "cos_max": 0.55,
        "cus_max": 1.10,
        "max_levels": 2,
        "max_density_viv_ha": 25,
        "min_lot_m2": 300,
        "min_front_m": 12.0,
        "compatible_uses": ["habitacional"],
        "conditioned_uses": ["mixto", "equipamiento"],
        "prohibited_uses": ["industrial", "turistico"],
    },
    "H2": {
        "code": "H2-R",
        "label_es": "Habitacional Densidad Baja–Media Intraurbana",
        "cos_max": 0.65,
        "cus_max": 1.80,
        "max_levels": 3,
        "max_density_viv_ha": 55,
        "min_lot_m2": 140,
        "min_front_m": 7.5,
        "compatible_uses": ["habitacional", "mixto"],
        "conditioned_uses": ["comercial", "equipamiento"],
        "prohibited_uses": ["industrial"],
    },
    "H3": {
        "code": "H3-C",
        "label_es": "Habitacional Densidad Media–Alta Consolidada",
        "cos_max": 0.70,
        "cus_max": 2.80,
        "max_levels": 4,
        "max_density_viv_ha": 95,
        "min_lot_m2": 105,
        "min_front_m": 6.5,
        "compatible_uses": ["habitacional", "mixto", "comercial"],
        "conditioned_uses": ["equipamiento", "turistico"],
        "prohibited_uses": ["industrial"],
    },
    "H4": {
        "code": "H4",
        "label_es": "Habitacional Plurifamiliar Alta Densidad",
        "cos_max": 0.70,
        "cus_max": 4.20,
        "max_levels": 6,
        "max_density_viv_ha": 140,
        "min_lot_m2": 250,
        "min_front_m": 10.0,
        "compatible_uses": ["habitacional", "mixto", "comercial"],
        "conditioned_uses": ["turistico", "equipamiento"],
        "prohibited_uses": ["industrial"],
    },
    "MB": {
        "code": "MB-P",
        "label_es": "Mixto de Barrio / Corredor Urbano",
        "cos_max": 0.75,
        "cus_max": 3.00,
        "max_levels": 4,
        "max_density_viv_ha": 90,
        "min_lot_m2": 160,
        "min_front_m": 8.0,
        "compatible_uses": ["habitacional", "mixto", "comercial", "equipamiento"],
        "conditioned_uses": ["turistico"],
        "prohibited_uses": ["industrial"],
    },
    "CU": {
        "code": "CU-MC",
        "label_es": "Centro Urbano / Corredor Metropolitano",
        "cos_max": 0.80,
        "cus_max": 4.00,
        "max_levels": 5,
        "max_density_viv_ha": 120,
        "min_lot_m2": 180,
        "min_front_m": 8.0,
        "compatible_uses": ["mixto", "comercial", "habitacional", "equipamiento"],
        "conditioned_uses": ["turistico"],
        "prohibited_uses": ["industrial"],
    },
    "URBAN_CONSOLIDATED": {
        "code": "ZONA-URBANA-CONSOLIDADA",
        "label_es": "Área Urbana Actual Consolidada (requiere verificación en Carta Urbana oficial)",
        "cos_max": 0.70,
        "cus_max": 2.10,
        "max_levels": 3,
        "max_density_viv_ha": 65,
        "min_lot_m2": 120,
        "min_front_m": 7.0,
        "compatible_uses": ["habitacional", "mixto", "comercial"],
        "conditioned_uses": ["equipamiento", "turistico"],
        "prohibited_uses": ["industrial"],
    },
    "TUR": {
        "code": "TUR",
        "label_es": "Turístico Hotelero / Condohotelero",
        "cos_max": 0.45,
        "cus_max": 2.20,
        "max_levels": 5,
        "max_density_viv_ha": 60,
        "min_lot_m2": 1000,
        "min_front_m": 20.0,
        "compatible_uses": ["turistico", "mixto"],
        "conditioned_uses": ["comercial", "habitacional"],
        "prohibited_uses": ["industrial"],
    },
    "EQ": {
        "code": "EQ-EP",
        "label_es": "Equipamiento Urbano e Institucional",
        "cos_max": 0.60,
        "cus_max": 1.80,
        "max_levels": 3,
        "max_density_viv_ha": 0,
        "min_lot_m2": 400,
        "min_front_m": 15.0,
        "compatible_uses": ["equipamiento"],
        "conditioned_uses": ["comercial"],
        "prohibited_uses": ["habitacional", "industrial", "turistico"],
    },
    "AV": {
        "code": "AV-PRES",
        "label_es": "Áreas Verdes, Preservación Ecológica o Arroyo",
        "cos_max": 0.05,
        "cus_max": 0.05,
        "max_levels": 1,
        "max_density_viv_ha": 0,
        "min_lot_m2": 5000,
        "min_front_m": 30.0,
        "compatible_uses": [],
        "conditioned_uses": ["equipamiento"],
        "prohibited_uses": ["habitacional", "comercial", "turistico", "industrial"],
    },
    "IND": {
        "code": "IND",
        "label_es": "Industrial y Logístico",
        "cos_max": 0.70,
        "cus_max": 1.40,
        "max_levels": 2,
        "max_density_viv_ha": 0,
        "min_lot_m2": 600,
        "min_front_m": 15.0,
        "compatible_uses": ["industrial", "comercial"],
        "conditioned_uses": ["equipamiento"],
        "prohibited_uses": ["habitacional", "turistico"],
    },
}

_CATEGORY_TO_MATRIX_KEY: dict[str, str] = {
    "RESIDENTIAL": "H2",
    "MIXED_USE_CORRIDOR": "MB",
    "COMMERCIAL_SERVICES": "CU",
    "TOURISM_HOSPITALITY": "TUR",
    "PUBLIC_EQUIPMENT": "EQ",
    "GREEN_OPEN_SPACE": "AV",
    "CONSERVATION_RISK_BUFFER": "AV",
    "URBAN_CONSOLIDATED": "URBAN_CONSOLIDATED",
    "INDUSTRIAL_INFRASTRUCTURE": "IND",
}


def resolve_normative_rule(zoning_info: dict[str, Any] | None, mun_code: str = "03003") -> dict[str, Any]:
    """Resolve full normative rule & official BOGE instrument status for a zoning polygon."""
    inst = MUNICIPAL_INSTRUMENT_STATUS.get(mun_code, MUNICIPAL_INSTRUMENT_STATUS["03003"])
    raw_code = str((zoning_info or {}).get("land_use_code") or "").upper().strip()
    raw_cat = str((zoning_info or {}).get("category") or "").upper().strip()

    key = "URBAN_CONSOLIDATED"
    if "PRESERV" in raw_code or raw_cat == "CONSERVATION_RISK_BUFFER":
        key = "AV"
    elif "H4" in raw_code:
        key = "H4"
    elif "H3" in raw_code:
        key = "H3"
    elif "H2" in raw_code:
        key = "H2"
    elif "H1" in raw_code:
        key = "H1"
    elif "MB" in raw_code:
        key = "MB"
    elif "CU" in raw_code or "CENTRO" in raw_code:
        key = "CU"
    elif "TUR" in raw_code or raw_cat == "TOURISM_HOSPITALITY":
        key = "TUR"
    elif "EQ" in raw_code or raw_cat == "PUBLIC_EQUIPMENT":
        key = "EQ"
    elif "IND" in raw_code or raw_cat == "INDUSTRIAL_INFRASTRUCTURE":
        key = "IND"
    elif raw_cat in _CATEGORY_TO_MATRIX_KEY:
        key = _CATEGORY_TO_MATRIX_KEY[raw_cat]

    base = dict(NORMATIVE_MATRIX[key])
    # Preserve explicit polygon overrides if non-null and positive
    if zoning_info:
        if zoning_info.get("cos_max") is not None and float(zoning_info["cos_max"]) > 0:
            base["cos_max"] = round(float(zoning_info["cos_max"]), 2)
        if zoning_info.get("cus_max") is not None and float(zoning_info["cus_max"]) > 0:
            base["cus_max"] = round(float(zoning_info["cus_max"]), 2)
        if zoning_info.get("max_levels") is not None and int(zoning_info["max_levels"]) > 0:
            base["max_levels"] = int(zoning_info["max_levels"])
    return {
        **base,
        "source_zone_code": (zoning_info or {}).get("land_use_code") or base["code"],
        "source_category": raw_cat or "URBAN_CONSOLIDATED",
        "cos_cus_inferred": not bool(zoning_info and zoning_info.get("cos_max") and zoning_info.get("cus_max")),
        "instrument": inst,
    }


def get_normative_matrix_catalog(mun_code: str | None = None) -> dict[str, Any]:
    """Expose municipal normative matrix & BOGE instrument legal status."""
    return {
        "instruments": (
            {mun_code: MUNICIPAL_INSTRUMENT_STATUS[mun_code]}
            if mun_code and mun_code in MUNICIPAL_INSTRUMENT_STATUS
            else MUNICIPAL_INSTRUMENT_STATUS
        ),
        "zones": list(NORMATIVE_MATRIX.values()),
        "cadastral_disclaimer": (
            "Matriz basada en zonificación secundaria PMDU/PDU publicada. No sustituye clave catastral ni alineamiento y número oficial municipal."
        ),
    }


def evaluate_pre_dictamen(
    inspect_data: dict[str, Any],
    proposal: dict[str, Any],
    *,
    language: str = "es",
) -> dict[str, Any]:
    """Run deterministic 6-gate municipal pre-dictamen for a specific location + project proposal."""
    is_en = str(language).strip().lower().startswith("en")
    ageb = inspect_data.get("ageb") or {}
    zoning = inspect_data.get("zoning") or {}
    aquifer = inspect_data.get("aquifer") or {}
    tandeo = inspect_data.get("tandeo_lapaz") or {}
    anp = inspect_data.get("protected_area")
    poer = inspect_data.get("poer_uga") or {}
    hazard = inspect_data.get("hazard_zone") or {}
    ejido = inspect_data.get("ejido_or_reserve")
    substation = inspect_data.get("nearest_substation") or {}

    mun_code = str(zoning.get("mun_code") or ageb.get("municipality_code") or "03003")
    canon_aq = CANONICAL_MUNICIPAL_AQUIFER.get(mun_code, CANONICAL_MUNICIPAL_AQUIFER["03003"])
    norm = resolve_normative_rule(zoning, mun_code=mun_code)
    inst = norm["instrument"]

    uso = str(proposal.get("uso_propuesto") or "habitacional").strip().lower()
    lot_m2 = max(1.0, float(proposal.get("superficie_predio_m2") or 200.0))
    desplante_m2 = max(0.0, float(proposal.get("superficie_desplante_m2") or lot_m2 * 0.6))
    const_m2 = max(0.0, float(proposal.get("superficie_construccion_m2") or desplante_m2))
    niveles = max(1, int(proposal.get("niveles_propuestos") or 1))
    viviendas = max(0, int(proposal.get("viviendas_propuestas") or 0))
    proj_name = str(proposal.get("proyecto_nombre") or ("Proyecto Urbano" if not is_en else "Urban Project")).strip()

    cos_actual = round(desplante_m2 / lot_m2, 3)
    cus_actual = round(const_m2 / lot_m2, 3)
    density_actual = round((viviendas / (lot_m2 / 10_000.0)) if viviendas > 0 else 0.0, 1)

    gates: list[dict[str, Any]] = []

    # Gate 1: Land Use Compatibility
    if uso in norm["prohibited_uses"]:
        use_status = "NO_CUMPLE"
        use_msg = f"Uso '{uso}' PROHIBIDO en zona {norm['source_zone_code']} ({norm['code']})."
    elif uso in norm["compatible_uses"]:
        use_status = "CUMPLE"
        use_msg = f"Uso '{uso}' COMPATIBLE en zona {norm['source_zone_code']} ({norm['code']})."
    else:
        use_status = "CONDICIONADO"
        use_msg = f"Uso '{uso}' CONDICIONADO a dictamen de uso de suelo en zona {norm['source_zone_code']}."
    if norm["cos_cus_inferred"]:
        use_msg += " (Parámetros referenciales — validar en Carta Urbana oficial y catastro)."
    gates.append({"id": "uso_suelo", "label": "Uso de Suelo y Compatibilidad", "status": use_status, "detail": use_msg})

    # Gate 2: COS / CUS / Height
    cos_ok = cos_actual <= float(norm["cos_max"]) + 1e-6
    cus_ok = cus_actual <= float(norm["cus_max"]) + 1e-6
    lvl_ok = niveles <= int(norm["max_levels"])
    if cos_ok and cus_ok and lvl_ok:
        geom_status = "CUMPLE"
    elif not cus_ok or not lvl_ok:
        geom_status = "NO_CUMPLE"
    else:
        geom_status = "CONDICIONADO"
    geom_msg = (
        f"Propuesto COS {cos_actual:.2f} (máx {norm['cos_max']}), CUS {cus_actual:.2f} (máx {norm['cus_max']}), "
        f"{niveles} niveles (máx {norm['max_levels']})."
    )
    gates.append({"id": "cos_cus_altura", "label": "COS, CUS y Altura Máxima", "status": geom_status, "detail": geom_msg})

    # Gate 3: Density & Minimum Lot
    max_dens = float(norm.get("max_density_viv_ha") or 0)
    lot_ok = lot_m2 >= float(norm.get("min_lot_m2") or 120)
    dens_ok = viviendas == 0 or (max_dens > 0 and density_actual <= max_dens + 0.5)
    if viviendas > 0 and max_dens == 0:
        dens_status = "NO_CUMPLE"
    elif lot_ok and dens_ok:
        dens_status = "CUMPLE"
    elif not dens_ok:
        dens_status = "NO_CUMPLE"
    else:
        dens_status = "CONDICIONADO"
    dens_msg = (
        f"Predio {lot_m2:,.0f} m² (mín {norm['min_lot_m2']} m²); densidad {density_actual:.1f} viv/ha "
        f"(máx {max_dens:.0f} viv/ha)."
    )
    gates.append({"id": "densidad_lote", "label": "Densidad y Lote Mínimo", "status": dens_status, "detail": dens_msg})

    # Gate 4: Environmental & Hazard Restrictions (ANP / POER / Ejido / Hazard Atlas)
    haz_type = str(hazard.get("hazard_type") or "")
    haz_sev = str(hazard.get("severity") or "")
    restr_notes: list[str] = []
    if anp:
        restr_notes.append(f"Dentro de ANP ({anp.get('name') or anp.get('nombre') or 'CONANP'})")
    if haz_type in {"flood_tr100", "storm_surge"}:
        restr_notes.append(f"Polígono de riesgo ({haz_type} · {haz_sev})")
    if ejido:
        restr_notes.append(f"Régimen ejidal/reserva RAN ({ejido.get('name') or ejido.get('nucleo_agrario') or 'RAN'})")
    if poer:
        restr_notes.append(f"UGA POER: {poer.get('polit_amb') or poer.get('environmental_policy') or 'vigente'}")

    if anp or haz_type == "flood_tr100":
        restr_status = "NO_CUMPLE" if anp else "CONDICIONADO"
    elif restr_notes:
        restr_status = "CONDICIONADO"
    else:
        restr_status = "CUMPLE"
    gates.append(
        {
            "id": "restricciones_ambientales",
            "label": "ANP, POER y Atlas de Riesgos",
            "status": restr_status,
            "detail": "; ".join(restr_notes) if restr_notes else "Sin traslape con ANP ni polígono TR100 en capas cargadas.",
        }
    )

    # Gate 5: Water Feasibility (CONAGUA DMA + Tandeo)
    aq_code = str(aquifer.get("aquifer_code") or canon_aq["code"])
    aq_name = str(aquifer.get("aquifer_name") or canon_aq["name"])
    aq_dma = float(aquifer.get("dma_2023_hm3") if aquifer.get("dma_2023_hm3") is not None else canon_aq["dma_2023_hm3"])
    est_hab = max(viviendas * 3.1, const_m2 / 35.0 if viviendas == 0 else 0.0)
    water_m3_day = round(est_hab * WATER_DOTACION_L_HAB_DAY / 1000.0, 2)
    water_hm3_yr = round((water_m3_day * 365.0) / 1_000_000.0, 6)
    in_tandeo = bool(tandeo and tandeo.get("nombre"))
    if aq_dma < 0:
        wat_status = "CONDICIONADO"
        wat_msg = (
            f"Acuífero {aq_code} {aq_name} en déficit CONAGUA DOF 2023 (DMA {aq_dma:+.3f} hm³/año). "
            f"Demanda estimada: {water_m3_day:,.2f} m³/día ({water_hm3_yr:.5f} hm³/año). Requiere factibilidad OOMSAPAS / reúso."
        )
    else:
        wat_status = "CUMPLE"
        wat_msg = f"Acuífero {aq_code} {aq_name} (DMA {aq_dma:+.3f} hm³/año); demanda estimada {water_m3_day:,.2f} m³/día."
    if in_tandeo:
        wat_msg += f" Sector con tandeo OOMSAPAS: {tandeo.get('nombre')}."
    gates.append({"id": "factibilidad_hidrica", "label": "Factibilidad Hídrica (CONAGUA / OOMSAPAS)", "status": wat_status, "detail": wat_msg})

    # Gate 6: SIBCS Grid & Electrical Access
    sub_name = str(substation.get("name") or "Subestación SIBCS")
    sub_km = float(substation.get("distance_km") or 0.0)
    est_kva = round(max(5.0, const_m2 * 0.055), 1)
    if sub_km > 8.0 or mun_code in {"03003", "03008"}:
        elec_status = "CONDICIONADO"
        elec_msg = f"Subestación más cercana {sub_name} a {sub_km:.2f} km; demanda estimada {est_kva:.1f} kVA (solicitar factibilidad CFE)."
    else:
        elec_status = "CUMPLE"
        elec_msg = f"Subestación {sub_name} a {sub_km:.2f} km; demanda estimada {est_kva:.1f} kVA."
    gates.append({"id": "factibilidad_electrica", "label": "Factibilidad Eléctrica (CFE / SIBCS)", "status": elec_status, "detail": elec_msg})

    # Overall Verdict
    statuses = [g["status"] for g in gates]
    if "NO_CUMPLE" in statuses:
        verdict = "NO_FACTIBLE"
    elif not zoning:
        verdict = "REQUIERE_VALIDACION_CATASTRAL"
    elif "CONDICIONADO" in statuses:
        verdict = "CONDICIONADO"
    else:
        verdict = "PRE_FACTIBLE"

    ts_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    hash_payload = json.dumps(
        {
            "coords": inspect_data.get("coordinates"),
            "proj": proj_name,
            "uso": uso,
            "lot_m2": lot_m2,
            "cos": cos_actual,
            "cus": cus_actual,
            "niveles": niveles,
            "viviendas": viviendas,
            "verdict": verdict,
            "ts": ts_utc,
        },
        sort_keys=True,
    )
    audit_hash = hashlib.sha256(hash_payload.encode("utf-8")).hexdigest()[:16].upper()

    return {
        "verdict": verdict,
        "project_name": proj_name,
        "coordinates": inspect_data.get("coordinates"),
        "municipality_code": mun_code,
        "municipality_name": inst["municipality"],
        "instrument": inst,
        "zone_rule": norm,
        "proposed_metrics": {
            "uso_propuesto": uso,
            "superficie_predio_m2": lot_m2,
            "superficie_desplante_m2": desplante_m2,
            "superficie_construccion_m2": const_m2,
            "cos_propuesto": cos_actual,
            "cus_propuesto": cus_actual,
            "niveles_propuestos": niveles,
            "viviendas_propuestas": viviendas,
            "densidad_propuesta_viv_ha": density_actual,
            "demanda_agua_m3_dia": water_m3_day,
            "demanda_agua_hm3_yr": water_hm3_yr,
            "demanda_electrica_kva": est_kva,
        },
        "gates": gates,
        "audit": {
            "folio_hash": f"BCS2050-PD-{audit_hash}",
            "generated_at_utc": ts_utc,
            "sources": [
                f"{inst['instrument_name']} ({inst['boge_date']} · {inst['legal_status']})",
                "CONAGUA DOF 2023 Disponibilidad Media Anual",
                "SEMARNAT / CONANP ANP & POERBCS",
                "Zonificación Secundaria PMDU (sin clave catastral oficial)",
            ],
            "disclaimer": (
                "Pre-dictamen técnico orientativo generado por el Gemelo Digital BCS 2050. "
                "No constituye licencia de construcción, constancia de zonificación ni clave catastral oficial."
            ),
        },
    }


def render_pre_dictamen_html(pd: dict[str, Any]) -> str:
    """Render an institutional printable HTML sheet (Print to PDF in browser) for a Pre-Dictamen."""
    esc = html.escape
    coords = pd.get("coordinates") or {}
    inst = pd.get("instrument") or {}
    rule = pd.get("zone_rule") or {}
    pm = pd.get("proposed_metrics") or {}
    audit = pd.get("audit") or {}
    verdict = str(pd.get("verdict") or "CONDICIONADO")
    badge_bg = "#dc2626" if verdict == "NO_FACTIBLE" else ("#d97706" if "CONDICION" in verdict or "VALIDA" in verdict else "#15803d")

    gates_html = "".join(
        f"""
        <tr>
          <td style="padding:8px 10px;border-bottom:1px solid #e5e7eb;font-weight:600;">{esc(str(g['label']))}</td>
          <td style="padding:8px 10px;border-bottom:1px solid #e5e7eb;font-weight:700;color:{'#dc2626' if g['status']=='NO_CUMPLE' else ('#b45309' if g['status']=='CONDICIONADO' else '#15803d')};">{esc(str(g['status']))}</td>
          <td style="padding:8px 10px;border-bottom:1px solid #e5e7eb;">{esc(str(g['detail']))}</td>
        </tr>
        """
        for g in (pd.get("gates") or [])
    )

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <title>Pre-Dictamen Técnico · {esc(str(pd.get('project_name') or 'BCS2050'))}</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; color:#111827; margin:28px auto; max-width:920px; line-height:1.45; }}
    @media print {{ .no-print {{ display:none; }} body {{ margin:12mm; }} }}
    .card {{ border:1px solid #d1d5db; border-radius:10px; padding:16px 20px; margin-bottom:16px; }}
    .grid {{ display:grid; grid-template-columns:repeat(3,1fr); gap:10px; font-size:13px; }}
    table {{ width:100%; border-collapse:collapse; font-size:13px; }}
    th {{ text-align:left; background:#f3f4f6; padding:8px 10px; border-bottom:2px solid #d1d5db; }}
  </style>
</head>
<body>
  <div class="no-print" style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
    <span style="font-size:12px;color:#4b5563;">Gemelo Digital BCS 2050 · Ficha de Pre-Dictamen Orientativo</span>
    <button onclick="window.print()" style="background:#007aff;color:#fff;border:none;border-radius:8px;padding:8px 14px;font-weight:600;cursor:pointer;">Imprimir / Guardar PDF</button>
  </div>
  <div class="card" style="display:flex;justify-content:space-between;align-items:flex-start;gap:16px;">
    <div>
      <h1 style="margin:0 0 4px;font-size:20px;">Pre-Dictamen Técnico por Punto / Predio</h1>
      <p style="margin:0;color:#374151;font-size:13px;">
        <strong>Proyecto:</strong> {esc(str(pd.get('project_name')))} &nbsp;|&nbsp;
        <strong>Municipio:</strong> {esc(str(pd.get('municipality_name')))} ({esc(str(pd.get('municipality_code')))}) &nbsp;|&nbsp;
        <strong>Coord:</strong> {coords.get('lat')}, {coords.get('lon')}
      </p>
      <p style="margin:6px 0 0;color:#4b5563;font-size:12px;">
        <strong>Instrumento rector:</strong> {esc(str(inst.get('instrument_name')))} · Estatus: <strong>{esc(str(inst.get('legal_status')))}</strong>
      </p>
    </div>
    <div style="background:{badge_bg};color:#fff;padding:8px 14px;border-radius:8px;font-weight:700;font-size:13px;white-space:nowrap;">{esc(verdict)}</div>
  </div>
  <div class="card">
    <h2 style="margin:0 0 10px;font-size:15px;">Parámetros Propuestos vs. Matriz Normativa ({esc(str(rule.get('source_zone_code')))})</h2>
    <div class="grid">
      <div><strong>Uso propuesto:</strong> {esc(str(pm.get('uso_propuesto')))}</div>
      <div><strong>Predio:</strong> {pm.get('superficie_predio_m2', 0):,.1f} m²</div>
      <div><strong>Niveles:</strong> {pm.get('niveles_propuestos')} / máx {rule.get('max_levels')}</div>
      <div><strong>COS propuesto / máx:</strong> {pm.get('cos_propuesto')} / {rule.get('cos_max')}</div>
      <div><strong>CUS propuesto / máx:</strong> {pm.get('cus_propuesto')} / {rule.get('cus_max')}</div>
      <div><strong>Densidad:</strong> {pm.get('densidad_propuesta_viv_ha')} / máx {rule.get('max_density_viv_ha')} viv/ha</div>
      <div><strong>Demanda agua est.:</strong> {pm.get('demanda_agua_m3_dia')} m³/día</div>
      <div><strong>Carga eléctrica est.:</strong> {pm.get('demanda_electrica_kva')} kVA</div>
      <div><strong>Folio SHA-256:</strong> {esc(str(audit.get('folio_hash')))}</div>
    </div>
  </div>
  <div class="card">
    <h2 style="margin:0 0 8px;font-size:15px;">Evaluación Determinística (6 Compuertas Municipales)</h2>
    <table>
      <thead><tr><th>Compuerta</th><th>Estatus</th><th>Detalle Técnico</th></tr></thead>
      <tbody>{gates_html}</tbody>
    </table>
  </div>
  <div class="card" style="font-size:12px;color:#374151;background:#f9fafb;">
    <p style="margin:0 0 6px;"><strong>Nota jurídica del instrumento:</strong> {esc(str(inst.get('pending_note') or ''))}</p>
    <p style="margin:0 0 6px;"><strong>Trazabilidad ({esc(str(audit.get('generated_at_utc')))}):</strong> {esc(' · '.join(audit.get('sources') or []))}</p>
    <p style="margin:0;color:#991b1b;"><strong>Descargo:</strong> {esc(str(audit.get('disclaimer')))}</p>
  </div>
</body>
</html>"""
