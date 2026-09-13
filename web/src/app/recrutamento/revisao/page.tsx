import { ArrowLeft, Check, ClipboardList, UserRoundCheck } from "lucide-react";
import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { redirect } from "next/navigation";

import { RecruitmentProgress } from "@/components/recruitment-progress";
import { RecruitmentReviewConfirmation } from "@/components/recruitment-review-confirmation";
import { RecruitmentLoadFailure } from "@/components/recruitment-load-failure";
import { recruitmentCandidateFetch } from "@/lib/api";
import { getRecruitmentCandidateIdentity } from "@/lib/identity";

export const metadata: Metadata = {
  title: "Revisar candidatura",
  robots: { index: false, follow: false },
};

type Application = {
  id: number;
  protocol: string;
  status: string;
  candidate_nick: string;
  bgr_id: string;
  age: number;
  discord_username: string;
  discord_account_verified: boolean;
  version: number;
};

type ReviewRequirements = {
  campaign_name: string;
  minimum_age: number;
  declared_age: number;
  identity_verified: boolean;
  questions_completed: number;
};

type ReviewQuestion = {
  ordinal: number;
  title: string;
  status: string;
  answer: unknown;
};

type Review = { application: Application; requirements: ReviewRequirements; questions: ReviewQuestion[] };
type Current = { application: Pick<Application, "id" | "status"> };

function readableAnswer(answer: unknown) {
  if (answer === null || answer === undefined || answer === "") return "Sem resposta registrada.";
  if (typeof answer === "boolean") return answer ? "Sim" : "Não";
  if (Array.isArray(answer)) return answer.map(String).join(" • ");
  return String(answer);
}

export default async function RecruitmentReviewPage() {
  const identity = await getRecruitmentCandidateIdentity();
  if (!identity) redirect("/recrutamento");
  let current: Current | null;
  try {
    current = await recruitmentCandidateFetch<Current | null>(
      "/v1/me/recruitment/application",
      {},
      { preferGuest: true },
    );
  } catch (error) {
    return <RecruitmentLoadFailure error={error} retryHref="/recrutamento/revisao" />;
  }
  if (!current) redirect("/recrutamento");
  if (current.application.status !== "DRAFT") redirect("/minha-candidatura");
  let ready: { complete: boolean };
  try {
    ready = await recruitmentCandidateFetch<{ complete: boolean }>(
      `/v1/recruitment/applications/${current.application.id}/next-question`,
      {},
      { preferGuest: true },
    );
  } catch (error) {
    return <RecruitmentLoadFailure error={error} retryHref="/recrutamento/revisao" />;
  }
  if (!ready.complete) redirect("/recrutamento/avaliacao");
  let review: Review;
  try {
    review = await recruitmentCandidateFetch<Review>(
      `/v1/recruitment/applications/${current.application.id}/review`,
      {},
      { preferGuest: true },
    );
  } catch (error) {
    return <RecruitmentLoadFailure error={error} retryHref="/recrutamento/revisao" />;
  }

  return (
    <main className="assessment-shell review-shell">
      <header className="assessment-header">
        <Link href="/recrutamento">
          <span className="recruitment-brand-mark"><Image alt="" aria-hidden="true" height={38} src="/choque-command-shield.png" width={38} /></span>
          <div><strong>REVISÃO DA CANDIDATURA</strong><small>CHOQUE BGR • CONFERÊNCIA ANTES DO ENVIO</small></div>
        </Link>
        <Link href="/minha-candidatura">Consultar protocolo</Link>
      </header>

      <div className="review-stage">
        <RecruitmentProgress current="review" />
        <header className="review-heading">
          <div><span className="technical-index">REVISÃO / 04</span><h1>Confira antes de enviar.</h1></div>
          <p>Esta é uma cópia somente leitura do que será encaminhado ao Comando. Respostas já concluídas permanecem preservadas.</p>
        </header>

        <section className="review-identity" aria-labelledby="review-identity-title">
          <header><UserRoundCheck aria-hidden="true" size={20} /><h2 id="review-identity-title">Identificação</h2><code>{review.application.protocol}</code></header>
          <dl>
            <div><dt>Acesso à candidatura</dt><dd>{review.application.discord_account_verified ? "Conta Discord confirmada" : "Retomada protegida neste navegador"}</dd></div>
            <div><dt>Nick BGR</dt><dd>{review.application.candidate_nick}</dd></div>
            <div><dt>ID BGR</dt><dd>{review.application.bgr_id}</dd></div>
            <div><dt>Idade declarada</dt><dd>{review.application.age} anos</dd></div>
          </dl>
        </section>

        <section className="review-requirements" aria-labelledby="review-requirements-title">
          <header><Check aria-hidden="true" size={20} /><h2 id="review-requirements-title">Requisitos confirmados</h2><span>{review.requirements.campaign_name}</span></header>
          <div>
            <p><Check aria-hidden="true" size={15} /><span><strong>Identidade da ficha</strong>{review.requirements.identity_verified ? "Conta Discord vinculada opcionalmente" : "Candidatura sem vínculo Discord obrigatório"}</span></p>
            <p><Check aria-hidden="true" size={15} /><span><strong>Idade da campanha</strong>{review.requirements.declared_age} anos declarados • mínimo de {review.requirements.minimum_age}</span></p>
            <p><Check aria-hidden="true" size={15} /><span><strong>Avaliação concluída</strong>{review.requirements.questions_completed} questões encerradas</span></p>
          </div>
        </section>

        <section className="review-answers" aria-labelledby="review-answers-title">
          <header><ClipboardList aria-hidden="true" size={20} /><h2 id="review-answers-title">Respostas confirmadas</h2><span>{review.questions.length} itens</span></header>
          <ol>
            {review.questions.map((question) => (
              <li key={question.ordinal}>
                <header><span>Q{String(question.ordinal).padStart(2, "0")}</span><strong>{question.title}</strong><small><Check aria-hidden="true" size={13} /> Confirmada</small></header>
                <p>{readableAnswer(question.answer)}</p>
              </li>
            ))}
          </ol>
        </section>

        <div className="review-bottom-grid">
          <Link className="enlistment-secondary-action" href="/recrutamento/avaliacao"><ArrowLeft size={16} /> Voltar à avaliação</Link>
          <RecruitmentReviewConfirmation applicationId={review.application.id} applicationVersion={review.application.version} />
        </div>
      </div>
    </main>
  );
}
