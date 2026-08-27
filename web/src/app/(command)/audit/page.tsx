import { ScrollText } from "lucide-react";

import { FilterBar, PageHeader, SectionHeader, Status, Timeline } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, isoDateTime, label } from "@/lib/format";

type Row = Record<string, unknown>;
const ALLOWED_LIMITS = new Set(["50", "100", "150", "250"]);

export default async function AuditPage({ searchParams }: PageProps<"/audit">) {
  const query = await searchParams;
  const requestedLimit = typeof query.limit === "string" ? query.limit : "150";
  const limit = ALLOWED_LIMITS.has(requestedLimit) ? requestedLimit : "150";
  const rows = await commandCenterFetch<Row[]>(`/v1/audit?limit=${limit}`);
  return <>
    <PageHeader code="INT / 03" title="Auditoria do sistema" description="Trilha cronológica de ações, decisões, automações e reconciliações." />
    <section className="command-section audit-history"><SectionHeader index="01" title="Registros recentes" meta={`${rows.length} eventos`} />
      <FilterBar label="Filtros da auditoria">
        <select aria-label="Selecionar quantidade de registros" defaultValue={limit} name="limit">
          <option value="50">50 registros</option>
          <option value="100">100 registros</option>
          <option value="150">150 registros</option>
          <option value="250">250 registros</option>
        </select>
      </FilterBar>
      <Timeline
        emptyText="Nenhum registro de auditoria encontrado."
        items={rows.map((row, index) => ({
          dateTime: isoDateTime(row.created_at),
          details: <dl className="audit-event-details">
            <div><dt>Responsável</dt>{" "}<dd><code>{String(row.actor_id ?? "SISTEMA")}</code></dd></div>
            <div><dt>Alvo</dt>{" "}<dd><code>{String(row.target_id ?? "—")}</code></dd></div>
            <div className="audit-event-reason"><dt>Motivo</dt>{" "}<dd>{String(row.reason ?? "—")}</dd></div>
            <div><dt>Entrega</dt>{" "}<dd><Status value={row.delivery_status} /></dd></div>
            <div><dt>Correlação</dt>{" "}<dd><code className="truncate-code">{String(row.correlation_id ?? "—")}</code></dd></div>
          </dl>,
          key: String(row.id ?? `${row.created_at}-${index}`),
          marker: <ScrollText size={15} />,
          time: dateTime(Number(row.created_at)),
          title: label(row.action),
        }))}
        label="Registros recentes de auditoria"
      />
    </section>
  </>;
}
