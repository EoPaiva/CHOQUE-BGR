import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  candidateFetch: vi.fn(),
  publicFetch: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  recruitmentCandidateFetch: mocks.candidateFetch,
  recruitmentPublicFetch: mocks.publicFetch,
}));
vi.mock("@/lib/identity", () => ({
  getRecruitmentCandidateIdentity: vi.fn(async () => ({
    discordId: "123456789",
    username: "candidato",
  })),
}));

import RecruitmentRequirementsPage from "./page";

describe("recruitment requirements step", () => {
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
    expect(screen.getByText("candidato")).toBeInTheDocument();
    const progress = screen.getByRole("navigation", { name: "Etapas da candidatura" });
    expect(within(progress).getAllByRole("listitem")).toHaveLength(5);
    expect(within(progress).getByText("Requisitos").closest("li")).toHaveAttribute("aria-current", "step");
    expect(screen.getByRole("link", { name: /Estou pronto para a avaliação/i })).toHaveAttribute(
      "href",
      "/recrutamento/avaliacao",
    );
  });
});
