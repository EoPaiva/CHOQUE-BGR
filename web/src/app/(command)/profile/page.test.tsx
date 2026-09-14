import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ getAccessContext: vi.fn(), commandCenterFetch: vi.fn(), sessionIdentity: vi.fn() }));

vi.mock("@/lib/api", () => ({ getAccessContext: api.getAccessContext, commandCenterFetch: api.commandCenterFetch }));
vi.mock("@/lib/identity", () => ({ getDiscordSessionIdentity: api.sessionIdentity }));

import ProfilePage from "./page";

describe("functional identity profile", () => {
  afterEach(() => {
    vi.clearAllMocks();
    api.sessionIdentity.mockResolvedValue(null);
  });

  it("exposes the latest Discord sync as machine-readable time", async () => {
    api.getAccessContext.mockResolvedValue({
      member: {
        discord_id: "395061579101503491",
        mta_nick: "Sentinela",
        rank: { name: "Capitão" },
        primary_position: { name: "Comando" },
        functions: [],
        identity_sync_status: "SYNCED",
        discord_present: true,
        discord_synced_at: Date.parse("2026-08-27T05:29:00.000Z"),
      },
      access: { profile_name: "ALTO COMANDO", authorization_version: 7 },
    });
    api.commandCenterFetch.mockResolvedValue({
      dossier: { valid_hours_ms: 0, patrol_statistics: {}, qualifications: [], punishments: [], flags: [], personnel_actions: [] },
    });

    render(await ProfilePage());
    const latestSyncLabel = screen.getByText("Último sync");
    const latestSync = latestSyncLabel.closest("div")?.querySelector("dd time");

    expect(latestSync).toHaveAttribute("dateTime", "2026-08-27T05:29:00.000Z");
    expect(latestSync).toHaveTextContent("27 de ago., 02:29");
  });

  it("shows the authenticated Discord avatar and disciplinary history when factual data exists", async () => {
    api.getAccessContext.mockResolvedValue({
      member: {
        discord_id: "395061579101503491",
        mta_nick: "Sentinela",
        rank: null,
        primary_position: null,
        functions: [],
        identity_sync_status: "SYNCED",
        discord_present: true,
        discord_synced_at: null,
      },
      access: { profile_name: "MEMBRO", authorization_version: 1 },
    });
    api.sessionIdentity.mockResolvedValue({
      discordId: "395061579101503491",
      avatar: "https://cdn.discordapp.com/avatars/395061579101503491/avatar.png",
    });
    api.commandCenterFetch.mockResolvedValue({
      dossier: {
        valid_hours_ms: 0,
        patrol_statistics: {},
        qualifications: [],
        punishments: [{ punishment_type: "WARNING", severity: "LEVE", status: "ACTIVE", starts_at: 1_700_000_000_000, ends_at: null, reason: "Orientação formal" }],
        flags: [],
        personnel_actions: [],
      },
    });

    render(await ProfilePage());

    expect(screen.getByRole("img", { name: "Avatar Discord de Sentinela" })).toHaveAttribute(
      "src",
      expect.stringContaining("cdn.discordapp.com%2Favatars%2F395061579101503491%2Favatar.png"),
    );
    expect(screen.getByRole("table", { name: "Meu histórico disciplinar" })).toHaveTextContent("Orientação formal");
  });
});
