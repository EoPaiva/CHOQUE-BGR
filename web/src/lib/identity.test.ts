import { createHmac } from "node:crypto";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  auth: vi.fn(),
  cookieGet: vi.fn(),
  cookieSet: vi.fn(),
}));

vi.mock("@/auth", () => ({ auth: mocks.auth }));
vi.mock("@/lib/recruitment-guild", () => ({
  getRecruitmentGuildId: vi.fn(async () => "1541908574463070311"),
}));
vi.mock("next/headers", () => ({
  cookies: vi.fn(async () => ({ get: mocks.cookieGet, set: mocks.cookieSet })),
}));

import {
  getRecruitmentCandidateIdentity,
  getRecruitmentDiscordSessionIdentity,
  getRecruitmentGuestIdentity,
} from "./identity";

const secret = "identity-test-secret-with-at-least-32-characters";

function signedCookie(issuedAt: number, signatureOverride?: string) {
  const payload = Buffer.from(JSON.stringify({
    kind: "ANONYMOUS",
    discordId: "1000000000000001",
    username: "candidato-anonimo-test",
    issuedAt,
  })).toString("base64url");
  const signature = signatureOverride
    ?? createHmac("sha256", secret).update(payload).digest("base64url");
  return `${payload}.${signature}`;
}

describe("recruitment guest identity", () => {
  beforeEach(() => {
    vi.stubEnv("RECRUITMENT_TOKEN_SECRET", secret);
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-09-09T12:00:00Z"));
    mocks.auth.mockReset();
    mocks.auth.mockResolvedValue(null);
    mocks.cookieGet.mockReset();
    mocks.cookieSet.mockReset();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllEnvs();
  });

  it("accepts a valid signed identity inside the recovery window", async () => {
    const issuedAt = Math.floor(Date.now() / 1000) - 60;
    mocks.cookieGet.mockReturnValue({ value: signedCookie(issuedAt) });

    await expect(getRecruitmentGuestIdentity()).resolves.toMatchObject({
      discordId: "1000000000000001",
      sessionIssuedAt: issuedAt,
      username: "candidato-anonimo-test",
    });
  });

  it("rejects a signed identity after the 30 day recovery window", async () => {
    const issuedAt = Math.floor(Date.now() / 1000) - (30 * 24 * 60 * 60) - 1;
    mocks.cookieGet.mockReturnValue({ value: signedCookie(issuedAt) });

    await expect(getRecruitmentGuestIdentity()).resolves.toBeNull();
  });

  it("rejects a signed identity issued beyond the allowed clock skew", async () => {
    const issuedAt = Math.floor(Date.now() / 1000) + (5 * 60) + 1;
    mocks.cookieGet.mockReturnValue({ value: signedCookie(issuedAt) });

    await expect(getRecruitmentGuestIdentity()).resolves.toBeNull();
  });

  it("rejects a tampered guest identity", async () => {
    mocks.cookieGet.mockReturnValue({
      value: signedCookie(Math.floor(Date.now() / 1000), "invalid-signature"),
    });

    await expect(getRecruitmentGuestIdentity()).resolves.toBeNull();
  });

  it("keeps the browser recovery identity after a later Discord login", async () => {
    const issuedAt = Math.floor(Date.now() / 1000) - 60;
    mocks.cookieGet.mockReturnValue({ value: signedCookie(issuedAt) });
    mocks.auth.mockResolvedValue({
      user: {
        discordId: "222222222222222222",
        sessionIssuedAt: issuedAt + 30,
        guildVerified: true,
        name: "Conta Discord",
        image: null,
      },
    });

    await expect(getRecruitmentCandidateIdentity()).resolves.toMatchObject({
      discordId: "1000000000000001",
      guildVerified: false,
    });
    expect(mocks.auth).not.toHaveBeenCalled();
  });

  it("checks OAuth membership against the recruitment guild instead of the main guild", async () => {
    mocks.cookieGet.mockReturnValue(undefined);
    mocks.auth.mockResolvedValue({
      user: {
        discordId: "222222222222222222",
        sessionIssuedAt: Math.floor(Date.now() / 1000),
        guildVerified: true,
        guildIds: ["1146622062895579186"],
        name: "Conta Discord",
        image: null,
      },
    });

    await expect(getRecruitmentDiscordSessionIdentity()).resolves.toMatchObject({
      discordId: "222222222222222222",
      guildVerified: false,
    });

    mocks.auth.mockResolvedValue({
      user: {
        discordId: "222222222222222222",
        sessionIssuedAt: Math.floor(Date.now() / 1000),
        guildVerified: false,
        guildIds: ["1541908574463070311"],
        name: "Conta Discord",
        image: null,
      },
    });
    await expect(getRecruitmentDiscordSessionIdentity()).resolves.toMatchObject({
      guildVerified: true,
    });
  });
});
