import { Clock3, Network, ShieldCheck, UserRound } from "lucide-react";

import { DataTable, MetricStrip, PageHeader, SectionHeader, Status, Timeline } from "@/components/ui";
import { commandCenterFetch, getAccessContext } from "@/lib/api";
import { dateTime, duration, isoDateTime, label } from "@/lib/format";

type Row = Record<string, unknown>;
type SelfDossier = {
  dossier: {
    member: Row;
    valid_hours_ms: number;
    patrol_statistics: Row;
    personnel_actions: Row[];
    punishments: Row[];
    qualifications: Row[];
    flags: Row[];
  };
  eligibility: {
    checks: Record<string, boolean>;
    rank_days: number;
  };
  identity: Row;
};

export default async function ProfilePage() {
  const context = await getAccessContext();
  const { member, access } = context;
  const data = await commandCenterFetch<SelfDossier>(`/v1/members/${member.discord_id}`);
  const patrols = Number(data.dossier.patrol_statistics.total ?? 0);
  const discipline = [...data.dossier.punishments, ...data.dossier.flags];

  return <>
    <PageHeader
      code="ID / ME"
      title="Minha identidade funcional"
      description="Projeção oficial dos seus cargos Discord, patente e nível de acesso no sistema CHOQUE - BGR."
    />
    <MetricStrip items={[
      { label: "HORAS VÁLIDAS", value: duration(data.dossier.valid_hours_ms) },
      { label: "PATRULHAS", value: Number.isFinite(patrols) ? String(patrols) : "0" },
      { label: "TEMPO NA PATENTE", value: `${data.eligibility.rank_days} dias` },
      { label: "SITUAÇÃO", value: <Status value={data.dossier.member.status ?? member.status} /> },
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
    </div>
    <div className="profile-record-grid">
      <section className="command-section profile-career-history">
        <SectionHeader index="04" title="Histórico funcional" meta={`${data.dossier.personnel_actions.length} registro(s)`} />
        <Timeline
          emptyText="Nenhuma movimentação funcional registrada."
          items={data.dossier.personnel_actions.map((action, index) => ({
            dateTime: isoDateTime(action.created_at),
            details: action.reason ? <p>{String(action.reason)}</p> : undefined,
            key: String(action.id ?? `action-${index}`),
            marker: <Clock3 size={14} />,
            time: dateTime(Number(action.created_at)),
            title: label(action.action_type),
          }))}
          label="Histórico funcional do militar"
        />
      </section>
      <section className="command-section">
        <SectionHeader index="05" title="Qualificações" meta={`${data.dossier.qualifications.length} registro(s)`} />
        <DataTable
          caption="Qualificações do militar"
          columns={[
            { key: "course_name", label: "CURSO", render: (row) => <strong>{String(row.course_name ?? "—")}</strong> },
            { key: "result", label: "RESULTADO", render: (row) => <Status value={row.result} /> },
            { key: "recorded_at", label: "REGISTRO", render: (row) => row.recorded_at ? <time dateTime={isoDateTime(row.recorded_at)}>{dateTime(Number(row.recorded_at))}</time> : "—" },
          ]}
          rows={data.dossier.qualifications}
        />
      </section>
      <section className="command-section profile-discipline-history">
        <SectionHeader index="06" title="Disciplina" meta={`${discipline.length} registro(s)`} />
        <DataTable
          caption="Disciplina do militar"
          columns={[
            { key: "id", label: "REGISTRO", render: (row) => <code>#{String(row.id ?? "—")}</code> },
            { key: "punishment_type", label: "TIPO", render: (row) => label(row.punishment_type ?? row.flag_type) },
            { key: "status", label: "STATUS", render: (row) => <Status value={row.status} /> },
            { key: "reason", label: "MOTIVO", render: (row) => String(row.reason ?? "Sem observação") },
          ]}
          rows={discipline}
        />
      </section>
    </div>
  </>;
}
