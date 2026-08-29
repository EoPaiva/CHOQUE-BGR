import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { NeuralCore } from "./neural-core";

describe("neural core", () => {
  afterEach(cleanup);
  it("keeps the documented topology navigable and filterable", () => {
    render(<NeuralCore />);
    expect(screen.getByText("Modo demonstrativo.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Centro de Comando/ })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Filtrar entidades do Neural Core"), { target: { value: "workflow" } });
    expect(screen.getByText("Auditoria")).toBeInTheDocument();
    expect(screen.queryByText("Recrutamento")).not.toBeInTheDocument();
  });
});
