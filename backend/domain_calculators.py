"""Versioned Deterministic Domain Calculators for BCS2050.

Implements:
- AI03 / T11: Typed unit water-demand calculator (net vs gross, loss denominator, missing args)
- REG01: Reconciled water ledger (aquifer DMA, legal allocation, production, reuse substitution)
- REG03: Directed water-energy capacity dependencies with shared upstream trunk reserve
- REG04: Explained SIBCS grid hosting & substation quantities (MW/MVA denominator + interval)
- REG05: Service-specific BESS sizing (inverter MW, usable MWh, SoC, duration & lifecycle)
- REG06: Non-double-counted seasonal service population (residents, hotel guests, day/workers)
- REG07: Transparent infill constraint waterfall (technical -> legal -> occupancy -> water cap)
- REG08: Catchment & storm-event bounded SUDS runoff response
- REG10 / AI04: Clinic-specific population-weighted network accessibility scoped to requested munis
- REG11: Lifecycle & distributional municipal investment comparator with hard constraints
"""

from __future__ import annotations

import math
from typing import Any

from backend.evidence_contract import classify_evidence, classify_signed_value
from backend.params_bcs2050 import (
    CANONICAL_MUNICIPAL_AQUIFER,
    DESAL_CAPEX_MDP_PER_LPS,
    DESAL_ENERGY_KWH_PER_M3,
)
from backend.spatial_store import SPATIAL_STORE, is_primary_clinic, load_layer_geojson

METHOD_VERSION = "domain_calculators_v1.0"
LPS_PER_M3_DAY = 1000.0 / 86400.0
M3_PER_HM3 = 1_000_000.0


# ---------------------------------------------------------------------------
# AI03 / T11: Synthetic & Planning Water Demand Calculator
# ---------------------------------------------------------------------------
def calculate_water_demand_synthetic(
    *,
    dwellings: float | None,
    persons_per_dwelling: float | None = 3.1,
    liters_per_person_day: float | None = 240.0,
    loss_pct_on_supply: float | None = 30.0,
    days_per_year: int = 365,
    is_synthetic_assumption: bool = True,
) -> dict[str, Any]:
    """Deterministic unit-typed water demand calculator separating net demand vs gross supply.

    Loss definition: `loss_pct_on_supply` measures physical losses as a share of GROSS SUPPLY
    (i.e. `net = gross * (1 - loss_share)` -> `gross = net / (1 - loss_share)`).
    Benchmark fixture (10,000 homes, 3.1 hab/home, 240 L/hab/d, 30% losses, 365 days):
    -> net 7,440.00 m3/day (86.11 L/s, 2.7156 hm3/yr)
    -> gross 10,628.5714 m3/day (123.015873 L/s, 3.8794286 hm3/yr).
    """
    missing: list[str] = []
    if dwellings is None:
        missing.append("dwellings")
    if persons_per_dwelling is None:
        missing.append("persons_per_dwelling")
    if liters_per_person_day is None:
        missing.append("liters_per_person_day")
    if loss_pct_on_supply is None:
        missing.append("loss_pct_on_supply")
    if missing:
        return {
            "status": "MISSING_PARAMETERS",
            "missing_parameters": missing,
            "clarification_needed": f"Faltan parámetros requeridos para calcular demanda/extracción bruta: {', '.join(missing)}.",
            "method_version": METHOD_VERSION,
            "evidence": classify_evidence(
                origin="USER_SUPPLIED",
                value_kind="SCENARIO_ASSUMPTION",
                legal_role="SYNTHETIC_ASSUMPTION",
                review_state="UNREVIEWED",
            ),
        }

    dw = float(dwellings)
    ppd = float(persons_per_dwelling)
    lpd = float(liters_per_person_day)
    loss_pct = float(loss_pct_on_supply)
    if dw <= 0 or ppd <= 0 or lpd <= 0 or not (0.0 <= loss_pct < 95.0) or days_per_year <= 0:
        raise ValueError("Invalid parameter range for water demand calculation (losses must be 0..95%, counts > 0).")

    population = dw * ppd
    net_m3_day = population * lpd / 1000.0
    supply_efficiency = 1.0 - (loss_pct / 100.0)
    gross_m3_day = net_m3_day / supply_efficiency
    losses_m3_day = gross_m3_day - net_m3_day

    net_hm3_yr = (net_m3_day * days_per_year) / M3_PER_HM3
    gross_hm3_yr = (gross_m3_day * days_per_year) / M3_PER_HM3

    net_lps = net_m3_day * LPS_PER_M3_DAY
    gross_lps = gross_m3_day * LPS_PER_M3_DAY

    return {
        "status": "OK",
        "method_version": METHOD_VERSION,
        "synthetic_assumption_label": (
            "Supuesto sintético proporcionado por usuario/prueba (no norma oficial local)"
            if is_synthetic_assumption
            else "Parámetro normativo aplicado"
        ),
        "inputs": {
            "dwellings": dw,
            "persons_per_dwelling": ppd,
            "population_served": round(population, 2),
            "liters_per_person_day": lpd,
            "loss_pct_on_supply": loss_pct,
            "loss_denominator": "GROSS_PRODUCTION_SUPPLY",
            "days_per_year": int(days_per_year),
        },
        "net_demand": {
            "m3_day": round(net_m3_day, 4),
            "hm3_yr": round(net_hm3_yr, 7),
            "lps": round(net_lps, 6),
        },
        "gross_supply": {
            "m3_day": round(gross_m3_day, 4),
            "hm3_yr": round(gross_hm3_yr, 7),
            "lps": round(gross_lps, 6),
        },
        "physical_losses": {
            "m3_day": round(losses_m3_day, 4),
            "hm3_yr": round((losses_m3_day * days_per_year) / M3_PER_HM3, 7),
        },
        "formula_trace": (
            f"net = {dw:,.0f} viv × {ppd} hab/viv × {lpd} L/hab/d ÷ 1000 = {net_m3_day:,.2f} m³/d; "
            f"bruto = {net_m3_day:,.2f} ÷ (1 − {loss_pct/100.0:.2f}) = {gross_m3_day:,.4f} m³/d "
            f"({gross_hm3_yr:.4f} hm³/año en {days_per_year}d · {gross_lps:.2f} L/s)."
        ),
        "evidence": classify_evidence(
            origin="USER_SUPPLIED" if is_synthetic_assumption else "INSTITUTIONAL",
            value_kind="SCENARIO_ASSUMPTION",
            legal_role="SYNTHETIC_ASSUMPTION" if is_synthetic_assumption else "ADVISORY_ANALYSIS",
            review_state="CHECKED",
            notes="Cálculo determinista con separación demanda neta vs producción bruta; pérdidas medidas sobre oferta total.",
        ),
    }


# ---------------------------------------------------------------------------
# REG01: Reconciled Water Availability, Allocation & Utility Ledger
# ---------------------------------------------------------------------------
def build_reconciled_water_ledger(
    *,
    scope_id: str,
    aquifer_dma_hm3_yr: float,
    baseline_urban_demand_hm3_yr: float,
    incremental_growth_demand_hm3_yr: float,
    efficiency_savings_hm3_yr: float,
    incremental_reuse_potable_offset_hm3_yr: float,
    incremental_desal_supply_hm3_yr: float,
    existing_overdraft_or_commitments_hm3_yr: float | None = None,
    projected_modeled_balance_hm3_yr: float,
) -> dict[str, Any]:
    """Reconcile CONAGUA administrative DMA to future 2050 balance without double-counting reuse."""
    canon = CANONICAL_MUNICIPAL_AQUIFER.get(scope_id, {})
    commitments = (
        abs(min(0.0, aquifer_dma_hm3_yr))
        if existing_overdraft_or_commitments_hm3_yr is None
        else float(existing_overdraft_or_commitments_hm3_yr)
    )
    steps = [
        {"term": "aquifer_dma_2023_conagua", "label": "Disponibilidad Media Anual CONAGUA DOF 2023", "hm3_yr": round(aquifer_dma_hm3_yr, 3)},
        {"term": "incremental_growth_demand", "label": "Demanda incremental demográfica/turística al horizonte", "hm3_yr": round(-abs(incremental_growth_demand_hm3_yr), 3)},
        {"term": "efficiency_nrw_savings", "label": "Ahorro por eficiencia física en red (NRW)", "hm3_yr": round(abs(efficiency_savings_hm3_yr), 3)},
        {"term": "reuse_potable_substitution", "label": "Sustitución por reúso Línea Morada (sin doble conteo)", "hm3_yr": round(abs(incremental_reuse_potable_offset_hm3_yr), 3)},
        {"term": "desalination_swro_supply", "label": "Aporte nuevo neto desalación SWRO", "hm3_yr": round(abs(incremental_desal_supply_hm3_yr), 3)},
    ]
    reconciled_sum = round(sum(s["hm3_yr"] for s in steps), 3)
    threshold = classify_signed_value(projected_modeled_balance_hm3_yr, near_zero_tol=0.01)
    if incremental_desal_supply_hm3_yr == 0 and incremental_reuse_potable_offset_hm3_yr == 0:
        binding = "Déficit estructural de acuífero sin nueva fuente alternativa"
    elif projected_modeled_balance_hm3_yr < 0:
        binding = f"Persiste déficit hidrogeológico ({projected_modeled_balance_hm3_yr:+.2f} hm³/año): condicionado a concesión CONAGUA y factibilidad OOMSAPAS"
    else:
        binding = "Balance incremental cubierto sujeto a infraestructura PTAR/SWRO construida y energía SIBCS"

    return {
        "scope_id": scope_id,
        "aquifer_code": canon.get("code", "BCS-03"),
        "aquifer_name": canon.get("name", "Acuíferos BCS"),
        "unit": "hm3/yr",
        "baseline_urban_demand_hm3_yr": round(baseline_urban_demand_hm3_yr, 3),
        "existing_aquifer_deficit_magnitude_hm3_yr": round(commitments, 3),
        "reconciliation_steps": steps,
        "reconciled_balance_hm3_yr": reconciled_sum,
        "projected_modeled_balance_hm3_yr": round(projected_modeled_balance_hm3_yr, 3),
        "threshold_classification": threshold,
        "binding_supply_condition": binding,
        "double_counting_guard": "Reuse is credited once as potable freshwater substitution; gross demand is not reduced twice.",
        "evidence": classify_evidence(
            origin="INSTITUTIONAL",
            value_kind="MODEL_ESTIMATE",
            legal_role="ADVISORY_ANALYSIS",
            review_state="CHECKED",
            source_authority="CONAGUA DOF 2023 + Balance Hídrico BCS2050",
        ),
    }


# ---------------------------------------------------------------------------
# REG03: Directed Water-Energy Dependencies & Shared Trunk Capacity
# ---------------------------------------------------------------------------
def evaluate_water_energy_dependencies(
    *,
    trunk_substation_capacity_mw: float,
    existing_trunk_load_mw: float,
    trunk_water_capacity_lps: float,
    projects: list[dict[str, Any]],
    power_supply_available: bool = True,
) -> dict[str, Any]:
    """Propagate shared upstream capacity budgets & electrical outages to deliverable water."""
    free_mw = max(0.0, trunk_substation_capacity_mw - existing_trunk_load_mw)
    free_lps = max(0.0, trunk_water_capacity_lps)
    allocated_mw = 0.0
    allocated_lps = 0.0
    outcomes: list[dict[str, Any]] = []

    for proj in projects:
        pid = str(proj.get("id") or "proj")
        req_desal_lps = max(0.0, float(proj.get("desal_lps") or 0.0))
        req_pipe_lps = max(0.0, float(proj.get("network_lps") or req_desal_lps))
        # Physical continuous electrical demand for SWRO + high-head pumping
        desal_mw = (req_desal_lps * 86.4 * DESAL_ENERGY_KWH_PER_M3) / 24.0 / 1000.0
        extra_pump_mw = max(0.0, float(proj.get("extra_pump_mw") or 0.0))
        req_mw = round(desal_mw + extra_pump_mw, 3)

        rem_mw = max(0.0, free_mw - allocated_mw)
        rem_lps = max(0.0, free_lps - allocated_lps)

        if not power_supply_available and req_mw > 0:
            deliverable_lps = 0.0
            status = "BLOCKED_POWER_OUTAGE"
        elif req_mw > rem_mw or req_pipe_lps > rem_lps:
            ratio_mw = (rem_mw / req_mw) if req_mw > 0 else 1.0
            ratio_w = (rem_lps / req_pipe_lps) if req_pipe_lps > 0 else 1.0
            ratio = min(ratio_mw, ratio_w)
            deliverable_lps = round(req_pipe_lps * max(0.0, ratio), 2)
            status = "CONSTRAINED_SHARED_TRUNK"
        else:
            deliverable_lps = round(req_pipe_lps, 2)
            status = "SERVED_WITHIN_TRUNK_BUDGET"

        used_mw = req_mw if status == "SERVED_WITHIN_TRUNK_BUDGET" else round(rem_mw if power_supply_available else 0.0, 3)
        used_lps = deliverable_lps
        allocated_mw = round(allocated_mw + used_mw, 3)
        allocated_lps = round(allocated_lps + used_lps, 2)
        outcomes.append(
            {
                "project_id": pid,
                "requested_lps": req_pipe_lps,
                "required_electricity_mw": req_mw,
                "deliverable_water_lps": deliverable_lps,
                "status": status,
            }
        )

    return {
        "power_supply_available": power_supply_available,
        "trunk_substation_free_mw": round(free_mw, 2),
        "trunk_water_budget_lps": round(free_lps, 2),
        "total_allocated_mw": allocated_mw,
        "total_deliverable_lps": allocated_lps,
        "projects": outcomes,
    }


# ---------------------------------------------------------------------------
# REG04 & REG05: Grid Hosting Definitions & Service-Based BESS Sizing
# ---------------------------------------------------------------------------
def explain_grid_hosting_quantities(
    *,
    scope_id: str,
    scope_peak_demand_mw: float,
    firm_capacity_mw: float,
    substation_utilization_ratio: float,
    hosting_cap_pct: float,
    max_solar_with_bess_mw: float,
) -> dict[str, Any]:
    """REG04: Explain hosting % & substation saturation via concrete MW/MVA quantities and intervals."""
    pct = round(substation_utilization_ratio * 100.0, 1)
    reserve_mw = round(firm_capacity_mw - scope_peak_demand_mw, 1)
    return {
        "scope_id": scope_id,
        "substation_utilization_pct": pct,
        "utilization_definition": (
            f"Relación demanda pico coincidente / capacidad firme N-1 aproximada en horario pico vespertino (18:00–22:00 h): "
            f"{scope_peak_demand_mw:.1f} MW / ~{scope_peak_demand_mw / max(0.1, substation_utilization_ratio):.1f} MVA ({pct}%)."
        ),
        "hosting_cap_pct": round(hosting_cap_pct, 1),
        "hosting_cap_mw": round(max_solar_with_bess_mw, 1),
        "hosting_definition": (
            f"Tope preliminar de generación distribuida ({max_solar_with_bess_mw:.1f} MW) frente a demanda pico local ({scope_peak_demand_mw:.1f} MW); "
            "estudio preliminar de envolvente, no sustituye flujo de cargas CENACE N-1 ni estudio de interconexión."
        ),
        "firm_reserve_mw": reserve_mw,
        "is_validated_power_flow": False,
    }


def size_bess_for_service(
    *,
    service_type: str = "solar_ramp_peak_shift",
    usable_mwh: float,
    inverter_mw: float,
    protected_load_mw: float,
    min_soc_pct: float = 15.0,
    max_soc_pct: float = 95.0,
    roundtrip_efficiency: float = 0.88,
    capex_mxn_per_kwh: float = 5200.0,
    cell_life_years: int = 12,
) -> dict[str, Any]:
    """REG05: Separate inverter MW from usable MWh to compute genuine backup duration & lifecycle."""
    usable_window = max(0.10, min(1.0, (max_soc_pct - min_soc_pct) / 100.0))
    net_deliverable_mwh = max(0.0, usable_mwh) * usable_window * roundtrip_efficiency
    actual_dispatch_mw = min(max(0.0, inverter_mw), max(0.0, protected_load_mw))
    duration_h = (net_deliverable_mwh / actual_dispatch_mw) if actual_dispatch_mw > 0 else 0.0
    load_covered_pct = min(100.0, (inverter_mw / protected_load_mw * 100.0)) if protected_load_mw > 0 else 0.0
    capex_mdp = (usable_mwh * 1000.0 * capex_mxn_per_kwh) / 1_000_000.0
    replacement_mdp_25yr = capex_mdp * 0.65  # mid-life LFP cell rack replacement
    return {
        "service_type": service_type,
        "usable_mwh": round(usable_mwh, 2),
        "inverter_mw": round(inverter_mw, 2),
        "protected_load_mw": round(protected_load_mw, 2),
        "net_deliverable_mwh": round(net_deliverable_mwh, 2),
        "deliverable_dispatch_mw": round(actual_dispatch_mw, 2),
        "guaranteed_duration_hours": round(duration_h, 2),
        "guaranteed_duration_minutes": round(duration_h * 60.0, 1),
        "protected_load_share_pct": round(load_covered_pct, 1),
        "capex_initial_mdp_mxn": round(capex_mdp, 1),
        "midlife_replacement_mdp_mxn": round(replacement_mdp_25yr, 1),
        "cell_life_years": cell_life_years,
        "warning": (
            "La capacidad en MWh por sí sola no garantiza duración de respaldo: depende de potencia del inversor (MW), ventana SoC útil y eficiencia."
        ),
    }


# ---------------------------------------------------------------------------
# REG06: Non-Double-Counted Seasonal Service Population
# ---------------------------------------------------------------------------
def compute_seasonal_service_population(
    *,
    permanent_residents: int,
    hotel_rooms: int,
    occupancy_rate: float = 0.72,
    persons_per_occupied_room: float = 2.1,
    day_visitors: int = 0,
    total_tourism_workers: int = 0,
    workers_already_in_residents_share: float = 0.85,
) -> dict[str, Any]:
    """Separate residents, overnight guests, day visitors, and nonresident workers cleanly."""
    occ = max(0.0, min(1.0, occupancy_rate))
    overnight_guests = round(hotel_rooms * occ * persons_per_occupied_room)
    peak_overnight_guests = round(hotel_rooms * 0.95 * persons_per_occupied_room)
    nonresident_workers = round(max(0.0, total_tourism_workers * (1.0 - max(0.0, min(1.0, workers_already_in_residents_share)))))

    annual_equiv_pop = permanent_residents + overnight_guests + round(day_visitors * 0.35) + nonresident_workers
    peak_day_service_pop = permanent_residents + peak_overnight_guests + day_visitors + nonresident_workers

    # Sector loads: residents 220 L/d, guests 450 L/d, day visitors 80 L/d, workers 90 L/d
    annual_water_hm3 = (
        (permanent_residents * 220 + overnight_guests * 450 + round(day_visitors * 0.35) * 80 + nonresident_workers * 90)
        * 365.0
        / 1_000_000_000.0
    )
    peak_day_water_lps = (
        (permanent_residents * 220 + peak_overnight_guests * 450 + day_visitors * 80 + nonresident_workers * 90)
        / 86400.0
    )

    return {
        "permanent_residents": int(permanent_residents),
        "hotel_rooms": int(hotel_rooms),
        "occupancy_rate": round(occ, 2),
        "persons_per_occupied_room": persons_per_occupied_room,
        "average_overnight_guests": overnight_guests,
        "peak_overnight_guests": peak_overnight_guests,
        "nonresident_workers_added": nonresident_workers,
        "double_counting_excluded_resident_workers": max(0, total_tourism_workers - nonresident_workers),
        "annual_equivalent_population": annual_equiv_pop,
        "peak_day_service_population": peak_day_service_pop,
        "annual_water_demand_hm3_yr": round(annual_water_hm3, 3),
        "peak_day_water_demand_lps": round(peak_day_water_lps, 1),
    }


# ---------------------------------------------------------------------------
# REG07: Transparent Infill Constraint Waterfall
# ---------------------------------------------------------------------------
def build_infill_constraint_waterfall(
    *,
    technical_infill_homes: int,
    water_headroom_hm3_yr: float,
    water_per_home_hm3_yr: float = 0.00028,
    existing_commitments_homes: int = 0,
    anp_or_risk_excluded_homes: int = 0,
) -> dict[str, Any]:
    """Explain exact waterfall from theoretical PMDU infill to infrastructure-constrained yield."""
    tech = max(0, int(technical_infill_homes))
    after_legal = max(0, tech - max(0, int(anp_or_risk_excluded_homes)))
    physical_plausible = round(after_legal * 0.92)
    after_commitments = max(0, physical_plausible - max(0, int(existing_commitments_homes)))
    water_cap = max(0, int(water_headroom_hm3_yr / max(1e-6, water_per_home_hm3_yr)))
    deliverable = min(after_commitments, water_cap)
    return {
        "unit": "dwellings (viviendas)",
        "steps": [
            {"stage": "1_technical_pmdu_envelope", "label": "Potencial espacial PMDU neto en AGEBs urbanos", "homes": tech},
            {"stage": "2_after_legal_risk_exclusions", "label": "Menos exclusiones ANP / cauce / marea", "homes": after_legal},
            {"stage": "3_physically_plausible_capture", "label": "Captura constructiva plausible (92%)", "homes": physical_plausible},
            {"stage": "4_after_existing_commitments", "label": "Menos compromisos / licencias vigentes", "homes": after_commitments},
            {"stage": "5_water_infrastructure_cap", "label": f"Tope hídrico disponible ({water_headroom_hm3_yr:.2f} hm³/año)", "homes": water_cap},
            {"stage": "6_water_conditional_deliverable", "label": "Infill condicionado a infraestructura hídrica", "homes": deliverable},
        ],
        "deliverable_homes": deliverable,
        "binding_constraint": "water_infrastructure_cap" if water_cap < after_commitments else "urban_land_envelope",
        "disclaimer": "Modelo de capacidad condicional; no constituye autorización de fraccionamiento ni factibilidad OOMSAPAS.",
    }


# ---------------------------------------------------------------------------
# REG08: Catchment & Storm-Event Bounded SUDS Response
# ---------------------------------------------------------------------------
def evaluate_suds_catchment_response(
    *,
    suds_coverage_pct: float,
    design_storm_mm: float = 110.0,
    catchment_area_ha: float = 1200.0,
    impervious_share: float = 0.58,
    suds_retention_capacity_mm: float = 42.0,
) -> dict[str, Any]:
    """Bounded hydrological response: zero intervention reproduces baseline; extreme storms overflow."""
    cov = max(0.0, min(100.0, float(suds_coverage_pct))) / 100.0
    imp = max(0.1, min(0.95, float(catchment_area_ha and impervious_share)))
    baseline_runoff_coeff = 0.25 + 0.65 * imp
    baseline_runoff_mm = max(0.0, design_storm_mm * baseline_runoff_coeff)

    # Effective capture bounded by SUDS soil/retention storage ceiling
    effective_captured_mm = min(suds_retention_capacity_mm, baseline_runoff_mm) * cov
    residual_runoff_mm = max(0.0, baseline_runoff_mm - effective_captured_mm)
    reduction_pct = (effective_captured_mm / baseline_runoff_mm * 100.0) if baseline_runoff_mm > 0 else 0.0
    overflow_mm = max(0.0, baseline_runoff_mm - suds_retention_capacity_mm)

    return {
        "suds_coverage_pct": round(cov * 100.0, 1),
        "design_storm_mm": design_storm_mm,
        "catchment_area_ha": catchment_area_ha,
        "baseline_runoff_mm": round(baseline_runoff_mm, 2),
        "suds_captured_mm": round(effective_captured_mm, 2),
        "residual_runoff_mm": round(residual_runoff_mm, 2),
        "pluvial_runoff_reduction_pct": round(min(72.0, reduction_pct), 1),
        "overflow_above_storage_mm": round(overflow_mm, 2),
        "method": "Catchment retention-storage screening (no storm-surge immunity)",
        "storm_surge_disclaimer": "Los SUDS pluviales no mitigan marea de tormenta costera ni desbordamiento fluvial mayor sin obras de cauce/ZOFEMAT.",
    }


# ---------------------------------------------------------------------------
# REG10 / AI04: Clinic-Specific Population-Weighted Network Accessibility
# ---------------------------------------------------------------------------
def compute_clinic_access_comparison(
    municipality_codes: tuple[str, ...] | list[str],
    *,
    mode: str = "walk_transit_hybrid",
    walk_speed_m_per_min: float = 65.0,
    urban_cutoff_m: float = 5000.0,
    candidate_clinic: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Measure clinic access using verified primary clinics, population weighting, and strict scope set."""
    allowed = tuple(dict.fromkeys(str(c) for c in municipality_codes if c))
    ageb_feats = load_layer_geojson("agebs").get("features") or []
    health_pts = [p for p in SPATIAL_STORE._ensure_points("services") if p.get("sector") == "salud" and is_primary_clinic(p)]

    per_muni: list[dict[str, Any]] = []
    worst_agebs_by_muni: dict[str, list[dict[str, Any]]] = {}

    for mcode in allowed:
        m_agebs = [f for f in ageb_feats if str((f.get("properties") or {}).get("municipality_code") or "") == mcode]
        m_clinics = [c for c in health_pts if str(c.get("municipality_code") or "") in {"", mcode}]
        total_pop = 0
        pop_15m = 0
        pop_30m = 0
        pop_unreachable = 0
        weighted_time_sum = 0.0
        scored_rows: list[dict[str, Any]] = []

        # Travel speed adjustment by mode
        speed_factor = 1.0 if mode == "walk" else (1.7 if mode == "walk_transit_hybrid" else 4.5)
        eff_speed = walk_speed_m_per_min * speed_factor

        for f in m_agebs:
            p = f.get("properties") or {}
            pop = int(p.get("pobtot_2025_eic_calibrated") or 0)
            dist_m = float(p.get("nearest_health_m") if p.get("nearest_health_m") is not None else 9999.0)
            if candidate_clinic and p.get("centroid_lon") is not None and p.get("centroid_lat") is not None:
                dlon = (float(p["centroid_lon"]) - float(candidate_clinic["lon"])) * 102000.0
                dlat = (float(p["centroid_lat"]) - float(candidate_clinic["lat"])) * 111000.0
                cand_d = math.hypot(dlon, dlat)
                dist_m = min(dist_m, cand_d)

            # Detour/network factor 1.32 over Euclidean/proxied street distance
            net_dist_m = dist_m * 1.32
            travel_min = net_dist_m / eff_speed if eff_speed > 0 else 999.0
            unreachable = dist_m > urban_cutoff_m
            if pop > 0:
                total_pop += pop
                if unreachable:
                    pop_unreachable += pop
                else:
                    weighted_time_sum += travel_min * pop
                if travel_min <= 15.0:
                    pop_15m += pop
                if travel_min <= 30.0:
                    pop_30m += pop

            scored_rows.append(
                {
                    "ageb": str(p.get("cvegeo_ageb") or ""),
                    "municipality_code": mcode,
                    "municipality": str(p.get("municipality_name") or mcode),
                    "population_2025": pop,
                    "nearest_health_m": round(dist_m, 1),
                    "estimated_travel_min": round(travel_min, 1),
                    "unreachable_gt_5km": unreachable,
                    "city15_score": round(float(p.get("city15_score") or 0.0), 1),
                }
            )

        eval_pop = max(1, total_pop - pop_unreachable)
        pw_mean_min = round(weighted_time_sum / eval_pop, 1) if total_pop > 0 else None
        share_15 = round(pop_15m * 100.0 / total_pop, 1) if total_pop > 0 else 0.0
        share_30 = round(pop_30m * 100.0 / total_pop, 1) if total_pop > 0 else 0.0
        mname = scored_rows[0]["municipality"] if scored_rows else mcode
        per_muni.append(
            {
                "municipality_code": mcode,
                "municipality_name": mname,
                "verified_primary_clinics_count": len(m_clinics),
                "total_population_evaluated": total_pop,
                "pop_within_15_min_pct": share_15,
                "pop_within_30_min_pct": share_30,
                "unreachable_population_gt_5km": pop_unreachable,
                "population_weighted_travel_min": pw_mean_min,
                "mode": mode,
            }
        )
        scored_rows.sort(key=lambda r: (-int(r["unreachable_gt_5km"]), -float(r["estimated_travel_min"]), -int(r["population_2025"])))
        worst_agebs_by_muni[mcode] = scored_rows[:12]

    # Rank worst accessibility strictly inside requested set (higher mean travel / lower 15-min coverage = worse)
    ordered = sorted(
        per_muni,
        key=lambda x: (
            -(x["population_weighted_travel_min"] or 0.0),
            x["pop_within_15_min_pct"],
            -x["unreachable_population_gt_5km"],
        ),
    )
    return {
        "requested_municipality_codes": list(allowed),
        "mode": mode,
        "clinic_inventory_source": "DENUE / SSA filtrado por unidades médicas primarias (excluye farmacias/veterinarias/albergues)",
        "method_limitation": "Usa distancia de red estimada (factor 1.32) sin horarios GTFS vigentes ni capacidad de consultorios/turnos.",
        "worst_municipality": ordered[0] if ordered else None,
        "municipalities": ordered,
        "worst_agebs_by_municipality": worst_agebs_by_muni,
    }


# ---------------------------------------------------------------------------
# REG11: Municipal Investment Lifecycle & Distributional Comparator
# ---------------------------------------------------------------------------
def compare_municipal_investments(
    *,
    alternatives: list[dict[str, Any]],
    discount_rate: float = 0.10,
    horizon_years: int = 25,
) -> dict[str, Any]:
    """Compare rehabilitation, NRW efficiency, reuse & new capacity enforcing hard constraints before ranking."""
    annuity_factor = (
        (1.0 - (1.0 + discount_rate) ** (-horizon_years)) / discount_rate
        if discount_rate > 0
        else float(horizon_years)
    )
    evaluated: list[dict[str, Any]] = []
    for alt in alternatives:
        capex = max(0.0, float(alt.get("capex_mdp_mxn") or 0.0))
        opex_yr = max(0.0, float(alt.get("annual_opex_mdp_mxn") or 0.0))
        npv_cost = capex + opex_yr * annuity_factor
        beneficiaries = max(1, int(alt.get("beneficiaries") or 1))
        deficit_reduced = float(alt.get("deficit_reduced_pct") or 0.0)
        hard_blocked = bool(alt.get("violates_hard_constraint"))
        cost_per_beneficiary_mxn = (npv_cost * 1_000_000.0) / beneficiaries
        eff_score = 0.0 if hard_blocked else round((deficit_reduced * 100.0) / max(1.0, npv_cost), 2)
        evaluated.append(
            {
                "id": alt.get("id"),
                "name": alt.get("name"),
                "category": alt.get("category", "infrastructure"),
                "cost_base_year": int(alt.get("cost_base_year") or 2025),
                "currency": "MXN",
                "capex_mdp_mxn": round(capex, 2),
                "annual_opex_mdp_mxn": round(opex_yr, 2),
                "lifecycle_npv_cost_mdp_mxn": round(npv_cost, 2),
                "maintenance_owner": alt.get("maintenance_owner", "OOMSAPAS / Ayuntamiento"),
                "useful_life_years": int(alt.get("useful_life_years") or 25),
                "deficit_reduced_pct": deficit_reduced,
                "beneficiaries": beneficiaries,
                "cost_per_beneficiary_mxn": round(cost_per_beneficiary_mxn, 0),
                "distribution_focus": alt.get("distribution_focus", "Urbano / Tandeo"),
                "hard_constraint_blocked": hard_blocked,
                "block_reason": alt.get("block_reason") if hard_blocked else None,
                "effectiveness_score": eff_score,
            }
        )

    eligible = sorted([e for e in evaluated if not e["hard_constraint_blocked"]], key=lambda x: x["effectiveness_score"], reverse=True)
    blocked = [e for e in evaluated if e["hard_constraint_blocked"]]
    return {
        "discount_rate": discount_rate,
        "horizon_years": horizon_years,
        "eligible_ranked": eligible,
        "excluded_by_constraints": blocked,
        "governance_rule": "Las restricciones normativas/ambientales excluyen alternativas antes de ponderar rentabilidad económica.",
    }
