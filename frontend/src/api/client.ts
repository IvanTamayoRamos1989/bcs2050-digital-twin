import type {
  AerialTour,
  ArchitectureResponse,
  BestPracticesResponse,
  BuildingRecord,
  ChatResponse,
  CitizenPin,
  ClientConfigResponse,
  CorridorPreset,
  CoverageResponse,
  DecisionCaseRecord,
  GoalGapResponse,
  GovernanceSummaryResponse,
  H3CellRecord,
  H3GridResponse,
  InspectResponse,
  LiveTelemetrySummary,
  MetadataCatalogResponse,
  OgcPhysicsJobResult,
  OgcPhysicsJobStatus,
  OgcPhysicsProcessId,
  OverviewResponse,
  ParamsCatalogResponse,
  ParticipationResponse,
  PreDictamenRequest,
  PreDictamenResponse,
  RecommendationsResponse,
  ScenarioOptimizeResponse,
  SensorThingsCollectionResponse,
  SimulationResponse,
  Tiles3DInfoResponse,
  ValidationReportResponse,
  ZoningParcelRecord,
} from "../types/twin";

const BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`API ${res.status}: ${txt}`);
  }
  return res.json() as Promise<T>;
}

export const TwinAPI = {
  getOverview: () => apiFetch<OverviewResponse>("/api/twin/overview"),
  getLayer: (layerId: string) => apiFetch<GeoJSON.FeatureCollection>(`/api/twin/layer/${layerId}`),
  getBuildings: (
    bbox: [number, number, number, number],
    limit = 6500,
    signal?: AbortSignal,
  ) => {
    const [minx, miny, maxx, maxy] = bbox;
    const qs = new URLSearchParams({
      minx: String(minx),
      miny: String(miny),
      maxx: String(maxx),
      maxy: String(maxy),
      limit: String(limit),
    });
    return apiFetch<{ count: number; buildings: BuildingRecord[] }>(`/api/twin/buildings?${qs}`, { signal });
  },
  getCityBuildingsCesium: (citySlug: string, limit = 2400) =>
    apiFetch<{ city_slug: string; count: number; buildings: BuildingRecord[] }>(
      `/api/twin/buildings/city/${encodeURIComponent(citySlug)}?limit=${limit}`,
    ),
  getZoning: (bbox: [number, number, number, number], limit = 3000, signal?: AbortSignal) => {
    const [minx, miny, maxx, maxy] = bbox;
    const qs = new URLSearchParams({
      minx: String(minx),
      miny: String(miny),
      maxx: String(maxx),
      maxy: String(maxy),
      limit: String(limit),
    });
    return apiFetch<{ count: number; parcels: ZoningParcelRecord[] }>(`/api/twin/zoning?${qs}`, { signal });
  },
  getH3Grid: (
    opts: {
      resolution: number;
      bbox?: [number, number, number, number] | null;
      munCode?: string | null;
      limit?: number;
    },
    signal?: AbortSignal,
  ) => {
    const qs = new URLSearchParams({
      resolution: String(opts.resolution),
      limit: String(opts.limit ?? 5000),
    });
    if (opts.bbox) {
      qs.set("minx", String(opts.bbox[0]));
      qs.set("miny", String(opts.bbox[1]));
      qs.set("maxx", String(opts.bbox[2]));
      qs.set("maxy", String(opts.bbox[3]));
    }
    if (opts.munCode && opts.munCode.length === 5) {
      qs.set("mun_code", opts.munCode);
    }
    return apiFetch<H3GridResponse>(`/api/twin/h3/grid?${qs}`, { signal });
  },
  getH3Cell: (h3Index: string) =>
    apiFetch<{ h3_index: string; resolution: number; cell: H3CellRecord; ring1_avg_csi: number | null; ring1_total_buildings: number }>(
      `/api/twin/h3/cell/${encodeURIComponent(h3Index)}`,
    ),
  inspect: (payload: { lon: number; lat: number; building_pk?: number | null; ageb_cvegeo?: string | null }) =>
    apiFetch<InspectResponse>("/api/twin/inspect", { method: "POST", body: JSON.stringify(payload) }),
  runPreDictamen: (payload: PreDictamenRequest) =>
    apiFetch<PreDictamenResponse>("/api/twin/pre-dictamen", { method: "POST", body: JSON.stringify(payload) }),
  openPreDictamenHtml: async (payload: PreDictamenRequest): Promise<void> => {
    const res = await fetch(`${BASE}/api/twin/pre-dictamen/html`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const txt = await res.text();
      throw new Error(`API ${res.status}: ${txt}`);
    }
    const html = await res.text();
    const blob = new Blob([html], { type: "text/html;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const win = window.open(url, "_blank", "noopener,noreferrer");
    if (!win) {
      const a = document.createElement("a");
      a.href = url;
      a.download = `pre_dictamen_bcs2050_${Date.now()}.html`;
      document.body.appendChild(a);
      a.click();
      a.remove();
    }
    window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
  },
  simulate: (
    payload: {
      scope_id: string;
      scenario_name: string;
      target_year: number;
      custom_levers?: Record<string, number> | null;
      enforce_data_limits?: boolean;
      playbook_id?: string | null;
      language?: "es" | "en";
    },
    signal?: AbortSignal,
  ) => apiFetch<SimulationResponse>("/api/twin/simulate", { method: "POST", body: JSON.stringify(payload), signal }),
  getBestPracticePlaybooks: (scopeId: string, language: "es" | "en" = "es", signal?: AbortSignal) =>
    apiFetch<BestPracticesResponse>(
      `/api/twin/scenarios/best-practices/${encodeURIComponent(scopeId)}?language=${language}`,
      { signal },
    ),
  optimizeScenarios: (
    payload: { scope_id: string; objective: "balanced_sdi" | "max_water" | "low_capex"; language?: "es" | "en" },
    signal?: AbortSignal,
  ) => apiFetch<ScenarioOptimizeResponse>("/api/twin/scenarios/optimize", { method: "POST", body: JSON.stringify(payload), signal }),
  exportScenarioBrief: async (payload: {
    scope_id: string;
    scenario_name: string;
    target_year: number;
    custom_levers?: Record<string, number> | null;
    enforce_data_limits?: boolean;
    playbook_id?: string | null;
    format: "markdown" | "json";
    language?: "es" | "en";
  }) => {
    const res = await fetch(`${BASE}/api/twin/scenarios/export-brief`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    const blob = await res.blob();
    const ext = payload.format === "json" ? "json" : "md";
    const filename = `bcs2050_scenario_brief_${payload.scope_id}_${payload.target_year}.${ext}`;
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1500);
    return { filename, bytes: blob.size };
  },
  compareScenarios: (scopeId: string) =>
    apiFetch<Record<string, unknown>>(`/api/twin/scenarios/compare/${encodeURIComponent(scopeId)}`),
  computeGoalGap: (payload: {
    scope_id: string;
    target_city15_score: number;
    target_infill_share_pct: number;
    target_ptar_reuse_pct: number;
    target_rooftop_solar_pct: number;
    target_suds_coverage_pct: number;
    language?: "es" | "en";
  }) => apiFetch<GoalGapResponse>("/api/twin/goal-gap", { method: "POST", body: JSON.stringify(payload) }),
  getRecommendations: (scopeId: string, language: "es" | "en" = "es", signal?: AbortSignal) =>
    apiFetch<RecommendationsResponse>(`/api/twin/recommendations/${encodeURIComponent(scopeId)}?language=${language}`, {
      signal,
    }),
  chat: (payload: {
    query: string;
    scope_id: string;
    scenario_name: string;
    language?: "es" | "en";
    active_analysis_id?: string | null;
    selected_feature_context?: Record<string, unknown> | null;
  }) =>
    apiFetch<ChatResponse>("/api/twin/chat", { method: "POST", body: JSON.stringify(payload) }),
  streamChat: async (
    payload: {
      query: string;
      scope_id: string;
      scenario_name: string;
      language?: "es" | "en";
      active_analysis_id?: string | null;
      selected_feature_context?: Record<string, unknown> | null;
    },
    callbacks: {
      onStatus?: (step: string, label: string, etaSeconds?: number) => void;
      onLayerAction?: (mapAction: ChatResponse["map_action"]) => void;
      onDelta?: (chunk: string, accumulated: string) => void;
      onDone?: (result: ChatResponse) => void;
    },
    signal?: AbortSignal,
  ): Promise<ChatResponse> => {
    const res = await fetch(`${BASE}/api/twin/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal,
    });
    if (!res.ok || !res.body) {
      const txt = await res.text().catch(() => "");
      throw new Error(`API ${res.status}: ${txt}`);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    let accText = "";
    let finalRes: ChatResponse | null = null;

    const handleLine = (line: string) => {
      const trimmed = line.trim();
      if (!trimmed) return;
      try {
        const evt = JSON.parse(trimmed) as {
          type?: string;
          step?: string;
          label?: string;
          eta_seconds?: number;
          map_action?: ChatResponse["map_action"];
          text?: string;
          payload?: ChatResponse;
        };
        if (evt.type === "status" && evt.label) {
          callbacks.onStatus?.(evt.step || "working", evt.label, evt.eta_seconds);
        } else if (evt.type === "layer_action") {
          callbacks.onLayerAction?.(evt.map_action || null);
        } else if (evt.type === "reset") {
          accText = "";
          callbacks.onDelta?.("", "");
        } else if (evt.type === "delta" && typeof evt.text === "string") {
          accText += evt.text;
          callbacks.onDelta?.(evt.text, accText);
        } else if (evt.type === "done" && evt.payload) {
          finalRes = evt.payload;
          callbacks.onDone?.(evt.payload);
        }
      } catch {
        // Ignore partial chunk JSON until newline
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      for (const ln of lines) handleLine(ln);
    }
    if (buffer.trim()) handleLine(buffer);
    if (!finalRes) {
      throw new Error("Stream ended without final payload");
    }
    return finalRes;
  },
  getParameters: (language: "es" | "en" = "es") =>
    apiFetch<ParamsCatalogResponse>(`/api/twin/parameters?language=${language}`),
  getStoredPlannerToken: (): string => {
    try {
      return window.sessionStorage.getItem("bcs2050_planner_token") || "";
    } catch {
      return "";
    }
  },
  setStoredPlannerToken: (token: string) => {
    try {
      if (token.trim()) {
        window.sessionStorage.setItem("bcs2050_planner_token", token.trim());
      } else {
        window.sessionStorage.removeItem("bcs2050_planner_token");
      }
    } catch {
      // Ignore storage failures in sandboxed browsers
    }
  },
  downloadProtectedExport: async (
    kind: "dxf" | "obj3d" | "bim-package" | "unreal-manifest",
    opts: { corridor?: string; bbox?: [number, number, number, number] | null; label?: string },
    tokenOverride?: string,
  ): Promise<{ filename: string; bytes: number }> => {
    const url = TwinAPI.buildExportUrl(kind, opts);
    const token = (tokenOverride ?? TwinAPI.getStoredPlannerToken()).trim();
    const headers: Record<string, string> = {};
    if (token) headers["X-BCS-Planner-Token"] = token;
    const res = await fetch(url, { headers });
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const err = (await res.json()) as { detail?: string };
        if (err.detail) detail = `${res.status}: ${err.detail}`;
      } catch {
        // Ignore parse error
      }
      throw new Error(detail);
    }
    const blob = await res.blob();
    const extMap: Record<typeof kind, string> = {
      dxf: "dxf",
      obj3d: "obj",
      "bim-package": "json",
      "unreal-manifest": "json",
    };
    const disp = res.headers.get("Content-Disposition") || "";
    const match = /filename="?([^";]+)"?/i.exec(disp);
    const filename = match?.[1] || `bcs2050_${opts.corridor || "export"}_${kind}.${extMap[kind]}`;
    const objUrl = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = objUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => URL.revokeObjectURL(objUrl), 1500);
    return { filename, bytes: blob.size };
  },
  getArchitecture: (language: "es" | "en" = "es") =>
    apiFetch<ArchitectureResponse>(`/api/twin/architecture?language=${language}`),
  getClientConfig: () => apiFetch<ClientConfigResponse>("/api/twin/client-config"),
  getGovernanceSummary: (language: "es" | "en" = "es") =>
    apiFetch<GovernanceSummaryResponse>(`/api/twin/governance/summary?language=${language}`),
  getParticipationPins: (opts?: {
    pmdu_period?: string;
    category?: string;
    include_pending?: boolean;
    plannerToken?: string;
  }) => {
    const qs = new URLSearchParams();
    if (opts?.pmdu_period) qs.set("pmdu_period", opts.pmdu_period);
    if (opts?.category) qs.set("category", opts.category);
    if (opts?.include_pending) qs.set("include_pending", "true");
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    const headers: Record<string, string> = {};
    if (opts?.plannerToken) headers["X-BCS-Planner-Token"] = opts.plannerToken;
    return apiFetch<ParticipationResponse>(`/api/twin/participation${suffix}`, { headers });
  },
  submitParticipationPin: (payload: {
    lon: number;
    lat: number;
    category: string;
    title: string;
    comment: string;
    pmdu_period: string;
    author_alias?: string;
  }) =>
    apiFetch<{
      pin: CitizenPin;
      persistence_backend: string;
      message_es: string;
      message_en: string;
    }>("/api/twin/participation", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  moderateParticipationPin: (
    pinId: string,
    payload: { action: "approve" | "reject"; moderator_note?: string },
    plannerToken?: string,
  ) => {
    const headers: Record<string, string> = {};
    if (plannerToken) headers["X-BCS-Planner-Token"] = plannerToken;
    return apiFetch<{ pin: CitizenPin; persistence_backend: string }>(
      `/api/twin/participation/${encodeURIComponent(pinId)}/moderate`,
      {
        method: "POST",
        headers,
        body: JSON.stringify(payload),
      },
    );
  },
  get3DTilesInfo: () => apiFetch<Tiles3DInfoResponse>("/api/twin/3dtiles/info"),
  getMetadata: () => apiFetch<MetadataCatalogResponse>("/api/twin/metadata"),
  getLiveTelemetry: () => apiFetch<LiveTelemetrySummary>("/api/twin/live/summary"),
  getSensorThings: () =>
    apiFetch<SensorThingsCollectionResponse>(
      "/FROST-Server/v1.1/Things?$expand=Locations,Datastreams($expand=Observations($top=1))",
    ),
  getTours: () => apiFetch<{ tours: AerialTour[]; corridors: Record<string, CorridorPreset> }>("/api/twin/tours"),
  executeOgcProcessAsync: (processId: OgcPhysicsProcessId, inputs: Record<string, unknown>) => {
    const token = TwinAPI.getStoredPlannerToken();
    const headers: Record<string, string> = { Prefer: "respond-async" };
    if (token) headers["X-BCS-Planner-Token"] = token;
    return apiFetch<OgcPhysicsJobStatus>(`/ogc/processes/${processId}/execution`, {
      method: "POST",
      headers,
      body: JSON.stringify({ inputs, mode: "async" }),
    });
  },
  getOgcJobStatus: (jobId: string) => apiFetch<OgcPhysicsJobStatus>(`/ogc/jobs/${encodeURIComponent(jobId)}`),
  getOgcJobResults: (jobId: string) => apiFetch<OgcPhysicsJobResult>(`/ogc/jobs/${encodeURIComponent(jobId)}/results`),
  buildExportUrl: (
    kind: "dxf" | "obj3d" | "bim-package" | "unreal-manifest",
    opts: { corridor?: string; bbox?: [number, number, number, number] | null; label?: string },
  ) => {
    const qs = new URLSearchParams();
    if (opts.corridor && opts.corridor !== "__viewport__") {
      qs.set("corridor", opts.corridor);
    } else if (opts.bbox) {
      qs.set("minx", String(opts.bbox[0]));
      qs.set("miny", String(opts.bbox[1]));
      qs.set("maxx", String(opts.bbox[2]));
      qs.set("maxy", String(opts.bbox[3]));
    } else {
      qs.set("corridor", "el_tezal");
    }
    if (opts.label) qs.set("label", opts.label);
    return `${BASE}/api/twin/export/${kind}?${qs.toString()}`;
  },
  buildH3ExportUrl: (
    resolution: number,
    format: "geojson" | "csv",
    bbox?: [number, number, number, number] | null,
  ) => {
    const qs = new URLSearchParams({
      resolution: String(resolution),
      format,
    });
    if (bbox) {
      qs.set("minx", String(bbox[0]));
      qs.set("miny", String(bbox[1]));
      qs.set("maxx", String(bbox[2]));
      qs.set("maxy", String(bbox[3]));
    }
    return `${BASE}/api/twin/h3/export?${qs.toString()}`;
  },
  getValidationReport: (language: "es" | "en" = "es") =>
    apiFetch<ValidationReportResponse>(`/api/twin/validation/report?language=${language}`),
  getCoverage: (scopeId: string) =>
    apiFetch<CoverageResponse>(`/api/twin/coverage/${encodeURIComponent(scopeId)}`),
  buildSelectionExportUrl: (opts: {
    collection?: "agebs" | "services";
    municipalities?: string[];
    fmt?: "geojson" | "csv";
    limit?: number;
  }) => {
    const qs = new URLSearchParams({
      collection: opts.collection || "agebs",
      fmt: opts.fmt || "geojson",
      limit: String(opts.limit ?? 1200),
    });
    if (opts.municipalities && opts.municipalities.length > 0) {
      qs.set("municipalities", opts.municipalities.join(","));
    }
    return `${BASE}/api/twin/export/selection?${qs.toString()}`;
  },
  listCases: () => {
    const token = TwinAPI.getStoredPlannerToken();
    const headers: Record<string, string> = {};
    if (token) headers["X-BCS-Planner-Token"] = token;
    return apiFetch<{ access_scope: string; cases: DecisionCaseRecord[] }>("/api/twin/cases", { headers });
  },
  saveCase: (payload: {
    case_id?: string | null;
    title: string;
    question: string;
    scope_id: string;
    geography_ids?: string[];
    scenario_id: string;
    analysis_id?: string | null;
    project_assumptions?: Record<string, unknown>;
    verified_facts?: Record<string, unknown>[];
    alternatives?: Record<string, unknown>[];
    unresolved_items?: Record<string, unknown>[];
    conclusion?: string;
    review_state?: "draft" | "reviewed" | "issued";
  }) => {
    const token = TwinAPI.getStoredPlannerToken();
    const headers: Record<string, string> = {};
    if (token) headers["X-BCS-Planner-Token"] = token;
    return apiFetch<DecisionCaseRecord>("/api/twin/cases", {
      method: "POST",
      headers,
      body: JSON.stringify(payload),
    });
  },
  resetCaseAssumptions: (caseId: string) => {
    const token = TwinAPI.getStoredPlannerToken();
    const headers: Record<string, string> = {};
    if (token) headers["X-BCS-Planner-Token"] = token;
    return apiFetch<DecisionCaseRecord>(
      `/api/twin/cases/${encodeURIComponent(caseId)}/reset-assumptions`,
      { method: "POST", headers },
    );
  },
};
