"use client";

import { RecruitmentRouteError } from "@/components/candidate-route-error";

export default function CandidateStatusError({
  retry,
}: {
  error: Error & { digest?: string };
  retry: () => void;
}) {
  return <RecruitmentRouteError area="o acompanhamento" retry={retry} />;
}
