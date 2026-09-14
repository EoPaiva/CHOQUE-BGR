import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  poweredByHeader: false,
  productionBrowserSourceMaps: false,
  devIndicators: process.env.PLAYWRIGHT_ADMIN_TEST === "1" ? false : undefined,
  images: {
    remotePatterns: [
      { protocol: "https", hostname: "cdn.discordapp.com", pathname: "/avatars/**" },
      { protocol: "https", hostname: "cdn.discordapp.com", pathname: "/embed/avatars/**" },
    ],
  },
  allowedDevOrigins: ["127.0.0.1"],
  async redirects() {
    return [
      {
        source: "/discord",
        destination: "https://discord.gg/A2gcq6Vcmm",
        permanent: true,
      },
    ];
  },
  turbopack: {
    root: process.cwd(),
  },
};

export default nextConfig;
