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
    </div>
  </>;
}
