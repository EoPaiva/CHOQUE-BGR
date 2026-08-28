import { defineConfig, devices } from "@playwright/test";

const externalBaseURL = process.env.PLAYWRIGHT_BASE_URL?.replace(/\/$/, "");
const e2eActorId = "4242001";
const e2eGuildId = "4242";
const e2eInternalSecret = "playwright-local-internal-secret-not-for-production";
const recruitmentGuildId = "1541908574463070311";

export default defineConfig({
  testDir: "./e2e",
  outputDir: "./test-results",
  reporter: [["list"]],
  use: {
    baseURL: externalBaseURL ?? "http://127.0.0.1:3000",
    trace: "retain-on-failure",
  },
  webServer: externalBaseURL ? undefined : [
    {
      command: "node e2e/fixtures/command-center-api.mjs",
      url: "http://127.0.0.1:3011/__fixture/health",
      reuseExistingServer: false,
      timeout: 30_000,
      env: {
        CHOQUE_E2E_ACTOR_ID: e2eActorId,
        CHOQUE_E2E_ALLOWED_GUILDS: `${e2eGuildId},${recruitmentGuildId}`,
        CHOQUE_E2E_FIXTURE: "signed-local-v1",
        CHOQUE_E2E_FIXTURE_PORT: "3011",
        COMMAND_CENTER_INTERNAL_SECRET: e2eInternalSecret,
      },
    },
    {
      // Opt in only when this exact local E2E build has already passed compilation.
      command: process.env.CHOQUE_E2E_REUSE_BUILD === "1"
        ? "npm start -- --hostname 127.0.0.1"
        : "npm run build && npm start -- --hostname 127.0.0.1",
      url: "http://127.0.0.1:3000/login",
      reuseExistingServer: false,
      timeout: 180_000,
      env: {
        CHOQUE_NEXT_DIST_DIR: process.env.CHOQUE_NEXT_DIST_DIR || ".next/analytics-e2e",
        AUTH_DISCORD_ID: "",
        AUTH_DISCORD_SECRET: "",
        AUTH_SECRET: "playwright-local-secret-not-for-production",
        AUTH_URL: "http://127.0.0.1:3000",
        COMMAND_CENTER_API_URL: "http://127.0.0.1:3011",
        COMMAND_CENTER_INTERNAL_SECRET: e2eInternalSecret,
        DEFAULT_GUILD_ID: e2eGuildId,
        VERCEL: "",
        VERCEL_URL: "",
      },
    },
  ],
  projects: [
    { name: "desktop-chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile-chromium", use: { ...devices["Pixel 7"] } },
    { name: "desktop-firefox", use: { ...devices["Desktop Firefox"] } },
  ],
});
