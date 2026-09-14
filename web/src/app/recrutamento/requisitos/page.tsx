import { ArrowLeft, ArrowRight, Check, ClipboardCheck, ShieldCheck, UserRoundCheck } from "lucide-react";
import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { redirect } from "next/navigation";

import { RecruitmentProgress } from "@/components/recruitment-progress";
import { RecruitmentLoadFailure } from "@/components/recruitment-load-failure";
import { recruitmentCandidateFetch, recruitmentPublicFetch } from "@/lib/api";
import { getRecruitmentCandidateIdentity } from "@/lib/identity";

export const metadata: Metadata = {
  title: "Requisitos do alistamento",
  robots: { index: false, follow: false },
};

type Campaign = {
  name: string;
  status: string;
  minimum_age: number;
  question_count: number;
};

type Application = {
  id: number;
  protocol: string;
  status: string;
};

export default async function RecruitmentRequirementsPage() {
  const identity = await getRecruitmentCandidateIdentity();
  if (!identity) redirect("/recrutamento");

  let campaignResult: { campaign: Campaign | null };
  let current: { application: Application } | null;
  try {
    [campaignResult, current] = await Promise.all([
      recruitmentPublicFetch<{ campaign: Campaign | null }>("/v1/recruitment/current"),
      recruitmentCandidateFetch<{ application: Application } | null>(
        "/v1/me/recruitment/application",
        {},
        { preferGuest: true },
      ),
    ]);
  } catch (error) {
    return <RecruitmentLoadFailure error={error} retryHref="/recrutamento/requisitos" />;
  }

  if (!current) redirect("/recrutamento");
  if (current.application.status !== "DRAFT") redirect("/minha-candidatura");
  const campaign = campaignResult.campaign;
  if (!campaign) redirect("/recrutamento");

  const checklist = [
    `Ter pelo menos ${campaign.minimum_age} anos na data da candidatura.`,
    "Manter o acesso a este navegador enquanto a candidatura estiver em preenchimento.",
    "Informar o Nick e o ID utilizados no servidor BGR.",
    `Responder às ${campaign.question_count} questões da campanha sem ajuda de terceiros.`,
    "Conhecer as regras básicas de Roleplay policial, comunicação e códigos Q.",
  ];

  return (
    <main className="assessment-shell requirements-shell">
      <header className="assessment-header">
        <Link href="/recrutamento">
          <span className="recruitment-brand-mark">
            <Image alt="" aria-hidden="true" height={38} src="/choque-command-shield.png" width={38} />
          </span>
          <div><strong>REQUISITOS DO ALISTAMENTO</strong><small>CHOQUE BGR • DIRETRIZ DA CAMPANHA</small></div>
        </Link>
        <Link href="/minha-candidatura">Consultar protocolo</Link>
      </header>

      <div className="requirements-stage">
        <RecruitmentProgress current="requirements" />

        <section className="requirements-layout" aria-labelledby="requirements-title">
          <div className="requirements-copy">
            <span className="technical-index">DIRETRIZ / 02</span>
            <h1 id="requirements-title">Confirme sua prontidão.</h1>
            <p>
              Leia os requisitos antes de iniciar. A avaliação é individual, tem controle do
              servidor e pode ser retomada neste navegador enquanto o acesso estiver válido.
            </p>
            <div className="requirements-identity" role="status">
              <UserRoundCheck aria-hidden="true" size={22} />
              <div><span>RETOMADA PROTEGIDA</span><strong>Acesso válido neste navegador</strong></div>
              <code>{current.application.protocol}</code>
            </div>
          </div>

          <div className="requirements-operation">
            <header>
              <div><span>CAMPANHA</span><strong>{campaign.name}</strong></div>
              <div><span>AVALIAÇÃO</span><strong>{campaign.question_count} questões</strong></div>
              <div><span>IDADE MÍNIMA</span><strong>{campaign.minimum_age} anos</strong></div>
            </header>
            <ul className="requirements-checklist">
              {checklist.map((item, index) => (
                <li key={item}>
                  <span aria-hidden="true">{String(index + 1).padStart(2, "0")}</span>
                  <Check aria-hidden="true" size={17} />
                  <p>{item}</p>
                </li>
              ))}
            </ul>
            <aside className="requirements-integrity">
              <ShieldCheck aria-hidden="true" size={20} />
              <p><strong>Compromisso de integridade</strong>O resultado passa por análise humana; nenhum sinal isolado decide sua candidatura.</p>
            </aside>
            <div className="requirements-actions">
              <Link className="enlistment-secondary-action" href="/recrutamento#candidatura"><ArrowLeft size={16} /> Voltar à identificação</Link>
              <Link className="enlistment-primary-action" href="/recrutamento/avaliacao">Estou pronto para a avaliação <ArrowRight size={17} /></Link>
            </div>
          </div>
        </section>

        <footer className="requirements-footer">
          <ClipboardCheck aria-hidden="true" size={18} />
          <span>Sua ficha já foi criada. Nenhuma resposta será enviada antes da confirmação final.</span>
        </footer>
      </div>
    </main>
  );
}
