import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  commandCenterFetch: vi.fn(),
  revalidatePath: vi.fn(),
  signOut: vi.fn(),
}));

vi.mock("next/cache", () => ({ revalidatePath: mocks.revalidatePath }));
vi.mock("@/auth", () => ({ signOut: mocks.signOut }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: mocks.commandCenterFetch }));

import {
  changeRank,
  configureVoiceChannel,
  revokeSecuritySessions,
  updateChannelSetting,
  updateRankSetting,
  updateRegistrationGateConfiguration,
  updateTicketConfiguration,
} from "./actions";

const snowflake = "1146622065110171665";

function form(entries: Record<string, string>): FormData {
  const data = new FormData();
  for (const [key, value] of Object.entries(entries)) data.set(key, value);
  return data;
}

describe("command server actions", () => {
  beforeEach(() => {
    mocks.commandCenterFetch.mockReset();
    mocks.revalidatePath.mockReset();
    mocks.signOut.mockReset();
  });

  it("keeps a member Discord snowflake exact while changing rank", async () => {
    await changeRank(form({
      discordId: snowflake,
      targetRankId: "12",
      action: "PROMOTION",
      reason: "Determinação do Comando",
      confirmation: "CONFIRMAR",
    }));

    expect(mocks.commandCenterFetch).toHaveBeenCalledWith(
      `/v1/members/${snowflake}/rank`,
      expect.objectContaining({ method: "POST" }),
    );
    expect(mocks.revalidatePath).toHaveBeenCalledWith(`/members/${snowflake}`);
  });

  it("keeps channel registry snowflakes exact", async () => {
    await updateChannelSetting(form({ key: "audit_channel_id", resourceId: snowflake }));
    expect(mocks.commandCenterFetch).toHaveBeenCalledWith(
      "/v1/settings/channel",
      expect.objectContaining({
        body: JSON.stringify({ key: "audit_channel_id", resource_id: snowflake }),
      }),
    );

    mocks.commandCenterFetch.mockClear();
    await configureVoiceChannel(form({
      operation: "upsert",
      channelId: snowflake,
      label: "Sala operacional",
      countsTowardPatrol: "true",
    }));
    expect(mocks.commandCenterFetch).toHaveBeenCalledWith(
      "/v1/settings/voice-channels",
      expect.objectContaining({
        body: JSON.stringify({
          channel_id: snowflake,
          label: "Sala operacional",
          counts_toward_patrol_minimum: true,
        }),
      }),
    );
  });

  it("keeps role and session Discord snowflakes exact in JSON bodies", async () => {
    await updateRankSetting(form({
      rankId: "12",
      name: "Coronel",
      prefix: "CEL",
      level: "90",
      discordRoleId: snowflake,
      rbacProfile: "ALTO_COMANDO",
      active: "true",
    }));
    expect(mocks.commandCenterFetch).toHaveBeenCalledWith(
      "/v1/settings/ranks/12",
      expect.objectContaining({
        body: expect.stringContaining(`\"discord_role_id\":\"${snowflake}\"`),
      }),
    );

    mocks.commandCenterFetch.mockClear();
    await revokeSecuritySessions(form({
      discordId: snowflake,
      reason: "Revogação administrativa autorizada.",
      confirmation: "REVOGAR USUARIO",
    }));
    expect(mocks.commandCenterFetch).toHaveBeenCalledWith(
      "/v1/security/sessions/revoke",
      expect.objectContaining({
        body: JSON.stringify({
          discord_id: snowflake,
          reason: "Revogação administrativa autorizada.",
          confirmation: "REVOGAR USUARIO",
        }),
      }),
    );
  });

  it("keeps registration and ticket resource snowflakes exact", async () => {
    await updateRegistrationGateConfiguration(form({
      key: "registration_bypass_role_ids",
      value: `${snowflake},1146622062895579186`,
      valueType: "id_list",
    }));
    expect(mocks.commandCenterFetch).toHaveBeenCalledWith(
      "/v1/registration-gate/configuration",
      expect.objectContaining({
        body: JSON.stringify({
          registration_bypass_role_ids: [snowflake, "1146622062895579186"],
        }),
      }),
    );

    mocks.commandCenterFetch.mockClear();
    await updateTicketConfiguration(form({
      key: "ticket_transcript_channel_id",
      value: snowflake,
    }));
    expect(mocks.commandCenterFetch).toHaveBeenCalledWith(
      "/v1/tickets/configuration",
      expect.objectContaining({
        body: JSON.stringify({ ticket_transcript_channel_id: snowflake }),
      }),
    );
  });
});
