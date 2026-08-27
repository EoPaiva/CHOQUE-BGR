import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { RecruitmentRouteError } from "./candidate-route-error";
import {
  type RecruitmentLoadingVariant,
  RecruitmentRouteLoading,
} from "./candidate-route-loading";

describe("candidate route recovery states", () => {
  afterEach(() => cleanup());

  it("offers explicit recovery without rendering internal error details", () => {
    const retry = vi.fn();
    render(<RecruitmentRouteError area="a avaliação" retry={retry} />);

    expect(screen.getByRole("alert")).toHaveTextContent("Não foi possível carregar a avaliação");
    expect(screen.getByRole("alert")).toHaveTextContent("nenhuma resposta foi alterada");
    expect(screen.queryByText(/DATABASE_PATH|command-center|digest/i)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Tentar novamente" }));
    expect(retry).toHaveBeenCalledOnce();
    expect(screen.getByRole("link", { name: "Voltar ao portal" })).toHaveAttribute(
      "href",
      "/recrutamento",
    );
  });

  it.each([
    ["LANDING", "Carregando portal de recrutamento"],
    ["ASSESSMENT", "Carregando questão da avaliação"],
    ["REVIEW", "Carregando revisão da candidatura"],
    ["CONFIRMATION", "Carregando confirmação de envio"],
    ["SUCCESS", "Confirmando protocolo da candidatura"],
    ["STATUS", "Carregando acompanhamento da candidatura"],
  ] as Array<[RecruitmentLoadingVariant, string]>)(
    "renders a route-specific %s skeleton",
    (variant, label) => {
      const view = render(<RecruitmentRouteLoading variant={variant} />);
      expect(screen.getByRole("status", { name: label })).toHaveAttribute(
        "data-loading-variant",
        variant,
      );
      expect(view.container.querySelectorAll('[aria-hidden="true"].candidate-skeleton').length)
        .toBeGreaterThan(2);
      expect(screen.queryByText("Carregando sistema CHOQUE")).not.toBeInTheDocument();
    },
  );
});
