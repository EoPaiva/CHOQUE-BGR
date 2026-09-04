import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { RecruitmentProgress } from "./recruitment-progress";

describe("recruitment progress", () => {
  afterEach(() => cleanup());

  it("exposes all five steps and marks the current one without relying on color", () => {
    render(<RecruitmentProgress current="requirements" />);

    const navigation = screen.getByRole("navigation", { name: "Etapas da candidatura" });
    expect(within(navigation).getAllByRole("listitem")).toHaveLength(5);
    expect(within(navigation).getByText("Identificação").closest("li")).toHaveTextContent("Concluída");
    const current = within(navigation).getByText("Requisitos").closest("li");
    expect(current).toHaveAttribute("aria-current", "step");
    expect(current).toHaveTextContent("Etapa atual");
    expect(within(navigation).getByText("Avaliação").closest("li")).toHaveTextContent("A seguir");
  });
});
