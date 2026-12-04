import React, { useState } from "react";
import { AlertTriangle, ChevronDown, ChevronRight, Layers, MapPin, RefreshCw } from "lucide-react";
import type { CameraPreset, LayerVisibility, OverviewResponse } from "../types/twin";
import { fmtNumber } from "../utils/formatters";

interface Props {
  overview: OverviewResponse | null;
  scopeId: string;
  onScopeChange: (scopeId: string, cam?: CameraPreset) => void;
  layers?: LayerVisibility;
  language: "es" | "en";
  errorMessage?: string;
  onRetryWebGL?: () => void;
}

const MUNI_NODES: { code: string; name: string; cx: number; cy: number; r: number }[] = [
  { code: "03002", name: "Mulegé", cx: 118, cy: 62, r: 24 },
  { code: "03001", name: "Comondú", cx: 150, cy: 132, r: 22 },
  { code: "03009", name: "Loreto", cx: 186, cy: 114, r: 16 },
  { code: "03003", name: "La Paz", cx: 215, cy: 205, r: 24 },
  { code: "03008", name: "Los Cabos", cx: 246, cy: 266, r: 20 },
];

export const TerritorialFallback2D: React.FC<Props> = ({
  overview,
  scopeId,
  onScopeChange,
  layers,
  language,
  errorMessage,
  onRetryWebGL,
}) => {
  const isEn = language === "en";
  const [diagOpen, setDiagOpen] = useState(false);

  const munis = overview?.municipalities ? Object.values(overview.municipalities) : [];
  const activeLayers = layers
    ? Object.entries(layers)
        .filter(([, v]) => Boolean(v))
        .map(([k]) => k)
    : [];

  return (
    <div
      data-testid="territorial-fallback-2d"
      className="relative flex h-full w-full flex-col overflow-y-auto bg-[var(--hig-bg)] p-4 pt-16 text-[var(--hig-ink)] sm:p-6 sm:pt-20"
    >
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-4 rounded-2xl border border-[var(--hig-border)] bg-[var(--hig-sidebar-bg)] p-4 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--hig-divider)] pb-3">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--hig-amber)]" />
            <div>
              <h2 className="text-[14px] font-semibold">
                {isEn
                  ? "2D Territorial Mode Active (WebGL 3D Unavailable)"
                  : "Modo Territorial 2D Activo (WebGL 3D no disponible)"}
              </h2>
              <p className="text-[12px] text-[var(--hig-ink-2)]">
                {isEn
                  ? "Select a municipality on the map or table below. Scenarios, official sources, exports, and AI Strategist remain fully operational."
                  : "Selecciona un municipio en el esquema o la tabla inferior. Escenarios, fuentes oficiales, exportaciones y el Estratega IA siguen 100% operativos."}
              </p>
            </div>
          </div>
          {onRetryWebGL && (
            <button
              type="button"
              onClick={onRetryWebGL}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--hig-border)] bg-[var(--hig-pill-bg)] px-3 py-1.5 text-[11px] font-semibold hover:bg-[var(--hig-pill-hover)]"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              {isEn ? "Retry 3D" : "Reintentar 3D"}
            </button>
          )}
        </div>

        <div className="grid gap-4 md:grid-cols-[290px_minmax(0,1fr)]">
          {/* Interactive 2D Peninsula Schematic SVG */}
          <div className="flex flex-col items-center justify-center rounded-xl border border-[var(--hig-border)] bg-[var(--hig-bg)] p-3">
            <div className="mb-1 flex w-full items-center justify-between text-[11px] text-[var(--hig-ink-2)]">
              <span className="font-semibold">BCS · 5 Municipios</span>
              <button
                type="button"
                onClick={() => onScopeChange("03", overview?.state.camera)}
                className={`rounded px-2 py-0.5 text-[10px] font-semibold ${
                  scopeId === "03"
                    ? "bg-[var(--hig-accent)] text-white"
                    : "border border-[var(--hig-border)] text-[var(--hig-ink-2)]"
                }`}
              >
                {isEn ? "Statewide (03)" : "Estatal (03)"}
              </button>
            </div>
            <svg
              viewBox="60 20 240 280"
              className="h-60 w-full max-w-[260px]"
              role="img"
              aria-label={isEn ? "Interactive 2D map of Baja California Sur municipalities" : "Mapa 2D interactivo de municipios de BCS"}
            >
              <path
                d="M90,38 L145,42 L195,95 L235,175 L268,264 L245,282 L212,248 L175,180 L125,135 L82,78 Z"
                fill="rgba(100,210,255,0.08)"
                stroke="rgba(100,210,255,0.42)"
                strokeWidth="2"
              />
              {MUNI_NODES.map((n) => {
                const active = scopeId === n.code;
                return (
                  <g
                    key={n.code}
                    role="button"
                    tabIndex={0}
                    aria-label={`${n.name} (${n.code})`}
                    className="cursor-pointer"
                    onClick={() => {
                      const cam = overview?.municipalities?.[n.code]?.camera;
                      onScopeChange(n.code, cam);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        const cam = overview?.municipalities?.[n.code]?.camera;
                        onScopeChange(n.code, cam);
                      }
                    }}
                  >
                    <circle
                      cx={n.cx}
                      cy={n.cy}
                      r={active ? n.r + 3 : n.r}
                      fill={active ? "rgba(10,132,255,0.36)" : "rgba(48,209,88,0.16)"}
                      stroke={active ? "#0A84FF" : "#30D158"}
                      strokeWidth={active ? 2.5 : 1.5}
                    />
                    <text
                      x={n.cx}
                      y={n.cy + 3}
                      textAnchor="middle"
                      fontSize="9.5"
                      fontWeight={active ? "700" : "600"}
                      fill="currentColor"
                    >
                      {n.name}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>

          {/* Accessible Municipal & Layer Status Table */}
          <div className="flex flex-col gap-3">
            <div className="overflow-x-auto rounded-xl border border-[var(--hig-border)]">
              <table className="w-full text-left text-[11px]">
                <thead className="bg-[var(--hig-pill-bg)] text-[var(--hig-ink-2)]">
                  <tr>
                    <th className="px-2.5 py-2">{isEn ? "Municipality" : "Municipio"}</th>
                    <th className="px-2.5 py-2 text-right">{isEn ? "Pop. 2025 [MOD]" : "Pob. 2025 [MOD]"}</th>
                    <th className="px-2.5 py-2 text-right">15-Min</th>
                    <th className="px-2.5 py-2 text-right">Solar MW</th>
                    <th className="px-2.5 py-2 text-right">{isEn ? "DEM <6m" : "Cota <6m"}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--hig-divider)]">
                  {munis.map((m) => {
                    const active = scopeId === m.municipality_code;
                    return (
                      <tr
                        key={m.municipality_code}
                        onClick={() => onScopeChange(m.municipality_code, m.camera)}
                        className={`cursor-pointer transition-colors ${
                          active ? "bg-[var(--hig-accent)]/15 font-semibold" : "hover:bg-[var(--hig-pill-bg)]"
                        }`}
                      >
                        <td className="flex items-center gap-1.5 px-2.5 py-2">
                          <MapPin className="h-3 w-3 text-[var(--hig-accent)]" />
                          {m.name}
                        </td>
                        <td className="px-2.5 py-2 text-right tabular-nums">{fmtNumber(m.population_2025, language)}</td>
                        <td className="px-2.5 py-2 text-right tabular-nums">{m.city15_score.toFixed(1)}</td>
                        <td className="px-2.5 py-2 text-right tabular-nums">{fmtNumber(m.solar_mw, language, 1)}</td>
                        <td className="px-2.5 py-2 text-right tabular-nums">{fmtNumber(m.surge_exposed_buildings, language)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {activeLayers.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 text-[10px] text-[var(--hig-ink-2)]">
                <Layers className="h-3.5 w-3.5 text-[var(--hig-cyan)]" />
                <span>{isEn ? "Active layers:" : "Capas activas:"}</span>
                {activeLayers.slice(0, 6).map((l) => (
                  <span key={l} className="rounded bg-[var(--hig-pill-bg)] px-1.5 py-0.5 font-mono">
                    {l}
                  </span>
                ))}
              </div>
            )}

            {errorMessage && (
              <div className="text-[11px]">
                <button
                  type="button"
                  onClick={() => setDiagOpen((o) => !o)}
                  className="inline-flex items-center gap-1 text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)]"
                >
                  {diagOpen ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
                  {isEn ? "Technical WebGL diagnostics" : "Diagnóstico técnico WebGL"}
                </button>
                {diagOpen && (
                  <pre className="mt-1.5 max-h-24 overflow-auto rounded-lg bg-[var(--hig-pill-bg)] p-2 font-mono text-[10px] text-[var(--hig-ink-2)]">
                    {errorMessage}
                  </pre>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
