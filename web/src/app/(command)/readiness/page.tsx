import { DataTable, EmptyState, MetricStrip, PageHeader, SectionHeader, Status } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { duration, label } from "@/lib/format";

type Row = Record<string, unknown>;

export default async function ReadinessPage() {
  const data = await commandCenterFetch<{ summary: { counts: Record<string, number>; details?: Record<string, Row[]> }; members: Row[] }>("/v1/readiness");
  const counts = data.summary.counts ?? {};
  const details = data.summary.details ?? {};
  const alertCount = (counts.SUSPENDED ?? 0) + (counts.AWAY ?? 0) + (counts.UNAVAILABLE ?? 0);
  return <>
    <PageHeader code="OP / 01" title="Prontidão do efetivo" description="Leitura funcional e operacional consolidada em tempo real." />
    <MetricStrip items={Object.entries(counts).map(([key, value]) => ({ label: label(key), value }))} />
    <section className="command-section">
      <SectionHeader index="01" title="Leitura executiva" meta={`${alertCount} situação(ões) que exigem atenção`} />
      {alertCount ? <p className="readiness-alert" role="status">Há membros afastados, indisponíveis ou suspensos. Consulte as faixas abaixo antes de distribuir novas patrulhas.</p> : <EmptyState title="Prontidão estável" detail="Nenhuma situação crítica foi encontrada na leitura atual." />}
    </section>
    <section className="command-section">
      <SectionHeader index="02" title="Efetivo operacional" meta={`${data.members.length} registros`} />
      <DataTable caption="Efetivo operacional" rows={data.members} columns={[
        { key: "mta_nick", label: "IDENTIFICAÇÃO", render: (row) => <strong>{String(row.mta_nick ?? row.discord_id)}</strong> },
        { key: "rank_name", label: "PATENTE" },
        { key: "status", label: "SITUAÇÃO", render: (row) => <Status value={row.status} /> },
        { key: "activity_status", label: "ATIVIDADE", render: (row) => <Status value={row.activity_status} /> },
        { key: "total_ms", label: "HORAS SEMANA", render: (row) => duration(Number(row.total_ms ?? 0)) },
        { key: "goal_minutes", label: "META", render: (row) => `${row.goal_minutes ?? 0} min` },
      ]} />
    </section>
    <section className="command-section">
      <SectionHeader index="03" title="Composição por situação" meta="Dados canônicos do domínio operacional" />
      <div className="dashboard-grid">
        {Object.entries(details).map(([status, rows]) => <article className="command-section" key={status}>
          <SectionHeader index="•" title={label(status)} meta={`${rows.length} membro(s)`} />
          {rows.length ? <ul className="briefing-lines readiness-members" aria-label={`Membros em ${label(status)}`}>{rows.slice(0, 12).map((row) => <li key={String(row.discord_id)}><Status value={status} /><strong>{String(row.mta_nick ?? row.discord_id)}</strong></li>)}</ul> : <EmptyState title="Nenhum membro" detail="Esta faixa está vazia agora." />}
        </article>)}
      </div>
    </section>
  </>;
}
