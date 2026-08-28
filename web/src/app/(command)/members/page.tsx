import Link from "next/link";

import { DataTable, EmptyState, FilterBar, MetricStrip, PageHeader, SectionHeader, Status } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, duration } from "@/lib/format";

type Row = Record<string, unknown>;
const MEMBER_STATUSES = ["PENDING", "ACTIVE", "AWAY", "RESERVE", "SUSPENDED", "DISMISSED"] as const;
const ALLOWED_MEMBER_STATUSES = new Set<string>(MEMBER_STATUSES);

function memberFunction(row: Row): string {
  if (typeof row.primary_position_name === "string" && row.primary_position_name.trim()) {
    return row.primary_position_name;
  }
  const functions = Array.isArray(row.functions) ? row.functions : [];
  const primary = functions.find((item) => (
    item && typeof item === "object" && "is_primary" in item
      && (item.is_primary === true || item.is_primary === 1)
  ));
  const value = primary ?? functions[0];
  if (!value || typeof value !== "object") return "Sem função registrada";
  return String("name" in value ? value.name : "code" in value ? value.code : "Sem função registrada");
}

export default async function MembersPage({ searchParams }: PageProps<"/members">) {
  const query = await searchParams;
  const search = typeof query.search === "string" ? query.search.trim().slice(0, 100) : "";
  const requestedStatus = typeof query.member_status === "string"
    ? query.member_status.trim().toUpperCase()
    : "";
  const memberStatus = ALLOWED_MEMBER_STATUSES.has(requestedStatus) ? requestedStatus : "";
  const params = new URLSearchParams();
  if (search) params.set("search", search);
  if (memberStatus) params.set("member_status", memberStatus);
  params.set("limit", "250");
  const rows = await commandCenterFetch<Row[]>(`/v1/members?${params.toString()}`);
  const hierarchy = new Map<string, { level: number; name: string; prefix: string; rows: Row[] }>();
  for (const row of rows) {
    const level = Number.isFinite(Number(row.rank_level)) ? Number(row.rank_level) : -1;
    const name = String(row.rank_name ?? "Sem patente");
    const prefix = String(row.rank_prefix ?? "—");
    const key = `${level}:${name}:${prefix}`;
    const group = hierarchy.get(key);
    if (group) group.rows.push(row);
    else hierarchy.set(key, { level, name, prefix, rows: [row] });
  }
  const rankGroups = [...hierarchy.values()].sort((left, right) => (
    right.level - left.level || left.name.localeCompare(right.name, "pt-BR")
  ));
  const activeCount = rows.filter((row) => row.status === "ACTIVE").length;
  const divergenceCount = rows.filter((row) => row.rank_sync_status !== "SYNCED").length;
  return <>
    <PageHeader code="EF / 01" title="Efetivo" description="Quadro funcional, identidade, atividade e vínculo de patente." />
    <section className="roster-command-deck" aria-label="Resumo do efetivo">
      <div><span className="technical-index">EFETIVO / LEITURA</span><h2>Quadro, vínculo e presença.</h2><p>O recorte pesquisado preserva a identidade operacional de cada militar e aponta divergências para revisão humana.</p></div>
      <div className="roster-signal-grid"><div><span>NO RECORTE</span><strong>{rows.length}</strong><small>Registros consultados</small></div><div className="active"><span>ATIVOS</span><strong>{activeCount}</strong><small>Vínculo operacional atual</small></div><div className={divergenceCount ? "warning" : "neutral"}><span>DIVERGÊNCIAS</span><strong>{divergenceCount}</strong><small>{divergenceCount ? "Exigem revisão de identidade" : "Nenhum sinal no recorte"}</small></div></div>
    </section>
    <MetricStrip items={[
      { label: "RESULTADOS", value: rows.length },
      { label: "ATIVOS", value: rows.filter((row) => row.status === "ACTIVE").length, tone: "success" },
      { label: "AUSENTES", value: rows.filter((row) => row.status === "AWAY").length },
      { label: "DIVERGÊNCIAS", value: rows.filter((row) => row.rank_sync_status !== "SYNCED").length, tone: "warning" },
    ]} />
    <section className="command-section members-hierarchy-section">
      <SectionHeader index="01" title="Hierarquia do efetivo" meta={`${rankGroups.length} faixas ocupadas nos resultados`} />
      <FilterBar label="Filtros do efetivo">
        <input
          aria-label="Pesquisar por militar, Discord ID ou ID BGR"
          defaultValue={search}
          maxLength={100}
          name="search"
          placeholder="Militar, Discord ID ou ID BGR"
          type="search"
        />
        <select aria-label="Filtrar por situação" defaultValue={memberStatus} name="member_status">
          <option value="">Todas as situações</option>
          {MEMBER_STATUSES.map((status) => <option key={status} value={status}>{status}</option>)}
        </select>
      </FilterBar>
      {rankGroups.length ? <ol aria-label="Hierarquia do efetivo" className="member-hierarchy">
        {rankGroups.map((group) => <li key={`${group.level}:${group.name}:${group.prefix}`}>
          <header>
            <div><span>Nível {group.level >= 0 ? group.level : "—"}</span><strong>{group.name}</strong></div>
            <code>{group.prefix}</code>
          </header>
          <p>{group.rows.length} {group.rows.length === 1 ? "militar" : "militares"}</p>
          <div className="member-hierarchy-people">
            {group.rows.map((row) => <Link href={`/members/${String(row.discord_id)}`} key={String(row.discord_id)}>
              <strong>{String(row.rank_prefix ?? "")} {String(row.mta_nick)}</strong>
              <span>{memberFunction(row)} · {String(row.status ?? "UNKNOWN")}</span>
            </Link>)}
          </div>
        </li>)}
      </ol> : <EmptyState
        title="Nenhuma faixa hierárquica encontrada."
        detail="Ajuste a busca ou a situação para consultar outro recorte do efetivo."
      />}
    </section>
    <section className="command-section">
      <SectionHeader index="02" title="Relação pesquisável" meta="Selecione um militar para abrir o dossiê" />
      <DataTable
        caption="Relação pesquisável do efetivo"
        emptyDetail="Nenhum militar corresponde aos filtros atuais."
        emptyTitle="Relação do efetivo vazia"
        rows={rows}
        rowKey="discord_id"
        columns={[
        { key: "discord_id", label: "IDENTIFICAÇÃO", render: (row) => <Link className="member-link" href={`/members/${String(row.discord_id)}`}><strong>{String(row.rank_prefix ?? "")} {String(row.mta_nick)}</strong><code>ID {String(row.character_id ?? "—")}</code></Link> },
        { key: "rank_name", label: "PATENTE" },
        { key: "primary_position_name", label: "FUNÇÃO", render: memberFunction },
        { key: "status", label: "STATUS", render: (row) => <Status value={row.status} /> },
        { key: "valid_hours_ms", label: "HORAS VÁLIDAS", render: (row) => duration(Number(row.valid_hours_ms)) },
        { key: "patrols", label: "PATRULHAS" },
        { key: "last_activity_at", label: "ÚLTIMA ATIVIDADE", render: (row) => row.last_activity_at ? dateTime(Number(row.last_activity_at)) : "—" },
        { key: "rank_sync_status", label: "IDENTIDADE", render: (row) => <Status value={row.rank_sync_status} /> },
      ]} />
    </section>
  </>;
}
