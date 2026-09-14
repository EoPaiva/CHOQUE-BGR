import Link from "next/link";

import { DataTable, EmptyState, MetricStrip, PageHeader, SectionHeader, StatusLabel } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime } from "@/lib/format";

type Application = Record<string, unknown>;
type QueuePage = {
  items: Application[];
  total: number;
  page: number;
  page_size: number;
  page_count: number;
  status_counts: Record<string, number>;
};

const statusLabels: Record<string, string> = {
  SUBMITTED: "Aguardando análise",
  IN_REVIEW: "Em análise",
  INTERVIEW_REQUIRED: "Entrevista requerida",
  APPROVED_CONDITIONAL: "Aprovada com condição",
  APPROVED: "Aprovada",
  REJECTED: "Reprovada",
  RETURNED: "Devolvida",
  CANCELLED: "Cancelada",
};
const statuses = Object.keys(statusLabels);

export default async function OfficerCandidaciesPage({ searchParams }: PageProps<"/officer-candidacies">) {
  const query = await searchParams;
  const status = typeof query.status === "string" && statuses.includes(query.status) ? query.status : "";
  const assignedTo = typeof query.assigned_to === "string" ? query.assigned_to : "";
  const rawPage = typeof query.page === "string" ? Number(query.page) : 1;
  const requestedPage = Number.isSafeInteger(rawPage) && rawPage > 0 ? String(rawPage) : "1";
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  if (/^[1-9]\d*$/.test(assignedTo)) params.set("assigned_to", assignedTo);
  params.set("page", requestedPage);
  params.set("page_size", "10");
  const queue = await commandCenterFetch<QueuePage>(`/v1/officer-applications?${params.toString()}`);
  const applications = queue.items;
  const waiting = queue.status_counts.SUBMITTED ?? 0;
  const review = (queue.status_counts.IN_REVIEW ?? 0) + (queue.status_counts.INTERVIEW_REQUIRED ?? 0);
  const decided = (queue.status_counts.APPROVED ?? 0) + (queue.status_counts.APPROVED_CONDITIONAL ?? 0) + (queue.status_counts.REJECTED ?? 0);
  const pageHref = (page: number) => {
    const next = new URLSearchParams(params);
    next.set("page", String(page));
    return `/officer-candidacies?${next.toString()}`;
  };
  return <>
    <PageHeader code="CAR / 04" title="Candidaturas ao Oficialato" description="O sistema organiza e resume; a decisão final permanece humana." />
    <MetricStrip items={[
      { label: "NO FILTRO", value: queue.total },
      { label: "AGUARDANDO", value: waiting, tone: waiting ? "warning" : "success" },
      { label: "EM ANÁLISE", value: review },
      { label: "DECIDIDAS", value: decided, tone: "success" },
    ]} />
    <section className="command-section"><SectionHeader index="01" title="Fila dos responsáveis por upamento" meta="Dados internos e relatório consultivo" />
      <form action="/officer-candidacies" aria-label="Filtros das candidaturas ao Oficialato" className="recruitment-filters" method="get" noValidate><select aria-label="Filtrar por status" defaultValue={status} name="status"><option value="">Todos os status</option>{statuses.map((item) => <option key={item} value={item}>{statusLabels[item]}</option>)}</select><input aria-label="Filtrar por ID do responsável" defaultValue={assignedTo} name="assigned_to" inputMode="numeric" maxLength={19} pattern="[0-9]*" placeholder="ID do responsável" /><button className="button button-secondary compact" type="submit">Filtrar</button></form>
      {status || assignedTo ? <Link className="officer-queue-clear" href="/officer-candidacies">Limpar filtros</Link> : null}
      {applications.length ? <DataTable caption="Candidaturas de oficiais" rows={applications} rowKey="id" columns={[
        { key: "id", label: "FICHA", render: (row) => <Link className="member-link" href={`/officer-candidacies/${String(row.id)}`}><strong>OF-{String(row.id).padStart(5, "0")}</strong><code>abrir análise</code></Link> },
        { key: "mta_nick", label: "MILITAR", render: (row) => <strong>{String(row.mta_nick)}</strong> },
        { key: "rank_name", label: "PATENTE" },
        { key: "submitted_at", label: "ENVIO", render: (row) => row.submitted_at ? dateTime(Number(row.submitted_at)) : "—" },
        { key: "assigned_to", label: "RESPONSÁVEL", render: (row) => row.assigned_to ? <code>{String(row.assigned_to)}</code> : "Não atribuído" },
        { key: "status", label: "STATUS", render: (row) => <StatusLabel label={statusLabels[String(row.status)] ?? String(row.status)} tone={row.status === "REJECTED" ? "danger" : String(row.status).startsWith("APPROVED") ? "success" : "warning"} /> },
      ]} /> : <EmptyState title="Fila sem registros" detail="Nenhuma candidatura corresponde aos filtros atuais." />}
      {queue.total > 0 ? <nav aria-label="Páginas das candidaturas" className="admin-table-pagination">
        <span>Mostrando {(queue.page - 1) * queue.page_size + 1}–{(queue.page - 1) * queue.page_size + applications.length} de {queue.total} · Página {queue.page} de {queue.page_count}</span>
        <div>
          {queue.page > 1 ? <Link className="button button-secondary compact" href={pageHref(queue.page - 1)}>Anterior</Link> : null}
          {queue.page < queue.page_count ? <Link className="button button-secondary compact" href={pageHref(queue.page + 1)}>Próxima</Link> : null}
        </div>
      </nav> : null}
    </section>
  </>;
}
