"""Best-Practice, Data-Bounded Scenario Lab for the BCS2050 Digital Twin.

Grounds interactive counterfactual testing in global municipal statutory benchmarks
(TOP_50_OFFICIAL_URBAN_PLANS) while bounding levers and feasibility checks against
measured Baja California Sur hydrological, electrical (SIBCS), land/ANP, climate,
and municipal fiscal (SHCP-CEPEP / Ramo 33) datasets.
"""

from __future__ import annotations

from typing import Any

from backend.config import use_bigquery
from backend.spatial_store import load_layer_geojson, load_summary
from ontology_engine.analyzer import load_territory_ontology_profile
from ontology_engine.scenario_simulator import CANONICAL_SCENARIOS, HORIZON_YEARS, ScenarioLevers

try:
    from data_layer.top50_urban_plans_catalog import TOP_50_OFFICIAL_URBAN_PLANS
except Exception:  # pragma: no cover - fallback when standalone without catalog
    TOP_50_OFFICIAL_URBAN_PLANS = []

_BENCHMARK_INDEX: dict[str, Any] = {
    getattr(p, "benchmark_id", ""): p
    for p in TOP_50_OFFICIAL_URBAN_PLANS
    if getattr(p, "benchmark_id", None)
}

_SWRO_MW_PER_LPS = (0.031536 * 1_000_000.0 * 3.8) / 8760.0 / 1000.0  # ~0.01368 MW/lps
_SWRO_MDP_PER_LPS = 2.45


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
        "title_es": "Superzana Árida & Ciudad 15-Min",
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
    profile = load_territory_ontology_profile(scope_id, use_bigquery=bq_flag)
    summary = load_summary()
    agebs = filter_agebs_for_scope(scope_id)

    pop_2025 = int(profile.get("population") or 100_000)
    annual_pop_g = float(profile.get("annual_pop_growth") or pop_2025 * 0.014)
    projected_new_homes_2050 = max(1, round((annual_pop_g * 25.0 * 0.85) / 3.1))

    mun_map = summary.get("municipalities") or {}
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

    # 4. Distributed Solar rooftop hosting ceiling bounded by isolated SIBCS inverter/substation hosting
    solar_hosting_cap = 48.0 - (10.0 if sub_sat >= 0.92 else 4.0 if sub_sat >= 0.85 else 0.0)
    solar_data_max = _round_to_step(max(34.0, min(48.0, solar_hosting_cap)), 2.0)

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

    return {
        "scope_id": scope_id,
        "scope_name": scope_name,
        "data_envelope": {
            "population_2025": pop_2025,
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
        },
        "lever_bounds": lever_bounds,
    }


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
    extra_swro_capex_mdp = float(applied_levers.get("desalination_added_lps") or 0.0) * _SWRO_MDP_PER_LPS
    scenario_capex_25yr_mdp = round(cum_capex_mdp * 0.72 + extra_swro_capex_mdp, 1)
    fiscal_envelope_25yr_mdp = float(env["fiscal_25yr_envelope_mdp"])
    fiscal_util_pct = round((scenario_capex_25yr_mdp / max(1.0, fiscal_envelope_25yr_mdp)) * 100.0, 1)

    water_status = "PASS" if aq_bal >= 0 else ("WARN" if aq_bal >= -12.0 else "BREACH")
    energy_status = "PASS" if sibcs_pct >= 15.0 else ("WARN" if sibcs_pct >= 12.0 else "BREACH")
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
                f"{sibcs_pct:.1f}% reserve ({yr_pt['desalination_load_mw']:.1f} MW SWRO)"
                if lang == "en"
                else f"{sibcs_pct:.1f}% reserva ({yr_pt['desalination_load_mw']:.1f} MW SWRO)"
            ),
            "limit_summary": (
                f"CENACE ≥12% min reserve · sub. {env['substation_saturation_ratio'] * 100:.0f}%"
                if lang == "en"
                else f"CENACE ≥12% reserva · subest. {env['substation_saturation_ratio'] * 100:.0f}%"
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
