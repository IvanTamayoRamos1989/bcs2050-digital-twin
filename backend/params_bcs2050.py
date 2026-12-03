"""Single-Source-of-Truth Empirical & Modeled Parameter Table (params_bcs2050).

Shared deterministically across Goals, Scenarios, Optimization, Spatial Store, and
AI Strategist so SWRO energy, unit CAPEX, housing water demand, infill density,
and solar yield never diverge across panels or chat answers.
"""

from __future__ import annotations

from typing import Any

PARAMS_BCS2050: dict[str, dict[str, Any]] = {
    "desal_energy_kwh_per_m3": {
        "key": "desal_energy_kwh_per_m3",
        "value": 3.8,
        "unit": "kWh/m³",
        "source": "IDA / CONAGUA SWRO Specific Energy Benchmark",
        "date": "2024-06",
        "classification": "MODELED",
        "notes_es": "Consumo eléctrico específico de planta desaladora por ósmosis inversa marina (3.5–4.0 kWh/m³).",
        "notes_en": "Specific electrical energy intensity for seawater reverse osmosis (3.5–4.0 kWh/m³).",
    },
    "desal_capex_mdp_per_lps": {
        "key": "desal_capex_mdp_per_lps",
        "value": 5.20,
        "unit": "MDP / lps",
        "source": "CONAGUA / BANOBRAS · Desaladora Los Cabos II (250 lps ≈ 1,300 MDP)",
        "date": "2024-09",
        "classification": "MODELED",
        "notes_es": "Costo unitario total instalado (obra marina, planta SWRO y conducción) por litro por segundo.",
        "notes_en": "Installed turnkey CAPEX per liter-per-second capacity (intake, SWRO plant & outfall).",
    },
    "water_dotacion_l_hab_day": {
        "key": "water_dotacion_l_hab_day",
        "value": 240.0,
        "unit": "L/hab/día",
        "source": "CONAGUA / OOMSAPAS BCS",
        "date": "2023-12",
        "classification": "OFFICIAL",
        "notes_es": "Dotación urbana de referencia por habitante en Baja California Sur.",
        "notes_en": "Official urban residential per-capita water allowance in Baja California Sur.",
    },
    "water_dotacion_l_key_day": {
        "key": "water_dotacion_l_key_day",
        "value": 650.0,
        "unit": "L/cuarto/día",
        "source": "FONATUR / OOMSAPAS Los Cabos",
        "date": "2023-12",
        "classification": "MODELED",
        "notes_es": "Demanda hídrica promedio por cuarto hotelero ocupado.",
        "notes_en": "Average water demand per occupied resort hotel key.",
    },
    "persons_per_dwelling": {
        "key": "persons_per_dwelling",
        "value": 3.1,
        "unit": "hab/viv",
        "source": "INEGI Censo de Población y Vivienda 2020 (BCS)",
        "date": "2021-01",
        "classification": "OFFICIAL",
        "notes_es": "Promedio de ocupantes por vivienda particular habitada en BCS.",
        "notes_en": "Official average occupants per inhabited dwelling in BCS.",
    },
    "m2_per_dwelling": {
        "key": "m2_per_dwelling",
        "value": 95.0,
        "unit": "m²/viv",
        "source": "IMPLAN PMDU BCS (vivienda media + áreas comunes)",
        "date": "2024-03",
        "classification": "MODELED",
        "notes_es": "Superficie construida promedio (CUS) equivalente por vivienda de redensificación.",
        "notes_en": "Equivalent average built floor area per infill dwelling unit.",
    },
    "infill_eligible_capture_rate": {
        "key": "infill_eligible_capture_rate",
        "value": 0.25,
        "unit": "ratio",
        "source": "IMPLAN PMDU H2-R Análisis de Redensificación",
        "date": "2024-03",
        "classification": "MODELED",
        "notes_es": "Fracción del margen neto (CUS permitido − existente) aprovechable al horizonte 2050.",
        "notes_en": "Realistic 2050 redevelopment capture share of remaining allowable CUS envelope.",
    },
    "infill_max_homes_per_ha": {
        "key": "infill_max_homes_per_ha",
        "value": 26.0,
        "unit": "viv/ha",
        "source": "PMDU Z2/Z3 Techo de Densificación Urbana",
        "date": "2024-03",
        "classification": "MODELED",
        "notes_es": "Tope densimétrico de absorción intraurbana adicional sin saturación vial local.",
        "notes_en": "Incremental urban infill absorption cap per AGEB hectare under PMDU Z2/Z3.",
    },
    "solar_yield_kwh_per_kwp_yr": {
        "key": "solar_yield_kwh_per_kwp_yr",
        "value": 1720.0,
        "unit": "kWh/kWp/año",
        "source": "Global Solar Atlas / NREL NSRDB (BCS)",
        "date": "2024-01",
        "classification": "OFFICIAL",
        "notes_es": "Factor específico de generación fotovoltaica en cubierta para Baja California Sur.",
        "notes_en": "Specific rooftop PV generation yield factor for Baja California Sur.",
    },
    "sibcs_min_reserve_margin_pct": {
        "key": "sibcs_min_reserve_margin_pct",
        "value": 12.0,
        "unit": "%",
        "source": "CENACE Código de Red · Sistema Aislado SIBCS",
        "date": "2024-05",
        "classification": "OFFICIAL",
        "notes_es": "Margen operativo mínimo de reserva rodante en el sistema eléctrico aislado SIBCS.",
        "notes_en": "CENACE minimum operating reserve margin for the isolated SIBCS grid.",
    },
    "sibcs_substation_alert_ratio": {
        "key": "sibcs_substation_alert_ratio",
        "value": 0.85,
        "unit": "ratio",
        "source": "CFE Distribución Baja California · Subestaciones",
        "date": "2024-05",
        "classification": "OFFICIAL",
        "notes_es": "Umbral de saturación nodal en subestación que activa alerta de capacidad local.",
        "notes_en": "Local substation loading threshold triggering nodal capacity alerts.",
    },
    "population_annual_growth_base_pct": {
        "key": "population_annual_growth_base_pct",
        "value": 1.4,
        "unit": "%/año",
        "source": "INEGI Censo 2020 + Encuesta Intercensal 2025 / CONAPO",
        "date": "2025-06",
        "classification": "OFFICIAL",
        "notes_es": "Tasa base de crecimiento demográfico desacelerado a 2050; Los Cabos calibrado por crecimiento intercensal 2020–2025.",
        "notes_en": "Baseline decelerated population growth rate to 2050; Los Cabos calibrated to intercensal EIC 2020–2025 momentum.",
    },
}

DESAL_ENERGY_KWH_PER_M3 = float(PARAMS_BCS2050["desal_energy_kwh_per_m3"]["value"])
DESAL_CAPEX_MDP_PER_LPS = float(PARAMS_BCS2050["desal_capex_mdp_per_lps"]["value"])
WATER_DOTACION_L_HAB_DAY = float(PARAMS_BCS2050["water_dotacion_l_hab_day"]["value"])
PERSONS_PER_DWELLING = float(PARAMS_BCS2050["persons_per_dwelling"]["value"])
M2_PER_DWELLING = float(PARAMS_BCS2050["m2_per_dwelling"]["value"])
INFILL_CAPTURE_RATE = float(PARAMS_BCS2050["infill_eligible_capture_rate"]["value"])
INFILL_MAX_HOMES_PER_HA = float(PARAMS_BCS2050["infill_max_homes_per_ha"]["value"])
SOLAR_YIELD_KWH_PER_KWP_YR = float(PARAMS_BCS2050["solar_yield_kwh_per_kwp_yr"]["value"])
SIBCS_MIN_RESERVE_MARGIN_PCT = float(PARAMS_BCS2050["sibcs_min_reserve_margin_pct"]["value"])
SIBCS_SUBSTATION_ALERT_RATIO = float(PARAMS_BCS2050["sibcs_substation_alert_ratio"]["value"])

# H2: Single Source of Truth CONAGUA DOF 2023 aquifer attribution per municipality & statewide
CANONICAL_MUNICIPAL_AQUIFER: dict[str, dict[str, Any]] = {
    "03001": {"code": "0306", "name": "SANTO DOMINGO", "dma_2023_hm3": -30.281, "depletion_rate_hm3_yr": -1.26},
    "03002": {"code": "0303", "name": "SAN IGNACIO", "dma_2023_hm3": -3.128, "depletion_rate_hm3_yr": -0.28},
    "03003": {"code": "0324", "name": "LA PAZ", "dma_2023_hm3": -13.488, "depletion_rate_hm3_yr": -0.37},
    "03008": {"code": "0317", "name": "CABO SAN LUCAS", "dma_2023_hm3": -24.070, "depletion_rate_hm3_yr": -1.62},
    "03009": {"code": "0329", "name": "SAN JUAN B. LONDO", "dma_2023_hm3": -2.577, "depletion_rate_hm3_yr": -0.12},
}

CANONICAL_STATE_AQUIFER_TOTALS: dict[str, Any] = {
    "bcs_39_net_dma_hm3": -89.200,
    "bcs_21_deficit_sum_hm3": -105.127,
    "polygons_40_incl_0228_hm3": -79.493,
    "source": "CONAGUA DOF 2023 (Acuerdo 653 acuíferos)",
}


def project_2050_demography(population_2025: float, persons_per_dwelling: float = PERSONS_PER_DWELLING) -> tuple[int, int, float]:
    """Unified 2025->2050 demographic cohort baseline (+28.7% decelerated horizon) shared across all modules (H4)."""
    pop = max(1, int(round(float(population_2025 or 0))))
    new_people = max(1, round(pop * 0.287))
    new_homes = max(1, round(new_people / max(1.5, float(persons_per_dwelling))))
    # Equivalent initial annual growth rate such that 25 * annual_g * (1 - 0.18) == new_people
    implied_annual_g = round(new_people / (25.0 * 0.82), 1)
    return new_people, new_homes, implied_annual_g


def desal_lps_to_mw(lps: float) -> float:
    """Convert SWRO desalination capacity (lps) to continuous electrical load (MW): lps * 3.6 * kWh/m³ / 1000."""
    return round(max(0.0, float(lps)) * 3.6 * DESAL_ENERGY_KWH_PER_M3 / 1000.0, 2)


def desal_lps_to_capex_mdp(lps: float) -> float:
    """Convert SWRO desalination capacity (lps) to turnkey investment (MDP) using unified unit cost."""
    return round(max(0.0, float(lps)) * DESAL_CAPEX_MDP_PER_LPS, 1)


def homes_to_water_demand_hm3_yr(homes: float) -> float:
    """Convert residential dwellings count into gross urban water demand (hm³/yr) using PARAMS_BCS2050."""
    pop = max(0.0, float(homes)) * PERSONS_PER_DWELLING
    hm3 = (pop * WATER_DOTACION_L_HAB_DAY * 365.0) / 1_000_000_000.0
    return round(hm3, 6 if hm3 < 1.0 else 3)


def get_params_catalog(language: str = "es") -> dict[str, Any]:
    """Return full normalized parameters table for UI auditability & AI Strategist citations."""
    lang = "en" if str(language).strip().lower().startswith("en") else "es"
    rows = []
    for k, p in PARAMS_BCS2050.items():
        rows.append(
            {
                "key": k,
                "value": p["value"],
                "unit": p["unit"],
                "source": p["source"],
                "date": p["date"],
                "classification": p["classification"],
                "note": p["notes_en"] if lang == "en" else p["notes_es"],
            }
        )
    return {
        "table": "params_bcs2050",
        "count": len(rows),
        "parameters": rows,
    }
