import Link from "next/link";

import { DataTable, EmptyState, FilterBar, PageHeader, SectionHeader, StatusLabel } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, label } from "@/lib/format";

type Application = Record<string, unknown>;

export default async function OfficerCandidaciesPage({ searchParams }: PageProps<"/officer-candidacies">) {
  const query = await searchParams;
  const status = typeof query.status === "string" ? query.status : "";
  const assignedTo = typeof query.assigned_to === "string" ? query.assigned_to : "";
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  if (/^[1-9]\d*$/.test(assignedTo)) params.set("assigned_to", assignedTo);
  const suffix = params.size ? `?${params.toString()}` : "";
  const applications = await commandCenterFetch<Application[]>(`/v1/officer-applications${suffix}`);
  const waiting = applications.filter((item) => item.status === "SUBMITTED").length;
  const review = applications.filter((item) => ["IN_REVIEW", "INTERVIEW_REQUIRED"].includes(String(item.status))).length;
  const decided = applications.filter((item) => ["APPROVED", "APPROVED_CONDITIONAL", "REJECTED"].includes(String(item.status))).length;
  const queueStates = [
    { detail: "SUBMITTED", label: "Aguardando análise", tone: "warning", total: waiting },
    { detail: "IN_REVIEW · INTERVIEW_REQUIRED", label: "Em avaliação humana", tone: "neutral", total: review },
    { detail: "APPROVED · APPROVED_CONDITIONAL · REJECTED", label: "Decididas", tone: "neutral", total: decided },
    { detail: "RETURNED", label: "Devolvidas", tone: "warning", total: applications.filter((item) => item.status === "RETURNED").length },
    { detail: "CANCELLED", label: "Canceladas", tone: "neutral", total: applications.filter((item) => item.status === "CANCELLED").length },
  ] as const;
  return <>
    <PageHeader code="CAR / 04" title="Candidaturas ao Oficialato" description="O sistema organiza e resume; a decisão final permanece humana." />
    <section className="command-section"><SectionHeader index="01" title="Fila dos responsáveis por upamento" meta={`${applications.length} registros exibidos · até 100 por consulta`} />
      <FilterBar label="Filtros das candidaturas ao Oficialato"><select aria-label="Filtrar por status" defaultValue={status} name="status"><option value="">Todos os status</option>{["SUBMITTED", "IN_REVIEW", "INTERVIEW_REQUIRED", "APPROVED_CONDITIONAL", "APPROVED", "REJECTED", "RETURNED", "CANCELLED"].map((item) => <option key={item}>{item}</option>)}</select><input aria-label="Filtrar por ID do responsável" defaultValue={assignedTo} name="assigned_to" inputMode="numeric" pattern="[0-9]*" placeholder="ID do responsável" /></FilterBar>
      <p className="officer-queue-scope">Contagens dos registros retornados com os filtros atuais, não do total global: até 100 por consulta. A decisão permanece no dossiê.</p>
      <ul aria-label="Estados da fila de oficialato" className="officer-queue-states">
        {queueStates.map((state) => <li key={state.label}><article className={`officer-queue-state ${state.tone}`}><StatusLabel label={state.label} tone={state.tone} /><strong>{state.total}</strong><code>{state.detail}</code></article></li>)}
      </ul>
      {applications.length ? <DataTable caption="Candidaturas de oficiais" rows={applications} rowKey="id" columns={[
        { key: "id", label: "FICHA", render: (row) => <Link className="member-link" href={`/officer-candidacies/${String(row.id)}`}><strong>OF-{String(row.id).padStart(5, "0")}</strong><code>abrir análise</code></Link> },
        { key: "mta_nick", label: "MILITAR", render: (row) => <strong>{String(row.mta_nick)}</strong> },
        { key: "rank_name", label: "PATENTE" },
        { key: "submitted_at", label: "ENVIO", render: (row) => row.submitted_at ? dateTime(Number(row.submitted_at)) : "—" },
        { key: "assigned_to", label: "RESPONSÁVEL", render: (row) => row.assigned_to ? <code>{String(row.assigned_to)}</code> : "Não atribuído" },
        { key: "status", label: "STATUS", render: (row) => <StatusLabel label={label(String(row.status))} tone={row.status === "REJECTED" ? "danger" : String(row.status).startsWith("APPROVED") ? "success" : "warning"} /> },
      ]} /> : <EmptyState title="Fila sem registros" detail="Nenhuma candidatura corresponde aos filtros atuais." />}
    </section>
  </>;
}
