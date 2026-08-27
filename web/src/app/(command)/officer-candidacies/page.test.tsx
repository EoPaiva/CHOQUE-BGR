import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ commandCenterFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ commandCenterFetch: api.commandCenterFetch }));

import OfficerCandidaciesPage from "./page";

describe("officer candidacy queue", () => {
  afterEach(() => vi.clearAllMocks());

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
});
