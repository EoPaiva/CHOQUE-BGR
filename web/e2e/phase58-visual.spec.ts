import { expect, test } from "@playwright/test";

const surfaces = [
  { heading: "CHOQUE BGR", path: "/login", slug: "login" },
  { heading: "SEU PRIMEIRO PASSO COMEÇA PELA POSTURA.", path: "/recrutamento", slug: "recrutamento" },
  { heading: "ACESSO NÃO AUTORIZADO", path: "/access-denied", slug: "access-denied" },
  { heading: "CHOQUE — BGR", path: "/status", slug: "status" },
] as const;

const viewports = [
  { height: 844, label: "mobile-390", width: 390 },
  { height: 1024, label: "tablet-768", width: 768 },
  { height: 1000, label: "desktop-1440", width: 1440 },
  { height: 1080, label: "ultrawide-1920", width: 1920 },
] as const;

for (const viewport of viewports) {
  test(`public visual baselines remain stable at ${viewport.label}`, async ({ page }, testInfo) => {
    test.skip(
      testInfo.project.name !== "desktop-chromium",
      "The explicit visual matrix runs once in desktop Chromium.",
    );

    await page.setViewportSize(viewport);

    for (const surface of surfaces) {
      await page.goto(surface.path);
      await expect(page.getByRole("heading", { name: surface.heading })).toBeVisible();
      await page.evaluate(() => document.fonts.ready);

      const horizontalOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(horizontalOverflow, `${surface.path} must not overflow at ${viewport.width}px`).toBe(0);

      const mask = surface.slug === "status"
        ? [page.locator(".status-metrics article").nth(3).locator("strong")]
        : [];
      await expect(page).toHaveScreenshot(`${surface.slug}-${viewport.label}.png`, {
        animations: "disabled",
        caret: "hide",
        fullPage: true,
        mask,
        maskColor: "#101315",
        scale: "css",
      });
    }
  });
}
