import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ fetch: vi.fn() }));
vi.mock("@/lib/api", () => ({ commandCenterFetch: api.fetch }));
vi.mock("../actions", () => ({ updateTicketConfiguration: vi.fn() }));

import TicketOperationsPage from "./page";
import TicketDossierPage from "./[id]/page";

const operations = {
  counts: { REPORT: 1, OTHER: 0 },
  tickets: [{ id: 7, ticket_type: "REPORT", status: "PENDING", priority: "URGENT", claimed_by: null, channel_id: "9007199254740993", updated_at: 1700000000000 }],
  rooms: [], configuration: {}, resources: { roles: [], channels: [], categories: [] },
  validation: { ready: true, hierarchy_valid: true, blockers: [] },
};

const dossier = {
  id: 7, ticket_type: "REPORT", status: "IN_REVIEW", priority: "HIGH", version: 2,
  requester_id: "9007199254740993", subject_id: "9007199254740994", claimed_by: "8789",
  claimed_at: 1700000000100, reviewed_by: null, reviewed_at: null, review_reason: null,
  submitted_at: 1700000000000, updated_at: 1700000000100,
  payload: { details: "Relato factual", evidence: "evidence locator" },
  room: { status: "OPEN", channel_id: "9007199254740995", control_message_id: "11", active_category_id: null, archive_category_id: null, responsible_role_id: null, closed_at: null, close_reason: null, reopened_at: null },
  participants: [{ discord_id: "9007199254740996", added_by: "8789", added_at: 1700000000050 }],
  history: [{ id: 1, event_type: "ROOM_CREATED", actor_id: "8789", created_at: 1700000000000, reason: null }],
  history_has_more: false, transcripts: [{ id: 3, generated_by: "8789", reason: "QA", message_count: 4, format_version: 1, created_at: 1700000000080 }], transcripts_has_more: false, transfer: null,
};

describe("ticket operations and dossier", () => {
  afterEach(() => { cleanup(); vi.clearAllMocks(); });

  it("links non-transfer rows to a specialized ticket dossier and keeps IDs lossless", async () => {
    api.fetch.mockResolvedValue(operations);
    render(await TicketOperationsPage());
    expect(screen.getByRole("link", { name: "TCK-0007" })).toHaveAttribute("href", "/tickets/7");
    expect(screen.getByText("9007199254740993")).toBeInTheDocument();
  });

  it("renders the private room, participants, transcript metadata and factual timeline", async () => {
    api.fetch.mockResolvedValue(dossier);
    render(await TicketDossierPage({ params: Promise.resolve({ id: "7" }) }));
    expect(screen.getByText("9007199254740993")).toBeInTheDocument();
    expect(screen.getByText("Relato factual")).toBeInTheDocument();
    expect(screen.getByText(/4 mensagens/)).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Histórico do ticket" })).toBeInTheDocument();
    expect(screen.getByText(/controle privado do Discord/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Encerrar atendimento" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Devolver à fila" })).toBeInTheDocument();
  });
});
