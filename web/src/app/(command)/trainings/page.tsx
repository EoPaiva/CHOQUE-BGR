import { DataTable, DomainCard, EmptyState, PageHeader, SectionHeader, Status, Timeline } from "@/components/ui";
import { can } from "@/lib/access";
import { commandCenterFetch, getAccessContext } from "@/lib/api";
import { dateTime, duration, isoDateTime } from "@/lib/format";

import { CourseDecisionForm } from "./course-decision-form";

type Row = Record<string, unknown>;
type CourseApplication = {
  id: number;
  discord_id: string;
  mta_nick: string;
  course_id: number;
  course_name: string;
  status: string;
  submitted_at: number;
  version: number;
};
type TrainingsData = {
  catalog: Row[];
  active: Row[];
  history: Row[];
  applications?: CourseApplication[];
  limits?: { active: number; history: number; applications?: number };
};

function count(row: Row, key: string): number | null {
  const value = row[key];
  return typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? value : null;
}

function configuredRule(value: unknown, requirement: string) {
  if (value === 1 || value === true) return requirement;
  if (value === 0 || value === false) return "Não exigido";
  return "Não informado";
}

function Occupancy({ row }: { row: Row }) {
  const capacity = count(row, "capacity");
  const enrolled = count(row, "enrolled_count");
  if (capacity == null || capacity <= 0 || enrolled == null) return <>Ocupação não informada</>;
  return <span className="training-occupancy">
    <span>{enrolled} inscritos / {capacity} de capacidade</span>
    <progress aria-label={`Ocupação de ${String(row.name)}`} max={capacity} value={Math.min(enrolled, capacity)} />
    {enrolled > capacity && <small>Ocupação acima da capacidade registrada</small>}
  </span>;
}

export default async function TrainingsPage() {
  const [data, context] = await Promise.all([
    commandCenterFetch<TrainingsData>("/v1/trainings"),
    getAccessContext(),
  ]);
  const canManage = can(context, "training.manage");
  const applications = data.applications ?? [];
  return <>
    <PageHeader code="EF / 05" title="Cursos e treinamentos" description="Catálogo institucional, requisitos, ocupação e resultados registrados das turmas." />
    <div className="training-scope">
      <p>Até {data.limits?.active ?? 25} turmas abertas/fechadas e {data.limits?.history ?? 25} encerradas por consulta. O recorte não representa totais globais.</p>
      {canManage && <p>Inscrições pendentes: até {data.limits?.applications ?? 25} por consulta.</p>}
      <p>Requisitos não comprovam elegibilidade individual. Inscrições e decisões permanecem nos fluxos autorizados do Discord.</p>
    </div>
    <section className="command-section training-catalog"><SectionHeader index="01" title="Catálogo" meta={`${data.catalog.length} cursos ativos`} />
      {data.catalog.length ? <div className="course-register">{data.catalog.map((course) => <DomainCard code={String(course.internal_code)} key={String(course.id)} status={<Status value={course.enrollment_status} />} title={String(course.name)}>
        <p className="training-description">{String(course.description || "Descrição não informada.")}</p>
        <dl>
          <div><dt>Nível mínimo de patente</dt><dd>{course.minimum_rank_level === null ? "Sem mínimo configurado" : String(course.minimum_rank_level ?? "Não informado")}</dd></div>
          <div><dt>Horas válidas mínimas</dt><dd>{count(course, "minimum_valid_hours_ms") == null ? "Não informado" : duration(Number(course.minimum_valid_hours_ms))}</dd></div>
          <div><dt>Tempo de casa</dt><dd>{count(course, "minimum_tenure_days") == null ? "Não informado" : `${String(course.minimum_tenure_days)} dias`}</dd></div>
          <div><dt>Curso pré-requisito</dt><dd>{course.prerequisite_course_name === null ? "Nenhum configurado" : String(course.prerequisite_course_name ?? "Não informado")}</dd></div>
          <div><dt>Regra de suspensão</dt><dd>{configuredRule(course.require_no_active_suspension, "Sem suspensão ativa")}</dd></div>
          <div><dt>Regra de advertência</dt><dd>{configuredRule(course.require_no_active_adv, "Sem ADV ativa")}</dd></div>
          <div><dt>Nota mínima</dt><dd>{count(course, "passing_score") == null ? "Não informado" : `${String(course.passing_score)} / 100`}</dd></div>
          <div><dt>Intervalo após recusa</dt><dd>{count(course, "cooldown_days") == null ? "Não informado" : `${String(course.cooldown_days)} dias`}</dd></div>
        </dl>
        {Array.isArray(course.required_roles) ? course.required_roles.length ? <><p className="training-note">Cargos exigidos</p><ul className="training-required-roles" aria-label={`Cargos exigidos para ${String(course.name)}`}>{course.required_roles.map((role, index) => <li key={index}>{String(role)}</li>)}</ul></> : <p className="training-note">Nenhum cargo adicional configurado.</p> : <p className="training-note">Requisitos de cargo indisponíveis.</p>}
      </DomainCard>)}</div> : <EmptyState title="Nenhum curso ativo" detail="O catálogo não retornou cursos ativos nesta consulta." />}
    </section>
    <section className="command-section"><SectionHeader index="02" title="Turmas abertas e fechadas" meta={`${data.active.length} registros`} />
      <DataTable caption="Próximos treinamentos" emptyTitle="Nenhuma turma neste recorte" emptyDetail="Não há turma aberta ou fechada retornada nesta consulta." rows={data.active} columns={[
        { key: "name", label: "TREINAMENTO", render: (row) => <span className="training-title"><strong>{String(row.name)}</strong><span>{String(row.description ?? "Descrição não informada")}</span></span> },
        { key: "scheduled_at", label: "DATA PROGRAMADA", render: (row) => isoDateTime(row.scheduled_at) ? <time dateTime={isoDateTime(row.scheduled_at)}>{dateTime(Number(row.scheduled_at))}</time> : "Não informada" },
        { key: "status", label: "INSCRIÇÕES", render: (row) => <Status value={row.status === "OPEN" ? "Abertas" : row.status === "CLOSED" ? "Fechadas" : row.status} tone={row.status === "OPEN" ? "success" : "neutral"} /> },
        { key: "capacity", label: "OCUPAÇÃO", render: (row) => <Occupancy row={row} /> },
      ]} />
    </section>
    {canManage && <section className="command-section training-applications"><SectionHeader index="03" title="Inscrições pendentes" meta={`${applications.length} registros · mais antigas primeiro`} />
      {applications.length ? <ul className="training-application-list" aria-label="Inscrições pendentes em cursos">{applications.map((application) => <li key={application.id}>
        <div className="training-application-summary"><code>INS-{String(application.id).padStart(4, "0")}</code><strong>{application.course_name}</strong><span>{application.mta_nick} · Discord {application.discord_id}</span><time dateTime={isoDateTime(application.submitted_at) ?? undefined}>{isoDateTime(application.submitted_at) ? dateTime(application.submitted_at) : "Data não informada"}</time></div>
        <CourseDecisionForm applicationId={application.id} version={application.version ?? 1} />
      </li>)}</ul> : <EmptyState title="Nenhuma inscrição pendente" detail="Não há inscrição de curso aguardando decisão neste recorte." />}
    </section>}
    <section className="command-section training-history"><SectionHeader index={canManage ? "04" : "03"} title="Histórico de turmas" meta={`${data.history.length} registros · mais recentes primeiro`} />
      <p className="training-note">Resultados agregados da turma; não representam o progresso individual de um militar.</p>
      {data.history.length ? <Timeline label="Histórico de turmas" emptyText="Nenhuma turma encerrada neste recorte" items={data.history.map((row) => {
        const closedAt = row.status === "COMPLETED" ? row.completed_at : row.cancelled_at;
        const status = row.status === "COMPLETED" ? "Concluída" : row.status === "CANCELLED" ? "Cancelada" : String(row.status);
        const results = ["participants", "approved", "failed"].every((key) => count(row, key) != null);
        return {
          key: String(row.id), marker: "TRN", title: String(row.name), dateTime: isoDateTime(closedAt),
          time: isoDateTime(closedAt) ? dateTime(Number(closedAt)) : "Data de encerramento não informada",
          details: <><span>{status}{row.course_name ? ` · ${String(row.course_name)}` : ""}</span>{row.description && <p>{String(row.description)}</p>}<p>{results ? `${String(row.participants)} participantes · ${String(row.approved)} aprovados · ${String(row.failed)} reprovados` : "Resultados agregados não informados"}</p></>,
        };
      })} /> : <EmptyState title="Nenhuma turma encerrada neste recorte" detail="Nenhuma turma concluída ou cancelada foi retornada nesta consulta." />}
    </section>
  </>;
}
