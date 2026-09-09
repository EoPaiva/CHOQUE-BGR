import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  candidateIdentity: vi.fn(),
  candidateFetch: vi.fn(),
  publicFetch: vi.fn(),
  redirect: vi.fn((location: string) => {
    throw new Error(`REDIRECT:${location}`);
  }),
}));

vi.mock("@/lib/api", () => ({
  recruitmentCandidateFetch: mocks.candidateFetch,
  recruitmentPublicFetch: mocks.publicFetch,
}));
vi.mock("@/lib/identity", () => ({
  getRecruitmentCandidateIdentity: mocks.candidateIdentity,
}));
vi.mock("next/navigation", () => ({ redirect: mocks.redirect }));

import RecruitmentRequirementsPage from "./page";

describe("recruitment requirements step", () => {
  beforeEach(() => {
    mocks.candidateIdentity.mockResolvedValue({
      discordId: "123456789",
      username: "candidato",
    });
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("renders campaign-owned requirements and the five-step journey", async () => {
    mocks.publicFetch.mockResolvedValue({
      campaign: { name: "Alistamento 2026", status: "OPEN", minimum_age: 16, question_count: 24 },
    });
    mocks.candidateFetch.mockResolvedValue({
      application: { id: 7, protocol: "AL-00007", status: "DRAFT" },
    });

    render(await RecruitmentRequirementsPage());

    expect(screen.getByText("16 anos")).toBeInTheDocument();
    expect(screen.getByText("24 questões")).toBeInTheDocument();
    expect(screen.getByText("AL-00007")).toBeInTheDocument();
    expect(screen.getByText("Acesso válido neste navegador")).toBeInTheDocument();
    expect(screen.queryByText(/conta Discord própria/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/mesma conta Discord/i)).not.toBeInTheDocument();
    const progress = screen.getByRole("navigation", { name: "Etapas da candidatura" });
    expect(within(progress).getAllByRole("listitem")).toHaveLength(5);
    expect(within(progress).getByText("Requisitos").closest("li")).toHaveAttribute("aria-current", "step");
    expect(screen.getByRole("link", { name: /Estou pronto para a avaliação/i })).toHaveAttribute(
      "href",
      "/recrutamento/avaliacao",
    );
  });

  it("redirects direct access when the private recovery identity is absent", async () => {
    mocks.candidateIdentity.mockResolvedValue(null);

    await expect(RecruitmentRequirementsPage()).rejects.toThrow(
      "REDIRECT:/recrutamento",
    );
    expect(mocks.candidateFetch).not.toHaveBeenCalled();
    expect(mocks.publicFetch).not.toHaveBeenCalled();
  });
});
