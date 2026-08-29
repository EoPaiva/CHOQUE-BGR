import Link from "next/link";

import { DataTable, MetricStrip, PageHeader, SectionHeader, Status } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, duration } from "@/lib/format";

type Row = Record<string, unknown>;

export default async function MembersPage({ searchParams }: { searchParams?: Promise<Record<string, string | string[] | undefined>> } = {}) {
  const params = searchParams ? await searchParams : {};
  const search = typeof params.search === "string" ? params.search : "";
  const memberStatus = typeof params.status === "string" ? params.status : "";
  const query = new URLSearchParams();
  if (search) query.set("search", search);
  if (memberStatus) query.set("member_status", memberStatus);
  const rows = await commandCenterFetch<Row[]>(`/v1/members${query.size ? `?${query}` : ""}`);
  return <>
    <PageHeader code="EF / 01" title="Efetivo" description="Quadro funcional, identidade, atividade e vínculo de patente." />
    <MetricStrip items={[
      { label: "EFETIVO LISTADO", value: rows.length },
      { label: "ATIVOS", value: rows.filter((row) => row.status === "ACTIVE").length, tone: "success" },
      { label: "AUSENTES", value: rows.filter((row) => row.status === "AWAY").length },
      { label: "DIVERGÊNCIAS", value: rows.filter((row) => row.rank_sync_status !== "SYNCED").length, tone: "warning" },
    ]} />
    <section className="command-section">
      <SectionHeader index="01" title="Relação do efetivo" meta="Selecione um membro para abrir o dossiê" />
      <form className="filter-bar" method="get" aria-label="Filtrar efetivo">
        <label>Buscar militar<input name="search" defaultValue={search} placeholder="Nome, ID MTA ou Discord" /></label>
        <label>Situação<select name="status" defaultValue={memberStatus}><option value="">Todas</option><option value="ACTIVE">Ativo</option><option value="AWAY">Ausente</option><option value="RESERVE">Reserva</option><option value="SUSPENDED">Suspenso</option></select></label>
        <button className="button button-primary" type="submit">Aplicar filtros</button>
        {(search || memberStatus) && <Link className="text-link" href="/members">Limpar</Link>}
      </form>
      <DataTable caption="Relação do efetivo" rows={rows} columns={[
        { key: "discord_id", label: "IDENTIFICAÇÃO", render: (row) => <Link className="member-link" href={`/members/${String(row.discord_id)}`}><strong>{String(row.rank_prefix ?? "")} {String(row.mta_nick)}</strong><code>ID {String(row.character_id ?? "—")}</code></Link> },
        { key: "rank_name", label: "PATENTE" },
        { key: "status", label: "STATUS", render: (row) => <Status value={row.status} /> },
        { key: "valid_hours_ms", label: "HORAS VÁLIDAS", render: (row) => duration(Number(row.valid_hours_ms)) },
        { key: "patrols", label: "PATRULHAS" },
        { key: "last_activity_at", label: "ÚLTIMA ATIVIDADE", render: (row) => dateTime(Number(row.last_activity_at)) },
        { key: "rank_sync_status", label: "IDENTIDADE", render: (row) => <Status value={row.rank_sync_status} /> },
      ]} />
    </section>
  </>;
}
