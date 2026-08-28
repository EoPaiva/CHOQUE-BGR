"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";

import { can } from "@/lib/access";
import { CommandCenterApiError, commandCenterFetch, getAccessContext } from "@/lib/api";

export type DisciplineActionState = {
  kind: "idle" | "success" | "error";
  message: string;
  reference?: string;
};

const schema = z.object({
  punishmentId: z.coerce.number().int().positive().max(Number.MAX_SAFE_INTEGER),
  expectedVersion: z.coerce.number().int().positive().max(Number.MAX_SAFE_INTEGER),
  reason: z.string().trim().min(3).max(500),
  confirmation: z.literal("CONFIRMAR"),
});

function refresh() {
  for (const path of ["/discipline", "/inbox", "/dashboard"]) revalidatePath(path);
}

async function submit(
  formData: FormData,
  decision: "fulfill" | "revoke",
): Promise<DisciplineActionState> {
  const parsed = schema.safeParse(Object.fromEntries(formData));
  if (!parsed.success) {
    return {
      kind: "error",
      message: "Informe uma justificativa de 3 a 500 caracteres e digite CONFIRMAR. Se o registro mudou, atualize a página.",
    };
  }
  const input = parsed.data;
  try {
    const context = await getAccessContext();
    if (!can(context, "discipline.manage")) {
      return { kind: "error", message: "Você não tem permissão para alterar medidas disciplinares." };
    }
    await commandCenterFetch(`/v1/discipline/measures/${input.punishmentId}/${decision}`, {
      method: "POST",
      body: JSON.stringify({ expected_version: input.expectedVersion, reason: input.reason }),
    });
  } catch (error) {
    if (!(error instanceof CommandCenterApiError)) throw error;
    if (error.status === 401) {
      redirect(`/login?reauth=1&returnTo=${encodeURIComponent("/discipline")}`);
    }
    if (error.status === 409) refresh();
    return {
      kind: "error",
      message: error.status >= 500
        ? "Não foi possível confirmar a medida. Atualize a página antes de tentar novamente."
        : error.message,
      reference: error.correlationId,
    };
  }
  refresh();
  return {
    kind: "success",
    message: decision === "fulfill" ? "Advertência marcada como cumprida." : "Medida revogada.",
  };
}

export async function fulfillMeasure(_state: DisciplineActionState, formData: FormData) {
  return submit(formData, "fulfill");
}

export async function revokeMeasure(_state: DisciplineActionState, formData: FormData) {
  return submit(formData, "revoke");
}
