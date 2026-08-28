"use client";

import { useActionState } from "react";

import { FormFeedback } from "@/components/ui";

import { mutateTicket, type TicketActionState } from "./actions";

const initialState: TicketActionState = { kind: "idle", message: "" };

export function TicketActionForm({
  ticketId,
  version,
  operation,
  label,
  priority,
}: {
  ticketId: number;
  version: number;
  operation: "claim" | "release" | "priority" | "close" | "reopen";
  label: string;
  priority?: string;
}) {
  const [state, action, pending] = useActionState(mutateTicket, initialState);
  return <form action={action} className="ticket-action-form">
    <input name="ticketId" type="hidden" value={ticketId} />
    <input name="expectedVersion" type="hidden" value={version} />
    <input name="operation" type="hidden" value={operation} />
    {operation === "priority" && <select aria-label="Nova prioridade" defaultValue={priority ?? "NORMAL"} name="priority"><option value="LOW">Baixa</option><option value="NORMAL">Normal</option><option value="HIGH">Alta</option><option value="URGENT">Urgente</option></select>}
    {(operation === "close" || operation === "reopen") && <><label>Justificativa<textarea aria-label="Justificativa da operação" minLength={3} maxLength={500} name="reason" required rows={2} /></label><label className="ticket-confirmation"><input name="confirmation" required type="checkbox" value="CONFIRMAR" /> Confirmo a operação</label></>}
    <button className="button button-secondary compact" disabled={pending} type="submit">{pending ? "Processando…" : label}</button>
    <FormFeedback kind={state.kind} message={state.message} reference={state.reference} />
  </form>;
}
