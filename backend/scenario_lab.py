"""Best-Practice, Data-Bounded Scenario Lab for the BCS2050 Digital Twin.

Grounds interactive counterfactual testing in global municipal statutory benchmarks
(TOP_50_OFFICIAL_URBAN_PLANS) while bounding levers and feasibility checks against
measured Baja California Sur hydrological, electrical (SIBCS), land/ANP, climate,
and municipal fiscal (SHCP-CEPEP / Ramo 33) datasets.
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any

from backend.config import use_bigquery
from backend.params_bcs2050 import (
    DESAL_CAPEX_MDP_PER_LPS,
    DESAL_ENERGY_KWH_PER_M3,
    SIBCS_MIN_RESERVE_MARGIN_PCT,
    SIBCS_SUBSTATION_ALERT_RATIO,
    desal_lps_to_capex_mdp,
    desal_lps_to_mw,
    homes_to_water_demand_hm3_yr,
    project_2050_demography,
)
from backend.spatial_store import load_layer_geojson, load_summary
from ontology_engine.analyzer import load_territory_ontology_profile
from ontology_engine.scenario_simulator import CANONICAL_SCENARIOS, HORIZON_YEARS, ScenarioLevers, simulate_scenario

try:
    from data_layer.top50_urban_plans_catalog import TOP_50_OFFICIAL_URBAN_PLANS
except Exception:  # pragma: no cover - fallback when standalone without catalog
    TOP_50_OFFICIAL_URBAN_PLANS = []

_BENCHMARK_INDEX: dict[str, Any] = {
    getattr(p, "benchmark_id", ""): p
    for p in TOP_50_OFFICIAL_URBAN_PLANS
    if getattr(p, "benchmark_id", None)
}

_SWRO_MW_PER_LPS = desal_lps_to_mw(1.0)  # Canonical ~0.01368 MW/lps from 3.8 kWh/m³
_SWRO_MDP_PER_LPS = DESAL_CAPEX_MDP_PER_LPS  # Canonical 5.20 MDP/lps (SHCP-CEPEP)

_SL_CACHE_LOCK = threading.Lock()
_PROFILE_CACHE: dict[tuple[str, bool], tuple[float, dict[str, Any]]] = {}
_LIMITS_CACHE: dict[tuple[str, bool, str], tuple[float, dict[str, Any]]] = {}
_OPT_CACHE: dict[tuple[str, str, bool, str], tuple[float, dict[str, Any]]] = {}
_SL_CACHE_TTL_SEC = 300.0


def load_profile_cached(scope_id: str, use_bigquery_flag: bool) -> dict[str, Any]:
    """Thread-safe 5-minute TTL cache for territory ontology profiles to eliminate repeated BigQuery latency (X-02)."""
    key = (scope_id, bool(use_bigquery_flag))
    now = time.monotonic()
    with _SL_CACHE_LOCK:
        hit = _PROFILE_CACHE.get(key)
        if hit and (now - hit[0]) < _SL_CACHE_TTL_SEC:
            return hit[1]
    prof = load_territory_ontology_profile(scope_id, use_bigquery=use_bigquery_flag)
    with _SL_CACHE_LOCK:
        _PROFILE_CACHE[key] = (time.monotonic(), prof)
    return prof


def filter_agebs_for_scope(scope_id: str) -> list[dict[str, Any]]:
    """Return AGEB property dicts belonging to any state, corridor, or municipal scope."""
    agebs = load_layer_geojson("agebs").get("features", [])
    if scope_id in {"03001", "03002", "03003", "03008", "03009"}:
        return [f["properties"] for f in agebs if f["properties"].get("municipality_code") == scope_id]
    if scope_id == "CORR-SUR-CABOS":
        return [f["properties"] for f in agebs if f["properties"].get("municipality_code") == "03008"]
    if scope_id == "CORR-CENTRO-LA-PAZ":
        return [f["properties"] for f in agebs if f["properties"].get("municipality_code") == "03003"]
    if scope_id == "CORR-VALLE-COMONDU":
        return [f["properties"] for f in agebs if f["properties"].get("municipality_code") == "03001"]
    if scope_id == "CORR-NORTE-LORETO-MULEGE":
        return [f["properties"] for f in agebs if f["properties"].get("municipality_code") in {"03002", "03009"}]
    return [f["properties"] for f in agebs]


_FALLBACK_BENCHMARK_META: dict[str, dict[str, Any]] = {
    "BENCH-PLAN-001": {"global_rank": 1, "city": "Paris", "country": "France", "plan_official_title": "PLU Bioclimatique de Paris", "enacting_government": "Ville de Paris", "adoption_year": 2024, "official_portal_url": "https://www.paris.fr/pages/le-plan-local-d-urbanisme-plu-2329"},
    "BENCH-PLAN-002": {"global_rank": 2, "city": "Barcelona", "country": "Spain", "plan_official_title": "MPGM Eixos Verds & Superilles Barcelona", "enacting_government": "Ajuntament de Barcelona", "adoption_year": 2022, "official_portal_url": "https://ajuntament.barcelona.cat/superilles/es/"},
    "BENCH-PLAN-003": {"global_rank": 3, "city": "Vienna", "country": "Austria", "plan_official_title": "STEP 2025 & Smart Klima City Strategie Wien", "enacting_government": "Stadt Wien MA 18", "adoption_year": 2014, "official_portal_url": "https://www.wien.gv.at/stadtentwicklung/strategien/step/step2025/"},
    "BENCH-PLAN-004": {"global_rank": 4, "city": "Copenhagen", "country": "Denmark", "plan_official_title": "Cloudburst Management Plan & Finger Plan", "enacting_government": "City of Copenhagen", "adoption_year": 2012, "official_portal_url": "https://kk.dk/"},
    "BENCH-PLAN-006": {"global_rank": 6, "city": "Singapore", "country": "Singapore", "plan_official_title": "URA Master Plan & PUB Four National Taps (NEWater)", "enacting_government": "URA & PUB Singapore", "adoption_year": 2019, "official_portal_url": "https://www.ura.gov.sg/Corporate/Planning/Master-Plan"},
    "BENCH-PLAN-013": {"global_rank": 13, "city": "Tucson", "country": "United States", "plan_official_title": "Plan Tucson & One Water 2100 Master Plan", "enacting_government": "City of Tucson", "adoption_year": 2023, "official_portal_url": "https://www.tucsonaz.gov/"},
    "BENCH-PLAN-014": {"global_rank": 14, "city": "Phoenix", "country": "United States", "plan_official_title": "PlanPHX & Desert Shade Cooling Plan", "enacting_government": "City of Phoenix", "adoption_year": 2025, "official_portal_url": "https://www.phoenix.gov/"},
    "BENCH-PLAN-015": {"global_rank": 15, "city": "Las Vegas", "country": "United States", "plan_official_title": "SNWA Water Resource Plan & 2050 Master Plan", "enacting_government": "City of Las Vegas & SNWA", "adoption_year": 2021, "official_portal_url": "https://www.snwa.com/"},
    "BENCH-PLAN-017": {"global_rank": 17, "city": "San Diego", "country": "United States", "plan_official_title": "Pure Water San Diego & Climate Action Plan", "enacting_government": "City of San Diego", "adoption_year": 2022, "official_portal_url": "https://www.sandiego.gov/"},
    "BENCH-PLAN-019": {"global_rank": 19, "city": "Abu Dhabi", "country": "United Arab Emirates", "plan_official_title": "Plan Abu Dhabi 2030 & Estidama Pearl System", "enacting_government": "Abu Dhabi DMT", "adoption_year": 2020, "official_portal_url": "https://www.dmt.gov.ae/"},
    "BENCH-PLAN-020": {"global_rank": 20, "city": "Perth", "country": "Australia", "plan_official_title": "Perth & Peel @ 3.5 Million & Groundwater Replenishment", "enacting_government": "WA DPLH & Water Corp", "adoption_year": 2018, "official_portal_url": "https://www.watercorporation.com.au/"},
    "BENCH-PLAN-022": {"global_rank": 22, "city": "Cape Town", "country": "South Africa", "plan_official_title": "Municipal Spatial Development Framework & Water Strategy", "enacting_government": "City of Cape Town", "adoption_year": 2023, "official_portal_url": "https://www.capetown.gov.za/"},
    "BENCH-PLAN-031": {"global_rank": 31, "city": "Freiburg im Breisgau", "country": "Germany", "plan_official_title": "Flächennutzungsplan & Vauban Solar Charter", "enacting_government": "Stadt Freiburg", "adoption_year": 2020, "official_portal_url": "https://www.freiburg.de/"},
    "BENCH-PLAN-045": {"global_rank": 45, "city": "Hermosillo", "country": "Mexico", "plan_official_title": "PDU Hermosillo 2040 & Infraestructura Verde", "enacting_government": "IMPLAN Hermosillo", "adoption_year": 2021, "official_portal_url": "https://www.implanhermosillo.gob.mx/"},
    "BENCH-PLAN-050": {"global_rank": 50, "city": "Los Cabos", "country": "Mexico", "plan_official_title": "PMDU San José del Cabo y Cabo San Lucas 2040", "enacting_government": "IMPLAN Los Cabos", "adoption_year": 2023, "official_portal_url": "https://implanloscabos.mx/"},
}


def _resolve_benchmark_refs(benchmark_ids: list[str]) -> list[dict[str, Any]]:
    refs: list[dict[str, Any]] = []
    for bid in benchmark_ids:
        spec = _BENCHMARK_INDEX.get(bid)
        if spec is not None:
            refs.append(
                {
                    "benchmark_id": spec.benchmark_id,
                    "global_rank": spec.global_rank,
                    "city": spec.city,
                    "country": spec.country,
                    "plan_official_title": spec.plan_official_title,
                    "enacting_government": spec.enacting_government,
                    "adoption_year": spec.adoption_year,
                    "official_portal_url": spec.official_portal_url,
                }
            )
        elif bid in _FALLBACK_BENCHMARK_META:
            refs.append({"benchmark_id": bid, **_FALLBACK_BENCHMARK_META[bid]})
    return refs


BEST_PRACTICE_PLAYBOOKS: list[dict[str, Any]] = [
    {
        "id": "BP_SINGAPORE_TUCSON_WATER_LOOP",
        "base_scenario_name": "COMPACT_SUSTAINABLE_2050",
        "benchmark_ids": ["BENCH-PLAN-006", "BENCH-PLAN-013", "BENCH-PLAN-020"],
        "benchmark_cities": "Singapore · Tucson · Perth",
        "title_es": "Ciclo Hídrico Cero Déficit",
        "title_en": "Zero-Deficit Arid Water Loop",
        "doctrine_tag_es": "Reúso 78% + Recarga",
        "doctrine_tag_en": "78% Reuse + Recharge",
        "subtitle_es": "Modelo NEWater + One Water: reemplaza extracción acuífera con Línea Morada y eficiencia física.",
        "subtitle_en": "NEWater + One Water model: displaces aquifer overdraft via purple-line reuse and NRW efficiency.",
        "rule_es": "Prioriza reúso terciario PTAR y reducción de fugas antes de ampliar desalación intensiva en energía SIBCS.",
        "rule_en": "Prioritizes tertiary WWTP reuse and leak abatement before adding SIBCS-heavy SWRO desalination.",
        "recommended_layers": ["h3Grid", "aquifers", "waterNetworkLc", "tandeo"],
        "levers": {
            "water_efficiency_target_pct": 80.0,
            "ptar_reuse_target_pct": 78.0,
            "desalination_added_lps": 225.0,
            "infill_share_pct": 62.0,
            "target_infill_density_hab_ha": 64.0,
            "suds_coverage_pct": 75.0,
            "distributed_solar_share_pct": 36.0,
            "tourism_demand_multiplier": 1.05,
            "climate_recharge_shock_pct": -4.0,
            "annual_capex_boost_pct": 28.0,
        },
    },
    {
        "id": "BP_PARIS_BARCELONA_15MIN_SUPERZANA",
        "base_scenario_name": "COMPACT_SUSTAINABLE_2050",
        "benchmark_ids": ["BENCH-PLAN-001", "BENCH-PLAN-002", "BENCH-PLAN-003"],
        "benchmark_cities": "Paris · Barcelona · Vienna",
        "title_es": "Supermanzana Árida & Ciudad 15-Min",
        "title_en": "Arid Superblocks & 15-Min City",
        "doctrine_tag_es": "Infill 78% + 15-Min",
        "doctrine_tag_en": "78% Infill + 15-Min",
        "subtitle_es": "Contención de expansión periférica con redensificación intraurbana servida y ejes verdes sombreados.",
        "subtitle_en": "Curbs peripheral sprawl via serviced urban infill intensification and shaded civic green axes.",
        "rule_es": "Aplica factor de biotopo árido (CBS >= 0.30) y topes Z2/Z3 de redensificación dentro de perímetros servidos.",
        "rule_en": "Applies an arid biotope permeability factor (CBS >= 0.30) and Z2/Z3 infill inside serviced urban cores.",
        "recommended_layers": ["h3Grid", "buildings3d", "zoning", "transit", "services"],
        "levers": {
            "water_efficiency_target_pct": 74.0,
            "ptar_reuse_target_pct": 70.0,
            "desalination_added_lps": 125.0,
            "infill_share_pct": 78.0,
            "target_infill_density_hab_ha": 74.0,
            "suds_coverage_pct": 84.0,
            "distributed_solar_share_pct": 40.0,
            "tourism_demand_multiplier": 1.0,
            "climate_recharge_shock_pct": 0.0,
            "annual_capex_boost_pct": 30.0,
        },
    },
    {
        "id": "BP_COPENHAGEN_HERMOSILLO_SPONGE_ARROYO",
        "base_scenario_name": "COMPACT_SUSTAINABLE_2050",
        "benchmark_ids": ["BENCH-PLAN-004", "BENCH-PLAN-045", "BENCH-PLAN-050"],
        "benchmark_cities": "Copenhagen · Hermosillo · Los Cabos",
        "title_es": "Ciudad Esponja & Blindaje Ciclónico",
        "title_en": "Arroyo Sponge-City Flood Shield",
        "doctrine_tag_es": "SUDS 90% + Arroyos",
        "doctrine_tag_en": "90% SUDS + Wadis",
        "subtitle_es": "Convierte cauces federales y bulevares en corredores de retención ciclónica y recarga aluvial.",
        "subtitle_en": "Turns federal arroyo corridors and streets into cyclone detention parks and alluvial recharge basins.",
        "rule_es": "Combina parques lineales de retención Tr=100 en arroyos torrenciales con pavimentos permeables en Z1–Z3.",
        "rule_en": "Pairs 100-yr arroyo linear detention parks with permeable street SUDS across urban Z1–Z3 zones.",
        "recommended_layers": ["h3Grid", "arroyosRivers", "hazardAtlas", "coastalEcosystems"],
        "levers": {
            "water_efficiency_target_pct": 75.0,
            "ptar_reuse_target_pct": 68.0,
            "desalination_added_lps": 150.0,
            "infill_share_pct": 66.0,
            "target_infill_density_hab_ha": 62.0,
            "suds_coverage_pct": 90.0,
            "distributed_solar_share_pct": 42.0,
            "tourism_demand_multiplier": 1.0,
            "climate_recharge_shock_pct": -12.0,
            "annual_capex_boost_pct": 32.0,
        },
    },
    {
        "id": "BP_LAS_VEGAS_CAPE_TOWN_TOURISM_CAP",
        "base_scenario_name": "HIGH_GROWTH_TOURISM_STRESS",
        "benchmark_ids": ["BENCH-PLAN-015", "BENCH-PLAN-022", "BENCH-PLAN-017"],
        "benchmark_cities": "Las Vegas · Cape Town · San Diego",
        "title_es": "Turismo Bajo Capacidad de Carga",
        "title_en": "Tourism Carrying-Capacity Cap",
        "doctrine_tag_es": "Cuota Hotelera + Reúso",
        "doctrine_tag_en": "Resort Water Budget",
        "subtitle_es": "Exige a nuevos cuartos hoteleros reúso en circuito cerrado y eficiencia neta cero sobre acuíferos.",
        "subtitle_en": "Conditions resort expansion on closed-loop non-potable reuse and zero net aquifer drawdown.",
        "rule_es": "Condiciona licencias hoteleras a reúso PTAR >= 70%, xerojardinería y aportación a desalación-solar.",
        "rule_en": "Conditions hotel permits on >= 70% PTAR reuse, desert xeriscaping, and dedicated desal-solar offsets.",
        "recommended_layers": ["h3Grid", "aquifers", "airportsPortsMarinas", "anps"],
        "levers": {
            "water_efficiency_target_pct": 82.0,
            "ptar_reuse_target_pct": 76.0,
            "desalination_added_lps": 275.0,
            "infill_share_pct": 64.0,
            "target_infill_density_hab_ha": 66.0,
            "suds_coverage_pct": 70.0,
            "distributed_solar_share_pct": 38.0,
            "tourism_demand_multiplier": 1.20,
            "climate_recharge_shock_pct": -6.0,
            "annual_capex_boost_pct": 26.0,
        },
    },
    {
        "id": "BP_FREIBURG_ABU_DHABI_SOLAR_MICROGRID",
        "base_scenario_name": "COMPACT_SUSTAINABLE_2050",
        "benchmark_ids": ["BENCH-PLAN-031", "BENCH-PLAN-019", "BENCH-PLAN-014"],
        "benchmark_cities": "Freiburg · Abu Dhabi · Phoenix",
        "title_es": "Microrred Solar & Alivio SIBCS",
        "title_en": "Solar Roofs & SIBCS Grid Relief",
        "doctrine_tag_es": "Solar 52% + Estidama",
        "doctrine_tag_en": "52% Solar + Cooling",
        "subtitle_es": "Solar distribuida con BESS en techos urbanos y código bioclimático para recortar pico eléctrico SIBCS.",
        "subtitle_en": "Pairs rooftop solar + BESS with passive desert cooling codes to shave isolated SIBCS summer peaks.",
        "rule_es": "Despliega PV + almacenamiento BESS en grandes techos comerciales/residenciales respetando hosting SIBCS.",
        "rule_en": "Deploys commercial/residential rooftop PV + BESS up to isolated SIBCS substation hosting capacity.",
        "recommended_layers": ["h3Grid", "powerGrid", "buildings3d"],
        "levers": {
            "water_efficiency_target_pct": 74.0,
            "ptar_reuse_target_pct": 66.0,
            "desalination_added_lps": 150.0,
            "infill_share_pct": 68.0,
            "target_infill_density_hab_ha": 65.0,
            "suds_coverage_pct": 76.0,
            "distributed_solar_share_pct": 52.0,
            "tourism_demand_multiplier": 1.05,
            "climate_recharge_shock_pct": -2.0,
            "annual_capex_boost_pct": 25.0,
        },
    },
    {
        "id": "BP_UNCONSTRAINED_STRESS_CONTROL",
        "base_scenario_name": "HIGH_GROWTH_TOURISM_STRESS",
        "benchmark_ids": ["BENCH-PLAN-050"],
        "benchmark_cities": "IPCC SSP5-8.5 · Stress Control",
        "title_es": "Control Estrés Sin Límites",
        "title_en": "Unconstrained Growth Stress Test",
        "doctrine_tag_es": "Control Ruptura Datos",
        "doctrine_tag_en": "Data-Breach Control",
        "subtitle_es": "Expansión turística y periférica (+55%) con choque climático (-18%): útil para probar topes de datos.",
        "subtitle_en": "High tourism sprawl (+55%) under climate shock (-18%): benchmark showing exact data-limit breaches.",
        "rule_es": "Demuestra por qué rebasar capacidad acuífera, eléctrica y fiscal dispara alertas estructurales en BCS.",
        "rule_en": "Demonstrates where exceeding BCS hydrological, SIBCS grid, and fiscal envelopes triggers breaches.",
        "recommended_layers": ["h3Grid", "aquifers", "hazardAtlas", "powerGrid"],
        "levers": {
            "water_efficiency_target_pct": 56.0,
            "ptar_reuse_target_pct": 22.0,
            "desalination_added_lps": 475.0,
            "infill_share_pct": 22.0,
            "target_infill_density_hab_ha": 36.0,
            "suds_coverage_pct": 18.0,
            "distributed_solar_share_pct": 10.0,
            "tourism_demand_multiplier": 1.55,
            "climate_recharge_shock_pct": -18.0,
            "annual_capex_boost_pct": 5.0,
        },
    },
]

_PLAYBOOK_BY_ID: dict[str, dict[str, Any]] = {p["id"]: p for p in BEST_PRACTICE_PLAYBOOKS}


def _round_to_step(val: float, step: float) -> float:
    if step <= 0:
        return round(val, 2)
    return round(round(val / step) * step, 2)


def compute_scope_data_limits(scope_id: str, language: str = "es") -> dict[str, Any]:
    """Derive deterministic, real-data lever bounds and physical envelope for a BCS scope."""
    lang = "en" if str(language).strip().lower().startswith("en") else "es"
    bq_flag = use_bigquery()
    lim_key = (scope_id, bq_flag, lang)
    now = time.monotonic()
    with _SL_CACHE_LOCK:
        hit = _LIMITS_CACHE.get(lim_key)
        if hit and (now - hit[0]) < _SL_CACHE_TTL_SEC:
            return hit[1]
    profile = load_profile_cached(scope_id, bq_flag)
    summary = load_summary()
    agebs = filter_agebs_for_scope(scope_id)

    mun_map = summary.get("municipalities") or {}
    if scope_id in mun_map and mun_map[scope_id].get("population_2025"):
        pop_2025 = int(mun_map[scope_id]["population_2025"])
    elif scope_id == "03" and (summary.get("state") or {}).get("population_2025"):
        pop_2025 = int(summary["state"]["population_2025"])
    else:
        pop_2025 = int(profile.get("population") or 100_000)
    projected_new_people_2050, projected_new_homes_2050, _ = project_2050_demography(pop_2025)

    if scope_id in mun_map:
        infill_cap_homes = int(mun_map[scope_id].get("infill_homes_potential") or 0)
        solar_pot_mw = float(mun_map[scope_id].get("solar_mw") or 0.0)
        scope_name = str(mun_map[scope_id].get("name") or profile.get("scope_name") or scope_id)
    elif agebs:
        infill_cap_homes = int(sum(int(a.get("infill_homes_potential") or 0) for a in agebs))
        solar_pot_mw = round(sum(float(a.get("solar_mw") or 0.0) for a in agebs), 1)
        scope_name = str(summary.get("state", {}).get("name") if scope_id == "03" else (profile.get("scope_name") or scope_id))
    else:
        infill_cap_homes = int(summary.get("state", {}).get("infill_homes_potential") or 22_000)
        solar_pot_mw = float(summary.get("state", {}).get("solar_mw") or 4_346.6)
        scope_name = str(profile.get("scope_name") or scope_id)

    vacant_ha = float(profile.get("vacant_intraurban_ha") or 180.0)
    mean_density = float(profile.get("mean_urban_density_hab_ha") or 30.0)
    aq_dma = float(profile.get("aquifer_dma_hm3") or -8.91)
    depletion_rate = float(profile.get("depletion_rate_hm3_yr") or -0.45)
    eff_base = float(profile.get("physical_efficiency_pct") or 58.0)
    reuse_base = float(profile.get("reuse_pct") or 18.0)
    desal_base = float(profile.get("desalination_lps") or 0.0)
    pct_no_drain = float(profile.get("pct_without_drainage") or 3.2)
    firm_mw = float(profile.get("firm_capacity_mw") or 689.0)
    peak_mw = float(profile.get("peak_demand_mw") or 590.0)
    sub_sat = float(profile.get("substation_saturation_ratio") or 0.85)
    ceiling_4yr_mdp = round(float(profile.get("four_year_municipal_ceiling_mxn") or 350_000_000.0) / 1_000_000.0, 1)
    anp_core_count = sum(1 for a in (profile.get("protected_areas") or []) if bool(a.get("is_core_veto")))
    climate = profile.get("climate_hazards") or {}
    slr_2050_m = float(climate.get("ipcc_slr_2050_ssp585_m") or 0.2495)
    runoff_km = float(profile.get("runoff_network_km") or 1140.0)

    # 1. Urban Infill ceiling from measured vacant intraurban parcels vs 2050 housing growth
    infill_ratio_pct = (infill_cap_homes / max(1, projected_new_homes_2050)) * 100.0
    infill_data_max = _round_to_step(max(36.0, min(84.0, infill_ratio_pct * 1.18 + (8.0 if vacant_ha >= 400 else 2.0))), 2.0)

    # 2. Purple-line WWTP reuse ceiling bounded by sewered coverage (100 - pct_without_drainage)
    reuse_data_max = _round_to_step(max(46.0, min(82.0, (100.0 - pct_no_drain) * 0.84)), 2.0)

    # 3. SWRO desalination ceiling bounded by 25-year municipal CAPEX + SIBCS substation/grid headroom
    fiscal_25yr_mdp = round(ceiling_4yr_mdp * (25.0 / 4.0) * 1.40, 1)  # Municipal + PPP/BANOBRAS match
    fiscal_desal_lps = (fiscal_25yr_mdp * 0.14) / _SWRO_MDP_PER_LPS
    # Grid headroom including planned 2031-2040 SIBCS +240 MW reserve expansion scaled by substation headroom
    sibcs_2050_firm = firm_mw + 240.0
    usable_grid_mw = max(3.5, (sibcs_2050_firm * 0.86) - (peak_mw + 35.0) * (0.98 if sub_sat >= 0.90 else 0.90))
    grid_desal_lps = usable_grid_mw / _SWRO_MW_PER_LPS
    raw_desal_max = min(fiscal_desal_lps, grid_desal_lps, 475.0)
    desal_data_max = _round_to_step(max(75.0, min(475.0, raw_desal_max)), 25.0)

    # 4. Distributed Solar rooftop hosting ceiling bounded by isolated SIBCS peak demand + BESS
    _SCOPE_PEAK_SHARE = {
        "03": 1.0,
        "03008": 0.46,
        "03003": 0.34,
        "03001": 0.10,
        "03002": 0.07,
        "03009": 0.03,
        "CORR-SUR-CABOS": 0.46,
        "CORR-CENTRO-LA-PAZ": 0.34,
        "CORR-VALLE-COMONDU": 0.10,
        "CORR-NORTE-LORETO-MULEGE": 0.10,
    }
    peak_share = _SCOPE_PEAK_SHARE.get(scope_id, 0.35 if scope_id != "03" else 1.0)
    scope_peak_mw = round(max(12.0, peak_mw * peak_share), 1)
    max_solar_no_bess_mw = round(scope_peak_mw * (0.28 if sub_sat >= 0.92 else 0.35), 1)
    max_solar_with_bess_mw = round(scope_peak_mw * 0.52, 1)
    solar_hosting_cap = (max_solar_with_bess_mw / max(1.0, solar_pot_mw)) * 100.0 if solar_pot_mw > 0 else 36.0
    solar_data_max = _round_to_step(max(12.0, min(48.0, solar_hosting_cap)), 2.0)

    # 5. SUDS arroyo & street drainage ceiling bounded by retrofittable paved watershed area
    suds_data_max = _round_to_step(85.0 if runoff_km >= 2000 else 80.0, 5.0)

    # 6. Physical water efficiency (NRW) ceiling bounded by global arid utility benchmark (82%)
    eff_data_max = 82.0

    # 7. Target infill density bounded by IMPLAN PMDU COS/CUS Z2-Z3 envelope
    density_data_max = _round_to_step(max(58.0, min(88.0, mean_density * 2.15)), 1.0)

    # 8. Tourism multiplier bounded by local aquifer overdraft + SIBCS substation saturation
    tourism_data_max = 1.15 if (sub_sat >= 0.90 or aq_dma <= -15.0) else 1.30

    # 9. Climate recharge shock strictly spans IPCC AR6 SSP1-2.6 (0%) to SSP5-8.5 (-18%)
    climate_data_min = -18.0
    climate_data_max = 0.0

    # 10. Annual CAPEX boost bounded at +40% (Ley de Disciplina Financiera + PPP ceiling)
    capex_boost_data_max = 40.0

    lever_bounds: dict[str, dict[str, Any]] = {
        "infill_share_pct": {
            "key": "infill_share_pct",
            "label": "Urban Infill Share" if lang == "en" else "Infill Intraurbano",
            "unit": "%",
            "hard_min": 10.0,
            "hard_max": 90.0,
            "data_min": 18.0,
            "data_max": infill_data_max,
            "baseline": 18.0,
            "best_practice_target": min(infill_data_max, 68.0),
            "step": 2.0,
            "limiting_factor": (
                f"{infill_cap_homes:,} served infill homes ({vacant_ha:.0f} ha vacant inside Z2/Z3)"
                if lang == "en"
                else f"{infill_cap_homes:,} viv. infill servidas ({vacant_ha:.0f} ha vacantes Z2/Z3)"
            ),
            "data_source": "IMPLAN PMDU H2-R / INEGI 2020",
        },
        "ptar_reuse_target_pct": {
            "key": "ptar_reuse_target_pct",
            "label": "Purple-Line Reuse" if lang == "en" else "Reúso Línea Morada",
            "unit": "%",
            "hard_min": 10.0,
            "hard_max": 90.0,
            "data_min": round(reuse_base, 1),
            "data_max": reuse_data_max,
            "baseline": round(reuse_base, 1),
            "best_practice_target": min(reuse_data_max, 72.0),
            "step": 2.0,
            "limiting_factor": (
                f"{100.0 - pct_no_drain:.1f}% sewered return flow available for tertiary PTAR"
                if lang == "en"
                else f"{100.0 - pct_no_drain:.1f}% cobertura de drenaje capturable en PTAR"
            ),
            "data_source": "OOMSAPAS PTAR / INEGI Censo",
        },
        "desalination_added_lps": {
            "key": "desalination_added_lps",
            "label": "SWRO Desalination" if lang == "en" else "Desalación SWRO",
            "unit": "lps",
            "hard_min": 0.0,
            "hard_max": 600.0,
            "data_min": 0.0,
            "data_max": desal_data_max,
            "baseline": round(desal_base, 0),
            "best_practice_target": min(desal_data_max, 150.0),
            "step": 25.0,
            "limiting_factor": (
                f"4-yr fiscal ceiling {ceiling_4yr_mdp:,.0f} MDP & SIBCS sub. {sub_sat * 100:.0f}%"
                if lang == "en"
                else f"Techo fiscal 4a {ceiling_4yr_mdp:,.0f} MDP y subestación {sub_sat * 100:.0f}%"
            ),
            "data_source": "SHCP-CEPEP / CENACE SIBCS",
        },
        "distributed_solar_share_pct": {
            "key": "distributed_solar_share_pct",
            "label": "Distributed Solar" if lang == "en" else "Solar Distribuida",
            "unit": "%",
            "hard_min": 5.0,
            "hard_max": 75.0,
            "data_min": 8.0,
            "data_max": solar_data_max,
            "baseline": 8.0,
            "best_practice_target": min(solar_data_max, 38.0),
            "step": 2.0,
            "limiting_factor": (
                f"{solar_pot_mw:,.1f} MW roof potential; SIBCS hosting {solar_data_max:.0f}% (no BESS curtail)"
                if lang == "en"
                else f"{solar_pot_mw:,.1f} MW potencial; hosting SIBCS {solar_data_max:.0f}%"
            ),
            "data_source": "396,823 LiDAR/Overture Roofs / SIBCS",
        },
        "suds_coverage_pct": {
            "key": "suds_coverage_pct",
            "label": "SUDS Drainage" if lang == "en" else "Cobertura SUDS",
            "unit": "%",
            "hard_min": 10.0,
            "hard_max": 95.0,
            "data_min": 10.0,
            "data_max": suds_data_max,
            "baseline": 12.0,
            "best_practice_target": suds_data_max,
            "step": 5.0,
            "limiting_factor": (
                f"{runoff_km:,.0f} km arroyo network retrofit limit within urban right-of-way"
                if lang == "en"
                else f"{runoff_km:,.0f} km de red de arroyos intervenibles en derecho de vía"
            ),
            "data_source": "INEGI Hidrografía / Atlas Riesgos",
        },
        "water_efficiency_target_pct": {
            "key": "water_efficiency_target_pct",
            "label": "Network Efficiency (NRW)" if lang == "en" else "Eficiencia Física Red",
            "unit": "%",
            "hard_min": 45.0,
            "hard_max": 88.0,
            "data_min": round(eff_base, 1),
            "data_max": eff_data_max,
            "baseline": round(eff_base, 1),
            "best_practice_target": 76.0,
            "step": 2.0,
            "limiting_factor": (
                f"Measured OOMSAPAS network eff. {eff_base:.0f}% -> arid NRW frontier 82%"
                if lang == "en"
                else f"Eficiencia OOMSAPAS {eff_base:.0f}% -> frontera técnica árida 82%"
            ),
            "data_source": "CONAGUA / OOMSAPAS PIGOO",
        },
        "target_infill_density_hab_ha": {
            "key": "target_infill_density_hab_ha",
            "label": "Infill Density Target" if lang == "en" else "Densidad Infill Objetivo",
            "unit": "hab/ha",
            "hard_min": 25.0,
            "hard_max": 110.0,
            "data_min": round(max(25.0, mean_density), 1),
            "data_max": density_data_max,
            "baseline": round(mean_density, 1),
            "best_practice_target": min(density_data_max, 68.0),
            "step": 2.0,
            "limiting_factor": (
                f"Baseline {mean_density:.1f} hab/ha; PMDU COS/CUS Z2–Z3 cap {density_data_max:.0f} hab/ha"
                if lang == "en"
                else f"Base {mean_density:.1f} hab/ha; tope PMDU COS/CUS Z2–Z3 {density_data_max:.0f} hab/ha"
            ),
            "data_source": "PMDU / INEGI AGEB 2020",
        },
        "tourism_demand_multiplier": {
            "key": "tourism_demand_multiplier",
            "label": "Tourism Demand Factor" if lang == "en" else "Factor Demanda Turística",
            "unit": "×",
            "hard_min": 0.80,
            "hard_max": 1.75,
            "data_min": 0.85,
            "data_max": tourism_data_max,
            "baseline": 1.0,
            "best_practice_target": 1.0,
            "step": 0.05,
            "limiting_factor": (
                f"Aquifer DMA {aq_dma:+.2f} hm³/yr & SIBCS sub. {sub_sat * 100:.0f}% cap"
                if lang == "en"
                else f"Acuífero DMA {aq_dma:+.2f} hm³/año y subestación {sub_sat * 100:.0f}%"
            ),
            "data_source": "CONAGUA DOF 2023 / FONATUR",
        },
        "climate_recharge_shock_pct": {
            "key": "climate_recharge_shock_pct",
            "label": "Climate Recharge Shock" if lang == "en" else "Choque Recarga Climática",
            "unit": "%",
            "hard_min": -25.0,
            "hard_max": 5.0,
            "data_min": climate_data_min,
            "data_max": climate_data_max,
            "baseline": 0.0,
            "best_practice_target": 0.0,
            "step": 2.0,
            "limiting_factor": (
                f"IPCC AR6 SSP1-2.6 (0%) to SSP5-8.5 (-18%); SLR +{slr_2050_m:.3f}m 2050"
                if lang == "en"
                else f"IPCC AR6 SSP1-2.6 (0%) a SSP5-8.5 (-18%); ANM +{slr_2050_m:.3f}m"
            ),
            "data_source": "IPCC AR6 / CONAGUA Recarga",
        },
        "annual_capex_boost_pct": {
            "key": "annual_capex_boost_pct",
            "label": "CAPEX & PPP Boost" if lang == "en" else "Impulso CAPEX & APP",
            "unit": "%",
            "hard_min": 0.0,
            "hard_max": 75.0,
            "data_min": 0.0,
            "data_max": capex_boost_data_max,
            "baseline": 0.0,
            "best_practice_target": 30.0,
            "step": 5.0,
            "limiting_factor": (
                f"Ramo 33 / Ley Disciplina Financiera cap (+40% w/ BANOBRAS & PPP)"
                if lang == "en"
                else f"Tope Ramo 33 / Ley Disciplina Financiera (+40% c/ BANOBRAS y APP)"
            ),
            "data_source": "SHCP-CEPEP / Ramo 33 FAIS",
        },
    }

    water_headroom_hm3_yr = round(
        max(
            0.5,
            desal_data_max * 0.031536
            + max(0.0, (reuse_data_max - reuse_base) / 100.0) * 18.0
            + max(0.0, aq_dma * 0.35),
        ),
        2,
    )
    per_home_hm3 = max(1e-6, homes_to_water_demand_hm3_yr(1000) / 1000.0)
    water_bounded_homes = int(water_headroom_hm3_yr / per_home_hm3)
    feasible_infill_homes = min(infill_cap_homes, max(0, water_bounded_homes))
    raw_feasible_solar_mw = round(solar_pot_mw * (solar_data_max / 100.0), 1)
    feasible_solar_mw = round(min(raw_feasible_solar_mw, max_solar_with_bess_mw, solar_pot_mw), 1)
    required_bess_mwh = round(max(0.0, feasible_solar_mw - max_solar_no_bess_mw) * 2.5, 1)
    feasible_potential = {
        "technical_infill_homes": infill_cap_homes,
        "feasible_infill_homes": feasible_infill_homes,
        "water_headroom_hm3_yr": water_headroom_hm3_yr,
        "water_limiting_citation": "CONAGUA DOF 2023 + OOMSAPAS PTAR/SWRO cap",
        "technical_solar_mw": round(solar_pot_mw, 1),
        "feasible_solar_mw": feasible_solar_mw,
        "feasible_solar_no_bess_mw": max_solar_no_bess_mw,
        "feasible_solar_with_bess_mw": max_solar_with_bess_mw,
        "required_bess_mwh": required_bess_mwh,
        "scope_peak_demand_mw": scope_peak_mw,
        "grid_hosting_cap_pct": solar_data_max,
        "grid_limiting_citation": (
            f"Acotado por demanda pico aislada SIBCS ({scope_peak_mw:,.1f} MW) + BESS ({required_bess_mwh:,.1f} MWh); "
            f"hosting {solar_data_max:.0f}% (subest. {sub_sat * 100:.0f}%)"
        ),
    }

    out_pack = {
        "scope_id": scope_id,
        "scope_name": scope_name,
        "data_envelope": {
            "population_2025": pop_2025,
            "projected_new_people_2050": projected_new_people_2050,
            "projected_new_homes_2050": projected_new_homes_2050,
            "infill_homes_potential": infill_cap_homes,
            "vacant_intraurban_ha": round(vacant_ha, 1),
            "mean_urban_density_hab_ha": round(mean_density, 1),
            "aquifer_dma_hm3": round(aq_dma, 2),
            "depletion_rate_hm3_yr": round(depletion_rate, 2),
            "solar_potential_mw": round(solar_pot_mw, 1),
            "firm_capacity_mw": round(firm_mw, 1),
            "peak_demand_mw": round(peak_mw, 1),
            "substation_saturation_ratio": round(sub_sat, 2),
            "four_year_fiscal_ceiling_mdp": ceiling_4yr_mdp,
            "fiscal_25yr_envelope_mdp": fiscal_25yr_mdp,
            "anp_core_veto_count": anp_core_count,
            "ipcc_slr_2050_ssp585_m": round(slr_2050_m, 4),
            "runoff_network_km": round(runoff_km, 1),
            "demography_source": "INEGI Censo 2020 + EIC 2025 / Calibrado CONAPO",
            "feasible_potential": feasible_potential,
        },
        "feasible_potential": feasible_potential,
        "lever_bounds": lever_bounds,
    }
    with _SL_CACHE_LOCK:
        _LIMITS_CACHE[lim_key] = (time.monotonic(), out_pack)
    return out_pack


def clamp_levers_to_data_limits(
    requested_levers: dict[str, Any],
    lever_bounds: dict[str, dict[str, Any]],
) -> tuple[dict[str, float], list[dict[str, Any]], list[dict[str, Any]]]:
    """Clamp levers to [data_min, data_max] and report both clamped and out-of-bounds items."""
    clamped_out: dict[str, float] = {}
    clamped_notices: list[dict[str, Any]] = []
    exceeded_notices: list[dict[str, Any]] = []

    for key, raw_val in requested_levers.items():
        val = float(raw_val)
        b = lever_bounds.get(key)
        if not b:
            clamped_out[key] = val
            continue
        d_min = float(b["data_min"])
        d_max = float(b["data_max"])
        bounded = max(d_min, min(d_max, val))
        clamped_out[key] = bounded
        if abs(bounded - val) > 1e-6:
            notice = {
                "key": key,
                "label": b["label"],
                "unit": b["unit"],
                "requested": round(val, 2),
                "applied_limit": round(bounded, 2),
                "data_min": d_min,
                "data_max": d_max,
                "limiting_factor": b["limiting_factor"],
                "data_source": b["data_source"],
            }
            clamped_notices.append(notice)
            exceeded_notices.append(notice)

    return clamped_out, clamped_notices, exceeded_notices


def evaluate_data_constraints(
    *,
    limits_pack: dict[str, Any],
    requested_levers: dict[str, Any],
    applied_levers: dict[str, Any],
    enforce_data_limits: bool,
    trajectory: list[dict[str, Any]],
    target_year: int,
    playbook_id: str | None,
    language: str,
) -> dict[str, Any]:
    """Evaluate 5 real-data subsystems + SHCP-CEPEP fiscal envelope for a simulated trajectory."""
    lang = "en" if str(language).strip().lower().startswith("en") else "es"
    lever_bounds = limits_pack["lever_bounds"]
    env = limits_pack["data_envelope"]

    _, _, exceeded_against_applied = clamp_levers_to_data_limits(applied_levers, lever_bounds)
    _, clamped_if_enforced, _ = clamp_levers_to_data_limits(requested_levers, lever_bounds)
    clamped_levers = clamped_if_enforced if enforce_data_limits else []
    exceeded_levers = exceeded_against_applied

    yr_pt = next((t for t in trajectory if t["year"] == target_year), trajectory[-1])
    pt_2050 = trajectory[-1]

    aq_bal = float(yr_pt["aquifer_effective_balance_hm3_yr"])
    sibcs_pct = float(yr_pt["sibcs_reserve_margin_pct"])
    sprawl_ha = float(pt_2050["cumulative_new_sprawl_ha"])
    vacant_ha = max(1.0, float(env["vacant_intraurban_ha"]))
    flood_mit = float(yr_pt["flood_mitigated_pct"])

    # Compute 25-year cumulative CAPEX across horizon intervals vs fiscal envelope
    cum_capex_mdp = 0.0
    prev_y = 2025
    annual_base_mdp = (float(env["four_year_fiscal_ceiling_mdp"]) / 4.0)
    boost = float(applied_levers.get("annual_capex_boost_pct") or 0.0) / 100.0
    for y in HORIZON_YEARS:
        if y == 2025:
            cum_capex_mdp += annual_base_mdp * (1.0 + boost * 0.1)
        else:
            cum_capex_mdp += annual_base_mdp * max(1, y - prev_y) * (1.0 + boost)
        prev_y = y
    extra_swro_capex_mdp = desal_lps_to_capex_mdp(float(applied_levers.get("desalination_added_lps") or 0.0))
    scenario_capex_25yr_mdp = round(cum_capex_mdp * 0.72 + extra_swro_capex_mdp, 1)
    fiscal_envelope_25yr_mdp = float(env["fiscal_25yr_envelope_mdp"])
    fiscal_util_pct = round((scenario_capex_25yr_mdp / max(1.0, fiscal_envelope_25yr_mdp)) * 100.0, 1)

    water_status = "PASS" if aq_bal >= 0 else ("WARN" if aq_bal >= -12.0 else "BREACH")
    sub_sat = float(env.get("substation_saturation_ratio") or 0.85)
    if sibcs_pct < SIBCS_MIN_RESERVE_MARGIN_PCT:
        energy_status = "BREACH"
    elif sub_sat >= SIBCS_SUBSTATION_ALERT_RATIO or sibcs_pct < 15.0:
        energy_status = "WARN"
    else:
        energy_status = "PASS"
    infill_ratio = float(applied_levers.get("infill_share_pct") or 18.0) / max(1.0, float(lever_bounds["infill_share_pct"]["data_max"]))
    land_status = "BREACH" if (sprawl_ha > vacant_ha * 2.2 or infill_ratio > 1.02) else ("WARN" if sprawl_ha > vacant_ha * 1.1 else "PASS")
    climate_status = "PASS" if flood_mit >= 65.0 else ("WARN" if flood_mit >= 38.0 else "BREACH")
    fiscal_status = "PASS" if fiscal_util_pct <= 95.0 else ("WARN" if fiscal_util_pct <= 112.0 else "BREACH")

    subsystem_checks = [
        {
            "id": "WATER_AQUIFER",
            "label": "Water & Aquifers" if lang == "en" else "Agua & Acuíferos",
            "status": water_status,
            "utilization_pct": round(min(140.0, max(10.0, (abs(min(0.0, aq_bal)) / 25.0) * 100.0 + (20.0 if aq_bal >= 0 else 55.0))), 1),
            "metric_summary": (
                f"{aq_bal:+.1f} hm³/yr net balance" if lang == "en" else f"{aq_bal:+.1f} hm³/año balance neto"
            ),
            "limit_summary": (
                f"Baseline DMA {env['aquifer_dma_hm3']:+.2f} hm³/yr" if lang == "en" else f"DMA base {env['aquifer_dma_hm3']:+.2f} hm³/año"
            ),
            "source": "CONAGUA DOF 2023",
        },
        {
            "id": "ENERGY_SIBCS",
            "label": "SIBCS Power Grid" if lang == "en" else "Red Eléctrica SIBCS",
            "status": energy_status,
            "utilization_pct": round(min(140.0, max(15.0, 100.0 - sibcs_pct * 2.2)), 1),
            "metric_summary": (
                f"{sibcs_pct:.1f}% system reserve ({yr_pt['desalination_load_mw']:.1f} MW SWRO · sub. {sub_sat * 100:.0f}%)"
                if lang == "en"
                else f"{sibcs_pct:.1f}% reserva sist. ({yr_pt['desalination_load_mw']:.1f} MW SWRO · subest. {sub_sat * 100:.0f}%)"
            ),
            "limit_summary": (
                f"CENACE ≥{SIBCS_MIN_RESERVE_MARGIN_PCT:.0f}% reserve; local alert >{SIBCS_SUBSTATION_ALERT_RATIO * 100:.0f}% sub. load (now {sub_sat * 100:.0f}%)"
                if lang == "en"
                else f"CENACE ≥{SIBCS_MIN_RESERVE_MARGIN_PCT:.0f}% reserva; alerta local >{SIBCS_SUBSTATION_ALERT_RATIO * 100:.0f}% subest. (actual {sub_sat * 100:.0f}%)"
            ),
            "source": "CENACE / CFE SIBCS",
        },
        {
            "id": "LAND_INFILL_ANP",
            "label": "Infill Land & ANPs" if lang == "en" else "Suelo Infill & ANP",
            "status": land_status,
            "utilization_pct": round(min(140.0, infill_ratio * 100.0), 1),
            "metric_summary": (
                f"{sprawl_ha:,.0f} ha new sprawl · {env['anp_core_veto_count']} ANP locks"
                if lang == "en"
                else f"{sprawl_ha:,.0f} ha expansión · {env['anp_core_veto_count']} vetos ANP"
            ),
            "limit_summary": (
                f"Cap ≤{lever_bounds['infill_share_pct']['data_max']:.0f}% infill ({env['infill_homes_potential']:,} homes)"
                if lang == "en"
                else f"Tope ≤{lever_bounds['infill_share_pct']['data_max']:.0f}% infill ({env['infill_homes_potential']:,} viv.)"
            ),
            "source": "IMPLAN PMDU / CONANP",
        },
        {
            "id": "CLIMATE_ARROYO",
            "label": "Cyclone & Arroyos" if lang == "en" else "Ciclones & Arroyos",
            "status": climate_status,
            "utilization_pct": round(min(100.0, flood_mit), 1),
            "metric_summary": (
                f"{flood_mit:.0f}% flood risk mitigated"
                if lang == "en"
                else f"{flood_mit:.0f}% riesgo pluvial mitigado"
            ),
            "limit_summary": (
                f"IPCC SLR +{env['ipcc_slr_2050_ssp585_m']:.3f}m · {env['runoff_network_km']:,.0f} km wadis"
                if lang == "en"
                else f"IPCC ANM +{env['ipcc_slr_2050_ssp585_m']:.3f}m · {env['runoff_network_km']:,.0f} km arroyos"
            ),
            "source": "IPCC AR6 / INEGI Hidrografía",
        },
        {
            "id": "FISCAL_CEPEP",
            "label": "Fiscal Envelope" if lang == "en" else "Techo Fiscal 25a",
            "status": fiscal_status,
            "utilization_pct": fiscal_util_pct,
            "metric_summary": (
                f"{scenario_capex_25yr_mdp:,.0f} / {fiscal_envelope_25yr_mdp:,.0f} MDP"
            ),
            "limit_summary": (
                f"{fiscal_util_pct:.0f}% of 25-yr Ramo 33 + PPP ceiling"
                if lang == "en"
                else f"{fiscal_util_pct:.0f}% del techo 25 años Ramo 33 + APP"
            ),
            "source": "SHCP-CEPEP / Ramo 33",
        },
    ]

    breaches = sum(1 for c in subsystem_checks if c["status"] == "BREACH")
    warns = sum(1 for c in subsystem_checks if c["status"] == "WARN")
    if breaches > 0 or exceeded_levers:
        overall_feasibility = "INFEASIBLE"
    elif warns > 0 or clamped_levers:
        overall_feasibility = "CONSTRAINED"
    else:
        overall_feasibility = "FEASIBLE"

    pts_map = {"PASS": 100.0, "WARN": 68.0, "BREACH": 28.0}
    raw_score = sum(pts_map[c["status"]] for c in subsystem_checks) / len(subsystem_checks)
    if exceeded_levers:
        raw_score = max(18.0, raw_score - 12.0 * len(exceeded_levers))
    feasible_score_pct = round(raw_score, 1)

    active_playbook = None
    if playbook_id and playbook_id in _PLAYBOOK_BY_ID:
        pb = _PLAYBOOK_BY_ID[playbook_id]
        active_playbook = {
            "id": pb["id"],
            "title": pb["title_en"] if lang == "en" else pb["title_es"],
            "subtitle": pb["subtitle_en"] if lang == "en" else pb["subtitle_es"],
            "doctrine_tag": pb["doctrine_tag_en"] if lang == "en" else pb["doctrine_tag_es"],
            "benchmark_cities": pb["benchmark_cities"],
            "bcs_transferable_rule": pb["rule_en"] if lang == "en" else pb["rule_es"],
            "recommended_layers": pb["recommended_layers"],
            "benchmark_plans": _resolve_benchmark_refs(pb["benchmark_ids"]),
        }

    return {
        "enforce_data_limits": enforce_data_limits,
        "overall_feasibility": overall_feasibility,
        "feasible_score_pct": feasible_score_pct,
        "clamped_levers": clamped_levers,
        "exceeded_levers": exceeded_levers,
        "subsystem_checks": subsystem_checks,
        "lever_bounds": lever_bounds,
        "data_envelope": env,
        "feasible_potential": limits_pack.get("feasible_potential") or env.get("feasible_potential"),
        "scenario_capex_25yr_mdp": scenario_capex_25yr_mdp,
        "fiscal_envelope_25yr_mdp": fiscal_envelope_25yr_mdp,
        "fiscal_utilization_pct": fiscal_util_pct,
        "active_playbook": active_playbook,
    }


def get_playbook_spec(playbook_id: str) -> dict[str, Any] | None:
    return _PLAYBOOK_BY_ID.get(playbook_id)


def list_best_practice_playbooks(scope_id: str = "03", language: str = "es") -> dict[str, Any]:
    """Return curated global best-practice playbooks annotated with scope-specific BCS data limits."""
    lang = "en" if str(language).strip().lower().startswith("en") else "es"
    limits_pack = compute_scope_data_limits(scope_id, language=lang)
    lever_bounds = limits_pack["lever_bounds"]

    playbooks_out: list[dict[str, Any]] = []
    for pb in BEST_PRACTICE_PLAYBOOKS:
        clamped_levers, clamped_notices, _ = clamp_levers_to_data_limits(pb["levers"], lever_bounds)
        playbooks_out.append(
            {
                "id": pb["id"],
                "base_scenario_name": pb["base_scenario_name"],
                "benchmark_cities": pb["benchmark_cities"],
                "title": pb["title_en"] if lang == "en" else pb["title_es"],
                "subtitle": pb["subtitle_en"] if lang == "en" else pb["subtitle_es"],
                "doctrine_tag": pb["doctrine_tag_en"] if lang == "en" else pb["doctrine_tag_es"],
                "bcs_transferable_rule": pb["rule_en"] if lang == "en" else pb["rule_es"],
                "recommended_layers": pb["recommended_layers"],
                "levers": pb["levers"],
                "data_bounded_levers": clamped_levers,
                "clamped_count": len(clamped_notices),
                "clamped_preview": clamped_notices,
                "benchmark_plans": _resolve_benchmark_refs(pb["benchmark_ids"]),
            }
        )

    return {
        "scope_id": limits_pack["scope_id"],
        "scope_name": limits_pack["scope_name"],
        "data_envelope": limits_pack["data_envelope"],
        "lever_bounds": lever_bounds,
        "canonical_scenarios": list(CANONICAL_SCENARIOS.keys()),
        "playbooks": playbooks_out,
    }


def optimize_feasible_scenarios(
    scope_id: str = "03",
    objective: str = "balanced_sdi",
    language: str = "es",
) -> dict[str, Any]:
    """Search data-bounded lever space and return 3 Pareto-optimal BCS scenarios."""
    lang = "en" if str(language).strip().lower().startswith("en") else "es"
    obj_norm = objective if objective in {"balanced_sdi", "max_water", "low_capex"} else "balanced_sdi"
    bq_flag = use_bigquery()
    opt_key = (scope_id, obj_norm, bq_flag, lang)
    now = time.monotonic()
    with _SL_CACHE_LOCK:
        hit = _OPT_CACHE.get(opt_key)
        if hit and (now - hit[0]) < _SL_CACHE_TTL_SEC:
            return hit[1]
    limits_pack = compute_scope_data_limits(scope_id, language=lang)
    lever_bounds = limits_pack["lever_bounds"]
    profile = load_profile_cached(scope_id, bq_flag)

    def _dmax(key: str) -> float:
        return float(lever_bounds[key]["data_max"])

    def _dmin(key: str) -> float:
        return float(lever_bounds[key]["data_min"])

    def _dmid(key: str, frac: float = 0.65) -> float:
        return _round_to_step(_dmin(key) + (_dmax(key) - _dmin(key)) * frac, float(lever_bounds[key]["step"]))

    candidates_raw: list[dict[str, float]] = [dict(pb["levers"]) for pb in BEST_PRACTICE_PLAYBOOKS if pb["id"] != "BP_UNCONSTRAINED_STRESS_CONTROL"]
    # Structured Pareto grid inside real BCS constraints: fiscal-disciplined, balanced, & water-maximal
    for infill_f in (0.55, 0.85, 1.0):
        for reuse_f in (0.60, 0.90, 1.0):
            for desal_f in (0.25, 0.65, 1.0):
                for boost_pct in (0.0, 15.0, 30.0):
                    candidates_raw.append(
                        {
                            "water_efficiency_target_pct": _dmax("water_efficiency_target_pct") if reuse_f >= 0.9 else _dmid("water_efficiency_target_pct", 0.72),
                            "ptar_reuse_target_pct": _dmid("ptar_reuse_target_pct", reuse_f),
                            "desalination_added_lps": _dmid("desalination_added_lps", desal_f),
                            "infill_share_pct": _dmid("infill_share_pct", infill_f),
                            "target_infill_density_hab_ha": _dmid("target_infill_density_hab_ha", 0.75 if infill_f >= 0.85 else 0.50),
                            "suds_coverage_pct": _dmax("suds_coverage_pct") if boost_pct >= 15.0 else _dmid("suds_coverage_pct", 0.75),
                            "distributed_solar_share_pct": _dmax("distributed_solar_share_pct"),
                            "tourism_demand_multiplier": 1.0,
                            "climate_recharge_shock_pct": 0.0,
                            "annual_capex_boost_pct": boost_pct,
                        }
                    )

    evaluated: list[dict[str, Any]] = []
    seen_keys: set[tuple[tuple[str, float], ...]] = set()
    for raw_lv in candidates_raw:
        bounded_lv, _, _ = clamp_levers_to_data_limits(raw_lv, lever_bounds)
        sig = tuple(sorted((k, round(float(v), 2)) for k, v in bounded_lv.items()))
        if sig in seen_keys:
            continue
        seen_keys.add(sig)

        sim = simulate_scenario(
            scope_id,
            scenario_name="COMPACT_SUSTAINABLE_2050",
            custom_levers=bounded_lv,
            profile_override=profile,
            use_bigquery=False,
            persist_to_bq=False,
        )
        dc = evaluate_data_constraints(
            limits_pack=limits_pack,
            requested_levers=bounded_lv,
            applied_levers=sim["levers"],
            enforce_data_limits=True,
            trajectory=sim["trajectory"],
            target_year=2050,
            playbook_id=None,
            language=lang,
        )
        pt_2050 = sim["trajectory"][-1]
        breaches = sum(1 for c in dc["subsystem_checks"] if c["status"] == "BREACH")
        capex_mdp = float(dc["scenario_capex_25yr_mdp"])
        sdi_50 = float(sim["sdi_score_2050"])
        evaluated.append(
            {
                "levers": sim["levers"],
                "sdi_score_2050": sdi_50,
                "aquifer_balance_2050_hm3": float(pt_2050["aquifer_effective_balance_hm3_yr"]),
                "sibcs_reserve_2050_pct": float(pt_2050["sibcs_reserve_margin_pct"]),
                "sprawl_2050_ha": float(pt_2050["cumulative_new_sprawl_ha"]),
                "scenario_capex_25yr_mdp": capex_mdp,
                "fiscal_utilization_pct": float(dc["fiscal_utilization_pct"]),
                "overall_feasibility": dc["overall_feasibility"],
                "feasible_score_pct": float(dc["feasible_score_pct"]),
                "breaches": breaches,
                "sdi_per_1000_mdp": round(sdi_50 / max(0.5, capex_mdp / 1000.0), 2),
            }
        )

    no_breach = [e for e in evaluated if e["breaches"] == 0] or evaluated
    fiscal_ok = [e for e in no_breach if e["fiscal_utilization_pct"] <= 98.0] or no_breach

    balanced_pool = [e for e in fiscal_ok if e["fiscal_utilization_pct"] <= 92.0] or fiscal_ok
    balanced_pick = max(
        balanced_pool,
        key=lambda e: (
            -e["breaches"],
            round(e["sdi_score_2050"] - 0.12 * max(0.0, e["fiscal_utilization_pct"] - 72.0), 3),
            e["feasible_score_pct"],
            e["aquifer_balance_2050_hm3"],
        ),
    )

    water_pool = [e for e in fiscal_ok if e["sibcs_reserve_2050_pct"] >= SIBCS_MIN_RESERVE_MARGIN_PCT] or fiscal_ok
    water_pick = max(
        water_pool,
        key=lambda e: (-e["breaches"], e["aquifer_balance_2050_hm3"], e["sdi_score_2050"], -e["scenario_capex_25yr_mdp"]),
    )

    low_capex_pool = [
        e
        for e in no_breach
        if e["scenario_capex_25yr_mdp"] <= balanced_pick["scenario_capex_25yr_mdp"] + 1e-6
        and e["fiscal_utilization_pct"] <= 78.0
    ] or [
        e
        for e in no_breach
        if e["scenario_capex_25yr_mdp"] <= balanced_pick["scenario_capex_25yr_mdp"] + 1e-6
        and e["fiscal_utilization_pct"] <= 88.0
    ] or fiscal_ok
    low_capex_pick = max(
        low_capex_pool,
        key=lambda e: (-e["breaches"], e["sdi_per_1000_mdp"], -e["scenario_capex_25yr_mdp"], e["sdi_score_2050"]),
    )

    pareto_specs = [
        (
            "balanced_sdi",
            "Max Feasible SDI" if lang == "en" else "Máximo SDI Viable",
            "Balanced" if lang == "en" else "Equilibrio",
            "Maximizes 2050 SDI-100 inside CONAGUA, SIBCS, infill & 25-yr fiscal caps."
            if lang == "en"
            else "Maximiza el SDI-100 a 2050 dentro de los límites hídricos, SIBCS, infill y fiscales.",
            balanced_pick,
        ),
        (
            "max_water",
            "Max Water Recovery" if lang == "en" else "Máxima Recarga Hídrica",
            "Water-First" if lang == "en" else "Hídrico",
            "Maximizes aquifer balance & PTAR reuse while safeguarding 12%+ SIBCS reserve."
            if lang == "en"
            else "Maximiza el balance acuífero y reúso PTAR sin comprometer ≥12% de reserva SIBCS.",
            water_pick,
        ),
        (
            "low_capex",
            "Fiscal Disciplined" if lang == "en" else "Disciplina Fiscal",
            "Low CAPEX" if lang == "en" else "Bajo CAPEX",
            "Highest SDI-100 per 1,000 MDP invested within Ramo 33 municipal ceilings."
            if lang == "en"
            else "Mayor desempeño SDI-100 por cada 1,000 MDP invertidos bajo techo Ramo 33.",
            low_capex_pick,
        ),
    ]

    pareto_options: list[dict[str, Any]] = []
    sig_groups: dict[str, list[str]] = {}
    for obj_key, title, badge, summary, pick in pareto_specs:
        sig = json.dumps(pick["levers"], sort_keys=True)
        sig_groups.setdefault(sig, []).append(obj_key)
        pareto_options.append(
            {
                "objective": obj_key,
                "title": title,
                "badge": badge,
                "summary": summary,
                "_sig": sig,
                **{k: v for k, v in pick.items() if k != "breaches"},
            }
        )

    title_by_obj = {p["objective"]: p["title"] for p in pareto_options}
    for opt in pareto_options:
        peers = [o for o in sig_groups.get(opt.pop("_sig", ""), []) if o != opt["objective"]]
        opt["converged_with"] = peers
        if peers:
            peer_titles = ", ".join(title_by_obj.get(p, p) for p in peers)
            opt["convergence_note"] = (
                f"Same optimal solution under data limits as: {peer_titles}"
                if lang == "en"
                else f"Misma solución óptima bajo límites de datos que: {peer_titles}"
            )
        else:
            opt["convergence_note"] = None

    selected = next((p for p in pareto_options if p["objective"] == obj_norm), pareto_options[0])
    out = {
        "scope_id": limits_pack["scope_id"],
        "scope_name": limits_pack["scope_name"],
        "selected_objective": selected["objective"],
        "candidates_evaluated": len(evaluated),
        "recommended_levers": selected["levers"],
        "pareto_options": pareto_options,
    }
    with _SL_CACHE_LOCK:
        _OPT_CACHE[opt_key] = (time.monotonic(), out)
    return out


def build_scenario_brief_export(
    sim_result: dict[str, Any],
    *,
    fmt: str = "markdown",
    pinned_result: dict[str, Any] | None = None,
    language: str = "es",
) -> tuple[bytes, str, str]:
    """Serialize a data-bounded scenario simulation into an executive Markdown or JSON brief."""
    lang = "en" if str(language).strip().lower().startswith("en") else "es"
    scope_id = str(sim_result.get("scope_id") or "03")
    target_year = int(sim_result.get("target_year") or 2050)
    safe_scope = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in scope_id)

    if fmt == "json":
        payload = json.dumps(
            {
                "standard": "BCS2050 Data-Bounded Scenario Brief (ISO 23247-8 / SHCP-CEPEP)",
                "scenario": sim_result,
                "pinned_comparison": pinned_result,
            },
            indent=2,
            ensure_ascii=False,
        ).encode("utf-8")
        return payload, "application/json; charset=utf-8", f"bcs2050_scenario_brief_{safe_scope}_{target_year}.json"

    dc = sim_result.get("data_constraints") or {}
    snap = sim_result.get("active_year_snapshot") or {}
    meta = sim_result.get("scenario_meta") or {}
    bounds = dc.get("lever_bounds") or {}
    levers = sim_result.get("levers") or {}
    checks = dc.get("subsystem_checks") or []
    bau = dc.get("bau_delta_2050") or {}
    pb = dc.get("active_playbook")
    vvuq = sim_result.get("vvuq") or {}

    md: list[str] = []
    if lang == "en":
        md.append(f"# BCS2050 Data-Bounded Scenario Executive Brief — {sim_result.get('scope_name', scope_id)} ({target_year})")
        md.append("")
        md.append(f"- **Scenario / Benchmark:** {meta.get('title', sim_result.get('scenario_name'))} (`{meta.get('tag', '')}`)")
        md.append(f"- **Data Limits Enforcement:** {'ENABLED (bounded to BCS measured envelope)' if dc.get('enforce_data_limits') else 'DISABLED (unbounded stress test)'}")
        md.append(f"- **Overall Feasibility:** `{dc.get('overall_feasibility', 'N/A')}` ({dc.get('feasible_score_pct', '-')}% composite score)")
        md.append(f"- **2050 Key Outcomes:** SDI-100 = `{snap.get('sdi_score_100')}` | Aquifer = `{snap.get('aquifer_effective_balance_hm3_yr')} hm³/yr` | SIBCS Margin = `{snap.get('sibcs_reserve_margin_pct')}%` | Solar = `{snap.get('deployed_rooftop_solar_mw')} MW`")
        if bau:
            md.append(f"- **vs. BAU Baseline:** Δ SDI `{bau.get('sdi_delta', 0):+}` pts | Δ Aquifer `{bau.get('aquifer_delta_hm3', 0):+} hm³/yr` | Sprawl Saved `{bau.get('sprawl_avoided_ha', 0):+} ha`")
        if pb:
            md.append("")
            md.append(f"## Global Best-Practice Doctrine ({pb.get('benchmark_cities')})")
            md.append(f"{pb.get('bcs_transferable_rule')}")
            for ref in pb.get("benchmark_plans") or []:
                md.append(f"- **#{ref['global_rank']} {ref['city']}, {ref['country']}** — *{ref['plan_official_title']}* ({ref['adoption_year']})")
        md.append("")
        md.append("## Real-Data Carrying Capacity & Fiscal Checks")
        md.append("| Subsystem | Status | Outcome | Real-Data Cap | Source |")
        md.append("| --- | --- | --- | --- | --- |")
        for c in checks:
            md.append(f"| {c['label']} | {c['status']} | {c['metric_summary']} | {c['limit_summary']} | {c['source']} |")
        md.append("")
        md.append("## Applied Policy Levers vs. BCS Data Bounds")
        md.append("| Lever | Applied Value | BCS Data Cap | Limiting Factor | Source |")
        md.append("| --- | --- | --- | --- | --- |")
        for k, val in levers.items():
            b = bounds.get(k)
            if b:
                md.append(f"| {b['label']} | {val} {b['unit']} | {b['data_min']}–{b['data_max']} {b['unit']} | {b['limiting_factor']} | {b['data_source']} |")
        md.append("")
        md.append("## 2025–2050 Trajectory")
        md.append("| Year | Population | SDI-100 | Aquifer (hm³/yr) | SIBCS Margin (%) | New Sprawl (ha) |")
        md.append("| --- | ---: | ---: | ---: | ---: | ---: |")
        for pt in sim_result.get("trajectory") or []:
            md.append(
                f"| {pt['year']} | {pt['population']:,} | {pt['sdi_score_100']} | {pt['aquifer_effective_balance_hm3_yr']} | {pt['sibcs_reserve_margin_pct']}% | {pt['cumulative_new_sprawl_ha']} |"
            )
        if vvuq.get("legal_disclaimer"):
            md.append("")
            md.append(f"> {vvuq['legal_disclaimer']}")
    else:
        md.append(f"# Resumen Ejecutivo de Escenario Acotado por Datos BCS2050 — {sim_result.get('scope_name', scope_id)} ({target_year})")
        md.append("")
        md.append(f"- **Escenario / Referencia:** {meta.get('title', sim_result.get('scenario_name'))} (`{meta.get('tag', '')}`)")
        md.append(f"- **Límites por Datos Reales:** {'ACTIVO (acotado al envolvente BCS)' if dc.get('enforce_data_limits') else 'DESACTIVADO (prueba de estrés libre)'}")
        md.append(f"- **Viabilidad Integral:** `{dc.get('overall_feasibility', 'N/D')}` ({dc.get('feasible_score_pct', '-')}%)")
        md.append(f"- **Resultados {target_year}:** SDI-100 = `{snap.get('sdi_score_100')}` | Acuífero = `{snap.get('aquifer_effective_balance_hm3_yr')} hm³/año` | Margen SIBCS = `{snap.get('sibcs_reserve_margin_pct')}%` | Solar = `{snap.get('deployed_rooftop_solar_mw')} MW`")
        if bau:
            md.append(f"- **vs. BAU Tendencial:** Δ SDI `{bau.get('sdi_delta', 0):+}` pts | Δ Agua `{bau.get('aquifer_delta_hm3', 0):+} hm³/año` | Suelo Ahorrado `{bau.get('sprawl_avoided_ha', 0):+} ha`")
        if pb:
            md.append("")
            md.append(f"## Doctrina Global Adoptada ({pb.get('benchmark_cities')})")
            md.append(f"{pb.get('bcs_transferable_rule')}")
            for ref in pb.get("benchmark_plans") or []:
                md.append(f"- **#{ref['global_rank']} {ref['city']}, {ref['country']}** — *{ref['plan_official_title']}* ({ref['adoption_year']})")
        md.append("")
        md.append("## Capacidad de Carga y Techo Fiscal (Datos Reales)")
        md.append("| Subsistema | Estado | Resultado | Límite Real | Fuente |")
        md.append("| --- | --- | --- | --- | --- |")
        for c in checks:
            md.append(f"| {c['label']} | {c['status']} | {c['metric_summary']} | {c['limit_summary']} | {c['source']} |")
        md.append("")
        md.append("## Palancas Aplicadas vs. Topes de Datos BCS")
        md.append("| Palanca | Valor Aplicado | Tope BCS | Factor Limitante | Fuente |")
        md.append("| --- | --- | --- | --- | --- |")
        for k, val in levers.items():
            b = bounds.get(k)
            if b:
                md.append(f"| {b['label']} | {val} {b['unit']} | {b['data_min']}–{b['data_max']} {b['unit']} | {b['limiting_factor']} | {b['data_source']} |")
        md.append("")
        md.append("## Trayectoria 2025–2050")
        md.append("| Año | Población | SDI-100 | Acuífero (hm³/año) | Margen SIBCS (%) | Expansión (ha) |")
        md.append("| --- | ---: | ---: | ---: | ---: | ---: |")
        for pt in sim_result.get("trajectory") or []:
            md.append(
                f"| {pt['year']} | {pt['population']:,} | {pt['sdi_score_100']} | {pt['aquifer_effective_balance_hm3_yr']} | {pt['sibcs_reserve_margin_pct']}% | {pt['cumulative_new_sprawl_ha']} |"
            )
        if vvuq.get("legal_disclaimer"):
            md.append("")
            md.append(f"> {vvuq['legal_disclaimer']}")

    payload = "\n".join(md).encode("utf-8")
    return payload, "text/markdown; charset=utf-8", f"bcs2050_scenario_brief_{safe_scope}_{target_year}.md"
