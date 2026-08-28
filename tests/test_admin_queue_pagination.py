import json

import pytest

from cogs.personnel_commands import ApplicationListView, GateRegistrationListView
from cogs.request_commands import RequestQueueView
from cogs.training_commands import CourseApplicationQueueView

from .conftest import DISCORD_ID, GUILD_ID


def _application_rows(total: int = 26) -> list[dict]:
    return [
        {"id": index + 1, "mta_nick": f"Membro_{index:02d}", "discord_id": 1_000 + index}
        for index in range(total)
    ]


def _course_rows(total: int = 26) -> list[dict]:
    return [
        {
            "id": index + 1,
            "course_name": "Curso de Choque",
            "mta_nick": f"Membro_{index:02d}",
            "discord_id": 1_000 + index,
        }
        for index in range(total)
    ]


def _request_rows(total: int = 26) -> list[dict]:
    return [
        {
            "id": index + 1,
            "request_type": "ABSENCE",
            "source": "ABSENCE",
            "mta_nick": f"Membro_{index:02d}",
            "discord_id": 1_000 + index,
            "payload": {"reason": "Folga"},
        }
        for index in range(total)
    ]


def _registration_rows(total: int = 26) -> list[dict]:
    return [
        {
            "id": index + 1,
            "mta_nick": f"Membro_{index:02d}",
            "discord_id": 1_000 + index,
            "status": "PENDING",
            "bgr_id": None,
        }
        for index in range(total)
    ]


@pytest.mark.parametrize(
    ("view_type", "rows_factory"),
    [
        (ApplicationListView, _application_rows),
        (CourseApplicationQueueView, _course_rows),
        (RequestQueueView, _request_rows),
        (GateRegistrationListView, _registration_rows),
    ],
)
def test_admin_queues_keep_discord_components_bounded_and_navigable(view_type, rows_factory):
    first = view_type(rows_factory(), has_more=True)
    select = next(item for item in first.children if hasattr(item, "options"))
    assert len(select.options) == 25
    assert first.previous.disabled is True
    assert first.next.disabled is False
    assert {item.label for item in first.children if getattr(item, "label", None)} >= {
        "Anterior",
        "Pesquisar",
        "Próxima",
    }

    last = view_type(rows_factory(1), page=1, has_more=False)
    assert last.previous.disabled is False
    assert last.next.disabled is True


@pytest.mark.asyncio
async def test_member_application_queue_supports_bounded_offset_and_nick_search(service_bundle):
    database = service_bundle["database"]
    for index in range(30):
        await database.execute(
            """
            INSERT INTO member_applications(guild_id, discord_id, mta_nick, status, submitted_at)
            VALUES (?, ?, ?, 'PENDING', ?)
            """,
            (GUILD_ID, 10_000 + index, f"Fila_{index:02d}", index),
        )

    page = await service_bundle["members"].pending_applications(GUILD_ID, limit=26, offset=25)
    assert len(page) == 5
    assert page[0]["mta_nick"] == "Fila_25"

    search = await service_bundle["members"].pending_applications(GUILD_ID, limit=26, query="fila_")
    assert [row["mta_nick"] for row in search] == [f"Fila_{index:02d}" for index in range(26)]


@pytest.mark.asyncio
async def test_request_queue_fetches_only_the_bounded_merge_window_and_filters_nick(service_bundle):
    database = service_bundle["database"]
    for index in range(30):
        discord_id = 20_000 + index
        await service_bundle["members"].create_or_update(
            GUILD_ID,
            discord_id,
            discord_nick=f"Discord {index}",
            mta_nick=f"Solicitante_{index:02d}",
            character_id=str(1_000 + index),
            unit="BGR",
            rank_id=None,
            actor_id=DISCORD_ID,
        )
        member = await database.fetchone(
            "SELECT id FROM members WHERE guild_id=? AND discord_id=?",
            (GUILD_ID, discord_id),
        )
        await database.execute(
            """
            INSERT INTO administrative_requests(
                guild_id, member_id, discord_id, request_type, payload_json,
                status, submitted_at
            ) VALUES (?, ?, ?, 'DATA_CHANGE', ?, 'PENDING', ?)
            """,
            (
                GUILD_ID,
                member["id"],
                discord_id,
                json.dumps({"reason": f"Solicitação {index}"}),
                index,
            ),
        )

    page = await service_bundle["requests"].pending_queue(GUILD_ID, limit=26, offset=25)
    assert len(page) == 5
    assert page[0]["id"] == 26

    filtered = await service_bundle["requests"].pending_queue(GUILD_ID, query="solicitante_2")
    assert len(filtered) == 10


@pytest.mark.asyncio
async def test_training_application_queue_supports_offset_and_course_search(service_bundle):
    training = service_bundle["training"]
    database = service_bundle["database"]
    member = await database.fetchone(
        "SELECT id FROM members WHERE guild_id=? AND discord_id=?", (GUILD_ID, DISCORD_ID)
    )
    courses = []
    for index, name in enumerate(("Curso Básico", "Curso Avançado")):
        result = await training.import_catalog_course(
            GUILD_ID,
            actor_id=DISCORD_ID,
            internal_code=f"curso_{index}",
            name=name,
            description="Curso administrativo",
            course_role_id=30_000 + index,
            course_role_name=f"Cargo {index}",
            passing_score=80,
            cooldown_days=7,
            enrollment_status="OPEN",
            notes=None,
            source_channel_id=31_000 + index,
            source_message_id=32_000 + index,
            source_content_sha256=f"{index + 1:064d}",
            requirements=[],
        )
        courses.append(int(result["course_id"]))
        await database.execute(
            """
            INSERT INTO course_applications(
                guild_id, course_id, member_id, discord_id, eligibility_json, submitted_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (GUILD_ID, courses[-1], member["id"], DISCORD_ID, "{}", index),
        )

    page = await training.pending_course_applications(GUILD_ID, limit=26, offset=1)
    assert len(page) == 1
    assert page[0]["course_name"] == "Curso Avançado"
    search = await training.pending_course_applications(GUILD_ID, query="avançado")
    assert len(search) == 1
    assert search[0]["mta_nick"] == "Choque_User"
