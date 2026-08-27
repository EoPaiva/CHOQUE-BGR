import { render, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ commandCenterFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ commandCenterFetch: api.commandCenterFetch }));

import MembersPage from "./page";

function pageProps(searchParams: Record<string, string | string[]> = {}): PageProps<"/members"> {
  return {
    params: Promise.resolve({}),
    searchParams: Promise.resolve(searchParams),
  };
}

const rows = [
  {
    character_id: "11",
    discord_id: 8789,
    functions: [{ code: "ALTO_COMANDO", name: "Alto Comando" }],
    last_activity_at: Date.parse("2026-08-27T13:00:00.000Z"),
    mta_nick: "Comando_Teste",
    patrols: 18,
    primary_position_name: "Alto Comando",
    rank_level: 100,
    rank_name: "Comando",
    rank_prefix: "CMD",
    rank_sync_status: "SYNCED",
    status: "ACTIVE",
    valid_hours_ms: 48 * 60 * 60_000,
  },
  {
    character_id: "10",
    discord_id: 8456,
    functions: [{ code: "PATRULHEIRO", name: "Patrulheiro" }],
    last_activity_at: Date.parse("2026-08-27T12:00:00.000Z"),
    mta_nick: "Sentinela_Alfa",
    patrols: 9,
    primary_position_name: "Patrulheiro",
    rank_level: 2,
    rank_name: "Soldado",
    rank_prefix: "SD",
    rank_sync_status: "SYNCED",
    status: "ACTIVE",
    valid_hours_ms: 22 * 60 * 60_000,
  },
  {
    character_id: "13",
    discord_id: 8460,
    functions: [],
    last_activity_at: Date.parse("2026-08-26T12:00:00.000Z"),
    mta_nick: "Sentinela_Bravo",
    patrols: 4,
    primary_position_name: null,
    rank_level: 2,
    rank_name: "Soldado",
    rank_prefix: "SD",
    rank_sync_status: "PENDING",
    status: "AWAY",
    valid_hours_ms: 11 * 60 * 60_000,
  },
];

describe("members factual roster", () => {
  afterEach(() => vi.clearAllMocks());

  it("forwards safe roster filters and renders the factual rank hierarchy", async () => {
    api.commandCenterFetch.mockResolvedValue(rows);

    const view = render(await MembersPage(pageProps({
      member_status: "ACTIVE",
      search: "Sentinela #1",
    })));
    const page = within(view.container);
    const filters = page.getByRole("form", { name: "Filtros do efetivo" });
    const hierarchy = page.getByRole("list", { name: "Hierarquia do efetivo" });
    const rankGroups = within(hierarchy).getAllByRole("listitem");

    expect(api.commandCenterFetch).toHaveBeenCalledWith(
      "/v1/members?search=Sentinela+%231&member_status=ACTIVE&limit=250",
    );
    expect(within(filters).getByRole("searchbox", {
      name: "Pesquisar por militar, Discord ID ou ID BGR",
    })).toHaveValue("Sentinela #1");
    expect(within(filters).getByRole("combobox", { name: "Filtrar por situação" })).toHaveValue("ACTIVE");
    expect(rankGroups).toHaveLength(2);
    expect(rankGroups[0]).toHaveTextContent("Comando");
    expect(rankGroups[0]).toHaveTextContent("Nível 100");
    expect(rankGroups[0]).toHaveTextContent("Comando_Teste");
    expect(rankGroups[1]).toHaveTextContent("Soldado");
    expect(rankGroups[1]).toHaveTextContent("2 militares");
    expect(within(rankGroups[0]).getByRole("link", { name: /CMD Comando_Teste/i })).toHaveAttribute(
      "href",
      "/members/8789",
    );
    expect(page.getByRole("region", { name: "Relação pesquisável do efetivo" })).toBeVisible();
    expect(view.container).toHaveTextContent("Alto Comando");
    expect(view.container).toHaveTextContent("Patrulheiro");
  });

  it("rejects unsupported or ambiguous filters before calling the API", async () => {
    api.commandCenterFetch.mockResolvedValue([]);

    const view = render(await MembersPage(pageProps({
      member_status: "FORGED",
      search: ["um", "dois"],
    })));
    const page = within(view.container);
    const filters = page.getByRole("form", { name: "Filtros do efetivo" });

    expect(api.commandCenterFetch).toHaveBeenCalledWith("/v1/members?limit=250");
    expect(within(filters).getByRole("searchbox", {
      name: "Pesquisar por militar, Discord ID ou ID BGR",
    })).toHaveValue("");
    expect(within(filters).getByRole("combobox", { name: "Filtrar por situação" })).toHaveValue("");
    expect(page.getByText("Nenhuma faixa hierárquica encontrada.")).toBeVisible();
    expect(page.getByText("Nenhum militar corresponde aos filtros atuais.")).toBeVisible();
  });
});
