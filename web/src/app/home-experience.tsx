"use client";

import { ArrowLeft, ArrowRight, Award, CheckCircle2, Clock3, ExternalLink, Shield, Target, Users } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import styles from "./home.module.css";

type Screen = "inicio" | "sobre" | "requisitos" | "processo" | "contato";
type Statistic = { label: string; value: string };
const screens: { id: Screen; label: string }[] = [
  { id: "inicio", label: "INÍCIO" }, { id: "sobre", label: "SOBRE" },
  { id: "requisitos", label: "REQUISITOS" }, { id: "processo", label: "PROCESSO" },
  { id: "contato", label: "CONTATO" },
];
const processSteps = [
  ["IDENTIFICAÇÃO", "Seus dados e o ID Discord declarado compõem a ficha inicial."],
  ["REQUISITOS", "Confira os critérios da campanha ativa antes de prosseguir."],
  ["AVALIAÇÃO", "Responda às questões oficiais com progresso preservado pelo sistema."],
  ["REVISÃO", "Leia a ficha e confirme o envio somente quando estiver pronta."],
  ["ANÁLISE", "A equipe autorizada conduz a triagem e registra a decisão."],
] as const;

function screenFromHash(): Screen {
  const hash = window.location.hash.slice(1);
  return screens.find(({ id }) => id === hash)?.id ?? "inicio";
}

export function HomeExperience({ statistics, available }: { statistics: Statistic[]; available: boolean }) {
  const [screen, setScreen] = useState<Screen>("inicio");
  const [selectedStep, setSelectedStep] = useState(0);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const mounted = useRef(false);

  useEffect(() => {
    const synchronize = () => setScreen(screenFromHash());
    synchronize();
    window.addEventListener("hashchange", synchronize);
    window.addEventListener("popstate", synchronize);
    return () => { window.removeEventListener("hashchange", synchronize); window.removeEventListener("popstate", synchronize); };
  }, []);
  useEffect(() => {
    if (!mounted.current) { mounted.current = true; return; }
    headingRef.current?.focus({ preventScroll: true });
  }, [screen]);
  const navigate = useCallback((next: Screen) => {
    if (next === screen) return;
    window.history.pushState(null, "", next === "inicio" ? window.location.pathname : `#${next}`);
    setScreen(next);
  }, [screen]);

  return <main className={styles.page}>
    <header className={styles.nav}>
      <button className={styles.brand} type="button" onClick={() => navigate("inicio")} aria-label="CHOQUE BGR — início">
        <Image src="/choque-command-shield.png" alt="" width={42} height={42} priority />
        <span><strong>CHOQUE</strong><small>COMANDO DE POLICIAMENTO</small></span>
      </button>
      <nav aria-label="Navegação pública">{screens.map(({ id, label }) =>
        <button key={id} type="button" aria-current={screen === id ? "page" : undefined} onClick={() => navigate(id)}>{label}</button>
      )}</nav>
      <Link className={styles.login} href="/login">ENTRAR</Link>
    </header>

    <div className={styles.stage} key={screen}>
      {screen === "inicio" && <section className={styles.hero} aria-labelledby="home-title">
        <Image className={styles.heroOperators} src="/choque-hero-operators.png" alt="Três operadores da CHOQUE em cenário tático" width={1448} height={1086} sizes="(max-width: 620px) 180vw, (max-width: 900px) 115vw, 72vw" priority />
        <div className={styles.heroShade} aria-hidden="true" />
        <div className={styles.heroCopy}>
          <span className={styles.eyebrow}>DISCIPLINA · HONRA · LEALDADE</span>
          <h1 id="home-title" ref={headingRef} tabIndex={-1}>CHOQUE</h1>
          <p>Uma estrutura forte é construída<br />por pessoas determinadas.</p>
          <div className={styles.actions}>
            <Link className={styles.primary} href="/recrutamento">INICIAR CANDIDATURA <ArrowRight size={17} aria-hidden="true" /></Link>
            <button className={styles.secondary} type="button" onClick={() => navigate("processo")}>CONHECER O PROCESSO</button>
          </div>
          <span className={styles.dataState}><i className={available ? styles.online : styles.degraded} />{available ? "INDICADORES OFICIAIS ATUALIZADOS" : "INDICADORES TEMPORARIAMENTE INDISPONÍVEIS"}</span>
        </div>
        <dl className={styles.stats} aria-label="Indicadores públicos da CHOQUE">
          {statistics.map(({ value, label }) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
        </dl>
      </section>}

      {screen === "sobre" && <section className={`${styles.content} ${styles.about}`} aria-labelledby="about-title">
        <div className={styles.intro}><span className={styles.eyebrow}>01 / SOBRE A CHOQUE</span>
          <h1 id="about-title" ref={headingRef} tabIndex={-1}>Uma estrutura forte.<br /> <em>Uma equipe preparada.</em></h1>
          <p>Disciplina, preparo e responsabilidade sustentam cada operação. Aqui, compromisso é demonstrado em serviço e na conduta com a equipe.</p>
          <button className={styles.textAction} type="button" onClick={() => navigate("processo")}>CONHEÇA O PROCESSO <ArrowRight size={16} /></button>
        </div>
        <div className={styles.values} aria-label="Pilares da CHOQUE">
          <article><span>01 / FUNDAMENTO</span><Target aria-hidden="true" /><h2>Disciplina</h2><p>Procedimento, preparo e constância em cada decisão.</p></article>
          <article><span>02 / CONDUTA</span><Award aria-hidden="true" /><h2>Honra</h2><p>Responsabilidade pelo que fazemos e pelo que registramos.</p></article>
          <article><span>03 / EQUIPE</span><Shield aria-hidden="true" /><h2>Lealdade</h2><p>Confiança construída pela equipe, missão após missão.</p></article>
        </div>
      </section>}

      {screen === "requisitos" && <section className={`${styles.content} ${styles.requirements}`} aria-labelledby="requirements-title">
        <div className={styles.intro}><span className={styles.eyebrow}>02 / ANTES DE COMEÇAR</span>
          <h1 id="requirements-title" ref={headingRef} tabIndex={-1}>Pronto para dar<br /> <em>o primeiro passo?</em></h1>
          <p>Confira o que será solicitado. Os critérios oficiais e a disponibilidade são definidos pela campanha ativa no sistema de recrutamento.</p>
          <Link className={styles.primary} href="/recrutamento">ABRIR CANDIDATURA <ArrowRight size={17} /></Link>
        </div>
        <div className={styles.criteria}><div className={styles.panelHead}><Shield size={21} aria-hidden="true" /><span>DIRETRIZES DE INGRESSO</span><small>CONSULTA / 01</small></div>
          {[["Identificação", "Nick, ID no BGR e ID Discord declarado na mesma ficha."], ["Disponibilidade e conduta", "Compromisso com treinamento, atividade e protocolos."], ["Avaliação individual", "Questões da campanha concluídas antes da revisão final."]].map(([title, copy], index) =>
            <div className={styles.criterion} key={title}><span>0{index + 1}</span><CheckCircle2 size={20} aria-hidden="true" /><div><strong>{title}</strong><p>{copy}</p></div></div>)}
          <p className={styles.panelNote}>A elegibilidade e a decisão final seguem as regras da campanha e a análise humana.</p>
        </div>
      </section>}

      {screen === "processo" && <section className={`${styles.content} ${styles.process}`} aria-labelledby="process-title">
        <div className={styles.intro}><span className={styles.eyebrow}>03 / JORNADA DE RECRUTAMENTO</span>
          <h1 id="process-title" ref={headingRef} tabIndex={-1}>Do primeiro contato<br /> <em>à decisão final.</em></h1>
          <p>Cada fase tem uma ação clara. Você acompanha o andamento pelo protocolo; o Comando realiza a análise humana.</p>
          <Link className={styles.primary} href="/recrutamento">INICIAR CANDIDATURA <ArrowRight size={17} /></Link>
        </div>
        <div className={styles.processMap}><div className={styles.stepList} aria-label="Fases do recrutamento">
          {processSteps.map(([title], index) => <button className={selectedStep === index ? styles.stepActive : ""} type="button" key={title} aria-pressed={selectedStep === index} onClick={() => setSelectedStep(index)}><span>0{index + 1}</span><strong>{title}</strong><ArrowRight size={16} aria-hidden="true" /></button>)}
        </div><div className={styles.stepDetail} aria-live="polite"><span className={styles.stepNumber}>0{selectedStep + 1}</span><span className={styles.eyebrow}>ETAPA SELECIONADA</span><h2>{processSteps[selectedStep][0]}</h2><p>{processSteps[selectedStep][1]}</p><span className={styles.stepFoot}><Shield size={17} aria-hidden="true" /> PROCESSO OFICIAL · CHOQUE BGR</span></div></div>
      </section>}

      {screen === "contato" && <section className={`${styles.content} ${styles.contact}`} aria-labelledby="contact-title">
        <div className={styles.intro}><span className={styles.eyebrow}>04 / CANAIS OFICIAIS</span>
          <h1 id="contact-title" ref={headingRef} tabIndex={-1}>Fale com a CHOQUE<br /> <em>pelo canal certo.</em></h1>
          <p>Para ingressar, acompanhar sua candidatura ou acessar a central, use os canais institucionais abaixo.</p>
          <button className={styles.textAction} type="button" onClick={() => navigate("inicio")}><ArrowLeft size={16} /> VOLTAR AO INÍCIO</button>
        </div>
        <div className={styles.contactLinks}>
          <a href="https://choquebgr.online/discord" rel="noreferrer"><Users size={25} aria-hidden="true" /><span><strong>Discord oficial</strong><small>Comunidade e orientações de ingresso</small></span><ExternalLink size={17} aria-hidden="true" /></a>
          <Link href="/status"><Clock3 size={25} aria-hidden="true" /><span><strong>Status do sistema</strong><small>Disponibilidade dos serviços</small></span><ArrowRight size={17} aria-hidden="true" /></Link>
          <Link href="/login"><Shield size={25} aria-hidden="true" /><span><strong>Central de Comando</strong><small>Acesso autorizado à área interna</small></span><ArrowRight size={17} aria-hidden="true" /></Link>
        </div>
      </section>}
    </div>
    <footer className={styles.footer}><span>CHOQUE · BGR</span><small>DISCIPLINA · HONRA · LEALDADE</small><span aria-live="polite">0{screens.findIndex(({ id }) => id === screen) + 1} / 05</span></footer>
  </main>;
}
