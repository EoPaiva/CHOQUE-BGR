import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import {
  CommandState,
  DataTable,
  EmptyState,
  FilterBar,
  FormFeedback,
  LoadingState,
  MetricStrip,
  Status,
  Timeline,
} from "./ui";

describe("shared command center components", () => {
  it("maps operational states to an explicit visual status", () => {
    render(<Status value="REVIEW_REQUIRED" />);
    const status = screen.getByText("REVIEW REQUIRED");
    expect(status).toHaveClass("status-label", "warning");
  });

  it.each(["UNAVAILABLE", "INVALID", "INVALIDATED"])("never presents %s as a success", (value) => {
    render(<Status value={value} />);
    expect(screen.getByText(value)).toHaveClass("status-label", "danger");
  });

  it("accepts a contextual tone for ambiguous states", () => {
    render(<Status tone="danger" value="ACTIVE" />);
    expect(screen.getByText("ACTIVE")).toHaveClass("status-label", "danger");
  });

  it("preserves column labels for responsive table rows", () => {
    render(
      <DataTable
        caption="Efetivo em serviço"
        columns={[{ key: "name", label: "Militar" }]}
        rows={[{ id: 1, name: "Sentinela" }]}
      />,
    );
    expect(screen.getByText("Sentinela")).toHaveAttribute("data-label", "Militar");
    expect(screen.getByText("Efetivo em serviço").closest("caption")).toHaveClass("visually-hidden");
    expect(screen.getByRole("columnheader", { name: "Militar" })).toHaveAttribute("scope", "col");
    expect(screen.getByRole("region", { name: "Efetivo em serviço" })).toHaveAttribute("tabindex", "0");
  });

  it("renders a semantic empty state", () => {
    render(<EmptyState title="Sem ocorrências" detail="Fila regular." />);
    expect(screen.getByText("Sem ocorrências")).toBeInTheDocument();
    expect(screen.getByText("Fila regular.")).toBeInTheDocument();
    expect(screen.getByRole("status")).toBeInTheDocument();
  });

  it("provides a named GET filter form while preserving domain-owned controls", () => {
    render(
      <FilterBar label="Filtros da fila operacional">
        <input aria-label="Pesquisar militar" name="search" />
      </FilterBar>,
    );
    const form = screen.getByRole("form", { name: "Filtros da fila operacional" });

    expect(form).toHaveAttribute("method", "get");
    expect(screen.getByRole("textbox", { name: "Pesquisar militar" })).toHaveAttribute("name", "search");
    expect(screen.getByRole("button", { name: "Filtrar" })).toHaveAttribute("type", "submit");
  });

  it("announces recoverable form errors with their operational reference", () => {
    render(
      <FormFeedback
        kind="error"
        message="A candidatura foi atualizada por outro operador."
        reference="REC-409"
      />,
    );

    const feedback = screen.getByRole("alert");
    expect(feedback).toHaveAttribute("aria-atomic", "true");
    expect(feedback).toHaveTextContent(
      "A candidatura foi atualizada por outro operador. Referência REC-409.",
    );
  });

  it("announces successful form feedback without inventing a reference", () => {
    const view = render(<FormFeedback kind="success" message="Candidatura assumida com sucesso." />);

    const feedback = within(view.container).getByRole("status");
    expect(feedback).toHaveAttribute("aria-atomic", "true");
    expect(feedback).toHaveTextContent("Candidatura assumida com sucesso.");
    expect(feedback).not.toHaveTextContent("Referência");
  });

  it("renders a named timeline with machine-readable event times", () => {
    render(
      <Timeline
        emptyText="Nenhum evento registrado."
        items={[{
          dateTime: "2026-08-27T12:00:00.000Z",
          details: "Responsável 123 · Alvo 456",
          key: "event-1",
          marker: <span>marcador</span>,
          time: "27/08/2026, 09:00:00",
          title: "Candidatura recebida",
        }]}
        label="Histórico da candidatura"
      />,
    );

    expect(screen.getByRole("list", { name: "Histórico da candidatura" })).toBeInTheDocument();
    expect(screen.getByRole("listitem")).toHaveTextContent("Candidatura recebida");
    expect(screen.getByRole("listitem")).toHaveTextContent("Responsável 123 · Alvo 456");
    expect(screen.getByText("27/08/2026, 09:00:00").closest("time")).toHaveAttribute(
      "datetime",
      "2026-08-27T12:00:00.000Z",
    );
    expect(screen.getByText("marcador").parentElement).toHaveAttribute("aria-hidden", "true");
  });

  it("announces an empty timeline without inventing an event", () => {
    render(<Timeline emptyText="Nenhuma movimentação registrada." items={[]} label="Carreira" />);

    expect(screen.queryByRole("list", { name: "Carreira" })).not.toBeInTheDocument();
    expect(screen.getByText("Nenhuma movimentação registrada.")).toHaveAttribute("role", "status");
  });

  it("exposes metric labels and values as semantic term pairs", () => {
    const view = render(<MetricStrip items={[{ label: "EM PATRULHA", value: 4 }]} />);

    expect(view.container.querySelector("dl.metric-strip")).toBeInTheDocument();
    expect(screen.getByText("EM PATRULHA").closest("dt")).toBeInTheDocument();
    expect(screen.getByText("4").closest("dd")).toBeInTheDocument();
  });

  it("explains operational states with an outcome and a next action", () => {
    const view = render(
      <CommandState
        code="SYS / FALHA"
        title="Comunicação interrompida"
        happened="O serviço não respondeu."
        next="Tente novamente em alguns instantes."
        reference="ABC123"
        tone="danger"
      />,
    );

    expect(within(view.container).getByRole("alert")).toBeInTheDocument();
    expect(screen.getByText("O que aconteceu").closest("dt")).toBeInTheDocument();
    expect(screen.getByText("O serviço não respondeu.").closest("dd")).toBeInTheDocument();
    expect(screen.getByText("Próxima ação").closest("dt")).toBeInTheDocument();
    expect(screen.getByText("Referência ABC123")).toBeInTheDocument();
  });

  it("announces loading while keeping skeletons decorative", () => {
    const view = render(<LoadingState label="Carregando recrutamento" />);
    expect(screen.getByRole("status", { name: "Carregando recrutamento" })).toHaveAttribute("aria-busy", "true");
    expect(view.container.querySelectorAll('[aria-hidden="true"].skeleton')).toHaveLength(3);
  });
});
