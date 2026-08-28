"use client";

import { useActionState } from "react";

import { FormFeedback } from "@/components/ui";

import { decideCourseApplication, type CourseActionState } from "./actions";

const IDLE: CourseActionState = { kind: "idle", message: "" };

export function CourseDecisionForm({ applicationId, version }: { applicationId: number; version: number }) {
  const [state, formAction, pending] = useActionState(decideCourseApplication, IDLE);
  return <form action={formAction} className="decision-form training-decision-form" aria-label="Decisão da inscrição em curso">
    <input name="applicationId" type="hidden" value={String(applicationId)} />
    <input name="expectedVersion" type="hidden" value={String(version)} />
    <FormFeedback kind={state.kind} message={state.message} reference={state.reference} />
    <label>Justificativa<textarea name="reason" minLength={3} maxLength={500} required rows={3} /></label>
    <label>Confirmação<input name="confirmation" placeholder="Digite CONFIRMAR" autoComplete="off" pattern="CONFIRMAR" required /></label>
    <div className="decision-actions">
      <button className="button button-primary" type="submit" name="approved" value="true" disabled={pending || state.kind === "success"} aria-busy={pending}>{pending ? "Processando…" : "Aprovar inscrição"}</button>
      <button className="button button-danger" type="submit" name="approved" value="false" disabled={pending || state.kind === "success"} aria-busy={pending}>{pending ? "Processando…" : "Recusar inscrição"}</button>
    </div>
  </form>;
}
