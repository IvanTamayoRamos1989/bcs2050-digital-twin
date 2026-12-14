import React, { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { TwinAPI } from "./api/client";
import { AnalyticsMap3D } from "./components/AnalyticsMap3D";
import { ChallengeLayerDock } from "./components/ChallengeLayerDock";
import { CitizenScorecardPanel } from "./components/CitizenScorecardPanel";
import { ParticipationPanel } from "./components/ParticipationPanel";
import { PhaseTelemetryPanel } from "./components/PhaseTelemetryPanel";
import { TerritorialFallback2D } from "./components/TerritorialFallback2D";
import { TopCommandBar } from "./components/TopCommandBar";
import { WebGLErrorBoundary, detectWebGLSupport } from "./components/WebGLErrorBoundary";
import {
  buildShareableUrl,
  deriveScopeFromCoords,
  parseUrlState,
} from "./utils/territorySync";
import { fmtNumber } from "./utils/formatters";

const ArchitectureModal = lazy(() =>
  import("./components/ArchitectureModal").then((m) => ({ default: m.ArchitectureModal })),
);
const CesiumGlobe3D = lazy(() =>
  import("./components/CesiumGlobe3D").then((m) => ({ default: m.CesiumGlobe3D })),
);
const StrategistChatDrawer = lazy(() =>
  import("./components/StrategistChatDrawer").then((m) => ({ default: m.StrategistChatDrawer })),
);
import type {
  ActionHighlightTarget,
  AerialTour,
  AgebMetricKey,
  AretianPhase,
  BasemapMode,
  BestPracticesResponse,
  CameraPreset,
  ChallengeId,
  ChatMapAction,
  CitizenPin,
  ClientConfigResponse,
  CorridorPreset,
  DecisionCaseRecord,
  EngineMode,
  GoalGapResponse,
  H3ResolutionMode,
  InspectResponse,
  LayerVisibility,
  LiveTelemetrySummary,
  OgcPhysicsJobStatus,
  OgcPhysicsProcessId,
  OverviewResponse,
  ParticipationCategoryMeta,
  PhysicsRunEntry,
  PmduConsultationPeriod,
  PriorityActionCard,
  RecommendationsResponse,
  ScenarioOptimizeResponse,
  SensorThingRecord,
  SimulationResponse,
  TrackedTarget,
  ValidationReportResponse,
  ViewMode,
} from "./types/twin";

const INITIAL_LAYERS: LayerVisibility = {
  h3Grid: true,
  buildings3d: true,
  agebs: false,
  zoning: false,
  aquifers: false,
  tandeo: false,
  powerGrid: true,
  services: false,
  transit: false,
  poer: false,
  anps: false,
  corridorArcs: false,
  plannedProjects: true,
  liveTelemetry: true,
  airTraffic: false,
  marineTraffic: false,
  citizenPins: true,
  waterNetworkLc: false,
  arroyosRivers: false,
  hazardAtlas: false,
  parksPublicSpace: false,
  landTenure: false,
  mobilityArterials: false,
  airportsPortsMarinas: false,
  coastalEcosystems: false,
  culturalHeritage: false,
  wasteManagement: false,
  topographyContours: true,
};

const isSmallViewport = () => typeof window !== "undefined" && window.innerWidth < 1600;

export const App: React.FC = () => {
  const initialUrl = useMemo(
    () => (typeof window !== "undefined" ? parseUrlState(window.location.search) : {}),
    [],
  );
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [liveTelemetry, setLiveTelemetry] = useState<LiveTelemetrySummary | null>(null);
  const [sensorThings, setSensorThings] = useState<SensorThingRecord[]>([]);
  const [phase, setPhase] = useState<AretianPhase>(() => initialUrl.phase || "diagnostics");
  const [viewMode, setViewMode] = useState<ViewMode>(() => initialUrl.mode || "technical");
  const [colorblindSafe, setColorblindSafe] = useState<boolean>(true);
  const [scopeId, setScopeId] = useState<string>(() => initialUrl.scope || "03");
  const [activeCitySlug, setActiveCitySlug] = useState<string>("");
  const [engineMode, setEngineMode] = useState<EngineMode>(() => initialUrl.engine || "deck3d");
  const [basemapMode, setBasemapMode] = useState<BasemapMode>(() => initialUrl.basemap || "obsidian");

  const [leftCollapsed, setLeftCollapsed] = useState<boolean>(isSmallViewport);
  const [rightCollapsed, setRightCollapsed] = useState<boolean>(isSmallViewport);
  const [archOpen, setArchOpen] = useState(false);
  const [archMounted, setArchMounted] = useState(false);
  const [archInitialSection, setArchInitialSection] = useState<"governance" | "cad">("governance");
  const [chatOpen, setChatOpen] = useState(false);
  const [chatMounted, setChatMounted] = useState(false);
  const [language, setLanguage] = useState<"es" | "en">(() => {
    if (initialUrl.lang) return initialUrl.lang;
    try {
      const saved = window.localStorage.getItem("bcs2050_lang");
      if (saved === "es" || saved === "en") return saved;
    } catch {
      // ignore storage failure
    }
    return "es";
  });
  const [theme, setTheme] = useState<"dark" | "light">("light");
  const [reduceTransparency, setReduceTransparency] = useState<boolean>(false);
  const [largeText, setLargeText] = useState<boolean>(false);
  const [statusToast, setStatusToast] = useState<string | null>(null);
  const toastTimerRef = useRef<number | null>(null);
  const [clientConfig, setClientConfig] = useState<ClientConfigResponse>({
    google_maps_api_key: (import.meta.env.VITE_GOOGLE_MAPS_API_KEY || "").trim(),
    cesium_ion_token: (import.meta.env.VITE_CESIUM_ION_TOKEN || "").trim(),
    maptiler_key: (import.meta.env.VITE_MAPTILER_KEY || "").trim(),
  });

  // Moderated Citizen Participation PMDU State
  const [participationOpen, setParticipationOpen] = useState(false);
  const [pinPlacementMode, setPinPlacementMode] = useState(false);
  const [pendingPinCoords, setPendingPinCoords] = useState<{ lon: number; lat: number } | null>(null);
  const [citizenPins, setCitizenPins] = useState<CitizenPin[]>([]);
  const [sessionSubmittedPins, setSessionSubmittedPins] = useState<CitizenPin[]>([]);
  const [pmduPeriods, setPmduPeriods] = useState<PmduConsultationPeriod[]>([]);
  const [participationCategories, setParticipationCategories] = useState<ParticipationCategoryMeta[]>([]);

  const [activeChallenge, setActiveChallenge] = useState<ChallengeId>("urban_form_15m");
  const [activeMetric, setActiveMetric] = useState<AgebMetricKey>(() => initialUrl.metric || "city_science_index");
  const [layers, setLayers] = useState<LayerVisibility>(() => {
    if (!initialUrl.layers || initialUrl.layers.length === 0) return INITIAL_LAYERS;
    const next = { ...INITIAL_LAYERS };
    (Object.keys(next) as (keyof LayerVisibility)[]).forEach((k) => {
      next[k] = initialUrl.layers!.includes(k);
    });
    return next;
  });
  const [extrusionScale, setExtrusionScale] = useState<number>(1.0);
  const [agebs3dMode, setAgebs3dMode] = useState<boolean>(false);
  const [h3Resolution, setH3Resolution] = useState<H3ResolutionMode>("auto");
  const [h3Extruded, setH3Extruded] = useState<boolean>(true);
  const [activeH3Resolution, setActiveH3Resolution] = useState<number>(6);
  const [h3Stats, setH3Stats] = useState<{ count: number; hexAreaKm2: number; hexEdgeKm: number } | null>(null);
  const [h3Loading, setH3Loading] = useState<boolean>(false);
  const [selectedH3Index, setSelectedH3Index] = useState<string | null>(null);
  const [trackedTarget, setTrackedTarget] = useState<TrackedTarget | null>(null);
  const [terrain3dEnabled, setTerrain3dEnabled] = useState<boolean>(true);
  const [terrainExaggeration, setTerrainExaggeration] = useState<number>(1.5);

  const [cameraTarget, setCameraTarget] = useState<CameraPreset | null>(() => initialUrl.camera || null);
  const [inspection, setInspection] = useState<InspectResponse | null>(null);
  const selectedAgebId =
    inspection?.ageb && typeof inspection.ageb.cvegeo_ageb === "string"
      ? inspection.ageb.cvegeo_ageb
      : null;
  const [siteDrawerOpen, setSiteDrawerOpen] = useState<boolean>(false);

  // Phase 2: Goals
  const [goalTargets, setGoalTargets] = useState({
    target_city15_score: 88,
    target_infill_share_pct: 68,
    target_ptar_reuse_pct: 72,
    target_rooftop_solar_pct: 38,
    target_suds_coverage_pct: 85,
  });
  const [goalGap, setGoalGap] = useState<GoalGapResponse | null>(null);

  // Phase 3: Scenarios (Best-Practice Playbooks & Data Bounds) — Nivel A #7: default to BAU_TENDENCIAL
  const [scenarioName, setScenarioName] = useState<string>(() => initialUrl.scenario || "BAU_TENDENCIAL");
  const [activePlaybookId, setActivePlaybookId] = useState<string | null>(null);
  const [enforceDataLimits, setEnforceDataLimits] = useState<boolean>(true);
  const [bestPractices, setBestPractices] = useState<BestPracticesResponse | null>(null);
  const [pinnedScenario, setPinnedScenario] = useState<{
    label: string;
    scopeId: string;
    targetYear: number;
    simulation: SimulationResponse;
  } | null>(null);
  const [targetYear, setTargetYear] = useState<number>(() => initialUrl.year || 2050);
  const [customLevers, setCustomLevers] = useState<Record<string, number>>({});
  const [simulation, setSimulation] = useState<SimulationResponse | null>(null);
  const [previousScenarioSnapshot, setPreviousScenarioSnapshot] = useState<{
    label: string;
    sdi_score_100: number;
    aquifer_effective_balance_hm3_yr: number;
    sibcs_reserve_margin_pct: number;
  } | null>(null);
  const [simLoading, setSimLoading] = useState<boolean>(false);
  const [simProgressPct, setSimProgressPct] = useState<number>(0);
  const [paretoResult, setParetoResult] = useState<ScenarioOptimizeResponse | null>(null);
  const [optimizing, setOptimizing] = useState<boolean>(false);
  const [scenarioImpactMap, setScenarioImpactMap] = useState<boolean>(true);

  // Phase 4: Recommendations
  const [recommendations, setRecommendations] = useState<RecommendationsResponse | null>(null);

  // Aerial Fly-through Tours & AEC/BIM Viewport State
  const [tours, setTours] = useState<AerialTour[]>([]);
  const [corridors, setCorridors] = useState<Record<string, CorridorPreset>>({});
  const [activeTourId, setActiveTourId] = useState<string | null>(null);
  const [viewportBbox, setViewportBbox] = useState<[number, number, number, number] | null>(null);
  const [viewportZoom, setViewportZoom] = useState<number>(6.4);

  // Coupled Physics Workers (OGC API - Processes -> Cloud Run Jobs, X-05 multi-run history)
  const [physicsJobStatus, setPhysicsJobStatus] = useState<OgcPhysicsJobStatus | null>(null);
  const [physicsRuns, setPhysicsRuns] = useState<PhysicsRunEntry[]>([]);
  const [pickIsochroneOriginMode, setPickIsochroneOriginMode] = useState<boolean>(false);
  const [aiMapHighlight, setAiMapHighlight] = useState<ChatMapAction | null>(null);
  const [highlightedAgebCvegeo, setHighlightedAgebCvegeo] = useState<string | null>(null);
  const [actionHighlight, setActionHighlight] = useState<ActionHighlightTarget | null>(null);
  const [welcomeOpen, setWelcomeOpen] = useState<boolean>(() => {
    if (typeof window === "undefined") return false;
    if (initialUrl.scope || initialUrl.camera) return false;
    try {
      return window.localStorage.getItem("bcs2050_welcomed") !== "1";
    } catch {
      return false;
    }
  });
  const [shortcutsOpen, setShortcutsOpen] = useState<boolean>(false);
  const [compareAbOpen, setCompareAbOpen] = useState<boolean>(false);
  const [webglEnabled, setWebglEnabled] = useState<boolean>(() => detectWebGLSupport());
  const [validationOpen, setValidationOpen] = useState<boolean>(false);
  const [validationReport, setValidationReport] = useState<ValidationReportResponse | null>(null);
  const [casesOpen, setCasesOpen] = useState<boolean>(false);
  const [decisionCases, setDecisionCases] = useState<DecisionCaseRecord[]>([]);
  const [caseSaving, setCaseSaving] = useState<boolean>(false);
  const [caseTitleInput, setCaseTitleInput] = useState<string>("");
  const [toastAction, setToastAction] = useState<{ label: string; fn: () => void } | null>(null);

  const physicsRunTokenRef = useRef<number>(0);
  const simReqSeqRef = useRef<number>(0);
  const inspectReqSeqRef = useRef<number>(0);
  const preChatLayersRef = useRef<LayerVisibility | null>(null);
  const agebHighlightTimerRef = useRef<number | null>(null);
  const simCacheRef = useRef<Map<string, SimulationResponse>>(new Map());
  const simAbortRef = useRef<AbortController | null>(null);
  const currentCamRef = useRef<CameraPreset>(
    initialUrl.camera || { lon: -111.75, lat: 25.35, zoom: 6.4, pitch: 44, bearing: -14 },
  );

  useEffect(() => {
    document.documentElement.lang = language;
    try {
      window.localStorage.setItem("bcs2050_lang", language);
    } catch {
      // ignore storage quota errors
    }
  }, [language]);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.documentElement.classList.toggle("dark", theme === "dark");
  }, [theme]);

  useEffect(() => {
    document.documentElement.classList.toggle("hig-reduce-transparency", reduceTransparency);
  }, [reduceTransparency]);

  useEffect(() => {
    document.documentElement.classList.toggle("hig-text-large", largeText);
  }, [largeText]);

  const showToast = useCallback((msg: string, action?: { label: string; fn: () => void }) => {
    setStatusToast(msg);
    setToastAction(action || null);
    if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    toastTimerRef.current = window.setTimeout(() => {
      setStatusToast(null);
      setToastAction(null);
    }, action ? 4800 : 3000);
  }, []);

  const clearSelectionState = useCallback((clearPareto = false) => {
    setInspection(null);
    setSiteDrawerOpen(false);
    setSelectedH3Index(null);
    setTrackedTarget(null);
    setHighlightedAgebCvegeo(null);
    setActionHighlight(null);
    if (clearPareto) setParetoResult(null);
  }, []);

  const clearAiOverlay = useCallback(() => {
    setAiMapHighlight(null);
    if (preChatLayersRef.current) {
      setLayers(preChatLayersRef.current);
      preChatLayersRef.current = null;
    }
  }, []);

  useEffect(() => {
    return () => {
      if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
      if (agebHighlightTimerRef.current) window.clearTimeout(agebHighlightTimerRef.current);
    };
  }, []);

  const refreshParticipationPins = useCallback(() => {
    TwinAPI.getParticipationPins()
      .then((res) => {
        setCitizenPins(res.pins || []);
        setPmduPeriods(res.pmdu_periods || []);
        setParticipationCategories(res.categories || []);
      })
      .catch(() => {});
  }, []);

  const handleRunPhysicsProcess = useCallback(
    async (processId: OgcPhysicsProcessId, customInputs?: Record<string, unknown>) => {
      const token = ++physicsRunTokenRef.current;
      const defaultCity =
        activeCitySlug && ["cabo_san_lucas", "san_jose_del_cabo", "la_paz", "loreto"].includes(activeCitySlug)
          ? activeCitySlug
          : scopeId === "03008"
            ? "cabo_san_lucas"
            : scopeId === "03009"
              ? "loreto"
              : "la_paz";

      const defaultInputs: Record<string, unknown> =
        processId === "arroyo_flood_sfincs"
          ? {
              city_slug: activeCitySlug || (scopeId === "03008" ? "cabo_san_lucas" : defaultCity),
              return_period_yr: 100,
              suds_coverage_pct: customLevers.suds_coverage_pct ?? simulation?.levers.suds_coverage_pct ?? 20,
              slr_m: 0.25,
            }
          : processId === "network_isochrone_r5py"
            ? { city_slug: defaultCity, walk_speed_kmh: 4.5, max_minutes: 15, include_transit: true }
            : {
                pilot_id: scopeId === "03008" ? "los_cabos_desal" : "la_paz_tandeo",
                ptar_reuse_pct: customLevers.ptar_reuse_target_pct ?? simulation?.levers.ptar_reuse_target_pct ?? 65,
                desal_added_lps: customLevers.desalination_added_lps ?? simulation?.levers.desalination_added_lps ?? 150,
                leak_reduction_pct: 14,
              };

      const inputs = customInputs || defaultInputs;
      const runOrigin: [number, number] | null =
        typeof inputs.origin_lon === "number" && typeof inputs.origin_lat === "number"
          ? [inputs.origin_lon, inputs.origin_lat]
          : null;
      const procLabelMap: Record<OgcPhysicsProcessId, string> = {
        arroyo_flood_sfincs: "SFINCS",
        network_isochrone_r5py: language === "en" ? "r5py Isochrones" : "Isócronas r5py",
        water_network_wntr: "WNTR",
      };
      setPhysicsJobStatus({ jobID: "dispatching...", processID: processId, status: "accepted" });
      try {
        const launch = await TwinAPI.executeOgcProcessAsync(processId, inputs);
        if (physicsRunTokenRef.current !== token) return;
        setPhysicsJobStatus(launch);

        for (let attempt = 0; attempt < 50; attempt += 1) {
          await new Promise((r) => window.setTimeout(r, 1200));
          if (physicsRunTokenRef.current !== token) return;
          const st = await TwinAPI.getOgcJobStatus(launch.jobID);
          if (physicsRunTokenRef.current !== token) return;
          setPhysicsJobStatus(st);
          if (st.status === "successful") {
            const res = await TwinAPI.getOgcJobResults(launch.jobID);
            if (physicsRunTokenRef.current !== token) return;
            const entry: PhysicsRunEntry = {
              jobId: launch.jobID,
              processId,
              label: `${procLabelMap[processId]} · ${String(inputs.city_slug || inputs.pilot_id || scopeId)}`,
              visible: true,
              createdAt: new Date().toLocaleTimeString(language === "en" ? "en-US" : "es-MX", {
                hour: "2-digit",
                minute: "2-digit",
              }),
              origin: runOrigin,
              result: res,
              camera: res.camera,
            };
            // X-05: Keep prior runs visible simultaneously and NEVER move camera automatically
            setPhysicsRuns((prev) => [entry, ...prev.filter((r) => r.jobId !== launch.jobID)].slice(0, 8));
            showToast(
              language === "en"
                ? `${entry.label} added to map`
                : `${entry.label} agregado al mapa`,
            );
            return;
          }
          if (st.status === "failed") {
            return;
          }
        }
        setPhysicsJobStatus((prev) =>
          prev
            ? {
                ...prev,
                status: "failed",
                error:
                  language === "en"
                    ? "Timed out polling Cloud Run Job."
                    : "Tiempo de espera agotado consultando Cloud Run Job.",
              }
            : prev,
        );
      } catch (err) {
        if (physicsRunTokenRef.current !== token) return;
        setPhysicsJobStatus({
          jobID: "error",
          processID: processId,
          status: "failed",
          error: err instanceof Error ? err.message : String(err),
        });
      }
    },
    [activeCitySlug, customLevers, language, scopeId, showToast, simulation],
  );

  // Initial Overview Load, Participation Pins & Live Telemetry Polling
  useEffect(() => {
    TwinAPI.getOverview()
      .then((res) => {
        setOverview(res);
      })
      .catch((err) => console.warn("Overview fetch error:", err));
    TwinAPI.getClientConfig()
      .then((cfg) => {
        if (cfg.redacted) return;
        setClientConfig((prev) => ({
          google_maps_api_key: cfg.google_maps_api_key || prev.google_maps_api_key,
          cesium_ion_token: cfg.cesium_ion_token || prev.cesium_ion_token,
          maptiler_key: cfg.maptiler_key || prev.maptiler_key,
        }));
      })
      .catch((err) => console.warn("Client config fetch error:", err));
    TwinAPI.getTours()
      .then((res) => {
        setTours(res.tours || []);
        setCorridors(res.corridors || {});
      })
      .catch((err) => console.warn("Tours fetch error:", err));
    refreshParticipationPins();
    const fetchLiveSummary = () => {
      TwinAPI.getLiveTelemetry()
        .then(setLiveTelemetry)
        .catch((err) => console.warn("Live telemetry fetch error:", err));
    };
    const fetchSensors = () => {
      TwinAPI.getSensorThings()
        .then((res) => setSensorThings(res.value || []))
        .catch((err) => console.warn("SensorThings fetch error:", err));
    };
    fetchLiveSummary();
    fetchSensors();
    const timer = window.setInterval(fetchLiveSummary, 15000);
    const sensorTimer = window.setInterval(fetchSensors, 60000);
    return () => {
      window.clearInterval(timer);
      window.clearInterval(sensorTimer);
    };
  }, [refreshParticipationPins]);

  // Refresh Goal Gap when scope, goalTargets, or language change
  useEffect(() => {
    if (phase !== "goals") return;
    const t = window.setTimeout(() => {
      TwinAPI.computeGoalGap({ scope_id: scopeId, ...goalTargets, language })
        .then(setGoalGap)
        .catch((err) => console.warn("Goal gap compute error:", err));
    }, 120);
    return () => window.clearTimeout(t);
  }, [phase, scopeId, goalTargets, language]);

  // Fetch Best-Practice Playbooks & scope data bounds when scope or language changes
  useEffect(() => {
    setParetoResult(null);
    const ctrl = new AbortController();
    TwinAPI.getBestPracticePlaybooks(scopeId, language, ctrl.signal)
      .then((res) => {
        if (!ctrl.signal.aborted) setBestPractices(res);
      })
      .catch((err) => {
        if (!ctrl.signal.aborted) console.warn("Best practices fetch error:", err);
      });
    return () => ctrl.abort();
  }, [scopeId, language]);

  // Refresh Scenario Simulation with cache + progress + Cancel (X-02, X-15)
  const handleCancelSimulation = useCallback(() => {
    if (simAbortRef.current) {
      simAbortRef.current.abort();
      simAbortRef.current = null;
    }
    setSimLoading(false);
    setSimProgressPct(0);
    showToast(language === "en" ? "Simulation cancelled" : "Simulación cancelada");
  }, [language, showToast]);

  useEffect(() => {
    const leversKey = Object.keys(customLevers).length
      ? JSON.stringify(
          Object.keys(customLevers)
            .sort()
            .reduce<Record<string, number>>((acc, k) => {
              acc[k] = customLevers[k];
              return acc;
            }, {}),
        )
      : "";
    const cacheKey = [
      scopeId,
      scenarioName,
      targetYear,
      enforceDataLimits ? "1" : "0",
      activePlaybookId || "",
      leversKey,
      language,
    ].join("|");

    const hit = simCacheRef.current.get(cacheKey);
    if (hit) {
      setSimulation((prev) => {
        if (prev && prev.scenario_meta.title !== hit.scenario_meta.title) {
          setPreviousScenarioSnapshot({
            label: prev.scenario_meta.title,
            sdi_score_100: prev.active_year_snapshot.sdi_score_100,
            aquifer_effective_balance_hm3_yr: prev.active_year_snapshot.aquifer_effective_balance_hm3_yr,
            sibcs_reserve_margin_pct: prev.active_year_snapshot.sibcs_reserve_margin_pct,
          });
        }
        return hit;
      });
      setSimLoading(false);
      setSimProgressPct(100);
      return;
    }

    if (simAbortRef.current) simAbortRef.current.abort();
    const ctrl = new AbortController();
    simAbortRef.current = ctrl;
    const seq = ++simReqSeqRef.current;
    setSimLoading(true);
    setSimProgressPct(16);

    const progressTimer = window.setInterval(() => {
      setSimProgressPct((pct) => (pct < 90 ? Math.min(92, pct + 9) : pct));
    }, 180);

    const t = window.setTimeout(() => {
      TwinAPI.simulate(
        {
          scope_id: scopeId,
          scenario_name: scenarioName,
          target_year: targetYear,
          custom_levers: Object.keys(customLevers).length > 0 ? customLevers : null,
          enforce_data_limits: enforceDataLimits,
          playbook_id: activePlaybookId,
          language,
        },
        ctrl.signal,
      )
        .then((res) => {
          if (ctrl.signal.aborted || seq !== simReqSeqRef.current) return;
          simCacheRef.current.set(cacheKey, res);
          setSimulation((prev) => {
            if (prev && prev.scenario_meta.title !== res.scenario_meta.title) {
              setPreviousScenarioSnapshot({
                label: prev.scenario_meta.title,
                sdi_score_100: prev.active_year_snapshot.sdi_score_100,
                aquifer_effective_balance_hm3_yr: prev.active_year_snapshot.aquifer_effective_balance_hm3_yr,
                sibcs_reserve_margin_pct: prev.active_year_snapshot.sibcs_reserve_margin_pct,
              });
            }
            return res;
          });
          setSimProgressPct(100);
        })
        .catch((err) => {
          if (!ctrl.signal.aborted && seq === simReqSeqRef.current) console.warn("Simulation error:", err);
        })
        .finally(() => {
          window.clearInterval(progressTimer);
          if (!ctrl.signal.aborted && seq === simReqSeqRef.current) setSimLoading(false);
        });
    }, 80);
    return () => {
      window.clearTimeout(t);
      window.clearInterval(progressTimer);
      ctrl.abort();
    };
  }, [scopeId, scenarioName, targetYear, customLevers, enforceDataLimits, activePlaybookId, language]);

  // Refresh Recommendations when scope or language changes
  useEffect(() => {
    const ctrl = new AbortController();
    TwinAPI.getRecommendations(scopeId, language, ctrl.signal)
      .then((res) => {
        if (!ctrl.signal.aborted) setRecommendations(res);
      })
      .catch((err) => {
        if (!ctrl.signal.aborted) console.warn("Recommendations error:", err);
      });
    return () => ctrl.abort();
  }, [scopeId, language]);

  // X-01: Single Atomic Territory Navigation Transaction (camera + scopeId + city + selection)
  const navigateToLocation = useCallback(
    (opts: {
      cam?: CameraPreset | null;
      scopeId?: string;
      citySlug?: string;
      preserveSelection?: boolean;
      stopTour?: boolean;
      trackedTarget?: TrackedTarget | null;
      toastMsg?: string;
    }) => {
      if (opts.stopTour !== false) {
        setActiveTourId(null);
      }
      if (!opts.preserveSelection) {
        clearSelectionState(true);
      }
      const resolvedScope =
        opts.scopeId ??
        (opts.cam
          ? deriveScopeFromCoords(opts.cam.lon, opts.cam.lat, opts.cam.zoom, scopeId)
          : scopeId);
      setScopeId(resolvedScope);
      setActiveCitySlug(opts.citySlug ?? "");
      if (opts.trackedTarget !== undefined) {
        setTrackedTarget(opts.trackedTarget);
        if (opts.trackedTarget) setSiteDrawerOpen(true);
      }
      if (opts.cam) {
        currentCamRef.current = { ...opts.cam };
        setCameraTarget({ ...opts.cam });
      }
      if (opts.toastMsg) showToast(opts.toastMsg);
    },
    [clearSelectionState, scopeId, showToast],
  );

  const handlePhaseChange = useCallback((nextPhase: AretianPhase) => {
    setPhase(nextPhase);
    // X-03: Collapse site drawer when switching analysis phase so tab KPIs show in first viewport
    setSiteDrawerOpen(false);
    setRightCollapsed(false);
    if (typeof window !== "undefined" && window.innerWidth < 1600) {
      setLeftCollapsed(true);
      setChatOpen(false);
    }
  }, []);

  const handleScopeChange = useCallback(
    (newScope: string, cam?: CameraPreset) => {
      let targetCam = cam;
      if (!targetCam && overview) {
        const corMap: Record<string, CameraPreset | undefined> = {
          "CORR-SUR-CABOS": overview.municipalities["03008"]?.camera,
          "CORR-CENTRO-LA-PAZ": overview.municipalities["03003"]?.camera,
          "CORR-VALLE-COMONDU": overview.municipalities["03001"]?.camera,
          "CORR-NORTE-LORETO-MULEGE": overview.municipalities["03009"]?.camera,
        };
        targetCam = corMap[newScope] || overview.municipalities[newScope]?.camera;
      }
      navigateToLocation({
        cam: targetCam || undefined,
        scopeId: newScope,
        citySlug: "",
      });
    },
    [navigateToLocation, overview],
  );

  const handleCityJump = useCallback(
    (citySlug: string) => {
      if (!citySlug || !overview?.cities[citySlug]) {
        navigateToLocation({ citySlug: "" });
        return;
      }
      const city = overview.cities[citySlug];
      navigateToLocation({
        cam: city.camera,
        scopeId: city.municipality_code,
        citySlug,
        toastMsg: `${city.name} · ${fmtNumber(city.buildings_count, language)} ${language === "en" ? "3D buildings" : "edificios 3D"}`,
      });
    },
    [language, navigateToLocation, overview],
  );

  const handleToggleLayer = useCallback((k: keyof LayerVisibility) => {
    setLayers((prev) => ({ ...prev, [k]: !prev[k] }));
  }, []);

  const handleInspectLocation = useCallback(
    (
      lon: number,
      lat: number,
      buildingPk?: number | null,
      agebCvegeo?: string | null,
      terrainElevM?: number | null,
      preserveTrackedTarget = false,
    ) => {
      if (!preserveTrackedTarget) {
        setTrackedTarget(null);
      }
      const seq = ++inspectReqSeqRef.current;
      TwinAPI.inspect({ lon, lat, building_pk: buildingPk, ageb_cvegeo: agebCvegeo })
        .then((res) => {
          if (seq !== inspectReqSeqRef.current) return;
          const resolvedElev =
            terrainElevM != null
              ? Math.round(terrainElevM)
              : typeof res.building?.ground_elev_m === "number"
                ? Math.round(res.building.ground_elev_m)
                : null;
          setInspection({ ...res, terrain_elevation_m: resolvedElev });
          setSiteDrawerOpen(true);
          setRightCollapsed(false);
          if (typeof window !== "undefined" && window.innerWidth < 1600) {
            setLeftCollapsed(true);
            setChatOpen(false);
          }
        })
        .catch((err) => {
          console.warn("Inspect failed:", err);
        });
    },
    [],
  );

  const handleSelectScenario = useCallback(
    (name: string) => {
      setActivePlaybookId(null);
      setScenarioName(name);
      setCustomLevers({});
      const titleMap: Record<string, string> = {
        BAU_TENDENCIAL: language === "en" ? "BAU Baseline" : "BAU Tendencial",
        COMPACT_SUSTAINABLE_2050: language === "en" ? "Compact 15-Min 2050" : "Compacta 15-Min 2050",
        HIGH_GROWTH_TOURISM_STRESS: language === "en" ? "Tourism Stress" : "Aceleración Turística",
        CLIMATE_SHOCK_IPCC_SSP585: language === "en" ? "IPCC SSP5-8.5 Shock" : "Choque Climático IPCC",
      };
      showToast(`${language === "en" ? "Scenario active" : "Escenario activo"}: ${titleMap[name] || name}`);
    },
    [language, showToast],
  );

  const handleSelectPlaybook = useCallback(
    (playbookId: string) => {
      const pb = bestPractices?.playbooks.find((p) => p.id === playbookId);
      setActivePlaybookId(playbookId);
      if (pb?.base_scenario_name) {
        setScenarioName(pb.base_scenario_name);
      }
      setCustomLevers({});
      if (pb) {
        showToast(`${pb.title} · ${pb.benchmark_cities}`);
      }
    },
    [bestPractices, showToast],
  );

  const handlePinScenario = useCallback(() => {
    if (!simulation) return;
    setPinnedScenario({
      label: simulation.scenario_meta.title,
      scopeId,
      targetYear,
      simulation,
    });
    showToast(
      language === "en"
        ? `Pinned Scenario A: ${simulation.scenario_meta.title}`
        : `Escenario A fijado: ${simulation.scenario_meta.title}`,
    );
  }, [language, scopeId, showToast, simulation, targetYear]);

  const handleRunOptimize = useCallback(
    async (
      objective: "balanced_sdi" | "max_water" | "low_capex",
      overrideScopeId?: string,
    ) => {
      const targetScope = overrideScopeId || scopeId;
      setOptimizing(true);
      try {
        const res = await TwinAPI.optimizeScenarios({
          scope_id: targetScope,
          objective,
          language,
        });
        setParetoResult(res);
        setActivePlaybookId(null);
        setScenarioName("COMPACT_SUSTAINABLE_2050");
        setEnforceDataLimits(true);
        setCustomLevers(res.recommended_levers);
        const picked =
          res.pareto_options.find((p) => p.objective === res.selected_objective) || res.pareto_options[0];
        if (picked) {
          showToast(
            `${picked.title} · SDI ${picked.sdi_score_2050} · ${picked.scenario_capex_25yr_mdp.toLocaleString()} MDP`,
          );
        }
      } catch (err) {
        console.warn("Scenario optimize error:", err);
        showToast(language === "en" ? "Optimization failed" : "Error al optimizar escenario");
      } finally {
        setOptimizing(false);
      }
    },
    [language, scopeId, showToast],
  );

  const handleSelectParetoOption = useCallback(
    (objective: "balanced_sdi" | "max_water" | "low_capex") => {
      const opt = paretoResult?.pareto_options.find((p) => p.objective === objective);
      if (!opt) return;
      setParetoResult((prev) => (prev ? { ...prev, selected_objective: objective } : prev));
      setActivePlaybookId(null);
      setScenarioName("COMPACT_SUSTAINABLE_2050");
      setTargetYear(2050);
      setEnforceDataLimits(true);
      setCustomLevers(opt.levers);
      showToast(`${opt.title} · SDI ${opt.sdi_score_2050}`);
    },
    [paretoResult, showToast],
  );

  const handleSyncPlaybookLayers = useCallback(
    (layerKeys: string[]) => {
      setLayers((prev) => {
        const next = { ...prev };
        for (const k of layerKeys) {
          if (k in next) next[k as keyof LayerVisibility] = true;
        }
        return next;
      });
      showToast(
        language === "en"
          ? `3D map synced (${layerKeys.length} benchmark layers)`
          : `Mapa 3D sincronizado (${layerKeys.length} capas)`,
      );
    },
    [language, showToast],
  );

  const handleExportScenarioBrief = useCallback(
    async (format: "markdown" | "json") => {
      try {
        const { filename, bytes } = await TwinAPI.exportScenarioBrief({
          scope_id: scopeId,
          scenario_name: scenarioName,
          target_year: targetYear,
          custom_levers: Object.keys(customLevers).length > 0 ? customLevers : null,
          enforce_data_limits: enforceDataLimits,
          playbook_id: activePlaybookId,
          format,
          language,
        });
        const kb = (bytes / 1024).toFixed(1);
        showToast(
          language === "en"
            ? `Downloaded ${filename} (${kb} KB)`
            : `Descargado: ${filename} (${kb} KB)`,
        );
      } catch (err) {
        console.warn("Export scenario brief failed:", err);
        showToast(language === "en" ? "Export failed" : "Error al exportar resumen");
      }
    },
    [activePlaybookId, customLevers, enforceDataLimits, language, scenarioName, scopeId, showToast, targetYear],
  );

  const handleApplyOptimalLevers = useCallback(
    (levers: Record<string, number>) => {
      setActivePlaybookId(null);
      setScenarioName("COMPACT_SUSTAINABLE_2050");
      setCustomLevers(levers);
      setPhase("scenarios");
      showToast(language === "en" ? "Optimal 2050 levers loaded" : "Palancas óptimas 2050 cargadas");
    },
    [language, showToast],
  );

  const handleFlyToAgebHighlight = useCallback(
    (agebCvegeo: string, cam: CameraPreset, card?: PriorityActionCard) => {
      const targetScope = deriveScopeFromCoords(cam.lon, cam.lat, cam.zoom, scopeId);
      navigateToLocation({
        cam,
        scopeId: targetScope,
        preserveSelection: true,
        toastMsg:
          language === "en"
            ? `Focused: AGEB ${agebCvegeo.slice(-4)} · ${card?.municipality || ""}`
            : `Enfocado: AGEB ${agebCvegeo.slice(-4)} · ${card?.municipality || ""}`,
      });
      setHighlightedAgebCvegeo(agebCvegeo);
      if (card) {
        setActionHighlight({
          id: card.id,
          agebCvegeo,
          title: card.title,
          municipality: card.municipality,
          population2025: card.population_2025 ?? 0,
          buildings3dCount: card.buildings_3d_count ?? 0,
          camera: cam,
          nearestHealth: card.nearest_health ?? null,
          nearestTransit: card.nearest_transit ?? null,
          expiresAt: Date.now() + 8000,
        });
      }
      if (agebHighlightTimerRef.current) window.clearTimeout(agebHighlightTimerRef.current);
      agebHighlightTimerRef.current = window.setTimeout(() => {
        setHighlightedAgebCvegeo(null);
        setActionHighlight(null);
      }, 8000);
      handleInspectLocation(cam.lon, cam.lat, null, agebCvegeo);
    },
    [handleInspectLocation, language, navigateToLocation, scopeId],
  );

  const handleApplyMapAction = useCallback(
    (action: ChatMapAction) => {
      if (action.clear_highlight) {
        clearAiOverlay();
        if (action.fly_to) setCameraTarget({ ...action.fly_to });
        showToast(language === "en" ? "Map highlight cleared" : "Filtro de mapa limpiado");
        return;
      }

      if (action.clear_previous_layers) {
        clearAiOverlay();
        showToast(action.title || (language === "en" ? "Previous layers cleared" : "Capas previas retiradas"));
        return;
      }

      if (preChatLayersRef.current === null) {
        preChatLayersRef.current = { ...layers };
      }

      if ((action.layers_to_enable && action.layers_to_enable.length > 0) || (action.layers_to_disable && action.layers_to_disable.length > 0)) {
        setLayers((prev) => {
          const next = { ...prev };
          for (const k of action.layers_to_disable || []) {
            if (k in next) next[k] = false;
          }
          for (const k of action.layers_to_enable || []) {
            if (k in next) next[k] = true;
          }
          return next;
        });
      }
      if (action.active_challenge) setActiveChallenge(action.active_challenge);
      if (action.active_metric) setActiveMetric(action.active_metric);
      if (typeof action.agebs_3d_mode === "boolean") setAgebs3dMode(action.agebs_3d_mode);
      if (typeof action.h3_resolution === "number" && [5, 6, 7, 8, 9].includes(action.h3_resolution)) {
        setH3Resolution(action.h3_resolution as H3ResolutionMode);
      }
      if (typeof action.terrain_3d_enabled === "boolean") setTerrain3dEnabled(action.terrain_3d_enabled);
      if (typeof action.terrain_exaggeration === "number") setTerrainExaggeration(action.terrain_exaggeration);
      if (action.basemap_mode) setBasemapMode(action.basemap_mode);

      if (action.scenario_action?.open_scenarios_tab) {
        const scAct = action.scenario_action;
        if (scAct.scope_id && scAct.scope_id !== scopeId) {
          clearSelectionState(true);
          setScopeId(scAct.scope_id);
          setActiveCitySlug("");
        }
        setViewMode("technical");
        setPhase("scenarios");
        setRightCollapsed(false);
        if (typeof window !== "undefined" && window.innerWidth < 768) {
          setLeftCollapsed(true);
        }
        if (typeof scAct.enforce_data_limits === "boolean") {
          setEnforceDataLimits(scAct.enforce_data_limits);
        }
        if (scAct.optimize_objective) {
          void handleRunOptimize(scAct.optimize_objective, scAct.scope_id || scopeId);
        } else if (scAct.playbook_id) {
          setActivePlaybookId(scAct.playbook_id);
          setCustomLevers({});
        } else if (scAct.custom_levers) {
          setActivePlaybookId(null);
          setCustomLevers(scAct.custom_levers);
        }
      }

      if ((action.highlight_geojson?.features && action.highlight_geojson.features.length > 0) || (action.legend && action.legend.length > 0)) {
        setAiMapHighlight({ ...action, _appliedAt: Date.now() });
      } else {
        setAiMapHighlight(null);
      }
      showToast(`${language === "en" ? "Map synced" : "Mapa actualizado"} · ${action.title}`);
      if (action.fly_to) {
        setEngineMode("deck3d");
        const targetScope =
          action.target_scope_id ||
          action.scenario_action?.scope_id ||
          deriveScopeFromCoords(action.fly_to.lon, action.fly_to.lat, action.fly_to.zoom, scopeId);
        navigateToLocation({
          cam: { ...action.fly_to },
          preserveSelection: targetScope === scopeId,
          scopeId: targetScope,
          citySlug: "",
        });
      } else if (action.target_scope_id && action.target_scope_id !== scopeId) {
        setScopeId(action.target_scope_id);
        setActiveCitySlug("");
      }
    },
    [clearAiOverlay, clearSelectionState, handleRunOptimize, language, layers, navigateToLocation, scopeId, showToast],
  );

  const handleStartTour = useCallback(
    (tourId: string) => {
      const target = tours.find((t) => t.id === tourId);
      const tourCityMap: Record<string, string> = {
        el_tezal: "cabo_san_lucas",
        la_paz_malecon: "la_paz",
        loreto_bahia: "loreto",
      };
      const firstWp = target?.waypoints?.[0];
      navigateToLocation({
        cam: firstWp
          ? { lon: firstWp.lon, lat: firstWp.lat, zoom: firstWp.zoom, pitch: firstWp.pitch, bearing: firstWp.bearing }
          : undefined,
        scopeId: target?.scope_id || scopeId,
        citySlug: tourCityMap[tourId] || "",
        stopTour: false,
      });
      setEngineMode("deck3d");
      setActiveTourId(tourId);
    },
    [navigateToLocation, scopeId, tours],
  );

  const handleResetStateView = useCallback(() => {
    const cam = overview?.municipalities?.["03"]?.camera
      ? { ...overview.municipalities["03"].camera }
      : { lon: -111.75, lat: 25.35, zoom: 6.4, pitch: 44, bearing: -14 };
    navigateToLocation({ cam, scopeId: "03", citySlug: "" });
  }, [navigateToLocation, overview]);

  const handleMapClickForPin = useCallback((lon: number, lat: number) => {
    setPendingPinCoords({ lon, lat });
    setPinPlacementMode(false);
    setParticipationOpen(true);
  }, []);

  const handleMapClickForIsochroneOrigin = useCallback(
    (lon: number, lat: number) => {
      setPickIsochroneOriginMode(false);
      const targetScope = deriveScopeFromCoords(lon, lat, 13, scopeId);
      const citySlug =
        targetScope === "03008"
          ? "cabo_san_lucas"
          : targetScope === "03009"
            ? "loreto"
            : "la_paz";
      void handleRunPhysicsProcess("network_isochrone_r5py", {
        city_slug: citySlug,
        walk_speed_kmh: 4.5,
        max_minutes: 15,
        include_transit: true,
        origin_lon: lon,
        origin_lat: lat,
      });
    },
    [handleRunPhysicsProcess, scopeId],
  );

  const handleCopyShareUrl = useCallback(() => {
    if (typeof window === "undefined") return;
    const shareUrl = buildShareableUrl({
      origin: window.location.origin,
      pathname: window.location.pathname,
      scopeId,
      camera: currentCamRef.current,
      metric: activeMetric,
      scenarioName,
      targetYear,
      phase,
      layers,
      selectedAgeb: selectedAgebId,
      language,
      viewMode,
      engineMode,
      basemapMode,
    });
    window.history.replaceState(null, "", shareUrl.replace(window.location.origin, ""));
    if (navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(shareUrl).catch(() => {});
    }
    showToast(language === "en" ? "Shareable view link copied" : "Enlace de vista copiado al portapapeles");
  }, [
    activeMetric,
    basemapMode,
    engineMode,
    language,
    layers,
    phase,
    scenarioName,
    scopeId,
    selectedAgebId,
    showToast,
    targetYear,
    viewMode,
  ]);

  const handleToggleLeft = useCallback(() => {
    setLeftCollapsed((c) => {
      const next = !c;
      if (!next && typeof window !== "undefined") {
        if (window.innerWidth < 1600) {
          setRightCollapsed(true);
          setChatOpen(false);
        }
      }
      return next;
    });
  }, []);

  const wasCompactRef = useRef<boolean>(typeof window !== "undefined" ? window.innerWidth < 1600 : false);

  useEffect(() => {
    const onResize = () => {
      const compact = window.innerWidth < 1600;
      if (compact && !wasCompactRef.current) {
        setLeftCollapsed(true);
        setRightCollapsed(true);
        setChatOpen(false);
      }
      wasCompactRef.current = compact;
    };
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  const handleToggleRight = useCallback(() => {
    setRightCollapsed((c) => {
      const next = !c;
      if (!next && typeof window !== "undefined" && window.innerWidth < 1600) {
        setLeftCollapsed(true);
        setChatOpen(false);
      }
      return next;
    });
  }, []);

  const handleToggleChat = useCallback(() => {
    setChatMounted(true);
    setChatOpen((o) => {
      const next = !o;
      if (next && typeof window !== "undefined" && window.innerWidth < 1600) {
        setLeftCollapsed(true);
        setRightCollapsed(true);
        setParticipationOpen(false);
      }
      return next;
    });
  }, []);

  const handleBeforeOpenPopover = useCallback(() => {
    if (typeof window !== "undefined" && window.innerWidth < 1600) {
      setLeftCollapsed(true);
      setRightCollapsed(true);
      setChatOpen(false);
    }
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const tag = target?.tagName?.toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select" || target?.isContentEditable) {
        return;
      }
      if (e.key === "[") {
        e.preventDefault();
        handleToggleLeft();
      } else if (e.key === "]") {
        e.preventDefault();
        handleToggleRight();
      } else if (e.key === "/") {
        e.preventDefault();
        handleToggleChat();
      } else if (e.key === "?") {
        e.preventDefault();
        setShortcutsOpen((v) => !v);
      } else if (e.key === "Escape") {
        setShortcutsOpen(false);
        setCasesOpen(false);
        setPickIsochroneOriginMode(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [handleToggleLeft, handleToggleRight, handleToggleChat]);

  const didHydrateSelectionRef = useRef<boolean>(false);
  useEffect(() => {
    if (didHydrateSelectionRef.current) return;
    if (initialUrl.sel && initialUrl.camera) {
      didHydrateSelectionRef.current = true;
      handleInspectLocation(initialUrl.camera.lon, initialUrl.camera.lat, null, initialUrl.sel);
    }
  }, [handleInspectLocation, initialUrl.camera, initialUrl.sel]);

  const activePhysicsRuns = useMemo(
    () => physicsRuns.filter((r) => r.visible),
    [physicsRuns],
  );

  const isSimStale =
    simLoading ||
    !simulation ||
    simulation.scope_id !== scopeId ||
    simulation.target_year !== targetYear;

  return (
    <div className="relative h-screen w-screen overflow-hidden bg-[var(--hig-bg)] text-[var(--hig-ink)] select-none">
      {/* WCAG 2.1 AA Skip Navigation Link */}
      <a href="#main-content" className="skip-link">
        {language === "en" ? "Skip to 3D map content" : "Saltar al mapa 3D principal"}
      </a>

      {/* Edge-to-Edge Full-Bleed Dual-Engine 3D Spatial Canvas or 2D Territorial Fallback (UX01) */}
      <main id="main-content" tabIndex={-1} className="absolute inset-0 h-full w-full">
        {!webglEnabled ? (
          <TerritorialFallback2D
            overview={overview}
            scopeId={scopeId}
            onScopeChange={handleScopeChange}
            layers={layers}
            language={language}
            onRetryWebGL={() => {
              if (detectWebGLSupport()) setWebglEnabled(true);
              else showToast(language === "en" ? "WebGL unavailable in this browser session" : "WebGL no disponible en esta sesión");
            }}
          />
        ) : engineMode === "deck3d" ? (
          <WebGLErrorBoundary
            fallbackTitle={
              language === "en"
                ? "Analytical 3D Viewer (MapLibre + deck.gl)"
                : "Visor 3D Analítico (MapLibre + deck.gl)"
            }
            renderFallback={(msg, retry) => (
              <TerritorialFallback2D
                overview={overview}
                scopeId={scopeId}
                onScopeChange={handleScopeChange}
                layers={layers}
                language={language}
                errorMessage={msg}
                onRetryWebGL={retry}
              />
            )}
          >
            <AnalyticsMap3D
              cameraTarget={cameraTarget}
              basemapMode={basemapMode}
              theme={theme}
              maptilerKey={clientConfig.maptiler_key}
              activeMetric={activeMetric}
              colorblindSafe={colorblindSafe}
              language={language}
              layers={layers}
              extrusionScale={extrusionScale}
              terrain3dEnabled={terrain3dEnabled}
              terrainExaggeration={terrainExaggeration}
              agebs3dMode={agebs3dMode}
              phase={phase}
              simulation={simulation}
              scenarioImpactMap={scenarioImpactMap}
              corridorArcs={overview?.corridor_arcs || []}
              liveTelemetry={liveTelemetry}
              sensorThings={sensorThings}
              physicsRuns={activePhysicsRuns}
              pickIsochroneOriginMode={pickIsochroneOriginMode}
              onMapClickForIsochroneOrigin={handleMapClickForIsochroneOrigin}
              onCancelIsochroneOrigin={() => setPickIsochroneOriginMode(false)}
              actionHighlight={actionHighlight}
              aiMapHighlight={aiMapHighlight}
              onClearAiHighlight={clearAiOverlay}
              citizenPins={citizenPins}
              pendingPinCoords={pendingPinCoords}
              pinPlacementMode={pinPlacementMode}
              onMapClickForPin={handleMapClickForPin}
              onCancelPinPlacement={() => setPinPlacementMode(false)}
              selectedAgebId={selectedAgebId}
              highlightedAgebId={highlightedAgebCvegeo}
              activeScopeId={scopeId}
              scopeTotalBuildings={
                activeCitySlug && overview?.cities[activeCitySlug]
                  ? overview.cities[activeCitySlug].buildings_count
                  : scopeId !== "03" && overview?.municipalities[scopeId]
                    ? overview.municipalities[scopeId].buildings_3d_count
                    : overview?.state.buildings_3d_count || 396823
              }
              h3Resolution={h3Resolution}
              onResetH3Auto={() => setH3Resolution("auto")}
              h3Extruded={h3Extruded}
              selectedH3Index={selectedH3Index}
              onSelectH3Index={setSelectedH3Index}
              onH3MetaChange={(meta) => {
                setActiveH3Resolution(meta.resolution);
                setH3Loading(Boolean(meta.loading));
                setH3Stats({
                  count: meta.count,
                  hexAreaKm2: meta.hexAreaKm2,
                  hexEdgeKm: meta.hexEdgeKm,
                });
              }}
              suppressHoverTooltip={
                archOpen ||
                participationOpen ||
                chatOpen ||
                shortcutsOpen ||
                compareAbOpen ||
                (typeof window !== "undefined" && window.innerWidth < 640 && (!leftCollapsed || !rightCollapsed))
              }
              onResetStateView={handleResetStateView}
              onMapError={showToast}
              tours={tours}
              activeTourId={activeTourId}
              onStartTour={handleStartTour}
              onStopTour={() => setActiveTourId(null)}
              onTourWaypointChange={(wp) => {
                const derived = deriveScopeFromCoords(wp.lon, wp.lat, wp.zoom, scopeId);
                if (derived !== scopeId) setScopeId(derived);
              }}
              onViewportChange={(bbox, z, center) => {
                setViewportBbox(bbox);
                setViewportZoom(z);
                if (center) {
                  currentCamRef.current = { ...currentCamRef.current, lon: center[0], lat: center[1], zoom: z };
                }
              }}
              onOpenExportModal={() => {
                setArchInitialSection("cad");
                setArchMounted(true);
                setArchOpen(true);
              }}
              selectedPoint={inspection?.coordinates || null}
              leftSidebarOpen={!leftCollapsed}
              rightSidebarOpen={!rightCollapsed}
              onInspectLocation={handleInspectLocation}
              onQuickJumpCity={handleCityJump}
            />
          </WebGLErrorBoundary>
        ) : (
          <WebGLErrorBoundary fallbackTitle={language === "en" ? "CesiumJS 3D Globe" : "Globo 3D CesiumJS"}>
            <Suspense
              fallback={
                <div className="flex h-full w-full items-center justify-center bg-[var(--hig-bg)] text-xs font-semibold text-[var(--hig-accent)]">
                  {language === "en" ? "Loading 3D CesiumJS Globe..." : "Cargando Globo 3D CesiumJS..."}
                </div>
              }
            >
              <CesiumGlobe3D
                cameraTarget={cameraTarget}
                activeCitySlug={activeCitySlug || "la_paz"}
                activeMetric={activeMetric}
                extrusionScale={extrusionScale}
                terrain3dEnabled={terrain3dEnabled}
                terrainExaggeration={terrainExaggeration}
                agebs3dMode={agebs3dMode}
                h3Resolution={h3Resolution}
                h3Extruded={h3Extruded}
                layers={layers}
                liveTelemetry={liveTelemetry}
                colorblindSafe={colorblindSafe}
                language={language}
                theme={theme}
                googleMapsApiKey={clientConfig.google_maps_api_key}
                cesiumIonToken={clientConfig.cesium_ion_token}
                onQuickJumpCity={handleCityJump}
                onInspectLocation={handleInspectLocation}
              />
            </Suspense>
          </WebGLErrorBoundary>
        )}
      </main>

      {/* Floating 3-Island Apple HIG Liquid Glass Toolbar */}
      <TopCommandBar
        overview={overview}
        tours={tours}
        liveTelemetry={liveTelemetry}
        sensorThings={sensorThings}
        liveActive={layers.liveTelemetry}
        onToggleLive={() => handleToggleLayer("liveTelemetry")}
        phase={phase}
        onPhaseChange={handlePhaseChange}
        scopeId={scopeId}
        onScopeChange={handleScopeChange}
        activeCitySlug={activeCitySlug}
        onCityJump={handleCityJump}
        onStartTour={handleStartTour}
        engineMode={engineMode}
        onEngineModeChange={setEngineMode}
        basemapMode={basemapMode}
        onBasemapModeChange={(b) => {
          setBasemapMode(b);
          const labels: Record<BasemapMode, string> = {
            obsidian:
              language === "en"
                ? theme === "light" ? "Light 3D Terrain" : "Dark 3D Terrain"
                : theme === "light" ? "Terreno 3D Claro" : "Terreno 3D Oscuro",
            satellite: language === "en" ? "HD Satellite 3D" : "Satélite HD 3D",
            terrain: language === "en" ? "Topographic 3D" : "Topográfico 3D",
          };
          showToast(labels[b]);
        }}
        viewMode={viewMode}
        onViewModeChange={(m) => {
          setViewMode(m);
          setRightCollapsed(false);
          if (typeof window !== "undefined" && window.innerWidth < 768) {
            setLeftCollapsed(true);
          }
          showToast(
            m === "citizen"
              ? language === "en" ? "Citizen Mode" : "Modo Ciudadano"
              : language === "en" ? "Technical Mode" : "Modo Técnico",
          );
        }}
        leftCollapsed={leftCollapsed}
        onToggleLeft={handleToggleLeft}
        rightCollapsed={rightCollapsed}
        onToggleRight={handleToggleRight}
        colorblindSafe={colorblindSafe}
        onToggleColorblindSafe={() => setColorblindSafe((v) => !v)}
        theme={theme}
        onThemeChange={setTheme}
        reduceTransparency={reduceTransparency}
        onToggleReduceTransparency={() => setReduceTransparency((v) => !v)}
        largeText={largeText}
        onToggleLargeText={() => setLargeText((v) => !v)}
        participationOpen={participationOpen}
        onToggleParticipation={() => {
          setParticipationOpen((v) => {
            const next = !v;
            if (next && typeof window !== "undefined" && window.innerWidth < 768) {
              setLeftCollapsed(true);
              setRightCollapsed(true);
              setChatOpen(false);
            }
            return next;
          });
        }}
        citizenPinsCount={citizenPins.length}
        onOpenArchitecture={() => {
          setArchInitialSection("governance");
          setArchMounted(true);
          setArchOpen(true);
        }}
        scenarioName={scenarioName}
        onOpenCasesModal={() => {
          setCasesOpen(true);
          TwinAPI.listCases()
            .then((r) => setDecisionCases(r.cases || []))
            .catch(() => {});
        }}
        onSubmitSearchQuery={(q) => {
          showToast(
            language === "en"
              ? `No direct locality match for "${q}". Open AI Strategist (/) to query.`
              : `Sin localidad exacta para "${q}". Puedes consultarlo en Estratega IA (/).`,
          );
        }}
        chatOpen={chatOpen}
        onToggleChat={handleToggleChat}
        language={language}
        onLanguageChange={setLanguage}
        onFlyTo={(cam) => navigateToLocation({ cam, preserveSelection: true })}
        onCopyShareUrl={handleCopyShareUrl}
        onOpenShortcuts={() => setShortcutsOpen(true)}
        onBeforeOpenPopover={handleBeforeOpenPopover}
        onTrackTarget={(lon, lat, elevM, label, detail, mode) => {
          const resolvedMode = mode || ((elevM ?? 0) > 25 ? "air" : "marine");
          const flyZoom = resolvedMode === "air" ? 8.8 : 11.4;
          const targetCam: CameraPreset = { lon, lat, zoom: flyZoom, pitch: 48, bearing: -14 };
          const targetScope = deriveScopeFromCoords(lon, lat, flyZoom, scopeId);
          navigateToLocation({
            cam: targetCam,
            scopeId: targetScope,
            preserveSelection: false,
            trackedTarget: {
              mode: resolvedMode,
              label,
              lon,
              lat,
              elevM,
              detail: detail || "",
            },
            toastMsg: `${language === "en" ? "Tracking" : "Siguiendo"} · ${label}`,
          });
          setRightCollapsed(false);
          if (typeof window !== "undefined" && window.innerWidth < 1600) {
            setLeftCollapsed(true);
            setChatOpen(false);
          }
          const inBcsBounds =
            lon >= -115.6 && lon <= -109.2 && lat >= 22.8 && lat <= 28.1 && (elevM ?? 0) <= 500;
          if (inBcsBounds) {
            handleInspectLocation(lon, lat, null, null, elevM, true);
          } else {
            setInspection(null);
            setSelectedH3Index(null);
          }
        }}
        onOpenExportModal={() => {
          setArchInitialSection("cad");
          setArchMounted(true);
          setArchOpen(true);
        }}
      />

      {/* Passive HIG Status Feedback Pill (Anchored Below Header & Above Bottom Island — Zero Legend Collision) */}
      {statusToast && (
        <div
          role="status"
          aria-live="polite"
          className="hig-glass-popover fixed left-1/2 bottom-[74px] z-30 -translate-x-1/2 rounded-full px-3.5 py-1.5 text-[11.5px] font-medium text-[var(--hig-ink)] flex items-center gap-2 whitespace-nowrap shadow-md"
        >
          <span>{statusToast}</span>
          {toastAction && (
            <button
              type="button"
              onClick={() => {
                toastAction.fn();
                setStatusToast(null);
                setToastAction(null);
              }}
              className="rounded-full bg-[var(--hig-accent-soft)] px-2 py-0.5 text-[10.5px] font-semibold text-[var(--hig-accent)] hover:underline"
            >
              {toastAction.label}
            </button>
          )}
        </div>
      )}

      {/* Floating Left Apple Maps Sidebar */}
      <ChallengeLayerDock
          collapsed={leftCollapsed}
          onToggleCollapse={handleToggleLeft}
          viewMode={viewMode}
          engineMode={engineMode}
          activeChallenge={activeChallenge}
          onSelectChallenge={setActiveChallenge}
          activeMetric={activeMetric}
          onSelectMetric={setActiveMetric}
          colorblindSafe={colorblindSafe}
          onToggleColorblindSafe={() => setColorblindSafe((v) => !v)}
          language={language}
          layers={layers}
          onToggleLayer={handleToggleLayer}
          onApplyLayerPreset={(patch, label) => {
            setLayers((prev) => ({ ...prev, ...patch }));
            showToast(label);
          }}
          overview={overview}
          onSelectCity={handleCityJump}
          onSelectScope={handleScopeChange}
          onOpenScenarioTab={() => handlePhaseChange("scenarios")}
          onSelectScenario={handleSelectScenario}
          onSelectPlaybook={handleSelectPlaybook}
          extrusionScale={extrusionScale}
          onExtrusionScaleChange={setExtrusionScale}
          terrain3dEnabled={terrain3dEnabled}
          onToggleTerrain3d={() => setTerrain3dEnabled((v) => !v)}
          terrainExaggeration={terrainExaggeration}
          onTerrainExaggerationChange={setTerrainExaggeration}
          agebs3dMode={agebs3dMode}
          onToggleAgebs3d={() => setAgebs3dMode((v) => !v)}
          h3Resolution={h3Resolution}
          onH3ResolutionChange={setH3Resolution}
          h3Extruded={h3Extruded}
          onToggleH3Extruded={() => setH3Extruded((v) => !v)}
          activeH3Resolution={activeH3Resolution}
          h3Stats={h3Stats}
          h3Loading={h3Loading}
        />

        {/* Floating Right Panel: Citizen Plain-Language Scorecard vs 4-Phase Technical Simulator */}
        {viewMode === "citizen" ? (
          <CitizenScorecardPanel
            collapsed={rightCollapsed}
            onToggleCollapse={handleToggleRight}
            scopeId={scopeId}
            overview={overview}
            inspection={inspection}
            liveTelemetry={liveTelemetry}
            language={language}
            onOpenParticipation={() => setParticipationOpen(true)}
            onSwitchToTechnical={() => setViewMode("technical")}
          />
        ) : (
          <PhaseTelemetryPanel
            collapsed={rightCollapsed}
            onToggleCollapse={handleToggleRight}
            phase={phase}
            onPhaseChange={handlePhaseChange}
            language={language}
            scopeId={scopeId}
            overview={overview}
            inspection={inspection}
            siteDrawerOpen={siteDrawerOpen}
            onCloseSiteDrawer={() => setSiteDrawerOpen(false)}
            onClearInspection={() => {
              setInspection(null);
              setSelectedH3Index(null);
              setSiteDrawerOpen(false);
            }}
            trackedTarget={trackedTarget}
            onClearTrackedTarget={() => setTrackedTarget(null)}
            goalTargets={goalTargets}
            onGoalTargetChange={(k, v) => setGoalTargets((prev) => ({ ...prev, [k]: v }))}
            goalGap={goalGap}
            onApplyOptimalLevers={handleApplyOptimalLevers}
            scenarioName={scenarioName}
            onSelectScenario={handleSelectScenario}
            bestPractices={bestPractices}
            activePlaybookId={activePlaybookId}
            onSelectPlaybook={handleSelectPlaybook}
            enforceDataLimits={enforceDataLimits}
            onToggleEnforceDataLimits={() => setEnforceDataLimits((v) => !v)}
            pinnedScenario={pinnedScenario}
            onPinScenario={handlePinScenario}
            onClearPinnedScenario={() => setPinnedScenario(null)}
            paretoResult={paretoResult}
            optimizing={optimizing}
            onRunOptimize={handleRunOptimize}
            onSelectParetoOption={handleSelectParetoOption}
            onSyncPlaybookLayers={handleSyncPlaybookLayers}
            onExportScenarioBrief={handleExportScenarioBrief}
            scenarioImpactMap={scenarioImpactMap}
            onToggleScenarioImpactMap={() =>
              setScenarioImpactMap((v) => {
                const next = !v;
                if (next) {
                  setLayers((prev) => ({ ...prev, agebs: true }));
                }
                showToast(
                  next
                    ? language === "en"
                      ? "3D Impact Map active: Scenario − BAU"
                      : "Mapa Impacto 3D activado: Escenario − BAU"
                    : language === "en"
                      ? "3D Impact Map restored to baseline metric"
                      : "Mapa Impacto 3D en vista estándar",
                );
                return next;
              })
            }
            onOpenCompareAb={() => setCompareAbOpen(true)}
            targetYear={targetYear}
            onTargetYearChange={setTargetYear}
            customLevers={customLevers}
            onLeverChange={(k, v) => setCustomLevers((prev) => ({ ...prev, [k]: v }))}
            onResetLevers={() => setCustomLevers({})}
            simulation={simulation}
            previousScenarioSnapshot={previousScenarioSnapshot}
            simLoading={isSimStale}
            simProgressPct={simProgressPct}
            onCancelSimulation={handleCancelSimulation}
            recommendations={recommendations}
            onClearActiveScenario={() => {
              setActivePlaybookId(null);
              setScenarioName("BAU_TENDENCIAL");
              setCustomLevers({});
            }}
            onFlyToAgebHighlight={handleFlyToAgebHighlight}
            physicsRuns={physicsRuns}
            physicsJobStatus={physicsJobStatus}
            onRunPhysicsProcess={handleRunPhysicsProcess}
            onTogglePhysicsRunVisible={(jobId) =>
              setPhysicsRuns((prev) =>
                prev.map((r) => (r.jobId === jobId ? { ...r, visible: !r.visible } : r)),
              )
            }
            onFocusPhysicsRun={(run) => {
              if (run.camera) {
                navigateToLocation({ cam: run.camera, preserveSelection: true });
              }
            }}
            onRemovePhysicsRun={(jobId) =>
              setPhysicsRuns((prev) => prev.filter((r) => r.jobId !== jobId))
            }
            pickIsochroneOriginMode={pickIsochroneOriginMode}
            onStartPickIsochroneOrigin={() => {
              setPickIsochroneOriginMode(true);
              showToast(
                language === "en"
                  ? "Click any point on the 3D map to compute 15-min isochrones"
                  : "Haz clic en el mapa 3D para elegir el origen de isócronas",
              );
            }}
            onClearPhysicsOverlay={() => {
              physicsRunTokenRef.current += 1;
              setPhysicsRuns([]);
              setPhysicsJobStatus(null);
              setPickIsochroneOriginMode(false);
            }}
            onFlyTo={(cam) => navigateToLocation({ cam, preserveSelection: true })}
            onOpenValidationReport={() => {
              setValidationOpen(true);
              if (!validationReport) {
                TwinAPI.getValidationReport(language)
                  .then(setValidationReport)
                  .catch(() => {});
              }
            }}
          />
        )}

      {/* Moderated Citizen Participation PMDU Dialog */}
      <ParticipationPanel
        open={participationOpen}
        onClose={() => setParticipationOpen(false)}
        language={language}
        pins={citizenPins}
        sessionSubmittedPins={sessionSubmittedPins}
        pmduPeriods={pmduPeriods}
        categories={participationCategories}
        pinPlacementMode={pinPlacementMode}
        onTogglePinPlacementMode={() => setPinPlacementMode((v) => !v)}
        pendingPinCoords={pendingPinCoords}
        onSetManualCoords={setPendingPinCoords}
        onPinSubmitted={(pin) => setSessionSubmittedPins((prev) => [pin, ...prev])}
        onPinsUpdated={refreshParticipationPins}
        onFlyTo={(cam) => navigateToLocation({ cam })}
      />

      {/* Slide-over AI Territorial Strategist */}
      {chatMounted && (
        <Suspense fallback={null}>
          <StrategistChatDrawer
            open={chatOpen}
            onClose={() => {
              setChatOpen(false);
              clearAiOverlay();
            }}
            scopeId={scopeId}
            scenarioName={scenarioName}
            language={language}
            leftSidebarOpen={!leftCollapsed}
            activeAnalysisId={simulation?.analysis_id || null}
            selectedFeatureContext={
              inspection
                ? {
                    ageb_cvegeo: inspection.ageb?.cvegeo_ageb,
                    municipality_code: inspection.ageb?.municipality_code,
                    municipality_name: inspection.ageb?.municipality_name,
                    building_id: inspection.building?.building_id,
                    land_use: inspection.zoning?.land_use_code,
                    aquifer_name: inspection.aquifer?.aquifer_name,
                    aquifer_dma_hm3: inspection.aquifer?.dma_2023_hm3,
                  }
                : null
            }
            selectedFeatureLabel={
              inspection?.building?.building_id
                ? `${inspection.ageb?.municipality_name || scopeId} · ${inspection.ageb?.cvegeo_ageb || "Edificio"}`
                : inspection?.ageb?.cvegeo_ageb
                  ? `AGEB ${inspection.ageb.cvegeo_ageb} (${inspection.ageb.municipality_name})`
                  : null
            }
            onFlyTo={(cam) => navigateToLocation({ cam, preserveSelection: true })}
            onApplyMapAction={handleApplyMapAction}
            onClearMapHighlight={clearAiOverlay}
          />
        </Suspense>
      )}

      {/* Executive Governance, Architecture & Commercial Stack Modal */}
      {archMounted && (
        <Suspense fallback={null}>
          <ArchitectureModal
            open={archOpen}
            onClose={() => setArchOpen(false)}
            language={language}
            scopeId={scopeId}
            currentBbox={viewportBbox}
            currentZoom={viewportZoom}
            corridors={corridors}
            initialSection={archInitialSection}
            onStartTour={handleStartTour}
          />
        </Suspense>
      )}

      {/* X-18 First-Visit Onboarding Card (3 Steps + 3 Entry Doors) */}
      {welcomeOpen && (
        <aside
          aria-label={language === "en" ? "Welcome Guide" : "Guía inicial"}
          className="hig-glass-popover fixed bottom-[76px] right-4 z-30 w-[330px] max-w-[calc(100vw-2rem)] rounded-2xl border border-[var(--hig-border)] p-3.5 shadow-2xl"
        >
          <div className="flex items-start justify-between gap-2">
            <div>
              <p className="text-[10.5px] font-bold uppercase tracking-wider text-[var(--hig-accent)]">
                {language === "en" ? "BCS 2050 Digital Twin" : "Gemelo Digital BCS 2050"}
              </p>
              <h2 className="mt-0.5 text-[13px] font-semibold text-[var(--hig-ink)]">
                {language === "en"
                  ? "Explore Baja California Sur in 3 steps"
                  : "Explora Baja California Sur en 3 pasos"}
              </h2>
            </div>
            <button
              type="button"
              aria-label={language === "en" ? "Close guide" : "Cerrar guía"}
              onClick={() => {
                setWelcomeOpen(false);
                try {
                  window.localStorage.setItem("bcs2050_welcomed", "1");
                } catch {}
              }}
              className="rounded-lg px-2 py-0.5 text-[12px] text-[var(--hig-ink-2)] hover:bg-[var(--hig-pill)]"
            >
              ✕
            </button>
          </div>
          <ol className="mt-2 space-y-1 text-[11px] text-[var(--hig-ink-2)]">
            <li>
              1.{" "}
              {language === "en"
                ? "Pick a municipality or click any zone to inspect."
                : "Elige un municipio o haz clic en un AGEB del mapa."}
            </li>
            <li>
              2.{" "}
              {language === "en"
                ? "Test water, infill & solar levers bounded by real data."
                : "Prueba escenarios limitados por datos reales de agua y suelo."}
            </li>
            <li>
              3.{" "}
              {language === "en"
                ? "Ask the AI Strategist to highlight risks & compare cities."
                : "Pregunta al Estratega IA para comparar municipios en el mapa."}
            </li>
          </ol>
          <div className="mt-2.5 grid grid-cols-3 gap-1.5">
            <button
              type="button"
              onClick={() => {
                setWelcomeOpen(false);
                try { window.localStorage.setItem("bcs2050_welcomed", "1"); } catch {}
                handlePhaseChange("diagnostics");
              }}
              className="rounded-lg border border-[var(--hig-border)] bg-[var(--hig-pill)] px-2 py-1.5 text-[11px] font-semibold text-[var(--hig-ink)] hover:border-[var(--hig-accent)]"
            >
              {language === "en" ? "Diagnose" : "Diagnosticar"}
            </button>
            <button
              type="button"
              onClick={() => {
                setWelcomeOpen(false);
                try { window.localStorage.setItem("bcs2050_welcomed", "1"); } catch {}
                handlePhaseChange("scenarios");
              }}
              className="rounded-lg border border-[var(--hig-border)] bg-[var(--hig-pill)] px-2 py-1.5 text-[11px] font-semibold text-[var(--hig-ink)] hover:border-[var(--hig-accent)]"
            >
              {language === "en" ? "Simulate" : "Simular"}
            </button>
            <button
              type="button"
              onClick={() => {
                setWelcomeOpen(false);
                try { window.localStorage.setItem("bcs2050_welcomed", "1"); } catch {}
                handleToggleChat();
              }}
              className="rounded-lg bg-[var(--hig-accent)] px-2 py-1.5 text-[11px] font-semibold text-white hover:opacity-95"
            >
              {language === "en" ? "Ask AI" : "Preguntar"}
            </button>
          </div>
        </aside>
      )}

      {/* X-16 Keyboard & Camera Shortcuts Help Modal (?) */}
      {shortcutsOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={language === "en" ? "Keyboard and map shortcuts" : "Atajos de mapa y teclado"}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4 backdrop-blur-sm"
          onClick={() => setShortcutsOpen(false)}
        >
          <div
            className="hig-glass-popover w-full max-w-md rounded-2xl border border-[var(--hig-border)] p-4 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-[var(--hig-border)] pb-2">
              <h2 className="text-[13.5px] font-bold text-[var(--hig-ink)]">
                {language === "en" ? "Navigation & Shortcuts" : "Navegación 3D y Atajos"}
              </h2>
              <button
                type="button"
                onClick={() => setShortcutsOpen(false)}
                className="rounded-lg px-2 py-0.5 text-[12px] text-[var(--hig-ink-2)] hover:bg-[var(--hig-pill)]"
              >
                Esc ✕
              </button>
            </div>
            <dl className="mt-3 space-y-2 text-[11.5px]">
              <div className="flex items-center justify-between gap-2">
                <dt className="text-[var(--hig-ink-2)]">
                  {language === "en" ? "Rotate & pitch 3D view" : "Rotar e inclinar vista 3D"}
                </dt>
                <dd className="rounded bg-[var(--hig-pill)] px-2 py-0.5 font-mono text-[10.5px] text-[var(--hig-ink)]">
                  {language === "en" ? "Right-click drag · Shift+Arrows" : "Clic der. + arrastrar · Shift+Flechas"}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-2">
                <dt className="text-[var(--hig-ink-2)]">
                  {language === "en" ? "Toggle left Layers dock" : "Mostrar/ocultar panel Capas"}
                </dt>
                <dd className="rounded bg-[var(--hig-pill)] px-2 py-0.5 font-mono text-[10.5px] text-[var(--hig-ink)]">
                  [
                </dd>
              </div>
              <div className="flex items-center justify-between gap-2">
                <dt className="text-[var(--hig-ink-2)]">
                  {language === "en" ? "Toggle right Analysis dock" : "Mostrar/ocultar panel Análisis"}
                </dt>
                <dd className="rounded bg-[var(--hig-pill)] px-2 py-0.5 font-mono text-[10.5px] text-[var(--hig-ink)]">
                  ]
                </dd>
              </div>
              <div className="flex items-center justify-between gap-2">
                <dt className="text-[var(--hig-ink-2)]">
                  {language === "en" ? "Open AI Territorial Strategist" : "Abrir Estratega IA"}
                </dt>
                <dd className="rounded bg-[var(--hig-pill)] px-2 py-0.5 font-mono text-[10.5px] text-[var(--hig-ink)]">
                  /
                </dd>
              </div>
              <div className="flex items-center justify-between gap-2">
                <dt className="text-[var(--hig-ink-2)]">
                  {language === "en" ? "Close tooltip / cancel picker" : "Cerrar tooltip / cancelar selección"}
                </dt>
                <dd className="rounded bg-[var(--hig-pill)] px-2 py-0.5 font-mono text-[10.5px] text-[var(--hig-ink)]">
                  Esc
                </dd>
              </div>
            </dl>
          </div>
        </div>
      )}

      {/* X-38 Side-by-Side Split A/B Scenario Comparison Modal (Wide UX09) */}
      {compareAbOpen && pinnedScenario && simulation && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={language === "en" ? "Scenario A/B Comparison" : "Comparativa A/B de Escenarios"}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm"
          onClick={() => setCompareAbOpen(false)}
        >
          <div
            className="hig-glass-popover w-full max-w-4xl max-h-[88vh] overflow-y-auto rounded-2xl border border-[var(--hig-border)] p-5 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-[var(--hig-border)] pb-3">
              <div>
                <p className="text-[10.5px] font-bold uppercase tracking-wider text-[var(--hig-accent)]">
                  {language === "en" ? "Side-by-Side Scenario Comparison" : "Modo A/B · Comparativa Lado a Lado"}
                </p>
                <h2 className="text-[15px] font-bold text-[var(--hig-ink)]">
                  {pinnedScenario.label} vs {simulation.scenario_meta.title} ({targetYear})
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setCompareAbOpen(false)}
                className="rounded-lg border border-[var(--hig-border)] px-2.5 py-1 text-[11.5px] font-medium text-[var(--hig-ink)] hover:bg-[var(--hig-pill)]"
              >
                {language === "en" ? "Close" : "Cerrar"}
              </button>
            </div>
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-[12px]">
                <thead>
                  <tr className="border-b border-[var(--hig-border)] text-[10.5px] uppercase text-[var(--hig-ink-2)]">
                    <th className="py-2 pr-3">{language === "en" ? "Indicator" : "Indicador"}</th>
                    <th className="py-2 px-3">A · {pinnedScenario.label}</th>
                    <th className="py-2 px-3">B · {simulation.scenario_meta.title}</th>
                    <th className="py-2 pl-3 text-right">Δ (B − A)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--hig-border)] font-mono-num">
                  {(() => {
                    const a = pinnedScenario.simulation.active_year_snapshot;
                    const b = simulation.active_year_snapshot;
                    const rows = [
                      {
                        k: "SDI-100",
                        av: a.sdi_score_100,
                        bv: b.sdi_score_100,
                        unit: "pts",
                        dec: 1,
                      },
                      {
                        k: language === "en" ? "Aquifer Balance" : "Balance Acuífero",
                        av: a.aquifer_effective_balance_hm3_yr,
                        bv: b.aquifer_effective_balance_hm3_yr,
                        unit: language === "en" ? "hm³/yr" : "hm³/año",
                        dec: 2,
                      },
                      {
                        k: language === "en" ? "SIBCS Grid Reserve" : "Reserva Red SIBCS",
                        av: a.sibcs_reserve_margin_pct,
                        bv: b.sibcs_reserve_margin_pct,
                        unit: "%",
                        dec: 1,
                      },
                      {
                        k: language === "en" ? "Cumulative Sprawl" : "Expansión Periférica",
                        av: a.cumulative_new_sprawl_ha,
                        bv: b.cumulative_new_sprawl_ha,
                        unit: "ha",
                        dec: 0,
                      },
                      {
                        k: language === "en" ? "Deployed Solar" : "Solar Distribuida",
                        av: a.deployed_rooftop_solar_mw ?? 0,
                        bv: b.deployed_rooftop_solar_mw ?? 0,
                        unit: "MW",
                        dec: 1,
                      },
                      {
                        k: language === "en" ? "25-yr CAPEX" : "CAPEX 25 años",
                        av: pinnedScenario.simulation.data_constraints?.scenario_capex_25yr_mdp ?? 0,
                        bv: simulation.data_constraints?.scenario_capex_25yr_mdp ?? 0,
                        unit: "MDP",
                        dec: 0,
                      },
                    ];
                    return rows.map((r) => {
                      const d = r.bv - r.av;
                      return (
                        <tr key={r.k}>
                          <td className="py-2 pr-3 font-sans font-medium text-[var(--hig-ink)]">{r.k}</td>
                          <td className="py-2 px-3 text-[var(--hig-ink-2)]">
                            {fmtNumber(r.av, language, r.dec)} {r.unit}
                          </td>
                          <td className="py-2 px-3 font-semibold text-[var(--hig-ink)]">
                            {fmtNumber(r.bv, language, r.dec)} {r.unit}
                          </td>
                          <td
                            className={`py-2 pl-3 text-right font-semibold ${
                              d > 0 ? "text-[var(--hig-green)]" : d < 0 ? "text-[var(--hig-red)]" : "text-[var(--hig-ink-2)]"
                            }`}
                          >
                            {d > 0 ? "+" : ""}
                            {fmtNumber(d, language, r.dec)} {r.unit}
                          </td>
                        </tr>
                      );
                    });
                  })()}
                </tbody>
              </table>
            </div>
            {simulation.water_ledger && (
              <div className="mt-4 rounded-xl bg-[var(--hig-pill-bg)] p-3 text-[11px] text-[var(--hig-ink-2)]">
                <span className="font-semibold text-[var(--hig-ink)]">
                  {language === "en" ? "Reconciled Water Ledger:" : "Libro Contable Hídrico Conciliado:"}
                </span>{" "}
                {language === "en" ? "Reconciled balance:" : "Balance conciliado:"}{" "}
                {String((simulation.water_ledger as Record<string, unknown>).reconciled_balance_hm3_yr ?? "-")} {language === "en" ? "hm³/yr" : "hm³/año"} ·{" "}
                {String((simulation.water_ledger as Record<string, unknown>).binding_supply_condition ?? "")}
              </div>
            )}
          </div>
        </div>
      )}

      {/* TR12 Substantive Validation Report Drawer */}
      {validationOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={language === "en" ? "Validation & Calibration Report" : "Informe de Validación y Calibración"}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm"
          onClick={() => setValidationOpen(false)}
        >
          <div
            className="hig-glass-popover w-full max-w-3xl max-h-[86vh] overflow-y-auto rounded-2xl border border-[var(--hig-border)] p-5 shadow-2xl space-y-3"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-[var(--hig-border)] pb-3">
              <div>
                <p className="text-[10.5px] font-bold uppercase tracking-wider text-[var(--hig-cyan)]">
                  {validationReport?.work_item_status.standard || "ISO/AWI 23247-8 (Stage 20.00)"}
                </p>
                <h2 className="text-[15px] font-bold text-[var(--hig-ink)]">
                  {language === "en" ? "Calibration, Sensitivity & Validation Report" : "Informe de Calibración, Sensibilidad y Validación"}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setValidationOpen(false)}
                className="rounded-lg border border-[var(--hig-border)] px-2.5 py-1 text-[11.5px] font-medium text-[var(--hig-ink)]"
              >
                {language === "en" ? "Close" : "Cerrar"}
              </button>
            </div>
            {validationReport ? (
              <div className="space-y-3 text-[11.5px]">
                <p className="rounded-xl bg-[#FF9F0A]/12 p-3 text-[var(--hig-amber)]">
                  {validationReport.work_item_status.disclosure}
                </p>
                <div className="grid sm:grid-cols-2 gap-2.5">
                  {validationReport.calibration_summary.map((c) => (
                    <div key={c.module} className="rounded-xl border border-[var(--hig-border)] bg-[var(--hig-pill-bg)] p-3 space-y-1">
                      <p className="font-semibold text-[var(--hig-ink)]">{c.module}</p>
                      <p className="font-mono-num text-[var(--hig-cyan)] font-semibold">{c.metric}: {String(c.value)}</p>
                      <p className="text-[10.5px] text-[var(--hig-ink-2)]">{c.dataset}</p>
                      <p className="text-[10px] text-[var(--hig-ink-3)]">{c.limitation}</p>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <p className="text-[12px] text-[var(--hig-ink-2)]">
                {language === "en" ? "Loading validation report..." : "Cargando informe de validación..."}
              </p>
            )}
          </div>
        </div>
      )}

      {/* UX15 Decision Cases Persistence Modal */}
      {casesOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={language === "en" ? "Decision Cases Workspace" : "Casos de Decisión"}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm"
          onClick={() => setCasesOpen(false)}
        >
          <div
            className="hig-glass-popover w-full max-w-2xl max-h-[85vh] overflow-y-auto rounded-2xl border border-[var(--hig-border)] p-5 shadow-2xl space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-[var(--hig-border)] pb-3">
              <div>
                <p className="text-[10.5px] font-bold uppercase tracking-wider text-[var(--hig-accent)]">
                  {language === "en" ? "Reproducible Case Workspace" : "Casos de Decisión Reproducibles"}
                </p>
                <h2 className="text-[15px] font-bold text-[var(--hig-ink)]">
                  {language === "en" ? "Save or Reopen Territorial Analysis" : "Guardar o Reabrir Análisis Territorial"}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setCasesOpen(false)}
                className="rounded-lg border border-[var(--hig-border)] px-2.5 py-1 text-[11.5px] font-medium text-[var(--hig-ink)]"
              >
                {language === "en" ? "Close" : "Cerrar"}
              </button>
            </div>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                const t = caseTitleInput.trim() || `${scenarioName} · ${scopeId} (${targetYear})`;
                setCaseSaving(true);
                try {
                  const saved = await TwinAPI.saveCase({
                    title: t,
                    question: `Análisis ${scenarioName} en ámbito ${scopeId} horizonte ${targetYear}`,
                    scope_id: scopeId,
                    geography_ids: [scopeId],
                    scenario_id: scenarioName,
                    analysis_id: simulation?.analysis_id || null,
                    project_assumptions: customLevers,
                    conclusion: simulation ? `SDI 2050: ${simulation.sdi_score_2050}` : "",
                  });
                  setDecisionCases((prev) => [saved, ...prev.filter((c) => c.case_id !== saved.case_id)]);
                  setCaseTitleInput("");
                  showToast(language === "en" ? "Decision case saved" : "Caso guardado");
                } finally {
                  setCaseSaving(false);
                }
              }}
              className="flex gap-2"
            >
              <input
                type="text"
                value={caseTitleInput}
                onChange={(e) => setCaseTitleInput(e.target.value)}
                placeholder={language === "en" ? "Case title (e.g. La Paz Infill + PTAR 2050)" : "Título del caso (ej. La Paz Infill + PTAR 2050)"}
                className="ios-input flex-1 rounded-xl px-3 py-2 text-[12px]"
              />
              <button
                type="submit"
                disabled={caseSaving}
                className="rounded-xl bg-[var(--hig-accent)] px-4 py-2 text-[11.5px] font-semibold text-white hover:bg-[var(--hig-accent-hover)] disabled:opacity-50 cursor-pointer"
              >
                {caseSaving ? "..." : language === "en" ? "Save Current" : "Guardar Actual"}
              </button>
            </form>
            <div className="space-y-2">
              {decisionCases.length === 0 ? (
                <p className="text-[11.5px] text-[var(--hig-ink-2)]">
                  {language === "en" ? "No saved cases yet." : "Aún no hay casos guardados."}
                </p>
              ) : (
                decisionCases.map((c) => (
                  <div key={c.case_id} className="rounded-xl border border-[var(--hig-border)] bg-[var(--hig-pill-bg)] p-3 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                    <div className="min-w-0">
                      <p className="font-semibold text-[var(--hig-ink)] truncate">{c.title}</p>
                      <p className="text-[10px] text-[var(--hig-ink-2)]">
                        {c.scope_id} · {c.scenario_id} · {c.review_state}
                        {c.analysis_id ? ` · ${c.analysis_id}` : ""}
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => {
                          handleScopeChange(c.scope_id);
                          setScenarioName(c.scenario_id);
                          if (c.project_assumptions && Object.keys(c.project_assumptions).length > 0) {
                            const numLevers: Record<string, number> = {};
                            Object.entries(c.project_assumptions).forEach(([k, v]) => {
                              if (typeof v === "number") numLevers[k] = v;
                            });
                            setCustomLevers(numLevers);
                          }
                          setCasesOpen(false);
                        }}
                        className="rounded-lg bg-[var(--hig-accent)]/15 px-2.5 py-1 text-[10.5px] font-semibold text-[var(--hig-accent)] cursor-pointer"
                      >
                        {language === "en" ? "Load" : "Abrir"}
                      </button>
                      <button
                        type="button"
                        onClick={async () => {
                          const updated = await TwinAPI.resetCaseAssumptions(c.case_id);
                          setDecisionCases((prev) => prev.map((x) => (x.case_id === updated.case_id ? updated : x)));
                        }}
                        className="rounded-lg border border-[var(--hig-border)] px-2 py-1 text-[10px] text-[var(--hig-ink-2)] cursor-pointer"
                      >
                        {language === "en" ? "Reset Assumptions" : "Limpiar Supuestos"}
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default App;
