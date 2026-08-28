import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/app/(command)/actions", () => ({ decideInboxItem: vi.fn() }));

import { InboxWorkspace } from "./inbox-workspace";

describe("administrative inbox workspace", () => {
  afterEach(cleanup);
  it.each([
    { type: "SERVICE_TICKET", id: 7, data: { ticket_type: "TRANSFER", status: "PENDING" } },
    { type: "MEMBER_APPLICATION", id: 8, data: { transfer_ticket_id: 7, status: "PENDING" } },
  ])("routes $type transfer decisions to the versioned dossier", (item) => {
    const view = render(<InboxWorkspace items={[item]} />);
    expect(within(view.container).getByRole("link", { name: "Abrir dossiê de transferência" })).toHaveAttribute("href", "/transfers/7");
    expect(within(view.container).queryByRole("button", { name: "Aprovar" })).not.toBeInTheDocument();
  });

  it("routes ordinary tickets and course applications without a duplicate decision form", () => {
    const view = render(<InboxWorkspace items={[
      { type: "SERVICE_TICKET", id: 11, data: { ticket_type: "REPORT", status: "IN_REVIEW" } },
      { type: "COURSE_APPLICATION", id: 12, data: { status: "PENDING" } },
    ]} />);
    expect(within(view.container).getByRole("link", { name: "Abrir dossiê do ticket" })).toHaveAttribute("href", "/tickets/11");
    fireEvent.click(within(view.container).getAllByRole("button")[1]);
    expect(within(view.container).getByRole("link", { name: "Abrir treinamentos" })).toHaveAttribute("href", "/trainings");
    expect(within(view.container).queryByRole("button", { name: "Aprovar" })).not.toBeInTheDocument();
  });

  it("announces that the bounded slice has more processes", () => {
    render(<InboxWorkspace hasMore items={[{ type: "ADMIN_REQUEST", id: 1, data: { status: "PENDING" } }]} />);
    expect(screen.getByText(/há mais processos além deste recorte/i)).toBeInTheDocument();
  });

  it("exposes pending processes as a semantic list of selection buttons", () => {
    render(<InboxWorkspace items={[
      { type: "TRANSFER", id: 3, data: { mta_nick: "Sentinela", status: "PENDING" } },
      { type: "SHIFT_REVIEW", id: 4, data: { mta_nick: "Batedor", status: "PENDING" } },
    ]} />);

    const list = screen.getByRole("list", { name: "Pendências administrativas" });
    const buttons = within(list).getAllByRole("button");

    expect(list.tagName).toBe("UL");
    expect(within(list).getAllByRole("listitem")).toHaveLength(2);
    expect(buttons).toHaveLength(2);
    expect(buttons[0]).toHaveAttribute("aria-current", "true");
    const panel = screen.getByRole("article", { name: "TRANSFER" });
    expect(panel).toHaveAttribute("id");
    expect(buttons[0]).toHaveAttribute("aria-controls", panel.id);
    expect(buttons[1]).toHaveAttribute("aria-controls", panel.id);

    fireEvent.click(buttons[1]);

    expect(buttons[0]).not.toHaveAttribute("aria-current");
    expect(buttons[1]).toHaveAttribute("aria-current", "true");
    expect(screen.getByRole("heading", { name: "SHIFT REVIEW" })).toBeInTheDocument();
    expect(screen.getByRole("article", { name: "SHIFT REVIEW" })).toBe(panel);
  });

  it("exposes valid inbox times in a machine-readable format", () => {
    const inboxTime = Date.parse("2026-08-26T15:30:00.000Z");
    const view = render(<InboxWorkspace items={[
      { type: "TRANSFER", id: 3, data: { inbox_time: inboxTime, status: "PENDING" } },
      { type: "SHIFT_REVIEW", id: 4, data: { status: "PENDING" } },
    ]} />);

    const times = within(view.container).getByRole("list", { name: "Pendências administrativas" }).querySelectorAll("time");

    expect(times).toHaveLength(2);
    expect(times[0]).toHaveAttribute("dateTime", "2026-08-26T15:30:00.000Z");
    expect(times[1]).not.toHaveAttribute("dateTime");
  });

  it("formats temporal fields in the decision panel without raw timestamps", () => {
    const timestamp = Date.parse("2026-08-26T15:30:00.000Z");
    const view = render(<InboxWorkspace items={[
      { type: "TRANSFER", id: 3, data: { inbox_time: timestamp, created_at: timestamp, status: "PENDING" } },
    ]} />);

    const panel = within(view.container).getByRole("article", { name: "TRANSFER" });
    const times = panel.querySelectorAll("dl.decision-fields time");

    expect(times).toHaveLength(2);
    expect(times[0]).toHaveAttribute("dateTime", "2026-08-26T15:30:00.000Z");
    expect(times[1]).toHaveAttribute("dateTime", "2026-08-26T15:30:00.000Z");
    expect(panel).not.toHaveTextContent(String(timestamp));
  });
});
