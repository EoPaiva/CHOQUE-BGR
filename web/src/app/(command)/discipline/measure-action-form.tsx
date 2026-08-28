"use client";

import { useActionState } from "react";

import { FormFeedback } from "@/components/ui";

import {
  fulfillMeasure,
  revokeMeasure,
  type DisciplineActionState,
} from "./actions";

const IDLE: DisciplineActionState = { kind: "idle", message: "" };

export function MeasureActionForm({
  punishmentId,
  version,
  decision,
}: {
  punishmentId: number;
  version: number;
  decision: "fulfill" | "revoke";
}) {
  const [state, formAction, pending] = useActionState(
    decision === "fulfill" ? fulfillMeasure : revokeMeasure,
    IDLE,
  );
  return <form action={formAction} className="decision-form discipline-action-form" aria-label="Decisão disciplinar">
    <input name="punishmentId" type="hidden" value={String(punishmentId)} />
    <input name="expectedVersion" type="hidden" value={String(version)} />
    <FormFeedback kind={state.kind} message={state.message} reference={state.reference} />
    <label>Justificativa<textarea name="reason" minLength={3} maxLength={500} required rows={3} /></label>
    <label>Confirmação<input name="confirmation" placeholder="Digite CONFIRMAR" autoComplete="off" pattern="CONFIRMAR" required /></label>
    <button className="button button-danger" type="submit" disabled={pending || state.kind === "success"} aria-busy={pending}>
      {pending ? "Processando…" : decision === "fulfill" ? "Cumprir advertência" : "Revogar medida"}
    </button>
  </form>;
}
