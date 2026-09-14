import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  authReady: vi.fn(),
  discordIdentity: vi.fn(),
  redirect: vi.fn((location: string) => {
    throw new Error(`REDIRECT:${location}`);
  }),
}));

vi.mock("next/navigation", () => ({ redirect: mocks.redirect }));
vi.mock("@/lib/identity", () => ({
  authConfigurationReady: mocks.authReady,
  getDiscordIdentity: mocks.discordIdentity,
}));
vi.mock("./actions", () => ({ loginWithDiscord: vi.fn() }));

import LoginPage from "./page";

describe("login page", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.authReady.mockReturnValue(true);
    mocks.discordIdentity.mockResolvedValue(null);
  });

  it("shows the explicit renewal flow even while an old session still exists", async () => {
    mocks.discordIdentity.mockResolvedValue("123456789012345678");

    render(await LoginPage({
      searchParams: Promise.resolve({ reauth: "1", returnTo: "/recruitment/20" }),
    } as never));

    expect(screen.getByRole("heading", { name: "Renovar identificação" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Renovar com Discord/i })).toBeInTheDocument();
    expect(screen.getByDisplayValue("/recruitment/20")).toHaveAttribute("name", "returnTo");
    expect(mocks.redirect).not.toHaveBeenCalled();
  });

  it("redirects a valid existing session only to a sanitized destination", async () => {
    mocks.discordIdentity.mockResolvedValue("123456789012345678");

    await expect(LoginPage({
      searchParams: Promise.resolve({ returnTo: "https://example.com" }),
    } as never)).rejects.toThrow("REDIRECT:/dashboard");
    expect(mocks.redirect).toHaveBeenCalledWith("/dashboard");
  });
});
