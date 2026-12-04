import React, { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Award,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Columns2,
  Download,
  Droplets,
  ExternalLink,
  Eye,
  EyeOff,
  Layers,
  Loader2,
  MapPin,
  Navigation,
  Pin,
  Printer,
  RotateCcw,
  Route,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Trash2,
  Waves,
} from "lucide-react";
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type {
  AretianPhase,
  BestPracticesResponse,
  CameraPreset,
  GoalGapResponse,
  InspectResponse,
  OgcPhysicsJobStatus,
  OgcPhysicsProcessId,
  OverviewResponse,
  PhysicsRunEntry,
  PreDictamenRequest,
  PreDictamenResponse,
  PriorityActionCard,
  RecommendationsResponse,
  ScenarioOptimizeResponse,
  SimulationResponse,
  TrackedTarget,
} from "../types/twin";
import { TwinAPI } from "../api/client";
import {
  fmtCurrencyMdp,
  fmtNumber,
  formatTandeoSchedule,
  humanizeCityName,
  humanizeHazardSeverity,
  humanizePoer,
  humanizeZoning,
} from "../utils/formatters";

interface Props {
  collapsed: boolean;
  onToggleCollapse: () => void;
  phase: AretianPhase;
  onPhaseChange?: (p: AretianPhase) => void;
  language?: "es" | "en";
  scopeId: string;
  overview: OverviewResponse | null;
  inspection: InspectResponse | null;
  siteDrawerOpen?: boolean;
  onCloseSiteDrawer?: () => void;
  onClearInspection: () => void;
  trackedTarget?: TrackedTarget | null;
  onClearTrackedTarget?: () => void;
  goalTargets: {
    target_city15_score: number;
    target_infill_share_pct: number;
    target_ptar_reuse_pct: number;
    target_rooftop_solar_pct: number;
    target_suds_coverage_pct: number;
  };
  onGoalTargetChange: (k: keyof Props["goalTargets"], val: number) => void;
  goalGap: GoalGapResponse | null;
  onApplyOptimalLevers: (levers: Record<string, number>) => void;
  scenarioName: string;
  onSelectScenario: (name: string) => void;
  bestPractices?: BestPracticesResponse | null;
  activePlaybookId?: string | null;
  onSelectPlaybook?: (playbookId: string) => void;
  enforceDataLimits?: boolean;
  onToggleEnforceDataLimits?: () => void;
  pinnedScenario?: {
    label: string;
    scopeId: string;
    targetYear: number;
    simulation: SimulationResponse;
  } | null;
  onPinScenario?: () => void;
  onClearPinnedScenario?: () => void;
  paretoResult?: ScenarioOptimizeResponse | null;
  optimizing?: boolean;
  onRunOptimize?: (objective: "balanced_sdi" | "max_water" | "low_capex") => void;
  onSelectParetoOption?: (objective: "balanced_sdi" | "max_water" | "low_capex") => void;
  onSyncPlaybookLayers?: (layerKeys: string[]) => void;
  onExportScenarioBrief?: (format: "markdown" | "json") => void;
  scenarioImpactMap?: boolean;
  onToggleScenarioImpactMap?: () => void;
  onOpenCompareAb?: () => void;
  targetYear: number;
  onTargetYearChange: (yr: number) => void;
  customLevers: Record<string, number>;
  onLeverChange: (k: string, val: number) => void;
  onResetLevers?: () => void;
  simulation: SimulationResponse | null;
  previousScenarioSnapshot?: {
    label: string;
    sdi_score_100: number;
    aquifer_effective_balance_hm3_yr: number;
    sibcs_reserve_margin_pct: number;
  } | null;
  simLoading?: boolean;
  simProgressPct?: number;
  onCancelSimulation?: () => void;
  recommendations: RecommendationsResponse | null;
  onClearActiveScenario?: () => void;
  onFlyToAgebHighlight?: (agebCvegeo: string, cam: CameraPreset, card?: PriorityActionCard) => void;
  physicsRuns?: PhysicsRunEntry[];
  physicsJobStatus?: OgcPhysicsJobStatus | null;
  onRunPhysicsProcess?: (processId: OgcPhysicsProcessId) => void;
  onTogglePhysicsRunVisible?: (jobId: string) => void;
  onFocusPhysicsRun?: (run: PhysicsRunEntry) => void;
  onRemovePhysicsRun?: (jobId: string) => void;
  pickIsochroneOriginMode?: boolean;
  onStartPickIsochroneOrigin?: () => void;
  onClearPhysicsOverlay?: () => void;
  onFlyTo: (cam: CameraPreset) => void;
  onOpenValidationReport?: () => void;
}

const VALIDATION_BADGE_LABELS: Record<string, { es: string; en: string }> = {
  FAVORABLE_ANALITICO: { es: "Favorable (Analítico)", en: "Favorable (Analytical)" },
  CONDICIONADO: { es: "Condicionado", en: "Constrained" },
  CRITICO: { es: "Crítico", en: "Critical" },
};

const PHASE_TABS: { id: AretianPhase; labelEs: string; labelEn: string }[] = [
  { id: "diagnostics", labelEs: "Diagnóstico", labelEn: "Diagnostics" },
  { id: "goals", labelEs: "Metas", labelEn: "Goals" },
  { id: "scenarios", labelEs: "Escenarios", labelEn: "Scenarios" },
  { id: "recommendations", labelEs: "Acciones", labelEn: "Actions" },
];

const SCENARIO_PRESETS = [
  { id: "BAU_TENDENCIAL", labelEs: "BAU Tendencial (Base)", labelEn: "BAU Baseline", badgeEs: "Base", badgeEn: "Baseline", badgeCls: "text-[var(--hig-amber)]" },
  { id: "COMPACT_SUSTAINABLE_2050", labelEs: "Compacta 15-Min", labelEn: "Compact 15-Min", badgeEs: "Óptima", badgeEn: "Optimal", badgeCls: "text-[var(--hig-green)]" },
  { id: "HIGH_GROWTH_TOURISM_STRESS", labelEs: "Auge Turístico +65%", labelEn: "Tourism Boom +65%", badgeEs: "Estrés", badgeEn: "Stress", badgeCls: "text-[var(--hig-red)]" },
  { id: "CLIMATE_SHOCK_IPCC_SSP585", labelEs: "Choque IPCC SSP5-8.5", labelEn: "IPCC SSP5-8.5 Shock", badgeEs: "Clima", badgeEn: "Climate", badgeCls: "text-[var(--hig-cyan)]" },
];

const PRIMARY_LEVER_SPECS = [
  { k: "infill_share_pct", lEn: "Urban Infill Share (%)", lEs: "Infill Intraurbano (%)", min: 10, max: 90, step: 2, unit: "%" },
  { k: "ptar_reuse_target_pct", lEn: "Purple-Line Reuse (%)", lEs: "Reúso Línea Morada (%)", min: 10, max: 90, step: 2, unit: "%" },
  { k: "desalination_added_lps", lEn: "SWRO Desalination (lps)", lEs: "Desalación SWRO (lps)", min: 0, max: 600, step: 25, unit: "lps" },
  { k: "distributed_solar_share_pct", lEn: "Distributed Solar (%)", lEs: "Solar Distribuida (%)", min: 5, max: 75, step: 2, unit: "%" },
  { k: "suds_coverage_pct", lEn: "SUDS Coverage (%)", lEs: "Cobertura SUDS (%)", min: 10, max: 95, step: 5, unit: "%" },
];

const ADVANCED_LEVER_SPECS = [
  { k: "water_efficiency_target_pct", lEn: "Network Efficiency (%)", lEs: "Eficiencia Física Red (%)", min: 45, max: 88, step: 2, unit: "%" },
  { k: "target_infill_density_hab_ha", lEn: "Infill Density (hab/ha)", lEs: "Densidad Infill (hab/ha)", min: 25, max: 110, step: 2, unit: "hab/ha" },
  { k: "tourism_demand_multiplier", lEn: "Tourism Demand Factor (×)", lEs: "Demanda Turística (×)", min: 0.8, max: 1.75, step: 0.05, unit: "×" },
  { k: "climate_recharge_shock_pct", lEn: "Climate Recharge Shock (%)", lEs: "Choque Recarga Climática (%)", min: -25, max: 5, step: 2, unit: "%" },
  { k: "annual_capex_boost_pct", lEn: "CAPEX & PPP Boost (%)", lEs: "Impulso CAPEX & APP (%)", min: 0, max: 75, step: 5, unit: "%" },
];

const YEARS = [2025, 2027, 2031, 2035, 2040, 2050];

const CHART_TOOLTIP_STYLE = {
  background: "var(--hig-tooltip-bg)",
  border: "1px solid var(--hig-border)",
  borderRadius: 12,
  fontSize: 11,
  color: "var(--hig-ink)",
  boxShadow: "0 10px 28px rgba(0,0,0,0.12)",
};

export const PhaseTelemetryPanel: React.FC<Props> = ({
  collapsed,
  onToggleCollapse,
  phase,
  onPhaseChange,
  language = "en",
  scopeId,
  overview,
  inspection,
  siteDrawerOpen = true,
  onCloseSiteDrawer,
  onClearInspection,
  trackedTarget = null,
  onClearTrackedTarget,
  goalTargets,
  onGoalTargetChange,
  goalGap,
  onApplyOptimalLevers,
  scenarioName,
  onSelectScenario,
  bestPractices = null,
  activePlaybookId = null,
  onSelectPlaybook,
  enforceDataLimits = true,
  onToggleEnforceDataLimits,
  pinnedScenario = null,
  onPinScenario,
  onClearPinnedScenario,
  paretoResult = null,
  optimizing = false,
  onRunOptimize,
  onSelectParetoOption,
  onSyncPlaybookLayers,
  onExportScenarioBrief,
  scenarioImpactMap = true,
  onToggleScenarioImpactMap,
  onOpenCompareAb,
  targetYear,
  onTargetYearChange,
  customLevers,
  onLeverChange,
  onResetLevers,
  simulation,
  previousScenarioSnapshot = null,
  simLoading = false,
  simProgressPct = 0,
  onCancelSimulation,
  recommendations,
  onClearActiveScenario,
  onFlyToAgebHighlight,
  physicsRuns = [],
  physicsJobStatus,
  onRunPhysicsProcess,
  onTogglePhysicsRunVisible,
  onFocusPhysicsRun,
  onRemovePhysicsRun,
  pickIsochroneOriginMode = false,
  onStartPickIsochroneOrigin,
  onClearPhysicsOverlay,
  onFlyTo,
  onOpenValidationReport,
}) => {
  const isEn = language === "en";
  const scrollBodyRef = useRef<HTMLDivElement | null>(null);
  const scenarioKpiRef = useRef<HTMLDivElement | null>(null);
  const [showAdvancedLevers, setShowAdvancedLevers] = useState<boolean>(false);
  const [confirmLoadLeversOpen, setConfirmLoadLeversOpen] = useState<boolean>(false);
  const [confirmExportOpen, setConfirmExportOpen] = useState<boolean>(false);

  // Nivel A #3: Point-level Pre-Dictamen form state
  const [pdProjectName, setPdProjectName] = useState<string>("Proyecto Urbano Municipal");
  const [pdUse, setPdUse] = useState<PreDictamenRequest["uso_propuesto"]>("habitacional");
  const [pdLotM2, setPdLotM2] = useState<number>(500);
  const [pdDesplanteM2, setPdDesplanteM2] = useState<number>(250);
  const [pdConstM2, setPdConstM2] = useState<number>(500);
  const [pdLevels, setPdLevels] = useState<number>(2);
  const [pdDwellings, setPdDwellings] = useState<number>(4);
  const [pdLoading, setPdLoading] = useState<boolean>(false);
  const [pdError, setPdError] = useState<string | null>(null);
  const [pdResult, setPdResult] = useState<PreDictamenResponse | null>(null);

  useEffect(() => {
    setPdResult(null);
    setPdError(null);
  }, [inspection?.coordinates?.lon, inspection?.coordinates?.lat]);

  useEffect(() => {
    if (inspection && phase === "diagnostics") {
      scrollBodyRef.current?.scrollTo({ top: 0, behavior: "smooth" });
    }
  }, [inspection, phase]);

  if (collapsed) {
    return null;
  }

  const mun = overview?.municipalities[scopeId];
  const st = overview?.state;
  const officialPop2020 = mun
    ? (mun.population_inegi_2020_official ?? Math.round(mun.population_2020))
    : (st?.population_inegi_2020_official ?? 798447);
  const aquifersOfficialCount = st?.aquifers_bcs_official_count ?? 39;
  const aquifersNoAvailCount = st?.aquifers_bcs_no_availability_count ?? 22;
  const aquifersStrictDeficit = st?.aquifers_strict_deficit_count ?? 21;
  const activeStats = mun
    ? {
        title: `${mun.name} (${mun.municipality_code})`,
        popOfficial2020: officialPop2020,
        pop: mun.population_2025,
        buildings: mun.buildings_3d_count,
        infill: mun.infill_homes_potential,
        solarMw: mun.solar_mw,
        surgeBldgs: mun.surge_exposed_buildings,
        csi: mun.city_science_index,
        c15: mun.city15_score,
        frac: mun.fractality_score,
        harm: mun.harmony_score,
        ent: mun.landuse_entropy_score,
        carry: mun.carrying_resilience_score,
        socio: mun.socioecon_score,
      }
    : {
        title: st?.name || "Baja California Sur",
        popOfficial2020: officialPop2020,
        pop: st?.population_2025 ?? 955463,
        buildings: st?.buildings_3d_count ?? 396823,
        infill: st?.infill_homes_potential ?? 776913,
        solarMw: st?.rooftop_solar_mw ?? 3896.1,
        surgeBldgs: st?.surge_exposed_buildings ?? 24209,
        csi: st?.city_science_index ?? 66.6,
        c15: st?.city15_score ?? 81.0,
        frac: st?.fractality_score ?? 69.4,
        harm: st?.harmony_score ?? 79.6,
        ent: st?.landuse_entropy_score ?? 26.8,
        carry: st?.carrying_resilience_score ?? 71.0,
        socio: st?.socioecon_score ?? 72.0,
      };

  const radarData = isEn
    ? [
        { pillar: "15-Min", score: activeStats.c15 },
        { pillar: "Fractality", score: activeStats.frac },
        { pillar: "Harmony", score: activeStats.harm },
        { pillar: "Land-Use Mix", score: activeStats.ent },
        { pillar: "Carrying Cap.", score: activeStats.carry },
        { pillar: "Vitality", score: activeStats.socio },
      ]
    : [
        { pillar: "15-Min", score: activeStats.c15 },
        { pillar: "Fractalidad", score: activeStats.frac },
        { pillar: "Armonía", score: activeStats.harm },
        { pillar: "Mix Usos", score: activeStats.ent },
        { pillar: "Cap. Carga", score: activeStats.carry },
        { pillar: "Vitalidad", score: activeStats.socio },
      ];

  const handleExportReport = () => {
    const payload = {
      exported_at: new Date().toISOString(),
      scope: activeStats.title,
      city_science_diagnostics: activeStats,
      simulation_2050: simulation,
      recommendations,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `BCS2050_DigitalTwin_${scopeId}_${scenarioName}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <aside
      aria-label={
        isEn
          ? "Technical telemetry, 2050 simulator and physics models inspector"
          : "Panel técnico de telemetría, simulador 2050 y modelos físicos"
      }
      className="hig-glass-sidebar pointer-events-auto absolute z-30 sm:z-20 flex flex-col overflow-hidden max-sm:inset-x-0 max-sm:bottom-0 max-sm:top-auto max-sm:w-full max-sm:max-h-[76vh] max-sm:rounded-b-none max-sm:rounded-t-[28px] sm:right-4 sm:top-[72px] sm:w-[388px] sm:max-h-[calc(100%-176px)] sm:rounded-[24px]"
    >
      {/* Mobile iOS Sheet Grabber */}
      <div
        aria-hidden="true"
        className="sm:hidden mx-auto mt-2.5 mb-1 h-1 w-9 shrink-0 rounded-full bg-[var(--hig-ink-3)]"
      />

      {/* Inspector Header + Inline 4-Phase HIG Segmented Control */}
      <div className="border-b border-[var(--hig-divider)] px-4 py-3 space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <div className="min-w-0">
            <p className="text-[10.5px] font-medium tracking-wide text-[var(--hig-ink-2)]">
              {phase === "diagnostics" && (isEn ? "Phase 01 · City Science" : "Fase 01 · City Science")}
              {phase === "goals" && (isEn ? "Phase 02 · 2050 Targets" : "Fase 02 · Metas 2050")}
              {phase === "scenarios" && (isEn ? "Phase 03 · Counterfactual Lab" : "Fase 03 · Simulador")}
              {phase === "recommendations" && (isEn ? "Phase 04 · Strategic Lenses" : "Fase 04 · Acciones")}
            </p>
            <h2 className="truncate text-[16px] font-semibold tracking-tight text-[var(--hig-ink)]">
              {activeStats.title}
            </h2>
          </div>
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label={isEn ? "Collapse telemetry inspector" : "Colapsar panel derecho"}
            className="hidden sm:flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[var(--hig-pill-bg)] text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)] transition-colors cursor-pointer"
          >
            <ChevronRight className="h-4 w-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label={isEn ? "Done" : "Listo"}
            className="sm:hidden min-h-[44px] rounded-full bg-[var(--hig-pill-bg)] px-4 py-1 text-[12px] font-semibold text-[var(--hig-accent)] cursor-pointer"
          >
            {isEn ? "Done" : "Listo"}
          </button>
        </div>

        {/* 4-Tab HIG Segmented Control */}
        <div
          role="group"
          aria-label={isEn ? "City Science Phases" : "Fases City Science"}
          className="ios-segmented grid grid-cols-4 gap-0.5"
        >
          {PHASE_TABS.map((tab) => {
            const active = phase === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                aria-pressed={active}
                onClick={() => onPhaseChange?.(tab.id)}
                className={`rounded-full py-1 text-[11px] font-medium transition-all cursor-pointer truncate ${
                  active
                    ? "ios-segment-active font-semibold"
                    : "text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)]"
                }`}
              >
                {isEn ? tab.labelEn : tab.labelEs}
              </button>
            );
          })}
        </div>
      </div>

      <div ref={scrollBodyRef} className="twin-scroll hig-scroll-fade overflow-y-auto p-3.5 space-y-3.5">
        {/* Persistent Active Scenario Chip across tabs & map clicks (U-03) */}
        {(activePlaybookId || Object.keys(customLevers).length > 0 || scenarioName !== "BAU_TENDENCIAL") && (
          <div className="flex items-center justify-between gap-2 rounded-2xl bg-[#30D158]/12 px-3 py-2 ring-1 ring-[#30D158]/30 text-[10.5px]">
            <div className="min-w-0">
              <span className="font-semibold text-[var(--hig-green)]">
                {isEn ? "Active Scenario:" : "Escenario Activo:"}
              </span>{" "}
              <span className="font-medium text-[var(--hig-ink)] truncate">
                {simulation?.scenario_meta?.title || scenarioName} · {targetYear}
              </span>
            </div>
            {onClearActiveScenario && (
              <button
                type="button"
                onClick={onClearActiveScenario}
                className="rounded-full bg-[var(--hig-pill-bg)] hover:bg-[#FF453A]/15 px-2.5 py-0.5 text-[10px] font-semibold text-[var(--hig-ink-2)] hover:text-[var(--hig-red)] shrink-0 cursor-pointer"
              >
                {isEn ? "Remove" : "Quitar"}
              </button>
            )}
          </div>
        )}

        {/* Live Aircraft / Marine Vessel Dossier (non-destructive across phases) */}
        {trackedTarget && (
          <div className="hig-content-group rounded-2xl p-3.5 ring-1 ring-[#F59E0B]/40 space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-semibold text-[#D97706]">
                {trackedTarget.mode === "air"
                  ? isEn ? "Live Aircraft Telemetry (ADS-B)" : "Vuelo en Vivo (ADS-B)"
                  : isEn ? "Live Vessel Telemetry (AIS)" : "Buque en Vivo (AIS)"}
              </span>
              {onClearTrackedTarget && (
                <button
                  type="button"
                  onClick={onClearTrackedTarget}
                  className="rounded-full bg-[var(--hig-pill-bg)] px-2.5 py-0.5 text-[10.5px] font-medium text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)] cursor-pointer"
                >
                  {isEn ? "Close" : "Cerrar"}
                </button>
              )}
            </div>
            <p className="font-mono-num text-[12px] font-semibold text-[var(--hig-ink)]">{trackedTarget.label}</p>
            <p className="text-[11px] text-[var(--hig-ink-2)]">{trackedTarget.detail}</p>
            <p className="font-mono-num text-[10px] text-[var(--hig-ink-3)]">
              {trackedTarget.lon.toFixed(4)}, {trackedTarget.lat.toFixed(4)}
              {trackedTarget.elevM != null ? ` · ${fmtNumber(trackedTarget.elevM, language)} m` : ""}
            </p>
          </div>
        )}

        {/* Dedicated Site Inspector Drawer (X-03: auto-collapses when switching tabs; X-13 Focus button) */}
        {inspection && siteDrawerOpen && (
              <div className="hig-content-group rounded-2xl p-3.5 ring-1 ring-[var(--hig-accent)]/40 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-1.5 font-mono-num text-[11px] font-semibold text-[var(--hig-cyan)]">
                    <MapPin className="h-3.5 w-3.5 shrink-0" />
                    <span>
                      {inspection.coordinates.lon.toFixed(4)}, {inspection.coordinates.lat.toFixed(4)}
                    </span>
                  </span>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {(inspection.terrain_elevation_m != null || inspection.building?.ground_elev_m != null) && (
                      <span className="font-mono-num rounded-full bg-[#30D158]/15 px-2 py-0.5 text-[10px] font-semibold text-[var(--hig-green)]">
                        {fmtNumber(
                          Math.round(Number(inspection.terrain_elevation_m ?? inspection.building?.ground_elev_m)),
                          language,
                        )}{" "}
                        {isEn ? "m ASL" : "msnm"}
                      </span>
                    )}
                    <button
                      type="button"
                      onClick={() =>
                        onFlyTo({
                          lon: inspection.coordinates.lon,
                          lat: inspection.coordinates.lat,
                          zoom: 14.5,
                          pitch: 56,
                          bearing: -15,
                        })
                      }
                      className="inline-flex items-center gap-1 rounded-full bg-[var(--hig-accent)]/15 px-2.5 py-0.5 text-[10.5px] font-semibold text-[var(--hig-accent)] hover:bg-[var(--hig-accent)]/25 cursor-pointer"
                    >
                      <Navigation className="h-2.5 w-2.5" aria-hidden="true" />
                      <span>{isEn ? "View on map" : "Ver en mapa"}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        if (onCloseSiteDrawer) onCloseSiteDrawer();
                        else onClearInspection();
                      }}
                      className="rounded-full bg-[var(--hig-pill-bg)] px-2.5 py-0.5 text-[10.5px] font-medium text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)] cursor-pointer"
                    >
                      {isEn ? "Close" : "Cerrar"}
                    </button>
                  </div>
                </div>

                {inspection.building && (
                  <div className="rounded-xl bg-[var(--hig-pill-bg)] p-2.5 text-[11px] space-y-0.5">
                    <p className="font-semibold text-[var(--hig-amber)]">
                      {isEn ? "3D Building" : "Edificio 3D"} · {humanizeCityName(String(inspection.building.city_name || ""))}
                    </p>
                    <p className="font-mono-num text-[var(--hig-ink)]">
                      {isEn ? "Height" : "Altura"}: {String(inspection.building.height_m)} m ({String(inspection.building.floors)}{" "}
                      {isEn ? "floors" : "niveles"}) · GFA: {fmtNumber(Number(inspection.building.gfa_m2 || 0), language)} m²
                    </p>
                    <p className="font-mono-num text-[var(--hig-ink-2)]">
                      {isEn ? "Rooftop Solar PV" : "Solar PV Techo"}: {String(inspection.building.solar_kwp)} kWp ·{" "}
                      {isEn ? "Elev" : "Cota"}: {String(inspection.building.ground_elev_m)} {isEn ? "m ASL" : "msnm"}
                    </p>
                  </div>
                )}

                {inspection.ageb && (
                  <div className="rounded-xl bg-[var(--hig-pill-bg)] p-2.5 text-[11px] space-y-1">
                    <p className="font-semibold text-[var(--hig-ink)]">
                      AGEB {String(inspection.ageb.cvegeo_ageb)} · {String(inspection.ageb.municipality_name)}
                    </p>
                    <div className="grid grid-cols-3 gap-1 font-mono-num text-[10.5px]">
                      <span className="text-[var(--hig-green)]">CSI: {String(inspection.ageb.city_science_index)}</span>
                      <span className="text-[var(--hig-accent)]">15m: {String(inspection.ageb.city15_score)}</span>
                      <span className="text-[var(--hig-cyan)]">Frac: {String(inspection.ageb.fractality_score)}</span>
                    </div>
                    <p className="text-[10.5px] text-[var(--hig-ink-2)]">
                      {isEn ? "2025 Pop" : "Pob 2025"}: {fmtNumber(Number(inspection.ageb.pobtot_2025_eic_calibrated || 0), language)}{" "}
                      {isEn ? "res" : "hab"} [{isEn ? "MODELED" : "MODELADO"}] · Infill: +{fmtNumber(Number(inspection.ageb.infill_homes_potential || 0), language)}{" "}
                      {isEn ? "homes" : "viv"} [{isEn ? "MODELED" : "MODELADO"}] · Solar: {fmtNumber(Number(inspection.ageb.solar_mw || 0), language, 1)} MW
                    </p>
                    {Boolean(inspection.ageb.infill_note || inspection.ageb.infill_formula) && (
                      <details className="rounded-lg bg-black/[0.04] dark:bg-white/[0.04] px-2 py-1 text-[10px]">
                        <summary className="cursor-pointer font-medium text-[var(--hig-accent)] select-none">
                          {isEn ? "How it is calculated" : "Cómo se calcula"}
                        </summary>
                        <p className="mt-1 text-[var(--hig-ink-2)] leading-snug">
                          {inspection.ageb.infill_note ? `${String(inspection.ageb.infill_note)} · ` : ""}
                          {String(inspection.ageb.infill_formula || "")}
                          {inspection.ageb.infill_source ? ` · ${String(inspection.ageb.infill_source)}` : ""}
                        </p>
                      </details>
                    )}
                  </div>
                )}

                {inspection.h3 && (inspection.h3.cell_res8.buildings_count > 0 || inspection.ageb) && (
                  <div className="rounded-xl bg-[#5856D6]/10 border border-[#5856D6]/25 p-2.5 text-[11px] space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-[#5856D6]">
                        {isEn ? "Uber H3 Spatial Cell" : "Celda Espacial Uber H3"}
                      </span>
                      <span className="font-mono-num rounded-full bg-[#5856D6]/15 px-2 py-0.5 text-[10px] font-semibold text-[#5856D6]">
                        R8 · {inspection.h3.h3_res8}
                      </span>
                    </div>
                    <p className="font-mono-num text-[10px] text-[var(--hig-ink-2)]">
                      R7: {inspection.h3.h3_res7} · R6: {inspection.h3.h3_res6}
                    </p>
                    <p className="font-mono-num text-[10.5px] text-[var(--hig-ink)]">
                      {isEn ? "Buildings" : "Edificios"}: {fmtNumber(inspection.h3.cell_res8.buildings_count, language)} ·{" "}
                      {isEn ? "Density" : "Densidad"}: {inspection.h3.cell_res8.built_density_pct}% · Solar:{" "}
                      {inspection.h3.cell_res8.solar_mw} MW
                    </p>
                    <p className="font-mono-num text-[10px] text-[var(--hig-ink-2)]">
                      CSI: {inspection.h3.cell_res8.city_science_index}
                      {inspection.h3.ring1_avg_csi != null
                        ? isEn
                          ? ` · k=1 Neighbors Avg CSI: ${inspection.h3.ring1_avg_csi} (${fmtNumber(
                              inspection.h3.ring1_buildings_count,
                              language,
                            )} bldgs)`
                          : ` · Vecinos k=1 Prom. CSI: ${inspection.h3.ring1_avg_csi} (${fmtNumber(
                              inspection.h3.ring1_buildings_count,
                              language,
                            )} edif.)`
                        : ""}
                    </p>
                  </div>
                )}

                {inspection.zoning && (() => {
                  const z = humanizeZoning(inspection.zoning.category, inspection.zoning.land_use_code, isEn);
                  const zm = inspection.zoning_matrix;
                  return (
                    <div className="rounded-xl bg-[var(--hig-pill-bg)] p-2.5 text-[11px] text-[var(--hig-ink-2)] space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-[var(--hig-amber)]">
                          {isEn ? "Secondary Zoning:" : "Zonificación Secundaria:"} {z.categoryLabel} ({z.codeLabel})
                        </span>
                        {zm?.instrument?.legal_status && (
                          <span className="rounded-full bg-[#30D158]/15 px-2 py-0.5 font-mono-num text-[9px] font-semibold text-[var(--hig-green)] shrink-0">
                            {zm.instrument.legal_status}
                          </span>
                        )}
                      </div>
                      <p className="font-mono-num text-[10.5px]">
                        COS {String(zm?.cos_max ?? inspection.zoning.cos_max ?? (isEn ? "N/A" : "N/D"))} · CUS{" "}
                        {String(zm?.cus_max ?? inspection.zoning.cus_max ?? (isEn ? "N/A" : "N/D"))}
                        {zm?.max_levels ? ` · ${zm.max_levels} ${isEn ? "levels" : "niveles"}` : ""}
                        {zm?.min_lot_m2 ? ` · ${isEn ? "Min lot" : "Lote mín."} ${zm.min_lot_m2} m²` : ""}
                      </p>
                      {zm?.instrument && (
                        <p className="text-[10px] text-[var(--hig-ink-3)] leading-snug">
                          {zm.instrument.instrument_name} ({zm.instrument.boge_date})
                          {zm.instrument.pending_note ? ` · ${zm.instrument.pending_note}` : ""}
                        </p>
                      )}
                      <p className="text-[9.5px] italic text-[var(--hig-ink-3)]">
                        {isEn
                          ? "Reference PMDU zoning polygon (does not substitute municipal cadastral key)."
                          : "Polígono PMDU de referencia (no sustituye clave catastral ni alineamiento oficial)."}
                      </p>
                    </div>
                  );
                })()}

                {/* Nivel A #3: Interactive Predio-Level Pre-Dictamen Module */}
                <details className="rounded-xl bg-[var(--hig-pill-bg)] border border-[var(--hig-border)] p-2.5 text-[11px]">
                  <summary className="cursor-pointer font-semibold text-[var(--hig-accent)] select-none flex items-center justify-between gap-2">
                    <span>
                      {isEn
                        ? "Site Pre-Dictamen Evaluation (6 Statutory Gates)"
                        : "Pre-Dictamen Técnico por Predio (6 Filtros)"}
                    </span>
                    <span className="font-mono-num text-[9.5px] text-[var(--hig-ink-3)]">PMDU · CONAGUA · SIBCS</span>
                  </summary>
                  <div className="mt-2.5 space-y-2 border-t border-[var(--hig-divider)] pt-2">
                    <div className="grid grid-cols-2 gap-1.5 text-[10px]">
                      <label className="col-span-2 space-y-0.5">
                        <span className="text-[var(--hig-ink-2)]">{isEn ? "Project Title" : "Nombre del Proyecto"}</span>
                        <input
                          type="text"
                          value={pdProjectName}
                          onChange={(e) => setPdProjectName(e.target.value)}
                          className="ios-input w-full rounded-lg px-2 py-1 text-[10.5px]"
                        />
                      </label>
                      <label className="space-y-0.5">
                        <span className="text-[var(--hig-ink-2)]">{isEn ? "Proposed Use" : "Uso Propuesto"}</span>
                        <select
                          value={pdUse}
                          onChange={(e) => setPdUse(e.target.value as PreDictamenRequest["uso_propuesto"])}
                          className="ios-input w-full rounded-lg px-2 py-1 text-[10.5px]"
                        >
                          <option value="habitacional">{isEn ? "Residential" : "Habitacional"}</option>
                          <option value="mixto">{isEn ? "Mixed Use" : "Mixto"}</option>
                          <option value="comercial">{isEn ? "Commercial" : "Comercial"}</option>
                          <option value="turistico">{isEn ? "Tourism" : "Turístico"}</option>
                          <option value="equipamiento">{isEn ? "Public Facility" : "Equipamiento"}</option>
                          <option value="industrial">{isEn ? "Industrial" : "Industrial"}</option>
                        </select>
                      </label>
                      <label className="space-y-0.5">
                        <span className="text-[var(--hig-ink-2)]">{isEn ? "Lot Area (m²)" : "Superficie Predio (m²)"}</span>
                        <input
                          type="number"
                          min={20}
                          value={pdLotM2}
                          onChange={(e) => setPdLotM2(Math.max(20, Number(e.target.value) || 20))}
                          className="ios-input w-full rounded-lg px-2 py-1 text-[10.5px] font-mono-num"
                        />
                      </label>
                      <label className="space-y-0.5">
                        <span className="text-[var(--hig-ink-2)]">{isEn ? "Footprint (m²)" : "Desplante (m²)"}</span>
                        <input
                          type="number"
                          min={10}
                          value={pdDesplanteM2}
                          onChange={(e) => setPdDesplanteM2(Math.max(10, Number(e.target.value) || 10))}
                          className="ios-input w-full rounded-lg px-2 py-1 text-[10.5px] font-mono-num"
                        />
                      </label>
                      <label className="space-y-0.5">
                        <span className="text-[var(--hig-ink-2)]">{isEn ? "Built GFA (m²)" : "Construcción (m²)"}</span>
                        <input
                          type="number"
                          min={10}
                          value={pdConstM2}
                          onChange={(e) => setPdConstM2(Math.max(10, Number(e.target.value) || 10))}
                          className="ios-input w-full rounded-lg px-2 py-1 text-[10.5px] font-mono-num"
                        />
                      </label>
                      <label className="space-y-0.5">
                        <span className="text-[var(--hig-ink-2)]">{isEn ? "Levels" : "Niveles"}</span>
                        <input
                          type="number"
                          min={1}
                          max={30}
                          value={pdLevels}
                          onChange={(e) => setPdLevels(Math.max(1, Number(e.target.value) || 1))}
                          className="ios-input w-full rounded-lg px-2 py-1 text-[10.5px] font-mono-num"
                        />
                      </label>
                      <label className="space-y-0.5">
                        <span className="text-[var(--hig-ink-2)]">{isEn ? "Dwellings" : "Viviendas"}</span>
                        <input
                          type="number"
                          min={0}
                          value={pdDwellings}
                          onChange={(e) => setPdDwellings(Math.max(0, Number(e.target.value) || 0))}
                          className="ios-input w-full rounded-lg px-2 py-1 text-[10.5px] font-mono-num"
                        />
                      </label>
                    </div>

                    <div className="flex flex-wrap gap-1.5">
                      <button
                        type="button"
                        disabled={pdLoading}
                        onClick={async () => {
                          setPdLoading(true);
                          setPdError(null);
                          try {
                            const res = await TwinAPI.runPreDictamen({
                              lon: inspection.coordinates.lon,
                              lat: inspection.coordinates.lat,
                              proyecto_nombre: pdProjectName.trim() || "Proyecto Urbano Municipal",
                              uso_propuesto: pdUse,
                              superficie_predio_m2: pdLotM2,
                              superficie_desplante_m2: pdDesplanteM2,
                              superficie_construccion_m2: pdConstM2,
                              niveles_propuestos: pdLevels,
                              viviendas_propuestas: pdDwellings,
                              language,
                            });
                            setPdResult(res);
                          } catch (err) {
                            setPdError(err instanceof Error ? err.message : String(err));
                          } finally {
                            setPdLoading(false);
                          }
                        }}
                        className="flex-1 rounded-full bg-[var(--hig-accent)] px-3 py-1.5 text-[10.5px] font-semibold text-white hover:bg-[var(--hig-accent-hover)] disabled:opacity-50 cursor-pointer"
                      >
                        {pdLoading
                          ? isEn
                            ? "Evaluating..."
                            : "Evaluando..."
                          : isEn
                            ? "Evaluate Pre-Dictamen"
                            : "Evaluar Pre-Dictamen"}
                      </button>
                      {pdResult && (
                        <button
                          type="button"
                          onClick={() => {
                            TwinAPI.openPreDictamenHtml({
                              lon: inspection.coordinates.lon,
                              lat: inspection.coordinates.lat,
                              proyecto_nombre: pdProjectName.trim() || "Proyecto Urbano Municipal",
                              uso_propuesto: pdUse,
                              superficie_predio_m2: pdLotM2,
                              superficie_desplante_m2: pdDesplanteM2,
                              superficie_construccion_m2: pdConstM2,
                              niveles_propuestos: pdLevels,
                              viviendas_propuestas: pdDwellings,
                              language,
                            }).catch((err) => setPdError(err instanceof Error ? err.message : String(err)));
                          }}
                          className="inline-flex items-center gap-1 rounded-full bg-[var(--hig-pill-hover)] px-3 py-1.5 text-[10.5px] font-semibold text-[var(--hig-ink)] cursor-pointer"
                        >
                          <Printer className="h-3 w-3" aria-hidden="true" />
                          <span>{isEn ? "Print / PDF" : "Imprimir / PDF"}</span>
                        </button>
                      )}
                    </div>

                    {pdError && (
                      <p className="text-[10px] text-[var(--hig-red)] font-medium">{pdError}</p>
                    )}

                    {pdResult && (
                      <div className="space-y-1.5 pt-1 border-t border-[var(--hig-divider)]">
                        <div className="flex items-center justify-between gap-2">
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                              pdResult.verdict === "PRE_FACTIBLE"
                                ? "bg-[#30D158]/20 text-[var(--hig-green)]"
                                : pdResult.verdict === "NO_FACTIBLE"
                                  ? "bg-[#FF453A]/20 text-[var(--hig-red)]"
                                  : "bg-[#FF9F0A]/20 text-[var(--hig-amber)]"
                            }`}
                          >
                            {pdResult.verdict}
                          </span>
                          <span className="font-mono-num text-[9.5px] text-[var(--hig-ink-3)]">
                            {pdResult.audit.folio_hash}
                          </span>
                        </div>
                        <div className="space-y-1">
                          {pdResult.gates.map((g) => (
                            <div
                              key={g.id}
                              className="rounded-lg bg-black/[0.035] dark:bg-white/[0.04] px-2 py-1 text-[10px]"
                            >
                              <div className="flex items-center justify-between gap-1 font-semibold">
                                <span className="text-[var(--hig-ink)]">{g.label}</span>
                                <span
                                  className={
                                    g.status === "CUMPLE"
                                      ? "text-[var(--hig-green)]"
                                      : g.status === "NO_CUMPLE"
                                        ? "text-[var(--hig-red)]"
                                        : "text-[var(--hig-amber)]"
                                  }
                                >
                                  {g.status}
                                </span>
                              </div>
                              <p className="text-[var(--hig-ink-2)] leading-snug mt-0.5">{g.detail}</p>
                            </div>
                          ))}
                        </div>
                        <p className="text-[9px] text-[var(--hig-ink-3)] leading-snug">
                          {pdResult.audit.disclaimer}
                        </p>
                      </div>
                    )}
                  </div>
                </details>

                <div className="rounded-xl bg-[var(--hig-pill-bg)] p-2.5 text-[11px] space-y-1">
                  {inspection.aquifer && (
                    <p className="text-[var(--hig-cyan)]">
                      <strong>{isEn ? "Aquifer" : "Acuífero"} {String(inspection.aquifer.aquifer_code)}:</strong>{" "}
                      {String(inspection.aquifer.aquifer_name)} · DMA{" "}
                      <span className="font-mono-num font-semibold">{String(inspection.aquifer.dma_2023_hm3)} hm³/yr</span>
                    </p>
                  )}
                  {inspection.tandeo_lapaz && (
                    <p className="text-[var(--hig-red)] font-medium">
                      {isEn ? "OOMSAPAS Rationing:" : "Tandeo OOMSAPAS:"}{" "}
                      {String(inspection.tandeo_lapaz.nombre)} ({formatTandeoSchedule(inspection.tandeo_lapaz.dias, isEn)})
                    </p>
                  )}
                  {inspection.poer_uga && (
                    <p className="text-[var(--hig-green)]">
                      <strong>POERBCS:</strong> {humanizePoer(inspection.poer_uga.environmental_policy, inspection.poer_uga.macro_zone_class, isEn)}
                    </p>
                  )}
                  {inspection.protected_area && (
                    <p className="text-[var(--hig-green)] font-medium">
                      {isEn ? "CONANP Protected Area" : "ANP CONANP"}: {String(inspection.protected_area.area_name)}
                    </p>
                  )}
                  {inspection.ejido_or_reserve && (
                    <p className="text-[var(--hig-amber)] font-medium">
                      {isEn ? "Land Tenure:" : "Tenencia Suelo:"}{" "}
                      {String(inspection.ejido_or_reserve.name || "Ejido / Reserve")} (
                      {String(inspection.ejido_or_reserve.legal_regime || inspection.ejido_or_reserve.tenure_type || "RAN")})
                    </p>
                  )}
                  {inspection.hazard_zone && (
                    <p className="text-[var(--hig-red)] font-medium">
                      {isEn ? "Hazard Atlas:" : "Atlas Riesgo:"}{" "}
                      {String(inspection.hazard_zone.name || inspection.hazard_zone.hazard_type)}
                      {inspection.hazard_zone.severity
                        ? ` · ${humanizeHazardSeverity(inspection.hazard_zone.severity, isEn)}`
                        : ""}
                    </p>
                  )}
                  {inspection.nearest_services?.health?.[0] && (
                    <p className="text-[var(--hig-ink-2)]">
                      <strong>{isEn ? "Nearest Health:" : "Salud cercana:"}</strong> {inspection.nearest_services.health[0].name} (
                      {fmtNumber(inspection.nearest_services.health[0].walk_m, language)} m ·{" "}
                      {inspection.nearest_services.health[0].walk_min} min)
                    </p>
                  )}
                  {inspection.nearest_services?.education?.[0] && (
                    <p className="text-[var(--hig-ink-2)]">
                      <strong>{isEn ? "Nearest School:" : "Escuela cercana:"}</strong> {inspection.nearest_services.education[0].name} (
                      {fmtNumber(inspection.nearest_services.education[0].walk_m, language)} m)
                    </p>
                  )}
                </div>
              </div>
            )}

        {/* PHASE 1: DIAGNOSTICS */}
        {phase === "diagnostics" && (
          <>
            {!inspection && (
              <div className="rounded-2xl border border-dashed border-[var(--hig-border)] px-3.5 py-2.5 text-center text-[10.5px] text-[var(--hig-ink-3)] leading-snug">
                {isEn
                  ? "Click any 3D building, AGEB, flight, or vessel on the map to inspect its territorial dossier."
                  : "Haz clic en cualquier edificio 3D, AGEB, vuelo o buque del mapa para inspeccionar su expediente."}
              </div>
            )}

            <div className="grid grid-cols-2 gap-2.5">
              <div className="hig-content-group rounded-2xl p-3">
                <div className="flex items-center justify-between gap-1">
                  <p className="text-[10.5px] font-medium text-[var(--hig-ink-2)]">
                    {isEn ? "City Science Index" : "Índice City Science"}
                  </p>
                  <span className="rounded-full bg-[#FF9F0A]/15 px-1.5 py-0.5 text-[8.5px] font-semibold text-[var(--hig-amber)]">
                    {isEn ? "MODELED" : "MODELADO"}
                  </span>
                </div>
                <p className="font-mono-num mt-1 text-[22px] font-semibold tracking-tight text-[var(--hig-green)]">
                  {activeStats.csi}
                  <span className="text-[11px] font-normal text-[var(--hig-ink-3)]"> / 100</span>
                </p>
                <p className="mt-0.5 text-[9px] text-[var(--hig-ink-3)] leading-tight">
                  {isEn ? "2025 baseline morphology · Scenarios use SDI-100" : "Morfología base 2025 · Escenarios usan SDI-100"}
                </p>
              </div>
              <div className="hig-content-group rounded-2xl p-3">
                <div className="flex items-center justify-between gap-1">
                  <p className="text-[10.5px] font-medium text-[var(--hig-ink-2)]">
                    {isEn ? "15-Minute City" : "Ciudad 15-Minutos"}
                  </p>
                  <span className="rounded-full bg-[#FF9F0A]/15 px-1.5 py-0.5 text-[8.5px] font-semibold text-[var(--hig-amber)]">
                    {isEn ? "MODELED" : "MODELADO"}
                  </span>
                </div>
                <p className="font-mono-num mt-1 text-[22px] font-semibold tracking-tight text-[var(--hig-accent)]">
                  {activeStats.c15}
                  <span className="text-[11px] font-normal text-[var(--hig-ink-3)]"> pts</span>
                </p>
              </div>
              <div className="hig-content-group rounded-2xl p-3">
                <p className="text-[10.5px] font-medium text-[var(--hig-ink-2)]">
                  {isEn ? "Population (INEGI EIC 2025) · 3D Roofs" : "Población (EIC 2025) · Techos 3D"}
                </p>
                <p className="font-mono-num mt-1 text-[17px] font-semibold tracking-tight text-[var(--hig-ink)]">
                  {fmtNumber(activeStats.pop, language)}{" "}
                  <span className="text-[9px] font-semibold text-[var(--hig-green)]">[{isEn ? "OFFICIAL" : "OFICIAL"}]</span>
                </p>
                <p className="font-mono-num mt-0.5 text-[9.5px] text-[var(--hig-ink-3)]">
                  {isEn ? "2020 Census:" : "Censo 2020:"} {fmtNumber(activeStats.popOfficial2020, language)}
                </p>
                <p className="font-mono-num mt-0.5 text-[10px] text-[var(--hig-cyan)]">
                  {fmtNumber(activeStats.buildings, language)} {isEn ? "3D bldgs" : "edif. 3D"}{" "}
                  <span className="text-[8.5px]">[{isEn ? "MODELED" : "MODELADO"}]</span>
                </p>
              </div>
              <div className="hig-content-group rounded-2xl p-3">
                <p className="text-[10.5px] font-medium text-[var(--hig-ink-2)]">
                  {isEn ? "2050 Feasible Infill (vs Tech)" : "Infill Factible 2050 (vs Téc.)"}
                </p>
                <p className="font-mono-num mt-1 text-[15px] font-semibold tracking-tight text-[var(--hig-green)]">
                  +
                  {fmtNumber(
                    simulation?.data_constraints?.feasible_potential?.feasible_infill_homes ?? activeStats.infill,
                    language,
                  )}{" "}
                  {isEn ? "feasible" : "factibles"}
                </p>
                <p className="font-mono-num mt-0.5 text-[10px] text-[var(--hig-ink-2)]">
                  {isEn ? "Tech PMDU:" : "Téc. PMDU:"} +{fmtNumber(activeStats.infill, language)} {isEn ? "homes" : "viv"} ·{" "}
                  {fmtNumber(activeStats.solarMw, language, 1)} MW
                </p>
                {mun && (
                  <p className="font-mono-num mt-0.5 text-[9.5px] text-[var(--hig-ink-3)]">
                    {isEn ? "Municipal Mangrove (CONABIO):" : "Manglar (ámbito municipal · CONABIO):"}{" "}
                    {mun.mangrove_buffer_ha != null && mun.mangrove_buffer_ha > 0
                      ? `${fmtNumber(mun.mangrove_buffer_ha, language, 1)} ha`
                      : isEn
                        ? "No data"
                        : "Sin dato"}
                  </p>
                )}
              </div>
            </div>

            {/* Reconciled Official CONAGUA Aquifer Balance */}
            <div className="hig-content-group rounded-2xl px-3.5 py-2.5 flex items-center justify-between gap-2 text-[11px]">
              <div>
                <span className="text-[10.5px] font-semibold text-[var(--hig-cyan)]">
                  {isEn ? "BCS Aquifers (CONAGUA DOF 2023)" : "Acuíferos BCS (CONAGUA DOF 2023)"}
                </span>
                <p className="font-mono-num mt-0.5 text-[10.5px] text-[var(--hig-ink-2)]">
                  {isEn
                    ? `${aquifersNoAvailCount} / ${aquifersOfficialCount} no surplus · ${aquifersStrictDeficit} deficit < 0 (+1 offset 0228)`
                    : `${aquifersNoAvailCount} / ${aquifersOfficialCount} sin disponibilidad · ${aquifersStrictDeficit} déficit < 0 (+1 comp. 0228)`}
                </p>
              </div>
              <span className="rounded-full bg-[#64D2FF]/15 px-2 py-0.5 font-mono-num text-[9.5px] font-semibold text-[var(--hig-cyan)] shrink-0">
                {isEn ? "OFFICIAL" : "OFICIAL"}
              </span>
            </div>

            {/* Radar Chart */}
            <div className="hig-content-group rounded-2xl p-3.5">
              <p className="text-[11px] font-semibold text-[var(--hig-ink-2)] mb-1">
                {isEn ? "City Science Footprint (6 Dimensions)" : "Huella City Science (6 Dimensiones)"}
              </p>
              <div className="h-44 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <RadarChart data={radarData} cx="50%" cy="50%" outerRadius="70%">
                    <PolarGrid stroke="var(--hig-divider)" />
                    <PolarAngleAxis dataKey="pillar" tick={{ fill: "var(--hig-ink-2)", fontSize: 10 }} />
                    <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
                    <Radar dataKey="score" stroke="var(--hig-accent)" fill="var(--hig-accent)" fillOpacity={0.26} strokeWidth={2} />
                    <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                  </RadarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </>
        )}

        {/* PHASE 2: GOAL SETTING */}
        {phase === "goals" && (
          <>
            <div className="hig-content-group rounded-2xl p-3.5 space-y-3">
              <p className="text-[11px] font-semibold text-[var(--hig-ink-2)]">
                {isEn ? "2050 Normative Horizon Targets" : "Metas Normativas Horizontes 2050"}
              </p>
              {[
                { key: "target_city15_score" as const, label: isEn ? "15-Min City Target" : "Meta Ciudad 15-Min", min: 65, max: 98, unit: "pts" },
                { key: "target_infill_share_pct" as const, label: isEn ? "Infill Growth Share" : "Crecimiento vía Infill", min: 20, max: 90, unit: "%" },
                { key: "target_ptar_reuse_pct" as const, label: isEn ? "WWTP Purple-Line Reuse" : "Reúso PTAR Línea Morada", min: 20, max: 90, unit: "%" },
                { key: "target_rooftop_solar_pct" as const, label: isEn ? "Rooftop Solar Adoption" : "Adopción Solar en Techos", min: 10, max: 80, unit: "%" },
                { key: "target_suds_coverage_pct" as const, label: isEn ? "Arroyos & SUDS Drainage" : "Arroyos & Drenaje SUDS", min: 20, max: 100, unit: "%" },
              ].map((s) => (
                <div key={s.key} className="space-y-1.5">
                  <div className="flex justify-between text-[11.5px]">
                    <span className="text-[var(--hig-ink-2)]">{s.label}</span>
                    <span className="font-mono-num font-semibold text-[var(--hig-green)]">
                      {goalTargets[s.key]} {s.unit}
                    </span>
                  </div>
                  <input
                    type="range"
                    aria-label={s.label}
                    min={s.min}
                    max={s.max}
                    step={1}
                    value={goalTargets[s.key]}
                    onChange={(e) => onGoalTargetChange(s.key, Number(e.target.value))}
                    className="ios-slider"
                  />
                </div>
              ))}
            </div>

            {goalGap && (() => {
              const desalMw =
                goalGap.recommended_desal_mw ??
                Number(((goalGap.recommended_desal_lps * 3.6 * 3.8) / 1000).toFixed(2));
              const desalCapex =
                goalGap.desal_capex_mdp ??
                Number((goalGap.recommended_desal_lps * 5.2).toFixed(1));
              const changedLevers = Object.entries(goalGap.optimal_levers || {})
                .map(([k, nextVal]) => {
                  const spec =
                    PRIMARY_LEVER_SPECS.find((s) => s.k === k) ||
                    ADVANCED_LEVER_SPECS.find((s) => s.k === k);
                  const prevVal = Number(
                    customLevers[k] ?? simulation?.levers?.[k] ?? spec?.min ?? 0,
                  );
                  return {
                    key: k,
                    label: spec ? (isEn ? spec.lEn : spec.lEs) : k,
                    unit: spec?.unit || "",
                    prevVal,
                    nextVal: Number(nextVal),
                  };
                })
                .filter((row) => Math.abs(row.prevVal - row.nextVal) > 1e-4);

              return (
              <>
                <div className="grid grid-cols-2 gap-2.5">
                  <div className="hig-content-group rounded-2xl p-3">
                    <p className="text-[10.5px] font-medium text-[var(--hig-ink-2)]">
                      {isEn ? "New Homes 2050" : "Nuevas Viv. 2050"}
                    </p>
                    <p className="font-mono-num mt-1 text-[16px] font-semibold text-[var(--hig-ink)]">
                      {fmtNumber(goalGap.projected_new_homes_2050, language)}
                    </p>
                    <p className="text-[10.5px] text-[var(--hig-green)]">
                      {isEn ? "Infill coverage:" : "Cobertura infill:"} {goalGap.infill_absorption_coverage_pct}% [{isEn ? "MODELED" : "MODELADO"}]
                    </p>
                  </div>
                  <div className="hig-content-group rounded-2xl p-3">
                    <p className="text-[10.5px] font-medium text-[var(--hig-ink-2)]">
                      {isEn ? "Total Goal CAPEX" : "CAPEX Meta Total"}
                    </p>
                    <p className="font-mono-num mt-1 text-[16px] font-semibold text-[var(--hig-amber)]">
                      {fmtCurrencyMdp(goalGap.estimated_capex_mdp_mxn, language)}
                    </p>
                    <p className="text-[9.5px] text-[var(--hig-ink-3)]">
                      5.20 MDP/lps SWRO · {isEn ? "MODELED" : "MODELADO"}
                    </p>
                  </div>
                  <div className="hig-content-group rounded-2xl p-3">
                    <p className="text-[10.5px] font-medium text-[var(--hig-ink-2)]">
                      {isEn ? "SWRO Desalination" : "Desalación SWRO"}
                    </p>
                    <p className="font-mono-num mt-1 text-[14px] font-semibold text-[var(--hig-cyan)]">
                      +{fmtNumber(goalGap.recommended_desal_lps, language)} lps · {desalMw.toFixed(2)} MW
                    </p>
                    <p className="font-mono-num text-[9.5px] text-[var(--hig-ink-3)]">
                      {fmtNumber(desalCapex, language, 1)} MDP · 3.8 kWh/m³ [{isEn ? "MODELED" : "MODELADO"}]
                    </p>
                  </div>
                  <div className="hig-content-group rounded-2xl p-3">
                    <p className="text-[10.5px] font-medium text-[var(--hig-ink-2)]">
                      {isEn ? "Rooftop Solar PV" : "Solar PV en Techos"}
                    </p>
                    <p className="font-mono-num mt-1 text-[14px] font-semibold text-[var(--hig-amber)]">
                      {fmtNumber(goalGap.target_solar_mw, language, 1)} MW
                    </p>
                    <p className="text-[9.5px] text-[var(--hig-ink-3)]">
                      {goalTargets.target_rooftop_solar_pct}% {isEn ? "roof target" : "meta cubiertas"} [{isEn ? "MODELED" : "MODELADO"}]
                    </p>
                  </div>
                </div>

                <div className="hig-content-group rounded-2xl p-3.5">
                  <p className="text-[11px] font-semibold text-[var(--hig-ink-2)] mb-1.5">
                    {isEn ? "Baseline vs 2050 Target Gap" : "Brecha Línea Base vs Meta 2050"}
                  </p>
                  <div className="h-44 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={goalGap.pillars} layout="vertical" margin={{ left: 10, right: 12 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="var(--hig-divider)" />
                        <XAxis type="number" domain={[0, 100]} tick={{ fill: "var(--hig-ink-3)", fontSize: 9 }} />
                        <YAxis dataKey="label" type="category" width={115} tick={{ fill: "var(--hig-ink-2)", fontSize: 9 }} />
                        <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                        <Bar dataKey="current" name={isEn ? "Current" : "Actual"} fill="var(--hig-ink-3)" radius={[0, 4, 4, 0]} />
                        <Bar dataKey="target" name={isEn ? "2050 Target" : "Meta 2050"} fill="var(--hig-green)" radius={[0, 4, 4, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                {!confirmLoadLeversOpen ? (
                  <button
                    type="button"
                    onClick={() => {
                      if (changedLevers.length === 0) {
                        onApplyOptimalLevers(goalGap.optimal_levers);
                      } else {
                        setConfirmLoadLeversOpen(true);
                      }
                    }}
                    className="hig-lift flex w-full items-center justify-center gap-2 rounded-full bg-[var(--hig-accent)] hover:bg-[var(--hig-accent-hover)] px-4 py-2.5 text-[12px] font-semibold text-white shadow-md shadow-[var(--hig-accent)]/25 transition-colors cursor-pointer"
                  >
                    <span>{isEn ? "Load Optimal Levers in Simulator" : "Cargar Palancas Óptimas en Simulador"}</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                ) : (
                  <div className="hig-content-group rounded-2xl p-3 ring-1 ring-[var(--hig-amber)]/45 space-y-2 text-[10.5px]">
                    <p className="font-semibold text-[var(--hig-amber)]">
                      {isEn
                        ? `${changedLevers.length} levers will be updated in Scenarios:`
                        : `Se cambiarán ${changedLevers.length} palancas en Escenarios:`}
                    </p>
                    <div className="max-h-32 overflow-y-auto space-y-1 font-mono-num text-[10px]">
                      {changedLevers.map((row) => (
                        <div key={row.key} className="flex items-center justify-between gap-2">
                          <span className="text-[var(--hig-ink-2)] truncate">{row.label}</span>
                          <span className="text-[var(--hig-ink)] shrink-0">
                            {row.prevVal} → <strong className="text-[var(--hig-accent)]">{row.nextVal}</strong>
                          </span>
                        </div>
                      ))}
                    </div>
                    <div className="flex items-center gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() => {
                          setConfirmLoadLeversOpen(false);
                          onApplyOptimalLevers(goalGap.optimal_levers);
                        }}
                        className="flex-1 rounded-full bg-[var(--hig-accent)] px-3 py-1.5 font-semibold text-white cursor-pointer"
                      >
                        {isEn ? "Confirm Apply" : "Confirmar Cambio"}
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmLoadLeversOpen(false)}
                        className="rounded-full bg-[var(--hig-pill-bg)] px-3 py-1.5 font-semibold text-[var(--hig-ink-2)] cursor-pointer"
                      >
                        {isEn ? "Cancel" : "Cancelar"}
                      </button>
                    </div>
                  </div>
                )}
              </>
              );
            })()}
          </>
        )}

        {/* PHASE 3: BEST-PRACTICE & DATA-BOUNDED SCENARIO LAB */}
        {phase === "scenarios" && (() => {
          const dc = simulation?.data_constraints;
          const leverBounds = dc?.lever_bounds || bestPractices?.lever_bounds || {};
          const feasibility = dc?.overall_feasibility || "CONSTRAINED";
          const feasibilityCls =
            feasibility === "FEASIBLE"
              ? "bg-[#30D158]/16 text-[var(--hig-green)] ring-[#30D158]/40"
              : feasibility === "INFEASIBLE"
                ? "bg-[#FF453A]/16 text-[var(--hig-red)] ring-[#FF453A]/40"
                : "bg-[#FF9F0A]/16 text-[var(--hig-amber)] ring-[#FF9F0A]/40";
          const feasibilityLabel =
            feasibility === "FEASIBLE"
              ? (isEn ? "FEASIBLE" : "VIABLE")
              : feasibility === "INFEASIBLE"
                ? (isEn ? "DATA BREACH" : "RUPTURA DATOS")
                : (isEn ? "DATA-CAPPED" : "ACOTADO");

          const renderLeverRow = (lv: (typeof PRIMARY_LEVER_SPECS)[number]) => {
            const b = leverBounds[lv.k];
            const rawVal = Number(customLevers[lv.k] ?? simulation?.levers?.[lv.k] ?? b?.baseline ?? lv.min);
            const hardMin = b ? b.hard_min : lv.min;
            const hardMax = b ? b.hard_max : lv.max;
            const dataMin = b ? b.data_min : lv.min;
            const dataMax = b ? b.data_max : lv.max;
            const sMin = enforceDataLimits ? dataMin : hardMin;
            const sMax = enforceDataLimits ? dataMax : hardMax;
            const clampedVal = Math.max(sMin, Math.min(sMax, rawVal));
            const exceedsData = rawVal < dataMin - 1e-4 || rawVal > dataMax + 1e-4;
            const wasClamped = Boolean(dc?.clamped_levers?.some((c) => c.key === lv.k));
            const safeSpan = Math.max(0.01, hardMax - hardMin);
            const safeLeftPct = Math.max(0, Math.min(100, ((dataMin - hardMin) / safeSpan) * 100));
            const safeWidthPct = Math.max(6, Math.min(100 - safeLeftPct, ((dataMax - dataMin) / safeSpan) * 100));

            return (
              <div key={lv.k} className="space-y-1">
                <div className="flex items-center justify-between gap-2 text-[11px]">
                  <span className="text-[var(--hig-ink-2)] truncate">{isEn ? lv.lEn : lv.lEs}</span>
                  <span
                    className={`font-mono-num font-semibold shrink-0 ${
                      exceedsData
                        ? "text-[var(--hig-red)]"
                        : wasClamped
                          ? "text-[var(--hig-amber)]"
                          : "text-[var(--hig-accent)]"
                    }`}
                  >
                    {Number.isInteger(lv.step) ? Math.round(clampedVal) : clampedVal.toFixed(2)} {lv.unit}
                  </span>
                </div>
                <div className="relative flex items-center">
                  {!enforceDataLimits && b && (
                    <div
                      aria-hidden="true"
                      className="pointer-events-none absolute top-1/2 -translate-y-1/2 h-1.5 rounded-full bg-[#30D158]/30"
                      style={{ left: `${safeLeftPct}%`, width: `${safeWidthPct}%` }}
                    />
                  )}
                  <input
                    type="range"
                    aria-label={isEn ? lv.lEn : lv.lEs}
                    min={sMin}
                    max={sMax}
                    step={b ? b.step : lv.step}
                    value={clampedVal}
                    onChange={(e) => onLeverChange(lv.k, Number(e.target.value))}
                    className="ios-slider relative z-10"
                  />
                </div>
                {b && (
                  <div className="flex items-center justify-between gap-2 text-[9.5px] text-[var(--hig-ink-3)]">
                    <span className="truncate">{b.limiting_factor}</span>
                    <span className="font-mono-num shrink-0">
                      {enforceDataLimits
                        ? `${dataMin}–${dataMax}${lv.unit}`
                        : exceedsData
                          ? (isEn ? `Cap ≤${dataMax}${lv.unit}` : `Tope ≤${dataMax}${lv.unit}`)
                          : `${dataMin}–${dataMax}${lv.unit}`}
                    </span>
                  </div>
                )}
              </div>
            );
          };

          return (
          <>
            {/* Data-Limits Guardrail Bar + Overall Feasibility */}
            <div className="hig-content-group rounded-2xl p-3 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <button
                  type="button"
                  onClick={onToggleEnforceDataLimits}
                  aria-pressed={enforceDataLimits}
                  className={`flex items-center gap-1.5 rounded-full px-3 py-1.5 min-h-[36px] max-sm:min-h-[44px] text-[10.5px] font-semibold transition-all cursor-pointer ${
                    enforceDataLimits
                      ? "bg-[#30D158]/16 text-[var(--hig-green)] ring-1 ring-[#30D158]/40"
                      : "bg-[#FF453A]/14 text-[var(--hig-red)] ring-1 ring-[#FF453A]/35"
                  }`}
                >
                  <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>
                    {enforceDataLimits
                      ? (isEn ? "Data Limits: ON" : "Límites Datos: ON")
                      : (isEn ? "Stress Test (Unbounded)" : "Estrés Libre")}
                  </span>
                </button>
                {dc && (
                  <span className={`rounded-full px-2.5 py-1 font-mono-num text-[9.5px] font-semibold ring-1 ${feasibilityCls}`}>
                    {feasibilityLabel} · {dc.feasible_score_pct}%
                  </span>
                )}
              </div>

              {(() => {
                const bauDelta = dc?.bau_delta_active_year ?? dc?.bau_delta_2050;
                if (!bauDelta) return null;
                return (
                  <div className={`space-y-1.5 pt-0.5 transition-opacity ${simLoading ? "opacity-50" : ""}`}>
                    <div className="grid grid-cols-3 gap-1.5 text-center text-[9.5px]">
                      <div className="rounded-xl bg-[var(--hig-pill-bg)] px-1.5 py-1">
                        <p className="text-[var(--hig-ink-3)]">vs BAU SDI ({bauDelta.year ?? targetYear})</p>
                        <p className={`font-mono-num font-semibold ${bauDelta.sdi_delta >= 0 ? "text-[var(--hig-green)]" : "text-[var(--hig-red)]"}`}>
                          {simLoading ? (isEn ? "Calculating…" : "Calculando…") : `${bauDelta.sdi_delta >= 0 ? "+" : ""}${bauDelta.sdi_delta} pts`}
                        </p>
                      </div>
                      <div className="rounded-xl bg-[var(--hig-pill-bg)] px-1.5 py-1">
                        <p className="text-[var(--hig-ink-3)]">{isEn ? "vs BAU Water" : "vs BAU Agua"}</p>
                        <p className={`font-mono-num font-semibold ${bauDelta.aquifer_delta_hm3 >= 0 ? "text-[var(--hig-cyan)]" : "text-[var(--hig-red)]"}`}>
                          {simLoading
                            ? (isEn ? "Calculating…" : "Calculando…")
                            : `${bauDelta.aquifer_delta_hm3 >= 0 ? "+" : ""}${bauDelta.aquifer_delta_hm3} hm³/yr`}
                        </p>
                      </div>
                      <div className="rounded-xl bg-[var(--hig-pill-bg)] px-1.5 py-1">
                        <p className="text-[var(--hig-ink-3)]">{isEn ? "Sprawl Saved" : "Suelo Ahorrado"}</p>
                        <p className="font-mono-num font-semibold text-[var(--hig-green)]">
                          {simLoading
                            ? (isEn ? "Calculating…" : "Calculando…")
                            : `${bauDelta.sprawl_avoided_ha >= 0 ? "+" : ""}${fmtNumber(bauDelta.sprawl_avoided_ha, language, 0)} ha`}
                        </p>
                      </div>
                    </div>
                    {!simLoading && bauDelta.scenario_aquifer_hm3_yr != null && bauDelta.bau_aquifer_hm3_yr != null && (
                      <p className="font-mono-num text-[9.5px] text-center text-[var(--hig-ink-2)]">
                        {isEn ? "Aquifer" : "Acuífero"} {bauDelta.year ?? targetYear}: {bauDelta.scenario_aquifer_hm3_yr >= 0 ? "+" : ""}{bauDelta.scenario_aquifer_hm3_yr} − BAU ({bauDelta.bau_aquifer_hm3_yr >= 0 ? "+" : ""}{bauDelta.bau_aquifer_hm3_yr}) ={" "}
                        <strong className="text-[var(--hig-cyan)]">
                          {bauDelta.aquifer_delta_hm3 >= 0 ? "+" : ""}{bauDelta.aquifer_delta_hm3} {isEn ? "hm³/yr" : "hm³/año"}
                        </strong>{" "}
                        [{isEn ? "MODELED" : "MODELADO"}]
                      </p>
                    )}
                    {simulation?.water_ledger && (
                      <p className="font-mono-num text-[9.5px] text-center text-[var(--hig-ink-3)]">
                        {isEn ? "Reconciled Balance:" : "Balance Conciliado:"}{" "}
                        {String((simulation.water_ledger as Record<string, unknown>).reconciled_balance_hm3_yr ?? "-")} {isEn ? "hm³/yr" : "hm³/año"} ·{" "}
                        {String((simulation.water_ledger as Record<string, unknown>).binding_supply_condition ?? "")}
                      </p>
                    )}
                  </div>
                );
              })()}
              {dc?.feasible_potential && (
                <div className="rounded-xl bg-[var(--hig-pill-bg)] px-2.5 py-1.5 text-[9.5px] text-[var(--hig-ink-2)] space-y-0.5">
                  <p className="font-semibold text-[var(--hig-ink)]">
                    {isEn ? "Technical vs Data-Feasible Potential (G-02):" : "Potencial Técnico vs Factible Acotado (G-02):"}
                  </p>
                  <p className="font-mono-num">
                    Infill: {fmtNumber(dc.feasible_potential.technical_infill_homes, language)} {isEn ? "tech" : "téc."} →{" "}
                    <strong className="text-[var(--hig-green)]">
                      {fmtNumber(dc.feasible_potential.feasible_infill_homes, language)} {isEn ? "water-feasible" : "factible hídrico"}
                    </strong>{" "}
                    ({dc.feasible_potential.water_limiting_citation})
                  </p>
                  <p className="font-mono-num">
                    Solar: {fmtNumber(dc.feasible_potential.technical_solar_mw, language, 1)} MW {isEn ? "tech" : "téc."} →{" "}
                    <strong className="text-[var(--hig-amber)]">
                      {fmtNumber(dc.feasible_potential.feasible_solar_mw, language, 1)} MW {isEn ? "SIBCS-feasible" : "factible red"}
                    </strong>{" "}
                    ({dc.feasible_potential.grid_limiting_citation})
                  </p>
                </div>
              )}
            </div>

            {/* Auto-Optimize Within BCS Data Limits (Multi-Objective Pareto Solver) */}
            {onRunOptimize && (
              <div className="hig-content-group rounded-2xl p-3 space-y-2">
                <div className="flex items-center justify-between gap-2 text-[10.5px]">
                  <span className="flex items-center gap-1.5 font-semibold text-[var(--hig-accent)]">
                    {optimizing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />}
                    <span>{isEn ? "Auto-Optimize Inside Data Limits" : "Auto-Optimizar Bajo Datos Reales"}</span>
                  </span>
                  {paretoResult && (
                    <span className="font-mono-num text-[9px] text-[var(--hig-ink-3)]">
                      {paretoResult.candidates_evaluated} {isEn ? "runs" : "corridas"}
                    </span>
                  )}
                </div>
                <div className="grid grid-cols-3 gap-1.5">
                  {[
                    { obj: "balanced_sdi" as const, lEn: "Max SDI", lEs: "Máx SDI" },
                    { obj: "max_water" as const, lEn: "Max Water", lEs: "Máx Agua" },
                    { obj: "low_capex" as const, lEn: "Low CAPEX", lEs: "Bajo CAPEX" },
                  ].map((item) => {
                    const active = paretoResult?.selected_objective === item.obj && !activePlaybookId;
                    return (
                      <button
                        key={item.obj}
                        type="button"
                        disabled={optimizing}
                        onClick={() => onRunOptimize(item.obj)}
                        className={`rounded-full px-2 py-1.5 min-h-[34px] max-sm:min-h-[44px] text-[10px] font-semibold transition-all cursor-pointer disabled:opacity-50 ${
                          active
                            ? "bg-[var(--hig-accent)] text-white shadow-sm"
                            : "bg-[var(--hig-pill-bg)] text-[var(--hig-ink)] hover:bg-[var(--hig-pill-hover)]"
                        }`}
                      >
                        {isEn ? item.lEn : item.lEs}
                      </button>
                    );
                  })}
                </div>
                {paretoResult && (() => {
                  const uniqueBySig = new Map<string, typeof paretoResult.pareto_options[number]>();
                  for (const opt of paretoResult.pareto_options) {
                    const sig = JSON.stringify(opt.levers);
                    if (!uniqueBySig.has(sig)) uniqueBySig.set(sig, opt);
                  }
                  const dedupedOpts = Array.from(uniqueBySig.values());
                  return (
                    <div className="space-y-1.5 pt-0.5">
                      <div className={`grid gap-1.5 ${dedupedOpts.length === 2 ? "grid-cols-2" : dedupedOpts.length === 1 ? "grid-cols-1" : "grid-cols-3"}`}>
                        {dedupedOpts.map((opt) => {
                          const active =
                            (paretoResult.selected_objective === opt.objective ||
                              opt.converged_with?.includes(paretoResult.selected_objective)) &&
                            !activePlaybookId;
                          return (
                            <button
                              key={opt.objective}
                              type="button"
                              onClick={() => onSelectParetoOption?.(opt.objective)}
                              className={`rounded-xl p-2 text-left transition-all cursor-pointer ${
                                active
                                  ? "bg-[var(--hig-accent)]/16 ring-1 ring-[var(--hig-accent)]"
                                  : "bg-[var(--hig-pill-bg)] hover:bg-[var(--hig-pill-hover)]"
                              }`}
                            >
                              <p className="text-[9px] font-semibold text-[var(--hig-accent)] truncate">{opt.badge}</p>
                              <p className="font-mono-num text-[11px] font-semibold text-[var(--hig-ink)]">SDI {opt.sdi_score_2050}</p>
                              <p className="font-mono-num text-[9px] text-[var(--hig-ink-2)]">
                                {opt.aquifer_balance_2050_hm3 >= 0 ? "+" : ""}{opt.aquifer_balance_2050_hm3} hm³
                              </p>
                              <p className="font-mono-num text-[8.5px] text-[var(--hig-ink-3)]">
                                {fmtNumber(opt.scenario_capex_25yr_mdp, language, 0)} MDP
                              </p>
                              {opt.convergence_note && (
                                <p className="mt-1 text-[8px] font-medium text-[var(--hig-amber)] leading-tight">
                                  {opt.convergence_note}
                                </p>
                              )}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  );
                })()}
              </div>
            )}

            {/* Canonical BCS Scenarios (BAU Baseline leads by default) */}
            <div className="grid grid-cols-2 gap-2">
              {SCENARIO_PRESETS.map((sc) => {
                const active = !activePlaybookId && scenarioName === sc.id;
                return (
                  <button
                    key={sc.id}
                    type="button"
                    onClick={() => {
                      onSelectScenario(sc.id);
                      window.setTimeout(() => scenarioKpiRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }), 140);
                    }}
                    className={`rounded-2xl p-2.5 text-left transition-all cursor-pointer min-h-[52px] ${
                      active
                        ? "bg-[var(--hig-accent)]/18 ring-1 ring-[var(--hig-accent)] text-[var(--hig-ink)]"
                        : "hig-content-group text-[var(--hig-ink-2)] hover:bg-[var(--hig-pill-bg)]"
                    }`}
                  >
                    <span className={`text-[10px] font-semibold uppercase tracking-wide ${sc.badgeCls}`}>
                      {isEn ? sc.badgeEn : sc.badgeEs}
                    </span>
                    <p className="text-[11.5px] font-semibold leading-tight mt-0.5 text-[var(--hig-ink)]">
                      {isEn ? sc.labelEn : sc.labelEs}
                    </p>
                  </button>
                );
              })}
            </div>

            {/* Section 5: International Precedents Library (Collapsed out of main municipal workflow) */}
            {bestPractices && bestPractices.playbooks.length > 0 && (
              <details className="hig-content-group rounded-2xl p-2.5">
                <summary className="cursor-pointer select-none text-[11px] font-semibold text-[var(--hig-ink-2)] flex items-center justify-between gap-2">
                  <span>
                    {isEn
                      ? `International Precedents Library (Reference · ${bestPractices.playbooks.length})`
                      : `Biblioteca de Precedentes Internacionales (Referencia · ${bestPractices.playbooks.length})`}
                  </span>
                  <span className="text-[9.5px] text-[var(--hig-ink-3)]">
                    {activePlaybookId ? (isEn ? "Active" : "Activo") : isEn ? "Reference" : "Referencia"}
                  </span>
                </summary>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  {bestPractices.playbooks.map((pb) => {
                    const active = activePlaybookId === pb.id;
                    return (
                      <button
                        key={pb.id}
                        type="button"
                        onClick={() => {
                          onSelectPlaybook?.(pb.id);
                          window.setTimeout(() => scenarioKpiRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }), 140);
                        }}
                        className={`rounded-2xl p-2.5 text-left transition-all cursor-pointer min-h-[58px] ${
                          active
                            ? "bg-[var(--hig-accent)]/18 ring-1 ring-[var(--hig-accent)] text-[var(--hig-ink)]"
                            : "bg-[var(--hig-pill-bg)] text-[var(--hig-ink-2)] hover:bg-[var(--hig-pill-hover)]"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-1">
                          <span className="text-[9.5px] font-semibold uppercase tracking-wide text-[var(--hig-accent)] truncate">
                            {pb.doctrine_tag}
                          </span>
                          {pb.clamped_count > 0 && (
                            <span className="rounded-full bg-[#FF9F0A]/18 px-1.5 py-0.5 font-mono-num text-[8.5px] font-semibold text-[var(--hig-amber)] shrink-0">
                              {pb.clamped_count} {isEn ? "cap" : "tope"}
                            </span>
                          )}
                        </div>
                        <p className="text-[11px] font-semibold leading-tight mt-0.5 text-[var(--hig-ink)]">
                          {pb.title}
                        </p>
                        <p className="text-[9.5px] text-[var(--hig-ink-3)] mt-0.5 truncate">{pb.benchmark_cities}</p>
                      </button>
                    );
                  })}
                </div>
              </details>
            )}

            {/* Active Best-Practice Evidence Card */}
            {dc?.active_playbook && (
              <div className="hig-content-group rounded-2xl p-3 space-y-1.5 border border-[var(--hig-accent)]/25">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 text-[10.5px] font-semibold text-[var(--hig-accent)] min-w-0">
                    <Award className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    <span className="truncate">
                      {isEn ? "Adopted Statutory Benchmark" : "Referencia Normativa Global"} · {dc.active_playbook.benchmark_cities}
                    </span>
                  </div>
                  {onSyncPlaybookLayers && dc.active_playbook.recommended_layers.length > 0 && (
                    <button
                      type="button"
                      onClick={() => onSyncPlaybookLayers(dc.active_playbook!.recommended_layers)}
                      className="inline-flex items-center gap-1 rounded-full bg-[var(--hig-accent)]/14 hover:bg-[var(--hig-accent)]/24 px-2 py-0.5 min-h-[26px] max-sm:min-h-[44px] text-[9.5px] font-semibold text-[var(--hig-accent)] shrink-0 cursor-pointer"
                    >
                      <Layers className="h-2.5 w-2.5" aria-hidden="true" />
                      <span>{isEn ? "Sync Map Layers" : "Capas 3D"}</span>
                    </button>
                  )}
                </div>
                <p className="text-[10.5px] text-[var(--hig-ink)] leading-snug">
                  {dc.active_playbook.bcs_transferable_rule}
                </p>
                {dc.active_playbook.benchmark_plans.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-0.5">
                    {dc.active_playbook.benchmark_plans.map((bp) => (
                      <a
                        key={bp.benchmark_id}
                        href={bp.official_portal_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-full bg-[var(--hig-pill-bg)] px-2 py-0.5 text-[9.5px] text-[var(--hig-ink-2)] hover:text-[var(--hig-accent)]"
                      >
                        <span>#{bp.global_rank} {bp.city} ({bp.adoption_year})</span>
                        <ExternalLink className="h-2.5 w-2.5" aria-hidden="true" />
                      </a>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Clamped / Exceeded BCS Data Notices */}
            {dc && dc.clamped_levers.length > 0 && enforceDataLimits && (
              <div className="rounded-2xl bg-[#FF9F0A]/14 p-2.5 ring-1 ring-[#FF9F0A]/35 text-[10px] space-y-1">
                <p className="font-semibold text-[var(--hig-amber)]">
                  {isEn
                    ? `Bounded by ${simulation?.scope_name || "BCS"} real-data limits (${dc.clamped_levers.length}):`
                    : `Acotado por datos reales de ${simulation?.scope_name || "BCS"} (${dc.clamped_levers.length}):`}
                </p>
                {dc.clamped_levers.map((cl) => (
                  <p key={cl.key} className="font-mono-num text-[var(--hig-ink-2)]">
                    {cl.label}: {cl.requested}{cl.unit} → <span className="font-semibold text-[var(--hig-ink)]">{cl.applied_limit}{cl.unit}</span> ({cl.data_source})
                  </p>
                ))}
              </div>
            )}
            {dc && dc.exceeded_levers.length > 0 && !enforceDataLimits && (
              <div className="rounded-2xl bg-[#FF453A]/14 p-2.5 ring-1 ring-[#FF453A]/35 text-[10px] space-y-1">
                <p className="font-semibold text-[var(--hig-red)]">
                  {isEn
                    ? `Exceeding BCS physical/fiscal data caps (${dc.exceeded_levers.length}):`
                    : `Rebasando topes físicos/fiscales BCS (${dc.exceeded_levers.length}):`}
                </p>
                {dc.exceeded_levers.map((ex) => (
                  <p key={ex.key} className="font-mono-num text-[var(--hig-ink-2)]">
                    {ex.label}: {ex.requested}{ex.unit} (cap {ex.data_min}–{ex.data_max}{ex.unit})
                  </p>
                ))}
              </div>
            )}

            {/* Horizon Time Segmented Pill */}
            <div className="hig-content-group rounded-2xl p-3 space-y-2">
              <div className="flex items-center justify-between text-[11.5px]">
                <span className="font-medium text-[var(--hig-ink-2)]">
                  {isEn ? "3D Time Horizon" : "Horizonte Temporal 3D"}
                </span>
                <span className="font-mono-num text-[14px] font-semibold text-[var(--hig-accent)]">{targetYear}</span>
              </div>
              <div className="ios-segmented grid grid-cols-6 gap-0.5">
                {YEARS.map((yr) => (
                  <button
                    key={yr}
                    type="button"
                    onClick={() => onTargetYearChange(yr)}
                    className={`rounded-full py-1 font-mono-num text-[10px] font-semibold transition-all cursor-pointer ${
                      targetYear === yr ? "ios-segment-active" : "text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)]"
                    }`}
                  >
                    {yr}
                  </button>
                ))}
              </div>
            </div>

            {/* X-02 Non-blocking Simulation Progress Bar & Cancel Button */}
            {simLoading && (
              <div className="hig-content-group rounded-2xl p-2.5 space-y-1.5 border border-[var(--hig-accent)]/40">
                <div className="flex items-center justify-between gap-2 text-[10.5px]">
                  <span className="flex items-center gap-1.5 font-semibold text-[var(--hig-accent)]">
                    <Loader2 className="h-3 w-3 animate-spin shrink-0" />
                    <span>
                      {isEn ? "Simulating scenario..." : "Calculando escenario..."} {Math.round(simProgressPct)}%
                    </span>
                  </span>
                  {onCancelSimulation && (
                    <button
                      type="button"
                      onClick={onCancelSimulation}
                      className="rounded-full bg-[#FF453A]/18 px-2.5 py-0.5 text-[10px] font-semibold text-[var(--hig-red)] hover:bg-[#FF453A]/28 cursor-pointer"
                    >
                      {isEn ? "Cancel" : "Cancelar"}
                    </button>
                  )}
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--hig-pill-bg)]">
                  <div
                    className="h-full rounded-full bg-[var(--hig-accent)] transition-all duration-200"
                    style={{ width: `${Math.max(8, Math.min(100, simProgressPct))}%` }}
                  />
                </div>
              </div>
            )}

            {simulation && (
              <>
                <div ref={scenarioKpiRef} className="hig-content-group rounded-2xl px-3 py-2 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5 text-[10.5px] font-medium text-[var(--hig-ink-2)] truncate">
                      {simLoading && <Loader2 className="h-3 w-3 animate-spin text-[var(--hig-accent)] shrink-0" />}
                      <span className="truncate">{simulation.scenario_meta.title}</span>
                    </span>
                    <span className="rounded-full bg-[#FF9F0A]/15 px-2 py-0.5 font-mono-num text-[9px] font-semibold text-[var(--hig-amber)] shrink-0">
                      {simLoading ? (isEn ? "UPDATING" : "ACTUALIZANDO") : isEn ? "MODELED" : "MODELADO"}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {onPinScenario && (
                      <button
                        type="button"
                        onClick={onPinScenario}
                        className="inline-flex items-center gap-1 rounded-full bg-[var(--hig-pill-bg)] hover:bg-[var(--hig-pill-hover)] px-2.5 py-1 min-h-[28px] max-sm:min-h-[44px] text-[9.5px] font-semibold text-[var(--hig-accent)] cursor-pointer"
                      >
                        <Pin className="h-2.5 w-2.5" aria-hidden="true" />
                        <span>{isEn ? "Pin A" : "Fijar A"}</span>
                      </button>
                    )}
                    {pinnedScenario && onOpenCompareAb && (
                      <button
                        type="button"
                        onClick={onOpenCompareAb}
                        className="inline-flex items-center gap-1 rounded-full bg-[#5856D6]/18 hover:bg-[#5856D6]/28 px-2.5 py-1 min-h-[28px] max-sm:min-h-[44px] text-[9.5px] font-semibold text-[#5856D6] dark:text-[#7D7AFF] cursor-pointer"
                      >
                        <Columns2 className="h-2.5 w-2.5" aria-hidden="true" />
                        <span>{isEn ? "Split A/B" : "Comparar A/B"}</span>
                      </button>
                    )}
                    {onToggleScenarioImpactMap && (
                      <button
                        type="button"
                        onClick={onToggleScenarioImpactMap}
                        aria-pressed={scenarioImpactMap}
                        className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 min-h-[28px] max-sm:min-h-[44px] text-[9.5px] font-semibold transition-all cursor-pointer ${
                          scenarioImpactMap
                            ? "bg-[#10B981]/18 text-[var(--hig-green)] ring-1 ring-[#10B981]/35"
                            : "bg-[var(--hig-pill-bg)] text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)]"
                        }`}
                      >
                        <Layers className="h-2.5 w-2.5" aria-hidden="true" />
                        <span>{isEn ? "3D Impact Map" : "Mapa Impacto 3D"}</span>
                      </button>
                    )}
                    {onExportScenarioBrief && !confirmExportOpen && (
                      <button
                        type="button"
                        onClick={() => setConfirmExportOpen(true)}
                        className="inline-flex items-center gap-1 rounded-full bg-[var(--hig-pill-bg)] hover:bg-[var(--hig-pill-hover)] px-2.5 py-1 min-h-[28px] max-sm:min-h-[44px] text-[9.5px] font-semibold text-[var(--hig-ink)] cursor-pointer"
                      >
                        <Download className="h-2.5 w-2.5" aria-hidden="true" />
                        <span>{isEn ? "Export Brief" : "Exportar Resumen"}</span>
                      </button>
                    )}
                  </div>
                  {onExportScenarioBrief && confirmExportOpen && (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[var(--hig-pill-bg)] p-2 text-[10px]">
                      <span className="font-semibold text-[var(--hig-ink)]">
                        {isEn ? `Download brief (${scopeId} · ${targetYear})?` : `¿Descargar resumen (${scopeId} · ${targetYear})?`}
                      </span>
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => {
                            setConfirmExportOpen(false);
                            onExportScenarioBrief("markdown");
                          }}
                          className="rounded-full bg-[var(--hig-accent)] px-2.5 py-0.5 font-semibold text-white cursor-pointer"
                        >
                          .MD
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setConfirmExportOpen(false);
                            onExportScenarioBrief("json");
                          }}
                          className="rounded-full bg-[#30D158]/20 px-2.5 py-0.5 font-semibold text-[var(--hig-green)] cursor-pointer"
                        >
                          .JSON
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmExportOpen(false)}
                          className="rounded-full px-2 py-0.5 text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)] cursor-pointer"
                        >
                          {isEn ? "Cancel" : "Cancelar"}
                        </button>
                      </div>
                    </div>
                  )}
                </div>

                {/* Pinned A vs Current B Side-by-Side Comparison */}
                {pinnedScenario && (
                  <div className="hig-content-group rounded-2xl p-3 space-y-2 border border-[#5856D6]/30">
                    <div className="flex items-center justify-between gap-2 text-[10.5px]">
                      <span className="font-semibold text-[#5856D6] dark:text-[#7D7AFF] truncate">
                        {isEn ? "Comparison: Pinned A vs Current" : "Comparativa: Fijado A vs Actual"}
                      </span>
                      {onClearPinnedScenario && (
                        <button
                          type="button"
                          onClick={onClearPinnedScenario}
                          className="text-[10px] text-[var(--hig-ink-3)] hover:text-[var(--hig-red)] cursor-pointer"
                        >
                          {isEn ? "Clear A" : "Quitar A"}
                        </button>
                      )}
                    </div>
                    <div className="grid grid-cols-3 gap-1.5 text-[10px]">
                      <span className="text-[var(--hig-ink-3)]">{isEn ? "Metric" : "Métrica"}</span>
                      <span className="font-semibold text-[var(--hig-ink-2)] truncate">A · {pinnedScenario.label}</span>
                      <span className="font-semibold text-[var(--hig-accent)] truncate">B · {simulation.scenario_meta.title}</span>
                      <span className="text-[var(--hig-ink-2)]">SDI-100</span>
                      <span className="font-mono-num">{pinnedScenario.simulation.active_year_snapshot.sdi_score_100}</span>
                      <span className="font-mono-num font-semibold">{simulation.active_year_snapshot.sdi_score_100}</span>
                      <span className="text-[var(--hig-ink-2)]">{isEn ? "Aquifer" : "Acuífero"}</span>
                      <span className="font-mono-num">{pinnedScenario.simulation.active_year_snapshot.aquifer_effective_balance_hm3_yr} hm³</span>
                      <span className="font-mono-num font-semibold">{simulation.active_year_snapshot.aquifer_effective_balance_hm3_yr} hm³</span>
                      <span className="text-[var(--hig-ink-2)]">{isEn ? "SIBCS %" : "SIBCS %"}</span>
                      <span className="font-mono-num">{pinnedScenario.simulation.active_year_snapshot.sibcs_reserve_margin_pct}%</span>
                      <span className="font-mono-num font-semibold">{simulation.active_year_snapshot.sibcs_reserve_margin_pct}%</span>
                      <span className="text-[var(--hig-ink-2)]">CAPEX 25a</span>
                      <span className="font-mono-num">{pinnedScenario.simulation.data_constraints?.scenario_capex_25yr_mdp ?? "-"} MDP</span>
                      <span className="font-mono-num font-semibold">{dc?.scenario_capex_25yr_mdp ?? "-"} MDP</span>
                    </div>
                  </div>
                )}

                {previousScenarioSnapshot && !simLoading && (
                  <p className="font-mono-num text-[9.5px] text-[var(--hig-ink-2)] text-center">
                    Δ vs {previousScenarioSnapshot.label}: SDI{" "}
                    <strong>
                      {simulation.active_year_snapshot.sdi_score_100 - previousScenarioSnapshot.sdi_score_100 >= 0 ? "+" : ""}
                      {(simulation.active_year_snapshot.sdi_score_100 - previousScenarioSnapshot.sdi_score_100).toFixed(1)}
                    </strong>{" "}
                    · {isEn ? "Aquifer" : "Acuífero"}{" "}
                    <strong>
                      {simulation.active_year_snapshot.aquifer_effective_balance_hm3_yr -
                        previousScenarioSnapshot.aquifer_effective_balance_hm3_yr >=
                      0
                        ? "+"
                        : ""}
                      {(
                        simulation.active_year_snapshot.aquifer_effective_balance_hm3_yr -
                        previousScenarioSnapshot.aquifer_effective_balance_hm3_yr
                      ).toFixed(2)}{" "}
                      hm³
                    </strong>
                  </p>
                )}

                {simulation.breach_warnings.length > 0 && (
                  <div className="rounded-2xl bg-[#FF453A]/14 p-3 ring-1 ring-[#FF453A]/35 text-[11px] text-[var(--hig-ink)] flex items-start gap-2.5">
                    <AlertTriangle className="h-4 w-4 text-[var(--hig-red)] shrink-0 mt-0.5" />
                    <div>
                      <p className="font-semibold text-[var(--hig-red)]">
                        {isEn ? "Carrying Capacity Breach:" : "Ruptura Capacidad de Carga:"} {simulation.carrying_capacity_breach_year}
                      </p>
                      <p className="text-[10.5px] text-[var(--hig-ink-2)] mt-0.5">{simulation.breach_warnings[0]}</p>
                    </div>
                  </div>
                )}

                <div className={`grid grid-cols-2 gap-2.5 transition-opacity ${simLoading ? "opacity-50" : ""}`}>
                  <div className="hig-content-group rounded-2xl p-3">
                    <div className="flex items-center justify-between gap-1">
                      <p className="text-[10.5px] text-[var(--hig-ink-2)]">SDI-100 ({targetYear})</p>
                      <span className="rounded-full bg-[#FF9F0A]/15 px-1.5 py-0.5 text-[8px] font-semibold text-[var(--hig-amber)]">
                        {isEn ? "MODELED" : "MODELADO"}
                      </span>
                    </div>
                    <p className="font-mono-num mt-0.5 text-[20px] font-semibold text-[var(--hig-green)]">
                      {simLoading ? (isEn ? "Calculating…" : "Calculando…") : simulation.active_year_snapshot.sdi_score_100}
                    </p>
                  </div>
                  <div className="hig-content-group rounded-2xl p-3">
                    <div className="flex items-center justify-between gap-1">
                      <p className="text-[10.5px] text-[var(--hig-ink-2)]">
                        {isEn ? `Aquifer (${targetYear})` : `Acuífero (${targetYear})`}
                      </p>
                      <span className="rounded-full bg-[#FF9F0A]/15 px-1.5 py-0.5 text-[8px] font-semibold text-[var(--hig-amber)]">
                        {isEn ? "MODELED" : "MODELADO"}
                      </span>
                    </div>
                    <p
                      className={`font-mono-num mt-0.5 text-[20px] font-semibold ${
                        simulation.active_year_snapshot.aquifer_effective_balance_hm3_yr >= 0
                          ? "text-[var(--hig-green)]"
                          : "text-[var(--hig-red)]"
                      }`}
                    >
                      {simLoading
                        ? (isEn ? "Calculating…" : "Calculando…")
                        : `${simulation.active_year_snapshot.aquifer_effective_balance_hm3_yr} hm³/yr`}
                    </p>
                  </div>
                  <div className="hig-content-group rounded-2xl p-3">
                    <p className="text-[10.5px] text-[var(--hig-ink-2)]">
                      {isEn ? `SIBCS Margin (${targetYear})` : `Margen SIBCS (${targetYear})`}
                    </p>
                    <p className="font-mono-num mt-0.5 text-[15px] font-semibold text-[var(--hig-cyan)]">
                      {simLoading ? (isEn ? "Calculating…" : "Calculando…") : `${fmtNumber(simulation.active_year_snapshot.sibcs_headroom_mw, language, 1)} MW`}
                    </p>
                    <p className="font-mono-num text-[10px] text-[var(--hig-ink-3)]">
                      {simLoading ? "..." : `${fmtNumber(simulation.active_year_snapshot.sibcs_reserve_margin_pct, language, 1)}% ${isEn ? "reserve" : "reserva"}`}
                    </p>
                  </div>
                  <div className="hig-content-group rounded-2xl p-3">
                    <p className="text-[10.5px] text-[var(--hig-ink-2)]">
                      {isEn ? `Deployed Solar (${targetYear})` : `Solar Desplegada (${targetYear})`}
                    </p>
                    <p className="font-mono-num mt-0.5 text-[15px] font-semibold text-[var(--hig-amber)]">
                      {simLoading
                        ? (isEn ? "Calculating…" : "Calculando…")
                        : `${fmtNumber(
                            simulation.trajectory.find((t) => t.year === targetYear)?.deployed_rooftop_solar_mw ??
                              simulation.active_year_snapshot.deployed_rooftop_solar_mw,
                            language,
                            1,
                          )} MW`}
                    </p>
                  </div>
                </div>

                {/* 5 Real-Data Subsystem & Fiscal Constraint Meters */}
                {dc && dc.subsystem_checks.length > 0 && (
                  <div className="hig-content-group rounded-2xl p-3.5 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-[11px] font-semibold text-[var(--hig-ink-2)]">
                        {isEn ? "Real-Data Carrying Capacity" : "Límites por Datos Reales"}
                      </span>
                      <span className="font-mono-num text-[9.5px] text-[var(--hig-ink-3)]">
                        {isEn
                          ? `${fmtNumber(dc.scenario_capex_25yr_mdp, language, 0)} MDP used of ${fmtNumber(dc.fiscal_envelope_25yr_mdp, language, 0)} MDP ceiling (${dc.fiscal_utilization_pct.toFixed(0)}%)`
                          : `${fmtNumber(dc.scenario_capex_25yr_mdp, language, 0)} MDP usados de ${fmtNumber(dc.fiscal_envelope_25yr_mdp, language, 0)} MDP de techo (${dc.fiscal_utilization_pct.toFixed(0)}%)`}
                      </span>
                    </div>
                    <div className="space-y-2">
                      {dc.subsystem_checks.map((chk) => {
                        const barCls =
                          chk.status === "PASS"
                            ? "bg-[var(--hig-green)]"
                            : chk.status === "WARN"
                              ? "bg-[var(--hig-amber)]"
                              : "bg-[var(--hig-red)]";
                        const badgeCls =
                          chk.status === "PASS"
                            ? "text-[var(--hig-green)]"
                            : chk.status === "WARN"
                              ? "text-[var(--hig-amber)]"
                              : "text-[var(--hig-red)]";
                        return (
                          <div key={chk.id} className="space-y-1 text-[10px]">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-medium text-[var(--hig-ink)] truncate">{chk.label}</span>
                              <span className={`font-mono-num font-semibold shrink-0 ${badgeCls}`}>
                                {chk.metric_summary}
                              </span>
                            </div>
                            <div className="h-1.5 w-full rounded-full bg-[var(--hig-pill-bg)] overflow-hidden">
                              <div
                                className={`h-full rounded-full transition-all ${barCls}`}
                                style={{ width: `${Math.max(6, Math.min(100, chk.utilization_pct))}%` }}
                              />
                            </div>
                            <div className="flex items-center justify-between gap-2 text-[9px] text-[var(--hig-ink-3)]">
                              <span className="truncate">{chk.limit_summary}</span>
                              <span className="shrink-0">{chk.source}</span>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}

                {/* Data-Bounded Policy Levers */}
                <div className="hig-content-group rounded-2xl p-3.5 space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-[11px] font-semibold text-[var(--hig-ink-2)]">
                      {isEn ? "Data-Bounded Policy Levers" : "Palancas Acotadas por Datos"}
                    </p>
                    {Object.keys(customLevers).length > 0 && onResetLevers && (
                      <button
                        type="button"
                        onClick={onResetLevers}
                        className="inline-flex items-center gap-1 rounded-full bg-[var(--hig-pill-bg)] px-2 py-0.5 text-[10px] font-semibold text-[var(--hig-accent)] hover:bg-[var(--hig-pill-hover)] cursor-pointer"
                      >
                        <RotateCcw className="h-2.5 w-2.5" aria-hidden="true" />
                        <span>{isEn ? "Reset" : "Restablecer"}</span>
                      </button>
                    )}
                  </div>
                  {PRIMARY_LEVER_SPECS.map(renderLeverRow)}

                  <button
                    type="button"
                    onClick={() => setShowAdvancedLevers((v) => !v)}
                    className="flex w-full items-center justify-between rounded-xl bg-[var(--hig-pill-bg)] hover:bg-[var(--hig-pill-hover)] px-3 py-2 text-[10.5px] font-semibold text-[var(--hig-ink-2)] cursor-pointer"
                  >
                    <span>
                      {isEn
                        ? "Demand, Density, Climate & Fiscal Levers (5)"
                        : "Demanda, Densidad, Clima y Presupuesto (5)"}
                    </span>
                    {showAdvancedLevers ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                  </button>
                  {showAdvancedLevers && (
                    <div className="space-y-2.5 pt-1">
                      {ADVANCED_LEVER_SPECS.map(renderLeverRow)}
                    </div>
                  )}
                </div>

                {/* Trajectory ComposedChart with 3-member P10–P90 Parametric Sensitivity Band */}
                <div className="hig-content-group rounded-2xl p-3.5 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-[11px] font-semibold text-[var(--hig-ink-2)]">
                      {isEn ? "2025–2050 Trajectory (Sensitivity P10–P90)" : "Trayectoria 2025–2050 (Sensibilidad P10–P90)"}
                    </p>
                    <span className="rounded-full bg-[#FF9F0A]/15 px-2 py-0.5 font-mono-num text-[9px] font-semibold text-[var(--hig-amber)]">
                      ISO/AWI 23247-8 (en desarrollo)
                    </span>
                  </div>
                  <div className="h-40 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <ComposedChart
                        data={simulation.trajectory.map((t) => ({
                          ...t,
                          sdi_band: [
                            t.sdi_p10 ?? Math.max(0, Number((t.sdi_score_100 - 2.2).toFixed(1))),
                            t.sdi_p90 ?? Math.min(100, Number((t.sdi_score_100 + 2.2).toFixed(1))),
                          ],
                        }))}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke="var(--hig-divider)" />
                        <XAxis dataKey="year" tick={{ fill: "var(--hig-ink-3)", fontSize: 9 }} />
                        <YAxis domain={[0, 100]} tick={{ fill: "var(--hig-ink-3)", fontSize: 9 }} />
                        <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                        <Area
                          type="monotone"
                          dataKey="sdi_band"
                          name={isEn ? "SDI Band P10–P90" : "Banda SDI P10–P90"}
                          stroke="none"
                          fill="var(--hig-green)"
                          fillOpacity={0.28}
                        />
                        <Line type="monotone" dataKey="sdi_score_100" name="SDI-100 (P50)" stroke="var(--hig-green)" strokeWidth={2.2} />
                        <Line type="monotone" dataKey="sibcs_reserve_margin_pct" name={isEn ? "SIBCS Margin %" : "Margen SIBCS %"} stroke="var(--hig-accent)" strokeWidth={1.8} />
                      </ComposedChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="flex flex-wrap items-center gap-3 pt-0.5 text-[10px] text-[var(--hig-ink-2)]">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2 w-3 rounded-full bg-[var(--hig-green)]" />
                      <span>SDI-100 (P50)</span>
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2 w-3 rounded-full bg-[var(--hig-accent)]" />
                      <span>{isEn ? "SIBCS Reserve %" : "Reserva SIBCS %"}</span>
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2.5 w-3 rounded bg-[var(--hig-green)]/30" />
                      <span>{isEn ? "P10–P90 VVUQ Band" : "Banda P10–P90 VVUQ"}</span>
                    </span>
                  </div>

                  {simulation.vvuq && (
                    <div className="rounded-xl bg-[var(--hig-pill-bg)] p-2.5 space-y-1.5 text-[10px]">
                      <div className="flex flex-wrap items-center justify-between gap-1 text-[var(--hig-cyan)] font-semibold">
                        <span>{isEn ? "Calibration & Sensitivity Ranges" : "Calibración y rangos de sensibilidad"}</span>
                        <span className="font-mono-num text-[9.5px] text-[var(--hig-green)]">
                          {isEn ? "Pop 2010–20 MAPE:" : "MAPE Pob 2010–20:"}{" "}
                          {String(simulation.vvuq.validation_error_rmse_or_mape.demographic_2010_2020_mape_pct ?? "8.39")}%
                        </span>
                      </div>
                      <p className="font-mono-num text-[10px] text-[var(--hig-ink-2)]">
                        SDI 2050 P10/P50/P90 (3-member sensitivity):{" "}
                        <span className="text-[var(--hig-green)] font-semibold">
                          {simulation.trajectory[simulation.trajectory.length - 1]?.sdi_p10 ?? "-"} /{" "}
                          {simulation.sdi_score_2050} /{" "}
                          {simulation.trajectory[simulation.trajectory.length - 1]?.sdi_p90 ?? "-"}
                        </span>
                      </p>
                      <p className="font-mono-num text-[9.5px] text-[var(--hig-ink-2)]">
                        {String(
                          simulation.vvuq.validation_error_rmse_or_mape.aquifer_rmse_label ??
                            (isEn
                              ? `Water balance RMSE (CONAGUA 2020–2023): ${String(simulation.vvuq.validation_error_rmse_or_mape.aquifer_2020_2023_rmse_hm3 ?? "2.228")} hm³/yr`
                              : `RMSE balance acuífero (CONAGUA 2020–2023): ${String(simulation.vvuq.validation_error_rmse_or_mape.aquifer_2020_2023_rmse_hm3 ?? "2.228")} hm³/año`),
                        )}
                      </p>
                      <p className="text-[9.5px] text-[var(--hig-ink-3)] leading-snug">
                        {isEn
                          ? "P10–P90 represents a 3-member parametric sensitivity band; distinct from the 90% INEGI EIC 2025 design-based CI."
                          : "P10–P90 refleja un rango de sensibilidad paramétrica (3 miembros), distinto al IC 90% muestral de INEGI EIC 2025."}
                      </p>
                      <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
                        <p className="text-[9.5px] text-[var(--hig-amber)] leading-snug flex-1">
                          {simulation.vvuq.legal_disclaimer}
                        </p>
                        {onOpenValidationReport && (
                          <button
                            type="button"
                            onClick={onOpenValidationReport}
                            className="shrink-0 rounded-full bg-[var(--hig-accent)]/15 px-2.5 py-0.5 text-[9.5px] font-semibold text-[var(--hig-accent)] hover:bg-[var(--hig-accent)]/25 cursor-pointer"
                          >
                            {isEn ? "Validation Report →" : "Informe validación →"}
                          </button>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              </>
            )}
          </>
          );
        })()}

        {/* Coupled OGC Physics Simulation Workers (X-05 Multi-Run History & Isochrone Origin Picker) */}
        {phase === "scenarios" && simulation && onRunPhysicsProcess && (
                  <div className="hig-content-group rounded-2xl p-3.5 space-y-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-semibold text-[var(--hig-cyan)]">
                        {isEn ? "OGC Physics Engines · Cloud Run Jobs" : "Motores Físicos OGC · Cloud Run Jobs"}
                      </span>
                      {physicsRuns.length > 0 && onClearPhysicsOverlay && (
                        <button
                          type="button"
                          onClick={onClearPhysicsOverlay}
                          className="flex items-center gap-1 rounded-full bg-[var(--hig-pill-bg)] px-2 py-0.5 text-[10px] text-[var(--hig-ink-2)] hover:text-[var(--hig-red)] cursor-pointer"
                        >
                          <Trash2 className="h-3 w-3" />
                          <span>{isEn ? "Clear all" : "Limpiar"}</span>
                        </button>
                      )}
                    </div>

                    <div className="space-y-1.5">
                      <button
                        type="button"
                        onClick={() => onRunPhysicsProcess("arroyo_flood_sfincs")}
                        disabled={physicsJobStatus?.status === "accepted" || physicsJobStatus?.status === "running"}
                        className="flex w-full items-center justify-between rounded-xl bg-[var(--hig-pill-bg)] px-2.5 py-2 text-left text-[11px] font-medium text-[var(--hig-ink)] hover:bg-[var(--hig-pill-hover)] disabled:opacity-50 transition-colors cursor-pointer"
                      >
                        <span className="flex items-center gap-2">
                          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#FF453A]/18 text-[var(--hig-red)]">
                            <Waves className="h-3.5 w-3.5" />
                          </span>
                          <span>{isEn ? "2D Arroyo Flood (SFINCS)" : "Inundación 2D Arroyos (SFINCS)"}</span>
                        </span>
                        <span className="font-mono-num text-[9.5px] text-[var(--hig-ink-3)]">COG + Vector</span>
                      </button>
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => onRunPhysicsProcess("network_isochrone_r5py")}
                          disabled={physicsJobStatus?.status === "accepted" || physicsJobStatus?.status === "running"}
                          className="flex flex-1 items-center justify-between rounded-xl bg-[var(--hig-pill-bg)] px-2.5 py-2 text-left text-[11px] font-medium text-[var(--hig-ink)] hover:bg-[var(--hig-pill-hover)] disabled:opacity-50 transition-colors cursor-pointer"
                        >
                          <span className="flex items-center gap-2">
                            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#0A84FF]/18 text-[var(--hig-accent)]">
                              <Route className="h-3.5 w-3.5" />
                            </span>
                            <span>{isEn ? "15-Min Isochrones (r5py)" : "Isócronas 15-Min (r5py)"}</span>
                          </span>
                        </button>
                        {onStartPickIsochroneOrigin && (
                          <button
                            type="button"
                            onClick={onStartPickIsochroneOrigin}
                            aria-pressed={pickIsochroneOriginMode}
                            className={`rounded-xl px-2.5 py-2 text-[10px] font-semibold cursor-pointer shrink-0 ${
                              pickIsochroneOriginMode
                                ? "bg-[#30D158] text-[#050507]"
                                : "bg-[var(--hig-accent)]/16 text-[var(--hig-accent)] hover:bg-[var(--hig-accent)]/25"
                            }`}
                          >
                            {isEn ? "Pick Origin" : "Elige origen"}
                          </button>
                        )}
                      </div>
                      <button
                        type="button"
                        onClick={() => onRunPhysicsProcess("water_network_wntr")}
                        disabled={physicsJobStatus?.status === "accepted" || physicsJobStatus?.status === "running"}
                        className="flex w-full items-center justify-between rounded-xl bg-[var(--hig-pill-bg)] px-2.5 py-2 text-left text-[11px] font-medium text-[var(--hig-ink)] hover:bg-[var(--hig-pill-hover)] disabled:opacity-50 transition-colors cursor-pointer"
                      >
                        <span className="flex items-center gap-2">
                          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#64D2FF]/18 text-[var(--hig-cyan)]">
                            <Droplets className="h-3.5 w-3.5" />
                          </span>
                          <span>{isEn ? "Water Supply & Purple-Line (WNTR)" : "Hidráulica Tandeo / Morada (WNTR)"}</span>
                        </span>
                        <span className="font-mono-num text-[9.5px] text-[var(--hig-ink-3)]">PDD 24h</span>
                      </button>
                    </div>

                    {physicsJobStatus && (
                      <div className="rounded-xl bg-[var(--hig-pill-bg)] p-2.5 text-[10.5px] space-y-1">
                        <div className="flex items-center justify-between">
                          <span className="flex items-center gap-1.5 font-semibold text-[var(--hig-ink)]">
                            {physicsJobStatus.status === "accepted" || physicsJobStatus.status === "running" ? (
                              <Loader2 className="h-3 w-3 animate-spin text-[var(--hig-accent)]" />
                            ) : (
                              <CheckCircle2 className="h-3 w-3 text-[var(--hig-green)]" />
                            )}
                            <span>{physicsJobStatus.processID}</span>
                          </span>
                          <span className="font-mono-num text-[9.5px] uppercase text-[var(--hig-cyan)]">
                            {physicsJobStatus.status} · {physicsJobStatus.execution_backend || "async"}
                          </span>
                        </div>
                        {physicsJobStatus.error && (
                          <p className="text-[10px] text-[var(--hig-red)]">{physicsJobStatus.error}</p>
                        )}
                      </div>
                    )}

                    {physicsRuns.length > 0 && (
                      <div className="space-y-1.5 pt-1">
                        <p className="text-[10px] font-semibold uppercase tracking-wide text-[var(--hig-ink-2)]">
                          {isEn ? `Run History (${physicsRuns.length})` : `Historial de Corridas (${physicsRuns.length})`}
                        </p>
                        {physicsRuns.map((run) => (
                          <div
                            key={run.jobId}
                            className="rounded-xl border border-[var(--hig-border)] bg-[var(--hig-pill-bg)] p-2.5 text-[10px] space-y-1.5"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-semibold text-[var(--hig-ink)] truncate">
                                {run.label} · {run.createdAt}
                              </span>
                              <div className="flex items-center gap-1 shrink-0">
                                {run.camera && onFocusPhysicsRun && (
                                  <button
                                    type="button"
                                    onClick={() => onFocusPhysicsRun(run)}
                                    className="rounded-full bg-[var(--hig-accent)]/15 px-2 py-0.5 text-[9.5px] font-semibold text-[var(--hig-accent)] cursor-pointer"
                                  >
                                    {isEn ? "View on map" : "Ver en mapa"}
                                  </button>
                                )}
                                {onTogglePhysicsRunVisible && (
                                  <button
                                    type="button"
                                    onClick={() => onTogglePhysicsRunVisible(run.jobId)}
                                    className="inline-flex items-center gap-1 rounded-full bg-black/[0.06] dark:bg-white/[0.08] px-2 py-0.5 text-[9.5px] font-medium text-[var(--hig-ink)] cursor-pointer"
                                  >
                                    {run.visible ? <Eye className="h-2.5 w-2.5" /> : <EyeOff className="h-2.5 w-2.5" />}
                                    <span>{run.visible ? (isEn ? "Hide" : "Ocultar") : isEn ? "Show" : "Mostrar"}</span>
                                  </button>
                                )}
                                {onRemovePhysicsRun && (
                                  <button
                                    type="button"
                                    aria-label={isEn ? "Remove run" : "Eliminar corrida"}
                                    onClick={() => onRemovePhysicsRun(run.jobId)}
                                    className="rounded-full px-1.5 py-0.5 text-[var(--hig-ink-3)] hover:text-[var(--hig-red)] cursor-pointer"
                                  >
                                    ✕
                                  </button>
                                )}
                              </div>
                            </div>
                            <div className="font-mono-num text-[var(--hig-ink-2)]">
                              {run.processId === "arroyo_flood_sfincs" && (
                                <p>
                                  {isEn ? "Exposed (>0.3m):" : "Expuestos (>0.3m):"}{" "}
                                  <strong className="text-[var(--hig-red)]">
                                    {fmtNumber(Number(run.result.summary.buildings_exposed_gt_03m || 0), language)}
                                  </strong>{" "}
                                  · P95: {String(run.result.summary.p95_depth_m ?? run.result.summary.max_depth_m)} m ·{" "}
                                  {isEn ? "Max" : "Máx"}: {String(run.result.summary.max_depth_m)} m
                                </p>
                              )}
                              {run.processId === "network_isochrone_r5py" && (
                                <p>
                                  {isEn ? "15m area:" : "Área 15m:"}{" "}
                                  <strong className="text-[var(--hig-accent)]">
                                    {String(run.result.summary.area_15m_ha)} ha
                                  </strong>{" "}
                                  · {isEn ? "Score:" : "Score:"} {String(run.result.summary.network_15m_score)} pts (Δ{" "}
                                  {String(run.result.summary.score_delta_network_vs_euclid)})
                                </p>
                              )}
                              {run.processId === "water_network_wntr" && (
                                <p>
                                  {isEn ? "Pressure:" : "Presión:"}{" "}
                                  <strong className="text-[var(--hig-cyan)]">
                                    {String(run.result.summary.baseline_mean_pressure_m)} →{" "}
                                    {String(run.result.summary.scenario_mean_pressure_m)} m
                                  </strong>{" "}
                                  · {isEn ? "Sectors ≥15m:" : "Sectores ≥15m:"}{" "}
                                  {String(run.result.summary.nodes_restored_above_15m)}
                                </p>
                              )}
                              {run.result.artifact_urls?.flood_depth_cog && (
                                <a
                                  href={run.result.artifact_urls.flood_depth_cog}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="mt-1 inline-flex items-center gap-1 text-[var(--hig-accent)] hover:underline"
                                >
                                  <span>COG GeoTIFF</span>
                                  <ExternalLink className="h-2.5 w-2.5" />
                                </a>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

        {/* PHASE 4: RECOMMENDATIONS */}
        {phase === "recommendations" && recommendations && (
          <>
            <div className="hig-content-group flex items-center justify-between rounded-2xl px-3.5 py-3">
              <div>
                <p className="text-[10.5px] text-[var(--hig-ink-2)]">
                  {isEn ? "Ontology v3 SDI-100 Index" : "Índice SDI-100 Ontología v3"}
                </p>
                <p className="font-mono-num text-[22px] font-semibold tracking-tight text-[var(--hig-green)]">
                  {recommendations.sdi_100.sdi_score_100}
                  <span className="text-[11px] font-normal text-[var(--hig-ink-3)]"> / 100</span>
                </p>
              </div>
              <button
                type="button"
                onClick={handleExportReport}
                className="hig-lift flex items-center gap-1.5 rounded-full bg-[var(--hig-accent)] hover:bg-[var(--hig-accent-hover)] px-3 py-1.5 text-[11px] font-semibold text-white transition-colors cursor-pointer"
              >
                <Download className="h-3.5 w-3.5" />
                <span>Dossier</span>
              </button>
            </div>

            {/* Priority Spatial Action Cards */}
            <div className="space-y-2">
              <p className="px-1 text-[11px] font-semibold text-[var(--hig-ink-2)]">
                {isEn ? "Priority Interventions" : "Intervenciones Prioritarias"}
              </p>
              {recommendations.priority_actions.map((act) => (
                <div
                  key={act.id}
                  className="hig-content-group rounded-2xl p-3 space-y-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="rounded-full bg-[#FF9F0A]/15 px-2 py-0.5 font-mono-num text-[9.5px] font-semibold text-[var(--hig-amber)]">
                      {act.priority}
                    </span>
                    <span className="font-mono-num text-[10px] text-[var(--hig-cyan)]">{act.metric_badge}</span>
                  </div>
                  <h4 className="text-[12.5px] font-semibold text-[var(--hig-ink)]">{act.title}</h4>
                  <p className="text-[11px] leading-snug text-[var(--hig-ink-2)]">{act.rationale}</p>
                  <button
                    type="button"
                    onClick={() => {
                      if (onFlyToAgebHighlight && act.ageb_cvegeo) {
                        onFlyToAgebHighlight(act.ageb_cvegeo, act.camera, act);
                      } else {
                        onFlyTo(act.camera);
                      }
                    }}
                    className="flex items-center gap-1.5 rounded-full bg-[#30D158]/15 px-3 py-1 text-[11px] font-semibold text-[var(--hig-green)] hover:bg-[#30D158]/25 transition-colors cursor-pointer"
                  >
                    <Navigation className="h-3 w-3" />
                    <span>{isEn ? "Fly to 3D Polygon" : "Volar al Polígono en 3D"}</span>
                  </button>
                </div>
              ))}
            </div>

            {/* 6 Ontology Decision Lenses */}
            <div className="space-y-2">
              <p className="px-1 text-[11px] font-semibold text-[var(--hig-ink-2)]">
                {isEn ? "6 Strategic Lenses (bcs2050_kg_v3)" : "6 Lentes Estratégicas (bcs2050_kg_v3)"}
              </p>
              <div className="hig-content-group rounded-2xl divide-y divide-[var(--hig-divider)] overflow-hidden">
                {recommendations.decision_lenses.map((lens) => (
                  <div key={lens.lens_id} className="px-3 py-2.5 flex items-center justify-between text-[11.5px]">
                    <span className="font-medium text-[var(--hig-ink)]">{lens.lens_name}</span>
                    <span
                      className={`font-mono-num font-semibold ${
                        lens.score_100 >= 72
                          ? "text-[var(--hig-green)]"
                          : lens.score_100 >= 48
                            ? "text-[var(--hig-amber)]"
                            : "text-[var(--hig-red)]"
                      }`}
                    >
                      {lens.score_100} ({VALIDATION_BADGE_LABELS[lens.verdict]?.[isEn ? "en" : "es"] || lens.verdict.replace("APROBADO", "FAVORABLE_ANALITICO")})
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {recommendations.contradictions.filter((c) => Boolean(c.message || c.description || c.title)).length > 0 && (
              <div className="rounded-2xl bg-[#FF453A]/12 p-3 ring-1 ring-[#FF453A]/30 space-y-1.5">
                <p className="flex items-center gap-1.5 text-[11px] font-semibold text-[var(--hig-red)]">
                  <ShieldAlert className="h-3.5 w-3.5" />
                  {isEn ? "Territorial Contradictions Detected" : "Contradicciones Territoriales Detectadas"}
                </p>
                {recommendations.contradictions
                  .map((c) => c.message || c.description || c.title || "")
                  .filter(Boolean)
                  .slice(0, 4)
                  .map((msg, idx) => (
                    <p key={idx} className="text-[10.5px] text-[var(--hig-ink-2)] leading-snug">
                      • {msg}
                    </p>
                  ))}
              </div>
            )}
          </>
        )}
      </div>
    </aside>
  );
};
