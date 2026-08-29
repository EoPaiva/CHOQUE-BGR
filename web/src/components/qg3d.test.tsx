import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Qg3d } from "./qg3d";

describe("qg3d", () => {
  afterEach(cleanup);
  it("exposes the demonstrative room and reduced-motion control", () => {
    render(<Qg3d />);
    expect(screen.getByText("Visualização demonstrativa.")).toBeInTheDocument();
    const control = screen.getByRole("button", { name: "Reduzir movimento" });
    fireEvent.click(control);
    expect(screen.getByRole("button", { name: "Ativar movimento" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /RECRUTAMENTO/ }));
    expect(screen.getByText(/estação abstrata/)).toBeInTheDocument();
  });
});
