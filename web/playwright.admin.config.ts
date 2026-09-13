import { defineConfig, devices } from "@playwright/test";

const webPort = 3200;
const apiPort = 3201;

export default defineConfig({
  testDir: "./e2e",
  testMatch: "admin-visual.spec.ts",
  outputDir: "./test-results/admin",
  reporter: [["list"]],
  workers: 1,
  use: {
    baseURL: `http://127.0.0.1:${webPort}`,
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: "node e2e/mock-command-center.mjs",
      url: `http://127.0.0.1:${apiPort}/__test__/health`,
      reuseExistingServer: false,
      timeout: 30_000,
      env: { MOCK_COMMAND_CENTER_PORT: String(apiPort) },
    },
    {
      command: `npm run dev -- --hostname 127.0.0.1 --port ${webPort}`,
      url: `http://127.0.0.1:${webPort}/registration`,
      reuseExistingServer: false,
      timeout: 180_000,
      env: {
        AUTH_DISCORD_ID: "",
        AUTH_DISCORD_SECRET: "",
        AUTH_SECRET: "playwright-local-secret-not-for-production",
        AUTH_URL: `http://127.0.0.1:${webPort}`,
        COMMAND_CENTER_API_URL: `http://127.0.0.1:${apiPort}`,
        COMMAND_CENTER_INTERNAL_SECRET: "playwright-internal-secret-not-for-production",
        DEFAULT_GUILD_ID: "123456789012345678",
        PLAYWRIGHT_ADMIN_TEST: "1",
        RECRUITMENT_TOKEN_SECRET: "playwright-recruitment-secret-not-for-production",
        WEB_DEV_DISCORD_ID: "222222222222222222",
        WEB_DEV_DISCORD_USERNAME: "OPERADOR E2E",
        VERCEL: "",
        VERCEL_URL: "",
      },
    },
  ],
  projects: [
    { name: "admin-desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 1000 } } },
    { name: "admin-tablet", use: { ...devices["Desktop Chrome"], viewport: { width: 820, height: 1180 } } },
    { name: "admin-mobile", use: { ...devices["Pixel 7"] } },
    { name: "admin-ultrawide", use: { ...devices["Desktop Chrome"], viewport: { width: 1920, height: 1080 } } },
    { name: "admin-zoom-125", use: { ...devices["Desktop Chrome"], viewport: { width: 1024, height: 720 }, deviceScaleFactor: 1.25 } },
  ],
});
