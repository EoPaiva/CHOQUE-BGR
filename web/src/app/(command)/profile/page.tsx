import { Clock3, Network, ShieldCheck, UserRound } from "lucide-react";

import { DataTable, EmptyState, MetricStrip, PageHeader, SectionHeader, Status } from "@/components/ui";
import { commandCenterFetch, getAccessContext } from "@/lib/api";
import { dateTime, duration, isoDateTime, label } from "@/lib/format";

type Row = Record<string, unknown>;

export default async function ProfilePage() {
  const context = await getAccessContext();
  const { member, access } = context;
  const dossierResponse = await commandCenterFetch<{ dossier: { valid_hours_ms: number; patrol_statistics: Row; qualifications: Row[]; punishments: Row[]; flags: Row[]; personnel_actions: Row[] } }>(`/v1/members/${String(member.discord_id)}`);
  const dossier = dossierResponse.dossier;

  return <>
    <PageHeader
      code="ID / ME"
      title="Minha identidade funcional"
      description="Projeção oficial dos seus cargos Discord, patente e nível de acesso no sistema CHOQUE - BGR."
    />
    <MetricStrip items={[
      { label: "PATENTE", value: member.rank?.name ?? member.rank_name ?? "Sem patente" },
      { label: "CARGO PRINCIPAL", value: member.primary_position?.name ?? "Sem função principal" },
      { label: "PERFIL DE ACESSO", value: access.profile_name },
      { label: "ESTADO DISCORD", value: <Status value={member.identity_sync_status} /> },
    ]} />
    <div className="identity-profile-grid">
      <section className="command-section">
        <SectionHeader index="01" title="Identidade militar" meta={`Autorização v${access.authorization_version}`} />
        <dl className="identity-document">
          <div><dt><UserRound size={15} aria-hidden="true" /> Militar</dt><dd>{member.mta_nick}</dd></div>
          <div><dt><ShieldCheck size={15} aria-hidden="true" /> Patente</dt><dd>{member.rank?.name ?? member.rank_name ?? "Não definida"}</dd></div>
          <div><dt><Network size={15} aria-hidden="true" /> Cargo funcional</dt><dd>{member.primary_position?.name ?? "Não definido"}</dd></div>
          <div><dt><Clock3 size={15} aria-hidden="true" /> Último sync</dt><dd>{member.discord_synced_at ? <time dateTime={isoDateTime(member.discord_synced_at)}>{dateTime(member.discord_synced_at)}</time> : "Aguardando primeira sincronização"}</dd></div>
        </dl>
      </section>
      <section className="command-section">
        <SectionHeader index="02" title="Funções adicionais" meta={`${member.functions.length} vínculo(s) secundário(s)`} />
        {member.functions.length ? (
          <div className="function-badges">
            {member.functions.map((position) => (
              <span key={position.code ?? `${position.id}:${position.name}`}>
                <strong>{position.name}</strong>
                {position.code && <code>{position.code}</code>}
              </span>
            ))}
          </div>
        ) : <p className="identity-empty">Nenhuma função secundária vinculada pelos cargos atuais.</p>}
      </section>
      <section className="command-section identity-access-card">
        <SectionHeader index="03" title="Estado de acesso" />
        <div className="identity-access-body">
          <Status value={member.discord_present ? member.identity_sync_status : "DISCORD_ABSENT"} />
          <h2>{access.profile_name}</h2>
          <p>O nível é recalculado no servidor a partir dos cargos funcionais mapeados por ID. Mudanças no Discord aparecem aqui automaticamente.</p>
          <div><span>Discord ID</span><code>{member.discord_id}</code></div>
          <div><span>Versão de autorização</span><code>v{access.authorization_version}</code></div>
        </div>
      </section>
      <section className="command-section">
        <SectionHeader index="04" title="Atividade e histórico" meta="Dados do domínio canônico" />
        <MetricStrip items={[
          { label: "HORAS VÁLIDAS", value: duration(Number(dossier.valid_hours_ms)) },
          { label: "PATRULHAS", value: String(dossier.patrol_statistics.total ?? 0) },
          { label: "ADVS / MEDIDAS", value: String(dossier.punishments.length), tone: dossier.punishments.length ? "warning" : undefined },
          { label: "ALERTAS OPERACIONAIS", value: String(dossier.flags.length), tone: dossier.flags.length ? "warning" : undefined },
        ]} />
      </section>
      <section className="command-section">
        <SectionHeader index="05" title="Cursos e qualificações" meta={`${dossier.qualifications.length} registro(s)`} />
        {dossier.qualifications.length ? <DataTable caption="Meus cursos e qualificações" rows={dossier.qualifications} columns={[
          { key: "course_name", label: "CURSO", render: (row) => <strong>{String(row.course_name ?? "—")}</strong> },
          { key: "result", label: "RESULTADO", render: (row) => <Status value={row.result} /> },
          { key: "recorded_at", label: "REGISTRO", render: (row) => row.recorded_at ? dateTime(Number(row.recorded_at)) : "—" },
        ]} /> : <EmptyState title="Nenhuma qualificação registrada" detail="Cursos concluídos aparecerão aqui após a decisão do instrutor." />}
      </section>
      <section className="command-section">
        <SectionHeader index="06" title="Linha funcional" meta={`${dossier.personnel_actions.length} movimentação(ões)`} />
        {dossier.personnel_actions.length ? <div className="timeline">{dossier.personnel_actions.slice(0, 8).map((row) => <div key={String(row.id)}><time dateTime={isoDateTime(row.created_at)}>{dateTime(Number(row.created_at))}</time><span /><div><strong>{label(row.action_type)}</strong><p>{String(row.reason ?? "Sem observação")}</p></div></div>)}</div> : <EmptyState title="Nenhuma movimentação recente" detail="Promoções e alterações funcionais confirmadas serão registradas nesta linha." />}
      </section>
    </div>
  </>;
}
