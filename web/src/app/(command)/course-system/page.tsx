import { DataTable, MetricStrip, PageHeader, SectionHeader, Status } from "@/components/ui";
import { commandCenterFetch } from "@/lib/api";
import { dateTime } from "@/lib/format";
import { createCourseCategory, createCourseDefinition, createCourseSchedule, createPromotionRule, deactivateCourse, saveCourseBooster, saveCourseInstructor, saveInstructorHabilitation, updateCourseDefinition } from "./actions";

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
    <section className="command-section">
      <SectionHeader index="00" title="Configuração rápida" meta="Alterações auditadas no banco de dados" />
      <div className="dashboard-grid">
        <form action={createCourseCategory} className="campaign-form">
          <h3>Nova categoria</h3>
          <label>Código<input name="code" required placeholder="especializacao" /></label>
          <label>Nome<input name="name" required placeholder="Especialização" /></label>
          <button className="button button-secondary" type="submit">Criar categoria</button>
        </form>
        <form action={createCourseDefinition} className="campaign-form">
          <h3>Novo curso</h3>
          <label>Código interno<input name="internal_code" required placeholder="codigos_q" /></label>
          <label>Nome<input name="name" required placeholder="Códigos Q" /></label>
          <label>Categoria<select name="category_id"><option value="">Sem categoria</option>{data.categories.map((item) => <option key={String(item.id)} value={String(item.id)}>{String(item.name)}</option>)}</select></label>
          <label>Duração (min)<input defaultValue="60" min="1" max="1440" name="duration_minute" type="number" /></label>
          <label>Vagas<input defaultValue="20" min="1" max="500" name="capacity" type="number" /></label>
          <label>Presença mínima (%)<input defaultValue="80" min="0" max="100" name="presence_min_percent" step="0.1" type="number" /></label>
          <label>ID do cargo de conclusão<input name="course_role_id" inputMode="numeric" /></label>
          <label>Nome do cargo<input name="course_role_name" /></label>
          <button className="button button-primary" type="submit">Criar curso</button>
        </form>
        <form action={createCourseSchedule} className="campaign-form">
          <h3>Nova regra de agenda</h3>
          <label>Curso<select name="course_id" required>{data.courses.filter((item) => item.active).map((item) => <option key={String(item.id)} value={String(item.id)}>{String(item.name)}</option>)}</select></label>
          <label>Dia (0=segunda)<input defaultValue="0" min="0" max="6" name="weekday" type="number" /></label>
          <label>Início (minutos desde 00:00)<input defaultValue="1200" min="0" max="1439" name="start_minute" type="number" /></label>
          <label>Duração (min)<input defaultValue="60" min="1" max="1440" name="duration_minute" type="number" /></label>
          <label>Vagas<input defaultValue="20" min="1" max="500" name="capacity" type="number" /></label>
          <label>ID do instrutor<input name="primary_instructor_id" inputMode="numeric" /></label>
          <label>ID do auxiliar<input name="auxiliary_instructor_id" inputMode="numeric" /></label>
          <button className="button button-secondary" type="submit">Salvar agenda</button>
        </form>
        <form action={saveCourseBooster} className="campaign-form">
          <h3>Booster</h3>
          <label>Ativo<select defaultValue={String(Boolean(data.booster?.enabled))} name="enabled"><option value="true">Sim</option><option value="false">Não</option></select></label>
          <label>ID do cargo Booster<input defaultValue={String(data.booster?.booster_role_id ?? "")} name="booster_role_id" inputMode="numeric" /></label>
          <label>Boosts para promoção<input defaultValue={String(data.booster?.boosts_for_promotion ?? 2)} min="1" max="20" name="boosts_for_promotion" type="number" /></label>
          <label>Promoção habilitada<select defaultValue={String(Boolean(data.booster?.promotion_enabled ?? true))} name="promotion_enabled"><option value="true">Sim</option><option value="false">Não</option></select></label>
          <label>Patentes por benefício<input defaultValue={String(data.booster?.rank_increment ?? 1)} min="1" max="10" name="rank_increment" type="number" /></label>
          <label>Patente máxima (nível)<input defaultValue={String(data.booster?.max_rank_level ?? "")} name="max_rank_level" inputMode="numeric" /></label>
          <button className="button button-secondary" type="submit">Salvar Booster</button>
        </form>
        <form action={saveCourseInstructor} className="campaign-form">
          <h3>Instrutor</h3>
          <label>Discord ID<input name="discord_id" inputMode="numeric" pattern="[0-9]{15,22}" required /></label>
          <label>Nome de exibição<input name="display_name" required /></label>
          <label>Modo reserva<select name="reserve_mode"><option value="false">Não</option><option value="true">Sim</option></select></label>
          <label>Disponibilidade (JSON)<textarea name="availability" placeholder='{"days":[1,3],"periods":["NIGHT"]}' rows={2} /></label>
          <button className="button button-secondary" type="submit">Salvar instrutor</button>
        </form>
        <form action={createPromotionRule} className="campaign-form">
          <h3>Requisito de promoção</h3>
          <label>Nome da regra<input name="name" required placeholder="Regras Gerais / Corporativas para promoção" /></label>
          <label>Curso obrigatório<select name="required_course_id" required>{data.courses.map((item) => <option key={String(item.id)} value={String(item.id)}>{String(item.name)}</option>)}</select></label>
          <label>Aplicar a<input defaultValue="ALL" name="applies_to" required /></label>
          <button className="button button-secondary" type="submit">Criar regra</button>
        </form>
        <form action={saveInstructorHabilitation} className="campaign-form">
          <h3>Habilitar instrutor</h3>
          <label>Curso<select name="course_id" required>{data.courses.map((item) => <option key={String(item.id)} value={String(item.id)}>{String(item.name)}</option>)}</select></label>
          <label>Instrutor<select name="instructor_id" required>{data.instructors.filter((item) => item.active).map((item) => <option key={String(item.id)} value={String(item.id)}>{String(item.display_name)}</option>)}</select></label>
          <label>Prioridade<input defaultValue="0" min="-100" max="100" name="priority" type="number" /></label>
          <button className="button button-secondary" type="submit">Salvar habilitação</button>
        </form>
      </div>
    </section>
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
          { key: "action", label: "AÇÃO", render: (row) => row.active ? <div><form action={updateCourseDefinition} className="table-action-stack"><input name="course_id" type="hidden" value={String(row.id)} /><input name="expected_version" type="hidden" value={String(row.updated_at)} /><input defaultValue={String(row.name)} name="name" aria-label="Nome do curso" required /><input defaultValue={String(row.duration_minute)} name="duration_minute" aria-label="Duração" type="number" min="1" max="1440" /><input defaultValue={String(row.capacity)} name="capacity" aria-label="Vagas" type="number" min="1" max="500" /><input defaultValue={String(row.presence_min_percent)} name="presence_min_percent" aria-label="Presença mínima" type="number" min="0" max="100" step="0.1" /><button className="button button-secondary compact" type="submit">Salvar</button></form><form action={deactivateCourse}><input name="course_id" type="hidden" value={String(row.id)} /><button className="button button-danger compact" type="submit">Desativar</button></form></div> : "INATIVO" },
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
