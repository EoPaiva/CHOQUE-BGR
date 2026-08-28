import { OperationalPerformanceChart, type PerformancePeriod } from "@/components/operational-performance-chart";

export type ServiceWeek = PerformancePeriod;

export function WeeklyServiceChart({ periods, timezone, title = "Horas válidas por semana" }: {
  periods: ServiceWeek[]; timezone?: string; title?: string;
}) {
  let safeTimezone = timezone;
  try { new Intl.DateTimeFormat("pt-BR", { timeZone: timezone ?? "UTC" }); } catch { safeTimezone = undefined; }
  return <div className="weekly-service-chart"><OperationalPerformanceChart periods={periods} timezone={safeTimezone} title={title} defaultRange="all" maxPeriods={8} emptyTitle="Sem fechamentos semanais" /></div>;
}
