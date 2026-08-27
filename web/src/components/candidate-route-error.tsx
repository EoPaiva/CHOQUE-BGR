"use client";

import { RotateCcw, ShieldAlert } from "lucide-react";
import Link from "next/link";

export function RecruitmentRouteError({
  area,
  retry,
}: {
  area: string;
  retry: () => void;
}) {
  return (
    <main className="candidate-route-state-shell">
      <section className="candidate-route-error" role="alert">
        <ShieldAlert aria-hidden="true" size={34} />
        <span className="eyebrow">CONEXÃO INTERROMPIDA / ESTADO PRESERVADO</span>
        <h1>Não foi possível carregar {area}</h1>
        <p>A conexão foi interrompida e nenhuma resposta foi alterada.</p>
        <div className="candidate-route-guidance">
          <strong>Como continuar</strong>
          <p>Tente carregar novamente. Se a falha persistir, volte ao portal e acesse a candidatura com sua conta Discord.</p>
        </div>
        <div className="candidate-route-actions">
          <Link className="button button-secondary" href="/recrutamento">Voltar ao portal</Link>
          <button className="button button-primary" onClick={retry} type="button">
            <RotateCcw aria-hidden="true" size={15} /> Tentar novamente
          </button>
        </div>
      </section>
    </main>
  );
}
