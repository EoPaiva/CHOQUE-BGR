import { CommandCenterApiError, commandCenterFetch } from "@/lib/api";

export const dynamic = "force-dynamic";

export async function GET() {
  const headers = { "Cache-Control": "private, no-store, max-age=0" };
  try {
    const data = await commandCenterFetch<{ total: number; generated_at: number }>("/v1/inbox/summary");
    if (!Number.isSafeInteger(data.total) || data.total < 0 || !Number.isFinite(data.generated_at)) {
      throw new Error("Invalid summary");
    }
    return Response.json({ total: data.total, generated_at: data.generated_at }, { headers });
  } catch (error) {
    const status = error instanceof CommandCenterApiError && [401, 403].includes(error.status) ? error.status : 502;
    return Response.json({ detail: "Contagem de pendências indisponível." }, { status, headers });
  }
}
