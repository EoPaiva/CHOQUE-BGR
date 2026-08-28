"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";

import { can } from "@/lib/access";
import { CommandCenterApiError, commandCenterFetch, getAccessContext } from "@/lib/api";

export type TransferActionState = { kind: "idle" | "success" | "error"; message: string; reference?: string };
const schema = z.object({
  ticketId: z.coerce.number().int().positive().max(Number.MAX_SAFE_INTEGER),
  expectedVersion: z.coerce.number().int().positive().max(Number.MAX_SAFE_INTEGER),
  decision: z.enum(["approve", "reject"]),
  reason: z.string().trim().min(3).max(500),
  confirmation: z.literal("CONFIRMAR"),
});

function refresh(ticketId: number) {
  for (const path of [`/transfers/${ticketId}`, "/transfers", "/inbox", "/members", "/tickets"]) revalidatePath(path);
}

async function submit(formData: FormData, stage: "decision" | "registration-decision"): Promise<TransferActionState> {
  const parsed = schema.safeParse(Object.fromEntries(formData));
  if (!parsed.success) return { kind: "error", message: "Informe uma decisão, justificativa de 3 a 500 caracteres e digite CONFIRMAR. Se o protocolo mudou, atualize o dossiê." };
  const input = parsed.data;
  const approved = input.decision === "approve";
  let rank: number | undefined;
  if (stage === "decision" && approved) {
    const selected = z.coerce.number().int().positive().max(Number.MAX_SAFE_INTEGER).safeParse(formData.get("approvedRankId"));
    if (!selected.success) return { kind: "error", message: "Selecione uma patente autorizada para aprovar a transferência." };
    rank = selected.data;
  }
  try {
    const context = await getAccessContext();
    if (!can(context, stage === "decision" ? "ticket.review" : "recruitment.review")) {
      return { kind: "error", message: "Você não tem permissão para esta decisão." };
    }
    await commandCenterFetch(`/v1/transfers/${input.ticketId}/${stage}`, {
      method: "POST",
      body: JSON.stringify({ expected_version: input.expectedVersion, approved, reason: input.reason,
        ...(rank == null ? {} : { approved_rank_id: rank }) }),
    });
  } catch (error) {
    if (!(error instanceof CommandCenterApiError)) throw error;
    if (error.status === 401) redirect(`/login?reauth=1&returnTo=${encodeURIComponent(`/transfers/${input.ticketId}`)}`);
    if (error.status === 409) refresh(input.ticketId);
    return { kind: "error", message: error.status >= 500
      ? "Não foi possível confirmar a decisão. Atualize o dossiê antes de tentar novamente."
      : error.message, reference: error.correlationId };
  }
  refresh(input.ticketId);
  return { kind: "success", message: stage === "decision" && approved
    ? "Transferência aprovada. O cadastro ainda exige uma segunda decisão."
    : "Decisão registrada no protocolo." };
}

export async function decideTransfer(_state: TransferActionState, formData: FormData) {
  return submit(formData, "decision");
}

export async function decideTransferRegistration(_state: TransferActionState, formData: FormData) {
  return submit(formData, "registration-decision");
}
