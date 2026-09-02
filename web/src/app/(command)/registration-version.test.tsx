import { render } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ fetch: vi.fn(), revalidate: vi.fn() }));
vi.mock("next/cache", () => ({ revalidatePath: mocks.revalidate }));
vi.mock("@/auth", () => ({ signOut: vi.fn() }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: mocks.fetch }));

import { decideInboxItem, decideRegistrationGate } from "./actions";
import RegistrationGatePage from "./registration/page";

function form(values: Record<string, string>) {
  const result = new FormData();
  Object.entries(values).forEach(([key, value]) => result.set(key, value));
  return result;
}

describe("registration review version contract", () => {
  beforeEach(() => { mocks.fetch.mockReset(); mocks.revalidate.mockReset(); });

  it.each(["APPROVE", "DENY", "CORRECT_ID", "LINK_EXISTING"])("sends the displayed version for %s", async (action) => {
    await decideRegistrationGate(form({ registrationId: "10", action, expectedVersion: "7", reason: "Conferido" }));
    expect(JSON.parse(mocks.fetch.mock.calls[0][1].body)).toMatchObject({ action, expected_version: 7 });
  });

  it("refuses an unversioned registration form without sending a decision", async () => {
    await expect(decideRegistrationGate(form({ registrationId: "10", action: "APPROVE", reason: "Conferido" }))).rejects.toThrow();
    expect(mocks.fetch).not.toHaveBeenCalled();
  });

  it.each(["REGISTRATION_GATE", "TRANSFER"])("keeps inbox version scoped to %s", async (itemType) => {
    const values: Record<string, string> = { itemId: "10", itemType, decision: "approve", reason: "Conferido" };
    if (itemType === "REGISTRATION_GATE") values.expectedVersion = "8";
    await decideInboxItem(form(values));
    const payload = JSON.parse(mocks.fetch.mock.calls[0][1].body);
    expect(payload.approved).toBe(true);
    expect(payload.expected_version).toBe(itemType === "REGISTRATION_GATE" ? 8 : undefined);
  });

  it("renders the reviewed version in the Portaria decision form", async () => {
    mocks.fetch.mockResolvedValue({ counts: {}, configuration: {}, classifications: [], findings: [],
      resources: { roles: [], channels: [], categories: [] },
      records: [{ id: 10, version: 7, discord_id: "456", mta_nick: "Militar", bgr_id: "88", status: "REQUIRES_REVIEW" }],
    });
    const view = render(await RegistrationGatePage());
    expect(view.container.querySelector('input[name="expectedVersion"]')).toHaveValue("7");
  });
});
