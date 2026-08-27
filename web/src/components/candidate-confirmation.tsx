"use client";

import { FileCheck2, Send } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { submitRecruitmentApplication } from "@/app/recrutamento/actions";

import { CandidateJourney } from "./candidate-journey";
import type { CandidateReviewData } from "./candidate-review";

export function RecruitmentConfirmation({
  application,
  totalQuestions,
}: {
  application: CandidateReviewData["application"];
  totalQuestions: number;
}) {
  const router = useRouter();
  const [acknowledged, setAcknowledged] = useState(false);
  const [notice, setNotice] = useState("");
  const [pending, startTransition] = useTransition();

  return (
    <div className="candidate-confirmation-flow">
      <CandidateJourney
        completedQuestions={totalQuestions}
        currentStage="SUBMISSION"
        totalQuestions={totalQuestions}
      />
      <section className="candidate-confirmation-card">
        <FileCheck2 aria-hidden="true" size={34} />
        <span className="eyebrow">CONFIRMAÇÃO IRREVERSÍVEL</span>
        <h1>Confirmar envio da candidatura</h1>
        <p>Após o envio, as respostas serão encaminhadas ao Comando e não poderão mais ser alteradas.</p>
        <dl>
          <div><dt>Protocolo</dt><dd>{application.protocol}</dd></div>
          <div><dt>Candidato</dt><dd>{application.candidate_nick}</dd></div>
          <div><dt>Respostas</dt><dd>{totalQuestions} confirmadas</dd></div>
        </dl>
        <label className="candidate-confirmation-check">
          <input
            checked={acknowledged}
            onChange={(event) => setAcknowledged(event.target.checked)}
            type="checkbox"
          />
          <span>Revisei os dados e confirmo o envio definitivo desta candidatura.</span>
        </label>
        <button
          aria-busy={pending}
          className="button button-primary"
          disabled={!acknowledged || pending}
          onClick={() => startTransition(async () => {
            setNotice("Enviando candidatura...");
            const result = await submitRecruitmentApplication(application.id, application.version);
            if (result.ok) router.push("/recrutamento/sucesso");
            else setNotice(result.error ?? "Não foi possível enviar a candidatura.");
          })}
          type="button"
        >
          <Send aria-hidden="true" size={15} /> Enviar candidatura definitivamente
        </button>
        {notice && <p className="candidate-notice" role="status">{notice}</p>}
        <Link href="/recrutamento/revisao">Voltar para revisão</Link>
      </section>
    </div>
  );
}
