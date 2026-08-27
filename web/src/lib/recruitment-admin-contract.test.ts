import { createHash, createHmac } from "node:crypto";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  fetch: vi.fn(),
  getDiscordSessionIdentity: vi.fn(),
  getRecruitmentGuildId: vi.fn(),
}));

vi.mock("server-only", () => ({}));
vi.mock("@/lib/identity", () => ({
  getDiscordSessionIdentity: mocks.getDiscordSessionIdentity,
  getRecruitmentCandidateIdentity: vi.fn(),
}));
vi.mock("@/lib/recruitment-guild", () => ({
  getRecruitmentGuildId: mocks.getRecruitmentGuildId,
}));

import { recruitmentAdminFetch } from "@/lib/api";

const sourceGuildId = "123456789012345678";
const targetGuildId = "1541908574463070311";
const internalSecret = "test-internal-secret-with-sufficient-entropy";

describe("linked recruitment administration contract", () => {
  beforeEach(() => {
    process.env.COMMAND_CENTER_API_URL = "https://api.example.test";
    process.env.COMMAND_CENTER_INTERNAL_SECRET = internalSecret;
    process.env.DEFAULT_GUILD_ID = sourceGuildId;
    mocks.getRecruitmentGuildId.mockResolvedValue(targetGuildId);
    mocks.getDiscordSessionIdentity.mockResolvedValue({
      discordId: "689953336941609088",
      sessionIssuedAt: 1_700_000_000,
      guildVerified: true,
      username: "Comando Teste",
      globalName: "Nome Global",
      avatar: "avatar-hash",
    });
    mocks.fetch.mockResolvedValue(
      new Response(JSON.stringify({ applications: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", mocks.fetch);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.clearAllMocks();
    delete process.env.COMMAND_CENTER_API_URL;
    delete process.env.COMMAND_CENTER_INTERNAL_SECRET;
    delete process.env.DEFAULT_GUILD_ID;
  });

  it("executes and signs source authorization separately from REC data", async () => {
    await recruitmentAdminFetch("/v1/admin/recruitment/applications");

    expect(mocks.fetch).toHaveBeenCalledTimes(1);
    const [url, init] = mocks.fetch.mock.calls[0] as [string, RequestInit];
    const headers = new Headers(init.headers);
    expect(url).toBe("https://api.example.test/v1/admin/recruitment/applications");
    expect(headers.get("X-Guild-ID")).toBe(targetGuildId);
    expect(headers.get("X-Authorization-Guild-ID")).toBe(sourceGuildId);

    const bodyHash = createHash("sha256").update("", "utf8").digest("hex");
    const canonical = [
      "choque-v1",
      "GET",
      "/v1/admin/recruitment/applications",
      bodyHash,
      targetGuildId,
      sourceGuildId,
      headers.get("X-Actor-Discord-ID"),
      headers.get("X-Correlation-ID"),
      headers.get("X-Request-Timestamp"),
      headers.get("X-Request-Nonce"),
      headers.get("X-Session-Issued-At"),
      headers.get("X-Discord-Username"),
      headers.get("X-Discord-Global-Name"),
      headers.get("X-Discord-Avatar"),
      headers.get("X-Discord-Guild-Verified"),
    ].join("\n");
    expect(headers.get("X-Request-Signature")).toBe(
      createHmac("sha256", internalSecret).update(canonical, "utf8").digest("hex"),
    );
  });
});
