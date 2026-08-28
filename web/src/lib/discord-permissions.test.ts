import { describe, expect, it } from "vitest";

import { hasDiscordAdministratorPermission } from "./discord-permissions";

describe("hasDiscordAdministratorPermission", () => {
  it.each([
    { permissions: "8" },
    { permissions: "9" },
    { permissions_new: "8" },
    { owner: true },
  ])("accepts effective administrator permission %#", (guild) => {
    expect(hasDiscordAdministratorPermission(guild)).toBe(true);
  });

  it.each([
    { permissions: "0" },
    { permissions: "4" },
    { permissions: "not-a-bitfield" },
    { permissions_new: "0" },
    {},
  ])("rejects non-administrator permission %#", (guild) => {
    expect(hasDiscordAdministratorPermission(guild)).toBe(false);
  });
});
