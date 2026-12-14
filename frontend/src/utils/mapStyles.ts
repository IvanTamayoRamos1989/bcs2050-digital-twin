import type maplibregl from "maplibre-gl";
import type { BasemapMode } from "../types/twin";

export function buildDemSourceSpec(maptilerKey: string): maplibregl.SourceSpecification {
  return maptilerKey
    ? {
        type: "raster-dem",
        tiles: [`https://api.maptiler.com/tiles/terrain-rgb-v2/{z}/{x}/{y}.webp?key=${maptilerKey}`],
        tileSize: 256,
        encoding: "mapbox",
        maxzoom: 14,
      }
    : {
        type: "raster-dem",
        tiles: ["https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"],
        tileSize: 256,
        encoding: "terrarium",
        maxzoom: 15,
      };
}

export function getHillshadePaint(
  mode: BasemapMode,
  theme: "dark" | "light",
): maplibregl.HillshadeLayerSpecification["paint"] {
  if (mode === "obsidian" && theme === "light") {
    return {
      "hillshade-exaggeration": 0.34,
      "hillshade-illumination-direction": 315,
      "hillshade-shadow-color": "#64748B",
      "hillshade-highlight-color": "#F8FAFC",
      "hillshade-accent-color": "#94A3B8",
    };
  }
  if (mode === "obsidian") {
    return {
      "hillshade-exaggeration": 0.55,
      "hillshade-illumination-direction": 315,
      "hillshade-shadow-color": "#020617",
      "hillshade-highlight-color": "#64748B",
      "hillshade-accent-color": "#1E293B",
    };
  }
  if (mode === "terrain") {
    return {
      "hillshade-exaggeration": 0.42,
      "hillshade-illumination-direction": 315,
      "hillshade-shadow-color": "#64748B",
      "hillshade-highlight-color": "#FFFFFF",
      "hillshade-accent-color": "#94A3B8",
    };
  }
  return {
    "hillshade-exaggeration": 0.24,
    "hillshade-illumination-direction": 315,
    "hillshade-shadow-color": "#0F172A",
    "hillshade-highlight-color": "#F8FAFC",
    "hillshade-accent-color": "#334155",
  };
}

export function getSkySpec(theme: "dark" | "light"): maplibregl.SkySpecification {
  return theme === "light"
    ? {
        "sky-color": "#DCE8F5",
        "sky-horizon-blend": 0.45,
        "horizon-color": "#F5F7FA",
        "horizon-fog-blend": 0.5,
        "fog-color": "#F5F7FA",
        "fog-ground-blend": 0.45,
      }
    : {
        "sky-color": "#0B1220",
        "sky-horizon-blend": 0.4,
        "horizon-color": "#1E293B",
        "horizon-fog-blend": 0.5,
        "fog-color": "#0F172A",
        "fog-ground-blend": 0.45,
      };
}

export function buildMapStyle(
  mode: BasemapMode,
  maptilerKeyOverride?: string,
  theme: "dark" | "light" = "light",
  terrain3dEnabled = true,
  terrainExaggeration = 1.5,
): maplibregl.StyleSpecification {
  const maptilerKey = (maptilerKeyOverride ?? import.meta.env.VITE_MAPTILER_KEY ?? "").trim();
  const sources: Record<string, maplibregl.SourceSpecification> = {};
  const layers: maplibregl.LayerSpecification[] = [];

  // 1. Light & Dark Basemaps (use streets-v2-light for crisp ocean/coastline contrast vs blank white dataviz-light)
  if (maptilerKey) {
    sources.lightBase = {
      type: "raster",
      tiles: [`https://api.maptiler.com/maps/streets-v2-light/256/{z}/{x}/{y}@2x.png?key=${maptilerKey}`],
      tileSize: 256,
      maxzoom: 19,
      attribution: "© MapTiler © OpenStreetMap contributors",
    };
    sources.darkBase = {
      type: "raster",
      tiles: [`https://api.maptiler.com/maps/dataviz-dark/256/{z}/{x}/{y}@2x.png?key=${maptilerKey}`],
      tileSize: 256,
      maxzoom: 19,
      attribution: "© MapTiler © OpenStreetMap contributors",
    };
  } else {
    sources.lightBase = {
      type: "raster",
      tiles: ["https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"],
      tileSize: 256,
      maxzoom: 16,
      attribution: "© Esri, HERE, Garmin",
    };
    sources.lightRef = {
      type: "raster",
      tiles: ["https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}"],
      tileSize: 256,
      maxzoom: 16,
    };
    sources.darkBase = {
      type: "raster",
      tiles: ["https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}"],
      tileSize: 256,
      maxzoom: 16,
      attribution: "© Esri, HERE, Garmin",
    };
    sources.darkRef = {
      type: "raster",
      tiles: ["https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}"],
      tileSize: 256,
      maxzoom: 16,
    };
  }

  // 2. Always-available HD Satellite & Shaded Topographic
  sources.satImagery = {
    type: "raster",
    tiles: ["https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
    tileSize: 256,
    maxzoom: 19,
    attribution: "© Esri, Maxar, Earthstar Geographics",
  };
  sources.satLabels = {
    type: "raster",
    tiles: ["https://services.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}"],
    tileSize: 256,
    maxzoom: 19,
  };
  sources.topoBase = {
    type: "raster",
    tiles: ["https://services.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}"],
    tileSize: 256,
    maxzoom: 19,
    attribution: "© Esri, USGS, NOAA",
  };

  const showLight = mode === "obsidian" && theme === "light";
  const showDark = mode === "obsidian" && theme === "dark";
  const showSat = mode === "satellite";
  const showTopo = mode === "terrain";

  layers.push({
    id: "base-light-layer",
    type: "raster",
    source: "lightBase",
    layout: { visibility: showLight ? "visible" : "none" },
  });
  if (sources.lightRef) {
    layers.push({
      id: "base-light-ref-layer",
      type: "raster",
      source: "lightRef",
      layout: { visibility: showLight ? "visible" : "none" },
      paint: { "raster-opacity": 0.78 },
    });
  }

  layers.push({
    id: "base-dark-layer",
    type: "raster",
    source: "darkBase",
    layout: { visibility: showDark ? "visible" : "none" },
    paint: maptilerKey ? {} : { "raster-brightness-max": 0.45, "raster-contrast": 0.25 },
  });
  if (sources.darkRef) {
    layers.push({
      id: "base-dark-ref-layer",
      type: "raster",
      source: "darkRef",
      layout: { visibility: showDark ? "visible" : "none" },
      paint: { "raster-opacity": 0.72 },
    });
  }

  layers.push({
    id: "base-sat-layer",
    type: "raster",
    source: "satImagery",
    layout: { visibility: showSat ? "visible" : "none" },
  });
  layers.push({
    id: "base-sat-labels-layer",
    type: "raster",
    source: "satLabels",
    layout: { visibility: showSat ? "visible" : "none" },
    paint: { "raster-opacity": 0.9 },
  });
  layers.push({
    id: "base-topo-layer",
    type: "raster",
    source: "topoBase",
    layout: { visibility: showTopo ? "visible" : "none" },
  });

  sources.terrainDem = buildDemSourceSpec(maptilerKey);
  sources.hillshadeDem = buildDemSourceSpec(maptilerKey);

  layers.push({
    id: "terrain-hillshade",
    type: "hillshade",
    source: "hillshadeDem",
    layout: {
      visibility: terrain3dEnabled && terrainExaggeration > 0 ? "visible" : "none",
    },
    paint: getHillshadePaint(mode, theme),
  });

  return {
    version: 8,
    sources,
    layers,
    sky: getSkySpec(theme),
    ...(terrain3dEnabled && terrainExaggeration > 0
      ? { terrain: { source: "terrainDem", exaggeration: terrainExaggeration } }
      : {}),
  };
}
