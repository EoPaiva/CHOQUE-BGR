import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => {
  class ApiError extends Error {
    constructor(readonly status: number) {
      super("API indisponível");
    }
  }
  return { commandCenterFetch: vi.fn(), ApiError };
});

vi.mock("@/lib/api", () => ({
  commandCenterFetch: api.commandCenterFetch,
  CommandCenterApiError: api.ApiError,
}));
vi.mock("@/components/live-data-refresh", () => ({ LiveDataRefresh: () => null }));

import DashboardPage from "./page";

describe("command dashboard snapshot", () => {
  afterEach(() => vi.clearAllMocks());

  it("anchors the situation timestamp to the backend snapshot", async () => {
    const generatedAt = Date.parse("2026-08-26T15:30:00.000Z");
    api.commandCenterFetch.mockResolvedValue({
      generated_at: generatedAt,
      readiness: { counts: {} },
      patrols: [],
      queue: [],
      inbox: [],
      changes: { counts: {}, events: [] },
      capabilities: {
        view_inbox: false,
        view_changes: false,
        view_all_operations: false,
      },
    });

    const view = render(await DashboardPage());
    const snapshotTime = view.container.querySelector("time");

    expect(snapshotTime).toHaveAttribute("dateTime", "2026-08-26T15:30:00.000Z");
    expect(snapshotTime).toHaveTextContent("26 de agosto de 2026");
    expect(snapshotTime).toHaveTextContent("12:30");
    expect(screen.queryByRole("link", { name: /Abrir central de patrulhas/i })).not.toBeInTheDocument();
    const health = screen.getByRole("region", { name: "Saúde dos serviços" });
    expect(within(health).getByText("NO SIGNAL")).toBeInTheDocument();
    expect(within(health).getAllByText("OPERATIONAL")).toHaveLength(3);
  });

  it("exposes the FIFO queue as an ordered list", async () => {
    const generatedAt = Date.parse("2026-08-26T15:30:00.000Z");
    api.commandCenterFetch.mockResolvedValue({
      generated_at: generatedAt,
      readiness: { counts: {} },
      patrols: [],
      queue: [{ id: 7, mta_nick: "Sentinela", queue_entered_at: generatedAt - 60_000 }],
      inbox: [],
      changes: { counts: {}, events: [] },
      capabilities: {
        view_inbox: false,
        view_changes: false,
        view_all_operations: false,
      },
    });

    render(await DashboardPage());
    const queue = screen.getByRole("list", { name: "Fila operacional em ordem FIFO" });

    expect(queue.tagName).toBe("OL");
    expect(within(queue).getAllByRole("listitem")).toHaveLength(1);
    expect(within(queue).getByText("Sentinela")).toBeInTheDocument();
    const queueDuration = queue.querySelector("time");
    expect(queueDuration).toHaveAttribute("dateTime", "PT1M");
    expect(queueDuration).toHaveTextContent("1m");
  });

  it("exposes recent administrative items as a semantic list", async () => {
    const generatedAt = Date.parse("2026-08-26T15:30:00.000Z");
    api.commandCenterFetch.mockResolvedValue({
      generated_at: generatedAt,
      readiness: { counts: {} },
      patrols: [],
      queue: [],
      inbox: [{
        id: 3,
        type: "TRANSFER",
        data: { code: "TRF-003", status: "PENDING", created_at: generatedAt },
      }],
      changes: { counts: {}, events: [] },
      capabilities: {
        view_inbox: true,
        view_changes: false,
        view_all_operations: false,
      },
    });

    const view = render(await DashboardPage());
    const inbox = within(view.container).getByRole("list", {
      name: "Pendências administrativas recentes",
    });

    expect(inbox.tagName).toBe("UL");
    expect(within(inbox).getAllByRole("listitem")).toHaveLength(1);
    expect(within(inbox).getByRole("link", { name: /TRF-003/ })).toHaveAttribute("href", "/inbox");
    expect(inbox.querySelector("time")).toHaveAttribute("dateTime", "2026-08-26T15:30:00.000Z");
  });

  it("exposes the change briefing as a semantic list", async () => {
    const generatedAt = Date.parse("2026-08-26T15:30:00.000Z");
    api.commandCenterFetch.mockResolvedValue({
      generated_at: generatedAt,
      readiness: { counts: {} },
      patrols: [],
      queue: [],
      inbox: [],
      changes: {
        counts: { promotions: 2, transfers: 1 },
        events: [{
          id: 91,
          event_type: "PATROL_FINISHED",
          aggregate_type: "PATROL",
          aggregate_id: "PTR-091",
          created_at: generatedAt,
        }],
      },
      capabilities: {
        view_inbox: false,
        view_changes: true,
        view_all_operations: false,
        view_patrols: true,
      },
    });

    const view = render(await DashboardPage());
    const briefing = within(view.container).getByRole("list", {
      name: "Resumo de mudanças dos últimos 7 dias",
    });

    expect(briefing.tagName).toBe("UL");
    expect(within(briefing).getAllByRole("listitem")).toHaveLength(2);
    expect(within(briefing).getByText("promotions")).toBeInTheDocument();
    expect(within(briefing).getByText("2")).toBeInTheDocument();
    const recent = screen.getByRole("list", { name: "Atividade recente do Centro de Comando" });
    expect(within(recent).getByText("PATROL FINISHED")).toBeInTheDocument();
    expect(within(recent).getByText("PTR-091")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Abrir patrulhas/i })).toHaveAttribute("href", "/patrols");
    expect(screen.getByRole("link", { name: /Consultar mudanças/i })).toHaveAttribute("href", "/changes");
  });

  it("exposes active patrol records as a semantic list", async () => {
    const generatedAt = Date.parse("2026-08-26T15:30:00.000Z");
    api.commandCenterFetch.mockResolvedValue({
      generated_at: generatedAt,
      readiness: { counts: {} },
      patrols: [{
        id: 5,
        sequence_number: 5,
        status: "ACTIVE",
        voice_channel_name: "CALL ALFA",
        member_names: "Sentinela",
        member_count: 1,
        started_at: generatedAt - 60_000,
      }],
      queue: [],
      inbox: [],
      changes: { counts: {}, events: [] },
      capabilities: {
        view_inbox: false,
        view_changes: false,
        view_all_operations: false,
      },
    });

    const view = render(await DashboardPage());
    const patrols = within(view.container).getByRole("list", {
      name: "Patrulhas em andamento",
    });

    expect(patrols.tagName).toBe("UL");
    expect(within(patrols).getAllByRole("listitem")).toHaveLength(1);
    const patrol = within(patrols).getByRole("article");
    expect(patrol).toHaveTextContent("Sentinela");
    expect(within(patrols).getByText("CALL ALFA")).toBeInTheDocument();
    expect(patrol.querySelector(".patrol-time time")).toHaveAttribute("dateTime", "PT1M");
    expect(patrol.querySelector(".patrol-time time")).toHaveTextContent("1m");
  });

  it("renders real analytics only when the backend capability allows it", async () => {
    const generatedAt = Date.parse("2026-08-26T15:30:00.000Z");
    api.commandCenterFetch
      .mockResolvedValueOnce({
        generated_at: generatedAt,
        readiness: { counts: {} },
        patrols: [],
        queue: [],
        inbox: [],
        changes: { counts: {}, events: [] },
        capabilities: {
          view_inbox: false,
          view_changes: false,
          view_all_operations: true,
          view_analytics: true,
        },
      })
      .mockResolvedValueOnce({
        generated_at: generatedAt,
        timezone: "America/Sao_Paulo",
        origin: "canonical.shift_segments",
        coverage: "complete",
        period: "7d",
        granularity: "day",
        start_at: generatedAt - 7 * 86_400_000,
        end_at: generatedAt,
        has_records: true,
        summary: {
          segment_ms: 25_200_000,
          adjustment_ms: 0,
          total_ms: 25_200_000,
          member_count: 4,
          session_count: 8,
        },
        records: {
          max_hours_day_ms: 7_200_000,
          max_simultaneous_members: 3,
          max_weekly_activity_ms: 25_200_000,
          max_active_members_day: 4,
          max_sessions_day: 5,
          longest_active_day_streak: 3,
        },
        periods: [{
          start_at: generatedAt - 86_400_000,
          end_at: generatedAt,
          segment_ms: 7_200_000,
          member_count: 3,
          session_count: 4,
        }],
        comparison: null,
      });

    render(await DashboardPage());

    expect(api.commandCenterFetch).toHaveBeenNthCalledWith(
      2,
      "/v1/analytics/activity?period=7d&granularity=day",
    );
    expect(screen.getByRole("heading", { name: "Atividade • últimos 7 dias" })).toBeInTheDocument();
    expect(screen.getByText("7h 00m")).toBeInTheDocument();
    expect(screen.getByText("canonical.shift_segments", { exact: false })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Abrir Analytics Global/i })).toHaveAttribute(
      "href",
      "/analytics",
    );
  });

  it("keeps operations visible when the authorized analytics read is unavailable", async () => {
    api.commandCenterFetch
      .mockResolvedValueOnce({
        generated_at: Date.parse("2026-08-26T15:30:00.000Z"),
        readiness: { counts: { ON_PATROL: 2 } },
        patrols: [],
        queue: [],
        inbox: [],
        changes: { counts: {}, events: [] },
        capabilities: {
          view_inbox: false,
          view_changes: false,
          view_all_operations: true,
          view_analytics: true,
        },
      })
      .mockRejectedValueOnce(new api.ApiError(503));

    render(await DashboardPage());

    expect(screen.getByText("Analytics temporariamente indisponível")).toBeInTheDocument();
    expect(screen.getByText("EM PATRULHA").closest("div")).toHaveTextContent("2");
  });
});
