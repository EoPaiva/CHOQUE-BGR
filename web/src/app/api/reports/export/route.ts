import { CommandCenterApiError, commandCenterFetch } from "@/lib/api";

export const dynamic = "force-dynamic";

type TrendPeriod = {
  start_at?: number;
  end_at?: number;
  total_ms?: number;
  member_count?: number;
  goal_minutes?: number;
  statuses?: Record<string, number>;
};

type ReportsData = {
  generated_at?: number;
  timezone?: string;
  origin?: string;
  weekly_history?: TrendPeriod[];
};

function csvCell(value: unknown): string {
  let text = String(value ?? "");
  if (typeof value === "string" && /^[=+\-@]/.test(text)) text = `'${text}`;
  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

export async function GET(request: Request) {
  const query = new URL(request.url).searchParams;
  const requestedWeeks = query.get("weeks") ?? "8";
  const weeks = ["4", "8", "12"].includes(requestedWeeks) ? requestedWeeks : "8";
  try {
    const data = await commandCenterFetch<ReportsData>(`/v1/reports?weeks=${weeks}`);
    const rows = (Array.isArray(data.weekly_history) ? data.weekly_history : []).map((period) => {
      const statuses = period.statuses ?? {};
      return [
        data.generated_at,
        data.timezone,
        data.origin,
        period.start_at,
        period.end_at,
        period.total_ms,
        period.member_count,
        period.goal_minutes,
        statuses.FULFILLED,
        statuses.NEAR,
        statuses.NOT_MET,
        statuses.EXEMPT,
      ].map(csvCell).join(",");
    });
    const csv = [
      "generated_at,timezone,origin,start_at,end_at,total_ms,member_count,goal_minutes,fulfilled,near,not_met,exempt",
      ...rows,
      "",
    ].join("\r\n");
    return new Response(csv, {
      headers: {
        "Cache-Control": "no-store, max-age=0",
        "Content-Disposition": `attachment; filename="relatorios-semanais-${weeks}.csv"`,
        "Content-Type": "text/csv; charset=utf-8",
      },
    });
  } catch (error) {
    if (error instanceof CommandCenterApiError) {
      return Response.json(
        { detail: error.message, correlation_id: error.correlationId },
        { status: error.status, headers: { "Cache-Control": "no-store, max-age=0" } },
      );
    }
    return Response.json({ detail: "Falha ao exportar os relatórios." }, { status: 502 });
  }
}
