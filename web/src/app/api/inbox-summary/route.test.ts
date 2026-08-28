import { afterEach, describe, expect, it, vi } from "vitest";
const api = vi.hoisted(() => ({ fetch: vi.fn() }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: api.fetch,
  CommandCenterApiError: class extends Error { constructor(message: string, public status: number) { super(message); } },
}));
import { CommandCenterApiError } from "@/lib/api";
import { GET } from "./route";
describe("inbox summary BFF", () => {
  afterEach(() => vi.clearAllMocks());
  it("returns an allowlisted non-cacheable summary", async () => {
    api.fetch.mockResolvedValue({ total: 5, generated_at: 1234, counts: { PRIVATE: 5 }, secret: "hidden" });
    const response = await GET();
    expect(await response.json()).toEqual({ total: 5, generated_at: 1234 });
    expect(response.headers.get("cache-control")).toContain("no-store");
  });
  it.each([401, 403, 500])("sanitizes backend error %s", async (status) => {
    api.fetch.mockRejectedValue(new CommandCenterApiError("sensitive internals", status, "id"));
    const response = await GET();
    expect(response.status).toBe(status === 500 ? 502 : status);
    expect(JSON.stringify(await response.json())).not.toContain("sensitive");
  });
  it.each([-1, 0.5, Number.NaN])("rejects invalid counts %s", async (total) => {
    api.fetch.mockResolvedValue({ total, generated_at: 123 });
    expect((await GET()).status).toBe(502);
  });
});
