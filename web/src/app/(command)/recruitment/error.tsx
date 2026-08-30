"use client";

import { CommandState } from "@/components/ui";

export default function RecruitmentErrorBoundary({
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
        </>
      )}
      className="command-state-contained"
      code="REC / CONEXÃO"
      happened="O recrutamento não pôde ser carregado. A fila e a candidatura não foram alteradas."
      next="Tente novamente. Se o erro persistir, verifique a disponibilidade da API e informe a referência ao responsável pelo sistema."
      reference={error.digest}
      title="Não foi possível carregar o Recrutamento"
      tone="danger"
    />
  );
}
