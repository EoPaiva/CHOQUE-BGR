"use client";

import { RecruitmentRouteError } from "@/components/candidate-route-error";

export default function RecruitmentError({
  retry,
}: {
  error: Error & { digest?: string };
  retry: () => void;
}) {
  return <RecruitmentRouteError area="a candidatura" retry={retry} />;
}
