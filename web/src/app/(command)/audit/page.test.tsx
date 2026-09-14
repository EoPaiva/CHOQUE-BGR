import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ fetch: vi.fn() }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: api.fetch }));

import AuditPage from "./page";

describe("audit timeline", () => {
  afterEach(() => vi.clearAllMocks());

  it("sends filters and exposes only safe expandable details", async () => {
    const createdAt = Date.parse("2026-09-14T12:00:00.000Z");
    api.fetch.mockResolvedValue([{
      id: 1,
      correlation_id: "audit-091",
      action: "PROMOTION_APPROVED",
      actor_id: "222222222222222222",
      target_id: "700000000000000001",
      reason: "Decisão registrada",
      created_at: createdAt,
      delivery_status: "DELIVERED",
      delivered_at: createdAt + 1_000,
    }]);

    const view = render(await AuditPage({ searchParams: Promise.resolve({
      days: "30",
      action: "promotion_approved",
      actor_id: "222222222222222222",
      target_id: "700000000000000001",
      delivery_status: "DELIVERED",
      search: "audit-091",
    }) }));

    expect(api.fetch).toHaveBeenCalledWith(
      "/v1/audit?days=30&limit=150&action=promotion_approved&actor_id=222222222222222222&target_id=700000000000000001&delivery_status=DELIVERED&search=audit-091",
    );
    expect(screen.getByRole("link", { name: "30d" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Limpar" })).toHaveAttribute("href", "/audit?days=30");
    const timeline = screen.getByRole("list", { name: "Linha temporal de auditoria" });
    expect(within(timeline).getByText("PROMOTION APPROVED")).toBeInTheDocument();
    expect(within(timeline).getByText("audit-091")).toBeInTheDocument();
    expect(view.container).not.toHaveTextContent("before_json");
    expect(view.container).not.toHaveTextContent("last_error");
  });

  it("shows an explicit empty filtered state", async () => {
    api.fetch.mockResolvedValue([]);
    render(await AuditPage({ searchParams: Promise.resolve({ search: "inexistente" }) }));
    expect(screen.getByText("Nenhum registro encontrado")).toBeInTheDocument();
    expect(screen.getByText("Revise os filtros ou amplie o período consultado.")).toBeInTheDocument();
  });
});
