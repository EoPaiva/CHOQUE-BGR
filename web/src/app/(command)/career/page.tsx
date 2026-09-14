import Link from "next/link";

import { DataTable, EmptyState, MetricStrip, PageHeader, SectionHeader, StatusLabel } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, duration, label } from "@/lib/format";

type Row = Record<string, unknown>;
const memberStatusLabels: Record<string, string> = {
  ACTIVE: "Em atividade",
  AWAY: "Ausente",
  SUSPENDED: "Suspenso",
  BLOCKED: "Bloqueado",
};
const movementLabels: Record<string, string> = {
  PROMOTION_APPROVED: "Promoção aprovada",
  DEMOTION_APPROVED: "Rebaixamento aprovado",
  PROMOTION: "Promoção",
  DEMOTION: "Rebaixamento",
};
type CareerData = {
  generated_at: number;
  members: Row[];
  movements: Row[];
  officer_applications: Record<string, number>;
  rank_roster: { rank_name: string; total: number; active: number }[];
  member_total: number;
  member_page: number;
  member_page_size: number;
  member_page_count: number;
  active_total: number;
  attention_total: number;
};

export default async function CareerPage({ searchParams }: PageProps<"/career">) {
  const query = await searchParams;
  const rawPage = typeof query.page === "string" ? Number(query.page) : 1;
  const requestedPage = Number.isSafeInteger(rawPage) && rawPage > 0 ? String(rawPage) : "1";
  const data = await commandCenterFetch<CareerData>(`/v1/career?page=${requestedPage}&page_size=10`);
  const members = data.members;
  return <>
    <PageHeader code="EF / 03" title="Gestão de carreira" description="A análise permanece humana; o sistema apresenta o quadro e executa decisões confirmadas." />
    <MetricStrip items={[
      { label: "EFETIVO EM CARREIRA", value: data.member_total },
      { label: "ATIVOS", value: data.active_total, tone: "success" },
      { label: "EXIGEM ATENÇÃO", value: data.attention_total, tone: data.attention_total ? "warning" : undefined },
      { label: "MOVIMENTAÇÕES RECENTES", value: data.movements.length },
      { label: "OFICIALATO NA FILA", value: (data.officer_applications.SUBMITTED ?? 0) + (data.officer_applications.IN_REVIEW ?? 0) + (data.officer_applications.INTERVIEW_REQUIRED ?? 0) },
    ]} />
    <section className="command-section"><SectionHeader index="01" title="Quadro por patente" meta={`${data.rank_roster.length} faixas ocupadas`} />
      {data.rank_roster.length ? <div className="rank-roster">{data.rank_roster.map((rank) => <div key={rank.rank_name}><span>{rank.rank_name}</span><strong>{rank.total}</strong><p>{rank.active} ativos</p></div>)}</div> : <EmptyState title="Nenhum membro em carreira" detail="Cadastros aprovados com vínculo funcional aparecerão neste quadro." />}
    </section>
    <section className="command-section"><SectionHeader index="02" title="Efetivo e elegibilidade" meta="Abra o dossiê para revisar e confirmar uma movimentação" />
      {members.length ? <DataTable caption="Efetivo e elegibilidade" rows={members} rowKey="discord_id" columns={[
        { key: "mta_nick", label: "MILITAR", render: (row) => <Link className="member-link" href={`/members/${String(row.discord_id)}`}><strong>{String(row.rank_prefix ?? "")} {String(row.mta_nick)}</strong><code>ID {String(row.character_id ?? "—")}</code></Link> },
        { key: "rank_name", label: "PATENTE" },
        { key: "status", label: "STATUS", render: (row) => <StatusLabel label={memberStatusLabels[String(row.status)] ?? label(row.status)} tone={row.status === "ACTIVE" ? "success" : row.status === "SUSPENDED" || row.status === "BLOCKED" ? "danger" : "warning"} /> },
        { key: "rank_since", label: "NA PATENTE DESDE", render: (row) => dateTime(Number(row.rank_since)) },
        { key: "valid_hours_ms", label: "HORAS VÁLIDAS", render: (row) => duration(Number(row.valid_hours_ms)) },
        { key: "progression_next_rank_name", label: "PRÓXIMO OBJETIVO", render: (row) => row.progression_next_rank_name ? <span><strong>{String(row.progression_next_rank_name)}</strong><br /><code>{duration(Number(row.valid_hours_ms))} / {duration(Number(row.progression_target_ms))}</code></span> : "Carreira humana" },
        { key: "merit_count", label: "MÉRITOS", render: (row) => <span>{String(row.merit_count)}<br /><code>+{String(row.positive_merit_weight)} / -{String(row.negative_merit_weight)}</code></span> },
        { key: "patrols", label: "PATRULHAS" },
        { key: "active_warnings", label: "ADVERTÊNCIAS", render: (row) => {
          const count = Number(row.active_warnings ?? 0);
          return <StatusLabel label={count ? `${count} ativa${count === 1 ? "" : "s"}` : "Regular"} tone={count ? "warning" : "neutral"} />;
        } },
        { key: "discord_id", label: "AÇÃO", render: (row) => <Link className="text-link inline" href={`/members/${String(row.discord_id)}`}>Analisar dossiê</Link> },
      ]} /> : <EmptyState title="Quadro funcional vazio" detail="Não existe membro cadastrado elegível para gestão de carreira." />}
      {data.member_total > 0 ? <nav aria-label="Páginas do efetivo em carreira" className="admin-table-pagination">
        <span>Mostrando {(data.member_page - 1) * data.member_page_size + 1}–{(data.member_page - 1) * data.member_page_size + members.length} de {data.member_total} · Página {data.member_page} de {data.member_page_count}</span>
        <div>
          {data.member_page > 1 ? <Link className="button button-secondary compact" href={`/career?page=${data.member_page - 1}`}>Anterior</Link> : null}
          {data.member_page < data.member_page_count ? <Link className="button button-secondary compact" href={`/career?page=${data.member_page + 1}`}>Próxima</Link> : null}
        </div>
      </nav> : null}
    </section>
    <section className="command-section"><SectionHeader index="03" title="Movimentações recentes" meta={`${data.movements.length} registros`} />
      {data.movements.length ? <DataTable caption="Movimentações recentes" rows={data.movements} columns={[
        { key: "created_at", label: "DATA", render: (row) => dateTime(Number(row.created_at)) },
        { key: "mta_nick", label: "MILITAR", render: (row) => <Link className="member-link" href={`/members/${String(row.discord_id)}`}><strong>{String(row.mta_nick)}</strong><code>{String(row.discord_id)}</code></Link> },
        { key: "action_type", label: "MOVIMENTO", render: (row) => <strong>{movementLabels[String(row.action_type)] ?? label(row.action_type)}</strong> },
        { key: "from_rank_name", label: "ORIGEM" },
        { key: "to_rank_name", label: "DESTINO" },
        { key: "reason", label: "MOTIVO" },
      ]} /> : <EmptyState title="Nenhuma movimentação registrada" detail="O quadro está correto; promoções e rebaixamentos confirmados passarão a compor esta trilha." />}
    </section>
  </>;
}
