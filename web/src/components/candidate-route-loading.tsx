export type RecruitmentLoadingVariant =
  | "LANDING"
  | "ASSESSMENT"
  | "REVIEW"
  | "CONFIRMATION"
  | "SUCCESS"
  | "STATUS";

const labels: Record<RecruitmentLoadingVariant, string> = {
  LANDING: "Carregando portal de recrutamento",
  ASSESSMENT: "Carregando questão da avaliação",
  REVIEW: "Carregando revisão da candidatura",
  CONFIRMATION: "Carregando confirmação de envio",
  SUCCESS: "Confirmando protocolo da candidatura",
  STATUS: "Carregando acompanhamento da candidatura",
};

function Block({ className = "" }: { className?: string }) {
  return <div aria-hidden="true" className={`candidate-skeleton ${className}`} />;
}

function JourneySkeleton() {
  return (
    <div aria-hidden="true" className="candidate-skeleton candidate-loading-journey">
      {Array.from({ length: 5 }, (_, index) => <i key={index} />)}
    </div>
  );
}

function LoadingBody({ variant }: { variant: RecruitmentLoadingVariant }) {
  if (variant === "LANDING") {
    return (
      <>
        <Block className="candidate-loading-masthead" />
        <div className="candidate-loading-landing">
          <div><Block className="candidate-loading-kicker" /><Block className="candidate-loading-title" /><Block className="candidate-loading-copy" /><Block className="candidate-loading-actions" /></div>
          <Block className="candidate-loading-emblem" />
        </div>
        <div className="candidate-loading-requirements"><Block /><Block /><Block /></div>
      </>
    );
  }
  if (variant === "ASSESSMENT") {
    return <><JourneySkeleton /><div className="candidate-loading-card"><Block className="candidate-loading-command" /><Block className="candidate-loading-question" /><Block className="candidate-loading-answer" /><Block className="candidate-loading-button" /></div></>;
  }
  if (variant === "REVIEW") {
    return <><JourneySkeleton /><Block className="candidate-loading-intro" /><div className="candidate-loading-review-grid"><Block /><Block /></div><div className="candidate-loading-answer-grid"><Block /><Block /><Block /><Block /></div></>;
  }
  if (variant === "CONFIRMATION") {
    return <><JourneySkeleton /><div className="candidate-loading-confirmation"><Block className="candidate-loading-seal" /><Block className="candidate-loading-title" /><Block className="candidate-loading-summary" /><Block className="candidate-loading-check" /><Block className="candidate-loading-button" /></div></>;
  }
  if (variant === "SUCCESS") {
    return <><JourneySkeleton /><div className="candidate-loading-confirmation"><Block className="candidate-loading-seal round" /><Block className="candidate-loading-title" /><Block className="candidate-loading-summary" /><div className="candidate-loading-review-grid"><Block /><Block /></div></div></>;
  }
  return <><Block className="candidate-loading-title" /><div className="candidate-loading-status-strip"><Block /><Block /><Block /><Block /></div><JourneySkeleton /><Block className="candidate-loading-timeline" /></>;
}

export function RecruitmentRouteLoading({ variant }: { variant: RecruitmentLoadingVariant }) {
  const label = labels[variant];
  return (
    <main
      aria-busy="true"
      aria-label={label}
      aria-live="polite"
      className="candidate-route-loading"
      data-loading-variant={variant}
      role="status"
    >
      <span className="visually-hidden">{label}</span>
      <div className="candidate-route-loading-content">
        <LoadingBody variant={variant} />
      </div>
    </main>
  );
}
