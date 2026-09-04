import clsx from "clsx";

export type RecruitmentStep =
  | "identification"
  | "requirements"
  | "assessment"
  | "review"
  | "submission";

const steps: Array<{ id: RecruitmentStep; label: string }> = [
  { id: "identification", label: "Identificação" },
  { id: "requirements", label: "Requisitos" },
  { id: "assessment", label: "Avaliação" },
  { id: "review", label: "Revisão" },
  { id: "submission", label: "Envio" },
];

export function RecruitmentProgress({ current }: { current: RecruitmentStep }) {
  const currentIndex = steps.findIndex((step) => step.id === current);

  return (
    <nav aria-label="Etapas da candidatura" className="recruitment-progress-rail">
      <ol>
        {steps.map((step, index) => {
          const state = index < currentIndex ? "complete" : index === currentIndex ? "current" : "upcoming";
          const stateLabel = state === "complete" ? "Concluída" : state === "current" ? "Etapa atual" : "A seguir";
          return (
            <li
              aria-current={state === "current" ? "step" : undefined}
              className={clsx(`is-${state}`)}
              key={step.id}
            >
              <span aria-hidden="true">{String(index + 1).padStart(2, "0")}</span>
              <div>
                <strong>{step.label}</strong>
                <small>{stateLabel}</small>
              </div>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
