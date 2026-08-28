import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const hook = vi.hoisted(() => ({ pending: false, state: { kind: "idle", message: "" } }));
vi.mock("react", async (original) => ({ ...await original<typeof import("react")>(), useActionState: () => [hook.state, vi.fn(), hook.pending] }));
vi.mock("./actions", () => ({ decideTransfer: vi.fn(), decideTransferRegistration: vi.fn() }));

import { TransferDecisionForm } from "./decision-form";

describe("transfer decision feedback", () => {
  afterEach(() => { cleanup(); hook.pending = false; hook.state = { kind: "idle", message: "" }; });
  it("disables both decisions and inputs while waiting without reporting success", () => {
    hook.pending = true;
    render(<TransferDecisionForm ticketId={1} version={1} stage="registration" />);
    for (const button of screen.getAllByRole("button")) expect(button).toBeDisabled();
    expect(screen.getByLabelText("Justificativa")).toBeDisabled();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
  it("reports failures in an alert and keeps a rejected action retryable", () => {
    hook.state = { kind: "error", message: "O protocolo mudou. Atualize o dossiê." };
    render(<TransferDecisionForm ticketId={1} version={2} stage="registration" />);
    expect(screen.getByRole("alert")).toHaveTextContent("O protocolo mudou");
    expect(screen.getByRole("button", { name: "Aprovar cadastro" })).not.toBeDisabled();
  });
  it("keeps rejection available when no rank can be authorized", () => {
    render(<TransferDecisionForm ticketId={1} version={1} stage="transfer" />);
    expect(screen.getByRole("button", { name: "Aprovar transferência" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Negar transferência" })).not.toBeDisabled();
  });
});
