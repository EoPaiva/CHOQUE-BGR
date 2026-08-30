"use server";

import { revalidatePath } from "next/cache";
import { z } from "zod";

import { commandCenterFetch } from "@/lib/api";

const categorySchema = z.object({
  code: z.string().trim().min(1).max(64),
  name: z.string().trim().min(1).max(120),
});

export async function createCourseCategory(formData: FormData) {
  const input = categorySchema.parse(Object.fromEntries(formData));
  await commandCenterFetch("/v1/course-system/categories", {
    method: "POST",
    body: JSON.stringify(input),
  });
  revalidatePath("/course-system");
}

const courseSchema = z.object({
  internal_code: z.string().trim().min(1).max(64),
  name: z.string().trim().min(1).max(160),
  description: z.string().max(2000).optional(),
  category_id: z.string().optional(),
  duration_minute: z.coerce.number().int().min(1).max(1440),
  capacity: z.coerce.number().int().min(1).max(500),
  presence_min_percent: z.coerce.number().min(0).max(100),
  course_role_id: z.string().optional(),
  course_role_name: z.string().max(160).optional(),
});

const optionalNumber = (value: string | undefined) => value ? Number(value) : null;

export async function createCourseDefinition(formData: FormData) {
  const input = courseSchema.parse(Object.fromEntries(formData));
  await commandCenterFetch("/v1/course-system/courses", {
    method: "POST",
    body: JSON.stringify({
      ...input,
      category_id: optionalNumber(input.category_id),
      course_role_id: optionalNumber(input.course_role_id) ?? 0,
      description: input.description ?? "",
      course_role_name: input.course_role_name ?? "",
    }),
  });
  revalidatePath("/course-system");
}

const scheduleSchema = z.object({
  course_id: z.coerce.number().int().positive(),
  weekday: z.coerce.number().int().min(0).max(6),
  start_minute: z.coerce.number().int().min(0).max(1439),
  duration_minute: z.coerce.number().int().min(1).max(1440),
  capacity: z.coerce.number().int().min(1).max(500),
  primary_instructor_id: z.string().optional(),
  auxiliary_instructor_id: z.string().optional(),
});

export async function createCourseSchedule(formData: FormData) {
  const input = scheduleSchema.parse(Object.fromEntries(formData));
  await commandCenterFetch("/v1/course-system/schedule", {
    method: "POST",
    body: JSON.stringify({
      ...input,
      primary_instructor_id: optionalNumber(input.primary_instructor_id),
      auxiliary_instructor_id: optionalNumber(input.auxiliary_instructor_id),
    }),
  });
  revalidatePath("/course-system");
}

const boosterSchema = z.object({
  enabled: z.enum(["true", "false"]),
  booster_role_id: z.string().optional(),
  boosts_for_role: z.coerce.number().int().min(1).max(20),
  promotion_enabled: z.enum(["true", "false"]),
  boosts_for_promotion: z.coerce.number().int().min(1).max(20),
  rank_increment: z.coerce.number().int().min(1).max(10),
  max_rank_level: z.string().optional(),
});

export async function saveCourseBooster(formData: FormData) {
  const input = boosterSchema.parse(Object.fromEntries(formData));
  await commandCenterFetch("/v1/course-system/booster", {
    method: "PUT",
    body: JSON.stringify({
      ...input,
      enabled: input.enabled === "true",
      promotion_enabled: input.promotion_enabled === "true",
      booster_role_id: optionalNumber(input.booster_role_id),
      max_rank_level: optionalNumber(input.max_rank_level),
    }),
  });
  revalidatePath("/course-system");
}
