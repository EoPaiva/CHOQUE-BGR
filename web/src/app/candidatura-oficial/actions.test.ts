import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => {
  class ApiError extends Error {
    constructor(
      message: string,
      readonly status: number,
      readonly correlationId: string,
    ) {
      super(message);
    }
  }
  return {
    ApiError,
    commandCenterFetch: vi.fn(),
    redirect: vi.fn((location: string) => {
      throw new Error(`REDIRECT:${location}`);
    }),
    revalidatePath: vi.fn(),
  };
});

vi.mock("next/cache", () => ({ revalidatePath: mocks.revalidatePath }));
vi.mock("next/navigation", () => ({ redirect: mocks.redirect }));
vi.mock("@/lib/api", () => ({
  CommandCenterApiError: mocks.ApiError,
  commandCenterFetch: mocks.commandCenterFetch,
}));

import {
  saveOfficerDraft,
  startOfficerApplication,
  submitOfficerApplication,
} from "./actions";

function draftForm() {
  const formData = new FormData();
  formData.set("applicationId", "14");
  formData.set("answer:9", "Resposta profissional com mais de vinte caracteres.");
  return formData;
}

describe("public officer application actions", () => {
  beforeEach(() => {
    mocks.commandCenterFetch.mockReset();
    mocks.redirect.mockClear();
    mocks.revalidatePath.mockClear();
  });

  it("returns start failures to the page with the API reference", async () => {
    mocks.commandCenterFetch.mockRejectedValue(
      new mocks.ApiError("Falha da API", 503, "officer-start-1"),
    );
    await expect(startOfficerApplication()).rejects.toThrow(
      "REDIRECT:/candidatura-oficial?notice=start-failed&reference=officer-start-1",
    );
  });

  it("rejects malformed hidden identifiers without calling the API", async () => {
    const formData = draftForm();
    formData.set("applicationId", "invalid");
    await expect(saveOfficerDraft(formData)).rejects.toThrow(
      "REDIRECT:/candidatura-oficial?notice=invalid-form",
    );
    expect(mocks.commandCenterFetch).not.toHaveBeenCalled();
  });

  it("saves the draft and provides local success feedback", async () => {
    mocks.commandCenterFetch.mockResolvedValue({ saved: true });
    await expect(saveOfficerDraft(draftForm())).rejects.toThrow(
      "REDIRECT:/candidatura-oficial?notice=draft-saved",
    );
    expect(mocks.commandCenterFetch).toHaveBeenCalledWith(
      "/v1/officer-candidacy/applications/14/answers/9",
      expect.objectContaining({ method: "PUT" }),
    );
  });

  it("does not report submission when the final API call fails", async () => {
    mocks.commandCenterFetch
      .mockResolvedValueOnce({ saved: true })
      .mockRejectedValueOnce(new mocks.ApiError("Falha final", 409, "officer-submit-2"));
    await expect(submitOfficerApplication(draftForm())).rejects.toThrow(
      "REDIRECT:/candidatura-oficial?notice=submit-failed&reference=officer-submit-2",
    );
    expect(mocks.redirect).toHaveBeenCalledTimes(1);
  });
});
