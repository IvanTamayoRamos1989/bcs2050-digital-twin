import type { AgebMetricKey, ChallengeId, LayerVisibility } from "../types/twin";

export type Stage1Dimension = "PLACE" | "PEOPLE" | "PROSPERITY" | "BALANCE";

export interface Stage1Pillar {
  id: string;
  section: string;
  verbEn: string;
  verbEs: string;
  pillarEn: string;
  pillarEs: string;
  aspirationEn: string;
  aspirationEs: string;
  dimension: Stage1Dimension;
  challengeId: ChallengeId;
  metric: AgebMetricKey;
  layers: Partial<LayerVisibility>;
}

/**
 * Foster + Partners BCS Stage 1 Strategic Framework (3956-FSP-XX-XX-TR-A-000001):
 * 9 Territorial Analysis Pillars (Sec 2.1-2.9) & Target Aspirations (Sec 3.4, p. 247).
 */
export const STAGE1_PILLARS: Stage1Pillar[] = [
  {
    id: "connect",
    section: "2.1",
    verbEn: "CONNECT",
    verbEs: "CONECTAR",
    pillarEn: "Connectivity & Mobility",
    pillarEs: "Conectividad y Movilidad",
    aspirationEn: "A Connected Peninsula — connect without environmental pressure and reduce car dependency.",
    aspirationEs: "Península Conectada — conectar sin presión ambiental y reducir la dependencia del automóvil.",
    dimension: "PLACE",
    challengeId: "mobility_corridors",
    metric: "city15_score",
    layers: { buildings3d: true, transit: true, mobilityArterials: true, airportsPortsMarinas: true, corridorArcs: true },
  },
  {
    id: "decarbonise",
    section: "2.2",
    verbEn: "DECARBONISE",
    verbEs: "DESCARBONIZAR",
    pillarEn: "Energy",
    pillarEs: "Energía",
    aspirationEn: "Carbon Neutral BCS by 2050 — decarbonise the energy system and improve resource efficiency.",
    aspirationEs: "BCS Carbono Neutral 2050 — descarbonizar la matriz energética y elevar la eficiencia.",
    dimension: "BALANCE",
    challengeId: "water_energy_climate",
    metric: "solar_mw",
    layers: { buildings3d: true, powerGrid: true, plannedProjects: true },
  },
  {
    id: "secure",
    section: "2.3",
    verbEn: "SECURE",
    verbEs: "ASEGURAR",
    pillarEn: "Water",
    pillarEs: "Agua",
    aspirationEn: "Water Secure — circular water sustainability, aquifer recovery, and demand management.",
    aspirationEs: "Seguridad Hídrica — sostenibilidad circular, recuperación de acuíferos y gestión de demanda.",
    dimension: "BALANCE",
    challengeId: "water_energy_climate",
    metric: "carrying_resilience_score",
    layers: { buildings3d: true, aquifers: true, waterNetworkLc: true, tandeo: true, plannedProjects: true },
  },
  {
    id: "transform",
    section: "2.4",
    verbEn: "TRANSFORM",
    verbEs: "TRANSFORMAR",
    pillarEn: "Waste",
    pillarEs: "Residuos",
    aspirationEn: "Waste as Resource — transition from landfill dependence to circular recovery.",
    aspirationEs: "Residuo como Recurso — transición de rellenos sanitarios hacia economía circular.",
    dimension: "BALANCE",
    challengeId: "water_energy_climate",
    metric: "carrying_resilience_score",
    layers: { buildings3d: true, wasteManagement: true, hazardAtlas: true },
  },
  {
    id: "diversify",
    section: "2.5",
    verbEn: "DIVERSIFY",
    verbEs: "DIVERSIFICAR",
    pillarEn: "Economy",
    pillarEs: "Economía",
    aspirationEn: "Prosperity Beyond Tourism — broaden the economic base and increase local value creation.",
    aspirationEs: "Prosperidad Más Allá del Turismo — diversificar la economía y el valor local.",
    dimension: "PROSPERITY",
    challengeId: "economy_clusters",
    metric: "landuse_entropy_score",
    layers: { buildings3d: true, corridorArcs: true, airportsPortsMarinas: true, plannedProjects: true },
  },
  {
    id: "strengthen",
    section: "2.6",
    verbEn: "STRENGTHEN",
    verbEs: "FORTALECER",
    pillarEn: "Ecology & Climate",
    pillarEs: "Ecología y Clima",
    aspirationEn: "Nature Positive Development — restore ecosystems, safeguard biodiversity, and reduce climate risk.",
    aspirationEs: "Desarrollo Naturaleza-Positivo — restaurar ecosistemas y reducir riesgo climático.",
    dimension: "PLACE",
    challengeId: "water_energy_climate",
    metric: "surge_exposed_pct",
    layers: { buildings3d: true, anps: true, poer: true, coastalEcosystems: true, arroyosRivers: true, hazardAtlas: true },
  },
  {
    id: "thrive",
    section: "2.7",
    verbEn: "THRIVE",
    verbEs: "PROSPERAR",
    pillarEn: "Communities",
    pillarEs: "Comunidades",
    aspirationEn: "People-First Communities — equitable access to housing, public space, and social infrastructure.",
    aspirationEs: "Comunidades Primero — acceso equitativo a vivienda, espacio público y equipamiento.",
    dimension: "PEOPLE",
    challengeId: "housing_land",
    metric: "irs_score_2025_eic_calibrated",
    layers: { buildings3d: true, services: true, parksPublicSpace: true, culturalHeritage: true, citizenPins: true },
  },
  {
    id: "reshape",
    section: "2.8",
    verbEn: "RESHAPE",
    verbEs: "RECONFIGURAR",
    pillarEn: "Urban Settlements",
    pillarEs: "Asentamientos Urbanos",
    aspirationEn: "Compact & Resilient Settlements — prioritise infill and infrastructure-aligned growth.",
    aspirationEs: "Asentamientos Compactos y Resilientes — priorizar redensificación y evitar expansión dispersa.",
    dimension: "PLACE",
    challengeId: "urban_form_15m",
    metric: "infill_homes_potential",
    layers: { buildings3d: true, zoning: true, h3Grid: true, agebs: true },
  },
  {
    id: "align",
    section: "2.9",
    verbEn: "ALIGN",
    verbEs: "ALINEAR",
    pillarEn: "Governance",
    pillarEs: "Gobernanza",
    aspirationEn: "Strategic Alignment — coordinate plans, carrying capacity, and public-private investments.",
    aspirationEs: "Alineación Estratégica — coordinar planes, capacidad de carga e inversión territorial.",
    dimension: "PROSPERITY",
    challengeId: "economy_clusters",
    metric: "city_science_index",
    layers: { buildings3d: true, poer: true, plannedProjects: true, landTenure: true, citizenPins: true },
  },
];
