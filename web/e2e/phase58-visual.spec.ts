import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const surfaces = [
  { heading: "CHOQUE", path: "/", slug: "home" },
  { heading: "CHOQUE BGR", path: "/login", slug: "login" },
  { heading: "SEU PRIMEIRO PASSO COMEÇA PELA POSTURA.", path: "/recrutamento", slug: "recrutamento" },
  { heading: "ACESSO NÃO AUTORIZADO", path: "/access-denied", slug: "access-denied" },
] as const;

const viewports = [
  { width: 320, height: 800 },
  { width: 390, height: 844 },
  { width: 768, height: 1024 },
  { width: 1024, height: 900 },
  { width: 1440, height: 1000 },
  { width: 1920, height: 1080 },
] as const;

test("public surfaces reflow across the supported viewport matrix", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop-chromium", "The explicit viewport matrix runs once in Chromium.");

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

  for (const viewport of viewports) {
    await page.setViewportSize(viewport);
    for (const surface of surfaces) {
      context = `${surface.path} at ${viewport.width}px`;
      const response = await page.goto(surface.path, { waitUntil: "networkidle" });
      expect(response?.status(), `${surface.path} must load at ${viewport.width}px`).toBe(200);
      await expect(page.getByRole("heading", { name: surface.heading })).toBeVisible();
      await page.evaluate(() => document.fonts.ready);

      const untrustedScripts = await page.locator("script[src]").evaluateAll((nodes) => nodes
        .map((node) => ({ html: node.outerHTML, nonce: (node as HTMLScriptElement).nonce, src: (node as HTMLScriptElement).src }))
        .filter((script) => script.src.includes("/_next/static/") && !script.nonce));
      expect(untrustedScripts, `${surface.path} must nonce every Next.js script element`).toEqual([]);

      const horizontalOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(horizontalOverflow, `${surface.path} must not overflow at ${viewport.width}px`).toBeLessThanOrEqual(1);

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

      const headings = await page.locator("h1, h2, h3, h4, h5, h6").evaluateAll((nodes) => (
        nodes.map((node) => ({ level: Number(node.tagName.slice(1)), text: node.textContent?.trim() ?? "" }))
      ));
      expect(headings.some((heading) => heading.level === 1 && heading.text), `${surface.path} must have a named h1`).toBe(true);
      expect(headings.every((heading, index) => (
        Boolean(heading.text) && (index === 0 || heading.level <= headings[index - 1].level + 1)
      )), `${surface.path} must keep a logical heading outline`).toBe(true);

      await page.screenshot({
        animations: "disabled",
        fullPage: true,
        path: testInfo.outputPath(`${surface.slug}-${viewport.width}.png`),
      });
    }
  }

  expect(consoleErrors, "public surfaces must not emit console errors").toEqual([]);
  expect(pageErrors, "public surfaces must not emit uncaught page errors").toEqual([]);
  expect(failedRequests, "public surfaces must not have failed requests").toEqual([]);
});

test("public surfaces pass automated WCAG 2 A and AA checks", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop-chromium", "The automated accessibility audit runs once in Chromium.");

  for (const surface of surfaces) {
    await page.goto(surface.path, { waitUntil: "networkidle" });
    await expect(page.getByRole("heading", { name: surface.heading })).toBeVisible();
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(results.violations, `${surface.path} must have no WCAG A/AA violations`).toEqual([]);
  }
});

test("public surfaces match reviewed desktop and mobile baselines", async ({ page }, testInfo) => {
  test.skip(
    !["desktop-chromium", "mobile-chromium"].includes(testInfo.project.name),
    "Reviewed visual baselines cover desktop and mobile Chromium.",
  );

  for (const surface of surfaces) {
    await page.goto(surface.path, { waitUntil: "networkidle" });
    await expect(page.getByRole("heading", { name: surface.heading })).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    await expect(page).toHaveScreenshot(
      `${surface.slug}-${testInfo.project.name}.png`,
      {
        animations: "disabled",
        fullPage: true,
        maxDiffPixelRatio: 0.001,
      },
    );
  }
});

test("recruitment primary actions are reachable with a visible keyboard focus", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop-chromium", "Keyboard navigation is verified once in Chromium.");

  await page.goto("/recrutamento");
  const target = page.getByRole("link", { name: /^Iniciar candidatura/ });
  let reachedTarget = false;
  for (let index = 0; index < 12; index += 1) {
    await page.keyboard.press("Tab");
    if (await target.evaluate((element) => element === document.activeElement)) {
      reachedTarget = true;
      break;
    }
  }
  expect(reachedTarget, "Tab order must reach the primary recruitment action").toBe(true);
  const focusIndicator = await target.evaluate((element) => {
    const style = getComputedStyle(element);
    return style.outlineStyle !== "none" && Number.parseFloat(style.outlineWidth) >= 2;
  });
  expect(focusIndicator, "the primary action must expose a visible focus indicator").toBe(true);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/#candidatura$/);
});

test("recruitment exposes a coherent browser accessibility tree", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop-chromium", "The Chromium accessibility tree is verified once.");

  await page.goto("/recrutamento", { waitUntil: "networkidle" });
  const client = await page.context().newCDPSession(page);
  const { nodes } = await client.send("Accessibility.getFullAXTree");
  const visibleNodes = nodes.filter((node) => !node.ignored);
  const values = (role: string) => visibleNodes
    .filter((node) => node.role?.value === role)
    .map((node) => node.name?.value ?? "");

  expect(values("RootWebArea")).toContain("Recrutamento | CHOQUE - BGR");
  expect(values("heading")).toContain("SEU PRIMEIRO PASSO COMEÇA PELA POSTURA.");
  expect(values("textbox")).toEqual(expect.arrayContaining([
    "NICK NO SERVIDOR BGR",
    "ID NO SERVIDOR BGR",
    "ID DISCORD",
  ]));
  expect(values("button")).toContain("AVANÇAR PARA OS REQUISITOS");
});

test("public surfaces remain usable at a 125 percent layout scale", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop-chromium", "The 125 percent scale gate runs once in Chromium.");
  await page.setViewportSize({ width: 1280, height: 900 });

  for (const surface of surfaces) {
    await page.goto(surface.path, { waitUntil: "networkidle" });
    await page.evaluate(() => {
      document.documentElement.style.zoom = "1.25";
    });
    await expect(page.getByRole("heading", { name: surface.heading })).toBeVisible();
    const horizontalOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(horizontalOverflow, `${surface.path} must reflow at 125 percent scale`).toBeLessThanOrEqual(1);
  }
});
