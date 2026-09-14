import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ fetch: vi.fn() }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: api.fetch }));

import ChangesPage from "./page";

describe("changes timeline", () => {
  afterEach(() => vi.clearAllMocks());

  it("sends bounded filters and exposes safe expandable event details", async () => {
    const createdAt = Date.parse("2026-09-14T12:00:00.000Z");
    api.fetch.mockResolvedValue({
      period_days: 30,
      since: createdAt - 30 * 86_400_000,
      counts: { PATROL_FINISHED: 1 },
      filters: { event_type: "PATROL_FINISHED", aggregate_type: "PATROL", search: "91" },
      events: [{ id: 1, event_type: "PATROL_FINISHED", aggregate_type: "PATROL", aggregate_id: 91, created_at: createdAt }],
    });

    const view = render(await ChangesPage({ searchParams: Promise.resolve({
      days: "30",
      event_type: "patrol_finished",
      aggregate_type: "patrol",
      search: "91",
    }) }));

    expect(api.fetch).toHaveBeenCalledWith(
      "/v1/changes?days=30&event_type=patrol_finished&aggregate_type=patrol&search=91",
    );
    expect(screen.getByRole("link", { name: "30d" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Limpar" })).toHaveAttribute("href", "/changes?days=30");
    const timeline = screen.getByRole("list", { name: "Linha temporal de mudanças" });
    expect(within(timeline).getAllByText("PATROL FINISHED")).toHaveLength(2);
    expect(within(timeline).getByText("91")).toBeInTheDocument();
    expect(view.container).not.toHaveTextContent("payload_json");
  });

  it("shows an explicit empty filtered state", async () => {
    api.fetch.mockResolvedValue({ period_days: 7, since: 1, counts: {}, events: [] });

    render(await ChangesPage({ searchParams: Promise.resolve({ search: "inexistente" }) }));

    expect(screen.getByText("Nenhuma mudança encontrada")).toBeInTheDocument();
    expect(screen.getByText("Revise os filtros ou amplie o período consultado.")).toBeInTheDocument();
  });
});
