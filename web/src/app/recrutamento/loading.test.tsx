import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import RecruitmentLoading from "./loading";
import RecruitmentAssessmentLoading from "./avaliacao/loading";
import RecruitmentSubmissionLoading from "./enviado/loading";
import RecruitmentRequirementsLoading from "./requisitos/loading";
import RecruitmentReviewLoading from "./revisao/loading";

describe("recruitment loading state", () => {
  it("keeps the candidate inside the recruitment journey while data loads", () => {
    render(<RecruitmentLoading />);

    expect(screen.getByText("POSTO DIGITAL DE ALISTAMENTO")).toBeInTheDocument();
    expect(screen.getByRole("status", { name: "Carregando identificação do recrutamento" })).toBeInTheDocument();
    expect(screen.getByText("Identificação")).toBeInTheDocument();
  });

  it.each([
    [RecruitmentRequirementsLoading, "Carregando requisitos da candidatura", "Requisitos"],
    [RecruitmentAssessmentLoading, "Carregando avaliação da candidatura", "Avaliação"],
    [RecruitmentReviewLoading, "Carregando revisão da candidatura", "Revisão"],
    [RecruitmentSubmissionLoading, "Carregando confirmação de envio", "Envio"],
  ])("names the exact stage while it loads", (StageLoading, label, step) => {
    const { unmount } = render(<StageLoading />);

    expect(screen.getByRole("status", { name: label })).toBeInTheDocument();
    expect(screen.getByText(step).closest("li")).toHaveAttribute("aria-current", "step");
    unmount();
  });
});
