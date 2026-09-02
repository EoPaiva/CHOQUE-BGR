import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ commandCenterFetch: vi.fn() }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: api.commandCenterFetch }));
vi.mock("@/lib/identity", () => ({ getDiscordIdentity: vi.fn(async () => ({ id: "456" })) }));
vi.mock("./actions", () => ({
  saveOfficerDraft: vi.fn(), startOfficerApplication: vi.fn(), submitOfficerApplication: vi.fn(),
}));

import OfficerApplicationPage from "./page";

function setup(eligible: boolean, status?: string) {
  api.commandCenterFetch.mockImplementation(async (path: string) => {
    if (path.endsWith("eligibility")) return {
      eligible, missing: eligible ? [] : ["UNIDADE_ATIVA", "CURSOS_COMPLETOS"],
      rank_name: "CADETE", minimum_rank_name: "SOLDADO", valid_hours_ms: 144000000,
      minimum_valid_hours_ms: 18000000, resubmit_after: null,
      formation: { unit: eligible ? { code: "ROCAM", display_name: "ROCAM" } : null,
        missing_courses: eligible ? [] : ["Códigos Q"], required_courses: ["Códigos Q"] },
    };
    if (path.endsWith("questionnaire")) return { id: 1, version_number: 1, title: "Oficialato", questions: [] };
    return status ? { application: { id: 1, status, decision_reason: "Decisão preservada" }, answers: [], conditions: [] } : null;
  });
}

describe("officer formation requirements", () => {
  afterEach(() => vi.clearAllMocks());

  it("explains missing unit and courses before allowing a new application", async () => {
    setup(false);
    render(await OfficerApplicationPage());
    expect(screen.getByText(/ingressado e ativo em uma unidade/)).toBeInTheDocument();
    expect(screen.getByText("Cursos pendentes: Códigos Q.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Iniciar 30/ })).not.toBeInTheDocument();
  });

  it.each(["DRAFT", "RETURNED"])("blocks editing an old %s without deleting answers", async (status) => {
    setup(false, status);
    render(await OfficerApplicationPage());
    expect(screen.getByText(/suas respostas permanecem salvas/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Salvar rascunho" })).not.toBeInTheDocument();
    expect(screen.getByText("Requisitos pendentes")).toBeInTheDocument();
  });

  it("allows an eligible draft to continue", async () => {
    setup(true, "DRAFT");
    render(await OfficerApplicationPage());
    expect(screen.getByRole("button", { name: "Salvar rascunho" })).toBeInTheDocument();
    expect(screen.getByText("Unidade: ROCAM")).toBeInTheDocument();
  });

  it("keeps a concluded application visible after losing eligibility", async () => {
    setup(false, "APPROVED");
    render(await OfficerApplicationPage());
    expect(screen.getByText("Aprovada")).toBeInTheDocument();
    expect(screen.getByText("Decisão preservada")).toBeInTheDocument();
  });
});
