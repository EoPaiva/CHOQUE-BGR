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
    guestIdentity: vi.fn(),
    revalidatePath: vi.fn(),
    setGuestIdentity: vi.fn(),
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
  getRecruitmentGuestIdentity: mocks.guestIdentity,
  setRecruitmentGuestIdentity: mocks.setGuestIdentity,
}));

import { startRecruitmentApplication } from "./actions";

function validFormData() {
  const formData = new FormData();
  formData.set("candidateNick", "Candidato BGR");
  formData.set("bgrId", "3270");
  formData.set("discordId", "123456789012345678");
  formData.set("age", "18");
  formData.set("consent", "accepted");
  return formData;
}

describe("candidate recruitment start", () => {
  beforeEach(() => {
    mocks.candidateFetch.mockReset();
    mocks.redirect.mockClear();
    mocks.guestIdentity.mockReset();
    mocks.guestIdentity.mockResolvedValue(null);
    mocks.setGuestIdentity.mockReset();
    mocks.setGuestIdentity.mockResolvedValue({
      discordId: "1000000000000002",
      sessionIssuedAt: 1_700_000_001,
      guildVerified: false,
      username: "candidato-anonimo-new",
      globalName: null,
      avatar: null,
    });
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
    expect(JSON.parse(body)).toMatchObject({
      anonymous_entry: false,
      declared_discord_id: "123456789012345678",
      declared_discord_username: "Candidato#0001",
    });
    expect(mocks.candidateFetch.mock.calls[0][2]).toEqual({
      identity: expect.objectContaining({ discordId: "123456789012345678" }),
    });
    expect(mocks.setGuestIdentity).not.toHaveBeenCalled();
  });

  it("creates a signed guest identity and starts without Discord OAuth", async () => {
    mocks.sessionIdentity.mockResolvedValue(null);
    mocks.candidateFetch.mockResolvedValue({ application_id: 1 });

    await expect(startRecruitmentApplication(validFormData())).rejects.toThrow(
      "REDIRECT:/recrutamento/requisitos",
    );
    expect(mocks.setGuestIdentity).toHaveBeenCalledOnce();
    expect(mocks.candidateFetch).toHaveBeenCalledOnce();
    expect(mocks.candidateFetch.mock.calls[0][2]).toEqual({
      identity: expect.objectContaining({
        discordId: "1000000000000002",
        username: "candidato-anonimo-new",
      }),
    });
    expect(JSON.parse(mocks.candidateFetch.mock.calls[0][1].body as string)).toMatchObject({
      anonymous_entry: true,
      declared_discord_id: "123456789012345678",
    });
  });

  it("reuses an existing guest identity instead of losing application ownership", async () => {
    mocks.sessionIdentity.mockResolvedValue(null);
    mocks.guestIdentity.mockResolvedValue({
      discordId: "1000000000000001",
      sessionIssuedAt: 1_700_000_000,
      guildVerified: false,
      username: "candidato-anonimo-existing",
      globalName: null,
      avatar: null,
    });
    mocks.candidateFetch.mockResolvedValue({ application_id: 1 });

    await expect(startRecruitmentApplication(validFormData())).rejects.toThrow(
      "REDIRECT:/recrutamento/requisitos",
    );

    expect(mocks.setGuestIdentity).not.toHaveBeenCalled();
    expect(mocks.candidateFetch.mock.calls[0][2]).toEqual({
      identity: expect.objectContaining({ discordId: "1000000000000001" }),
    });
    expect(mocks.sessionIdentity).not.toHaveBeenCalled();
    expect(JSON.parse(mocks.candidateFetch.mock.calls[0][1].body as string)).toMatchObject({
      anonymous_entry: true,
      declared_discord_id: "123456789012345678",
    });
  });

  it("keeps an existing guest identity after a later Discord login", async () => {
    mocks.guestIdentity.mockResolvedValue({
      discordId: "1000000000000001",
      sessionIssuedAt: 1_700_000_000,
      guildVerified: false,
      username: "candidato-anonimo-existing",
      globalName: null,
      avatar: null,
    });
    mocks.candidateFetch.mockResolvedValue({ application_id: 1 });

    await expect(startRecruitmentApplication(validFormData())).rejects.toThrow(
      "REDIRECT:/recrutamento/requisitos",
    );
    expect(mocks.candidateFetch.mock.calls[0][2]).toEqual({
      identity: expect.objectContaining({ discordId: "1000000000000001" }),
    });
    expect(mocks.sessionIdentity).not.toHaveBeenCalled();
    expect(JSON.parse(mocks.candidateFetch.mock.calls[0][1].body as string)).toMatchObject({
      anonymous_entry: true,
      declared_discord_id: "123456789012345678",
    });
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
