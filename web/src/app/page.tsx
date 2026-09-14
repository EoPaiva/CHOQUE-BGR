import { ArrowRight, Award, CheckCircle2, Clock3, ExternalLink, Shield, Target, Users } from "lucide-react";
import Image from "next/image";
import Link from "next/link";

import { recruitmentPublicFetch } from "@/lib/api";

import styles from "./home.module.css";

type LandingSummary = {
  total_valid_hours_ms: number;
  active_members: number;
  new_members_30d: number;
  completed_courses: number;
};

const number = new Intl.NumberFormat("pt-BR");

async function getSummary(): Promise<LandingSummary | null> {
  try {
    return await recruitmentPublicFetch<LandingSummary>("/v1/public/landing");
  } catch {
    return null;
  }
}

export default async function Home() {
  const summary = await getSummary();
  const stats = [
    [summary ? `${number.format(Math.floor(summary.total_valid_hours_ms / 3_600_000))}h` : "—", "HORAS VALIDADAS"],
    [summary ? number.format(summary.active_members) : "—", "EFETIVO ATIVO"],
    [summary ? number.format(summary.new_members_30d) : "—", "NOVOS MEMBROS · 30D"],
    [summary ? number.format(summary.completed_courses) : "—", "FORMAÇÕES REGISTRADAS"],
  ];

  return (
    <main className={styles.page}>
      <header className={styles.nav}>
        <Link className={styles.brand} href="/" aria-label="CHOQUE BGR — início">
          <Image src="/choque-command-shield.png" alt="" width={42} height={42} priority />
          <span><strong>CHOQUE</strong><small>COMANDO DE POLICIAMENTO</small></span>
        </Link>
        <nav aria-label="Navegação pública">
          <a href="#inicio">INÍCIO</a><a href="#sobre">SOBRE</a>
          <a href="#requisitos">REQUISITOS</a><a href="#processo">PROCESSO</a>
          <a href="#contato">CONTATO</a>
        </nav>
        <Link className={styles.login} href="/login">ENTRAR</Link>
      </header>

      <section className={styles.hero} id="inicio">
        <Image
          className={styles.heroOperators}
          src="/choque-hero-operators.png"
          alt="Três operadores da CHOQUE em cenário tático"
          width={1448}
          height={1086}
          sizes="(max-width: 620px) 155vw, (max-width: 900px) 115vw, 76vw"
          priority
        />
        <div className={styles.heroGlow} />
        <div className={styles.heroCopy}>
          <span className={styles.eyebrow}>DISCIPLINA · HONRA · LEALDADE</span>
          <h1>CHOQUE</h1>
          <p>Uma estrutura forte é construída<br />por pessoas determinadas.</p>
          <div className={styles.heroActions}>
            <Link className={styles.primary} href="/recrutamento">
              INICIAR CANDIDATURA <ArrowRight size={17} />
            </Link>
            <a className={styles.secondary} href="#processo">CONHECER O PROCESSO</a>
          </div>
          <span className={styles.dataState}>
            <i className={summary ? styles.online : styles.degraded} />
            {summary ? "INDICADORES OFICIAIS ATUALIZADOS" : "INDICADORES TEMPORARIAMENTE INDISPONÍVEIS"}
          </span>
        </div>
        <dl className={styles.stats} aria-label="Indicadores públicos da CHOQUE">
          {stats.map(([value, label]) => (
            <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
          ))}
        </dl>
      </section>

      <section className={styles.section} id="sobre">
        <header>
          <span className={styles.eyebrow}>01 / SOBRE A CHOQUE</span>
          <h2>Uma equipe preparada.<br />Uma conduta inegociável.</h2>
        </header>
        <div className={styles.pillars}>
          <article><Target /><strong>DISCIPLINA</strong><p>Procedimento, preparo e constância em cada decisão.</p></article>
          <article><Award /><strong>HONRA</strong><p>Responsabilidade pelo que fazemos e pelo que registramos.</p></article>
          <article><Shield /><strong>LEALDADE</strong><p>Confiança construída pela equipe, missão após missão.</p></article>
        </div>
      </section>

      <section className={`${styles.section} ${styles.split}`} id="requisitos">
        <header>
          <span className={styles.eyebrow}>02 / REQUISITOS</span>
          <h2>Antes de iniciar<br />sua candidatura.</h2>
          <p>Os critérios oficiais são carregados dentro da campanha ativa. A elegibilidade e a decisão final permanecem humanas.</p>
        </header>
        <ul className={styles.requirements}>
          <li><CheckCircle2 /><span><strong>Identificação verificável</strong><small>Discord e dados do personagem vinculados à mesma candidatura.</small></span></li>
          <li><CheckCircle2 /><span><strong>Disponibilidade e conduta</strong><small>Compromisso com treinamento, atividade e protocolos institucionais.</small></span></li>
          <li><CheckCircle2 /><span><strong>Avaliação teórica</strong><small>Questionário oficial concluído antes da revisão e do envio final.</small></span></li>
        </ul>
      </section>

      <section className={styles.section} id="processo">
        <header>
          <span className={styles.eyebrow}>03 / PROCESSO DE RECRUTAMENTO</span>
          <h2>Do primeiro contato<br />à decisão final.</h2>
        </header>
        <ol className={styles.process}>
          {[
            ["01", "IDENTIFICAÇÃO", "Dados básicos e vínculo com o Discord."],
            ["02", "REQUISITOS", "Ciência dos critérios da campanha ativa."],
            ["03", "AVALIAÇÃO", "Questões oficiais e progresso preservado."],
            ["04", "REVISÃO", "Conferência completa antes do envio."],
            ["05", "ANÁLISE", "Triagem, entrevista e decisão humana."],
          ].map(([index, title, copy]) => (
            <li key={index}><span>{index}</span><strong>{title}</strong><p>{copy}</p></li>
          ))}
        </ol>
        <Link className={styles.primary} href="/recrutamento">
          ABRIR RECRUTAMENTO <ArrowRight size={17} />
        </Link>
      </section>

      <section className={`${styles.section} ${styles.contact}`} id="contato">
        <div>
          <span className={styles.eyebrow}>04 / CANAIS OFICIAIS</span>
          <h2>Entre em contato<br />pelos canais corretos.</h2>
        </div>
        <div className={styles.contactActions}>
          <a className={styles.primary} href="https://choquebgr.online/discord" rel="noreferrer">
            <Users size={17} /> DISCORD OFICIAL <ExternalLink size={14} />
          </a>
          <Link className={styles.secondary} href="/status"><Clock3 size={16} /> STATUS DO SISTEMA</Link>
          <Link className={styles.secondary} href="/login"><Shield size={16} /> CENTRAL DE COMANDO</Link>
        </div>
      </section>

      <footer className={styles.footer}>
        <span>CHOQUE · BGR</span><small>Disciplina, honra e lealdade.</small>
      </footer>
    </main>
  );
}
