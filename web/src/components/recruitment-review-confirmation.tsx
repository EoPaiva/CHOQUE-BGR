"use client";

import { ArrowRight, Send } from "lucide-react";
import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";

import { submitRecruitmentApplication } from "@/app/recrutamento/actions";

export function RecruitmentReviewConfirmation({
  applicationId,
  applicationVersion,
}: {
  applicationId: number;
  applicationVersion: number;
}) {
  const router = useRouter();
  const [confirmed, setConfirmed] = useState(false);
  const [notice, setNotice] = useState("");
  const [pending, startTransition] = useTransition();

  return (
    <form
      className="review-confirmation"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        if (!confirmed) {
          setNotice("Confirme que revisou os dados antes de enviar.");
          return;
        }
        setNotice("");
        startTransition(async () => {
          const result = await submitRecruitmentApplication(applicationId, applicationVersion);
          if (result.ok) router.push("/recrutamento/enviado");
          else setNotice(result.error ?? "Não foi possível enviar a candidatura.");
        });
      }}
    >
      <div className="review-final-order">
        <Send aria-hidden="true" size={22} />
        <div>
          <span>ORDEM FINAL / ENVIO</span>
          <strong>Depois do envio, as respostas não poderão ser alteradas.</strong>
        </div>
      </div>
      <label className="review-confirmation-check">
        <input
          checked={confirmed}
          disabled={pending}
          onChange={(event) => setConfirmed(event.target.checked)}
          type="checkbox"
        />
        <span>Revisei minha identificação e todas as respostas. Confirmo o envio para análise humana.</span>
      </label>
      <button aria-busy={pending} className="enlistment-primary-action" disabled={pending} type="submit">
        {pending ? "Enviando candidatura..." : "Confirmar e enviar"} <ArrowRight aria-hidden="true" size={17} />
      </button>
      {notice && <p className="candidate-notice" role="status">{notice}</p>}
    </form>
  );
}
