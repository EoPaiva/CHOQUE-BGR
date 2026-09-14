import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ commandCenterFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ commandCenterFetch: mocks.commandCenterFetch }));
vi.mock("../actions", () => ({ updateTicketConfiguration: vi.fn() }));

import TicketOperationsPage from "./page";

describe("ticket settings accessibility", () => {
  beforeEach(() => {
    mocks.commandCenterFetch.mockResolvedValue({
      counts: {},
      tickets: [],
      rooms: [],
      configuration: {
        ticket_active_category_id: "500",
        ticket_requester_notify_cooldown_seconds: 60,
      },
      resources: {
        roles: [{ resource_id: "300", name: "Responsavel" }],
        channels: [{ resource_id: "400", name: "transcricoes" }],
        categories: [{ resource_id: "500", name: "tickets ativos" }],
      },
      validation: { ready: true, hierarchy_valid: true, blockers: [] },
    });
  });

  it("labels Discord registry and numeric settings", async () => {
    render(await TicketOperationsPage());

    expect(screen.getByRole("combobox", { name: /Categoria de tickets ativos/i })).toHaveValue("500");
    expect(screen.getByRole("spinbutton", { name: /Intervalo entre avisos/i })).toHaveValue(60);
  });
});
