import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

const landingSource = readFileSync(
  join(process.cwd(), "src/app/recrutamento/page.tsx"),
  "utf8",
);
const identitySource = readFileSync(join(process.cwd(), "src/lib/identity.ts"), "utf8");
const apiSource = readFileSync(join(process.cwd(), "src/lib/api.ts"), "utf8");
const statusSource = readFileSync(
  join(process.cwd(), "src/app/minha-candidatura/page.tsx"),
  "utf8",
);

describe("recruitment Discord identity contract", () => {
  it("does not render editable Discord identity fields", () => {
    expect(landingSource).not.toContain('name="discordId"');
    expect(landingSource).not.toContain('name="discordUsername"');
  });

  it("starts unauthenticated candidates through the existing Discord OAuth action", () => {
    expect(landingSource).toContain("loginForRecruitment");
    expect(landingSource).toContain("Conta Discord confirmada");
  });

  it("never falls back to the legacy guest cookie as candidate authority", () => {
    expect(identitySource).not.toContain("getRecruitmentGuestIdentity");
    expect(identitySource).not.toContain("setRecruitmentGuestIdentity");
    expect(identitySource).toContain("return getDiscordSessionIdentity(false)");
    expect(identitySource).toContain("session.user.accountVerified");
  });

  it("emits a dedicated ownership proof distinct from guild membership", () => {
    expect(apiSource).toContain("choque-candidate-oauth-v1");
    expect(apiSource).toContain("X-Discord-Account-Ownership-Proof");
    expect(apiSource).toContain("X-Discord-Guild-Verified");
  });

  it("resumes through the same OAuth account without a public protocol search", () => {
    expect(statusSource).toContain("loginForRecruitment");
    expect(statusSource).toContain('name="returnTo"');
    expect(statusSource).toContain('value="/minha-candidatura"');
    expect(statusSource).toContain("mesma conta Discord");
    expect(statusSource).not.toContain('name="protocol"');
    expect(statusSource).toContain('"/v1/me/recruitment/application"');
  });
});
