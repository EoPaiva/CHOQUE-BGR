import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const publicFetch = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ recruitmentPublicFetch: publicFetch }));

import Home from "./page";

describe("public CHOQUE home", () => {
  beforeEach(() => {
    window.history.replaceState(null, "", "/");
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
    expect(screen.getByRole("button", { name: /saiba mais sobre o processo/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /conhecer o processo/i })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "ENTRAR" })).toHaveAttribute("href", "/login");
    expect(publicFetch).toHaveBeenCalledWith("/v1/public/landing");
  });

  it("switches screens through buttons without stacking sections and keeps an addressable history", async () => {
    render(await Home());
    fireEvent.click(screen.getByRole("button", { name: "PROCESSO" }));
    expect(screen.getByRole("heading", { name: /Do primeiro contato à decisão final/i })).toBeVisible();
    expect(screen.queryByRole("heading", { name: "CHOQUE", level: 1 })).not.toBeInTheDocument();
    expect(window.location.hash).toBe("#processo");
    fireEvent.click(screen.getByRole("button", { name: /03AVALIAÇÃO/ }));
    expect(screen.getByText(/Responda às questões oficiais/)).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "CONTATO" }));
    expect(screen.getByRole("link", { name: /discord oficial/i })).toHaveAttribute("href", "https://choquebgr.online/discord");
    expect(screen.getByRole("link", { name: /central de comando/i })).toHaveAttribute("href", "/login");
    await waitFor(() => expect(screen.getByRole("heading", { name: /Fale com a CHOQUE/i })).toHaveFocus());
  });

  it("does not fabricate metrics when the API is unavailable", async () => {
    publicFetch.mockRejectedValue(new Error("offline"));
    render(await Home());
    expect(screen.getAllByText("—")).toHaveLength(4);
  });
});
