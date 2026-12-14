import React, { useMemo, useState } from "react";
import {
  Building2,
  ChevronDown,
  ChevronLeft,
  Droplets,
  Eye,
  Factory,
  Footprints,
  Hexagon,
  Mountain,
  RotateCcw,
  Route,
  Search,
  X,
} from "lucide-react";
import type {
  AgebMetricKey,
  CameraPreset,
  ChallengeId,
  EngineMode,
  H3ResolutionMode,
  LayerVisibility,
  OverviewResponse,
  ViewMode,
} from "../types/twin";
import { METRIC_CATALOG, getMetricGradientCss } from "../utils/colorScales";
import { STAGE1_PILLARS } from "../data/stage1Framework";
import { fmtNumber } from "../utils/formatters";
import { IosSwitch } from "./IosSwitch";

interface Props {
  collapsed: boolean;
  onToggleCollapse: () => void;
  viewMode?: ViewMode;
  engineMode?: EngineMode;
  overview?: OverviewResponse | null;
  onSelectCity?: (slug: string) => void;
  onSelectScope?: (scopeId: string, cam?: CameraPreset) => void;
  onOpenScenarioTab?: () => void;
  onSelectScenario?: (scenarioName: string) => void;
  onSelectPlaybook?: (playbookId: string) => void;
  activeChallenge: ChallengeId;
  onSelectChallenge: (c: ChallengeId) => void;
  activeMetric: AgebMetricKey;
  onSelectMetric: (m: AgebMetricKey) => void;
  colorblindSafe: boolean;
  onToggleColorblindSafe: () => void;
  language: "es" | "en";
  layers: LayerVisibility;
  onToggleLayer: (k: keyof LayerVisibility) => void;
  onApplyLayerPreset?: (preset: Partial<LayerVisibility>, label: string) => void;
  extrusionScale: number;
  onExtrusionScaleChange: (v: number) => void;
  terrain3dEnabled: boolean;
  onToggleTerrain3d: () => void;
  terrainExaggeration: number;
  onTerrainExaggerationChange: (v: number) => void;
  agebs3dMode: boolean;
  onToggleAgebs3d: () => void;
  h3Resolution: H3ResolutionMode;
  onH3ResolutionChange: (res: H3ResolutionMode) => void;
  h3Extruded: boolean;
  onToggleH3Extruded: () => void;
  activeH3Resolution: number;
  h3Stats: { count: number; hexAreaKm2: number; hexEdgeKm: number } | null;
  h3Loading?: boolean;
}

const CHALLENGES: {
  id: ChallengeId;
  labelEs: string;
  labelEn: string;
  icon: React.ReactNode;
  tintCls: string;
  defaultMetric: AgebMetricKey;
  metrics: AgebMetricKey[];
}[] = [
  {
    id: "housing_land",
    labelEs: "Vivienda y Suelo",
    labelEn: "Housing & Land Use",
    icon: <Building2 className="h-3.5 w-3.5" />,
    tintCls: "bg-[#0A84FF]/18 text-[var(--hig-accent)]",
    defaultMetric: "infill_homes_potential",
    metrics: ["infill_homes_potential", "density_hab_ha_2025", "irs_score_2025_eic_calibrated", "city_science_index"],
  },
  {
    id: "urban_form_15m",
    labelEs: "Forma Urbana 15-Min",
    labelEn: "15-Min Urban Form",
    icon: <Footprints className="h-3.5 w-3.5" />,
    tintCls: "bg-[#30D158]/18 text-[var(--hig-green)]",
    defaultMetric: "city15_score",
    metrics: ["city15_score", "fractality_score", "harmony_score", "landuse_entropy_score"],
  },
  {
    id: "economy_clusters",
    labelEs: "Economía y Clústeres",
    labelEn: "Economy & Clusters",
    icon: <Factory className="h-3.5 w-3.5" />,
    tintCls: "bg-[#FF9F0A]/18 text-[var(--hig-amber)]",
    defaultMetric: "city_science_index",
    metrics: ["city_science_index", "landuse_entropy_score", "density_hab_ha_2025", "irs_score_2025_eic_calibrated"],
  },
  {
    id: "water_energy_climate",
    labelEs: "Agua, Energía y Clima",
    labelEn: "Water, Energy & Climate",
    icon: <Droplets className="h-3.5 w-3.5" />,
    tintCls: "bg-[#64D2FF]/18 text-[var(--hig-cyan)]",
    defaultMetric: "carrying_resilience_score",
    metrics: ["carrying_resilience_score", "solar_mw", "surge_exposed_pct"],
  },
  {
    id: "mobility_corridors",
    labelEs: "Movilidad y Corredores",
    labelEn: "Mobility & Corridors",
    icon: <Route className="h-3.5 w-3.5" />,
    tintCls: "bg-[#BF5AF2]/18 text-[#BF5AF2]",
    defaultMetric: "city15_score",
    metrics: ["city15_score", "fractality_score", "carrying_resilience_score"],
  },
];

interface LayerGroupDef {
  id: string;
  titleEn: string;
  titleEs: string;
  defaultOpen: boolean;
  items: {
    key: keyof LayerVisibility;
    labelEs: string;
    labelEn: string;
    count: string;
    dot: string;
  }[];
}

const LAYER_GROUPS: LayerGroupDef[] = [
  {
    id: "core_urban",
    titleEn: "Core Urban & 3D",
    titleEs: "Urbano Base y 3D",
    defaultOpen: true,
    items: [
      { key: "h3Grid", labelEs: "Malla Hexagonal Uber H3", labelEn: "Uber H3 Hex Grid", count: "R5–R9", dot: "bg-[#5856D6]" },
      { key: "buildings3d", labelEs: "Edificios 3D Reales", labelEn: "3D Real Buildings", count: "396,823", dot: "bg-[#007AFF]" },
      { key: "topographyContours", labelEs: "Curvas de Nivel (10m/200m)", labelEn: "Elevation Contours (10m/200m)", count: "5,724", dot: "bg-[#A2845E]" },
      { key: "agebs", labelEs: "AGEBs Ciencia Urbana", labelEn: "City Science AGEBs", count: "1,155", dot: "bg-[#30D158]" },
      { key: "zoning", labelEs: "Zonificación CUS/COS", labelEn: "PMDU Zoning CUS/COS", count: "79,515", dot: "bg-[#FF9F0A]" },
      { key: "landTenure", labelEs: "Ejidos RAN & Reservas", labelEn: "Ejidos & Land Reserves", count: "124", dot: "bg-[#B25000]" },
      { key: "parksPublicSpace", labelEs: "Parques y Acceso a Playas", labelEn: "Parks & Beach Access", count: "1,458", dot: "bg-[#34C759]" },
      { key: "services", labelEs: "Equipamiento Esencial", labelEn: "Essential Services", count: "3,510", dot: "bg-[#32ADE6]" },
    ],
  },
  {
    id: "water",
    titleEn: "Water & Hydrology",
    titleEs: "Agua e Hidrología",
    defaultOpen: true,
    items: [
      { key: "aquifers", labelEs: "Acuíferos CONAGUA", labelEn: "CONAGUA Aquifers", count: "40", dot: "bg-[#0A84FF]" },
      { key: "tandeo", labelEs: "Tandeo OOMSAPAS LPZ", labelEn: "La Paz Rationing Zones", count: "280", dot: "bg-[#FF453A]" },
      { key: "waterNetworkLc", labelEs: "Red Agua y Morada Cabos", labelEn: "Los Cabos Water & Purple", count: "3,614", dot: "bg-[#AF52DE]" },
      { key: "arroyosRivers", labelEs: "Arroyos y Cauces", labelEn: "Arroyos & Channels", count: "425", dot: "bg-[#00C7BE]" },
    ],
  },
  {
    id: "climate_risk",
    titleEn: "Climate & Risk Atlas",
    titleEs: "Clima y Atlas de Riesgos",
    defaultOpen: true,
    items: [
      { key: "hazardAtlas", labelEs: "Inundación, Marea y Calor", labelEn: "Flood, Surge & Heat Atlas", count: "641", dot: "bg-[#FF3B30]" },
      { key: "liveTelemetry", labelEs: "Sensores OGC y Clima", labelEn: "OGC Weather & Sensors", count: "LIVE", dot: "bg-[#007AFF]" },
    ],
  },
  {
    id: "mobility",
    titleEn: "Mobility & Logistics",
    titleEs: "Movilidad y Logística",
    defaultOpen: true,
    items: [
      { key: "transit", labelEs: "Rutas y Paradas Transporte", labelEn: "Transit Routes & Stops", count: "1,170", dot: "bg-[#5856D6]" },
      { key: "mobilityArterials", labelEs: "Vialidades y Ciclovías", labelEn: "Arterials & Bikeways", count: "194", dot: "bg-[#FF9500]" },
      { key: "corridorArcs", labelEs: "Arcos Corredores BCS", labelEn: "Corridor Flow Arcs", count: "6", dot: "bg-[#32ADE6]" },
      { key: "airportsPortsMarinas", labelEs: "Aeropuertos, Puertos y Marinas", labelEn: "Airports, Ports & Marinas", count: "208", dot: "bg-[#007AFF]" },
    ],
  },
  {
    id: "energy_waste",
    titleEn: "Energy & Waste",
    titleEs: "Energía y Residuos",
    defaultOpen: false,
    items: [
      { key: "powerGrid", labelEs: "Red Eléctrica SIBCS", labelEn: "SIBCS Power Grid", count: "150", dot: "bg-[#FFCC00]" },
      { key: "plannedProjects", labelEs: "Desaladoras / Proyectos", labelEn: "Desal & Strategic Proj.", count: "9", dot: "bg-[#AF52DE]" },
      { key: "wasteManagement", labelEs: "Rellenos y Rutas Residuos", labelEn: "Landfills & Waste Routes", count: "175", dot: "bg-[#A2845E]" },
    ],
  },
  {
    id: "ecology_civic",
    titleEn: "Ecology, Heritage & Civic",
    titleEs: "Ecología, Patrimonio y Cívico",
    defaultOpen: false,
    items: [
      { key: "coastalEcosystems", labelEs: "Manglares, Ramsar y Arrecifes", labelEn: "Mangroves, Ramsar & Reefs", count: "955", dot: "bg-[#00C7BE]" },
      { key: "poer", labelEs: "UGAs POERBCS", labelEn: "POERBCS Eco Zones", count: "1,990", dot: "bg-[#30D158]" },
      { key: "anps", labelEs: "ANPs CONANP", labelEn: "Protected Areas (ANPs)", count: "76", dot: "bg-[#28CD41]" },
      { key: "culturalHeritage", labelEs: "Misiones, UNESCO y Arqueol.", labelEn: "Missions, UNESCO & Heritage", count: "66", dot: "bg-[#FF9500]" },
      { key: "citizenPins", labelEs: "Participación PMDU", labelEn: "PMDU Citizen Pins", count: "PMDU", dot: "bg-[#5856D6]" },
    ],
  },
  {
    id: "optional_air_marine",
    titleEn: "Optional · Air & Marine Traffic",
    titleEs: "Opcional · Monitoreo Aéreo y Portuario",
    defaultOpen: false,
    items: [
      { key: "airTraffic", labelEs: "Tráfico Aéreo Vivo (ADS-B)", labelEn: "Live Air Traffic (ADS-B)", count: "LIVE", dot: "bg-[#F59E0B]" },
      { key: "marineTraffic", labelEs: "Tráfico Marítimo Vivo (AIS)", labelEn: "Live Marine Traffic (AIS)", count: "LIVE", dot: "bg-[#007AFF]" },
    ],
  },
];

const CITIZEN_LAYER_KEYS: Set<keyof LayerVisibility> = new Set([
  "h3Grid",
  "buildings3d",
  "tandeo",
  "hazardAtlas",
  "parksPublicSpace",
  "services",
  "transit",
  "liveTelemetry",
  "citizenPins",
]);

// X-10: Explicitly zero non-preset layers so no preset ever leaves > 6 layers active
const ALL_LAYERS_OFF: LayerVisibility = {
  h3Grid: false,
  buildings3d: false,
  agebs: false,
  zoning: false,
  aquifers: false,
  tandeo: false,
  powerGrid: false,
  services: false,
  transit: false,
  poer: false,
  anps: false,
  corridorArcs: false,
  plannedProjects: false,
  liveTelemetry: false,
  airTraffic: false,
  marineTraffic: false,
  citizenPins: false,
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
  topographyContours: false,
};

const LAYER_PRESETS: {
  id: string;
  labelEn: string;
  labelEs: string;
  patch: Partial<LayerVisibility>;
}[] = [
  {
    id: "default",
    labelEn: "Default 3D",
    labelEs: "Base 3D",
    patch: {
      ...ALL_LAYERS_OFF,
      h3Grid: true,
      buildings3d: true,
      topographyContours: true,
      plannedProjects: true,
      liveTelemetry: true,
      citizenPins: true,
    },
  },
  {
    id: "water",
    labelEn: "Water Stress",
    labelEs: "Crisis Agua",
    patch: {
      ...ALL_LAYERS_OFF,
      aquifers: true,
      tandeo: true,
      waterNetworkLc: true,
      arroyosRivers: true,
      plannedProjects: true,
      agebs: true,
    },
  },
  {
    id: "climate",
    labelEn: "Climate & ANP",
    labelEs: "Clima y ANP",
    patch: {
      ...ALL_LAYERS_OFF,
      hazardAtlas: true,
      anps: true,
      coastalEcosystems: true,
      arroyosRivers: true,
      topographyContours: true,
      agebs: true,
    },
  },
  {
    id: "ops",
    labelEn: "Live Ops",
    labelEs: "Tráfico Vivo",
    patch: {
      ...ALL_LAYERS_OFF,
      liveTelemetry: true,
      airTraffic: true,
      marineTraffic: true,
      airportsPortsMarinas: true,
      mobilityArterials: true,
      transit: true,
    },
  },
];

function sliderFillBg(val: number, min: number, max: number, hex = "#007aff"): string {
  const pct = Math.max(0, Math.min(100, ((val - min) / Math.max(0.001, max - min)) * 100));
  return `linear-gradient(to right, ${hex} 0%, ${hex} ${pct}%, var(--hig-track-bg) ${pct}%, var(--hig-track-bg) 100%)`;
}

export const ChallengeLayerDock: React.FC<Props> = ({
  collapsed,
  onToggleCollapse,
  viewMode = "technical",
  engineMode = "deck3d",
  overview = null,
  onSelectCity,
  onSelectScope,
  onOpenScenarioTab,
  onSelectScenario,
  onSelectPlaybook,
  activeChallenge,
  onSelectChallenge,
  activeMetric,
  onSelectMetric,
  colorblindSafe,
  onToggleColorblindSafe,
  language,
  layers,
  onToggleLayer,
  onApplyLayerPreset,
  extrusionScale,
  onExtrusionScaleChange,
  terrain3dEnabled,
  onToggleTerrain3d,
  terrainExaggeration,
  onTerrainExaggerationChange,
  agebs3dMode,
  onToggleAgebs3d,
  h3Resolution,
  onH3ResolutionChange,
  h3Extruded,
  onToggleH3Extruded,
  activeH3Resolution,
  h3Stats,
  h3Loading = false,
}) => {
  const isEn = language === "en";
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>(() =>
    Object.fromEntries(LAYER_GROUPS.map((g) => [g.id, g.defaultOpen])),
  );
  const [layerQuery, setLayerQuery] = useState("");
  const [activeStage1Id, setActiveStage1Id] = useState<string | null>(null);
  const [stage1Expanded, setStage1Expanded] = useState(false);
  const [onlyActiveLayers, setOnlyActiveLayers] = useState(false);
  const [terrainExpanded, setTerrainExpanded] = useState(false);
  const [citizenShowAllLayers, setCitizenShowAllLayers] = useState(false);

  const isCitizen = viewMode === "citizen" && !citizenShowAllLayers;
  const isCesium = engineMode === "cesium3d";
  const CESIUM_COMPATIBLE_LAYERS = new Set<keyof LayerVisibility>([
    "buildings3d",
    "liveTelemetry",
    "airTraffic",
    "marineTraffic",
  ]);

  const unifiedSearch = useMemo(() => {
    const q = layerQuery.trim().toLowerCase();
    if (!q) return { metrics: [], places: [], actions: [] };

    const metrics = (Object.keys(METRIC_CATALOG) as AgebMetricKey[])
      .map((k) => ({ key: k, meta: METRIC_CATALOG[k] }))
      .filter(
        ({ key, meta }) =>
          key.toLowerCase().includes(q) ||
          meta.label.toLowerCase().includes(q) ||
          meta.shortLabel.toLowerCase().includes(q) ||
          meta.shortLabelEn.toLowerCase().includes(q) ||
          meta.unit.toLowerCase().includes(q),
      )
      .slice(0, 4);

    const places: { id: string; label: string; kind: "city" | "scope" }[] = [];
    if (overview) {
      Object.values(overview.cities || {}).forEach((c) => {
        if (c.name.toLowerCase().includes(q) || c.slug.includes(q)) {
          places.push({ id: c.slug, label: c.name, kind: "city" });
        }
      });
      Object.values(overview.municipalities || {}).forEach((m) => {
        if (m.name.toLowerCase().includes(q)) {
          places.push({ id: m.municipality_code, label: `${m.name} (Mun.)`, kind: "scope" });
        }
      });
    }

    const actionCatalog = [
      {
        id: "DIST-SOLAR",
        labelEs: "Acción: Distrito Solar + BESS en Techos",
        labelEn: "Action: Rooftop Solar + BESS District",
        keywords: "solar pv techo microgrid energia bcs",
        run: () => {
          onSelectMetric("solar_mw");
          if (!layers.agebs) onToggleLayer("agebs");
          onOpenScenarioTab?.();
        },
      },
      {
        id: "SCEN-COMPACT",
        labelEs: "Escenario: Compacta 15-Min & Resiliente 2050",
        labelEn: "Scenario: Compact 15-Min & Resilient 2050",
        keywords: "compacta 15-min infill escenario resiliente",
        run: () => {
          onSelectScenario?.("COMPACT_SUSTAINABLE_2050");
          onOpenScenarioTab?.();
        },
      },
      {
        id: "SCEN-BAU",
        labelEs: "Escenario: BAU Tendencial (Sprawl + Déficit)",
        labelEn: "Scenario: BAU Baseline (Sprawl & Deficit)",
        keywords: "bau tendencial sprawl deficit escenario",
        run: () => {
          onSelectScenario?.("BAU_TENDENCIAL");
          onOpenScenarioTab?.();
        },
      },
      {
        id: "PB-SUPERBLOCK",
        labelEs: "Playbook: Supermanzana Árida & Ciudad 15-Min",
        labelEn: "Playbook: Arid Superblock & 15-Min City",
        keywords: "supermanzana arida solar barcelona sombra",
        run: () => {
          onSelectPlaybook?.("BP_PARIS_BARCELONA_15MIN_SUPERZANA");
          onOpenScenarioTab?.();
        },
      },
    ];

    const actions = actionCatalog
      .filter(
        (a) =>
          a.keywords.includes(q) ||
          a.labelEs.toLowerCase().includes(q) ||
          a.labelEn.toLowerCase().includes(q),
      )
      .slice(0, 4);

    return { metrics, places: places.slice(0, 4), actions };
  }, [
    layerQuery,
    layers.agebs,
    onOpenScenarioTab,
    onSelectMetric,
    onSelectPlaybook,
    onSelectScenario,
    onToggleLayer,
    overview,
  ]);

  const filteredGroups = useMemo(() => {
    const q = layerQuery.trim().toLowerCase();
    return LAYER_GROUPS.map((grp) => {
      const items = grp.items.filter((it) => {
        if (isCitizen && !CITIZEN_LAYER_KEYS.has(it.key)) return false;
        if (onlyActiveLayers && !layers[it.key]) return false;
        if (!q) return true;
        return (
          it.labelEn.toLowerCase().includes(q) ||
          it.labelEs.toLowerCase().includes(q) ||
          grp.titleEn.toLowerCase().includes(q) ||
          grp.titleEs.toLowerCase().includes(q)
        );
      });
      return { ...grp, items };
    }).filter((g) => g.items.length > 0);
  }, [isCitizen, layerQuery, layers, onlyActiveLayers]);

  if (collapsed) {
    return null;
  }

  const toggleGroup = (gid: string) => {
    setOpenGroups((prev) => ({ ...prev, [gid]: !prev[gid] }));
  };

  const currentChallenge = CHALLENGES.find((c) => c.id === activeChallenge) || CHALLENGES[0];
  const metricMeta = METRIC_CATALOG[activeMetric];

  return (
    <aside
      aria-label={isEn ? "Urban challenges and map layers" : "Retos urbanos y capas del mapa"}
      className="hig-glass-sidebar pointer-events-auto absolute z-30 sm:z-20 flex flex-col overflow-hidden max-sm:inset-x-0 max-sm:bottom-0 max-sm:top-auto max-sm:w-full max-sm:max-h-[76vh] max-sm:rounded-b-none max-sm:rounded-t-[28px] sm:left-4 sm:top-[72px] sm:w-[300px] sm:max-h-[calc(100%-152px)] sm:rounded-[24px]"
    >
      {/* Mobile iOS Sheet Grabber */}
      <div
        aria-hidden="true"
        className="sm:hidden mx-auto mt-2.5 mb-1 h-1 w-9 shrink-0 rounded-full bg-[var(--hig-ink-3)]"
      />

      {/* Sidebar Header */}
      <div className="flex items-center justify-between border-b border-[var(--hig-divider)] px-4 py-3">
        <div>
          <p className="text-[10.5px] font-medium tracking-wide text-[var(--hig-ink-2)]">
            {viewMode === "citizen"
              ? isEn ? "Citizen Neighborhood View" : "Vista Ciudadana"
              : isEn ? "5 Urban Challenges" : "5 Retos Urbanos"}
          </p>
          <h2 className="text-[15px] font-semibold tracking-tight text-[var(--hig-ink)]">
            {viewMode === "citizen"
              ? isEn ? "Map Explorer" : "Explorador del Mapa"
              : isEn ? "City Science" : "Ciencia Urbana"}
          </h2>
        </div>
        <button
          type="button"
          onClick={onToggleCollapse}
          aria-label={isEn ? "Collapse left sidebar" : "Colapsar explorador"}
          className="hidden sm:flex h-7 w-7 items-center justify-center rounded-full bg-[var(--hig-pill-bg)] text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)] transition-colors cursor-pointer"
        >
          <ChevronLeft className="h-4 w-4" aria-hidden="true" />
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

      <div className="twin-scroll hig-scroll-fade overflow-y-auto p-3.5 space-y-3">
        {/* 5 Core Challenges — Shown in Technical Mode */}
        {viewMode !== "citizen" && (
          <div className="hig-content-group rounded-2xl divide-y divide-[var(--hig-divider)] overflow-hidden">
            {CHALLENGES.map((ch) => {
              const active = ch.id === activeChallenge;
              return (
                <button
                  key={ch.id}
                  type="button"
                  aria-pressed={active}
                  onClick={() => {
                    onSelectChallenge(ch.id);
                    onSelectMetric(ch.defaultMetric);
                  }}
                  className={`flex w-full items-center justify-between px-3 py-1.5 text-left text-[12px] transition-colors cursor-pointer ${
                    active
                      ? "bg-[var(--hig-accent)]/16 text-[var(--hig-ink)] font-semibold"
                      : "text-[var(--hig-ink-2)] hover:bg-[var(--hig-pill-bg)] hover:text-[var(--hig-ink)] font-medium"
                  }`}
                >
                  <span className="flex items-center gap-2 min-w-0">
                    <span
                      className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full ${ch.tintCls}`}
                      aria-hidden="true"
                    >
                      {ch.icon}
                    </span>
                    <span className="truncate">{isEn ? ch.labelEn : ch.labelEs}</span>
                  </span>
                  {active && (
                    <span className="h-2 w-2 shrink-0 rounded-full bg-[var(--hig-accent)]" aria-hidden="true" />
                  )}
                </button>
              );
            })}
          </div>
        )}

        {/* Stage 1 · 9 Strategic Pillars (Foster + Partners BCS 2050 Framework) */}
        {viewMode !== "citizen" && (
          <div className="hig-content-group rounded-2xl overflow-hidden">
            <button
              type="button"
              onClick={() => setStage1Expanded((v) => !v)}
              aria-expanded={stage1Expanded}
              className="flex w-full items-center justify-between px-3 py-2 text-left text-[11px] font-semibold text-[var(--hig-ink)] cursor-pointer hover:bg-[var(--hig-pill-bg)]/60 transition-colors"
            >
              <span className="truncate">
                {isEn ? "Stage 1 · 9 Strategic Pillars" : "Etapa 1 · 9 Pilares Estratégicos"}
              </span>
              <span className="flex items-center gap-1.5 shrink-0">
                <span className="rounded-full bg-[var(--hig-pill-bg)] px-1.5 py-0.5 text-[9.5px] font-mono-num text-[var(--hig-ink-3)]">
                  9
                </span>
                <ChevronDown
                  className={`h-3.5 w-3.5 text-[var(--hig-ink-3)] transition-transform ${stage1Expanded ? "rotate-180" : ""}`}
                  aria-hidden="true"
                />
              </span>
            </button>
            {stage1Expanded && (
              <div className="border-t border-[var(--hig-divider)] p-2.5 space-y-2">
                <div className="flex flex-wrap gap-1">
                  {STAGE1_PILLARS.map((p) => {
                    const isSel = activeStage1Id === p.id;
                    return (
                      <button
                        key={p.id}
                        type="button"
                        aria-pressed={isSel}
                        onClick={() => {
                          setActiveStage1Id(p.id);
                          onSelectChallenge(p.challengeId);
                          onSelectMetric(p.metric);
                          onApplyLayerPreset?.(p.layers, isEn ? `${p.verbEn} · ${p.pillarEn}` : `${p.verbEs} · ${p.pillarEs}`);
                        }}
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold transition-colors cursor-pointer ${
                          isSel
                            ? "bg-[var(--hig-accent)] text-white shadow-sm"
                            : "bg-[var(--hig-pill-bg)] text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)]"
                        }`}
                      >
                        {p.section} {isEn ? p.pillarEn : p.pillarEs}
                      </button>
                    );
                  })}
                </div>
                {activeStage1Id && (() => {
                  const sel = STAGE1_PILLARS.find((x) => x.id === activeStage1Id);
                  if (!sel) return null;
                  return (
                    <div className="rounded-xl bg-[var(--hig-pill-bg)]/70 px-2.5 py-1.5 text-[10px] leading-snug text-[var(--hig-ink-2)]">
                      <span className="font-bold text-[var(--hig-accent)]">
                        {isEn ? sel.verbEn : sel.verbEs} ({sel.dimension}):
                      </span>{" "}
                      {isEn ? sel.aspirationEn : sel.aspirationEs}
                    </div>
                  );
                })()}
              </div>
            )}
          </div>
        )}

        {/* Active 3D Metric Card — Shown in Technical Mode */}
        {viewMode !== "citizen" && (
          <div className="hig-content-group rounded-2xl p-3 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <p className="text-[11px] font-semibold text-[var(--hig-ink-2)]">
                {isEn ? "1. Indicator (Layer Data)" : "1. Indicador (Variable 3D)"}
              </p>
              <span className="rounded-full bg-[var(--hig-pill-bg)] px-2 py-0.5 text-[9.5px] font-semibold text-[var(--hig-ink-3)]">
                {isEn ? "Map" : "Mapa"}
              </span>
            </div>

            <div className="flex flex-wrap gap-1">
              {currentChallenge.metrics.map((mKey) => {
                const mm = METRIC_CATALOG[mKey];
                const isSel = mKey === activeMetric;
                return (
                  <button
                    key={mKey}
                    type="button"
                    aria-pressed={isSel}
                    onClick={() => onSelectMetric(mKey)}
                    className={`rounded-full px-2.5 py-1 max-sm:min-h-[44px] text-[10.5px] font-semibold transition-all cursor-pointer ${
                      isSel
                        ? "bg-[var(--hig-accent)] text-white shadow-sm"
                        : "bg-[var(--hig-pill-bg)] text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)]"
                    }`}
                  >
                    {isEn ? mm.shortLabelEn : mm.shortLabel}
                  </button>
                );
              })}
            </div>

            <p className="text-[10.5px] leading-snug text-[var(--hig-ink-2)]">
              {isEn ? metricMeta.descriptionEn : metricMeta.description}
            </p>

            {/* 2. Methodology Note + 3. Appearance (Okabe-Ito Palette) */}
            <div className="pt-0.5 space-y-2">
              <div
                className="h-1.5 w-full rounded-full ring-1 ring-[var(--hig-divider)]"
                style={{
                  background: getMetricGradientCss(metricMeta, colorblindSafe),
                }}
              />
              <div className="flex justify-between font-mono-num text-[9.5px] text-[var(--hig-ink-3)]">
                <span>0 {metricMeta.unit}</span>
                <span>{Math.round(metricMeta.maxValue / 2)} {metricMeta.unit}</span>
                <span>{metricMeta.maxValue}+ {metricMeta.unit}</span>
              </div>
              <div className="flex items-center justify-between gap-2 pt-1.5 border-t border-[var(--hig-divider)]">
                <span className="text-[10px] font-medium text-[var(--hig-ink-2)]">
                  {isEn ? "Appearance · Palette" : "Apariencia · Paleta"}
                </span>
                <button
                  type="button"
                  onClick={onToggleColorblindSafe}
                  aria-pressed={colorblindSafe}
                  className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold transition-colors cursor-pointer ${
                    colorblindSafe
                      ? "bg-[#FF9F0A]/20 text-[var(--hig-amber)] ring-1 ring-[#FF9F0A]/40"
                      : "bg-[var(--hig-pill-bg)] text-[var(--hig-ink-2)]"
                  }`}
                >
                  <Eye className="h-2.5 w-2.5" aria-hidden="true" />
                  <span>{colorblindSafe ? "Okabe-Ito (Daltonismo)" : isEn ? "Standard" : "Estándar"}</span>
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Compact Collapsible 3D Terrain & Extrusion Controls */}
        {/* 3D Terrain & Building Extrusion Controls (Hidden in Citizen Mode X-28, Disabled Note in Cesium X-14) */}
        {viewMode !== "citizen" && (
        <div className="hig-content-group rounded-2xl overflow-hidden">
          <div className="flex items-center justify-between px-3 py-2.5">
            <button
              type="button"
              onClick={() => setTerrainExpanded((v) => !v)}
              aria-expanded={terrainExpanded}
              className="flex flex-1 items-center gap-2 text-left text-[11.5px] font-semibold text-[var(--hig-ink)] cursor-pointer"
            >
              <Mountain className="h-3.5 w-3.5 text-[var(--hig-green)] shrink-0" aria-hidden="true" />
              <span className="truncate">{isEn ? "3D Terrain & Scale" : "Terreno 3D y Escala"}</span>
              <span className="font-mono-num text-[10px] font-semibold text-[var(--hig-green)]">
                {terrain3dEnabled ? `${terrainExaggeration.toFixed(1)}×` : isEn ? "Flat" : "Plano"}
              </span>
              <ChevronDown
                className={`h-3.5 w-3.5 text-[var(--hig-ink-3)] transition-transform ${terrainExpanded ? "rotate-180" : ""}`}
                aria-hidden="true"
              />
            </button>
            <IosSwitch
              checked={terrain3dEnabled}
              onChange={onToggleTerrain3d}
              ariaLabel={isEn ? "Enable 3D terrain elevation" : "Activar relieve de terreno 3D"}
              accent="green"
            />
          </div>

          {terrainExpanded && (
            <div className="border-t border-[var(--hig-divider)] px-3 py-3 space-y-2.5">
              <div className="space-y-1">
                <div className="flex items-center justify-between">
                  <label htmlFor="terrain-exag-slider" className="text-[11px] font-medium text-[var(--hig-ink-2)]">
                    {isEn ? "Terrain Vertical Scale" : "Escala Vertical Terreno"}
                  </label>
                  <span className="font-mono-num text-[11px] font-semibold text-[var(--hig-green)]">
                    {!terrain3dEnabled
                      ? isEn ? "Flat" : "Plano"
                      : terrainExaggeration === 1
                        ? "1.0× True"
                        : `${terrainExaggeration.toFixed(1)}×`}
                  </span>
                </div>
                <input
                  id="terrain-exag-slider"
                  aria-label={isEn ? "Terrain vertical exaggeration" : "Exageración vertical del terreno"}
                  type="range"
                  min={0.5}
                  max={3.0}
                  step={0.1}
                  disabled={!terrain3dEnabled}
                  value={terrainExaggeration}
                  onChange={(e) => onTerrainExaggerationChange(Number(e.target.value))}
                  style={{ background: sliderFillBg(terrainExaggeration, 0.5, 3.0, "#1d7a36") }}
                  className="ios-slider disabled:opacity-45"
                />
              </div>

              <div className="pt-2 border-t border-[var(--hig-divider)] space-y-2">
                <div className="flex items-center justify-between">
                  <label htmlFor="extrusion-slider" className="text-[11px] font-medium text-[var(--hig-ink-2)]">
                    {isEn ? "Building Extrusion" : "Extrusión Edificios"}
                  </label>
                  <span className="font-mono-num text-[11px] font-semibold text-[var(--hig-accent)]">
                    {extrusionScale.toFixed(1)}×
                  </span>
                </div>
                <input
                  id="extrusion-slider"
                  aria-label={isEn ? "3D extrusion scale" : "Factor de extrusión 3D"}
                  type="range"
                  min={0.5}
                  max={4.0}
                  step={0.1}
                  value={extrusionScale}
                  onChange={(e) => onExtrusionScaleChange(Number(e.target.value))}
                  style={{ background: sliderFillBg(extrusionScale, 0.5, 4.0, "#007aff") }}
                  className="ios-slider"
                />
                <label className="flex items-center justify-between pt-1.5 border-t border-[var(--hig-divider)] text-[11.5px] text-[var(--hig-ink-2)] cursor-pointer">
                  <span>{isEn ? "Extrude 3D AGEB Prisms" : "Extruir Prismas AGEB 3D"}</span>
                  <IosSwitch
                    checked={agebs3dMode}
                    onChange={onToggleAgebs3d}
                    ariaLabel={isEn ? "Extrude 3D AGEB Prisms" : "Extruir Prismas AGEB 3D"}
                    accent="blue"
                  />
                </label>
              </div>
            </div>
          )}
        </div>
        )}

        {/* Uber H3 Multi-Resolution Spatial Grid Control Card (Hidden in Citizen Mode X-28) */}
        {viewMode !== "citizen" && (
        <div className={`hig-content-group rounded-2xl p-3 space-y-2 ${isCesium ? "opacity-55 pointer-events-none" : ""}`}>
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 text-[11.5px] font-semibold text-[var(--hig-ink)]">
              <Hexagon className="h-3.5 w-3.5 text-[#5856D6] shrink-0" aria-hidden="true" />
              <span>{isEn ? "Uber H3 Spatial Grid" : "Malla Espacial Uber H3"}</span>
            </span>
            <IosSwitch
              checked={layers.h3Grid}
              onChange={() => onToggleLayer("h3Grid")}
              ariaLabel={isEn ? "Toggle Uber H3 spatial grid" : "Activar malla espacial Uber H3"}
              accent="blue"
            />
          </div>

          {layers.h3Grid && (
            <>
              <div
                role="group"
                aria-label={isEn ? "H3 hexagon resolution" : "Resolución hexagonal H3"}
                className="ios-segmented grid grid-cols-6 gap-0.5"
              >
                {(["auto", 5, 6, 7, 8, 9] as H3ResolutionMode[]).map((resOpt) => {
                  const active = h3Resolution === resOpt;
                  return (
                    <button
                      key={String(resOpt)}
                      type="button"
                      aria-pressed={active}
                      onClick={() => onH3ResolutionChange(resOpt)}
                      className={`min-h-[30px] max-sm:min-h-[44px] rounded-full py-1 font-mono-num text-[10px] font-semibold transition-all cursor-pointer ${
                        active
                          ? "ios-segment-active text-[var(--hig-ink)]"
                          : "text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)]"
                      }`}
                    >
                      {resOpt === "auto" ? "Auto" : `R${resOpt}`}
                    </button>
                  );
                })}
              </div>

              <div className="space-y-1.5 text-[10.5px]">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono-num text-[var(--hig-ink-2)]">
                    Res {activeH3Resolution}
                    {h3Stats && h3Stats.count > 0
                      ? ` · ${fmtNumber(h3Stats.hexAreaKm2, language, 2)} km²/hex · ${fmtNumber(h3Stats.count, language)} ${isEn ? "hex" : "celdas"}`
                      : ""}
                  </span>
                  {h3Loading && (
                    <span className="font-mono-num text-[9.5px] font-semibold text-[var(--hig-accent)] animate-pulse">
                      {isEn ? "Loading..." : "Cargando..."}
                    </span>
                  )}
                </div>
                <label className="flex items-center justify-between gap-2 min-h-[32px] max-sm:min-h-[44px] text-[11px] font-medium text-[var(--hig-ink-2)] cursor-pointer">
                  <span>{isEn ? "3D Hexagonal Prisms" : "Prismas Hexagonales 3D"}</span>
                  <IosSwitch
                    checked={h3Extruded}
                    onChange={onToggleH3Extruded}
                    ariaLabel={isEn ? "Extrude 3D H3 hex prisms" : "Extruir prismas H3 3D"}
                    accent="blue"
                  />
                </label>
              </div>
            </>
          )}
        </div>
        )}

        {/* Photorealistic Globe Notice (X-14) */}
        {isCesium && (
          <div
            role="note"
            className="rounded-xl border border-[#FF9F0A]/45 bg-[#FF9F0A]/12 px-3 py-2 text-[10.5px] leading-snug text-[var(--hig-ink)]"
          >
            {isEn
              ? "Photorealistic 3D Globe mode: analytical vector layers & H3 are unavailable here (switch to Analytical 3D to view them)."
              : "Globo Fotorrealista activo: las capas vectoriales y H3 no aplican en este modo (cambia a 3D Analítico para verlas)."}
          </div>
        )}

        {/* Geospatial Layer Presets, Search & Toggles */}
        <div className="space-y-2">
          <div className="flex items-center justify-between px-1">
            <p className="text-[11px] font-semibold tracking-wide text-[var(--hig-ink-3)]">
              {isCitizen
                ? isEn ? "Neighborhood Layers" : "Capas de Colonia"
                : isEn ? "Geospatial Layers" : "Capas Geoespaciales"}
            </p>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => setOnlyActiveLayers((v) => !v)}
                aria-pressed={onlyActiveLayers}
                className={`rounded-full px-2 py-0.5 text-[9.5px] font-semibold transition-colors cursor-pointer ${
                  onlyActiveLayers
                    ? "bg-[var(--hig-accent)] text-white"
                    : "bg-[var(--hig-pill-bg)] text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)]"
                }`}
              >
                {isEn ? "Active" : "Activas"} ({Object.values(layers).filter(Boolean).length}/{Object.keys(layers).length})
              </button>
              {onApplyLayerPreset && (
                <button
                  type="button"
                  title={isEn ? "Reset default layers" : "Restablecer capas"}
                  onClick={() =>
                    onApplyLayerPreset(
                      LAYER_PRESETS[0].patch,
                      isEn ? "Default 3D layers restored" : "Capas 3D base restablecidas",
                    )
                  }
                  className="flex h-5 w-5 items-center justify-center rounded-full bg-[var(--hig-pill-bg)] text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)] cursor-pointer"
                >
                  <RotateCcw className="h-2.5 w-2.5" aria-hidden="true" />
                </button>
              )}
            </div>
          </div>

          {/* 4 One-Click Thematic Presets (2x2 clean non-truncated pills) */}
          {viewMode !== "citizen" && onApplyLayerPreset && (
            <div className="grid grid-cols-2 gap-1.5">
              {LAYER_PRESETS.map((pr) => (
                <button
                  key={pr.id}
                  type="button"
                  onClick={() => onApplyLayerPreset(pr.patch, isEn ? pr.labelEn : pr.labelEs)}
                  className="rounded-xl bg-[var(--hig-pill-bg)] hover:bg-[var(--hig-pill-hover)] px-2.5 py-1.5 max-sm:min-h-[44px] text-[10.5px] font-semibold text-[var(--hig-ink)] truncate transition-colors cursor-pointer"
                >
                  {isEn ? pr.labelEn : pr.labelEs}
                </button>
              ))}
            </div>
          )}

          {/* Unified Search Bar (X-20: Layers + Variables + Places + Actions + Scenarios) */}
          <div className="ios-input flex items-center gap-1.5 rounded-full px-2.5 py-1.5">
            <Search className="h-3 w-3 text-[var(--hig-ink-3)] shrink-0" aria-hidden="true" />
            <input
              type="text"
              value={layerQuery}
              onChange={(e) => setLayerQuery(e.target.value)}
              aria-label={isEn ? "Search layers, variables, places & actions" : "Buscar capas, variables, lugares y acciones"}
              placeholder={isEn ? "Search layers, solar, cities..." : "Buscar capas, solar, ciudades, acciones..."}
              className="w-full bg-transparent text-[11px] text-[var(--hig-ink)] placeholder:text-[var(--hig-ink-3)] focus:outline-none"
            />
            {layerQuery && (
              <button
                type="button"
                onClick={() => setLayerQuery("")}
                aria-label={isEn ? "Clear filter" : "Limpiar filtro"}
                className="flex h-4 w-4 items-center justify-center rounded-full bg-[var(--hig-pill-bg)] text-[var(--hig-ink-2)] cursor-pointer"
              >
                <X className="h-2.5 w-2.5" />
              </button>
            )}
          </div>

          {layerQuery.trim().length > 0 &&
            (unifiedSearch.metrics.length > 0 ||
              unifiedSearch.actions.length > 0 ||
              unifiedSearch.places.length > 0) && (
              <div className="hig-content-group rounded-2xl p-2.5 space-y-2 text-[11px]">
                {unifiedSearch.metrics.length > 0 && (
                  <div className="space-y-1">
                    <p className="text-[9.5px] font-bold uppercase tracking-wide text-[var(--hig-ink-2)]">
                      {isEn ? "Variables & Metrics" : "Variables e Indicadores"}
                    </p>
                    {unifiedSearch.metrics.map(({ key, meta }) => (
                      <button
                        key={key}
                        type="button"
                        onClick={() => {
                          onSelectMetric(key);
                          if (!layers.agebs) onToggleLayer("agebs");
                        }}
                        className="flex w-full items-center justify-between rounded-lg bg-[var(--hig-pill-bg)] px-2 py-1 text-left hover:bg-[var(--hig-pill-hover)] cursor-pointer"
                      >
                        <span className="font-medium text-[var(--hig-ink)]">
                          {isEn ? meta.shortLabelEn : meta.shortLabel}
                        </span>
                        <span className="text-[9.5px] text-[var(--hig-accent)] font-semibold">{meta.unit}</span>
                      </button>
                    ))}
                  </div>
                )}
                {unifiedSearch.actions.length > 0 && (
                  <div className="space-y-1">
                    <p className="text-[9.5px] font-bold uppercase tracking-wide text-[var(--hig-ink-2)]">
                      {isEn ? "Actions & Scenarios" : "Acciones y Escenarios"}
                    </p>
                    {unifiedSearch.actions.map((act) => (
                      <button
                        key={act.id}
                        type="button"
                        onClick={act.run}
                        className="flex w-full items-center justify-between rounded-lg bg-[var(--hig-pill-bg)] px-2 py-1 text-left font-medium text-[var(--hig-ink)] hover:bg-[var(--hig-pill-hover)] cursor-pointer"
                      >
                        <span>{isEn ? act.labelEn : act.labelEs}</span>
                      </button>
                    ))}
                  </div>
                )}
                {unifiedSearch.places.length > 0 && (
                  <div className="space-y-1">
                    <p className="text-[9.5px] font-bold uppercase tracking-wide text-[var(--hig-ink-2)]">
                      {isEn ? "Places & Municipalities" : "Lugares y Municipios"}
                    </p>
                    {unifiedSearch.places.map((pl) => (
                      <button
                        key={pl.id}
                        type="button"
                        onClick={() => {
                          if (pl.kind === "city") onSelectCity?.(pl.id);
                          else onSelectScope?.(pl.id);
                        }}
                        className="flex w-full items-center justify-between rounded-lg bg-[var(--hig-pill-bg)] px-2 py-1 text-left font-medium text-[var(--hig-ink)] hover:bg-[var(--hig-pill-hover)] cursor-pointer"
                      >
                        <span>{pl.label}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}

          {filteredGroups.length === 0 &&
          unifiedSearch.metrics.length === 0 &&
          unifiedSearch.actions.length === 0 &&
          unifiedSearch.places.length === 0 ? (
            <p className="py-4 text-center text-[11px] text-[var(--hig-ink-3)]">
              {isEn ? "No matching layers, variables or places found." : "Sin coincidencias en capas, variables o lugares."}
            </p>
          ) : (
            filteredGroups.map((grp) => {
              const expanded = Boolean(openGroups[grp.id]) || layerQuery.trim().length > 0 || onlyActiveLayers;
              const activeCount = grp.items.filter((it) => layers[it.key]).length;
              return (
                <div key={grp.id} className="hig-content-group rounded-2xl overflow-hidden">
                  <button
                    type="button"
                    onClick={() => toggleGroup(grp.id)}
                    aria-expanded={expanded}
                    className="flex w-full items-center justify-between px-3 py-2 text-left text-[11px] font-semibold text-[var(--hig-ink)] hover:bg-[var(--hig-pill-bg)] transition-colors cursor-pointer"
                  >
                    <span className="truncate">{isEn ? grp.titleEn : grp.titleEs}</span>
                    <span className="flex items-center gap-1.5 shrink-0">
                      {activeCount > 0 && (
                        <span className="font-mono-num rounded-full bg-[var(--hig-accent)]/15 px-1.5 py-0.2 text-[9.5px] font-semibold text-[var(--hig-accent)]">
                          {activeCount}
                        </span>
                      )}
                      <ChevronDown
                        className={`h-3.5 w-3.5 text-[var(--hig-ink-3)] transition-transform ${expanded ? "rotate-180" : ""}`}
                        aria-hidden="true"
                      />
                    </span>
                  </button>
                  {expanded && (
                    <div className="divide-y divide-[var(--hig-divider)] border-t border-[var(--hig-divider)]">
                      {grp.items.map((lc) => {
                        const unavailableInCesium = isCesium && !CESIUM_COMPATIBLE_LAYERS.has(lc.key);
                        const on = layers[lc.key] && !unavailableInCesium;
                        const labelText = isEn ? lc.labelEn : lc.labelEs;
                        return (
                          <label
                            key={lc.key}
                            title={
                              unavailableInCesium
                                ? isEn
                                  ? "Unavailable in Photorealistic Globe mode"
                                  : "No disponible en modo Globo Fotorrealista"
                                : undefined
                            }
                            className={`flex items-center justify-between gap-2 px-3 py-1.5 text-[11px] transition-colors ${
                              unavailableInCesium
                                ? "opacity-45 cursor-not-allowed"
                                : "hover:bg-[var(--hig-pill-bg)] cursor-pointer"
                            }`}
                          >
                            <span className="flex items-center gap-2 min-w-0">
                              <span
                                className={`h-2 w-2 shrink-0 rounded-full ${lc.dot} ${on ? "opacity-100" : "opacity-35"}`}
                                aria-hidden="true"
                              />
                              <span className={`truncate ${on ? "text-[var(--hig-ink)] font-medium" : "text-[var(--hig-ink-2)]"}`}>
                                {labelText}
                              </span>
                            </span>
                            <span className="flex items-center gap-2 shrink-0">
                              <span className="font-mono-num text-[9.5px] text-[var(--hig-ink-3)]">
                                {unavailableInCesium
                                  ? isEn
                                    ? "N/A"
                                    : "No disp."
                                  : lc.count}
                              </span>
                              <IosSwitch
                                checked={on}
                                disabled={unavailableInCesium}
                                onChange={() => {
                                  if (!unavailableInCesium) onToggleLayer(lc.key);
                                }}
                                ariaLabel={labelText}
                                accent="green"
                              />
                            </span>
                          </label>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            })
          )}

          {viewMode === "citizen" && (
            <button
              type="button"
              onClick={() => setCitizenShowAllLayers((v) => !v)}
              className="w-full py-1.5 text-center text-[10.5px] font-medium text-[var(--hig-accent)] hover:underline cursor-pointer"
            >
              {citizenShowAllLayers
                ? isEn ? "Show simplified neighborhood layers" : "Ver solo capas ciudadanas"
                : isEn ? "Show all 28 technical layers" : "Mostrar las 28 capas técnicas"}
            </button>
          )}
        </div>
      </div>
    </aside>
  );
};
