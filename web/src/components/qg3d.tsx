"use client";

import { useState } from "react";
import { DataTable, SectionHeader } from "@/components/ui";
import styles from "./qg3d.module.css";

type Station = { id: string; label: string; subtitle: string; x: number; y: number; z: number; tone: "green" | "amber" | "blue" };
const stations: Station[] = [
  { id: "command", label: "COMANDO", subtitle: "visão geral", x: 50, y: 42, z: 0, tone: "green" },
  { id: "operations", label: "OPERAÇÕES", subtitle: "patrulhas", x: 22, y: 28, z: -30, tone: "green" },
  { id: "personnel", label: "EFETIVO", subtitle: "identidade", x: 78, y: 28, z: -30, tone: "blue" },
  { id: "recruitment", label: "RECRUTAMENTO", subtitle: "fila", x: 22, y: 70, z: -30, tone: "amber" },
  { id: "reports", label: "RELATÓRIOS", subtitle: "métricas", x: 78, y: 70, z: -30, tone: "green" },
];

export function Qg3d() {
  const [selectedId, setSelectedId] = useState("command");
  const [motion, setMotion] = useState(true);
  const selected = stations.find((station) => station.id === selectedId) ?? stations[0];
  return <section className={`command-section ${styles.scene}`} aria-label="QG 3D demonstrativo">
    <SectionHeader index="INT / QG 3D" title="QG 3D" meta="Ambiente operacional · demonstração" />
    <div className={styles.notice} role="note"><strong>Visualização demonstrativa.</strong><span>Esta sala é uma composição visual baseada nos módulos documentados. Não representa geolocalização, posição de pessoas ou um mapa real.</span></div>
    <div className={styles.toolbar}><span className="data-provenance">Modelo: estações funcionais · origem: documentação do sistema</span><button type="button" className="button button-secondary" onClick={() => setMotion((value) => !value)} aria-pressed={motion}>{motion ? "Reduzir movimento" : "Ativar movimento"}</button></div>
    <div className={`${styles.viewport} ${motion ? styles.animated : ""}`}>
      <div className={styles.room} aria-hidden="true"><div className={styles.backWall} /><div className={styles.floor} /><div className={styles.beam} /></div>
      <div className={styles.stations} role="list" aria-label="Estações do QG demonstrativo">{stations.map((station) => <button key={station.id} type="button" className={`${styles.station} ${styles[station.tone]} ${selectedId === station.id ? styles.selected : ""}`} style={{ left: `${station.x}%`, top: `${station.y}%`, zIndex: Math.round(100 + station.z) }} onClick={() => setSelectedId(station.id)} aria-pressed={selectedId === station.id}><span>{station.label}</span><small>{station.subtitle}</small><i /></button>)}</div>
    </div>
    <div className={styles.detail} role="status" aria-live="polite"><strong>{selected.label}</strong><span>{selected.subtitle} · estação abstrata sem coordenada real · modo {motion ? "animado" : "reduzido"}</span></div>
    <details className={styles.table}><summary>Consultar estações em modo 2D</summary><DataTable caption="Estações do QG 3D demonstrativo" rows={stations.map((station) => ({ ...station, mode: "demonstrativo" }))} rowKey="id" columns={[{ key: "label", label: "ESTAÇÃO" }, { key: "subtitle", label: "FUNÇÃO" }, { key: "mode", label: "MODO" }]} /></details>
  </section>;
}
