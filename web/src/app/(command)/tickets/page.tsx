import { DataTable, MetricStrip, PageHeader, RegistryResourceSetting, SectionHeader, Status, type RegistryResource } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, label } from "@/lib/format";

import { updateTicketConfiguration } from "../actions";

type Row = Record<string, unknown>;
type TicketOperationsData = {
  counts: Record<string, number>;
  tickets: Row[];
  rooms: Row[];
  configuration: Record<string, unknown>;
  resources: { roles: RegistryResource[]; channels: RegistryResource[]; categories: RegistryResource[] };
  validation: { ready: boolean; hierarchy_valid: boolean; blockers: string[] };
};

export default async function TicketOperationsPage() {
  const data = await commandCenterFetch<TicketOperationsData>("/v1/tickets/operations");
  const config = data.configuration;
  const activeRooms = data.rooms.filter((room) => room.status === "OPEN").length;
  const archivedRooms = data.rooms.filter((room) => room.status === "ARCHIVED").length;
  return <>
    <PageHeader code="ADM / 03" title="Operação de Atendimentos" description="Salas privadas, prioridade, responsáveis, participantes, transcrições e reabertura sob auditoria." />
    <MetricStrip items={[
      { label: "CONFIGURAÇÃO", value: <Status value={data.validation.ready ? "READY" : "REVIEW"} />, tone: data.validation.ready ? "success" : "danger" },
      { label: "SALAS ATIVAS", value: activeRooms, tone: activeRooms ? "warning" : "success" },
      { label: "ARQUIVADAS", value: archivedRooms },
      { label: "DENÚNCIAS", value: data.counts.REPORT ?? 0, tone: data.counts.REPORT ? "danger" : "success" },
      { label: "OUTROS", value: data.counts.OTHER ?? 0 },
      { label: "HIERARQUIA DO BOT", value: <Status value={data.validation.hierarchy_valid ? "VALID" : "REVIEW"} />, tone: data.validation.hierarchy_valid ? "success" : "danger" },
    ]} />

    <section className="command-section"><SectionHeader index="01" title="Fila operacional" meta="Prioridade e responsável vêm do estado transacional" />
      <DataTable caption="Fila operacional de tickets" rows={data.tickets} columns={[
        { key: "id", label: "PROTOCOLO", render: (row) => <strong>TCK-{String(row.id).padStart(4, "0")}</strong> },
        { key: "ticket_type", label: "TIPO", render: (row) => label(row.ticket_type) },
        { key: "status", label: "SITUAÇÃO", render: (row) => <Status value={row.status} /> },
        { key: "priority", label: "PRIORIDADE", render: (row) => <Status value={row.priority} /> },
        { key: "claimed_by", label: "RESPONSÁVEL", render: (row) => <code>{String(row.claimed_by ?? "—")}</code> },
        { key: "channel_id", label: "SALA", render: (row) => <code>{String(row.channel_id ?? "—")}</code> },
        { key: "updated_at", label: "ATUALIZADO", render: (row) => dateTime(Number(row.updated_at)) },
      ]} />
    </section>

    <section className="command-section settings-section"><SectionHeader index="02" title="Configuração Discord" meta="Preview e validação antes de qualquer alteração estrutural" />
      <div className="settings-grid">
        <RegistryResourceSetting action={updateTicketConfiguration} title="Categoria de tickets ativos" detail="Recurso validado pelo registry Discord" settingKey="ticket_active_category_id" current={config.ticket_active_category_id} resources={data.resources.categories} />
        <RegistryResourceSetting action={updateTicketConfiguration} title="Categoria de tickets arquivados" detail="Recurso validado pelo registry Discord" settingKey="ticket_archive_category_id" current={config.ticket_archive_category_id} resources={data.resources.categories} />
        <RegistryResourceSetting action={updateTicketConfiguration} title="Cargo responsável" detail="Recurso validado pelo registry Discord" settingKey="ticket_responsible_role_id" current={config.ticket_responsible_role_id} resources={data.resources.roles} />
        <RegistryResourceSetting action={updateTicketConfiguration} title="Canal privado de transcrições" detail="Recurso validado pelo registry Discord" settingKey="ticket_transcript_channel_id" current={config.ticket_transcript_channel_id} resources={data.resources.channels} />
        <form action={updateTicketConfiguration} className="setting-row"><label htmlFor="setting-ticket-notify-cooldown"><strong>Intervalo entre avisos</strong><span>30–3600 segundos</span></label><input name="key" type="hidden" value="ticket_requester_notify_cooldown_seconds" /><input id="setting-ticket-notify-cooldown" defaultValue={String(config.ticket_requester_notify_cooldown_seconds ?? 60)} max={3600} min={30} name="value" type="number" /><button className="button button-secondary compact" type="submit">Salvar</button></form>
      </div>
      {data.validation.blockers.length ? <div className="notice danger"><strong>Bloqueadores</strong><span>{data.validation.blockers.join(" • ")}</span></div> : null}
    </section>
  </>;
}
