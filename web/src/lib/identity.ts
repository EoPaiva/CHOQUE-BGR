import "server-only";

import { auth } from "@/auth";

export type CandidateIdentity = {
  discordId: string;
  accountVerified: true;
  sessionIssuedAt: number;
  guildVerified: boolean;
  guildAdministrator: boolean;
  username: string;
  globalName: string | null;
  avatar: string | null;
};

export async function getDiscordIdentity(): Promise<string | null> {
  const session = await auth();
  if (session?.user.discordId && session.user.accountVerified) return session.user.discordId;
  if (process.env.NODE_ENV !== "production" && process.env.WEB_DEV_DISCORD_ID) {
    return process.env.WEB_DEV_DISCORD_ID;
  }
  return null;
}

export async function getDiscordSessionIdentity(
  allowDevelopmentOverride = true,
): Promise<{
  discordId: string;
  accountVerified: true;
  sessionIssuedAt: number;
  guildVerified: boolean;
  guildAdministrator: boolean;
  username: string;
  globalName: string | null;
  avatar: string | null;
} | null> {
  const session = await auth();
  if (session?.user.discordId && session.user.accountVerified) {
    return {
      discordId: session.user.discordId,
      accountVerified: true,
      sessionIssuedAt: session.user.sessionIssuedAt,
      guildVerified: session.user.guildVerified,
      guildAdministrator: session.user.guildAdministrator,
      username: session.user.name ?? `discord-${session.user.discordId}`,
      globalName: session.user.name ?? null,
      avatar: session.user.image ?? null,
    };
  }
  if (
    allowDevelopmentOverride &&
    process.env.NODE_ENV !== "production" &&
    process.env.WEB_DEV_DISCORD_ID
  ) {
    return {
      discordId: process.env.WEB_DEV_DISCORD_ID,
      accountVerified: true,
      sessionIssuedAt: Math.floor(Date.now() / 1000),
      guildVerified: true,
      guildAdministrator: false,
      username: process.env.WEB_DEV_DISCORD_USERNAME ?? "Candidato de desenvolvimento",
      globalName: process.env.WEB_DEV_DISCORD_USERNAME ?? null,
      avatar: null,
    };
  }
  return null;
}

export async function getRecruitmentCandidateIdentity(): Promise<CandidateIdentity | null> {
  return getDiscordSessionIdentity(false);
}

export function authConfigurationReady(): boolean {
  return Boolean(process.env.AUTH_DISCORD_ID && process.env.AUTH_DISCORD_SECRET);
}
