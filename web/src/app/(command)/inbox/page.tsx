import { InboxWorkspace, type InboxItem } from "@/components/inbox-workspace";
import { FilterBar, MetricStrip, PageHeader, SectionHeader } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { label } from "@/lib/format";

const INBOX_TYPES = [
  "ALL", "REGISTRATION_GATE", "REGISTRATION_ACCESS", "MEMBER_APPLICATION", "SERVICE_TICKET",
  "RECRUITMENT_APPLICATION", "ADMIN_REQUEST", "ABSENCE", "COURSE_APPLICATION", "ACTIVITY_SWAP",
  "SHIFT_REVIEW", "INTEGRITY", "OPERATIONAL_FLAG", "PATROL_COMMANDER_FLAG",
] as const;

export default async function InboxPage({ searchParams }: PageProps<"/inbox">) {
  const query = await searchParams;
  const requestedType = typeof query.item_type === "string" ? query.item_type.toUpperCase() : "ALL";
  const itemType = (INBOX_TYPES as readonly string[]).includes(requestedType) ? requestedType : "ALL";
  const requestedLimit = typeof query.limit === "string" ? query.limit : "100";
  const limit = ["25", "50", "100"].includes(requestedLimit) ? requestedLimit : "100";
  const endpoint = `/v1/inbox?limit=${limit}${itemType === "ALL" ? "" : `&item_type=${itemType}`}`;
  const data = await commandCenterFetch<{ items: InboxItem[]; limit: number; has_more: boolean }>(endpoint);
  const items = data.items;
  const counts = Object.entries(Object.groupBy(items, (item) => item.type));
  const scopeLabel = data.has_more ? "Recorte exige refinamento" : "Recorte completo";
  return <>
    <PageHeader code="ADM / 01" title="Caixa de entrada administrativa" description="Processos reunidos por prioridade, origem e tempo de espera." actions={<span className="inbox-live-state"><i /> {scopeLabel}</span>} />
    <section className="inbox-command-deck" aria-label="Resumo operacional da caixa de entrada">
      <div><span className="technical-index">TRIAGEM / ADMINISTRAÇÃO</span><h2>Uma fila, destinos claros.</h2><p>O recorte atual organiza o próximo trabalho. Cada tipo de processo segue para o dossiê especializado, sem decisões duplicadas nesta tela.</p></div>
      <div className="inbox-command-signal"><strong>{items.length}</strong><span>processos neste recorte</span><small>Limite consultado: {data.limit}. {data.has_more ? "Existem itens além desta janela." : "Nenhum item ficou fora desta janela."}</small></div>
    </section>
    <MetricStrip items={[
      { label: "PENDÊNCIAS", value: items.length, tone: items.length ? "warning" : "success" },
      ...counts.slice(0, 5).map(([type, rows]) => ({ label: label(type), value: rows?.length ?? 0 })),
    ]} />
    <section className="command-section inbox-section"><SectionHeader index="01" title="Processos para decisão" meta="Toda decisão gera auditoria" />
      <FilterBar label="Filtros da caixa de entrada"><label>Tipo de processo<select aria-label="Filtrar por tipo" defaultValue={itemType} name="item_type">
        {INBOX_TYPES.map((type) => <option key={type} value={type}>{type === "ALL" ? "Todos os tipos" : label(type)}</option>)}
      </select></label><label>Limite<select aria-label="Selecionar limite" defaultValue={limit} name="limit"><option value="25">25 itens</option><option value="50">50 itens</option><option value="100">100 itens</option></select></label></FilterBar>
      <p className="inbox-scope">Até {data.limit} processos por consulta; {data.has_more ? "há mais pendências, refine o filtro." : "este recorte está completo."}</p>
      <InboxWorkspace hasMore={data.has_more} items={items} />
    </section>
  </>;
}

