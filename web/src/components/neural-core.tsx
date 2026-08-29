"use client";

import { useMemo, useState } from "react";
import { DataTable, SectionHeader } from "@/components/ui";
import styles from "./neural-core.module.css";

type NodeType = "core" | "module" | "workflow";
type CoreNode = { id: string; label: string; type: NodeType; description: string; x: number; y: number };
type CoreEdge = { source: string; target: string; relation: string };

const nodes: CoreNode[] = [
  { id: "command", label: "Centro de Comando", type: "core", description: "Ponto de entrada operacional", x: 50, y: 50 },
  { id: "personnel", label: "Efetivo", type: "module", description: "Cadastro e identidade", x: 20, y: 22 },
  { id: "recruitment", label: "Recrutamento", type: "module", description: "Fila e dossiês", x: 80, y: 22 },
  { id: "operations", label: "Patrulhas", type: "module", description: "Ponto e atividade", x: 20, y: 78 },
  { id: "reports", label: "Relatórios", type: "module", description: "Séries canônicas", x: 80, y: 78 },
  { id: "audit", label: "Auditoria", type: "workflow", description: "Eventos e decisões", x: 50, y: 88 },
];
const edges: CoreEdge[] = [
  { source: "command", target: "personnel", relation: "consulta" },
  { source: "command", target: "operations", relation: "acompanha" },
  { source: "command", target: "reports", relation: "resume" },
  { source: "personnel", target: "recruitment", relation: "identifica" },
  { source: "recruitment", target: "audit", relation: "registra" },
  { source: "operations", target: "reports", relation: "agrega" },
  { source: "reports", target: "audit", relation: "rastreia" },
];
const labels: Record<NodeType, string> = { core: "Núcleo", module: "Módulo", workflow: "Fluxo" };

export function NeuralCore() {
  const [type, setType] = useState<NodeType | "all">("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const visible = useMemo(() => nodes.filter((node) => type === "all" || node.type === type), [type]);
  const visibleIds = new Set(visible.map((node) => node.id));
  const visibleEdges = edges.filter((edge) => visibleIds.has(edge.source) && visibleIds.has(edge.target));
  const selected = nodes.find((node) => node.id === selectedId);
  return <section className={`command-section ${styles.core}`} aria-label="Neural Core demonstrativo">
    <SectionHeader index="INT / NÚCLEO" title="Neural Core" meta="Estrutura documentada · demonstração" />
    <div className={styles.notice} role="note"><strong>Modo demonstrativo.</strong><span>As conexões exibidas representam fluxos definidos na documentação do sistema. Não são inferências sobre pessoas nem decisões automáticas.</span></div>
    <div className={styles.toolbar}><label>Filtrar entidades<select aria-label="Filtrar entidades do Neural Core" value={type} onChange={(event) => { setType(event.target.value as NodeType | "all"); setSelectedId(null); }}><option value="all">Todas</option>{Object.entries(labels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label><span className="data-provenance">{visible.length} entidades · {visibleEdges.length} relações documentadas</span></div>
    <div className={styles.canvas} role="img" aria-label="Grafo 2D demonstrativo dos módulos documentados">
      <svg viewBox="0 0 100 100" aria-hidden="true">{visibleEdges.map((edge) => { const source = nodes.find((node) => node.id === edge.source)!; const target = nodes.find((node) => node.id === edge.target)!; return <line key={`${edge.source}-${edge.target}`} x1={source.x} y1={source.y} x2={target.x} y2={target.y} className={styles.edge} />; })}</svg>
      {visible.map((node) => <button key={node.id} type="button" className={`${styles.node} ${styles[node.type]} ${selectedId === node.id ? styles.selected : ""}`} style={{ left: `${node.x}%`, top: `${node.y}%` }} onClick={() => setSelectedId((current) => current === node.id ? null : node.id)} aria-pressed={selectedId === node.id}><span>{node.label}</span><small>{node.type.toUpperCase()}</small></button>)}
    </div>
    <div className={styles.detail} role="status" aria-live="polite">{selected ? <><strong>{selected.label}</strong><span>{selected.description} · relações: {edges.filter((edge) => edge.source === selected.id || edge.target === selected.id).map((edge) => edge.relation).join(", ") || "nenhuma"}</span></> : <><strong>Selecione uma entidade</strong><span>O grafo é navegável por teclado e limitado às relações do modelo documentado.</span></>}</div>
    <details className={styles.table}><summary>Consultar relações documentadas</summary><DataTable caption="Relações do Neural Core" rows={visibleEdges.map((edge) => ({ ...edge, id: `${edge.source}-${edge.target}` }))} rowKey="id" columns={[{ key: "source", label: "ORIGEM", render: (row) => nodes.find((node) => node.id === row.source)?.label ?? String(row.source) }, { key: "relation", label: "RELAÇÃO" }, { key: "target", label: "DESTINO", render: (row) => nodes.find((node) => node.id === row.target)?.label ?? String(row.target) }]} /></details>
  </section>;
}
