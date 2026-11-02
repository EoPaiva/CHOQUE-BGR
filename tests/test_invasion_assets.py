from __future__ import annotations

import asyncio
import io
import shutil

import pytest
from PIL import Image

from choque.errors import ConflictError, ValidationError
from choque.invasion_assets import (
    BUNDLED_ROOT,
    PHOTO_CATALOG,
    import_template_images,
    prepare_default_assets,
)
from choque.invasion_operations import InvasionOperations
from choque.invasion_renderer import InvasionRenderer
from tests.test_invasions import ACTOR_ID, GUILD_ID, _bundle


def test_all_owner_photos_import_idempotently_and_scope_by_template(tmp_path):
    renderer = InvasionRenderer(tmp_path)
    rows = [{"id": 1, "code": "CDD", "name": "CDD"}, {"id": 2, "code": "JACARE", "name": "Jacaré"}]
    assert import_template_images(renderer, 11, rows) == {"CDD": 7, "JACARE": 14}
    original = (tmp_path / "catalogs/11/1.json").stat().st_mtime_ns
    import_template_images(renderer, 11, rows)
    assert (tmp_path / "catalogs/11/1.json").stat().st_mtime_ns == original
    assert renderer.list_template_images(12, 1) == []
    assert renderer.list_template_images(11, 3) == []
    assert [p["label"] for p in renderer.list_template_images(11, 2, "TRONCO")] == [
        "Tronco: alto, médio, túnel e piscina",
        "Tronco baixo",
    ]
    assert all(
        not photo["markers"]
        for row in rows
        for photo in renderer.list_template_images(11, row["id"])
    )
    assert sum(map(len, PHOTO_CATALOG.values())) == 21


def test_missing_photo_does_not_replace_existing_catalog(tmp_path):
    renderer = InvasionRenderer(tmp_path / "storage")
    rows = [{"id": 1, "code": "CDD", "name": "CDD"}]
    import_template_images(renderer, 11, rows)
    path = tmp_path / "storage/catalogs/11/1.json"
    before = path.read_bytes()
    with pytest.raises(ValidationError, match="ausente"):
        import_template_images(renderer, 11, rows, tmp_path / "missing")
    assert path.read_bytes() == before


def test_catalog_renderer_uses_only_visible_squad_and_invalidates_cache(tmp_path):
    renderer = InvasionRenderer(tmp_path)
    import_template_images(renderer, 11, [{"id": 1, "code": "CDD", "name": "CDD"}])
    projection = {
        "guild_id": 11,
        "id": 1,
        "template_id": 1,
        "title": "CDD",
        "entries": [{"name": "Visível", "squad": "P1", "position_key": "P1:LEADER"}],
    }
    first = renderer.render_inv(projection)
    assert not first.fallback
    assert renderer.render_inv(projection).cache_hit
    projection["entries"][0]["squad"] = "P2"
    assert renderer.render_inv(projection).cache_key != first.cache_key
    projection["entries"][0]["squad"] = "CORINGAS"
    assert renderer.render_inv(projection).fallback  # No invented Coringas map.


def test_selected_photo_and_bundle_changes_invalidate_cache(tmp_path):
    source = tmp_path / "source"
    shutil.copytree(BUNDLED_ROOT / "CDD", source / "CDD")
    renderer = InvasionRenderer(tmp_path / "storage")
    rows = [{"id": 1, "code": "CDD", "name": "CDD"}]
    import_template_images(renderer, 11, rows, source)
    projection = {
        "guild_id": 11,
        "id": 1,
        "template_id": 1,
        "title": "CDD",
        "entries": [{"name": "Membro", "squad": "P3"}],
    }
    first = renderer.render_inv(projection)
    photos = renderer.list_template_images(11, 1)
    road = next(photo for photo in photos if photo["label"] == "Estrada de terra da P3")
    renderer.configure_template(11, 1, road["asset"], {})
    road_render = renderer.render_inv(projection)
    assert road_render.cache_key != first.cache_key
    bailao = next(photo for photo in photos if photo["label"] == "Bailão")
    renderer.configure_template(11, 1, bailao["asset"], {})
    assert renderer.render_inv(projection).cache_key != road_render.cache_key
    # A new approved source image forces ingestion, even with an existing catalog.
    with Image.open(source / "CDD/P3_-_CDD.png") as original:
        changed = original.copy()
    changed.putpixel((0, 0), (255, 0, 0))
    changed.save(source / "CDD/P3_-_CDD.png")
    import_template_images(renderer, 11, rows, source)
    assert renderer.render_inv(projection).cache_key != first.cache_key
    state = tmp_path / "storage/bundles/11/1.sha256"
    state.write_bytes(b"\xff")
    assert import_template_images(renderer, 11, rows, source) == {"CDD": 7}
    assert len(state.read_text("ascii")) == 64


def test_normalizes_numeric_marker_strings_before_rendering(tmp_path):
    renderer = InvasionRenderer(tmp_path)
    stream = io.BytesIO()
    Image.new("RGB", (10, 10)).save(stream, "PNG")
    asset = renderer.ingest_image(stream.getvalue())
    renderer.configure_template(11, 1, asset, {"P1:LEADER": {"x": "0.5", "y": "0.5"}})
    artifact = renderer.render_inv(
        {
            "guild_id": 11,
            "id": 1,
            "template_id": 1,
            "title": "Teste",
            "entries": [{"name": "Líder", "position_key": "P1:LEADER"}],
        }
    )
    assert not artifact.fallback and artifact.path.is_file()


@pytest.mark.parametrize(
    "markers", [{"p": {}}, {"p": {"x": "nan", "y": 0}}, {"p": {"x": 1.1, "y": 0}}, []]
)
def test_rejects_malformed_markers_and_traversal(tmp_path, markers):
    renderer = InvasionRenderer(tmp_path)
    stream = io.BytesIO()
    Image.new("RGB", (10, 10)).save(stream, "PNG")
    asset = renderer.ingest_image(stream.getvalue())
    with pytest.raises(ValidationError):
        renderer.configure_template(11, 1, asset, markers)
    with pytest.raises(ValidationError):
        renderer.register_template_images(
            11, 1, [{"key": "p", "label": "P", "squad": "P1", "asset": "assets/../../outside.png"}]
        )


@pytest.mark.asyncio
async def test_preparation_repairs_legacy_cdd_without_replacing_custom_values(tmp_path):
    db, service = await _bundle(tmp_path)
    renderer = InvasionRenderer(tmp_path / "images")
    try:
        await prepare_default_assets(service, renderer, GUILD_ID, ACTOR_ID)
        await db.execute(
            "UPDATE invasion_templates SET status='DRAFT' WHERE guild_id=? AND code='CDD'",
            (GUILD_ID,),
        )
        await db.execute("UPDATE invasion_template_squads SET capacity=NULL WHERE code='CORINGAS'")
        rows = await prepare_default_assets(service, renderer, GUILD_ID, ACTOR_ID)
        cdd = next(row for row in rows if row["code"] == "CDD")
        assert cdd["status"] == "ACTIVE" and cdd["version"] == 2
        await service.configure_squad_capacity(
            GUILD_ID, "CDD", "CORINGAS", 40, ACTOR_ID, expected_version=2
        )
        rows = await prepare_default_assets(service, renderer, GUILD_ID, ACTOR_ID)
        assert next(row for row in rows if row["code"] == "CDD")["version"] == 3
        assert (
            next(
                row
                for row in await service.template_squads(GUILD_ID, "CDD")
                if row["code"] == "CORINGAS"
            )["capacity"]
            == 40
        )
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_duplicate_favela_names_are_rejected_atomically_in_two_sessions(tmp_path):
    db, base = await _bundle(tmp_path)
    service = InvasionOperations(db, base.audit)
    try:
        squads = [{"code": "S1", "name": "Equipe da praia", "capacity": 5, "frequency": 60}]
        results = await asyncio.gather(
            service.configure_template(
                GUILD_ID, ACTOR_ID, code="ONE", name="Favela Nova", squads=squads
            ),
            service.configure_template(
                GUILD_ID, ACTOR_ID, code="TWO", name="  FAVELA   NOVA  ", squads=squads
            ),
            return_exceptions=True,
        )
        assert sum(isinstance(result, ConflictError) for result in results) == 1
        assert len(await service.list_templates(GUILD_ID)) == 1
        row = (await service.list_templates(GUILD_ID))[0]
        assert (await service.template_squads(GUILD_ID, row["code"]))[0][
            "name"
        ] == "Equipe da praia"
        with pytest.raises(ValidationError):
            await service.configure_template(
                GUILD_ID, ACTOR_ID, code="THREE", name="Outra", squads=[squads[0] | {"name": None}]
            )
    finally:
        await db.close()
