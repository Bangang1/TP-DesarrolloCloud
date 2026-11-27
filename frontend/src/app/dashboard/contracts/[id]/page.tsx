"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import { getContract } from "@/lib/api";

type Severity = "high" | "medium" | "low";

type Risk = {
  clause: string;
  description: string;
  severity: Severity;
  quote?: string;
  recommendation?: string;
};

type Analysis = {
  summary: string;
  parties: string[];
  key_dates: { type: string; date: string; description?: string }[];
  risks: Risk[];
};

type ContractDetail = {
  id: string;
  filename: string;
  status: "pending" | "processing" | "completed" | "error";
  analysis?: Analysis | null;
};

// Semáforo: rojo = crítica, amarillo = importante, verde = leve
const RISK_COLORS: Record<Severity, { label: string; plural: string; bg: string; border: string; text: string }> = {
  high:   { label: "Crítica",    plural: "críticas",    bg: "rgba(239,68,68,0.12)",  border: "rgba(239,68,68,0.3)",  text: "#ef4444" },
  medium: { label: "Importante", plural: "importantes", bg: "rgba(245,158,11,0.12)", border: "rgba(245,158,11,0.3)", text: "#f59e0b" },
  low:    { label: "Leve",       plural: "leves",       bg: "rgba(34,197,94,0.08)",  border: "rgba(34,197,94,0.2)",  text: "#22c55e" },
};
const SEVERITY_ORDER: Severity[] = ["high", "medium", "low"];

const MENSAJE_MANTENIMIENTO = "En mantenimiento, vuelva pronto.";
const POLL_MS = 4000;

const card = { background: "#111827", border: "1px solid rgba(255,255,255,0.07)", borderRadius: "12px" };
const label = { fontSize: "0.6rem", fontWeight: 700, color: "#64748b", textTransform: "uppercase" as const, letterSpacing: "0.06em", marginBottom: "6px" };

function Spinner({ size = 22 }: { size?: number }) {
  return (
    <div style={{ width: size, height: size, border: "2px solid #14b8a6", borderTopColor: "transparent", borderRadius: "50%", animation: "spin 0.7s linear infinite", flexShrink: 0 }} />
  );
}

export default function AnalysisPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [contract, setContract] = useState<ContractDetail | null>(null);
  const [loading, setLoading]   = useState(true);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let cancelled = false;

    async function load() {
      try {
        const data: ContractDetail = await getContract(id);
        if (cancelled) return;
        setContract(data);
        // Mientras n8n analiza, se vuelve a consultar hasta que termine.
        if (data.status === "pending" || data.status === "processing") timer = setTimeout(load, POLL_MS);
      } catch {
        // Sin contrato se muestra el aviso de "no encontrado"
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();

    return () => { cancelled = true; clearTimeout(timer); };
  }, [id]);

  if (loading) return (
    <div style={{ display: "flex", alignItems: "center", justifyContent: "center", height: "60vh", color: "#64748b", gap: "12px" }}>
      <Spinner /> Cargando análisis…
    </div>
  );

  if (!contract) return (
    <div style={{ ...card, padding: "24px", color: "#94a3b8", fontSize: "0.85rem" }}>
      No encontramos este contrato. <Link href="/dashboard/contracts" style={{ color: "#2dd4bf" }}>Volver al listado</Link>
    </div>
  );

  const analysis  = contract.analysis;
  const risks     = [...(analysis?.risks ?? [])].sort(
    (a, b) => SEVERITY_ORDER.indexOf(a.severity) - SEVERITY_ORDER.indexOf(b.severity)
  );
  const counts    = Object.fromEntries(SEVERITY_ORDER.map((s) => [s, risks.filter((r) => r.severity === s).length])) as Record<Severity, number>;
  const overall: Severity = counts.high > 0 ? "high" : counts.medium > 0 ? "medium" : "low";
  const analyzing = contract.status === "pending" || contract.status === "processing";
  const maintenance = analysis?.summary === MENSAJE_MANTENIMIENTO;

  return (
    <div className="fade-in">
      {/* Breadcrumb */}
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "16px" }}>
        <div className="breadcrumb">
          <span>Plataforma</span><span className="breadcrumb-sep">/</span>
          <span className="breadcrumb-current">Entorno de Auditoría</span>
        </div>
        <span className="proto-tag">Prototipo Académico</span>
      </div>

      {/* Auditoria badge */}
      <div style={{ display: "flex", alignItems: "center", gap: "10px", marginBottom: "10px" }}>
        <span style={{
          fontSize: "0.65rem", fontWeight: 700, padding: "3px 8px", borderRadius: "4px",
          background: "rgba(255,255,255,0.05)", color: "#64748b", border: "1px solid rgba(255,255,255,0.08)",
        }}>
          AUDITORÍA #{id.slice(-4).toUpperCase()}
        </span>
        {counts.high > 0 && (
          <span style={{
            fontSize: "0.65rem", fontWeight: 700, padding: "3px 8px", borderRadius: "4px",
            background: RISK_COLORS.high.bg, color: RISK_COLORS.high.text, border: `1px solid ${RISK_COLORS.high.border}`,
          }}>
            ● Riesgo General: ALTO
          </span>
        )}
      </div>

      {/* Title + actions */}
      <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: "16px", marginBottom: "16px" }}>
        <div>
          <h1 style={{ fontSize: "1.6rem", fontWeight: 800, color: "#e2e8f0" }}>
            {contract.filename.replace(/\.[^.]+$/, "")}
          </h1>
          {analysis && !maintenance && (
            <p style={{ fontSize: "0.72rem", color: "#64748b", marginTop: "4px" }}>
              Analizado con IA (Claude) · {risks.length} cláusulas clasificadas
            </p>
          )}
        </div>
        <div style={{ display: "flex", gap: "8px", flexShrink: 0 }}>
          <button className="btn-sm" onClick={() => window.print()} disabled={!analysis || maintenance}
            title="Imprimir o guardar el dictamen como PDF">📤 Exportar Dictamen</button>
          {analysis && (
            <Link href={`/dashboard/contracts/${id}/chat`} className="btn-teal-sm">
              💬 Preguntar a la IA →
            </Link>
          )}
        </div>
      </div>

      {/* Estados: analizando / error / mantenimiento */}
      {analyzing && (
        <div role="status" style={{ ...card, padding: "20px", display: "flex", alignItems: "center", gap: "12px", color: "#94a3b8", fontSize: "0.85rem" }}>
          <Spinner size={18} />
          Estamos analizando el contrato. Esta página se actualiza sola cuando termine.
        </div>
      )}
      {contract.status === "error" && (
        <div role="alert" style={{ ...card, borderColor: RISK_COLORS.high.border, background: RISK_COLORS.high.bg, padding: "20px" }}>
          <div style={{ fontSize: "0.85rem", fontWeight: 700, color: RISK_COLORS.high.text, marginBottom: "6px" }}>No se pudo analizar el contrato</div>
          <p style={{ fontSize: "0.75rem", color: "#94a3b8", lineHeight: 1.6 }}>
            Revisá que el archivo sea un PDF con texto (no un escaneo) o un DOCX válido, y volvé a subirlo.
          </p>
        </div>
      )}
      {maintenance && (
        <div role="status" style={{ ...card, borderColor: RISK_COLORS.medium.border, background: RISK_COLORS.medium.bg, padding: "20px" }}>
          <div style={{ fontSize: "0.85rem", fontWeight: 700, color: RISK_COLORS.medium.text, marginBottom: "6px" }}>{MENSAJE_MANTENIMIENTO}</div>
          <p style={{ fontSize: "0.75rem", color: "#94a3b8", lineHeight: 1.6 }}>
            El contrato se subió bien, pero el análisis con IA no está disponible en este momento.
          </p>
        </div>
      )}

      {analysis && !maintenance && (
        <>
          {/* Ficha Resumen */}
          <div style={{ ...card, padding: "18px 20px", marginBottom: "20px" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "8px", fontSize: "0.8rem", fontWeight: 600, color: "#e2e8f0", marginBottom: "10px" }}>
              📋 Ficha Resumen del Instrumento
            </div>
            <p style={{ fontSize: "0.78rem", color: "#94a3b8", lineHeight: 1.6, marginBottom: "16px" }}>{analysis.summary}</p>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: "16px" }}>
              <div>
                <div style={label}>Partes involucradas</div>
                <div style={{ fontSize: "0.78rem", fontWeight: 600, color: "#e2e8f0", lineHeight: 1.4 }}>
                  {analysis.parties.join(" · ") || "—"}
                </div>
              </div>
              <div>
                <div style={label}>Fechas clave</div>
                {analysis.key_dates.length > 0 ? analysis.key_dates.map((d, i) => (
                  <div key={i} style={{ fontSize: "0.75rem", color: "#e2e8f0", lineHeight: 1.5 }}>
                    <span style={{ fontWeight: 600 }}>{d.date}</span>
                    {d.description && <span style={{ color: "#64748b" }}> — {d.description}</span>}
                  </div>
                )) : <div style={{ fontSize: "0.78rem", color: "#e2e8f0" }}>—</div>}
              </div>
              <div>
                <div style={label}>Severidad general</div>
                <div style={{ fontSize: "0.78rem", fontWeight: 600, color: RISK_COLORS[overall].text }}>● {RISK_COLORS[overall].label}</div>
                {overall === "high" && (
                  <div style={{ fontSize: "0.67rem", color: "#64748b", marginTop: "2px" }}>Revisar las cláusulas críticas antes de firmar</div>
                )}
              </div>
            </div>
          </div>

          {/* Semáforo de cláusulas */}
          <div style={{ marginBottom: "20px" }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "6px" }}>
              <h2 style={{ fontSize: "1rem", fontWeight: 700, color: "#e2e8f0" }}>Semáforo de cláusulas</h2>
              <div style={{ display: "flex", gap: "10px", fontSize: "0.7rem" }}>
                {SEVERITY_ORDER.map((s) => (
                  <span key={s} style={{ color: RISK_COLORS[s].text }}>● {counts[s]} {RISK_COLORS[s].plural}</span>
                ))}
              </div>
            </div>
            <p style={{ fontSize: "0.72rem", color: "#64748b", marginBottom: "16px" }}>
              Rojo: no firmar sin negociar. Amarillo: conviene revisar. Verde: sin observaciones.
            </p>

            {risks.length === 0 ? (
              <div style={{ ...card, padding: "20px", color: "#94a3b8", fontSize: "0.8rem" }}>
                El análisis no identificó cláusulas en este documento.
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
                {risks.map((risk, i) => {
                  const rc = RISK_COLORS[risk.severity] ?? RISK_COLORS.medium;
                  return (
                    <div key={i} style={{ ...card, borderLeft: `3px solid ${rc.text}`, overflow: "hidden" }}>
                      {/* Header */}
                      <div style={{
                        display: "flex", alignItems: "center", justifyContent: "space-between", gap: "12px",
                        padding: "12px 16px", borderBottom: "1px solid rgba(255,255,255,0.05)",
                      }}>
                        <div style={{ fontSize: "0.82rem", fontWeight: 700, color: "#e2e8f0" }}>{risk.clause}</div>
                        <span style={{
                          fontSize: "0.65rem", fontWeight: 700, padding: "2px 8px", borderRadius: "4px", whiteSpace: "nowrap",
                          background: rc.bg, border: `1px solid ${rc.border}`, color: rc.text,
                        }}>● {rc.label}</span>
                      </div>
                      {/* Body */}
                      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr" }}>
                        <div style={{ padding: "14px 16px", borderRight: "1px solid rgba(255,255,255,0.05)" }}>
                          <div style={label}>Dictamen del modelo</div>
                          <p style={{ fontSize: "0.75rem", color: "#94a3b8", lineHeight: 1.6 }}>{risk.description}</p>
                          {risk.quote && (
                            <blockquote style={{
                              fontSize: "0.7rem", color: "#64748b", lineHeight: 1.5, marginTop: "10px",
                              paddingLeft: "10px", borderLeft: "2px solid rgba(255,255,255,0.1)", fontStyle: "italic",
                            }}>
                              “{risk.quote}”
                            </blockquote>
                          )}
                        </div>
                        <div style={{ padding: "14px 16px" }}>
                          <div style={{ ...label, color: rc.text }}>📍 Recomendación</div>
                          <p style={{ fontSize: "0.75rem", color: "#94a3b8", lineHeight: 1.6, marginBottom: "10px" }}>
                            {risk.recommendation || "Sin observaciones."}
                          </p>
                          {risk.severity !== "low" && (
                            <Link href={`/dashboard/contracts/${id}/chat`}
                              style={{ fontSize: "0.7rem", color: "#2dd4bf", textDecoration: "none" }}>
                              Redactar contrapropuesta con IA →
                            </Link>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* CTA Chat */}
          <div style={{
            ...card, padding: "18px 24px",
            display: "flex", alignItems: "center", justifyContent: "space-between", gap: "16px",
          }}>
            <div style={{ display: "flex", alignItems: "flex-start", gap: "12px" }}>
              <span style={{ fontSize: "18px", marginTop: "2px" }}>💬</span>
              <div>
                <div style={{ fontSize: "0.85rem", fontWeight: 600, color: "#e2e8f0", marginBottom: "3px" }}>
                  ¿Querés consultar detalles específicos o formular contrapropuestas?
                </div>
                <div style={{ fontSize: "0.72rem", color: "#64748b" }}>
                  El asistente tiene cargado el texto completo del contrato y este análisis.
                </div>
              </div>
            </div>
            <Link href={`/dashboard/contracts/${id}/chat`} className="btn-teal-sm" style={{ whiteSpace: "nowrap" }}>
              Ir al Chat con IA →
            </Link>
          </div>
        </>
      )}
    </div>
  );
}
