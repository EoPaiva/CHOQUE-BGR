import Link from "next/link";

import { EmptyState, PageHeader, SectionHeader, Status, Timeline } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime, isoDateTime, label } from "@/lib/format";

import styles from "../tickets.module.css";
import { TicketActionForm } from "../ticket-action-form";

type TicketDossier = {
  id: number;
  ticket_type: string;
  status: string;
  priority: string;
  version: number;
  requester_id: string | null;
  subject_id: string | null;
  claimed_by: string | null;
  claimed_at: number | null;
  reviewed_by: string | null;
  reviewed_at: number | null;
  review_reason: string | null;
  submitted_at: number;
  updated_at: number;
  payload: Record<string, string | number>;
  room: { status: string; channel_id: string | null; control_message_id: string | null; active_category_id: string | null; archive_category_id: string | null; responsible_role_id: string | null; closed_at: number | null; close_reason: string | null; reopened_at: number | null } | null;
  participants: { discord_id: string | null; added_by: string | null; added_at: number }[];
  history: { id: number; event_type: string; actor_id: string | null; created_at: number; reason: string | null }[];
  history_has_more: boolean;
  transcripts: { id: number; generated_by: string | null; reason: string; message_count: number; format_version: number; created_at: number }[];
  transcripts_has_more: boolean;
  transfer: { protocol: string; status: string; approved_rank: { id: number; name: string; level: number } | null } | null;
};

const eventLabels: Record<string, string> = {
  ROOM_CREATED: "Sala vinculada", RESPONSIBLE_ROLE_MENTIONED: "Responsável mencionado",
  CLAIMED: "Atendimento assumido", RELEASED: "Atendimento devolvido à fila",
  PRIORITY_CHANGED: "Prioridade alterada", PARTICIPANT_ADDED: "Participante adicionado",
  PARTICIPANT_REMOVED: "Participante removido", REQUESTER_NOTIFIED: "Solicitante avisado",
  TRANSCRIPT_GENERATED: "Transcrição registrada", CLOSED: "Atendimento encerrado",
  ARCHIVED: "Sala arquivada", REOPENED: "Atendimento reaberto",
};

function RecordedTime({ value }: { value: number | null }) {
  return value == null ? <>Não informado</> : <time dateTime={isoDateTime(value)}>{dateTime(value)}</time>;
}

export default async function TicketDossierPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const row = await commandCenterFetch<TicketDossier>(`/v1/tickets/${encodeURIComponent(id)}`);
  const payload = Object.entries(row.payload);
  return <div className={styles.workspace}>
    <PageHeader code="ADM / TICKET" title={`TCK-${String(row.id).padStart(4, "0")}`} description={row.transfer?.protocol ?? label(row.ticket_type)} actions={<Link className="button button-secondary compact" href="/tickets">Voltar à fila</Link>} />
    <div className={styles.scope}><Status value={row.status} /><p>Versão transacional {row.version}. As ações abaixo respeitam a versão do dossiê e geram auditoria; participantes e transcrições continuam no controle privado do Discord.</p>{row.transfer && <p>Este atendimento possui protocolo de transferência. As decisões ficam exclusivamente no <Link href={`/transfers/${row.id}`}>{row.transfer.protocol}</Link>.</p>}</div>
    <section className="command-section"><SectionHeader index="01" title="Solicitação" meta={`Atualizado em ${dateTime(row.updated_at)}`} /><dl className={styles.facts}>
      <div><dt>Tipo</dt><dd>{label(row.ticket_type)}</dd></div><div><dt>Prioridade</dt><dd><Status value={row.priority} /></dd></div>
      <div><dt>Solicitante · Discord ID</dt><dd>{row.requester_id ?? "Não informado"}</dd></div><div><dt>Alvo · Discord ID</dt><dd>{row.subject_id ?? "Não informado"}</dd></div>
      <div><dt>Recebido em</dt><dd><RecordedTime value={row.submitted_at} /></dd></div><div><dt>Responsável</dt><dd>{row.claimed_by ?? "Não atribuído"}</dd></div>
      <div><dt>Revisado por</dt><dd>{row.reviewed_by ?? "Não informado"}</dd></div><div><dt>Revisado em</dt><dd><RecordedTime value={row.reviewed_at} /></dd></div>
    </dl>{row.review_reason && <p className={styles.note}><strong>Justificativa registrada:</strong> {row.review_reason}</p>}
      {payload.length ? <dl className={styles.payload}>{payload.map(([key, value]) => <div key={key}><dt>{label(key)}</dt><dd>{String(value)}</dd></div>)}</dl> : <p className={styles.note}>Nenhum campo público do formulário neste recorte.</p>}
    </section>
    <section className={`command-section ${styles.section}`}><SectionHeader index="02" title="Ações autorizadas" meta="Operações versionadas e auditáveis" />
      <div className={styles.actions}>
        {(["PENDING", "IN_REVIEW"].includes(row.status) && !row.claimed_by) && <TicketActionForm ticketId={row.id} version={row.version} operation="claim" label="Assumir atendimento" />}
        {(["PENDING", "IN_REVIEW"].includes(row.status) && row.claimed_by) && <TicketActionForm ticketId={row.id} version={row.version} operation="release" label="Devolver à fila" />}
        {["PENDING", "IN_REVIEW"].includes(row.status) && <TicketActionForm ticketId={row.id} version={row.version} operation="priority" priority={row.priority} label="Atualizar prioridade" />}
        {["PENDING", "IN_REVIEW"].includes(row.status) && <TicketActionForm ticketId={row.id} version={row.version} operation="close" label="Encerrar atendimento" />}
        {["CLOSED", "REJECTED", "CANCELLED"].includes(row.status) && row.room && <TicketActionForm ticketId={row.id} version={row.version} operation="reopen" label="Reabrir atendimento" />}
      </div>
    </section>
    <div className={styles.grid}>
      <section className={`command-section ${styles.section}`}><SectionHeader index="03" title="Sala privada" />{row.room ? <dl className={styles.facts}>
        <div><dt>Situação</dt><dd><Status value={row.room.status} /></dd></div><div><dt>Canal</dt><dd>{row.room.channel_id ?? "Não vinculado"}</dd></div>
        <div><dt>Categoria ativa</dt><dd>{row.room.active_category_id ?? "Não informada"}</dd></div><div><dt>Categoria arquivada</dt><dd>{row.room.archive_category_id ?? "Não informada"}</dd></div>
        <div><dt>Encerrada em</dt><dd><RecordedTime value={row.room.closed_at} /></dd></div><div><dt>Reaberta em</dt><dd><RecordedTime value={row.room.reopened_at} /></dd></div>
      </dl> : <EmptyState title="Sala ainda não vinculada" detail="O bot cria a sala privada quando o atendimento entra no fluxo operacional." />}</section>
      <section className={`command-section ${styles.section}`}><SectionHeader index="04" title="Participantes" meta="Apenas acessos ativos" />{row.participants.length ? <ul className={styles.list}>{row.participants.map((participant) => <li key={participant.discord_id}><span>{participant.discord_id}</span><span>adicionado por {participant.added_by ?? "sistema"} · {dateTime(participant.added_at)}</span></li>)}</ul> : <EmptyState title="Somente o solicitante" detail="Nenhum participante adicional possui acesso à sala." />}</section>
    </div>
    <section className={`command-section ${styles.section}`}><SectionHeader index="05" title="Transcrições auditadas" meta="Somente metadados; o conteúdo não é armazenado na API" />{row.transcripts.length ? <ul className={styles.list}>{row.transcripts.map((transcript) => <li key={transcript.id}><span>#{transcript.id} · {transcript.message_count} mensagens</span><span>{transcript.reason} · {dateTime(transcript.created_at)}</span></li>)}</ul> : <EmptyState title="Nenhuma transcrição registrada" detail="A geração depende da sala privada e da finalidade informada pelo responsável." />}</section>
    <section className={`command-section ${styles.section}`}><SectionHeader index="06" title="Histórico operacional" meta="Eventos append-only · até 100 mais recentes" />{row.history_has_more && <p className={styles.note}>Histórico parcial: existem eventos anteriores ao recorte exibido.</p>}<Timeline label="Histórico do ticket" emptyText="Nenhum evento registrado neste recorte." items={row.history.map((event) => ({ key: String(event.id), marker: "TCK", title: eventLabels[event.event_type] ?? event.event_type, time: dateTime(event.created_at), dateTime: isoDateTime(event.created_at), details: <><span>Responsável: {event.actor_id ?? "sistema"}</span>{event.reason && <p>{event.reason}</p>}</> }))} /></section>
  </div>;
}
