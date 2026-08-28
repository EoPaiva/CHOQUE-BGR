import { Activity } from "lucide-react";
import Link from "next/link";

import { FilterBar, MetricStrip, PageHeader, SectionHeader, Timeline } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, isoDateTime, label } from "@/lib/format";

type Row = Record<string, unknown>;
const ALLOWED_PERIODS = new Set(["1", "7", "30"]);

export default async function ChangesPage({ searchParams }: PageProps<"/changes">) {
  const query = await searchParams;
  const requestedDays = typeof query.days === "string" ? query.days : "7";
  const days = ALLOWED_PERIODS.has(requestedDays) ? requestedDays : "7";
  const search = typeof query.search === "string" ? query.search.trim().slice(0, 100) : "";
  const endpoint = `/v1/changes?days=${days}${search ? `&search=${encodeURIComponent(search)}` : ""}`;
  const data = await commandCenterFetch<{ period_days: number; since: number; counts: Record<string, number>; events: Row[]; has_more?: boolean }>(endpoint);
  return <>
    <PageHeader code="INT / 01" title="O que mudou?" description={<>Briefing operacional desde <time dateTime={isoDateTime(data.since)}>{dateTime(data.since)}</time>.</>} />
    <MetricStrip items={Object.entries(data.counts).slice(0, 7).map(([key, value]) => ({ label: label(key), value }))} />
    <section className="command-section changes-history"><SectionHeader index="01" title="Linha de mudanças" meta={`${data.events.length} eventos`} />
      <FilterBar label="Filtros do histórico de mudanças">
        <label>Pesquisar<input aria-label="Pesquisar mudança" defaultValue={search} maxLength={100} name="search" placeholder="Evento, agregado ou protocolo" type="search" /></label>
        <select aria-label="Selecionar período" defaultValue={days} name="days">
          <option value="1">Últimas 24 horas</option>
          <option value="7">Últimos 7 dias</option>
          <option value="30">Últimos 30 dias</option>
        </select>
      </FilterBar>
      <Timeline
        emptyText="Nenhuma mudança registrada neste período."
        items={data.events.map((event, index) => ({
          dateTime: isoDateTime(event.created_at),
          key: String(event.id ?? `${event.created_at}-${index}`),
          marker: <Activity size={15} />,
          time: dateTime(Number(event.created_at)),
          title: <Link className="timeline-detail-link" href={`/changes/${String(event.id)}`}>{label(event.event_type)} · {label(event.aggregate_type)} · {String(event.aggregate_id ?? "—")}</Link>,
        }))}
        label="Linha de mudanças"
      />
      {data.has_more && <p className="data-provenance" role="status">Há mais eventos além deste recorte; refine a pesquisa ou reduza o período.</p>}
    </section>
  </>;
}
