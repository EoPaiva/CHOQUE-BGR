import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { OperationalPerformanceChart } from "./operational-performance-chart";

describe("operational performance chart", () => {
  afterEach(cleanup);

  it("shows canonical hours on hover and pins detail on click", () => {
    const view = render(<OperationalPerformanceChart periods={[
      { start_at: Date.parse("2026-08-01T03:00:00Z"), end_at: Date.parse("2026-08-02T03:00:00Z"), total_ms: 3_600_000, member_count: 4 },
    ]} timezone="America/Sao_Paulo" />);
    const point = view.container.querySelector(".performance-point");
    expect(point).toBeTruthy();
    fireEvent.mouseEnter(point!);
    expect(screen.getByText(/contabilizadas/)).toHaveTextContent("1h 00m contabilizadas");
    fireEvent.click(point!);
    expect(screen.getByText(/Fixado/)).toBeInTheDocument();
  });

  it("keeps a complete table fallback and filters to a selected day", () => {
    const view = render(<OperationalPerformanceChart periods={[
      { start_at: Date.parse("2026-08-01T03:00:00Z"), end_at: Date.parse("2026-08-02T03:00:00Z"), total_ms: 3_600_000 },
      { start_at: Date.parse("2026-08-02T03:00:00Z"), end_at: Date.parse("2026-08-03T03:00:00Z"), total_ms: 7_200_000 },
    ]} timezone="America/Sao_Paulo" />);
    fireEvent.change(screen.getByLabelText("Selecionar período do gráfico"), { target: { value: "day" } });
    fireEvent.change(screen.getByLabelText("Selecionar dia"), { target: { value: "2026-08-01" } });
    expect(view.container.querySelectorAll(".performance-point")).toHaveLength(1);
    fireEvent.click(screen.getByText("Consultar valores e composição semanal"));
    expect(screen.getByRole("table")).toBeInTheDocument();
  });
});
