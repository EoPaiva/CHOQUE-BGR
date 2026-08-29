import Link from "next/link";
import { DataTable, MetricStrip, PageHeader, SectionHeader } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, isoDateTime, label } from "@/lib/format";

type Row = Record<string, unknown>;

export default async function ChangesPage({ searchParams }: { searchParams?: Promise<Record<string, string | string[] | undefined>> } = {}) {
  const params = searchParams ? await searchParams : {};
  const rawDays = typeof params.days === "string" ? Number(params.days) : 7;
  const days = [1, 7, 30].includes(rawDays) ? rawDays : 7;
  const data = await commandCenterFetch<{ period_days: number; since: number; counts: Record<string, number>; events: Row[] }>(`/v1/changes?days=${days}`);
  return <>
    <PageHeader code="INT / 01" title="O que mudou?" description={<>Briefing operacional desde <time dateTime={isoDateTime(data.since)}>{dateTime(data.since)}</time>.</>} actions={<nav aria-label="Período do briefing">{[1, 7, 30].map((days) => <Link className="text-link" href={`/changes?days=${days}`} key={days}>{days}d</Link>)}</nav>} />
    <MetricStrip items={Object.entries(data.counts).slice(0, 7).map(([key, value]) => ({ label: label(key), value }))} />
    <section className="command-section"><SectionHeader index="01" title="Linha de mudanças" meta={`${data.events.length} eventos`} />
      <DataTable caption="Linha de mudanças" rows={data.events} columns={[
        { key: "created_at", label: "DATA", render: (row) => <time dateTime={isoDateTime(row.created_at)}>{dateTime(Number(row.created_at))}</time> },
        { key: "event_type", label: "EVENTO", render: (row) => <strong>{label(row.event_type)}</strong> },
        { key: "aggregate_type", label: "DOMÍNIO", render: (row) => label(row.aggregate_type) },
        { key: "aggregate_id", label: "REFERÊNCIA", render: (row) => <code>{String(row.aggregate_id ?? "—")}</code> },
      ]} />
    </section>
  </>;
}
