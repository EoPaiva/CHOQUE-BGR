import { DataTable, MetricStrip, PageHeader, SectionHeader, Status } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime } from "@/lib/format";

type Row = Record<string, unknown>;

export default async function CourseSystemPage() {
  const data = await commandCenterFetch<{
    categories: Row[];
    courses: Row[];
    instructors: Row[];
    schedule: Row[];
    dashboard: { classes: Row[]; pending_count: number };
    booster: Row | null;
    promotion_rules: Row[];
  }>("/v1/course-system");
  return <>
    <PageHeader code="EF / 06" title="Agenda de cursos" description="Cursos permanentes, turmas recorrentes, instrutores e pendências operacionais." />
    <MetricStrip items={[
      { label: "CURSOS", value: data.courses.length },
      { label: "INSTRUTORES", value: data.instructors.length },
      { label: "REGRAS DE AGENDA", value: data.schedule.length },
      { label: "PENDÊNCIAS", value: data.dashboard.pending_count, tone: data.dashboard.pending_count ? "warning" : "success" },
    ]} />
    <div className="dashboard-grid">
      <section className="command-section"><SectionHeader index="01" title="Turmas da semana" />
        <DataTable caption="Turmas geradas" rows={data.dashboard.classes} columns={[
          { key: "course_name", label: "CURSO", render: (row) => <strong>{String(row.course_name)}</strong> },
          { key: "scheduled_at", label: "DATA", render: (row) => dateTime(Number(row.scheduled_at)) },
          { key: "primary_instructor_name", label: "INSTRUTOR", render: (row) => String(row.primary_instructor_name ?? "Sem instrutor") },
          { key: "status", label: "STATUS", render: (row) => <Status value={row.status} /> },
        ]} />
      </section>
      <section className="command-section"><SectionHeader index="02" title="Instrutores" />
        <DataTable caption="Perfis de instrutor" rows={data.instructors} columns={[
          { key: "display_name", label: "NOME", render: (row) => <strong>{String(row.display_name)}</strong> },
          { key: "discord_id", label: "DISCORD" },
          { key: "reserve_mode", label: "RESERVA", render: (row) => row.reserve_mode ? "ATIVO" : "—" },
          { key: "active", label: "STATUS", render: (row) => <Status value={row.active ? "ACTIVE" : "INACTIVE"} /> },
        ]} />
      </section>
      <section className="command-section"><SectionHeader index="03" title="Catálogo configurável" />
        <DataTable caption="Cursos ativos e requisitos" rows={data.courses} columns={[
          { key: "name", label: "CURSO", render: (row) => <strong>{String(row.name)}</strong> },
          { key: "category_name", label: "CATEGORIA", render: (row) => String(row.category_name ?? "—") },
          { key: "duration_minute", label: "DURAÇÃO", render: (row) => `${String(row.duration_minute)} min` },
          { key: "capacity", label: "VAGAS" },
          { key: "presence_min_percent", label: "PRESENÇA", render: (row) => `${String(row.presence_min_percent)}%` },
        ]} />
      </section>
      <section className="command-section"><SectionHeader index="04" title="Requisitos de promoção" />
        <DataTable caption="Regras vigentes e versionadas" rows={data.promotion_rules} columns={[
          { key: "name", label: "REGRA", render: (row) => <strong>{String(row.name)}</strong> },
          { key: "required_course_name", label: "CURSO OBRIGATÓRIO", render: (row) => String(row.required_course_name ?? "—") },
          { key: "applies_to", label: "APLICA-SE A" },
          { key: "effective_from", label: "VIGÊNCIA", render: (row) => dateTime(Number(row.effective_from)) },
        ]} />
      </section>
    </div>
  </>;
}
