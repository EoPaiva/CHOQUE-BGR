import { render, screen } from "@testing-library/react";
import { useEffect } from "react";
import { afterAll, describe, expect, it, vi } from "vitest";

describe("shared DOM teardown", () => {
  const unmounted = vi.fn();

  function Probe() {
    useEffect(() => () => unmounted(), []);
    return <span>Mounted probe</span>;
  }

  afterAll(() => {
    expect(unmounted).toHaveBeenCalledTimes(1);
    expect(document.body).toBeEmptyDOMElement();
  });

  it("unmounts components and clears the DOM through the shared hook", () => {
    render(<Probe />);
    expect(screen.getByText("Mounted probe")).toBeInTheDocument();
    expect(unmounted).not.toHaveBeenCalled();
  });
});
