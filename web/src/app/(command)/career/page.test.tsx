import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ commandCenterFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ commandCenterFetch: api.commandCenterFetch }));

import CareerPage from "./page";

describe("career command surface", () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("renders factual progression and a named movement timeline", async () => {
    api.commandCenterFetch.mockResolvedValue({
      generated_at: 1_700_000_000_000,
      members: [{
        active_warnings: 0,
        character_id: "10",
        discord_id: "9007199254740993",
        last_activity_at: 1_700_000_000_000,
        merit_count: 2,
        mta_nick: "Sentinela",
        negative_merit_weight: 0,
        patrols: 4,
        positive_merit_weight: 3,
        progression_next_rank_name: "Cabo",
        progression_target_ms: 7_200_000,
        rank_name: "Soldado",
        rank_prefix: "SD",
        rank_since: 1_700_000_000_000,
        status: "ACTIVE",
        valid_hours_ms: 3_600_000,
      }],
      movements: [{
        action_type: "PROMOTION",
        created_at: 1_700_000_000_000,
        discord_id: "9007199254740993",
        from_rank_name: "Recruta",
        id: "P-1",
        mta_nick: "Sentinela",
        reason: "Tempo de serviço",
        to_rank_name: "Soldado",
      }],
      officer_applications: { SUBMITTED: 1 },
    });

    render(await CareerPage());

    expect(api.commandCenterFetch).toHaveBeenCalledWith("/v1/career");
    expect(screen.getByRole("progressbar", { name: "Progresso de Sentinela" })).toHaveAttribute("value", "50");
    const movements = screen.getByRole("list", { name: "Movimentações recentes" });
    expect(within(movements).getByText("PROMOTION")).toBeInTheDocument();
    expect(within(movements).getByText(/Recruta.*Soldado/)).toBeInTheDocument();
    expect(within(movements).getByText("14 de nov., 19:13").closest("time")).toHaveAttribute("dateTime", "2023-11-14T22:13:20.000Z");
    expect(screen.getByRole("link", { name: "Analisar dossiê" })).toHaveAttribute(
      "href",
      "/members/9007199254740993",
    );
  });

  it.each([
    [7_164_000, 7_200_000, "99"],
    [7_200_000, 7_200_000, "100"],
    [9_000_000, 7_200_000, "100"],
    [-1, 7_200_000, "0"],
    [3_600_000, null, null],
    [null, 7_200_000, null],
    [3_600_000, 0, null],
  ])("handles hours %s and target %s without premature completion", async (hours, target, expected) => {
    api.commandCenterFetch.mockResolvedValue({
      members: [{ discord_id: "9007199254740993", mta_nick: "Sentinela", progression_next_rank_name: "Cabo", progression_target_ms: target, valid_hours_ms: hours }],
      movements: [], officer_applications: {},
    });
    render(await CareerPage());
    if (expected === null) {
      expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
      expect(screen.getByText("Progresso indisponível")).toBeInTheDocument();
    } else {
      expect(screen.getByRole("progressbar")).toHaveAttribute("value", expected);
    }
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});
