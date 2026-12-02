import React, { Suspense, lazy, useCallback, useEffect, useRef, useState } from "react";
import { TwinAPI } from "./api/client";
import { AnalyticsMap3D } from "./components/AnalyticsMap3D";
import { ChallengeLayerDock } from "./components/ChallengeLayerDock";
import { CitizenScorecardPanel } from "./components/CitizenScorecardPanel";
import { ParticipationPanel } from "./components/ParticipationPanel";
import { PhaseTelemetryPanel } from "./components/PhaseTelemetryPanel";
import { TopCommandBar } from "./components/TopCommandBar";
import { WebGLErrorBoundary } from "./components/WebGLErrorBoundary";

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
  ActivePhysicsOverlay,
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
  PmduConsultationPeriod,
  RecommendationsResponse,
  ScenarioOptimizeResponse,
  SensorThingRecord,
  SimulationResponse,
  TrackedTarget,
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
  corridorArcs: true,
  plannedProjects: true,
  liveTelemetry: true,
  airTraffic: true,
  marineTraffic: true,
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

const isSmallViewport = () => typeof window !== "undefined" && window.innerWidth < 1024;

export const App: React.FC = () => {
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [liveTelemetry, setLiveTelemetry] = useState<LiveTelemetrySummary | null>(null);
  const [sensorThings, setSensorThings] = useState<SensorThingRecord[]>([]);
  const [phase, setPhase] = useState<AretianPhase>("diagnostics");
  const [viewMode, setViewMode] = useState<ViewMode>("technical");
  const [colorblindSafe, setColorblindSafe] = useState<boolean>(true);
  const [scopeId, setScopeId] = useState<string>("03");
  const [activeCitySlug, setActiveCitySlug] = useState<string>("");
  const [engineMode, setEngineMode] = useState<EngineMode>("deck3d");
  const [basemapMode, setBasemapMode] = useState<BasemapMode>("obsidian");

  const [leftCollapsed, setLeftCollapsed] = useState<boolean>(isSmallViewport);
  const [rightCollapsed, setRightCollapsed] = useState<boolean>(isSmallViewport);
  const [archOpen, setArchOpen] = useState(false);
  const [archMounted, setArchMounted] = useState(false);
  const [archInitialSection, setArchInitialSection] = useState<"governance" | "cad">("governance");
  const [chatOpen, setChatOpen] = useState(false);
  const [chatMounted, setChatMounted] = useState(false);
  const [language, setLanguage] = useState<"es" | "en">("en");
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
  const [activeMetric, setActiveMetric] = useState<AgebMetricKey>("city_science_index");
  const [layers, setLayers] = useState<LayerVisibility>(INITIAL_LAYERS);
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

  const [cameraTarget, setCameraTarget] = useState<CameraPreset | null>(null);
  const [inspection, setInspection] = useState<InspectResponse | null>(null);

  // Phase 2: Goals
  const [goalTargets, setGoalTargets] = useState({
    target_city15_score: 88,
    target_infill_share_pct: 68,
    target_ptar_reuse_pct: 72,
    target_rooftop_solar_pct: 38,
    target_suds_coverage_pct: 85,
  });
  const [goalGap, setGoalGap] = useState<GoalGapResponse | null>(null);

  // Phase 3: Scenarios (Best-Practice Playbooks & Data Bounds)
  const [scenarioName, setScenarioName] = useState<string>("COMPACT_SUSTAINABLE_2050");
  const [activePlaybookId, setActivePlaybookId] = useState<string | null>(null);
  const [enforceDataLimits, setEnforceDataLimits] = useState<boolean>(true);
  const [bestPractices, setBestPractices] = useState<BestPracticesResponse | null>(null);
  const [pinnedScenario, setPinnedScenario] = useState<{
    label: string;
    scopeId: string;
    targetYear: number;
    simulation: SimulationResponse;
  } | null>(null);
  const [targetYear, setTargetYear] = useState<number>(2050);
  const [customLevers, setCustomLevers] = useState<Record<string, number>>({});
  const [simulation, setSimulation] = useState<SimulationResponse | null>(null);
  const [simLoading, setSimLoading] = useState<boolean>(false);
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

  // Coupled Physics Workers (OGC API - Processes -> Cloud Run Jobs)
  const [physicsJobStatus, setPhysicsJobStatus] = useState<OgcPhysicsJobStatus | null>(null);
  const [physicsOverlay, setPhysicsOverlay] = useState<ActivePhysicsOverlay | null>(null);
  const [aiMapHighlight, setAiMapHighlight] = useState<ChatMapAction | null>(null);
  const [highlightedAgebCvegeo, setHighlightedAgebCvegeo] = useState<string | null>(null);
  const physicsRunTokenRef = useRef<number>(0);
  const preChatLayersRef = useRef<LayerVisibility | null>(null);
  const agebHighlightTimerRef = useRef<number | null>(null);

  useEffect(() => {
    document.documentElement.lang = language;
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

  const showToast = useCallback((msg: string) => {
    setStatusToast(msg);
    if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    toastTimerRef.current = window.setTimeout(() => {
      setStatusToast(null);
    }, 2800);
  }, []);

  const clearSelectionState = useCallback((clearPareto = false) => {
    setInspection(null);
    setSelectedH3Index(null);
    setTrackedTarget(null);
    setHighlightedAgebCvegeo(null);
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
            setPhysicsOverlay({ jobId: launch.jobID, processId, result: res });
            if (res.camera) setCameraTarget({ ...res.camera });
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
    [activeCitySlug, customLevers, scopeId, simulation],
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

  // Refresh Scenario Simulation when scope, scenario, playbook, data-limits toggle, year, levers, or language change
  useEffect(() => {
    setSimLoading(true);
    const ctrl = new AbortController();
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
          if (!ctrl.signal.aborted) setSimulation(res);
        })
        .catch((err) => {
          if (!ctrl.signal.aborted) console.warn("Simulation error:", err);
        })
        .finally(() => {
          if (!ctrl.signal.aborted) setSimLoading(false);
        });
    }, 120);
    return () => {
      window.clearTimeout(t);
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

  const handleScopeChange = useCallback(
    (newScope: string, cam?: CameraPreset) => {
      setActiveTourId(null);
      clearSelectionState(true);
      setScopeId(newScope);
      setActiveCitySlug("");
      if (cam) {
        setCameraTarget({ ...cam });
      } else if (overview) {
        const corMap: Record<string, CameraPreset> = {
          "CORR-SUR-CABOS": overview.municipalities["03008"]?.camera,
          "CORR-CENTRO-LA-PAZ": overview.municipalities["03003"]?.camera,
          "CORR-VALLE-COMONDU": overview.municipalities["03001"]?.camera,
          "CORR-NORTE-LORETO-MULEGE": overview.municipalities["03009"]?.camera,
        };
        if (corMap[newScope]) setCameraTarget({ ...corMap[newScope] });
      }
    },
    [clearSelectionState, overview],
  );

  const handleCityJump = useCallback(
    (citySlug: string) => {
      setActiveTourId(null);
      clearSelectionState(true);
      setActiveCitySlug(citySlug);
      if (!citySlug || !overview?.cities[citySlug]) return;
      const city = overview.cities[citySlug];
      setScopeId(city.municipality_code);
      setCameraTarget({ ...city.camera });
      showToast(`${city.name} · ${city.buildings_count.toLocaleString()} ${language === "en" ? "3D buildings" : "edificios 3D"}`);
    },
    [clearSelectionState, language, overview, showToast],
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
      TwinAPI.inspect({ lon, lat, building_pk: buildingPk, ageb_cvegeo: agebCvegeo })
        .then((res) => {
          const resolvedElev =
            terrainElevM != null
              ? Math.round(terrainElevM)
              : typeof res.building?.ground_elev_m === "number"
                ? Math.round(res.building.ground_elev_m)
                : null;
          setInspection({ ...res, terrain_elevation_m: resolvedElev });
          setRightCollapsed(false);
          if (typeof window !== "undefined" && window.innerWidth < 768) {
            setLeftCollapsed(true);
          }
          // U-03: Preserve active scenario / goals / recommendations tab when clicking the map;
          // PhaseTelemetryPanel renders the site inspector card non-destructively above active tabs.
        })
        .catch((err) => {
          console.warn("Inspect failed:", err);
        });
    },
    [],
  );

  const handleSelectScenario = useCallback((name: string) => {
    setActivePlaybookId(null);
    setScenarioName(name);
    setCustomLevers({});
  }, []);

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
    (agebCvegeo: string, cam: CameraPreset) => {
      setCameraTarget({ ...cam });
      setHighlightedAgebCvegeo(agebCvegeo);
      if (agebHighlightTimerRef.current) window.clearTimeout(agebHighlightTimerRef.current);
      agebHighlightTimerRef.current = window.setTimeout(() => {
        setHighlightedAgebCvegeo(null);
      }, 5200);
      handleInspectLocation(cam.lon, cam.lat, null, agebCvegeo);
      showToast(
        language === "en"
          ? `3D Polygon highlighted: AGEB ${agebCvegeo.slice(-4)} (5s)`
          : `Polígono 3D resaltado: AGEB ${agebCvegeo.slice(-4)} (5s)`,
      );
    },
    [handleInspectLocation, language, showToast],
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
        setAiMapHighlight(action);
      } else {
        setAiMapHighlight(null);
        showToast(`${language === "en" ? "Map synced" : "Mapa actualizado"} · ${action.title}`);
      }
      if (action.fly_to) {
        setEngineMode("deck3d");
        setCameraTarget({ ...action.fly_to });
      }
    },
    [clearAiOverlay, clearSelectionState, handleRunOptimize, language, layers, scopeId, showToast],
  );

  const handleStartTour = useCallback(
    (tourId: string) => {
      const target = tours.find((t) => t.id === tourId);
      clearSelectionState(Boolean(target?.scope_id && target.scope_id !== scopeId));
      setEngineMode("deck3d");
      if (target?.scope_id) {
        setScopeId(target.scope_id);
      }
      const tourCityMap: Record<string, string> = {
        el_tezal: "cabo_san_lucas",
        la_paz_malecon: "la_paz",
        loreto_bahia: "loreto",
      };
      if (tourCityMap[tourId]) {
        setActiveCitySlug(tourCityMap[tourId]);
      }
      setActiveTourId(tourId);
    },
    [clearSelectionState, scopeId, tours],
  );

  const handleResetStateView = useCallback(() => {
    setActiveTourId(null);
    setScopeId("03");
    setActiveCitySlug("");
    setInspection(null);
    setTrackedTarget(null);
    setSelectedH3Index(null);
    setCameraTarget(
      overview?.municipalities?.["03"]?.camera
        ? { ...overview.municipalities["03"].camera }
        : { lon: -111.75, lat: 25.35, zoom: 6.4, pitch: 44, bearing: -14 },
    );
  }, [overview]);

  const handleMapClickForPin = useCallback((lon: number, lat: number) => {
    setPendingPinCoords({ lon, lat });
    setPinPlacementMode(false);
    setParticipationOpen(true);
  }, []);

  const handleToggleLeft = useCallback(() => {
    setLeftCollapsed((c) => {
      const next = !c;
      if (!next && typeof window !== "undefined") {
        if (window.innerWidth < 768) {
          setRightCollapsed(true);
          setChatOpen(false);
        } else if (window.innerWidth < 1180) {
          setChatOpen(false);
        }
      }
      return next;
    });
  }, []);

  const wasCompactRef = useRef<boolean>(typeof window !== "undefined" ? window.innerWidth < 768 : false);

  useEffect(() => {
    const onResize = () => {
      const compact = window.innerWidth < 768;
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
      if (!next && typeof window !== "undefined" && window.innerWidth < 768) {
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
      if (next && typeof window !== "undefined") {
        if (window.innerWidth < 768) {
          setLeftCollapsed(true);
          setRightCollapsed(true);
          setParticipationOpen(false);
        } else if (window.innerWidth < 1180) {
          setLeftCollapsed(true);
        }
      }
      return next;
    });
  }, []);

  const handleBeforeOpenPopover = useCallback(() => {
    if (typeof window !== "undefined" && window.innerWidth < 768) {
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
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [handleToggleLeft, handleToggleRight, handleToggleChat]);

  const selectedAgebId =
    inspection?.ageb && typeof inspection.ageb.cvegeo_ageb === "string"
      ? inspection.ageb.cvegeo_ageb
      : null;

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

      {/* Edge-to-Edge Full-Bleed Dual-Engine 3D Spatial Canvas */}
      <main id="main-content" tabIndex={-1} className="absolute inset-0 h-full w-full">
        {engineMode === "deck3d" ? (
          <WebGLErrorBoundary
            fallbackTitle={
              language === "en"
                ? "Analytical 3D Viewer (MapLibre + deck.gl)"
                : "Visor 3D Analítico (MapLibre + deck.gl)"
            }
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
              physicsOverlay={physicsOverlay}
              aiMapHighlight={aiMapHighlight}
              onClearAiHighlight={clearAiOverlay}
              citizenPins={citizenPins}
              pendingPinCoords={pendingPinCoords}
              pinPlacementMode={pinPlacementMode}
              onMapClickForPin={handleMapClickForPin}
              onCancelPinPlacement={() => setPinPlacementMode(false)}
              selectedAgebId={selectedAgebId}
              highlightedAgebId={highlightedAgebCvegeo}
              scopeTotalBuildings={
                activeCitySlug && overview?.cities[activeCitySlug]
                  ? overview.cities[activeCitySlug].buildings_count
                  : scopeId !== "03" && overview?.municipalities[scopeId]
                    ? overview.municipalities[scopeId].buildings_3d_count
                    : overview?.state.buildings_3d_count || 396823
              }
              h3Resolution={h3Resolution}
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
                (typeof window !== "undefined" && window.innerWidth < 640 && (!leftCollapsed || !rightCollapsed))
              }
              onResetStateView={handleResetStateView}
              onMapError={showToast}
              tours={tours}
              activeTourId={activeTourId}
              onStartTour={handleStartTour}
              onStopTour={() => setActiveTourId(null)}
              onViewportChange={(bbox, z) => {
                setViewportBbox(bbox);
                setViewportZoom(z);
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
        onPhaseChange={setPhase}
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
        chatOpen={chatOpen}
        onToggleChat={handleToggleChat}
        language={language}
        onLanguageChange={setLanguage}
        onFlyTo={(cam) => setCameraTarget({ ...cam })}
        onBeforeOpenPopover={handleBeforeOpenPopover}
        onTrackTarget={(lon, lat, elevM, label, detail, mode) => {
          const resolvedMode = mode || ((elevM ?? 0) > 25 ? "air" : "marine");
          setTrackedTarget({
            mode: resolvedMode,
            label,
            lon,
            lat,
            elevM,
            detail: detail || "",
          });
          setRightCollapsed(false);
          if (typeof window !== "undefined" && window.innerWidth < 768) {
            setLeftCollapsed(true);
          }
          if (viewMode === "technical" && phase !== "diagnostics") {
            setPhase("diagnostics");
          }
          showToast(`${language === "en" ? "Tracking" : "Siguiendo"} · ${label}`);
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
          className="hig-glass-popover pointer-events-none fixed left-1/2 bottom-[74px] z-30 -translate-x-1/2 rounded-full px-3.5 py-1.5 text-[11.5px] font-medium text-[var(--hig-ink)] whitespace-nowrap"
        >
          {statusToast}
        </div>
      )}

      {/* Floating Left Apple Maps Sidebar */}
      <ChallengeLayerDock
          collapsed={leftCollapsed}
          onToggleCollapse={handleToggleLeft}
          viewMode={viewMode}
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
            onPhaseChange={setPhase}
            language={language}
            scopeId={scopeId}
            overview={overview}
            inspection={inspection}
            onClearInspection={() => {
              setInspection(null);
              setSelectedH3Index(null);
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
            onToggleScenarioImpactMap={() => setScenarioImpactMap((v) => !v)}
            targetYear={targetYear}
            onTargetYearChange={setTargetYear}
            customLevers={customLevers}
            onLeverChange={(k, v) => setCustomLevers((prev) => ({ ...prev, [k]: v }))}
            onResetLevers={() => setCustomLevers({})}
            simulation={simulation}
            simLoading={isSimStale}
            recommendations={recommendations}
            onClearActiveScenario={() => {
              setActivePlaybookId(null);
              setScenarioName("BAU_TENDENCIAL");
              setCustomLevers({});
            }}
            onFlyToAgebHighlight={handleFlyToAgebHighlight}
            physicsOverlay={physicsOverlay}
            physicsJobStatus={physicsJobStatus}
            onRunPhysicsProcess={handleRunPhysicsProcess}
            onClearPhysicsOverlay={() => {
              physicsRunTokenRef.current += 1;
              setPhysicsOverlay(null);
              setPhysicsJobStatus(null);
            }}
            onFlyTo={(cam) => setCameraTarget({ ...cam })}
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
        onFlyTo={(cam) => setCameraTarget({ ...cam })}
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
            onFlyTo={(cam) => setCameraTarget({ ...cam })}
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
            currentBbox={viewportBbox}
            currentZoom={viewportZoom}
            corridors={corridors}
            initialSection={archInitialSection}
            onStartTour={handleStartTour}
          />
        </Suspense>
      )}
    </div>
  );
};

export default App;
