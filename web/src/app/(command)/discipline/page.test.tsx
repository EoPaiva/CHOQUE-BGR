import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ commandCenterFetch: vi.fn(), getAccessContext: vi.fn() }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: api.commandCenterFetch, getAccessContext: api.getAccessContext }));

import DisciplinePage from "./page";

const observedAt = 1_700_000_000_000;
const measure = {
  id: 1, discord_id: "9007199254740993", mta_nick: "Sentinela", rank_name: "Soldado",
  punishment_type: "WARNING", warning_type: "GRAVE", severity: "GRAVE",
  status: "ACTIVE", reason: "Decisão humana registrada", starts_at: observedAt - 3_600_000,
  ends_at: observedAt + 3_600_000, created_at: observedAt - 3_600_000,
  fulfilled_at: null, fulfilled_reason: null, revoked_at: null, revoke_reason: null,
};

async function show(measures: Record<string, unknown>[] = [measure]) {
  api.commandCenterFetch.mockResolvedValue({
    generated_at: observedAt, limits: { occurrences: 25, measures: 100 }, measures,
    occurrences: [{ id: 9, discord_id: "9007199254740993", mta_nick: "Sentinela",
      description: "Relato pendente de apuração", status: "OPEN", created_at: observedAt }],
  });
  render(await DisciplinePage());
}

describe("discipline command surface", () => {
  afterEach(() => { cleanup(); vi.clearAllMocks(); });
  beforeEach(() => { api.getAccessContext.mockResolvedValue({ permissions: [] }); });

  it("shows factual severity counts and explicit query limits without disciplinary actions", async () => {
    await show([
      measure, { ...measure, id: 2, severity: "LEVE" },
      { ...measure, id: 3, severity: "MODERADA" },
      { ...measure, id: 4, severity: "GRAVISSIMA" },
      { ...measure, id: 5, severity: "GRAVE", status: "REVOKED" },
    ]);
    expect(api.commandCenterFetch).toHaveBeenCalledWith("/v1/discipline");
    const counts = screen.getByRole("list", { name: "ADVs ativas por gravidade neste recorte" });
    for (const name of ["Leve", "Moderada", "Grave", "Gravíssima"]) {
      const item = within(counts).getByText(name).closest("li")!;
      expect(within(item).getByText("1")).toBeInTheDocument();
    }
    expect(screen.getByText(/até 25 ocorrências abertas e 100 medidas/i)).toBeInTheDocument();
    expect(screen.getByText(/não representam totais globais/i)).toBeInTheDocument();
    expect(screen.getByText(/decisões disciplinares permanecem nos fluxos autorizados do Discord/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /aplicar|revogar|cumprir|arquivar/i })).not.toBeInTheDocument();
  });

  it("shows versioned decisions only to authorized discipline managers", async () => {
    api.getAccessContext.mockResolvedValue({ permissions: ["discipline.manage"] });
    await show([{ ...measure, version: 7 }]);
    expect(screen.getByRole("button", { name: "Cumprir advertência" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Revogar medida" })).toBeInTheDocument();
    expect(screen.getAllByDisplayValue("7")).toHaveLength(2);
  });

  it("renders native details and only persisted chronology, not a predicted expiration event", async () => {
    await show();
    const details = screen.getByRole("group", { name: "Detalhes de ADV-0001" });
    expect(details.tagName).toBe("DETAILS");
    expect(details).toHaveAttribute("open");
    expect(within(details).getByText("Decisão humana registrada")).toBeInTheDocument();
    const timeline = within(details).getByRole("list", { name: "Histórico de ADV-0001" });
    expect(within(timeline).getByText("Registro da medida")).toBeInTheDocument();
    expect(within(timeline).queryByText(/expiração/i)).not.toBeInTheDocument();
    expect(timeline.querySelector("time")).toHaveAttribute("datetime", "2023-11-14T21:13:20.000Z");
    expect(within(details).getByText("1h 00m restantes no snapshot")).toBeInTheDocument();
    fireEvent.click(details.querySelector("summary")!);
    expect(details).not.toHaveAttribute("open");
  });

  it.each([
    [null, "Sem prazo definido"],
    [observedAt, "Prazo atingido; aguardando atualização do status"],
    [observedAt - 1, "Prazo atingido; aguardando atualização do status"],
    [observedAt + 30_000, "Menos de 1 min restante no snapshot"],
  ])("handles expiry %s without changing the canonical ACTIVE status", async (endsAt, expected) => {
    await show([{ ...measure, ends_at: endsAt }]);
    const details = screen.getByRole("group", { name: "Detalhes de ADV-0001" });
    expect(within(details).getByText(expected)).toBeInTheDocument();
    expect(within(details).getByText("Ativa")).toBeInTheDocument();
    expect(within(details).queryByText("Expirada")).not.toBeInTheDocument();
  });

  it.each([
    ["FULFILLED", "Cumprida", "fulfilled_at", "fulfilled_reason", "Cumprimento registrado"],
    ["REVOKED", "Revogada", "revoked_at", "revoke_reason", "Revogação registrada"],
  ])("shows the recorded %s event and reason without a countdown", async (status, name, atKey, reasonKey, event) => {
    await show([{ ...measure, status, [atKey]: observedAt - 1, [reasonKey]: "Motivo da decisão final" }]);
    const details = screen.getByRole("group", { name: "Detalhes de ADV-0001" });
    expect(within(details).getByText(name)).toBeInTheDocument();
    expect(within(details).getByText(event)).toBeInTheDocument();
    expect(within(details).getByText("Motivo da decisão final")).toBeInTheDocument();
    expect(within(details).queryByText(/restantes no snapshot/)).not.toBeInTheDocument();
  });

  it("keeps null severity unknown and does not classify suspension as an ADV", async () => {
    await show([{ ...measure, severity: null }, { ...measure, id: 2, punishment_type: "SUSPENSION", severity: null, status: "SCHEDULED" }]);
    expect(screen.getByText("1 ADV(s) ativa(s) sem gravidade informada neste recorte.")).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Detalhes de MED-0002" })).toHaveTextContent("Suspensão");
    expect(screen.getByRole("group", { name: "Detalhes de MED-0002" })).toHaveTextContent("Agendada");
  });

  it("does not invent the processing time of an expired measure", async () => {
    await show([{ ...measure, status: "EXPIRED", ends_at: observedAt - 1 }]);
    const details = screen.getByRole("group", { name: "Detalhes de ADV-0001" });
    expect(within(details).getByText("Expirada")).toBeInTheDocument();
    expect(within(details).getByText(/horário de processamento não informado/i)).toBeInTheDocument();
    expect(within(details).getByRole("list", { name: "Histórico de ADV-0001" }).querySelectorAll("li")).toHaveLength(1);
  });

  it("accepts the previous API response without fabricating a snapshot countdown", async () => {
    api.commandCenterFetch.mockResolvedValue({ occurrences: [], measures: [measure] });
    render(await DisciplinePage());
    expect(screen.getByText("Contagem indisponível sem snapshot datado")).toBeInTheDocument();
    expect(screen.getByText(/até 25 ocorrências abertas e 100 medidas/i)).toBeInTheDocument();
  });

  it("distinguishes a factual empty snapshot from an unavailable request", async () => {
    api.commandCenterFetch.mockResolvedValue({ generated_at: observedAt,
      limits: { occurrences: 25, measures: 100 }, occurrences: [], measures: [] });
    render(await DisciplinePage());
    expect(screen.getByText("Nenhuma medida neste recorte")).toBeInTheDocument();
    expect(screen.getByText("Nenhuma ocorrência aberta neste recorte")).toBeInTheDocument();
    cleanup();
    api.commandCenterFetch.mockRejectedValue(new Error("indisponível"));
    await expect(DisciplinePage()).rejects.toThrow("indisponível");
  });
});
