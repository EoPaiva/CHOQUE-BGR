import { EmptyState, MetricStrip, PageHeader, SectionHeader, Status } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { duration, label } from "@/lib/format";

type Period = Record<string, unknown>;
type ReportsData = {
  generated_at?: number;
  timezone?: string;
  origin?: string;
  daily?: Period;
  weekly?: Period;
  monthly?: Period;
  points?: Record<string, number>;
};

export default async function ReportsPage() {
  const data = await commandCenterFetch<ReportsData>("/v1/reports");
  const daily = data.daily ?? {};
  const weekly = data.weekly ?? {};
  const monthly = data.monthly ?? {};
  const points = data.points ?? {};
  const weeklyStatuses = (weekly.statuses ?? {}) as Record<string, number>;
  const origin = data.origin === "canonical.activity" ? "atividade canônica" : "origem não informada";
  const completePeriods = [daily, weekly, monthly].filter(
    (period) => Number.isFinite(Number(period.start_at)) && Number.isFinite(Number(period.end_at)),
  ).length;
  const hasData = [daily, weekly, monthly].some((period) => Number(period.total_ms ?? 0) > 0)
    || Object.values(points).some((value) => Number(value) > 0);
  const isPartial = completePeriods < 3 || !data.timezone || data.origin !== "canonical.activity";
  return <>
    <PageHeader code="INT / 02" title="Relatórios operacionais" description="Indicadores essenciais; gráficos somente quando agregarem leitura." />
    <p className="data-provenance" aria-label="Origem dos dados">
      Fonte: {origin} · período no fuso {data.timezone ?? "não informado"}
      {data.generated_at ? ` · snapshot ${new Date(data.generated_at).toLocaleString("pt-BR")}` : ""}
    </p>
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
    </div>
  </>;
}
