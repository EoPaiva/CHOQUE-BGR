"""Owner-provided annotated references; filenames never define additional squads or slots."""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

from .errors import ValidationError

BUNDLED_ROOT = Path(__file__).resolve().parent.parent / "assets" / "invasions"

# (original filename, readable label, explicit squad association). None means general reference.
PHOTO_CATALOG = {
    "CDD": (
        ("P1_-_CDD.png", "P1", "P1"),
        ("P2_-_CDD.png", "P2", "P2"),
        ("P3_-_CDD.png", "P3", "P3"),
        ("Bailao_-_CDD.png", "Bailão", None),
        ("Beco_GTR_-_CDD.png", "Beco GTR", None),
        ("Estrade_de_terra_da_P3_-_CDD.png", "Estrada de terra da P3", "P3"),
        ("Sofa_-_CDD.png", "Sofá", None),
    ),
    "JACARE": (
        ("P1_-_Jacare.png", "P1", "P1"),
        ("P2_-_Jacare.png", "P2", "P2"),
        ("Parkour_-_Jacare.png", "Parkour", "PARKOUR"),
        ("Tronco_-_Jacare.png", "Tronco: alto, médio, túnel e piscina", "TRONCO"),
        ("Tronco_baixo_-_Jacare.png", "Tronco baixo", "TRONCO"),
        ("Antiga_lavagem_-_Jacare.png", "Antiga lavagem", None),
        ("Bailao_-_Jacare.png", "Bailão", None),
        ("Corredor_Infinito_-_Jacare.png", "Corredor infinito", None),
        ("Curva_1_-_Jacare.png", "Curva 1 / Beco", None),
        ("Curva_2_-_Jacare.png", "Curva 2", None),
        ("Esquina_praia_-_Jacare.png", "Esquina praia", None),
        ("Labirinto_-_Jacare.png", "Labirinto", None),
        ("Observatorio_-_Jacare.png", "Observatório", None),
        ("Palacio_-_Jacare.png", "Palácio", None),
    ),
}

REFERENCE_NOTES = {
    "CDD": "Bailão: colher informação quando estiver vazio, antes do desembarque pelo helicóptero.",
    "JACARE": "Esquina praia: colher informação quando estiver vazia, antes do desembarque pelo helicóptero.",
}


def import_template_images(renderer, guild_id, templates, source_root=BUNDLED_ROOT):
    """Fail before registration if a supplied reference is absent; repeat imports are deterministic."""
    root = Path(source_root).resolve()
    sources = []
    for row in templates:
        for filename, label, squad in PHOTO_CATALOG.get(row["code"], ()):
            path = (root / row["code"] / filename).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                raise ValidationError(f"Foto de referência ausente: {label} ({row['name']}).")
            sources.append((row, path, label, squad, path.read_bytes()))
    catalogs = {}
    signatures = {}
    cached = set()
    for row in templates:
        signatures[row["id"]] = hashlib.sha256(
            b"".join(
                filename.name.encode() + hashlib.sha256(data).digest()
                for source, filename, _, _, data in sources
                if source["id"] == row["id"]
            )
            + json.dumps(PHOTO_CATALOG.get(row["code"], ()), ensure_ascii=False).encode()
        ).hexdigest()
    for row in templates:
        state = renderer._path(f"bundles/{guild_id}/{row['id']}.sha256")
        try:
            matching = state.is_file() and state.read_text("ascii") == signatures[row["id"]]
        except (OSError, UnicodeError):
            matching = False
        if matching:
            try:
                images = renderer.list_template_images(guild_id, row["id"])
            except ValidationError:
                images = []
            if {image["key"] for image in images} == {
                Path(p[0]).stem for p in PHOTO_CATALOG.get(row["code"], ())
            }:
                catalogs[row["id"]] = images
                cached.add(row["id"])
    for row, path, label, squad, data in sources:
        if row["id"] in cached:
            continue
        catalogs.setdefault(row["id"], []).append(
            {
                "key": path.stem,
                "label": label,
                "squad": squad,
                "asset": renderer.ingest_image(data),
                "markers": {},  # Areas are annotated, but no individual seat coordinates were supplied.
            }
        )
    for template_id, photos in catalogs.items():
        renderer.register_template_images(guild_id, template_id, photos)
        state = renderer._path(f"bundles/{guild_id}/{template_id}.sha256")
        digest = signatures[template_id].encode()
        if not state.is_file() or state.read_bytes() != digest:
            renderer._atomic(state, digest)
    return {row["code"]: len(catalogs.get(row["id"], [])) for row in templates}


async def prepare_default_assets(service, renderer, guild_id, actor_id=None):
    templates = await service.ensure_default_templates(guild_id, actor_id)
    await asyncio.to_thread(import_template_images, renderer, guild_id, templates)
    return templates
