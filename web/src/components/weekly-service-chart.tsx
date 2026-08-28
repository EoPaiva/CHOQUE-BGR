import { DataTable, EmptyState, SectionHeader } from "@/components/ui";
import { duration } from "@/lib/format";

export type ServiceWeek = {
  start_at: number; end_at: number; total_ms: number; member_count?: number;
  statuses?: Record<string, number>;
};

export function WeeklyServiceChart({ periods, timezone, title = "Horas válidas por semana" }: {
  periods: ServiceWeek[]; timezone?: string; title?: string;
}) {
  let formatter: Intl.DateTimeFormat;
  try { formatter = new Intl.DateTimeFormat("pt-BR", { timeZone: timezone ?? "UTC", day: "2-digit", month: "2-digit" }); }
  catch { formatter = new Intl.DateTimeFormat("pt-BR", { timeZone: "UTC", day: "2-digit", month: "2-digit" }); timezone = undefined; }
  const rows = periods.filter((p) => Number.isFinite(p.start_at) && p.start_at > 0 && Number.isFinite(p.end_at)
    && p.end_at > p.start_at && Number.isFinite(p.total_ms) && p.total_ms >= 0)
    .sort((a, b) => a.start_at - b.start_at).slice(-8).map((p) => ({ ...p,
      id: `${p.start_at}-${p.end_at}`, period: `${formatter.format(p.start_at)} – ${formatter.format(p.end_at - 1)}`,
    }));
  const max = Math.max(1, ...rows.map((p) => p.total_ms));
  return <section className="command-section weekly-service-chart" aria-label={title}>
    <SectionHeader index="SEM" title={title} meta={`${rows.length} fechamentos`} />
    <p className="data-provenance">Fonte: fechamentos de atividade · Fuso: {timezone ?? "UTC (fuso da guild não informado)"}. Semana em curso não incluída.</p>
    {rows.length ? <>
      <svg viewBox="0 0 640 250" role="img" aria-label={`${title}. Valores completos na tabela abaixo.`}>
        <line x1="40" y1="200" x2="630" y2="200" className="chart-axis" />
        {[0, 0.5, 1].map((fraction) => <g key={fraction}>
          <line x1="40" x2="630" y1={200 - fraction * 160} y2={200 - fraction * 160} className="chart-gridline" />
          <text x="4" y={204 - fraction * 160}>{(max * fraction / 3_600_000).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}h</text>
        </g>)}
        {rows.map((row, index) => {
          const slot = 580 / rows.length;
          const x = 45 + index * slot;
          const height = row.total_ms / max * 160;
          return <g key={row.id}>
            <rect x={x + slot * .2} y={200 - height} width={slot * .6} height={height} className="chart-service-bar"><title>{row.period}: {duration(row.total_ms)}</title></rect>
            <text x={x + slot / 2} y="224" textAnchor="middle">{formatter.format(row.start_at)}</text>
          </g>;
        })}
      </svg>
      <p className="data-provenance">Barras independentes; semanas sem fechamento não são zero. O efetivo pode variar entre períodos.</p>
      <details className="chart-data"><summary>Consultar valores e composição semanal</summary>
        <DataTable caption={`Dados: ${title}`} rows={rows} columns={[
          { key: "period", label: "SEMANA" },
          { key: "total_ms", label: "HORAS VÁLIDAS", render: (row) => duration(Number(row.total_ms)) },
          { key: "member_count", label: "MEMBROS", render: (row) => row.member_count == null ? "Não informado" : String(row.member_count) },
          { key: "statuses", label: "META", render: (row) => {
            const statuses = row.statuses as Record<string, number> | undefined;
            return statuses ? `${Number(statuses.FULFILLED ?? 0)} cumpriram · ${Number(statuses.NEAR ?? 0)} próximos · ${Number(statuses.NOT_MET ?? 0)} fora · ${Number(statuses.EXEMPT ?? 0)} isentos` : "Não informada";
          } },
        ]} />
      </details>
    </> : <EmptyState title="Sem fechamentos semanais" detail="O gráfico aparecerá quando houver semanas apuradas. Ausência de dados não significa zero horas." />}
  </section>;
}
