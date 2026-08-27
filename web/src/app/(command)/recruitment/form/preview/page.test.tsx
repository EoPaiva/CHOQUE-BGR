import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ recruitmentAdminFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ recruitmentAdminFetch: api.recruitmentAdminFetch }));

import RecruitmentFormPreviewPage from "./page";

describe("recruitment question preview", () => {
  afterEach(() => vi.clearAllMocks());

  it("renders each eligible question through the shared named domain card contract", async () => {
    api.recruitmentAdminFetch.mockResolvedValue([
      {
        allow_back: true,
        description: "Explique a conduta esperada em patrulha.",
        enabled: true,
        group_name: "Disciplina",
        id: 12,
        question_type: "TEXT",
        security_level: "STRICT",
        stable_key: "DISC-01",
        timer_mode: "FIXED",
        title: "Postura operacional",
      },
      { enabled: false, id: 13, title: "Questão desativada" },
    ]);

    render(await RecruitmentFormPreviewPage());

    const card = screen.getByRole("article", { name: "Postura operacional" });
    expect(card).toHaveClass("domain-card");
    expect(within(card).getByRole("heading", { level: 3, name: "Postura operacional" })).toBeInTheDocument();
    expect(within(card).getByText("DISC-01").closest("code")).toBeInTheDocument();
    expect(within(card).getByText("STRICT")).toHaveClass("status-label", "warning");
    expect(card).toHaveTextContent("Disciplina");
    expect(card).toHaveTextContent("Explique a conduta esperada em patrulha.");
    expect(card).toHaveTextContent("TEXT • FIXED • retorno permitido");
    expect(screen.queryByText("Questão desativada")).not.toBeInTheDocument();
  });
});
