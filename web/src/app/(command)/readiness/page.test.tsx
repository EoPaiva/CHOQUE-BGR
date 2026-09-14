import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ fetch: vi.fn() }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: api.fetch }));

import ReadinessPage from "./page";

const generatedAt = Date.parse("2026-09-10T15:30:00.000Z");

describe("readiness operational view", () => {
  afterEach(() => vi.clearAllMocks());

  it("renders factual weekly pace and deduplicated operational alerts", async () => {
    api.fetch.mockResolvedValue({
      generated_at: generatedAt,
      summary: {
        counts: { AVAILABLE_FOR_PATROL: 1, SUSPENDED: 1, AWAY: 0, UNAVAILABLE: 0 },
        details: {
          AVAILABLE_FOR_PATROL: [{ discord_id: "11", mta_nick: "Alfa" }],
          SUSPENDED: [{ discord_id: "22", mta_nick: "Bravo" }],
          AWAY: [],
          UNAVAILABLE: [],
        },
      },
      members: [
        { discord_id: "11", mta_nick: "Alfa", rank_name: "Soldado", status: "ACTIVE", activity_status: "NEAR", total_ms: 3_600_000, goal_minutes: 120 },
        { discord_id: "22", mta_nick: "Bravo", rank_name: "Cabo", status: "SUSPENDED", activity_status: "NOT_MET", total_ms: 0, goal_minutes: 120 },
      ],
      activity: {
        origin: "canonical.shift_segments",
        timezone: "America/Sao_Paulo",
        week_start_at: generatedAt - 3 * 86_400_000,
        week_end_at: generatedAt + 4 * 86_400_000,
        observed_at: generatedAt,
        eligible_members: 2,
        total_ms: 3_600_000,
        target_ms: 14_400_000,
        completion_percent: 25,
        elapsed_percent: 42.86,
        pace_delta_percent: -17.86,
        statuses: { FULFILLED: 0, NEAR: 1, NOT_MET: 1, EXEMPT: 0 },
      },
    });

    render(await ReadinessPage());

    expect(screen.getByRole("progressbar", { name: "Progresso semanal consolidado" })).toHaveValue(25);
    expect(screen.getByText("canonical.shift_segments", { exact: false })).toBeInTheDocument();
    expect(screen.getByText("BELOW PACE")).toBeInTheDocument();
    const alerts = screen.getByRole("list", { name: "Militares que requerem atenção" });
    expect(within(alerts).getAllByRole("listitem")).toHaveLength(2);
    expect(within(alerts).getByText("Bravo")).toBeInTheDocument();
    expect(within(alerts).getAllByText("Bravo")).toHaveLength(1);
  });

  it("renders an explicit no-target state without NaN or invented progress", async () => {
    api.fetch.mockResolvedValue({
      generated_at: generatedAt,
      summary: { counts: {}, details: {} },
      members: [],
      activity: {
        origin: "canonical.shift_segments",
        timezone: "America/Sao_Paulo",
        week_start_at: generatedAt - 3 * 86_400_000,
        week_end_at: generatedAt + 4 * 86_400_000,
        observed_at: generatedAt,
        eligible_members: 0,
        total_ms: 0,
        target_ms: 0,
        completion_percent: null,
        elapsed_percent: 42.86,
        pace_delta_percent: null,
        statuses: { FULFILLED: 0, NEAR: 0, NOT_MET: 0, EXEMPT: 0 },
      },
    });

    const view = render(await ReadinessPage());

    expect(screen.getByText("SEM META")).toBeInTheDocument();
    expect(screen.getByText("NO TARGET")).toBeInTheDocument();
    expect(screen.getByText("Prontidão estável")).toBeInTheDocument();
    expect(view.container).not.toHaveTextContent("NaN");
  });
});
