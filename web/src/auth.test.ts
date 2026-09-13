import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  nextAuth: vi.fn(() => ({
    handlers: {},
    auth: vi.fn(),
    signIn: vi.fn(),
    signOut: vi.fn(),
  })),
  provider: vi.fn((options: object) => ({ id: "discord", ...options })),
}));

vi.mock("next-auth", () => ({ default: mocks.nextAuth }));
vi.mock("next-auth/providers/discord", () => ({ default: mocks.provider }));

describe("Auth.js configuration", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.stubEnv("AUTH_DISCORD_ID", "discord-client-id");
    vi.stubEnv("AUTH_DISCORD_SECRET", "discord-client-secret");
    vi.stubEnv("DEFAULT_GUILD_ID", "1146622062895579186");
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
  });

  it("keeps Auth.js CSRF protection enabled and requires OAuth PKCE plus state", async () => {
    const { authConfig } = await import("./auth");

    expect("skipCSRFCheck" in authConfig).toBe(false);
    expect(mocks.provider).toHaveBeenCalledWith(expect.objectContaining({
      checks: ["pkce", "state"],
      authorization: { params: { scope: "identify guilds" } },
    }));
    expect(authConfig.session).toMatchObject({ strategy: "jwt", maxAge: 8 * 60 * 60 });
  });

  it("renews recent authentication only on a real OAuth callback and replaces a switched account", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-09-13T15:00:00Z"));
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify([
      { id: "1541908574463070311" },
      { id: "999999999999999999" },
    ]), { status: 200 })));
    const { authConfig } = await import("./auth");
    const jwt = authConfig.callbacks?.jwt;
    expect(jwt).toBeTypeOf("function");

    const previousIssuedAt = Math.floor(Date.now() / 1000) - 600;
    const switched = await jwt!({
      token: {
        discordId: "111111111111111111",
        sessionIssuedAt: previousIssuedAt,
        guildIds: ["1146622062895579186"],
      },
      profile: { id: "222222222222222222" },
      account: { access_token: "test-access-token" },
    } as never);

    expect(switched).toMatchObject({
      discordId: "222222222222222222",
      sessionIssuedAt: Math.floor(Date.now() / 1000),
      guildVerified: false,
      guildIds: ["1541908574463070311"],
    });

    vi.advanceTimersByTime(60_000);
    const refreshed = await jwt!({ token: switched } as never);
    expect(refreshed.sessionIssuedAt).toBe(switched.sessionIssuedAt);
  });
});
