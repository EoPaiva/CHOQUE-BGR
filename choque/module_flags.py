from __future__ import annotations

import json
from time import monotonic

from .audit import AuditService
from .database import Database
from .errors import ValidationError
from .settings import (
    MODULE_DEFAULTS,
    MODULE_DEFINITION_BY_KEY,
    MODULE_REGISTRY,
    SettingsService,
)

CACHE_TTL_SECONDS = 2.0


class ModuleFlagService:
    def __init__(
        self,
        database: Database,
        settings: SettingsService,
        audit: AuditService,
    ) -> None:
        self.database = database
        self.settings = settings
        self.audit = audit
        # The API and bot may be separate processes over the same SQLite file.
        # A short TTL bounds cross-process staleness, while local writes clear
        # the cache immediately.
        self._cache: dict[int, tuple[float, dict[str, bool]]] = {}

    async def states(self, guild_id: int) -> dict[str, bool]:
        cached = self._cache.get(guild_id)
        now = monotonic()
        if cached and now - cached[0] < CACHE_TTL_SECONDS:
            return dict(cached[1])
        row = await self.database.fetchone(
            "SELECT value_json FROM guild_settings WHERE guild_id=? AND setting_key=?",
            (guild_id, "module_flags"),
        )
        stored = None if row is None else json.loads(row["value_json"])
        states = dict(MODULE_DEFAULTS)
        if isinstance(stored, dict):
            states.update(
                {key: bool(value) for key, value in stored.items() if key in MODULE_DEFAULTS}
            )
        self._cache[guild_id] = (now, states)
        return dict(states)

    async def catalog(self, guild_id: int) -> list[dict[str, object]]:
        states = await self.states(guild_id)
        return [
            {
                "key": item.key,
                "name": item.name,
                "emoji": item.emoji,
                "description": item.description,
                "category": item.category,
                "dependencies": list(item.dependencies),
                "enabled": states[item.key],
            }
            for item in MODULE_REGISTRY
        ]

    async def is_enabled(self, guild_id: int, module: str) -> bool:
        normalized = module.upper()
        if normalized not in MODULE_DEFAULTS:
            raise ValidationError(f"Módulo desconhecido: {module}.")
        return (await self.states(guild_id))[normalized]

    async def require_enabled(self, guild_id: int, module: str) -> None:
        if not await self.is_enabled(guild_id, module):
            raise ValidationError("Este módulo está temporariamente desativado pela Administração.")
        maintenance = await self.database.fetchone(
            """
            SELECT reason, expected_end_at FROM module_maintenance
            WHERE guild_id=? AND module_key=? AND active=1
            """,
            (guild_id, module.upper()),
        )
        if maintenance:
            message = "Este módulo está em manutenção"
            if maintenance["reason"]:
                message += f": {maintenance['reason']}"
            raise ValidationError(message + ".")

    async def set_enabled(
        self,
        guild_id: int,
        module: str,
        enabled: bool,
        actor_id: int,
    ) -> dict[str, bool]:
        normalized = module.upper()
        if normalized not in MODULE_DEFAULTS:
            raise ValidationError(f"Módulo desconhecido: {module}.")
        before = await self.states(guild_id)
        if before[normalized] == enabled:
            return before
        definition = MODULE_DEFINITION_BY_KEY[normalized]
        if enabled:
            missing = [dependency for dependency in definition.dependencies if not before[dependency]]
            if missing:
                raise ValidationError(
                    f"{normalized} depende de módulo(s) ativo(s): {', '.join(missing)}."
                )
        else:
            dependents = [
                item.key
                for item in MODULE_REGISTRY
                if normalized in item.dependencies and before[item.key]
            ]
            if dependents:
                raise ValidationError(
                    f"Não é possível desativar {normalized}: ativo para {', '.join(dependents)}."
                )
        after = dict(before)
        after[normalized] = enabled
        async with self.database.transaction() as connection:
            await self.settings.set(guild_id, "module_flags", after, actor_id, connection)
            await self.audit.record(
                guild_id,
                "MODULE_ENABLED" if enabled else "MODULE_DISABLED",
                actor_id=actor_id,
                before={"module": normalized, "enabled": before[normalized]},
                after={"module": normalized, "enabled": enabled},
                connection=connection,
            )
        self._cache.pop(guild_id, None)
        return after
