"""Publish the explicit starter weekly course grid to the fixed Discord surfaces."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from choque.config import AppConfig  # noqa: E402
from scripts.migrate_rec_choque import DiscordRest  # noqa: E402

SCHEDULE_CHANNEL = 1543694594443714610
SCHEDULE_MESSAGE = 1543694598386483434
INSTRUCTOR_CHANNEL = 1543694595819311234
INSTRUCTOR_MESSAGE = 1543694605139050498

SCHEDULE = """**CRONOGRAMA SEMANAL DE CURSOS**
Semana: 31/08/2026 → 06/09/2026

**SEGUNDA-FEIRA**
Regras Gerais — 20:00
Instrutor: Soares
Auxiliar: Miguel
🟡 AGUARDANDO CONFIRMAÇÃO

Abordagem — 22:00
Instrutor: Arthur
Auxiliar: Miguel
🟡 AGUARDANDO CONFIRMAÇÃO

**TERÇA-FEIRA**
Drop — 16:00
Instrutor: Aizen
Auxiliar: Samuel
🟡 AGUARDANDO CONFIRMAÇÃO

Modulação — 21:00
Instrutor: Samuel
Auxiliar: Arthur
🟡 AGUARDANDO CONFIRMAÇÃO

**QUARTA-FEIRA**
Posicionamento — 20:00
Instrutor: Aizen
Auxiliar: Samuel
🟡 AGUARDANDO CONFIRMAÇÃO

**QUINTA-FEIRA**
Corporativo — 20:00
Instrutor: Soares
Auxiliar: Samuel
🟡 AGUARDANDO CONFIRMAÇÃO

**SÁBADO**
Abordagem — 20:00
Instrutor: Garcia
Auxiliar: Miguel
🟡 AGUARDANDO CONFIRMAÇÃO

Aéreo — 21:30
Instrutor: Dantas
Auxiliar: Garcia
🟡 AGUARDANDO CONFIRMAÇÃO

Diego permanece como **instrutor reserva**, sem escala fixa."""

INSTRUCTOR = """**GESTÃO DE CURSOS — PAINEL DOS INSTRUTORES**
Semana: 31/08/2026 → 06/09/2026

Grade inicial carregada do Prompt Master. Todos os horários estão aguardando confirmação do instrutor e auxiliar pelos controles da Central.

Segunda 20:00 — Regras Gerais — Soares / Miguel
Segunda 22:00 — Abordagem — Arthur / Miguel
Terça 16:00 — Drop — Aizen / Samuel
Terça 21:00 — Modulação — Samuel / Arthur
Quarta 20:00 — Posicionamento — Aizen / Samuel
Quinta 20:00 — Corporativo — Soares / Samuel
Sábado 20:00 — Abordagem — Garcia / Miguel
Sábado 21:30 — Aéreo — Dantas / Garcia

Reserva: Diego (escala 12/36; cursos compatíveis aparecerão para assumir)."""

async def main() -> None:
    api = DiscordRest(AppConfig.load().token)
    try:
        for channel, message, title, description, components in (
            (SCHEDULE_CHANNEL, SCHEDULE_MESSAGE, "Cronograma de Cursos", SCHEDULE, []),
            (INSTRUCTOR_CHANNEL, INSTRUCTOR_MESSAGE, "Central do Instrutor", INSTRUCTOR, [{"type":1,"components":[
                {"type":2,"style":1,"label":"Gerenciar Curso","custom_id":"course.central.manage"},
                {"type":2,"style":3,"label":"Abrir Curso Extra","custom_id":"course.central.extra"},
                {"type":2,"style":2,"label":"Cursos para Assumir","custom_id":"course.central.assume"},
                {"type":2,"style":2,"label":"Minha Disponibilidade","custom_id":"course.central.availability"},
                {"type":2,"style":2,"label":"Histórico","custom_id":"course.central.history"},
            ]}]),
        ):
            await api.request("PATCH", f"/channels/{channel}/messages/{message}", payload={"embeds":[{"title":title,"description":description}],"components":components,"allowed_mentions":{"parse":[]}})
        print("COURSE_SCHEDULE_PUBLISHED")
    finally:
        await api.close()
if __name__ == "__main__":
    asyncio.run(main())
