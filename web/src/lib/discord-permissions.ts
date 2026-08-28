export type DiscordGuildPermissionValue = string | number | bigint | null | undefined;

type DiscordGuildLike = {
  owner?: unknown;
  permissions?: DiscordGuildPermissionValue;
  permissions_new?: DiscordGuildPermissionValue;
};

function hasAdministratorBit(value: DiscordGuildPermissionValue): boolean {
  if (value == null) return false;
  try {
    const bitfield = typeof value === "bigint" ? value : BigInt(String(value).trim());
    return (bitfield & BigInt(8)) === BigInt(8);
  } catch {
    return false;
  }
}

/** Discord returns effective guild permissions as a decimal bitfield. */
export function hasDiscordAdministratorPermission(guild: DiscordGuildLike): boolean {
  return guild.owner === true
    || hasAdministratorBit(guild.permissions)
    || hasAdministratorBit(guild.permissions_new);
}
