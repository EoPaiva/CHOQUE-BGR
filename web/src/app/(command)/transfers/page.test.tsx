import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { normalizeAccessContext } from "@/lib/access";

const api = vi.hoisted(() => ({ fetch: vi.fn(), context: vi.fn() }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: api.fetch, getAccessContext: api.context }));
vi.mock("./actions", () => ({ decideTransfer: vi.fn(), decideTransferRegistration: vi.fn() }));

import TransfersPage from "./page";
import TransferPage from "./[id]/page";

const row = {
  ticket_id: 9, protocol: "TRF-8123-000009", requester_id: "1541908574463070311",
  mta_nick: "Transferido_Teste", character_id: "99", origin_organization: "Polícia Militar", origin_rank: "Cabo",
  motivation: "Mudança de unidade.", status: "PENDING", ticket_status: "PENDING", assigned_to: null,
  version: 1, created_at: 1_700_000_000_000, updated_at: 1_700_000_000_000,
  approved_rank: null, decided_by: null, decided_at: null, decision_reason: null,
  applied_by: null, applied_at: null, registration: null, max_rank_level_snapshot: null,
  rank_options: [{ id: 2, name: "Soldado", level: 2 }], history_has_more: false,
  history: [{ id: 1, event_type: "SUBMITTED", actor_id: "1541908574463070311", created_at: 1_700_000_000_000, reason: null }],
};

describe("transfer queue and dossier", () => {
  beforeEach(() => { api.context.mockResolvedValue(normalizeAccessContext({ permissions: ["ticket.review", "recruitment.review"] })); });
  afterEach(() => { cleanup(); vi.clearAllMocks(); });

  it("labels the limited queue, keeps IDs lossless and routes to the dossier", async () => {
    api.fetch.mockResolvedValue({ items: [row], limit: 100, has_more: true });
    render(await TransfersPage({ searchParams: Promise.resolve({ status: "ALL" }) }));
    expect(api.fetch).toHaveBeenCalledWith("/v1/transfers?status=ALL");
    expect(screen.getByRole("link", { name: /TRF-8123-000009/ })).toHaveAttribute("href", "/transfers/9");
    expect(screen.getByText(/há mais protocolos/i)).toBeInTheDocument();
    expect(screen.getByText(/Cabo/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /aprovar/i })).not.toBeInTheDocument();
  });

  it("renders only the first decision for pending transfers, with confirmation and allowed ranks", async () => {
    api.fetch.mockResolvedValue(row);
    render(await TransferPage({ params: Promise.resolve({ id: "9" }) }));
    expect(screen.getByText("1541908574463070311")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: /Patente autorizada/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Aprovar transferência" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Aprovar cadastro" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Confirmação")).toBeRequired();
    expect(screen.getByRole("list", { name: "Histórico do protocolo" })).toBeInTheDocument();
    expect(screen.getByText(/ainda não cria vínculo/i)).toBeInTheDocument();
  });

  it("shows the second decision separately with its fixed rank and the stage permission", async () => {
    api.fetch.mockResolvedValue({ ...row, status: "APPROVED", version: 2, approved_rank: { id: 2, name: "Soldado", level: 2 }, registration: { status: "PENDING" } });
    render(await TransferPage({ params: Promise.resolve({ id: "9" }) }));
    expect(screen.getByRole("button", { name: "Aprovar cadastro" })).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Aprovar transferência" })).not.toBeInTheDocument();
    cleanup();
    api.context.mockResolvedValue(normalizeAccessContext({ permissions: ["ticket.review"] }));
    render(await TransferPage({ params: Promise.resolve({ id: "9" }) }));
    expect(screen.queryByRole("button", { name: "Aprovar cadastro" })).not.toBeInTheDocument();
    expect(screen.getByText(/sem permissão para decidir o cadastro/i)).toBeInTheDocument();
  });

  it("never offers decisions for applied or historical legacy cases", async () => {
    for (const status of ["APPLIED", "LEGACY_APPROVED", "CANCELLED", "REJECTED"]) {
      api.fetch.mockResolvedValue({ ...row, status });
      render(await TransferPage({ params: Promise.resolve({ id: "9" }) }));
      expect(screen.queryByRole("button", { name: /aprovar/i })).not.toBeInTheDocument();
      cleanup();
    }
  });

  it("has an explicit empty state and does not turn an API failure into an empty queue", async () => {
    api.fetch.mockResolvedValue({ items: [], limit: 100, has_more: false });
    render(await TransfersPage({ searchParams: Promise.resolve({}) }));
    expect(screen.getByText("Nenhuma transferência neste recorte")).toBeInTheDocument();
    api.fetch.mockRejectedValue(new Error("indisponível"));
    await expect(TransfersPage({ searchParams: Promise.resolve({}) })).rejects.toThrow("indisponível");
  });
});
