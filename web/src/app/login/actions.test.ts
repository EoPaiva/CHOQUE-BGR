import { beforeEach, describe, expect, it, vi } from "vitest";

const { signIn } = vi.hoisted(() => ({
  signIn: vi.fn(async () => undefined),
}));

vi.mock("@/auth", () => ({
  signIn,
  signOut: vi.fn(async () => undefined),
}));

import { loginForRecruitment } from "./actions";

describe("recruitment OAuth continuation", () => {
  beforeEach(() => signIn.mockClear());

  it("returns a new OAuth session directly to the private candidacy page", async () => {
    const formData = new FormData();
    formData.set("returnTo", "/minha-candidatura");

    await loginForRecruitment(formData);

    expect(signIn).toHaveBeenCalledWith("discord", {
      redirectTo: "/minha-candidatura",
    });
  });

  it("rejects an external continuation target", async () => {
    const formData = new FormData();
    formData.set("returnTo", "https://example.com/steal-session");

    await loginForRecruitment(formData);

    expect(signIn).toHaveBeenCalledWith("discord", {
      redirectTo: "/recrutamento",
    });
  });
});
