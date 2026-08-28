import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ fetch: vi.fn() }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: api.fetch }));
vi.mock("@/app/(command)/actions", () => ({ decideInboxItem: vi.fn() }));

import InboxPage from "./page";

describe("administrative inbox queue contract", () => {
  afterEach(() => { cleanup(); vi.clearAllMocks(); });

  it("requests the selected bounded type and renders the continuation marker", async () => {
    api.fetch.mockResolvedValue({
      items: [{ type: "SERVICE_TICKET", id: 7, data: { ticket_type: "REPORT", requester_discord_id: "9007199254740993", status: "PENDING", inbox_time: 1700000000000 } }],
      limit: 25,
      has_more: true,
    });
    render(await InboxPage({ params: Promise.resolve({}), searchParams: Promise.resolve({ item_type: "SERVICE_TICKET", limit: "25" }) }));
    expect(api.fetch).toHaveBeenCalledWith("/v1/inbox?limit=25&item_type=SERVICE_TICKET");
    expect(screen.getByRole("combobox", { name: "Filtrar por tipo" })).toHaveValue("SERVICE_TICKET");
    expect(screen.getByText(/há mais pendências/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Abrir dossiê do ticket" })).toHaveAttribute("href", "/tickets/7");
    expect(screen.getByText("9007199254740993")).toBeInTheDocument();
  });

  it("falls back to safe defaults for invalid query values", async () => {
    api.fetch.mockResolvedValue({ items: [], limit: 100, has_more: false });
    render(await InboxPage({ params: Promise.resolve({}), searchParams: Promise.resolve({ item_type: "SECRET", limit: "999" }) }));
    expect(api.fetch).toHaveBeenCalledWith("/v1/inbox?limit=100");
    expect(screen.getByText(/este recorte está completo/i)).toBeInTheDocument();
  });
});
