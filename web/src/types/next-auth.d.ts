import "next-auth";
import "next-auth/jwt";

declare module "next-auth" {
  interface Session {
    user: {
      discordId: string;
      accountVerified: boolean;
      sessionIssuedAt: number;
      guildVerified: boolean;
      guildAdministrator: boolean;
      name?: string | null;
      image?: string | null;
    };
  }
}

declare module "next-auth/jwt" {
  interface JWT {
    discordId?: string;
    accountVerified?: boolean;
    sessionIssuedAt?: number;
    guildVerified?: boolean;
    guildAdministrator?: boolean;
  }
}
