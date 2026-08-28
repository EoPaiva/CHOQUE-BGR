import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ commandCenterFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ commandCenterFetch: api.commandCenterFetch }));
vi.mock("../actions", () => ({
  decideRegistrationGate: vi.fn(),
  updateRegistrationGateConfiguration: vi.fn(),
}));

import RegistrationGatePage from "./page";

describe("registration command surface", () => {
  afterEach(() => vi.clearAllMocks());

  it("keeps every administrative control named for keyboard and screen-reader users", async () => {
    api.commandCenterFetch.mockResolvedValue({
      counts: { UNREGISTERED: 2, PENDING: 1, REQUIRES_REVIEW: 0, COMPLETED_LAST_24H: 3 },
      records: [],
      findings: [],
      classifications: [],
      configuration: {
        registration_gate_enabled: true,
        registration_dm_enabled: false,
        registration_onboarding_channel_ids: [100],
        registration_bypass_role_ids: [200],
        registration_bypass_user_ids: [300],
        unregistered_role_id: 10,
        candidate_role_id: null,
        member_role_id: null,
        registration_onboarding_category_id: null,
        registration_panel_channel_id: null,
        registration_support_channel_id: null,
      },
      resources: {
        roles: [{ resource_id: 10, name: "Não cadastrado" }],
        channels: [{ resource_id: 11, name: "Portaria" }],
        categories: [{ resource_id: 12, name: "Recepção" }],
      },
    });

    render(await RegistrationGatePage());

    expect(screen.getByRole("combobox", { name: "Selecionar cargo não cadastrado" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Selecionar categoria de recepção" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Cadastro obrigatório" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "DM de boas-vindas" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Canais adicionais de onboarding" })).toHaveValue("100");
    expect(screen.getByRole("textbox", { name: "Cargos de bypass" })).toHaveValue("200");
    expect(screen.getByRole("textbox", { name: "Contas de bypass" })).toHaveValue("300");
  });
});
