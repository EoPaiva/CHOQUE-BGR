import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ candidateFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ recruitmentCandidateFetch: mocks.candidateFetch }));
vi.mock("@/lib/identity", () => ({
  getRecruitmentCandidateIdentity: vi.fn(async () => ({ discordId: "123", username: "candidato" })),
}));
vi.mock("@/components/recruitment-review-confirmation", () => ({
  RecruitmentReviewConfirmation: () => <button type="button">Confirmar e enviar</button>,
}));

import RecruitmentReviewPage from "./page";

describe("recruitment review page", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("renders the owned identification and completed answers as read-only content", async () => {
    mocks.candidateFetch
      .mockResolvedValueOnce({ application: { id: 7, status: "DRAFT" } })
      .mockResolvedValueOnce({ complete: true })
      .mockResolvedValueOnce({
        application: {
          id: 7,
          protocol: "AL-00007",
          status: "DRAFT",
          candidate_nick: "Candidato_BRG",
          bgr_id: "3270",
          age: 18,
          discord_username: "candidato",
          discord_account_verified: false,
          version: 2,
        },
        requirements: {
          campaign_name: "Alistamento 2026",
          minimum_age: 16,
          declared_age: 18,
          identity_verified: false,
          questions_completed: 1,
        },
        questions: [
          { ordinal: 1, title: "Como deve agir?", status: "SUBMITTED", answer: "Com disciplina." },
        ],
      });

    render(await RecruitmentReviewPage());

    expect(screen.getByText("AL-00007")).toBeInTheDocument();
    expect(screen.getByText("Candidato_BRG")).toBeInTheDocument();
    expect(screen.getByText("Com disciplina.")).toBeInTheDocument();
    expect(screen.getByText(/mínimo de 16/)).toBeInTheDocument();
    expect(screen.getByText("Retomada protegida neste navegador")).toBeInTheDocument();
    expect(screen.getByText("Candidatura sem vínculo Discord obrigatório")).toBeInTheDocument();
    expect(screen.queryByText("Discord comprovado")).not.toBeInTheDocument();
    expect(screen.queryByText("Conta comprovada pelo login")).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    const progress = screen.getByRole("navigation", { name: "Etapas da candidatura" });
    expect(within(progress).getByText("Revisão").closest("li")).toHaveAttribute("aria-current", "step");
  });
});
