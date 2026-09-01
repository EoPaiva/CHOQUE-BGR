import Link from "next/link";
import { redirect } from "next/navigation";
import { ActivityAnalyticsChart } from "@/components/activity-analytics-chart";
import { ActivityHeatmap } from "@/components/activity-heatmap";
import { EmptyState, MetricStrip, PageHeader } from "@/components/ui";
import { CommandCenterApiError, commandCenterFetch } from "@/lib/api";
import { analyticsTime, type AnalyticsData } from "@/lib/activity-analytics";
import { duration } from "@/lib/format";
import styles from "./analytics.module.css";

const presets = { "24h": "24H", "7d": "7D", "30d": "30D", "90d": "3M · 90 dias", "180d": "6M · 180 dias", "365d": "1A · 365 dias", all: "Tudo", custom: "Personalizado" };
const grains = { hour: "Hora", day: "Dia", week: "Semana", month: "Mês" };
type Params = Record<string, string | string[] | undefined>;

export default async function AnalyticsPage({ searchParams }: { searchParams?: Promise<Params> } = {}) {
  const query = await searchParams ?? {};
  const period = typeof query.period === "string" && Object.hasOwn(presets, query.period) ? query.period : "30d";
  const granularity = typeof query.granularity === "string" && Object.hasOwn(grains, query.granularity) ? query.granularity : (period === "all" ? "month" : period === "24h" ? "hour" : "day");
  const start = typeof query.start === "string" ? query.start.slice(0, 10) : "";
  const end = typeof query.end === "string" ? query.end.slice(0, 10) : "";
  const params = new URLSearchParams({ period, granularity });
  if (period === "custom") { params.set("start", start); params.set("end", end); }
  let data: AnalyticsData | null = null;
  let notice = "";
  try { data = await commandCenterFetch<AnalyticsData>(`/v1/analytics/activity?${params}`); }
  catch (error) {
    if (!(error instanceof CommandCenterApiError)) throw error;
    if (error.status === 401) redirect("/login?reauth=1&returnTo=%2Fanalytics");
    if (error.status === 403) redirect("/access-denied");
    if (error.status === 400 || error.status === 422) notice = "Não foi possível consultar esse recorte. Confira as datas e use um período menor ou uma granularidade maior (máximo de 400 intervalos e 50.000 registros com comparação).";
    else if (error.status === 404) notice = "Analytics Global ainda não está disponível na API deste ambiente. Os relatórios operacionais continuam acessíveis pelo botão acima.";
    else throw error;
  }
  const sessionStats = data?.session_stats;
  const newMemberActivity = data?.new_member_activity;
  const retention = data?.retention;
  const records = data?.records;
  const anomalies = data?.anomalies ?? [];
  const administrativeActivity = data?.administrative_activity;
  const tagActivity = data?.tag_activity;
  const formProcessing = data?.form_processing;
  const administrativeProfiles = data?.administrative_profiles ?? [];
  const pulse = data?.pulse;
  const dimensions = data?.dimensions;
  return <div className={styles.page}>
    <PageHeader code="INT / 03" title="Analytics Global" description="Atividade histórica da corporação. Dados medidos, contexto explícito." actions={<Link className="button button-secondary" href="/reports">Relatórios operacionais</Link>} />
    <div className={styles.filters}>
      <form method="get" aria-label="Filtros de Analytics">
        <label>Período<select name="period" defaultValue={period}>{Object.entries(presets).map(([value, text]) => <option key={value} value={value}>{text}</option>)}</select></label>
        <label>Granularidade<select name="granularity" defaultValue={granularity}>{Object.entries(grains).map(([value, text]) => <option key={value} value={value}>{text}</option>)}</select></label>
        <label>Início personalizado<input type="date" name="start" defaultValue={start} /></label>
        <label>Fim personalizado<input type="date" name="end" defaultValue={end} /></label>
        <button className="button button-secondary" type="submit">Aplicar filtros</button>
      </form>
    </div>
    {notice && <p role="alert" className="data-provenance">{notice}</p>}
    {data && <>
      <p className="data-provenance">Fonte: segmentos e ajustes canônicos · {data.timezone} · snapshot {analyticsTime(data.generated_at, data.timezone)}.</p>
      <p className="data-provenance">Recorte: {analyticsTime(data.start_at, data.timezone)} até {analyticsTime(data.end_at, data.timezone)} (fim exclusivo). Datas personalizadas incluem o último dia até o instante da consulta.</p>
      <MetricStrip items={[
        { label: "HORAS EM SEGMENTOS", value: duration(data.summary.segment_ms), tone: "success" },
        { label: "TOTAL AJUSTADO", value: duration(data.summary.total_ms) },
        { label: "AJUSTES MANUAIS", value: `${data.summary.adjustment_ms < 0 ? "−" : "+"}${duration(Math.abs(data.summary.adjustment_ms))}` },
        { label: "MILITARES COM ATIVIDADE", value: data.summary.member_count },
        { label: "SESSÕES COM ATIVIDADE", value: data.summary.session_count },
      ]} />
      {data.has_records && sessionStats && <section className={`command-section ${styles.sessions}`} aria-label="Analytics de sessões">
        <div className={styles.sessionsHeader}><div><span className="technical-index">19 / SESSÕES</span><h2>Como as sessões se distribuem</h2><p>Duração medida pela soma dos segmentos válidos. Pausas e intervalos fora do ponto não entram no cálculo.</p></div><span className="data-provenance">{sessionStats.count.toLocaleString("pt-BR")} sessões no recorte</span></div>
        <div className={styles.sessionMetrics}>
          <div><span>MÉDIA</span><strong>{duration(sessionStats.average_ms)}</strong></div>
          <div><span>MEDIANA</span><strong>{duration(sessionStats.median_ms)}</strong></div>
          <div><span>MAIOR SESSÃO</span><strong>{duration(sessionStats.max_ms)}</strong></div>
        </div>
        <div className={styles.distribution} aria-label="Distribuição das durações das sessões">
          {sessionStats.distribution.map((band) => <div className={styles.band} key={band.key}><div className={styles.bandLabel}><span>{band.label}</span><strong>{band.count.toLocaleString("pt-BR")}</strong></div><div className={styles.bandTrack}><span style={{ width: `${sessionStats.count ? Math.max(band.count / sessionStats.count * 100, band.count ? 2 : 0) : 0}%` }} /></div></div>)}
        </div>
      </section>}
      {newMemberActivity && <section className={`command-section ${styles.cohort}`} aria-label="Novos membros e atividade">
        <div className={styles.sessionsHeader}><div><span className="technical-index">20 / CONVERSÃO</span><h2>Novos membros × atividade</h2><p>Funil factual do cadastro até o primeiro serviço e os marcos de horas. A continuidade considera atividade registrada após 30 dias.</p></div><span className="data-provenance">{newMemberActivity.registered.toLocaleString("pt-BR")} cadastrados</span></div>
        <div className={styles.funnel}>
          {[
            ["CADASTRADOS", newMemberActivity.registered],
            ["BATERAM PONTO", newMemberActivity.started_service],
            ["ATINGIRAM 5H", newMemberActivity.reached_5h],
            ["ATINGIRAM 10H", newMemberActivity.reached_10h],
            ["ATIVOS APÓS 30 DIAS", newMemberActivity.active_after_30d],
          ].map(([label, value], index) => <div className={styles.funnelItem} key={label}><span>{String(label)}</span><strong>{Number(value).toLocaleString("pt-BR")}</strong>{index < 4 && <span className={styles.funnelArrow} aria-hidden="true">→</span>}</div>)}
        </div>
        <p className="data-provenance">{newMemberActivity.eligible_after_30d.toLocaleString("pt-BR")} cadastros já completaram 30 dias de histórico; os demais ainda não entram nesse indicador.</p>
      </section>}
      {retention && <section className={`command-section ${styles.cohort}`} aria-label="Retenção mensal">
        <div className={styles.sessionsHeader}><div><span className="technical-index">21 / RETENÇÃO</span><h2>Atividade que permanece</h2><p>Percentual de militares com segmento válido que também aparecem no período seguinte. O último período fica sem base até existir um mês posterior.</p></div><span className="data-provenance">Critério: atividade válida</span></div>
        <div className={styles.retentionList}>{retention.periods.map((period) => <div className={styles.retentionRow} key={period.start_at}><span>{new Intl.DateTimeFormat("pt-BR", { timeZone: data.timezone, month: "short", year: "numeric" }).format(period.start_at)}</span><strong>{period.retention_percent == null ? "Sem base" : `${period.retention_percent.toLocaleString("pt-BR")} %`}</strong><small>{period.active_count.toLocaleString("pt-BR")} ativos · {period.next_active_count == null ? "aguardando próximo período" : `${period.retained_count?.toLocaleString("pt-BR")} mantidos`}</small></div>)}</div>
      </section>}
      {records && <section className={`command-section ${styles.cohort}`} aria-label="Recordes globais">
        <div className={styles.sessionsHeader}><div><span className="technical-index">22 / RECORDES</span><h2>Recordes do recorte</h2><p>Máximos observados nos segmentos válidos armazenados. São indicadores descritivos, sem decisão automática.</p></div></div>
        <div className={styles.recordGrid}>
          <div><span>MAIOR DIA</span><strong>{duration(records.max_hours_day_ms)}</strong></div>
          <div><span>PICO SIMULTÂNEO</span><strong>{records.max_simultaneous_members.toLocaleString("pt-BR")}</strong><small>militares</small></div>
          <div><span>MAIOR SEMANA</span><strong>{duration(records.max_weekly_activity_ms)}</strong></div>
          <div><span>MAIS ATIVOS / DIA</span><strong>{records.max_active_members_day.toLocaleString("pt-BR")}</strong></div>
          <div><span>MAIS SESSÕES / DIA</span><strong>{records.max_sessions_day.toLocaleString("pt-BR")}</strong></div>
          <div><span>SEQUÊNCIA ATIVA</span><strong>{records.longest_active_day_streak.toLocaleString("pt-BR")}</strong><small>dias consecutivos</small></div>
        </div>
      </section>}
      {anomalies.length > 0 && <section className={`command-section ${styles.alerts}`} aria-label="Sinais informativos"><div className={styles.sessionsHeader}><div><span className="technical-index">23 / SINAIS</span><h2>Indicadores fora do padrão</h2><p>Leituras estatísticas para investigação. Não geram punição, promoção ou classificação automática.</p></div></div><div className={styles.alertList}>{anomalies.map((item) => <div key={item.code}><span aria-hidden="true">!</span><p>{item.message}</p></div>)}</div></section>}
      {administrativeActivity && <section className={`command-section ${styles.cohort}`} aria-label="Atividade administrativa"><div className={styles.sessionsHeader}><div><span className="technical-index">24 / AUDITORIA</span><h2>Atividade administrativa</h2><p>Eventos registrados no período, com saúde de entrega. Identidades, motivos e payloads permanecem protegidos no módulo de auditoria.</p></div><span className="data-provenance">{administrativeActivity.total.toLocaleString("pt-BR")} eventos</span></div><div className={styles.auditMetrics}><span>ENTREGUES <strong>{administrativeActivity.delivered.toLocaleString("pt-BR")}</strong></span><span>PENDENTES <strong>{administrativeActivity.pending.toLocaleString("pt-BR")}</strong></span><span>FALHOS <strong>{administrativeActivity.failed.toLocaleString("pt-BR")}</strong></span></div>{administrativeActivity.actions.length > 0 && <details><summary className="data-provenance">Ações mais frequentes</summary><ul className={styles.actionList}>{administrativeActivity.actions.map((item) => <li key={item.action}><span>{item.action}</span><strong>{item.count.toLocaleString("pt-BR")}</strong></li>)}</ul></details>}</section>}
      {tagActivity && <section className={`command-section ${styles.cohort}`} aria-label="Aplicação de tags"><div className={styles.sessionsHeader}><div><span className="technical-index">25 / TAGS</span><h2>Quem mais aplica tags</h2><p>Ranking por aplicações concluídas no período, derivado dos eventos imutáveis do módulo de Tags.</p></div><span className="data-provenance">{tagActivity.total.toLocaleString("pt-BR")} aplicações</span></div>{tagActivity.responsibles.length > 0 ? <ol className={styles.actionList}>{tagActivity.responsibles.map((item) => <li key={item.responsible_id}><span>Responsável <bdi>{item.responsible_id}</bdi></span><strong>{item.count.toLocaleString("pt-BR")}</strong></li>)}</ol> : <p className="data-provenance">Nenhuma aplicação concluída no recorte.</p>}</section>}
      {formProcessing && <section className={`command-section ${styles.cohort}`} aria-label="Processamento de formulários"><div className={styles.sessionsHeader}><div><span className="technical-index">26–28 / PROCESSAMENTO</span><h2>Formulários e distribuição do trabalho</h2><p>Decisões de recrutamento no período. Taxas percentuais aparecem somente com pelo menos {formProcessing.minimum_rate_sample} decisões por responsável.</p></div><span className="data-provenance">{formProcessing.total.toLocaleString("pt-BR")} processados</span></div><div className={styles.recordGrid}><div><span>TEMPO MÉDIO</span><strong>{duration(formProcessing.average_ms)}</strong></div><div><span>MEDIANA</span><strong>{duration(formProcessing.median_ms)}</strong></div><div><span>MAIS RÁPIDO</span><strong>{duration(formProcessing.fastest_ms)}</strong></div><div><span>MAIS ANTIGO PENDENTE</span><strong>{formProcessing.oldest_pending_ms == null ? "Sem pendência" : duration(formProcessing.oldest_pending_ms)}</strong></div><div><span>ACIMA DE {duration(formProcessing.sla_ms)}</span><strong>{formProcessing.above_sla.toLocaleString("pt-BR")}</strong></div><div><span>PARTICIPAÇÃO TOP 3</span><strong>{formProcessing.top_three_share_percent == null ? "Sem base" : `${formProcessing.top_three_share_percent.toLocaleString("pt-BR")} %`}</strong></div></div>{formProcessing.processors.length > 0 && <details><summary className="data-provenance">Ranking por responsável</summary><ul className={styles.processorList}>{formProcessing.processors.map((item) => <li key={item.responsible_id}><span><bdi>{item.responsible_id}</bdi><small>{item.accepted} aceitos · {item.rejected} negados</small></span><strong>{item.processed} processados</strong><em>{item.approval_rate_percent == null ? "amostra pequena" : `${item.approval_rate_percent.toLocaleString("pt-BR")} % aprovação`}</em></li>)}</ul></details>}</section>}
      {administrativeProfiles.length > 0 && <section className={`command-section ${styles.cohort}`} aria-label="Perfis administrativos"><div className={styles.sessionsHeader}><div><span className="technical-index">29 / PERFIS</span><h2>Perfil analítico administrativo</h2><p>Distribuição histórica das ações auditadas por responsável e categoria. Use como contexto operacional, não como avaliação de qualidade.</p></div></div><ul className={styles.processorList}>{administrativeProfiles.map((profile) => <li key={profile.responsible_id}><span><bdi>{profile.responsible_id}</bdi><small>{Object.entries(profile.categories).map(([category, count]) => `${category}: ${count}`).join(" · ")}</small></span><strong>{profile.total.toLocaleString("pt-BR")} ações</strong></li>)}</ul></section>}
      {pulse && <section className={`command-section ${styles.cohort}`} aria-label="Pulso operacional"><div className={styles.sessionsHeader}><div><span className="technical-index">30 / PULSO</span><h2>Pulso da Choque</h2><p>Snapshot objetivo do estado operacional atual. Sem previsão: os números refletem somente segmentos válidos armazenados.</p></div><span className="data-provenance">{analyticsTime(pulse.as_of, data.timezone)}</span></div><div className={styles.recordGrid}><div><span>EM SERVIÇO AGORA</span><strong>{pulse.active_now.toLocaleString("pt-BR")}</strong><small>militares</small></div><div><span>HORAS ACUMULADAS HOJE</span><strong>{duration(pulse.today_total_ms)}</strong></div><div><span>HORAS EM SEGMENTOS HOJE</span><strong>{duration(pulse.today_segment_ms)}</strong></div></div></section>}
      {dimensions && <section className={`command-section ${styles.cohort}`} aria-label="Atividade por patente e setor"><div className={styles.sessionsHeader}><div><span className="technical-index">31 / DIMENSÕES</span><h2>Onde a atividade acontece</h2><p>Horas medidas por patente e setor funcional, sem expor identidades individuais.</p></div></div><div className={styles.dimensionGrid}>{([['rank', 'POR PATENTE'], ['position', 'POR SETOR']] as const).map(([key, title]) => <div key={key}><h3>{title}</h3>{dimensions[key].length ? <ul className={styles.actionList}>{dimensions[key].map((item) => <li key={item.label}><span>{item.label}<small>{item.member_count.toLocaleString("pt-BR")} militares · {item.session_count.toLocaleString("pt-BR")} sessões</small></span><strong>{duration(item.segment_ms)}</strong></li>)}</ul> : <p className="data-provenance">Sem atividade no recorte.</p>}</div>)}</div></section>}
      <section className="reports-command-deck" aria-label="Comparação de períodos">
        <div><span className="technical-index">CONTEXTO / HISTÓRICO</span><h2>{data.comparison ? "Atual × anterior" : "Todo o histórico armazenado"}</h2><p>{data.comparison ? `Janela anterior: ${analyticsTime(data.comparison.start_at, data.timezone)} até ${analyticsTime(data.comparison.end_at, data.timezone)}. Mesmo tempo decorrido, não necessariamente o mesmo efetivo.` : "Sem comparação artificial com um período anterior ao histórico consultado."}</p></div>
        <div className="reports-signal"><span>VARIAÇÃO DO TOTAL AJUSTADO</span><strong>{data.comparison?.change_percent != null ? `${data.comparison.change_percent > 0 ? "+" : ""}${data.comparison.change_percent.toLocaleString("pt-BR")}%` : "Sem base"}</strong><small>{data.comparison ? `${duration(data.comparison.previous.total_ms)} no período anterior` : "Comparação não aplicável"}</small></div>
      </section>
      {!data.has_records ? <EmptyState title="Sem registros no recorte" detail="Não há segmentos válidos ou ajustes registrados nesta janela. Isso não comprova inatividade nem cobertura histórica completa." /> : <ActivityAnalyticsChart key={`${data.start_at}-${data.end_at}-${data.granularity}`} periods={data.periods} timezone={data.timezone} />}
      {data.heatmap && <ActivityHeatmap heatmap={data.heatmap} timezone={data.timezone} />}
      <details className="command-section"><summary className="data-provenance">Como interpretar os números</summary><p className="data-provenance">Cada sessão ou militar conta uma vez no resumo, mesmo aparecendo em vários intervalos. Horas são calculadas pelos segmentos válidos, excluindo pausas. O intervalo atual pode estar em andamento. Ajustes seguem a data inicial da sessão e não são distribuídos no gráfico; o total ajustado tem mínimo zero por militar no período. A consulta cobre apenas registros armazenados, sem garantia de retenção completa. Não há previsão, avaliação individual ou punição automática.</p></details>
    </>}
  </div>;
}
