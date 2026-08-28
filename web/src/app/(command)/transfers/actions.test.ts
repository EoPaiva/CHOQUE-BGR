import { beforeEach, describe, expect, it, vi } from "vitest";

import { normalizeAccessContext } from "@/lib/access";

const mocks = vi.hoisted(() => ({ fetch: vi.fn(), context: vi.fn(), revalidate: vi.fn(), redirect: vi.fn() }));
vi.mock("@/lib/api", () => ({
  CommandCenterApiError: class extends Error {
    constructor(message: string, public status: number, public correlationId: string) { super(message); }
  }, commandCenterFetch: mocks.fetch, getAccessContext: mocks.context,
}));
vi.mock("next/cache", () => ({ revalidatePath: mocks.revalidate }));
vi.mock("next/navigation", () => ({ redirect: mocks.redirect }));

import { CommandCenterApiError } from "@/lib/api";
import { decideTransfer, decideTransferRegistration } from "./actions";

const idle = { kind: "idle" as const, message: "" };
function form(values: Record<string, string> = {}) {
  const data = new FormData();
  for (const [key, value] of Object.entries({ ticketId: "9", expectedVersion: "3", decision: "approve", reason: "Documentos conferidos.", confirmation: "CONFIRMAR", ...values })) data.set(key, value);
  return data;
}

describe("versioned transfer actions", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    mocks.context.mockResolvedValue(normalizeAccessContext({ permissions: ["ticket.review", "recruitment.review"] }));
    mocks.fetch.mockResolvedValue({ status: "APPROVED" });
  });

  it("requires confirmation, a real decision, justification and rank before approval", async () => {
    const invalid: Record<string, string>[] = [{ confirmation: "" }, { reason: "  " }, { decision: "anything" }, { expectedVersion: "0" }];
    for (const values of invalid) {
      expect((await decideTransfer(idle, form({ approvedRankId: "2", ...values }))).kind).toBe("error");
    }
    expect((await decideTransfer(idle, form())).kind).toBe("error");
    expect(mocks.fetch).not.toHaveBeenCalled();
  });

  it("sends one versioned decision, never automatically approves the membership", async () => {
    expect((await decideTransfer(idle, form({ approvedRankId: "2" }))).kind).toBe("success");
    expect(mocks.fetch).toHaveBeenCalledExactlyOnceWith("/v1/transfers/9/decision", {
      method: "POST", body: JSON.stringify({ expected_version: 3, approved: true, reason: "Documentos conferidos.", approved_rank_id: 2 }),
    });
    expect(mocks.revalidate).toHaveBeenCalledWith("/inbox");
  });

  it("permits rejection without selecting a rank and fixes the registration contract", async () => {
    expect((await decideTransfer(idle, form({ decision: "reject" }))).kind).toBe("success");
    mocks.fetch.mockClear();
    expect((await decideTransferRegistration(idle, form({ approvedRankId: "999", memberApplicationId: "88" }))).kind).toBe("success");
    expect(mocks.fetch).toHaveBeenCalledExactlyOnceWith("/v1/transfers/9/registration-decision", {
      method: "POST", body: JSON.stringify({ expected_version: 3, approved: true, reason: "Documentos conferidos." }),
    });
  });

  it("checks the permission for each invocation and each decision", async () => {
    mocks.context.mockResolvedValue(normalizeAccessContext({ permissions: ["ticket.review"] }));
    expect((await decideTransferRegistration(idle, form())).kind).toBe("error");
    mocks.context.mockResolvedValue(normalizeAccessContext({ permissions: ["recruitment.review"] }));
    expect((await decideTransfer(idle, form({ approvedRankId: "2" }))).kind).toBe("error");
    expect(mocks.fetch).not.toHaveBeenCalled();
  });

  it("reports conflicts without success and refreshes the dossier", async () => {
    mocks.fetch.mockRejectedValue(new CommandCenterApiError("O protocolo mudou.", 409, "ref-43"));
    expect(await decideTransferRegistration(idle, form())).toEqual({ kind: "error", message: "O protocolo mudou.", reference: "ref-43" });
    expect(mocks.revalidate).toHaveBeenCalledWith("/transfers/9");
  });

  it("renews expired authentication without disclosing server errors", async () => {
    mocks.redirect.mockImplementation(() => { throw new Error("redirected"); });
    mocks.fetch.mockRejectedValue(new CommandCenterApiError("Sessão expirada", 401, "ref-43"));
    await expect(decideTransferRegistration(idle, form())).rejects.toThrow("redirected");
    expect(mocks.redirect).toHaveBeenCalledWith("/login?reauth=1&returnTo=%2Ftransfers%2F9");
    mocks.fetch.mockRejectedValue(new CommandCenterApiError("private database error", 500, "ref-43"));
    const result = await decideTransferRegistration(idle, form());
    expect(result.kind).toBe("error");
    expect(result.message).not.toContain("private");
  });
});
