import { ArrowRight, Check, Clock3, ShieldCheck } from "lucide-react";
import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { redirect } from "next/navigation";

import { RecruitmentProgress } from "@/components/recruitment-progress";
import { RecruitmentLoadFailure } from "@/components/recruitment-load-failure";
import { recruitmentCandidateFetch } from "@/lib/api";
import { getRecruitmentCandidateIdentity } from "@/lib/identity";

export const metadata: Metadata = {
  title: "Candidatura enviada",
  robots: { index: false, follow: false },
};

type ApplicationState = {
  application: {
    protocol: string;
    status: string;
    submitted_at: number | null;
  };
};

export default async function RecruitmentSubmittedPage() {
  const identity = await getRecruitmentCandidateIdentity();
  if (!identity) redirect("/recrutamento");
  let data: ApplicationState | null;
  try {
    data = await recruitmentCandidateFetch<ApplicationState | null>(
      "/v1/me/recruitment/application",
      {},
      { preferGuest: true },
    );
  } catch (error) {
    return <RecruitmentLoadFailure error={error} retryHref="/recrutamento/enviado" />;
  }
  if (!data) redirect("/recrutamento");
  if (data.application.status === "DRAFT") redirect("/recrutamento/revisao");

  return (
    <main className="assessment-shell submission-shell">
      <header className="assessment-header">
        <Link href="/recrutamento"><span className="recruitment-brand-mark"><Image alt="" aria-hidden="true" height={38} src="/choque-command-shield.png" width={38} /></span><div><strong>CANDIDATURA ENVIADA</strong><small>CHOQUE BGR • PROTOCOLO REGISTRADO</small></div></Link>
        <Link href="/recrutamento">Início</Link>
      </header>
      <div className="submission-stage">
        <RecruitmentProgress current="submission" />
        <section className="submission-confirmation">
          <div className="submission-emblem"><ShieldCheck aria-hidden="true" size={62} /><Check aria-hidden="true" size={25} /></div>
          <span className="technical-index">REGISTRO / CONCLUÍDO</span>
          <h1>Candidatura enviada.</h1>
          <p>Sua ficha entrou na fila de análise humana. Guarde o protocolo para acompanhar cada mudança de etapa.</p>
          <code>{data.application.protocol}</code>
          {data.application.submitted_at && <time dateTime={new Date(data.application.submitted_at).toISOString()}>{new Date(data.application.submitted_at).toLocaleString("pt-BR")}</time>}
        </section>
        <section className="submission-next" aria-label="Próximas etapas">
          <div><Check aria-hidden="true" size={17} /><span><strong>Candidatura recebida</strong><small>Registro concluído no sistema</small></span></div>
          <div><Clock3 aria-hidden="true" size={17} /><span><strong>Análise humana</strong><small>Acompanhe a situação pelo protocolo</small></span></div>
          <div><ShieldCheck aria-hidden="true" size={17} /><span><strong>Resultado oficial</strong><small>Publicado pelos canais autorizados</small></span></div>
        </section>
        <div className="submission-actions">
          <Link className="enlistment-primary-action" href="/minha-candidatura">Acompanhar candidatura <ArrowRight size={17} /></Link>
          <Link className="enlistment-secondary-action" href="/recrutamento">Voltar ao início</Link>
        </div>
      </div>
    </main>
  );
}
