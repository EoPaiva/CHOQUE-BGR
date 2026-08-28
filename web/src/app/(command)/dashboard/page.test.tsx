import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ commandCenterFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ commandCenterFetch: api.commandCenterFetch }));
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
      changes: { counts: { promotions: 2, transfers: 1 }, events: [] },
      capabilities: {
        view_inbox: false,
        view_changes: true,
        view_all_operations: false,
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

  it("renders separate configured Discord invites", async () => {
    api.commandCenterFetch.mockResolvedValue({
      generated_at: Date.parse("2026-08-26T15:30:00.000Z"),
      readiness: { counts: {} }, patrols: [], queue: [], inbox: [], changes: { counts: {}, events: [] },
      discord_links: {
        primary: "https://discord.gg/principal",
        recruitment: "https://discord.gg/recrutamento",
      },
      capabilities: { view_inbox: false, view_changes: false, view_all_operations: false },
    });
    render(await DashboardPage());
    expect(screen.getByRole("link", { name: "Servidor principal" })).toHaveAttribute("href", "https://discord.gg/principal");
    expect(screen.getByRole("link", { name: "Servidor de recrutamento" })).toHaveAttribute("href", "https://discord.gg/recrutamento");
  });

  it("renders authorized recent activity from the factual change events", async () => {
    const generatedAt = Date.parse("2026-08-26T15:30:00.000Z");
    api.commandCenterFetch.mockResolvedValue({
      generated_at: generatedAt,
      readiness: { counts: {} },
      patrols: [],
      queue: [],
      inbox: [],
      changes: {
        counts: { MEMBER_PROMOTED: 1 },
        events: [{
          aggregate_id: "42",
          aggregate_type: "MEMBER",
          created_at: generatedAt - 120_000,
          event_type: "MEMBER_PROMOTED",
          id: 91,
          payload_json: "sensitive internal evidence",
        }],
      },
      capabilities: {
        view_inbox: false,
        view_changes: true,
        view_all_operations: true,
      },
    });

    const view = render(await DashboardPage());
    const activity = within(view.container).getByRole("list", { name: "Atividade recente" });

    expect(activity.tagName).toBe("OL");
    expect(within(activity).getByRole("listitem")).toHaveTextContent(
      "MEMBER PROMOTED · MEMBER · 42",
    );
    expect(activity.querySelector("time")).toHaveAttribute(
      "dateTime",
      "2026-08-26T15:28:00.000Z",
    );
    expect(activity).not.toHaveTextContent("sensitive internal evidence");
    expect(within(view.container).getByRole("link", { name: "Abrir histórico completo" })).toHaveAttribute(
      "href",
      "/changes",
    );
  });

  it("renders every quick action authorized by its exact route capability", async () => {
    const generatedAt = Date.parse("2026-08-26T15:30:00.000Z");
    api.commandCenterFetch.mockResolvedValue({
      generated_at: generatedAt,
      readiness: { counts: {} },
      patrols: [],
      queue: [],
      inbox: [],
      changes: { counts: {}, events: [] },
      capabilities: {
        view_readiness: true,
        view_patrols: true,
        view_inbox: true,
        view_changes: true,
        view_all_operations: true,
      },
    });

    const view = render(await DashboardPage());
    const actions = within(view.container).getByRole("navigation", {
      name: "Ações rápidas do Centro de Comando",
    });

    expect(within(actions).getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual([
      "/readiness",
      "/patrols",
      "/inbox",
      "/changes",
    ]);
  });

  it("does not expose links for dashboard routes without explicit authorization", async () => {
    const generatedAt = Date.parse("2026-08-26T15:30:00.000Z");
    api.commandCenterFetch.mockResolvedValue({
      generated_at: generatedAt,
      readiness: { counts: {} },
      patrols: [],
      queue: [],
      inbox: [],
      changes: { counts: {}, events: [] },
      capabilities: {
        view_readiness: false,
        view_patrols: false,
        view_inbox: false,
        view_changes: false,
        view_all_operations: false,
      },
    });

    const view = render(await DashboardPage());
    const protectedPaths = new Set(["/readiness", "/patrols", "/inbox", "/changes"]);
    const exposedProtectedPaths = within(view.container)
      .queryAllByRole("link")
      .map((link) => link.getAttribute("href"))
      .filter((href): href is string => href !== null && protectedPaths.has(href));

    expect(exposedProtectedPaths).toEqual([]);
    expect(within(view.container).queryByRole("navigation", {
      name: "Ações rápidas do Centro de Comando",
    })).not.toBeInTheDocument();
  });
});
