import React, { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  Bot,
  ChevronDown,
  ExternalLink,
  Map,
  Maximize2,
  Minimize2,
  Navigation,
  RotateCcw,
  Send,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { TwinAPI } from "../api/client";
import type {
  CameraPreset,
  ChatAssessmentContract,
  ChatCitation,
  ChatMapAction,
  CitedLocation,
} from "../types/twin";

interface Props {
  open: boolean;
  onClose: () => void;
  scopeId: string;
  scenarioName: string;
  language?: "es" | "en";
  leftSidebarOpen?: boolean;
  activeAnalysisId?: string | null;
  selectedFeatureContext?: Record<string, unknown> | null;
  selectedFeatureLabel?: string | null;
  onFlyTo: (cam: CameraPreset) => void;
  onApplyMapAction?: (action: ChatMapAction) => void;
  onClearMapHighlight?: () => void;
}

interface ChatMsg {
  role: "user" | "assistant";
  text: string;
  flyTo?: CameraPreset | null;
  mapAction?: ChatMapAction | null;
  citedLocations?: CitedLocation[];
  lineage?: string[];
  engineMode?: string;
  citations?: ChatCitation[];
  uncertaintyNote?: string | null;
  verificationStatus?: string;
  verificationBadge?: string;
  assessment?: ChatAssessmentContract;
}

const WELCOME_TEXT: Record<"es" | "en", string> = {
  en: "I am the **BCS2050 AI Territorial Strategist**. Ask me in plain language to visualize layers directly on the 3D map — e.g. \"Compare La Paz and Los Cabos: which has worse clinic access?\", water stress, storm surge risk, or infill capacity.",
  es: "Soy el **Estratega Territorial IA BCS 2050**. Pídeme en lenguaje natural que visualice capas en el mapa 3D o compare municipios — p. ej. \"Compara La Paz y Los Cabos: ¿cuál tiene peor acceso a clínicas?\", marea de tormenta, déficit hídrico o vivienda infill.",
};

const QUICK_PROMPTS: Record<"es" | "en", string[]> = {
  es: [
    "Compara La Paz y Los Cabos: ¿cuál tiene peor acceso a clínicas?",
    "¿Qué colonias tienen mayor exposición a marea de tormenta <6m?",
    "Prueba el ciclo hídrico de Singapur en Los Cabos con datos reales",
    "Optimiza el mejor escenario viable a 2050 para Loreto",
    "Muestra la malla hexagonal Uber H3 solar en La Paz",
    "Muéstrame las zonas con estrés hídrico",
    "¿Dónde están las áreas naturales protegidas?",
    "Muestra los mejores AGEBs para vivienda infill en La Paz",
  ],
  en: [
    "Test Singapore water loop in Los Cabos limited by real data",
    "Optimize feasible 2050 scenario for Loreto",
    "Show the Uber H3 hexagonal grid of rooftop solar in La Paz",
    "Show me the water stressed areas",
    "Where is the land protected?",
    "Show flood & hurricane risk in Los Cabos",
    "Show top 2050 infill housing in La Paz",
    "Show live air and marine traffic",
  ],
};

function sanitizeAnswerText(text: string): string {
  return text
    .replace(/\bCRITICO_SOBREPASADO\b/g, "Critical Overdraft")
    .replace(/\bSOBREPASADO\b/g, "Over Capacity")
    .replace(/\bCONDICIONADO\b/g, "Constrained");
}

function renderInlineMarkdown(text: string): React.ReactNode[] {
  const cleanText = sanitizeAnswerText(text);
  const tokens = cleanText.split(
    /(\*\*(?:[^*]|\*(?!\*))+\*\*|\*[^*\n]+\*|`[^`]+`|\[(?:OFFICIAL|OFICIAL|MODELED|MODELADO)\])/g,
  );
  return tokens.map((tok, idx) => {
    if (!tok) return null;
    if (tok === "[OFFICIAL]" || tok === "[OFICIAL]") {
      return (
        <span
          key={idx}
          className="mx-0.5 inline-flex items-center rounded-full bg-[#30D158]/18 px-1.5 py-0.2 font-mono-num text-[9.5px] font-semibold text-[var(--hig-green)]"
        >
          {tok.slice(1, -1)}
        </span>
      );
    }
    if (tok === "[MODELED]" || tok === "[MODELADO]") {
      return (
        <span
          key={idx}
          className="mx-0.5 inline-flex items-center rounded-full bg-[#FF9F0A]/18 px-1.5 py-0.2 font-mono-num text-[9.5px] font-semibold text-[var(--hig-amber)]"
        >
          {tok.slice(1, -1)}
        </span>
      );
    }
    if (tok.startsWith("**") && tok.endsWith("**") && tok.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-[var(--hig-ink)]">
          {renderInlineMarkdown(tok.slice(2, -2))}
        </strong>
      );
    }
    if (tok.startsWith("*") && tok.endsWith("*") && tok.length > 2) {
      return (
        <em key={idx} className="italic text-[var(--hig-ink)]">
          {tok.slice(1, -1)}
        </em>
      );
    }
    if (tok.startsWith("`") && tok.endsWith("`") && tok.length > 2) {
      return (
        <code
          key={idx}
          className="rounded bg-[var(--hig-pill-bg)] px-1.5 py-0.2 font-mono-num text-[10.5px] text-[var(--hig-accent)]"
        >
          {tok.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={idx}>{tok}</React.Fragment>;
  });
}

function renderMarkdownBlocks(markdown: string): React.ReactNode {
  const lines = markdown.split(/\r?\n/);
  const elements: React.ReactNode[] = [];
  let bulletBuffer: string[] = [];
  let orderedBuffer: string[] = [];
  let tableBuffer: string[] = [];

  const flushBullets = (keyPrefix: string) => {
    if (bulletBuffer.length === 0) return;
    elements.push(
      <ul key={`${keyPrefix}-ul`} className="space-y-1 pl-4 list-disc">
        {bulletBuffer.map((item, idx) => (
          <li key={idx} className="leading-relaxed">
            {renderInlineMarkdown(item)}
          </li>
        ))}
      </ul>,
    );
    bulletBuffer = [];
  };

  const flushOrdered = (keyPrefix: string) => {
    if (orderedBuffer.length === 0) return;
    elements.push(
      <ol key={`${keyPrefix}-ol`} className="space-y-1 pl-4 list-decimal">
        {orderedBuffer.map((item, idx) => (
          <li key={idx} className="leading-relaxed">
            {renderInlineMarkdown(item)}
          </li>
        ))}
      </ol>,
    );
    orderedBuffer = [];
  };

  const flushTable = (keyPrefix: string) => {
    if (tableBuffer.length === 0) return;
    const parseRow = (row: string) =>
      row
        .replace(/^\|/, "")
        .replace(/\|$/, "")
        .split("|")
        .map((c) => c.trim());
    const rows = tableBuffer.map(parseRow);
    const hasSep =
      rows.length >= 2 && rows[1].every((c) => /^:?-{2,}:?$/.test(c));
    const headerRow = hasSep ? rows[0] : null;
    const bodyRows = hasSep ? rows.slice(2) : rows;
    elements.push(
      <div key={`${keyPrefix}-tbl`} className="my-1.5 overflow-x-auto rounded-lg border border-[var(--hig-border)]">
        <table className="w-full text-left text-[10.5px] border-collapse">
          {headerRow && (
            <thead className="bg-[var(--hig-pill-bg)] border-b border-[var(--hig-border)]">
              <tr>
                {headerRow.map((h, ci) => (
                  <th key={ci} className="px-2 py-1 font-semibold text-[var(--hig-ink)] whitespace-nowrap">
                    {renderInlineMarkdown(h)}
                  </th>
                ))}
              </tr>
            </thead>
          )}
          <tbody className="divide-y divide-[var(--hig-divider)]">
            {bodyRows.map((r, ri) => (
              <tr key={ri}>
                {r.map((cell, ci) => (
                  <td key={ci} className="px-2 py-1 text-[var(--hig-ink-2)]">
                    {renderInlineMarkdown(cell)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>,
    );
    tableBuffer = [];
  };

  const flushAll = (keyPrefix: string) => {
    flushBullets(keyPrefix);
    flushOrdered(keyPrefix);
    flushTable(keyPrefix);
  };

  lines.forEach((rawLine, idx) => {
    const trimmed = rawLine.trim();
    if (!trimmed) {
      flushAll(`b-${idx}`);
      return;
    }
    if (trimmed.startsWith("|") && trimmed.includes("|", 1)) {
      flushBullets(`t-${idx}`);
      flushOrdered(`t-${idx}`);
      tableBuffer.push(trimmed);
      return;
    }
    flushTable(`nt-${idx}`);

    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      flushAll(`hr-${idx}`);
      elements.push(<hr key={`hr-${idx}`} className="my-1 border-[var(--hig-divider)]" />);
      return;
    }

    const headingMatch = trimmed.match(/^(#{1,4})\s*(.+)$/);
    if (headingMatch) {
      flushAll(`h-${idx}`);
      const level = headingMatch[1].length;
      const content = headingMatch[2];
      elements.push(
        <p
          key={`hd-${idx}`}
          className={`${level <= 2 ? "text-[12.5px]" : "text-[11.5px]"} font-bold text-[var(--hig-ink)] pt-1`}
        >
          {renderInlineMarkdown(content)}
        </p>,
      );
      return;
    }
    if (/^[-*•]\s+/.test(trimmed)) {
      flushOrdered(`bo-${idx}`);
      bulletBuffer.push(trimmed.replace(/^[-*•]\s+/, ""));
      return;
    }
    const numMatch = trimmed.match(/^\d+\.\s+(.+)$/);
    if (numMatch) {
      flushBullets(`nb-${idx}`);
      orderedBuffer.push(numMatch[1]);
      return;
    }
    flushAll(`p-${idx}`);
    elements.push(
      <p key={`p-${idx}`} className="leading-relaxed">
        {renderInlineMarkdown(trimmed)}
      </p>,
    );
  });
  flushAll("end");
  return <div className="space-y-1.5">{elements}</div>;
}

export const StrategistChatDrawer: React.FC<Props> = ({
  open,
  onClose,
  scopeId,
  scenarioName,
  language = "es",
  leftSidebarOpen = false,
  activeAnalysisId = null,
  selectedFeatureContext = null,
  selectedFeatureLabel = null,
  onFlyTo,
  onApplyMapAction,
  onClearMapHighlight,
}) => {
  const isEn = language === "en";
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [expandedSources, setExpandedSources] = useState<Record<number, boolean>>({});
  const [statusLabel, setStatusLabel] = useState<string>("");
  const messagesScrollRef = useRef<HTMLDivElement | null>(null);
  const streamAbortRef = useRef<AbortController | null>(null);
  const [messages, setMessages] = useState<ChatMsg[]>([
    {
      role: "assistant",
      text: WELCOME_TEXT[language],
      lineage: ["Vertex AI Gemini", "Aino Spatial AI", "BigQuery RAG"],
    },
  ]);

  useEffect(() => {
    setMessages((prev) => {
      if (prev.length === 1 && prev[0].role === "assistant") {
        return [{ ...prev[0], text: WELCOME_TEXT[language] }];
      }
      return prev;
    });
  }, [language]);

  useEffect(() => {
    if (!open) return;
    messagesScrollRef.current?.scrollTo({ top: messagesScrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, loading, open]);

  if (!open) return null;

  const handleResetChat = () => {
    setMessages([
      {
        role: "assistant",
        text: WELCOME_TEXT[language],
        lineage: ["Vertex AI Gemini", "Aino Spatial AI", "BigQuery RAG"],
      },
    ]);
    setExpandedSources({});
    onClearMapHighlight?.();
  };

  const sendQuery = async (q: string) => {
    const trimmed = q.trim();
    if (!trimmed || loading) return;
    streamAbortRef.current?.abort();
    const ctrl = new AbortController();
    streamAbortRef.current = ctrl;

    setMessages((prev) => [
      ...prev,
      { role: "user", text: trimmed },
      { role: "assistant", text: "" },
    ]);
    setInput("");
    setLoading(true);
    setStatusLabel(
      isEn ? "Detecting query language & intent…" : "Detectando idioma e intención territorial…",
    );

    let layerAppliedInStream = false;
    try {
      const res = await TwinAPI.streamChat(
        {
          query: trimmed,
          scope_id: scopeId,
          scenario_name: scenarioName,
          language,
          active_analysis_id: activeAnalysisId,
          selected_feature_context: selectedFeatureContext,
        },
        {
          onStatus: (_step, label, etaSeconds) =>
            setStatusLabel(
              etaSeconds
                ? `${label} (~${etaSeconds} s)`
                : label,
            ),
          onLayerAction: (ma) => {
            if (ma) {
              layerAppliedInStream = true;
              onApplyMapAction?.(ma);
            }
          },
          onDelta: (_chunk, accumulated) => {
            setMessages((prev) => {
              const next = [...prev];
              const lastIdx = next.length - 1;
              if (lastIdx >= 0 && next[lastIdx].role === "assistant") {
                next[lastIdx] = { ...next[lastIdx], text: accumulated };
              }
              return next;
            });
          },
        },
        ctrl.signal,
      );
      if (!layerAppliedInStream) {
        if (res.map_action && res.map_action.intent !== "none") {
          onApplyMapAction?.(res.map_action);
        } else if (res.map_action && res.map_action.intent === "none") {
          onClearMapHighlight?.();
        } else if (res.fly_to) {
          onFlyTo(res.fly_to);
        }
      }
      setMessages((prev) => {
        const next = [...prev];
        const lastIdx = next.length - 1;
        const citedList = res.cited_locations || res.map_action?.cited_locations || [];
        const finalMsg: ChatMsg = {
          role: "assistant",
          text: res.answer_markdown,
          flyTo: res.fly_to,
          mapAction: res.map_action && res.map_action.intent !== "none" ? res.map_action : null,
          citedLocations: citedList,
          lineage: res.lineage,
          engineMode: res.engine_mode,
          citations: res.citations,
          uncertaintyNote: res.uncertainty_note,
          verificationStatus: res.verification_status,
          verificationBadge: res.verification_badge,
          assessment: res.assessment,
        };
        if (lastIdx >= 0 && next[lastIdx].role === "assistant") {
          next[lastIdx] = finalMsg;
        } else {
          next.push(finalMsg);
        }
        return next;
      });
    } catch (err) {
      if ((err as { name?: string })?.name === "AbortError") return;
      setMessages((prev) => {
        const next = [...prev];
        const lastIdx = next.length - 1;
        const errMsg: ChatMsg = {
          role: "assistant",
          text: `${isEn ? "Error querying territorial engine" : "Error al consultar motor territorial"}: ${(err as Error).message}`,
        };
        if (lastIdx >= 0 && next[lastIdx].role === "assistant" && !next[lastIdx].text) {
          next[lastIdx] = errMsg;
        } else {
          next.push(errMsg);
        }
        return next;
      });
    } finally {
      setLoading(false);
      setStatusLabel("");
    }
  };

  return (
    <div
      role="dialog"
      aria-label={isEn ? "AI Territorial Strategist" : "Estratega Territorial IA"}
      className={`hig-glass-popover pointer-events-auto absolute bottom-16 z-30 flex ${
        expanded ? "h-[min(78vh,740px)] w-[min(860px,92vw)]" : "h-[500px] w-[400px]"
      } max-w-[94vw] max-sm:inset-x-2.5 max-sm:bottom-16 max-sm:w-auto max-sm:h-[68vh] flex-col rounded-[24px] overflow-hidden transition-all ${
        leftSidebarOpen ? "left-4 xl:left-[324px]" : "left-4"
      }`}
    >
      {/* Apple Messages Header */}
      <div className="flex items-center justify-between border-b border-[var(--hig-divider)] px-4 py-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="ios-ai-pill flex h-8 w-8 shrink-0 items-center justify-center rounded-full">
            <Bot className="h-4 w-4 text-[var(--hig-cyan)]" />
          </div>
          <div className="min-w-0">
            <p className="text-[13px] font-semibold tracking-tight text-[var(--hig-ink)] truncate">
              {isEn ? "AI Strategist · BCS2050" : "Estratega IA · BCS2050"}
            </p>
            <p className="text-[10.5px] text-[var(--hig-ink-2)] truncate">
              {selectedFeatureLabel
                ? `${isEn ? "Context:" : "Selección:"} ${selectedFeatureLabel}`
                : activeAnalysisId
                  ? `${isEn ? "Scenario run" : "Corrida"} ${activeAnalysisId}`
                  : isEn
                    ? "Prompt-to-Map · Vertex AI & BigQuery"
                    : "Mapa por Lenguaje Natural · Vertex AI"}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={() => setExpanded((e) => !e)}
            aria-label={expanded ? (isEn ? "Compact chat width" : "Compactar panel") : (isEn ? "Expand analysis view" : "Ampliar análisis")}
            title={expanded ? (isEn ? "Compact view" : "Compactar") : (isEn ? "Expand analysis" : "Ampliar análisis")}
            className="hidden sm:flex h-8 items-center gap-1 rounded-full bg-[var(--hig-pill-bg)] px-2.5 text-[10.5px] font-semibold text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)] transition-colors cursor-pointer"
          >
            {expanded ? <Minimize2 className="h-3 w-3" /> : <Maximize2 className="h-3 w-3" />}
            <span>{expanded ? (isEn ? "Compact" : "Compactar") : (isEn ? "Expand" : "Ampliar análisis")}</span>
          </button>
          <button
            type="button"
            onClick={handleResetChat}
            aria-label={isEn ? "Reset conversation" : "Reiniciar conversación"}
            title={isEn ? "New Conversation" : "Nueva conversación"}
            className="flex h-8 w-8 max-sm:h-11 max-sm:w-11 items-center justify-center rounded-full bg-[var(--hig-pill-bg)] text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)] transition-colors cursor-pointer"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label={isEn ? "Close AI Strategist" : "Cerrar Estratega IA"}
            className="flex h-8 w-8 max-sm:h-11 max-sm:w-11 items-center justify-center rounded-full bg-[var(--hig-pill-bg)] text-[var(--hig-ink-2)] hover:text-[var(--hig-ink)] transition-colors cursor-pointer"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </div>

      {/* Quick Prompts (Clean Wrap on Mobile/Compact) */}
      <div className="flex flex-wrap sm:flex-nowrap gap-1.5 sm:overflow-x-auto border-b border-[var(--hig-divider)] px-3.5 py-2 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {QUICK_PROMPTS[language].map((qp) => (
          <button
            key={qp}
            type="button"
            onClick={() => sendQuery(qp)}
            className="ios-pill shrink-0 max-sm:max-w-full max-sm:text-left px-3 py-1.5 max-sm:min-h-[36px] text-[10.5px] font-medium text-[var(--hig-accent)] cursor-pointer"
          >
            {qp}
          </button>
        ))}
      </div>

      {/* iMessage Bubbles */}
      <div ref={messagesScrollRef} className="twin-scroll hig-scroll-fade flex-1 overflow-y-auto p-3.5 space-y-3">
        {messages.map((m, i) => (
          <div
            key={i}
            className={`px-3.5 py-2.5 text-[12px] ${
              m.role === "user"
                ? "ml-auto w-fit max-w-[82%] rounded-2xl rounded-br-sm bg-[var(--hig-accent)] text-white shadow-sm"
                : "hig-content-group mr-3 rounded-2xl rounded-bl-sm text-[var(--hig-ink)]"
            }`}
          >
            {/* Scoped Verification Pill (TR07 — never global "Verificado" on unresolved conflicts) */}
            {m.role === "assistant" && (m.verificationBadge || m.engineMode) && (
              <div className="mb-1.5 flex flex-wrap items-center gap-1.5">
                {m.verificationStatus === "unresolved_conflict_review_required" ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#FF9F0A]/15 px-2 py-0.5 text-[9.5px] font-semibold text-[var(--hig-amber)]">
                    <AlertTriangle className="h-3 w-3" />
                    <span>{m.verificationBadge}</span>
                  </span>
                ) : m.verificationStatus === "synthetic_user_assumptions" ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#64D2FF]/15 px-2 py-0.5 text-[9.5px] font-semibold text-[var(--hig-cyan)]">
                    <Sparkles className="h-3 w-3" />
                    <span>{m.verificationBadge}</span>
                  </span>
                ) : m.engineMode === "vertex_gemini_grounded" ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#30D158]/15 px-2 py-0.5 text-[9.5px] font-semibold text-[var(--hig-green)]">
                    <ShieldCheck className="h-3 w-3" />
                    <span>{m.verificationBadge || (isEn ? "LLM Synthesis + Cited Sources" : "Síntesis IA + Fuentes Citadas")}</span>
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#FF9F0A]/15 px-2 py-0.5 text-[9.5px] font-semibold text-[var(--hig-amber)]">
                    <Sparkles className="h-3 w-3" />
                    <span>{m.verificationBadge || (isEn ? "Deterministic Baseline" : "Línea Base Determinista")}</span>
                  </span>
                )}
              </div>
            )}

            {m.role === "assistant" ? renderMarkdownBlocks(m.text) : <div className="leading-relaxed">{m.text}</div>}

            {m.mapAction ? (
              <div className="mt-2.5 rounded-xl bg-[#0A84FF]/10 border border-[var(--hig-accent)]/25 p-2.5 space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-[10.5px] font-semibold text-[var(--hig-accent)]">
                    <Sparkles className="h-3 w-3 shrink-0" />
                    <span>{isEn ? "Visualized on 3D Map" : "Visualizado en Mapa 3D"}</span>
                  </span>
                  <span className="font-mono-num rounded-full bg-[var(--hig-pill-bg)] px-2 py-0.5 text-[9.5px] font-semibold text-[var(--hig-ink)]">
                    {m.mapAction.matched_count}
                  </span>
                </div>
                <p className="text-[11px] font-medium text-[var(--hig-ink)]">{m.mapAction.title}</p>
                {m.mapAction.legend && m.mapAction.legend.length > 0 && (
                  <div className="flex flex-wrap gap-2 pt-0.5">
                    {m.mapAction.legend.map((lg) => (
                      <span key={lg.label} className="inline-flex items-center gap-1 text-[9.5px] text-[var(--hig-ink-2)]">
                        <span className="h-2 w-2 rounded-full shrink-0" style={{ backgroundColor: lg.color }} />
                        <span>{lg.label}</span>
                      </span>
                    ))}
                  </div>
                )}
                <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                  <button
                    type="button"
                    onClick={() => onApplyMapAction?.(m.mapAction!)}
                    className="inline-flex items-center gap-1.5 rounded-full bg-[var(--hig-accent)] px-3 py-1 text-[10px] font-semibold text-white hover:bg-[var(--hig-accent-hover)] transition-colors cursor-pointer"
                  >
                    <Map className="h-3 w-3" />
                    <span>{isEn ? "Focus layer on Map" : "Enfocar capa en Mapa"}</span>
                  </button>
                  {(m.citedLocations || m.mapAction.cited_locations || []).slice(0, 5).map((loc) => (
                    <button
                      key={loc.id}
                      type="button"
                      onClick={() =>
                        onFlyTo({
                          lon: loc.lon,
                          lat: loc.lat,
                          zoom: loc.zoom ?? 13.8,
                          pitch: 54,
                          bearing: -14,
                        })
                      }
                      title={loc.detail || loc.label}
                      className="inline-flex items-center gap-1 rounded-full bg-[var(--hig-pill-bg)] hover:bg-[var(--hig-pill-hover)] border border-[var(--hig-border)] px-2.5 py-1 text-[9.5px] font-semibold text-[var(--hig-ink)] cursor-pointer"
                    >
                      <Navigation className="h-2.5 w-2.5 text-[var(--hig-accent)] shrink-0" />
                      <span className="truncate max-w-[140px]">
                        {isEn ? "Focus:" : "Enfocar:"} {loc.label}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            ) : m.flyTo ? (
              <button
                type="button"
                onClick={() => onFlyTo(m.flyTo!)}
                className="mt-2 flex items-center gap-1.5 rounded-full bg-[#30D158]/20 px-3 py-1 text-[10.5px] font-semibold text-[var(--hig-green)] hover:bg-[#30D158]/30 transition-colors cursor-pointer"
              >
                <Navigation className="h-3 w-3" />
                <span>{isEn ? "Fly to site in 3D" : "Volar al sitio en 3D"}</span>
              </button>
            ) : null}

            {/* Clean Collapsible Cited Sources */}
            {m.citations && m.citations.length > 0 && (
              <div className="mt-2 rounded-xl bg-[var(--hig-pill-bg)] border border-[var(--hig-divider)] overflow-hidden">
                <button
                  type="button"
                  onClick={() => setExpandedSources((prev) => ({ ...prev, [i]: !prev[i] }))}
                  className="flex w-full items-center justify-between px-2.5 py-1.5 text-[10px] font-semibold text-[var(--hig-cyan)] hover:bg-[var(--hig-pill-hover)] cursor-pointer"
                >
                  <span className="flex items-center gap-1.5">
                    <BookOpen className="h-3 w-3" />
                    <span>
                      {isEn ? `Sources & Citations (${m.citations.length})` : `Fuentes Citadas (${m.citations.length})`}
                    </span>
                  </span>
                  <ChevronDown
                    className={`h-3 w-3 transition-transform ${expandedSources[i] ? "rotate-180" : ""}`}
                    aria-hidden="true"
                  />
                </button>
                {expandedSources[i] && (
                  <div className="space-y-1.5 border-t border-[var(--hig-divider)] p-2.5">
                    {m.citations.slice(0, 5).map((cit, idx) => (
                      <div key={`${cit.doc_id}-${idx}`} className="text-[10px] text-[var(--hig-ink-2)]">
                        <div className="flex items-center justify-between gap-2">
                          <p className="font-semibold text-[var(--hig-ink)] truncate">
                            {cit.display_title || cit.doc_id}
                            {cit.page_or_section ? (
                              <span className="font-normal text-[var(--hig-ink-3)]"> · {cit.page_or_section}</span>
                            ) : null}
                          </p>
                          {cit.source_uri && (
                            <a
                              href={cit.source_uri}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex shrink-0 items-center gap-0.5 text-[9.5px] font-semibold text-[var(--hig-accent)] hover:underline"
                            >
                              <ExternalLink className="h-2.5 w-2.5" />
                              <span>{isEn ? "Source" : "Fuente"}</span>
                            </a>
                          )}
                        </div>
                        {cit.excerpt && (
                          <p className="mt-0.5 line-clamp-2 text-[9.5px] text-[var(--hig-ink-3)]">{cit.excerpt}</p>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Uncertainty / Scope Note */}
            {m.uncertaintyNote && (
              <div className="mt-2 flex items-start gap-1.5 rounded-xl bg-[#FF9F0A]/12 px-2.5 py-1.5 text-[9.5px] text-[var(--hig-amber)]">
                <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
                <span>{m.uncertaintyNote}</span>
              </div>
            )}
          </div>
        ))}
        {loading && (
          <p className="px-2 text-[11px] font-medium text-[var(--hig-cyan)] animate-pulse">
            {statusLabel ||
              (isEn
                ? "Querying Vertex AI Gemini + BigQuery Spatial Engine..."
                : "Consultando Vertex AI Gemini + Motor Espacial BigQuery...")}
          </p>
        )}
      </div>

      {/* iMessage Pill Composer */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendQuery(input);
        }}
        className="flex items-center gap-2 border-t border-[var(--hig-divider)] p-3"
      >
        <input
          type="text"
          aria-label={isEn ? "Ask a territorial question" : "Escribir consulta territorial"}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={isEn ? "Ask BCS2050..." : "Consulta territorial BCS2050..."}
          className="ios-input min-h-[40px] flex-1 rounded-full px-4 py-2 text-[12px] placeholder:text-[var(--hig-ink-3)]"
        />
        <button
          type="submit"
          disabled={loading}
          aria-label={isEn ? "Send question" : "Enviar consulta"}
          className="flex h-9 w-9 max-sm:h-11 max-sm:w-11 shrink-0 items-center justify-center rounded-full bg-[var(--hig-accent)] hover:bg-[var(--hig-accent-hover)] text-white disabled:opacity-50 transition-colors cursor-pointer"
        >
          <Send className="h-3.5 w-3.5" />
        </button>
      </form>
    </div>
  );
};
