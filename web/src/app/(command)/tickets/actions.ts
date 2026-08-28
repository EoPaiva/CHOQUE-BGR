"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";

import { can } from "@/lib/access";
import { CommandCenterApiError, commandCenterFetch, getAccessContext } from "@/lib/api";

export type TicketActionState = { kind: "idle" | "success" | "error"; message: string; reference?: string };

const schema = z.object({
  ticketId: z.coerce.number().int().positive(),
  expectedVersion: z.coerce.number().int().positive(),
  operation: z.enum(["claim", "release", "priority", "close", "reopen"]),
  priority: z.enum(["LOW", "NORMAL", "HIGH", "URGENT"]).optional(),
  reason: z.string().trim().max(500).optional(),
  confirmation: z.string().optional(),
});

function refresh(ticketId: number) {
  for (const path of [`/tickets/${ticketId}`, "/tickets", "/inbox", "/dashboard"]) revalidatePath(path);
}

export async function mutateTicket(_state: TicketActionState, formData: FormData): Promise<TicketActionState> {
  const parsed = schema.safeParse(Object.fromEntries(formData));
  if (!parsed.success) return { kind: "error", message: "Dados da ação inválidos. Atualize o dossiê e tente novamente." };
  const input = parsed.data;
  if (["close", "reopen"].includes(input.operation) && (input.reason?.length ?? 0) < 3) {
    return { kind: "error", message: "Informe uma justificativa de pelo menos 3 caracteres." };
  }
  if (["close", "reopen"].includes(input.operation) && input.confirmation !== "CONFIRMAR") {
    return { kind: "error", message: "Confirme a operação antes de prosseguir." };
  }
  if (input.operation === "priority" && !input.priority) {
    return { kind: "error", message: "Selecione a prioridade." };
  }
  try {
    const context = await getAccessContext();
    if (!can(context, "ticket.review")) return { kind: "error", message: "Você não tem permissão para operar atendimentos." };
    const body = { expected_version: input.expectedVersion, ...(input.priority ? { priority: input.priority } : {}), ...(input.reason ? { reason: input.reason } : {}) };
    await commandCenterFetch(`/v1/tickets/${input.ticketId}/${input.operation}`, { method: "POST", body: JSON.stringify(body) });
  } catch (error) {
    if (!(error instanceof CommandCenterApiError)) throw error;
    if (error.status === 401) redirect(`/login?reauth=1&returnTo=${encodeURIComponent(`/tickets/${input.ticketId}`)}`);
    if (error.status === 409) refresh(input.ticketId);
    return { kind: "error", message: error.status >= 500 ? "A operação não foi confirmada. Atualize o dossiê." : error.message, reference: error.correlationId };
  }
  refresh(input.ticketId);
  const messages: Record<string, string> = { claim: "Atendimento assumido.", release: "Atendimento devolvido à fila.", priority: "Prioridade atualizada.", close: "Atendimento encerrado.", reopen: "Atendimento reaberto." };
  return { kind: "success", message: messages[input.operation] };
}
