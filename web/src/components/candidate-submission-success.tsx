import { Check, ClipboardCheck, Clock3, ShieldCheck } from "lucide-react";
import Link from "next/link";

import { CandidateJourney } from "./candidate-journey";

export type CandidateSubmissionReceipt = {
  protocol: string;
  candidate_nick: string;
  status: "SUBMITTED";
  stage: "REVIEW";
  submitted_at: number;
};

function submittedAt(value: number): string {
  return new Intl.DateTimeFormat("pt-BR", {
    dateStyle: "long",
    timeStyle: "short",
    timeZone: "America/Sao_Paulo",
  }).format(new Date(value));
}

export function RecruitmentSubmissionSuccess({
  receipt,
  totalQuestions,
}: {
  receipt: CandidateSubmissionReceipt;
  totalQuestions: number;
}) {
  return (
    <div className="candidate-success-flow">
      <CandidateJourney
        completedQuestions={totalQuestions}
        currentStage="SUBMISSION"
        totalQuestions={totalQuestions}
      />
      <section className="candidate-success-card">
        <span className="candidate-success-seal"><Check aria-hidden="true" size={32} /></span>
        <span className="eyebrow">PROTOCOLO REGISTRADO / {receipt.protocol}</span>
        <h1>Candidatura enviada</h1>
        <p>Seu envio foi confirmado pelo sistema e encaminhado para a fila responsável.</p>

        <dl className="candidate-success-receipt">
          <div><dt>Protocolo</dt><dd>{receipt.protocol}</dd></div>
          <div><dt>Candidato</dt><dd>{receipt.candidate_nick}</dd></div>
          <div><dt>Status</dt><dd><ClipboardCheck aria-hidden="true" size={15} /> Recebida pelo sistema</dd></div>
          <div><dt>Próxima etapa</dt><dd><ShieldCheck aria-hidden="true" size={15} /> Análise inicial pelo Comando</dd></div>
        </dl>

        <p className="candidate-success-time">
          <Clock3 aria-hidden="true" size={15} /> Envio confirmado em {submittedAt(receipt.submitted_at)}.
        </p>
        <div className="candidate-success-guidance">
          <strong>O que acontece agora?</strong>
          <p>Acompanhe o protocolo para receber as atualizações públicas do processo. A decisão continua exclusivamente humana.</p>
        </div>
        <div className="candidate-review-actions">
          <Link className="button button-secondary" href="/recrutamento">Voltar ao portal</Link>
          <Link className="button button-primary" href="/minha-candidatura">Acompanhar candidatura</Link>
        </div>
      </section>
    </div>
  );
}
