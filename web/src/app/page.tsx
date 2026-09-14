import { recruitmentPublicFetch } from "@/lib/api";

import { HomeExperience } from "./home-experience";

type LandingSummary = {
  total_valid_hours_ms: number;
  active_members: number;
  new_members_30d: number;
  completed_courses: number;
};

const number = new Intl.NumberFormat("pt-BR");

async function getSummary(): Promise<LandingSummary | null> {
  try {
    return await recruitmentPublicFetch<LandingSummary>("/v1/public/landing");
  } catch {
    return null;
  }
}

export default async function Home() {
  const summary = await getSummary();
  return <HomeExperience statistics={[
    { value: summary ? `${number.format(Math.floor(summary.total_valid_hours_ms / 3_600_000))}h` : "—", label: "HORAS VALIDADAS" },
    { value: summary ? number.format(summary.active_members) : "—", label: "EFETIVO ATIVO" },
    { value: summary ? number.format(summary.new_members_30d) : "—", label: "NOVOS MEMBROS · 30D" },
    { value: summary ? number.format(summary.completed_courses) : "—", label: "FORMAÇÕES REGISTRADAS" },
  ]} available={Boolean(summary)} />;
}
