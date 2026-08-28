export type AnalyticsPeriod = { start_at: number; end_at: number; segment_ms: number; member_count: number; session_count: number };
export type AnalyticsSummary = { segment_ms: number; adjustment_ms: number; total_ms: number; member_count: number; session_count: number };
export type AnalyticsData = {
  generated_at: number; timezone: string; origin: string; coverage: string;
  period: string; granularity: string; start_at: number; end_at: number; has_records: boolean;
  summary: AnalyticsSummary; periods: AnalyticsPeriod[];
  comparison: null | { start_at: number; end_at: number; previous: AnalyticsSummary; delta_ms: number; change_percent: number | null };
};
export function analyticsTime(value: number, timezone: string) {
  return new Intl.DateTimeFormat("pt-BR", { timeZone: timezone, day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZoneName: "shortOffset" }).format(value);
}
