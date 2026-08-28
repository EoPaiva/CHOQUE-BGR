import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
const api = vi.hoisted(() => ({ fetch: vi.fn(), redirect: vi.fn((url: string) => { throw new Error(`REDIRECT:${url}`); }) }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: api.fetch, CommandCenterApiError: class extends Error { constructor(message: string, public status: number, public correlationId: string) { super(message); } } }));
vi.mock("next/navigation", () => ({ redirect: api.redirect }));
import { CommandCenterApiError } from "@/lib/api";
import { canAccessPath, normalizeAccessContext } from "@/lib/access";
import AnalyticsPage from "./page";

const summary = { segment_ms: 3_600_000, adjustment_ms: -600_000, total_ms: 3_000_000, member_count: 2, session_count: 3 };
const session_stats = { count: 3, average_ms: 3_600_000, median_ms: 3_600_000, max_ms: 7_200_000, distribution: [{ key: "under_1h", label: "<1h", count: 1 }, { key: "1_2h", label: "1–2h", count: 1 }, { key: "2_4h", label: "2–4h", count: 1 }, { key: "4_6h", label: "4–6h", count: 0 }, { key: "6_8h", label: "6–8h", count: 0 }, { key: "over_8h", label: "8h+", count: 0 }] };
const new_member_activity = { registered: 10, started_service: 8, reached_5h: 5, reached_10h: 3, eligible_after_30d: 7, active_after_30d: 4 };
const retention = { grain: "month", criterion: "at_least_one_valid_segment", periods: [{ start_at: 1_699_000_000_000, end_at: 1_699_086_400_000, active_count: 4, next_active_count: 3, retained_count: 3, retention_percent: 75 }] };
const records = { max_hours_day_ms: 7_200_000, max_simultaneous_members: 3, max_weekly_activity_ms: 21_600_000, max_active_members_day: 4, max_sessions_day: 5, longest_active_day_streak: 6 };
const payload = { generated_at: 1_700_000_000_000, timezone: "America/Sao_Paulo", origin: "canonical.shift_segments", coverage: "stored_records_only", period: "30d", granularity: "day", start_at: 1_699_000_000_000, end_at: 1_700_000_000_000, has_records: true, summary, session_stats, new_member_activity, retention, records, periods: [{ start_at: 1_699_000_000_000, end_at: 1_699_086_400_000, ...summary }], comparison: { start_at: 1_698_000_000_000, end_at: 1_699_000_000_000, previous: { ...summary, total_ms: 0 }, delta_ms: 3_000_000, change_percent: null } };

describe("Analytics Global", () => {
  afterEach(() => { cleanup(); vi.clearAllMocks(); });
  it("queries canonical aggregates with defaults and keeps manual adjustments out of the chart", async () => {
    api.fetch.mockResolvedValue(payload);
    render(await AnalyticsPage());
    expect(api.fetch).toHaveBeenCalledWith("/v1/analytics/activity?period=30d&granularity=day");
    expect(screen.getByRole("heading", { name: "Analytics Global" })).toBeInTheDocument();
    expect(screen.getByText("−10m")).toBeInTheDocument();
    expect(screen.getByText("Sem base")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Analytics de sessões" })).toBeInTheDocument();
    expect(screen.getByText("MAIOR SESSÃO")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Novos membros e atividade" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Retenção mensal" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Recordes globais" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /Horas em segmentos/ })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Intervalo detalhado"), { target: { value: "0" } });
    expect(screen.getByRole("status")).toHaveTextContent("1h 00m · 2 militares · 3 sessões");
    fireEvent.change(screen.getByLabelText("Métrica"), { target: { value: "session_count" } });
    expect(screen.getByRole("img", { name: /Sessões com atividade/ })).toBeInTheDocument();
    expect(screen.getByText(/Uma sessão pode aparecer em mais de um intervalo/)).toBeInTheDocument();
    const tickLabels = Array.from(screen.getByRole("img").querySelectorAll('text[text-anchor="end"]')).map((text) => text.textContent);
    expect(tickLabels).toEqual(["0", "1", "2", "3"]);
    fireEvent.click(screen.getByRole("button", { name: "Soltar detalhe" }));
    expect(screen.getByRole("status")).toHaveTextContent("Explore o histórico");
    expect(screen.getByText("Consultar tabela completa")).toBeInTheDocument();
    cleanup();
    api.fetch.mockResolvedValue({ ...payload, periods: [{ ...payload.periods[0], segment_ms: 3_600_000_000 }] });
    render(await AnalyticsPage());
    expect(screen.getByRole("img").textContent).toMatch(/1\s+mil h/);
  });
  it("sends custom dates only in custom mode, ignores repeated query keys and uses month for all", async () => {
    api.fetch.mockResolvedValue({ ...payload, comparison: null });
    render(await AnalyticsPage({ searchParams: Promise.resolve({ period: "custom", granularity: "week", start: "2026-08-01", end: "2026-08-20" }) }));
    expect(api.fetch).toHaveBeenLastCalledWith("/v1/analytics/activity?period=custom&granularity=week&start=2026-08-01&end=2026-08-20");
    cleanup();
    render(await AnalyticsPage({ searchParams: Promise.resolve({ period: "all", startstart: "bad" }) }));
    expect(api.fetch).toHaveBeenLastCalledWith("/v1/analytics/activity?period=all&granularity=month");
    cleanup();
    render(await AnalyticsPage({ searchParams: Promise.resolve({ period: ["24h", "all"] }) }));
    expect(api.fetch).toHaveBeenLastCalledWith("/v1/analytics/activity?period=30d&granularity=day");
  });
  it("distinguishes no stored data, input failure, forbidden access and upstream outage", async () => {
    api.fetch.mockResolvedValue({ ...payload, has_records: false });
    render(await AnalyticsPage());
    expect(screen.getByRole("status")).toHaveTextContent("Sem registros no recorte");
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    cleanup();
    api.fetch.mockRejectedValue(new CommandCenterApiError("bad", 422, "test"));
    render(await AnalyticsPage());
    expect(screen.getByRole("alert")).toHaveTextContent("400 intervalos");
    expect(screen.queryByText("TOTAL AJUSTADO")).not.toBeInTheDocument();
    api.fetch.mockRejectedValue(new CommandCenterApiError("forbidden", 403, "test"));
    await expect(AnalyticsPage()).rejects.toThrow("REDIRECT:/access-denied");
    api.fetch.mockRejectedValue(new CommandCenterApiError("unavailable", 503, "test"));
    await expect(AnalyticsPage()).rejects.toThrow("unavailable");
  });
  it("requires reports.view for the new route", () => {
    const identity = { member: { discord_id: 42, mta_nick: "Test", status: "ACTIVE" } };
    const viewer = normalizeAccessContext({ ...identity, access: { permissions: ["reports.view"] } });
    const noAccess = normalizeAccessContext({ ...identity, access: { permissions: [] } });
    expect(canAccessPath(viewer, "/analytics")).toBe(true);
    expect(canAccessPath(noAccess, "/analytics")).toBe(false);
  });
  it("keeps navigation available when the backend has not received the new endpoint", async () => {
    api.fetch.mockRejectedValue(new CommandCenterApiError("not found", 404, "test"));
    render(await AnalyticsPage());
    expect(screen.getByRole("alert")).toHaveTextContent("ainda não está disponível na API deste ambiente");
    expect(screen.getByRole("link", { name: "Relatórios operacionais" })).toHaveAttribute("href", "/reports");
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.queryByText("TOTAL AJUSTADO")).not.toBeInTheDocument();
    expect(screen.queryByText("Sem registros no recorte")).not.toBeInTheDocument();
  });
});
