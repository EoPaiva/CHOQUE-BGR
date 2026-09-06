import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  push: vi.fn(),
  submit: vi.fn(),
}));

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: mocks.push }) }));
vi.mock("@/app/recrutamento/actions", () => ({
  submitRecruitmentApplication: mocks.submit,
}));

import { RecruitmentReviewConfirmation } from "./recruitment-review-confirmation";

describe("recruitment final confirmation", () => {
  beforeEach(() => {
    mocks.push.mockReset();
    mocks.submit.mockReset();
    mocks.submit.mockResolvedValue({ ok: true });
  });
  afterEach(() => cleanup());

  it("does not submit until the candidate explicitly confirms the review", async () => {
    render(<RecruitmentReviewConfirmation applicationId={7} applicationVersion={3} />);
    fireEvent.click(screen.getByRole("button", { name: /Confirmar e enviar/i }));
    expect(screen.getByRole("status")).toHaveTextContent("Confirme que revisou");
    expect(mocks.submit).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: /Confirmar e enviar/i }));
    await waitFor(() => expect(mocks.submit).toHaveBeenCalledWith(7, 3));
    expect(mocks.push).toHaveBeenCalledWith("/recrutamento/enviado");
  });
});
