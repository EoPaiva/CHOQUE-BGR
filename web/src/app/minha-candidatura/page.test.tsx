import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  getRecruitmentCandidateIdentity: vi.fn(),
  recruitmentCandidateFetch: vi.fn(),
}));

vi.mock("@/lib/api", () => ({ recruitmentCandidateFetch: mocks.recruitmentCandidateFetch }));
vi.mock("@/lib/identity", () => ({
  getRecruitmentCandidateIdentity: mocks.getRecruitmentCandidateIdentity,
}));
vi.mock("../login/actions", () => ({ loginForRecruitment: vi.fn() }));
vi.mock("../recrutamento/actions", () => ({ withdrawRecruitmentApplication: vi.fn() }));

import MyRecruitmentApplicationPage from "./page";

describe("candidate application timeline", () => {
  afterEach(() => vi.clearAllMocks());

  it("renders only the public history through the shared timeline contract", async () => {
    mocks.getRecruitmentCandidateIdentity.mockResolvedValue({ discordId: "5151001" });
    mocks.recruitmentCandidateFetch.mockResolvedValue({
      application: {
        id: 1,
        protocol: "REC-2026-0001",
        stage: "FINAL_REVIEW",
        status: "UNDER_REVIEW",
        version: 3,
      },
      history: [{
        created_at: Date.parse("2026-08-27T12:00:00.000Z"),
        event_type: "APPLICATION_SUBMITTED",
        public_message: "Sua candidatura foi recebida.",
      }],
      progress: { completed: 2, total: 2 },
    });

    render(await MyRecruitmentApplicationPage());
    const timeline = screen.getByRole("list", { name: "Linha do tempo da candidatura" });

    expect(within(timeline).getByRole("listitem")).toHaveTextContent("Sua candidatura foi recebida.");
    expect(within(timeline).queryByText("APPLICATION_SUBMITTED")).not.toBeInTheDocument();
    expect(within(timeline).getByText(/27\/08\/2026/).closest("time")).toHaveAttribute(
      "datetime",
      "2026-08-27T12:00:00.000Z",
    );
  });
});
