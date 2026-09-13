"use server";

import { revalidatePath } from "next/cache";
import { z } from "zod";

import { commandCenterFetch } from "@/lib/api";
import { optionalDiscordSnowflakeSchema, optionalSnowflake } from "@/lib/snowflake";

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
  course_role_id: optionalDiscordSnowflakeSchema,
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
      course_role_id: optionalSnowflake(input.course_role_id) ?? 0,
      description: input.description ?? "",
      course_role_name: input.course_role_name ?? "",
    }),
  });
  revalidatePath("/course-system");
}

const deactivateSchema = z.object({ course_id: z.coerce.number().int().positive() });
export async function deactivateCourse(formData: FormData) {
  const input = deactivateSchema.parse(Object.fromEntries(formData));
  await commandCenterFetch(`/v1/course-system/courses/${input.course_id}`, { method: "DELETE" });
  revalidatePath("/course-system");
}

const updateCourseSchema = z.object({
  course_id: z.coerce.number().int().positive(),
  expected_version: z.coerce.number().int().positive(),
  name: z.string().trim().min(1).max(160),
  duration_minute: z.coerce.number().int().min(1).max(1440),
  capacity: z.coerce.number().int().min(1).max(500),
  presence_min_percent: z.coerce.number().min(0).max(100),
});
export async function updateCourseDefinition(formData: FormData) {
  const input = updateCourseSchema.parse(Object.fromEntries(formData));
  await commandCenterFetch(`/v1/course-system/courses/${input.course_id}`, {
    method: "PUT",
    body: JSON.stringify({
      name: input.name,
      duration_minute: input.duration_minute,
      capacity: input.capacity,
      presence_min_percent: input.presence_min_percent,
      expected_version: input.expected_version,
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
  booster_role_id: optionalDiscordSnowflakeSchema,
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
      booster_role_id: optionalSnowflake(input.booster_role_id),
      max_rank_level: optionalNumber(input.max_rank_level),
    }),
  });
  revalidatePath("/course-system");
}

const promotionRuleSchema = z.object({
  name: z.string().trim().min(2).max(160),
  required_course_id: z.coerce.number().int().positive(),
  applies_to: z.string().trim().min(1).max(80),
});
export async function createPromotionRule(formData: FormData) {
  const input = promotionRuleSchema.parse(Object.fromEntries(formData));
  await commandCenterFetch("/v1/course-system/promotion-rules", {
    method: "POST",
    body: JSON.stringify(input),
  });
  revalidatePath("/course-system");
}

const instructorSchema = z.object({
  discord_id: z.string().trim().regex(/^\d{15,22}$/),
  display_name: z.string().trim().min(1).max(120),
  reserve_mode: z.enum(["true", "false"]),
  availability: z.string().max(1000).optional(),
});
export async function saveCourseInstructor(formData: FormData) {
  const input = instructorSchema.parse(Object.fromEntries(formData));
  let availability: Record<string, unknown> = {};
  if (input.availability?.trim()) {
    availability = JSON.parse(input.availability) as Record<string, unknown>;
  }
  await commandCenterFetch("/v1/course-system/instructors", {
    method: "POST",
    body: JSON.stringify({
      discord_id: input.discord_id,
      display_name: input.display_name,
      reserve_mode: input.reserve_mode === "true",
      availability,
    }),
  });
  revalidatePath("/course-system");
}

const habilitationSchema = z.object({
  course_id: z.coerce.number().int().positive(),
  instructor_id: z.coerce.number().int().positive(),
  priority: z.coerce.number().int().min(-100).max(100),
});
export async function saveInstructorHabilitation(formData: FormData) {
  const input = habilitationSchema.parse(Object.fromEntries(formData));
  await commandCenterFetch(`/v1/course-system/courses/${input.course_id}/instructors`, {
    method: "POST",
    body: JSON.stringify({ instructor_id: input.instructor_id, priority: input.priority, active: true }),
  });
  revalidatePath("/course-system");
}
