import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => {
  class ApiError extends Error {
    constructor(
      message: string,
      readonly status: number,
      readonly correlationId: string,
    ) {
      super(message);
    }
  }
  return {
    ApiError,
    candidateFetch: vi.fn(),
    redirect: vi.fn((location: string) => {
      throw new Error(`REDIRECT:${location}`);
    }),
    revalidatePath: vi.fn(),
    sessionIdentity: vi.fn(),
  };
});

vi.mock("next/cache", () => ({ revalidatePath: mocks.revalidatePath }));
vi.mock("next/navigation", () => ({ redirect: mocks.redirect }));
vi.mock("@/lib/api", () => ({
  CommandCenterApiError: mocks.ApiError,
  recruitmentCandidateFetch: mocks.candidateFetch,
}));
vi.mock("@/lib/identity", () => ({
  getDiscordSessionIdentity: mocks.sessionIdentity,
}));

import { startRecruitmentApplication } from "./actions";

function validFormData() {
  const formData = new FormData();
  formData.set("candidateNick", "Candidato BGR");
  formData.set("bgrId", "3270");
  formData.set("age", "18");
  formData.set("consent", "accepted");
  return formData;
}

describe("candidate recruitment start", () => {
  beforeEach(() => {
    mocks.candidateFetch.mockReset();
    mocks.redirect.mockClear();
    mocks.sessionIdentity.mockReset();
    mocks.sessionIdentity.mockResolvedValue({
      discordId: "123456789012345678",
      sessionIssuedAt: 1_700_000_000,
      guildVerified: false,
      username: "Candidato#0001",
      globalName: "Candidato",
      avatar: null,
    });
  });

  it("redirects an eligible candidate to the requirements step", async () => {
    mocks.candidateFetch.mockResolvedValue({ application_id: 1 });

    await expect(startRecruitmentApplication(validFormData())).rejects.toThrow(
      "REDIRECT:/recrutamento/requisitos",
    );
    const body = mocks.candidateFetch.mock.calls[0][1].body as string;
    expect(body).not.toContain("declared_discord_id");
    expect(body).not.toContain("declared_discord_username");
    expect(body).not.toContain("anonymous_entry");
    expect(mocks.candidateFetch.mock.calls[0][2]).toBeUndefined();
  });

  it("redirects to OAuth when no Discord session exists", async () => {
    mocks.sessionIdentity.mockResolvedValue(null);
    await expect(startRecruitmentApplication(validFormData())).rejects.toThrow(
      "REDIRECT:/login?returnTo=%2Frecrutamento",
    );
    expect(mocks.candidateFetch).not.toHaveBeenCalled();
  });

  it("returns a cooldown conflict to the landing page instead of React error 441", async () => {
    mocks.candidateFetch.mockRejectedValue(
      new mocks.ApiError("Candidatura indisponível: COOLDOWN_ACTIVE", 409, "corr-1"),
    );

    await expect(startRecruitmentApplication(validFormData())).rejects.toThrow(
      "REDIRECT:/recrutamento",
    );
    expect(mocks.redirect).toHaveBeenCalledTimes(1);
  });

  it("does not hide unexpected API failures", async () => {
    mocks.candidateFetch.mockRejectedValue(
      new mocks.ApiError("Falha da API", 500, "corr-2"),
    );

    await expect(startRecruitmentApplication(validFormData())).rejects.toThrow("Falha da API");
    expect(mocks.redirect).not.toHaveBeenCalled();
  });
});
