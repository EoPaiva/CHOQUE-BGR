import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  candidateFetch: vi.fn(),
  candidateIdentity: vi.fn(),
  publicFetch: vi.fn(),
  sessionIdentity: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  recruitmentCandidateFetch: mocks.candidateFetch,
  recruitmentPublicFetch: mocks.publicFetch,
}));
vi.mock("@/lib/identity", () => ({
  getRecruitmentCandidateIdentity: mocks.candidateIdentity,
  getRecruitmentDiscordSessionIdentity: mocks.sessionIdentity,
}));
vi.mock("./actions", () => ({ startRecruitmentApplication: vi.fn() }));

import RecruitmentLandingPage from "./page";

describe("public recruitment landing", () => {
  beforeEach(() => {
    mocks.publicFetch.mockResolvedValue({
      campaign: {
        id: 1,
        public_id: "campaign-1",
        name: "Alistamento 2026",
        status: "OPEN",
        opens_at: null,
        closes_at: null,
        minimum_age: 16,
        maximum_applications: null,
        question_count: 20,
      },
    });
    mocks.sessionIdentity.mockResolvedValue(null);
    mocks.candidateIdentity.mockResolvedValue(null);
  });

  afterEach(() => vi.clearAllMocks());

  it("shows the application form with a required Discord ID", async () => {
    render(await RecruitmentLandingPage());

    expect(screen.getByLabelText("Nick no servidor BGR")).toBeInTheDocument();
    expect(screen.getByLabelText("ID no servidor BGR")).toBeInTheDocument();
    expect(screen.getByLabelText("ID Discord")).toHaveValue("");
    expect(screen.getByLabelText("ID Discord")).toBeRequired();
    expect(screen.getByText(/É obrigatório estar no/i)).toHaveTextContent(
      /autenticação pelo Discord não é obrigatória/i,
    );
    expect(
      screen.getByRole("link", { name: "Discord oficial da CHOQUE - BGR" }),
    ).toHaveAttribute("href", "https://choquebgr.online/discord");
    expect(screen.getByRole("button", { name: /Avançar para os requisitos/i })).toBeInTheDocument();
    expect(mocks.candidateFetch).not.toHaveBeenCalled();
  });

  it("keeps an existing guest application available through its signed identity", async () => {
    mocks.candidateIdentity.mockResolvedValue({
      discordId: "1000000000000001",
      sessionIssuedAt: 1_700_000_000,
      guildVerified: false,
      username: "candidato-anonimo-existing",
      globalName: null,
      avatar: null,
    });
    mocks.candidateFetch.mockResolvedValue({
      eligible: false,
      reasons: ["ACTIVE_APPLICATION"],
      active_application: { id: 7, protocol: "AL-00007", status: "DRAFT" },
      cooldown_until: null,
    });

    render(await RecruitmentLandingPage());

    expect(screen.getByText("AL-00007")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^Continuar$/i })).toHaveAttribute(
      "href",
      "/recrutamento/requisitos",
    );
    expect(mocks.candidateFetch).toHaveBeenCalledWith(
      "/v1/recruitment/eligibility",
      {},
      { preferGuest: true },
    );
  });

  it("fails closed without mutating data when the recruitment API is unavailable", async () => {
    mocks.publicFetch.mockRejectedValue(new Error("API indisponível"));

    render(await RecruitmentLandingPage());

    expect(screen.getByRole("alert")).toHaveTextContent(
      "A Central de Recrutamento não respondeu. Nenhuma candidatura foi iniciada ou alterada.",
    );
    expect(screen.queryByRole("button", { name: /Avançar para os requisitos/i })).not.toBeInTheDocument();
    expect(mocks.candidateFetch).not.toHaveBeenCalled();
  });
});
