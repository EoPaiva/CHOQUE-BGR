import Link from "next/link";

import { PageHeader, SectionHeader, StatusLabel } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, isoDateTime, label } from "@/lib/format";

type ChangeDetail = {
  id: number;
  event_type: string;
  aggregate_type: string;
  aggregate_id: number | null;
  event_key: string;
  created_at: number;
};

export default async function ChangeDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const row = await commandCenterFetch<ChangeDetail>(`/v1/changes/${encodeURIComponent(id)}`);
  return <div className="detail-workspace">
    <PageHeader code="INT / 01 / DETALHE" title={`Mudança #${row.id}`} description="Registro factual do histórico de mudanças." actions={<Link className="button button-secondary compact" href="/changes">Voltar ao histórico</Link>} />
    <section className="command-section">
      <SectionHeader index="01" title="Evento registrado" meta={dateTime(row.created_at)} />
      <dl className="detail-facts">
        <div><dt>Tipo</dt><dd><StatusLabel label={label(row.event_type)} tone="neutral" /></dd></div>
        <div><dt>Agregado</dt><dd>{label(row.aggregate_type)}</dd></div>
        <div><dt>Identificador do agregado</dt><dd>{row.aggregate_id ?? "Não informado"}</dd></div>
        <div><dt>Chave idempotente</dt><dd><code>{row.event_key}</code></dd></div>
        <div><dt>Registrado em</dt><dd><time dateTime={isoDateTime(row.created_at)}>{dateTime(row.created_at)}</time></dd></div>
      </dl>
      <p className="data-provenance">O payload interno permanece protegido no servidor; esta tela expõe apenas o contrato operacional allowlisted.</p>
    </section>
  </div>;
}
