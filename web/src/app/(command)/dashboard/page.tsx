import { Activity, ArrowRight, BarChart3, Clock3, History, Inbox, Radio, ShieldAlert, Users } from "lucide-react";
import Link from "next/link";

import { ActivityAnalyticsChart } from "@/components/activity-analytics-chart";
import { EmptyState, MetricStrip, PageHeader, SectionHeader, Status } from "@/components/ui";
import { LiveDataRefresh } from "@/components/live-data-refresh";
import { CommandCenterApiError, commandCenterFetch } from "@/lib/api";
import { analyticsTime, type AnalyticsData } from "@/lib/activity-analytics";
import { dateTime, duration, isoDateTime, isoDuration, label } from "@/lib/format";
import styles from "./dashboard.module.css";

type Row = Record<string, unknown>;
type DashboardData = {
  generated_at: number;
  readiness: { counts: Record<string, number> };
  patrols: Row[];
  queue: Row[];
  inbox: Row[];
  changes: { counts?: Record<string, number>; events?: Row[] };
  health?: {
    api: string;
    database: string;
    bot: string;
    bot_last_heartbeat_at?: number | null;
    observed_at: number;
  };
  capabilities: {
    view_inbox: boolean;
    view_changes: boolean;
    view_all_operations: boolean;
    view_patrols?: boolean;
    view_analytics?: boolean;
  };
};

function memberIds(value: unknown): string[] {
  return String(value ?? "").split(",").filter(Boolean);
}

export default async function DashboardPage() {
  const data = await commandCenterFetch<DashboardData>("/v1/dashboard");
  let analytics: AnalyticsData | null = null;
  let analyticsUnavailable = false;
  if (data.capabilities.view_analytics) {
    try {
      analytics = await commandCenterFetch<AnalyticsData>(
        "/v1/analytics/activity?period=7d&granularity=day",
      );
    } catch (error) {
      if (!(error instanceof CommandCenterApiError)) throw error;
      analyticsUnavailable = true;
    }
  }
  const counts = data.readiness.counts ?? {};
  const changeCounts = data.changes.counts ?? {};
  const changeEvents = data.changes.events ?? [];
  const health = data.health ?? {
    api: "OPERATIONAL",
    database: "OPERATIONAL",
    bot: "NO_SIGNAL",
    bot_last_heartbeat_at: null,
    observed_at: data.generated_at,
  };
  const quickActions = [
    data.capabilities.view_all_operations && { href: "/readiness", label: "Revisar prontidão", detail: "Situação completa do efetivo", icon: Activity },
    data.capabilities.view_patrols && { href: "/patrols", label: "Abrir patrulhas", detail: "Operações e fila em tempo real", icon: Radio },
    data.capabilities.view_inbox && { href: "/inbox", label: "Tratar pendências", detail: `${data.inbox.length} itens recentes`, icon: Inbox },
    data.capabilities.view_changes && { href: "/changes", label: "Consultar mudanças", detail: "Linha factual dos últimos 7 dias", icon: History },
  ].filter((action): action is { href: string; label: string; detail: string; icon: typeof Activity } => Boolean(action));
  const generatedAt = new Date(data.generated_at);
  const generatedAtLabel = new Intl.DateTimeFormat("pt-BR", {
    dateStyle: "long",
    timeStyle: "short",
    timeZone: "America/Sao_Paulo",
  }).format(generatedAt);
  return (
    <>
      <LiveDataRefresh intervalMs={10_000} />
      <PageHeader
        code="CC / 01"
        title="Centro de Comando"
        description={<><time dateTime={generatedAt.toISOString()}>{generatedAtLabel}</time> • Situação consolidada</>}
      />
      <MetricStrip items={[
        { label: "EM PATRULHA", value: counts.ON_PATROL ?? 0, tone: "success" },
        { label: "AGUARDANDO", value: counts.QUEUED ?? 0, tone: "warning" },
        { label: "DISPONÍVEIS", value: counts.AVAILABLE_FOR_PATROL ?? 0 },
        { label: "AUSENTES", value: counts.AWAY ?? 0 },
        { label: "TREINAMENTO", value: counts.IN_TRAINING ?? 0 },
        { label: "SUSPENSOS", value: counts.SUSPENDED ?? 0, tone: "danger" },
      ]} />

      {data.capabilities.view_analytics && <section className={styles.analytics} aria-labelledby="dashboard-activity-title">
        <header className={styles.analyticsHeader}>
          <div><span className="technical-index">INT / 02</span><h2 id="dashboard-activity-title">Atividade • últimos 7 dias</h2><p>Leitura factual dos segmentos válidos e ajustes canônicos.</p></div>
          <Link className="text-link" href="/analytics">Abrir Analytics Global <ArrowRight size={15} /></Link>
        </header>
        {analyticsUnavailable ? <EmptyState title="Analytics temporariamente indisponível" detail="A visão operacional permanece ativa. Tente novamente no próximo ciclo." />
          : analytics && !analytics.has_records ? <EmptyState title="Sem atividade no período" detail="Nenhum segmento válido foi registrado nos últimos sete dias." />
            : analytics && <>
              <p className="data-provenance">Fonte: {analytics.origin} · {analytics.timezone} · snapshot {analyticsTime(analytics.generated_at, analytics.timezone)}.</p>
              <div className={styles.analyticsMetrics}>
                <article><Clock3 size={17} aria-hidden="true" /><span>HORAS TOTAIS</span><strong>{duration(analytics.summary.total_ms)}</strong><small>{analytics.comparison?.change_percent == null ? "Sem comparação disponível" : `${analytics.comparison.change_percent > 0 ? "+" : ""}${analytics.comparison.change_percent.toLocaleString("pt-BR")} % vs. período anterior`}</small></article>
                <article><Users size={17} aria-hidden="true" /><span>MILITARES ATIVOS</span><strong>{analytics.summary.member_count.toLocaleString("pt-BR")}</strong><small>Com atividade válida no recorte</small></article>
                <article><BarChart3 size={17} aria-hidden="true" /><span>MÉDIA DIÁRIA</span><strong>{duration(Math.round(analytics.summary.total_ms / Math.max(1, Math.ceil((analytics.end_at - analytics.start_at) / 86_400_000))))}</strong><small>Dias sem atividade incluídos</small></article>
                <article><Activity size={17} aria-hidden="true" /><span>PICO SIMULTÂNEO</span><strong>{analytics.records ? analytics.records.max_simultaneous_members.toLocaleString("pt-BR") : "Sem dado"}</strong><small>Máximo observado no período</small></article>
              </div>
              <ActivityAnalyticsChart periods={analytics.periods} timezone={analytics.timezone} />
            </>}
      </section>}

      {quickActions.length > 0 && <section className={styles.quickSection} aria-label="Ações rápidas">
        <SectionHeader index="03" title="Ações rápidas" meta="Somente destinos autorizados" />
        <nav aria-label="Ações rápidas do Centro de Comando" className={styles.quickActions}>
          {quickActions.map(({ href, label: actionLabel, detail, icon: Icon }) => <Link href={href} key={href}>
            <Icon aria-hidden="true" size={18} />
            <span><strong>{actionLabel}</strong><small>{detail}</small></span>
            <ArrowRight aria-hidden="true" size={16} />
          </Link>)}
        </nav>
      </section>}

      <section className={styles.healthSection} aria-label="Saúde dos serviços">
        <SectionHeader index="SYS" title="Saúde dos serviços" meta={`Leitura ${dateTime(health.observed_at)}`} />
        <div className={styles.healthGrid}>
          <article><span>WEB</span><Status value="OPERATIONAL" /><small>Esta página respondeu e foi renderizada</small></article>
          <article><span>API</span><Status value={health.api} /><small>Resposta autenticada do Centro de Comando</small></article>
          <article><span>BANCO</span><Status value={health.database} /><small>Consultas do snapshot concluídas</small></article>
          <article><span>BOT</span><Status value={health.bot} /><small>{health.bot_last_heartbeat_at ? <>Último heartbeat: <time dateTime={isoDateTime(health.bot_last_heartbeat_at)}>{dateTime(health.bot_last_heartbeat_at)}</time></> : "Nenhum heartbeat registrado"}</small></article>
        </div>
      </section>

      <div className="dashboard-grid">
        <section className="command-section patrol-sector">
          <SectionHeader index="04" title="Patrulhas em andamento" meta={`${data.patrols.length} operações ativas`} />
          {data.patrols.length ? <ul aria-label="Patrulhas em andamento" className="patrol-list">
            {data.patrols.map((patrol) => {
              const elapsed = data.generated_at - Number(patrol.started_at ?? data.generated_at);
              return <li key={String(patrol.id)}>
                <article className="patrol-record">
                  <div className="patrol-code"><span>PTR</span><strong>{String(patrol.sequence_number ?? patrol.id).padStart(3, "0")}</strong></div>
                  <div className="patrol-body">
                    <header><Status value={patrol.status} /><code>{String(patrol.voice_channel_name ?? `CALL ${String(patrol.voice_channel_id)}`)}</code></header>
                    <div className="patrol-members">
                      {String(patrol.member_names ?? "").split(" | ").filter(Boolean).map((name, index) => <span key={`${name}-${index}`}>EFETIVO <strong>{name}</strong></span>)}
                      {!patrol.member_names && memberIds(patrol.member_ids).map((id) => <span key={id}>{id === String(patrol.commander_discord_id ?? "") ? "COMANDANTE" : "EFETIVO"} <strong>{id}</strong></span>)}
                    </div>
                  </div>
                  <div className="patrol-time"><Radio size={15} aria-hidden="true" /><strong><time dateTime={isoDuration(elapsed)}>{duration(elapsed)}</time></strong><span>{String(patrol.member_count ?? 0)} militares</span></div>
                </article>
              </li>
            })}
          </ul> : <EmptyState title="Nenhuma patrulha ativa" detail="As calls de patrulhamento permanecem disponíveis." />}
          {data.capabilities.view_patrols && <Link className="text-link" href="/patrols">Abrir central de patrulhas <ArrowRight size={15} /></Link>}
        </section>

        {data.capabilities.view_inbox && <section className="command-section pending-sector">
          <SectionHeader index="05" title="Pendências" meta={`${data.inbox.length} itens recentes`} />
          {data.inbox.length ? <ul aria-label="Pendências administrativas recentes" className="inbox-summary">{data.inbox.map((item, index) => {
            const detail = (item.data ?? {}) as Row;
            const timestamp = Number(detail.created_at ?? detail.submitted_at ?? 0);
            return <li key={`${item.type}-${item.id}-${index}`}>
              <Link href="/inbox">
                <div><code>{String(detail.code ?? `SOL-${item.id ?? index + 1}`)}</code><strong>{label(item.type ?? detail.request_type)}</strong></div>
                <div><Status value={detail.status ?? "PENDING"} /><time dateTime={isoDateTime(timestamp)}>{dateTime(timestamp)}</time></div>
              </Link>
            </li>;
          })}</ul> : <EmptyState title="Caixa regular" detail="Nenhuma pendência administrativa no momento." />}
          <Link className="text-link" href="/inbox">Abrir caixa administrativa <ArrowRight size={15} /></Link>
        </section>}
      </div>

      <div className="dashboard-grid lower">
        <section className="command-section">
          <SectionHeader index="06" title="Fila operacional" meta="Ordem FIFO" />
          {data.queue.length ? <ol aria-label="Fila operacional em ordem FIFO" className="queue-list">{data.queue.slice(0, 8).map((entry, index) => (
            <li key={String(entry.id)}><code>{String(index + 1).padStart(2, "0")}</code><strong>{String(entry.mta_nick ?? entry.discord_id)}</strong><time dateTime={isoDuration(data.generated_at - Number(entry.queue_entered_at ?? data.generated_at))}>{duration(data.generated_at - Number(entry.queue_entered_at ?? data.generated_at))}</time></li>
          ))}</ol> : <EmptyState title="Fila vazia" detail="Nenhum militar aguarda formação de patrulha." />}
        </section>
        {data.capabilities.view_changes && <section className="command-section briefing-sector">
          <SectionHeader index="07" title="Briefing de mudanças" meta="Últimos 7 dias" />
          <ul aria-label="Resumo de mudanças dos últimos 7 dias" className="briefing-lines">
            {Object.entries(changeCounts).slice(0, 6).map(([key, value]) => (
              <li key={key}><Activity size={14} aria-hidden="true" /><span>{label(key)}</span><strong>{String(value)}</strong></li>
            ))}
            {!Object.keys(changeCounts).length && <li><ShieldAlert size={14} aria-hidden="true" /><span>Sem alterações registradas</span></li>}
          </ul>
          <h3 className={styles.recentTitle}>Atividade recente</h3>
          {changeEvents.length ? <ol aria-label="Atividade recente do Centro de Comando" className={styles.recentActivity}>
            {changeEvents.slice(0, 5).map((event, index) => <li key={String(event.id ?? index)}>
              <span aria-hidden="true" />
              <div><strong>{label(event.event_type)}</strong><small>{label(event.aggregate_type)} · <code>{String(event.aggregate_id ?? "—")}</code></small></div>
              <time dateTime={isoDateTime(Number(event.created_at))}>{dateTime(Number(event.created_at))}</time>
            </li>)}
          </ol> : <EmptyState title="Sem atividade recente" detail="Nenhum evento de domínio foi registrado nos últimos sete dias." />}
          <Link className="text-link" href="/changes">Abrir linha completa <ArrowRight size={15} /></Link>
        </section>}
      </div>
    </>
  );
}
