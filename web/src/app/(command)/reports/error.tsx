"use client";

import Link from "next/link";

import { CommandState } from "@/components/ui";

export default function ReportsErrorBoundary({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <CommandState
      actions={(
        <>
          <button className="button button-primary" onClick={reset} type="button">
            Tentar novamente
          </button>
          <Link className="button button-secondary" href="/dashboard">
            Voltar ao Centro de Comando
          </Link>
        </>
      )}
      className="command-state-contained"
      code="INT / CONEXÃO"
      happened="Os relatórios não puderam ser carregados. Nenhum dado foi alterado."
      next="Tente novamente. Se o erro persistir, confirme o estado da API e volte ao Centro de Comando."
      reference={error.digest}
      title="Relatórios indisponíveis"
      tone="danger"
    />
  );
}
