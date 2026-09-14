import { z } from "zod";

/** Discord snowflakes exceed Number.MAX_SAFE_INTEGER and must stay as text in JavaScript. */
export const discordSnowflakeSchema = z.string().trim().regex(
  /^\d{15,22}$/,
  "Informe um ID Discord válido.",
);

export const optionalDiscordSnowflakeSchema = z.union([
  z.literal(""),
  discordSnowflakeSchema,
]).optional();

export function optionalSnowflake(value: string | undefined): string | null {
  return value ? discordSnowflakeSchema.parse(value) : null;
}

export function snowflakeList(value: string): string[] {
  return value.trim()
    ? value.split(",").map((item) => discordSnowflakeSchema.parse(item.trim()))
    : [];
}
