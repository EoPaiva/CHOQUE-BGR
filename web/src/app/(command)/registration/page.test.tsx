import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ commandCenterFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ commandCenterFetch: mocks.commandCenterFetch }));
vi.mock("../actions", () => ({
  decideRegistrationGate: vi.fn(),
  reactivateRegistration: vi.fn(),
  updateRegistrationGateConfiguration: vi.fn(),
}));

import RegistrationGatePage from "./page";

describe("registration settings accessibility", () => {
  beforeEach(() => {
    mocks.commandCenterFetch.mockResolvedValue({
      counts: {},
      records: [],
      findings: [],
      classifications: [],
      configuration: {
        unregistered_role_id: "300",
        registration_gate_enabled: true,
        registration_dm_enabled: true,
      },
      resources: {
        roles: [{ resource_id: "300", name: "Aguardando cadastro" }],
        channels: [{ resource_id: "400", name: "portaria" }],
        categories: [{ resource_id: "500", name: "recepcao" }],
      },
    });
  });

  it("labels registry, boolean and ID-list controls", async () => {
    render(await RegistrationGatePage());

    expect(screen.getByRole("combobox", { name: /Cargo não cadastrado/i })).toHaveValue("300");
    expect(screen.getByRole("combobox", { name: /Cadastro obrigatório/i })).toHaveValue("true");
    expect(screen.getByRole("textbox", { name: /Canais adicionais de onboarding/i })).toBeInTheDocument();
  });
});
