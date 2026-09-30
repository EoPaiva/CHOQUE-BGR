"""Bounded, deterministic behavioral signals for Account Shield and Raid Shield.

The engine performs no Discord or database I/O. Callers supply UTC epoch seconds
and decide what (if any) moderation action follows an assessment. Only bounded,
expiring fingerprints and metadata are retained; assessments contain no raw
content or clickable URLs.
"""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from urllib.parse import urlsplit

_URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>]+")
_SPACE_RE = re.compile(r"\s+")
_MENTION_RE = re.compile(r"<@!?\d+>|<@&\d+>")


@dataclass(frozen=True, slots=True)
class ShieldConfig:
    message_window_seconds: float = 90.0
    raid_message_window_seconds: float = 90.0
    join_window_seconds: float = 60.0
    young_account_seconds: float = 7 * 24 * 60 * 60
    similarity_threshold: float = 0.82
    mass_mention_count: int = 5
    message_min_similar: int = 3
    message_min_channels: int = 2
    message_strong_similar: int = 5
    message_strong_channels: int = 3
    raid_min_joins: int = 5
    raid_min_young: int = 3
    raid_large_joins: int = 10
    raid_message_min_users: int = 3
    raid_message_min_channels: int = 2
    score_threshold: int = 70
    max_guilds: int = 64
    max_users_per_guild: int = 256
    max_messages_per_user: int = 8
    max_joins_per_guild: int = 64
    max_raid_messages_per_guild: int = 128
    max_normalized_chars: int = 512

    def __post_init__(self) -> None:
        if (
            self.message_window_seconds <= 0
            or self.raid_message_window_seconds <= 0
            or self.join_window_seconds <= 0
            or self.young_account_seconds <= 0
            or not 0 < self.similarity_threshold <= 1
            or min(
                self.mass_mention_count,
                self.message_min_similar,
                self.message_min_channels,
                self.message_strong_similar,
                self.message_strong_channels,
                self.raid_min_joins,
                self.raid_min_young,
                self.raid_large_joins,
                self.raid_message_min_users,
                self.raid_message_min_channels,
                self.score_threshold,
                self.max_guilds,
                self.max_users_per_guild,
                self.max_messages_per_user,
                self.max_joins_per_guild,
                self.max_raid_messages_per_guild,
                self.max_normalized_chars,
            )
            <= 0
        ):
            raise ValueError("shield limits and windows must be positive")
        if self.score_threshold > 100 or self.message_min_similar < 2 or self.raid_min_joins < 2:
            raise ValueError("shield thresholds are outside safe bounds")
        if self.message_min_channels < 2 or self.message_strong_channels < 2:
            raise ValueError("message detection must span at least two channels")
        if self.raid_message_min_users < 3 or self.raid_message_min_channels < 2:
            raise ValueError("coordinated spam needs three users and two channels")


@dataclass(frozen=True, slots=True)
class MessageObservation:
    guild_id: int
    user_id: int
    channel_id: int
    message_id: int
    timestamp: float
    content: str
    mention_count: int = 0
    attachment_count: int = 0
    recurrence_grace: bool = False


@dataclass(frozen=True, slots=True)
class MessageAssessment:
    score: int
    signals: tuple[str, ...]
    high_confidence: bool
    normalized_sha256: str
    neutralized_domains: tuple[str, ...]
    similar_message_count: int
    distinct_channel_count: int
    recent_copies: tuple[tuple[int, int], ...]  # (channel_id, message_id)
    recurrence_grace_applied: bool


@dataclass(frozen=True, slots=True)
class JoinObservation:
    guild_id: int
    user_id: int
    timestamp: float
    account_created_at: float | None = None


@dataclass(frozen=True, slots=True)
class RaidAssessment:
    score: int
    signals: tuple[str, ...]
    raid_detected: bool
    unique_joins: int
    young_account_joins: int


@dataclass(frozen=True, slots=True)
class RaidMessageAssessment:
    score: int
    signals: tuple[str, ...]
    raid_detected: bool
    normalized_sha256: str
    neutralized_domains: tuple[str, ...]
    similar_message_count: int
    distinct_user_count: int
    distinct_channel_count: int
    recent_copies: tuple[tuple[int, int, int], ...]  # (user_id, channel_id, message_id)


@dataclass(frozen=True, slots=True)
class MessageReference:
    channel_id: int
    message_id: int
    timestamp: float
    normalized_sha256: str


@dataclass(slots=True)
class _RecentMessage:
    channel_id: int
    message_id: int
    timestamp: float
    digest: str
    fingerprints: frozenset[int]
    has_url: bool
    has_attachment: bool
    mass_mentions: bool


@dataclass(slots=True)
class _RaidMessage:
    user_id: int
    channel_id: int
    message_id: int
    timestamp: float
    digest: str
    fingerprints: frozenset[int]
    has_url: bool
    has_attachment: bool
    mass_mentions: bool


@dataclass(slots=True)
class _GuildState:
    users: OrderedDict[int, deque[_RecentMessage]] = field(default_factory=OrderedDict)
    joins: deque[tuple[float, int, bool]] = field(default_factory=deque)
    raid_messages: deque[_RaidMessage] = field(default_factory=deque)
    latest_timestamp: float = 0.0


def _validate_time(timestamp: float) -> None:
    if not math.isfinite(timestamp) or timestamp < 0:
        raise ValueError("timestamp must be a finite, nonnegative UTC epoch second")


def _normalize_content(content: str, limit: int) -> tuple[str, tuple[str, ...]]:
    domains: set[str] = set()

    def replace_url(match: re.Match[str]) -> str:
        raw = match.group().rstrip(".,!?;:)]}")
        try:
            parsed = urlsplit(
                raw if raw.lower().startswith(("http://", "https://")) else f"https://{raw}"
            )
            hostname = (parsed.hostname or "").lower().rstrip(".")
        except ValueError:
            hostname = ""
        try:
            hostname = hostname.encode("idna").decode("ascii")
        except UnicodeError:
            hostname = ""
        if hostname and re.fullmatch(r"[a-z0-9.:-]{1,253}", hostname):
            # Bracketed dots make domains safe in evidence and incident views.
            domains.add(hostname.replace(".", "[.]").replace(":", "[:]"))
        # Keeping the host in the ephemeral normalization distinguishes
        # unrelated URL-only messages; only its digest/shingles are retained.
        return f" [url:{hostname or 'unknown'}] "

    # Discord message bodies are short; cap unexpected caller input before
    # normalization so regex work and temporary domain collection stay bounded.
    normalized = unicodedata.normalize("NFKC", content[: max(2048, limit * 4)]).casefold()
    normalized = _URL_RE.sub(replace_url, normalized)
    normalized = _MENTION_RE.sub(" [mention] ", normalized)
    normalized = _SPACE_RE.sub(" ", normalized).strip()[:limit]
    return normalized, tuple(sorted(domains))


def _fingerprints(normalized: str) -> frozenset[int]:
    """Irreversible character shingles retain near-copy matching without text."""
    return frozenset(
        int.from_bytes(
            hashlib.blake2b(normalized[index : index + 3].encode(), digest_size=8).digest()
        )
        for index in range(max(0, len(normalized) - 2))
    )


def signature_for(content: str, *, max_normalized_chars: int = 512) -> str:
    """Return the same content signature used by assessments for history checks."""
    if max_normalized_chars <= 0:
        raise ValueError("max_normalized_chars must be positive")
    normalized, _ = _normalize_content(content, max_normalized_chars)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest() if normalized else ""


class ShieldEngine:
    """Stateful per-guild detector with explicit limits and no external effects.

    Calls for a given guild should arrive in nondecreasing timestamp order. A
    late event is assessed but cannot extend an older sample's TTL.
    """

    def __init__(self, config: ShieldConfig | None = None) -> None:
        self.config = config or ShieldConfig()
        self._guilds: OrderedDict[int, _GuildState] = OrderedDict()

    def signature_for(self, content: str) -> str:
        return signature_for(content, max_normalized_chars=self.config.max_normalized_chars)

    def clear_raid_observations(self, guild_id: int) -> None:
        """Forget the burst that an administrator explicitly stopped."""
        state = self._guilds.get(guild_id)
        if state is not None:
            state.joins.clear()
            state.raid_messages.clear()

    def _guild(self, guild_id: int) -> _GuildState:
        state = self._guilds.setdefault(guild_id, _GuildState())
        self._guilds.move_to_end(guild_id)
        while len(self._guilds) > self.config.max_guilds:
            self._guilds.popitem(last=False)
        return state

    def _prune(self, state: _GuildState, timestamp: float) -> None:
        state.latest_timestamp = max(state.latest_timestamp, timestamp)
        message_cutoff = state.latest_timestamp - self.config.message_window_seconds
        for user_id, messages in tuple(state.users.items()):
            retained = deque(item for item in messages if item.timestamp >= message_cutoff)
            if retained:
                state.users[user_id] = retained
            else:
                del state.users[user_id]
        join_cutoff = state.latest_timestamp - self.config.join_window_seconds
        state.joins = deque(item for item in state.joins if item[0] >= join_cutoff)
        raid_cutoff = state.latest_timestamp - self.config.raid_message_window_seconds
        state.raid_messages = deque(
            item for item in state.raid_messages if item.timestamp >= raid_cutoff
        )

    def recent_messages(
        self, guild_id: int, user_id: int, *, timestamp: float | None = None
    ) -> tuple[MessageReference, ...]:
        """Return bounded cleanup references for a user, without message text.

        Pass the current epoch second to enforce expiration even if no new
        observation has arrived since the last message.
        """
        state = self._guilds.get(guild_id)
        if state is None:
            return ()
        if timestamp is not None:
            _validate_time(timestamp)
            self._prune(state, timestamp)
        return tuple(
            MessageReference(item.channel_id, item.message_id, item.timestamp, item.digest)
            for item in state.users.get(user_id, ())
        )

    def evaluate_message(self, observation: MessageObservation) -> MessageAssessment:
        _validate_time(observation.timestamp)
        if observation.mention_count < 0 or observation.attachment_count < 0:
            raise ValueError("mention and attachment counts cannot be negative")
        state = self._guild(observation.guild_id)
        self._prune(state, observation.timestamp)
        normalized, domains = _normalize_content(
            observation.content, self.config.max_normalized_chars
        )
        digest = self.signature_for(observation.content)
        fingerprints = _fingerprints(normalized) if len(normalized) >= 8 else frozenset()
        messages = state.users.setdefault(observation.user_id, deque())
        state.users.move_to_end(observation.user_id)
        # Gateway retries must not count as separate copies.
        in_window = (
            observation.timestamp >= state.latest_timestamp - self.config.message_window_seconds
        )
        if in_window and not any(item.message_id == observation.message_id for item in messages):
            messages.append(
                _RecentMessage(
                    channel_id=observation.channel_id,
                    message_id=observation.message_id,
                    timestamp=observation.timestamp,
                    digest=digest,
                    fingerprints=fingerprints,
                    has_url="[url:" in normalized,
                    has_attachment=observation.attachment_count > 0,
                    mass_mentions=observation.mention_count >= self.config.mass_mention_count,
                )
            )
        while len(messages) > self.config.max_messages_per_user:
            messages.popleft()
        while len(state.users) > self.config.max_users_per_guild:
            state.users.popitem(last=False)

        # Empty or near-empty content has too little identity to establish copies.
        similar = [
            item
            for item in messages
            if in_window
            and fingerprints
            and item.fingerprints
            and (
                item.digest == digest
                or 2
                * len(item.fingerprints & fingerprints)
                / (len(item.fingerprints) + len(fingerprints))
                >= self.config.similarity_threshold
            )
        ]
        copies = tuple((item.channel_id, item.message_id) for item in similar)
        channel_count = len({item.channel_id for item in similar})
        link_copies = sum(item.has_url for item in similar)
        attachment_copies = sum(item.has_attachment for item in similar)
        mention_copies = sum(item.mass_mentions for item in similar)
        signals: list[str] = []
        score = 0
        if len(similar) >= self.config.message_min_similar:
            signals.append("similar_repetition")
            score += 25
        if channel_count >= self.config.message_min_channels and len(similar) >= 2:
            signals.append("cross_channel")
            score += 25
        if len(similar) >= self.config.message_min_similar:
            signals.append("message_burst")
            score += 20
        if link_copies >= 2:
            signals.append("repeated_links")
            score += 20
        if attachment_copies >= 2:
            signals.append("repeated_attachments")
            score += 20
        if mention_copies >= 2:
            signals.append("repeated_mass_mentions")
            score += 20
        repeated_payload = max(link_copies, attachment_copies, mention_copies) >= 2
        strong_pattern = (
            len(similar) >= self.config.message_strong_similar
            and channel_count >= self.config.message_strong_channels
        )
        normal_pattern = (
            len(similar) >= self.config.message_min_similar
            and channel_count >= self.config.message_min_channels
            and (repeated_payload or strong_pattern)
        )
        # A recent prior incident lowers only the repetition count, never the
        # need for another channel and a repeated suspicious payload.
        recurrence_pattern = (
            observation.recurrence_grace
            and len(similar) >= 2
            and channel_count >= self.config.message_min_channels
            and repeated_payload
        )
        if recurrence_pattern:
            signals.append("recurrence_grace")
            score += 25
        high_confidence = (
            normal_pattern or recurrence_pattern
        ) and score >= self.config.score_threshold
        return MessageAssessment(
            score=min(score, 100),
            signals=tuple(signals),
            high_confidence=high_confidence,
            normalized_sha256=digest,
            neutralized_domains=domains,
            similar_message_count=len(similar),
            distinct_channel_count=channel_count,
            recent_copies=copies,
            recurrence_grace_applied=observation.recurrence_grace,
        )

    def evaluate_raid_message(self, observation: MessageObservation) -> RaidMessageAssessment:
        """Assess coordinated spam across distinct users in one guild.

        A raid requires similar content from at least three users across at
        least two channels, plus a suspicious payload repeated by distinct
        users. This detector has its own bounded TTL buffer, independent of
        the Account Shield's per-user history.
        """
        _validate_time(observation.timestamp)
        if observation.mention_count < 0 or observation.attachment_count < 0:
            raise ValueError("mention and attachment counts cannot be negative")
        state = self._guild(observation.guild_id)
        self._prune(state, observation.timestamp)
        normalized, domains = _normalize_content(
            observation.content, self.config.max_normalized_chars
        )
        digest = self.signature_for(observation.content)
        fingerprints = _fingerprints(normalized) if len(normalized) >= 8 else frozenset()
        in_window = (
            observation.timestamp
            >= state.latest_timestamp - self.config.raid_message_window_seconds
        )
        if in_window and not any(
            item.message_id == observation.message_id for item in state.raid_messages
        ):
            state.raid_messages.append(
                _RaidMessage(
                    user_id=observation.user_id,
                    channel_id=observation.channel_id,
                    message_id=observation.message_id,
                    timestamp=observation.timestamp,
                    digest=digest,
                    fingerprints=fingerprints,
                    has_url="[url:" in normalized,
                    has_attachment=observation.attachment_count > 0,
                    mass_mentions=observation.mention_count >= self.config.mass_mention_count,
                )
            )
        while len(state.raid_messages) > self.config.max_raid_messages_per_guild:
            state.raid_messages.popleft()

        similar = [
            item
            for item in state.raid_messages
            if in_window
            and fingerprints
            and item.fingerprints
            and (
                item.digest == digest
                or 2
                * len(item.fingerprints & fingerprints)
                / (len(item.fingerprints) + len(fingerprints))
                >= self.config.similarity_threshold
            )
        ]
        user_count = len({item.user_id for item in similar})
        channel_count = len({item.channel_id for item in similar})
        link_users = {item.user_id for item in similar if item.has_url}
        attachment_users = {item.user_id for item in similar if item.has_attachment}
        mention_users = {item.user_id for item in similar if item.mass_mentions}
        signals: list[str] = []
        score = 0
        if user_count >= self.config.raid_message_min_users:
            signals.append("coordinated_users")
            score += 35
        if channel_count >= self.config.raid_message_min_channels:
            signals.append("cross_channel")
            score += 25
        if len(link_users) >= 2:
            signals.append("coordinated_links")
            score += 25
        if len(attachment_users) >= 2:
            signals.append("coordinated_attachments")
            score += 25
        if len(mention_users) >= 2:
            signals.append("coordinated_mass_mentions")
            score += 25
        repeated_payload = max(len(link_users), len(attachment_users), len(mention_users)) >= 2
        return RaidMessageAssessment(
            score=min(score, 100),
            signals=tuple(signals),
            raid_detected=(
                user_count >= self.config.raid_message_min_users
                and channel_count >= self.config.raid_message_min_channels
                and repeated_payload
                and score >= self.config.score_threshold
            ),
            normalized_sha256=digest,
            neutralized_domains=domains,
            similar_message_count=len(similar),
            distinct_user_count=user_count,
            distinct_channel_count=channel_count,
            recent_copies=tuple(
                (item.user_id, item.channel_id, item.message_id) for item in similar
            ),
        )

    def evaluate_join(self, observation: JoinObservation) -> RaidAssessment:
        _validate_time(observation.timestamp)
        if observation.account_created_at is not None:
            _validate_time(observation.account_created_at)
        state = self._guild(observation.guild_id)
        self._prune(state, observation.timestamp)
        in_window = (
            observation.timestamp >= state.latest_timestamp - self.config.join_window_seconds
        )
        if in_window and not any(user_id == observation.user_id for _, user_id, _ in state.joins):
            age = (
                observation.timestamp - observation.account_created_at
                if observation.account_created_at is not None
                else -1
            )
            state.joins.append(
                (
                    observation.timestamp,
                    observation.user_id,
                    0 <= age <= self.config.young_account_seconds,
                )
            )
        while len(state.joins) > self.config.max_joins_per_guild:
            state.joins.popleft()
        unique_joins = len(state.joins)
        young_joins = sum(young for _, _, young in state.joins)
        signals: list[str] = []
        score = 0
        if unique_joins >= self.config.raid_min_joins:
            signals.append("join_burst")
            score += 35
        if young_joins >= self.config.raid_min_young:
            signals.append("young_account_cluster")
            score += 40
        if (
            unique_joins >= self.config.raid_large_joins
            and young_joins >= self.config.raid_min_young
        ):
            signals.append("large_join_burst")
            score += 20
        return RaidAssessment(
            score=min(score, 100),
            signals=tuple(signals),
            raid_detected=(
                unique_joins >= self.config.raid_min_joins
                and young_joins >= self.config.raid_min_young
                and score >= self.config.score_threshold
            ),
            unique_joins=unique_joins,
            young_account_joins=young_joins,
        )
