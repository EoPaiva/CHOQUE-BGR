import { EmptyState, PageHeader, SectionHeader, StatusLabel, Timeline } from "@/components/ui";
import { can } from "@/lib/access";
import { commandCenterFetch, getAccessContext } from "@/lib/api";
import { dateTime, duration, isoDateTime, label } from "@/lib/format";

import { MeasureActionForm } from "./measure-action-form";

type Occurrence = {
  id: number; discord_id: string; mta_nick: string; description: string;
  status: string; created_at: number;
};
type Measure = {
  id: number; discord_id: string; mta_nick: string; rank_name: string | null;
  punishment_type: string; severity: string | null; reason: string; status: string;
  starts_at: number; ends_at: number | null; created_at: number;
  fulfilled_at: number | null; fulfilled_reason: string | null;
  revoked_at: number | null; revoke_reason: string | null;
  version: number;
};
type DisciplineData = {
  generated_at?: number; limits?: { occurrences: number; measures: number };
  occurrences: Occurrence[]; measures: Measure[];
};

const severities = [
  { code: "LEVE", name: "Leve", tone: "neutral" },
  { code: "MODERADA", name: "Moderada", tone: "warning" },
  { code: "GRAVE", name: "Grave", tone: "danger" },
  { code: "GRAVISSIMA", name: "Gravíssima", tone: "danger" },
] as const;
const statuses: Record<string, string> = {
  ACTIVE: "Ativa", SCHEDULED: "Agendada", FULFILLED: "Cumprida",
  REVOKED: "Revogada", EXPIRED: "Expirada", OPEN: "Aberta",
};
const measureTypes: Record<string, string> = {
  WARNING: "Advertência", SUSPENSION: "Suspensão", DISMISSAL: "Desligamento",
};

function RecordedTime({ value }: { value: number | null | undefined }) {
  const iso = isoDateTime(value);
  return iso ? <time dateTime={iso}>{dateTime(value)}</time> : <>Não informado</>;
}

function expirationText(measure: Measure, observedAt: number | undefined) {
  if (measure.ends_at == null) return "Sem prazo definido";
  if (!["ACTIVE", "SCHEDULED"].includes(measure.status)) return "Prazo registrado";
  if (observedAt == null || !isoDateTime(observedAt) || !isoDateTime(measure.ends_at)) return "Contagem indisponível sem snapshot datado";
  const remaining = measure.ends_at - observedAt;
  if (remaining <= 0) return "Prazo atingido; aguardando atualização do status";
  return remaining < 60_000 ? "Menos de 1 min restante no snapshot" : `${duration(remaining)} restantes no snapshot`;
}

function measureHistory(measure: Measure) {
  // A scheduled start or future deadline is not an event that has happened.
  return [
    { key: "created", at: measure.created_at, title: "Registro da medida", reason: null },
    { key: "fulfilled", at: measure.fulfilled_at, title: "Cumprimento registrado", reason: measure.fulfilled_reason },
    { key: "revoked", at: measure.revoked_at, title: "Revogação registrada", reason: measure.revoke_reason },
  ].filter((event) => isoDateTime(event.at)).sort((a, b) => Number(a.at) - Number(b.at)).map((event) => ({
    key: event.key, dateTime: isoDateTime(event.at), time: dateTime(event.at),
    title: event.title, details: event.reason, marker: "•",
  }));
}

export default async function DisciplinePage() {
  const [data, context] = await Promise.all([
    commandCenterFetch<DisciplineData>("/v1/discipline"),
    getAccessContext(),
  ]);
  const canManage = can(context, "discipline.manage");
  const activeWarnings = data.measures.filter((row) => row.punishment_type === "WARNING" && row.status === "ACTIVE");
  const unknownSeverity = activeWarnings.filter((row) => !severities.some((severity) => severity.code === row.severity)).length;
  return <>
    <PageHeader code="ADM / 02" title="Disciplina" description="Advertências, ocorrências e medidas funcionais. Consulta restrita; decisões permanecem humanas." />
    <div className="discipline-scope">
      <p>Até {data.limits?.occurrences ?? 25} ocorrências abertas e {data.limits?.measures ?? 100} medidas por consulta. As contagens não representam totais globais.</p>
      <p>Snapshot: <RecordedTime value={data.generated_at} /> · horário de São Paulo. Decisões disciplinares permanecem nos fluxos autorizados do Discord.</p>
    </div>
    <section className="command-section">
      <SectionHeader index="01" title="ADVs ativas neste recorte" />
      <ul className="discipline-severities" aria-label="ADVs ativas por gravidade neste recorte">
        {severities.map((severity) => <li key={severity.code}>
          <StatusLabel label={severity.name} tone={severity.tone} />
          <strong>{activeWarnings.filter((row) => row.severity === severity.code).length}</strong>
        </li>)}
      </ul>
      {unknownSeverity > 0 && <p className="discipline-note">{unknownSeverity} ADV(s) ativa(s) sem gravidade informada neste recorte.</p>}
    </section>
    <section className="command-section">
      <SectionHeader index="02" title="Medidas registradas" meta={`${data.measures.length} registros · mais recentes primeiro`} />
      {data.measures.length ? <ul className="discipline-measures" aria-label="Medidas disciplinares neste recorte">
        {data.measures.map((measure, index) => {
          const reference = `${measure.punishment_type === "WARNING" ? "ADV" : "MED"}-${String(measure.id).padStart(4, "0")}`;
          const severity = severities.find((item) => item.code === measure.severity);
          return <li key={measure.id}>
            <details className="discipline-detail" aria-label={`Detalhes de ${reference}`} open={index === 0}>
              <summary>
                <span className="discipline-identity"><code>{reference}</code><span role="heading" aria-level={3}>{measure.mta_nick}</span><small>{measure.rank_name ?? "Patente não informada"}</small></span>
                <span className="discipline-classification"><strong>{measureTypes[measure.punishment_type] ?? label(measure.punishment_type)}</strong>{measure.punishment_type === "WARNING" && <StatusLabel label={severity?.name ?? "Gravidade não informada"} tone={severity?.tone ?? "neutral"} />}</span>
                <StatusLabel label={statuses[measure.status] ?? label(measure.status)} tone={measure.status === "ACTIVE" ? "danger" : measure.status === "SCHEDULED" ? "warning" : "neutral"} />
                <span className="discipline-toggle">Detalhes <span aria-hidden="true">⌄</span></span>
              </summary>
              <div className="discipline-detail-body">
                <dl className="discipline-facts">
                  <div><dt>Motivo registrado</dt><dd>{measure.reason}</dd></div>
                  <div><dt>Início previsto/registrado</dt><dd><RecordedTime value={measure.starts_at} /></dd></div>
                  <div><dt>Prazo</dt><dd>{measure.ends_at != null && <RecordedTime value={measure.ends_at} />}<span>{expirationText(measure, data.generated_at)}</span></dd></div>
                </dl>
                <Timeline label={`Histórico de ${reference}`} emptyText="Sem eventos datados disponíveis." items={measureHistory(measure)} />
                {measure.status === "EXPIRED" && <p className="discipline-note">Expiração confirmada pelo status do backend; horário de processamento não informado.</p>}
                {canManage && measure.status === "ACTIVE" && measure.punishment_type === "WARNING" && <MeasureActionForm punishmentId={measure.id} version={measure.version ?? 1} decision="fulfill" />}
                {canManage && ["ACTIVE", "SCHEDULED"].includes(measure.status) && <MeasureActionForm punishmentId={measure.id} version={measure.version ?? 1} decision="revoke" />}
              </div>
            </details>
          </li>;
        })}
      </ul> : <EmptyState title="Nenhuma medida neste recorte" detail="Nenhuma medida disciplinar foi retornada nesta consulta." />}
    </section>
    <section className="command-section discipline-occurrences">
      <SectionHeader index="03" title="Ocorrências abertas" meta={`${data.occurrences.length} registros · mais antigas primeiro`} />
      <p className="discipline-note">Relatos pendentes de apuração não constituem punição.</p>
      {data.occurrences.length ? <Timeline label="Ocorrências abertas neste recorte" emptyText="Nenhuma ocorrência aberta neste recorte" items={data.occurrences.map((row) => ({
        key: String(row.id), marker: "OCR", dateTime: isoDateTime(row.created_at), time: dateTime(row.created_at),
        title: <>{`OCR-${String(row.id).padStart(4, "0")}`} · {row.mta_nick}</>, details: row.description,
      }))} /> : <EmptyState title="Nenhuma ocorrência aberta neste recorte" detail="Nenhum relato aberto foi retornado nesta consulta." />}
    </section>
  </>;
}
