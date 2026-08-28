"use client";

import { useActionState } from "react";

import { FormFeedback } from "@/components/ui";

import { decideTransfer, decideTransferRegistration, type TransferActionState } from "./actions";
import type { TransferDossier } from "./contract";

const idle: TransferActionState = { kind: "idle", message: "" };

export function TransferDecisionForm({ ticketId, version, stage, ranks = [] }: {
  ticketId: number; version: number; stage: "transfer" | "registration";
  ranks?: TransferDossier["rank_options"];
}) {
  const transfer = stage === "transfer";
  const [state, action, pending] = useActionState(transfer ? decideTransfer : decideTransferRegistration, idle);
  return <form action={action} className="decision-form" aria-label={transfer ? "Decisão da transferência" : "Decisão do cadastro"}>
    <input type="hidden" name="ticketId" value={ticketId} />
    <input type="hidden" name="expectedVersion" value={version} />
    <FormFeedback {...state} />
    <fieldset disabled={pending || state.kind === "success"}>
      {transfer && <label>Patente autorizada (obrigatória para aprovar)
        <select name="approvedRankId" defaultValue="">
          <option value="">Selecione uma patente</option>
          {ranks.map((rank) => <option key={rank.id} value={rank.id}>{rank.name} · nível {rank.level}</option>)}
        </select>
      </label>}
      {transfer && !ranks.length && <p>Nenhuma patente disponível dentro do teto configurado. A aprovação está indisponível.</p>}
      <label>Justificativa<textarea name="reason" minLength={3} maxLength={500} required rows={3} /></label>
      <label>Confirmação<input name="confirmation" placeholder="Digite CONFIRMAR" autoComplete="off" pattern="CONFIRMAR" required /></label>
      <div className="decision-actions">
        <button className="button button-primary" name="decision" value="approve" type="submit" disabled={pending || (transfer && !ranks.length)} aria-busy={pending}>
          {pending ? "Processando…" : transfer ? "Aprovar transferência" : "Aprovar cadastro"}
        </button>
        <button className="button button-danger" name="decision" value="reject" type="submit" aria-busy={pending}>
          {pending ? "Processando…" : transfer ? "Negar transferência" : "Negar cadastro"}
        </button>
      </div>
    </fieldset>
  </form>;
}
