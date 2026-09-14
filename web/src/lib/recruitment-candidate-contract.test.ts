import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  candidateIdentity: vi.fn(),
  fetch: vi.fn(),
  guestIdentity: vi.fn(),
  recruitmentGuildId: vi.fn(),
  sessionIdentity: vi.fn(),
}));

vi.mock("@/lib/identity", () => ({
  getDiscordSessionIdentity: mocks.sessionIdentity,
  getRecruitmentCandidateIdentity: mocks.candidateIdentity,
  getRecruitmentDiscordSessionIdentity: mocks.sessionIdentity,
  getRecruitmentGuestIdentity: mocks.guestIdentity,
}));
vi.mock("@/lib/recruitment-guild", () => ({
  getRecruitmentGuildId: mocks.recruitmentGuildId,
}));

import { recruitmentCandidateFetch } from "./api";

const internalSecret = "candidate-contract-secret-with-sufficient-entropy";

describe("candidate recruitment identity selection", () => {
  beforeEach(() => {
    vi.stubEnv("COMMAND_CENTER_API_URL", "https://api.example.test");
    vi.stubEnv("COMMAND_CENTER_INTERNAL_SECRET", internalSecret);
    vi.stubEnv("DEFAULT_GUILD_ID", "123456789012345678");
    mocks.recruitmentGuildId.mockResolvedValue("1541908574463070311");
    mocks.fetch.mockResolvedValue(new Response(JSON.stringify({ ok: true }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    }));
    vi.stubGlobal("fetch", mocks.fetch);
    mocks.sessionIdentity.mockResolvedValue({
      discordId: "222222222222222222",
      sessionIssuedAt: 1_700_000_002,
      guildVerified: true,
      username: "discord-session",
      globalName: null,
      avatar: null,
    });
    mocks.guestIdentity.mockResolvedValue({
      discordId: "1000000000000001",
      sessionIssuedAt: 1_700_000_001,
      guildVerified: false,
      username: "candidato-anonimo-existing",
      globalName: null,
      avatar: null,
    });
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
    vi.clearAllMocks();
  });

  it("keeps guest ownership after an unrelated Discord login", async () => {
    await recruitmentCandidateFetch("/v1/me/recruitment/application", {}, { preferGuest: true });

    const [, init] = mocks.fetch.mock.calls[0] as [string, RequestInit];
    const headers = new Headers(init.headers);
    expect(headers.get("X-Actor-Discord-ID")).toBe("1000000000000001");
    expect(mocks.guestIdentity).toHaveBeenCalledOnce();
    expect(mocks.sessionIdentity).not.toHaveBeenCalled();
  });
});
