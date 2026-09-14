import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const publicFetch = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ recruitmentPublicFetch: publicFetch }));

import Home from "./page";

describe("public CHOQUE home", () => {
  beforeEach(() => {
    publicFetch.mockReset();
    publicFetch.mockResolvedValue({ total_valid_hours_ms: 45_000_000, active_members: 142, new_members_30d: 18, completed_courses: 84 });
  });

  it("uses the UXLAB composition with factual aggregates and real routes", async () => {
    render(await Home());
    expect(screen.getByRole("heading", { name: "CHOQUE", level: 1 })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /três operadores da choque/i })).toHaveAttribute(
      "src",
      expect.stringContaining("choque-hero-operators.png"),
    );
    expect(screen.getByText("12h")).toBeInTheDocument();
    expect(screen.getByText("142")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /iniciar candidatura/i })).toHaveAttribute("href", "/recrutamento");
    expect(screen.getByRole("link", { name: /central de comando/i })).toHaveAttribute("href", "/login");
    expect(screen.getByRole("link", { name: /discord oficial/i })).toHaveAttribute("href", "https://choquebgr.online/discord");
    expect(publicFetch).toHaveBeenCalledWith("/v1/public/landing");
  });

  it("does not fabricate metrics when the API is unavailable", async () => {
    publicFetch.mockRejectedValue(new Error("offline"));
    render(await Home());
    expect(screen.getByText("INDICADORES TEMPORARIAMENTE INDISPONÍVEIS")).toBeInTheDocument();
    expect(screen.getAllByText("—")).toHaveLength(4);
  });
});
