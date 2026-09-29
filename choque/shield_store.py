"""Durable, metadata-only state for CHOQUE Security.

Discord effects belong to the caller and must happen outside these transactions.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import aiosqlite

from .database import Database
from .errors import ConflictError, NotFoundError, ValidationError
from .time_utils import utc_now_ms

_TOKEN = re.compile(r"^[A-Za-z][A-Za-z0-9_:-]{0,63}$")
_DOMAIN = re.compile(r"^(?=.{1,253}$)[a-z0-9-]+(?:(?:\.|\[\.\])[a-z0-9-]+)*$")
_SIGNATURE = re.compile(r"^[a-fA-F0-9]{32,128}$")
_SEVERITIES = {"HIGH": 1, "CRITICAL": 2}
_DELETE_STATUSES = frozenset({"PENDING", "DELETED", "FAILED", "SKIPPED"})
_CONTAINMENT_STATUSES = frozenset({"PENDING", "APPLIED", "PARTIAL", "FAILED", "RELEASED"})


def _positive(value: int, label: str, *, allow_zero: bool = False) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < (0 if allow_zero else 1):
        raise ValidationError(f"{label} inválido")
    return value


def _token(value: str, label: str) -> str:
    if not isinstance(value, str) or not _TOKEN.fullmatch(value):
        raise ValidationError(f"{label} inválido")
    return value


def _fingerprint(value: Mapping[str, Any]) -> str:
    """Only compact scalar signal descriptors may be persisted, never content/URLs."""
    if not isinstance(value, Mapping) or len(value) > 20:
        raise ValidationError("Fingerprint inválido")
    clean: dict[str, str | int | bool | None] = {}
    for key, item in value.items():
        _token(key, "Chave do fingerprint")
        if isinstance(item, str):
            if len(item) > 128 or any(
                mark in item.lower() for mark in ("http", "/", "\\", "?", "@", " ", "\n")
            ):
                raise ValidationError("Fingerprint contém conteúdo não permitido")
        elif item is not None and not isinstance(item, int | bool):
            raise ValidationError("Valor do fingerprint inválido")
        clean[key] = item
    return json.dumps(clean, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _signals(values: Sequence[str]) -> str:
    if isinstance(values, str | bytes) or len(values) > 32:
        raise ValidationError("Sinais inválidos")
    return json.dumps(sorted({_token(value, "Sinal") for value in values}), separators=(",", ":"))


class ShieldStore:
    def __init__(self, database: Database, *, clock: Callable[[], int] = utc_now_ms) -> None:
        self.database = database
        self.clock = clock

    async def open_incident(
        self,
        guild_id: int,
        user_id: int,
        *,
        kind: str = "ACCOUNT",
        severity: str,
        score: int,
        signals: Sequence[str],
        fingerprint: Mapping[str, Any],
    ) -> aiosqlite.Row:
        _positive(guild_id, "Guild")
        _positive(user_id, "Usuário", allow_zero=kind == "RAID")
        if kind not in {"ACCOUNT", "RAID"} or severity not in _SEVERITIES:
            raise ValidationError("Tipo ou gravidade inválidos")
        _positive(score, "Pontuação", allow_zero=True)
        now = self.clock()
        async with self.database.transaction() as connection:
            await connection.execute(
                """INSERT INTO shield_incidents(
                    guild_id,user_id,kind,severity,status,score,signals_json,
                    fingerprint_json,created_at,updated_at
                ) VALUES (?,?,?,?,'OPEN',?,?,?,?,?)
                ON CONFLICT DO NOTHING""",
                (
                    guild_id,
                    user_id,
                    kind,
                    severity,
                    score,
                    _signals(signals),
                    _fingerprint(fingerprint),
                    now,
                    now,
                ),
            )
            row = await self._one(
                connection,
                """SELECT * FROM shield_incidents
                WHERE guild_id=? AND user_id=? AND kind=? AND status='OPEN'""",
                (guild_id, user_id, kind),
            )
            assert row is not None
            return row

    async def strengthen_incident(
        self,
        incident_id: int,
        *,
        severity: str,
        score: int,
        signals: Sequence[str],
        fingerprint: Mapping[str, Any],
    ) -> bool:
        """Raise an open incident's risk; replaying the same observation is inert."""
        _positive(incident_id, "Incidente")
        if severity not in _SEVERITIES:
            raise ValidationError("Gravidade inválida")
        _positive(score, "Pontuação", allow_zero=True)
        signals_json, fingerprint_json = _signals(signals), _fingerprint(fingerprint)
        async with self.database.transaction() as connection:
            row = await self._one(
                connection, "SELECT * FROM shield_incidents WHERE id=?", (incident_id,)
            )
            if row is None:
                raise NotFoundError("Incidente não encontrado")
            if row["status"] != "OPEN":
                return False
            merged_signals = json.dumps(
                sorted(set(json.loads(row["signals_json"])) | set(json.loads(signals_json))),
                separators=(",", ":"),
            )
            new_severity = max((row["severity"], severity), key=_SEVERITIES.__getitem__)
            new_score = max(row["score"], score)
            if (new_severity, new_score, merged_signals, fingerprint_json) == (
                row["severity"],
                row["score"],
                row["signals_json"],
                row["fingerprint_json"],
            ):
                return False
            await connection.execute(
                """UPDATE shield_incidents SET severity=?,score=?,signals_json=?,
                   fingerprint_json=?,updated_at=? WHERE id=? AND status='OPEN'""",
                (
                    new_severity,
                    new_score,
                    merged_signals,
                    fingerprint_json,
                    self.clock(),
                    incident_id,
                ),
            )
            return True

    async def get_incident(self, incident_id: int) -> aiosqlite.Row | None:
        return await self.database.fetchone(
            "SELECT * FROM shield_incidents WHERE id=?", (incident_id,)
        )

    async def set_incident_card(
        self,
        incident_id: int,
        *,
        channel_id: int,
        message_id: int,
        thread_id: int | None = None,
    ) -> bool:
        """Persist the private review card after Discord creates it."""
        _positive(incident_id, "Incidente")
        _positive(channel_id, "Canal")
        _positive(message_id, "Mensagem")
        if thread_id is not None:
            _positive(thread_id, "Tópico")
        async with self.database.transaction() as connection:
            cursor = await connection.execute(
                """UPDATE shield_incidents SET card_channel_id=?,card_message_id=?,
                    thread_id=COALESCE(?,thread_id),updated_at=?
                WHERE id=? AND (card_channel_id IS NOT ? OR card_message_id IS NOT ?
                    OR (? IS NOT NULL AND thread_id IS NOT ?))""",
                (
                    channel_id,
                    message_id,
                    thread_id,
                    self.clock(),
                    incident_id,
                    channel_id,
                    message_id,
                    thread_id,
                    thread_id,
                ),
            )
            return cursor.rowcount > 0

    async def set_thread_id(self, incident_id: int, thread_id: int) -> bool:
        _positive(incident_id, "Incidente")
        _positive(thread_id, "Tópico")
        async with self.database.transaction() as connection:
            cursor = await connection.execute(
                """UPDATE shield_incidents SET thread_id=?,updated_at=?
                WHERE id=? AND thread_id IS NOT ?""",
                (thread_id, self.clock(), incident_id, thread_id),
            )
            return cursor.rowcount > 0

    async def set_containment_status(self, incident_id: int, status: str) -> bool:
        _positive(incident_id, "Incidente")
        if status not in _CONTAINMENT_STATUSES:
            raise ValidationError("Estado da contenção inválido")
        async with self.database.transaction() as connection:
            cursor = await connection.execute(
                """UPDATE shield_incidents SET containment_status=?,updated_at=?
                WHERE id=? AND containment_status<>?
                  AND containment_status<>'RELEASED'
                  AND (?<>'PENDING' OR containment_status='PENDING')""",
                (status, self.clock(), incident_id, status, status),
            )
            return cursor.rowcount > 0

    async def list_open_incidents(self, guild_id: int, *, limit: int = 100) -> list[aiosqlite.Row]:
        _positive(guild_id, "Guild")
        _positive(limit, "Limite")
        return await self.database.fetchall(
            """SELECT * FROM shield_incidents WHERE guild_id=? AND status='OPEN'
            ORDER BY created_at DESC,id DESC LIMIT ?""",
            (guild_id, min(limit, 500)),
        )

    async def add_evidence(
        self,
        incident_id: int,
        *,
        user_id: int | None = None,
        message_id: int,
        channel_id: int,
        signature: str,
        domains: Sequence[str],
        mention_count: int,
        attachment_count: int,
        reason: str,
        observed_at: int | None = None,
    ) -> bool:
        _positive(incident_id, "Incidente")
        if user_id is not None:
            _positive(user_id, "Usuário")
        _positive(message_id, "Mensagem")
        _positive(channel_id, "Canal")
        _positive(mention_count, "Menções", allow_zero=True)
        _positive(attachment_count, "Anexos", allow_zero=True)
        if not isinstance(signature, str) or not _SIGNATURE.fullmatch(signature):
            raise ValidationError("Assinatura inválida")
        _token(reason, "Motivo")
        if isinstance(domains, str | bytes) or len(domains) > 20:
            raise ValidationError("Domínios inválidos")
        clean_domains = set()
        for domain in domains:
            if not isinstance(domain, str) or not _DOMAIN.fullmatch(domain.lower()):
                raise ValidationError("Domínio inválido")
            # Keep domain indicators useful to reviewers but never clickable.
            clean_domains.add(domain.lower().replace("[.]", ".").replace(".", "[.]"))
        timestamp = self.clock() if observed_at is None else _positive(observed_at, "Data")
        async with self.database.transaction() as connection:
            incident = await self._one(
                connection, "SELECT status FROM shield_incidents WHERE id=?", (incident_id,)
            )
            if incident is None:
                raise NotFoundError("Incidente não encontrado")
            if incident["status"] != "OPEN":
                return False
            cursor = await connection.execute(
                """INSERT INTO shield_evidence(
                    incident_id,user_id,message_id,channel_id,observed_at,signature,domains_json,
                    mention_count,attachment_count,reason
                ) VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(incident_id,message_id) DO NOTHING""",
                (
                    incident_id,
                    user_id,
                    message_id,
                    channel_id,
                    timestamp,
                    signature.lower(),
                    json.dumps(sorted(clean_domains), separators=(",", ":")),
                    mention_count,
                    attachment_count,
                    reason,
                ),
            )
            if cursor.rowcount == 0:
                return False
            await connection.execute(
                """UPDATE shield_incidents SET
                    message_count=(SELECT COUNT(*) FROM shield_evidence WHERE incident_id=?),
                    channel_count=(SELECT COUNT(DISTINCT channel_id) FROM shield_evidence WHERE incident_id=?),
                    updated_at=? WHERE id=?""",
                (incident_id, incident_id, self.clock(), incident_id),
            )
            return True

    async def list_evidence(self, incident_id: int, *, limit: int = 100) -> list[aiosqlite.Row]:
        _positive(incident_id, "Incidente")
        _positive(limit, "Limite")
        return await self.database.fetchall(
            """SELECT * FROM shield_evidence WHERE incident_id=?
            ORDER BY observed_at DESC,id DESC LIMIT ?""",
            (incident_id, min(limit, 500)),
        )

    async def set_evidence_delete_status(self, evidence_id: int, status: str) -> bool:
        _positive(evidence_id, "Evidência")
        if status not in _DELETE_STATUSES - {"PENDING"}:
            raise ValidationError("Estado de exclusão inválido")
        async with self.database.transaction() as connection:
            row = await self._one(
                connection,
                "SELECT incident_id,delete_status FROM shield_evidence WHERE id=?",
                (evidence_id,),
            )
            if row is None:
                raise NotFoundError("Evidência não encontrada")
            if row["delete_status"] == status or row["delete_status"] == "DELETED":
                return False
            await connection.execute(
                "UPDATE shield_evidence SET delete_status=? WHERE id=?", (status, evidence_id)
            )
            await connection.execute(
                """UPDATE shield_incidents SET
                    removed_count=(SELECT COUNT(*) FROM shield_evidence
                                   WHERE incident_id=? AND delete_status='DELETED'),
                    updated_at=? WHERE id=?""",
                (row["incident_id"], self.clock(), row["incident_id"]),
            )
            return True

    async def resolve_incident(self, incident_id: int, *, actor_id: int, resolution: str) -> bool:
        _positive(incident_id, "Incidente")
        _positive(actor_id, "Ator")
        _token(resolution, "Resolução")
        async with self.database.transaction() as connection:
            cursor = await connection.execute(
                """UPDATE shield_incidents SET status='RESOLVED',resolved_at=?,
                resolved_by=?,resolution=?,updated_at=? WHERE id=? AND status='OPEN'""",
                (self.clock(), actor_id, resolution, self.clock(), incident_id),
            )
            return cursor.rowcount > 0

    async def activate_quarantine(
        self,
        guild_id: int,
        user_id: int,
        *,
        incident_id: int,
        observation_until: int | None = None,
        timeout_until: int | None = None,
        role_id: int | None = None,
    ) -> bool:
        _positive(guild_id, "Guild")
        _positive(user_id, "Usuário")
        _positive(incident_id, "Incidente")
        for value, label in (
            (observation_until, "Observação"),
            (timeout_until, "Timeout"),
            (role_id, "Cargo"),
        ):
            if value is not None:
                _positive(value, label)
        async with self.database.transaction() as connection:
            incident = await self._one(
                connection,
                "SELECT guild_id,user_id,status FROM shield_incidents WHERE id=?",
                (incident_id,),
            )
            if (
                incident is None
                or incident["guild_id"] != guild_id
                or incident["user_id"] != user_id
            ):
                raise ValidationError("Incidente não pertence a esta conta")
            if incident["status"] != "OPEN":
                raise ConflictError("Incidente já resolvido")
            row = await self._one(
                connection,
                "SELECT * FROM shield_quarantines WHERE guild_id=? AND user_id=?",
                (guild_id, user_id),
            )
            if row is not None and row["released_at"] is None:
                if row["incident_id"] != incident_id:
                    raise ConflictError("Conta já contida por outro incidente")
                return False
            now = self.clock()
            await connection.execute(
                """INSERT INTO shield_quarantines(
                    guild_id,user_id,incident_id,created_at,released_at,released_by,
                    observation_until,timeout_until,role_id
                ) VALUES (?,?,?,?,NULL,NULL,?,?,?)
                ON CONFLICT(guild_id,user_id) DO UPDATE SET
                    incident_id=excluded.incident_id,created_at=excluded.created_at,
                    released_at=NULL,released_by=NULL,
                    observation_until=excluded.observation_until,
                    timeout_until=excluded.timeout_until,role_id=excluded.role_id""",
                (guild_id, user_id, incident_id, now, observation_until, timeout_until, role_id),
            )
            return True

    async def release_quarantine(
        self,
        guild_id: int,
        user_id: int,
        *,
        incident_id: int,
        actor_id: int,
    ) -> bool:
        _positive(actor_id, "Ator")
        async with self.database.transaction() as connection:
            cursor = await connection.execute(
                """UPDATE shield_quarantines SET released_at=?,released_by=?
                WHERE guild_id=? AND user_id=? AND incident_id=? AND released_at IS NULL""",
                (self.clock(), actor_id, guild_id, user_id, incident_id),
            )
            return cursor.rowcount > 0

    async def get_quarantine(self, guild_id: int, user_id: int) -> aiosqlite.Row | None:
        return await self.database.fetchone(
            "SELECT * FROM shield_quarantines WHERE guild_id=? AND user_id=?", (guild_id, user_id)
        )

    async def list_active_quarantines(self, guild_id: int) -> list[aiosqlite.Row]:
        return await self.database.fetchall(
            """SELECT * FROM shield_quarantines WHERE guild_id=? AND released_at IS NULL
            ORDER BY created_at,user_id""",
            (guild_id,),
        )

    async def activate_raid(
        self,
        guild_id: int,
        *,
        expires_at: int,
        actor_id: int | None,
        reason: str,
    ) -> bool:
        _positive(guild_id, "Guild")
        _positive(expires_at, "Expiração")
        if actor_id is not None:
            _positive(actor_id, "Ator")
        _token(reason, "Motivo")
        now = self.clock()
        if expires_at <= now:
            raise ValidationError("Expiração deve ser futura")
        async with self.database.transaction() as connection:
            row = await self._one(
                connection, "SELECT * FROM shield_raid_state WHERE guild_id=?", (guild_id,)
            )
            if row is not None and row["active"] and row["expires_at"] >= expires_at:
                return False
            if row is not None and row["active"]:
                await connection.execute(
                    "UPDATE shield_raid_state SET expires_at=? WHERE guild_id=?",
                    (expires_at, guild_id),
                )
            else:
                await connection.execute(
                    """INSERT INTO shield_raid_state(
                        guild_id,active,activated_at,expires_at,activated_by,reason
                    ) VALUES (?,1,?,?,?,?) ON CONFLICT(guild_id) DO UPDATE SET
                    active=1,activated_at=excluded.activated_at,
                    expires_at=excluded.expires_at,activated_by=excluded.activated_by,
                    reason=excluded.reason""",
                    (guild_id, now, expires_at, actor_id, reason),
                )
            return True

    async def deactivate_raid(self, guild_id: int) -> bool:
        async with self.database.transaction() as connection:
            cursor = await connection.execute(
                "UPDATE shield_raid_state SET active=0 WHERE guild_id=? AND active=1",
                (guild_id,),
            )
            return cursor.rowcount > 0

    async def get_raid_state(self, guild_id: int) -> aiosqlite.Row | None:
        return await self.database.fetchone(
            "SELECT * FROM shield_raid_state WHERE guild_id=?", (guild_id,)
        )

    @staticmethod
    async def _one(
        connection: aiosqlite.Connection, sql: str, params: tuple
    ) -> aiosqlite.Row | None:
        async with connection.execute(sql, params) as cursor:
            return await cursor.fetchone()
