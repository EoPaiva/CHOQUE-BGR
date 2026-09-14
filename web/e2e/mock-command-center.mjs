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

const adminAccessContext = {
  guild_id: "123456789012345678",
  member: {
    discord_id: "222222222222222222",
    mta_nick: "OPERADOR E2E",
    character_id: "9001",
    status: "ACTIVE",
    rank: { id: 1, code: "CMD", name: "Comando" },
    rank_name: "Comando",
    rank_prefix: "CMD",
    primary_position: { id: 2, code: "REC", name: "Responsável REC" },
    functions: [],
    discord_synced_at: 1_788_784_400,
    identity_sync_status: "SYNCED",
    discord_present: true,
  },
  access: {
    profile: "ADMINISTRADOR",
    profile_name: "Administrador",
    permissions: ["*"],
    authorization_version: 1,
  },
};

const discordResources = [
  { resource_id: "300000000000000001", resource_type: "ROLE", name: "Membro CHOQUE" },
  { resource_id: "300000000000000002", resource_type: "ROLE", name: "Aguardando cadastro" },
  { resource_id: "400000000000000001", resource_type: "TEXT_CHANNEL", name: "portaria" },
  { resource_id: "400000000000000002", resource_type: "TEXT_CHANNEL", name: "auditoria" },
  { resource_id: "500000000000000001", resource_type: "CATEGORY", name: "Recepção" },
  { resource_id: "600000000000000001", resource_type: "VOICE_CHANNEL", name: "Patrulha Alfa" },
];

const registryResources = {
  roles: discordResources.filter((item) => item.resource_type === "ROLE"),
  channels: discordResources.filter((item) => item.resource_type === "TEXT_CHANNEL"),
  categories: discordResources.filter((item) => item.resource_type === "CATEGORY"),
};

const now = Date.UTC(2026, 8, 13, 13, 0, 0);
const rosterMembers = [
  {
    discord_id: "222222222222222222",
    mta_nick: "OPERADOR E2E",
    character_id: "9001",
    rank_name: "Comando",
    rank_prefix: "CMD",
    status: "ACTIVE",
    valid_hours_ms: 36_000_000,
    patrols: 8,
    last_activity_at: now - 300_000,
    rank_sync_status: "SYNCED",
  },
  {
    discord_id: "700000000000000001",
    mta_nick: "MILITAR ALFA",
    character_id: "1042",
    rank_name: "1º Sargento",
    rank_prefix: "1SGT",
    status: "ACTIVE",
    valid_hours_ms: 25_200_000,
    patrols: 5,
    last_activity_at: now - 600_000,
    rank_sync_status: "SYNCED",
  },
  {
    discord_id: "700000000000000002",
    mta_nick: "MILITAR BRAVO",
    character_id: "1178",
    rank_name: "Cabo",
    rank_prefix: "CB",
    status: "AWAY",
    valid_hours_ms: 18_000_000,
    patrols: 3,
    last_activity_at: now - 86_400_000,
    rank_sync_status: "PENDING",
  },
];
const courseCatalog = [
  {
    id: 501,
    internal_code: "ABORD",
    name: "Abordagem",
    category_name: "Operacional",
    active: true,
    duration_minute: 60,
    capacity: 20,
    presence_min_percent: 80,
    minimum_rank_level: 10,
    minimum_valid_hours_ms: 7_200_000,
    minimum_tenure_days: 7,
    prerequisite_course_name: null,
    enrollment_status: "ELIGIBLE",
  },
  {
    id: 502,
    internal_code: "CQ",
    name: "Códigos Q",
    category_name: "Comunicação",
    active: true,
    duration_minute: 45,
    capacity: 20,
    presence_min_percent: 80,
    minimum_rank_level: 10,
    minimum_valid_hours_ms: 3_600_000,
    minimum_tenure_days: 3,
    prerequisite_course_name: null,
    enrollment_status: "PENDING",
  },
];
const courseSystemFixture = {
  categories: [{ id: 91, code: "operacional", name: "Operacional" }],
  courses: courseCatalog,
  instructors: [{
    id: 701,
    discord_id: "222222222222222222",
    display_name: "OPERADOR E2E",
    reserve_mode: false,
    active: true,
  }],
  schedule: [{ id: 801, course_id: 501, weekday: 2, start_minute: 1_140, duration_minute: 60 }],
  dashboard: {
    pending_count: 1,
    classes: [{
      id: 901,
      course_name: "Abordagem",
      scheduled_at: now + 86_400_000,
      primary_instructor_name: "OPERADOR E2E",
      status: "SCHEDULED",
    }],
  },
  booster: null,
  promotion_rules: [{
    id: 1001,
    name: "Formação operacional",
    required_course_name: "Abordagem",
    applies_to: "ALL",
    effective_from: now - 2_592_000_000,
  }],
};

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
    if (path === "/v1/public/landing" && request.method === "GET") {
      respond(response, 200, {
        generated_at: Date.now(),
        total_valid_hours_ms: 45_000_000,
        active_members: 142,
        new_members_30d: 18,
        completed_courses: 84,
        origin: "canonical.aggregate",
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

    if ((path === "/v1/me" || path === "/v1/context") && request.method === "GET") {
      respond(response, 200, adminAccessContext);
      return;
    }

    if (path === "/v1/registration-gate" && request.method === "GET") {
      respond(response, 200, {
        counts: { UNREGISTERED: 1, PENDING: 1, REQUIRES_REVIEW: 1, COMPLETED_LAST_24H: 3 },
        records: [{
          id: 17,
          discord_id: "777777777777777777",
          mta_nick: "CANDIDATO TESTE",
          bgr_id: "4321",
          status: "REQUIRES_REVIEW",
          conflict_code: "NONE",
          conflict_member_id: null,
          version: 2,
        }],
        findings: [],
        classifications: [
          { access_class: "ONBOARDING_VISIBLE" },
          { access_class: "MEMBER_ONLY" },
          { access_class: "STAFF_ONLY" },
        ],
        configuration: {
          unregistered_role_id: "300000000000000002",
          candidate_role_id: "300000000000000002",
          member_role_id: "300000000000000001",
          registration_onboarding_category_id: "500000000000000001",
          registration_panel_channel_id: "400000000000000001",
          registration_support_channel_id: "400000000000000002",
          registration_gate_enabled: true,
          registration_dm_enabled: true,
          registration_onboarding_channel_ids: ["400000000000000001"],
          registration_bypass_role_ids: [],
          registration_bypass_user_ids: [],
        },
        resources: registryResources,
      });
      return;
    }

    if (path === "/v1/tickets/operations" && request.method === "GET") {
      respond(response, 200, {
        counts: { REPORT: 1, OTHER: 2 },
        tickets: [{
          id: 4,
          ticket_type: "REPORT",
          status: "OPEN",
          priority: "HIGH",
          claimed_by: "222222222222222222",
          channel_id: "400000000000000001",
          updated_at: 1_788_784_400,
        }],
        rooms: [{ id: 4, status: "OPEN" }, { id: 3, status: "ARCHIVED" }],
        configuration: {
          ticket_active_category_id: "500000000000000001",
          ticket_archive_category_id: "500000000000000001",
          ticket_responsible_role_id: "300000000000000001",
          ticket_transcript_channel_id: "400000000000000002",
          ticket_requester_notify_cooldown_seconds: 60,
        },
        resources: registryResources,
        validation: { ready: true, hierarchy_valid: true, blockers: [] },
      });
      return;
    }

    if (path === "/v1/inbox" && request.method === "GET") {
      respond(response, 200, [
        {
          type: "SHIFT_REVIEW",
          id: 31,
          data: {
            mta_nick: "MILITAR ALFA",
            status: "PENDING",
            inbox_time: now - 3_600_000,
            source: "BATE_PONTO",
            summary: "Encerramento de jornada aguarda revisão administrativa.",
          },
        },
        {
          type: "REGISTRATION_GATE",
          id: 17,
          data: {
            discord_id: "777777777777777777",
            status: "REQUIRES_REVIEW",
            version: 2,
            inbox_time: now - 7_200_000,
            conflict_code: "NONE",
          },
        },
      ]);
      return;
    }

    if (path === "/v1/discipline" && request.method === "GET") {
      respond(response, 200, {
        occurrences: [{
          id: 41,
          mta_nick: "MILITAR BRAVO",
          description: "Registro de conduta em análise pelo Comando.",
          status: "OPEN",
          created_at: now - 86_400_000,
        }],
        measures: [{
          id: 51,
          punishment_type: "WARNING",
          mta_nick: "MILITAR ALFA",
          status: "ACTIVE",
          starts_at: now - 172_800_000,
        }],
      });
      return;
    }

    if (path === "/v1/settings" && request.method === "GET") {
      respond(response, 200, {
        general: [
          { setting_key: "timezone", value: "America/Sao_Paulo", source: "persistido" },
          { setting_key: "minimum_patrol_minutes", value: 30, source: "persistido" },
          { setting_key: "patrol_continue_until_empty", value: true, source: "persistido" },
          { setting_key: "audit_channel_id", value: "400000000000000002", source: "persistido" },
          { setting_key: "registration_panel_channel_id", value: "400000000000000001", source: "persistido" },
        ],
        ranks: [{
          id: 1,
          level: 20,
          name: "Comando",
          prefix: "CMD",
          discord_role_id: "300000000000000001",
          rbac_profile: "COMANDO",
          active: true,
        }],
        voice_channels: [{
          channel_id: "600000000000000001",
          label: "Patrulha Alfa",
          service_allowed: true,
          counts_toward_patrol_minimum: true,
        }],
        patrol_channels: [],
        panels: [],
        maintenance: [],
        discord_resources: discordResources,
      });
      return;
    }

    if (path === "/v1/dashboard" && request.method === "GET") {
      respond(response, 200, {
        generated_at: now,
        readiness: {
          counts: {
            ON_PATROL: 7,
            QUEUED: 3,
            AVAILABLE_FOR_PATROL: 18,
            AWAY: 2,
            IN_TRAINING: 4,
            SUSPENDED: 1,
          },
        },
        patrols: [{
          id: 12,
          sequence_number: 12,
          status: "ACTIVE",
          voice_channel_name: "PATRULHA ALFA",
          member_names: "[CMD] OPERADOR E2E | [SGT] SENTINELA",
          member_count: 2,
          started_at: now - 4_320_000,
        }],
        queue: [
          { id: 31, mta_nick: "MILITAR ALFA", queue_entered_at: now - 1_200_000 },
          { id: 32, mta_nick: "MILITAR BRAVO", queue_entered_at: now - 720_000 },
        ],
        inbox: [{
          id: 41,
          type: "TRANSFER_REQUEST",
          data: { code: "TRF-0041", request_type: "TRANSFER", status: "PENDING", created_at: now - 600_000 },
        }],
        changes: {
          counts: { PROMOTION_APPROVED: 4, COURSE_COMPLETED: 8, MEMBER_REGISTERED: 3 },
          events: [{
            id: 91,
            event_type: "PATROL_FINISHED",
            aggregate_type: "PATROL",
            aggregate_id: "PTR-091",
            created_at: now - 20 * 60_000,
          }],
        },
        health: {
          api: "OPERATIONAL",
          database: "OPERATIONAL",
          bot: "OPERATIONAL",
          bot_last_heartbeat_at: now - 30_000,
          observed_at: now,
        },
        capabilities: {
          view_inbox: true,
          view_changes: true,
          view_all_operations: true,
          view_patrols: true,
          view_analytics: true,
        },
      });
      return;
    }

    if (path === "/v1/analytics/activity" && request.method === "GET") {
      const startAt = now - 7 * 86_400_000;
      const periods = Array.from({ length: 7 }, (_, index) => ({
        start_at: startAt + index * 86_400_000,
        end_at: startAt + (index + 1) * 86_400_000,
        segment_ms: [10_800_000, 14_400_000, 9_000_000, 18_000_000, 12_600_000, 21_600_000, 16_200_000][index],
        member_count: [4, 5, 3, 7, 5, 8, 6][index],
        session_count: [5, 7, 4, 9, 6, 10, 8][index],
      }));
      respond(response, 200, {
        generated_at: now,
        timezone: "America/Sao_Paulo",
        origin: "canonical.shift_segments",
        coverage: "complete",
        period: "7d",
        granularity: "day",
        start_at: startAt,
        end_at: now,
        has_records: true,
        summary: {
          segment_ms: 102_600_000,
          adjustment_ms: 3_600_000,
          total_ms: 106_200_000,
          member_count: 12,
          session_count: 49,
        },
        records: {
          max_hours_day_ms: 21_600_000,
          max_simultaneous_members: 8,
          max_weekly_activity_ms: 102_600_000,
          max_active_members_day: 8,
          max_sessions_day: 10,
          longest_active_day_streak: 7,
        },
        periods,
        comparison: {
          start_at: startAt - 7 * 86_400_000,
          end_at: startAt,
          previous: {
            segment_ms: 90_000_000,
            adjustment_ms: 0,
            total_ms: 90_000_000,
            member_count: 11,
            session_count: 43,
          },
          delta_ms: 16_200_000,
          change_percent: 18,
        },
      });
      return;
    }

    if (path === "/v1/readiness" && request.method === "GET") {
      const members = [
        { discord_id: "700000000000000001", mta_nick: "MILITAR ALFA", rank_name: "1º Sargento", status: "ACTIVE", activity_status: "FULFILLED", total_ms: 25_200_000, goal_minutes: 240 },
        { discord_id: "700000000000000002", mta_nick: "MILITAR BRAVO", rank_name: "Cabo", status: "ACTIVE", activity_status: "NEAR", total_ms: 18_000_000, goal_minutes: 240 },
        { discord_id: "700000000000000003", mta_nick: "MILITAR CHARLIE", rank_name: "Soldado", status: "AWAY", activity_status: "NOT_MET", total_ms: 7_200_000, goal_minutes: 180 },
      ];
      respond(response, 200, {
        generated_at: now,
        summary: {
          counts: { ON_PATROL: 1, AVAILABLE_FOR_PATROL: 1, AWAY: 1, SUSPENDED: 0 },
          details: {
            ON_PATROL: [members[0]],
            AVAILABLE_FOR_PATROL: [members[1]],
            AWAY: [members[2]],
          },
        },
        members,
        activity: {
          origin: "canonical.shift_segments",
          timezone: "America/Sao_Paulo",
          week_start_at: now - 3 * 86_400_000,
          week_end_at: now + 4 * 86_400_000,
          observed_at: now,
          eligible_members: 3,
          total_ms: 50_400_000,
          target_ms: 39_600_000,
          completion_percent: 127.27,
          elapsed_percent: 42.86,
          pace_delta_percent: 84.41,
          statuses: { FULFILLED: 1, NEAR: 1, NOT_MET: 1, EXEMPT: 0 },
        },
      });
      return;
    }

    if (path === "/v1/changes" && request.method === "GET") {
      respond(response, 200, {
        period_days: Number(url.searchParams.get("days") ?? 7),
        since: now - 604_800_000,
        counts: { PROMOTION_APPROVED: 4, COURSE_COMPLETED: 8, MEMBER_REGISTERED: 3 },
        events: [
          { created_at: now - 300_000, event_type: "PROMOTION_APPROVED", aggregate_type: "MEMBER", aggregate_id: "700000000000000001" },
          { created_at: now - 900_000, event_type: "COURSE_COMPLETED", aggregate_type: "QUALIFICATION", aggregate_id: "CURSO-ALFA" },
        ],
      });
      return;
    }

    if (path === "/v1/audit" && request.method === "GET") {
      respond(response, 200, [
        {
          created_at: now - 180_000,
          action: "PROMOTION_APPROVED",
          actor_id: "222222222222222222",
          target_id: "700000000000000001",
          reason: "Determinação do Comando",
          delivery_status: "DELIVERED",
          correlation_id: "e2e-audit-0001",
        },
        {
          created_at: now - 480_000,
          action: "DISCORD_SYNC_COMPLETED",
          actor_id: null,
          target_id: "700000000000000002",
          reason: "Reconciliação concluída",
          delivery_status: "DELIVERED",
          correlation_id: "e2e-audit-0002",
        },
      ]);
      return;
    }

    if (path === "/v1/patrols" && request.method === "GET") {
      respond(response, 200, {
        generated_at: now,
        active: [{
          id: 12,
          sequence_number: 12,
          status: "ACTIVE",
          voice_channel_name: "PATRULHA ALFA",
          member_names: "[CMD] OPERADOR E2E | [1SGT] MILITAR ALFA",
          member_count: 2,
          started_at: now - 4_320_000,
        }],
        queue: [{
          id: 1,
          discord_id: "700000000000000002",
          mta_nick: "MILITAR BRAVO",
          queue_entered_at: now - 720_000,
          status: "QUEUED",
        }],
      });
      return;
    }

    if (path === "/v1/members" && request.method === "GET") {
      respond(response, 200, rosterMembers);
      return;
    }

    const memberDossier = path.match(/^\/v1\/members\/(\d+)$/);
    if (memberDossier && request.method === "GET") {
      const target = rosterMembers.find((member) => member.discord_id === memberDossier[1]);
      if (!target) {
        respond(response, 404, { detail: "Membro sintético não encontrado." });
        return;
      }
      respond(response, 200, {
        dossier: {
          valid_hours_ms: target.valid_hours_ms,
          patrol_statistics: { total: target.patrols, active: target.status === "ACTIVE" ? 1 : 0 },
          qualifications: [{ course_name: "Abordagem", result: "APPROVED", recorded_at: now - 2_592_000_000 }],
          punishments: [{
            id: 81,
            punishment_type: "WARNING",
            severity: "LEVE",
            status: "ACTIVE",
            starts_at: now - 1_209_600_000,
            ends_at: null,
            reason: "Orientação formal registrada",
          }],
          flags: [],
          personnel_actions: [{
            id: 1,
            action_type: "PROMOTION_APPROVED",
            reason: "Determinação do Comando",
            created_at: now - 604_800_000,
          }],
        },
      });
      return;
    }

    if (path === "/v1/officer-applications" && request.method === "GET") {
      const applications = Array.from({ length: 27 }, (_, index) => ({
        id: index + 1,
        mta_nick: `MILITAR ${String(index + 1).padStart(2, "0")}`,
        rank_name: "1º Sargento",
        submitted_at: now - index * 60_000,
        assigned_to: index === 0 ? "700000000000000001" : null,
        status: index === 0 ? "IN_REVIEW" : "SUBMITTED",
      }));
      const assignedTo = url.searchParams.get("assigned_to");
      const scope = assignedTo
        ? applications.filter((item) => item.assigned_to === assignedTo)
        : applications;
      const counts = Object.fromEntries(
        [...new Set(scope.map((item) => item.status))].map((status) => [
          status, scope.filter((item) => item.status === status).length,
        ]),
      );
      const status = url.searchParams.get("status");
      const filtered = status ? scope.filter((item) => item.status === status) : scope;
      const pageSize = Number(url.searchParams.get("page_size") || 25);
      const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
      const page = Math.min(Math.max(1, Number(url.searchParams.get("page") || 1)), pageCount);
      respond(response, 200, url.searchParams.has("page") ? {
        items: filtered.slice((page - 1) * pageSize, page * pageSize),
        total: filtered.length,
        page,
        page_size: pageSize,
        page_count: pageCount,
        status_counts: counts,
      } : filtered);
      return;
    }

    if (path === "/v1/career" && request.method === "GET") {
      const careerMembers = rosterMembers.map((member, index) => ({
        ...member,
        rank_since: now - (index + 1) * 2_592_000_000,
        active_warnings: index === 2 ? 1 : 0,
        progression_next_rank_name: index === 0 ? null : index === 1 ? "Subtenente" : "3º Sargento",
        progression_target_ms: index === 1 ? 36_000_000 : 28_800_000,
        merit_count: index + 1,
        positive_merit_weight: index + 2,
        negative_merit_weight: index === 2 ? 1 : 0,
      }));
      const pageSize = Number(url.searchParams.get("page_size") || 25);
      const pageCount = Math.max(1, Math.ceil(careerMembers.length / pageSize));
      const page = Math.min(Math.max(1, Number(url.searchParams.get("page") || 1)), pageCount);
      respond(response, 200, {
        generated_at: now,
        members: url.searchParams.has("page")
          ? careerMembers.slice((page - 1) * pageSize, page * pageSize)
          : careerMembers,
        ...(url.searchParams.has("page") ? {
          rank_roster: [...new Set(careerMembers.map((member) => member.rank_name))].map((rankName) => ({
            rank_name: rankName,
            total: careerMembers.filter((member) => member.rank_name === rankName).length,
            active: careerMembers.filter((member) => member.rank_name === rankName && member.status === "ACTIVE").length,
          })),
          member_total: careerMembers.length,
          member_page: page,
          member_page_size: pageSize,
          member_page_count: pageCount,
          active_total: careerMembers.filter((member) => member.status === "ACTIVE").length,
          attention_total: careerMembers.filter((member) => member.active_warnings > 0 || ["SUSPENDED", "AWAY"].includes(member.status)).length,
        } : {}),
        movements: [{
          created_at: now - 604_800_000,
          discord_id: "700000000000000001",
          mta_nick: "MILITAR ALFA",
          action_type: "PROMOTION_APPROVED",
          from_rank_name: "Cabo",
          to_rank_name: "1º Sargento",
          reason: "Determinação do Comando",
        }],
        officer_applications: { SUBMITTED: 1, IN_REVIEW: 1, INTERVIEW_REQUIRED: 0 },
      });
      return;
    }

    if (path === "/v1/qualifications" && request.method === "GET") {
      respond(response, 200, {
        courses: courseCatalog.map(({ id, internal_code, name }) => ({ id, internal_code, name })),
        members: rosterMembers.map((member, index) => ({
          member: {
            discord_id: member.discord_id,
            mta_nick: member.mta_nick,
            rank_name: member.rank_name,
          },
          courses: { ABORD: index !== 2, CQ: index === 0 },
        })),
      });
      return;
    }

    if (path === "/v1/course-system" && request.method === "GET") {
      respond(response, 200, courseSystemFixture);
      return;
    }

    if (path === "/v1/trainings" && request.method === "GET") {
      respond(response, 200, {
        catalog: courseCatalog,
        active: [{
          id: 1101,
          name: "Abordagem",
          scheduled_at: now + 86_400_000,
          status: "SCHEDULED",
          capacity: 20,
        }],
        history: [{ id: 1201, name: "Códigos Q", completed_at: now - 604_800_000 }],
      });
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
