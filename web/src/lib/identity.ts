import "server-only";

import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";

import { cookies } from "next/headers";

import { auth } from "@/auth";
import { getRecruitmentGuildId } from "@/lib/recruitment-guild";

const RECRUITMENT_GUEST_COOKIE = "choque.recruitment";
const RECRUITMENT_GUEST_MAX_AGE_SECONDS = 30 * 24 * 60 * 60;
const RECRUITMENT_GUEST_CLOCK_SKEW_SECONDS = 5 * 60;

export type CandidateIdentity = {
  discordId: string;
  sessionIssuedAt: number;
  guildVerified: boolean;
  username: string;
  globalName: string | null;
  avatar: string | null;
};

function guestSecret() {
  const value = process.env.RECRUITMENT_TOKEN_SECRET ?? process.env.COMMAND_CENTER_INTERNAL_SECRET;
  if (!value || value.length < 32) throw new Error("Segredo do recrutamento não configurado.");
  return value;
}

function signGuest(payload: string) {
  return createHmac("sha256", guestSecret()).update(payload).digest("base64url");
}

function anonymousDiscordId() {
  // Keep the surrogate within Number's exact integer range while retaining
  // the Discord snowflake shape required by the existing core contract.
  return (1_000_000_000_000_000 + randomBytes(6).readUIntBE(0, 6)).toString();
}

export async function setRecruitmentGuestIdentity(): Promise<CandidateIdentity> {
  const sessionIssuedAt = Math.floor(Date.now() / 1000);
  const discordId = anonymousDiscordId();
  const username = `candidato-anonimo-${randomBytes(4).toString("hex")}`;
  const payload = Buffer.from(
    JSON.stringify({ kind: "ANONYMOUS", discordId, username, issuedAt: sessionIssuedAt }),
  ).toString("base64url");
  (await cookies()).set(RECRUITMENT_GUEST_COOKIE, `${payload}.${signGuest(payload)}`, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: RECRUITMENT_GUEST_MAX_AGE_SECONDS,
    priority: "high",
  });
  return {
    discordId,
    sessionIssuedAt,
    guildVerified: false,
    username,
    globalName: null,
    avatar: null,
  };
}

export async function getRecruitmentGuestIdentity(): Promise<CandidateIdentity | null> {
  const raw = (await cookies()).get(RECRUITMENT_GUEST_COOKIE)?.value;
  if (!raw) return null;
  const [payload, signature] = raw.split(".");
  if (!payload || !signature) return null;
  const expected = signGuest(payload);
  const left = Buffer.from(signature);
  const right = Buffer.from(expected);
  if (left.length !== right.length || !timingSafeEqual(left, right)) return null;
  try {
    const value = JSON.parse(Buffer.from(payload, "base64url").toString("utf8")) as { kind?: string; discordId?: string; username?: string; issuedAt?: number };
    const now = Math.floor(Date.now() / 1000);
    const issuedAt = Number(value.issuedAt);
    if (
      value.kind !== "ANONYMOUS"
      || !value.discordId?.match(/^\d{15,22}$/)
      || !value.username?.startsWith("candidato-anonimo-")
      || !Number.isSafeInteger(issuedAt)
      || issuedAt > now + RECRUITMENT_GUEST_CLOCK_SKEW_SECONDS
      || now - issuedAt > RECRUITMENT_GUEST_MAX_AGE_SECONDS
    ) return null;
    return { discordId: value.discordId, sessionIssuedAt: issuedAt, guildVerified: false, username: String(value.username || `discord-${value.discordId}`).slice(0, 100), globalName: null, avatar: null };
  } catch { return null; }
}

export async function getDiscordIdentity(): Promise<string | null> {
  const session = await auth();
  if (session?.user.discordId) return session.user.discordId;
  if (process.env.NODE_ENV !== "production" && process.env.WEB_DEV_DISCORD_ID) {
    return process.env.WEB_DEV_DISCORD_ID;
  }
  return null;
}

export async function getDiscordSessionIdentity(targetGuildId?: string): Promise<{
  discordId: string;
  sessionIssuedAt: number;
  guildVerified: boolean;
  username: string;
  globalName: string | null;
  avatar: string | null;
} | null> {
  const session = await auth();
  if (session?.user.discordId) {
    const guildVerified = targetGuildId
      ? Array.isArray(session.user.guildIds) && session.user.guildIds.includes(targetGuildId)
      : session.user.guildVerified;
    return {
      discordId: session.user.discordId,
      sessionIssuedAt: session.user.sessionIssuedAt,
      guildVerified,
      username: session.user.name ?? `discord-${session.user.discordId}`,
      globalName: session.user.name ?? null,
      avatar: session.user.image ?? null,
    };
  }
  if (process.env.NODE_ENV !== "production" && process.env.WEB_DEV_DISCORD_ID) {
    return {
      discordId: process.env.WEB_DEV_DISCORD_ID,
      sessionIssuedAt: Math.floor(Date.now() / 1000),
      guildVerified: true,
      username: process.env.WEB_DEV_DISCORD_USERNAME ?? "Candidato de desenvolvimento",
      globalName: process.env.WEB_DEV_DISCORD_USERNAME ?? null,
      avatar: null,
    };
  }
  return null;
}

export async function getRecruitmentCandidateIdentity(): Promise<CandidateIdentity | null> {
  return (await getRecruitmentGuestIdentity()) ?? getRecruitmentDiscordSessionIdentity();
}

export async function getRecruitmentDiscordSessionIdentity(): Promise<CandidateIdentity | null> {
  return getDiscordSessionIdentity(await getRecruitmentGuildId());
}

export function authConfigurationReady(): boolean {
  return Boolean(process.env.AUTH_DISCORD_ID && process.env.AUTH_DISCORD_SECRET);
}
