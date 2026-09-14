import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ commandCenterFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ commandCenterFetch: mocks.commandCenterFetch }));
vi.mock("../actions", () => ({
  configureVoiceChannel: vi.fn(),
  updateChannelSetting: vi.fn(),
  updateGeneralSetting: vi.fn(),
  updateRankSetting: vi.fn(),
}));

import SettingsPage from "./page";

describe("settings page accessibility", () => {
  beforeEach(() => {
    mocks.commandCenterFetch.mockResolvedValue({
      general: [
        { setting_key: "timezone", value: "America/Sao_Paulo", source: "persistido" },
        { setting_key: "audit_channel_id", value: "200", source: "persistido" },
      ],
      ranks: [],
      voice_channels: [],
      patrol_channels: [],
      panels: [],
      maintenance: [],
      discord_resources: [
        { resource_id: "200", resource_type: "TEXT_CHANNEL", name: "auditoria" },
      ],
    });
  });

  it("labels general values and Discord channel selectors", async () => {
    render(await SettingsPage());

    expect(screen.getByRole("textbox", { name: /timezone/i })).toHaveValue("America/Sao_Paulo");
    expect(screen.getByRole("combobox", { name: /audit channel id/i })).toHaveValue("200");
  });
});
