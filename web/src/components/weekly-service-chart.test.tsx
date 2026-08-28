import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { WeeklyServiceChart } from "./weekly-service-chart";

describe("weekly service evidence", () => {
  afterEach(cleanup);
  it("keeps missing data different from zero", () => {
    render(<WeeklyServiceChart periods={[]} />);
    expect(screen.getByText("Sem fechamentos semanais")).toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });
  it("shows chronological closed periods, zero, guild dates and a full alternative table", () => {
    const start = Date.parse("2026-08-10T03:00:00Z");
    const week = 7 * 86_400_000;
    const view = render(<WeeklyServiceChart timezone="America/Sao_Paulo" periods={[
      { start_at: start + week, end_at: start + 2 * week, total_ms: 1_800_000, member_count: 2, statuses: { FULFILLED: 1 } },
      { start_at: start, end_at: start + week, total_ms: 0, member_count: 1 },
      { start_at: start, end_at: start + week, total_ms: -1 },
    ]} />);
    expect(view.container.querySelectorAll("rect")).toHaveLength(2);
    expect(screen.getByRole("img")).toHaveAccessibleName(/Valores completos na tabela/);
    fireEvent.click(screen.getByText("Consultar valores e composição semanal"));
    const table = screen.getByRole("table");
    expect(within(table).getAllByRole("row")[1]).toHaveTextContent("10/08 – 16/08");
    expect(table).toHaveTextContent("30m");
    expect(table).toHaveTextContent("1 cumpriram");
  });
  it("bounds the chart to eight periods without mutating the input", () => {
    const periods = Array.from({ length: 12 }, (_, i) => ({ start_at: (12 - i) * 86_400_000, end_at: (13 - i) * 86_400_000, total_ms: 0 }));
    const original = [...periods];
    const view = render(<WeeklyServiceChart timezone="invalid" periods={periods} />);
    expect(view.container.querySelectorAll("rect")).toHaveLength(8);
    expect(periods).toEqual(original);
    expect(view.container).toHaveTextContent("UTC (fuso da guild não informado)");
  });
});
