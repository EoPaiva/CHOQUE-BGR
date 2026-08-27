import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

const landingSource = readFileSync(
  join(process.cwd(), "src/app/recrutamento/page.tsx"),
  "utf8",
);

describe("recruitment landing factual requirements contract", () => {
  it("does not advertise invented duration or question totals", () => {
    expect(landingSource).not.toContain("8 a 12 minutos");
    expect(landingSource).not.toContain("10 QUESTÕES");
    expect(landingSource).not.toContain("Avançar para as 10 questões");
  });

  it("renders requirements as a dedicated campaign-backed stage", () => {
    expect(landingSource).toContain('id="requisitos"');
    expect(landingSource).toContain("campaign.minimum_age");
    expect(landingSource).toContain("campaign.closes_at");
    expect(landingSource).toContain("min={minimumAge}");
  });

  it("describes the complete five-stage candidate journey", () => {
    for (const stage of ["Identificação", "Requisitos", "Avaliação", "Revisão", "Envio"]) {
      expect(landingSource).toContain(`title: "${stage}`);
    }
    expect(landingSource).toContain("PROCESSO / 05 ETAPAS");
  });
});
