import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

const landingSource = readFileSync(
  join(process.cwd(), "src/app/recrutamento/page.tsx"),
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
});
