import type {
  AgebMetricKey,
  AretianPhase,
  BasemapMode,
  CameraPreset,
  EngineMode,
  LayerVisibility,
  ViewMode,
} from "../types/twin";

export interface MunicipalityGeoRef {
  code: string;
  name: string;
  center: [number, number];
  camera: CameraPreset;
}

export const BCS_MUNICIPALITY_REFS: MunicipalityGeoRef[] = [
  {
    code: "03008",
    name: "Los Cabos",
    center: [-109.78, 23.02],
    camera: { lon: -109.75, lat: 23.03, zoom: 10.6, pitch: 46, bearing: -14 },
  },
  {
    code: "03003",
    name: "La Paz",
    center: [-110.3128, 24.1426],
    camera: { lon: -110.3128, lat: 24.1426, zoom: 11.2, pitch: 48, bearing: -15 },
  },
  {
    code: "03009",
    name: "Loreto",
    center: [-111.3489, 26.0127],
    camera: { lon: -111.3489, lat: 26.0127, zoom: 11.2, pitch: 46, bearing: -12 },
  },
  {
    code: "03001",
    name: "Comondú",
    center: [-111.6703, 25.0322],
    camera: { lon: -111.6703, lat: 25.0322, zoom: 10.6, pitch: 44, bearing: -8 },
  },
  {
    code: "03002",
    name: "Mulegé",
    center: [-112.2676, 27.3396],
    camera: { lon: -112.2676, lat: 27.3396, zoom: 9.8, pitch: 45, bearing: -10 },
  },
];

/** Derive canonical BCS scope code ("03" or 5-digit municipality INEGI code) from coordinates & zoom (X-01). */
export function deriveScopeFromCoords(
  lon: number,
  lat: number,
  zoom: number,
  fallbackScope = "03",
): string {
  if (!Number.isFinite(lon) || !Number.isFinite(lat)) return fallbackScope;
  if (zoom < 7.6) return "03";
  // Pacific corridor Todos Santos / El Pescadero belongs to La Paz (03003) despite low latitude
  if (lat >= 23.15 && lat <= 23.72 && lon <= -110.02 && lon >= -110.45) {
    return "03003";
  }
  // Los Cabos peninsula (Cabo San Lucas - San José del Cabo - La Ribera)
  if (lat < 23.66 && lon > -110.08) {
    return "03008";
  }
  // Nearest municipal centroid fallback inside zoomed corridors
  let bestCode = fallbackScope;
  let bestDist = Infinity;
  for (const ref of BCS_MUNICIPALITY_REFS) {
    const dx = (lon - ref.center[0]) * Math.cos((lat * Math.PI) / 180);
    const dy = lat - ref.center[1];
    const d2 = dx * dx + dy * dy;
    if (d2 < bestDist) {
      bestDist = d2;
      bestCode = ref.code;
    }
  }
  return bestCode;
}

export function municipalityNameForScope(scopeId: string): string {
  if (scopeId === "03") return "Baja California Sur";
  return BCS_MUNICIPALITY_REFS.find((r) => r.code === scopeId)?.name || scopeId;
}

export interface UrlTwinState {
  scope?: string;
  camera?: CameraPreset;
  metric?: AgebMetricKey;
  scenario?: string;
  year?: number;
  phase?: AretianPhase;
  layers?: string[];
  sel?: string;
  lang?: "es" | "en";
  mode?: ViewMode;
  engine?: EngineMode;
  basemap?: BasemapMode;
}

const VALID_METRICS = new Set<string>([
  "city_science_index",
  "city15_score",
  "fractality_score",
  "harmony_score",
  "landuse_entropy_score",
  "infill_homes_potential",
  "solar_mw",
  "surge_exposed_pct",
  "carrying_resilience_score",
  "density_hab_ha_2025",
  "irs_score_2025_eic_calibrated",
]);

const VALID_PHASES = new Set<string>(["diagnostics", "goals", "scenarios", "recommendations"]);

export function parseUrlState(search: string): UrlTwinState {
  const qs = new URLSearchParams(search || "");
  const out: UrlTwinState = {};

  const scope = qs.get("scope");
  if (scope && /^(03|03001|03002|03003|03008|03009)$/.test(scope)) {
    out.scope = scope;
  }

  const lat = Number(qs.get("lat"));
  const lon = Number(qs.get("lon"));
  const z = Number(qs.get("z"));
  if (Number.isFinite(lat) && Number.isFinite(lon) && Math.abs(lat) > 0 && Math.abs(lon) > 0) {
    const pitch = Number(qs.get("pitch"));
    const bearing = Number(qs.get("bearing"));
    out.camera = {
      lat,
      lon,
      zoom: Number.isFinite(z) && z >= 4 && z <= 20 ? z : 11,
      pitch: Number.isFinite(pitch) ? pitch : 46,
      bearing: Number.isFinite(bearing) ? bearing : -12,
    };
  }

  const metric = qs.get("metric");
  if (metric && VALID_METRICS.has(metric)) {
    out.metric = metric as AgebMetricKey;
  }

  const scenario = qs.get("scenario");
  if (scenario) out.scenario = scenario;

  const year = Number(qs.get("year"));
  if (Number.isFinite(year) && year >= 2025 && year <= 2050) out.year = year;

  const phase = qs.get("phase");
  if (phase && VALID_PHASES.has(phase)) out.phase = phase as AretianPhase;

  const layers = qs.get("layers");
  if (layers) {
    out.layers = layers
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
  }

  const sel = qs.get("sel");
  if (sel) out.sel = sel;

  const lang = qs.get("lang");
  if (lang === "es" || lang === "en") out.lang = lang;

  const mode = qs.get("mode");
  if (mode === "technical" || mode === "citizen") out.mode = mode;

  const engine = qs.get("engine");
  if (engine === "deck3d" || engine === "cesium3d") out.engine = engine;

  const basemap = qs.get("basemap");
  if (basemap === "obsidian" || basemap === "satellite" || basemap === "terrain") out.basemap = basemap;

  return out;
}

export function buildShareableUrl(state: {
  origin: string;
  pathname: string;
  scopeId: string;
  camera: CameraPreset;
  metric: AgebMetricKey;
  scenarioName: string;
  targetYear: number;
  phase: AretianPhase;
  layers: LayerVisibility;
  selectedAgeb?: string | null;
  language: "es" | "en";
  viewMode: ViewMode;
  engineMode: EngineMode;
  basemapMode: BasemapMode;
}): string {
  const qs = new URLSearchParams();
  qs.set("scope", state.scopeId);
  qs.set("lat", state.camera.lat.toFixed(4));
  qs.set("lon", state.camera.lon.toFixed(4));
  qs.set("z", state.camera.zoom.toFixed(2));
  if (state.camera.pitch != null) qs.set("pitch", String(Math.round(state.camera.pitch)));
  if (state.camera.bearing != null) qs.set("bearing", String(Math.round(state.camera.bearing)));
  qs.set("metric", state.metric);
  qs.set("scenario", state.scenarioName);
  qs.set("year", String(state.targetYear));
  qs.set("phase", state.phase);
  const enabledLayers = (Object.keys(state.layers) as (keyof LayerVisibility)[]).filter((k) => state.layers[k]);
  if (enabledLayers.length > 0) qs.set("layers", enabledLayers.join(","));
  if (state.selectedAgeb) qs.set("sel", state.selectedAgeb);
  qs.set("lang", state.language);
  qs.set("mode", state.viewMode);
  qs.set("engine", state.engineMode);
  qs.set("basemap", state.basemapMode);
  return `${state.origin}${state.pathname}?${qs.toString()}`;
}
