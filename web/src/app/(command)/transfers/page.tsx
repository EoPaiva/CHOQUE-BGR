import Link from "next/link";

import { DomainCard, EmptyState, FilterBar, PageHeader, StatusLabel } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, isoDateTime } from "@/lib/format";

import { transferStates, type TransferSummary } from "./contract";
import styles from "./transfers.module.css";

export default async function TransfersPage({ searchParams }: { searchParams: Promise<{ status?: string }> }) {
  const query = await searchParams;
  const status = query.status && ["ACTIVE", "ALL", ...Object.keys(transferStates)].includes(query.status) ? query.status : "ACTIVE";
  const data = await commandCenterFetch<{ items: TransferSummary[]; limit: number; has_more: boolean }>(`/v1/transfers?status=${status}`);
  return <div className={styles.workspace}>
    <PageHeader code="EFETIVO / TRF" title="Transferências" description="Da organização de origem ao ingresso: dois registros, duas decisões humanas." />
    <div className={styles.scope}><p>A aprovação da transferência autoriza a patente, mas ainda não cria vínculo no efetivo. O cadastro exige confirmação separada.</p>
      <p>Até {data.limit} protocolos por consulta, mais recentes primeiro; este recorte não representa o total global. {data.has_more && "Há mais protocolos; refine o filtro de situação."}</p></div>
    <FilterBar label="Filtros de transferências"><label>Situação<select name="status" defaultValue={status}>
      <option value="ACTIVE">Em andamento</option><option value="ALL">Todas as situações</option>
      {Object.entries(transferStates).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
    </select></label></FilterBar>
    {data.items.length ? <ul className={styles.queue} aria-label="Protocolos de transferência">
      {data.items.map((row) => <li key={row.ticket_id}><DomainCard code={row.protocol} title={row.mta_nick ?? "Solicitante não informado"}
        status={<StatusLabel label={transferStates[row.status] ?? row.status} tone={row.status === "APPLIED" ? "success" : "neutral"} />}
        footer={<Link className="button button-secondary compact" href={`/transfers/${row.ticket_id}`}>Abrir {row.protocol}</Link>}>
        <dl className={styles.facts}>
          <div><dt>Origem</dt><dd>{row.origin_organization ?? "Não informada"}</dd></div>
          <div><dt>Patente anterior</dt><dd>{row.origin_rank ?? "Não informada"}</dd></div>
          <div><dt>Responsável pela análise</dt><dd>{row.assigned_to ?? "Não atribuído"}</dd></div>
          <div><dt>Abertura</dt><dd><time dateTime={isoDateTime(row.created_at)}>{dateTime(row.created_at)}</time></dd></div>
        </dl>
      </DomainCard></li>)}
    </ul> : <EmptyState title="Nenhuma transferência neste recorte" detail="Altere o filtro para consultar outras situações. Nenhuma decisão foi realizada." />}
  </div>;
}
