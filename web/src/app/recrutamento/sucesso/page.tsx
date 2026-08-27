import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { redirect } from "next/navigation";

import {
  type CandidateSubmissionReceipt,
  RecruitmentSubmissionSuccess,
} from "@/components/candidate-submission-success";
import { recruitmentCandidateFetch } from "@/lib/api";
import { getRecruitmentCandidateIdentity } from "@/lib/identity";

export const metadata: Metadata = {
  title: "Candidatura enviada",
  robots: { index: false, follow: false },
};

type ApplicationState = {
  application: { id: number; status: string };
  progress: { total: number; completed: number };
};

export default async function RecruitmentSuccessPage() {
  const identity = await getRecruitmentCandidateIdentity();
  if (!identity) redirect("/recrutamento");
  const current = await recruitmentCandidateFetch<ApplicationState | null>(
    "/v1/me/recruitment/application",
  );
  if (!current) redirect("/recrutamento");
  if (current.application.status === "DRAFT") redirect("/recrutamento/confirmacao");
  if (current.application.status !== "SUBMITTED") redirect("/minha-candidatura");
  const receipt = await recruitmentCandidateFetch<CandidateSubmissionReceipt>(
    `/v1/recruitment/applications/${current.application.id}/submission-receipt`,
  );

  return (
    <main className="assessment-shell candidate-review-shell">
      <header className="assessment-header">
        <Link href="/recrutamento"><span className="recruitment-brand-mark"><Image alt="" aria-hidden="true" height={38} src="/choque-emblem.png" width={38} /></span><div><strong>PROTOCOLO DE ALISTAMENTO</strong><small>CHOQUE BGR • ENVIO CONFIRMADO</small></div></Link>
        <Link href="/minha-candidatura">Consultar protocolo</Link>
      </header>
      <div className="assessment-stage">
        <RecruitmentSubmissionSuccess
          receipt={receipt}
          totalQuestions={current.progress.total}
        />
      </div>
    </main>
  );
}
