"use client";

import { useMemo, useState, type CSSProperties } from "react";
import { DataTable, SectionHeader } from "@/components/ui";
import { duration } from "@/lib/format";
import { type ActivityHeatmap, type HeatmapCell } from "@/lib/activity-analytics";
import styles from "./activity-heatmap.module.css";

export function ActivityHeatmap({ heatmap, timezone }: { heatmap: ActivityHeatmap; timezone: string }) {
  const [hoveredKey, setHoveredKey] = useState<string | null>(null);
  const [pinnedKey, setPinnedKey] = useState<string | null>(null);
  const cells = useMemo(() => new Map(heatmap.cells.map((cell) => [`${cell.date}-${cell.hour}`, cell])), [heatmap.cells]);
  const selectedKey = pinnedKey ?? hoveredKey;
  const selected = selectedKey ? cells.get(selectedKey) : undefined;
  const maximum = Math.max(1, heatmap.max_value_ms);
  const columns = Math.max(1, heatmap.dates.length);
  const gridStyle = { "--heatmap-columns": `repeat(${columns}, minmax(24px, 1fr))` } as CSSProperties;
  const cellStyle = (cell: HeatmapCell) => ({ "--heatmap-intensity": String(Math.min(1, Math.pow(cell.value_ms / maximum, 0.58))) } as CSSProperties);
  const cellLabel = (cell: HeatmapCell) => {
    const date = heatmap.dates.find((item) => item.key === cell.date);
    return `${date?.label ?? cell.date}, ${String(cell.hour).padStart(2, "0")}h: ${duration(cell.value_ms)}, ${cell.member_count} militares, ${cell.session_count} sessões`;
  };
  const weekdays = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"];
  return <section className={`command-section ${styles.heatmap}`} aria-label="Mapa temporal de horas válidas">
    <SectionHeader index="OP / MAPA" title="Mapa temporal de atividade" meta={`${heatmap.dates.length} dias · 24 horas`} />
    <p className="data-provenance">Fonte: segmentos válidos de serviço · Fuso: {timezone}. Intensidade representa horas medidas, não frequência de eventos ou produtividade.</p>
    {heatmap.truncated && <p className={styles.notice} role="status">O recorte excede um mês; o mapa mostra somente os últimos 31 dias para manter a consulta leve.</p>}
    <div className={styles.legend} aria-label="Legenda de intensidade"><span>MENOS HORAS</span><i style={{ "--heatmap-intensity": "0.08" } as CSSProperties} /><i style={{ "--heatmap-intensity": "0.35" } as CSSProperties} /><i style={{ "--heatmap-intensity": "0.7" } as CSSProperties} /><i style={{ "--heatmap-intensity": "1" } as CSSProperties} /><span>MAIS HORAS</span></div>
    <div className={styles.scroller}>
      <div className={styles.grid} style={gridStyle} role="grid" aria-label="Horas válidas por dia e hora">
        <div className={styles.corner} aria-hidden="true" />
        {heatmap.dates.map((date) => <div className={styles.date} key={date.key} role="columnheader"><span>{weekdays[date.weekday] ?? "—"}</span><strong>{date.label}</strong></div>)}
        {heatmap.hours.map((hour) => <div className={styles.row} key={hour} role="row">
          <span className={styles.hour} role="rowheader">{String(hour).padStart(2, "0")}h</span>
          {heatmap.dates.map((date) => {
            const cell = cells.get(`${date.key}-${hour}`) ?? { date: date.key, hour, value_ms: 0, member_count: 0, session_count: 0 };
            const key = `${cell.date}-${cell.hour}`;
            const selected = key === selectedKey;
            return <button key={key} type="button" className={`${styles.cell} ${selected ? styles.selected : ""}`} style={cellStyle(cell)} role="gridcell" aria-label={cellLabel(cell)} aria-selected={selected} onMouseEnter={() => setHoveredKey(key)} onMouseLeave={() => { if (!pinnedKey) setHoveredKey(null); }} onFocus={() => setHoveredKey(key)} onBlur={() => { if (!pinnedKey) setHoveredKey(null); }} onClick={() => setPinnedKey((current) => current === key ? null : key)} />;
          })}
        </div>)}
      </div>
    </div>
    <div className={styles.detail} role="status" aria-live="polite">{selected ? <><strong>{selected.date} · {String(selected.hour).padStart(2, "0")}h</strong><span>{duration(selected.value_ms)} · {selected.member_count} militares · {selected.session_count} sessões · fuso {timezone}</span></> : <><strong>Explore o mapa</strong><span>Passe o mouse, use Tab ou toque em uma célula para ver o período exato.</span></>}</div>
    <details className={styles.table}><summary>Consultar células com atividade</summary><DataTable caption="Células de atividade por dia e hora" rows={heatmap.cells.map((cell) => ({ ...cell, id: `${cell.date}-${cell.hour}` }))} rowKey="id" columns={[{ key: "date", label: "DATA" }, { key: "hour", label: "HORA", render: (row) => `${String(Number(row.hour)).padStart(2, "0")}h` }, { key: "value_ms", label: "HORAS VÁLIDAS", render: (row) => duration(Number(row.value_ms)) }, { key: "member_count", label: "MILITARES" }, { key: "session_count", label: "SESSÕES" }]} /></details>
  </section>;
}
