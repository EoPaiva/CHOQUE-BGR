import { render, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ commandCenterFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ commandCenterFetch: api.commandCenterFetch }));

import AuditPage from "./page";

function pageProps(limit?: string | string[]): PageProps<"/audit"> {
  return {
    params: Promise.resolve({}),
    searchParams: Promise.resolve(limit === undefined ? {} : { limit }),
  };
}

describe("audit factual chronology", () => {
  afterEach(() => vi.clearAllMocks());

  it("forwards a supported limit and preserves every public audit field", async () => {
    api.commandCenterFetch.mockResolvedValue([{
      action: "MEMBER_PROMOTION",
      actor_id: 123,
      after_json: "conteudo-interno-depois",
      before_json: "conteudo-interno-antes",
      correlation_id: "corr-123",
      created_at: Date.parse("2026-08-27T05:29:00.000Z"),
      delivery_status: "DELIVERED",
      id: 41,
      reason: "Mérito operacional comprovado",
      target_id: 456,
    }]);

    const view = render(await AuditPage(pageProps("250")));
    const page = within(view.container);
    const filters = page.getByRole("form", { name: "Filtros da auditoria" });
    const chronology = page.getByRole("list", { name: "Registros recentes de auditoria" });
    const event = within(chronology).getByRole("listitem");
    const eventTime = event.querySelector("time");

    expect(api.commandCenterFetch).toHaveBeenCalledWith("/v1/audit?limit=250");
    expect(within(filters).getByRole("combobox", { name: "Selecionar quantidade de registros" })).toHaveValue("250");
    expect(event).toHaveTextContent("MEMBER PROMOTION");
    expect(event).toHaveTextContent("Responsável 123");
    expect(event).toHaveTextContent("Alvo 456");
    expect(event).toHaveTextContent("Motivo Mérito operacional comprovado");
    expect(event).toHaveTextContent("Entrega DELIVERED");
    expect(event).toHaveTextContent("Correlação corr-123");
    expect(eventTime).toHaveAttribute("dateTime", "2026-08-27T05:29:00.000Z");
    expect(eventTime).toHaveTextContent("27 de ago., 02:29");
    expect(view.container).not.toHaveTextContent("conteudo-interno-antes");
    expect(view.container).not.toHaveTextContent("conteudo-interno-depois");
  });

  it("falls back safely when the requested limit is unsupported", async () => {
    api.commandCenterFetch.mockResolvedValue([]);

    const view = render(await AuditPage(pageProps("251")));
    const page = within(view.container);
    const filters = page.getByRole("form", { name: "Filtros da auditoria" });

    expect(api.commandCenterFetch).toHaveBeenCalledWith("/v1/audit?limit=150");
    expect(within(filters).getByRole("combobox", { name: "Selecionar quantidade de registros" })).toHaveValue("150");
    expect(page.getByRole("status")).toHaveTextContent("Nenhum registro de auditoria encontrado.");
  });
});
