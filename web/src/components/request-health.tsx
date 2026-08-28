import { SectionHeader, Status } from "@/components/ui";
import { dateTime, isoDateTime } from "@/lib/format";

export type HealthComponent = {
  key: string; label: string; state: string; observed_at: number | null; source: string; detail: string;
};

export function RequestHealth({ components }: { components: HealthComponent[] }) {
  const evidence = [...components, {
    key: "WEB", label: "Web", state: "OPERACIONAL", observed_at: null,
    source: "Renderização do servidor Web",
    detail: "Esta página foi renderizada; não verifica todos os fluxos nem o OAuth. Instante Web não medido separadamente.",
  }];
  return <section className="command-section request-health" aria-label="Saúde Bot, banco, API e Web">
    <SectionHeader index="SIS" title="Saúde nesta leitura" meta="Evidências parciais" />
    <ul className="request-health-list">{evidence.map((item) => <li key={item.key}>
      <header><strong>{item.label}</strong><Status value={item.state === "UNKNOWN" ? "NÃO CONFIRMADO" : item.state} tone={item.state === "UNKNOWN" ? "neutral" : undefined} /></header>
      <p>{item.detail}</p><small>{item.source}</small>
      {item.observed_at ? <time dateTime={isoDateTime(item.observed_at)}>{dateTime(item.observed_at)}</time> : <small>Sem instante confirmado</small>}
    </li>)}</ul>
  </section>;
}
