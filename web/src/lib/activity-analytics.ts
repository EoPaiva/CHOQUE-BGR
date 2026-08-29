export type AnalyticsPeriod = { start_at: number; end_at: number; segment_ms: number; member_count: number; session_count: number };
export type AnalyticsSummary = { segment_ms: number; adjustment_ms: number; total_ms: number; member_count: number; session_count: number };
export type SessionBand = { key: string; label: string; count: number };
export type SessionStats = { count: number; average_ms: number; median_ms: number; max_ms: number; distribution: SessionBand[] };
export type NewMemberActivity = { registered: number; started_service: number; reached_5h: number; reached_10h: number; eligible_after_30d: number; active_after_30d: number };
export type RetentionPeriod = { start_at: number; end_at: number; active_count: number; next_active_count: number | null; retained_count: number | null; retention_percent: number | null };
export type RetentionData = { grain: string; criterion: string; periods: RetentionPeriod[] };
export type AnalyticsRecords = { max_hours_day_ms: number; max_simultaneous_members: number; max_weekly_activity_ms: number; max_active_members_day: number; max_sessions_day: number; longest_active_day_streak: number };
export type AnalyticsAnomaly = { code: string; message: string; informational: true };
export type AdministrativeActivity = { total: number; delivered: number; pending: number; failed: number; actions: { action: string; count: number }[] };
export type TagActivity = { total: number; responsibles: { responsible_id: string; count: number }[] };
export type FormProcessing = { total: number; processors: { responsible_id: string; processed: number; accepted: number; rejected: number; approval_rate_percent: number | null; average_ms: number; median_ms: number }[]; average_ms: number; median_ms: number; fastest_ms: number; oldest_pending_ms: number | null; above_sla: number; sla_ms: number; top_three_share_percent: number | null; minimum_rate_sample: number };
export type AdministrativeProfile = { responsible_id: string; total: number; categories: Record<string, number> };
export type AnalyticsPulse = { active_now: number; today_total_ms: number; today_segment_ms: number; as_of: number; basis: string };
export type AnalyticsDimension = { label: string; segment_ms: number; member_count: number; session_count: number };
export type HeatmapCell = { date: string; hour: number; value_ms: number; member_count: number; session_count: number };
export type ActivityHeatmap = {
  metric: "valid_segment_ms";
  unit: "milliseconds";
  start_at: number;
  end_at: number;
  truncated: boolean;
  dates: { key: string; label: string; weekday: number }[];
  hours: number[];
  cells: HeatmapCell[];
  max_value_ms: number;
};
export type AnalyticsData = {
  generated_at: number; timezone: string; origin: string; coverage: string;
  period: string; granularity: string; start_at: number; end_at: number; has_records: boolean;
  summary: AnalyticsSummary; session_stats?: SessionStats; new_member_activity?: NewMemberActivity; retention?: RetentionData; records?: AnalyticsRecords; anomalies?: AnalyticsAnomaly[]; administrative_activity?: AdministrativeActivity; tag_activity?: TagActivity; form_processing?: FormProcessing; administrative_profiles?: AdministrativeProfile[]; pulse?: AnalyticsPulse; dimensions?: { rank: AnalyticsDimension[]; position: AnalyticsDimension[] }; heatmap?: ActivityHeatmap; periods: AnalyticsPeriod[];
  comparison: null | { start_at: number; end_at: number; previous: AnalyticsSummary; delta_ms: number; change_percent: number | null };
};
export function analyticsTime(value: number, timezone: string) {
  return new Intl.DateTimeFormat("pt-BR", { timeZone: timezone, day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZoneName: "shortOffset" }).format(value);
}
