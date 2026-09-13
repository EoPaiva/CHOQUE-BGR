"use client";

import Link from "next/link";

import { CommandState } from "@/components/ui";

export default function CommandErrorBoundary({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <CommandState
      actions={<>
        <button className="button button-primary" onClick={reset} type="button">
          Tentar novamente
        </button>
        <Link className="button button-secondary" href="/dashboard">Voltar ao painel</Link>
      </>}
      className="command-state-contained"
      code="CMD / CONEXÃO"
      happened="Este módulo do Centro de Comando não concluiu a operação. Nenhuma alteração deve ser presumida sem confirmação visível."
      next="Tente novamente. Se o erro persistir, informe a referência ao responsável pelo sistema."
      reference={error.digest}
      title="Não foi possível concluir esta operação"
      tone="danger"
    />
  );
}
