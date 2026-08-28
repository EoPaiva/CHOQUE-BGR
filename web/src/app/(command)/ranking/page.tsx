import Link from "next/link";

import { EmptyState, FilterBar, PageHeader, SectionHeader, Status } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, duration, isoDateTime } from "@/lib/format";

type RankingItem = { discord_id: string; mta_nick: string; rank_name: string | null; status: string; total_ms: number; position: number };
type RankingData = { period: string; timezone: string; start_at: number; end_at: number; search: string; limit: number; offset: number; total: number; items: RankingItem[] };
const periods = new Set(["today", "week", "month", "total"]);

export default async function RankingPage({ searchParams }: PageProps<"/ranking">) {
  const query = await searchParams;
  const requestedPeriod = typeof query.period === "string" ? query.period : "week";
  const period = periods.has(requestedPeriod) ? requestedPeriod : "week";
  const search = typeof query.search === "string" ? query.search.trim().slice(0, 100) : "";
  const requestedPage = typeof query.page === "string" ? Number(query.page) : 1;
  const page = Number.isInteger(requestedPage) && requestedPage > 0 ? requestedPage : 1;
  const limit = 20;
  const offset = (page - 1) * limit;
  const endpoint = `/v1/ranking?period=${period}&limit=${limit}&offset=${offset}${search ? `&search=${encodeURIComponent(search)}` : ""}`;
  const data = await commandCenterFetch<RankingData>(endpoint);
  const pageCount = Math.max(1, Math.ceil(data.total / data.limit));
  const link = (target: number) => `/ranking?period=${period}&page=${target}${search ? `&search=${encodeURIComponent(search)}` : ""}`;
  return <>
    <PageHeader code="OP / RANKING" title="Ranking de horas" description={<>Período <time dateTime={isoDateTime(data.start_at)}>{data.start_at ? dateTime(data.start_at) : "desde o início"}</time> — <time dateTime={isoDateTime(data.end_at)}>{dateTime(data.end_at)}</time>.</>} />
    <section className="ranking-command-deck" aria-label="Resumo do ranking"><div><span className="technical-index">OPERAÇÃO / DESEMPENHO</span><h2>Posição exige contexto.</h2><p>O ranking considera exclusivamente tempo válido. Situações funcionais e decisões humanas permanecem nos módulos responsáveis.</p></div><div className="ranking-signal"><span>EFETIVO NO RECORTE</span><strong>{data.total}</strong><small>Página {page} de {pageCount}</small></div></section>
    <section className="command-section ranking-workspace"><SectionHeader index="01" title="Classificação" meta={`${data.items.length} posições nesta página`} />
      <FilterBar label="Filtros do ranking"><label>Período<select aria-label="Selecionar período do ranking" defaultValue={period} name="period"><option value="today">Hoje</option><option value="week">Semana</option><option value="month">Mês</option><option value="total">Total</option></select></label><label>Pesquisar<input aria-label="Pesquisar no ranking" defaultValue={search} maxLength={100} name="search" placeholder="Nome ou Discord ID" type="search" /></label></FilterBar>
      {data.items.length ? <ol className="ranking-list" aria-label="Classificação de horas">{data.items.map((row) => <li key={row.discord_id}><code>{String(row.position).padStart(2, "0")}</code><div><strong>{row.mta_nick}</strong><span>{row.rank_name ?? "Sem patente"} · {row.discord_id}</span></div><Status value={row.status} /><strong>{duration(row.total_ms)}</strong></li>)}</ol> : <EmptyState title="Nenhum registro no recorte" detail="Ajuste o período ou a pesquisa para consultar outro recorte." />}
      <nav className="ranking-pagination" aria-label="Paginação do ranking">{page > 1 && <Link className="button button-secondary compact" href={link(page - 1)}>Anterior</Link>}<span>Página {page} de {pageCount}</span>{page < pageCount && <Link className="button button-secondary compact" href={link(page + 1)}>Próxima</Link>}</nav>
    </section>
  </>;
}
