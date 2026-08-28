import { encode } from "next-auth/jwt";
import { expect, test, type BrowserContext } from "@playwright/test";

const authSecret = "playwright-local-secret-not-for-production";
const sessionCookie = "__Secure-choque.session";
const actorId = "4242001";
const authenticatedSurfaces = [
  { heading: "Centro de Comando", path: "/dashboard", slug: "dashboard" },
  { heading: "Prontidão do efetivo", path: "/readiness", slug: "readiness" },
  { heading: "O que mudou?", path: "/changes", slug: "changes" },
  { heading: "Auditoria do sistema", path: "/audit", slug: "audit" },
  { heading: "Minha identidade funcional", path: "/profile", slug: "profile" },
  { heading: "Efetivo", path: "/members?member_status=ACTIVE", slug: "members" },
  { heading: "Coronel / Mateus E2E", path: "/members/4242001", slug: "member-dossier" },
  { heading: "Gestão de carreira", path: "/career", slug: "career" },
  { heading: "Candidaturas ao Oficialato", path: "/officer-candidacies", slug: "officer-candidacies" },
  { heading: "Disciplina", path: "/discipline", slug: "discipline" },
  { heading: "Cursos e treinamentos", path: "/trainings", slug: "trainings" },
  { heading: "Relatórios operacionais", path: "/reports", slug: "reports" },
  { heading: "Transferências", path: "/transfers", slug: "transfers" },
  { heading: "TRF-4242-000041", path: "/transfers/41", slug: "transfer-dossier" },
  { heading: "TRF-4242-000042", path: "/transfers/42", slug: "transfer-registration" },
  { heading: "Recrutamento", path: "/recruitment", slug: "recruitment-queue" },
  { heading: "REC-2026-0001", path: "/recruitment/1", slug: "recruitment-dossier" },
] as const;
const authenticatedViewports = [
  { height: 844, label: "mobile-390", width: 390 },
  { height: 1000, label: "desktop-1440", width: 1440 },
] as const;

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

test("analytics global filters and interaction on desktop and mobile", async ({ context, page }, testInfo) => {
  test.setTimeout(60_000);
  test.skip(testInfo.project.name !== "desktop-chromium", "Explicit two-viewport functional check.");
  await authenticate(context);
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/dashboard");
    if (width === 390) {
      const menuTrigger = page.getByRole("button", { name: "Abrir menu", exact: true });
      await menuTrigger.click();
      await expect(menuTrigger).toHaveAttribute("aria-expanded", "true");
      const drawer = page.getByRole("dialog", { name: "Menu de navegação", exact: true });
      await expect(drawer).toBeVisible();
      const analyticsLink = drawer.getByRole("link", { name: "Analytics", exact: true });
      await expect(analyticsLink).toHaveAttribute("href", "/analytics");
      await analyticsLink.click();
      await expect(drawer).toBeHidden();
      await expect(menuTrigger).toHaveAttribute("aria-expanded", "false");
    } else {
      const analyticsLink = page.getByRole("navigation", { name: "Navegação principal" })
        .getByRole("link", { name: "Analytics", exact: true });
      await expect(analyticsLink).toHaveAttribute("href", "/analytics");
      await analyticsLink.click();
    }
    await expect(page).toHaveURL(/\/analytics$/);
    await expect(page.getByRole("heading", { name: "Analytics Global" })).toBeVisible();
    const summaryMetrics = page.locator("main .metric-strip");
    await expect(summaryMetrics.getByText("MILITARES COM ATIVIDADE", { exact: true })).toBeVisible();
    await expect(summaryMetrics.getByText("SESSÕES COM ATIVIDADE", { exact: true })).toBeVisible();
    expect(await summaryMetrics.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true);
    const chart = page.getByRole("region", { name: "Evolução global da atividade" });
    await expect(chart.getByRole("img")).toBeVisible();
    // Check the mobile axis budget with a large, compact value, without changing API data.
    const axisFits = await chart.getByRole("img").evaluate((svg) => {
      const tick = svg.querySelector<SVGTextElement>('text[text-anchor="end"]');
      if (!tick) return false;
      const original = tick.textContent;
      tick.textContent = "999,9 mil h";
      const bounds = tick.getBBox();
      tick.textContent = original;
      return bounds.x >= 0;
    });
    expect(axisFits).toBe(true);
    await chart.getByLabel("Intervalo detalhado").focus();
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("Enter");
    await expect(chart.getByRole("status")).toContainText("militares");
    await chart.getByRole("combobox", { name: "Métrica", exact: true }).selectOption("session_count");
    await expect(chart.getByRole("img")).toHaveAttribute("aria-label", /Sessões com atividade/);
    await chart.getByRole("button", { name: "Soltar detalhe" }).click();
    await chart.getByRole("img").hover();
    await expect(chart.getByRole("status")).toContainText("sessões");
    await chart.getByRole("img").click();
    await expect(chart.getByRole("button", { name: "Soltar detalhe" })).toBeEnabled();
    await chart.getByText("Consultar tabela completa").click();
    await expect(chart.getByRole("table")).toBeVisible();
    await chart.getByText("Consultar tabela completa").click();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    expect(overflow).toBe(false);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({ path: `test-results/analytics-${width}.png`, fullPage: true });
    const filters = page.getByRole("form", { name: "Filtros de Analytics" });
    await filters.getByRole("combobox", { name: "Período", exact: true }).selectOption("7d");
    await filters.getByRole("button", { name: "Filtrar" }).click();
    await expect(page).toHaveURL(/period=7d/);
    await expect(chart).toContainText("7 intervalos");
    await filters.getByRole("combobox", { name: "Período", exact: true }).selectOption("custom");
    await filters.getByRole("button", { name: "Filtrar" }).click();
    await expect(page.getByRole("main").getByRole("alert")).toContainText("Confira as datas");
    await expect(chart).toHaveCount(0);
  }
});

test("phase 4 functional evidence renders on desktop and mobile", async ({ context, page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop-chromium", "Explicit two-viewport functional check.");
  await authenticate(context);
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/dashboard");
    await expect(page.getByRole("link", { name: /124 pendências administrativas/ })).toBeVisible();
    const chart = page.getByRole("region", { name: "Horas válidas por semana" });
    await expect(chart.getByRole("img")).toBeVisible();
    await chart.getByText("Consultar valores e composição semanal").click();
    await expect(chart.getByRole("table")).toBeVisible();
    await expect(chart.getByRole("table")).toContainText("11h 50m");
    const health = page.getByRole("region", { name: "Saúde Bot, banco, API e Web" });
    await expect(health).toContainText("Sem sinal recente confirmado");
    await expect(health).toContainText("Renderização do servidor Web");
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0);
    await page.screenshot({ path: testInfo.outputPath(`phase4-dashboard-${width}.png`), fullPage: true });
    await page.goto("/readiness");
    await expect(page.getByRole("region", { name: "Tendência comparativa de prontidão" }).getByRole("img")).toBeVisible();
    await page.goto(`/members/${actorId}`);
    await page.getByRole("heading", { name: "Ausências", exact: true }).click();
    await expect(page.getByRole("table", { name: "Histórico de ausências do membro" })).toContainText("Ausência aprovada de teste");
    await page.getByRole("heading", { name: "Avaliações", exact: true }).click();
    await expect(page.getByRole("table", { name: "Avaliações de treinamento" })).toContainText("Treino concluído de teste");
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0);
  }
});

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
  await expect(page.getByRole("heading", { level: 2, name: "Atividade recente" })).toBeVisible();

  await page.goto("/readiness");
  await expect(page.getByRole("heading", { level: 1, name: "Prontidão do efetivo" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Resumo semanal de atividade" })).toBeVisible();
  await expect(page.getByRole("list", { name: "Alertas de atividade semanal" })).toBeVisible();

  await page.goto("/changes?days=30");
  await expect(page.getByRole("heading", { level: 1, name: "O que mudou?" })).toBeVisible();
  await expect(page.getByRole("form", { name: "Filtros do histórico de mudanças" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Selecionar período" })).toHaveValue("30");
  await expect(page.getByRole("list", { name: "Linha de mudanças" })).toBeVisible();

  await page.goto("/audit?limit=250");
  await expect(page.getByRole("heading", { level: 1, name: "Auditoria do sistema" })).toBeVisible();
  await expect(page.getByRole("form", { name: "Filtros da auditoria" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Selecionar quantidade de registros" })).toHaveValue("250");
  await expect(page.getByRole("list", { name: "Registros recentes de auditoria" })).toBeVisible();
  await expect(page.getByText("fixture-json-interno-nao-exibivel")).toHaveCount(0);

  await page.goto("/profile");
  await expect(page.getByRole("heading", { level: 1, name: "Minha identidade funcional" })).toBeVisible();
  await expect(page.getByRole("list", { name: "Histórico funcional do militar" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Qualificações do militar" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Disciplina do militar" })).toBeVisible();

  await page.goto("/members?member_status=ACTIVE");
  await expect(page.getByRole("heading", { level: 1, name: "Efetivo" })).toBeVisible();
  await expect(page.getByRole("form", { name: "Filtros do efetivo" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Filtrar por situação" })).toHaveValue("ACTIVE");
  await expect(page.getByRole("list", { name: "Hierarquia do efetivo" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Relação pesquisável do efetivo" })).toBeVisible();

  await page.goto("/members/4242001");
  await expect(page.getByRole("heading", { level: 1, name: "Coronel / Mateus E2E" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "Elegibilidade" })).toBeVisible();

  await page.goto("/career");
  await expect(page.getByRole("heading", { level: 1, name: "Gestão de carreira" })).toBeVisible();
  await expect(page.getByRole("progressbar", { name: "Progresso de Mateus E2E" })).toBeVisible();
  await expect(page.getByRole("list", { name: "Movimentações recentes" })).toBeVisible();

  await page.goto("/officer-candidacies");
  await expect(page.getByRole("heading", { level: 1, name: "Candidaturas ao Oficialato" })).toBeVisible();
  await expect(page.getByRole("form", { name: "Filtros das candidaturas ao Oficialato" })).toBeVisible();
  await expect(page.getByRole("list", { name: "Estados da fila de oficialato" })).toBeVisible();

  await page.goto("/discipline");
  await expect(page.getByRole("list", { name: "ADVs ativas por gravidade neste recorte" })).toBeVisible();
  const disciplineDetails = page.getByRole("group", { name: "Detalhes de ADV-0010" });
  await disciplineDetails.locator("summary").focus();
  await page.keyboard.press("Enter");
  await expect(disciplineDetails.getByText("Prazo atingido; aguardando atualização do status")).toBeVisible();
  await expect(disciplineDetails.getByText("Ativa", { exact: true })).toBeVisible();

  await page.goto("/trainings");
  await expect(page.getByRole("article", { name: "Abordagem Operacional" })).toBeVisible();
  await expect(page.getByRole("progressbar", { name: "Ocupação de Patrulha integrada" })).toHaveAttribute("value", "12");
  await expect(page.getByRole("list", { name: "Histórico de turmas" })).toContainText("10 participantes · 8 aprovados · 2 reprovados");

  await page.goto("/reports?weeks=4");
  await expect(page.getByRole("heading", { level: 1, name: "Relatórios operacionais" })).toBeVisible();
  await expect(page.getByLabel("Origem dos dados")).toContainText("atividade canônica");
  await expect(page.getByLabel("Selecionar semanas")).toHaveValue("4");
  const exportLink = page.getByRole("link", { name: "Exportar CSV factual" });
  await expect(exportLink).toHaveAttribute("href", "/api/reports/export?weeks=4");
  const downloadPromise = page.waitForEvent("download");
  await exportLink.click();
  expect((await downloadPromise).suggestedFilename()).toBe("relatorios-semanais-4.csv");
  await expect(page.getByRole("progressbar", { name: /Total semanal/ })).toHaveCount(3);

  await page.goto("/recruitment");
  await expect(page.getByRole("heading", { level: 1, name: "Recrutamento" })).toBeVisible();
  await expect(page.getByRole("link", { name: /REC-2026-0001/i })).toBeVisible();

  await page.goto("/recruitment/1");
  await expect(page.getByRole("heading", { level: 1, name: "REC-2026-0001" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "Respostas" })).toBeVisible();
  await expect(page.getByText("Decisão final")).toBeVisible();

  await page.goto("/transfers");
  await page.getByRole("link", { name: "Abrir TRF-4242-000041" }).click();
  await expect(page.getByRole("form", { name: "Decisão da transferência" })).toBeVisible();
  await expect(page.getByText("1541908574463070311", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Aprovar cadastro" })).toHaveCount(0);
  await page.getByRole("combobox", { name: /Patente autorizada/ }).focus();
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Justificativa")).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Confirmação")).toBeFocused();
  await page.goto("/transfers/42");
  await expect(page.getByRole("button", { name: "Aprovar cadastro" })).toBeVisible();
  await expect(page.getByRole("combobox")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Aprovar transferência" })).toHaveCount(0);
});

for (const viewport of authenticatedViewports) {
  test(`authenticated visual baselines remain stable at ${viewport.label}`, async ({
    context,
    page,
  }, testInfo) => {
    test.skip(
      testInfo.project.name !== "desktop-chromium",
      "The explicit authenticated visual matrix runs once in desktop Chromium.",
    );
    await authenticate(context);
    await page.setViewportSize(viewport);

    for (const surface of authenticatedSurfaces) {
      await page.goto(surface.path);
      await expect(page.getByRole("heading", { level: 1, name: surface.heading })).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      if (surface.slug === "career") {
        await expect(page.getByText("Progresso de horas não comprova elegibilidade; revise o dossiê.")).toBeVisible();
      }
      if (surface.slug === "officer-candidacies") {
        await expect(page.locator(".officer-queue-scope")).toBeVisible();
        await expect(page.locator(".officer-queue-scope")).toContainText("até 100 por consulta");
      }
      if (surface.slug === "discipline") {
        await expect(page.locator(".discipline-scope")).toBeVisible();
        await expect(page.locator(".discipline-scope")).toContainText("não representam totais globais");
        await expect(page.getByRole("list", { name: "Histórico de ADV-0011" })).toBeVisible();
      }
      if (surface.slug === "trainings") {
        await expect(page.locator(".training-scope")).toBeVisible();
        await expect(page.locator(".training-scope")).toContainText("Requisitos não comprovam elegibilidade individual");
        await expect(page.getByRole("list", { name: "Cargos exigidos para Abordagem Operacional" })).toBeVisible();
      }

      const horizontalOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(horizontalOverflow, `${surface.path} must not overflow at ${viewport.width}px`).toBe(0);

      await expect(page).toHaveScreenshot(`${surface.slug}-${viewport.label}.png`, {
        animations: "disabled",
        caret: "hide",
        fullPage: true,
        scale: "css",
      });
    }
  });
}
