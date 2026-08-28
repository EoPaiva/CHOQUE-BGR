"use client";

import { Bell } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

export function InboxIndicator({ pathname }: { pathname: string }) {
  const [summary, setSummary] = useState<{ total: number; path: string } | null>(null);
  useEffect(() => {
    let disposed = false;
    let running = false;
    let controller: AbortController | null = null;
    async function refresh() {
      if (disposed || running || document.visibilityState !== "visible" || !navigator.onLine) return;
      running = true;
      const requestController = new AbortController();
      controller = requestController;
      const timeout = window.setTimeout(() => requestController.abort(), 10_000);
      try {
        const response = await fetch("/api/inbox-summary", { cache: "no-store", credentials: "same-origin", signal: requestController.signal });
        if (!response.ok) throw new Error("Summary unavailable");
        const data = await response.json();
        if (!Number.isSafeInteger(data.total) || data.total < 0) throw new Error("Invalid count");
        if (!disposed) setSummary({ total: data.total, path: pathname });
      } catch {
        if (!disposed) setSummary(null);
      } finally {
        window.clearTimeout(timeout);
        running = false;
      }
    }
    void refresh();
    const interval = window.setInterval(refresh, 60_000);
    window.addEventListener("focus", refresh);
    window.addEventListener("online", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      disposed = true;
      controller?.abort();
      window.clearInterval(interval);
      window.removeEventListener("focus", refresh);
      window.removeEventListener("online", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [pathname]);
  const total = summary?.path === pathname ? summary.total : null;
  const description = total === null ? "Contagem de pendências indisponível" : `${total} pendências administrativas`;
  return <Link className="topbar-inbox inbox-indicator" href="/inbox" aria-label={`Abrir caixa de entrada: ${description}`} title={`${description}. Não representa mensagens não lidas.`}>
    <Bell size={15} aria-hidden="true" /><span aria-hidden="true">{total === null ? "—" : total > 99 ? "99+" : total}</span>
  </Link>;
}
