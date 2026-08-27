import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({
  commandCenterFetch: vi.fn(),
  getAccessContext: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  commandCenterFetch: api.commandCenterFetch,
  getAccessContext: api.getAccessContext,
}));

import ProfilePage from "./page";

describe("functional identity profile", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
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
      dossier: {
        member: {}, patrol_statistics: {}, personnel_actions: [], punishments: [],
        qualifications: [], flags: [], valid_hours_ms: 0,
      },
      eligibility: { checks: {}, rank_days: 0 },
      identity: {},
    });

    render(await ProfilePage());
    const latestSyncLabel = screen.getByText("Último sync");
    const latestSync = latestSyncLabel.closest("div")?.querySelector("dd time");

    expect(latestSync).toHaveAttribute("dateTime", "2026-08-27T05:29:00.000Z");
    expect(latestSync).toHaveTextContent("27 de ago., 02:29");
  });

  it("renders the authenticated member's factual self dossier as a read-only profile", async () => {
    api.getAccessContext.mockResolvedValue({
      member: {
        discord_id: 8790,
        mta_nick: "Sentinela",
        rank: { name: "Capitão" },
        primary_position: { name: "Comando" },
        functions: [{ id: 9, code: "INSTR", name: "Instrutor" }],
        identity_sync_status: "SYNCED",
        discord_present: true,
        discord_synced_at: Date.parse("2026-08-27T05:29:00.000Z"),
      },
      access: { profile_name: "ALTO COMANDO", authorization_version: 7 },
    });
    api.commandCenterFetch.mockResolvedValue({
      dossier: {
        member: { status: "ACTIVE" },
        valid_hours_ms: 19_800_000,
        patrol_statistics: { total: 12 },
        personnel_actions: [{
          id: 41,
          action_type: "PROMOTION",
          reason: "Mérito operacional comprovado",
          created_at: Date.parse("2026-08-20T15:00:00.000Z"),
        }],
        qualifications: [{
          id: 31,
          course_name: "Abordagem Avançada",
          result: "APPROVED",
          recorded_at: Date.parse("2026-08-21T15:00:00.000Z"),
        }],
        punishments: [{
          id: 21,
          punishment_type: "WARNING",
          status: "FULFILLED",
          reason: "Medida disciplinar cumprida",
        }],
        flags: [],
      },
      eligibility: {
        checks: { no_active_punishment: true },
        rank_days: 47,
      },
      identity: { discord_id: 8790 },
    });

    render(await ProfilePage());

    expect(api.commandCenterFetch).toHaveBeenCalledOnce();
    expect(api.commandCenterFetch).toHaveBeenCalledWith("/v1/members/8790");
    expect(screen.getByText("HORAS VÁLIDAS").closest("div")).toHaveTextContent("5h 30m");
    expect(screen.getByText("PATRULHAS").closest("div")).toHaveTextContent("12");
    expect(screen.getByText("TEMPO NA PATENTE").closest("div")).toHaveTextContent("47 dias");

    const career = screen.getByRole("list", { name: "Histórico funcional do militar" });
    expect(within(career).getByText("PROMOTION")).toBeInTheDocument();
    expect(within(career).getByText("Mérito operacional comprovado")).toBeInTheDocument();
    expect(within(career).getByText("20 de ago., 12:00").closest("time")).toHaveAttribute(
      "datetime",
      "2026-08-20T15:00:00.000Z",
    );

    expect(screen.getByRole("region", { name: "Qualificações do militar" }))
      .toHaveTextContent("Abordagem Avançada");
    expect(screen.getByRole("region", { name: "Disciplina do militar" }))
      .toHaveTextContent("Medida disciplinar cumprida");
    expect(screen.queryByRole("button", { name: /movimenta/i })).not.toBeInTheDocument();
  });
});
