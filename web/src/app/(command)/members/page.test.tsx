import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ fetch: vi.fn() }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: api.fetch }));

import MembersPage from "./page";

describe("hierarchical member roster", () => {
  afterEach(() => vi.clearAllMocks());

  it("preserves filters and groups members by rank", async () => {
    api.fetch.mockResolvedValue([
      { discord_id: "700000000000000001", mta_nick: "Militar Alfa", character_id: "42", rank_name: "Sargento", rank_prefix: "SGT", rank_sync_status: "SYNCED", status: "ACTIVE", primary_position_name: "Instrutor", valid_hours_ms: 3_600_000, patrols: 3, last_activity_at: 1_700_000_000_000 },
      { discord_id: "700000000000000002", mta_nick: "Militar Bravo", character_id: "43", rank_name: "Sargento", rank_prefix: "SGT", rank_sync_status: "SYNCED", status: "AWAY", primary_position_name: null, valid_hours_ms: 0, patrols: 0, last_activity_at: null },
    ]);

    render(await MembersPage({ searchParams: Promise.resolve({ search: "Militar", status: "ACTIVE" }) }));

    expect(api.fetch).toHaveBeenCalledWith("/v1/members?limit=250&search=Militar&member_status=ACTIVE");
    const group = screen.getByRole("region", { name: "Sargento" });
    expect(within(group).getByText("2 militar(es)")).toBeInTheDocument();
    expect(within(group).getByRole("link", { name: "Abrir dossiê de Militar Alfa" })).toHaveAttribute("href", "/members/700000000000000001");
    expect(screen.getByRole("link", { name: "Limpar" })).toHaveAttribute("href", "/members");
  });

  it("shows an explicit filtered empty state", async () => {
    api.fetch.mockResolvedValue([]);
    render(await MembersPage({ searchParams: Promise.resolve({ search: "inexistente" }) }));
    expect(screen.getByText("Nenhum militar encontrado")).toBeInTheDocument();
    expect(screen.getByText("Revise os filtros aplicados.")).toBeInTheDocument();
  });
});
