"use client";

import { useMemo, useState } from "react";
import { DataTable, SectionHeader } from "@/components/ui";
import styles from "./neural-core.module.css";

type NodeType = "core" | "module" | "workflow";
type CoreNode = { id: string; label: string; type: NodeType; description: string; x: number; y: number };
type CoreEdge = { source: string; target: string; relation: string };

const nodes: CoreNode[] = [
  { id: "domain", label: "Domínio", type: "core", description: "Entrada pública choquebgr.online", x: 50, y: 12 },
  { id: "site", label: "Site", type: "module", description: "Interface do Centro de Comando", x: 18, y: 34 },
  { id: "api", label: "API", type: "module", description: "BFF autenticado e regras server-side", x: 82, y: 34 },
  { id: "database", label: "Banco", type: "module", description: "Persistência transacional e auditoria", x: 18, y: 72 },
  { id: "outbox", label: "Outbox", type: "workflow", description: "Entrega durável e reprocessável", x: 82, y: 72 },
  { id: "bot", label: "Bot Discord", type: "workflow", description: "Efeito autorizado no Discord", x: 50, y: 90 },
];
const edges: CoreEdge[] = [
  { source: "domain", target: "site", relation: "entrega" },
  { source: "site", target: "api", relation: "consulta" },
  { source: "api", target: "database", relation: "persiste" },
  { source: "database", target: "outbox", relation: "enfileira" },
  { source: "outbox", target: "bot", relation: "entrega" },
];
const labels: Record<NodeType, string> = { core: "Núcleo", module: "Módulo", workflow: "Fluxo" };
const demoEvents = [
  ["01", "Site solicita leitura", "Domínio → Site → API"],
  ["02", "API valida e persiste", "API → Banco"],
  ["03", "Efeito externo enfileirado", "Banco → Outbox"],
  ["04", "Bot entrega no Discord", "Outbox → Bot Discord"],
] as const;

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
    <div className={styles.events} aria-label="Sequência de eventos demonstrativa"><div className={styles.eventsHeader}><span>FLUXO SIMULADO</span><small>sequência ilustrativa · sem dados reais</small></div>{demoEvents.map(([index, title, path]) => <div className={styles.event} key={index}><b>{index}</b><span><strong>{title}</strong><small>{path}</small></span></div>)}</div>
    <details className={styles.table}><summary>Consultar relações documentadas</summary><DataTable caption="Relações do Neural Core" rows={visibleEdges.map((edge) => ({ ...edge, id: `${edge.source}-${edge.target}` }))} rowKey="id" columns={[{ key: "source", label: "ORIGEM", render: (row) => nodes.find((node) => node.id === row.source)?.label ?? String(row.source) }, { key: "relation", label: "RELAÇÃO" }, { key: "target", label: "DESTINO", render: (row) => nodes.find((node) => node.id === row.target)?.label ?? String(row.target) }]} /></details>
  </section>;
}
