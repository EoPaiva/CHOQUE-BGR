import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  returnToPreviousRecruitmentQuestion,
  submitRecruitmentApplication,
} from "@/app/recrutamento/actions";

import { RecruitmentConfirmation } from "./candidate-confirmation";
import { type CandidateReviewData, RecruitmentReview } from "./candidate-review";

const routerPush = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: routerPush, refresh: vi.fn() }),
}));

vi.mock("@/app/recrutamento/actions", () => ({
  returnToPreviousRecruitmentQuestion: vi.fn(async () => ({ ok: true })),
  submitRecruitmentApplication: vi.fn(async () => ({ ok: true })),
}));

const review: CandidateReviewData = {
  application: {
    id: 5,
    protocol: "AL-00005",
    version: 2,
    candidate_nick: "Candidato Teste",
    bgr_id: "1842",
    age: 19,
    discord_username: "candidate-test",
    discord_global_name: "Candidato Discord",
    started_at: 1_700_000_000_000,
  },
  campaign: { name: "Alistamento CHOQUE", minimum_age: 15, closes_at: null },
  requirements: {
    account_ownership_verified: true,
    consent_accepted: true,
    minimum_age_met: true,
    guild_membership_required: false,
    guild_membership_verified: false,
  },
  progress: { completed: 3, total: 3 },
  questions: [
    {
      ordinal: 1,
      title: "Por que deseja ingressar?",
      type: "LONG_TEXT",
      status: "SUBMITTED",
      answer: "Quero servir com disciplina.",
      correction_allowed: false,
      correction_message: "Somente a resposta imediatamente anterior pode ser corrigida.",
    },
    {
      ordinal: 2,
      title: "Está disponível?",
      type: "BOOLEAN",
      status: "SUBMITTED",
      answer: true,
      correction_allowed: false,
      correction_message: "Somente a resposta imediatamente anterior pode ser corrigida.",
    },
    {
      ordinal: 3,
      title: "Explique sua postura.",
      type: "LONG_TEXT",
      status: "SUBMITTED",
      answer: "Atuarei com responsabilidade.",
      correction_allowed: true,
      correction_message: "Você pode revisar a questão anterior antes de iniciar esta.",
    },
  ],
};

describe("candidate review and confirmation", () => {
  beforeEach(() => {
    routerPush.mockClear();
    vi.mocked(returnToPreviousRecruitmentQuestion).mockReset();
    vi.mocked(returnToPreviousRecruitmentQuestion).mockResolvedValue({ ok: true });
    vi.mocked(submitRecruitmentApplication).mockReset();
    vi.mocked(submitRecruitmentApplication).mockResolvedValue({ ok: true });
  });
  afterEach(() => cleanup());

  it("renders factual identification, requirements and every final answer", () => {
    render(<RecruitmentReview data={review} />);
    expect(screen.getByRole("heading", { name: "Revise sua candidatura" })).toBeInTheDocument();
    expect(screen.getByText("Candidato Teste")).toBeInTheDocument();
    expect(screen.getByText("1842")).toBeInTheDocument();
    expect(screen.getByText("Conta Discord verificada")).toBeInTheDocument();
    expect(screen.getByText("Presença no servidor não obrigatória")).toBeInTheDocument();
    expect(screen.getByText("Quero servir com disciplina.")).toBeInTheDocument();
    expect(screen.getByText("Sim")).toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(3);
    expect(screen.getAllByRole("button", { name: "Corrigir esta resposta" })).toHaveLength(1);
    expect(screen.getByRole("link", { name: "Continuar para confirmação" })).toHaveAttribute(
      "href",
      "/recrutamento/confirmacao",
    );
  });

  it("reuses the canonical previous-question action for the only editable answer", async () => {
    render(<RecruitmentReview data={review} />);
    fireEvent.click(screen.getByRole("button", { name: "Corrigir esta resposta" }));
    await waitFor(() => expect(returnToPreviousRecruitmentQuestion).toHaveBeenCalledWith(5));
    expect(routerPush).toHaveBeenCalledWith("/recrutamento/avaliacao");
  });

  it("requires explicit acknowledgement on the separate final confirmation", async () => {
    render(<RecruitmentConfirmation
      application={review.application}
      totalQuestions={review.progress.total}
    />);
    const submit = screen.getByRole("button", { name: "Enviar candidatura definitivamente" });
    expect(submit).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox", { name: /revisei os dados/i }));
    expect(submit).toBeEnabled();
    fireEvent.click(submit);
    await waitFor(() => expect(submitRecruitmentApplication).toHaveBeenCalledWith(5, 2));
    expect(routerPush).toHaveBeenCalledWith("/recrutamento/sucesso");
  });
});
