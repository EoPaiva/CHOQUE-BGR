import { AlertTriangle, Gauge, ShieldCheck } from "lucide-react";

import { DataTable, EmptyState, MetricStrip, PageHeader, SectionHeader, Status } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, duration, isoDateTime, label } from "@/lib/format";

import styles from "./readiness.module.css";

type Row = Record<string, unknown>;
type ActivitySummary = {
  origin: string;
  timezone: string;
  week_start_at: number;
  week_end_at: number;
  observed_at: number;
  eligible_members: number;
  total_ms: number;
  target_ms: number;
  completion_percent: number | null;
  elapsed_percent: number;
  pace_delta_percent: number | null;
  statuses: Record<string, number>;
};
type ReadinessData = {
  generated_at: number;
  summary: { counts: Record<string, number>; details?: Record<string, Row[]> };
  members: Row[];
  activity: ActivitySummary;
};

const criticalStatuses = ["SUSPENDED", "AWAY", "UNAVAILABLE"];

function attentionRows(data: ReadinessData): { member: Row; status: string; detail: string }[] {
  const unique = new Map<string, { member: Row; status: string; detail: string }>();
  const details = data.summary.details ?? {};
  for (const status of criticalStatuses) {
    for (const member of details[status] ?? []) {
      unique.set(String(member.discord_id), {
        member,
        status,
        detail: "Situação operacional requer conferência antes da escala.",
      });
    }
  }
  for (const member of data.members) {
    const activityStatus = String(member.activity_status ?? "");
    if (!unique.has(String(member.discord_id)) && ["NOT_MET", "NEAR"].includes(activityStatus)) {
      unique.set(String(member.discord_id), {
        member,
        status: activityStatus,
        detail: activityStatus === "NEAR" ? "Próximo da meta semanal." : "Meta semanal ainda não atingida.",
      });
    }
  }
  return [...unique.values()];
}

export default async function ReadinessPage() {
  const data = await commandCenterFetch<ReadinessData>("/v1/readiness");
  const counts = data.summary.counts ?? {};
  const details = data.summary.details ?? {};
  const alerts = attentionRows(data);
  const completion = data.activity.completion_percent;
  const boundedCompletion = Math.min(100, Math.max(0, completion ?? 0));
  const pace = data.activity.pace_delta_percent;
  return <>
    <PageHeader
      code="OP / 01"
      title="Prontidão do efetivo"
      description={<>Leitura canônica observada em <time dateTime={isoDateTime(data.generated_at)}>{dateTime(data.generated_at)}</time>.</>}
    />
    <MetricStrip items={Object.entries(counts).map(([key, value]) => ({ label: label(key), value }))} />

    <div className={styles.executiveGrid}>
      <section className="command-section" aria-label="Ritmo semanal do efetivo">
        <SectionHeader index="01" title="Ritmo semanal" meta={`${data.activity.eligible_members} militares sujeitos à meta`} />
        <div className={styles.pacePanel}>
          <div className={styles.paceHeadline}>
            <Gauge aria-hidden="true" size={22} />
            <div><span>PROGRESSO CONSOLIDADO</span><strong>{completion == null ? "SEM META" : `${completion.toLocaleString("pt-BR")} %`}</strong></div>
            <Status
              value={pace == null ? "NO_TARGET" : pace >= 0 ? "ON_PACE" : "BELOW_PACE"}
              tone={pace == null ? "neutral" : pace >= 0 ? "success" : "warning"}
            />
          </div>
          <progress aria-label="Progresso semanal consolidado" max={100} value={boundedCompletion} />
          <div className={styles.paceFacts}>
            <span><strong>{duration(data.activity.total_ms)}</strong> computadas</span>
            <span><strong>{duration(data.activity.target_ms)}</strong> de meta agregada</span>
            <span><strong>{data.activity.elapsed_percent.toLocaleString("pt-BR")} %</strong> da semana transcorrida</span>
          </div>
          <p className="data-provenance">Fonte: {data.activity.origin} · {data.activity.timezone}. Isentos não entram na meta agregada.</p>
        </div>
      </section>

      <section className="command-section" aria-label="Alertas de prontidão">
        <SectionHeader index="02" title="Alertas de prontidão" meta={`${alerts.length} militar(es) requerem atenção`} />
        {alerts.length ? <ul className={styles.alertList} aria-label="Militares que requerem atenção">
          {alerts.slice(0, 10).map(({ member, status, detail }) => <li key={String(member.discord_id)}>
            <AlertTriangle aria-hidden="true" size={16} />
            <div><strong>{String(member.mta_nick ?? member.discord_id)}</strong><small>{detail}</small></div>
            <Status
              value={status}
              tone={["SUSPENDED", "UNAVAILABLE"].includes(status) ? "danger" : "warning"}
            />
          </li>)}
        </ul> : <EmptyState title="Prontidão estável" detail="Nenhuma situação operacional ou semanal exige atenção agora." />}
      </section>
    </div>

    <section className="command-section">
      <SectionHeader index="03" title="Atividade semanal" meta="Situação frente à meta vigente" />
      <div className={styles.activityStatuses}>
        {Object.entries(data.activity.statuses).map(([status, value]) => <article key={status}>
          <ShieldCheck aria-hidden="true" size={16} />
          <span>{label(status)}</span>
          <strong>{value.toLocaleString("pt-BR")}</strong>
        </article>)}
      </div>
    </section>

    <section className="command-section">
      <SectionHeader index="04" title="Efetivo operacional" meta={`${data.members.length} registros`} />
      <DataTable caption="Efetivo operacional" rows={data.members} columns={[
        { key: "mta_nick", label: "IDENTIFICAÇÃO", render: (row) => <strong>{String(row.mta_nick ?? row.discord_id)}</strong> },
        { key: "rank_name", label: "PATENTE" },
        { key: "status", label: "SITUAÇÃO", render: (row) => <Status value={row.status} /> },
        { key: "activity_status", label: "ATIVIDADE", render: (row) => <Status value={row.activity_status} /> },
        { key: "total_ms", label: "HORAS SEMANA", render: (row) => duration(Number(row.total_ms ?? 0)) },
        { key: "goal_minutes", label: "META", render: (row) => `${row.goal_minutes ?? 0} min` },
      ]} />
    </section>
    <section className="command-section">
      <SectionHeader index="05" title="Composição por situação" meta="Dados canônicos do domínio operacional" />
      <div className="dashboard-grid">
        {Object.entries(details).map(([status, rows]) => <article className="command-section" key={status}>
          <SectionHeader index="•" title={label(status)} meta={`${rows.length} membro(s)`} />
          {rows.length ? <ul className="briefing-lines readiness-members" aria-label={`Membros em ${label(status)}`}>{rows.slice(0, 12).map((row) => <li key={String(row.discord_id)}><Status value={status} /><strong>{String(row.mta_nick ?? row.discord_id)}</strong></li>)}</ul> : <EmptyState title="Nenhum membro" detail="Esta faixa está vazia agora." />}
        </article>)}
      </div>
    </section>
  </>;
}
