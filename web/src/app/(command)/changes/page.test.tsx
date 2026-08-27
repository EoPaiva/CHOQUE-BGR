import { render, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ commandCenterFetch: vi.fn() }));

vi.mock("@/lib/api", () => ({ commandCenterFetch: api.commandCenterFetch }));

import ChangesPage from "./page";

function pageProps(days?: string | string[]): PageProps<"/changes"> {
  return {
    params: Promise.resolve({}),
    searchParams: Promise.resolve(days === undefined ? {} : { days }),
  };
}

describe("changes factual timeline", () => {
  afterEach(() => vi.clearAllMocks());

  it("forwards a supported period and renders only factual event fields", async () => {
    api.commandCenterFetch.mockResolvedValue({
      period_days: 30,
      since: Date.parse("2026-07-28T05:29:00.000Z"),
      counts: { PROMOTION: 1 },
      events: [{
        id: 1,
        created_at: Date.parse("2026-08-27T05:29:00.000Z"),
        event_type: "PROMOTION",
        aggregate_type: "MEMBER",
        aggregate_id: 7,
        payload_json: "conteudo-interno-nao-exibivel",
      }],
    });

    const view = render(await ChangesPage(pageProps("30")));
    const page = within(view.container);
    const filters = page.getByRole("form", { name: "Filtros do histórico de mudanças" });
    const timeline = page.getByRole("list", { name: "Linha de mudanças" });
    const event = within(timeline).getByRole("listitem");
    const eventTime = event.querySelector("time");

    expect(api.commandCenterFetch).toHaveBeenCalledWith("/v1/changes?days=30");
    expect(within(filters).getByRole("combobox", { name: "Selecionar período" })).toHaveValue("30");
    expect(event).toHaveTextContent("PROMOTION · MEMBER · 7");
    expect(eventTime).toHaveAttribute("dateTime", "2026-08-27T05:29:00.000Z");
    expect(eventTime).toHaveTextContent("27 de ago., 02:29");
    expect(view.container).not.toHaveTextContent("conteudo-interno-nao-exibivel");
  });

  it("falls back safely when the requested period is unsupported", async () => {
    api.commandCenterFetch.mockResolvedValue({
      period_days: 7,
      since: Date.parse("2026-08-20T05:29:00.000Z"),
      counts: {},
      events: [],
    });

    const view = render(await ChangesPage(pageProps("90")));
    const page = within(view.container);
    const filters = page.getByRole("form", { name: "Filtros do histórico de mudanças" });

    expect(api.commandCenterFetch).toHaveBeenCalledWith("/v1/changes?days=7");
    expect(within(filters).getByRole("combobox", { name: "Selecionar período" })).toHaveValue("7");
    expect(page.getByRole("status")).toHaveTextContent("Nenhuma mudança registrada neste período.");
  });
});
