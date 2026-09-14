import { ArrowLeft, ArrowRight, ClipboardCheck, Search, Shield, ShieldCheck } from "lucide-react";
import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";

import { RecruitmentProgress } from "@/components/recruitment-progress";
import { recruitmentCandidateFetch, recruitmentPublicFetch } from "@/lib/api";
import { getRecruitmentCandidateIdentity, getRecruitmentDiscordSessionIdentity } from "@/lib/identity";

import { startRecruitmentApplication } from "./actions";

export const metadata: Metadata = {
  title: "Recrutamento",
  description: "Inicie e acompanhe sua candidatura oficial para a CHOQUE - BGR.",
  alternates: { canonical: "/recrutamento" },
};

type Campaign = {
  id: number;
  public_id: string;
  name: string;
  status: string;
  opens_at: number | null;
  closes_at: number | null;
  minimum_age: number;
  maximum_applications: number | null;
  question_count: number;
};
type Eligibility = {
  eligible: boolean;
  reasons: string[];
  active_application: { id: number; protocol: string; status: string } | null;
  cooldown_until: number | null;
};
const reasonLabels: Record<string, string> = {
  RECRUITMENT_CLOSED: "O processo seletivo não está recebendo novas candidaturas.",
  ACTIVE_MEMBER_LINK: "Sua conta já possui vínculo ativo com o efetivo.",
  ACTIVE_APPLICATION: "Você já possui uma candidatura em andamento.",
  COOLDOWN_ACTIVE: "Existe um período de espera antes de uma nova tentativa.",
  CAPACITY_REACHED: "O limite desta campanha foi atingido.",
  ADMINISTRATIVE_BLOCK: "Existe uma restrição administrativa ativa.",
};
const startNotices: Record<string, string> = {
  "invalid-form": "Confira os campos obrigatórios e informe um ID Discord válido antes de continuar.",
  "start-failed": "Não foi possível iniciar a candidatura agora. Nenhum dado foi confirmado; tente novamente.",
};

export default async function RecruitmentLandingPage({
  searchParams,
}: { searchParams?: Promise<{ notice?: string; reference?: string }> } = {}) {
  const query = searchParams ? await searchParams : {};
  const sessionIdentity = await getRecruitmentDiscordSessionIdentity();
  const identity = sessionIdentity ?? await getRecruitmentCandidateIdentity();
  let campaign: Campaign | null = null;
  let eligibility: Eligibility | null = null;
  let unavailable = "";
  try {
    const current = await recruitmentPublicFetch<{ campaign: Campaign | null }>("/v1/recruitment/current");
    campaign = current.campaign;
    if (identity) eligibility = await recruitmentCandidateFetch<Eligibility>("/v1/recruitment/eligibility", {}, { preferGuest: true });
  } catch (error) {
    console.error("[recruitment] API load failed", {
      status: error instanceof Error && "status" in error ? error.status : undefined,
      correlationId: error instanceof Error && "correlationId" in error ? error.correlationId : undefined,
      name: error instanceof Error ? error.name : "unknown",
    });
    unavailable = "A Central de Recrutamento não respondeu. Nenhuma candidatura foi iniciada ou alterada.";
  }
  const open = campaign?.status === "OPEN";
  const activeApplication = eligibility?.active_application;
  const continueHref = activeApplication?.status === "DRAFT" ? "/recrutamento/requisitos" : "/minha-candidatura";

  return <main className="recruitment-ux">
    <header className="recruitment-ux-nav">
      <Link className="recruitment-ux-brand" href="/"><Image alt="" aria-hidden="true" height={35} src="/choque-command-shield.png" width={35} priority /><span><strong>CHOQUE</strong><small>PROCESSO DE RECRUTAMENTO</small></span></Link>
      <nav aria-label="Navegação do recrutamento"><Link href="/"><ArrowLeft size={15} /> Voltar ao início</Link><Link href="/minha-candidatura"><Search size={15} /> Consultar candidatura</Link>{sessionIdentity && <Link href="/dashboard" aria-label="Centro de Comando"><Shield size={15} aria-hidden="true" /> Centro de Comando</Link>}</nav>
    </header>
    <div className="recruitment-ux-layout">
      <aside className="recruitment-ux-visual" aria-label="Alistamento CHOQUE">
        <Image src="/choque-hero-operators.png" alt="Operadores da CHOQUE em cenário tático" fill sizes="(max-width: 900px) 100vw, 36vw" priority />
        <div><span className="technical-index">CHOQUE / BGR</span><strong>Disciplina.<br />Honra.<br />Lealdade.</strong><p>Uma estrutura forte é construída por pessoas determinadas.</p></div>
      </aside>
      <section className="recruitment-ux-workspace" aria-labelledby="recruitment-title">
        <div className="recruitment-ux-heading"><span className="technical-index">CENTRAL DE ALISTAMENTO / 01</span><h1 id="recruitment-title">Processo de recrutamento</h1><p>Preencha seus dados corretamente. A ficha pode ser retomada neste navegador; o Comando decide após análise humana.</p></div>
        <RecruitmentProgress current="identification" />
        <div className="recruitment-ux-panel" id="candidatura">
          <div className="recruitment-ux-panel-head"><div><span className="technical-index">ETAPA 01 DE 05</span><h2>Identificação</h2><p>Os critérios e as questões oficiais aparecem nas próximas etapas.</p></div><div className="recruitment-ux-campaign"><span>SITUAÇÃO</span><strong>{open ? "ALISTAMENTO ABERTO" : "ALISTAMENTO INDISPONÍVEL"}</strong>{campaign && <small>{campaign.name} · {campaign.question_count} questões</small>}</div></div>
          {query.notice && startNotices[query.notice] && <p className="candidate-notice" role="alert">{startNotices[query.notice]}{query.reference ? <> Referência: <code>{query.reference}</code>.</> : null}</p>}
          {unavailable ? <div className="candidate-blocked" role="alert"><strong>Portal indisponível</strong><p>{unavailable}</p><p>Atualize a página em alguns instantes antes de tentar novamente.</p></div>
            : activeApplication ? <div className="candidate-login"><ClipboardCheck size={28} aria-hidden="true" /><div><h3>Candidatura em andamento</h3><p>Protocolo <strong>{activeApplication.protocol}</strong> • {activeApplication.status}</p></div><Link className="enlistment-primary-action" href={continueHref}>Continuar <ArrowRight size={16} /></Link></div>
              : open && (!identity || eligibility?.eligible === true) ? <form action={startRecruitmentApplication} className="recruitment-ux-form">
                <label>Nick no servidor BGR<input autoComplete="nickname" name="candidateNick" placeholder="Seu nick no jogo" required minLength={2} maxLength={80} /></label>
                <label>ID no servidor BGR<input inputMode="numeric" name="bgrId" placeholder="Seu ID" required maxLength={40} /></label>
                <label>ID Discord<input autoComplete="username" defaultValue={sessionIdentity?.discordId ?? ""} inputMode="numeric" name="discordId" pattern="[0-9]{15,22}" placeholder="Seu ID Discord" required minLength={15} maxLength={22} /></label>
                <label>Idade<input inputMode="numeric" name="age" required min={13} max={100} type="number" placeholder="Sua idade" /></label>
                <label className="recruitment-ux-consent"><input name="consent" required type="checkbox" value="accepted" /><span>Confirmo que os dados são verdadeiros e autorizo seu uso somente para recrutamento, auditoria e ingresso na CHOQUE - BGR.</span></label>
                <p className="recruitment-ux-discord-requirement">É obrigatório estar no <Link href="https://choquebgr.online/discord">Discord oficial da CHOQUE - BGR</Link> para participar. A autenticação pelo Discord não é obrigatória: informe somente seu ID Discord acima.</p>
                <div className="recruitment-ux-form-actions"><span><ShieldCheck size={17} aria-hidden="true" /> Dados restritos ao processo seletivo</span><button className="enlistment-primary-action" type="submit">Avançar para os requisitos <ArrowRight size={17} /></button></div>
              </form>
                : <div className="candidate-blocked"><strong>{open ? "Candidatura não pode ser iniciada" : "Candidatura indisponível"}</strong>{eligibility?.reasons.map((reason) => <p key={reason}>{reasonLabels[reason] ?? reason}</p>)}{eligibility?.cooldown_until && <p>Nova tentativa a partir de <time>{new Date(eligibility.cooldown_until).toLocaleString("pt-BR")}</time>.</p>}</div>}
        </div>
        <footer className="recruitment-ux-footer"><span>01 / IDENTIFICAÇÃO</span><span>Acompanhe sua candidatura pelo protocolo após o envio.</span><Link href="https://choquebgr.online/discord">Discord oficial da CHOQUE <ArrowRight size={14} /></Link></footer>
      </section>
    </div>
  </main>;
}
