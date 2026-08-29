import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { ActivityHeatmap } from "./activity-heatmap";

describe("activity heatmap", () => {
  afterEach(cleanup);

  it("exposes canonical cells interactively and keeps a table fallback", () => {
    render(<ActivityHeatmap timezone="America/Sao_Paulo" heatmap={{
      metric: "valid_segment_ms",
      unit: "milliseconds",
      start_at: Date.parse("2026-08-01T03:00:00Z"),
      end_at: Date.parse("2026-08-03T03:00:00Z"),
      truncated: false,
      dates: [{ key: "2026-08-01", label: "01/08", weekday: 5 }, { key: "2026-08-02", label: "02/08", weekday: 6 }],
      hours: [0, 1],
      cells: [{ date: "2026-08-01", hour: 1, value_ms: 5_400_000, member_count: 3, session_count: 4 }],
      max_value_ms: 5_400_000,
    }} />);
    const cell = screen.getByRole("gridcell", { name: /01\/08, 01h/ });
    fireEvent.click(cell);
    expect(screen.getAllByText(/1h 30m/)).toHaveLength(2);
    expect(cell).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getByText("Consultar células com atividade"));
    expect(screen.getByRole("table")).toBeInTheDocument();
  });
});
