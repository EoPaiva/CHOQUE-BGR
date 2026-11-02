"""Role boundary shared by ticket channels, Discord controls and the Web API."""

from __future__ import annotations


async def ticket_staff_allowed(settings, guild_id: int, *, role_ids=None, discord_id=None) -> bool:
    if await settings.get(guild_id, "ticket_role_exclusive", False) is not True:
        return True
    role_id = await settings.get(guild_id, "ticket_responsible_role_id")
    if not isinstance(role_id, int) or isinstance(role_id, bool) or role_id <= 0:
        return False
    if role_ids is not None:
        return role_id in {int(value) for value in role_ids}
    if discord_id is None:
        return False
    # Web access uses the existing identity projection, never a role ID supplied
    # by the browser. The enabled canonical mapping must still match this role.
    row = await settings.database.fetchone(
        "SELECT 1 FROM members m JOIN member_access_profiles map ON map.member_id=m.id "
        "JOIN discord_role_mappings drm ON drm.id=map.source_mapping_id "
        "AND drm.guild_id=m.guild_id AND drm.enabled=1 AND drm.mapping_type='ACCESS' "
        "AND drm.discord_role_id=map.source_role_id "
        "AND drm.access_profile_id=map.access_profile_id "
        "WHERE m.guild_id=? AND m.discord_id=? AND m.identity_sync_status='SYNCED' "
        "AND m.discord_present=1 AND m.status NOT IN ('DISMISSED','SUSPENDED','PENDING') "
        "AND map.source_role_id=?",
        (guild_id, discord_id, role_id),
    )
    return row is not None
