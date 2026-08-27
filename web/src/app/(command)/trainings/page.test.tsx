import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ commandCenterFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ commandCenterFetch: api.commandCenterFetch }));

import TrainingsPage from "./page";

describe("training catalog", () => {
  afterEach(() => vi.clearAllMocks());

  it("renders each course through the shared named domain card contract", async () => {
    api.commandCenterFetch.mockResolvedValue({
      active: [],
      catalog: [{
        active: true,
        enrollment_status: "OPEN",
        id: 7,
        internal_code: "COE",
        minimum_rank_level: 4,
        minimum_tenure_days: 30,
        minimum_valid_hours_ms: 36_000_000,
        name: "Curso Operacional Especial",
        prerequisite_course_name: "Formação Básica",
      }],
      history: [],
    });

    render(await TrainingsPage());

    const card = screen.getByRole("article", { name: "Curso Operacional Especial" });
    expect(card).toHaveClass("domain-card");
    expect(within(card).getByRole("heading", { level: 3, name: "Curso Operacional Especial" })).toBeInTheDocument();
    expect(within(card).getByText("COE").closest("code")).toBeInTheDocument();
    expect(within(card).getByText("OPEN")).toHaveClass("status-label", "success");
    expect(card).toHaveTextContent("Formação Básica");
  });
});
