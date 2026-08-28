"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";

import { can } from "@/lib/access";
import { CommandCenterApiError, commandCenterFetch, getAccessContext } from "@/lib/api";

export type CourseActionState = {
  kind: "idle" | "success" | "error";
  message: string;
  reference?: string;
};

const schema = z.object({
  applicationId: z.coerce.number().int().positive().max(Number.MAX_SAFE_INTEGER),
  expectedVersion: z.coerce.number().int().positive().max(Number.MAX_SAFE_INTEGER),
  approved: z.enum(["true", "false"]),
  reason: z.string().trim().min(3).max(500),
  confirmation: z.literal("CONFIRMAR"),
});

function refresh() {
  for (const path of ["/trainings", "/inbox", "/dashboard"]) revalidatePath(path);
}

export async function decideCourseApplication(
  _state: CourseActionState,
  formData: FormData,
): Promise<CourseActionState> {
  const parsed = schema.safeParse(Object.fromEntries(formData));
  if (!parsed.success) {
    return {
      kind: "error",
      message: "Informe uma justificativa de 3 a 500 caracteres e digite CONFIRMAR. Se a inscrição mudou, atualize a página.",
    };
  }
  const input = parsed.data;
  try {
    const context = await getAccessContext();
    if (!can(context, "training.manage")) {
      return { kind: "error", message: "Você não tem permissão para decidir inscrições de cursos." };
    }
    await commandCenterFetch(`/v1/trainings/applications/${input.applicationId}/decision`, {
      method: "POST",
      body: JSON.stringify({
        approved: input.approved === "true",
        expected_version: input.expectedVersion,
        reason: input.reason,
      }),
    });
  } catch (error) {
    if (!(error instanceof CommandCenterApiError)) throw error;
    if (error.status === 401) {
      redirect(`/login?reauth=1&returnTo=${encodeURIComponent("/trainings")}`);
    }
    if (error.status === 409) refresh();
    return {
      kind: "error",
      message: error.status >= 500
        ? "Não foi possível confirmar a decisão. Atualize a página antes de tentar novamente."
        : error.message,
      reference: error.correlationId,
    };
  }
  refresh();
  return {
    kind: "success",
    message: input.approved === "true" ? "Inscrição aprovada." : "Inscrição recusada.",
  };
}
