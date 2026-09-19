from __future__ import annotations

from types import SimpleNamespace

import pytest

from choque.config import Branding
from choque.promotion_policy import DEFAULT_PROGRESSION
from cogs.hierarchy_system import (
    HierarchyCommands,
    build_course_requirements_announcement,
    promotion_requirement_text,
)

from .conftest import DISCORD_ID, GUILD_ID


def test_automatic_rank_requirement_shows_cumulative_hours_and_tenure() -> None:
    text = promotion_requirement_text(
        {
            "level": 2,
            "target_total_ms": 8 * 3_600_000,
            "minimum_tenure_ms": 2 * 3_600_000,
            "next_rank_name": "Cabo",
            "required_course_role_id": 123,
            "required_course_name": "Formação de Cabo",
        }
    )

    assert "Cabo" in text
    assert "08h00 totais" in text
    assert "02h00 na patente atual" in text
    assert "progressão automática" in text
    assert "Curso obrigatório" in text
    assert "Formação de Cabo" in text
    assert "<@&123>" in text


def test_recruit_requirement_explains_zero_additional_tenure() -> None:
    text = promotion_requirement_text(
        {
            "level": 1,
            "target_total_ms": 4 * 3_600_000,
            "minimum_tenure_ms": 0,
            "next_rank_name": "Soldado",
            "required_course_role_id": 456,
            "required_course_name": "Formação de Soldado",
        }
    )

    assert "04h00 totais" in text
    assert "sem permanência adicional" in text


def test_automatic_rank_requirement_exposes_missing_course_configuration() -> None:
    text = promotion_requirement_text(
        {
            "level": 1,
            "target_total_ms": 8 * 3_600_000,
            "minimum_tenure_ms": 0,
            "next_rank_name": "Soldado",
            "required_course_role_id": None,
            "required_course_name": None,
        }
    )

    assert "Configuração pendente" in text
    assert "⚠️" in text


def test_cadet_requires_human_officer_process() -> None:
    text = promotion_requirement_text(
        {
            "level": 8,
            "target_total_ms": None,
            "minimum_tenure_ms": None,
            "next_rank_name": None,
        }
    )

    assert "candidatura ao Oficialato" in text
    assert "decisão humana" in text
    assert "horas isoladamente não promovem" in text


def test_officer_rank_is_manual_and_audited() -> None:
    text = promotion_requirement_text(
        {
            "level": 9,
            "target_total_ms": None,
            "minimum_tenure_ms": None,
            "next_rank_name": None,
        }
    )

    assert "mérito" in text
    assert "manual e auditada" in text


def test_strategic_command_rank_has_no_public_hours_or_merit_requirement() -> None:
    text = promotion_requirement_text(
        {
            "level": 16,
            "target_total_ms": None,
            "minimum_tenure_ms": None,
            "next_rank_name": None,
        }
    )

    assert "não há requisito público de horas ou mérito" in text
    assert "nomeação interna" in text


def test_commander_general_is_owner_only_and_not_a_promotion() -> None:
    text = promotion_requirement_text(
        {
            "level": 18,
            "target_total_ms": None,
            "minimum_tenure_ms": None,
            "next_rank_name": None,
        }
    )

    assert "exclusivo do proprietário" in text
    assert "não é promoção nem upamento" in text


def test_course_requirements_announcement_mentions_every_required_course() -> None:
    embed = build_course_requirements_announcement(Branding())
    description = embed.description or ""

    assert "horas válidas" in description
    assert "tempo mínimo na patente" in description
    assert "Cumprir apenas as horas não garante promoção" in description
    for definition in DEFAULT_PROGRESSION:
        assert f"<@&{definition.required_course_role_id}>" in description


@pytest.mark.asyncio
async def test_hierarchy_embed_keeps_hours_adds_real_course_and_high_command_note(
    service_bundle,
) -> None:
    now = service_bundle["clock"]()
    recruit = await service_bundle["database"].execute(
        """
        INSERT INTO ranks(guild_id,name,prefix,level,discord_role_id,rbac_profile,created_at)
        VALUES (?, 'RECRUTA', '[REC]', 1, 91001, 'MEMBRO', ?)
        """,
        (GUILD_ID, now),
    )
    await service_bundle["database"].execute(
        """
        INSERT INTO ranks(guild_id,name,prefix,level,discord_role_id,rbac_profile,created_at)
        VALUES (?, 'SOLDADO', '[SD]', 2, 91002, 'MEMBRO', ?)
        """,
        (GUILD_ID, now),
    )
    await service_bundle["database"].execute(
        "UPDATE members SET rank_id=? WHERE guild_id=? AND discord_id=?",
        (recruit, GUILD_ID, DISCORD_ID),
    )
    await service_bundle["career"].ensure_default_progression(GUILD_ID, actor_id=999)
    role_id = DEFAULT_PROGRESSION[0].required_course_role_id
    await service_bundle["database"].execute(
        """
        INSERT INTO course_catalog(
            guild_id,internal_code,name,description,course_role_id,course_role_name,
            passing_score,cooldown_days,enrollment_status,source_channel_id,
            source_message_id,source_content_sha256,active,created_at,updated_at
        ) VALUES (?, 'FORMACAO_SOLDADO', 'Formação Operacional de Soldado', 'Teste',
                  ?, 'CURSO SOLDADO', 70, 0, 'CLOSED', ?, ?, 'hierarchy-test', 1, ?, ?)
        """,
        (GUILD_ID, role_id, role_id, role_id, now, now),
    )
    cog = object.__new__(HierarchyCommands)
    cog.services = SimpleNamespace(
        database=service_bundle["database"], settings=service_bundle["settings"]
    )
    cog.bot = SimpleNamespace(
        config=SimpleNamespace(branding=Branding()),
        get_guild=lambda _guild_id: None,
    )

    embed = await cog.build_embed(GUILD_ID)
    recruit_field = next(field for field in embed.fields if "RECRUTA" in field.name)

    assert "08h00 totais" in recruit_field.value
    assert "Formação Operacional de Soldado" in recruit_field.value
    assert "horas mínimas + curso obrigatório" in recruit_field.value
    assert "só podem ser autorizadas manualmente pelo Alto Comando" in embed.description


@pytest.mark.asyncio
async def test_hierarchy_startup_restores_rules_before_refreshing_existing_panel() -> None:
    order: list[str] = []

    class CareerProbe:
        async def ensure_default_progression(self, guild_id: int, actor_id) -> None:
            assert guild_id == GUILD_ID
            assert actor_id is None
            order.append("rules")

    cog = object.__new__(HierarchyCommands)
    guild = SimpleNamespace(id=GUILD_ID)
    cog.bot = SimpleNamespace(check_mode=False, guilds=[guild])
    cog.services = SimpleNamespace(career=CareerProbe())

    async def refresh(current_guild) -> None:
        assert current_guild is guild
        order.append("panel")

    async def announce(current_guild) -> None:
        assert current_guild is guild
        order.append("notice")

    cog.refresh_configured_panel = refresh
    cog.publish_course_requirements_announcement = announce
    cog.bot.config = SimpleNamespace(default_guild_id=GUILD_ID)

    await cog.on_ready()

    assert order == ["rules", "panel", "notice"]
