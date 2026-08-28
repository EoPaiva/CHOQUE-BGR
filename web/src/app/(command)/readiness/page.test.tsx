import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ commandCenterFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ commandCenterFetch: api.commandCenterFetch }));

import ReadinessPage from "./page";

describe("readiness factual weekly snapshot", () => {
  afterEach(() => vi.clearAllMocks());

  it("shows the snapshot period and only factual weekly activity alerts", async () => {
    const generatedAt = Date.parse("2026-08-27T15:30:00.000Z");
    const weekStart = Date.parse("2026-08-24T03:00:00.000Z");
    api.commandCenterFetch.mockResolvedValue({
      generated_at: generatedAt,
      summary: { counts: { AVAILABLE_FOR_PATROL: 4, ON_PATROL: 1 } },
      weekly: {
        average_ms: 65 * 60_000,
        end_at: generatedAt - 1_000,
        goal_minutes: 100,
        start_at: weekStart,
        statuses: { EXEMPT: 1, FULFILLED: 1, NEAR: 1, NOT_MET: 1 },
        total_ms: 260 * 60_000,
      },
      members: [
        { activity_status: "NEAR", discord_id: "101", goal_minutes: 100, mta_nick: "Batedor", rank_name: "Soldado", status: "ACTIVE", total_ms: 80 * 60_000 },
        { activity_status: "NOT_MET", discord_id: "102", goal_minutes: 100, mta_nick: "Sentinela", rank_name: "Soldado", status: "ACTIVE", total_ms: 30 * 60_000 },
        { activity_status: "FULFILLED", discord_id: "103", goal_minutes: 100, mta_nick: "Escudeiro", rank_name: "Cabo", status: "ACTIVE", total_ms: 150 * 60_000 },
        { activity_status: "EXEMPT", discord_id: "104", exemption_reason: "ABSENCE", goal_minutes: 100, mta_nick: "Reserva", rank_name: "Cabo", status: "AWAY", total_ms: 0 },
      ],
    });

    const view = render(await ReadinessPage());
    const snapshot = view.container.querySelector(`time[datetime="${new Date(generatedAt).toISOString()}"]`);
    const weekly = within(view.container).getByRole("region", { name: "Resumo semanal de atividade" });
    const alerts = within(weekly).getByRole("list", { name: "Alertas de atividade semanal" });

    expect(snapshot).toHaveTextContent("27 de agosto de 2026");
    expect(within(weekly).getAllByRole("time")).toHaveLength(2);
    expect(within(alerts).getAllByRole("listitem")).toHaveLength(2);
    expect(alerts).toHaveTextContent("Batedor");
    expect(alerts).toHaveTextContent("Sentinela");
    expect(alerts).not.toHaveTextContent("Escudeiro");
    expect(alerts).not.toHaveTextContent("Reserva");
    expect(view.container).toHaveTextContent("Sem fechamentos semanais");
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });
});
