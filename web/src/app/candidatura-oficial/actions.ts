"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";

import { CommandCenterApiError, commandCenterFetch } from "@/lib/api";

const applicationSchema = z.coerce.number().int().positive();

function officerActionFailure(error: unknown, action: "start" | "save" | "submit"): never {
  const reference = error instanceof CommandCenterApiError
    ? error.correlationId
    : "unexpected";
  redirect(
    `/candidatura-oficial?notice=${action}-failed&reference=${encodeURIComponent(reference)}`,
  );
}

function officerDraft(formData: FormData) {
  const applicationId = applicationSchema.safeParse(formData.get("applicationId"));
  if (!applicationId.success) redirect("/candidatura-oficial?notice=invalid-form");
  const answers = [...formData.entries()]
    .filter(([key]) => key.startsWith("answer:"))
    .map(([key, value]) => ({
      questionId: applicationSchema.safeParse(key.slice("answer:".length)),
      answer: String(value).trim(),
    }));
  if (answers.some((item) => !item.questionId.success)) {
    redirect("/candidatura-oficial?notice=invalid-form");
  }
  return {
    applicationId: applicationId.data,
    answers: answers
      .filter((item): item is { questionId: { success: true; data: number }; answer: string } => (
        item.questionId.success && item.answer.length >= 20
      ))
      .map((item) => ({ questionId: item.questionId.data, answer: item.answer })),
  };
}

async function persistOfficerDraft(draft: ReturnType<typeof officerDraft>) {
  for (const item of draft.answers) {
    await commandCenterFetch(
      `/v1/officer-candidacy/applications/${draft.applicationId}/answers/${item.questionId}`,
      {
        method: "PUT",
        body: JSON.stringify({ answer: item.answer }),
      },
    );
  }
  return draft.applicationId;
}

export async function startOfficerApplication() {
  try {
    await commandCenterFetch("/v1/officer-candidacy/application", { method: "POST" });
  } catch (error) {
    officerActionFailure(error, "start");
  }
  revalidatePath("/candidatura-oficial");
  redirect("/candidatura-oficial");
}

export async function saveOfficerDraft(formData: FormData) {
  const draft = officerDraft(formData);
  try {
    await persistOfficerDraft(draft);
  } catch (error) {
    officerActionFailure(error, "save");
  }
  revalidatePath("/candidatura-oficial");
  redirect("/candidatura-oficial?notice=draft-saved");
}

export async function submitOfficerApplication(formData: FormData) {
  const draft = officerDraft(formData);
  try {
    const applicationId = await persistOfficerDraft(draft);
    await commandCenterFetch(
      `/v1/officer-candidacy/applications/${applicationId}/submit`,
      { method: "POST" },
    );
  } catch (error) {
    officerActionFailure(error, "submit");
  }
  revalidatePath("/candidatura-oficial");
  redirect("/candidatura-oficial?notice=submitted");
}
