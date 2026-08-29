"use client";

import { useId, useMemo, useState } from "react";
import { DataTable, EmptyState, SectionHeader } from "@/components/ui";
import { duration } from "@/lib/format";

export type PerformancePeriod = { start_at: number; end_at: number; total_ms: number; member_count?: number; statuses?: Record<string, number> };
type Range = "day" | "week" | "month" | "all";

function dateParts(value: number, timezone?: string) {
  try {
    return Object.fromEntries(new Intl.DateTimeFormat("en-CA", { timeZone: timezone ?? "UTC", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(new Date(value)).filter((p) => p.type !== "literal").map((p) => [p.type, p.value]));
  } catch {
    const date = new Date(value);
    return { year: String(date.getUTCFullYear()), month: String(date.getUTCMonth() + 1).padStart(2, "0"), day: String(date.getUTCDate()).padStart(2, "0"), hour: String(date.getUTCHours()).padStart(2, "0"), minute: String(date.getUTCMinutes()).padStart(2, "0") };
  }
}

function periodText(start: number, end: number, timezone?: string) {
  try {
    const formatter = new Intl.DateTimeFormat("pt-BR", { timeZone: timezone ?? "UTC", day: "2-digit", month: "2-digit" });
    return `${formatter.format(new Date(start))} – ${formatter.format(new Date(Math.max(start, end - 1)))}`;
  } catch { return `${new Date(start).toLocaleDateString("pt-BR")} – ${new Date(Math.max(start, end - 1)).toLocaleDateString("pt-BR")}`; }
}

export function OperationalPerformanceChart({ periods, timezone, title = "Evolução de desempenho operacional", defaultRange = "month", maxPeriods = 32, emptyTitle }: { periods: PerformancePeriod[]; timezone?: string; title?: string; defaultRange?: Range; maxPeriods?: number; emptyTitle?: string }) {
  const [range, setRange] = useState<Range>(defaultRange);
  const [day, setDay] = useState("");
  const [fromTime, setFromTime] = useState("");
  const [toTime, setToTime] = useState("");
  const [activeId, setActiveId] = useState<string | null>(null);
  const [pinnedId, setPinnedId] = useState<string | null>(null);
  const gradientId = useId().replaceAll(":", "");
  const safeTimezone = useMemo(() => { try { new Intl.DateTimeFormat("pt-BR", { timeZone: timezone ?? "UTC" }); return timezone; } catch { return undefined; } }, [timezone]);
  const valid = useMemo(() => periods
    .filter((p) => Number.isFinite(p.start_at) && Number.isFinite(p.end_at) && p.start_at > 0 && p.end_at > p.start_at && Number.isFinite(p.total_ms) && p.total_ms >= 0)
    .map((p) => ({ ...p, id: `${p.start_at}-${p.end_at}`, period: periodText(p.start_at, p.end_at, safeTimezone) }))
    .sort((a, b) => a.start_at - b.start_at), [periods, safeTimezone]);
  const filtered = useMemo(() => {
    if (!valid.length) return [];
    const latest = valid[valid.length - 1].end_at;
    const cutoff = range === "day" && day ? 0 : range === "day" ? latest - 86_400_000 : range === "week" ? latest - 7 * 86_400_000 : range === "month" ? latest - 31 * 86_400_000 : 0;
    const from = fromTime ? Number(fromTime.slice(0, 2)) * 60 + Number(fromTime.slice(3, 5)) : 0;
    const to = toTime ? Number(toTime.slice(0, 2)) * 60 + Number(toTime.slice(3, 5)) : 1_439;
    return valid.filter((p) => {
      if (cutoff && p.end_at <= cutoff) return false;
      const start = dateParts(p.start_at, safeTimezone);
      const end = dateParts(Math.max(p.start_at, p.end_at - 1), safeTimezone);
      if (range === "day" && day && `${start.year}-${start.month}-${start.day}` !== day) return false;
      return Number(start.hour ?? 0) * 60 + Number(start.minute ?? 0) <= to && Number(end.hour ?? 23) * 60 + Number(end.minute ?? 59) >= from;
    }).slice(-Math.max(1, maxPeriods));
  }, [day, fromTime, maxPeriods, range, safeTimezone, toTime, valid]);
  const max = Math.max(1, ...filtered.map((p) => p.total_ms));
  const active = filtered.find((p) => p.id === (pinnedId ?? activeId));
  const plotLeft = 52;
  const plotRight = 735;
  const plotTop = 40;
  const plotBottom = 230;
  const plotWidth = plotRight - plotLeft;
  const x = (index: number) => plotLeft + (filtered.length === 1 ? plotWidth / 2 : index / (filtered.length - 1) * plotWidth);
  const y = (value: number) => plotBottom - value / max * (plotBottom - plotTop);
  const line = filtered.map((period, index) => `${index ? "L" : "M"}${x(index)},${y(period.total_ms)}`).join(" ");
  const labelEvery = Math.max(1, Math.ceil(filtered.length / 7));
  const resolvedEmptyTitle = emptyTitle ?? (title.toLowerCase().includes("semana") ? "Sem fechamentos semanais" : "Sem dados no recorte");
  return <section className="command-section operational-performance-chart" aria-label={title}>
    <SectionHeader index="OP / EVOLUÇÃO" title={title} meta={`${filtered.length} períodos no recorte`} />
    <p className="data-provenance">Fonte: atividade canônica · Fuso: {safeTimezone ?? "UTC (fuso da guild não informado)"}. Valores não são estimados nem distribuídos entre períodos.</p>
    <form className="performance-chart-filters" aria-label="Filtros do gráfico de desempenho" onSubmit={(event) => event.preventDefault()}>
      <label>Período<select aria-label="Selecionar período do gráfico" value={range} onChange={(event) => setRange(event.target.value as Range)}><option value="day">Dia</option><option value="week">Semana</option><option value="month">Mês</option><option value="all">Todo o período</option></select></label>
      {range === "day" && <label>Dia<input aria-label="Selecionar dia" type="date" value={day} onChange={(event) => setDay(event.target.value)} /></label>}
      <label>De<input aria-label="Horário inicial" type="time" value={fromTime} onChange={(event) => setFromTime(event.target.value)} /></label>
      <label>Até<input aria-label="Horário final" type="time" value={toTime} onChange={(event) => setToTime(event.target.value)} /></label>
    </form>
    {range === "day" && !filtered.length && valid.length > 0 && <p className="data-provenance" role="status">A fonte atual só fornece fechamentos semanais; o recorte diário aparecerá quando a série diária canônica estiver disponível.</p>}
    {filtered.length ? <>
      <div className="performance-chart-wrap"><svg viewBox="0 0 760 300" role="img" aria-label={`${title}. Valores completos na tabela abaixo.`}>
        <defs><linearGradient id={gradientId} x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="var(--success)" stopOpacity=".32" /><stop offset="100%" stopColor="var(--success)" stopOpacity="0" /></linearGradient></defs>
        <line x1={plotLeft} y1={plotBottom} x2={plotRight} y2={plotBottom} className="chart-axis" />
        {[0, .25, .5, .75, 1].map((fraction) => <g key={fraction}><line x1={plotLeft} x2={plotRight} y1={plotBottom - fraction * (plotBottom - plotTop)} y2={plotBottom - fraction * (plotBottom - plotTop)} className="chart-gridline" /><text x="6" y={plotBottom + 4 - fraction * (plotBottom - plotTop)}>{(max * fraction / 3_600_000).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}h</text></g>)}
        <path d={`${line} L${x(filtered.length - 1)},${plotBottom} L${x(0)},${plotBottom} Z`} fill={`url(#${gradientId})`} className="performance-area" />
        <path d={line} className="performance-line" />
        {filtered.map((period, index) => { const pointX = x(index); const pointY = y(period.total_ms); const selected = active?.id === period.id; const hitWidth = Math.max(18, plotWidth / Math.max(1, filtered.length)); return <g key={period.id} className={selected ? "performance-point is-active" : "performance-point"} tabIndex={0} role="button" aria-label={`${period.period}: ${duration(period.total_ms)}`} onMouseEnter={() => setActiveId(period.id)} onFocus={() => setActiveId(period.id)} onMouseLeave={() => { if (!pinnedId) setActiveId(null); }} onBlur={() => { if (!pinnedId) setActiveId(null); }} onClick={() => setPinnedId((current) => current === period.id ? null : period.id)}><rect x={pointX - hitWidth / 2} y={plotTop - 10} width={hitWidth} height={plotBottom - plotTop + 20} className="performance-hit" />{selected && <line x1={pointX} x2={pointX} y1="22" y2={plotBottom} className="chart-crosshair" />}<circle cx={pointX} cy={pointY} r={selected ? 5 : 3} className="chart-service-point" />{(index === 0 || index === filtered.length - 1 || index % labelEvery === 0) && <text x={pointX} y="254" textAnchor="middle">{period.period.slice(0, 5)}</text>}</g>; })}
      </svg>{active && <div className="performance-chart-tooltip" role="status"><strong>{active.period}</strong><span>{duration(active.total_ms)} contabilizadas</span>{active.member_count != null && <span>{active.member_count} membros</span>}<small>{pinnedId ? "Fixado · clique novamente para soltar" : "Passe o mouse, use Tab ou toque para fixar"}</small></div>}</div>
      <p className="data-provenance">Pontos representam somente períodos efetivamente fechados. Clique ou toque em um ponto para fixar o detalhe; a tabela abaixo é o fallback completo para teclado e leitores de tela.</p>
      <details className="chart-data"><summary>Consultar valores e composição semanal</summary><DataTable caption={`Dados: ${title}`} rows={filtered} columns={[{ key: "period", label: "PERÍODO" }, { key: "total_ms", label: "HORAS CONTABILIZADAS", render: (row) => duration(Number(row.total_ms)) }, { key: "member_count", label: "MEMBROS", render: (row) => row.member_count == null ? "Não informado" : String(row.member_count) }, { key: "statuses", label: "META", render: (row) => { const statuses = row.statuses as Record<string, number> | undefined; return statuses ? `${Number(statuses.FULFILLED ?? 0)} cumpriram · ${Number(statuses.NEAR ?? 0)} próximos · ${Number(statuses.NOT_MET ?? 0)} fora · ${Number(statuses.EXEMPT ?? 0)} isentos` : "Não informada"; } }]} /></details>
    </> : <EmptyState title={resolvedEmptyTitle} detail="A ausência de dados não significa zero horas. Ajuste os filtros ou aguarde um fechamento canônico." />}
  </section>;
}
