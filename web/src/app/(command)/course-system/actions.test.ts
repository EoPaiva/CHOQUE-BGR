import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  commandCenterFetch: vi.fn(),
  revalidatePath: vi.fn(),
}));

vi.mock("next/cache", () => ({ revalidatePath: mocks.revalidatePath }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: mocks.commandCenterFetch }));

import { createCourseDefinition, saveCourseBooster } from "./actions";

const snowflake = "1146622065110171665";

function form(entries: Record<string, string>): FormData {
  const data = new FormData();
  for (const [key, value] of Object.entries(entries)) data.set(key, value);
  return data;
}

describe("course system actions", () => {
  beforeEach(() => {
    mocks.commandCenterFetch.mockReset();
    mocks.revalidatePath.mockReset();
  });

  it("keeps course and booster role snowflakes exact", async () => {
    await createCourseDefinition(form({
      internal_code: "ABORDAGEM",
      name: "Abordagem",
      description: "Curso operacional",
      category_id: "1",
      duration_minute: "60",
      capacity: "20",
      presence_min_percent: "80",
      course_role_id: snowflake,
      course_role_name: "Curso Abordagem",
    }));
    let body = JSON.parse(String(mocks.commandCenterFetch.mock.calls[0][1].body));
    expect(body.course_role_id).toBe(snowflake);

    mocks.commandCenterFetch.mockClear();
    await saveCourseBooster(form({
      enabled: "true",
      booster_role_id: snowflake,
      boosts_for_role: "1",
      promotion_enabled: "false",
      boosts_for_promotion: "2",
      rank_increment: "1",
      max_rank_level: "100",
    }));
    body = JSON.parse(String(mocks.commandCenterFetch.mock.calls[0][1].body));
    expect(body.booster_role_id).toBe(snowflake);
  });
});
