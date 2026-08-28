import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ commandCenterFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ commandCenterFetch: api.commandCenterFetch }));

import OfficerCandidaciesPage from "./page";

describe("officer candidacy queue", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("names the filter form and its controls", async () => {
    api.commandCenterFetch.mockResolvedValue([]);

    render(await OfficerCandidaciesPage({
      params: Promise.resolve({}),
      searchParams: Promise.resolve({ assigned_to: "42", status: "IN_REVIEW" }),
    } as PageProps<"/officer-candidacies">));
    const filters = screen.getByRole("form", { name: "Filtros das candidaturas ao Oficialato" });

    expect(api.commandCenterFetch).toHaveBeenCalledWith(
      "/v1/officer-applications?status=IN_REVIEW&assigned_to=42",
    );
    expect(within(filters).getByRole("combobox", { name: "Filtrar por status" })).toHaveValue("IN_REVIEW");
    expect(within(filters).getByRole("textbox", { name: "Filtrar por ID do responsável" })).toHaveValue("42");
    expect(within(filters).getByRole("button", { name: "Filtrar" })).toBeInTheDocument();
  });

  it("exposes the derived human-review states for the filtered queue", async () => {
    api.commandCenterFetch.mockResolvedValue([
      { assigned_to: null, id: 1, mta_nick: "Sentinela", rank_name: "Soldado", status: "SUBMITTED" },
      { assigned_to: "42", id: 2, mta_nick: "Comando", rank_name: "Cabo", status: "APPROVED" },
    ]);

    render(await OfficerCandidaciesPage({
      params: Promise.resolve({}),
      searchParams: Promise.resolve({}),
    } as PageProps<"/officer-candidacies">));

    const states = screen.getByRole("list", { name: "Estados da fila de oficialato" });
    expect(within(states).getByText("Aguardando análise")).toBeInTheDocument();
    expect(within(states).getByText("Decididas")).toBeInTheDocument();
    expect(within(states).getAllByText("1")).toHaveLength(2);
  });

  it.each([
    ["APPROVED_CONDITIONAL", "Decididas"],
    ["RETURNED", "Devolvidas"],
    ["CANCELLED", "Canceladas"],
  ])("counts %s only in its matching state", async (status, stateLabel) => {
    api.commandCenterFetch.mockResolvedValue([{ id: 1, mta_nick: "Sentinela", status }]);
    render(await OfficerCandidaciesPage({
      params: Promise.resolve({}), searchParams: Promise.resolve({ status }),
    } as PageProps<"/officer-candidacies">));
    const states = screen.getByRole("list", { name: "Estados da fila de oficialato" });
    const item = within(states).getByText(stateLabel).closest("li")!;
    expect(within(item).getByText("1")).toBeInTheDocument();
    expect(within(item).getByText(new RegExp(status))).toBeInTheDocument();
    expect(within(states).getAllByText("0")).toHaveLength(4);
    expect(screen.getByText(/Contagens dos registros retornados/)).toBeInTheDocument();
    expect(api.commandCenterFetch).toHaveBeenCalledWith(`/v1/officer-applications?status=${status}`);
    expect(screen.getByRole("combobox", { name: "Filtrar por status" })).toHaveValue(status);
  });
});
