import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { NeuralCore } from "./neural-core";

describe("neural core", () => {
  afterEach(cleanup);
  it("keeps the documented topology navigable and filterable", () => {
    render(<NeuralCore />);
    expect(screen.getByText("Modo demonstrativo.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /API/ })).toBeInTheDocument();
    expect(screen.getByText("FLUXO SIMULADO")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Filtrar entidades do Neural Core"), { target: { value: "workflow" } });
    expect(screen.getByRole("button", { name: /Bot Discord/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Banco/ })).not.toBeInTheDocument();
  });
});
