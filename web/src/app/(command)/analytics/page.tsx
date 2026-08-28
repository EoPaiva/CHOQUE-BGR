import Link from "next/link";
import { redirect } from "next/navigation";
import { ActivityAnalyticsChart } from "@/components/activity-analytics-chart";
import { EmptyState, FilterBar, MetricStrip, PageHeader } from "@/components/ui";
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
  return <div className={styles.page}>
    <PageHeader code="INT / 03" title="Analytics Global" description="Atividade histórica da corporação. Dados medidos, contexto explícito." actions={<Link className="button button-secondary" href="/reports">Relatórios operacionais</Link>} />
    <div className={styles.filters}><FilterBar label="Filtros de Analytics">
      <label>Período<select name="period" defaultValue={period}>{Object.entries(presets).map(([value, text]) => <option key={value} value={value}>{text}</option>)}</select></label>
      <label>Granularidade<select name="granularity" defaultValue={granularity}>{Object.entries(grains).map(([value, text]) => <option key={value} value={value}>{text}</option>)}</select></label>
      <label>Início personalizado<input type="date" name="start" defaultValue={start} /></label>
      <label>Fim personalizado<input type="date" name="end" defaultValue={end} /></label>
    </FilterBar></div>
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
      <section className="reports-command-deck" aria-label="Comparação de períodos">
        <div><span className="technical-index">CONTEXTO / HISTÓRICO</span><h2>{data.comparison ? "Atual × anterior" : "Todo o histórico armazenado"}</h2><p>{data.comparison ? `Janela anterior: ${analyticsTime(data.comparison.start_at, data.timezone)} até ${analyticsTime(data.comparison.end_at, data.timezone)}. Mesmo tempo decorrido, não necessariamente o mesmo efetivo.` : "Sem comparação artificial com um período anterior ao histórico consultado."}</p></div>
        <div className="reports-signal"><span>VARIAÇÃO DO TOTAL AJUSTADO</span><strong>{data.comparison?.change_percent != null ? `${data.comparison.change_percent > 0 ? "+" : ""}${data.comparison.change_percent.toLocaleString("pt-BR")}%` : "Sem base"}</strong><small>{data.comparison ? `${duration(data.comparison.previous.total_ms)} no período anterior` : "Comparação não aplicável"}</small></div>
      </section>
      {!data.has_records ? <EmptyState title="Sem registros no recorte" detail="Não há segmentos válidos ou ajustes registrados nesta janela. Isso não comprova inatividade nem cobertura histórica completa." /> : <ActivityAnalyticsChart key={`${data.start_at}-${data.end_at}-${data.granularity}`} periods={data.periods} timezone={data.timezone} />}
      <details className="command-section"><summary className="data-provenance">Como interpretar os números</summary><p className="data-provenance">Cada sessão ou militar conta uma vez no resumo, mesmo aparecendo em vários intervalos. Horas são calculadas pelos segmentos válidos, excluindo pausas. O intervalo atual pode estar em andamento. Ajustes seguem a data inicial da sessão e não são distribuídos no gráfico; o total ajustado tem mínimo zero por militar no período. A consulta cobre apenas registros armazenados, sem garantia de retenção completa. Não há previsão, avaliação individual ou punição automática.</p></details>
    </>}
  </div>;
}
