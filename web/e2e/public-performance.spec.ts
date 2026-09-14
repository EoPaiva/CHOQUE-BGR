import { expect, test } from "@playwright/test";

const surfaces = [
  { path: "/", slug: "home" },
  { path: "/login", slug: "login" },
  { path: "/recrutamento", slug: "recrutamento" },
  { path: "/access-denied", slug: "access-denied" },
] as const;

const budgets = {
  cls: 0.1,
  initialJavaScriptBytes: 250 * 1024,
  lcpMs: 2_500,
  pollingQuietWindowMs: 5_500,
  resourceCount: 32,
  totalEncodedBytes: 750 * 1024,
} as const;

type PerformanceSnapshot = {
  cls: number;
  initialJavaScriptBytes: number;
  lcpMs: number;
  resourceCount: number;
  totalEncodedBytes: number;
};

test("public surfaces stay within the pre-chart performance budgets", async ({ baseURL, browser }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop-chromium", "The deterministic performance gate runs once in Chromium.");
  expect(baseURL, "the performance gate requires a configured baseURL").toBeTruthy();

  const snapshots: Record<string, PerformanceSnapshot> = {};

  for (const surface of surfaces) {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
    await context.addInitScript(() => {
      const target = window as typeof window & { __CHOQUE_PERFORMANCE__?: { cls: number; lcpMs: number } };
      target.__CHOQUE_PERFORMANCE__ = { cls: 0, lcpMs: 0 };

      new PerformanceObserver((list) => {
        const entries = list.getEntries();
        const latest = entries.at(-1);
        if (latest && target.__CHOQUE_PERFORMANCE__) target.__CHOQUE_PERFORMANCE__.lcpMs = latest.startTime;
      }).observe({ buffered: true, type: "largest-contentful-paint" });

      new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) {
          const shift = entry as PerformanceEntry & { hadRecentInput?: boolean; value?: number };
          if (!shift.hadRecentInput && target.__CHOQUE_PERFORMANCE__) {
            target.__CHOQUE_PERFORMANCE__.cls += shift.value ?? 0;
          }
        }
      }).observe({ buffered: true, type: "layout-shift" });
    });

    const page = await context.newPage();
    const requestsAfterSettled: string[] = [];
    let settled = false;
    page.on("request", (request) => {
      if (settled && ["fetch", "xhr"].includes(request.resourceType())) {
        requestsAfterSettled.push(`${request.method()} ${request.url()}`);
      }
    });

    const response = await page.goto(new URL(surface.path, baseURL!).toString(), { waitUntil: "networkidle" });
    expect(response?.status(), `${surface.path} must load before metrics are collected`).toBe(200);
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(750);

    const snapshot = await page.evaluate(() => {
      const vitals = (window as typeof window & {
        __CHOQUE_PERFORMANCE__?: { cls: number; lcpMs: number };
      }).__CHOQUE_PERFORMANCE__ ?? { cls: 0, lcpMs: 0 };
      const navigation = performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming | undefined;
      const resources = performance.getEntriesByType("resource") as PerformanceResourceTiming[];
      const scripts = resources.filter((entry) => entry.initiatorType === "script" || entry.name.endsWith(".js"));
      return {
        cls: vitals.cls,
        initialJavaScriptBytes: scripts.reduce((total, entry) => total + entry.encodedBodySize, 0),
        lcpMs: vitals.lcpMs,
        resourceCount: resources.length,
        totalEncodedBytes: (navigation?.encodedBodySize ?? 0)
          + resources.reduce((total, entry) => total + entry.encodedBodySize, 0),
      };
    });
    snapshots[surface.slug] = snapshot;

    expect(snapshot.lcpMs, `${surface.path} must expose an LCP measurement; ${JSON.stringify(snapshot)}`).toBeGreaterThan(0);
    expect(snapshot.lcpMs, `${surface.path} exceeds the LCP budget; ${JSON.stringify(snapshot)}`).toBeLessThanOrEqual(budgets.lcpMs);
    expect(snapshot.cls, `${surface.path} exceeds the CLS budget; ${JSON.stringify(snapshot)}`).toBeLessThanOrEqual(budgets.cls);
    expect(
      snapshot.initialJavaScriptBytes,
      `${surface.path} exceeds the initial JavaScript budget; ${JSON.stringify(snapshot)}`,
    ).toBeLessThanOrEqual(budgets.initialJavaScriptBytes);
    expect(snapshot.resourceCount, `${surface.path} exceeds the resource-count budget; ${JSON.stringify(snapshot)}`).toBeLessThanOrEqual(budgets.resourceCount);
    expect(snapshot.totalEncodedBytes, `${surface.path} exceeds the transfer budget; ${JSON.stringify(snapshot)}`).toBeLessThanOrEqual(budgets.totalEncodedBytes);

    settled = true;
    await page.waitForTimeout(budgets.pollingQuietWindowMs);
    expect(requestsAfterSettled, `${surface.path} must not poll after becoming idle`).toEqual([]);
    await context.close();
  }

  await testInfo.attach("public-performance-snapshots", {
    body: Buffer.from(JSON.stringify({ budgets, snapshots }, null, 2)),
    contentType: "application/json",
  });
  console.info(`PUBLIC_PERFORMANCE ${JSON.stringify({ budgets, snapshots })}`);
});
