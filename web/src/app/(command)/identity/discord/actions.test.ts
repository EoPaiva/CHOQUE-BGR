import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  commandCenterFetch: vi.fn(),
  revalidatePath: vi.fn(),
  redirect: vi.fn(),
}));

vi.mock("next/cache", () => ({ revalidatePath: mocks.revalidatePath }));
vi.mock("next/navigation", () => ({ redirect: mocks.redirect }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: mocks.commandCenterFetch }));

import { syncDiscordIdentity, upsertDiscordRoleMapping } from "./actions";

const snowflake = "1146622065110171665";

function form(entries: Record<string, string>): FormData {
  const data = new FormData();
  for (const [key, value] of Object.entries(entries)) data.set(key, value);
  return data;
}

describe("Discord identity actions", () => {
  beforeEach(() => {
    mocks.commandCenterFetch.mockReset();
    mocks.revalidatePath.mockReset();
    mocks.redirect.mockReset();
  });

  it("keeps Discord role and member snowflakes exact", async () => {
    await upsertDiscordRoleMapping(form({
      discordRoleId: snowflake,
      mappingType: "COSMETIC",
      internalCode: "APOIADOR",
      displayName: "Apoiador",
      priority: "1",
      rankId: "",
      positionId: "",
      accessProfileId: "",
      isPrimaryPositionCandidate: "false",
      enabled: "true",
    }));
    expect(mocks.commandCenterFetch).toHaveBeenCalledWith(
      "/v1/discord/role-mappings",
      expect.objectContaining({
        body: expect.stringContaining(`\"discord_role_id\":\"${snowflake}\"`),
      }),
    );

    mocks.commandCenterFetch.mockClear();
    await syncDiscordIdentity(form({ discordId: snowflake }));
    expect(mocks.commandCenterFetch).toHaveBeenCalledWith(
      `/v1/discord/identity/sync/${snowflake}`,
      { method: "POST" },
    );
    expect(mocks.revalidatePath).toHaveBeenCalledWith(`/members/${snowflake}`);
  });
});
