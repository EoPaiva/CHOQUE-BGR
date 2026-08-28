import Link from "next/link";

import { EmptyState, FilterBar, MetricStrip, PageHeader, SectionHeader, Status } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { duration, label } from "@/lib/format";

type Period = Record<string, unknown>;
type TrendPeriod = {
  start_at?: number;
  end_at?: number;
  total_ms?: number;
  member_count?: number;
  statuses?: Record<string, number>;
};
type ReportsData = {
  generated_at?: number;
  timezone?: string;
  origin?: string;
  daily?: Period;
  weekly?: Period;
  monthly?: Period;
  points?: Record<string, number>;
  weekly_history?: TrendPeriod[];
};

export default async function ReportsPage({ searchParams }: { searchParams?: Promise<{ weeks?: string }> } = {}) {
  const query = await searchParams;
  const requestedWeeks = typeof query?.weeks === "string" ? query.weeks : "8";
  const weeks = ["4", "8", "12"].includes(requestedWeeks) ? requestedWeeks : "8";
  const data = await commandCenterFetch<ReportsData>(`/v1/reports?weeks=${weeks}`);
  const daily = data.daily ?? {};
  const weekly = data.weekly ?? {};
  const monthly = data.monthly ?? {};
  const points = data.points ?? {};
  const weeklyHistory = Array.isArray(data.weekly_history) ? data.weekly_history : null;
  const weeklyStatuses = (weekly.statuses ?? {}) as Record<string, number>;
  const origin = data.origin === "canonical.activity" ? "atividade canônica" : "origem não informada";
  const completePeriods = [daily, weekly, monthly].filter(
    (period) => Number.isFinite(Number(period.start_at)) && Number.isFinite(Number(period.end_at)),
  ).length;
  const hasData = [daily, weekly, monthly].some((period) => Number(period.total_ms ?? 0) > 0)
    || Object.values(points).some((value) => Number(value) > 0);
  const isPartial = completePeriods < 3 || !data.timezone || data.origin !== "canonical.activity" || weeklyHistory === null;
  const trackedHours = Number(weekly.total_ms ?? 0);
  const trendMax = Math.max(1, ...(weeklyHistory ?? []).map((period) => Number(period.total_ms ?? 0)));
  const periodLabel = (period: TrendPeriod) => {
    const start = Number(period.start_at);
    const end = Number(period.end_at);
    if (!Number.isFinite(start) || !Number.isFinite(end)) return "Período não informado";
    return `${new Date(start).toLocaleDateString("pt-BR")} – ${new Date(end).toLocaleDateString("pt-BR")}`;
  };
  return <>
    <PageHeader code="INT / 02" title="Relatórios operacionais" description="Indicadores essenciais; gráficos somente quando agregarem leitura." actions={<Link className="button button-secondary" download href={`/api/reports/export?weeks=${weeks}`}>Exportar CSV factual</Link>} />
    <p className="data-provenance" aria-label="Origem dos dados">
      Fonte: {origin} · período no fuso {data.timezone ?? "não informado"}
      {data.generated_at ? ` · snapshot ${new Date(data.generated_at).toLocaleString("pt-BR")}` : ""}
    </p>
    <section className="reports-command-deck" aria-label="Resumo dos relatórios">
      <div><span className="technical-index">INTELIGÊNCIA / RELATÓRIOS</span><h2>O histórico antes do gráfico.</h2><p>Este painel mostra somente fechamentos e agregados canônicos. O snapshot, a origem e o fuso determinam o que pode ser interpretado.</p></div>
      <div className="reports-signal"><span>HORAS NO RECORTE SEMANAL</span><strong>{duration(trackedHours)}</strong><small>{isPartial ? "Leitura parcial do contrato" : "Fechamento semanal disponível"}</small></div>
    </section>
    <MetricStrip items={[
      { label: "HORAS HOJE", value: duration(Number(daily.total_ms ?? 0)) },
      { label: "HORAS NA SEMANA", value: duration(Number(weekly.total_ms ?? 0)) },
      { label: "HORAS NO MÊS", value: duration(Number(monthly.total_ms ?? 0)) },
      { label: "PONTOS ATIVOS", value: points.active ?? 0, tone: "success" },
      { label: "INVALIDADOS", value: points.invalidated ?? 0, tone: "danger" },
    ]} />
    {isPartial && <p className="data-provenance" role="status">Snapshot parcial: alguns metadados de período ou origem não foram informados.</p>}
    {!hasData && <EmptyState title="Nenhum dado no recorte" detail="Os agregados canônicos não registraram atividade ou pontos neste período." />}
    <div className="dashboard-grid">
      <section className="command-section"><SectionHeader index="01" title="Cumprimento semanal" />
        <div className="compliance-bars">{Object.entries(weeklyStatuses).map(([key, value]) => {
          const total = Math.max(1, Object.values(weeklyStatuses).reduce((sum, item) => sum + item, 0));
          return <div key={key}><header><span>{label(key)}</span><strong>{value}</strong></header><progress aria-label={`${label(key)}: ${value}`} className="compliance-progress" max={total} value={value} /></div>;
        })}</div>
      </section>
      <section className="command-section"><SectionHeader index="02" title="Situação dos pontos" />
        <div className="status-register">{Object.entries(points).map(([key, value]) => <div key={key}><Status value={key} /><strong>{value}</strong></div>)}</div>
      </section>
      <section className="command-section"><SectionHeader index="03" title="Tendência semanal" meta={`Fechamentos canônicos · até ${weeks} semanas`} />
        <FilterBar label="Filtros do histórico semanal"><label>Semanas<select aria-label="Selecionar semanas" defaultValue={weeks} name="weeks">
          <option value="4">4 semanas</option><option value="8">8 semanas</option><option value="12">12 semanas</option>
        </select></label></FilterBar>
        {weeklyHistory === null
          ? <p className="data-provenance" role="status">Histórico semanal parcial: contrato não informa fechamentos anteriores.</p>
          : weeklyHistory.length
            ? <div className="compliance-bars">{[...weeklyHistory].reverse().map((period) => {
              const totalMs = Number(period.total_ms ?? 0);
              const statuses = period.statuses ?? {};
              return <div key={`${period.start_at ?? "unknown"}-${period.end_at ?? "unknown"}`}>
                <header><span>{periodLabel(period)}</span><strong>{duration(totalMs)}</strong></header>
                <progress aria-label={`Total semanal ${periodLabel(period)}: ${duration(totalMs)}`} className="compliance-progress" max={trendMax} value={Math.max(0, totalMs)} />
                <p className="data-provenance">{Number(period.member_count ?? 0)} membros · {Number(statuses.FULFILLED ?? 0)} cumpriram · {Number(statuses.NOT_MET ?? 0)} não cumpriram</p>
              </div>;
            })}</div>
            : <EmptyState title="Nenhum fechamento semanal" detail="Sem semanas encerradas no histórico canônico deste recorte." />}
      </section>
    </div>
  </>;
}
