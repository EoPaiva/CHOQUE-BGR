import Link from "next/link";

import { CommandState } from "@/components/ui";
import { CommandCenterApiError } from "@/lib/api";

export function RecruitmentLoadFailure({
  error,
  retryHref,
  title = "Não foi possível carregar o recrutamento",
}: {
  error: unknown;
  retryHref: string;
  title?: string;
}) {
  const reference = error instanceof CommandCenterApiError
    ? error.correlationId
    : "unexpected";
  return (
    <main className="assessment-shell standalone-state">
      <CommandState
        actions={<>
          <Link className="button button-primary" href={retryHref}>Tentar novamente</Link>
          <Link className="button button-secondary" href="/recrutamento">Voltar ao recrutamento</Link>
        </>}
        code="REC / CONEXÃO"
        happened="A Central de Recrutamento não respondeu. A candidatura não foi iniciada, avançada ou alterada por esta tentativa."
        next="Tente novamente. Se o problema continuar, informe a referência ao responsável pelo sistema."
        reference={reference}
        title={title}
        tone="danger"
      />
    </main>
  );
}
