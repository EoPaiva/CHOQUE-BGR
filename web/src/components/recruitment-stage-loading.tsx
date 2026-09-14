import { LoadingState } from "@/components/loading-state";
import { RecruitmentProgress, type RecruitmentStep } from "@/components/recruitment-progress";

export function RecruitmentStageLoading({
  current,
  label,
  section = "POSTO DIGITAL DE ALISTAMENTO",
}: {
  current: RecruitmentStep;
  label: string;
  section?: string;
}) {
  return (
    <main className="recruitment-shell recruitment-redesign recruitment-loading-shell">
      <header className="recruitment-masthead">
        <div className="recruitment-brand">
          <span className="recruitment-brand-mark">
            <span aria-hidden="true" className="recruitment-loading-brand-image" />
          </span>
          <div><strong>CHOQUE BGR</strong><small>{section}</small></div>
        </div>
      </header>
      <section className="recruitment-loading-content">
        <RecruitmentProgress current={current} />
        <LoadingState label={label} />
      </section>
    </main>
  );
}
