import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ candidateFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ recruitmentCandidateFetch: mocks.candidateFetch }));
vi.mock("@/lib/identity", () => ({
  getRecruitmentCandidateIdentity: vi.fn(async () => ({ discordId: "123", username: "candidato" })),
}));

import RecruitmentSubmittedPage from "./page";

describe("recruitment submitted page", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("shows the persisted protocol and the final journey state", async () => {
    mocks.candidateFetch.mockResolvedValue({
      application: { protocol: "AL-00007", status: "SUBMITTED", submitted_at: 1_787_000_000_000 },
    });

    render(await RecruitmentSubmittedPage());

    expect(screen.getByRole("heading", { name: "Candidatura enviada." })).toBeInTheDocument();
    expect(screen.getByText("AL-00007")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Acompanhar candidatura/i })).toHaveAttribute(
      "href",
      "/minha-candidatura",
    );
    const progress = screen.getByRole("navigation", { name: "Etapas da candidatura" });
    expect(within(progress).getByText("Envio").closest("li")).toHaveAttribute("aria-current", "step");
  });
});
