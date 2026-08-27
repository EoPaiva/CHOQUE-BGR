import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ recruitmentAdminFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ recruitmentAdminFetch: api.recruitmentAdminFetch }));

import RecruitmentAdminPage from "./page";

describe("recruitment queue", () => {
  afterEach(() => vi.clearAllMocks());

  it("preserves its search, status and assignee filter contract", async () => {
    api.recruitmentAdminFetch.mockResolvedValue({
      applications: [],
      statistics: { by_status: {}, stale: 0, stale_hours: 24 },
    });

    render(await RecruitmentAdminPage({
      params: Promise.resolve({}),
      searchParams: Promise.resolve({
        assigned_to: "42",
        search: "Alfa #1",
        status: "UNDER_REVIEW",
      }),
    } as PageProps<"/recruitment">));
    const filters = screen.getByRole("form", { name: "Filtros das candidaturas" });

    expect(api.recruitmentAdminFetch).toHaveBeenCalledWith(
      "/v1/admin/recruitment/applications?status=UNDER_REVIEW&search=Alfa+%231&assigned_to=42",
    );
    expect(within(filters).getByRole("textbox", {
      name: "Pesquisar por nick, Discord, ID BGR ou protocolo",
    })).toHaveValue("Alfa #1");
    expect(within(filters).getByRole("combobox", { name: "Filtrar por status" })).toHaveValue(
      "UNDER_REVIEW",
    );
    expect(within(filters).getByRole("textbox", { name: "Filtrar por ID do responsável" })).toHaveValue("42");
    expect(within(filters).getByRole("button", { name: "Filtrar" })).toBeInTheDocument();
  });
});
