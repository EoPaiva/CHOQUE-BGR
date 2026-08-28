import { EmptyState, MetricStrip, PageHeader, SectionHeader, Status, Timeline } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, duration, isoDateTime } from "@/lib/format";

type ActivitySnapshot = {
  id?: number;
  week_start_at: number;
  week_end_at: number;
  total_ms: number;
  goal_minutes: number;
  status: string;
  exemption_reason?: string | null;
};

type ActivityData = {
  generated_at: number;
  current: ActivitySnapshot & { mta_nick?: string; rank_name?: string; activity_status: string; activity_level?: string; activity_score?: number };
  history: ActivitySnapshot[];
};

export default async function ActivityPage() {
  const data = await commandCenterFetch<ActivityData>("/v1/activity");
  const current = data.current;
  const goalMs = Number(current.goal_minutes ?? 0) * 60_000;
  const progress = goalMs > 0 ? Math.min(100, Math.round(Number(current.total_ms ?? 0) / goalMs * 100)) : 0;
  return <>
    <PageHeader code="OP / ATIVIDADE" title="Minha atividade" description={<>Snapshot pessoal atualizado em <time dateTime={isoDateTime(data.generated_at)}>{dateTime(data.generated_at)}</time>.</>} />
    <section className="activity-command-deck" aria-label="Leitura pessoal de atividade">
      <div><span className="technical-index">OPERAÇÃO / ATIVIDADE</span><h2>Seu registro, sem estimativas.</h2><p>Somente tempo validado em calls autorizadas entra nesta leitura. O indicador não aplica sanção automática.</p></div>
      <div className="activity-signal"><span>CUMPRIMENTO SEMANAL</span><strong>{progress}%</strong><Status value={current.activity_status} /></div>
    </section>
    <MetricStrip items={[
      { label: "TEMPO VALIDADO", value: duration(Number(current.total_ms ?? 0)), tone: "success" },
      { label: "META SEMANAL", value: `${current.goal_minutes ?? 0} min` },
      { label: "SINAL DE ATIVIDADE", value: <Status value={current.activity_level ?? "UNKNOWN"} /> },
      { label: "PONTUAÇÃO", value: current.activity_score ?? "—" },
    ]} />
    <section className="command-section activity-progress"><SectionHeader index="01" title="Semana corrente" meta={`${dateTime(current.week_start_at)} — ${dateTime(current.week_end_at)}`} />
      <div><progress aria-label={`Cumprimento semanal: ${progress}%`} max={100} value={progress} /><p>{duration(Number(current.total_ms ?? 0))} de {duration(goalMs)} validados.</p></div>
    </section>
    <section className="command-section"><SectionHeader index="02" title="Histórico semanal" meta={`${data.history.length} fechamentos`} />
      {data.history.length ? <Timeline label="Histórico pessoal de atividade" emptyText="Nenhuma semana fechada." items={data.history.map((row, index) => ({ key: String(row.id ?? `${row.week_start_at}-${index}`), marker: "ATV", title: <>{duration(row.total_ms)} de {duration(row.goal_minutes * 60_000)} · <Status value={row.status} /></>, time: dateTime(row.week_start_at), dateTime: isoDateTime(row.week_start_at), details: row.exemption_reason ? <span>Isenção: {row.exemption_reason}</span> : undefined }))} /> : <EmptyState title="Nenhuma semana fechada" detail="O histórico aparecerá após o fechamento canônico de uma semana." />}
    </section>
  </>;
}
