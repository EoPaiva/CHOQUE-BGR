import { encode } from "next-auth/jwt";
import { expect, test, type BrowserContext } from "@playwright/test";

const authSecret = "playwright-local-secret-not-for-production";
const sessionCookie = "__Secure-choque.session";
const actorId = "4242001";

test.skip(
  Boolean(process.env.PLAYWRIGHT_BASE_URL),
  "The signed authenticated fixture is restricted to the local Playwright servers.",
);

test("authenticated fixture rejects an unsigned direct request", async ({ request }, testInfo) => {
  test.skip(
    testInfo.project.name !== "desktop-chromium",
    "The authenticated harness contract runs once in desktop Chromium.",
  );
  const response = await request.get("http://127.0.0.1:3011/v1/me");
  expect(response.status()).toBe(403);
});

async function authenticate(context: BrowserContext) {
  const sessionIssuedAt = Math.floor(Date.now() / 1_000);
  const value = await encode({
    maxAge: 60 * 60,
    salt: sessionCookie,
    secret: authSecret,
    token: {
      accountVerified: true,
      discordId: actorId,
      guildVerified: true,
      name: "Mateus E2E",
      sessionIssuedAt,
      sub: actorId,
    },
  });
  await context.addCookies([{
    domain: "127.0.0.1",
    httpOnly: true,
    name: sessionCookie,
    path: "/",
    sameSite: "Lax",
    secure: true,
    value,
  }]);
}

test("authenticated visual harness crosses the real Auth.js and signed BFF boundaries", async ({
  context,
  page,
}, testInfo) => {
  test.skip(
    testInfo.project.name !== "desktop-chromium",
    "The authenticated harness contract runs once in desktop Chromium.",
  );
  await authenticate(context);

  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByRole("heading", { level: 1, name: "Centro de Comando" })).toBeVisible();
  await expect(page.locator(".member-control").getByText("Mateus E2E")).toBeVisible();
  await expect(page.getByText("CALL ALFA")).toBeVisible();

  await page.goto("/recruitment");
  await expect(page.getByRole("heading", { level: 1, name: "Recrutamento" })).toBeVisible();
  await expect(page.getByRole("link", { name: /REC-2026-0001/i })).toBeVisible();

  await page.goto("/recruitment/1");
  await expect(page.getByRole("heading", { level: 1, name: "REC-2026-0001" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "Respostas" })).toBeVisible();
  await expect(page.getByText("Decisão final")).toBeVisible();
});
