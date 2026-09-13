import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  signIn: vi.fn(),
  signOut: vi.fn(),
}));

vi.mock("@/auth", () => ({
  signIn: mocks.signIn,
  signOut: mocks.signOut,
}));

import { loginForRecruitment, loginWithDiscord, logout } from "./actions";

describe("login server actions", () => {
  beforeEach(() => vi.clearAllMocks());

  it("passes only an internal return destination to Auth.js", async () => {
    const formData = new FormData();
    formData.set("returnTo", "/recruitment/20?tab=decision#confirm");

    await loginWithDiscord(formData);

    expect(mocks.signIn).toHaveBeenCalledWith("discord", {
      redirectTo: "/recruitment/20?tab=decision#confirm",
    });
  });

  it("falls back safely when the submitted destination is external or encoded", async () => {
    for (const destination of ["https://example.com", "//example.com", "/%2f%2fexample.com"]) {
      const formData = new FormData();
      formData.set("returnTo", destination);
      await loginWithDiscord(formData);
    }

    expect(mocks.signIn).toHaveBeenCalledTimes(3);
    for (const [, options] of mocks.signIn.mock.calls) {
      expect(options).toEqual({ redirectTo: "/dashboard" });
    }
  });

  it("uses fixed same-origin destinations for recruitment login and logout", async () => {
    await loginForRecruitment();
    await logout();

    expect(mocks.signIn).toHaveBeenCalledWith("discord", { redirectTo: "/recrutamento" });
    expect(mocks.signOut).toHaveBeenCalledWith({ redirectTo: "/login" });
  });
});
