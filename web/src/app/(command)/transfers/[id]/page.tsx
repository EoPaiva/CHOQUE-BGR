import Link from "next/link";

import { PageHeader, SectionHeader, StatusLabel, Timeline } from "@/components/ui";
import { can } from "@/lib/access";
import { commandCenterFetch, getAccessContext } from "@/lib/api";
import { dateTime, isoDateTime } from "@/lib/format";

import { transferStates, type TransferDossier } from "../contract";
import { TransferDecisionForm } from "../decision-form";
import styles from "../transfers.module.css";

const events: Record<string, string> = {
  SUBMITTED: "Solicitação registrada", APPROVED: "Transferência aprovada",
  REJECTED: "Transferência negada", APPLIED: "Ingresso registrado",
  CANCELLED: "Protocolo cancelado", REOPENED: "Protocolo reaberto",
  REGISTRATION_REJECTED: "Cadastro negado", LEGACY_IMPORTED: "Registro histórico importado",
};

function RecordedTime({ value }: { value: number | null }) {
  return value == null ? <>Não informado</> : <time dateTime={isoDateTime(value)}>{dateTime(value)}</time>;
}

export default async function TransferPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [row, context] = await Promise.all([
    commandCenterFetch<TransferDossier>(`/v1/transfers/${encodeURIComponent(id)}`), getAccessContext(),
  ]);
  return <div className={styles.workspace}>
    <PageHeader code="EFETIVO / TRANSFERÊNCIA" title={row.protocol} description={row.mta_nick ?? "Solicitante não informado"}
      actions={<Link className="button button-secondary compact" href="/transfers">Voltar à fila</Link>} />
    <div className={styles.scope}><StatusLabel label={transferStates[row.status] ?? row.status} tone={row.status === "APPLIED" ? "success" : "neutral"} />
      <p>A primeira aprovação ainda não cria vínculo no efetivo. Apenas a aprovação do cadastro registra o ingresso com a patente autorizada.</p>
      {row.status === "LEGACY_APPROVED" && <p>Registro histórico: não comprova autorização atual de patente nem ingresso pelo novo fluxo.</p>}
    </div>
    <section className="command-section"><SectionHeader index="01" title="Solicitação e origem" meta={`Versão ${row.version}`} />
      <dl className={styles.facts}>
        <div><dt>Solicitante · Discord ID</dt><dd>{row.requester_id}</dd></div>
        <div><dt>Personagem</dt><dd>{row.character_id ?? "Não informado"}</dd></div>
        <div><dt>Organização de origem</dt><dd>{row.origin_organization ?? "Não informada"}</dd></div>
        <div><dt>Patente anterior</dt><dd>{row.origin_rank ?? "Não informada"}</dd></div>
        <div><dt>Responsável pela análise</dt><dd>{row.assigned_to ?? "Não atribuído"}</dd></div>
        <div><dt>Aberto em</dt><dd><RecordedTime value={row.created_at} /></dd></div>
        <div><dt>Motivação declarada</dt><dd>{row.motivation ?? "Não informada"}</dd></div>
      </dl>
    </section>
    <div className={styles.stages}>
      <section className="command-section"><SectionHeader index="02" title="Decisão da transferência" />
        <div className={styles.stageBody}>
          <p>Autoriza a transferência e sua patente de ingresso. As opções respeitam o teto configurado no servidor.</p>
          <dl className={styles.facts}>
            <div><dt>Patente autorizada</dt><dd>{row.approved_rank?.name ?? "Não definida"}</dd></div>
            <div><dt>Decidido por</dt><dd>{row.decided_by ?? "Não informado"}</dd></div>
            <div><dt>Data da decisão</dt><dd><RecordedTime value={row.decided_at} /></dd></div>
            <div><dt>Justificativa registrada</dt><dd>{row.decision_reason ?? "Não informada"}</dd></div>
          </dl>
          {row.status === "PENDING" ? can(context, "ticket.review")
            ? <TransferDecisionForm key={`transfer-${row.version}`} ticketId={row.ticket_id} version={row.version} stage="transfer" ranks={row.rank_options} />
            : <p>Você está sem permissão para decidir a transferência.</p>
            : <p>Esta etapa não está aberta para decisão.</p>}
        </div>
      </section>
      <section className="command-section"><SectionHeader index="03" title="Decisão do cadastro" />
        <div className={styles.stageBody}>
          <p>Segunda confirmação humana. A patente aprovada não pode ser elevada nesta etapa.</p>
          <dl className={styles.facts}>
            <div><dt>Situação do cadastro</dt><dd>{row.registration ? ({ PENDING: "Aguardando decisão", APPROVED: "Aprovado", REJECTED: "Negado" }[row.registration.status] ?? row.registration.status) : "Não vinculado"}</dd></div>
            <div><dt>Revisado por</dt><dd>{row.registration?.reviewed_by ?? "Não informado"}</dd></div>
            <div><dt>Data da revisão</dt><dd><RecordedTime value={row.registration?.reviewed_at ?? null} /></dd></div>
            <div><dt>Justificativa registrada</dt><dd>{row.registration?.reason ?? "Não informada"}</dd></div>
          </dl>
          {row.status === "APPROVED" && row.registration?.status === "PENDING" ? can(context, "recruitment.review")
            ? <TransferDecisionForm key={`registration-${row.version}`} ticketId={row.ticket_id} version={row.version} stage="registration" />
            : <p>Você está sem permissão para decidir o cadastro.</p>
            : <p>{row.status === "APPLIED" ? "Ingresso registrado; sincronização de cargos segue a fila operacional do Discord." : "Sem cadastro disponível para decisão nesta etapa."}</p>}
        </div>
      </section>
    </div>
    <section className={`command-section ${styles.history}`}><SectionHeader index="04" title="Histórico do protocolo" meta="Eventos registrados · até 100 mais recentes" />
      {row.history_has_more && <p className={styles.note}>Histórico parcial: existem eventos anteriores ao recorte exibido.</p>}
      <Timeline label="Histórico do protocolo" emptyText="Nenhum evento registrado neste recorte." items={row.history.map((event) => ({
        key: String(event.id), marker: "TRF", title: events[event.event_type] ?? event.event_type,
        time: dateTime(event.created_at), dateTime: isoDateTime(event.created_at),
        details: <><span>Responsável: {event.actor_id ?? "Não informado"}</span>{event.reason && <p>{event.reason}</p>}</>,
      }))} />
    </section>
  </div>;
}
