import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ commandCenterFetch: vi.fn() }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: api.commandCenterFetch }));

import { GET } from "./route";

describe("reports export route", () => {
  afterEach(() => vi.clearAllMocks());

  it("exports only bounded canonical weekly fields as CSV", async () => {
    api.commandCenterFetch.mockResolvedValue({
      generated_at: 1_700_000_000_000,
      timezone: "=cmd",
      origin: "canonical.activity",
      weekly_history: [{
        end_at: 2,
        goal_minutes: 100,
        member_count: 2,
        start_at: 1,
        statuses: { EXEMPT: 0, FULFILLED: 1, NEAR: 1, NOT_MET: 0 },
        total_ms: 90_000,
      }],
    });

    const response = await GET(new Request("http://localhost/api/reports/export?weeks=12"));
    const text = await response.text();

    expect(response.status).toBe(200);
    expect(response.headers.get("content-type")).toContain("text/csv");
    expect(response.headers.get("content-disposition")).toContain("relatorios-semanais-12.csv");
    expect(api.commandCenterFetch).toHaveBeenCalledWith("/v1/reports?weeks=12");
    expect(text).toContain("generated_at,timezone,origin,start_at,end_at,total_ms");
    expect(text).toContain("1700000000000,'=cmd,canonical.activity,1,2,90000,2,100,1,1,0,0");
    expect(text).not.toContain("payload_json");
  });

  it("falls back to the default bounded window for unsupported input", async () => {
    api.commandCenterFetch.mockResolvedValue({ weekly_history: [] });

    const response = await GET(new Request("http://localhost/api/reports/export?weeks=999"));

    expect(response.status).toBe(200);
    expect(api.commandCenterFetch).toHaveBeenCalledWith("/v1/reports?weeks=8");
  });
});
