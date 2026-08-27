import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  returnToPreviousRecruitmentQuestion,
  saveRecruitmentAnswer,
} from "@/app/recrutamento/actions";

import { CandidateQuestion, type ReadyQuestion } from "./candidate-question";

const recordIntegrity = vi.fn(async (input: unknown) => {
  void input;
});
const routerPush = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: vi.fn(), push: routerPush }),
}));

vi.mock("@/app/recrutamento/actions", () => ({
  startRecruitmentQuestion: vi.fn(),
  saveRecruitmentAnswer: vi.fn(async () => ({ ok: true })),
  submitRecruitmentApplication: vi.fn(async () => ({ ok: true })),
  returnToPreviousRecruitmentQuestion: vi.fn(async () => ({ ok: true })),
  recordRecruitmentIntegrity: (input: unknown) => recordIntegrity(input),
}));

const active: ReadyQuestion = {
  complete: false,
  id: 31,
  ordinal: 4,
  total: 24,
  completed: 3,
  status: "ACTIVE",
  security_level: "STRICT",
  question: {
    id: 31,
    title: "Descreva sua conduta em uma situação operacional.",
    description: null,
    type: "LONG_TEXT",
    required: true,
    min_length: 20,
    max_length: 500,
    options: [],
    security_level: "STRICT",
    allow_back: false,
  },
  started_at: Date.now(),
  expires_at: Date.now() + 300_000,
  draft: "",
  question_token: "signed-question-token",
};

describe("candidate controlled question", () => {
  beforeEach(() => {
    recordIntegrity.mockClear();
    routerPush.mockClear();
    vi.mocked(saveRecruitmentAnswer).mockReset();
    vi.mocked(saveRecruitmentAnswer).mockResolvedValue({ ok: true });
    vi.mocked(returnToPreviousRecruitmentQuestion).mockReset();
    vi.mocked(returnToPreviousRecruitmentQuestion).mockResolvedValue({ ok: true });
  });
  afterEach(() => cleanup());

  it("does not reveal the prompt before the server start", () => {
    render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={{
      complete: false,
      id: 31,
      ordinal: 4,
      total: 24,
      completed: 3,
      status: "NOT_STARTED",
      time_seconds: 300,
    }} />);
    expect(screen.getByText("Questão pronta")).toBeInTheDocument();
    expect(screen.getByText("13% concluído")).toBeInTheDocument();
    expect(screen.queryByText(active.question!.title)).not.toBeInTheDocument();
  });

  it("shows the factual five-stage journey during evaluation", () => {
    render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={active} />);
    const journey = screen.getByRole("list", { name: "Etapas da candidatura" });
    expect(journey).toHaveTextContent("Identificação");
    expect(journey).toHaveTextContent("Requisitos");
    expect(journey).toHaveTextContent("Avaliação");
    expect(journey).toHaveTextContent("Revisão");
    expect(journey).toHaveTextContent("Envio");
    expect(screen.getByText("Questão 4 de 24")).toBeInTheDocument();
    expect(screen.getByText("13% concluído")).toBeInTheDocument();
    expect(journey.querySelector('[aria-current="step"]')).toHaveTextContent("Avaliação");
  });

  it("moves the journey to review with complete factual progress", () => {
    render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={{
      complete: true,
      total: 24,
      completed: 24,
      application_version: 2,
    }} />);
    const journey = screen.getByRole("list", { name: "Etapas da candidatura" });
    expect(screen.getByText("100% concluído")).toBeInTheDocument();
    expect(journey.querySelector('[aria-current="step"]')).toHaveTextContent("Revisão");
  });

  it("routes a completed evaluation to review without submitting it", () => {
    render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={{
      complete: true,
      total: 24,
      completed: 24,
      application_version: 2,
    }} />);
    fireEvent.click(screen.getByRole("button", { name: "Revisar respostas" }));
    expect(routerPush).toHaveBeenCalledWith("/recrutamento/revisao");
    expect(screen.queryByRole("button", { name: "Confirmar e enviar candidatura" })).not.toBeInTheDocument();
  });

  it("offers explicit previous navigation only when the server allows it", async () => {
    render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={{
      complete: false,
      id: 32,
      ordinal: 5,
      total: 24,
      completed: 4,
      status: "NOT_STARTED",
      time_seconds: 300,
      back_navigation: {
        allowed: true,
        reason: "ALLOWED",
        message: "Você pode revisar a questão anterior antes de iniciar esta.",
        previous_ordinal: 4,
      },
    }} />);

    fireEvent.click(screen.getByRole("button", { name: "Questão anterior" }));
    await waitFor(() => expect(returnToPreviousRecruitmentQuestion).toHaveBeenCalledWith(5));
    expect(await screen.findByRole("status")).toHaveTextContent("Reabrindo a questão 4");
  });

  it("explains why previous navigation is locked", () => {
    render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={{
      complete: false,
      id: 32,
      ordinal: 5,
      total: 24,
      completed: 4,
      status: "NOT_STARTED",
      time_seconds: 300,
      back_navigation: {
        allowed: false,
        reason: "PREVIOUS_QUESTION_LOCKED",
        message: "A questão anterior não permite alterações após a confirmação.",
        previous_ordinal: 4,
      },
    }} />);

    expect(screen.getByRole("button", { name: "Questão anterior" })).toBeDisabled();
    expect(screen.getByText("A questão anterior não permite alterações após a confirmação.")).toBeInTheDocument();
  });

  it.each([
    ["paste", "PASTE_BLOCKED"],
    ["copy", "COPY_BLOCKED"],
    ["cut", "CUT_BLOCKED"],
    ["drop", "DROP_BLOCKED"],
  ] as const)("blocks %s without reading clipboard content", (eventName, eventType) => {
    render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={active} />);
    const textarea = screen.getByLabelText("SUA RESPOSTA");
    const event = new Event(eventName, { bubbles: true, cancelable: true });
    fireEvent(textarea, event);
    expect(event.defaultPrevented).toBe(true);
    expect(recordIntegrity).toHaveBeenCalledWith(expect.objectContaining({ eventType }));
  });

  it("tracks focus evidence without turning it into a decision", () => {
    render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={active} />);
    fireEvent.blur(window);
    fireEvent.focus(window);
    expect(recordIntegrity).toHaveBeenCalledWith(expect.objectContaining({ eventType: "WINDOW_BLURRED" }));
    expect(recordIntegrity).toHaveBeenCalledWith(expect.objectContaining({ eventType: "WINDOW_FOCUSED" }));
    expect(screen.queryByText(/reprov/i)).not.toBeInTheDocument();
  });

  it("blocks the long-press/context menu on controlled answers", () => {
    render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={active} />);
    const textarea = screen.getByLabelText("SUA RESPOSTA");
    const event = new MouseEvent("contextmenu", { bubbles: true, cancelable: true });
    fireEvent(textarea, event);
    expect(event.defaultPrevented).toBe(true);
    expect(screen.getByRole("status")).toHaveTextContent("menu de colagem");
  });

  it("blocks beforeinput paste events used by mobile browsers", () => {
    render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={active} />);
    const textarea = screen.getByLabelText("SUA RESPOSTA");
    const event = new InputEvent("beforeinput", {
      bubbles: true,
      cancelable: true,
      inputType: "insertFromPaste",
    });
    fireEvent(textarea, event);
    expect(event.defaultPrevented).toBe(true);
    expect(recordIntegrity).toHaveBeenCalledWith(
      expect.objectContaining({ eventType: "PASTE_BLOCKED" }),
    );
  });

  it("advances with a single explicit action", () => {
    render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={active} />);
    expect(screen.getByRole("button", { name: "Salvar e próxima questão" })).toBeInTheDocument();
    expect(screen.queryByText("Confirmar resposta?")).not.toBeInTheDocument();
  });

  it("presents a single-choice question as keyboard-accessible option cards", async () => {
    const singleChoice: ReadyQuestion = {
      ...active,
      question: {
        ...active.question!,
        type: "SINGLE_SELECT",
        options: ["Manter comunicação", "Encerrar a abordagem"],
      },
    };
    render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={singleChoice} />);
    fireEvent.click(screen.getByRole("radio", { name: /Manter comunicação/ }));
    expect(screen.getByRole("radio", { name: /Manter comunicação/ })).toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "Salvar e próxima questão" }));
    await waitFor(() => expect(saveRecruitmentAnswer).toHaveBeenCalledWith(
      expect.objectContaining({ answer: "Manter comunicação", submit: true }),
    ));
  });

  it("replaces the submitted question when the server returns the next one", async () => {
    const { rerender } = render(
      <CandidateQuestion applicationId={5} protocol="AL-00005" ready={active} />,
    );
    rerender(
      <CandidateQuestion applicationId={5} protocol="AL-00005" ready={{
        complete: false,
        id: 32,
        ordinal: 5,
        total: 24,
        completed: 4,
        status: "NOT_STARTED",
        time_seconds: 300,
      }} />,
    );
    await waitFor(() => expect(screen.getByText("Questão pronta")).toBeInTheDocument());
    expect(screen.getByText("QUESTÃO 05 DE 24")).toBeInTheDocument();
    expect(screen.queryByText(active.question!.title)).not.toBeInTheDocument();
  });

  it("locks the old question and reports progress after a successful confirmation", async () => {
    render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={active} />);
    fireEvent.click(screen.getByRole("button", { name: "Salvar e próxima questão" }));
    await waitFor(() => expect(saveRecruitmentAnswer).toHaveBeenCalledWith(
      expect.objectContaining({ questionId: 31, submit: true }),
    ));
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Resposta confirmada. Preparando a próxima questão",
    );
    expect(screen.getByRole("button", { name: "Salvando..." })).toBeDisabled();
  });

  it("shows a server validation error and lets the candidate correct the answer", async () => {
    vi.mocked(saveRecruitmentAnswer).mockResolvedValueOnce({
      ok: false,
      error: "Resposta abaixo do mínimo configurado.",
    });
    render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={active} />);
    fireEvent.click(screen.getByRole("button", { name: "Salvar e próxima questão" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Resposta abaixo do mínimo");
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Salvar e próxima questão" })).toBeEnabled();
    });
  });

  it("reports pending, saving and saved autosave states", async () => {
    vi.useFakeTimers();
    let resolveSave: ((result: { ok: boolean }) => void) | undefined;
    vi.mocked(saveRecruitmentAnswer).mockReturnValueOnce(new Promise((resolve) => {
      resolveSave = resolve;
    }));
    try {
      render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={active} />);
      expect(screen.getByRole("status")).toHaveTextContent("Salvo");
      fireEvent.change(screen.getByLabelText("SUA RESPOSTA"), {
        target: { value: "Resposta alterada e ainda não confirmada." },
      });
      expect(screen.getByRole("status")).toHaveTextContent("Alteração pendente");

      await act(async () => vi.advanceTimersByTimeAsync(3_000));
      expect(saveRecruitmentAnswer).toHaveBeenCalledWith(
        expect.objectContaining({ submit: false }),
      );
      expect(screen.getByRole("status")).toHaveTextContent("Salvando");

      await act(async () => {
        resolveSave?.({ ok: true });
        await Promise.resolve();
      });
      expect(screen.getByRole("status")).toHaveTextContent("Salvo");
    } finally {
      vi.useRealTimers();
    }
  });

  it("persists an edit made while an earlier autosave is still in flight", async () => {
    vi.useFakeTimers();
    let resolveFirstSave: ((result: { ok: boolean }) => void) | undefined;
    vi.mocked(saveRecruitmentAnswer)
      .mockReturnValueOnce(new Promise((resolve) => {
        resolveFirstSave = resolve;
      }))
      .mockResolvedValueOnce({ ok: true });
    try {
      render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={active} />);
      const answerField = screen.getByLabelText("SUA RESPOSTA");
      fireEvent.change(answerField, { target: { value: "Primeira versão do rascunho." } });
      await act(async () => vi.advanceTimersByTimeAsync(3_000));
      fireEvent.change(answerField, { target: { value: "Versão mais recente do rascunho." } });

      await act(async () => {
        resolveFirstSave?.({ ok: true });
        await Promise.resolve();
        await Promise.resolve();
      });

      expect(saveRecruitmentAnswer).toHaveBeenCalledTimes(2);
      expect(saveRecruitmentAnswer).toHaveBeenLastCalledWith(expect.objectContaining({
        answer: "Versão mais recente do rascunho.",
        submit: false,
      }));
      expect(screen.getByRole("status")).toHaveTextContent("Salvo");
    } finally {
      vi.useRealTimers();
    }
  });

  it("flushes a dirty draft on blur and offers an explicit retry after failure", async () => {
    vi.mocked(saveRecruitmentAnswer)
      .mockResolvedValueOnce({ ok: false, error: "API temporariamente indisponível." })
      .mockResolvedValueOnce({ ok: true });
    render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={active} />);
    fireEvent.change(screen.getByLabelText("SUA RESPOSTA"), {
      target: { value: "Resposta que precisa ser persistida no servidor." },
    });
    fireEvent.blur(window);

    expect(await screen.findByRole("status")).toHaveTextContent("Erro ao salvar");
    expect(screen.getByRole("status")).toHaveTextContent("API temporariamente indisponível");
    fireEvent.click(screen.getByRole("button", { name: "Tentar salvar novamente" }));
    await waitFor(() => expect(saveRecruitmentAnswer).toHaveBeenCalledTimes(2));
    expect(screen.getByRole("status")).toHaveTextContent("Salvo");
  });

  it("flushes a dirty draft when the page becomes hidden", async () => {
    const originalHidden = document.hidden;
    Object.defineProperty(document, "hidden", { configurable: true, value: true });
    try {
      render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={active} />);
      fireEvent.change(screen.getByLabelText("SUA RESPOSTA"), {
        target: { value: "Rascunho salvo ao ocultar a página." },
      });
      fireEvent(document, new Event("visibilitychange"));
      await waitFor(() => expect(saveRecruitmentAnswer).toHaveBeenCalledWith(
        expect.objectContaining({ submit: false }),
      ));
    } finally {
      Object.defineProperty(document, "hidden", { configurable: true, value: originalHidden });
    }
  });

  it("guards browser exit only while a draft has unconfirmed changes", async () => {
    render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={active} />);
    const cleanExit = new Event("beforeunload", { cancelable: true });
    fireEvent(window, cleanExit);
    expect(cleanExit.defaultPrevented).toBe(false);

    fireEvent.change(screen.getByLabelText("SUA RESPOSTA"), {
      target: { value: "Alteração ainda não persistida." },
    });
    const dirtyExit = new Event("beforeunload", { cancelable: true });
    fireEvent(window, dirtyExit);
    expect(dirtyExit.defaultPrevented).toBe(true);

    fireEvent.blur(window);
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Salvo"));
    const savedExit = new Event("beforeunload", { cancelable: true });
    fireEvent(window, savedExit);
    expect(savedExit.defaultPrevented).toBe(false);
  });

  it("keeps clipboard available when an audited accessibility adaptation exists", () => {
    const adapted: ReadyQuestion = {
      ...active,
      question: { ...active.question!, clipboard_adapted: true },
    };
    render(<CandidateQuestion applicationId={5} protocol="AL-00005" ready={adapted} />);
    const event = new Event("paste", { bubbles: true, cancelable: true });
    fireEvent(screen.getByLabelText("SUA RESPOSTA"), event);
    expect(event.defaultPrevented).toBe(false);
  });
});
