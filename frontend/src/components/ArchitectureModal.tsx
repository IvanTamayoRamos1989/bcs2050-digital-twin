import React, { useEffect, useState } from "react";
import { Box, CheckCircle2, ChevronDown, ChevronRight, CircleDashed, Cpu, Download, FileJson, Film, Hexagon, ShieldCheck, X } from "lucide-react";
import { TwinAPI } from "../api/client";
import type {
  ArchitectureResponse,
  CorridorPreset,
  GovernanceSummaryResponse,
  MetadataCatalogResponse,
  ValidationReportResponse,
} from "../types/twin";
import { humanizeCapability } from "../utils/formatters";

interface Props {
  open: boolean;
  onClose: () => void;
  language?: "es" | "en";
  scopeId?: string;
  currentBbox?: [number, number, number, number] | null;
  currentZoom?: number;
  corridors?: Record<string, CorridorPreset>;
  initialSection?: "governance" | "cad";
  onStartTour?: (tourId: string) => void;
}

function defaultCorridorForScope(scopeId?: string, corridors?: Record<string, CorridorPreset>): string {
  if (scopeId && corridors) {
    const match = Object.values(corridors).find((c) => c.scope_id === scopeId);
    if (match) return match.id;
  }
  if (scopeId === "03003") return "la_paz_malecon";
  if (scopeId === "03009") return "loreto_centro";
  if (scopeId === "03008") return "el_tezal";
  return "el_tezal";
}

export const ArchitectureModal: React.FC<Props> = ({
  open,
  onClose,
  language = "en",
  scopeId = "03",
  currentBbox,
  currentZoom = 6.4,
  corridors,
  initialSection = "governance",
  onStartTour,
}) => {
  const isEn = language === "en";
  const [data, setData] = useState<ArchitectureResponse | null>(null);
  const [metaCatalog, setMetaCatalog] = useState<MetadataCatalogResponse | null>(null);
  const [governance, setGovernance] = useState<GovernanceSummaryResponse | null>(null);
  const [validationReport, setValidationReport] = useState<ValidationReportResponse | null>(null);
  const [showValidationReport, setShowValidationReport] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selectedCorridor, setSelectedCorridor] = useState<string>(() => defaultCorridorForScope(scopeId, corridors));
  const [corridorOverridden, setCorridorOverridden] = useState(false);
  const [activeTab, setActiveTab] = useState<"governance" | "cad">(initialSection);
  const [expandedDocId, setExpandedDocId] = useState<string | null>(null);
  const [loadedLang, setLoadedLang] = useState<string>("");
  const [plannerToken, setPlannerToken] = useState<string>(() => TwinAPI.getStoredPlannerToken());
  const [showTokenEntry, setShowTokenEntry] = useState<boolean>(() => Boolean(TwinAPI.getStoredPlannerToken()));
  const [exportNotice, setExportNotice] = useState<{ tone: "ok" | "err"; text: string } | null>(null);
  const [downloadingKind, setDownloadingKind] = useState<string | null>(null);

  const handleProtectedDownload = async (kind: "dxf" | "obj3d" | "bim-package" | "unreal-manifest") => {
    setExportNotice(null);
    setDownloadingKind(kind);
    try {
      const { filename, bytes } = await TwinAPI.downloadProtectedExport(kind, exportOpts, plannerToken);
      setExportNotice({
        tone: "ok",
        text: isEn
          ? `Downloaded ${filename} (${(bytes / 1024).toFixed(1)} KB)`
          : `Descargado ${filename} (${(bytes / 1024).toFixed(1)} KB)`,
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setShowTokenEntry(true);
      setExportNotice({
        tone: "err",
        text: msg.includes("401")
          ? isEn
            ? "HTTP 401 — Tier-2 RBAC active: enter a valid SEPUIMM / IMPLAN planner token above to download DXF/BIM packages."
            : "HTTP 401 — RBAC Nivel 2 activo: ingresa un token autorizado SEPUIMM / IMPLAN arriba para descargar paquetes DXF/BIM."
          : msg,
      });
    } finally {
      setDownloadingKind(null);
    }
  };

  useEffect(() => {
    if (open) {
      setActiveTab(initialSection);
      if (!corridorOverridden) {
        setSelectedCorridor(defaultCorridorForScope(scopeId, corridors));
      }
    } else {
      setCorridorOverridden(false);
    }
  }, [open, initialSection, scopeId, corridors, corridorOverridden]);

  useEffect(() => {
    if (!open) return;
    if (loadedLang !== language) {
      setLoadedLang(language);
      setLoadError(null);
      TwinAPI.getArchitecture(language)
        .then(setData)
        .catch((err) => setLoadError(err instanceof Error ? err.message : String(err)));
      TwinAPI.getGovernanceSummary(language)
        .then(setGovernance)
        .catch((err) => console.warn("Governance summary unavailable:", err));
      TwinAPI.getValidationReport(language)
        .then(setValidationReport)
        .catch((err) => console.warn("Validation report unavailable:", err));
    }
    if (!metaCatalog) {
      TwinAPI.getMetadata()
        .then(setMetaCatalog)
        .catch((err) => console.warn("ISO metadata catalog unavailable:", err));
    }
  }, [open, language, metaCatalog, loadedLang]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  useEffect(() => {
    if (open && currentZoom >= 12.0 && currentBbox && selectedCorridor === "el_tezal") {
      // Keep default preset unless user selects viewport explicitly
    }
  }, [open, currentZoom, currentBbox, selectedCorridor]);

  if (!open) return null;

  const corridorList = corridors ? Object.values(corridors) : [];
  const exportLabel =
    selectedCorridor === "__viewport__"
      ? "Vista_Actual_BCS2050"
      : corridors?.[selectedCorridor]?.label || "Corredor_El_Tezal";
  const exportOpts = {
    corridor: selectedCorridor,
    bbox: selectedCorridor === "__viewport__" ? currentBbox : null,
    label: exportLabel,
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="arch-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/25 backdrop-blur-md p-4"
    >
      <div className="hig-glass-sidebar flex max-h-[88vh] w-full max-w-4xl flex-col rounded-[28px] overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--hig-divider)] px-5 py-3.5">
          <div className="flex items-center gap-3 min-w-0">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#0A84FF]/18 text-[var(--hig-accent)]">
              <Cpu className="h-4.5 w-4.5" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <h2 id="arch-modal-title" className="truncate text-[15px] font-semibold tracking-tight text-[var(--hig-ink)]">
                {activeTab === "cad"
                  ? isEn
                    ? "CAD / BIM / UE5 & Uber H3 Interoperable Exporters"
                    : "Exportadores CAD / BIM / UE5 y Malla Uber H3"
                  : isEn
                    ? "BCS2050 Governance · Architecture, Privacy & OGC Stack"
                    : "Gobernanza BCS2050 · Arquitectura, Privacidad y Stack OGC"}
              </h2>
              <p className="truncate text-[11px] text-[var(--hig-ink-2)]">
                {isEn
                  ? "Gemini Principles · LGPDPPSO · CityGML 3.0 · UTM Zone 12N · Uber H3 v4"
                  : "Principios Gemini · LGPDPPSO · CityGML 3.0 · UTM Zona 12N · Uber H3 v4"}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <div role="tablist" aria-label={isEn ? "Modal sections" : "Secciones"} className="ios-segmented flex items-center">
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "governance"}
                onClick={() => setActiveTab("governance")}
                className={`rounded-full px-3 py-1 max-sm:min-h-[38px] text-[11px] font-semibold transition-all cursor-pointer ${
                  activeTab === "governance" ? "ios-segment-active" : "text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)]"
                }`}
              >
                {isEn ? "Governance & Stack" : "Gobernanza y Stack"}
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "cad"}
                onClick={() => setActiveTab("cad")}
                className={`rounded-full px-3 py-1 max-sm:min-h-[38px] text-[11px] font-semibold transition-all cursor-pointer ${
                  activeTab === "cad" ? "ios-segment-active" : "text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)]"
                }`}
              >
                {isEn ? "CAD / BIM / H3 Export" : "Exportar CAD / BIM / H3"}
              </button>
            </div>
            <button
              type="button"
              onClick={onClose}
              aria-label={isEn ? "Close governance and architecture dialog" : "Cerrar diálogo de gobernanza y arquitectura"}
              className="flex h-9 w-9 max-sm:h-11 max-sm:w-11 items-center justify-center rounded-full bg-[var(--hig-pill-bg)] text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)] transition-colors cursor-pointer"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>

        <div className="twin-scroll overflow-y-auto p-5 space-y-5 text-xs">
          {loadError ? (
            <div className="rounded-2xl bg-[#FF453A]/15 p-4 text-[12px] text-[var(--hig-red)]">
              {isEn ? "Failed to load architecture catalog:" : "Error cargando catálogo:"} {loadError}
            </div>
          ) : data ? (
            <>
              {activeTab === "governance" && (
                <>
              {/* Institutional Governance, Privacy DPIA & CityGML 3.0 RFP */}
              {governance && (
                <div className="hig-content-group rounded-2xl p-4 ring-1 ring-[#30D158]/25 space-y-3">
                  <div>
                    <h3 className="text-[13px] font-semibold text-[var(--hig-ink)]">
                      {isEn
                        ? "Institutional Governance (Gemini Principles) · DPIA Privacy · CityGML 3.0 LoD2.2 RFP"
                        : "Gobernanza Institucional (Principios Gemini) · Privacidad DPIA · RFP CityGML 3.0 LoD2.2"}
                    </h3>
                    <p className="text-[11px] text-[var(--hig-ink-2)] mt-0.5">
                      {governance.framework} · {isEn ? "Legal framework:" : "Marco legal:"} {governance.legal_frameworks.join(" · ")}
                    </p>
                  </div>

                  <div className="grid sm:grid-cols-3 gap-2.5">
                    {governance.data_classification_tiers.map((tier) => (
                      <div key={tier.tier} className="rounded-xl bg-[var(--hig-pill-bg)] p-3 space-y-1">
                        <p className="text-[11.5px] font-semibold text-[var(--hig-green)]">{tier.tier}</p>
                        <p className="font-mono-num text-[9.5px] text-[var(--hig-cyan)]">{tier.license}</p>
                        <p className="text-[10.5px] text-[var(--hig-ink-2)] leading-snug">{tier.scope}</p>
                      </div>
                    ))}
                  </div>

                  <div className="grid sm:grid-cols-2 gap-2.5">
                    {governance.documents.map((doc) => {
                      const isExp = expandedDocId === doc.id;
                      return (
                        <button
                          key={doc.id}
                          type="button"
                          onClick={() => setExpandedDocId(isExp ? null : doc.id)}
                          aria-expanded={isExp}
                          className="rounded-xl bg-[var(--hig-pill-bg)] hover:bg-[var(--hig-pill-hover)] p-3 text-left space-y-1 transition-colors cursor-pointer"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-[11.5px] font-semibold text-[var(--hig-ink)]">
                              {isEn ? doc.title_en : doc.title_es}
                            </span>
                            <span
                              className={`rounded-full px-2 py-0.5 font-mono-num text-[9.5px] font-semibold shrink-0 ${
                                doc.exists ? "bg-[#30D158]/15 text-[var(--hig-green)]" : "bg-[#FF9F0A]/15 text-[var(--hig-amber)]"
                              }`}
                            >
                              {doc.exists ? `${Math.round(doc.size_bytes / 1024)} KB` : "MISSING"}
                            </span>
                          </div>
                          <p className="text-[9.5px] font-semibold uppercase tracking-wider text-[var(--hig-cyan)]">
                            {doc.category === "governance"
                              ? isEn ? "Institutional Charter" : "Gobernanza"
                              : doc.category === "rfp"
                                ? isEn ? "Technical Standard / RFP" : "Estándar / RFP"
                                : isEn ? "VVUQ Verification Report" : "Informe VVUQ"}
                          </p>
                          <p className={`text-[10.5px] text-[var(--hig-ink-2)] leading-snug ${isExp ? "" : "line-clamp-2"}`}>
                            {isEn ? doc.summary_en : doc.summary_es}
                          </p>
                          {isExp && (
                            <p className="pt-1 font-mono-num text-[9.5px] text-[var(--hig-ink-3)]">
                              ID: {doc.id} · Status: {doc.exists ? "Verified Normative Package" : "Pending"}
                            </p>
                          )}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* Live Commercial Keys Status */}
              <div className="hig-content-group rounded-2xl p-4">
                <p className="text-[11px] font-semibold text-[var(--hig-cyan)] mb-2.5">
                  {isEn ? "API Integrations & Commercial Licensing Status" : "Estado de Integración de APIs / Licencias Comerciales"}
                </p>
                <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
                  {Object.entries(data.capabilities).map(([k, active]) => (
                    <div
                      key={k}
                      className="flex items-center gap-2 rounded-xl bg-[var(--hig-pill-bg)] px-3 py-2"
                    >
                      {active ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-[var(--hig-green)] shrink-0" />
                      ) : (
                        <CircleDashed className="h-3.5 w-3.5 text-[var(--hig-amber)] shrink-0" />
                      )}
                      <span className="text-[11px] text-[var(--hig-ink)] truncate">{humanizeCapability(k, isEn)}</span>
                    </div>
                  ))}
                </div>

                {governance?.integration_readiness && governance.integration_readiness.length > 0 && (
                  <div className="mt-3 space-y-1.5 border-t border-[var(--hig-divider)] pt-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-[10.5px] font-semibold text-[var(--hig-ink)]">
                        {isEn ? "Integration Readiness Register (TR14)" : "Registro de Madurez de Integraciones (TR14)"}
                      </p>
                      <button
                        type="button"
                        onClick={() => setShowValidationReport((v) => !v)}
                        className="rounded-full bg-[var(--hig-accent)]/15 px-2.5 py-0.5 text-[10px] font-semibold text-[var(--hig-accent)] hover:bg-[var(--hig-accent)]/25 cursor-pointer"
                      >
                        {showValidationReport
                          ? isEn ? "Hide Validation Report" : "Ocultar Informe Validación"
                          : isEn ? "Open Validation Report (TR12)" : "Ver Informe de Validación (TR12)"}
                      </button>
                    </div>
                    <div className="grid sm:grid-cols-2 gap-2">
                      {governance.integration_readiness.map((item) => (
                        <div key={item.id} className="rounded-xl bg-[var(--hig-pill-bg)] p-2.5 space-y-0.5 text-[10px]">
                          <div className="flex items-center justify-between gap-1.5">
                            <p className="font-semibold text-[var(--hig-ink)] truncate">{item.name}</p>
                            <span className="rounded px-1.5 py-0.5 font-mono-num text-[9px] font-semibold uppercase bg-[var(--hig-accent)]/15 text-[var(--hig-accent)]">
                              {item.readiness_state}
                            </span>
                          </div>
                          <p className="text-[var(--hig-ink-2)]">{item.state_label}</p>
                          <p className="text-[var(--hig-ink-3)]">{item.limitation}</p>
                        </div>
                      ))}
                    </div>
                    {showValidationReport && validationReport && (
                      <div className="mt-2 rounded-xl border border-[var(--hig-border)] bg-[var(--hig-bg)] p-3 space-y-2 text-[10.5px]">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-[var(--hig-ink)]">
                            {validationReport.report_id} · {validationReport.work_item_status.standard} ({validationReport.work_item_status.stage})
                          </span>
                          <span className="font-mono-num text-[9.5px] text-[var(--hig-ink-3)]">
                            {validationReport.generated_at_utc}
                          </span>
                        </div>
                        <p className="text-[var(--hig-ink-2)]">{validationReport.work_item_status.disclosure}</p>
                        <div className="grid sm:grid-cols-2 gap-1.5">
                          {validationReport.calibration_summary.map((row) => (
                            <div key={row.module} className="rounded-lg bg-[var(--hig-pill-bg)] p-2">
                              <p className="font-semibold text-[var(--hig-ink)]">{row.module}</p>
                              <p className="font-mono-num text-[var(--hig-cyan)]">{row.metric}: {String(row.value)}</p>
                              <p className="text-[9.5px] text-[var(--hig-ink-3)]">{row.limitation}</p>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {governance?.third_party_licenses && governance.third_party_licenses.length > 0 && (
                  <div className="mt-3 space-y-1.5 border-t border-[var(--hig-divider)] pt-3">
                    <p className="text-[10.5px] font-semibold text-[var(--hig-ink)]">
                      {isEn ? "3D Tiles & Engine Commercial Licensing Register (G-09)" : "Registro de Licencias Comerciales 3D Tiles y Motor (G-09)"}
                    </p>
                    <div className="grid sm:grid-cols-2 gap-2">
                      {governance.third_party_licenses.map((lic) => (
                        <div key={lic.provider} className="rounded-xl bg-[var(--hig-pill-bg)] p-2.5 space-y-0.5 text-[10px]">
                          <p className="font-semibold text-[var(--hig-ink)]">{lic.provider}</p>
                          <p className="text-[var(--hig-cyan)]">{lic.asset}</p>
                          <p className="font-medium text-[var(--hig-amber)]">{lic.status}</p>
                          <p className="text-[var(--hig-ink-2)]">{lic.action_required}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* Benchmarks */}
              <div className="grid md:grid-cols-2 gap-3">
                {data.benchmarks.map((b) => (
                  <div key={b.name} className="hig-content-group rounded-2xl p-3.5 space-y-1.5">
                    <h3 className="font-semibold text-[var(--hig-cyan)]">{b.name}</h3>
                    <p className="font-mono-num text-[10px] text-[var(--hig-ink-3)]">{b.reference}</p>
                    <p className="text-[var(--hig-ink-2)]">{b.metrics}</p>
                    <p className="text-[var(--hig-green)] text-[11px] pt-1.5 border-t border-[var(--hig-divider)]">
                      <strong>{isEn ? "In BCS2050:" : "En BCS2050:"}</strong> {b.adoption_in_bcs2050}
                    </p>
                  </div>
                ))}
              </div>

              {/* Open Source Stack */}
              <div>
                <p className="text-[11px] font-semibold text-[var(--hig-green)] mb-2">
                  {isEn ? "Open Source Engines (Orchestrated via OGC API Processes)" : "Motores Open Source (Orquestados vía OGC API Processes)"}
                </p>
                <div className="grid md:grid-cols-2 gap-2">
                  {data.top_opensource_engines.map((e) => (
                    <div
                      key={e.name}
                      className="hig-content-group flex items-center justify-between rounded-xl px-3 py-2"
                    >
                      <div>
                        <p className="font-semibold text-[var(--hig-ink)]">{e.name}</p>
                        <p className="text-[10.5px] text-[var(--hig-ink-2)]">{e.category}</p>
                      </div>
                      <span className="rounded-full bg-[#0A84FF]/15 px-2.5 py-0.5 font-mono-num text-[9.5px] font-semibold text-[var(--hig-accent)]">
                        {e.status}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              {/* ISO 19115 / DCAT-AP / SPDX Metadata & KPI Reconciliation */}
              {metaCatalog && (
                <div className="hig-content-group rounded-2xl p-4 ring-1 ring-[#30D158]/25 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <ShieldCheck className="h-4 w-4 text-[var(--hig-green)]" />
                      <div>
                        <h3 className="text-[12.5px] font-semibold text-[var(--hig-ink)]">
                          {isEn
                            ? "ISO 19115 Catalog · SPDX Licenses & KPI Reconciliation"
                            : "Catálogo ISO 19115 · Licencias SPDX & Reconciliación de KPIs"}
                        </h3>
                        <p className="text-[10.5px] text-[var(--hig-ink-2)]">
                          {isEn
                            ? `${metaCatalog.summary.total_records} documented layers (${metaCatalog.summary.twin_records} 3D Twin + ${metaCatalog.summary.panel_v2_records} Panel v2) · Official vs. Modeled explicit`
                            : `${metaCatalog.summary.total_records} capas documentadas (${metaCatalog.summary.twin_records} Gemelo 3D + ${metaCatalog.summary.panel_v2_records} Panel v2) · Oficial vs. Modelado explícito`}
                        </p>
                      </div>
                    </div>
                    <a
                      href="/api/twin/metadata"
                      target="_blank"
                      rel="noreferrer"
                      className="flex items-center gap-1.5 rounded-full bg-[#30D158]/15 px-3 py-1.5 text-[11px] font-semibold text-[var(--hig-green)] hover:bg-[#30D158]/25"
                    >
                      <FileJson className="h-3.5 w-3.5" />
                      <span>{isEn ? "View ISO 19115 JSON" : "Ver JSON ISO 19115"}</span>
                    </a>
                  </div>

                  <p className="text-[10.5px] text-[var(--hig-ink-2)] leading-snug rounded-xl bg-[var(--hig-pill-bg)] p-3">
                    <strong className="text-[var(--hig-green)]">
                      {isEn ? "Canonical KPI Baseline" : "Verdad Única BigQuery"}:
                    </strong>{" "}
                    {isEn
                      ? metaCatalog.canonical_kpis.state.reconciliation_notes_en || metaCatalog.canonical_kpis.state.reconciliation_notes
                      : metaCatalog.canonical_kpis.state.reconciliation_notes}
                  </p>

                  <div className="grid sm:grid-cols-5 gap-2">
                    {metaCatalog.canonical_kpis.municipal_coverage_audit.map((aud) => (
                      <div key={aud.municipality_code} className="rounded-xl bg-[var(--hig-pill-bg)] p-2.5 text-[10px]">
                        <p className="font-semibold text-[var(--hig-ink)]">{aud.municipality_name}</p>
                        <p
                          className="font-mono-num text-[9px] text-[var(--hig-cyan)] mt-0.5 truncate"
                          title={isEn ? aud.water_rationing_status_en || aud.water_rationing_status : aud.water_rationing_status}
                        >
                          {isEn ? "Water:" : "Agua:"} {isEn ? aud.water_rationing_status_en || aud.water_rationing_status : aud.water_rationing_status}
                        </p>
                        <p
                          className="font-mono-num text-[9px] text-[var(--hig-amber)] truncate"
                          title={isEn ? aud.transit_inventory_status_en || aud.transit_inventory_status : aud.transit_inventory_status}
                        >
                          Transit: {isEn ? aud.transit_inventory_status_en || aud.transit_inventory_status : aud.transit_inventory_status}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
                </>
              )}

              {activeTab === "cad" && (
                <>
              {/* AEC / Autodesk / BIM / Lumion / Unreal Bridge */}
              <div className="hig-content-group rounded-2xl p-4 ring-1 ring-[var(--hig-accent)]/25 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#0A84FF]/18 text-[var(--hig-accent)]">
                      <Box className="h-4 w-4" />
                    </div>
                    <div>
                      <h3 className="text-[13px] font-semibold text-[var(--hig-ink)]">
                        {isEn
                          ? "Interoperable AEC Bridge · Autodesk · BIM (ISO 19650) · Lumion / Unreal"
                          : "Puente Interoperable AEC · Autodesk · BIM (ISO 19650) · Lumion / Unreal"}
                      </h3>
                      <p className="text-[10.5px] text-[var(--hig-ink-2)]">
                        {isEn
                          ? "Metric UTM Zone 12N (EPSG:32612) export for Civil 3D, InfraWorks, Revit, ACC & UE5"
                          : "Exportación métrica UTM Zona 12N (EPSG:32612) para Civil 3D, InfraWorks, Revit, ACC y UE5"}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <select
                      aria-label={isEn ? "Corridor or view to export" : "Corredor o vista a exportar"}
                      value={selectedCorridor}
                      onChange={(e) => {
                        setCorridorOverridden(true);
                        setSelectedCorridor(e.target.value);
                      }}
                      className="ios-input rounded-full px-3 py-1.5 text-[11px] font-medium cursor-pointer"
                    >
                      {corridorList.length > 0 ? (
                        corridorList.map((c) => (
                          <option key={c.id} value={c.id} className="bg-[var(--hig-select-bg)] text-[var(--hig-ink)]">
                            {c.label}
                          </option>
                        ))
                      ) : (
                        <>
                          <option value="el_tezal" className="bg-[var(--hig-select-bg)] text-[var(--hig-ink)]">El Tezal Corridor · Los Cabos</option>
                          <option value="la_paz_malecon" className="bg-[var(--hig-select-bg)] text-[var(--hig-ink)]">Malecón &amp; Centro · La Paz</option>
                          <option value="cabo_san_lucas_centro" className="bg-[var(--hig-select-bg)] text-[var(--hig-ink)]">Cabo San Lucas &amp; Marina</option>
                          <option value="san_jose_del_cabo" className="bg-[var(--hig-select-bg)] text-[var(--hig-ink)]">San José del Cabo &amp; Estero</option>
                          <option value="loreto_centro" className="bg-[var(--hig-select-bg)] text-[var(--hig-ink)]">Historic Center · Loreto</option>
                        </>
                      )}
                      {currentBbox && currentZoom >= 11.8 && (
                        <option value="__viewport__" className="bg-[var(--hig-select-bg)] text-[var(--hig-ink)]">
                          {isEn ? `Current map view (Z ${currentZoom.toFixed(1)})` : `Vista actual del mapa (Z ${currentZoom.toFixed(1)})`}
                        </option>
                      )}
                    </select>
                    {onStartTour && (
                      <button
                        type="button"
                        onClick={() => {
                          onStartTour("el_tezal");
                          onClose();
                        }}
                        className="hig-lift flex items-center gap-1.5 rounded-full bg-[var(--hig-accent)] hover:bg-[var(--hig-accent-hover)] px-3 py-1.5 text-[11px] font-semibold text-white transition-colors cursor-pointer"
                      >
                        <Film className="h-3.5 w-3.5" />
                        <span>{isEn ? "El Tezal Flight" : "Vuelo El Tezal"}</span>
                      </button>
                    )}
                  </div>
                </div>

                {currentBbox && (
                  <p className="font-mono-num rounded-xl bg-[var(--hig-pill-bg)] px-3 py-1.5 text-[10px] text-[var(--hig-ink-2)]">
                    {isEn ? "Live Viewport BBox:" : "BBox Vista Activa:"} [{currentBbox.map((v) => v.toFixed(4)).join(", ")}] · Z {currentZoom.toFixed(1)}
                  </p>
                )}

                {/* UX10 / GIS11: Canonical Export Preview + Analytical Selection GeoJSON/CSV */}
                <div className="rounded-xl border border-[var(--hig-border)] bg-[var(--hig-bg)] p-3 flex flex-wrap items-center justify-between gap-2 text-[10.5px]">
                  <div>
                    <p className="font-semibold text-[var(--hig-ink)]">
                      {isEn ? "Active Export Scope Preview:" : "Vista Previa del Ámbito de Exportación:"}{" "}
                      <span className="text-[var(--hig-accent)]">{exportLabel}</span> ({scopeId})
                    </p>
                    <p className="text-[10px] text-[var(--hig-ink-2)]">
                      {isEn
                        ? "Exports include CRS metadata, provenance classification, and selected municipal bounds."
                        : "Las descargas conservan CRS explícito (WGS84 / UTM 12N), clasificación de evidencia y ámbito municipal."}
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <a
                      href={TwinAPI.buildSelectionExportUrl({
                        collection: "agebs",
                        municipalities: scopeId && scopeId.length === 5 ? [scopeId] : undefined,
                        fmt: "geojson",
                      })}
                      download
                      className="inline-flex items-center gap-1 rounded-full bg-[var(--hig-pill-bg)] hover:bg-[var(--hig-pill-hover)] px-2.5 py-1 text-[10px] font-semibold text-[var(--hig-ink)]"
                    >
                      <FileJson className="h-3 w-3 text-[var(--hig-cyan)]" />
                      Selection GeoJSON
                    </a>
                    <a
                      href={TwinAPI.buildSelectionExportUrl({
                        collection: "agebs",
                        municipalities: scopeId && scopeId.length === 5 ? [scopeId] : undefined,
                        fmt: "csv",
                      })}
                      download
                      className="inline-flex items-center gap-1 rounded-full bg-[var(--hig-pill-bg)] hover:bg-[var(--hig-pill-hover)] px-2.5 py-1 text-[10px] font-semibold text-[var(--hig-ink)]"
                    >
                      <Download className="h-3 w-3 text-[var(--hig-green)]" />
                      Selection CSV
                    </a>
                  </div>
                </div>

                {/* UX11: Collapsed institutional RBAC token entry */}
                <div className="rounded-xl bg-[var(--hig-pill-bg)] p-2.5 space-y-1.5">
                  <button
                    type="button"
                    onClick={() => setShowTokenEntry((s) => !s)}
                    className="flex w-full items-center justify-between gap-2 text-left cursor-pointer"
                  >
                    <span className="flex items-center gap-1.5 text-[10.5px] font-semibold text-[var(--hig-ink)]">
                      {showTokenEntry ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                      {isEn
                        ? "Institutional Tier-2 Token (Optional for Technical CAD/BIM)"
                        : "Token Institucional Nivel 2 (Opcional para CAD/BIM Técnico)"}
                    </span>
                    <span className="rounded-full bg-[#FF9F0A]/15 px-2 py-0.5 font-mono-num text-[9.5px] font-semibold text-[var(--hig-amber)]">
                      {plannerToken
                        ? isEn ? "Token saved" : "Token cargado"
                        : isEn ? "Protected" : "Acceso restringido"}
                    </span>
                  </button>
                  {showTokenEntry && (
                    <input
                      type="password"
                      value={plannerToken}
                      onChange={(e) => {
                        const val = e.target.value;
                        setPlannerToken(val);
                        TwinAPI.setStoredPlannerToken(val);
                      }}
                      placeholder={isEn ? "Enter X-BCS-Planner-Token for Tier-2 exports..." : "Ingresa X-BCS-Planner-Token para exportes Nivel 2..."}
                      className="ios-input w-full rounded-lg px-2.5 py-1.5 font-mono-num text-[11px]"
                    />
                  )}
                  {exportNotice && (
                    <p
                      className={`text-[10.5px] font-medium ${
                        exportNotice.tone === "ok" ? "text-[var(--hig-green)]" : "text-[var(--hig-red)]"
                      }`}
                    >
                      {exportNotice.text}
                    </p>
                  )}
                </div>

                <div className="grid grid-cols-2 md:grid-cols-3 gap-2.5">
                  <button
                    type="button"
                    disabled={downloadingKind !== null}
                    onClick={() => handleProtectedDownload("dxf")}
                    className="flex items-center justify-between gap-2 rounded-xl bg-[#0A84FF]/15 px-3 py-2.5 text-left text-[var(--hig-accent)] hover:bg-[#0A84FF]/25 disabled:opacity-60 transition-colors cursor-pointer"
                  >
                    <div>
                      <p className="font-semibold text-[11.5px] text-[var(--hig-ink)]">.DXF 3D UTM 12N</p>
                      <p className="text-[10px] text-[var(--hig-accent)]">Civil 3D / InfraWorks (RBAC)</p>
                    </div>
                    <Download className="h-3.5 w-3.5 shrink-0" />
                  </button>
                  <button
                    type="button"
                    disabled={downloadingKind !== null}
                    onClick={() => handleProtectedDownload("obj3d")}
                    className="flex items-center justify-between gap-2 rounded-xl bg-[#30D158]/15 px-3 py-2.5 text-left text-[var(--hig-green)] hover:bg-[#30D158]/25 disabled:opacity-60 transition-colors cursor-pointer"
                  >
                    <div>
                      <p className="font-semibold text-[11.5px] text-[var(--hig-ink)]">{isEn ? ".OBJ 3D Mesh" : ".OBJ Malla 3D"}</p>
                      <p className="text-[10px] text-[var(--hig-green)]">Lumion / Unreal (RBAC)</p>
                    </div>
                    <Download className="h-3.5 w-3.5 shrink-0" />
                  </button>
                  <button
                    type="button"
                    disabled={downloadingKind !== null}
                    onClick={() => handleProtectedDownload("bim-package")}
                    className="flex items-center justify-between gap-2 rounded-xl bg-[#BF5AF2]/15 px-3 py-2.5 text-left text-[#8944AB] hover:bg-[#BF5AF2]/25 disabled:opacity-60 transition-colors cursor-pointer"
                  >
                    <div>
                      <p className="font-semibold text-[11.5px] text-[var(--hig-ink)]">BIM ISO 19650</p>
                      <p className="text-[10px] text-[#8944AB]">Revit / ACC / Tandem (RBAC)</p>
                    </div>
                    <Download className="h-3.5 w-3.5 shrink-0" />
                  </button>
                  <button
                    type="button"
                    disabled={downloadingKind !== null}
                    onClick={() => handleProtectedDownload("unreal-manifest")}
                    className="flex items-center justify-between gap-2 rounded-xl bg-[#FF9F0A]/15 px-3 py-2.5 text-left text-[var(--hig-amber)] hover:bg-[#FF9F0A]/25 disabled:opacity-60 transition-colors cursor-pointer"
                  >
                    <div>
                      <p className="font-semibold text-[11.5px] text-[var(--hig-ink)]">Cesium for Unreal / Cesium ion</p>
                      <p className="text-[10px] text-[var(--hig-amber)]">
                        {isEn
                          ? "UE5 Scene + Camera (RBAC) · Commercial Cesium ion license registration in governance queue"
                          : "Escena UE5 + Cámara (RBAC) · Licencia comercial Cesium ion registrada en gobernanza institucional"}
                      </p>
                    </div>
                    <Download className="h-3.5 w-3.5 shrink-0" />
                  </button>
                  <a
                    href={TwinAPI.buildH3ExportUrl(7, "geojson", selectedCorridor === "__viewport__" ? currentBbox : null)}
                    download
                    className="flex items-center justify-between gap-2 rounded-xl bg-[#5856D6]/15 px-3 py-2.5 text-[#5856D6] hover:bg-[#5856D6]/25 transition-colors"
                  >
                    <div>
                      <p className="font-semibold text-[11.5px] text-[var(--hig-ink)] flex items-center gap-1">
                        <Hexagon className="h-3 w-3 text-[#5856D6]" />
                        <span>Uber H3 GeoJSON</span>
                      </p>
                      <p className="text-[10px] text-[#5856D6]">Res 7 Hex Polygons</p>
                    </div>
                    <Download className="h-3.5 w-3.5 shrink-0" />
                  </a>
                  <a
                    href={TwinAPI.buildH3ExportUrl(7, "csv", selectedCorridor === "__viewport__" ? currentBbox : null)}
                    download
                    className="flex items-center justify-between gap-2 rounded-xl bg-[#5856D6]/15 px-3 py-2.5 text-[#5856D6] hover:bg-[#5856D6]/25 transition-colors"
                  >
                    <div>
                      <p className="font-semibold text-[11.5px] text-[var(--hig-ink)] flex items-center gap-1">
                        <Hexagon className="h-3 w-3 text-[#5856D6]" />
                        <span>Uber H3 CSV</span>
                      </p>
                      <p className="text-[10px] text-[#5856D6]">QGIS / Spreadsheet KPIs</p>
                    </div>
                    <Download className="h-3.5 w-3.5 shrink-0" />
                  </a>
                </div>

                {data.aec_bim_bridge && (
                  <div className="grid md:grid-cols-2 gap-2.5 pt-1">
                    {data.aec_bim_bridge.map((item) => (
                      <div key={item.layer} className="rounded-xl bg-[var(--hig-pill-bg)] p-3 space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[11.5px] text-[var(--hig-ink)]">{item.layer}</span>
                          <span className="rounded-full bg-[#30D158]/15 px-2 py-0.5 font-mono-num text-[9px] font-semibold text-[var(--hig-green)]">
                            {item.status}
                          </span>
                        </div>
                        <p className="text-[10.5px] font-semibold text-[var(--hig-cyan)]">{item.tools}</p>
                        <p className="text-[10.5px] text-[var(--hig-ink-2)] leading-snug">{item.role_in_bcs2050}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* OGC API Family & OGC 3D Tiles 1.1 Cloud-Native Core */}
              <div className="hig-content-group rounded-2xl p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-[13px] font-semibold text-[var(--hig-ink)]">
                      {isEn
                        ? "Open OGC API Family & 3D Tiles 1.1 Standards (glTF 2.0)"
                        : "Estándares Abiertos OGC API Family & 3D Tiles 1.1 (glTF 2.0)"}
                    </h3>
                    <p className="text-[10.5px] text-[var(--hig-ink-2)]">
                      {isEn
                        ? "Cloud-native spatial streaming: 396,823 buildings in 283 .glb tiles + MVT + Features + Processes"
                        : "Streaming espacial cloud-native: 396,823 edificios en 283 tiles .glb + MVT + Features + Processes"}
                    </p>
                  </div>
                  {data.tileset_3d_url && (
                    <a
                      href={data.tileset_3d_url}
                      target="_blank"
                      rel="noreferrer"
                      className="flex items-center gap-1.5 rounded-full bg-[#64D2FF]/15 px-3 py-1.5 text-[11px] font-semibold text-[var(--hig-cyan)] hover:bg-[#64D2FF]/25"
                    >
                      <FileJson className="h-3.5 w-3.5" />
                      <span>{isEn ? "View tileset.json (GCS)" : "Ver tileset.json (GCS)"}</span>
                    </a>
                  )}
                </div>
                <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2">
                  {[
                    {
                      label: "OGC API - Features",
                      path: data.ogc_endpoints?.features || "/ogc/collections",
                      desc: isEn ? "18 paginated GeoJSON vector collections" : "18 colecciones vectoriales GeoJSON paginadas",
                    },
                    {
                      label: "OGC API - Tiles (MVT)",
                      path: data.ogc_endpoints?.tiles_mvt || "/ogc/collections/{collection_id}/tiles/WebMercatorQuad/{z}/{y}/{x}.mvt",
                      desc: isEn ? "Mapbox Vector Tile binary tiles" : "Teselas vectoriales binarias Mapbox Vector Tile",
                    },
                    {
                      label: "OGC API - Processes",
                      path: data.ogc_endpoints?.processes || "/ogc/processes",
                      desc: isEn ? "Sync/async 2050 simulation & Goal-Gap" : "Simulación 2050 y Goal-Gap síncrono/asíncrono",
                    },
                    {
                      label: "OGC API - Records",
                      path: data.ogc_endpoints?.records || "/ogc/collections/records/items",
                      desc: isEn ? "Interoperable ISO 19115 + SPDX catalog" : "Catálogo ISO 19115 + SPDX interoperable",
                    },
                    {
                      label: "OGC SensorThings v1.1",
                      path: data.ogc_endpoints?.sensorthings || "/FROST-Server/v1.1/Things",
                      desc: isEn ? "Environmental, hydrologic & power IoT stations" : "Entidades IoT ambientales, hidrológicas y red eléctrica",
                    },
                    {
                      label: "OGC 3D Tiles 1.1 Info",
                      path: "/api/twin/3dtiles/info",
                      desc: "EXT_mesh_features + EXT_structural_metadata (.glb)",
                    },
                  ].map((ep) => (
                    <div key={ep.label} className="rounded-xl bg-[var(--hig-pill-bg)] p-3 space-y-1">
                      <p className="font-semibold text-[11px] text-[var(--hig-cyan)]">{ep.label}</p>
                      <p className="font-mono-num text-[9.5px] text-[var(--hig-ink)] break-all">{ep.path}</p>
                      <p className="text-[10px] text-[var(--hig-ink-3)]">{ep.desc}</p>
                    </div>
                  ))}
                </div>
              </div>
                </>
              )}
            </>
          ) : (
            <p className="text-[var(--hig-ink-3)]">
              {isEn ? "Loading architecture catalog..." : "Cargando catálogo arquitectónico..."}
            </p>
          )}
        </div>
      </div>
    </div>
  );
};
