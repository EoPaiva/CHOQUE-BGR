import { Clock3, Radio, Search, ShieldCheck } from "lucide-react";
import Link from "next/link";

import { EmptyState, MetricStrip, PageHeader, SectionHeader, Status } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, duration } from "@/lib/format";

import styles from "./members.module.css";

type Row = Record<string, unknown>;
type Params = Record<string, string | string[] | undefined>;

function value(params: Params, key: string): string {
  return typeof params[key] === "string" ? params[key].trim() : "";
}

export default async function MembersPage({ searchParams }: { searchParams?: Promise<Params> }) {
  const params = searchParams ? await searchParams : {};
  const search = value(params, "search");
  const memberStatus = value(params, "status");
  const query = new URLSearchParams({ limit: "250" });
  if (search) query.set("search", search);
  if (memberStatus) query.set("member_status", memberStatus);
  const rows = await commandCenterFetch<Row[]>(`/v1/members?${query}`);
  const groups = new Map<string, Row[]>();
  for (const row of rows) {
    const rank = String(row.rank_name ?? "Sem patente");
    groups.set(rank, [...(groups.get(rank) ?? []), row]);
  }

  return <>
    <PageHeader code="EF / 01" title="Efetivo" description="Quadro funcional, identidade, atividade e vínculo de patente." />
    <MetricStrip items={[
      { label: "EFETIVO LISTADO", value: rows.length },
      { label: "ATIVOS", value: rows.filter((row) => row.status === "ACTIVE").length, tone: "success" },
      { label: "AUSENTES", value: rows.filter((row) => row.status === "AWAY").length },
      { label: "DIVERGÊNCIAS", value: rows.filter((row) => row.rank_sync_status !== "SYNCED").length, tone: "warning" },
    ]} />
    <section className="command-section">
      <SectionHeader index="01" title="Relação hierárquica" meta="Selecione um militar para abrir o dossiê" />
      <form aria-label="Filtrar efetivo" className="filter-bar" method="get">
        <label>Buscar militar<Search aria-hidden="true" size={14} /><input defaultValue={search} name="search" placeholder="Nome, ID MTA ou Discord" /></label>
        <label>Situação<select defaultValue={memberStatus} name="status"><option value="">Todas</option><option value="ACTIVE">Ativo</option><option value="AWAY">Ausente</option><option value="RESERVE">Reserva</option><option value="SUSPENDED">Suspenso</option></select></label>
        <button className="button button-primary" type="submit">Aplicar filtros</button>
        {(search || memberStatus) && <Link className="text-link" href="/members">Limpar</Link>}
      </form>
      {rows.length ? <div className={styles.rankGroups}>
        {[...groups.entries()].map(([rank, members], groupIndex) => {
          const headingId = `rank-${groupIndex}`;
          return <section aria-labelledby={headingId} className={styles.rankGroup} key={rank}>
            <header><span>{String(members[0]?.rank_prefix ?? "—")}</span><h2 id={headingId}>{rank}</h2><small>{members.length} militar(es)</small></header>
            <ul aria-label={`Militares em ${rank}`}>
              {members.map((member) => <li key={String(member.discord_id)}>
                <Link aria-label={`Abrir dossiê de ${String(member.mta_nick)}`} href={`/members/${String(member.discord_id)}`}>
                  <div className={styles.identity}><strong>{String(member.mta_nick)}</strong><small>ID MTA · <code>{String(member.character_id ?? "—")}</code></small></div>
                  <div className={styles.position}><ShieldCheck aria-hidden="true" size={14} /><span>{String(member.primary_position_name ?? "Sem função principal")}</span></div>
                  <Status value={member.status} />
                  <div className={styles.metric}><Clock3 aria-hidden="true" size={14} /><span>{duration(Number(member.valid_hours_ms))}</span></div>
                  <div className={`${styles.metric} ${styles.secondaryMetric}`}><Radio aria-hidden="true" size={14} /><span>{String(member.patrols ?? 0)} patrulhas</span></div>
                  <time>{member.last_activity_at ? dateTime(Number(member.last_activity_at)) : "Sem atividade"}</time>
                </Link>
              </li>)}
            </ul>
          </section>;
        })}
      </div> : <EmptyState title="Nenhum militar encontrado" detail={(search || memberStatus) ? "Revise os filtros aplicados." : "O efetivo ainda não possui membros cadastrados."} />}
    </section>
  </>;
}
