from __future__ import annotations

import pytest

from choque.errors import ConflictError
from choque.models import PersonnelActionType
from choque.promotion_policy import DEFAULT_PROGRESSION

from .conftest import DISCORD_ID, GUILD_ID
from .test_personnel import prepare_manual_progression, seed_manual_course, seed_manual_hours


@pytest.mark.parametrize("linked", [True, False])
async def test_manual_promotion_accepts_only_validated_equivalent_course_role(
    service_bundle, linked
):
    ranks = await prepare_manual_progression(service_bundle)
    await seed_manual_hours(service_bundle)
    await seed_manual_course(service_bundle, qualified=False)
    database = service_bundle["database"]
    mirror_role = DEFAULT_PROGRESSION[0].required_course_role_id + 99
    await database.execute(
        """
        INSERT INTO course_catalog(
            guild_id, internal_code, name, description, course_role_id, course_role_name,
            passing_score, cooldown_days, enrollment_status, source_channel_id,
            source_message_id, source_content_sha256, active, created_at, updated_at
        ) VALUES (222, 'PROMOTION_SOLDIER', 'Formação Soldado espelhada', 'Teste', ?, 'CURSO',
                  70, 0, 'CLOSED', 1, 1, 'mirror-test', 1, 1, 1)
        """,
        (mirror_role,),
    )
    settings = service_bundle["settings"]
    await settings.set(GUILD_ID, "course_qualification_bridge_enabled", True, 999)
    await settings.set(GUILD_ID, "course_qualification_bridge_target_guild_id", 222, 999)
    await settings.set(222, "identity_source_guild_id", GUILD_ID if linked else 333, 999)

    async def promote():
        return await service_bundle["personnel"].change_rank_to(
            GUILD_ID,
            DISCORD_ID,
            ranks[1],
            PersonnelActionType.PROMOTION,
            actor_id=999,
            reason="Curso equivalente verificado",
            member_role_ids={mirror_role},
        )

    if linked:
        result = await promote()
        assert result["promotion_requirements"]["course_completed"] is True
        assert result["promotion_requirements"]["missing"] == []
        assert result["high_command_bypass"] is False
    else:
        with pytest.raises(ConflictError, match="curso"):
            await promote()
