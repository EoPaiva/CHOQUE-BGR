import { RecruitmentStageLoading } from "@/components/recruitment-stage-loading";

export default function CandidateTrackingLoading() {
  return (
    <RecruitmentStageLoading
      current="submission"
      label="Carregando acompanhamento da candidatura"
      section="ACOMPANHAMENTO"
    />
  );
}
