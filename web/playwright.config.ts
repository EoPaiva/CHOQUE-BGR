import { defineConfig, devices } from "@playwright/test";

const externalBaseURL = process.env.PLAYWRIGHT_BASE_URL?.replace(/\/$/, "");

export default defineConfig({
  testDir: "./e2e",
  testIgnore: "admin-visual.spec.ts",
  outputDir: "./test-results",
  reporter: [["list"]],
  use: {
    baseURL: externalBaseURL ?? "http://127.0.0.1:3000",
    trace: "retain-on-failure",
  },
  webServer: externalBaseURL ? undefined : [
    {
      command: "node e2e/mock-command-center.mjs",
      url: "http://127.0.0.1:3101/__test__/health",
      reuseExistingServer: true,
      timeout: 30_000,
    },
    {
      command: "npm run build && npm start -- --hostname 127.0.0.1",
      url: "http://127.0.0.1:3000/login",
      reuseExistingServer: true,
      timeout: 180_000,
      env: {
        AUTH_DISCORD_ID: "",
        AUTH_DISCORD_SECRET: "",
        AUTH_SECRET: "playwright-local-secret-not-for-production",
        AUTH_URL: "http://127.0.0.1:3000",
        COMMAND_CENTER_API_URL: "http://127.0.0.1:3101",
        COMMAND_CENTER_INTERNAL_SECRET: "playwright-internal-secret-not-for-production",
        DEFAULT_GUILD_ID: "123456789012345678",
        RECRUITMENT_TOKEN_SECRET: "playwright-recruitment-secret-not-for-production",
        VERCEL: "",
        VERCEL_URL: "",
      },
    },
  ],
  projects: [
    { name: "desktop-chromium", use: { ...devices["Desktop Chrome"] } },
    {
      name: "tablet-chromium",
      use: { ...devices["Desktop Chrome"], viewport: { width: 820, height: 1180 } },
    },
    { name: "mobile-chromium", use: { ...devices["Pixel 7"] } },
    { name: "desktop-firefox", use: { ...devices["Desktop Firefox"] } },
  ],
});
