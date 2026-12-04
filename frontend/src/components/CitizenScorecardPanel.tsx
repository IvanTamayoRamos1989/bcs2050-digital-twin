import React from "react";
import {
  ChevronRight,
  Droplets,
  Footprints,
  MapPin,
  MessageSquarePlus,
  ShieldCheck,
  Sun,
  ThermometerSun,
} from "lucide-react";
import type {
  InspectResponse,
  LiveTelemetrySummary,
  OverviewResponse,
} from "../types/twin";
import { fmtNumber, formatTandeoSchedule } from "../utils/formatters";

interface Props {
  collapsed: boolean;
  onToggleCollapse: () => void;
  scopeId: string;
  overview: OverviewResponse | null;
  inspection: InspectResponse | null;
  liveTelemetry: LiveTelemetrySummary | null;
  language: "es" | "en";
  onOpenParticipation: () => void;
  onSwitchToTechnical: () => void;
}

export const CitizenScorecardPanel: React.FC<Props> = ({
  collapsed,
  onToggleCollapse,
  scopeId,
  overview,
  inspection,
  liveTelemetry,
  language,
  onOpenParticipation,
  onSwitchToTechnical: _onSwitchToTechnical,
}) => {
  void _onSwitchToTechnical;
  const isEn = language === "en";

  if (collapsed) {
    return null;
  }

  const mun = overview?.municipalities[scopeId];
  const st = overview?.state;
  const inspectedMuni =
    typeof inspection?.ageb?.municipality_name === "string"
      ? inspection.ageb.municipality_name
      : inspection?.h3?.cell_res8?.city_name && inspection.h3.cell_res8.buildings_count > 0
        ? inspection.h3.cell_res8.city_name
        : null;
  const zoneName = inspectedMuni || (mun ? mun.name : st?.name || "Baja California Sur");
  const c15 = Number(
    inspection?.ageb?.city15_score ??
      inspection?.h3?.cell_res8?.city15_score ??
      mun?.city15_score ??
      st?.city15_score ??
      81.0,
  );
  const csi = Number(
    inspection?.ageb?.city_science_index ??
      inspection?.h3?.cell_res8?.city_science_index ??
      mun?.city_science_index ??
      st?.city_science_index ??
      66.6,
  );
  const carrying = Number(
    inspection?.ageb?.carrying_resilience_score ??
      inspection?.h3?.cell_res8?.carrying_resilience_score ??
      mun?.carrying_resilience_score ??
      st?.carrying_resilience_score ??
      71.0,
  );
  const surgePct = Number(
    inspection?.ageb?.surge_exposed_pct ?? inspection?.h3?.cell_res8?.surge_exposed_pct ?? 6.1,
  );

  const weatherKeyMap: Record<string, string> = {
    "03008": "cabo_san_lucas",
    "03009": "loreto",
    "03001": "ciudad_constitucion",
    "03002": "santa_rosalia",
    "03003": "la_paz",
  };
  const weatherKey = weatherKeyMap[scopeId] || "la_paz";
  const tempC = liveTelemetry?.weather?.[weatherKey]?.temp_c ?? liveTelemetry?.weather?.la_paz?.temp_c;
  const tandeoInfo = inspection?.tandeo_lapaz;
  const rawTandeo = tandeoInfo?.dias_tandeo || tandeoInfo?.dias || tandeoInfo?.frecuencia;
  const tandeoSchedule = rawTandeo ? formatTandeoSchedule(rawTandeo, isEn) : null;
  const aquiferDma = typeof inspection?.aquifer?.dma_2023_hm3 === "number" ? inspection.aquifer.dma_2023_hm3 : null;

  const nearestHealth = inspection?.nearest_services?.health?.[0];
  const nearestSchool = inspection?.nearest_services?.education?.[0];
  const nearestTransit = inspection?.nearest_transit?.[0];
  const formatTransitWalk = (meters: number) => {
    if (meters > 5000) return isEn ? "No stop within 5 km" : "Sin parada <5 km";
    if (meters >= 1000) return `${(meters / 1000).toFixed(1)} km`;
    return `${fmtNumber(Math.round(meters), language)} m`;
  };

  const selectedKwp =
    typeof inspection?.building?.solar_kwp === "number" && inspection.building.solar_kwp > 0
      ? inspection.building.solar_kwp
      : null;
  const refKwp = selectedKwp ?? 3.0;
  const typicalHomeSolarKwhYr = Math.round(refKwp * 1720);
  const typicalHomeSavingsPct = selectedKwp ? 72 : 58;

  const waterGrade =
    tandeoSchedule || (aquiferDma != null && aquiferDma < -5)
      ? { labelEs: "Estrés / Tandeo", labelEn: "Deficit · Rationed", cls: "bg-[#FF453A]/15 text-[var(--hig-red)]" }
      : (aquiferDma != null && aquiferDma < 0) || carrying < 75
        ? { labelEs: "Atención Tandeo", labelEn: "Watch · Constrained", cls: "bg-[#FF9F0A]/15 text-[var(--hig-amber)]" }
        : { labelEs: "Equilibrio Municipal (sin red local)", labelEn: "Municipal Balance (no pipe grid)", cls: "bg-[#64D2FF]/15 text-[var(--hig-cyan)]" };

  const riskGrade =
    surgePct >= 20
      ? { labelEs: "Tamizaje DEM Bajo (<6 m)", labelEn: "Low DEM Screening (<6 m)", cls: "bg-[#FF9F0A]/15 text-[var(--hig-amber)]" }
      : { labelEs: "Tamizaje DEM >6 m (estático)", labelEn: "Static DEM >6 m screening", cls: "bg-[#30D158]/15 text-[var(--hig-green)]" };

  return (
    <aside
      aria-label={isEn ? "Citizen neighborhood scorecard" : "Tarjeta ciudadana de tu colonia"}
      className="hig-glass-sidebar pointer-events-auto absolute z-30 sm:z-20 flex flex-col overflow-hidden max-sm:inset-x-0 max-sm:bottom-0 max-sm:top-auto max-sm:w-full max-sm:max-h-[76vh] max-sm:rounded-b-none max-sm:rounded-t-[28px] sm:right-4 sm:top-[72px] sm:w-[388px] sm:max-h-[calc(100%-176px)] sm:rounded-[24px]"
    >
      {/* Mobile iOS Sheet Grabber */}
      <div
        aria-hidden="true"
        className="sm:hidden mx-auto mt-2.5 mb-1 h-1 w-9 shrink-0 rounded-full bg-[var(--hig-ink-3)]"
      />

      {/* Header */}
      <div className="flex items-center justify-between border-b border-[var(--hig-divider)] px-4 py-3">
        <div className="min-w-0">
          <p className="text-[10.5px] font-medium tracking-wide text-[var(--hig-green)]">
            {isEn ? "Citizen Mode · Plain Language" : "Modo Ciudadano · Lenguaje Claro"}
          </p>
          <h2 className="truncate text-[16px] font-semibold tracking-tight text-[var(--hig-ink)]">
            {inspection
              ? `${isEn ? "Selected Neighborhood" : "Zona Seleccionada"} · ${zoneName}`
              : zoneName}
          </h2>
        </div>
        <button
          type="button"
          onClick={onToggleCollapse}
          aria-label={isEn ? "Collapse neighborhood card" : "Colapsar tarjeta ciudadana"}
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

      <div className="twin-scroll overflow-y-auto p-3.5 space-y-3 text-xs">
        {/* Summary Hero Card */}
        <div className="hig-content-group rounded-2xl p-3.5 space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[12px] font-semibold text-[var(--hig-ink)]">
              {isEn ? "Neighborhood Quality Score" : "Bienestar Urbano de tu Zona"}
            </span>
            <span className="font-mono-num rounded-full bg-[#30D158]/20 px-2.5 py-0.5 text-[12px] font-semibold text-[var(--hig-green)]">
              {Math.round(csi)} / 100 · {isEn ? "MODELED" : "MODELADO"}
            </span>
          </div>
          <p className="text-[11px] leading-relaxed text-[var(--hig-ink-2)]">
            {inspection
              ? isEn
                ? `Showing local neighborhood diagnostics around the point you clicked (${zoneName}).`
                : `Mostrando indicadores locales de la zona seleccionada en el mapa 3D (${zoneName}).`
              : isEn
                ? `Municipal summary active (${zoneName}). Select any neighborhood or building on the map to replace municipal averages with local AGEB diagnostics.`
                : `Vista agregada municipal (${zoneName}). Selecciona una colonia o predio en el mapa para reemplazar el promedio con datos locales de AGEB.`}
          </p>
        </div>

        {/* 1. Water Reliability */}
        <section
          aria-label={isEn ? "Water reliability" : "Agua en tu colonia"}
          className="hig-content-group rounded-2xl p-3.5 space-y-2"
        >
          <div className="flex items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-[12.5px] font-semibold text-[var(--hig-ink)]">
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#64D2FF]/15 text-[var(--hig-cyan)]">
                <Droplets className="h-3.5 w-3.5" />
              </span>
              <span>{isEn ? "1. Water Reliability" : "1. Agua en tu Colonia"}</span>
            </h3>
            <span className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${waterGrade.cls}`}>
              {isEn ? waterGrade.labelEn : waterGrade.labelEs} · {isEn ? "OFFICIAL" : "OFICIAL"}
            </span>
          </div>
          <p className="text-[11px] leading-snug text-[var(--hig-ink-2)]">
            {tandeoSchedule
              ? isEn
                ? `OOMSAPAS rationing schedule in sector: ${tandeoSchedule} [OFFICIAL].`
                : `Sector con calendario OOMSAPAS registrado: ${tandeoSchedule} [OFICIAL].`
              : aquiferDma !== null
                ? isEn
                  ? `Official CONAGUA 2023 aquifer DMA balance: ${aquiferDma >= 0 ? "+" : ""}${aquiferDma.toFixed(2)} hm³/yr [OFFICIAL].`
                  : `Balance oficial CONAGUA 2023 del acuífero (DMA): ${aquiferDma >= 0 ? "+" : ""}${aquiferDma.toFixed(2)} hm³/año [OFICIAL].`
                : isEn
                  ? "21 of 40 aquifers in BCS are in overdraft [OFFICIAL]; purple-line reuse protects supply."
                  : "21 de 40 acuíferos en BCS están en déficit [OFICIAL]; la línea morada protege el suministro."}
          </p>
          {mun && (
            <p className="text-[10px] text-[var(--hig-ink-3)]">
              {isEn ? "Mapped CONABIO Mangrove Buffer:" : "Manglar mapeado (CONABIO):"}{" "}
              <span className="font-mono-num font-semibold text-[var(--hig-ink-2)]">
                {mun.mangrove_buffer_ha != null && mun.mangrove_buffer_ha > 0
                  ? `${mun.mangrove_buffer_ha.toLocaleString()} ha (${isEn ? "OFFICIAL" : "OFICIAL"})`
                  : isEn
                    ? "No data (no mangrove polygon in layer)"
                    : "Sin dato (sin polígono en capa cargada)"}
              </span>
            </p>
          )}
        </section>

        {/* 2. Heat & Flood Safety */}
        <section
          aria-label={isEn ? "Heat and flood safety" : "Calor y riesgo de lluvia"}
          className="hig-content-group rounded-2xl p-3.5 space-y-2"
        >
          <div className="flex items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-[12.5px] font-semibold text-[var(--hig-ink)]">
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#FF9F0A]/15 text-[var(--hig-amber)]">
                <ThermometerSun className="h-3.5 w-3.5" />
              </span>
              <span>{isEn ? "2. Heat & Flood Safety" : "2. Calor y Lluvias"}</span>
            </h3>
            <span className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${riskGrade.cls}`}>
              {isEn ? riskGrade.labelEn : riskGrade.labelEs}
            </span>
          </div>
          <p className="text-[11px] leading-snug text-[var(--hig-ink-2)]">
            {tempC != null
              ? isEn
                ? `Live temperature: ${Math.round(tempC)}°C. Around ${surgePct.toFixed(1)}% of structures sit below +6 m surge level.`
                : `Temperatura actual: ${Math.round(tempC)}°C. Alrededor de ${surgePct.toFixed(1)}% de edificaciones están bajo cota +6 m costera o de arroyo.`
              : isEn
                ? `Around ${surgePct.toFixed(1)}% of structures sit below DEM +6 m screening elevation (static check; verify local arroyo study).`
                : `Aproximadamente ${surgePct.toFixed(1)}% de edificaciones están bajo cota +6 m en tamizaje DEM estático; verificar atlas local de arroyos y drenaje pluvial.`}
          </p>
        </section>

        {/* 3. 15-Min Walkable Services */}
        <section
          aria-label={isEn ? "15-minute walkable services" : "Servicios a 15 minutos caminando"}
          className="hig-content-group rounded-2xl p-3.5 space-y-2"
        >
          <div className="flex items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-[12.5px] font-semibold text-[var(--hig-ink)]">
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#30D158]/15 text-[var(--hig-green)]">
                <Footprints className="h-3.5 w-3.5" />
              </span>
              <span>{isEn ? "3. 15-Min Walkable Services" : "3. Servicios a 15 Min"}</span>
            </h3>
            <span className="font-mono-num rounded-full bg-[#30D158]/15 px-2.5 py-0.5 text-[10.5px] font-semibold text-[var(--hig-green)]">
              {Math.round(c15)} / 100
            </span>
          </div>
          <p className="text-[11px] leading-snug text-[var(--hig-ink-2)]">
            {nearestHealth || nearestSchool || nearestTransit
              ? isEn
                ? `Nearest school: ${nearestSchool ? `${nearestSchool.walk_min} min (${nearestSchool.name})` : "N/A"} · Health: ${nearestHealth ? `${nearestHealth.walk_min} min` : "N/A"} · Transit: ${nearestTransit ? formatTransitWalk(nearestTransit.walk_m) : "N/A"}.`
                : `Escuela cercana: ${nearestSchool ? `${nearestSchool.walk_min} min (${nearestSchool.name})` : "N/D"} · Clínica: ${nearestHealth ? `${nearestHealth.walk_min} min` : "N/D"} · Transporte: ${nearestTransit ? formatTransitWalk(nearestTransit.walk_m) : "N/D"}.`
              : isEn
                ? "Measures how easily families can reach schools, clinics, parks, and bus stops on foot."
                : "Mide qué tan fácil es llegar caminando a escuelas, clínicas, parques y paradas de camión."}
          </p>
        </section>

        {/* 4. Rooftop Solar Savings */}
        <section
          aria-label={isEn ? "Estimated rooftop solar savings" : "Ahorro solar en tu techo"}
          className="hig-content-group rounded-2xl p-3.5 space-y-2"
        >
          <div className="flex items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-[12.5px] font-semibold text-[var(--hig-ink)]">
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#FF9F0A]/15 text-[var(--hig-amber)]">
                <Sun className="h-3.5 w-3.5" />
              </span>
              <span>{isEn ? "4. Home Rooftop Solar" : "4. Solar en Techos"}</span>
            </h3>
            <span className="font-mono-num rounded-full bg-[#FF9F0A]/15 px-2.5 py-0.5 text-[10.5px] font-semibold text-[var(--hig-amber)]">
              ~{typicalHomeSavingsPct}% {isEn ? "bill cut*" : "ahorro*"}
            </span>
          </div>
          <p className="text-[11px] leading-snug text-[var(--hig-ink-2)]">
            {selectedKwp
              ? isEn
                ? `Selected roof array (${selectedKwp} kWp) yields ~${fmtNumber(typicalHomeSolarKwhYr, language)} kWh/yr at 2,150 kWh/m² irradiance.`
                : `Cubierta seleccionada (${selectedKwp} kWp) genera ~${fmtNumber(typicalHomeSolarKwhYr, language)} kWh/año.`
              : isEn
                ? `With BCS high solar irradiance (2,150 kWh/m²/yr), a 3 kWp home array produces ~${fmtNumber(typicalHomeSolarKwhYr, language)} kWh/yr (*illustrative).`
                : `Con la alta radiación de BCS (2,150 kWh/m²/año), un sistema de 3 kWp genera ~${fmtNumber(typicalHomeSolarKwhYr, language)} kWh/año (*referencial).`}
          </p>
          <p className="text-[9.5px] text-[var(--hig-ink-3)]">
            {isEn
              ? "Assumes unobstructed horizontal roof irradiance without micro-shading or CFE interconnection review."
              : "Supone área útil de techo libre de sombras locales; no sustituye factibilidad ni dictamen CFE."}
          </p>
        </section>

        {/* Civic Participation CTA */}
        <div className="hig-content-group rounded-2xl p-3.5 space-y-2.5 ring-1 ring-[var(--hig-accent)]/25">
          <p className="text-[11.5px] font-semibold text-[var(--hig-ink)]">
            {isEn ? "Have a proposal for your street or PMDU?" : "¿Tienes una propuesta para el PMDU de tu colonia?"}
          </p>
          <button
            type="button"
            onClick={onOpenParticipation}
            className="hig-lift flex w-full min-h-[44px] items-center justify-center gap-1.5 rounded-full bg-[var(--hig-accent)] hover:bg-[var(--hig-accent-hover)] px-3.5 py-2 text-[11.5px] font-semibold text-white transition-colors cursor-pointer"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" />
            <span>{isEn ? "Pin Proposal on Map" : "Dejar Pin en PMDU"}</span>
          </button>
        </div>

        {/* Privacy Disclosure */}
        <div className="flex items-start gap-2 rounded-2xl bg-[var(--hig-pill-bg)] p-3 text-[10.5px] text-[var(--hig-ink-2)] leading-snug">
          <ShieldCheck className="h-4 w-4 text-[var(--hig-green)] shrink-0 mt-0.5" />
          <p>
            {isEn ? (
              <>
                <strong className="text-[var(--hig-ink)]">Privacy (LGPDPPSO):</strong> All public indicators are aggregated to neighborhood/AGEB level. Zero personal data is published.
              </>
            ) : (
              <>
                <strong className="text-[var(--hig-ink)]">Privacidad (LGPDPPSO):</strong> Todos los datos públicos se agrupan por colonia/AGEB. Sin nombres de propietarios ni domicilios.
              </>
            )}
          </p>
        </div>

        {inspection?.coordinates && (
          <div className="flex items-center justify-between gap-2 font-mono-num text-[10.5px] text-[var(--hig-ink-3)] px-1">
            <span className="flex items-center gap-1">
              <MapPin className="h-3 w-3 text-[var(--hig-accent)]" />
              <span>
                {inspection.coordinates.lat.toFixed(4)}, {inspection.coordinates.lon.toFixed(4)}
              </span>
            </span>
            {(inspection.terrain_elevation_m != null || inspection.building?.ground_elev_m != null) && (
              <span className="rounded-full bg-[#30D158]/15 px-2 py-0.5 text-[10px] font-semibold text-[var(--hig-green)]">
                {fmtNumber(
                  Math.round(
                    Number(inspection.terrain_elevation_m ?? inspection.building?.ground_elev_m),
                  ),
                  language,
                )}{" "}
                {isEn ? "m ASL" : "msnm"}
              </span>
            )}
          </div>
        )}
      </div>
    </aside>
  );
};
