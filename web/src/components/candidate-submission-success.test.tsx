import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import {
  type CandidateSubmissionReceipt,
  RecruitmentSubmissionSuccess,
} from "./candidate-submission-success";

const receipt: CandidateSubmissionReceipt = {
  protocol: "AL-00005",
  candidate_nick: "Candidato Teste",
  status: "SUBMITTED",
  stage: "REVIEW",
  submitted_at: 1_700_000_000_000,
};

describe("recruitment submission success", () => {
  afterEach(() => cleanup());

  it("renders only from the canonical submitted receipt with next steps and useful links", () => {
    render(<RecruitmentSubmissionSuccess receipt={receipt} totalQuestions={24} />);

    expect(screen.getByRole("heading", { name: "Candidatura enviada" })).toBeInTheDocument();
    expect(screen.getByText("AL-00005")).toBeInTheDocument();
    expect(screen.getByText("Candidato Teste")).toBeInTheDocument();
    expect(screen.getByText("Recebida pelo sistema")).toBeInTheDocument();
    expect(screen.getByText("Análise inicial pelo Comando")).toBeInTheDocument();
    expect(screen.getByText(/envio confirmado em/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Acompanhar candidatura" })).toHaveAttribute(
      "href",
      "/minha-candidatura",
    );
    expect(screen.getByRole("link", { name: "Voltar ao portal" })).toHaveAttribute(
      "href",
      "/recrutamento",
    );
    expect(screen.queryByRole("button", { name: /enviar/i })).not.toBeInTheDocument();
  });
});
