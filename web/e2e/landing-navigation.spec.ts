import { expect, test } from "@playwright/test";

test("landing switches all public screens by controls, supports history and opens the real application", async ({ page }, testInfo) => {
  test.skip(!["desktop-chromium", "mobile-chromium"].includes(testInfo.project.name));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "CHOQUE", level: 1 })).toBeVisible();
  await expect(page.getByRole("img", { name: /Três operadores da CHOQUE/i })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("landing-home.png"), fullPage: true, animations: "disabled" });
  for (const [button, heading, hash] of [
    ["SOBRE", /Uma estrutura forte/i, "sobre"],
    ["REQUISITOS", /Pronto para dar/i, "requisitos"],
    ["PROCESSO", /Do primeiro contato/i, "processo"],
    ["CONTATO", /Fale com a CHOQUE/i, "contato"],
  ] as const) {
    await page.getByRole("navigation", { name: "Navegação pública" }).getByRole("button", { name: button }).click();
    await expect(page.getByRole("heading", { name: heading, level: 1 })).toBeVisible();
    await expect(page).toHaveURL(new RegExp(`#${hash}$`));
    await expect(page.getByRole("heading", { name: heading, level: 1 })).toBeFocused();
    await page.screenshot({ path: testInfo.outputPath(`landing-${hash}.png`), fullPage: true, animations: "disabled" });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, `${hash} horizontal overflow`).toBeLessThanOrEqual(1);
  }
  await page.goBack();
  await expect(page.getByRole("heading", { name: /Do primeiro contato/i })).toBeVisible();
  await page.getByRole("navigation", { name: "Navegação pública" }).getByRole("button", { name: "INÍCIO" }).click();
  await page.getByRole("link", { name: /Iniciar candidatura/i }).click();
  await expect(page).toHaveURL(/\/recrutamento$/);
  await expect(page.getByRole("heading", { name: /Processo de recrutamento/i })).toBeVisible();
  await expect(page.getByLabel("Nick no servidor BGR")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("recruitment-screen.png"), fullPage: true, animations: "disabled" });
});

test("process detail and direct hash work without a full-page section stack", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop-chromium");
  await page.goto("/#processo");
  await expect(page.getByRole("heading", { name: /Do primeiro contato/i })).toBeVisible();
  await page.getByRole("button", { name: /AVALIAÇÃO/ }).click();
  await expect(page.getByText(/Responda às questões oficiais/)).toBeVisible();
  await expect(page.getByRole("heading", { name: /Fale com a CHOQUE/i })).toHaveCount(0);
  const documentScroll = await page.evaluate(() => document.documentElement.scrollHeight - document.documentElement.clientHeight);
  expect(documentScroll, "desktop navigation stays within the viewport").toBeLessThanOrEqual(1);
  await page.screenshot({ path: testInfo.outputPath("landing-process.png"), fullPage: true, animations: "disabled" });
});
