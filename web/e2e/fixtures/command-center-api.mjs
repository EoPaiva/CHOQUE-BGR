import { createHash, createHmac, timingSafeEqual } from "node:crypto";
import { createServer } from "node:http";

const fixtureEnabled = process.env.CHOQUE_E2E_FIXTURE === "signed-local-v1";
const port = Number(process.env.CHOQUE_E2E_FIXTURE_PORT ?? 3011);
const internalSecret = process.env.COMMAND_CENTER_INTERNAL_SECRET ?? "";
const actorId = process.env.CHOQUE_E2E_ACTOR_ID ?? "";
const allowedGuilds = new Set(
  (process.env.CHOQUE_E2E_ALLOWED_GUILDS ?? "")
    .split(",")
    .map((value) => value.trim())
    .filter(Boolean),
);

if (
  !fixtureEnabled
  || !Number.isSafeInteger(port)
  || port < 1024
  || !internalSecret
  || !actorId
  || !allowedGuilds.size
) {
  throw new Error("The signed local E2E fixture requires its complete explicit configuration.");
}

const generatedAt = Date.parse("2026-08-26T15:30:00.000Z");
const accessContext = {
  access: {
    authorization_version: 7,
    permissions: ["*"],
    profile: "ALTO_COMANDO",
    profile_name: "Alto Comando",
  },
  guild_id: 4242,
  member: {
    character_id: "BGR-0001",
    discord_id: Number(actorId),
    discord_present: true,
    discord_synced_at: generatedAt,
    functions: [{ code: "ALTO_COMANDO", id: 1, name: "Alto Comando" }],
    identity_sync_status: "SYNCED",
    mta_nick: "Mateus E2E",
    primary_position: { code: "ALTO_COMANDO", id: 1, name: "Alto Comando" },
    rank: { code: "CEL", id: 1, name: "Coronel" },
    rank_name: "Coronel",
    rank_prefix: "CEL",
    status: "ACTIVE",
  },
};

const transferPending = {
  ticket_id: 41, protocol: "TRF-4242-000041", requester_id: "1541908574463070311",
  mta_nick: "Rafael Transferido", character_id: "812", origin_organization: "Polícia Militar",
  origin_rank: "Cabo", motivation: "Mudança de unidade e continuidade da carreira operacional.",
  status: "PENDING", ticket_status: "IN_REVIEW", assigned_to: actorId, version: 1,
  created_at: generatedAt - 86_400_000, updated_at: generatedAt,
  approved_rank: null, max_rank_level_snapshot: null, decided_by: null, decided_at: null,
  decision_reason: null, applied_by: null, applied_at: null, registration: null,
  rank_options: [{ id: 2, name: "Recruta", level: 1 }, { id: 3, name: "Soldado", level: 2 }],
  history_has_more: false,
  history: [{ id: 1, event_type: "SUBMITTED", actor_id: "1541908574463070311", created_at: generatedAt - 86_400_000, reason: null }],
};
const transferApproved = {
  ...transferPending, ticket_id: 42, protocol: "TRF-4242-000042", mta_nick: "Luana Transferida",
  requester_id: "1541908574463070312", status: "APPROVED", ticket_status: "APPROVED", version: 2,
  approved_rank: { id: 3, name: "Soldado", level: 2 }, max_rank_level_snapshot: 2,
  decided_by: actorId, decided_at: generatedAt - 3_600_000,
  decision_reason: "Documentação de origem conferida. Patente autorizada dentro do teto.",
  registration: { status: "PENDING", reason: null, reviewed_by: null, reviewed_at: null },
  rank_options: [], history: [
    { ...transferPending.history[0], actor_id: "1541908574463070312" },
    { id: 2, event_type: "APPROVED", actor_id: actorId, created_at: generatedAt - 3_600_000, reason: null },
  ],
};

const dashboard = {
  capabilities: {
    view_all_operations: true,
    view_changes: true,
    view_inbox: true,
    view_patrols: true,
    view_readiness: true,
  },
  changes: {
    counts: { promotions: 2, transfers: 1, trainings: 3 },
    events: [
      {
        aggregate_id: "BGR-0001",
        aggregate_type: "MEMBER",
        created_at: generatedAt - 120_000,
        event_type: "MEMBER_PROMOTED",
        id: 31,
      },
      {
        aggregate_id: "TRF-2026-001",
        aggregate_type: "TRANSFER",
        created_at: generatedAt - 420_000,
        event_type: "TRANSFER_APPROVED",
        id: 30,
      },
      {
        aggregate_id: "COE-04",
        aggregate_type: "TRAINING",
        created_at: generatedAt - 720_000,
        event_type: "TRAINING_COMPLETED",
        id: 29,
      },
    ],
  },
  generated_at: generatedAt,
  inbox: [{
    data: { code: "TRF-2026-001", created_at: generatedAt - 600_000, status: "PENDING" },
    id: 1,
    type: "TRANSFER",
  }],
  patrols: [{
    id: 7,
    member_count: 2,
    member_names: "Mateus E2E | Sentinela",
    sequence_number: 7,
    started_at: generatedAt - 900_000,
    status: "ACTIVE",
    voice_channel_name: "CALL ALFA",
  }],
  queue: [{
    id: 1,
    mta_nick: "Batedor",
    queue_entered_at: generatedAt - 300_000,
  }],
  readiness: {
    counts: {
      AVAILABLE_FOR_PATROL: 5,
      AWAY: 1,
      IN_TRAINING: 2,
      ON_PATROL: 2,
      QUEUED: 1,
      SUSPENDED: 0,
    },
  },
};

const readiness = {
  generated_at: generatedAt,
  summary: dashboard.readiness,
  weekly: {
    average_ms: 65 * 60_000,
    end_at: generatedAt - 1_000,
    goal_minutes: 100,
    start_at: Date.parse("2026-08-24T03:00:00.000Z"),
    statuses: { EXEMPT: 1, FULFILLED: 1, NEAR: 1, NOT_MET: 1 },
    total_ms: 260 * 60_000,
  },
  members: [
    { activity_status: "NEAR", discord_id: actorId, goal_minutes: 100, mta_nick: "Mateus E2E", rank_name: "Coronel", status: "ACTIVE", total_ms: 80 * 60_000 },
    { activity_status: "NOT_MET", discord_id: "4242002", goal_minutes: 100, mta_nick: "Sentinela", rank_name: "Soldado", status: "ACTIVE", total_ms: 30 * 60_000 },
    { activity_status: "FULFILLED", discord_id: "4242003", goal_minutes: 100, mta_nick: "Batedor", rank_name: "Cabo", status: "ACTIVE", total_ms: 150 * 60_000 },
    { activity_status: "EXEMPT", discord_id: "4242004", exemption_reason: "ABSENCE", goal_minutes: 100, mta_nick: "Reserva", rank_name: "Cabo", status: "AWAY", total_ms: 0 },
  ],
};

const reports = {
  generated_at: generatedAt,
  timezone: "America/Sao_Paulo",
  origin: "canonical.activity",
  daily: { start_at: generatedAt - 12 * 60 * 60_000, end_at: generatedAt, total_ms: 5 * 60 * 60_000 },
  weekly: {
    start_at: Date.parse("2026-08-24T03:00:00.000Z"),
    end_at: generatedAt,
    total_ms: 260 * 60_000,
    statuses: { EXEMPT: 1, FULFILLED: 1, NEAR: 1, NOT_MET: 1 },
  },
  monthly: { start_at: Date.parse("2026-08-01T03:00:00.000Z"), end_at: generatedAt, total_ms: 960 * 60_000 },
  points: { active: 2, grace: 1, review: 1, closed: 18, valid: 16, invalidated: 2 },
  weekly_history: [
    { start_at: Date.parse("2026-08-17T03:00:00.000Z"), end_at: Date.parse("2026-08-24T03:00:00.000Z"), total_ms: 710 * 60_000, member_count: 4, statuses: { EXEMPT: 0, FULFILLED: 3, NEAR: 0, NOT_MET: 1 } },
    { start_at: Date.parse("2026-08-10T03:00:00.000Z"), end_at: Date.parse("2026-08-17T03:00:00.000Z"), total_ms: 640 * 60_000, member_count: 4, statuses: { EXEMPT: 1, FULFILLED: 2, NEAR: 1, NOT_MET: 0 } },
    { start_at: Date.parse("2026-08-03T03:00:00.000Z"), end_at: Date.parse("2026-08-10T03:00:00.000Z"), total_ms: 590 * 60_000, member_count: 4, statuses: { EXEMPT: 0, FULFILLED: 2, NEAR: 1, NOT_MET: 1 } },
  ],
};

dashboard.weekly_history = { periods: reports.weekly_history, timezone: reports.timezone };
dashboard.health = { components: [
  { key: "BOT", label: "Bot / Gateway", state: "UNKNOWN", observed_at: null, source: "Monitor do bot (fixture)", detail: "Sem sinal recente confirmado; não implica indisponibilidade." },
  { key: "DB", label: "Banco de dados", state: "OPERACIONAL", observed_at: generatedAt, source: "Leituras do dashboard (fixture)", detail: "Consultas concluídas nesta requisição." },
  { key: "API", label: "API", state: "OPERACIONAL", observed_at: generatedAt, source: "GET /v1/dashboard (fixture)", detail: "Resposta autenticada nesta requisição." },
] };
readiness.history = reports.weekly_history;
readiness.timezone = reports.timezone;

const changes = {
  counts: {
    MEMBER_PROMOTED: 2,
    TRAINING_COMPLETED: 3,
    TRANSFER_APPROVED: 1,
  },
  events: dashboard.changes.events,
};

const auditRows = [
  {
    action: "MEMBER_PROMOTION",
    actor_id: actorId,
    after_json: "fixture-json-interno-nao-exibivel",
    before_json: "fixture-json-interno-nao-exibivel",
    correlation_id: "audit-2026-000003",
    created_at: generatedAt - 180_000,
    delivery_status: "DELIVERED",
    id: 3,
    reason: "Progressão funcional aprovada pelo comando responsável.",
    target_id: 4242003,
  },
  {
    action: "TRANSFER_APPROVED",
    actor_id: actorId,
    correlation_id: "audit-2026-000002",
    created_at: generatedAt - 480_000,
    delivery_status: "PENDING",
    id: 2,
    reason: "Movimentação administrativa validada.",
    target_id: 4242002,
  },
  {
    action: "IDENTITY_RECONCILED",
    actor_id: null,
    correlation_id: "audit-2026-000001",
    created_at: generatedAt - 780_000,
    delivery_status: "DELIVERED",
    id: 1,
    reason: "Reconciliação automática concluída.",
    target_id: 4242001,
  },
];

const selfDossier = {
  dossier: {
    absences: [{ id: 1, starts_at: generatedAt - 86400000, ends_at: generatedAt, status: "ENDED", reason: "Ausência aprovada de teste" }],
    training_evaluations: [{ id: 1, created_at: generatedAt, attendance: "PRESENT", result: "APPROVED", performance: "Boa execução", observation: "Treino concluído de teste" }],
    recruit_evaluations: [{ id: 1, created_at: generatedAt, outcome: "APPROVED", observation: "Avaliação de teste" }],
    flags: [],
    member: { ...accessContext.member, joined_at: Date.parse("2025-02-10T15:00:00.000Z") },
    patrol_statistics: { total: 18 },
    personnel_actions: [
      {
        action_type: "PROMOTION",
        created_at: Date.parse("2026-07-14T18:30:00.000Z"),
        id: 51,
        reason: "Progressão funcional aprovada por mérito operacional.",
      },
      {
        action_type: "TRANSFER",
        created_at: Date.parse("2026-04-02T21:15:00.000Z"),
        id: 50,
        reason: "Movimentação interna para o Alto Comando.",
      },
    ],
    punishments: [{
      id: 61,
      punishment_type: "WARNING",
      reason: "Registro encerrado após cumprimento da orientação.",
      status: "FULFILLED",
    }],
    qualifications: [
      {
        course_name: "Comando de Patrulha",
        id: 71,
        recorded_at: Date.parse("2026-06-05T20:00:00.000Z"),
        result: "APPROVED",
      },
      {
        course_name: "Abordagem Avançada",
        id: 72,
        recorded_at: Date.parse("2026-03-18T19:00:00.000Z"),
        result: "APPROVED",
      },
    ],
    valid_hours_ms: 47 * 60 * 60_000 + 35 * 60_000,
  },
  eligibility: {
    checks: {
      active_status: true,
      minimum_rank_days: true,
      minimum_valid_hours: true,
      no_active_punishment: true,
      required_courses: true,
    },
    rank_days: 44,
  },
  identity: accessContext.member,
};

const memberRows = [
  {
    ...accessContext.member,
    character_id: "1001",
    functions: [{ code: "ALTO_COMANDO", is_primary: true, name: "Alto Comando" }],
    last_activity_at: generatedAt - 90_000,
    patrols: 18,
    primary_position_code: "ALTO_COMANDO",
    primary_position_name: "Alto Comando",
    rank_level: 100,
    rank_sync_status: "SYNCED",
    valid_hours_ms: 47 * 60 * 60_000 + 35 * 60_000,
  },
  {
    character_id: "1002",
    discord_id: 4242002,
    discord_present: true,
    functions: [{ code: "COORDENADOR", is_primary: true, name: "Coordenação Operacional" }],
    identity_sync_status: "SYNCED",
    last_activity_at: generatedAt - 280_000,
    mta_nick: "Aurora",
    patrols: 14,
    primary_position_code: "COORDENADOR",
    primary_position_name: "Coordenação Operacional",
    rank_level: 80,
    rank_name: "Major",
    rank_prefix: "MAJ",
    rank_sync_status: "SYNCED",
    status: "ACTIVE",
    valid_hours_ms: 39 * 60 * 60_000 + 10 * 60_000,
  },
  {
    character_id: "1003",
    discord_id: 4242003,
    discord_present: true,
    functions: [{ code: "INSTRUTOR", is_primary: true, name: "Instrutor" }],
    identity_sync_status: "SYNCED",
    last_activity_at: generatedAt - 460_000,
    mta_nick: "Batedor",
    patrols: 11,
    primary_position_code: "INSTRUTOR",
    primary_position_name: "Instrutor",
    rank_level: 10,
    rank_name: "Cabo",
    rank_prefix: "CB",
    rank_sync_status: "SYNCED",
    status: "ACTIVE",
    valid_hours_ms: 28 * 60 * 60_000 + 45 * 60_000,
  },
  {
    character_id: "1004",
    discord_id: 4242004,
    discord_present: true,
    functions: [],
    identity_sync_status: "PENDING",
    last_activity_at: generatedAt - 720_000,
    mta_nick: "Sentinela",
    patrols: 7,
    primary_position_code: null,
    primary_position_name: null,
    rank_level: 2,
    rank_name: "Soldado",
    rank_prefix: "SD",
    rank_sync_status: "PENDING",
    status: "ACTIVE",
    valid_hours_ms: 19 * 60 * 60_000 + 20 * 60_000,
  },
];

const application = {
  age: 24,
  assigned_to: null,
  bgr_id: "1001",
  candidate_nick: "Candidato Alfa",
  discord_global_name: "Candidato Alfa",
  discord_id: "5151001",
  discord_username: "candidato.alfa",
  id: 1,
  integrity_signals: 0,
  protocol: "REC-2026-0001",
  stage: "FINAL_REVIEW",
  status: "UNDER_REVIEW",
  submitted_at: generatedAt - 3_600_000,
  version: 3,
};

const recruitmentQueue = {
  applications: [application],
  statistics: {
    by_status: { APPROVED: 2, SUBMITTED: 1, UNDER_REVIEW: 1 },
    stale: 0,
    stale_hours: 24,
  },
};

const trainings = {
  generated_at: generatedAt,
  limits: { active: 25, history: 25 },
  catalog: [
    {
      id: 1, internal_code: "ABO", name: "Abordagem Operacional", active: 1,
      description: "Fundamentos de abordagem e atuação conjunta em patrulha.",
      enrollment_status: "OPEN", minimum_rank_level: 2, minimum_valid_hours_ms: 36_000_000,
      minimum_tenure_days: 7, require_no_active_suspension: 1, require_no_active_adv: 0,
      prerequisite_course_name: null, passing_score: 80, cooldown_days: 14,
      required_roles: ["Efetivo", "Praças"],
    },
    {
      id: 2, internal_code: "COE", name: "Operações Especiais", active: 1,
      description: "Formação avançada com pré-requisito de abordagem aprovado.",
      enrollment_status: "CLOSED", minimum_rank_level: 4, minimum_valid_hours_ms: 72_000_000,
      minimum_tenure_days: 30, require_no_active_suspension: 1, require_no_active_adv: 1,
      prerequisite_course_name: "Abordagem Operacional", passing_score: 90, cooldown_days: 30,
      required_roles: ["Graduados"],
    },
  ],
  active: [{
    id: 4, name: "Patrulha integrada", description: "Prática orientada de abordagem em equipe.",
    scheduled_at: generatedAt + 86_400_000, capacity: 20, enrolled_count: 12,
    course_name: "Abordagem Operacional", status: "OPEN",
  }],
  history: [{
    id: 3, name: "Formação Alfa", description: "Turma encerrada após avaliação humana.",
    scheduled_at: generatedAt - 2 * 86_400_000, course_name: "Abordagem Operacional",
    status: "COMPLETED", participants: 10, approved: 8, failed: 2,
    completed_at: generatedAt - 86_400_000, cancelled_at: null,
  }],
};

const discipline = {
  generated_at: generatedAt,
  limits: { occurrences: 25, measures: 100 },
  occurrences: [{
    id: 3, discord_id: "5151002", mta_nick: "Aurora", status: "OPEN",
    description: "Relato operacional aguardando apuração humana.", created_at: generatedAt - 86_400_000,
  }],
  measures: [
    {
      id: 11, discord_id: actorId, mta_nick: "Mateus E2E", rank_name: "Coronel",
      punishment_type: "WARNING", warning_type: "GRAVE", severity: "GRAVE", status: "ACTIVE",
      reason: "Conduta registrada em serviço; decisão confirmada pelo comando.",
      starts_at: generatedAt - 86_400_000, ends_at: generatedAt + 86_400_000,
      created_at: generatedAt - 86_400_000, fulfilled_at: null, fulfilled_reason: null,
      revoked_at: null, revoke_reason: null,
    },
    {
      id: 10, discord_id: "5151002", mta_nick: "Aurora", rank_name: "Major",
      punishment_type: "WARNING", warning_type: "MODERADA", severity: "MODERADA", status: "ACTIVE",
      reason: "Medida com prazo atingido aguardando atualização canônica.",
      starts_at: generatedAt - 3 * 86_400_000, ends_at: generatedAt - 60_000,
      created_at: generatedAt - 3 * 86_400_000, fulfilled_at: null, fulfilled_reason: null,
      revoked_at: null, revoke_reason: null,
    },
    {
      id: 9, discord_id: "5151003", mta_nick: "Sentinela", rank_name: "Cabo",
      punishment_type: "WARNING", warning_type: "LEVE", severity: "LEVE", status: "FULFILLED",
      reason: "Advertência de instrução.", starts_at: generatedAt - 7 * 86_400_000,
      ends_at: null, created_at: generatedAt - 7 * 86_400_000,
      fulfilled_at: generatedAt - 86_400_000, fulfilled_reason: "Medida cumprida e registrada.",
      revoked_at: null, revoke_reason: null,
    },
  ],
};

const career = {
  generated_at: generatedAt,
  members: [
    {
      active_warnings: 0,
      character_id: "1001",
      discord_id: actorId,
      last_activity_at: generatedAt - 90_000,
      merit_count: 3,
      mta_nick: "Mateus E2E",
      negative_merit_weight: 0,
      patrols: 18,
      positive_merit_weight: 5,
      progression_next_rank_name: "General",
      progression_target_ms: 72 * 60 * 60_000,
      rank_name: "Coronel",
      rank_prefix: "CEL",
      rank_since: generatedAt - 44 * 24 * 60 * 60_000,
      status: "ACTIVE",
      valid_hours_ms: 47 * 60 * 60_000 + 35 * 60_000,
    },
    {
      active_warnings: 1,
      character_id: "1002",
      discord_id: "4242002",
      last_activity_at: generatedAt - 280_000,
      merit_count: 1,
      mta_nick: "Aurora",
      negative_merit_weight: 1,
      patrols: 14,
      positive_merit_weight: 1,
      progression_next_rank_name: "Tenente-Coronel",
      progression_target_ms: 36 * 60 * 60_000,
      rank_name: "Major",
      rank_prefix: "MAJ",
      rank_since: generatedAt - 12 * 24 * 60 * 60_000,
      status: "ACTIVE",
      valid_hours_ms: 39 * 60 * 60_000 + 10 * 60_000,
    },
  ],
  movements: [
    {
      action_type: "PROMOTION",
      created_at: generatedAt - 7 * 24 * 60 * 60_000,
      discord_id: actorId,
      from_rank_name: "Major",
      id: "P-51",
      mta_nick: "Mateus E2E",
      reason: "Progressão funcional confirmada pelo comando.",
      to_rank_name: "Coronel",
    },
  ],
  officer_applications: { APPROVED: 1, IN_REVIEW: 1, SUBMITTED: 1 },
};

const officerApplications = [
  {
    assigned_to: null,
    created_at: generatedAt - 4_200_000,
    discord_id: "4242002",
    id: 1,
    mta_nick: "Aurora",
    rank_name: "Major",
    status: "SUBMITTED",
    submitted_at: generatedAt - 3_600_000,
    updated_at: generatedAt - 3_600_000,
  },
  {
    assigned_to: actorId,
    created_at: generatedAt - 86_400_000,
    discord_id: actorId,
    id: 2,
    mta_nick: "Mateus E2E",
    rank_name: "Coronel",
    status: "IN_REVIEW",
    submitted_at: generatedAt - 82_800_000,
    updated_at: generatedAt - 3_000_000,
  },
  {
    assigned_to: actorId,
    created_at: generatedAt - 172_800_000,
    discord_id: "4242003",
    id: 3,
    mta_nick: "Batedor",
    rank_name: "Cabo",
    status: "APPROVED",
    submitted_at: generatedAt - 169_200_000,
    updated_at: generatedAt - 86_400_000,
  },
];

const recruitmentDossier = {
  adaptations: [],
  application,
  evaluations: [],
  history: [
    { created_at: generatedAt - 7_200_000, event_type: "APPLICATION_STARTED", id: 1 },
    { created_at: generatedAt - 3_600_000, event_type: "APPLICATION_SUBMITTED", id: 2 },
  ],
  integrity: { classification: "NORMAL", counts: {}, events: [] },
  interviews: [],
  notes: [{
    author_id: actorId,
    created_at: generatedAt - 1_800_000,
    id: 1,
    note: "Conferência inicial registrada para o cenário visual local.",
  }],
  questions: [
    {
      answer: "Comunico a situação com clareza, preservo a cadeia de comando e aguardo orientação.",
      duration_ms: 82_000,
      id: 1,
      integrity_events: [],
      ordinal: 1,
      security_level: "STANDARD",
      status: "SUBMITTED",
      title: "Como você atua diante de uma ocorrência crítica?",
    },
    {
      answer: "QAP, QSL e QTH.",
      duration_ms: 41_000,
      id: 2,
      integrity_events: [],
      ordinal: 2,
      security_level: "STANDARD",
      status: "SUBMITTED",
      title: "Informe três códigos Q utilizados na comunicação.",
    },
  ],
};

function header(request, name) {
  const value = request.headers[name];
  return Array.isArray(value) ? value[0] ?? "" : value ?? "";
}

function signaturesMatch(left, right) {
  if (!/^[a-f0-9]{64}$/.test(left) || !/^[a-f0-9]{64}$/.test(right)) return false;
  return timingSafeEqual(Buffer.from(left, "hex"), Buffer.from(right, "hex"));
}

function verifySignedRequest(request, body) {
  const guildId = header(request, "x-guild-id");
  const authorizationGuildId = header(request, "x-authorization-guild-id");
  const requestActorId = header(request, "x-actor-discord-id");
  const correlationId = header(request, "x-correlation-id");
  const timestamp = header(request, "x-request-timestamp");
  const nonce = header(request, "x-request-nonce");
  const sessionIssuedAt = header(request, "x-session-issued-at");
  const username = header(request, "x-discord-username");
  const globalName = header(request, "x-discord-global-name");
  const avatar = header(request, "x-discord-avatar");
  const guildVerified = header(request, "x-discord-guild-verified");
  const receivedSignature = header(request, "x-request-signature");
  const requestAge = Math.abs(Math.floor(Date.now() / 1_000) - Number(timestamp));

  if (
    !allowedGuilds.has(guildId)
    || (authorizationGuildId && !allowedGuilds.has(authorizationGuildId))
    || requestActorId !== actorId
    || !correlationId
    || !nonce
    || !/^\d+$/.test(sessionIssuedAt)
    || !Number.isFinite(requestAge)
    || requestAge > 60
  ) return false;

  const bodyHash = createHash("sha256").update(body, "utf8").digest("hex");
  const canonicalFields = [
    "choque-v1",
    request.method ?? "GET",
    request.url ?? "/",
    bodyHash,
    guildId,
  ];
  if (authorizationGuildId) canonicalFields.push(authorizationGuildId);
  canonicalFields.push(
    requestActorId,
    correlationId,
    timestamp,
    nonce,
    sessionIssuedAt,
    username,
    globalName,
    avatar,
    guildVerified,
  );
  const canonical = canonicalFields.join("\n");
  const expectedSignature = createHmac("sha256", internalSecret)
    .update(canonical, "utf8")
    .digest("hex");
  return signaturesMatch(receivedSignature, expectedSignature);
}

function send(response, status, payload) {
  response.writeHead(status, {
    "Cache-Control": "no-store",
    "Content-Type": "application/json; charset=utf-8",
  });
  response.end(JSON.stringify(payload));
}

const server = createServer(async (request, response) => {
  if (request.url === "/__fixture/health") {
    send(response, 200, { fixture: true, status: "ok" });
    return;
  }
  const chunks = [];
  for await (const chunk of request) chunks.push(chunk);
  const body = Buffer.concat(chunks).toString("utf8");
  if (!verifySignedRequest(request, body)) {
    send(response, 403, { detail: "Invalid signed local fixture request." });
    return;
  }
  if (request.method !== "GET") {
    send(response, 405, { detail: "The visual fixture is read-only." });
    return;
  }

  const requestUrl = new URL(request.url ?? "/", "http://127.0.0.1");
  const path = requestUrl.pathname;
  if (path === "/v1/me" || path === "/v1/context") send(response, 200, accessContext);
  else if (path === "/v1/dashboard") send(response, 200, dashboard);
  else if (path === "/v1/inbox/summary") send(response, 200, { total: 124, generated_at: Date.now() });
  else if (path === "/v1/readiness") send(response, 200, readiness);
  else if (path === "/v1/analytics/activity") {
    const period = requestUrl.searchParams.get("period") ?? "30d";
    const granularity = requestUrl.searchParams.get("granularity") ?? "day";
    if (period === "custom") { send(response, 422, { detail: "Local validation fixture" }); return; }
    const days = period === "7d" ? 7 : 30;
    const points = Array.from({ length: days }, (_, i) => ({
      start_at: generatedAt - (days - i) * 86_400_000, end_at: generatedAt - (days - i - 1) * 86_400_000,
      segment_ms: (i % 5 + 1) * 3_600_000, member_count: i % 4 + 1, session_count: i % 4 + 2,
    }));
    const total = points.reduce((sum, p) => sum + p.segment_ms, 0);
    send(response, 200, {
      generated_at: generatedAt, timezone: "America/Sao_Paulo", origin: "canonical.shift_segments",
      coverage: "stored_records_only", period, granularity, has_records: true,
      start_at: points[0].start_at, end_at: points.at(-1).end_at,
      summary: { segment_ms: total, adjustment_ms: 0, total_ms: total, member_count: 4, session_count: 40 },
      periods: points, comparison: period === "all" ? null : {
        start_at: generatedAt - 2 * days * 86_400_000, end_at: points[0].start_at,
        previous: { segment_ms: total / 2, adjustment_ms: 0, total_ms: total / 2, member_count: 3, session_count: 20 },
        delta_ms: total / 2, change_percent: 100,
      },
    });
  }
  else if (path === "/v1/reports") {
    const requestedWeeks = Number(requestUrl.searchParams.get("weeks") ?? 8);
    const weeks = Number.isSafeInteger(requestedWeeks) && requestedWeeks >= 1 && requestedWeeks <= 12
      ? requestedWeeks
      : 8;
    send(response, 200, { ...reports, weekly_history: reports.weekly_history.slice(0, weeks) });
  }
  else if (path === "/v1/changes") {
    const requestedDays = Number(requestUrl.searchParams.get("days") ?? 7);
    const periodDays = [1, 7, 30].includes(requestedDays) ? requestedDays : 7;
    send(response, 200, {
      ...changes,
      period_days: periodDays,
      since: generatedAt - periodDays * 24 * 60 * 60_000,
    });
  }
  else if (path === "/v1/audit") {
    const requestedLimit = Number(requestUrl.searchParams.get("limit") ?? 150);
    const limit = Number.isSafeInteger(requestedLimit) && requestedLimit >= 1 && requestedLimit <= 250
      ? requestedLimit
      : 150;
    send(response, 200, auditRows.slice(0, limit));
  }
  else if (path === "/v1/members") {
    const search = (requestUrl.searchParams.get("search") ?? "").trim().toLocaleLowerCase("pt-BR");
    const memberStatus = (requestUrl.searchParams.get("member_status") ?? "").trim().toUpperCase();
    const requestedLimit = Number(requestUrl.searchParams.get("limit") ?? 100);
    const limit = Number.isSafeInteger(requestedLimit) && requestedLimit >= 1 && requestedLimit <= 250
      ? requestedLimit
      : 100;
    const filtered = memberRows.filter((member) => {
      const matchesSearch = !search || [member.mta_nick, member.discord_id, member.character_id]
        .some((value) => String(value ?? "").toLocaleLowerCase("pt-BR").includes(search));
      return matchesSearch && (!memberStatus || member.status === memberStatus);
    });
    send(response, 200, filtered.slice(0, limit));
  }
  else if (path === `/v1/members/${actorId}`) send(response, 200, selfDossier);
  else if (path === "/v1/career") send(response, 200, career);
  else if (path === "/v1/discipline") send(response, 200, discipline);
  else if (path === "/v1/trainings") send(response, 200, trainings);
  else if (path === "/v1/transfers") {
    const status = requestUrl.searchParams.get("status") ?? "ACTIVE";
    const items = [transferApproved, transferPending].filter((row) => ["ALL", "ACTIVE", row.status].includes(status));
    send(response, 200, { items, limit: 100, has_more: false, filter: status });
  }
  else if (path === "/v1/transfers/41") send(response, 200, transferPending);
  else if (path === "/v1/transfers/42") send(response, 200, transferApproved);
  else if (path === "/v1/officer-applications") {
    const status = requestUrl.searchParams.get("status");
    const assignedTo = requestUrl.searchParams.get("assigned_to");
    send(response, 200, officerApplications.filter((item) =>
      (!status || item.status === status)
      && (!assignedTo || item.assigned_to === assignedTo),
    ));
  }
  else if (path === "/v1/admin/recruitment/applications") send(response, 200, recruitmentQueue);
  else if (path === "/v1/admin/recruitment/applications/1") send(response, 200, recruitmentDossier);
  else send(response, 404, { detail: "No deterministic fixture exists for this path." });
});

server.listen(port, "127.0.0.1", () => {
  process.stdout.write(`Signed E2E fixture listening on http://127.0.0.1:${port}\n`);
});

for (const signal of ["SIGINT", "SIGTERM"]) {
  process.on(signal, () => server.close(() => process.exit(0)));
}
