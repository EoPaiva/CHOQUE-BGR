import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { redirect } from "next/navigation";

import { RecruitmentConfirmation } from "@/components/candidate-confirmation";
import type { CandidateReviewData } from "@/components/candidate-review";
import { recruitmentCandidateFetch } from "@/lib/api";
import { getRecruitmentCandidateIdentity } from "@/lib/identity";

export const metadata: Metadata = {
  title: "Confirmação da candidatura",
  robots: { index: false, follow: false },
};

type Application = { id: number; status: string };

export default async function RecruitmentConfirmationPage() {
  const identity = await getRecruitmentCandidateIdentity();
  if (!identity) redirect("/recrutamento");
  const current = await recruitmentCandidateFetch<{ application: Application } | null>(
    "/v1/me/recruitment/application",
  );
  if (!current) redirect("/recrutamento");
  if (current.application.status !== "DRAFT") redirect("/minha-candidatura");
  const review = await recruitmentCandidateFetch<CandidateReviewData>(
    `/v1/recruitment/applications/${current.application.id}/review`,
  );

  return (
    <main className="assessment-shell candidate-review-shell">
      <header className="assessment-header">
        <Link href="/recrutamento"><span className="recruitment-brand-mark"><Image alt="" aria-hidden="true" height={38} src="/choque-emblem.png" width={38} /></span><div><strong>CONFIRMAÇÃO DE ALISTAMENTO</strong><small>CHOQUE BGR • ENVIO DEFINITIVO</small></div></Link>
        <Link href="/minha-candidatura">Consultar protocolo</Link>
      </header>
      <div className="assessment-stage">
        <RecruitmentConfirmation
          application={review.application}
          totalQuestions={review.progress.total}
        />
      </div>
    </main>
  );
}
