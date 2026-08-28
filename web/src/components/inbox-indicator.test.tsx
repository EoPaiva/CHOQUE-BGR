import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { InboxIndicator } from "./inbox-indicator";

describe("factual inbox indicator", () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
  it("links a canonical count without claiming unread messages", async () => {
    const fetcher = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ total: 124 }) });
    vi.stubGlobal("fetch", fetcher);
    render(<InboxIndicator pathname="/dashboard" />);
    await waitFor(() => expect(screen.getByRole("link")).toHaveAccessibleName(/124 pendências administrativas/));
    expect(screen.getByText("99+")).toBeInTheDocument();
    expect(screen.getByRole("link")).toHaveAttribute("href", "/inbox");
    expect(fetcher).toHaveBeenCalledWith("/api/inbox-summary", expect.objectContaining({ cache: "no-store" }));
  });
  it("clears stale counts on failure and recovers on focus", async () => {
    const fetcher = vi.fn().mockResolvedValueOnce({ ok: true, json: async () => ({ total: 4 }) })
      .mockResolvedValueOnce({ ok: false }).mockResolvedValue({ ok: true, json: async () => ({ total: 0 }) });
    vi.stubGlobal("fetch", fetcher);
    render(<InboxIndicator pathname="/dashboard" />);
    await waitFor(() => expect(screen.getByRole("link")).toHaveAccessibleName(/4 pendências/));
    await act(async () => { fireEvent.focus(window); });
    expect(screen.getByRole("link")).toHaveAccessibleName(/indisponível/);
    await act(async () => { fireEvent.focus(window); });
    expect(screen.getByRole("link")).toHaveAccessibleName(/0 pendências/);
  });
  it("aborts in-flight work on navigation and unmount", async () => {
    const signals: AbortSignal[] = [];
    vi.stubGlobal("fetch", vi.fn((_url, options) => {
      signals.push(options.signal); return new Promise(() => {});
    }));
    const view = render(<InboxIndicator pathname="/dashboard" />);
    view.rerender(<InboxIndicator pathname="/inbox" />);
    expect(signals[0].aborted).toBe(true);
    view.unmount();
    expect(signals[1].aborted).toBe(true);
  });
});
