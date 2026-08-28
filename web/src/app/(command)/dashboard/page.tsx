import { Activity, ArrowRight, Radio, ShieldAlert } from "lucide-react";
import Link from "next/link";

import { EmptyState, MetricStrip, PageHeader, SectionHeader, Status, Timeline } from "@/components/ui";
import { LiveDataRefresh } from "@/components/live-data-refresh";
import { RequestHealth, type HealthComponent } from "@/components/request-health";
import { WeeklyServiceChart, type ServiceWeek } from "@/components/weekly-service-chart";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, duration, isoDateTime, isoDuration, label } from "@/lib/format";

type Row = Record<string, unknown>;
type DashboardData = {
  generated_at: number;
  readiness: { counts: Record<string, number> };
  patrols: Row[];
  queue: Row[];
  inbox: Row[];
  changes: { counts?: Record<string, number>; events?: Row[] };
  status?: { global_state?: string; updated_at?: number; components?: Row[] } | null;
  weekly_history?: { periods: ServiceWeek[]; timezone: string } | null;
  health?: { components: HealthComponent[] } | null;
  discord_links?: { primary?: string | null; recruitment?: string | null };
  capabilities: {
    view_readiness: boolean;
    view_patrols: boolean;
    view_inbox: boolean;
    view_changes: boolean;
    view_all_operations: boolean;
  };
};

function memberIds(value: unknown): string[] {
  return String(value ?? "").split(",").filter(Boolean);
}

export default async function DashboardPage() {
  const data = await commandCenterFetch<DashboardData>("/v1/dashboard");
  const counts = data.readiness.counts ?? {};
  const changeCounts = data.changes.counts ?? {};
  const changeEvents = data.changes.events ?? [];
  const generatedAt = new Date(data.generated_at);
  const generatedAtLabel = new Intl.DateTimeFormat("pt-BR", {
    dateStyle: "long",
    timeStyle: "short",
    timeZone: "America/Sao_Paulo",
  }).format(generatedAt);
  const quickActions = [
    { enabled: data.capabilities.view_readiness, href: "/readiness", label: "Prontidão" },
    { enabled: data.capabilities.view_patrols, href: "/patrols", label: "Patrulhas" },
    { enabled: data.capabilities.view_inbox, href: "/inbox", label: "Inbox" },
    { enabled: data.capabilities.view_changes, href: "/changes", label: "Mudanças" },
  ].filter((action) => action.enabled);
  const activePatrols = data.patrols.length;
  const pendingItems = data.inbox.length;
  const operationalTotal = Object.values(counts).reduce((total, value) => total + Number(value ?? 0), 0);
  return (
    <>
      <LiveDataRefresh intervalMs={10_000} />
      <PageHeader
        code="CC / 01"
        title="Centro de Comando"
        description={<><time dateTime={generatedAt.toISOString()}>{generatedAtLabel}</time> • Situação consolidada</>}
        actions={quickActions.length ? <nav aria-label="Ações rápidas do Centro de Comando" className="quick-action-nav">
          {quickActions.map((action) => <Link className="button button-secondary compact" href={action.href} key={action.href}>{action.label}</Link>)}
        </nav> : undefined}
      />
      <section className="dashboard-command-deck" aria-label="Leitura operacional do Centro de Comando">
        <div className="dashboard-command-intro">
          <span className="technical-index">VISÃO / OPERACIONAL</span>
          <h2>Comando em leitura contínua.</h2>
          <p>O quadro consolida o último snapshot recebido; decisões, registros e encaminhamentos continuam nos módulos responsáveis.</p>
        </div>
        <div className="dashboard-signal-grid">
          <div><span>EFETIVO NO RECORTE</span><strong>{operationalTotal}</strong><small>Estados operacionais atuais</small></div>
          <div className={activePatrols ? "active" : "neutral"}><span>PATRULHAS ATIVAS</span><strong>{activePatrols}</strong><small>{activePatrols ? "Operações acompanhadas agora" : "Nenhuma operação em andamento"}</small></div>
          <div className={pendingItems ? "warning" : "active"}><span>PENDÊNCIAS NO RECORTE</span><strong>{pendingItems}</strong><small>{pendingItems ? "Encaminhar pela caixa administrativa" : "Sem itens recentes na caixa"}</small></div>
        </div>
      </section>
      {(data.discord_links?.primary || data.discord_links?.recruitment) && <section className="command-section" aria-label="Convites Discord">
        <SectionHeader index="01" title="Acesso ao Discord" meta="Links configurados pela Administração" />
        <div className="quick-action-nav">
          {data.discord_links.primary && <a className="button button-primary compact" href={data.discord_links.primary} target="_blank" rel="noreferrer">Servidor principal</a>}
          {data.discord_links.recruitment && <a className="button button-secondary compact" href={data.discord_links.recruitment} target="_blank" rel="noreferrer">Servidor de recrutamento</a>}
        </div>
      </section>}
      <MetricStrip items={[
        { label: "EM PATRULHA", value: counts.ON_PATROL ?? 0, tone: "success" },
        { label: "AGUARDANDO", value: counts.QUEUED ?? 0, tone: "warning" },
        { label: "DISPONÍVEIS", value: counts.AVAILABLE_FOR_PATROL ?? 0 },
        { label: "AUSENTES", value: counts.AWAY ?? 0 },
        { label: "TREINAMENTO", value: counts.IN_TRAINING ?? 0 },
        { label: "SUSPENSOS", value: counts.SUSPENDED ?? 0, tone: "danger" },
      ]} />

      {(data.weekly_history || data.health) && <div className="dashboard-evidence-grid">
        {data.weekly_history && <WeeklyServiceChart periods={data.weekly_history.periods} timezone={data.weekly_history.timezone} />}
        {data.health && <RequestHealth components={data.health.components} />}
      </div>}

      {data.status?.components?.length ? <section className="command-section system-health" aria-label="Saúde dos componentes do sistema">
        <SectionHeader index="01" title="Estados declarados dos módulos" meta={data.status.updated_at ? `Registro: ${dateTime(data.status.updated_at)}` : "Instante não informado"} />
        <div className="system-health-grid">
          {data.status.components.map((component) => <div key={String(component.component_key)}>
            <span>{String(component.label ?? component.component_key)}</span>
            <Status value={component.state ?? "UNKNOWN"} />
            <small>{String(component.summary ?? "Monitoramento sem resumo.")}</small>
          </div>)}
        </div>
      </section> : null}

      <div className="dashboard-grid">
        <section className="command-section patrol-sector">
          <SectionHeader index="02" title="Patrulhas em andamento" meta={`${data.patrols.length} operações ativas`} />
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
          <SectionHeader index="03" title="Pendências" meta={`${data.inbox.length} itens recentes`} />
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
          <SectionHeader index="04" title="Fila operacional" meta="Ordem FIFO" />
          {data.queue.length ? <ol aria-label="Fila operacional em ordem FIFO" className="queue-list">{data.queue.slice(0, 8).map((entry, index) => (
            <li key={String(entry.id)}><code>{String(index + 1).padStart(2, "0")}</code><strong>{String(entry.mta_nick ?? entry.discord_id)}</strong><time dateTime={isoDuration(data.generated_at - Number(entry.queue_entered_at ?? data.generated_at))}>{duration(data.generated_at - Number(entry.queue_entered_at ?? data.generated_at))}</time></li>
          ))}</ol> : <EmptyState title="Fila vazia" detail="Nenhum militar aguarda formação de patrulha." />}
        </section>
        {data.capabilities.view_changes && <section className="command-section briefing-sector">
          <SectionHeader index="05" title="Briefing de mudanças" meta="Últimos 7 dias" />
          <ul aria-label="Resumo de mudanças dos últimos 7 dias" className="briefing-lines">
            {Object.entries(changeCounts).slice(0, 6).map(([key, value]) => (
              <li key={key}><Activity size={14} aria-hidden="true" /><span>{label(key)}</span><strong>{String(value)}</strong></li>
            ))}
            {!Object.keys(changeCounts).length && <li><ShieldAlert size={14} aria-hidden="true" /><span>Sem alterações registradas</span></li>}
          </ul>
        </section>}
      </div>

      {data.capabilities.view_changes && <section className="command-section dashboard-activity">
        <SectionHeader index="06" title="Atividade recente" meta={`${changeEvents.length} eventos no período`} />
        <Timeline
          emptyText="Nenhuma alteração recente registrada."
          items={changeEvents.slice(0, 6).map((event, index) => ({
            dateTime: isoDateTime(event.created_at),
            key: String(event.id ?? `${event.event_type}-${index}`),
            marker: <Activity size={14} />,
            time: dateTime(Number(event.created_at)),
            title: [
              label(event.event_type),
              label(event.aggregate_type),
              String(event.aggregate_id ?? "—"),
            ].join(" · "),
          }))}
          label="Atividade recente"
        />
        <Link className="text-link" href="/changes">Abrir histórico completo <ArrowRight size={15} /></Link>
      </section>}
    </>
  );
}
