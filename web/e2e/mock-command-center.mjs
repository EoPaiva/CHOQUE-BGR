import http from "node:http";

const host = "127.0.0.1";
const port = Number(process.env.MOCK_COMMAND_CENTER_PORT ?? 3101);
const applications = new Map();
let nextId = 1;

function respond(response, status, payload) {
  response.writeHead(status, {
    "Cache-Control": "no-store",
    "Content-Type": "application/json; charset=utf-8",
  });
  response.end(JSON.stringify(payload));
}

async function readJson(request) {
  const chunks = [];
  for await (const chunk of request) chunks.push(chunk);
  if (!chunks.length) return {};
  return JSON.parse(Buffer.concat(chunks).toString("utf8"));
}

function identity(request) {
  return String(request.headers["x-actor-discord-id"] ?? "");
}

function currentApplication(request) {
  return applications.get(identity(request)) ?? null;
}

const server = http.createServer(async (request, response) => {
  try {
    const url = new URL(request.url ?? "/", `http://${host}:${port}`);
    const path = url.pathname;

    if (path === "/__test__/health") {
      respond(response, 200, { status: "ok" });
      return;
    }
    if (path === "/__test__/state") {
      respond(response, 200, {
        total: applications.size,
        submitted: [...applications.values()].filter((item) => item.status === "SUBMITTED").length,
      });
      return;
    }
    if (path === "/v1/recruitment/current" && request.method === "GET") {
      respond(response, 200, {
        campaign: {
          id: 1,
          public_id: "e2e-campaign",
          name: "Alistamento E2E",
          status: "OPEN",
          opens_at: null,
          closes_at: null,
          minimum_age: 16,
          maximum_applications: null,
          question_count: 1,
        },
      });
      return;
    }

    const actor = identity(request);
    if (!actor || !request.headers["x-request-signature"]) {
      respond(response, 401, { detail: "Identidade sintética ausente." });
      return;
    }
    const application = currentApplication(request);

    if (path === "/v1/recruitment/eligibility" && request.method === "GET") {
      respond(response, 200, application ? {
        eligible: false,
        reasons: ["ACTIVE_APPLICATION"],
        active_application: {
          id: application.id,
          protocol: application.protocol,
          status: application.status,
        },
        cooldown_until: null,
      } : {
        eligible: true,
        reasons: [],
        active_application: null,
        cooldown_until: null,
      });
      return;
    }

    if (path === "/v1/recruitment/applications/start" && request.method === "POST") {
      const input = await readJson(request);
      const existing = currentApplication(request);
      if (existing) {
        respond(response, 409, { detail: "Candidatura ativa." });
        return;
      }
      const id = nextId++;
      const created = {
        id,
        protocol: `E2E-${String(id).padStart(5, "0")}`,
        status: "DRAFT",
        candidate_nick: input.candidate_nick,
        bgr_id: input.bgr_id,
        age: input.age,
        answer: null,
        questionStarted: false,
        submitted_at: null,
        version: 1,
      };
      applications.set(actor, created);
      respond(response, 200, { application_id: id, protocol: created.protocol });
      return;
    }

    if (path === "/v1/me/recruitment/application" && request.method === "GET") {
      respond(response, 200, application ? { application } : null);
      return;
    }

    const nextQuestion = path.match(/^\/v1\/recruitment\/applications\/(\d+)\/next-question$/);
    if (nextQuestion && request.method === "GET" && application) {
      if (application.answer !== null) {
        respond(response, 200, { complete: true, application_version: application.version });
      } else if (application.questionStarted) {
        respond(response, 200, {
          complete: false,
          id: 1,
          ordinal: 1,
          total: 1,
          status: "STARTED",
          security_level: "NORMAL",
          time_seconds: 600,
          question: {
            id: 1,
            title: "Como agir em uma situação operacional?",
            description: "Responda de forma objetiva.",
            type: "SHORT_TEXT",
            required: true,
            min_length: 2,
            max_length: 200,
            options: [],
            security_level: "NORMAL",
            allow_back: false,
          },
          started_at: Date.now(),
          expires_at: Date.now() + 600_000,
          draft: "",
          question_token: "e2e-question-token",
          application_version: application.version,
        });
      } else {
        respond(response, 200, {
          complete: false,
          id: 1,
          ordinal: 1,
          total: 1,
          status: "READY",
          security_level: "NORMAL",
          time_seconds: 600,
          application_version: application.version,
        });
      }
      return;
    }

    const startQuestion = path.match(/^\/v1\/recruitment\/applications\/(\d+)\/questions\/1\/start$/);
    if (startQuestion && request.method === "POST" && application) {
      application.questionStarted = true;
      respond(response, 200, {
        question: {
          id: 1,
          title: "Como agir em uma situação operacional?",
          description: "Responda de forma objetiva.",
          type: "SHORT_TEXT",
          required: true,
          min_length: 2,
          max_length: 200,
          options: [],
          security_level: "NORMAL",
          allow_back: false,
        },
        started_at: Date.now(),
        expires_at: Date.now() + 600_000,
        draft: "",
        question_token: "e2e-question-token",
      });
      return;
    }

    const saveAnswer = path.match(/^\/v1\/recruitment\/applications\/(\d+)\/questions\/1\/(autosave|submit)$/);
    if (saveAnswer && application && ["PATCH", "POST"].includes(request.method ?? "")) {
      const input = await readJson(request);
      if (saveAnswer[2] === "submit") {
        application.answer = input.answer;
        application.version += 1;
      }
      respond(response, 200, { ok: true });
      return;
    }

    const review = path.match(/^\/v1\/recruitment\/applications\/(\d+)\/review$/);
    if (review && request.method === "GET" && application) {
      respond(response, 200, {
        application: {
          ...application,
          discord_username: "candidato-anonimo-e2e",
          discord_account_verified: false,
        },
        requirements: {
          campaign_name: "Alistamento E2E",
          minimum_age: 16,
          declared_age: application.age,
          identity_verified: false,
          questions_completed: 1,
        },
        questions: [{
          ordinal: 1,
          title: "Como agir em uma situação operacional?",
          status: "SUBMITTED",
          answer: application.answer,
        }],
      });
      return;
    }

    const submitApplication = path.match(/^\/v1\/recruitment\/applications\/(\d+)\/submit$/);
    if (submitApplication && request.method === "POST" && application) {
      if (application.status === "DRAFT") {
        application.status = "SUBMITTED";
        application.submitted_at = Date.now();
        application.version += 1;
      }
      respond(response, 200, { application });
      return;
    }

    respond(response, 404, { detail: `Rota sintética ausente: ${request.method} ${path}` });
  } catch (error) {
    respond(response, 500, { detail: error instanceof Error ? error.message : "Erro sintético." });
  }
});

server.listen(port, host, () => {
  process.stdout.write(`MOCK_COMMAND_CENTER_READY http://${host}:${port}\n`);
});

for (const signal of ["SIGINT", "SIGTERM"]) {
  process.on(signal, () => server.close(() => process.exit(0)));
}
