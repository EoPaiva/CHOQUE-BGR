"""Local deterministic visuals. Only caller-approved projections reach the renderer."""

from __future__ import annotations

import hashlib
import io
import json
import math
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from .errors import ValidationError


@dataclass(frozen=True)
class RenderArtifact:
    path: Path
    cache_key: str
    fallback: bool
    cache_hit: bool


class InvasionRenderer:
    def __init__(self, storage_root=Path("data/invasions")):
        self.root = Path(storage_root).resolve()

    def _path(self, path):
        target = (self.root / path).resolve()
        if not target.is_relative_to(self.root):
            raise ValidationError("Caminho de imagem inválido.")
        return target

    @staticmethod
    def _atomic(path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".invasion-")
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def ingest_image(self, data: bytes):
        if not data or len(data) > 10 * 1024 * 1024:
            raise ValidationError("Imagem deve ter no máximo 10 MB.")
        try:
            with Image.open(io.BytesIO(data)) as image:
                if (
                    image.format not in {"PNG", "JPEG", "WEBP"}
                    or image.width * image.height > 16000000
                ):
                    raise ValueError
                image = ImageOps.exif_transpose(image).convert("RGB")
                image.thumbnail((1920, 1920))
                stream = io.BytesIO()
                image.save(stream, format="PNG")
                clean = stream.getvalue()
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            raise ValidationError("Imagem inválida ou excessivamente grande.") from exc
        relative = "assets/" + hashlib.sha256(clean).hexdigest() + ".png"
        self._atomic(self._path(relative), clean)
        return relative

    def configure_template(self, guild_id, template_key, asset_path, markers):
        if not str(template_key).isalnum() or not str(guild_id).isdigit():
            raise ValidationError("Template inválido.")
        markers = self._validate_image(asset_path, markers)
        self._atomic(
            self._path(f"templates/{guild_id}/{template_key}.json"),
            json.dumps({"asset": asset_path, "markers": markers}, sort_keys=True).encode(),
        )

    def _validate_image(self, asset_path, markers):
        if not isinstance(asset_path, str) or not asset_path.startswith("assets/"):
            raise ValidationError("Importe uma imagem real antes de configurar.")
        asset = self._path(asset_path)
        if not asset.is_file():
            raise ValidationError("Importe uma imagem real antes de configurar.")
        if not isinstance(markers, dict) or len(markers) > 200:
            raise ValidationError("Limite de 200 posições.")
        clean = {}
        for key, value in markers.items():
            try:
                valid = (
                    isinstance(key, str)
                    and 0 < len(key) <= 80
                    and isinstance(value, dict)
                    and all(
                        math.isfinite(float(value[c])) and 0 <= float(value[c]) <= 1
                        for c in ("x", "y")
                    )
                )
            except (KeyError, TypeError, ValueError, OverflowError):
                valid = False
            if not valid:
                raise ValidationError("Coordenadas devem estar entre 0 e 1.")
            clean[key] = {coordinate: float(value[coordinate]) for coordinate in ("x", "y")}
        return clean

    def register_template_images(self, guild_id, template_id, images):
        if not str(guild_id).isdigit() or not str(template_id).isdigit():
            raise ValidationError("Template inválido.")
        if not isinstance(images, list) or not 1 <= len(images) <= 50:
            raise ValidationError("Escolha de 1 a 50 fotos de referência.")
        clean = []
        for item in images:
            if not isinstance(item, dict):
                raise ValidationError("Foto de referência inválida.")
            key, label, squad = item.get("key"), item.get("label"), item.get("squad")
            if (
                not isinstance(key, str)
                or not 0 < len(key) <= 100
                or not isinstance(label, str)
                or not 0 < len(label) <= 120
                or (squad is not None and (not isinstance(squad, str) or not 0 < len(squad) <= 40))
            ):
                raise ValidationError("Nome da foto ou equipe inválido.")
            markers = self._validate_image(item.get("asset"), item.get("markers", {}))
            clean.append(
                {k: item.get(k) for k in ("key", "label", "squad", "asset")} | {"markers": markers}
            )
        if len({item["key"] for item in clean}) != len(clean):
            raise ValidationError("Foto duplicada no template.")
        path = self._path(f"catalogs/{guild_id}/{template_id}.json")
        data = json.dumps(clean, sort_keys=True, ensure_ascii=False).encode()
        if path.is_file() and path.read_bytes() == data:
            return
        self._atomic(
            path,
            data,
        )

    def list_template_images(self, guild_id, template_id, squad_code=None):
        if not str(guild_id).isdigit() or not str(template_id).isdigit():
            raise ValidationError("Template inválido.")
        path = self._path(f"catalogs/{guild_id}/{template_id}.json")
        if not path.is_file():
            return []
        try:
            images = json.loads(path.read_text("utf-8"))
            if not isinstance(images, list) or len(images) > 50:
                raise ValueError
            for item in images:
                if not isinstance(item, dict) or not isinstance(item["label"], str):
                    raise ValueError
                item["markers"] = self._validate_image(item["asset"], item["markers"])
        except (KeyError, TypeError, ValueError, OSError) as exc:
            raise ValidationError(
                "Fotos indisponíveis; peça ao administrador para revisar o template."
            ) from exc
        return [item for item in images if squad_code is None or item.get("squad") == squad_code]

    def render_inv(self, projection):
        # Deliberately allowlist fields; never include internal audit/evidence URLs or whole DB rows.
        visible = {
            "guild_id": int(projection["guild_id"]),
            "id": int(projection["id"]),
            "title": str(projection["title"])[:160],
            "entries": [
                {
                    k: str(x.get(k) or "")[:120]
                    for k in (
                        "position_key",
                        "name",
                        "squad",
                        "squad_name",
                        "role",
                        "frequency",
                        "status",
                    )
                }
                for x in projection.get("entries", [])[:100]
            ],
        }
        config_path = self._path(
            f"templates/{visible['guild_id']}/{int(projection['template_id'])}.json"
        )
        config = json.loads(config_path.read_text("utf-8")) if config_path.is_file() else None
        photos = self.list_template_images(visible["guild_id"], projection["template_id"])
        squads = {entry["squad"] for entry in visible["entries"] if entry["squad"]}
        chosen = []
        for photo in photos:
            # One genuine overview per visible squad, never map another team's names to it.
            if (
                photo["squad"]
                and (not squads or photo["squad"] in squads)
                and not any(p["squad"] == photo["squad"] for p in chosen)
            ):
                chosen.append(photo)
        if photos and config:
            selected = next(
                (photo for photo in photos if photo["asset"] == config.get("asset")), None
            )
            if selected and selected["squad"] is None:
                chosen.insert(0, selected)
            elif selected and (not squads or selected["squad"] in squads):
                chosen = [
                    selected if photo["squad"] == selected["squad"] else photo for photo in chosen
                ]
        if not photos and config:
            config["markers"] = self._validate_image(config.get("asset"), config.get("markers", {}))
            chosen = [config | {"label": "Referência aprovada", "squad": None}]
        fallback = not chosen
        key = hashlib.sha256(
            json.dumps(visible, sort_keys=True).encode()
            + b"".join(self._path(photo["asset"]).read_bytes() for photo in chosen)
            + json.dumps(chosen, sort_keys=True).encode()
            + b"catalog-render-v2"
        ).hexdigest()
        path = self._path(f"cache/{visible['guild_id']}/{visible['id']}/{key}.png")
        if path.is_file():
            return RenderArtifact(path, key, fallback, True)
        canvas = Image.new(
            "RGB",
            (1280, max(720, 120 + 25 * len(visible["entries"]), 100 + len(chosen) * 430)),
            "#091315",
        )
        draw = ImageDraw.Draw(canvas)
        draw.text((25, 20), "CHOQUE | CENTRAL DE INVASOES", fill="#88ce60")
        draw.text((25, 45), visible["title"], fill="white")
        if not fallback:
            for index, reference in enumerate(chosen):
                top = 85 + index * 430
                draw.text((20, top), reference["label"] + " | área de referência", fill="#88ce60")
                with Image.open(self._path(reference["asset"])) as photo:
                    fitted = ImageOps.contain(photo, (760, 390))
                    canvas.paste(fitted, (20, top + 25))
                for entry in visible["entries"]:
                    if reference["squad"] and entry["squad"] != reference["squad"]:
                        continue
                    point = reference.get("markers", {}).get(entry["position_key"])
                    if point:
                        x = 20 + int(point["x"] * fitted.width)
                        y = top + 25 + int(point["y"] * fitted.height)
                        draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill="#88ce60")
                        draw.text((min(x + 8, 650), y), entry["name"][:20], fill="white")
        else:
            draw.text(
                (25, 75), "SEM FOTO/POSICOES APROVADAS - nenhum mapa foi inventado.", fill="#ffc75a"
            )
        origin = 800 if not fallback else 25
        for index, entry in enumerate(visible["entries"]):
            draw.text(
                (origin, 110 + index * 25),
                f"{entry['squad_name'] or entry['squad']} {entry['name'][:20]} | {entry['role'][:22]} | {entry['frequency']}",
                fill="white",
            )
        stream = io.BytesIO()
        canvas.save(stream, format="PNG")
        self._atomic(path, stream.getvalue())
        return RenderArtifact(path, key, fallback, False)
