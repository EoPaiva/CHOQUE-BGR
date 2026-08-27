import { Check } from "lucide-react";

export type CandidateJourneyStage =
  | "IDENTIFICATION"
  | "REQUIREMENTS"
  | "ASSESSMENT"
  | "REVIEW"
  | "SUBMISSION";

const stages: { key: CandidateJourneyStage; label: string }[] = [
  { key: "IDENTIFICATION", label: "Identificação" },
  { key: "REQUIREMENTS", label: "Requisitos" },
  { key: "ASSESSMENT", label: "Avaliação" },
  { key: "REVIEW", label: "Revisão" },
  { key: "SUBMISSION", label: "Envio" },
];

export function CandidateJourney({
  currentStage,
  currentQuestion,
  completedQuestions = 0,
  totalQuestions = 0,
}: {
  currentStage: CandidateJourneyStage;
  currentQuestion?: number;
  completedQuestions?: number;
  totalQuestions?: number;
}) {
  const currentIndex = stages.findIndex((stage) => stage.key === currentStage);
  const boundedCompleted = Math.max(0, Math.min(completedQuestions, totalQuestions));
  const percentage = totalQuestions
    ? Math.round((boundedCompleted / totalQuestions) * 100)
    : 0;
  const questionLabel = currentStage === "ASSESSMENT" && currentQuestion && totalQuestions
    ? `Questão ${currentQuestion} de ${totalQuestions}`
    : totalQuestions
      ? `Avaliação ${boundedCompleted} de ${totalQuestions}`
      : "Jornada da candidatura";

  return (
    <nav className="candidate-journey" aria-label="Progresso da candidatura">
      <div className="candidate-journey-summary">
        <strong>{questionLabel}</strong>
        {totalQuestions > 0 && <span>{percentage}% concluído</span>}
      </div>
      <ol className="candidate-stage-flow" aria-label="Etapas da candidatura">
        {stages.map((stage, index) => {
          const complete = index < currentIndex;
          const current = index === currentIndex;
          return (
            <li
              aria-current={current ? "step" : undefined}
              className={complete ? "complete" : current ? "current" : "pending"}
              key={stage.key}
            >
              <span>{complete ? <Check aria-hidden="true" size={14} /> : index + 1}</span>
              <strong>{stage.label}</strong>
              {current && <small>Etapa atual</small>}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
