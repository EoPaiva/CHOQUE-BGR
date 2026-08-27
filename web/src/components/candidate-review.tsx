"use client";

import { Check, PencilLine, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { returnToPreviousRecruitmentQuestion } from "@/app/recrutamento/actions";

import { CandidateJourney } from "./candidate-journey";

export type CandidateReviewData = {
  application: {
    id: number;
    protocol: string;
    version: number;
    candidate_nick: string;
    bgr_id: string;
    age: number;
    discord_username: string;
    discord_global_name: string | null;
    started_at: number;
  };
  campaign: {
    name: string;
    minimum_age: number;
    closes_at: number | null;
  };
  requirements: {
    account_ownership_verified: boolean;
    consent_accepted: boolean;
    minimum_age_met: boolean;
    guild_membership_required: boolean;
    guild_membership_verified: boolean;
  };
  questions: Array<{
    ordinal: number;
    title: string;
    type: string;
    status: string;
    answer: unknown;
    correction_allowed: boolean;
    correction_message: string;
  }>;
  progress: { completed: number; total: number };
};

function displayAnswer(answer: unknown, status: string): string {
  if (status === "SKIPPED") return "Não se aplicou";
  if (typeof answer === "boolean") return answer ? "Sim" : "Não";
  if (Array.isArray(answer)) return answer.map(String).join(", ");
  if (typeof answer === "string" || typeof answer === "number") return String(answer);
  return "Sem resposta registrada";
}

function Requirement({ children, met }: { children: React.ReactNode; met: boolean }) {
  return (
    <li className={met ? "met" : "not-met"}>
      {met ? <Check aria-hidden="true" size={15} /> : <ShieldCheck aria-hidden="true" size={15} />}
      <span>{children}</span>
    </li>
  );
}

export function RecruitmentReview({ data }: { data: CandidateReviewData }) {
  const router = useRouter();
  const [notice, setNotice] = useState("");
  const [pending, startTransition] = useTransition();
  const discordName = data.application.discord_global_name || data.application.discord_username;

  return (
    <div className="candidate-review-flow">
      <CandidateJourney
        completedQuestions={data.progress.completed}
        currentStage="REVIEW"
        totalQuestions={data.progress.total}
      />
      <section className="candidate-review-intro">
        <span className="eyebrow">REVISÃO FINAL / PROTOCOLO {data.application.protocol}</span>
        <h1>Revise sua candidatura</h1>
        <p>Confira os dados e respostas abaixo. O envio definitivo ocorrerá somente na próxima etapa.</p>
      </section>

      <div className="candidate-review-grid">
        <section className="candidate-review-section">
          <header><span>01</span><div><h2>Identificação</h2><p>Dados informados no início do alistamento.</p></div></header>
          <dl className="candidate-review-facts">
            <div><dt>Nome militar</dt><dd>{data.application.candidate_nick}</dd></div>
            <div><dt>ID BGR</dt><dd>{data.application.bgr_id}</dd></div>
            <div><dt>Idade</dt><dd>{data.application.age} anos</dd></div>
            <div><dt>Discord</dt><dd>{discordName}</dd></div>
          </dl>
        </section>

        <section className="candidate-review-section">
          <header><span>02</span><div><h2>Requisitos verificados</h2><p>Validações factuais do processo seletivo.</p></div></header>
          <ul className="candidate-requirement-list">
            <Requirement met={data.requirements.account_ownership_verified}>Conta Discord verificada</Requirement>
            <Requirement met={data.requirements.consent_accepted}>Termos e privacidade aceitos</Requirement>
            <Requirement met={data.requirements.minimum_age_met}>Idade mínima atendida</Requirement>
            <Requirement met={!data.requirements.guild_membership_required}>Presença no servidor não obrigatória</Requirement>
          </ul>
        </section>
      </div>

      <section className="candidate-review-section candidate-answer-review">
        <header><span>03</span><div><h2>Respostas confirmadas</h2><p>Somente a última resposta elegível pode ser reaberta.</p></div></header>
        <div className="candidate-reviewed-answers">
          {data.questions.map((question) => (
            <article key={question.ordinal}>
              <div className="candidate-answer-heading">
                <span>QUESTÃO {String(question.ordinal).padStart(2, "0")}</span>
                <strong>{question.title}</strong>
              </div>
              <p>{displayAnswer(question.answer, question.status)}</p>
              {question.correction_allowed ? (
                <button
                  aria-busy={pending}
                  className="button button-secondary"
                  disabled={pending}
                  onClick={() => startTransition(async () => {
                    setNotice(`Reabrindo a questão ${question.ordinal}...`);
                    const result = await returnToPreviousRecruitmentQuestion(data.application.id);
                    if (result.ok) router.push("/recrutamento/avaliacao");
                    else setNotice(result.error ?? "Não foi possível corrigir a resposta.");
                  })}
                  type="button"
                >
                  <PencilLine aria-hidden="true" size={14} /> Corrigir esta resposta
                </button>
              ) : <small>{question.correction_message}</small>}
            </article>
          ))}
        </div>
      </section>

      {notice && <p className="candidate-notice" role="status">{notice}</p>}
      <div className="candidate-review-actions">
        <Link className="button button-secondary" href="/recrutamento/avaliacao">Voltar à avaliação</Link>
        <Link className="button button-primary" href="/recrutamento/confirmacao">Continuar para confirmação</Link>
      </div>
    </div>
  );
}
