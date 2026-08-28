import Link from "next/link";

import { PageHeader, SectionHeader, Status, StatusLabel } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, isoDateTime, label } from "@/lib/format";

type AuditDetail = {
  id: number;
  correlation_id: string;
  action: string;
  actor_id: number | null;
  target_id: number | null;
  reason: string | null;
  created_at: number;
  delivery_status: string;
  delivered_at: number | null;
};

export default async function AuditDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const row = await commandCenterFetch<AuditDetail>(`/v1/audit/${encodeURIComponent(id)}`);
  return <div className="detail-workspace">
    <PageHeader code="INT / 03 / DETALHE" title={`Auditoria #${row.id}`} description="Registro factual e imutável da operação." actions={<Link className="button button-secondary compact" href="/audit">Voltar à auditoria</Link>} />
    <section className="command-section">
      <SectionHeader index="01" title="Ação registrada" meta={dateTime(row.created_at)} />
      <dl className="detail-facts">
        <div><dt>Ação</dt><dd><StatusLabel label={label(row.action)} tone="neutral" /></dd></div>
        <div><dt>Responsável</dt><dd>{row.actor_id ?? "SISTEMA"}</dd></div>
        <div><dt>Alvo</dt><dd>{row.target_id ?? "Não informado"}</dd></div>
        <div><dt>Entrega</dt><dd><Status value={row.delivery_status} /></dd></div>
        <div><dt>Correlação</dt><dd><code>{row.correlation_id}</code></dd></div>
        <div><dt>Registrado em</dt><dd><time dateTime={isoDateTime(row.created_at)}>{dateTime(row.created_at)}</time></dd></div>
      </dl>
      <p className="detail-reason"><strong>Motivo:</strong> {row.reason ?? "Não informado"}</p>
      <p className="data-provenance">Snapshots before/after e detalhes internos não são enviados ao navegador.</p>
    </section>
  </div>;
}
