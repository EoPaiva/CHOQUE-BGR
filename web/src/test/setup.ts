import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { setImmediate } from "node:timers/promises";
import { afterAll, afterEach } from "vitest";

// Vitest globals are disabled, so Testing Library cannot register auto-cleanup.
afterEach(cleanup);

// React's scheduler may still hold passive-effect callbacks after unmounting.
// Drain the immediate queue before jsdom removes window; do not hide errors.
afterAll(async () => {
  await setImmediate();
});
