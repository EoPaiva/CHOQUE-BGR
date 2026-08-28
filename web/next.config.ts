import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Isolate local E2E builds from a developer's running Next.js output.
  distDir: process.env.CHOQUE_NEXT_DIST_DIR || ".next",
  poweredByHeader: false,
  productionBrowserSourceMaps: false,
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
