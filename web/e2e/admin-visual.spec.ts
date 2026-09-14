import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const surfaces = [
  { heading: "Portaria Digital", path: "/registration", slug: "registration" },
  { heading: "Operação de Atendimentos", path: "/tickets", slug: "tickets" },
  { heading: "Configurações", path: "/settings", slug: "settings" },
  { heading: "Centro de Comando", path: "/dashboard", slug: "dashboard" },
  { heading: "Prontidão do efetivo", path: "/readiness", slug: "readiness" },
  { heading: "O que mudou?", path: "/changes", slug: "changes" },
  { heading: "Auditoria do sistema", path: "/audit", slug: "audit" },
  { heading: "Minha identidade funcional", path: "/profile", slug: "profile" },
  { heading: "Central de patrulhas", path: "/patrols", slug: "patrols" },
  { heading: "Efetivo", path: "/members", slug: "members" },
  { heading: "Gestão de carreira", path: "/career", slug: "career" },
  { heading: "Matriz de qualificação", path: "/qualifications", slug: "qualifications" },
  { heading: "Cursos e treinamentos", path: "/trainings", slug: "trainings" },
  { heading: "Caixa de entrada administrativa", path: "/inbox", slug: "inbox" },
  { heading: "Disciplina", path: "/discipline", slug: "discipline" },
] as const;

test("dashboard renders authorized canonical analytics across admin viewports", async ({ page }, testInfo) => {
  const response = await page.goto("/dashboard", { waitUntil: "networkidle" });
  expect(response?.status()).toBe(200);
  await expect(page.getByRole("heading", { name: "Atividade • últimos 7 dias" })).toBeVisible();
  await expect(page.getByText("canonical.shift_segments", { exact: false })).toBeVisible();
  await expect(page.getByText("HORAS TOTAIS", { exact: true })).toBeVisible();
  await expect(page.getByRole("img", { name: /Horas em segmentos/i })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Ações rápidas do Centro de Comando" })).toBeVisible();
  await expect(page.getByRole("link", { name: /Abrir patrulhas/i })).toHaveAttribute("href", "/patrols");
  await expect(page.getByRole("list", { name: "Atividade recente do Centro de Comando" })).toContainText("PATROL FINISHED");
  const serviceHealth = page.getByRole("region", { name: "Saúde dos serviços" });
  await expect(serviceHealth).toContainText("WEB");
  await expect(serviceHealth).toContainText("API");
  await expect(serviceHealth).toContainText("BANCO");
  await expect(serviceHealth).toContainText("BOT");
  await expect(serviceHealth.getByText("OPERATIONAL", { exact: true })).toHaveCount(4);
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow, `dashboard analytics must reflow on ${testInfo.project.name}`).toBeLessThanOrEqual(1);
});

test("readiness renders factual pace and alerts across admin viewports", async ({ page }, testInfo) => {
  const response = await page.goto("/readiness", { waitUntil: "networkidle" });
  expect(response?.status()).toBe(200);
  await expect(page.getByRole("region", { name: "Ritmo semanal do efetivo" })).toBeVisible();
  await expect(page.getByRole("progressbar", { name: "Progresso semanal consolidado" })).toBeVisible();
  await expect(page.getByText("canonical.shift_segments", { exact: false })).toBeVisible();
  await expect(page.getByRole("list", { name: "Militares que requerem atenção" })).toContainText("MILITAR CHARLIE");
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow, `readiness must reflow on ${testInfo.project.name}`).toBeLessThanOrEqual(1);
});

test("changes renders a searchable safe timeline across admin viewports", async ({ page }, testInfo) => {
  const response = await page.goto("/changes", { waitUntil: "networkidle" });
  expect(response?.status()).toBe(200);
  await expect(page.getByRole("form", { name: "Filtrar mudanças" })).toBeVisible();
  const timeline = page.getByRole("list", { name: "Linha temporal de mudanças" });
  await expect(timeline).toContainText("PROMOTION APPROVED");
  const firstEvent = timeline.locator("details").first();
  await firstEvent.locator("summary").click();
  await expect(firstEvent.getByText("700000000000000001", { exact: true })).toBeVisible();
  await expect(firstEvent).not.toContainText("payload_json");
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow, `changes must reflow on ${testInfo.project.name}`).toBeLessThanOrEqual(1);
});

test("audit renders a filterable safe timeline across admin viewports", async ({ page }, testInfo) => {
  const response = await page.goto("/audit", { waitUntil: "networkidle" });
  expect(response?.status()).toBe(200);
  await expect(page.getByRole("form", { name: "Filtrar auditoria" })).toBeVisible();
  const timeline = page.getByRole("list", { name: "Linha temporal de auditoria" });
  await expect(timeline).toContainText("PROMOTION APPROVED");
  const firstEvent = timeline.locator("details").first();
  await firstEvent.locator("summary").click();
  await expect(firstEvent.getByText("e2e-audit-0001", { exact: true })).toBeVisible();
  await expect(firstEvent).not.toContainText("before_json");
  await expect(firstEvent).not.toContainText("last_error");
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow, `audit must reflow on ${testInfo.project.name}`).toBeLessThanOrEqual(1);
});

test("profile renders factual identity and discipline across admin viewports", async ({ page }, testInfo) => {
  const response = await page.goto("/profile", { waitUntil: "networkidle" });
  expect(response?.status()).toBe(200);
  await expect(page.getByRole("heading", { name: "Minha identidade funcional" })).toBeVisible();
  await expect(page.getByText("OPERADOR E2E", { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("table", { name: "Meu histórico disciplinar" })).toContainText("Orientação formal registrada");
  await expect(page.getByRole("table", { name: "Meus cursos e qualificações" })).toContainText("Abordagem");
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow, `profile must reflow on ${testInfo.project.name}`).toBeLessThanOrEqual(1);
});

test("officer queue keeps totals and filters while moving between pages", async ({ page }, testInfo) => {
  const response = await page.goto("/officer-candidacies", { waitUntil: "networkidle" });
  expect(response?.status()).toBe(200);
  await expect(page.getByRole("heading", { name: "Candidaturas ao Oficialato" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Páginas das candidaturas" })).toContainText("1–10 de 27");
  await page.screenshot({ path: testInfo.outputPath("officer-queue.png"), fullPage: true });
  await page.getByRole("link", { name: "Próxima" }).click();
  await expect(page).toHaveURL(/page=2/);
  await expect(page.getByRole("navigation", { name: "Páginas das candidaturas" })).toContainText("11–20 de 27");
  await page.getByRole("combobox", { name: "Filtrar por status" }).selectOption("IN_REVIEW");
  await page.getByRole("button", { name: "Filtrar" }).click();
  await expect(page).not.toHaveURL(/page=2/);
  await expect(page.getByRole("table", { name: "Candidaturas de oficiais" })).toContainText("MILITAR 01");
  await expect(page.getByRole("navigation", { name: "Páginas das candidaturas" })).toContainText("1–1 de 1");
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow, `officer queue must reflow on ${testInfo.project.name}`).toBeLessThanOrEqual(1);
});

test("career roster uses global totals when the requested page is out of range", async ({ page }, testInfo) => {
  const response = await page.goto("/career?page=9", { waitUntil: "networkidle" });
  expect(response?.status()).toBe(200);
  await expect(page.getByRole("heading", { name: "Gestão de carreira" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Páginas do efetivo em carreira" })).toContainText("1–3 de 3");
  await expect(page.getByRole("table", { name: "Efetivo e elegibilidade" })).toHaveCount(1);
  await page.screenshot({ path: testInfo.outputPath("career.png"), fullPage: true });
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow, `career roster must reflow on ${testInfo.project.name}`).toBeLessThanOrEqual(1);
});

test("authenticated administration surfaces reflow without runtime failures", async ({ page }, testInfo) => {
  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];
  const failedRequests: string[] = [];
  let context = "before navigation";

  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(`${context}: ${message.text()}`);
  });
  page.on("pageerror", (error) => pageErrors.push(`${context}: ${error.message}`));
  page.on("requestfailed", (request) => {
    if (request.failure()?.errorText === "net::ERR_ABORTED") return;
    failedRequests.push(`${context}: ${request.method()} ${request.url()} (${request.failure()?.errorText ?? "unknown"})`);
  });

  for (const surface of surfaces) {
    context = `${surface.path} on ${testInfo.project.name}`;
    const response = await page.goto(surface.path, { waitUntil: "networkidle" });
    expect(response?.status(), `${surface.path} must load`).toBe(200);
    await expect(page.getByRole("heading", { name: surface.heading, level: 1 })).toBeVisible();
    await expect(page.getByRole("banner").getByText("OPERADOR E2E", { exact: true })).toBeVisible();
    await page.evaluate(() => document.fonts.ready);

    const horizontalOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(horizontalOverflow, `${surface.path} must not overflow on ${testInfo.project.name}`).toBeLessThanOrEqual(1);

    const unnamedControls = await page.locator(
      "a, button, input:not([type='hidden']), select, textarea, [role='button']",
    ).evaluateAll((nodes) => nodes.filter((node) => {
      const element = node as HTMLElement;
      const name = element.getAttribute("aria-label")
        || element.getAttribute("title")
        || element.textContent?.trim()
        || (
          element instanceof HTMLInputElement
          || element instanceof HTMLSelectElement
          || element instanceof HTMLTextAreaElement
            ? element.labels?.[0]?.textContent?.trim()
            : ""
        );
      return !name;
    }).length);
    expect(unnamedControls, `${surface.path} must not expose unnamed controls`).toBe(0);
  }

  expect(consoleErrors).toEqual([]);
  expect(pageErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

test("authenticated administration surfaces pass automated WCAG checks", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "admin-desktop", "The axe audit runs once in Chromium desktop.");

  for (const surface of surfaces) {
    await page.goto(surface.path, { waitUntil: "networkidle" });
    await expect(page.getByRole("heading", { name: surface.heading, level: 1 })).toBeVisible();
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(results.violations, `${surface.path} must have no WCAG A/AA violations`).toEqual([]);
  }
});

test("authenticated administration surfaces support 125 percent browser scale and reduced motion", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "admin-zoom-125", "The explicit scale and motion gate runs in its dedicated project.");
  await page.emulateMedia({ reducedMotion: "reduce" });

  for (const surface of surfaces) {
    await page.goto(surface.path, { waitUntil: "networkidle" });
    await expect(page.getByRole("heading", { name: surface.heading, level: 1 })).toBeVisible();
    const overflow = await page.evaluate(() => ({
      pixels: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      elements: [...document.querySelectorAll("body *")]
        .map((element) => {
          const rect = element.getBoundingClientRect();
          return { className: (element as HTMLElement).className, tag: element.tagName, right: rect.right, width: rect.width };
        })
        .filter((item) => item.right > window.innerWidth + 1)
        .sort((left, right) => right.right - left.right)
        .slice(0, 8),
    }));
    expect(overflow.pixels, `${surface.path} must reflow at the 125 percent browser-scale equivalent; offenders: ${JSON.stringify(overflow.elements)}`).toBeLessThanOrEqual(1);
    const motion = await page.locator("body *").evaluateAll((nodes) => nodes
      .filter((node) => node.getRootNode() === document && !node.closest("[data-next-badge]"))
      .map((node) => {
      const style = getComputedStyle(node);
      const durations = `${style.animationDuration},${style.transitionDuration}`
        .split(",")
        .map((value) => Number.parseFloat(value) * (value.trim().endsWith("ms") ? 1 : 1000));
      return {
        className: (node as HTMLElement).className,
        durationMs: Math.max(...durations.filter(Number.isFinite), 0),
        tag: node.tagName,
      };
    }).sort((left, right) => right.durationMs - left.durationMs).slice(0, 5));
    expect(motion[0]?.durationMs ?? 0, `${surface.path} must honor reduced motion; offenders: ${JSON.stringify(motion)}`).toBeLessThanOrEqual(1);
  }
});

test("authenticated administration surfaces match reviewed baselines", async ({ page }, testInfo) => {
  test.skip(
    !["admin-desktop", "admin-mobile"].includes(testInfo.project.name),
    "Reviewed baselines cover desktop and mobile Chromium.",
  );

  for (const surface of surfaces) {
    await page.goto(surface.path, { waitUntil: "networkidle" });
    await expect(page.getByRole("heading", { name: surface.heading, level: 1 })).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    await page.addStyleTag({ content: "#devtools-indicator { display: none !important; }" });
    await page.locator("#devtools-indicator, [data-next-badge]").evaluateAll((nodes) => {
      nodes.forEach((node) => (node as HTMLElement).style.setProperty("display", "none", "important"));
    });
    await expect(page).toHaveScreenshot(`${surface.slug}-${testInfo.project.name}.png`, {
      animations: "disabled",
      fullPage: true,
      maxDiffPixelRatio: 0.001,
    });
  }
});

test("mobile navigation opens, traps focus and closes predictably", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "admin-mobile", "The drawer is a mobile-only interaction.");
  await page.goto("/registration", { waitUntil: "networkidle" });

  const trigger = page.getByRole("button", { name: "Abrir menu" });
  await trigger.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Menu de navegação" });
  await expect(dialog).toBeVisible();
  await expect(page.getByRole("button", { name: "Fechar menu", exact: true })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(trigger).toBeFocused();
});
