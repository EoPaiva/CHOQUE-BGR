import { expect, test, type Page } from "@playwright/test";

const viewports = [
  { height: 800, label: "320", width: 320 },
  { height: 844, label: "390", width: 390 },
  { height: 1024, label: "768", width: 768 },
  { height: 768, label: "1024", width: 1024 },
  { height: 900, label: "1440", width: 1440 },
  { height: 1080, label: "ultrawide", width: 1920 },
] as const;

const publicRoutes = [
  { heading: /Seu primeiro passo começa pela postura/i, path: "/recrutamento" },
  { heading: "Minha candidatura", path: "/minha-candidatura" },
] as const;

async function expectPublicSemantics(page: Page, heading: RegExp | string) {
  await expect(page.locator("html")).toHaveAttribute("lang", "pt-BR");
  await expect(page.getByRole("main")).toHaveCount(1);
  await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();

  const controls = page.locator(
    "a:visible, button:visible, input:not([type='hidden']):visible, select:visible, textarea:visible",
  );
  for (let index = 0; index < await controls.count(); index += 1) {
    await expect(controls.nth(index)).toHaveAccessibleName(/\S/);
  }
}

test("public recruitment routes fit the complete viewport matrix", async ({ browserName, page }) => {
  test.skip(browserName !== "chromium", "The explicit viewport matrix runs once in Chromium.");

  for (const viewport of viewports) {
    await page.setViewportSize(viewport);

    for (const route of publicRoutes) {
      await page.goto(route.path);
      await expectPublicSemantics(page, route.heading);

      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(overflow, `${route.path} must fit the ${viewport.label}px viewport`).toBeLessThanOrEqual(1);
    }
  }
});

test("public recruitment layout fits the effective viewport produced by 125 percent zoom", async ({
  browserName,
  page,
}) => {
  test.skip(browserName !== "chromium", "The explicit viewport matrix runs once in Chromium.");

  // A 1440 x 900 display at 125% browser zoom exposes a 1152 x 720 CSS-pixel layout viewport.
  // Real browser zoom remains a separate human acceptance check.
  await page.setViewportSize({ height: 720, width: 1152 });
  await page.goto("/recrutamento");
  await expectPublicSemantics(page, /Seu primeiro passo começa pela postura/i);

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(1);
});

test("public recruitment controls expose visible keyboard focus", async ({ browserName, page }) => {
  test.skip(browserName !== "chromium", "Keyboard acceptance runs once in Chromium.");

  await page.setViewportSize({ height: 800, width: 320 });
  await page.goto("/recrutamento");
  await expectPublicSemantics(page, /Seu primeiro passo começa pela postura/i);

  const focusableCount = await page.locator("a:visible, button:visible").count();
  expect(focusableCount).toBeGreaterThan(0);

  for (let index = 0; index < focusableCount; index += 1) {
    await page.keyboard.press("Tab");
    const focused = page.locator(":focus");
    await expect(focused).toBeVisible();
    await expect(focused).toHaveAccessibleName(/\S/);

    const focusState = await focused.evaluate((element) => {
      const rect = element.getBoundingClientRect();
      const style = getComputedStyle(element);
      return {
        inViewport:
          rect.width > 0
          && rect.height > 0
          && rect.left >= -1
          && rect.right <= document.documentElement.clientWidth + 1
          && rect.top >= -1
          && rect.bottom <= window.innerHeight + 1,
        visibleIndicator:
          (style.outlineStyle !== "none" && parseFloat(style.outlineWidth) > 0)
          || style.boxShadow !== "none",
      };
    });

    expect(focusState.inViewport, `focus step ${index + 1} must remain visible`).toBe(true);
    expect(focusState.visibleIndicator, `focus step ${index + 1} needs a visible indicator`).toBe(true);
  }
});

test("reduced motion collapses recruitment animation and transition durations", async ({
  browserName,
  page,
}) => {
  test.skip(browserName !== "chromium", "Reduced-motion acceptance runs once in Chromium.");

  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/recrutamento");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

  const motion = await page.evaluate(() => {
    const skeleton = document.createElement("div");
    skeleton.className = "candidate-skeleton";
    document.body.append(skeleton);

    const durationInMilliseconds = (value: string) => {
      const duration = parseFloat(value);
      return value.trim().endsWith("ms") ? duration : duration * 1_000;
    };
    const skeletonStyle = getComputedStyle(skeleton);
    const actionStyle = getComputedStyle(document.querySelector(".enlistment-primary-action")!);
    const result = {
      animationDurationMs: durationInMilliseconds(skeletonStyle.animationDuration),
      reducedMotion: matchMedia("(prefers-reduced-motion: reduce)").matches,
      transitionDurationMs: Math.max(
        ...actionStyle.transitionDuration.split(",").map(durationInMilliseconds),
      ),
    };
    skeleton.remove();
    return result;
  });

  expect(motion.reducedMotion).toBe(true);
  expect(motion.animationDurationMs).toBeLessThanOrEqual(0.01);
  expect(motion.transitionDurationMs).toBeLessThanOrEqual(0.01);
});
