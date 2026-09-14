import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { redirect } from "next/navigation";

import { CandidateQuestion, type ReadyQuestion } from "@/components/candidate-question";
import { RecruitmentProgress } from "@/components/recruitment-progress";
import { RecruitmentLoadFailure } from "@/components/recruitment-load-failure";
import { recruitmentCandidateFetch } from "@/lib/api";
import { getRecruitmentCandidateIdentity } from "@/lib/identity";

export const metadata: Metadata = {
  title: "Avaliação de alistamento",
  robots: { index: false, follow: false },
};

type Application = { id: number; protocol: string; status: string };

export default async function RecruitmentAssessmentPage() {
  const identity = await getRecruitmentCandidateIdentity();
  if (!identity) redirect("/recrutamento");
  let current: { application: Application } | null;
  try {
    current = await recruitmentCandidateFetch<{ application: Application } | null>(
      "/v1/me/recruitment/application",
      {},
      { preferGuest: true },
    );
  } catch (error) {
    return <RecruitmentLoadFailure error={error} retryHref="/recrutamento/avaliacao" />;
  }
  if (!current) redirect("/recrutamento");
  if (current.application.status !== "DRAFT") redirect("/minha-candidatura");
  let ready: ReadyQuestion;
  try {
    ready = await recruitmentCandidateFetch<ReadyQuestion>(
      `/v1/recruitment/applications/${current.application.id}/next-question`,
      {},
      { preferGuest: true },
    );
  } catch (error) {
    return <RecruitmentLoadFailure error={error} retryHref="/recrutamento/avaliacao" />;
  }
  return (
    <main className="assessment-shell">
      <header className="assessment-header"><Link href="/recrutamento"><span className="recruitment-brand-mark"><Image alt="" aria-hidden="true" height={38} src="/choque-command-shield.png" width={38} /></span><div><strong>AVALIAÇÃO DE ALISTAMENTO</strong><small>CHOQUE BGR • AMBIENTE CONTROLADO</small></div></Link><Link href="/minha-candidatura">Consultar protocolo</Link></header>
      <span aria-hidden="true" className="assessment-watermark">{current.application.protocol}</span>
      <div className="assessment-stage">
        <RecruitmentProgress current="assessment" />
        <CandidateQuestion
          key={ready.complete ? `complete:${ready.application_version ?? "current"}` : `question:${ready.id}:${ready.status}`}
          applicationId={current.application.id}
          protocol={current.application.protocol}
          ready={ready}
        />
      </div>
    </main>
  );
}
