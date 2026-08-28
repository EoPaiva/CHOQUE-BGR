import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ commandCenterFetch: vi.fn() }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: api.commandCenterFetch }));

import ReportsPage from "./page";

describe("reports factual provenance", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("shows source, timezone and snapshot metadata before aggregate metrics", async () => {
    api.commandCenterFetch.mockResolvedValue({
      generated_at: 1_700_000_000_000,
      timezone: "America/Sao_Paulo",
      origin: "canonical.activity",
      daily: { total_ms: 3_600_000 },
      weekly: { total_ms: 7_200_000, statuses: { FULFILLED: 1 } },
      monthly: { total_ms: 10_800_000 },
      points: { active: 2, invalidated: 1 },
      weekly_history: [{ start_at: 1_699_000_000_000, end_at: 1_699_604_800_000, total_ms: 3_600_000, member_count: 1, statuses: { FULFILLED: 1, NOT_MET: 0 } }],
    });

    render(await ReportsPage());

    expect(api.commandCenterFetch).toHaveBeenCalledWith("/v1/reports?weeks=8");
    expect(screen.getByLabelText("Origem dos dados")).toHaveTextContent(
      "Fonte: atividade canônica · período no fuso America/Sao_Paulo",
    );
    expect(screen.getByLabelText("Origem dos dados")).toHaveTextContent("snapshot");
    expect(screen.getByText("HORAS HOJE")).toBeInTheDocument();
    expect(screen.getByText("Tendência semanal")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: /Total semanal/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Exportar CSV factual" })).toHaveAttribute("href", "/api/reports/export?weeks=8");
  });

  it("distinguishes an empty but valid snapshot from a partial contract", async () => {
    api.commandCenterFetch.mockResolvedValue({
      generated_at: 1_700_000_000_000,
      timezone: "America/Sao_Paulo",
      origin: "canonical.activity",
      daily: { total_ms: 0, start_at: 1, end_at: 2 },
      weekly: { total_ms: 0, start_at: 1, end_at: 2, statuses: {} },
      monthly: { total_ms: 0, start_at: 1, end_at: 2 },
      points: { active: 0, invalidated: 0 },
      weekly_history: [],
    });
    render(await ReportsPage());
    expect(screen.getByText("Nenhum dado no recorte").closest('[role="status"]')).toBeInTheDocument();
    expect(screen.queryByText(/snapshot parcial/i)).not.toBeInTheDocument();

    cleanup();
    api.commandCenterFetch.mockResolvedValue({
      daily: { total_ms: 0 },
      weekly: { total_ms: 0, statuses: {} },
      monthly: { total_ms: 0 },
      points: {},
    });
    render(await ReportsPage());
    expect(screen.getByText(/snapshot parcial/i)).toBeInTheDocument();
  });

  it("keeps the weekly history filter bounded to supported windows", async () => {
    api.commandCenterFetch.mockResolvedValue({
      daily: { total_ms: 0 }, weekly: { total_ms: 0, statuses: {} }, monthly: { total_ms: 0 }, points: {}, weekly_history: [],
    });

    render(await ReportsPage({ searchParams: Promise.resolve({ weeks: "12" }) }));

    expect(api.commandCenterFetch).toHaveBeenCalledWith("/v1/reports?weeks=12");
    expect(screen.getByLabelText("Selecionar semanas")).toHaveValue("12");
    expect(screen.getByText("Fechamentos canônicos · até 12 semanas")).toBeInTheDocument();
  });
});
