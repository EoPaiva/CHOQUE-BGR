import { expect, test } from "@playwright/test";

test("recruitment opens real identification in the UX Lab visual language", async ({ page }) => {
  await page.goto("/recrutamento");
  await expect(page).toHaveTitle(/Recrutamento/);
  await expect(
    page.getByRole("heading", { name: /Processo de recrutamento/i }),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: "Identificação" })).toBeVisible();
  await expect(page.getByRole("img", { name: /Operadores da CHOQUE/i })).toBeVisible();
  await expect(page.getByRole("button", { name: /Avançar para os requisitos/i })).toBeVisible();
  await expect(page.locator("#candidatura")).toBeVisible();
  // The public shell keeps stable operational context across supported viewports.
  await expect(page.getByText(/questões/i, { exact: false }).first()).toBeVisible();
  await expect(
    page.getByText(/Comando decide após análise humana/i),
  ).toBeVisible();
  await expect(
    page.getByText("Dados restritos ao processo seletivo"),
  ).toBeVisible();
  await expect(page.getByText(/É obrigatório estar no/i)).toContainText(
    "A autenticação pelo Discord não é obrigatória",
  );
  await expect(page.locator("html")).toHaveAttribute("lang", "pt-BR");

  const horizontalOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(horizontalOverflow).toBeLessThanOrEqual(1);

  const unnamedControls = await page.locator(
    "a, button, input:not([type='hidden']), select, textarea",
  ).evaluateAll(
    (nodes) => nodes.filter((node) => {
      const element = node as HTMLElement;
      const name = element.getAttribute("aria-label")
        || element.getAttribute("title")
        || element.textContent?.trim()
        || (element instanceof HTMLInputElement ? element.labels?.[0]?.textContent?.trim() : "");
      return !name;
    }).length,
  );
  expect(unnamedControls).toBe(0);
});

test("candidate completes all five stages without Discord OAuth and keeps the application after refresh", async ({ page, request }, testInfo) => {
  await page.goto("/recrutamento");
  await page.getByLabel("Nick no servidor BGR").fill("Candidato_E2E");
  await page.getByLabel("ID no servidor BGR").fill("3270");
  await page.getByLabel("ID Discord").fill("123456789012345678");
  await page.getByLabel("Idade").fill("18");
  await page.getByLabel(/Confirmo que os dados são verdadeiros/i).check();
  await page.getByRole("button", { name: /Avançar para os requisitos/i }).click();

  await expect(page).toHaveURL(/\/recrutamento\/requisitos$/);
  await expect(page.getByText("Acesso válido neste navegador")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("candidate-requirements.png"), fullPage: true });
  await expect(page.getByText(/conta Discord própria/i)).toHaveCount(0);
  await page.reload();
  await expect(page.getByText("Acesso válido neste navegador")).toBeVisible();

  await page.getByRole("link", { name: /Estou pronto para a avaliação/i }).click();
  await page.getByRole("button", { name: "Iniciar questão" }).click();
  await page.screenshot({ path: testInfo.outputPath("candidate-question.png"), fullPage: true });
  await page.getByLabel("SUA RESPOSTA").fill("Agir com disciplina e comunicação clara.");
  await page.getByRole("button", { name: "Salvar e próxima questão" }).click();
  await expect(page.getByRole("heading", { name: "Avaliação concluída" })).toBeVisible();

  await page.getByRole("link", { name: "Revisar candidatura" }).click();
  await page.screenshot({ path: testInfo.outputPath("candidate-review.png"), fullPage: true });
  await expect(page.getByText("Candidatura sem vínculo Discord obrigatório")).toBeVisible();
  await page.getByLabel(/Revisei minha identificação/i).check();
  await page.getByRole("button", { name: /Confirmar e enviar/i }).click();

  await expect(page).toHaveURL(/\/recrutamento\/enviado$/);
  await expect(page.getByRole("heading", { name: "Candidatura enviada." })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("candidate-submitted.png"), fullPage: true });
  await page.reload();
  await expect(page.getByRole("heading", { name: "Candidatura enviada." })).toBeVisible();

  const stateResponse = await request.get("http://127.0.0.1:3101/__test__/state");
  expect(stateResponse.ok()).toBe(true);
  expect((await stateResponse.json()).submitted).toBeGreaterThan(0);
});

test("direct private step access without a recovery identity returns to recruitment", async ({ page }) => {
  await page.context().clearCookies();
  for (const path of [
    "/recrutamento/requisitos",
    "/recrutamento/avaliacao",
    "/recrutamento/revisao",
    "/recrutamento/enviado",
  ]) {
    await page.goto(path);
    await expect(page).toHaveURL(/\/recrutamento$/);
  }
});
