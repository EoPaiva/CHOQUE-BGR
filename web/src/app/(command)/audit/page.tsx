import { ChevronDown, Search, ShieldCheck } from "lucide-react";
import Link from "next/link";

import { EmptyState, PageHeader, SectionHeader, Status } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, isoDateTime, label } from "@/lib/format";

import styles from "./audit.module.css";

type Row = Record<string, unknown>;
type Params = Record<string, string | string[] | undefined>;

function value(params: Params, key: string): string {
  return typeof params[key] === "string" ? params[key] : "";
}

export default async function AuditPage({ searchParams }: { searchParams?: Promise<Params> }) {
  const params = searchParams ? await searchParams : {};
  const rawDays = Number(value(params, "days") || 7);
  const days = [1, 7, 30, 90].includes(rawDays) ? rawDays : 7;
  const action = value(params, "action").trim();
  const actorId = value(params, "actor_id").trim();
  const targetId = value(params, "target_id").trim();
  const deliveryStatus = value(params, "delivery_status").trim();
  const search = value(params, "search").trim();
  const query = new URLSearchParams({ days: String(days), limit: "150" });
  for (const [key, filter] of Object.entries({
    action,
    actor_id: actorId,
    target_id: targetId,
    delivery_status: deliveryStatus,
    search,
  })) {
    if (filter) query.set(key, filter);
  }
  const rows = await commandCenterFetch<Row[]>(`/v1/audit?${query}`);
  const hasFilters = Boolean(action || actorId || targetId || deliveryStatus || search);
  const periodHref = (period: number) => {
    const next = new URLSearchParams(query);
    next.delete("limit");
    next.set("days", String(period));
    return `/audit?${next}`;
  };

  return <>
    <PageHeader
      code="INT / 03"
      title="Auditoria do sistema"
      description="Trilha cronológica de ações, decisões, automações e reconciliações."
      actions={<nav aria-label="Período da auditoria">{[1, 7, 30, 90].map((period) => <Link aria-current={days === period ? "page" : undefined} className="text-link" href={periodHref(period)} key={period}>{period}d</Link>)}</nav>}
    />

    <section className="command-section">
      <SectionHeader index="01" title="Filtros da trilha" meta="Consulta limitada à projeção operacional" />
      <form aria-label="Filtrar auditoria" className="filter-bar" method="get">
        <input name="days" type="hidden" value={days} />
        <label>Buscar<Search aria-hidden="true" size={14} /><input defaultValue={search} name="search" placeholder="Ação, motivo, ID ou correlação" /></label>
        <label>Ação<input defaultValue={action} name="action" placeholder="Ex.: PROMOTION_APPROVED" /></label>
        <label>Responsável<input defaultValue={actorId} inputMode="numeric" name="actor_id" placeholder="ID Discord" /></label>
        <label>Alvo<input defaultValue={targetId} inputMode="numeric" name="target_id" placeholder="ID Discord" /></label>
        <label>Entrega<select defaultValue={deliveryStatus} name="delivery_status"><option value="">Todas</option><option value="DELIVERED">Entregue</option><option value="PENDING">Pendente</option><option value="FAILED">Falhou</option></select></label>
        <button className="button button-primary" type="submit">Aplicar filtros</button>
        {hasFilters && <Link className="text-link" href={`/audit?days=${days}`}>Limpar</Link>}
      </form>
    </section>

    <section className="command-section">
      <SectionHeader index="02" title="Linha de auditoria" meta={`${rows.length} eventos`} />
      {rows.length ? <ol aria-label="Linha temporal de auditoria" className={styles.timeline}>
        {rows.map((row, index) => <li key={String(row.id ?? index)}>
          <span className={styles.marker}><ShieldCheck aria-hidden="true" size={14} /></span>
          <details>
            <summary>
              <div><strong>{label(row.action)}</strong><small>RESPONSÁVEL · <code>{String(row.actor_id ?? "SISTEMA")}</code></small></div>
              <Status value={row.delivery_status} />
              <time dateTime={isoDateTime(Number(row.created_at))}>{dateTime(Number(row.created_at))}</time>
              <ChevronDown aria-hidden="true" size={16} />
            </summary>
            <dl className={styles.eventDetail}>
              <div><dt>Responsável</dt><dd><code>{String(row.actor_id ?? "SISTEMA")}</code></dd></div>
              <div><dt>Alvo</dt><dd><code>{String(row.target_id ?? "—")}</code></dd></div>
              <div className={styles.reason}><dt>Motivo</dt><dd>{String(row.reason ?? "Não informado")}</dd></div>
              <div><dt>Correlação</dt><dd><code>{String(row.correlation_id ?? "—")}</code></dd></div>
              <div><dt>Registrado em</dt><dd><time dateTime={isoDateTime(Number(row.created_at))}>{dateTime(Number(row.created_at))}</time></dd></div>
              <div><dt>Entregue em</dt><dd>{row.delivered_at ? <time dateTime={isoDateTime(Number(row.delivered_at))}>{dateTime(Number(row.delivered_at))}</time> : "—"}</dd></div>
            </dl>
          </details>
        </li>)}
      </ol> : <EmptyState title="Nenhum registro encontrado" detail={hasFilters ? "Revise os filtros ou amplie o período consultado." : "Nenhuma ação foi auditada neste período."} />}
    </section>
  </>;
}
