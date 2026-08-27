import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

const apiSource = readFileSync(join(process.cwd(), "src/lib/api.ts"), "utf8");

describe("linked recruitment administration contract", () => {
  it("signs the canonical guild separately from the REC data guild", () => {
    expect(apiSource).toContain('headers.set("X-Authorization-Guild-ID"');
    expect(apiSource).toContain("canonicalFields.push(configuration.authorizationGuildId)");
    expect(apiSource).toContain("authorizationGuildId: configuration.guildId");
  });
});
