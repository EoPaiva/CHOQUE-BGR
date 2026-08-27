import { Activity } from "lucide-react";

import { FilterBar, MetricStrip, PageHeader, SectionHeader, Timeline } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, isoDateTime, label } from "@/lib/format";

type Row = Record<string, unknown>;
const ALLOWED_PERIODS = new Set(["1", "7", "30"]);

export default async function ChangesPage({ searchParams }: PageProps<"/changes">) {
  const query = await searchParams;
  const requestedDays = typeof query.days === "string" ? query.days : "7";
  const days = ALLOWED_PERIODS.has(requestedDays) ? requestedDays : "7";
  const data = await commandCenterFetch<{ period_days: number; since: number; counts: Record<string, number>; events: Row[] }>(`/v1/changes?days=${days}`);
  return <>
    <PageHeader code="INT / 01" title="O que mudou?" description={<>Briefing operacional desde <time dateTime={isoDateTime(data.since)}>{dateTime(data.since)}</time>.</>} />
    <MetricStrip items={Object.entries(data.counts).slice(0, 7).map(([key, value]) => ({ label: label(key), value }))} />
    <section className="command-section changes-history"><SectionHeader index="01" title="Linha de mudanças" meta={`${data.events.length} eventos`} />
      <FilterBar label="Filtros do histórico de mudanças">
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
          title: `${label(event.event_type)} · ${label(event.aggregate_type)} · ${String(event.aggregate_id ?? "—")}`,
        }))}
        label="Linha de mudanças"
      />
    </section>
  </>;
}
