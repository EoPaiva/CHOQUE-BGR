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
    });

    render(await ReportsPage());

    expect(screen.getByLabelText("Origem dos dados")).toHaveTextContent(
      "Fonte: atividade canônica · período no fuso America/Sao_Paulo",
    );
    expect(screen.getByLabelText("Origem dos dados")).toHaveTextContent("snapshot");
    expect(screen.getByText("HORAS HOJE")).toBeInTheDocument();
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
});
