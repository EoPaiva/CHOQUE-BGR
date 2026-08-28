import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ commandCenterFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ commandCenterFetch: api.commandCenterFetch }));
vi.mock("../../actions", () => ({ changeRank: vi.fn() }));

import MemberPage from "./page";

const dossier = {
  member: {
    avatar_url: "https://example.invalid/avatar.png",
    character_id: "BGR-0001",
    discord_id: 8790,
    discord_roles_hash: "internal-role-hash",
    identity_sync_error: "internal-sync-error",
    joined_at: Date.parse("2025-02-10T15:00:00.000Z"),
    last_activity_at: null,
    mta_nick: "Sentinela",
    notes: "internal member note",
    rank_name: "Capitão",
    rank_sync_status: "SYNCED",
    status: "ACTIVE",
    unit: null,
  },
  patrol_statistics: { total: 12 },
  personnel_actions: [{
    action_type: "PROMOTION",
    created_at: Date.parse("2026-08-20T15:00:00.000Z"),
    id: 41,
    reason: "Mérito operacional comprovado",
  }],
  punishments: [],
  absences: [],
  qualifications: [{
    course_name: "Abordagem Avançada",
    id: 31,
    recorded_at: Date.parse("2026-08-21T15:00:00.000Z"),
    result: "APPROVED",
  }],
  flags: [],
  valid_hours_ms: 19_800_000,
};

describe("member dossier progressive disclosure", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("groups factual dossier areas in accessible collapsible sections", async () => {
    api.commandCenterFetch.mockResolvedValue({
      dossier,
      eligibility: {
        checks: { no_active_punishment: true },
        eligible_for_human_review: false,
        missing_courses: [],
        next_rank: null,
        rank_days: 47,
        valid_hours_ms: 19_800_000,
      },
      identity: {
        access_profile: { name: "Alto Comando" },
        authorization_version: 7,
        discord_present: true,
        discord_synced_at: null,
        functions: [],
        identity_sync_status: "SYNCED",
        primary_position: { name: "Comando" },
      },
    });

    const view = render(await MemberPage({ params: Promise.resolve({ id: "8790" }) }));

    expect(api.commandCenterFetch).toHaveBeenCalledWith("/v1/members/8790");
    const titles = [
      "Identificação",
      "Identidade funcional Discord",
      "Carreira",
      "Qualificações",
      "Disciplina e integridade",
      "Elegibilidade",
    ];
    for (const title of titles) {
      const heading = screen.getByRole("heading", { level: 2, name: title });
      const summary = heading.closest("summary");
      expect(summary).toBeInTheDocument();
      expect(summary?.querySelector(".dossier-disclosure-icon")).toBeInTheDocument();
    }
    expect(view.container.querySelectorAll("details.dossier-disclosure")).toHaveLength(titles.length);

    const identification = screen.getByRole("heading", { level: 2, name: "Identificação" }).closest("details");
    expect(identification).toHaveAttribute("open");
    fireEvent.click(identification?.querySelector("summary") as HTMLElement);
    expect(identification).not.toHaveAttribute("open");
    fireEvent.click(identification?.querySelector("summary") as HTMLElement);
    expect(identification).toHaveAttribute("open");
    expect(identification).toHaveTextContent("BGR-0001");
    expect(within(identification as HTMLElement).getAllByText("—").length).toBeGreaterThan(0);
    expect(view.container).not.toHaveTextContent("internal member note");
    expect(view.container).not.toHaveTextContent("internal-sync-error");
    expect(view.container).not.toHaveTextContent("internal-role-hash");
    expect(view.container).not.toHaveTextContent("avatar.png");
    expect(screen.queryByRole("button", { name: /registrar e sincronizar/i })).not.toBeInTheDocument();
  });
});
