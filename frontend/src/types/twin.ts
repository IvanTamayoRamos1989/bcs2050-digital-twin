export type AretianPhase = "diagnostics" | "goals" | "scenarios" | "recommendations";

export type ViewMode = "technical" | "citizen";

export type EngineMode = "deck3d" | "cesium3d";

export type BasemapMode = "obsidian" | "satellite" | "terrain";

export type ChallengeId =
  | "housing_land"
  | "urban_form_15m"
  | "economy_clusters"
  | "water_energy_climate"
  | "mobility_corridors";

export type AgebMetricKey =
  | "city_science_index"
  | "city15_score"
  | "fractality_score"
  | "harmony_score"
  | "landuse_entropy_score"
  | "infill_homes_potential"
  | "solar_mw"
  | "surge_exposed_pct"
  | "carrying_resilience_score"
  | "density_hab_ha_2025"
  | "irs_score_2025_eic_calibrated";

export interface CameraPreset {
  lon: number;
  lat: number;
  zoom: number;
  pitch?: number;
  bearing?: number;
}

export interface MunicipalitySummary {
  municipality_code: string;
  name: string;
  corridor: string;
  population_2020: number;
  population_inegi_2020_official?: number;
  population_2025: number;
  dwellings_2025: number;
  ageb_count: number;
  buildings_3d_count: number;
  built_gfa_m2: number;
  infill_homes_potential: number;
  solar_mw: number;
  solar_gwh_yr: number;
  surge_exposed_buildings: number;
  city_science_index: number;
  city15_score: number;
  fractality_score: number;
  harmony_score: number;
  landuse_entropy_score: number;
  carrying_resilience_score: number;
  socioecon_score: number;
  ipcc_slr_2050_ssp585_m: number;
  coastal_erosion_sites: number;
  mangrove_buffer_ha: number | null;
  demography_source?: string;
  camera: CameraPreset;
}

export interface CitySummary {
  slug: string;
  name: string;
  municipality_code: string;
  buildings_count: number;
  mean_height_m: number;
  max_height_m: number;
  footprint_ha: number;
  total_gfa_m2: number;
  rooftop_solar_mw: number;
  rooftop_solar_gwh_yr: number;
  surge_exposed_buildings: number;
  surge_exposed_pct: number;
  camera: CameraPreset;
}

export interface CorridorArc {
  id: string;
  name: string;
  source: [number, number];
  target: [number, number];
  flow_index: number;
  corridor: string;
}

export interface CanonicalKpis {
  state: {
    scope_id: string;
    name: string;
    population_inegi_2020_official: number;
    population_2020_urban_agebs: number;
    population_2025_eic_calibrated: number;
    aquifers_bcs_official_count: number;
    aquifers_bcs_no_availability_count: number;
    aquifers_strict_deficit_count: number;
    aquifers_zero_availability_code: string;
    aquifers_transboundary_polygons: number;
    aquifers_transboundary_code: string;
    bigquery_gold_views: string[];
    reconciliation_notes: string;
    reconciliation_notes_en?: string;
  };
  municipalities: Record<
    string,
    {
      name: string;
      population_inegi_2020_official: number;
      population_2025_eic_calibrated: number;
      water_rationing_coverage: string;
      transit_coverage: string;
    }
  >;
  municipal_coverage_audit: {
    municipality_code: string;
    municipality_name: string;
    water_rationing_status: string;
    water_rationing_status_en?: string;
    transit_inventory_status: string;
    transit_inventory_status_en?: string;
    notes: string;
  }[];
}

export interface MetadataCatalogRecord {
  identifier: string;
  title: string;
  abstract: string;
  source_agency: string;
  source_url: string;
  reference_date: string;
  last_updated_utc: string;
  update_cadence: string;
  crs: string;
  spatial_accuracy_note: string;
  data_nature: string;
  license_spdx: string;
  attribution_text: string;
  distribution_url: string;
  dataset_scope: string;
  feature_count: number | null;
}

export interface MetadataCatalogResponse {
  standard: string;
  conformsTo: string[];
  generated_at: string;
  basemap_attributions: string[];
  summary: {
    total_records: number;
    twin_records: number;
    panel_v2_records: number;
    counts_by_data_nature: Record<string, number>;
  };
  canonical_kpis: CanonicalKpis;
  records: MetadataCatalogRecord[];
}

export interface OverviewResponse {
  generated_at: string;
  state: {
    scope_id: string;
    name: string;
    population_2025: number;
    population_inegi_2020_official?: number;
    population_2020_urban_agebs?: number;
    aquifers_bcs_official_count?: number;
    aquifers_bcs_no_availability_count?: number;
    aquifers_strict_deficit_count?: number;
    dwellings_2025: number;
    agebs_count: number;
    buildings_3d_count: number;
    zoning_parcels_count: number;
    essential_services_count: number;
    transit_stops_count: number;
    aquifers_count: number;
    aquifers_in_deficit_count: number;
    total_aquifer_dma_2023_hm3: number;
    tandeo_sectors_lapaz: number;
    power_lines_count: number;
    substations_count: number;
    power_plants_count: number;
    planned_projects_count: number;
    poer_ugas_count: number;
    anps_count: number;
    total_built_gfa_m2: number;
    infill_homes_potential: number;
    rooftop_solar_mw: number;
    rooftop_solar_gwh_yr: number;
    surge_exposed_buildings: number;
    city_science_index: number;
    city15_score: number;
    fractality_score: number;
    harmony_score: number;
    landuse_entropy_score: number;
    carrying_resilience_score: number;
    socioecon_score: number;
    camera: CameraPreset;
  };
  municipalities: Record<string, MunicipalitySummary>;
  cities: Record<string, CitySummary>;
  corridor_arcs: CorridorArc[];
  capabilities: Record<string, boolean>;
  layers_available: string[];
}

export interface BuildingRecord {
  id: number;
  building_id: string;
  city_slug: string;
  city_name: string;
  mun_code: string;
  ageb_cvegeo: string;
  height_m: number;
  floors: number;
  footprint_m2: number;
  gfa_m2: number;
  ground_elev_m: number;
  solar_kwp: number;
  surge_risk: number;
  lon: number;
  lat: number;
  polygon: [number, number][];
}

export interface ZoningParcelRecord {
  id: number;
  zone_id: string;
  city_name: string;
  mun_code: string;
  land_use_code: string;
  category: string;
  cos_max: number | null;
  cus_max: number | null;
  max_levels: number | null;
  area_ha: number;
  polygon: [number, number][];
}

export interface H3CellRecord {
  h3_index: string;
  resolution: number;
  lon: number;
  lat: number;
  clipped_polygon?: [number, number][];
  area_km2: number;
  mun_code: string;
  city_name: string;
  dominant_ageb?: string | null;
  buildings_count: number;
  total_footprint_m2: number;
  total_gfa_m2: number;
  built_density_pct: number;
  avg_height_m: number;
  max_height_m: number;
  avg_elev_m: number;
  solar_mw: number;
  surge_exposed_count: number;
  surge_exposed_pct: number;
  population_2025: number;
  infill_homes_potential: number;
  city_science_index: number;
  city15_score: number;
  fractality_score: number;
  harmony_score: number;
  landuse_entropy_score: number;
  carrying_resilience_score: number;
  density_hab_ha_2025: number;
  irs_score_2025_eic_calibrated: number;
}

export type H3ResolutionMode = "auto" | 5 | 6 | 7 | 8 | 9;

export interface H3GridResponse {
  index_engine: string;
  resolution: number;
  hex_avg_area_km2: number;
  hex_avg_edge_km: number;
  count: number;
  total_buildings: number;
  total_solar_mw: number;
  cells: H3CellRecord[];
}

export interface H3InspectInfo {
  h3_res5: string;
  h3_res6: string;
  h3_res7: string;
  h3_res8: string;
  h3_res9: string;
  cell_res8: H3CellRecord;
  ring1_avg_csi: number | null;
  ring1_buildings_count: number;
  ring1_neighbors_count: number;
}

export interface ZoningMatrixInstrument {
  municipality: string;
  instrument_id: string;
  instrument_name: string;
  boge_date: string;
  legal_status: string;
  pending_note: string;
}

export interface ZoningMatrixRule {
  code: string;
  label: string;
  cos_max: number;
  cus_max: number;
  max_levels: number;
  max_density_viv_ha: number;
  min_lot_m2: number;
  min_front_m: number;
  compatible_uses: string[];
  conditioned_uses: string[];
  prohibited_uses: string[];
  source_zone_code?: string;
  source_category?: string;
  cos_cus_inferred?: boolean;
  instrument: ZoningMatrixInstrument;
}

export interface PreDictamenRequest {
  lon: number;
  lat: number;
  building_pk?: number | null;
  ageb_cvegeo?: string | null;
  proyecto_nombre?: string;
  uso_propuesto: "habitacional" | "mixto" | "comercial" | "turistico" | "equipamiento" | "industrial";
  superficie_predio_m2: number;
  superficie_desplante_m2: number;
  superficie_construccion_m2: number;
  niveles_propuestos: number;
  viviendas_propuestas: number;
  language?: "es" | "en";
}

export interface PreDictamenGate {
  id: string;
  label: string;
  status: "CUMPLE" | "CONDICIONADO" | "NO_CUMPLE" | string;
  detail: string;
}

export interface PreDictamenResponse {
  verdict: "PRE_FACTIBLE" | "CONDICIONADO" | "NO_FACTIBLE" | "REQUIERE_VALIDACION_CATASTRAL" | string;
  project_name: string;
  coordinates: { lon: number; lat: number };
  municipality_code: string;
  municipality_name: string;
  instrument: ZoningMatrixInstrument;
  zone_rule: ZoningMatrixRule;
  proposed_metrics: Record<string, unknown>;
  gates: PreDictamenGate[];
  audit: {
    folio_hash: string;
    generated_at_utc: string;
    sources: string[];
    disclaimer: string;
  };
}

export interface InspectResponse {
  coordinates: { lon: number; lat: number };
  building: Record<string, unknown> | null;
  ageb: Record<string, unknown> | null;
  h3?: H3InspectInfo | null;
  zoning: Record<string, unknown> | null;
  zoning_matrix?: ZoningMatrixRule | null;
  terrain_elevation_m?: number | null;
  aquifer: Record<string, unknown> | null;
  tandeo_lapaz: Record<string, unknown> | null;
  poer_uga: Record<string, unknown> | null;
  protected_area: Record<string, unknown> | null;
  ejido_or_reserve?: Record<string, unknown> | null;
  hazard_zone?: Record<string, unknown> | null;
  nearest_services: Record<string, { name: string; sector: string; walk_m: number; walk_min: number }[]>;
  nearest_transit: { name: string; mode: string; walk_m: number }[];
  nearest_substation: { name: string; voltage: string; distance_km: number } | null;
}

export interface TrackedTarget {
  mode: "air" | "marine";
  label: string;
  lon: number;
  lat: number;
  elevM: number | null;
  detail: string;
}

export interface VvuqMetadata {
  standard: string;
  engine_family: string;
  calibration_dataset: string;
  validation_error_rmse_or_mape: Record<string, number | string>;
  p10_p50_p90_uncertainty_band: Record<string, unknown>;
  assumptions: string[];
  legal_disclaimer: string;
  backtest_report?: string;
}

export interface SimulationTrajectoryPoint {
  year: number;
  population: number;
  hotel_keys: number;
  cumulative_new_sprawl_ha: number;
  aquifer_effective_balance_hm3_yr: number;
  desalination_load_mw: number;
  sibcs_headroom_mw: number;
  sibcs_reserve_margin_pct: number;
  flood_mitigated_pct: number;
  period_capex_mdp: number;
  sdi_score_100: number;
  deployed_rooftop_solar_mw?: number;
  carrying_capacity_status: string;
  sdi_p10?: number;
  sdi_p50?: number;
  sdi_p90?: number;
  aquifer_p10?: number;
  aquifer_p50?: number;
  aquifer_p90?: number;
  sibcs_margin_p10?: number;
  sibcs_margin_p50?: number;
  sibcs_margin_p90?: number;
}

export interface LeverDataBound {
  key: string;
  label: string;
  unit: string;
  hard_min: number;
  hard_max: number;
  data_min: number;
  data_max: number;
  baseline: number;
  best_practice_target: number;
  step: number;
  limiting_factor: string;
  data_source: string;
}

export interface ClampedLeverNotice {
  key: string;
  label: string;
  unit: string;
  requested: number;
  applied_limit: number;
  data_min: number;
  data_max: number;
  limiting_factor: string;
  data_source: string;
}

export interface SubsystemConstraintCheck {
  id: string;
  label: string;
  status: "PASS" | "WARN" | "BREACH";
  utilization_pct: number;
  metric_summary: string;
  limit_summary: string;
  source: string;
}

export interface BestPracticePlanRef {
  benchmark_id: string;
  global_rank: number;
  city: string;
  country: string;
  plan_official_title: string;
  enacting_government: string;
  adoption_year: number;
  official_portal_url: string;
}

export interface BestPracticePlaybook {
  id: string;
  base_scenario_name: string;
  benchmark_cities: string;
  title: string;
  subtitle: string;
  doctrine_tag: string;
  bcs_transferable_rule: string;
  recommended_layers: string[];
  levers: Record<string, number>;
  data_bounded_levers: Record<string, number>;
  clamped_count: number;
  clamped_preview: ClampedLeverNotice[];
  benchmark_plans: BestPracticePlanRef[];
}

export interface BestPracticesResponse {
  scope_id: string;
  scope_name: string;
  data_envelope: Record<string, number>;
  lever_bounds: Record<string, LeverDataBound>;
  canonical_scenarios: string[];
  playbooks: BestPracticePlaybook[];
}

export interface ScenarioDataConstraints {
  enforce_data_limits: boolean;
  overall_feasibility: "FEASIBLE" | "CONSTRAINED" | "INFEASIBLE";
  feasible_score_pct: number;
  clamped_levers: ClampedLeverNotice[];
  exceeded_levers: ClampedLeverNotice[];
  subsystem_checks: SubsystemConstraintCheck[];
  lever_bounds: Record<string, LeverDataBound>;
  data_envelope: Record<string, number>;
  scenario_capex_25yr_mdp: number;
  fiscal_envelope_25yr_mdp: number;
  fiscal_utilization_pct: number;
  active_playbook: {
    id: string;
    title: string;
    subtitle: string;
    doctrine_tag: string;
    benchmark_cities: string;
    bcs_transferable_rule: string;
    recommended_layers: string[];
    benchmark_plans: BestPracticePlanRef[];
  } | null;
  bau_delta_2050?: {
    year?: number;
    sdi_delta: number;
    scenario_sdi?: number;
    bau_sdi?: number;
    aquifer_delta_hm3: number;
    scenario_aquifer_hm3_yr?: number;
    bau_aquifer_hm3_yr?: number;
    sibcs_margin_delta_pct: number;
    scenario_sibcs_pct?: number;
    bau_sibcs_pct?: number;
    sprawl_avoided_ha: number;
    sprawl_avoided_active_year_ha?: number;
  };
  bau_delta_active_year?: {
    year?: number;
    sdi_delta: number;
    scenario_sdi?: number;
    bau_sdi?: number;
    aquifer_delta_hm3: number;
    scenario_aquifer_hm3_yr?: number;
    bau_aquifer_hm3_yr?: number;
    sibcs_margin_delta_pct: number;
    scenario_sibcs_pct?: number;
    bau_sibcs_pct?: number;
    sprawl_avoided_ha: number;
    sprawl_avoided_active_year_ha?: number;
  };
  feasible_potential?: {
    technical_infill_homes: number;
    feasible_infill_homes: number;
    water_headroom_hm3_yr: number;
    water_limiting_citation: string;
    technical_solar_mw: number;
    feasible_solar_mw: number;
    grid_hosting_cap_pct: number;
    grid_limiting_citation: string;
  };
}

export interface SimulationResponse {
  analysis_id?: string;
  baseline_id?: string;
  scope_id: string;
  scope_name: string;
  scope_level: string;
  scenario_name: string;
  scenario_meta: { title: string; tag: string; summary: string };
  target_year: number;
  levers: Record<string, number>;
  sdi_score_2031: number;
  sdi_score_2050: number;
  carrying_capacity_breach_year: number | null;
  breach_warnings: string[];
  trajectory: SimulationTrajectoryPoint[];
  active_year_snapshot: SimulationTrajectoryPoint & {
    deployed_rooftop_solar_mw: number;
    total_rooftop_potential_mw: number;
    state_infill_capacity_homes: number;
  };
  ageb_deltas: Record<string, { height_multiplier: number; projected_solar_mw: number; water_relief_factor: number }>;
  vvuq?: VvuqMetadata;
  data_constraints?: ScenarioDataConstraints;
  water_ledger?: Record<string, unknown>;
  bess_sizing?: Record<string, unknown>;
  grid_hosting_detail?: Record<string, unknown>;
  suds_catchment_response?: Record<string, unknown>;
  coverage?: CoverageResponse;
  analysis_contract?: Record<string, unknown>;
  infill_waterfall?: Record<string, unknown>;
}

export interface GoalGapResponse {
  scope_id: string;
  scope_name: string;
  population_2025: number;
  projected_new_people_2050: number;
  projected_new_homes_2050: number;
  infill_homes_needed: number;
  zoned_infill_capacity_homes: number;
  infill_absorption_coverage_pct: number;
  target_solar_mw: number;
  recommended_desal_lps: number;
  recommended_desal_mw?: number;
  desal_capex_mdp?: number;
  params_version?: string;
  estimated_capex_mdp_mxn: number;
  capex_breakdown_mdp: Record<string, number>;
  pillars: { id: string; label: string; unit: string; current: number; target: number; gap: number }[];
  optimal_levers: Record<string, number>;
  vvuq?: VvuqMetadata;
}

export type OgcPhysicsProcessId = "arroyo_flood_sfincs" | "network_isochrone_r5py" | "water_network_wntr";

export interface OgcPhysicsJobStatus {
  jobID: string;
  processID: string;
  status: "accepted" | "running" | "successful" | "failed" | string;
  execution_backend?: string;
  cloud_run_execution?: string;
  error?: string | null;
}

export interface OgcPhysicsJobResult {
  process_id: OgcPhysicsProcessId | string;
  execution_backend?: string;
  summary: Record<string, number | string | boolean | number[]>;
  overlay_geojson?: GeoJSON.FeatureCollection;
  artifact_urls?: {
    overlay_geojson?: string;
    flood_depth_cog?: string;
    result_json?: string;
  };
  camera?: CameraPreset;
  tank_depletion_series?: {
    hour: number;
    baseline_pressure_m: number;
    scenario_pressure_m: number;
    tank_norte_m: number;
    tank_sur_m: number;
  }[];
  vvuq?: VvuqMetadata;
}

export interface ActivePhysicsOverlay {
  jobId: string;
  processId: OgcPhysicsProcessId | string;
  result: OgcPhysicsJobResult;
}

export interface PhysicsRunEntry extends ActivePhysicsOverlay {
  label: string;
  visible: boolean;
  createdAt: string;
  origin?: [number, number] | null;
  camera?: CameraPreset;
}

export interface ActionHighlightTarget {
  id: string;
  agebCvegeo: string;
  title: string;
  municipality: string;
  population2025: number;
  buildings3dCount: number;
  camera: CameraPreset;
  nearestHealth?: { name: string; lon: number; lat: number; distance_m: number } | null;
  nearestTransit?: { name: string; lon: number; lat: number; distance_m: number } | null;
  expiresAt: number;
}

export interface PriorityActionCard {
  id: string;
  challenge: string;
  priority: string;
  title: string;
  rationale: string;
  metric_badge: string;
  municipality: string;
  ageb_cvegeo: string;
  population_2025?: number;
  buildings_3d_count?: number;
  nearest_health?: { name: string; lon: number; lat: number; distance_m: number } | null;
  nearest_transit?: { name: string; lon: number; lat: number; distance_m: number } | null;
  camera: CameraPreset;
}

export interface RecommendationsResponse {
  scope_id: string;
  sdi_100: { sdi_score_100: number; pillars: Record<string, number> };
  carrying_capacity: {
    overall_status: string;
    limiting_factors: string[];
    water: Record<string, number | string>;
    energy: Record<string, unknown>;
    land: Record<string, unknown>;
  };
  contradictions: { id?: string; severity?: string; message?: string; description?: string; title?: string }[];
  decision_lenses: {
    lens_id: string;
    lens_name: string;
    score_100: number;
    verdict: string;
    recommended_actions: string[];
  }[];
  priority_actions: PriorityActionCard[];
}

export interface ChatCitation {
  doc_id: string;
  display_title?: string | null;
  chunk_id?: string | null;
  doc_type?: string | null;
  municipality_code?: string | null;
  source_uri?: string | null;
  page_or_section?: string | null;
  distance?: number | null;
  excerpt?: string | null;
  supports_claim?: boolean;
  version?: string | null;
  evidence_classification?: Record<string, unknown>;
}

export interface ChatMapLegendItem {
  label: string;
  color: string;
}

export interface ParetoScenarioOption {
  objective: "balanced_sdi" | "max_water" | "low_capex";
  title: string;
  badge: string;
  summary: string;
  levers: Record<string, number>;
  sdi_score_2050: number;
  aquifer_balance_2050_hm3: number;
  sibcs_reserve_2050_pct: number;
  sprawl_2050_ha: number;
  scenario_capex_25yr_mdp: number;
  fiscal_utilization_pct: number;
  overall_feasibility: "FEASIBLE" | "CONSTRAINED" | "INFEASIBLE";
  feasible_score_pct: number;
  sdi_per_1000_mdp: number;
  converged_with?: string[];
  convergence_note?: string | null;
}

export interface ScenarioOptimizeResponse {
  scope_id: string;
  scope_name: string;
  selected_objective: "balanced_sdi" | "max_water" | "low_capex";
  candidates_evaluated: number;
  recommended_levers: Record<string, number>;
  pareto_options: ParetoScenarioOption[];
}

export interface CitedLocation {
  id: string;
  label: string;
  municipality: string;
  detail?: string;
  lon: number;
  lat: number;
  zoom?: number;
}

export interface ChatMapAction {
  intent: string;
  title: string;
  subtitle?: string;
  matched_count: number;
  total_matched_count?: number;
  layers_to_enable?: (keyof LayerVisibility)[];
  layers_to_disable?: (keyof LayerVisibility)[];
  active_metric?: AgebMetricKey | null;
  active_challenge?: ChallengeId | null;
  agebs_3d_mode?: boolean | null;
  h3_resolution?: number | null;
  terrain_3d_enabled?: boolean | null;
  terrain_exaggeration?: number | null;
  basemap_mode?: BasemapMode | null;
  fly_to?: CameraPreset | null;
  legend?: ChatMapLegendItem[];
  highlight_geojson?: GeoJSON.FeatureCollection | null;
  clear_highlight?: boolean;
  clear_previous_layers?: boolean;
  reset_thematic_layers?: boolean;
  target_scope_id?: string | null;
  _appliedAt?: number;
  cited_locations?: CitedLocation[];
  scenario_action?: {
    open_scenarios_tab?: boolean;
    scope_id?: string;
    playbook_id?: string | null;
    enforce_data_limits?: boolean;
    optimize_objective?: "balanced_sdi" | "max_water" | "low_capex" | null;
    custom_levers?: Record<string, number> | null;
  } | null;
}

export interface ChatAssessmentContract {
  status: string;
  conclusion: string;
  scope_geography: string[];
  scope_name: string;
  scenario_or_baseline: string;
  synthesis_disclosure: string;
  evidence_used: Record<string, unknown>[];
  unresolved_items: { id?: string; title?: string; summary?: string }[];
  recommended_actions: string[];
}

export interface ChatResponse {
  query: string;
  scope_id: string;
  scope_name: string;
  language?: "es" | "en";
  engine_mode?: "vertex_gemini_grounded" | "deterministic_fallback" | string;
  model_used?: string | null;
  tools_used?: string[];
  citations?: ChatCitation[];
  uncertainty_note?: string | null;
  implan_context_used?: boolean;
  answer_markdown: string;
  fly_to: CameraPreset | null;
  map_action?: ChatMapAction | null;
  cited_locations?: CitedLocation[];
  lineage: string[];
  verification_status?: string;
  verification_badge?: string;
  assessment?: ChatAssessmentContract;
  active_analysis_id?: string | null;
}

export interface ValidationReportResponse {
  report_id: string;
  generated_at_utc: string;
  work_item_status: {
    standard: string;
    stage: string;
    disclosure: string;
  };
  calibration_summary: {
    module: string;
    dataset: string;
    metric: string;
    value: string | number;
    limitation: string;
  }[];
  eic_2025_benchmark: Record<string, unknown>;
  p10_p90_definition: Record<string, unknown>;
}

export interface CoverageResponse {
  scope_id: string;
  scope_name: string;
  overall_status: "COMPLETE" | "PARTIAL" | "INCOMPLETE" | string;
  datasets: Record<string, string>;
  material_gaps: string[];
}

export interface ReadinessItem {
  id: string;
  name: string;
  readiness_state: string;
  state_label: string;
  evidence_url: string;
  limitation: string;
}

export interface DecisionCaseRecord {
  case_id: string;
  access_scope: string;
  title: string;
  question: string;
  scope_id: string;
  geography_ids: string[];
  scenario_id: string;
  analysis_id?: string | null;
  project_assumptions: Record<string, unknown>;
  verified_facts: Record<string, unknown>[];
  alternatives: Record<string, unknown>[];
  unresolved_items: { id?: string; title?: string; status?: string; evidence_ref?: string }[];
  responsible_actors: string[];
  next_actions: string[];
  conclusion: string;
  review_state: "draft" | "reviewed" | "issued" | string;
  recalculation_required?: boolean;
  created_at_utc: string;
  updated_at_utc: string;
}

export interface AerialTourWaypoint {
  title: string;
  summary?: string;
  key_datum?: string;
  lon: number;
  lat: number;
  zoom: number;
  pitch: number;
  bearing: number;
  duration_ms?: number;
}

export interface AerialTour {
  id: string;
  name: string;
  short_label: string;
  scope_id: string;
  corridor_id: string;
  description: string;
  waypoints: AerialTourWaypoint[];
}

export interface CorridorPreset {
  id: string;
  label: string;
  scope_id: string;
  bbox: [number, number, number, number];
}

export interface AecBimBridgeItem {
  layer: string;
  tools: string;
  status: string;
  role_in_bcs2050: string;
}

export interface ArchitectureResponse {
  capabilities: Record<string, boolean>;
  tileset_3d_url?: string;
  ogc_endpoints?: Record<string, string>;
  benchmarks: { name: string; reference: string; metrics: string; adoption_in_bcs2050: string }[];
  commercial_tiers?: { tier: string; budget_usd_yr: string; items: string[] }[];
  top_opensource_engines: { name: string; category: string; status: string }[];
  aec_bim_bridge?: AecBimBridgeItem[];
}

export interface Tiles3DInfoResponse {
  standard: string;
  tileset_url: string;
  buildings_count: number;
  cities_count: number;
  cache_control: string;
  ogc_endpoints: Record<string, string>;
}

export interface TelemetryFeedMeta {
  status: "LIVE" | "CACHED" | "STALE" | "OFFLINE" | string;
  upstream_ok: boolean;
  fetched_at?: string | null;
  age_seconds?: number | null;
  freshness_es: string;
  freshness_en: string;
  latency_ms?: number | null;
  source?: string;
  notice?: string;
  count: number;
}

export interface LiveTelemetrySummary {
  updated_at: string;
  ingested_at?: string | null;
  age_seconds?: number | null;
  cache_backend?: string;
  overall_status?: "LIVE" | "CACHED" | "STALE" | "OFFLINE" | string;
  weather: Record<string, { temp_c?: number; humidity_pct?: number; wind_kmh?: number; municipality_code?: string; name?: string; time?: string; error?: string }>;
  aircraft: {
    count: number;
    stale: boolean;
    source?: string;
    notice?: string;
    aircraft: {
      icao24: string;
      callsign: string;
      registration?: string;
      aircraft_type?: string;
      aircraft_desc?: string;
      country: string;
      lon: number;
      lat: number;
      altitude_m: number;
      altitude_ft?: number;
      velocity_ms: number;
      speed_kt?: number;
      heading: number;
      vertical_rate_fpm?: number;
      squawk?: string;
      on_ground?: boolean;
      provider?: string;
    }[];
  };
  marine: {
    count: number;
    total_detected?: number;
    capped?: boolean;
    cap_limit?: number;
    connected: boolean;
    source?: string;
    notice?: string;
    vessels: {
      mmsi: string;
      name: string;
      type: string;
      lon: number;
      lat: number;
      sog?: number;
      cog?: number;
      heading?: number;
      destination?: string;
      corridor_zone?: string;
      last_seen_at?: string;
    }[];
  };
  cyclones: { count: number; active_storms: unknown[]; source: string };
  feeds?: {
    weather: TelemetryFeedMeta;
    aircraft: TelemetryFeedMeta;
    marine: TelemetryFeedMeta;
    cyclones: TelemetryFeedMeta;
  };
}

export interface SensorObservationRecord {
  "@iot.id": string;
  phenomenonTime: string;
  resultTime?: string;
  result: number | string | boolean | null;
  resultQuality?: string;
  parameters?: Record<string, unknown>;
}

export interface SensorDatastreamRecord {
  "@iot.id": string;
  name: string;
  description?: string;
  unitOfMeasurement?: { name?: string; symbol?: string; definition?: string };
  Observations?: SensorObservationRecord[];
}

export interface SensorLocationRecord {
  "@iot.id": string;
  name?: string;
  encodingType?: string;
  location?: { type: string; coordinates: [number, number] };
}

export interface SensorThingRecord {
  "@iot.id": string;
  "@iot.selfLink"?: string;
  name: string;
  description?: string;
  properties?: {
    category?: string;
    municipality_code?: string;
    feed_status?: string;
    origin?: string;
    source?: string;
    [key: string]: unknown;
  };
  Locations?: SensorLocationRecord[];
  Datastreams?: SensorDatastreamRecord[];
}

export interface SensorThingsCollectionResponse {
  "@iot.count"?: number;
  value: SensorThingRecord[];
}

export interface LayerVisibility {
  h3Grid: boolean;
  buildings3d: boolean;
  agebs: boolean;
  zoning: boolean;
  aquifers: boolean;
  tandeo: boolean;
  powerGrid: boolean;
  services: boolean;
  transit: boolean;
  poer: boolean;
  anps: boolean;
  corridorArcs: boolean;
  plannedProjects: boolean;
  liveTelemetry: boolean;
  airTraffic: boolean;
  marineTraffic: boolean;
  citizenPins: boolean;
  waterNetworkLc: boolean;
  arroyosRivers: boolean;
  hazardAtlas: boolean;
  parksPublicSpace: boolean;
  landTenure: boolean;
  mobilityArterials: boolean;
  airportsPortsMarinas: boolean;
  coastalEcosystems: boolean;
  culturalHeritage: boolean;
  wasteManagement: boolean;
  topographyContours: boolean;
}

export interface CitizenPin {
  pin_id: string;
  lon: number;
  lat: number;
  municipality_code: string;
  pmdu_period: string;
  category: string;
  title: string;
  title_en?: string;
  comment: string;
  comment_en?: string;
  author_alias: string;
  author_alias_en?: string;
  status: "approved" | "pending_moderation" | "rejected" | string;
  created_at: string;
  moderated_at: string;
  moderator_note: string;
  seeded_example: boolean;
  pii_redacted: boolean;
}

export interface PmduConsultationPeriod {
  id: string;
  municipality_code: string;
  label_es: string;
  label_en: string;
  window: string;
  status: string;
  legal_note_es?: string;
}

export interface ParticipationCategoryMeta {
  id: string;
  label_es: string;
  label_en: string;
}

export interface ParticipationResponse {
  count: number;
  approved_count: number;
  pending_count: number;
  include_pending: boolean;
  persistence_backend: string;
  moderation_rbac_mode: string;
  is_official_consultation?: boolean;
  consultation_notice_es?: string;
  pmdu_periods: PmduConsultationPeriod[];
  categories: ParticipationCategoryMeta[];
  privacy_notice_es: string;
  privacy_notice_en: string;
  pins: CitizenPin[];
}

export interface GovernanceDocumentSpec {
  id: string;
  category: string;
  path: string;
  title_es: string;
  title_en: string;
  summary_es: string;
  summary_en: string;
  exists: boolean;
  size_bytes: number;
}

export interface ThirdPartyLicenseItem {
  provider: string;
  asset: string;
  status: string;
  action_required: string;
}

export interface GovernanceSummaryResponse {
  framework: string;
  legal_frameworks: string[];
  steering_committee: { entity: string; role: string }[];
  data_classification_tiers: { tier: string; license: string; scope: string }[];
  technical_controls: Record<string, boolean>;
  third_party_licenses?: ThirdPartyLicenseItem[];
  documents: GovernanceDocumentSpec[];
  validation_report_url?: string;
  integration_readiness?: ReadinessItem[];
}

export interface ParamCatalogEntry {
  key: string;
  value: number;
  unit: string;
  source: string;
  date: string;
  classification: "OFFICIAL" | "MODELED" | string;
  note: string;
}

export interface ParamsCatalogResponse {
  table: string;
  count: number;
  parameters: ParamCatalogEntry[];
}

export interface ClientConfigResponse {
  redacted?: boolean;
  google_maps_api_key?: string;
  cesium_ion_token?: string;
  maptiler_key?: string;
}
