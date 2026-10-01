"""Local deterministic visuals. Only caller-approved projections reach the renderer."""

from __future__ import annotations

import hashlib
import io
import json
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
        asset = self._path(asset_path)
        if not asset.is_file() or not asset_path.startswith("assets/"):
            raise ValidationError("Importe uma imagem real antes de configurar.")
        if len(markers) > 200:
            raise ValidationError("Limite de 200 posições.")
        for key, value in markers.items():
            if (
                not isinstance(value, dict)
                or not 0 <= float(value["x"]) <= 1
                or not 0 <= float(value["y"]) <= 1
                or len(key) > 80
            ):
                raise ValidationError("Coordenadas devem estar entre 0 e 1.")
        self._atomic(
            self._path(f"templates/{guild_id}/{template_key}.json"),
            json.dumps({"asset": asset_path, "markers": markers}, sort_keys=True).encode(),
        )

    def render_inv(self, projection):
        # Deliberately allowlist fields; never include internal audit/evidence URLs or whole DB rows.
        visible = {
            "guild_id": int(projection["guild_id"]),
            "id": int(projection["id"]),
            "title": str(projection["title"])[:160],
            "entries": [
                {
                    k: str(x.get(k) or "")[:120]
                    for k in ("position_key", "name", "squad", "role", "frequency", "status")
                }
                for x in projection.get("entries", [])[:100]
            ],
        }
        config_path = self._path(
            f"templates/{visible['guild_id']}/{int(projection['template_id'])}.json"
        )
        config = json.loads(config_path.read_text("utf-8")) if config_path.is_file() else None
        asset = self._path(config["asset"]) if config else None
        fallback = not asset or not asset.is_file()
        key = hashlib.sha256(
            json.dumps(visible, sort_keys=True).encode()
            + (asset.read_bytes() if not fallback else b"fallback-v1")
            + json.dumps(config or {}, sort_keys=True).encode()
        ).hexdigest()
        path = self._path(f"cache/{visible['guild_id']}/{visible['id']}/{key}.png")
        if path.is_file():
            return RenderArtifact(path, key, fallback, True)
        canvas = Image.new("RGB", (1280, max(720, 120 + 25 * len(visible["entries"]))), "#091315")
        draw = ImageDraw.Draw(canvas)
        draw.text((25, 20), "CHOQUE | CENTRAL DE INVASOES", fill="#88ce60")
        draw.text((25, 45), visible["title"], fill="white")
        if not fallback:
            with Image.open(asset) as photo:
                fitted = ImageOps.contain(photo, (760, canvas.height - 100))
                canvas.paste(fitted, (20, 85))
                for entry in visible["entries"]:
                    point = config.get("markers", {}).get(entry["position_key"])
                    if point:
                        x = 20 + int(point["x"] * fitted.width)
                        y = 85 + int(point["y"] * fitted.height)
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
                f"{entry['squad']} {entry['name'][:20]} | {entry['role'][:22]} | {entry['frequency']}",
                fill="white",
            )
        stream = io.BytesIO()
        canvas.save(stream, format="PNG")
        self._atomic(path, stream.getvalue())
        return RenderArtifact(path, key, fallback, False)
