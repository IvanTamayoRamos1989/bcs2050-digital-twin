import React, { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Building2, Compass, Film, MapPin, Search, X } from "lucide-react";
import type { AerialTour, CameraPreset, OverviewResponse } from "../types/twin";
import { fmtNumber, humanizeCityName } from "../utils/formatters";

interface SearchEntry {
  id: string;
  group: "city" | "scope" | "tour" | "plan";
  title: string;
  subtitle: string;
  run: () => void;
}

interface Props {
  overview: OverviewResponse | null;
  tours: AerialTour[];
  scopeId: string;
  activeCitySlug: string;
  language: "es" | "en";
  onScopeChange: (scopeId: string, cam?: CameraPreset) => void;
  onCityJump: (citySlug: string) => void;
  onStartTour: (tourId: string) => void;
  onOpenChange?: (open: boolean) => void;
  onSubmitSearchQuery?: (query: string) => void;
}

const SCOPE_LABELS: Record<string, { titleEs: string; titleEn: string; subtitleEs: string; subtitleEn: string }> = {
  "03": { titleEs: "Estado BCS (03)", titleEn: "BCS State (03)", subtitleEs: "Ámbito estatal · 5 municipios", subtitleEn: "Statewide scope · 5 municipalities" },
  "03003": { titleEs: "La Paz (03003)", titleEn: "La Paz (03003)", subtitleEs: "Municipio · Corredor Centro", subtitleEn: "Municipality · Central Corridor" },
  "03008": { titleEs: "Los Cabos (03008)", titleEn: "Los Cabos (03008)", subtitleEs: "Municipio · Corredor Sur", subtitleEn: "Municipality · South Corridor" },
  "03009": { titleEs: "Loreto (03009)", titleEn: "Loreto (03009)", subtitleEs: "Municipio · Corredor Norte", subtitleEn: "Municipality · North Corridor" },
  "03001": { titleEs: "Comondú (03001)", titleEn: "Comondú (03001)", subtitleEs: "Municipio · Corredor Valle", subtitleEn: "Municipality · Valley Corridor" },
  "03002": { titleEs: "Mulegé (03002)", titleEn: "Mulegé (03002)", subtitleEs: "Municipio · Corredor Norte", subtitleEn: "Municipality · North Corridor" },
  "CORR-SUR-CABOS": { titleEs: "Corredor Sur · Los Cabos", titleEn: "South Corridor · Los Cabos", subtitleEs: "Corredor estratégico", subtitleEn: "Strategic corridor" },
  "CORR-CENTRO-LA-PAZ": { titleEs: "Corredor Centro · La Paz", titleEn: "Central Corridor · La Paz", subtitleEs: "Corredor estratégico", subtitleEn: "Strategic corridor" },
  "CORR-VALLE-COMONDU": { titleEs: "Corredor Valle · Comondú", titleEn: "Valley Corridor · Comondú", subtitleEs: "Corredor estratégico", subtitleEn: "Strategic corridor" },
  "CORR-NORTE-LORETO-MULEGE": { titleEs: "Corredor Norte · Loreto–Mulegé", titleEn: "North Corridor · Loreto–Mulegé", subtitleEs: "Corredor estratégico", subtitleEn: "Strategic corridor" },
};

export const SpatialSearchField: React.FC<Props> = ({
  overview,
  tours,
  scopeId,
  activeCitySlug,
  language,
  onScopeChange,
  onCityJump,
  onStartTour,
  onOpenChange,
  onSubmitSearchQuery,
}) => {
  const isEn = language === "en";
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const [hasKeyboardNav, setHasKeyboardNav] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const setOpenSync = (next: boolean) => {
    setOpen(next);
    onOpenChange?.(next);
    if (next) {
      setActiveIndex(0);
      window.setTimeout(() => inputRef.current?.focus(), 20);
    }
  };

  // Global ⌘K / Ctrl+K Spotlight shortcut & Escape dismissal
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpenSync(!open);
        return;
      }
      if (e.key === "Escape" && open) {
        setOpenSync(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  // Dismiss on outside click
  useEffect(() => {
    if (!open) return;
    const onPointerDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (
        containerRef.current &&
        !containerRef.current.contains(target) &&
        (!dialogRef.current || !dialogRef.current.contains(target))
      ) {
        setOpenSync(false);
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    return () => document.removeEventListener("mousedown", onPointerDown);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const activeCity = activeCitySlug && overview?.cities?.[activeCitySlug];
  const scopeMeta = SCOPE_LABELS[scopeId];
  const triggerLabel = activeCity
    ? activeCity.name
    : scopeMeta
      ? (isEn ? scopeMeta.titleEn : scopeMeta.titleEs)
      : (isEn ? "BCS State (03)" : "Estado BCS (03)");

  const entries = useMemo<SearchEntry[]>(() => {
    const q = query.trim().toLowerCase();
    const list: SearchEntry[] = [];

    const cities = overview ? Object.values(overview.cities) : [];
    for (const c of cities) {
      list.push({
        id: `city:${c.slug}`,
        group: "city",
        title: humanizeCityName(c.name),
        subtitle: `${fmtNumber(c.buildings_count, language)} ${isEn ? "3D buildings" : "edificios 3D"}`,
        run: () => onCityJump(c.slug),
      });
    }

    for (const [id, meta] of Object.entries(SCOPE_LABELS)) {
      const cam =
        id === "03"
          ? overview?.state.camera
          : overview?.municipalities?.[id]?.camera;
      list.push({
        id: `scope:${id}`,
        group: "scope",
        title: isEn ? meta.titleEn : meta.titleEs,
        subtitle: isEn ? meta.subtitleEn : meta.subtitleEs,
        run: () => onScopeChange(id, cam),
      });
    }

    // UX13/UX14: Indexed sub-localities & planning instruments
    const extraLocalities: { id: string; title: string; subtitle: string; scopeId: string; cam: CameraPreset }[] = [
      {
        id: "loc:la_ribera",
        title: "La Ribera",
        subtitle: isEn ? "Los Cabos East Cape locality (03008)" : "Delegación Cabo del Este · Los Cabos (03008)",
        scopeId: "03008",
        cam: { lon: -109.546, lat: 23.599, zoom: 13.4, pitch: 48, bearing: 10 },
      },
      {
        id: "loc:el_sargento",
        title: "El Sargento / La Ventana",
        subtitle: isEn ? "La Paz East Coast corridor (03003)" : "Corredor costero este · La Paz (03003)",
        scopeId: "03003",
        cam: { lon: -109.994, lat: 24.075, zoom: 12.8, pitch: 45, bearing: 0 },
      },
      {
        id: "loc:puerto_san_carlos",
        title: "Puerto San Carlos",
        subtitle: isEn ? "Bahía Magdalena · Comondú (03001)" : "Bahía Magdalena · Comondú (03001)",
        scopeId: "03001",
        cam: { lon: -112.104, lat: 24.789, zoom: 13.0, pitch: 45, bearing: 0 },
      },
    ];
    for (const loc of extraLocalities) {
      list.push({
        id: loc.id,
        group: "scope",
        title: loc.title,
        subtitle: loc.subtitle,
        run: () => onScopeChange(loc.scopeId, loc.cam),
      });
    }

    const planEntries: { id: string; title: string; subtitle: string; scopeId: string }[] = [
      {
        id: "plan:poerbcs2026",
        title: "POERBCS 2026 (Programa de Ordenamiento Ecológico Regional)",
        subtitle: "BOGE 21-ene-2026 · Vigente Estatal",
        scopeId: "03",
      },
      {
        id: "plan:pmdu_lapaz",
        title: "PMDU La Paz (2025) · Centro de Población",
        subtitle: "Municipio La Paz (03003)",
        scopeId: "03003",
      },
      {
        id: "plan:pdu_loscabos",
        title: "PDU Los Cabos 2ª Act. 2013 (Vigente; 3ª Act. 2025 rechazada)",
        subtitle: "Municipio Los Cabos (03008)",
        scopeId: "03008",
      },
      {
        id: "plan:pmdu_comondu",
        title: "PMDU Comondú Julio 2025 (SEDATU)",
        subtitle: "Municipio Comondú (03001)",
        scopeId: "03001",
      },
    ];
    for (const pl of planEntries) {
      list.push({
        id: pl.id,
        group: "plan",
        title: pl.title,
        subtitle: pl.subtitle,
        run: () => onScopeChange(pl.scopeId, overview?.municipalities?.[pl.scopeId]?.camera || overview?.state.camera),
      });
    }

    const tourList =
      tours && tours.length > 0
        ? tours
        : [
            { id: "el_tezal", short_label: isEn ? "El Tezal Flight" : "Vuelo El Tezal" },
            { id: "la_paz_malecon", short_label: isEn ? "La Paz Waterfront Tour" : "Vuelo Malecón LPZ" },
            { id: "loreto_bahia", short_label: isEn ? "Loreto Bay Tour" : "Vuelo Loreto" },
          ];
    for (const t of tourList) {
      const tourTitle = isEn
        ? t.id === "el_tezal"
          ? "El Tezal Flight"
          : t.id === "la_paz_malecon"
            ? "La Paz Waterfront Tour"
            : t.id === "loreto_bahia"
              ? "Loreto Bay Tour"
              : t.short_label || t.id
        : t.short_label || t.id;
      list.push({
        id: `tour:${t.id}`,
        group: "tour",
        title: tourTitle,
        subtitle: isEn ? "3D Aerial Fly-through" : "Recorrido Aéreo 3D",
        run: () => onStartTour(t.id),
      });
    }

    if (!q) return list;
    return list.filter(
      (item) =>
        item.title.toLowerCase().includes(q) ||
        item.subtitle.toLowerCase().includes(q),
    );
  }, [isEn, onCityJump, onScopeChange, onStartTour, overview, query, tours]);

  useEffect(() => {
    setActiveIndex(0);
    setHasKeyboardNav(false);
  }, [query]);

  const handleSelect = (entry: SearchEntry) => {
    entry.run();
    setQuery("");
    setOpenSync(false);
  };

  const cityResults = entries.filter((e) => e.group === "city");
  const scopeResults = entries.filter((e) => e.group === "scope");
  const planResults = entries.filter((e) => e.group === "plan");
  const tourResults = entries.filter((e) => e.group === "tour");
  const ordered = [...cityResults, ...scopeResults, ...planResults, ...tourResults];

  return (
    <div ref={containerRef} className="relative min-w-0">
      <button
        type="button"
        onClick={() => setOpenSync(!open)}
        aria-expanded={open}
        aria-label={
          isEn
            ? `Search city, municipality or corridor (${triggerLabel})`
            : `Buscar ciudad, municipio o corredor (${triggerLabel})`
        }
        className="ios-pill hig-lift flex items-center gap-1.5 max-sm:h-11 max-sm:w-11 max-sm:justify-center max-sm:p-0 sm:px-2.5 sm:py-1.5 text-[11.5px] font-medium text-[var(--hig-ink)] sm:max-w-[140px] xl:max-w-[172px] 2xl:max-w-[210px] overflow-hidden cursor-pointer"
      >
        <Search className="h-3.5 w-3.5 text-[var(--hig-accent)] shrink-0" aria-hidden="true" />
        <span className="hidden sm:inline min-w-0 truncate">{triggerLabel}</span>
        <kbd className="hidden lg:inline-flex items-center rounded bg-[var(--hig-pill-bg)] px-1.5 py-0.2 font-mono-num text-[9.5px] font-semibold text-[var(--hig-ink-3)] shrink-0">
          ⌘K
        </kbd>
      </button>

      {open &&
        createPortal(
          <div
            ref={dialogRef}
            role="dialog"
            aria-label={isEn ? "Spotlight territorial search" : "Búsqueda territorial Spotlight"}
            className="hig-glass-popover fixed z-50 max-sm:left-2.5 max-sm:right-2.5 max-sm:top-[76px] max-sm:w-auto sm:left-4 sm:top-[70px] sm:w-[340px] rounded-[22px] p-3 text-left whitespace-normal space-y-2.5"
          >
          {/* Search Input Bar */}
          <div className="ios-input flex items-center gap-2 rounded-full px-3 py-2">
            <Search className="h-3.5 w-3.5 text-[var(--hig-accent)] shrink-0" aria-hidden="true" />
            <input
              ref={inputRef}
              type="text"
              role="combobox"
              aria-expanded={open}
              aria-controls="bcs-spotlight-listbox"
              aria-activedescendant={ordered[activeIndex] ? `search-opt-${ordered[activeIndex].id}` : undefined}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "ArrowDown" && ordered.length > 0) {
                  e.preventDefault();
                  setHasKeyboardNav(true);
                  setActiveIndex((i) => (i + 1) % ordered.length);
                } else if (e.key === "ArrowUp" && ordered.length > 0) {
                  e.preventDefault();
                  setHasKeyboardNav(true);
                  setActiveIndex((i) => (i - 1 + ordered.length) % ordered.length);
                } else if (e.key === "Enter") {
                  e.preventDefault();
                  const trimmed = query.trim();
                  if ((hasKeyboardNav || ordered.length === 1) && ordered[activeIndex]) {
                    handleSelect(ordered[activeIndex]);
                  } else if (trimmed && onSubmitSearchQuery) {
                    onSubmitSearchQuery(trimmed);
                    setQuery("");
                    setOpenSync(false);
                  } else if (ordered[activeIndex]) {
                    handleSelect(ordered[activeIndex]);
                  }
                }
              }}
              aria-label={isEn ? "Search city, municipality or plan" : "Buscar ciudad, municipio o instrumento"}
              placeholder={isEn ? "Search La Ribera, La Paz, POERBCS..." : "Buscar La Ribera, La Paz, POERBCS..."}
              className="w-full bg-transparent text-[12px] text-[var(--hig-ink)] placeholder:text-[var(--hig-ink-3)] focus:outline-none"
            />
            {query && (
              <button
                type="button"
                onClick={() => setQuery("")}
                aria-label={isEn ? "Clear search" : "Limpiar búsqueda"}
                className="flex h-5 w-5 items-center justify-center rounded-full bg-[var(--hig-pill-bg)] text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)] cursor-pointer shrink-0"
              >
                <X className="h-3 w-3" />
              </button>
            )}
          </div>

          {/* Grouped Results */}
          <div id="bcs-spotlight-listbox" role="listbox" className="twin-scroll max-h-[340px] overflow-y-auto space-y-2.5 pr-0.5">
            {ordered.length === 0 ? (
              <p className="py-6 text-center text-[11.5px] text-[var(--hig-ink-3)]">
                {isEn ? "No matching places or corridors." : "Sin resultados territoriales."}
              </p>
            ) : (
              <>
                {[
                  { key: "city", label: isEn ? "3D Cities (9)" : "Ciudades 3D (9)", items: cityResults, icon: <Building2 className="h-3.5 w-3.5 text-[var(--hig-green)]" /> },
                  { key: "scope", label: isEn ? "Municipalities & Localities" : "Municipios, Localidades y Corredores", items: scopeResults, icon: <Compass className="h-3.5 w-3.5 text-[var(--hig-accent)]" /> },
                  { key: "plan", label: isEn ? "Planning Instruments" : "Instrumentos de Planeación", items: planResults, icon: <MapPin className="h-3.5 w-3.5 text-[var(--hig-cyan)]" /> },
                  { key: "tour", label: isEn ? "3D Aerial Tours" : "Recorridos Aéreos 3D", items: tourResults, icon: <Film className="h-3.5 w-3.5 text-[#BF5AF2]" /> },
                ].map(
                  (section) =>
                    section.items.length > 0 && (
                      <div key={section.key} className="space-y-1">
                        <p className="px-1.5 text-[10.5px] font-semibold tracking-wide text-[var(--hig-ink-3)]">
                          {section.label}
                        </p>
                        <div className="hig-content-group rounded-2xl divide-y divide-[var(--hig-divider)] overflow-hidden">
                          {section.items.map((item) => {
                            const idx = ordered.findIndex((o) => o.id === item.id);
                            const isActive = idx === activeIndex;
                            return (
                              <button
                                key={item.id}
                                id={`search-opt-${item.id}`}
                                role="option"
                                aria-selected={isActive}
                                type="button"
                                onClick={() => handleSelect(item)}
                                className={`flex w-full items-center justify-between gap-2 px-3 py-2 text-left transition-colors cursor-pointer ${
                                  isActive
                                    ? "bg-[var(--hig-accent)]/16 text-[var(--hig-ink)]"
                                    : "text-[var(--hig-ink)] hover:bg-[var(--hig-pill-bg)]"
                                }`}
                              >
                                <span className="flex items-center gap-2.5 min-w-0">
                                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[var(--hig-pill-bg)]">
                                    {section.icon}
                                  </span>
                                  <span className="min-w-0">
                                    <span className="block truncate text-[12px] font-medium text-[var(--hig-ink)]">
                                      {item.title}
                                    </span>
                                    <span className="block truncate text-[10px] text-[var(--hig-ink-2)]">
                                      {item.subtitle}
                                    </span>
                                  </span>
                                </span>
                                <MapPin className="h-3 w-3 shrink-0 text-[var(--hig-ink-3)]" aria-hidden="true" />
                              </button>
                            );
                          })}
                        </div>
                      </div>
                    ),
                )}
              </>
            )}
          </div>
        </div>,
        document.body,
      )}
    </div>
  );
};
