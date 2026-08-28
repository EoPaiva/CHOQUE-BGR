from __future__ import annotations

from typing import Any

BOT_SIGNAL_MAX_AGE_MS = 120_000


def request_health(snapshot: dict[str, Any], observed_at: int) -> dict[str, object]:
    """Evidence for this request, not a claim of global uptime or DB write health."""
    bot = next(
        (row for row in snapshot.get("components", []) if row["component_key"] == "BOT_GATEWAY"),
        {},
    )
    signal_at = int(bot.get("last_signal_at") or 0)
    initialized_at = int(bot.get("created_at") or 0)
    measured = signal_at > initialized_at
    fresh = measured and 0 <= observed_at - signal_at <= BOT_SIGNAL_MAX_AGE_MS
    return {
        "observed_at": observed_at,
        "components": [
            {
                "key": "BOT",
                "label": "Bot / Gateway",
                "state": str(bot.get("detected_state") or "UNKNOWN") if fresh else "UNKNOWN",
                "observed_at": signal_at if measured else None,
                "source": "Monitor do bot (sinal válido por 120 s)",
                "detail": "Último estado detectado, sem ajuste manual."
                if fresh
                else "Sem sinal recente confirmado; não implica indisponibilidade.",
            },
            {
                "key": "DB",
                "label": "Banco de dados",
                "state": "OPERACIONAL",
                "observed_at": observed_at,
                "source": "Leituras do dashboard",
                "detail": "Consultas concluídas nesta requisição; escrita e backups não avaliados.",
            },
            {
                "key": "API",
                "label": "API",
                "state": "OPERACIONAL",
                "observed_at": observed_at,
                "source": "GET /v1/dashboard",
                "detail": "Resposta autenticada nesta requisição; não mede disponibilidade histórica.",
            },
        ],
    }
