"use client";

import { useId, useState } from "react";
import { DataTable, SectionHeader } from "@/components/ui";
import { duration } from "@/lib/format";
import { analyticsTime, type AnalyticsPeriod } from "@/lib/activity-analytics";
import styles from "./activity-analytics-chart.module.css";

type Metric = "segment_ms" | "member_count" | "session_count";
const metrics: Record<Metric, string> = { segment_ms: "Horas em segmentos", member_count: "Militares com atividade", session_count: "Sessões com atividade" };
const metricDescriptions: Record<Metric, string> = {
  segment_ms: "Horas medidas nos segmentos válidos. Ajustes manuais aparecem somente no resumo.",
  member_count: "Militares distintos com segmentos válidos em cada intervalo. Não some intervalos para obter o total de pessoas.",
  session_count: "Sessões distintas com segmentos válidos em cada intervalo. Uma sessão pode aparecer em mais de um intervalo.",
};

export function ActivityAnalyticsChart({ periods, timezone }: { periods: AnalyticsPeriod[]; timezone: string }) {
  const [metric, setMetric] = useState<Metric>("segment_ms");
  const [hovered, setHovered] = useState<number | null>(null);
  const [pinned, setPinned] = useState<number | null>(null);
  const gradient = useId().replaceAll(":", "");
  const rawMaximum = Math.max(1, ...periods.map((p) => p[metric]));
  const tickStep = metric === "segment_ms" ? rawMaximum / 4 : Math.max(1, Math.ceil(rawMaximum / 4));
  const maximum = Math.ceil(rawMaximum / tickStep) * tickStep;
  const ticks = Array.from({ length: Math.round(maximum / tickStep) + 1 }, (_, index) => index * tickStep);
  const plotLeft = 176;
  const plotRight = 754;
  const plotWidth = plotRight - plotLeft;
  const x = (index: number) => plotLeft + (periods.length === 1 ? plotWidth / 2 : index / (periods.length - 1) * plotWidth);
  const y = (value: number) => 236 - value / maximum * 196;
  const selectedIndex = pinned ?? hovered;
  const selected = selectedIndex === null ? null : periods[selectedIndex];
  const formatValue = (value: number) => metric === "segment_ms" ? duration(value) : value.toLocaleString("pt-BR");
  const formatTick = (value: number) => {
    const amount = metric === "segment_ms" ? value / 3_600_000 : value;
    const label = amount.toLocaleString("pt-BR", { notation: amount >= 1000 ? "compact" : "standard", maximumFractionDigits: 1 });
    return metric === "segment_ms" ? `${label} h` : label;
  };
  const line = periods.map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p[metric])}`).join(" ");
  const shortWindow = periods.length > 0 && periods[periods.length - 1].end_at - periods[0].start_at <= 2 * 86_400_000;
  function point(clientX: number, box: DOMRect) {
    if (!box.width) return null;
    return Math.max(0, Math.min(periods.length - 1, Math.round(((clientX - box.left) / box.width * 800 - plotLeft) / plotWidth * (periods.length - 1))));
  }
  return <section className={`command-section ${styles.chart}`} aria-label="Evolução global da atividade">
    <SectionHeader index="01" title="Evolução da atividade" meta={`${periods.length} intervalos`} />
    <div className={styles.toolbar}>
      <label>Métrica<select value={metric} onChange={(event) => setMetric(event.target.value as Metric)}>{Object.entries(metrics).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <p>{metricDescriptions[metric]}</p>
    </div>
    <svg className={styles.plot} viewBox="0 0 800 292" role="img" aria-label={`${metrics[metric]}. Detalhes e tabela abaixo.`}
      onPointerMove={(event) => setHovered(point(event.clientX, event.currentTarget.getBoundingClientRect()))}
      onPointerLeave={() => setHovered(null)}
      onClick={(event) => { const index = point(event.clientX, event.currentTarget.getBoundingClientRect()); setPinned(pinned === index ? null : index); }}>
      <defs><linearGradient id={gradient} x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="var(--success)" stopOpacity=".2" /><stop offset="100%" stopColor="var(--success)" stopOpacity="0" /></linearGradient></defs>
      {ticks.map((value) => <g key={value}><line x1={plotLeft} x2={plotRight} y1={y(value)} y2={y(value)} className={styles.grid} /><text x={plotLeft - 10} y={y(value) + 4} textAnchor="end">{formatTick(value)}</text></g>)}
      {periods.length > 0 && <><path d={`${line} L${x(periods.length - 1)},236 L${x(0)},236 Z`} fill={`url(#${gradient})`} /><path d={line} className={styles.line} />{periods.length === 1 && <circle cx={x(0)} cy={y(periods[0][metric])} r="4" className={styles.dot} />}</>}
      {periods.map((p, i) => (i === 0 || i === periods.length - 1 || (periods.length > 6 && i % Math.ceil(periods.length / 5) === 0)) && <text key={p.start_at} x={x(i)} y="268" textAnchor="middle">{new Intl.DateTimeFormat("pt-BR", { timeZone: timezone, ...(shortWindow ? { hour: "2-digit", minute: "2-digit" } as const : { day: "2-digit", month: "2-digit" } as const) }).format(p.start_at)}</text>)}
      {selected && selectedIndex !== null && <><line x1={x(selectedIndex)} x2={x(selectedIndex)} y1="30" y2="236" className={styles.crosshair} /><circle cx={x(selectedIndex)} cy={y(selected[metric])} r="5" className={styles.dot} /></>}
    </svg>
    <div className={styles.detail} role="status" aria-live="polite">{selected ? <><strong>{analyticsTime(selected.start_at, timezone)} — {analyticsTime(selected.end_at, timezone)}</strong><span>{formatValue(selected[metric])} · {selected.member_count} militares · {selected.session_count} sessões</span></> : <><strong>Explore o histórico</strong><span>Passe o mouse, toque no gráfico ou selecione um intervalo abaixo.</span></>}</div>
    <div className={styles.controls}>
      <label>Intervalo detalhado<select value={selectedIndex ?? ""} onChange={(event) => { setPinned(event.target.value === "" ? null : Number(event.target.value)); setHovered(null); }}><option value="">Selecionar intervalo</option>{periods.map((p, i) => <option key={p.start_at} value={i}>{analyticsTime(p.start_at, timezone)}</option>)}</select></label>
      <button className="button button-secondary" type="button" disabled={pinned === null} onClick={() => { setPinned(null); setHovered(null); }}>Soltar detalhe</button>
    </div>
    <details><summary className={styles.summary}>Consultar tabela completa</summary><DataTable caption="Intervalos de atividade global" rows={periods} rowKey="start_at" columns={[
      { key: "start_at", label: "INÍCIO", render: (row) => analyticsTime(Number(row.start_at), timezone) },
      { key: "end_at", label: "FIM EXCLUSIVO", render: (row) => analyticsTime(Number(row.end_at), timezone) },
      { key: "segment_ms", label: "HORAS EM SEGMENTOS", render: (row) => duration(Number(row.segment_ms)) },
      { key: "member_count", label: "MILITARES" }, { key: "session_count", label: "SESSÕES" },
    ]} /></details>
  </section>;
}
