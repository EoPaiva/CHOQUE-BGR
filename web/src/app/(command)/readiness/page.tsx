import { DataTable, EmptyState, MetricStrip, PageHeader, SectionHeader, Status } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, duration, isoDateTime, label } from "@/lib/format";

type Row = Record<string, unknown>;
type WeeklySummary = {
  average_ms: number;
  end_at: number;
  goal_minutes: number;
  member_count?: number;
  start_at: number;
  statuses: Record<string, number>;
  total_ms: number;
};
type ReadinessData = {
  generated_at: number;
  summary: { counts: Record<string, number> };
  weekly: WeeklySummary;
  history?: WeeklySummary[];
  members: Row[];
};

export default async function ReadinessPage() {
  const data = await commandCenterFetch<ReadinessData>("/v1/readiness");
  const counts = data.summary.counts ?? {};
  const weeklyStatuses = data.weekly.statuses ?? {};
  const alerts = data.members.filter((member) => ["NEAR", "NOT_MET"].includes(String(member.activity_status)));
  const healthAlerts = data.members.filter((member) => ["LOW_ACTIVITY", "POSSIBLE_INACTIVITY", "INACTIVE_AFK"].includes(String(member.activity_level)));
  const generatedAt = new Date(data.generated_at);
  const generatedAtLabel = new Intl.DateTimeFormat("pt-BR", {
    dateStyle: "long",
    timeStyle: "short",
    timeZone: "America/Sao_Paulo",
  }).format(generatedAt);
  const totalMembers = Object.values(counts).reduce((total, value) => total + Number(value ?? 0), 0);
  const history = Array.isArray(data.history) ? data.history : [];
  const trendMax = Math.max(1, ...history.map((period) => Number(period.total_ms ?? 0)));
  const periodLabel = (period: WeeklySummary) => `${new Date(Number(period.start_at)).toLocaleDateString("pt-BR")} – ${new Date(Number(period.end_at)).toLocaleDateString("pt-BR")}`;
  return <>
    <PageHeader
      code="OP / 01"
      title="Prontidão do efetivo"
      description={<>Leitura consolidada em <time dateTime={generatedAt.toISOString()}>{generatedAtLabel}</time>.</>}
    />
    <section className="readiness-command-deck" aria-label="Resumo da prontidão">
      <div><span className="technical-index">OPERAÇÃO / PRONTIDÃO</span><h2>O turno começa no fato.</h2><p>Atividade, meta e sinais de baixa presença aparecem como evidência operacional. Nenhum indicador substitui a avaliação do comando.</p></div>
      <div className="readiness-signal"><span>EFETIVO NO SNAPSHOT</span><strong>{totalMembers}</strong><small>Atualizado em <time dateTime={generatedAt.toISOString()}>{generatedAtLabel}</time></small></div>
    </section>
    <MetricStrip items={Object.entries(counts).map(([key, value]) => ({ label: label(key), value }))} />
    <section aria-label="Resumo semanal de atividade" className="command-section readiness-weekly">
      <SectionHeader index="01" title="Resumo semanal" meta={`${alerts.length} alertas factuais • ${healthAlerts.length} sinais de baixa atividade`} />
      <p className="readiness-period">
        Período <time dateTime={isoDateTime(data.weekly.start_at)}>{dateTime(data.weekly.start_at)}</time>
        <span aria-hidden="true">—</span>
        <time dateTime={isoDateTime(data.weekly.end_at)}>{dateTime(data.weekly.end_at)}</time>
      </p>
      <MetricStrip items={[
        { label: "CUMPRIRAM", value: weeklyStatuses.FULFILLED ?? 0, tone: "success" },
        { label: "PRÓXIMOS DA META", value: weeklyStatuses.NEAR ?? 0, tone: "warning" },
        { label: "FORA DA META", value: weeklyStatuses.NOT_MET ?? 0, tone: "danger" },
        { label: "ISENTOS", value: weeklyStatuses.EXEMPT ?? 0 },
      ]} />
      {alerts.length ? <ul aria-label="Alertas de atividade semanal" className="readiness-alert-list">
        {alerts.map((member) => <li key={String(member.discord_id)}>
          <div><strong>{String(member.mta_nick ?? member.discord_id)}</strong><span>{String(member.rank_name ?? "Sem patente")}</span></div>
          <div><Status tone={member.activity_status === "NOT_MET" ? "danger" : "warning"} value={member.activity_status} /><span>{duration(Number(member.total_ms ?? 0))} de {String(member.goal_minutes ?? data.weekly.goal_minutes)} min</span></div>
        </li>)}
      </ul> : <EmptyState title="Sem alertas semanais" detail="Nenhum militar está próximo ou abaixo da meta neste recorte." />}
    </section>
    {history.length ? <section className="command-section readiness-trend" aria-label="Tendência comparativa de prontidão">
      <SectionHeader index="02" title="Tendência comparativa" meta={`Fechamentos canônicos · ${history.length} semanas`} />
      <div className="compliance-bars">
        {[...history].reverse().map((period) => <div key={`${period.start_at}-${period.end_at}`}>
          <header><span>{periodLabel(period)}</span><strong>{duration(Number(period.total_ms ?? 0))}</strong></header>
          <progress aria-label={`Atividade total ${periodLabel(period)}: ${duration(Number(period.total_ms ?? 0))}`} className="compliance-progress" max={trendMax} value={Math.max(0, Number(period.total_ms ?? 0))} />
          <p className="data-provenance">{Number(period.member_count ?? 0)} membros · {Number(period.statuses?.FULFILLED ?? 0)} cumpriram · {Number(period.statuses?.NOT_MET ?? 0)} fora da meta</p>
        </div>)}
      </div>
    </section> : null}
    <section className="command-section">
      <SectionHeader index={history.length ? "03" : "02"} title="Efetivo operacional" meta={`${data.members.length} registros`} />
      <DataTable caption="Efetivo operacional" rows={data.members} columns={[
        { key: "mta_nick", label: "IDENTIFICAÇÃO", render: (row) => <strong>{String(row.mta_nick ?? row.discord_id)}</strong> },
        { key: "rank_name", label: "PATENTE" },
        { key: "status", label: "SITUAÇÃO", render: (row) => <Status value={row.status} /> },
        { key: "activity_status", label: "ATIVIDADE", render: (row) => <Status tone={row.activity_status === "NOT_MET" ? "danger" : row.activity_status === "NEAR" ? "warning" : undefined} value={row.activity_status} /> },
        { key: "activity_level", label: "SINAIS", render: (row) => <Status tone={row.activity_level === "INACTIVE_AFK" ? "danger" : row.activity_level === "POSSIBLE_INACTIVITY" ? "warning" : undefined} value={row.activity_level ?? "—"} /> },
        { key: "total_ms", label: "HORAS SEMANA", render: (row) => duration(Number(row.total_ms ?? 0)) },
        { key: "goal_minutes", label: "META", render: (row) => `${row.goal_minutes ?? 0} min` },
      ]} />
    </section>
  </>;
}
