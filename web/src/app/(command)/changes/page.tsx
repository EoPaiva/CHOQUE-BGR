import { ChevronDown, History, Search } from "lucide-react";
import Link from "next/link";

import { EmptyState, MetricStrip, PageHeader, SectionHeader, Status } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, isoDateTime, label } from "@/lib/format";

import styles from "./changes.module.css";

type Row = Record<string, unknown>;
type Params = Record<string, string | string[] | undefined>;
type ChangesData = {
  period_days: number;
  since: number;
  counts: Record<string, number>;
  events: Row[];
  filters?: { event_type?: string; aggregate_type?: string; search?: string };
};

function value(params: Params, key: string): string {
  return typeof params[key] === "string" ? params[key] : "";
}

export default async function ChangesPage({ searchParams }: { searchParams?: Promise<Params> }) {
  const params = searchParams ? await searchParams : {};
  const rawDays = Number(value(params, "days") || 7);
  const days = [1, 7, 30].includes(rawDays) ? rawDays : 7;
  const eventType = value(params, "event_type").trim();
  const aggregateType = value(params, "aggregate_type").trim();
  const search = value(params, "search").trim();
  const query = new URLSearchParams({ days: String(days) });
  if (eventType) query.set("event_type", eventType);
  if (aggregateType) query.set("aggregate_type", aggregateType);
  if (search) query.set("search", search);
  const data = await commandCenterFetch<ChangesData>(`/v1/changes?${query}`);
  const hasFilters = Boolean(eventType || aggregateType || search);
  const periodHref = (period: number) => {
    const next = new URLSearchParams(query);
    next.set("days", String(period));
    return `/changes?${next}`;
  };
  return <>
    <PageHeader
      code="INT / 01"
      title="O que mudou?"
      description={<>Briefing operacional desde <time dateTime={isoDateTime(data.since)}>{dateTime(data.since)}</time>.</>}
      actions={<nav aria-label="Período do briefing">{[1, 7, 30].map((period) => <Link aria-current={days === period ? "page" : undefined} className="text-link" href={periodHref(period)} key={period}>{period}d</Link>)}</nav>}
    />
    <MetricStrip items={Object.entries(data.counts).slice(0, 7).map(([key, count]) => ({ label: label(key), value: count }))} />

    <section className="command-section">
      <SectionHeader index="01" title="Filtros da linha" meta="Busca restrita a tipo, domínio e referência" />
      <form className="filter-bar" method="get" aria-label="Filtrar mudanças">
        <input name="days" type="hidden" value={days} />
        <label>Buscar<Search aria-hidden="true" size={14} /><input defaultValue={search} name="search" placeholder="Evento, domínio ou referência" /></label>
        <label>Tipo do evento<input defaultValue={eventType} name="event_type" placeholder="Ex.: PATROL_FINISHED" /></label>
        <label>Domínio<input defaultValue={aggregateType} name="aggregate_type" placeholder="Ex.: PATROL" /></label>
        <button className="button button-primary" type="submit">Aplicar filtros</button>
        {hasFilters && <Link className="text-link" href={`/changes?days=${days}`}>Limpar</Link>}
      </form>
    </section>

    <section className="command-section">
      <SectionHeader index="02" title="Linha de mudanças" meta={`${data.events.length} eventos`} />
      {data.events.length ? <ol aria-label="Linha temporal de mudanças" className={styles.timeline}>
        {data.events.map((event, index) => <li key={String(event.id ?? index)}>
          <span className={styles.marker}><History aria-hidden="true" size={14} /></span>
          <details>
            <summary>
              <div><strong>{label(event.event_type)}</strong><small>{label(event.aggregate_type)}</small></div>
              <Status value="RECORDED" tone="success" />
              <time dateTime={isoDateTime(Number(event.created_at))}>{dateTime(Number(event.created_at))}</time>
              <ChevronDown aria-hidden="true" size={16} />
            </summary>
            <dl className={styles.eventDetail}>
              <div><dt>Evento</dt><dd>{label(event.event_type)}</dd></div>
              <div><dt>Domínio</dt><dd>{label(event.aggregate_type)}</dd></div>
              <div><dt>Referência</dt><dd><code>{String(event.aggregate_id ?? "—")}</code></dd></div>
              <div><dt>Registrado em</dt><dd><time dateTime={isoDateTime(Number(event.created_at))}>{dateTime(Number(event.created_at))}</time></dd></div>
            </dl>
          </details>
        </li>)}
      </ol> : <EmptyState title="Nenhuma mudança encontrada" detail={hasFilters ? "Revise os filtros ou amplie o período consultado." : "Nenhum evento de domínio foi registrado neste período."} />}
    </section>
  </>;
}
