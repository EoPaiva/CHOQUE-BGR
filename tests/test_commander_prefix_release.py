import ast
from types import SimpleNamespace

import pytest

from choque.config import AppConfig, Branding
from scripts.commander_prefix_release import SYMBOL, methods, patch_source, repair

from .conftest import GUILD_ID


def test_prefix_overlay_preserves_reviewed_runtime_subcommander_prefix():
    source = (
        'MILITARY_RANK_PREFIXES = {"sub comandante": "[S-CMD]", "comandante geral": "[CMDG]"}\n'
    )
    baseline = source.replace("[S-CMD]", "[SCMD]")
    change = {
        "path": SYMBOL,
        "before": methods.fingerprint(methods.nodes(ast.parse(baseline))[SYMBOL]),
        "before_alternatives": [methods.fingerprint(methods.nodes(ast.parse(source))[SYMBOL])],
    }
    patched = patch_source(source.encode(), [change]).decode()
    assert patched == source.replace("[CMDG]", "[CMD-G]")
    with pytest.raises(RuntimeError, match="Unexpected military prefix catalog"):
        patch_source(source.replace("[S-CMD]", "[UNKNOWN]").encode(), [change])


@pytest.mark.asyncio
async def test_commander_prefix_repair_is_guarded_and_preserves_every_other_field(
    service_bundle, monkeypatch, tmp_path
):
    database = service_bundle["database"]
    monkeypatch.setattr(
        AppConfig,
        "load",
        classmethod(
            lambda _: SimpleNamespace(
                database_path=database.path, default_guild_id=GUILD_ID, branding=Branding()
            )
        ),
    )
    rank_id = await database.execute(
        "INSERT INTO ranks(guild_id,name,prefix,level,discord_role_id,created_at) "
        "VALUES (?, 'Comandante Geral', '[CMDG]', 99, 777, 1)",
        (GUILD_ID,),
    )
    before = dict(await database.fetchone("SELECT * FROM ranks WHERE id=?", (rank_id,)))
    release_root = tmp_path / "release-root"
    (release_root / "data").mkdir(parents=True)
    await database.close()
    target = release_root / "data/choque_bgr.db"
    database.path.replace(target)
    database.path = target
    await database.open()
    with pytest.raises(RuntimeError, match="does not match"):
        await repair(release_root, rank_id, 778)
    assert dict(await database.fetchone("SELECT * FROM ranks WHERE id=?", (rank_id,))) == before

    await repair(release_root, rank_id, 777)
    await repair(release_root, rank_id, 777)

    after = dict(await database.fetchone("SELECT * FROM ranks WHERE id=?", (rank_id,)))
    assert after == {**before, "prefix": "[CMD-G]"}
    events = await database.fetchall(
        "SELECT * FROM audit_logs WHERE action='RANK_PREFIX_CORRECTED' AND guild_id=?",
        (GUILD_ID,),
    )
    assert len(events) == 1
