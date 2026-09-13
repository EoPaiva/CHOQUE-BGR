import { describe, expect, it } from "vitest";

import {
  buildLoginUrl,
  resolveLoginDestination,
  safeLoginReturnTo,
} from "./login-return";

describe("login return destination", () => {
  it("preserves the official candidacy destination", () => {
    expect(resolveLoginDestination({ returnTo: "/candidatura-oficial" })).toBe(
      "/candidatura-oficial",
    );
  });

  it("accepts the legacy callback parameter during the transition", () => {
    expect(resolveLoginDestination({ callbackUrl: "/candidatura-oficial" })).toBe(
      "/candidatura-oficial",
    );
  });

  it("preserves the Upamentos destination", () => {
    expect(resolveLoginDestination({ returnTo: "/officer-candidacies" })).toBe(
      "/officer-candidacies",
    );
  });

  it("rejects external and protocol-relative redirects", () => {
    expect(safeLoginReturnTo("https://example.com", "/dashboard")).toBe("/dashboard");
    expect(safeLoginReturnTo("//example.com", "/dashboard")).toBe("/dashboard");
    expect(safeLoginReturnTo("/\\example.com", "/dashboard")).toBe("/dashboard");
    expect(safeLoginReturnTo("/%2f%2fexample.com", "/dashboard")).toBe("/dashboard");
    expect(safeLoginReturnTo("/%5c%5cexample.com", "/dashboard")).toBe("/dashboard");
    expect(safeLoginReturnTo("/dashboard%0d%0aLocation:example.com", "/dashboard")).toBe(
      "/dashboard",
    );
    expect(safeLoginReturnTo("/%E0%A4%A", "/dashboard")).toBe("/dashboard");
  });

  it("preserves a same-origin path with query and fragment", () => {
    expect(safeLoginReturnTo("/recruitment/20?tab=decision#confirm", "/dashboard")).toBe(
      "/recruitment/20?tab=decision#confirm",
    );
  });

  it("starts OAuth on the configured canonical authentication host", () => {
    expect(
      buildLoginUrl(
        "/officer-candidacies",
        "https://web-plum-tau-82.vercel.app",
      ),
    ).toBe(
      "https://web-plum-tau-82.vercel.app/login?returnTo=%2Fofficer-candidacies",
    );
  });

  it("uses a local login path when no canonical host is configured", () => {
    expect(buildLoginUrl("/candidatura-oficial", undefined)).toBe(
      "/login?returnTo=%2Fcandidatura-oficial",
    );
  });
});
