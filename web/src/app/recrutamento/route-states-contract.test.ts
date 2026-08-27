import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

function source(path: string): string {
  return readFileSync(join(process.cwd(), "src/app", path), "utf8");
}

describe("recruitment route state files", () => {
  it.each([
    ["recrutamento/loading.tsx", "LANDING"],
    ["recrutamento/avaliacao/loading.tsx", "ASSESSMENT"],
    ["recrutamento/revisao/loading.tsx", "REVIEW"],
    ["recrutamento/confirmacao/loading.tsx", "CONFIRMATION"],
    ["recrutamento/sucesso/loading.tsx", "SUCCESS"],
    ["minha-candidatura/loading.tsx", "STATUS"],
  ])("uses the specific skeleton in %s", (path, variant) => {
    const contents = source(path);
    expect(contents).toContain("RecruitmentRouteLoading");
    expect(contents).toContain(`variant=\"${variant}\"`);
  });

  it.each([
    "recrutamento/error.tsx",
    "minha-candidatura/error.tsx",
  ])("installs a sanitized retry boundary in %s", (path) => {
    const contents = source(path);
    expect(contents).toContain('"use client"');
    expect(contents).toContain("RecruitmentRouteError");
    expect(contents).toContain("retry={retry}");
    expect(contents).not.toContain("error.message");
    expect(contents).not.toContain("error.digest");
  });
});
