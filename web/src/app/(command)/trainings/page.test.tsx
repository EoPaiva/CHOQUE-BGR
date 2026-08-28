import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ commandCenterFetch: vi.fn(), getAccessContext: vi.fn() }));

vi.mock("@/lib/api", () => ({ commandCenterFetch: api.commandCenterFetch, getAccessContext: api.getAccessContext }));

import TrainingsPage from "./page";

describe("training catalog", () => {
  afterEach(() => { cleanup(); vi.clearAllMocks(); });
  beforeEach(() => { api.getAccessContext.mockResolvedValue({ permissions: [] }); });

  it("renders each course through the shared named domain card contract", async () => {
    api.commandCenterFetch.mockResolvedValue({
      active: [],
      catalog: [{
        active: true,
        enrollment_status: "OPEN",
        id: 7,
        internal_code: "COE",
        minimum_rank_level: 4,
        minimum_tenure_days: 30,
        minimum_valid_hours_ms: 36_000_000,
        name: "Curso Operacional Especial",
        prerequisite_course_name: "Formação Básica",
      }],
      history: [],
    });

    render(await TrainingsPage());

    const card = screen.getByRole("article", { name: "Curso Operacional Especial" });
    expect(card).toHaveClass("domain-card");
    expect(within(card).getByRole("heading", { level: 3, name: "Curso Operacional Especial" })).toBeInTheDocument();
    expect(within(card).getByText("COE").closest("code")).toBeInTheDocument();
    expect(within(card).getByText("OPEN")).toHaveClass("status-label", "success");
    expect(card).toHaveTextContent("Formação Básica");
  });

  it("renders descriptions and all configured requirements without claiming eligibility", async () => {
    api.commandCenterFetch.mockResolvedValue({ active: [], history: [], catalog: [{
      id: 1, internal_code: "COE", name: "Operações", active: true, enrollment_status: "OPEN",
      description: "Formação operacional institucional", minimum_rank_level: 2,
      minimum_valid_hours_ms: 3_600_000, minimum_tenure_days: 7,
      require_no_active_suspension: 1, require_no_active_adv: 1,
      prerequisite_course_name: "Básico", required_roles: ["Praças", "Efetivo"],
      passing_score: 80, cooldown_days: 14,
    }] });
    render(await TrainingsPage());
    const card = screen.getByRole("article", { name: "Operações" });
    expect(card).toHaveTextContent("Formação operacional institucional");
    expect(card).toHaveTextContent("1h 00m");
    expect(card).toHaveTextContent("Sem suspensão ativa");
    expect(card).toHaveTextContent("Sem ADV ativa");
    expect(card).toHaveTextContent("80");
    const roles = within(card).getByRole("list", { name: "Cargos exigidos para Operações" });
    expect(roles).toHaveTextContent("Praças");
    expect(roles).toHaveTextContent("Efetivo");
    expect(screen.getByText(/requisitos não comprovam elegibilidade individual/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /inscrever|aprovar/i })).not.toBeInTheDocument();
  });

  it("renders pending applications with a stable version token for training managers", async () => {
    api.getAccessContext.mockResolvedValue({ permissions: ["training.manage"] });
    api.commandCenterFetch.mockResolvedValue({ catalog: [], active: [], history: [], applications: [{
      id: 9, discord_id: "9007199254740993", mta_nick: "Sentinela", course_id: 7,
      course_name: "Curso Operacional", status: "PENDING", submitted_at: 1_700_000_000_000, version: 1,
    }] });
    render(await TrainingsPage());
    expect(screen.getByText("Curso Operacional")).toBeInTheDocument();
    expect(screen.getByText(/Sentinela · Discord 9007199254740993/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Aprovar inscrição" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Recusar inscrição" })).toBeInTheDocument();
    expect(screen.getByText(/inscrições pendentes: até 25/i)).toBeInTheDocument();
  });

  it("uses registered occupancy, not capacity as remaining places or course progress", async () => {
    api.commandCenterFetch.mockResolvedValue({ catalog: [], history: [], active: [{
      id: 1, name: "Turma Alfa", description: "Prática de campo", status: "OPEN",
      scheduled_at: 1_700_000_000_000, capacity: 10, enrolled_count: 2,
    }] });
    render(await TrainingsPage());
    const progress = screen.getByRole("progressbar", { name: "Ocupação de Turma Alfa" });
    expect(progress).toHaveAttribute("value", "2");
    expect(progress).toHaveAttribute("max", "10");
    expect(screen.getByText("2 inscritos / 10 de capacidade")).toBeInTheDocument();
    expect(screen.getByText("Prática de campo")).toBeInTheDocument();
    expect(screen.queryByText(/10 vagas/i)).not.toBeInTheDocument();
  });

  it("renders completed and cancelled history using recorded event dates and aggregate results", async () => {
    api.commandCenterFetch.mockResolvedValue({ catalog: [], active: [], history: [
      { id: 2, name: "Turma Beta", status: "CANCELLED", scheduled_at: 1_700_000_000_000,
        completed_at: null, cancelled_at: 1_700_000_020_000, participants: 0, approved: 0, failed: 0 },
      { id: 1, name: "Turma Alfa", status: "COMPLETED", scheduled_at: 1_700_000_000_000,
        completed_at: 1_700_000_010_000, cancelled_at: null, participants: 4, approved: 3, failed: 1 },
    ] });
    render(await TrainingsPage());
    const timeline = screen.getByRole("list", { name: "Histórico de turmas" });
    expect(within(timeline).getByText("Turma Beta")).toBeInTheDocument();
    expect(timeline).toHaveTextContent("Cancelada");
    expect(timeline).toHaveTextContent("Concluída");
    expect(timeline).toHaveTextContent("4 participantes · 3 aprovados · 1 reprovados");
    expect(timeline.querySelector("time")).toHaveAttribute("datetime", "2023-11-14T22:13:40.000Z");
    expect(screen.getByText(/até 25 turmas abertas\/fechadas e 25 encerradas/i)).toBeInTheDocument();
  });

  it("keeps missing metadata unknown instead of reporting zero occupancy or no requirements", async () => {
    api.commandCenterFetch.mockResolvedValue({
      catalog: [{ id: 1, internal_code: "LEG", name: "Legado", active: true, enrollment_status: "CLOSED" }],
      active: [{ id: 1, name: "Turma sem contagem", status: "CLOSED", capacity: 10 }],
      history: [{ id: 2, name: "Registro antigo", status: "COMPLETED", completed_at: null }],
    });
    render(await TrainingsPage());
    expect(screen.getByText("Requisitos de cargo indisponíveis.")).toBeInTheDocument();
    expect(screen.getByText("Ocupação não informada")).toBeInTheDocument();
    expect(screen.getByText("Data de encerramento não informada")).toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
    expect(screen.queryByText(/0 participantes/)).not.toBeInTheDocument();
  });

  it("shows explicit empty states and preserves request failures", async () => {
    api.commandCenterFetch.mockResolvedValue({ catalog: [], active: [], history: [] });
    render(await TrainingsPage());
    expect(screen.getByText("Nenhum curso ativo")).toBeInTheDocument();
    expect(screen.getByText("Nenhuma turma neste recorte")).toBeInTheDocument();
    expect(screen.getByText("Nenhuma turma encerrada neste recorte")).toBeInTheDocument();
    cleanup();
    api.commandCenterFetch.mockRejectedValue(new Error("indisponível"));
    await expect(TrainingsPage()).rejects.toThrow("indisponível");
  });
});
