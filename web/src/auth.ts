import NextAuth, { type NextAuthConfig } from "next-auth";
import Discord from "next-auth/providers/discord";

import { allowedRecruitmentGuildIds } from "@/lib/recruitment-guild";

const discordConfigured = Boolean(
  process.env.AUTH_DISCORD_ID && process.env.AUTH_DISCORD_SECRET,
);

export const authConfig = {
  trustHost: true,
  providers: discordConfigured
    ? [
        Discord({
          clientId: process.env.AUTH_DISCORD_ID!,
          clientSecret: process.env.AUTH_DISCORD_SECRET!,
          authorization: { params: { scope: "identify guilds" } },
          checks: ["pkce", "state"],
        }),
      ]
    : [],
  session: { strategy: "jwt", maxAge: 8 * 60 * 60 },
  pages: { signIn: "/login", error: "/login" },
  callbacks: {
    async jwt({ token, profile, account }) {
      if (profile?.id) token.discordId = profile.id;
      if (account?.access_token) {
        // A completed OAuth callback is the only event that can renew the
        // recent-authentication window accepted by the API. Keep ordinary JWT
        // refreshes from extending it indefinitely.
        token.sessionIssuedAt = Math.floor(Date.now() / 1000);
        token.guildVerified = false;
        token.guildIds = [];
        const guildId = process.env.DEFAULT_GUILD_ID;
        try {
          const response = await fetch("https://discord.com/api/v10/users/@me/guilds", {
            headers: { Authorization: `Bearer ${account.access_token}` },
            cache: "no-store",
            signal: AbortSignal.timeout(8_000),
          });
          if (response.ok) {
            const guilds = await response.json() as { id?: string }[];
            const relevantGuildIds = new Set([
              ...(guildId ? [guildId] : []),
              ...allowedRecruitmentGuildIds(),
            ]);
            token.guildIds = guilds
              .map((guild) => guild.id)
              .filter((id): id is string => Boolean(
                id?.match(/^\d{15,22}$/) && relevantGuildIds.has(id),
              ));
            token.guildVerified = Boolean(guildId && token.guildIds.includes(guildId));
          }
        } catch {
          token.guildVerified = false;
          token.guildIds = [];
        }
      }
      token.sessionIssuedAt ??= token.iat ?? Math.floor(Date.now() / 1000);
      return token;
    },
    session({ session, token }) {
      if (session.user) {
        session.user.discordId = String(token.discordId ?? token.sub ?? "");
        session.user.sessionIssuedAt = Number(token.sessionIssuedAt ?? token.iat ?? 0);
        session.user.guildVerified = token.guildVerified === true;
        session.user.guildIds = Array.isArray(token.guildIds) ? token.guildIds : [];
      }
      return session;
    },
  },
  cookies: {
    sessionToken: {
      name: process.env.NODE_ENV === "production" ? "__Secure-choque.session" : "choque.session",
      options: {
        httpOnly: true,
        sameSite: "lax",
        path: "/",
        secure: process.env.NODE_ENV === "production",
      },
    },
  },
} satisfies NextAuthConfig;

export const { handlers, auth, signIn, signOut } = NextAuth(authConfig);
