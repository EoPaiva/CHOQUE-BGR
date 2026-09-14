from __future__ import annotations

from collections.abc import Iterable

import discord

from .rbac import PermissionService

RECRUITMENT_REVIEW_PERMISSION = "recruitment.read"


def _snowflake_id(target: object) -> int | None:
    value = getattr(target, "id", None)
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _can_view(channel: object, target: object) -> bool:
    resolver = getattr(channel, "permissions_for", None)
    if not callable(resolver):
        return False
    try:
        return bool(getattr(resolver(target), "view_channel", False))
    except (AttributeError, TypeError):
        return False


def _role_ids(roles: Iterable[object]) -> list[int]:
    return [role_id for role in roles if (role_id := _snowflake_id(role)) is not None]


async def recruitment_review_channel_exposures(
    guild: discord.Guild,
    channel: discord.abc.GuildChannel,
    permissions: PermissionService,
) -> list[str]:
    """Return every principal that can read a dossier without recruitment RBAC."""
    if _snowflake_id(getattr(channel, "guild", None)) != int(guild.id):
        return ["OTHER_GUILD"]

    default_role = guild.default_role
    default_role_id = _snowflake_id(default_role)
    roles = list(getattr(guild, "roles", ()) or ())
    if default_role not in roles:
        roles.insert(0, default_role)

    bot_member = getattr(guild, "me", None)
    bot_member_id = _snowflake_id(bot_member)
    bot_role_ids = set(_role_ids(getattr(bot_member, "roles", ()) or ()))
    exposures: list[str] = []

    for role in roles:
        if not _can_view(channel, role):
            continue
        role_id = _snowflake_id(role)
        if role is default_role or (default_role_id is not None and role_id == default_role_id):
            exposures.append("EVERYONE")
            continue
        if role_id is None:
            exposures.append("ROLE:UNKNOWN")
            continue
        if role_id in bot_role_ids and bool(getattr(role, "managed", False)):
            continue
        is_admin = bool(getattr(getattr(role, "permissions", None), "administrator", False))
        effective = await permissions.permissions_for(
            int(guild.id), [role_id], is_discord_admin=is_admin
        )
        if RECRUITMENT_REVIEW_PERMISSION not in effective and "*" not in effective:
            exposures.append(f"ROLE:{role_id}")

    # A role grant is not enough to authorize a person: another role or an
    # individual override can DENY recruitment.read. Inspect every member that
    # can effectively see the channel using the same combined RBAC resolver as
    # Discord commands. A known-incomplete member cache must fail closed.
    if getattr(guild, "chunked", True) is False:
        exposures.append("MEMBER_CACHE_INCOMPLETE")
    checked_member_ids: set[int] = set()
    for member in getattr(guild, "members", ()) or ():
        member_id = _snowflake_id(member)
        if member_id is None or member_id == bot_member_id or not _can_view(channel, member):
            continue
        checked_member_ids.add(member_id)
        if not await permissions.has(member, RECRUITMENT_REVIEW_PERMISSION):
            exposures.append(f"MEMBER:{member_id}")

    role_ids = set(_role_ids(roles))
    overwrites = getattr(channel, "overwrites", {}) or {}
    targets = overwrites.keys() if hasattr(overwrites, "keys") else ()
    for target in targets:
        target_id = _snowflake_id(target)
        if (
            target_id is None
            or target_id in role_ids
            or target_id in checked_member_ids
            or not hasattr(target, "roles")
        ):
            continue
        if target_id == bot_member_id or not _can_view(channel, target):
            continue
        if not await permissions.has(target, RECRUITMENT_REVIEW_PERMISSION):
            exposures.append(f"MEMBER:{target_id}")

    return list(dict.fromkeys(exposures))


async def require_private_recruitment_review_channel(
    guild: discord.Guild,
    channel: discord.abc.GuildChannel,
    permissions: PermissionService,
) -> None:
    exposures = await recruitment_review_channel_exposures(guild, channel, permissions)
    if exposures == ["OTHER_GUILD"]:
        raise RuntimeError("Canal de análise pertence a outro servidor")
    if exposures:
        targets = ", ".join(exposures)
        raise RuntimeError(
            "Canal de análise deve ser privado para cargos com recruitment.read "
            f"antes de receber dados reservados ({targets})"
        )
