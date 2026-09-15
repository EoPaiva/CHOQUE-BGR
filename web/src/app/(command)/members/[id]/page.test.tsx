import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ fetch: vi.fn() }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: api.fetch }));
vi.mock("../../actions", () => ({ changeRank: vi.fn() }));

import MemberPage from "./page";

describe("progressive member dossier", () => {
  afterEach(() => vi.clearAllMocks());

  it("renders lossless identity and collapsible factual history", async () => {
    api.fetch.mockResolvedValue({
      identity: { discord_id: "700000000000000001", identity_sync_status: "SYNCED", discord_present: true, functions: [] },
      dossier: {
        member: { discord_id: "700000000000000001", character_id: "42", mta_nick: "Militar Alfa", rank_name: "Sargento", status: "ACTIVE", joined_at: 1_690_000_000_000, last_activity_at: 1_700_000_000_000, rank_sync_status: "SYNCED" },
        valid_hours_ms: 3_600_000,
        patrol_statistics: { total: 3 },
        personnel_actions: [{ id: 1, action_type: "PROMOTION_APPROVED", reason: "Mérito", created_at: 1_700_000_000_000 }],
        punishments: [{ id: 2, punishment_type: "WARNING", status: "ACTIVE", reason: "Orientação" }],
        flags: [],
        absences: [],
        qualifications: [{ course_name: "Abordagem", result: "APPROVED", recorded_at: 1_700_000_000_000 }],
      },
      eligibility: { checks: { valid_hours: true }, next_rank: null, rank_days: 30, valid_hours_ms: 3_600_000, missing_courses: [], eligible_for_human_review: true },
    });

    render(await MemberPage({ params: Promise.resolve({ id: "700000000000000001" }) }));

    expect(api.fetch).toHaveBeenCalledWith("/v1/members/700000000000000001");
    expect(screen.getByText("700000000000000001")).toBeInTheDocument();
    const career = screen.getByText("Carreira").closest("details");
    const qualifications = screen.getByText("Qualificações").closest("details");
    const discipline = screen.getByText("Disciplina e integridade").closest("details");
    expect(career).toHaveAttribute("open");
    expect(qualifications).not.toHaveAttribute("open");
    expect(discipline).not.toHaveAttribute("open");
    expect(career?.querySelector("time")).toHaveAttribute("dateTime", "2023-11-14T22:13:20.000Z");
  });
});
