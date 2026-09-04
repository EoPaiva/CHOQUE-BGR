from __future__ import annotations

import pytest

from choque.errors import ValidationError
from choque.settings import MODULE_DEFAULTS, MODULE_DEFINITION_BY_KEY

from .conftest import DISCORD_ID, GUILD_ID


@pytest.mark.asyncio
async def test_modules_are_enabled_by_default(service_bundle):
    modules = service_bundle["modules"]

    assert await modules.states(GUILD_ID) == MODULE_DEFAULTS
    assert await modules.is_enabled(GUILD_ID, "point") is True
    await modules.require_enabled(GUILD_ID, "POINT")


@pytest.mark.asyncio
async def test_module_toggle_is_persisted_audited_and_enforced(service_bundle):
    modules = service_bundle["modules"]
    settings = service_bundle["settings"]
    database = service_bundle["database"]

    disabled = await modules.set_enabled(GUILD_ID, "TAGS", False, DISCORD_ID)
    assert disabled["TAGS"] is False
    assert (await settings.get(GUILD_ID, "module_flags"))["TAGS"] is False
    assert await modules.is_enabled(GUILD_ID, "TAGS") is False
    with pytest.raises(ValidationError, match="temporariamente desativado"):
        await modules.require_enabled(GUILD_ID, "TAGS")

    same = await modules.set_enabled(GUILD_ID, "TAGS", False, DISCORD_ID)
    assert same["TAGS"] is False
    disabled_audits = await database.fetchone(
        "SELECT COUNT(*) AS total FROM audit_logs WHERE action='MODULE_DISABLED'"
    )
    assert disabled_audits["total"] == 1

    enabled = await modules.set_enabled(GUILD_ID, "tags", True, DISCORD_ID)
    assert enabled["TAGS"] is True
    enabled_audits = await database.fetchone(
        "SELECT COUNT(*) AS total FROM audit_logs WHERE action='MODULE_ENABLED'"
    )
    assert enabled_audits["total"] == 1


@pytest.mark.asyncio
async def test_module_registry_rejects_unknown_keys(service_bundle):
    modules = service_bundle["modules"]

    with pytest.raises(ValidationError, match="Módulo desconhecido"):
        await modules.is_enabled(GUILD_ID, "UNKNOWN")
    with pytest.raises(ValidationError, match="Módulo desconhecido"):
        await modules.set_enabled(GUILD_ID, "UNKNOWN", False, DISCORD_ID)


@pytest.mark.asyncio
async def test_module_dependencies_are_enforced(service_bundle):
    modules = service_bundle["modules"]

    with pytest.raises(ValidationError, match="ativo para"):
        await modules.set_enabled(GUILD_ID, "POINT", False, DISCORD_ID)

    await modules.set_enabled(GUILD_ID, "ACTIVITY", False, DISCORD_ID)
    await modules.set_enabled(GUILD_ID, "RANKING", False, DISCORD_ID)
    await modules.set_enabled(GUILD_ID, "PATROLS", False, DISCORD_ID)
    await modules.set_enabled(GUILD_ID, "POINT", False, DISCORD_ID)
    with pytest.raises(ValidationError, match="depende de módulo"):
        await modules.set_enabled(GUILD_ID, "ACTIVITY", True, DISCORD_ID)


@pytest.mark.asyncio
async def test_module_catalog_exposes_dependencies_and_metadata(service_bundle):
    catalog = await service_bundle["modules"].catalog(GUILD_ID)
    point = next(item for item in catalog if item["key"] == "POINT")
    activity = next(item for item in catalog if item["key"] == "ACTIVITY")

    assert set(item["key"] for item in catalog) == set(MODULE_DEFAULTS)
    assert point["description"]
    assert activity["dependencies"] == ["POINT"]
    assert MODULE_DEFINITION_BY_KEY["POINT"].name == "Bate-ponto"
