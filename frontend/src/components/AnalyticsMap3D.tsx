import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { MapboxOverlay } from "@deck.gl/mapbox";
import { H3HexagonLayer, Tile3DLayer } from "@deck.gl/geo-layers";
import { ArcLayer, GeoJsonLayer, IconLayer, LineLayer, PolygonLayer, ScatterplotLayer, TextLayer } from "@deck.gl/layers";
import { Box, Building2, ChevronLeft, ChevronRight, ChevronUp, Compass, Film, Layers, LocateFixed, Mountain, Pause, Play, Sparkles, Square, X } from "lucide-react";
import { TwinAPI } from "../api/client";
import { fmtAltitudeMetric, fmtNumber, humanizeCode } from "../utils/formatters";
import { buildMapStyle, getHillshadePaint, getSkySpec } from "../utils/mapStyles";
import type {
  ActionHighlightTarget,
  AerialTour,
  AerialTourWaypoint,
  AgebMetricKey,
  AretianPhase,
  BasemapMode,
  BuildingRecord,
  CameraPreset,
  ChatMapAction,
  CitizenPin,
  CorridorArc,
  H3CellRecord,
  H3ResolutionMode,
  LayerVisibility,
  LiveTelemetrySummary,
  PhysicsRunEntry,
  SensorThingRecord,
  SimulationResponse,
  ZoningParcelRecord,
} from "../types/twin";
import {
  METRIC_CATALOG,
  ZONING_CATEGORY_COLORS,
  ZONING_CATEGORY_COLORS_COLORBLIND,
  getBuildingColor,
  interpolateMetricColor,
} from "../utils/colorScales";

interface Props {
  cameraTarget: CameraPreset | null;
  basemapMode: BasemapMode;
  theme?: "dark" | "light";
  maptilerKey?: string;
  activeMetric: AgebMetricKey;
  colorblindSafe?: boolean;
  language?: "es" | "en";
  layers: LayerVisibility;
  extrusionScale: number;
  terrain3dEnabled?: boolean;
  terrainExaggeration?: number;
  agebs3dMode: boolean;
  phase: AretianPhase;
  simulation: SimulationResponse | null;
  scenarioImpactMap?: boolean;
  corridorArcs: CorridorArc[];
  liveTelemetry: LiveTelemetrySummary | null;
  sensorThings?: SensorThingRecord[];
  physicsRuns?: PhysicsRunEntry[];
  pickIsochroneOriginMode?: boolean;
  onMapClickForIsochroneOrigin?: (lon: number, lat: number) => void;
  onCancelIsochroneOrigin?: () => void;
  actionHighlight?: ActionHighlightTarget | null;
  aiMapHighlight?: ChatMapAction | null;
  onClearAiHighlight?: () => void;
  citizenPins?: CitizenPin[];
  pendingPinCoords?: { lon: number; lat: number } | null;
  pinPlacementMode?: boolean;
  onMapClickForPin?: (lon: number, lat: number) => void;
  onCancelPinPlacement?: () => void;
  selectedAgebId: string | null;
  highlightedAgebId?: string | null;
  activeScopeId?: string;
  scopeTotalBuildings?: number;
  h3Resolution?: H3ResolutionMode;
  onResetH3Auto?: () => void;
  h3Extruded?: boolean;
  selectedH3Index?: string | null;
  onSelectH3Index?: (idx: string | null) => void;
  onH3MetaChange?: (meta: { resolution: number; count: number; hexAreaKm2: number; hexEdgeKm: number; loading?: boolean }) => void;
  suppressHoverTooltip?: boolean;
  onResetStateView?: () => void;
  onMapError?: (msg: string) => void;
  tours?: AerialTour[];
  activeTourId?: string | null;
  onStartTour?: (tourId: string) => void;
  onStopTour?: () => void;
  onTourWaypointChange?: (wp: AerialTourWaypoint) => void;
  onViewportChange?: (bbox: [number, number, number, number], zoom: number, center?: [number, number]) => void;
  onOpenExportModal?: () => void;
  selectedPoint?: { lon: number; lat: number } | null;
  leftSidebarOpen?: boolean;
  rightSidebarOpen?: boolean;
  onInspectLocation: (
    lon: number,
    lat: number,
    buildingPk?: number | null,
    agebCvegeo?: string | null,
    terrainElevM?: number | null,
  ) => void;
  onQuickJumpCity: (citySlug: string) => void;
}

const AIRCRAFT_ICON_URL =
  "data:image/svg+xml;charset=utf-8," +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64"><path fill="#FFFFFF" d="M32 4c2.4 0 4 2.2 4 5.5v14.8l19 11.4c1.2.7 1.8 1.8 1.5 2.9-.3 1.1-1.3 1.6-2.7 1.2L36 34.8v13.2l6.2 4.6c.8.6 1.2 1.4.9 2.2-.3.7-1.1 1.1-2 .9L32 53.5l-9.1 2.2c-.9.2-1.7-.2-2-.9-.3-.8.1-1.6.9-2.2L28 48V34.8l-17.8 5c-1.4.4-2.4-.1-2.7-1.2-.3-1.1.3-2.2 1.5-2.9L28 24.3V9.5C28 6.2 29.6 4 32 4z"/></svg>',
  );

const VESSEL_ICON_URL =
  "data:image/svg+xml;charset=utf-8," +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64"><path fill="#FFFFFF" d="M32 5L47 43l-15-6-15 6L32 5z"/><circle fill="#FFFFFF" cx="32" cy="51" r="4.5"/></svg>',
  );

const TRAFFIC_ICON_MAPPING = {
  marker: { x: 0, y: 0, width: 64, height: 64, anchorY: 32, mask: true },
};

function rgbToCss(rgba: [number, number, number, number]): string {
  return `rgb(${rgba[0]}, ${rgba[1]}, ${rgba[2]})`;
}

function clampBcsBbox(bbox: [number, number, number, number] | null): [number, number, number, number] | null {
  if (!bbox) return null;
  const x0 = Math.max(-116.5, Math.min(bbox[0], bbox[2]));
  const y0 = Math.max(22.0, Math.min(bbox[1], bbox[3]));
  const x1 = Math.min(-108.5, Math.max(bbox[0], bbox[2]));
  const y1 = Math.min(28.8, Math.max(bbox[1], bbox[3]));
  if (x0 >= x1 || y0 >= y1) return null;
  return [x0, y0, x1, y1];
}

export const AnalyticsMap3D: React.FC<Props> = ({
  cameraTarget,
  basemapMode,
  theme = "light",
  maptilerKey = "",
  activeMetric,
  colorblindSafe = true,
  language = "en",
  layers,
  extrusionScale,
  terrain3dEnabled = true,
  terrainExaggeration = 1.5,
  agebs3dMode,
  phase,
  simulation,
  scenarioImpactMap = true,
  corridorArcs,
  liveTelemetry,
  sensorThings = [],
  physicsRuns = [],
  pickIsochroneOriginMode = false,
  onMapClickForIsochroneOrigin,
  onCancelIsochroneOrigin,
  actionHighlight = null,
  aiMapHighlight = null,
  onClearAiHighlight,
  citizenPins = [],
  pendingPinCoords = null,
  pinPlacementMode = false,
  onMapClickForPin,
  onCancelPinPlacement,
  selectedAgebId,
  highlightedAgebId = null,
  activeScopeId = "03",
  scopeTotalBuildings = 396823,
  h3Resolution = "auto",
  onResetH3Auto,
  h3Extruded = true,
  selectedH3Index = null,
  onSelectH3Index,
  onH3MetaChange,
  suppressHoverTooltip = false,
  onResetStateView,
  onMapError,
  tours,
  activeTourId,
  onStartTour,
  onStopTour,
  onTourWaypointChange,
  onViewportChange,
  onOpenExportModal,
  selectedPoint = null,
  leftSidebarOpen = false,
  rightSidebarOpen = false,
  onInspectLocation,
  onQuickJumpCity,
}) => {
  const isEn = language === "en";
  const [toursMenuOpen, setToursMenuOpen] = useState(false);
  const [citiesMenuOpen, setCitiesMenuOpen] = useState(false);
  const [legendOpen, setLegendOpen] = useState(false);
  const [isPitchFlat, setIsPitchFlat] = useState(false);
  const toursPopoverRef = useRef<HTMLDivElement | null>(null);
  const citiesPopoverRef = useRef<HTMLDivElement | null>(null);
  const prevMaptilerKeyRef = useRef<string>(maptilerKey);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const overlayRef = useRef<MapboxOverlay | null>(null);
  const abortBldgRef = useRef<AbortController | null>(null);
  const abortZoneRef = useRef<AbortController | null>(null);
  const abortH3Ref = useRef<AbortController | null>(null);
  const activeTourRef = useRef<string | null>(activeTourId ?? null);
  const onStopTourRef = useRef(onStopTour);
  const onViewportChangeRef = useRef(onViewportChange);
  const onInspectLocationRef = useRef(onInspectLocation);
  const onSelectH3IndexRef = useRef(onSelectH3Index);
  const onH3MetaChangeRef = useRef(onH3MetaChange);
  const onMapErrorRef = useRef(onMapError);
  const phaseRef = useRef<AretianPhase>(phase);
  const terrainActiveRef = useRef<boolean>(terrain3dEnabled && terrainExaggeration > 0);
  const tilesetErrorRef = useRef<boolean>(false);
  const pinPlacementModeRef = useRef<boolean>(pinPlacementMode);
  const onMapClickForPinRef = useRef(onMapClickForPin);
  const pickIsochroneOriginModeRef = useRef<boolean>(pickIsochroneOriginMode);
  const onMapClickForIsochroneOriginRef = useRef(onMapClickForIsochroneOrigin);
  const onTourWaypointChangeRef = useRef(onTourWaypointChange);
  const lastInspectHandledAtRef = useRef<number>(0);

  const queryRealElevation = useCallback((map: maplibregl.Map, lngLat: maplibregl.LngLatLike): number | null => {
    try {
      const rawDelta = map.queryTerrainElevation(lngLat);
      if (rawDelta == null || !Number.isFinite(rawDelta)) return null;
      const centerElev = (map as unknown as { transform?: { elevation?: number } }).transform?.elevation ?? 0;
      const exag = terrain3dEnabled && terrainExaggeration > 0 ? terrainExaggeration : 1.0;
      const absReal = (rawDelta + centerElev) / Math.max(0.01, exag);
      if (absReal < 0 && absReal > -2.0) return 0;
      return Math.max(0, Math.round(absReal));
    } catch {
      return null;
    }
  }, [terrain3dEnabled, terrainExaggeration]);

  const queryRealElevationRef = useRef(queryRealElevation);
  useEffect(() => {
    queryRealElevationRef.current = queryRealElevation;
  }, [queryRealElevation]);

  useEffect(() => {
    onInspectLocationRef.current = onInspectLocation;
  }, [onInspectLocation]);

  useEffect(() => {
    onSelectH3IndexRef.current = onSelectH3Index;
  }, [onSelectH3Index]);

  useEffect(() => {
    onH3MetaChangeRef.current = onH3MetaChange;
  }, [onH3MetaChange]);

  useEffect(() => {
    onMapErrorRef.current = onMapError;
  }, [onMapError]);

  useEffect(() => {
    if (suppressHoverTooltip) setHoverInfo(null);
  }, [suppressHoverTooltip]);

  // X-06: Clear any stale hover tooltip whenever city/scope, metric, basemap, theme, or mode changes, or on Esc
  useEffect(() => {
    setHoverInfo(null);
  }, [activeScopeId, activeMetric, basemapMode, theme, phase, h3Resolution, language]);

  useEffect(() => {
    const onEsc = (e: KeyboardEvent) => {
      if (e.key === "Escape") setHoverInfo(null);
    };
    window.addEventListener("keydown", onEsc);
    return () => window.removeEventListener("keydown", onEsc);
  }, []);

  useEffect(() => {
    pickIsochroneOriginModeRef.current = pickIsochroneOriginMode;
  }, [pickIsochroneOriginMode]);

  useEffect(() => {
    onMapClickForIsochroneOriginRef.current = onMapClickForIsochroneOrigin;
  }, [onMapClickForIsochroneOrigin]);

  useEffect(() => {
    onTourWaypointChangeRef.current = onTourWaypointChange;
  }, [onTourWaypointChange]);

  useEffect(() => {
    terrainActiveRef.current = terrain3dEnabled && terrainExaggeration > 0;
  }, [terrain3dEnabled, terrainExaggeration]);

  useEffect(() => {
    pinPlacementModeRef.current = pinPlacementMode;
  }, [pinPlacementMode]);

  useEffect(() => {
    onMapClickForPinRef.current = onMapClickForPin;
  }, [onMapClickForPin]);

  useEffect(() => {
    activeTourRef.current = activeTourId ?? null;
  }, [activeTourId]);

  useEffect(() => {
    onStopTourRef.current = onStopTour;
  }, [onStopTour]);

  useEffect(() => {
    onViewportChangeRef.current = onViewportChange;
  }, [onViewportChange]);

  useEffect(() => {
    phaseRef.current = phase;
    if (phase === "scenarios" && mapRef.current) {
      fetchViewportFeatures(mapRef.current);
    }
  }, [phase]);

  const [zoom, setZoom] = useState<number>(6.6);
  const [forceH3Urban, setForceH3Urban] = useState<boolean>(false);
  const [viewportBbox, setViewportBbox] = useState<[number, number, number, number] | null>(null);
  const [h3Cells, setH3Cells] = useState<H3CellRecord[]>([]);
  const [liveElevationM, setLiveElevationM] = useState<number | null>(null);
  const [styleVersion, setStyleVersion] = useState<number>(0);
  const [buildings, setBuildings] = useState<BuildingRecord[]>([]);
  const [zoning, setZoning] = useState<ZoningParcelRecord[]>([]);
  const [loadingBuildings, setLoadingBuildings] = useState(false);
  const [tourStepTitle, setTourStepTitle] = useState<string>("");
  const [tourStepNote, setTourStepNote] = useState<string>("");
  const [tourStepIndex, setTourStepIndex] = useState<number>(0);
  const [tourPaused, setTourPaused] = useState<boolean>(false);
  const [tileset3dUrl, setTileset3dUrl] = useState<string>(
    "https://storage.googleapis.com/bcs2050-3dtiles-public/bcs_buildings_v11/tileset.json",
  );
  const [tilesLoadedCount, setTilesLoadedCount] = useState<number>(0);
  const [tilesetError, setTilesetError] = useState<boolean>(false);

  const [geoCache, setGeoCache] = useState<Record<string, GeoJSON.FeatureCollection>>({});
  const [hoverInfo, setHoverInfo] = useState<{ x: number; y: number; title: string; lines: string[] } | null>(null);

  useEffect(() => {
    let cancelled = false;
    TwinAPI.get3DTilesInfo()
      .then((info) => {
        if (!cancelled && info.tileset_url) {
          setTileset3dUrl(info.tileset_url);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  const resolvedH3Res = useMemo<number>(() => {
    if (h3Resolution !== "auto") return h3Resolution;
    if (zoom < 7.8) return 5;
    if (zoom < 9.6) return 6;
    if (zoom < 11.4) return 7;
    if (zoom < 13.6) return 8;
    return 9;
  }, [h3Resolution, zoom]);

  const h3BboxKey =
    resolvedH3Res >= 8 && viewportBbox ? viewportBbox.map((n) => n.toFixed(2)).join(",") : "state";

  // Lazy-fetch static GeoJSON layers when enabled
  useEffect(() => {
    const needed: string[] = [];
    if (layers.agebs && !geoCache.agebs) needed.push("agebs");
    if (layers.aquifers && !geoCache.aquifers) needed.push("aquifers");
    if (layers.tandeo && !geoCache.tandeo) needed.push("tandeo");
    if (layers.powerGrid && !geoCache.power_lines) needed.push("power_lines", "substations", "power_plants");
    if (layers.plannedProjects && !geoCache.planned_projects) needed.push("planned_projects");
    if (layers.services && !geoCache.services) needed.push("services");
    if (layers.transit && !geoCache.transit_stops) needed.push("transit_stops", "transit_lines");
    if (layers.poer && !geoCache.poer_ugas) needed.push("poer_ugas");
    if (layers.anps && !geoCache.anps) needed.push("anps");
    if (layers.waterNetworkLc && !geoCache.water_network_lc) needed.push("water_network_lc");
    if (layers.arroyosRivers && !geoCache.arroyos_rivers) needed.push("arroyos_rivers");
    if (layers.hazardAtlas && !geoCache.hazard_atlas) needed.push("hazard_atlas");
    if (layers.parksPublicSpace && !geoCache.parks_public_space) needed.push("parks_public_space");
    if (layers.landTenure && !geoCache.land_tenure) needed.push("land_tenure");
    if (layers.mobilityArterials && !geoCache.mobility_arterials) needed.push("mobility_arterials");
    if (layers.airportsPortsMarinas && !geoCache.airports_ports_marinas) needed.push("airports_ports_marinas");
    if (layers.coastalEcosystems && !geoCache.coastal_ecosystems) needed.push("coastal_ecosystems");
    if (layers.culturalHeritage && !geoCache.cultural_heritage) needed.push("cultural_heritage");
    if (layers.wasteManagement && !geoCache.waste_routes_lpz) needed.push("waste_routes_lpz", "waste_sites");
    if (layers.topographyContours && !geoCache.topography_contours) needed.push("topography_contours");
    if (!geoCache.municipalities) needed.push("municipalities");

    if (needed.length === 0) return;
    let cancelled = false;
    Promise.all(
      Array.from(new Set(needed)).map(async (id) => {
        try {
          const fc = await TwinAPI.getLayer(id);
          return [id, fc] as const;
        } catch {
          return null;
        }
      }),
    ).then((entries) => {
      if (cancelled) return;
      setGeoCache((prev) => {
        const next = { ...prev };
        for (const item of entries) {
          if (item) next[item[0]] = item[1];
        }
        return next;
      });
    });
    return () => {
      cancelled = true;
    };
  }, [layers, geoCache]);

  // Fetch Uber H3 hexagonal grid when enabled
  const lastH3MetaRef = useRef<{ resolution: number; count: number; hexAreaKm2: number; hexEdgeKm: number } | null>(null);
  useEffect(() => {
    if (!layers.h3Grid) {
      abortH3Ref.current?.abort();
      setH3Cells([]);
      return;
    }
    abortH3Ref.current?.abort();
    const ctrl = new AbortController();
    abortH3Ref.current = ctrl;
    const rawBbox = resolvedH3Res >= 8 ? clampBcsBbox(viewportBbox) : null;
    const prevMeta = lastH3MetaRef.current;
    onH3MetaChangeRef.current?.({
      resolution: resolvedH3Res,
      count: prevMeta?.resolution === resolvedH3Res ? prevMeta.count : 0,
      hexAreaKm2: prevMeta?.resolution === resolvedH3Res ? prevMeta.hexAreaKm2 : 0,
      hexEdgeKm: prevMeta?.resolution === resolvedH3Res ? prevMeta.hexEdgeKm : 0,
      loading: true,
    });
    TwinAPI.getH3Grid(
      {
        resolution: resolvedH3Res,
        bbox: rawBbox,
        limit: resolvedH3Res === 9 ? 3500 : 5000,
      },
      ctrl.signal,
    )
      .then((res) => {
        const meta = {
          resolution: res.resolution,
          count: res.count,
          hexAreaKm2: res.hex_avg_area_km2,
          hexEdgeKm: res.hex_avg_edge_km,
        };
        lastH3MetaRef.current = meta;
        setH3Cells(res.cells || []);
        onH3MetaChangeRef.current?.({ ...meta, loading: false });
      })
      .catch((err) => {
        if ((err as { name?: string })?.name === "AbortError") return;
        onH3MetaChangeRef.current?.({
          resolution: resolvedH3Res,
          count: lastH3MetaRef.current?.count ?? 0,
          hexAreaKm2: lastH3MetaRef.current?.hexAreaKm2 ?? 0,
          hexEdgeKm: lastH3MetaRef.current?.hexEdgeKm ?? 0,
          loading: false,
        });
        onMapErrorRef.current?.(isEn ? "Failed to load Uber H3 grid" : "Error al cargar malla Uber H3");
      });
    return () => {
      ctrl.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [layers.h3Grid, resolvedH3Res, h3BboxKey]);

  const fetchViewportFeatures = useCallback((map: maplibregl.Map) => {
    const z = map.getZoom();
    const roundedZoom = Number(z.toFixed(1));
    setZoom(roundedZoom);
    const b = map.getBounds();
    const bbox: [number, number, number, number] = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()];
    const ctr = map.getCenter();
    setViewportBbox(bbox);
    onViewportChangeRef.current?.(bbox, roundedZoom, [ctr.lng, ctr.lat]);

    if (z >= 11.8 && (terrainActiveRef.current || phaseRef.current === "scenarios" || tilesetErrorRef.current)) {
      abortBldgRef.current?.abort();
      const ctrl = new AbortController();
      abortBldgRef.current = ctrl;
      setLoadingBuildings(true);
      const limit = z >= 14.2 ? 9500 : z >= 13.0 ? 6500 : 3500;
      TwinAPI.getBuildings(bbox, limit, ctrl.signal)
        .then((res) => {
          setBuildings(res.buildings);
          setLoadingBuildings(false);
        })
        .catch((err) => {
          setLoadingBuildings(false);
          if ((err as { name?: string })?.name !== "AbortError") {
            onMapErrorRef.current?.(isEn ? "Failed to load 3D buildings" : "Error al cargar edificios 3D");
          }
        });
    } else if (z < 11.8) {
      setBuildings([]);
    }

    if (z >= 12.6) {
      abortZoneRef.current?.abort();
      const zctrl = new AbortController();
      abortZoneRef.current = zctrl;
      TwinAPI.getZoning(bbox, 3000, zctrl.signal)
        .then((res) => setZoning(res.parcels))
        .catch((err) => {
          if ((err as { name?: string })?.name !== "AbortError") {
            onMapErrorRef.current?.(isEn ? "Failed to load PMDU zoning" : "Error al cargar zonificación");
          }
        });
    } else {
      setZoning([]);
    }
  }, []);

  const prevCameraTargetRef = useRef<CameraPreset | null>(cameraTarget);

  // Initialize MapLibre + MapboxOverlay once
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    let disposed = false;
    const initCam = cameraTarget;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: buildMapStyle(basemapMode, maptilerKey, theme, terrain3dEnabled, terrainExaggeration),
      center: initCam ? [initCam.lon, initCam.lat] : [-111.55, 25.15],
      zoom: initCam ? initCam.zoom : 6.6,
      pitch: initCam ? (initCam.pitch ?? 48) : 48,
      bearing: initCam ? (initCam.bearing ?? -14) : -14,
      maxPitch: 75,
      antialias: true,
      attributionControl: false,
      locale: !isEn
        ? {
            "NavigationControl.ResetBearing": "Restablecer norte",
            "NavigationControl.ZoomIn": "Acercar",
            "NavigationControl.ZoomOut": "Alejar",
            "AttributionControl.ToggleAttribution": "Atribución",
          }
        : undefined,
    });
    map.addControl(
      new maplibregl.AttributionControl({ compact: true, customAttribution: "BCS2050" }),
      "bottom-right",
    );
    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "bottom-right");

    const overlay = new MapboxOverlay({
      interleaved: false,
      layers: [],
    });
    map.addControl(overlay);

    let timer: number | null = null;
    let elevRaf: number | null = null;
    let styleRaf: number | null = null;
    const onMoveEnd = () => {
      if (timer) window.clearTimeout(timer);
      timer = window.setTimeout(() => {
        if (disposed) return;
        fetchViewportFeatures(map);
        setLiveElevationM(queryRealElevationRef.current(map, map.getCenter()));
      }, 200);
    };
    map.on("style.load", () => {
      if (styleRaf !== null) window.cancelAnimationFrame(styleRaf);
      styleRaf = window.requestAnimationFrame(() => {
        styleRaf = null;
        if (!disposed) setStyleVersion((v) => v + 1);
      });
    });
    map.on("load", () => {
      if (disposed) return;
      containerRef.current
        ?.querySelector(".maplibregl-ctrl-attrib")
        ?.classList.remove("maplibregl-compact-show");
      fetchViewportFeatures(map);
      setLiveElevationM(queryRealElevationRef.current(map, map.getCenter()));
    });
    map.on("idle", () => {
      if (disposed) return;
      setLiveElevationM((prev) => prev ?? queryRealElevationRef.current(map, map.getCenter()));
    });
    map.on("mousemove", (ev) => {
      if (elevRaf !== null || disposed) return;
      elevRaf = window.requestAnimationFrame(() => {
        elevRaf = null;
        if (disposed) return;
        const elev = queryRealElevationRef.current(map, ev.lngLat);
        if (elev !== null) {
          setLiveElevationM(elev);
        }
      });
    });
    map.on("moveend", onMoveEnd);
    const stopActiveTourOnUserInput = () => {
      setHoverInfo(null);
      if (activeTourRef.current) {
        onStopTourRef.current?.();
      }
    };
    map.on("dragstart", stopActiveTourOnUserInput);
    map.on("zoomstart", () => setHoverInfo(null));
    map.on("wheel", stopActiveTourOnUserInput);
    map.on("click", (ev) => {
      if (pickIsochroneOriginModeRef.current && onMapClickForIsochroneOriginRef.current) {
        onMapClickForIsochroneOriginRef.current(ev.lngLat.lng, ev.lngLat.lat);
        return;
      }
      if (pinPlacementModeRef.current && onMapClickForPinRef.current) {
        onMapClickForPinRef.current(ev.lngLat.lng, ev.lngLat.lat);
        return;
      }
      window.setTimeout(() => {
        if (disposed || Date.now() - lastInspectHandledAtRef.current < 90) return;
        const elev = queryRealElevationRef.current(map, ev.lngLat);
        lastInspectHandledAtRef.current = Date.now();
        onInspectLocationRef.current(ev.lngLat.lng, ev.lngLat.lat, null, null, elev);
      }, 45);
    });

    mapRef.current = map;
    overlayRef.current = overlay;

    return () => {
      disposed = true;
      if (timer) window.clearTimeout(timer);
      if (elevRaf !== null) window.cancelAnimationFrame(elevRaf);
      if (styleRaf !== null) window.cancelAnimationFrame(styleRaf);
      try {
        if (map.isMoving()) map.stop();
        map.removeControl(overlay);
      } catch {
        // Ignore teardown race during view engine swap
      }
      map.remove();
      mapRef.current = null;
      overlayRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Rebuild persistent style ONLY when runtime MapTiler key changes
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (prevMaptilerKeyRef.current === maptilerKey) return;
    prevMaptilerKeyRef.current = maptilerKey;
    map.setStyle(buildMapStyle(basemapMode, maptilerKey, theme, terrain3dEnabled, terrainExaggeration), {
      diff: false,
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [maptilerKey]);

  // Instant basemap / theme switching via native layer visibility (preserves terrain DEM drape cleanly)
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const syncVisibility = () => {
      const showLight = basemapMode === "obsidian" && theme === "light";
      const showDark = basemapMode === "obsidian" && theme === "dark";
      const showSat = basemapMode === "satellite";
      const showTopo = basemapMode === "terrain";

      const toggle = (id: string, visible: boolean) => {
        if (map.getLayer(id)) {
          map.setLayoutProperty(id, "visibility", visible ? "visible" : "none");
        }
      };

      toggle("base-light-layer", showLight);
      toggle("base-light-ref-layer", showLight);
      toggle("base-dark-layer", showDark);
      toggle("base-dark-ref-layer", showDark);
      toggle("base-sat-layer", showSat);
      toggle("base-sat-labels-layer", showSat);
      toggle("base-topo-layer", showTopo);

      if (map.getLayer("terrain-hillshade")) {
        const hs = getHillshadePaint(basemapMode, theme) || {};
        for (const [k, v] of Object.entries(hs)) {
          map.setPaintProperty("terrain-hillshade", k, v);
        }
      }
      if (typeof map.setSky === "function") {
        map.setSky(getSkySpec(theme));
      }
    };

    let rafId: number | null = null;
    const scheduleSync = () => {
      if (rafId !== null) window.cancelAnimationFrame(rafId);
      rafId = window.requestAnimationFrame(() => {
        rafId = null;
        if (mapRef.current === map) syncVisibility();
      });
    };

    if (map.isStyleLoaded()) {
      scheduleSync();
    } else {
      map.once("style.load", scheduleSync);
    }
    return () => {
      if (rafId !== null) window.cancelAnimationFrame(rafId);
    };
  }, [basemapMode, theme, styleVersion]);

  // Dismiss Tours / Cities popovers on outside click or Escape
  useEffect(() => {
    if (!toursMenuOpen && !citiesMenuOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setToursMenuOpen(false);
        setCitiesMenuOpen(false);
      }
    };
    const onDown = (e: MouseEvent) => {
      const t = e.target as Node;
      if (toursMenuOpen && toursPopoverRef.current && !toursPopoverRef.current.contains(t)) {
        setToursMenuOpen(false);
      }
      if (citiesMenuOpen && citiesPopoverRef.current && !citiesPopoverRef.current.contains(t)) {
        setCitiesMenuOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onDown);
    return () => {
      window.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onDown);
    };
  }, [toursMenuOpen, citiesMenuOpen]);

  // Dynamically toggle 3D Terrain DEM displacement & Hillshade intensity without full style reload
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    let rafId: number | null = null;
    const applyTerrain = () => {
      if (rafId !== null) window.cancelAnimationFrame(rafId);
      rafId = window.requestAnimationFrame(() => {
        rafId = null;
        if (mapRef.current !== map || !map.getSource("terrainDem")) return;
        const active = terrain3dEnabled && terrainExaggeration > 0;
        const curTerrain = map.getTerrain();
        const nextTerrain = active ? { source: "terrainDem", exaggeration: terrainExaggeration } : null;
        if ((curTerrain?.exaggeration ?? null) !== (nextTerrain?.exaggeration ?? null)) {
          map.setTerrain(nextTerrain);
        }
        if (map.getLayer("terrain-hillshade")) {
          map.setLayoutProperty("terrain-hillshade", "visibility", active ? "visible" : "none");
        }
        setLiveElevationM(queryRealElevation(map, map.getCenter()));
        if (active) {
          fetchViewportFeatures(map);
        }
      });
    };
    if (map.isStyleLoaded()) {
      applyTerrain();
    } else {
      map.once("style.load", applyTerrain);
    }
    return () => {
      if (rafId !== null) window.cancelAnimationFrame(rafId);
    };
  }, [terrain3dEnabled, terrainExaggeration, styleVersion, fetchViewportFeatures, queryRealElevation]);

  // Smooth camera flights (skip redundant initial target and defer until style ready to prevent re-entrant run error)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !cameraTarget) return;
    if (prevCameraTargetRef.current === cameraTarget) return;
    prevCameraTargetRef.current = cameraTarget;
    let rafId: number | null = null;
    const triggerFly = () => {
      if (rafId !== null) window.cancelAnimationFrame(rafId);
      rafId = window.requestAnimationFrame(() => {
        rafId = null;
        if (mapRef.current !== map) return;
        if (map.isMoving()) map.stop();
        map.flyTo({
          center: [cameraTarget.lon, cameraTarget.lat],
          zoom: cameraTarget.zoom,
          pitch: cameraTarget.pitch ?? 55,
          bearing: cameraTarget.bearing ?? -18,
          duration: 1100,
          essential: true,
        });
      });
    };
    if (map.isStyleLoaded()) {
      triggerFly();
    } else {
      map.once("load", triggerFly);
    }
    return () => {
      if (rafId !== null) window.cancelAnimationFrame(rafId);
    };
  }, [cameraTarget]);

  // InfraWorks / Lumion-style aerial urban planning fly-through sequence
  useEffect(() => {
    setTourStepIndex(0);
    setTourPaused(false);
  }, [activeTourId]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !activeTourId) {
      setTourStepTitle("");
      setTourStepNote("");
      return;
    }
    const tour = tours?.find((t) => t.id === activeTourId);
    if (!tour || tour.waypoints.length === 0) {
      setTourStepTitle("");
      setTourStepNote("");
      return;
    }
    if (tourStepIndex >= tour.waypoints.length) {
      setTourStepTitle("");
      setTourStepNote("");
      onStopTourRef.current?.();
      return;
    }

    const wp = tour.waypoints[tourStepIndex];
    const dur = tourStepIndex === 0 ? Math.min(2400, wp.duration_ms ?? 3000) : wp.duration_ms ?? 4800;
    setTourStepTitle(wp.title);
    const noteText =
      wp.summary ||
      tour.description ||
      (isEn
        ? `Zoom ${wp.zoom.toFixed(1)} · Pitch ${Math.round(wp.pitch)}° · Key BCS territorial corridor.`
        : `Zoom ${wp.zoom.toFixed(1)} · Inclinación ${Math.round(wp.pitch)}° · Corredor territorial clave de BCS.`);
    setTourStepNote(wp.key_datum ? `${noteText} (${wp.key_datum})` : noteText);
    onTourWaypointChangeRef.current?.(wp);

    if (map.isMoving()) map.stop();
    map.flyTo({
      center: [wp.lon, wp.lat],
      zoom: wp.zoom,
      pitch: wp.pitch,
      bearing: wp.bearing,
      duration: dur,
      essential: true,
    });

    if (tourPaused) return;
    const tid = window.setTimeout(() => setTourStepIndex((i) => i + 1), dur + 650);
    return () => {
      window.clearTimeout(tid);
    };
  }, [activeTourId, isEn, tourPaused, tourStepIndex, tours]);

  // Sync Native MapLibre 3D-Draped Elevation Contours (10m Urban / 200m Regional)
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const syncContours = () => {
      const emptyFc: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };
      const contourFc = geoCache.topography_contours || emptyFc;
      const src = map.getSource("bcs-topography-contours") as maplibregl.GeoJSONSource | undefined;
      if (src) {
        src.setData(contourFc);
      } else {
        map.addSource("bcs-topography-contours", {
          type: "geojson",
          data: contourFc,
        });
      }

      const vis = layers.topographyContours ? "visible" : "none";
      const lineOpacityReg = theme === "light" ? 0.48 : 0.56;
      const lineOpacityUrb = theme === "light" ? 0.62 : 0.72;
      const colorExpr: maplibregl.ExpressionSpecification = [
        "interpolate",
        ["linear"],
        ["coalesce", ["get", "elevation_m"], 0],
        0, "#0284C7",
        10, "#0E7490",
        50, "#64748B",
        250, "#9A7B56",
        600, "#B45309",
        1200, "#9A3412",
        1800, "#7C2D12",
      ];

      if (!map.getLayer("topography-contours-regional")) {
        map.addLayer({
          id: "topography-contours-regional",
          type: "line",
          source: "bcs-topography-contours",
          minzoom: 5.5,
          filter: ["==", ["get", "scope"], "REGIONAL_50M"],
          layout: {
            visibility: vis,
            "line-join": "round",
            "line-cap": "round",
          },
          paint: {
            "line-color": colorExpr,
            "line-width": ["case", ["boolean", ["get", "is_index"], false], 1.35, 0.75],
            "line-opacity": lineOpacityReg,
          },
        });
      } else {
        map.setLayoutProperty("topography-contours-regional", "visibility", vis);
        map.setPaintProperty("topography-contours-regional", "line-opacity", lineOpacityReg);
      }

      if (!map.getLayer("topography-contours-urban")) {
        map.addLayer({
          id: "topography-contours-urban",
          type: "line",
          source: "bcs-topography-contours",
          minzoom: 10.2,
          filter: ["==", ["get", "scope"], "URBAN_10M"],
          layout: {
            visibility: vis,
            "line-join": "round",
            "line-cap": "round",
          },
          paint: {
            "line-color": colorExpr,
            "line-width": ["case", ["boolean", ["get", "is_index"], false], 1.25, 0.6],
            "line-opacity": lineOpacityUrb,
          },
        });
      } else {
        map.setLayoutProperty("topography-contours-urban", "visibility", vis);
        map.setPaintProperty("topography-contours-urban", "line-opacity", lineOpacityUrb);
      }
    };

    if (map.isStyleLoaded()) {
      syncContours();
    } else {
      map.once("style.load", syncContours);
    }
  }, [geoCache.topography_contours, layers.topographyContours, theme, styleVersion]);

  // Build Terrain-Seated 3D Buildings GeoJSON when 3D Terrain is active
  const terrainBuildingsGeoJson = useMemo<GeoJSON.FeatureCollection>(() => {
    const useNativeTerrainBuildings =
      terrain3dEnabled && terrainExaggeration > 0 && layers.buildings3d && buildings.length > 0 && zoom >= 11.5;
    if (!useNativeTerrainBuildings) {
      return { type: "FeatureCollection", features: [] };
    }
    const deltas = phase === "scenarios" && simulation ? simulation.ageb_deltas : {};
    const features: GeoJSON.Feature[] = [];
    for (const d of buildings) {
      if (!d.polygon || d.polygon.length < 3) continue;
      const ring = [...d.polygon];
      const first = ring[0];
      const last = ring[ring.length - 1];
      if (first[0] !== last[0] || first[1] !== last[1]) {
        ring.push([first[0], first[1]]);
      }
      const mult = deltas[d.ageb_cvegeo]?.height_multiplier ?? 1.0;
      const renderHeight = Number((d.height_m * extrusionScale * mult).toFixed(2));
      const fillColor = rgbToCss(getBuildingColor(d, activeMetric, mult, colorblindSafe));
      features.push({
        type: "Feature",
        geometry: { type: "Polygon", coordinates: [ring] },
        properties: {
          pk: d.id,
          building_id: d.building_id,
          city_name: d.city_name,
          ageb_cvegeo: d.ageb_cvegeo,
          height_m: d.height_m,
          floors: d.floors,
          gfa_m2: d.gfa_m2,
          ground_elev_m: d.ground_elev_m,
          solar_kwp: d.solar_kwp,
          surge_risk: d.surge_risk,
          lon: d.lon,
          lat: d.lat,
          render_height: renderHeight,
          fill_color: fillColor,
        },
      });
    }
    return { type: "FeatureCollection", features };
  }, [
    terrain3dEnabled,
    terrainExaggeration,
    layers.buildings3d,
    buildings,
    zoom,
    phase,
    simulation,
    extrusionScale,
    activeMetric,
    colorblindSafe,
  ]);

  // Sync Native MapLibre Terrain-Seated 3D Buildings Layer & Pointer Interactions
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const syncBuildings = () => {
      const showLayer =
        terrain3dEnabled && terrainExaggeration > 0 && layers.buildings3d && buildings.length > 0 && zoom >= 11.5;
      const src = map.getSource("bcs-buildings-terrain-src") as maplibregl.GeoJSONSource | undefined;
      if (src) {
        src.setData(terrainBuildingsGeoJson);
      } else {
        map.addSource("bcs-buildings-terrain-src", {
          type: "geojson",
          data: terrainBuildingsGeoJson,
        });
      }

      if (!map.getLayer("bcs-buildings-terrain-3d")) {
        map.addLayer({
          id: "bcs-buildings-terrain-3d",
          type: "fill-extrusion",
          source: "bcs-buildings-terrain-src",
          minzoom: 11.5,
          layout: {
            visibility: showLayer ? "visible" : "none",
          },
          paint: {
            "fill-extrusion-color": ["get", "fill_color"],
            "fill-extrusion-height": ["get", "render_height"],
            "fill-extrusion-base": 0,
            "fill-extrusion-opacity": 0.92,
            "fill-extrusion-vertical-gradient": true,
          },
        });
      } else {
        map.setLayoutProperty("bcs-buildings-terrain-3d", "visibility", showLayer ? "visible" : "none");
      }
    };

    if (map.isStyleLoaded()) {
      syncBuildings();
    } else {
      map.once("style.load", syncBuildings);
    }
  }, [terrainBuildingsGeoJson, terrain3dEnabled, terrainExaggeration, layers.buildings3d, buildings.length, zoom, styleVersion]);

  // Bind hover/click handlers for Terrain-Seated 3D Buildings per style load
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const onMouseMove = (ev: maplibregl.MapMouseEvent & { features?: maplibregl.MapGeoJSONFeature[] }) => {
      const feat = ev.features?.[0];
      if (!feat) return;
      const p = feat.properties || {};
      const surgeRisk = Number(p.surge_risk ?? 0);
      const surgeTxt = isEn
        ? surgeRisk === 2 ? "HIGH (<6m)" : surgeRisk === 1 ? "MODERATE (<10m)" : "SAFE"
        : surgeRisk === 2 ? "ALTO (<6m)" : surgeRisk === 1 ? "MODERADO (<10m)" : "SEGURO";
      map.getCanvas().style.cursor = "pointer";
      setHoverInfo({
        x: ev.originalEvent.clientX,
        y: ev.originalEvent.clientY,
        title: isEn ? `3D Building · ${p.city_name || "BCS"}` : `Edificio 3D · ${p.city_name || "BCS"}`,
        lines: isEn
          ? [
              `Height: ${p.height_m} m (${p.floors} floors) · GFA ${Math.round(Number(p.gfa_m2 || 0)).toLocaleString()} m²`,
              `Rooftop Solar: ${p.solar_kwp} kWp | Ground Elev: ${p.ground_elev_m} m ASL (${surgeTxt})`,
            ]
          : [
              `Altura: ${p.height_m} m (${p.floors} niveles) · GFA ${Math.round(Number(p.gfa_m2 || 0)).toLocaleString()} m²`,
              `Solar Techo: ${p.solar_kwp} kWp | Cota Terreno: ${p.ground_elev_m} msnm (${surgeTxt})`,
            ],
      });
    };

    const onMouseLeave = () => {
      map.getCanvas().style.cursor = "";
      setHoverInfo(null);
    };

    const onBuildingClick = (ev: maplibregl.MapMouseEvent & { features?: maplibregl.MapGeoJSONFeature[] }) => {
      const feat = ev.features?.[0];
      if (!feat) return;
      const p = feat.properties || {};
      lastInspectHandledAtRef.current = Date.now();
      const pk = Number(p.pk);
      const ageb = typeof p.ageb_cvegeo === "string" ? p.ageb_cvegeo : null;
      const groundElev = Number.isFinite(Number(p.ground_elev_m))
        ? Number(p.ground_elev_m)
        : queryRealElevationRef.current(map, ev.lngLat);
      onInspectLocationRef.current(
        Number(p.lon ?? ev.lngLat.lng),
        Number(p.lat ?? ev.lngLat.lat),
        Number.isFinite(pk) && pk > 0 ? pk : null,
        ageb,
        groundElev,
      );
    };

    map.on("mousemove", "bcs-buildings-terrain-3d", onMouseMove);
    map.on("mouseleave", "bcs-buildings-terrain-3d", onMouseLeave);
    map.on("click", "bcs-buildings-terrain-3d", onBuildingClick);
    return () => {
      map.off("mousemove", "bcs-buildings-terrain-3d", onMouseMove);
      map.off("mouseleave", "bcs-buildings-terrain-3d", onMouseLeave);
      map.off("click", "bcs-buildings-terrain-3d", onBuildingClick);
    };
  }, [isEn, styleVersion]);

  // Construct deck.gl layer stack
  const deckLayers = useMemo(() => {
    const list: unknown[] = [];
    const metricMeta = METRIC_CATALOG[activeMetric];
    const deltas = phase === "scenarios" && simulation ? simulation.ageb_deltas : {};

    // 1. State/Municipal Outlines
    if (geoCache.municipalities) {
      list.push(
        new GeoJsonLayer({
          id: "municipalities-outline",
          data: geoCache.municipalities,
          stroked: true,
          filled: false,
          getLineColor: theme === "light" ? [71, 85, 105, 130] : [148, 163, 184, 130],
          getLineWidth: 1.5,
          lineWidthUnits: "pixels",
          pickable: false,
        }),
      );
    }

    // 2. Aquifers
    if (layers.aquifers && geoCache.aquifers) {
      list.push(
        new GeoJsonLayer({
          id: "aquifers-layer",
          data: geoCache.aquifers,
          stroked: true,
          filled: true,
          getFillColor: (f: GeoJSON.Feature) => {
            const dma = Number(f.properties?.dma_2023_hm3 ?? 0);
            if (dma < -10) return [239, 68, 68, 65];
            if (dma < 0) return [245, 158, 11, 50];
            return [6, 182, 212, 42];
          },
          getLineColor: [34, 211, 238, 150],
          getLineWidth: 1.5,
          lineWidthUnits: "pixels",
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            setHoverInfo({
              x,
              y,
              title: isEn
                ? `Aquifer ${p.aquifer_code || ""} · ${p.aquifer_name || ""}`
                : `Acuífero ${p.aquifer_code || ""} · ${p.aquifer_name || ""}`,
              lines: isEn
                ? [
                    `DMA 2023: ${p.dma_2023_hm3} hm³/yr`,
                    `Exploitation: ${p.exploitation_ratio_pct}% | ${p.veda_status || ""}`,
                  ]
                : [
                    `DMA 2023: ${p.dma_2023_hm3} hm³/año`,
                    `Explotación: ${p.exploitation_ratio_pct}% | ${p.veda_status || ""}`,
                  ],
            });
          },
        }),
      );
    }

    // 3. POER UGAs
    if (layers.poer && geoCache.poer_ugas) {
      list.push(
        new GeoJsonLayer({
          id: "poer-layer",
          data: geoCache.poer_ugas,
          stroked: true,
          filled: true,
          getFillColor: [132, 204, 22, 45],
          getLineColor: [163, 230, 53, 130],
          getLineWidth: 1,
          lineWidthUnits: "pixels",
          pickable: false,
        }),
      );
    }

    // 4. CONANP ANPs (X-10: marine polygons rendered outline-only so ocean/bay stays clean)
    if (layers.anps && geoCache.anps) {
      list.push(
        new GeoJsonLayer({
          id: "anps-layer",
          data: geoCache.anps,
          stroked: true,
          filled: true,
          getFillColor: (f: GeoJSON.Feature) => {
            const p = f.properties || {};
            const hay = `${p.name || ""} ${p.category || ""} ${p.anp_type || ""}`.toLowerCase();
            const isMarine =
              hay.includes("marin") ||
              hay.includes("bahía") ||
              hay.includes("bahia") ||
              hay.includes("golfo") ||
              hay.includes("archipiélago") ||
              hay.includes("cabo pulmo") ||
              hay.includes("revillagigedo") ||
              hay.includes("vizcaíno") ||
              hay.includes("lorenzo") ||
              hay.includes("loreto");
            return isMarine ? [0, 0, 0, 0] : [34, 197, 94, 28];
          },
          getLineColor: [22, 163, 74, 210],
          getLineWidth: 2,
          lineWidthMinPixels: 1.5,
          lineWidthUnits: "pixels",
          pickable: false,
        }),
      );
    }

    // 5. La Paz Tandeo Sectors
    if (layers.tandeo && geoCache.tandeo) {
      list.push(
        new GeoJsonLayer({
          id: "tandeo-layer",
          data: geoCache.tandeo,
          stroked: true,
          filled: true,
          getFillColor: [244, 63, 94, 72],
          getLineColor: [251, 113, 133, 195],
          getLineWidth: 1.2,
          lineWidthUnits: "pixels",
          pickable: false,
        }),
      );
    }

    // 5b. Uber H3 Hierarchical Spatial Hex Grid (Res 5-9) — auto-hidden at urban zoom >= 13 unless overridden (Section 5)
    const h3VisibleAtZoom = layers.h3Grid && (zoom < 13.0 || forceH3Urban);
    if (h3VisibleAtZoom && h3Cells.length > 0) {
      const use3DTiles = layers.buildings3d && phase !== "scenarios" && Boolean(tileset3dUrl) && !tilesetError;
      const buildingsVisible = layers.buildings3d && zoom >= 11.8 && (use3DTiles || buildings.length > 0);
      const extrudeH3 = h3Extruded && !buildingsVisible;
      const isCumulativeMetric = activeMetric === "solar_mw" || activeMetric === "infill_homes_potential";
      const cumulativeScale =
        !isCumulativeMetric
          ? 1
          : resolvedH3Res === 5
            ? 14
            : resolvedH3Res === 6
              ? 4.5
              : resolvedH3Res === 7
                ? 2.0
                : resolvedH3Res === 8
                  ? 0.9
                  : 0.45;
      const elevMultiplier =
        resolvedH3Res === 5
          ? 2400
          : resolvedH3Res === 6
            ? 1100
            : resolvedH3Res === 7
              ? 480
              : resolvedH3Res === 8
                ? 180
                : 75;

      const clippedCells = h3Cells.filter((c) => Array.isArray(c.clipped_polygon) && c.clipped_polygon.length >= 3);
      const interiorCells = h3Cells.filter((c) => !c.clipped_polygon || c.clipped_polygon.length < 3);

      const h3GetFillColor = (d: H3CellRecord): [number, number, number, number] => {
        const agebDelta = d.dominant_ageb ? deltas[d.dominant_ageb] : undefined;
        // X-09: Translucent 0.20–0.25 H3 fill so street labels stay readable underneath
        const alpha = buildingsVisible ? 42 : extrudeH3 ? 64 : 54;
        if (phase === "scenarios" && scenarioImpactMap) {
          const feasibility = simulation?.data_constraints?.overall_feasibility;
          if ((simulation?.carrying_capacity_breach_year || feasibility === "INFEASIBLE") && Number(d.surge_exposed_pct || 0) >= 15) {
            return [239, 68, 68, Math.max(alpha, 95)];
          }
          if (agebDelta) {
            if (agebDelta.height_multiplier <= 1.001) return [139, 92, 246, alpha];
            if (agebDelta.height_multiplier >= 1.25) return [16, 185, 129, Math.max(alpha, 78)];
          }
          return [14, 165, 233, alpha];
        }
        const rawVal =
          activeMetric === "solar_mw" && agebDelta?.projected_solar_mw
            ? Number(d.solar_mw || 0) + agebDelta.projected_solar_mw * 0.45
            : Number(d[activeMetric] ?? 0);
        const scaledVal = rawVal / cumulativeScale;
        return interpolateMetricColor(scaledVal, metricMeta, alpha, colorblindSafe);
      };

      const h3GetLineColor = (d: H3CellRecord): [number, number, number, number] =>
        d.h3_index === selectedH3Index
          ? [0, 122, 255, 255]
          : theme === "light"
            ? [71, 85, 105, 125]
            : [203, 213, 225, 115];

      const h3GetElevation = (d: H3CellRecord): number => {
        if (!extrudeH3) return 0;
        const agebDelta = d.dominant_ageb ? deltas[d.dominant_ageb] : undefined;
        const simBoost = phase === "scenarios" && agebDelta ? agebDelta.height_multiplier : 1.0;
        const rawVal =
          activeMetric === "solar_mw" && phase === "scenarios" && agebDelta?.projected_solar_mw
            ? Number(d.solar_mw || 0) + agebDelta.projected_solar_mw * 0.45
            : Number(d[activeMetric] ?? 0);
        const scaledVal = rawVal / cumulativeScale;
        const norm = Math.max(0.06, Math.min(1.0, scaledVal / Math.max(1, metricMeta.maxValue)));
        return norm * elevMultiplier * extrusionScale * simBoost;
      };

      const h3SharedHandlers = {
        pickable: true,
        autoHighlight: true,
        highlightColor: [88, 86, 214, 150] as [number, number, number, number],
        lineWidthMinPixels: 1,
        getFillColor: h3GetFillColor,
        getLineColor: h3GetLineColor,
        getLineWidth: (d: H3CellRecord) => (d.h3_index === selectedH3Index ? 3 : 1),
        getElevation: h3GetElevation,
        updateTriggers: {
          getFillColor: [activeMetric, buildingsVisible, extrudeH3, colorblindSafe, resolvedH3Res, phase, simulation, scenarioImpactMap],
          getElevation: [activeMetric, extrusionScale, extrudeH3, resolvedH3Res, phase, simulation],
          getLineColor: [selectedH3Index, theme],
          getLineWidth: [selectedH3Index],
        },
        onHover: ({ x, y, object }: { x: number; y: number; object?: H3CellRecord | null }) => {
          if (!object) return setHoverInfo(null);
          const agebDelta = phase === "scenarios" && object.dominant_ageb ? deltas[object.dominant_ageb] : undefined;
          const scenarioLineEn =
            phase === "scenarios" && agebDelta
              ? agebDelta.height_multiplier <= 1.001
                ? `Scenario ${simulation?.target_year ?? 2050}: Statutory ANP / no vertical growth (×1.0)`
                : `Scenario ${simulation?.target_year ?? 2050}: Infill Height ×${agebDelta.height_multiplier.toFixed(2)} · +${agebDelta.projected_solar_mw} MW · Water ${Math.round(agebDelta.water_relief_factor * 100)}%`
              : null;
          const scenarioLineEs =
            phase === "scenarios" && agebDelta
              ? agebDelta.height_multiplier <= 1.001
                ? `Escenario ${simulation?.target_year ?? 2050}: ANP / contención (×1.0)`
                : `Escenario ${simulation?.target_year ?? 2050}: Altura ×${agebDelta.height_multiplier.toFixed(2)} · +${agebDelta.projected_solar_mw} MW · Agua ${Math.round(agebDelta.water_relief_factor * 100)}%`
              : null;
          setHoverInfo({
            x,
            y,
            title: `Uber H3 Res ${object.resolution} · ${object.h3_index}`,
            lines: isEn
              ? [
                  `${object.city_name} · ${metricMeta.shortLabelEn}: ${object[activeMetric] ?? 0} ${metricMeta.unit}`,
                  `3D Bldgs: ${object.buildings_count.toLocaleString()} | Solar: ${object.solar_mw} MW | Surge <6m: ${object.surge_exposed_pct}%`,
                  `Pop 2025: ${object.population_2025.toLocaleString()} | Area: ${object.area_km2} km²`,
                  ...(scenarioLineEn ? [scenarioLineEn] : []),
                ]
              : [
                  `${object.city_name} · ${metricMeta.shortLabel}: ${object[activeMetric] ?? 0} ${metricMeta.unit}`,
                  `Edificios: ${object.buildings_count.toLocaleString()} | Solar: ${object.solar_mw} MW | Marea <6m: ${object.surge_exposed_pct}%`,
                  `Pob 2025: ${object.population_2025.toLocaleString()} | Área: ${object.area_km2} km²`,
                  ...(scenarioLineEs ? [scenarioLineEs] : []),
                ],
          });
        },
        onClick: ({ coordinate, object }: { coordinate?: number[]; object?: H3CellRecord | null }) => {
          if (!object) return;
          lastInspectHandledAtRef.current = Date.now();
          onSelectH3IndexRef.current?.(object.h3_index);
          const lon = coordinate?.[0] ?? object.lon;
          const lat = coordinate?.[1] ?? object.lat;
          const elev = mapRef.current
            ? queryRealElevationRef.current(mapRef.current, [lon, lat])
            : null;
          onInspectLocationRef.current(lon, lat, null, object.dominant_ageb || null, elev);
        },
      };

      if (interiorCells.length > 0) {
        list.push(
          new H3HexagonLayer<H3CellRecord>({
            id: "uber-h3-hex-grid",
            data: interiorCells,
            highPrecision: true,
            extruded: extrudeH3,
            wireframe: false,
            stroked: true,
            filled: true,
            coverage: 0.92,
            elevationScale: 1,
            getHexagon: (d) => d.h3_index,
            ...h3SharedHandlers,
          }),
        );
      }
      if (clippedCells.length > 0) {
        list.push(
          new PolygonLayer<H3CellRecord>({
            id: "uber-h3-hex-grid-clipped",
            data: clippedCells,
            extruded: extrudeH3,
            wireframe: false,
            stroked: true,
            filled: true,
            elevationScale: 1,
            getPolygon: (d) => d.clipped_polygon as [number, number][],
            ...h3SharedHandlers,
          }),
        );
      }
    }

    // 6. City Science AGEBs (1,155)
    if (layers.agebs && geoCache.agebs) {
      const use3DTiles = layers.buildings3d && phase !== "scenarios" && Boolean(tileset3dUrl) && !tilesetError;
      const buildingsVisible = layers.buildings3d && zoom >= 11.8 && (use3DTiles || buildings.length > 0);
      const extrudeAgebs = agebs3dMode && !buildingsVisible;
      list.push(
        new GeoJsonLayer({
          id: "agebs-city-science",
          data: geoCache.agebs,
          extruded: extrudeAgebs,
          wireframe: true,
          stroked: true,
          filled: true,
          getFillColor: (f: GeoJSON.Feature) => {
            const p = f.properties || {};
            const cve = String(p.cvegeo_ageb || "");
            const alpha = buildingsVisible ? 78 : theme === "light" ? 156 : 178;
            if (phase === "scenarios" && scenarioImpactMap && deltas[cve]) {
              const delta = deltas[cve];
              const isBreach =
                Boolean(simulation?.carrying_capacity_breach_year) ||
                simulation?.data_constraints?.overall_feasibility === "INFEASIBLE";
              if (p.in_anp) return [139, 92, 246, Math.max(110, alpha)];
              if (isBreach && Number(p.surge_exposed_pct || 0) >= 15) return [239, 68, 68, alpha];
              if (delta.height_multiplier >= 1.25 || delta.water_relief_factor >= 0.4) return [16, 185, 129, alpha];
              if (delta.height_multiplier >= 1.08) return [56, 189, 248, alpha];
              return [245, 158, 11, alpha];
            }
            const val = Number(p[activeMetric] ?? 0);
            return interpolateMetricColor(val, metricMeta, alpha, colorblindSafe);
          },
          getLineColor: (f: GeoJSON.Feature) =>
            f.properties?.cvegeo_ageb === selectedAgebId
              ? [255, 214, 10, 255]
              : theme === "light" ? [71, 85, 105, 130] : [203, 213, 225, 115],
          getLineWidth: (f: GeoJSON.Feature) => (f.properties?.cvegeo_ageb === selectedAgebId ? 3.2 : 1),
          lineWidthUnits: "pixels",
          getElevation: (f: GeoJSON.Feature) => {
            if (!extrudeAgebs) return 0;
            const p = f.properties || {};
            const val = Number(p[activeMetric] ?? 0);
            const norm = Math.max(0.05, Math.min(1.0, val / Math.max(1, metricMeta.maxValue)));
            const simBoost = deltas[p.cvegeo_ageb]?.height_multiplier ?? 1.0;
            return norm * 300 * extrusionScale * simBoost;
          },
          transitions: {
            getFillColor: 300,
            getElevation: 300,
          },
          pickable: true,
          autoHighlight: true,
          highlightColor: [56, 189, 248, 140],
          updateTriggers: {
            getFillColor: [activeMetric, buildingsVisible, zoom, colorblindSafe, theme, phase, scenarioImpactMap, simulation],
            getElevation: [activeMetric, extrusionScale, extrudeAgebs, phase, simulation],
            getLineColor: [selectedAgebId],
          },
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            setHoverInfo({
              x,
              y,
              title: `${p.municipality_name || "BCS"} · AGEB ${p.cvegeo_ageb || ""}`,
              lines: isEn
                ? [
                    `${metricMeta.shortLabelEn}: ${fmtNumber(p[activeMetric] ?? 0, language, 1)} ${metricMeta.unit}`,
                    `2025 Pop: ${fmtNumber(p.pobtot_2025_eic_calibrated || 0, language)} | 3D Bldgs: ${fmtNumber(p.buildings_3d_count || 0, language)}`,
                    `15-Min City: ${fmtNumber(p.city15_score, language, 1)} | 2050 Infill: +${fmtNumber(p.infill_homes_potential, language)} homes`,
                  ]
                : [
                    `${metricMeta.shortLabel}: ${fmtNumber(p[activeMetric] ?? 0, language, 1)} ${metricMeta.unit}`,
                    `Población 2025: ${fmtNumber(p.pobtot_2025_eic_calibrated || 0, language)} | Edificios 3D: ${fmtNumber(p.buildings_3d_count || 0, language)}`,
                    `Ciudad 15-Min: ${fmtNumber(p.city15_score, language, 1)} | Infill 2050: +${fmtNumber(p.infill_homes_potential, language)} viv`,
                  ],
            });
          },
          onClick: ({ coordinate, object }) => {
            if (!coordinate || !object) return;
            const p = object.properties || {};
            lastInspectHandledAtRef.current = Date.now();
            const elev = mapRef.current
              ? queryRealElevationRef.current(mapRef.current, [coordinate[0], coordinate[1]])
              : null;
            onInspectLocation(coordinate[0], coordinate[1], null, p.cvegeo_ageb, elev);
          },
        }),
      );
    }

    // 7. Zoning Parcels (zoom >= 12.6)
    if (layers.zoning && zoning.length > 0) {
      list.push(
        new PolygonLayer<ZoningParcelRecord>({
          id: "zoning-parcels-layer",
          data: zoning,
          stroked: true,
          filled: true,
          extruded: false,
          getPolygon: (d) => d.polygon,
          getFillColor: (d) => {
            const palette = colorblindSafe ? ZONING_CATEGORY_COLORS_COLORBLIND : ZONING_CATEGORY_COLORS;
            return palette[d.category] || [148, 163, 184, 110];
          },
          updateTriggers: {
            getFillColor: [colorblindSafe],
          },
          getLineColor: [255, 255, 255, 45],
          getLineWidth: 0.6,
          lineWidthUnits: "pixels",
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            setHoverInfo({
              x,
              y,
              title: isEn
                ? `Zoning ${object.land_use_code || object.category}`
                : `Zonificación ${object.land_use_code || object.category}`,
              lines: isEn
                ? [
                    `${object.category} (${object.area_ha.toFixed(2)} ha)`,
                    `Max COS: ${object.cos_max ?? "N/A"} | Max CUS: ${object.cus_max ?? "N/A"} | Floors: ${object.max_levels ?? "N/A"}`,
                  ]
                : [
                    `${object.category} (${object.area_ha.toFixed(2)} ha)`,
                    `COS máx: ${object.cos_max ?? "N/D"} | CUS máx: ${object.cus_max ?? "N/D"} | Niveles: ${object.max_levels ?? "N/D"}`,
                  ],
            });
          },
        }),
      );
    }

    // 8. REAL 3D BUILDINGS — When Flat (3D Terrain OFF), render OGC 3D Tiles 1.1 or SQLite R-Tree deck.gl layer;
    // when 3D Terrain is ON, native MapLibre `bcs-buildings-terrain-3d` seats buildings directly on DEM hills.
    const terrainActiveNow = terrain3dEnabled && terrainExaggeration > 0;
    const use3DTilesStream =
      !terrainActiveNow && layers.buildings3d && phase !== "scenarios" && Boolean(tileset3dUrl) && !tilesetError;
    if (use3DTilesStream && zoom >= 11.5) {
      list.push(
        new Tile3DLayer({
          id: "buildings-3dtiles-v11",
          data: tileset3dUrl,
          pickable: true,
          onTilesetLoad: () => {
            tilesetErrorRef.current = false;
            setTilesetError(false);
          },
          onTileLoad: () => {
            setTilesLoadedCount((c) => c + 1);
          },
          onTileError: () => {
            tilesetErrorRef.current = true;
            setTilesetError(true);
            if (mapRef.current) {
              fetchViewportFeatures(mapRef.current);
            }
          },
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            setHoverInfo({
              x,
              y,
              title: "OGC 3D Tiles 1.1 · Streaming glTF 2.0",
              lines: [
                `Tile: ${object.id || "bcs_buildings_v11"} · EXT_structural_metadata`,
                isEn
                  ? "BCS Real Buildings (396,823 polygons) · Click to inspect"
                  : "Edificación real BCS (396,823 polígonos) · Clic para inspeccionar",
              ],
            });
          },
          onClick: ({ coordinate }) => {
            if (!coordinate) return;
            lastInspectHandledAtRef.current = Date.now();
            onInspectLocation(coordinate[0], coordinate[1], null, null, null);
          },
        }),
      );
    } else if (!terrainActiveNow && layers.buildings3d && buildings.length > 0) {
      list.push(
        new PolygonLayer<BuildingRecord>({
          id: "buildings-3d-real",
          data: buildings,
          extruded: true,
          wireframe: false,
          stroked: false,
          getPolygon: (d) => d.polygon,
          getElevation: (d) => {
            const mult = deltas[d.ageb_cvegeo]?.height_multiplier ?? 1.0;
            return d.height_m * extrusionScale * mult;
          },
          getFillColor: (d) => {
            const mult = deltas[d.ageb_cvegeo]?.height_multiplier ?? 1.0;
            return getBuildingColor(d, activeMetric, mult, colorblindSafe);
          },
          material: {
            ambient: 0.42,
            diffuse: 0.68,
            shininess: 32,
            specularColor: [56, 189, 248],
          },
          pickable: true,
          autoHighlight: true,
          highlightColor: [250, 204, 21, 220],
          updateTriggers: {
            getElevation: [extrusionScale, phase, simulation],
            getFillColor: [activeMetric, phase, simulation, colorblindSafe],
          },
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const surgeTxt = isEn
              ? object.surge_risk === 2 ? "HIGH (<6m)" : object.surge_risk === 1 ? "MODERATE (<10m)" : "SAFE"
              : object.surge_risk === 2 ? "ALTO (<6m)" : object.surge_risk === 1 ? "MODERADO (<10m)" : "SEGURO";
            setHoverInfo({
              x,
              y,
              title: isEn ? `3D Building · ${object.city_name}` : `Edificio 3D · ${object.city_name}`,
              lines: isEn
                ? [
                    `Height: ${object.height_m} m (${object.floors} floors) · GFA ${Math.round(object.gfa_m2).toLocaleString()} m²`,
                    `Rooftop Solar: ${object.solar_kwp} kWp | Elev: ${object.ground_elev_m} m (${surgeTxt})`,
                  ]
                : [
                    `Altura: ${object.height_m} m (${object.floors} niveles) · GFA ${Math.round(object.gfa_m2).toLocaleString()} m²`,
                    `Solar Techo: ${object.solar_kwp} kWp | Cota: ${object.ground_elev_m} m (${surgeTxt})`,
                  ],
            });
          },
          onClick: ({ object }) => {
            if (!object) return;
            lastInspectHandledAtRef.current = Date.now();
            onInspectLocation(object.lon, object.lat, object.id, object.ageb_cvegeo, object.ground_elev_m);
          },
        }),
      );
    }

    // 9. SIBCS Power Transmission Lines
    if (layers.powerGrid && geoCache.power_lines) {
      list.push(
        new GeoJsonLayer({
          id: "sibcs-lines",
          data: geoCache.power_lines,
          stroked: true,
          filled: false,
          getLineColor: [250, 204, 21, 215],
          getLineWidth: 2,
          lineWidthUnits: "pixels",
          pickable: false,
        }),
      );
    }
    if (layers.powerGrid && geoCache.substations) {
      list.push(
        new GeoJsonLayer({
          id: "sibcs-substations",
          data: geoCache.substations,
          pointType: "circle",
          getPointRadius: 180,
          pointRadiusMinPixels: 4,
          pointRadiusMaxPixels: 9,
          getFillColor: [250, 204, 21, 245],
          getLineColor: [15, 23, 42, 255],
          getLineWidth: 1.5,
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            setHoverInfo({
              x,
              y,
              title: isEn ? `Substation ${p.name || "SIBCS"}` : `Subestación ${p.name || "SIBCS"}`,
              lines: isEn
                ? [`Voltage: ${p.voltage || "N/A"} | Operator: ${p.operator || "CFE"}`]
                : [`Voltaje: ${p.voltage || "N/D"} | Operador: ${p.operator || "CFE"}`],
            });
          },
        }),
      );
    }

    // 10. Planned Desal & Energy Projects
    if (layers.plannedProjects && geoCache.planned_projects) {
      list.push(
        new GeoJsonLayer({
          id: "planned-projects-layer",
          data: geoCache.planned_projects,
          pointType: "circle",
          getPointRadius: 450,
          pointRadiusMinPixels: 6,
          pointRadiusMaxPixels: 13,
          getFillColor: [217, 70, 239, 235],
          getLineColor: [255, 255, 255, 240],
          getLineWidth: 2,
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            setHoverInfo({
              x,
              y,
              title: `${p.project_name || (isEn ? "Strategic Project" : "Proyecto Estratégico")}`,
              lines: [
                `${p.category || ""} · ${p.capacity_value || ""} ${p.capacity_unit || ""}`,
                `${isEn ? "Status" : "Estatus"}: ${p.status_2025_2026 || ""} | COD: ${p.target_cod_year || ""}`,
              ],
            });
          },
        }),
      );
    }

    // 11. Essential Services (3,510)
    if (layers.services && geoCache.services) {
      list.push(
        new GeoJsonLayer({
          id: "services-layer",
          data: geoCache.services,
          pointType: "circle",
          getPointRadius: 45,
          pointRadiusMinPixels: 2.5,
          pointRadiusMaxPixels: 7,
          getFillColor: (f: GeoJSON.Feature) => {
            const c = f.properties?.category;
            if (c === "health") return [244, 63, 94, 235];
            if (c === "education") return [56, 189, 248, 235];
            return [168, 85, 247, 225];
          },
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            setHoverInfo({
              x,
              y,
              title: `${p.facility_name || (isEn ? "Facility" : "Equipamiento")}`,
              lines: [`Sector: ${p.sector || ""}`, `${p.localidad_name || ""}`],
            });
          },
        }),
      );
    }

    // 12. Transit Lines & Stops
    if (layers.transit && geoCache.transit_lines) {
      list.push(
        new GeoJsonLayer({
          id: "transit-lines",
          data: geoCache.transit_lines,
          stroked: true,
          filled: false,
          getLineColor: [129, 140, 248, 230],
          getLineWidth: 2.5,
          lineWidthUnits: "pixels",
          pickable: false,
        }),
      );
    }
    if (layers.transit && geoCache.transit_stops) {
      list.push(
        new GeoJsonLayer({
          id: "transit-stops",
          data: geoCache.transit_stops,
          pointType: "circle",
          getPointRadius: 65,
          pointRadiusMinPixels: 3,
          pointRadiusMaxPixels: 8,
          getFillColor: [129, 140, 248, 240],
          getLineColor: [255, 255, 255, 200],
          getLineWidth: 1,
          pickable: false,
        }),
      );
    }

    // 13. Regional Strategic Corridor Flow Arcs
    if (layers.corridorArcs && corridorArcs.length > 0 && zoom < 12.5) {
      list.push(
        new ArcLayer<CorridorArc>({
          id: "corridor-arcs",
          data: corridorArcs,
          getSourcePosition: (d) => d.source,
          getTargetPosition: (d) => d.target,
          getSourceColor: [56, 189, 248, 220],
          getTargetColor: [16, 185, 129, 220],
          getWidth: (d) => Math.max(2, d.flow_index / 20),
          getHeight: 0.45,
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            setHoverInfo({
              x,
              y,
              title: object.name,
              lines: [isEn ? `Regional Flow Index: ${object.flow_index}/100` : `Flujo Regional Índice: ${object.flow_index}/100`],
            });
          },
        }),
      );
    }

    // 13b. Google Cloud BigQuery Enriched Thematic Layers (Lazy-Fetched on Toggle)
    if (layers.landTenure && geoCache.land_tenure) {
      list.push(
        new GeoJsonLayer({
          id: "land-tenure-layer",
          data: geoCache.land_tenure,
          stroked: true,
          filled: true,
          getFillColor: (f: GeoJSON.Feature) =>
            f.properties?.tenure_type === "territorial_reserve" ? [52, 199, 89, 80] : [217, 119, 6, 48],
          getLineColor: (f: GeoJSON.Feature) =>
            f.properties?.tenure_type === "territorial_reserve" ? [22, 163, 74, 210] : [180, 83, 9, 175],
          getLineWidth: 1.5,
          lineWidthUnits: "pixels",
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            setHoverInfo({
              x,
              y,
              title: `${p.tenure_type === "territorial_reserve" ? (isEn ? "Territorial Reserve" : "Reserva Territorial") : "Ejido / RAN"} · ${p.name || ""}`,
              lines: [`${p.municipality || "BCS"} · ${p.legal_regime || p.source || ""}`],
            });
          },
        }),
      );
    }

    if (layers.coastalEcosystems && geoCache.coastal_ecosystems) {
      list.push(
        new GeoJsonLayer({
          id: "coastal-ecosystems-layer",
          data: geoCache.coastal_ecosystems,
          stroked: true,
          filled: true,
          pointType: "circle",
          getPointRadius: 180,
          pointRadiusMinPixels: 5,
          pointRadiusMaxPixels: 10,
          getFillColor: (f: GeoJSON.Feature) => {
            const t = f.properties?.eco_type;
            if (t === "mangrove") return [0, 199, 190, 110];
            if (t === "ramsar") return [16, 185, 129, 65];
            if (t === "coral_reef") return [244, 63, 94, 215];
            return [14, 165, 233, 215];
          },
          getLineColor: [13, 148, 136, 200],
          getLineWidth: 1.4,
          lineWidthUnits: "pixels",
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            setHoverInfo({
              x,
              y,
              title: `${p.name || "Coastal Ecosystem"}`,
              lines: [`${String(p.eco_type || "").toUpperCase()} · ${p.area_ha ? `${p.area_ha} ha · ` : ""}${p.source || ""}`],
            });
          },
        }),
      );
    }

    if (layers.hazardAtlas && geoCache.hazard_atlas) {
      list.push(
        new GeoJsonLayer({
          id: "hazard-atlas-layer",
          data: geoCache.hazard_atlas,
          stroked: true,
          filled: true,
          pointType: "circle",
          getPointRadius: 240,
          pointRadiusMinPixels: 6,
          pointRadiusMaxPixels: 12,
          getFillColor: (f: GeoJSON.Feature) => {
            const ht = f.properties?.hazard_type;
            if (ht === "flood_tr100") return [220, 38, 38, 115];
            if (ht === "storm_surge") return [234, 88, 12, 105];
            if (ht === "heatwave") return [245, 158, 11, 80];
            if (ht === "cyclone_basin") return [99, 102, 241, 32];
            return [190, 18, 60, 235];
          },
          getLineColor: (f: GeoJSON.Feature) => {
            const ht = f.properties?.hazard_type;
            if (ht === "flood_tr100") return [185, 28, 28, 210];
            if (ht === "storm_surge") return [194, 65, 12, 200];
            return [99, 102, 241, 140];
          },
          getLineWidth: 1.2,
          lineWidthUnits: "pixels",
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            const htLabel = humanizeCode(p.hazard_type, language);
            const sevLabel = p.severity ? humanizeCode(p.severity, language) : "";
            setHoverInfo({
              x,
              y,
              title: p.name || (isEn ? "Hazard Zone" : "Zona de Riesgo"),
              lines: [`${htLabel}${sevLabel ? ` · ${sevLabel}` : ""}${p.source ? ` · ${p.source}` : ""}`],
            });
          },
        }),
      );
    }

    if (layers.arroyosRivers && geoCache.arroyos_rivers) {
      list.push(
        new GeoJsonLayer({
          id: "arroyos-rivers-layer",
          data: geoCache.arroyos_rivers,
          stroked: true,
          filled: false,
          getLineColor: [0, 145, 178, 205],
          getLineWidth: 2,
          lineWidthUnits: "pixels",
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            setHoverInfo({
              x,
              y,
              title: p.name || (isEn ? "Arroyo Channel" : "Cauce / Arroyo"),
              lines: [`${p.municipality || "Los Cabos"} · ${p.source || ""}`],
            });
          },
        }),
      );
    }

    if (layers.waterNetworkLc && geoCache.water_network_lc) {
      list.push(
        new GeoJsonLayer({
          id: "water-network-lc-layer",
          data: geoCache.water_network_lc,
          stroked: true,
          filled: true,
          pointType: "circle",
          getPointRadius: 90,
          pointRadiusMinPixels: 5,
          pointRadiusMaxPixels: 10,
          getLineColor: (f: GeoJSON.Feature) => {
            const st = f.properties?.subtype;
            if (st === "purple_line") return [168, 85, 247, 235];
            if (st === "aqueduct") return [2, 132, 199, 235];
            return [56, 189, 248, 195];
          },
          getFillColor: (f: GeoJSON.Feature) => {
            const st = f.properties?.subtype;
            if (st === "tank") return [37, 99, 235, 235];
            if (st === "well") return [13, 148, 136, 235];
            return [168, 85, 247, 235];
          },
          getLineWidth: (f: GeoJSON.Feature) => (f.properties?.subtype === "purple_line" || f.properties?.subtype === "aqueduct" ? 2.8 : 1.5),
          lineWidthUnits: "pixels",
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            setHoverInfo({
              x,
              y,
              title: `${p.name || "Water Infrastructure"}`,
              lines: [`${p.subtype || ""} · ${p.municipality || "Los Cabos"} (${p.source || ""})`],
            });
          },
        }),
      );
    }

    if (layers.parksPublicSpace && geoCache.parks_public_space) {
      list.push(
        new GeoJsonLayer({
          id: "parks-public-space-layer",
          data: geoCache.parks_public_space,
          stroked: true,
          filled: true,
          pointType: "circle",
          getPointRadius: 80,
          pointRadiusMinPixels: 5,
          pointRadiusMaxPixels: 10,
          getFillColor: (f: GeoJSON.Feature) =>
            f.properties?.space_type === "beach_access" ? [6, 182, 212, 230] : [34, 197, 94, 130],
          getLineColor: (f: GeoJSON.Feature) =>
            f.properties?.space_type === "beach_access" ? [255, 255, 255, 230] : [21, 128, 61, 210],
          getLineWidth: 1.5,
          lineWidthUnits: "pixels",
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            setHoverInfo({
              x,
              y,
              title: p.name || (isEn ? "Park / Public Space" : "Parque / Espacio Público"),
              lines: [`${p.space_type || ""} · ${p.municipality || "BCS"} (${p.source || ""})`],
            });
          },
        }),
      );
    }

    if (layers.mobilityArterials && geoCache.mobility_arterials) {
      list.push(
        new GeoJsonLayer({
          id: "mobility-arterials-layer",
          data: geoCache.mobility_arterials,
          stroked: true,
          filled: false,
          getLineColor: (f: GeoJSON.Feature) =>
            f.properties?.road_type === "bikeway" ? [16, 185, 129, 235] : [245, 158, 11, 210],
          getLineWidth: (f: GeoJSON.Feature) => (f.properties?.road_type === "bikeway" ? 2.5 : 2.0),
          lineWidthUnits: "pixels",
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            setHoverInfo({
              x,
              y,
              title: p.name || (isEn ? "Arterial Corridor" : "Vialidad Primaria"),
              lines: [`${p.road_type || ""} · ${p.municipality || "Los Cabos"}`],
            });
          },
        }),
      );
    }

    if (layers.airportsPortsMarinas && geoCache.airports_ports_marinas) {
      list.push(
        new GeoJsonLayer({
          id: "airports-ports-marinas-layer",
          data: geoCache.airports_ports_marinas,
          pointType: "circle",
          getPointRadius: 320,
          pointRadiusMinPixels: 6,
          pointRadiusMaxPixels: 13,
          getFillColor: (f: GeoJSON.Feature) => {
            const ht = f.properties?.hub_type;
            if (ht === "airport") return [0, 122, 255, 240];
            if (ht === "marina") return [168, 85, 247, 235];
            return [14, 165, 233, 235];
          },
          getLineColor: [255, 255, 255, 240],
          getLineWidth: 2,
          lineWidthUnits: "pixels",
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            setHoverInfo({
              x,
              y,
              title: p.name || "Logistics Hub",
              lines: [`${String(p.hub_type || "").toUpperCase()} · ${p.iata_code ? `IATA ${p.iata_code} · ` : ""}${p.source || ""}`],
            });
          },
        }),
      );
    }

    if (layers.culturalHeritage && geoCache.cultural_heritage) {
      list.push(
        new GeoJsonLayer({
          id: "cultural-heritage-layer",
          data: geoCache.cultural_heritage,
          pointType: "circle",
          getPointRadius: 280,
          pointRadiusMinPixels: 6,
          pointRadiusMaxPixels: 12,
          getFillColor: (f: GeoJSON.Feature) => {
            const ht = f.properties?.heritage_type;
            if (ht === "unesco") return [234, 179, 8, 245];
            if (ht === "mission") return [217, 119, 6, 240];
            return [168, 85, 247, 230];
          },
          getLineColor: [255, 255, 255, 240],
          getLineWidth: 2,
          lineWidthUnits: "pixels",
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            setHoverInfo({
              x,
              y,
              title: p.name || "Cultural Heritage",
              lines: [`${String(p.heritage_type || "").toUpperCase()} · ${p.source || ""}`],
            });
          },
        }),
      );
    }

    if (layers.wasteManagement && geoCache.waste_routes_lpz) {
      list.push(
        new GeoJsonLayer({
          id: "waste-routes-lpz-layer",
          data: geoCache.waste_routes_lpz,
          stroked: true,
          filled: true,
          getFillColor: [162, 132, 94, 60],
          getLineColor: [146, 64, 14, 175],
          getLineWidth: 1.5,
          lineWidthUnits: "pixels",
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            setHoverInfo({
              x,
              y,
              title: p.name || "Waste Collection Sector",
              lines: [`La Paz · ${p.source || ""}`],
            });
          },
        }),
      );
    }

    if (layers.wasteManagement && geoCache.waste_sites) {
      list.push(
        new GeoJsonLayer({
          id: "waste-sites-layer",
          data: geoCache.waste_sites,
          pointType: "circle",
          getPointRadius: 340,
          pointRadiusMinPixels: 6,
          pointRadiusMaxPixels: 13,
          getFillColor: [180, 83, 9, 240],
          getLineColor: [255, 255, 255, 235],
          getLineWidth: 2,
          lineWidthUnits: "pixels",
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            setHoverInfo({
              x,
              y,
              title: p.facility_or_project_name || "Waste Disposal Site",
              lines: [`${p.municipality_name || "BCS"} · ${p.facility_type || ""} (${p.project_status || ""})`],
            });
          },
        }),
      );
    }

    // 14. Real-Time Air Traffic (ADS-B: adsb.fi / adsb.lol / OpenSky) & Maritime Vessels (AISStream)
    if (layers.airTraffic && liveTelemetry?.aircraft?.aircraft?.length) {
      type AircraftItem = NonNullable<LiveTelemetrySummary["aircraft"]>["aircraft"][number];
      const airData = liveTelemetry.aircraft.aircraft;
      const airborne = airData.filter((a) => !a.on_ground && (a.altitude_m || 0) > 100);
      if (airborne.length > 0) {
        list.push(
          new LineLayer<AircraftItem>({
            id: "live-aircraft-alt-stems",
            data: airborne,
            getSourcePosition: (d) => [d.lon, d.lat, 0],
            getTargetPosition: (d) => [d.lon, d.lat, Math.min(4800, Math.max(80, (d.altitude_m || 0) * 0.42))],
            getColor: [245, 158, 11, 130],
            getWidth: 1.5,
            widthUnits: "pixels",
            pickable: false,
          }),
        );
      }
      list.push(
        new IconLayer<AircraftItem>({
          id: "live-aircraft",
          data: airData,
          iconAtlas: AIRCRAFT_ICON_URL,
          iconMapping: TRAFFIC_ICON_MAPPING,
          getIcon: () => "marker",
          getPosition: (d) => [d.lon, d.lat, d.on_ground ? 12 : Math.min(4800, Math.max(80, (d.altitude_m || 0) * 0.42))],
          getSize: 24,
          sizeMinPixels: 18,
          sizeMaxPixels: 30,
          getAngle: (d) => -(d.heading || 0),
          getColor: (d) => (d.on_ground ? [148, 163, 184, 235] : [245, 158, 11, 250]),
          billboard: false,
          parameters: { depthCompare: "always" } as never,
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const altStr = fmtAltitudeMetric(object.altitude_m, object.altitude_ft, language);
            const spdKt = object.speed_kt ?? Math.round((object.velocity_ms || 0) / 0.514444);
            const kmh = Math.round((object.velocity_ms || 0) * 3.6);
            setHoverInfo({
              x,
              y,
              title: `${isEn ? "Live Flight" : "Vuelo en Vivo"} · ${object.callsign || object.icao24}`,
              lines: isEn
                ? [
                    `${object.aircraft_desc || object.aircraft_type || "Aircraft"}${object.registration ? ` (${object.registration})` : ""}${object.country ? ` · ${object.country}` : ""}`,
                    `Alt: ${altStr} | Speed: ${fmtNumber(kmh, language)} km/h (${fmtNumber(spdKt, language)} kt)`,
                    `Hdg: ${Math.round(object.heading || 0)}°${object.squawk ? ` | Squawk: ${object.squawk}` : ""} · ${object.provider || liveTelemetry.aircraft.source || "ADS-B"}`,
                  ]
                : [
                    `${object.aircraft_desc || object.aircraft_type || "Aeronave"}${object.registration ? ` (${object.registration})` : ""}${object.country ? ` · ${object.country}` : ""}`,
                    `Altitud: ${altStr} | Vel: ${fmtNumber(kmh, language)} km/h (${fmtNumber(spdKt, language)} kt)`,
                    `Rumbo: ${Math.round(object.heading || 0)}°${object.squawk ? ` | Transpondedor: ${object.squawk}` : ""} · ${object.provider || liveTelemetry.aircraft.source || "ADS-B"}`,
                  ],
            });
          },
          onClick: ({ object }) => {
            if (!object) return;
            lastInspectHandledAtRef.current = Date.now();
            onInspectLocation(object.lon, object.lat, null, null, Math.round(object.altitude_m || 0));
          },
        }),
      );
      if (zoom >= 6.5) {
        list.push(
          new TextLayer<AircraftItem>({
            id: "live-aircraft-labels",
            data: airData,
            getPosition: (d) => [d.lon, d.lat, d.on_ground ? 12 : Math.min(4800, Math.max(80, (d.altitude_m || 0) * 0.42))],
            getText: (d) =>
              `${d.callsign || d.icao24}${d.altitude_m > 100 ? ` · ${fmtNumber(Math.round(d.altitude_m), language)} m` : ""}`,
            getSize: 10.5,
            sizeUnits: "pixels",
            getColor: theme === "light" ? [146, 64, 14, 245] : [253, 224, 71, 245],
            getPixelOffset: [0, 16],
            background: true,
            getBackgroundColor: theme === "light" ? [255, 255, 255, 210] : [15, 23, 42, 210],
            backgroundPadding: [4, 2],
            fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace",
            fontWeight: 700,
            pickable: false,
          }),
        );
      }
    }
    if (layers.marineTraffic && liveTelemetry?.marine?.vessels?.length) {
      type VesselItem = NonNullable<LiveTelemetrySummary["marine"]>["vessels"][number];
      const vesselData = liveTelemetry.marine.vessels;
      // X-11: At low/mid zoom (< 12.2), group dense harbor vessels into clean cluster badges so names never stack
      if (zoom < 12.2) {
        const cellSize = zoom < 9 ? 0.14 : 0.025;
        const buckets = new Map<string, { lon: number; lat: number; items: VesselItem[] }>();
        for (const v of vesselData) {
          const key = `${Math.round(v.lon / cellSize)}_${Math.round(v.lat / cellSize)}`;
          const b = buckets.get(key) || { lon: 0, lat: 0, items: [] };
          b.lon += v.lon;
          b.lat += v.lat;
          b.items.push(v);
          buckets.set(key, b);
        }
        const clusters = Array.from(buckets.values()).map((b) => ({
          lon: b.lon / b.items.length,
          lat: b.lat / b.items.length,
          count: b.items.length,
          first: b.items[0],
        }));
        const multiClusters = clusters.filter((c) => c.count > 1);
        const singleVessels = clusters.filter((c) => c.count === 1).map((c) => c.first);
        if (singleVessels.length > 0) {
          list.push(
            new IconLayer<VesselItem>({
              id: "live-vessels-ais-single",
              data: singleVessels,
              iconAtlas: VESSEL_ICON_URL,
              iconMapping: TRAFFIC_ICON_MAPPING,
              getIcon: () => "marker",
              getPosition: (d) => [d.lon, d.lat, 45],
              getSize: 22,
              sizeMinPixels: 16,
              sizeMaxPixels: 24,
              getAngle: (d) => -(Number(d.heading ?? d.cog ?? 0)),
              getColor: [0, 122, 255, 245],
              billboard: false,
              parameters: { depthCompare: "always" } as never,
              pickable: true,
              onHover: ({ x, y, object }) => {
                if (!object) return setHoverInfo(null);
                setHoverInfo({
                  x,
                  y,
                  title: `${isEn ? "Live Vessel" : "Embarcación AIS"} · ${object.name || object.mmsi}`,
                  lines: [
                    `${isEn ? "Type" : "Tipo"}: ${humanizeCode(object.type || (isEn ? "Vessel" : "Buque"), language)} · MMSI ${object.mmsi}`,
                    `${isEn ? "Speed" : "Vel"}: ${fmtNumber(object.sog ?? 0, language, 1)} kt | ${isEn ? "Hdg" : "Rumbo"}: ${Math.round(Number(object.heading ?? object.cog ?? 0))}°`,
                  ],
                });
              },
              onClick: ({ object }) => {
                if (!object) return;
                lastInspectHandledAtRef.current = Date.now();
                onInspectLocation(object.lon, object.lat, null, null, 0);
              },
            }),
          );
        }
        if (multiClusters.length > 0) {
          list.push(
            new ScatterplotLayer<(typeof multiClusters)[number]>({
              id: "live-vessels-clusters",
              data: multiClusters,
              getPosition: (c) => [c.lon, c.lat, 55],
              getRadius: 280,
              radiusMinPixels: 15,
              radiusMaxPixels: 22,
              getFillColor: [0, 122, 255, 235],
              getLineColor: [255, 255, 255, 245],
              lineWidthMinPixels: 2,
              stroked: true,
              parameters: { depthCompare: "always" } as never,
              pickable: true,
              onHover: ({ x, y, object }) => {
                if (!object) return setHoverInfo(null);
                setHoverInfo({
                  x,
                  y,
                  title: isEn ? `${object.count} AIS Vessels Clustered` : `Grupo de ${object.count} buques AIS`,
                  lines: [
                    isEn
                      ? `Example: ${object.first.name || object.first.mmsi} · Click to zoom in`
                      : `Ejemplo: ${object.first.name || object.first.mmsi} · Clic para acercar`,
                  ],
                });
              },
              onClick: ({ object }) => {
                if (!object || !mapRef.current) return;
                lastInspectHandledAtRef.current = Date.now();
                mapRef.current.flyTo({ center: [object.lon, object.lat], zoom: 13.4, duration: 750 });
              },
            }),
            new TextLayer<(typeof multiClusters)[number]>({
              id: "live-vessels-cluster-labels",
              data: multiClusters,
              getPosition: (c) => [c.lon, c.lat, 65],
              getText: (c) => (zoom < 9.5 ? `${c.count}` : isEn ? `${c.count} ships` : `${c.count} buques`),
              getSize: 11,
              sizeUnits: "pixels",
              getColor: [255, 255, 255, 255],
              fontFamily: "system-ui, -apple-system, sans-serif",
              fontWeight: 700,
              parameters: { depthCompare: "always" } as never,
              pickable: false,
            }),
          );
        }
      } else {
        list.push(
          new IconLayer<VesselItem>({
            id: "live-vessels-ais",
            data: vesselData,
            iconAtlas: VESSEL_ICON_URL,
            iconMapping: TRAFFIC_ICON_MAPPING,
            getIcon: () => "marker",
            getPosition: (d) => [d.lon, d.lat, 45],
            getSize: 22,
            sizeMinPixels: 16,
            sizeMaxPixels: 26,
            getAngle: (d) => -(Number(d.heading ?? d.cog ?? 0)),
            getColor: (d) => {
              const t = String(d.type || "");
              if (t.includes("Passenger") || t.includes("Ferry")) return [0, 122, 255, 245];
              if (t.includes("Cargo")) return [0, 199, 190, 245];
              if (t.includes("Tanker")) return [255, 149, 0, 245];
              if (t.includes("Fishing") || t.includes("Yacht")) return [48, 209, 88, 245];
              return [88, 86, 214, 245];
            },
            billboard: false,
            parameters: { depthCompare: "always" } as never,
            pickable: true,
            onHover: ({ x, y, object }) => {
              if (!object) return setHoverInfo(null);
              setHoverInfo({
                x,
                y,
                title: `${isEn ? "Live Vessel" : "Embarcación AIS"} · ${object.name || object.mmsi}`,
                lines: isEn
                  ? [
                      `Type: ${humanizeCode(object.type || "Vessel", language)} · MMSI ${object.mmsi}`,
                      `Speed: ${fmtNumber(object.sog ?? 0, language, 1)} kt | Heading: ${Math.round(Number(object.heading ?? object.cog ?? 0))}°${object.destination ? ` | Dest: ${object.destination}` : ""}`,
                      "Source: AISStream.io Live WebSocket",
                    ]
                  : [
                      `Tipo: ${humanizeCode(object.type || "Buque", language)} · MMSI ${object.mmsi}`,
                      `Vel: ${fmtNumber(object.sog ?? 0, language, 1)} kt | Rumbo: ${Math.round(Number(object.heading ?? object.cog ?? 0))}°${object.destination ? ` | Dest: ${object.destination}` : ""}`,
                      "Fuente: AISStream.io WebSocket en Vivo",
                    ],
              });
            },
            onClick: ({ object }) => {
              if (!object) return;
              lastInspectHandledAtRef.current = Date.now();
              onInspectLocation(object.lon, object.lat, null, null, 0);
            },
          }),
        );
      }
    }

    // 14b. OGC SensorThings API v1.1 Live & Pilot Stations
    if (layers.liveTelemetry && sensorThings.length > 0) {
      const validThings = sensorThings.filter(
        (t) => Array.isArray(t.Locations?.[0]?.location?.coordinates) && t.Locations![0].location!.coordinates.length === 2,
      );
      if (validThings.length > 0) {
        list.push(
          new ScatterplotLayer<SensorThingRecord>({
            id: "ogc-sensorthings-live",
            data: validThings,
            getPosition: (d) => d.Locations![0].location!.coordinates,
            getRadius: 1100,
            radiusMinPixels: 6,
            radiusMaxPixels: 13,
            getFillColor: (d) => {
              const cat = d.properties?.category;
              if (cat === "conagua_aquifer") return [59, 130, 246, 235];
              if (cat === "weather") return [34, 211, 238, 235];
              return [251, 191, 36, 235];
            },
            getLineColor: [255, 255, 255, 220],
            lineWidthMinPixels: 1.5,
            stroked: true,
            pickable: true,
            onHover: ({ x, y, object }) => {
              if (!object) return setHoverInfo(null);
              const ds = object.Datastreams?.[0];
              const obs = ds?.Observations?.[0];
              const unit = ds?.unitOfMeasurement?.symbol || "";
              const valStr =
                obs?.result !== null && obs?.result !== undefined
                  ? `${obs.result} ${unit}`.trim()
                  : isEn ? "SCADA Pilot Standby" : "Piloto SCADA en espera";
              setHoverInfo({
                x,
                y,
                title: `OGC Thing · ${object.name}`,
                lines: isEn
                  ? [
                      `ID: ${object["@iot.id"]} · Status: ${object.properties?.feed_status || "LIVE"}`,
                      `${ds?.name || "Reading"}: ${valStr}`,
                      `Source: ${object.properties?.source || "OGC SensorThings v1.1"}`,
                    ]
                  : [
                      `ID: ${object["@iot.id"]} · Estado: ${object.properties?.feed_status || "LIVE"}`,
                      `${ds?.name || "Medición"}: ${valStr}`,
                      `Fuente: ${object.properties?.source || "OGC SensorThings v1.1"}`,
                    ],
              });
            },
          }),
        );
      }
    }

    // 15. Coupled OGC Physics Simulation Overlays (X-05: multi-run simultaneous rendering)
    for (const run of physicsRuns) {
      if (!run.visible || !run.result?.overlay_geojson) continue;
      const procId = run.processId;
      list.push(
        new GeoJsonLayer({
          id: `ogc-physics-overlay-${run.jobId}`,
          data: run.result.overlay_geojson,
          extruded: procId === "arroyo_flood_sfincs",
          filled: true,
          stroked: true,
          pointType: "circle",
          getPointRadius: (f: GeoJSON.Feature) => (f.properties?.kind === "isochrone_origin" ? 130 : 85),
          pointRadiusMinPixels: 4,
          pointRadiusMaxPixels: 11,
          getLineWidth: (f: GeoJSON.Feature) => (f.properties?.kind === "water_pipe" ? 3 : 1.5),
          lineWidthUnits: "pixels",
          getElevation: (f: GeoJSON.Feature) => {
            if (procId !== "arroyo_flood_sfincs") return 0;
            return Math.max(0.2, Number(f.properties?.depth_m || 0.3)) * 18.0 * extrusionScale;
          },
          getFillColor: (f: GeoJSON.Feature) => {
            const p = f.properties || {};
            if (p.kind === "flood_depth_cell") {
              const d = Number(p.depth_m || 0);
              if (d >= 2.0) return [239, 68, 68, 210];
              if (d >= 1.0) return [249, 115, 22, 185];
              return [56, 189, 248, 165];
            }
            if (p.kind === "isochrone_band") {
              const m = Number(p.minutes || 15);
              if (m <= 5) return [16, 185, 129, 125];
              if (m <= 10) return [56, 189, 248, 88];
              return [99, 102, 241, 62];
            }
            if (p.kind === "water_node") {
              return Number(p.scenario_min_pressure_m || 0) >= 15.0 ? [16, 185, 129, 235] : [244, 63, 94, 235];
            }
            if (p.kind === "isochrone_origin") return [250, 204, 21, 250];
            return [34, 211, 238, 210];
          },
          getLineColor: (f: GeoJSON.Feature) => {
            const p = f.properties || {};
            if (p.kind === "water_pipe") return [34, 211, 238, 235];
            if (p.kind === "isochrone_band") return [255, 255, 255, 180];
            return [15, 23, 42, 210];
          },
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            if (p.kind === "flood_depth_cell") {
              setHoverInfo({
                x,
                y,
                title: isEn
                  ? `2D Flood · Depth ${p.depth_m} m (${humanizeCode(p.severity, language)})`
                  : `Inundación 2D · Tirante ${p.depth_m} m (${humanizeCode(p.severity, language)})`,
                lines: isEn
                  ? [`DEM Elev: ${p.elev_m} m`, p.in_arroyo ? "Active arroyo channel flow" : "Floodplain / coastal zone"]
                  : [`Cota DEM: ${p.elev_m} m`, p.in_arroyo ? "Zona de flujo de arroyo activo" : "Llanura / costa"],
              });
            } else if (p.kind === "isochrone_band") {
              setHoverInfo({
                x,
                y,
                title: isEn
                  ? `Road Network Isochrone · ${p.label || `${p.minutes} min`}`
                  : `Isócrona Red Vial · ${p.label || `${p.minutes} min`}`,
                lines: isEn
                  ? [`Reachable area: ${p.area_ha} ha`, p.include_transit ? "Includes transit routes" : "Walk-only"]
                  : [`Área alcanzada: ${p.area_ha} ha`, p.include_transit ? "Incluye rutas de autobús" : "Solo peatonal"],
              });
            } else if (p.kind === "water_node") {
              setHoverInfo({
                x,
                y,
                title: isEn ? `WNTR Node · ${p.label || p.node_id}` : `Nodo WNTR · ${p.label || p.node_id}`,
                lines: [
                  `${isEn ? "Min pressure" : "Presión mín"}: ${p.baseline_min_pressure_m} -> ${p.scenario_min_pressure_m} m (+${p.pressure_gain_m} m)`,
                  `${humanizeCode(p.status, language)}`,
                ],
              });
            } else if (p.kind === "water_pipe") {
              setHoverInfo({
                x,
                y,
                title: isEn ? `Hydraulic Pipe ${p.pipe_id}` : `Tramo Hidráulico ${p.pipe_id}`,
                lines: isEn
                  ? [`Diameter: ${p.diameter_mm} mm · Length: ${p.length_m} m`, `Peak flow: ${p.peak_flow_lps} lps`]
                  : [`Diámetro: ${p.diameter_mm} mm · Long: ${p.length_m} m`, `Gasto pico: ${p.peak_flow_lps} lps`],
              });
            } else if (p.kind === "reachable_poi" || p.kind === "isochrone_origin") {
              setHoverInfo({
                x,
                y,
                title: String(p.label || humanizeCode(p.kind, language)),
                lines: [
                  p.walk_min != null
                    ? `${fmtNumber(p.walk_min, language, 1)} min`
                    : `${isEn ? "Selected origin" : "Origen seleccionado"}`,
                ],
              });
            }
          },
        }),
      );
    }

    // 16. Moderated Citizen Participation PMDU Pins
    if (layers.citizenPins && citizenPins.length > 0) {
      list.push(
        new ScatterplotLayer<CitizenPin>({
          id: "citizen-participation-pins",
          data: citizenPins,
          getPosition: (d) => [d.lon, d.lat],
          getRadius: 220,
          radiusMinPixels: 7,
          radiusMaxPixels: 15,
          getFillColor: (d) => {
            if (d.category === "water") return [0, 114, 178, 245];
            if (d.category === "flood_heat") return [213, 94, 0, 245];
            if (d.category === "mobility") return [86, 180, 233, 245];
            if (d.category === "housing") return [204, 121, 167, 245];
            if (d.category === "solar_energy") return [240, 228, 66, 245];
            return [0, 158, 115, 245];
          },
          getLineColor: [255, 255, 255, 250],
          lineWidthMinPixels: 2,
          stroked: true,
          pickable: true,
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            setHoverInfo({
              x,
              y,
              title: `${object.title}`,
              lines: [
                `${object.pmdu_period} · ${object.author_alias}`,
                `${object.comment.slice(0, 110)}${object.comment.length > 110 ? "..." : ""}`,
              ],
            });
          },
          onClick: ({ object }) => {
            if (!object) return;
            lastInspectHandledAtRef.current = Date.now();
            const elev = mapRef.current
              ? queryRealElevationRef.current(mapRef.current, [object.lon, object.lat])
              : null;
            onInspectLocation(object.lon, object.lat, null, null, elev);
          },
        }),
      );
    }

    if (pendingPinCoords) {
      list.push(
        new ScatterplotLayer({
          id: "citizen-pin-draft",
          data: [pendingPinCoords],
          getPosition: (d) => [d.lon, d.lat],
          getRadius: 260,
          radiusMinPixels: 9,
          radiusMaxPixels: 18,
          getFillColor: [250, 204, 21, 245],
          getLineColor: [15, 23, 42, 255],
          lineWidthMinPixels: 2.5,
          stroked: true,
          pickable: false,
        }),
      );
    }

    // 17. Aino-Style AI Spatial Chat Highlight Overlay
    if (aiMapHighlight?.highlight_geojson?.features && aiMapHighlight.highlight_geojson.features.length > 0) {
      const hlNonce = aiMapHighlight._appliedAt ?? 0;
      list.push(
        new GeoJsonLayer({
          id: `ai-spatial-highlight-${aiMapHighlight.intent}-${hlNonce}`,
          data: aiMapHighlight.highlight_geojson,
          stroked: true,
          filled: true,
          pointType: "circle",
          getPointRadius: 280,
          pointRadiusMinPixels: 8,
          pointRadiusMaxPixels: 16,
          getFillColor: (f: GeoJSON.Feature) =>
            (f.properties?._ai_color as [number, number, number, number]) || [10, 132, 255, 165],
          getLineColor: (f: GeoJSON.Feature) =>
            (f.properties?._ai_line_color as [number, number, number, number]) || [255, 255, 255, 235],
          getLineWidth: 2.2,
          lineWidthMinPixels: 1.5,
          lineWidthUnits: "pixels",
          pickable: true,
          autoHighlight: true,
          highlightColor: [255, 255, 255, 140],
          onHover: ({ x, y, object }) => {
            if (!object) return setHoverInfo(null);
            const p = object.properties || {};
            setHoverInfo({
              x,
              y,
              title: String(p._ai_title || aiMapHighlight.title || "AI Spatial Filter"),
              lines: [
                String(p._ai_detail || aiMapHighlight.subtitle || ""),
                isEn ? "Aino Spatial Filter · Click to inspect" : "Filtro Espacial IA · Clic para inspeccionar",
              ].filter(Boolean),
            });
          },
          onClick: ({ coordinate }) => {
            if (!coordinate) return;
            lastInspectHandledAtRef.current = Date.now();
            const elev = mapRef.current
              ? queryRealElevationRef.current(mapRef.current, [coordinate[0], coordinate[1]])
              : null;
            onInspectLocation(coordinate[0], coordinate[1], null, null, elev);
          },
        }),
      );

      const pointLabels = aiMapHighlight.highlight_geojson.features
        .filter((f) => f.geometry?.type === "Point" && Array.isArray((f.geometry as GeoJSON.Point).coordinates))
        .slice(0, 15)
        .map((f) => ({
          position: (f.geometry as GeoJSON.Point).coordinates as [number, number],
          text: String(f.properties?._ai_title || f.properties?.facility_name || "").slice(0, 28),
        }))
        .filter((d) => Boolean(d.text));
      if (pointLabels.length > 0) {
        list.push(
          new TextLayer({
            id: `ai-spatial-highlight-labels-${aiMapHighlight.intent}-${hlNonce}`,
            data: pointLabels,
            getPosition: (d: { position: [number, number] }) => d.position,
            getText: (d: { text: string }) => d.text,
            getSize: 11,
            getColor: theme === "dark" ? [255, 255, 255, 240] : [20, 20, 24, 240],
            outlineWidth: 3,
            outlineColor: theme === "dark" ? [10, 12, 16, 230] : [255, 255, 255, 235],
            fontFamily: "-apple-system, BlinkMacSystemFont, sans-serif",
            fontWeight: 600,
            getPixelOffset: [0, -14],
            pickable: false,
          }),
        );
      }
    }

    // 17b. Priority Action Target Highlight + Clinic/Transit Lines (X-04) & Active Selection Halo (X-13)
    if (selectedAgebId && geoCache.agebs) {
      const selFeats = (geoCache.agebs.features || []).filter(
        (f) => f.properties?.cvegeo_ageb === selectedAgebId,
      );
      if (selFeats.length > 0) {
        list.push(
          new GeoJsonLayer({
            id: "selected-ageb-halo-layer",
            data: { type: "FeatureCollection", features: selFeats },
            stroked: true,
            filled: false,
            getLineColor: [255, 214, 10, 255],
            getLineWidth: 4,
            lineWidthMinPixels: 3,
            lineWidthUnits: "pixels",
            parameters: { depthCompare: "always" } as never,
            pickable: false,
          }),
        );
      }
    }

    if (highlightedAgebId && geoCache.agebs) {
      const targetFeats = (geoCache.agebs.features || []).filter(
        (f) => f.properties?.cvegeo_ageb === highlightedAgebId,
      );
      if (targetFeats.length > 0) {
        list.push(
          new GeoJsonLayer({
            id: "ageb-fly-highlight-layer",
            data: { type: "FeatureCollection", features: targetFeats },
            stroked: true,
            filled: true,
            getFillColor: [10, 132, 255, 115],
            getLineColor: [255, 214, 10, 255],
            getLineWidth: 5,
            lineWidthMinPixels: 3.5,
            lineWidthUnits: "pixels",
            pickable: false,
          }),
        );
      }
    }

    if (actionHighlight) {
      const origin: [number, number] = [actionHighlight.camera.lon, actionHighlight.camera.lat];
      const connectorData: {
        source: [number, number];
        target: [number, number];
        color: [number, number, number, number];
        label: string;
      }[] = [];
      if (actionHighlight.nearestHealth) {
        connectorData.push({
          source: origin,
          target: [actionHighlight.nearestHealth.lon, actionHighlight.nearestHealth.lat],
          color: [16, 185, 129, 245],
          label: `${actionHighlight.nearestHealth.name} (${fmtNumber(actionHighlight.nearestHealth.distance_m, language)} m)`,
        });
      }
      if (actionHighlight.nearestTransit) {
        connectorData.push({
          source: origin,
          target: [actionHighlight.nearestTransit.lon, actionHighlight.nearestTransit.lat],
          color: [245, 158, 11, 245],
          label: `${actionHighlight.nearestTransit.name} (${fmtNumber(actionHighlight.nearestTransit.distance_m, language)} m)`,
        });
      }
      if (connectorData.length > 0) {
        list.push(
          new LineLayer<(typeof connectorData)[number]>({
            id: "action-highlight-connectors",
            data: connectorData,
            getSourcePosition: (d) => [d.source[0], d.source[1], 25],
            getTargetPosition: (d) => [d.target[0], d.target[1], 25],
            getColor: (d) => d.color,
            getWidth: 3,
            widthUnits: "pixels",
            parameters: { depthCompare: "always" } as never,
            pickable: false,
          }),
          new ScatterplotLayer<(typeof connectorData)[number]>({
            id: "action-highlight-endpoints",
            data: connectorData,
            getPosition: (d) => [d.target[0], d.target[1], 30],
            getRadius: 75,
            radiusMinPixels: 6,
            radiusMaxPixels: 11,
            getFillColor: (d) => d.color,
            getLineColor: [255, 255, 255, 255],
            lineWidthMinPixels: 2,
            stroked: true,
            parameters: { depthCompare: "always" } as never,
            pickable: false,
          }),
          new TextLayer<(typeof connectorData)[number]>({
            id: "action-highlight-endpoint-labels",
            data: connectorData,
            getPosition: (d) => [d.target[0], d.target[1], 45],
            getText: (d) => d.label,
            getSize: 11,
            sizeUnits: "pixels",
            getColor: [255, 255, 255, 255],
            background: true,
            getBackgroundColor: [15, 23, 42, 220],
            backgroundPadding: [5, 3],
            getPixelOffset: [0, -14],
            parameters: { depthCompare: "always" } as never,
            pickable: false,
          }),
        );
      }
      list.push(
        new TextLayer<ActionHighlightTarget>({
          id: "action-highlight-title",
          data: [actionHighlight],
          getPosition: (d) => [d.camera.lon, d.camera.lat, 55],
          getText: (d) =>
            `${d.title}${d.population2025 ? ` · ${fmtNumber(d.population2025, language)} ${isEn ? "res" : "hab"}` : ""}`,
          getSize: 12,
          sizeUnits: "pixels",
          fontWeight: 700,
          getColor: [255, 255, 255, 255],
          background: true,
          getBackgroundColor: [10, 132, 255, 235],
          backgroundPadding: [7, 4],
          getPixelOffset: [0, -24],
          parameters: { depthCompare: "always" } as never,
          pickable: false,
        }),
      );
    }

    // 18. Glowing Click-to-Inspect Location Selection Ring
    if (selectedPoint) {
      list.push(
        new ScatterplotLayer({
          id: "selected-inspect-ring-outer",
          data: [selectedPoint],
          getPosition: (d: { lon: number; lat: number }) => [d.lon, d.lat],
          getRadius: 210,
          radiusMinPixels: 11,
          radiusMaxPixels: 22,
          getFillColor: [0, 122, 255, 58],
          getLineColor: [255, 255, 255, 245],
          lineWidthMinPixels: 2.5,
          stroked: true,
          pickable: false,
        }),
        new ScatterplotLayer({
          id: "selected-inspect-ring-core",
          data: [selectedPoint],
          getPosition: (d: { lon: number; lat: number }) => [d.lon, d.lat],
          getRadius: 85,
          radiusMinPixels: 5,
          radiusMaxPixels: 9,
          getFillColor: [0, 122, 255, 255],
          getLineColor: [255, 255, 255, 255],
          lineWidthMinPixels: 2,
          stroked: true,
          pickable: false,
        }),
      );
    }

    return list;
  }, [
    activeMetric,
    agebs3dMode,
    aiMapHighlight,
    buildings,
    citizenPins,
    colorblindSafe,
    corridorArcs,
    extrusionScale,
    geoCache,
    forceH3Urban,
    h3Cells,
    h3Extruded,
    isEn,
    layers,
    liveTelemetry,
    pendingPinCoords,
    resolvedH3Res,
    selectedPoint,
    sensorThings,
    physicsRuns,
    actionHighlight,
    language,
    onInspectLocation,
    phase,
    selectedAgebId,
    highlightedAgebId,
    selectedH3Index,
    simulation,
    scenarioImpactMap,
    terrain3dEnabled,
    terrainExaggeration,
    theme,
    tileset3dUrl,
    tilesetError,
    zoom,
    zoning,
  ]);

  useEffect(() => {
    overlayRef.current?.setProps({ layers: deckLayers as never[] });
  }, [deckLayers]);

  const autoH3Res = zoom < 7.8 ? 5 : zoom < 9.6 ? 6 : zoom < 11.4 ? 7 : zoom < 13.6 ? 8 : 9;
  const h3AreaByRes: Record<number, number> = { 5: 252.9, 6: 36.1, 7: 5.16, 8: 0.74, 9: 0.11 };
  const showH3MismatchBanner =
    layers.h3Grid && h3Resolution !== "auto" && Math.abs(resolvedH3Res - autoH3Res) >= 1;

  return (
    <div
      onMouseLeave={() => setHoverInfo(null)}
      className={`relative h-full w-full overflow-hidden ${
        pinPlacementMode || pickIsochroneOriginMode ? "cursor-crosshair" : ""
      } ${rightSidebarOpen ? "telemetry-open" : ""}`}
    >
      <div
        ref={containerRef}
        aria-label={isEn ? "Interactive 3D map of Baja California Sur" : "Mapa 3D interactivo de Baja California Sur"}
        className="h-full w-full"
      />

      {pickIsochroneOriginMode && (
        <div
          role="status"
          aria-live="polite"
          className="hig-glass-toolbar pointer-events-auto absolute left-1/2 top-[72px] z-40 flex max-w-[calc(100vw-32px)] -translate-x-1/2 items-center gap-3 rounded-full border border-[#30D158]/60 px-4 py-2 text-[12px] text-[var(--hig-green)]"
        >
          <span className="font-semibold">
            {isEn
              ? "Click any street or colony on the map to launch 15-min isochrones"
              : "Haz clic en el mapa para calcular isócronas desde ese origen"}
          </span>
          <button
            type="button"
            onClick={onCancelIsochroneOrigin}
            className="rounded-full bg-[var(--hig-pill-bg)] px-3 py-0.5 text-[11px] font-semibold text-[var(--hig-ink)] hover:bg-[var(--hig-pill-hover)] cursor-pointer"
          >
            {isEn ? "Cancel" : "Cancelar"}
          </button>
        </div>
      )}

      {showH3MismatchBanner && !pinPlacementMode && !pickIsochroneOriginMode && (
        <div
          role="status"
          className="hig-glass-toolbar pointer-events-auto absolute left-1/2 top-[116px] z-20 flex max-w-[calc(100vw-32px)] -translate-x-1/2 items-center gap-2.5 rounded-full border border-[#FF9F0A]/50 px-3.5 py-1 text-[11px] text-[var(--hig-ink)] shadow-sm"
        >
          <span className="font-mono-num">
            {isEn
              ? `R${resolvedH3Res} at Z${Math.round(zoom)}: ${fmtNumber(h3AreaByRes[resolvedH3Res] ?? 36.1, language, 1)} km² cells`
              : `R${resolvedH3Res} a Z${Math.round(zoom)}: celdas de ${fmtNumber(h3AreaByRes[resolvedH3Res] ?? 36.1, language, 1)} km²`}
          </span>
          {onResetH3Auto && (
            <button
              type="button"
              onClick={onResetH3Auto}
              className="rounded-full bg-[var(--hig-accent)] px-2.5 py-0.5 text-[10.5px] font-semibold text-white hover:opacity-95 cursor-pointer"
            >
              {isEn ? "Back to Auto" : "Volver a Auto"}
            </button>
          )}
        </div>
      )}

      {pinPlacementMode && (
        <div
          role="status"
          aria-live="polite"
          className="hig-glass-toolbar pointer-events-auto absolute left-1/2 top-[72px] z-40 flex max-w-[calc(100vw-32px)] -translate-x-1/2 items-center gap-3 rounded-full border border-[#FF9F0A]/50 px-4 py-2 text-[12px] text-[var(--hig-amber)]"
        >
          <span className="font-semibold">
            {isEn
              ? "Click anywhere on the 3D map to drop your PMDU consultation pin"
              : "Haz clic en cualquier punto del mapa 3D para ubicar tu pin PMDU"}
          </span>
          <button
            type="button"
            onClick={onCancelPinPlacement}
            className="rounded-full bg-[var(--hig-pill-bg)] px-3 py-0.5 text-[11px] font-semibold text-[var(--hig-ink)] hover:bg-[var(--hig-pill-hover)] cursor-pointer"
          >
            {isEn ? "Cancel" : "Cancelar"}
          </button>
        </div>
      )}

      {/* Aino-Style Active Spatial Chat Filter Legend Pill */}
      {!pinPlacementMode && aiMapHighlight && (
        <div
          role="region"
          aria-label={isEn ? "Active AI map visualization" : "Visualización IA activa en mapa"}
          className="hig-glass-toolbar pointer-events-auto absolute left-1/2 top-[72px] z-20 flex max-w-[calc(100vw-40px)] -translate-x-1/2 flex-wrap items-center gap-2 rounded-full px-3.5 py-1.5 text-[11px] shadow-md"
        >
          <span className="flex items-center gap-1.5 font-semibold text-[var(--hig-accent)]">
            <Sparkles className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{aiMapHighlight.title}</span>
          </span>
          <span className="font-mono-num rounded-full bg-[var(--hig-accent)]/15 px-2 py-0.5 text-[10px] font-semibold text-[var(--hig-accent)]">
            {aiMapHighlight.matched_count}
          </span>
          {aiMapHighlight.legend && aiMapHighlight.legend.length > 0 && (
            <>
              <span className="hidden md:inline-block h-3 w-px bg-[var(--hig-divider)]" />
              <div className="hidden md:flex items-center gap-2.5">
                {aiMapHighlight.legend.map((lg) => (
                  <span key={lg.label} className="inline-flex items-center gap-1 text-[10.5px] text-[var(--hig-ink-2)] whitespace-nowrap">
                    <span className="h-2 w-2 rounded-full shrink-0 ring-1 ring-black/10" style={{ backgroundColor: lg.color }} />
                    <span>{lg.label}</span>
                  </span>
                ))}
              </div>
            </>
          )}
          {onClearAiHighlight && (
            <button
              type="button"
              onClick={onClearAiHighlight}
              aria-label={isEn ? "Clear AI map visualization" : "Quitar filtro IA del mapa"}
              className="flex h-6 w-6 max-sm:h-11 max-sm:w-11 shrink-0 items-center justify-center rounded-full bg-[var(--hig-pill-bg)] text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)] cursor-pointer"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      )}

      {/* Hover Tooltip (Below Sidebars & Sheets, Hidden When Overlays Active) */}
      {hoverInfo && !suppressHoverTooltip && (
        <div
          className="hig-glass-popover pointer-events-none fixed z-10 max-w-[270px] rounded-2xl px-3.5 py-2.5 text-[11.5px]"
          style={{
            left: Math.max(
              16,
              Math.min(
                typeof window !== "undefined"
                  ? window.innerWidth - (rightSidebarOpen && window.innerWidth >= 640 ? 430 : 290)
                  : 800,
                hoverInfo.x + 14,
              ),
            ),
            top: Math.max(
              76,
              Math.min(typeof window !== "undefined" ? window.innerHeight - 168 : 600, hoverInfo.y + 14),
            ),
          }}
        >
          <p className="font-semibold text-[var(--hig-cyan)]">{hoverInfo.title}</p>
          {hoverInfo.lines.map((ln, idx) => (
            <p key={idx} className="text-[var(--hig-ink-2)] leading-snug mt-0.5">
              {ln}
            </p>
          ))}
        </div>
      )}

      {/* Compact Floating 2D/3D Pitch & Reset BCS Controls (Right above MapLibre Nav) */}
      <div
        className={`pointer-events-auto absolute max-sm:bottom-[272px] max-sm:right-[22px] sm:bottom-[168px] ${
          rightSidebarOpen ? "sm:right-[428px]" : "sm:right-[26px]"
        } z-20 flex flex-col gap-1.5 transition-all`}
      >
        <button
          type="button"
          onClick={() => {
            const m = mapRef.current;
            if (!m) return;
            const nextFlat = !isPitchFlat;
            setIsPitchFlat(nextFlat);
            if (m.isMoving()) m.stop();
            m.easeTo({ pitch: nextFlat ? 0 : 52, duration: 550 });
          }}
          aria-pressed={!isPitchFlat}
          aria-label={isEn ? "Toggle 2D / 3D camera tilt" : "Alternar inclinación 2D / 3D"}
          title={isEn ? "Toggle 2D / 3D Tilt" : "Inclinación 2D / 3D"}
          className="hig-glass-toolbar hig-lift flex h-8 w-8 max-sm:h-11 max-sm:w-11 items-center justify-center rounded-full font-mono-num text-[10.5px] font-bold text-[var(--hig-ink)] cursor-pointer"
        >
          {isPitchFlat ? "2D" : "3D"}
        </button>
        <button
          type="button"
          onClick={() => {
            const m = mapRef.current;
            if (m) {
              setIsPitchFlat(false);
              if (m.isMoving()) m.stop();
              m.flyTo({ center: [-111.55, 25.15], zoom: 6.6, pitch: 48, bearing: -14, duration: 1000 });
            }
            onResetStateView?.();
          }}
          aria-label={isEn ? "Reset view to all of Baja California Sur" : "Restablecer vista estatal BCS"}
          title={isEn ? "Reset Statewide View" : "Vista Estatal BCS"}
          className="hig-glass-toolbar hig-lift flex h-8 w-8 max-sm:h-11 max-sm:w-11 items-center justify-center rounded-full text-[var(--hig-accent)] cursor-pointer"
        >
          <LocateFixed className="h-3.5 w-3.5" aria-hidden="true" />
        </button>
        <span className="hidden lg:inline-block max-w-[92px] rounded-xl bg-[var(--hig-glass)]/95 px-2 py-1 text-center text-[9px] font-medium leading-tight text-[var(--hig-ink-2)] border border-[var(--hig-border)] shadow-sm">
          {isEn ? "Right-drag: rotate · ? keys" : "Clic der.: rotar · ? atajos"}
        </span>
      </div>

      {/* Desktop Active Layer Legend Pill (Above Bottom Dock — Zero Collision) */}
      <div
        className={`hidden md:block pointer-events-auto absolute bottom-[62px] z-20 transition-all ${
          leftSidebarOpen ? "left-[324px]" : "left-4"
        }`}
      >
        {legendOpen && (
          <div className="hig-glass-popover mb-2 w-64 rounded-2xl p-3 text-[11px] space-y-2">
            <div className="flex items-center justify-between border-b border-[var(--hig-divider)] pb-1.5">
              <span className="font-semibold text-[var(--hig-ink)]">
                {isEn ? "Active Map Legend" : "Leyenda Activa"}
              </span>
              <button
                type="button"
                onClick={() => setLegendOpen(false)}
                aria-label={isEn ? "Close legend" : "Cerrar leyenda"}
                className="flex h-5 w-5 items-center justify-center rounded-full bg-[var(--hig-pill-bg)] text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)] cursor-pointer"
              >
                <X className="h-3 w-3" />
              </button>
            </div>
            <div className="space-y-1 text-[10.5px] text-[var(--hig-ink-2)]">
              {layers.h3Grid && (
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#5856D6]" />
                    <span>{isEn ? `Uber H3 Grid (Res ${resolvedH3Res})` : `Malla Uber H3 (Res ${resolvedH3Res})`}</span>
                  </span>
                  <span className="font-mono-num text-[9.5px] text-[var(--hig-ink-3)]">{fmtNumber(h3Cells.length, language)}</span>
                </div>
              )}
              {layers.agebs && (
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#30D158]" />
                    <span>{isEn ? METRIC_CATALOG[activeMetric].shortLabelEn : METRIC_CATALOG[activeMetric].shortLabel}</span>
                  </span>
                  <span className="font-mono-num text-[9.5px] text-[var(--hig-ink-3)]">1,155 AGEBs</span>
                </div>
              )}
              {layers.buildings3d && (
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#007AFF]" />
                    <span>{isEn ? "3D Buildings" : "Edificios 3D"}</span>
                  </span>
                  <span className="font-mono-num text-[9.5px] text-[var(--hig-ink-3)]">
                    {fmtNumber(scopeTotalBuildings, language)}
                  </span>
                </div>
              )}
              {layers.airTraffic && (
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#F59E0B]" />
                    <span>{isEn ? "Live Aircraft (ADS-B)" : "Aviones (ADS-B)"}</span>
                  </span>
                  <span className="font-mono-num text-[9.5px] text-[#D97706]">
                    {liveTelemetry?.aircraft?.count ?? 0}
                  </span>
                </div>
              )}
              {layers.marineTraffic && (
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#007AFF]" />
                    <span>{isEn ? "Live Vessels (AIS)" : "Buques (AIS)"}</span>
                  </span>
                  <span className="font-mono-num text-[9.5px] text-[var(--hig-accent)]">
                    {liveTelemetry?.marine?.capped && liveTelemetry?.marine?.total_detected
                      ? isEn
                        ? `${liveTelemetry.marine.count} of ${liveTelemetry.marine.total_detected} (cap)`
                        : `${liveTelemetry.marine.count} de ${liveTelemetry.marine.total_detected} (tope)`
                      : liveTelemetry?.marine?.count ?? 0}
                  </span>
                </div>
              )}
              {layers.aquifers && (
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#0A84FF]" />
                    <span>{isEn ? "CONAGUA Aquifers" : "Acuíferos CONAGUA"}</span>
                  </span>
                  <span className="font-mono-num text-[9.5px] text-[var(--hig-ink-3)]">40</span>
                </div>
              )}
              {layers.anps && (
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#28CD41]" />
                    <span>{isEn ? "Protected Areas (ANPs)" : "Áreas Naturales ANP"}</span>
                  </span>
                  <span className="font-mono-num text-[9.5px] text-[var(--hig-ink-3)]">76</span>
                </div>
              )}
              {layers.hazardAtlas && (
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#FF3B30]" />
                    <span>{isEn ? "Flood & Surge Risk" : "Atlas de Riesgos"}</span>
                  </span>
                  <span className="font-mono-num text-[9.5px] text-[var(--hig-ink-3)]">641</span>
                </div>
              )}
              {phase === "scenarios" && scenarioImpactMap && (
                <div className="mt-1.5 border-t border-[var(--hig-divider)] pt-1.5 space-y-1">
                  <p className="text-[9.5px] font-semibold uppercase tracking-wide text-[var(--hig-ink-3)]">
                    {isEn ? "2050 Scenario Impact" : "Impacto Escenario 2050"}
                  </p>
                  <div className="flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#10B981]" />
                    <span>{isEn ? "Compact Infill & Relief" : "Redensificación + Alivio"}</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#0EA5E9]" />
                    <span>{isEn ? "Balanced Transition" : "Transición Equilibrada"}</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#8B5CF6]" />
                    <span>{isEn ? "ANP Statutory Lock" : "Reserva ANP Intocable"}</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#EF4444]" />
                    <span>{isEn ? "Surge / Breach Stress" : "Estrés Costero / Ruptura"}</span>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
        <div className="flex items-center gap-1.5">
          {layers.h3Grid && zoom >= 13.0 && (
            <button
              type="button"
              onClick={() => setForceH3Urban((v) => !v)}
              className={`hig-glass-toolbar hig-lift flex h-8 items-center gap-1 rounded-full px-2.5 text-[10.5px] font-semibold cursor-pointer ${
                forceH3Urban ? "text-[#5856D6]" : "text-[var(--hig-ink-2)]"
              }`}
              title={
                isEn
                  ? "H3 hex grid auto-hides at urban scale (z>=13) so parcels & blocks stay legible"
                  : "La malla H3 se oculta automáticamente en escala urbana (z>=13) para no tapar manzanas"
              }
            >
              <span>
                {forceH3Urban
                  ? isEn
                    ? "Hide H3 (z≥13)"
                    : "Ocultar H3 (z≥13)"
                  : isEn
                    ? "H3 Off (z≥13) · Show"
                    : "H3 Oculta (z≥13) · Ver"}
              </span>
            </button>
          )}
          <button
            type="button"
            onClick={() => setLegendOpen((v) => !v)}
            aria-expanded={legendOpen}
            className={`hig-glass-toolbar hig-lift flex h-8 items-center gap-1.5 rounded-full px-3 text-[11px] font-semibold cursor-pointer ${
              legendOpen ? "text-[var(--hig-accent)]" : "text-[var(--hig-ink)]"
            }`}
          >
            <Layers className="h-3.5 w-3.5 text-[var(--hig-accent)]" aria-hidden="true" />
            <span>{isEn ? "Legend" : "Leyenda"}</span>
          </button>
        </div>
      </div>

      {/* Bottom Floating HIG Dynamic Island Telemetry & Quick Actions */}
      <div
        className={`hig-glass-toolbar pointer-events-auto absolute max-sm:bottom-3 max-sm:left-2.5 max-sm:right-[62px] sm:bottom-4 ${
          leftSidebarOpen && rightSidebarOpen
            ? "sm:left-[calc(50%-44px)]"
            : rightSidebarOpen
              ? "sm:left-[calc(50%-229px)] 2xl:left-[calc(50%-185px)]"
              : leftSidebarOpen
                ? "sm:left-[calc(50%+150px)]"
                : "sm:left-1/2"
        } ${
          rightSidebarOpen
            ? "sm:max-w-[calc(100vw-476px)] 2xl:max-w-[calc(100vw-240px)]"
            : "sm:max-w-[calc(100vw-320px)] 2xl:max-w-[calc(100vw-240px)]"
        } overflow-x-auto sm:-translate-x-1/2 max-sm:px-3 sm:px-2.5 2xl:px-3.5 z-20 flex items-center justify-between sm:justify-center gap-1.5 2xl:gap-2 rounded-full max-sm:min-h-[44px] py-1.5 text-[11.5px] whitespace-nowrap transition-all`}
      >
        <span className="flex items-center gap-1.5 font-mono-num text-[var(--hig-ink-2)] shrink-0">
          <Compass className="h-3.5 w-3.5 text-[var(--hig-accent)]" aria-hidden="true" />
          Z {zoom.toFixed(1)}
        </span>
        <span className="h-3 w-px bg-[var(--hig-divider)] shrink-0" />
        <span className="flex items-center gap-1 font-mono-num text-[var(--hig-green)] shrink-0">
          <Mountain className="h-3.5 w-3.5" aria-hidden="true" />
          {liveElevationM !== null
            ? `${fmtNumber(liveElevationM, language)} ${isEn ? "m ASL" : "msnm"}`
            : isEn ? "— m ASL" : "— msnm"}
        </span>

        {activeTourId ? (
          <>
            <span className="h-3 w-px bg-[var(--hig-divider)] shrink-0" />
            <div className="flex items-center gap-1.5 min-w-0">
              <span
                title={tourStepNote}
                className="flex items-center gap-1.5 font-medium text-[#BF5AF2] truncate max-w-[260px]"
              >
                <Film className="h-3.5 w-3.5 text-[#BF5AF2] animate-pulse shrink-0" aria-hidden="true" />
                <span className="truncate">{tourStepTitle || (isEn ? "3D Tour..." : "Vuelo 3D...")}</span>
              </span>
              {tourStepNote && (
                <span className="hidden xl:inline-block truncate max-w-[260px] text-[10.5px] text-[var(--hig-ink-2)]">
                  · {tourStepNote}
                </span>
              )}
              <button
                type="button"
                aria-label={isEn ? "Previous waypoint" : "Parada anterior"}
                onClick={() => setTourStepIndex((i) => Math.max(0, i - 1))}
                className="rounded-full bg-[var(--hig-pill-bg)] p-1 text-[var(--hig-ink)] hover:bg-[var(--hig-pill-hover)] cursor-pointer shrink-0"
              >
                <ChevronLeft className="h-3 w-3" />
              </button>
              <button
                type="button"
                aria-label={tourPaused ? (isEn ? "Resume tour" : "Reanudar") : isEn ? "Pause tour" : "Pausa"}
                onClick={() => setTourPaused((p) => !p)}
                className="rounded-full bg-[var(--hig-pill-bg)] p-1 text-[var(--hig-ink)] hover:bg-[var(--hig-pill-hover)] cursor-pointer shrink-0"
              >
                {tourPaused ? <Play className="h-3 w-3" /> : <Pause className="h-3 w-3" />}
              </button>
              <button
                type="button"
                aria-label={isEn ? "Next waypoint" : "Siguiente parada"}
                onClick={() => setTourStepIndex((i) => i + 1)}
                className="rounded-full bg-[var(--hig-pill-bg)] p-1 text-[var(--hig-ink)] hover:bg-[var(--hig-pill-hover)] cursor-pointer shrink-0"
              >
                <ChevronRight className="h-3 w-3" />
              </button>
              <button
                type="button"
                onClick={() => onStopTour?.()}
                className="flex min-h-[28px] max-sm:min-h-[36px] items-center gap-1 rounded-full bg-[#FF453A]/20 px-2.5 py-0.5 text-[10.5px] font-semibold text-[var(--hig-red)] hover:bg-[#FF453A]/30 cursor-pointer shrink-0"
              >
                <Square className="h-2.5 w-2.5 fill-current" />
                <span>{isEn ? "Stop" : "Detener"}</span>
              </button>
            </div>
          </>
        ) : (
          <>
            {zoom >= 11.5 && (
              <>
                <span className="hidden md:inline-block h-3 w-px bg-[var(--hig-divider)] shrink-0" />
                <span className="hidden md:inline-flex items-center gap-1 font-mono-num text-[var(--hig-cyan)] shrink-0">
                  <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
                    {terrain3dEnabled && terrainExaggeration > 0 && layers.buildings3d
                    ? loadingBuildings
                      ? isEn ? "Loading 3D..." : "Cargando 3D..."
                      : (
                        <>
                          {fmtNumber(buildings.length, language)}
                          <span className="hidden 2xl:inline"> / {fmtNumber(scopeTotalBuildings, language)} vis.</span>
                          <span className="2xl:hidden"> 3D</span>
                        </>
                      )
                    : tilesLoadedCount > 0
                      ? `${tilesLoadedCount} .glb tiles`
                      : (
                        <>
                          {fmtNumber(buildings.length, language)}
                          <span className="hidden 2xl:inline"> / {fmtNumber(scopeTotalBuildings, language)}</span>
                        </>
                      )}
                </span>
              </>
            )}

            {/* Cities Popover (Mobile) & Inline Quick-Jump Pills (Desktop — Always Accessible!) */}
            <span className="h-3 w-px bg-[var(--hig-divider)] shrink-0" />
            <div className="hidden sm:flex items-center gap-1">
              {[
                { slug: "la_paz", label: "La Paz", cls: "bg-[#0A84FF]/15 text-[var(--hig-accent)] hover:bg-[#0A84FF]/25" },
                { slug: "cabo_san_lucas", label: "Los Cabos", cls: "bg-[#30D158]/15 text-[var(--hig-green)] hover:bg-[#30D158]/25" },
                { slug: "loreto", label: "Loreto", cls: "bg-[#BF5AF2]/15 text-[#8944AB] hover:bg-[#BF5AF2]/25" },
              ].map((c) => (
                <button
                  key={c.slug}
                  type="button"
                  onClick={() => onQuickJumpCity(c.slug)}
                  className={`rounded-full px-2 2xl:px-2.5 py-0.5 text-[10.5px] font-semibold transition-colors cursor-pointer ${c.cls}`}
                >
                  {c.label}
                </button>
              ))}
            </div>

            <div ref={citiesPopoverRef} className="relative sm:hidden">
              <button
                type="button"
                onClick={() => {
                  setToursMenuOpen(false);
                  setCitiesMenuOpen((v) => !v);
                }}
                aria-expanded={citiesMenuOpen}
                className="flex min-h-[44px] items-center gap-1 rounded-full bg-[#0A84FF]/15 px-3.5 py-1.5 text-[11px] font-semibold text-[var(--hig-accent)] cursor-pointer"
              >
                <span>{isEn ? "Cities" : "Ciudades"}</span>
                <ChevronUp className="h-3 w-3" aria-hidden="true" />
              </button>
              {citiesMenuOpen && (
                <div className="hig-glass-popover fixed bottom-[66px] right-[62px] z-50 w-44 rounded-2xl p-1.5 space-y-1">
                  {[
                    { slug: "la_paz", label: "La Paz 3D" },
                    { slug: "cabo_san_lucas", label: "Los Cabos 3D" },
                    { slug: "loreto", label: "Loreto 3D" },
                    { slug: "san_jose_del_cabo", label: "San José del Cabo" },
                  ].map((c) => (
                    <button
                      key={c.slug}
                      type="button"
                      onClick={() => {
                        setCitiesMenuOpen(false);
                        onQuickJumpCity(c.slug);
                      }}
                      className="flex w-full min-h-[40px] items-center rounded-xl px-3 py-1.5 text-left text-[12px] font-medium text-[var(--hig-ink)] hover:bg-[var(--hig-pill-hover)] cursor-pointer"
                    >
                      {c.label}
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Custom Frosted Popover Menu for 3D Aerial Tours */}
            <div ref={toursPopoverRef} className="relative hidden md:block">
              <button
                type="button"
                onClick={() => {
                  setCitiesMenuOpen(false);
                  setToursMenuOpen((v) => !v);
                }}
                aria-expanded={toursMenuOpen}
                className={`flex items-center gap-1.5 rounded-full px-2 2xl:px-2.5 py-0.5 text-[10.5px] font-semibold transition-colors cursor-pointer ${
                  toursMenuOpen
                    ? "bg-[var(--hig-accent)] text-white"
                    : "bg-[var(--hig-pill-bg)] text-[var(--hig-ink)] hover:bg-[var(--hig-pill-hover)]"
                }`}
              >
                <Film className="h-3 w-3 text-[#BF5AF2]" aria-hidden="true" />
                <span>{isEn ? "3D Tours" : "Vuelos 3D"}</span>
                <ChevronUp className="h-3 w-3 opacity-70" aria-hidden="true" />
              </button>
              {toursMenuOpen && (
                <div className="hig-glass-popover absolute bottom-full mb-2 left-1/2 -translate-x-1/2 z-[120] w-56 rounded-2xl p-1.5 space-y-0.5">
                  <p className="px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--hig-ink-3)]">
                    {isEn ? "3D Aerial Fly-throughs" : "Recorridos Aéreos 3D"}
                  </p>
                  {(tours && tours.length > 0
                    ? tours
                    : [
                        { id: "el_tezal", short_label: "El Tezal Flight" },
                        { id: "la_paz_malecon", short_label: "La Paz Waterfront" },
                        { id: "loreto_bahia", short_label: "Loreto Bay" },
                      ]
                  ).map((t) => {
                    const label = isEn
                      ? t.id === "el_tezal"
                        ? "El Tezal Flight"
                        : t.id === "la_paz_malecon"
                          ? "La Paz Waterfront"
                          : t.id === "loreto_bahia"
                            ? "Loreto Bay"
                            : t.short_label
                      : t.short_label;
                    return (
                      <button
                        key={t.id}
                        type="button"
                        onClick={() => {
                          setToursMenuOpen(false);
                          onStartTour?.(t.id);
                        }}
                        className="flex w-full items-center gap-2 rounded-xl px-2.5 py-2 text-left text-[11.5px] font-medium text-[var(--hig-ink)] hover:bg-[var(--hig-pill-hover)] cursor-pointer"
                      >
                        <Film className="h-3.5 w-3.5 text-[#BF5AF2] shrink-0" aria-hidden="true" />
                        <span className="truncate">{label}</span>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          </>
        )}

        <span className="hidden lg:inline-block h-3 w-px bg-[var(--hig-divider)] shrink-0" />
        <button
          type="button"
          onClick={() => onOpenExportModal?.()}
          title={
            isEn
              ? "Open CAD (.DXF UTM 12N), .OBJ 3D Mesh & BIM ISO 19650 exporter"
              : "Abrir exportador CAD (.DXF UTM 12N), Malla .OBJ 3D y BIM ISO 19650"
          }
          className="hidden lg:flex items-center gap-1.5 rounded-full bg-[#FF9F0A]/15 px-2 2xl:px-2.5 py-0.5 text-[10.5px] font-semibold text-[var(--hig-amber)] hover:bg-[#FF9F0A]/25 transition-colors cursor-pointer shrink-0"
        >
          <Box className="h-3 w-3" aria-hidden="true" />
          <span>CAD<span className="hidden 2xl:inline"> / BIM</span> / 3D</span>
        </button>
      </div>
    </div>
  );
};
