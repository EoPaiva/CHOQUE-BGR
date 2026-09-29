from __future__ import annotations

from choque.shield_engine import (
    JoinObservation,
    MessageObservation,
    ShieldConfig,
    ShieldEngine,
    signature_for,
)


def message(
    message_id: int,
    *,
    channel_id: int = 10,
    timestamp: float | None = None,
    content: str = "Join our server at https://example.com/invite?secret=123",
    mention_count: int = 0,
    attachment_count: int = 0,
    guild_id: int = 1,
    user_id: int = 2,
    recurrence_grace: bool = False,
) -> MessageObservation:
    return MessageObservation(
        guild_id=guild_id,
        user_id=user_id,
        channel_id=channel_id,
        message_id=message_id,
        timestamp=float(message_id if timestamp is None else timestamp),
        content=content,
        mention_count=mention_count,
        attachment_count=attachment_count,
        recurrence_grace=recurrence_grace,
    )


def test_one_link_and_fast_chat_do_not_trigger() -> None:
    engine = ShieldEngine()
    first = engine.evaluate_message(message(1))
    assert not first.high_confidence
    assert first.normalized_sha256
    assert first.neutralized_domains == ("example[.]com",)
    assert first.normalized_sha256 == signature_for(message(1).content)
    assert first.normalized_sha256 == engine.signature_for(message(1).content)
    assert "https://" not in repr(first)
    for index in range(2, 8):
        result = engine.evaluate_message(
            message(index, content=f"Ordinary conversation message number {index}")
        )
    assert not result.high_confidence
    assert "cross_channel" not in result.signals


def test_repeated_link_across_channels_is_high_confidence_and_cleanup_is_bounded() -> None:
    engine = ShieldEngine()
    engine.evaluate_message(message(1, channel_id=10))
    engine.evaluate_message(message(2, channel_id=11))
    result = engine.evaluate_message(message(3, channel_id=12))
    assert result.high_confidence
    assert result.score >= 70
    assert {"similar_repetition", "cross_channel", "repeated_links"} <= set(result.signals)
    assert result.recent_copies == ((10, 1), (11, 2), (12, 3))
    assert tuple(ref.message_id for ref in engine.recent_messages(1, 2, timestamp=3)) == (1, 2, 3)
    assert "invite?secret" not in repr(engine._guilds)


def test_near_duplicate_with_attachments_or_mass_mentions() -> None:
    engine = ShieldEngine()
    body = "A limited offer for every member in this server tonight"
    engine.evaluate_message(message(1, content=body, attachment_count=1))
    engine.evaluate_message(message(2, content=body + "!", channel_id=11, attachment_count=1))
    result = engine.evaluate_message(message(3, content=body, channel_id=12, attachment_count=1))
    assert result.high_confidence
    assert "repeated_attachments" in result.signals

    engine = ShieldEngine()
    for index in range(1, 4):
        result = engine.evaluate_message(
            message(index, content=body, channel_id=index, mention_count=5)
        )
    assert result.high_confidence
    assert "repeated_mass_mentions" in result.signals


def test_url_only_spam_requires_same_domain_and_multiple_channels() -> None:
    engine = ShieldEngine()
    for index in range(1, 4):
        result = engine.evaluate_message(
            message(index, channel_id=index, content=f"https://example.com/path/{index}")
        )
    assert result.high_confidence
    assert result.neutralized_domains == ("example[.]com",)

    engine = ShieldEngine()
    for index, domain in enumerate(("alpha.example", "bravo.test", "charlie.invalid"), 1):
        result = engine.evaluate_message(
            message(index, channel_id=index, content=f"https://{domain}/path")
        )
    assert not result.high_confidence


def test_recurrence_grace_requires_two_cross_channel_payload_copies() -> None:
    engine = ShieldEngine()
    first = engine.evaluate_message(message(1, recurrence_grace=True))
    assert not first.high_confidence
    second = engine.evaluate_message(message(2, channel_id=11, recurrence_grace=True))
    assert second.high_confidence
    assert second.recurrence_grace_applied

    engine = ShieldEngine()
    engine.evaluate_message(message(1, recurrence_grace=True))
    same_channel = engine.evaluate_message(message(2, recurrence_grace=True))
    assert not same_channel.high_confidence


def test_idempotence_ttl_guild_isolation_and_memory_caps() -> None:
    engine = ShieldEngine(
        ShieldConfig(max_guilds=2, max_users_per_guild=2, max_messages_per_user=2)
    )
    engine.evaluate_message(message(1, timestamp=100))
    retry = engine.evaluate_message(message(1, timestamp=100))
    assert retry.similar_message_count == 1
    engine.evaluate_message(message(2, timestamp=101))
    engine.evaluate_message(message(3, timestamp=102))
    assert tuple(ref.message_id for ref in engine.recent_messages(1, 2, timestamp=102)) == (2, 3)
    engine.evaluate_message(message(4, timestamp=103, user_id=3))
    engine.evaluate_message(message(5, timestamp=104, user_id=4))
    assert engine.recent_messages(1, 2) == ()
    engine.evaluate_message(message(6, timestamp=105, guild_id=2))
    engine.evaluate_message(message(7, timestamp=106, guild_id=3))
    assert engine.recent_messages(1, 4) == ()
    assert len(engine._guilds) == 2
    assert engine.recent_messages(3, 2, timestamp=200) == ()


def test_raid_requires_burst_and_young_accounts_and_deduplicates_joins() -> None:
    engine = ShieldEngine()
    for user_id in range(1, 5):
        result = engine.evaluate_join(
            JoinObservation(1, user_id, 1_000_000 + user_id, 1_000_000 if user_id <= 3 else 1)
        )
    assert not result.raid_detected
    result = engine.evaluate_join(JoinObservation(1, 5, 1_000_005, 1))
    assert result.raid_detected
    assert result.unique_joins == 5
    assert result.young_account_joins == 3
    retry = engine.evaluate_join(JoinObservation(1, 5, 1_000_005, 1))
    assert retry.unique_joins == 5
    assert not engine.evaluate_join(JoinObservation(2, 99, 1_000_005, 1_000_005)).raid_detected
    expired = engine.evaluate_join(JoinObservation(1, 6, 1_000_100, 1_000_100))
    assert not expired.raid_detected
    assert expired.unique_joins == 1


def test_old_account_burst_alone_and_unknown_ages_do_not_trigger_raid() -> None:
    engine = ShieldEngine()
    for user_id in range(1, 11):
        result = engine.evaluate_join(JoinObservation(1, user_id, 1_000 + user_id, None))
    assert result.unique_joins == 10
    assert not result.raid_detected


def test_join_and_message_references_expire() -> None:
    engine = ShieldEngine()
    engine.evaluate_message(message(1, timestamp=100))
    assert engine.recent_messages(1, 2, timestamp=191) == ()
    assert not engine.evaluate_message(message(2, timestamp=192, channel_id=11)).high_confidence


def test_late_events_cannot_resurrect_expired_samples() -> None:
    engine = ShieldEngine()
    engine.evaluate_message(message(1, timestamp=100))
    engine.evaluate_message(message(2, timestamp=200))
    late = engine.evaluate_message(message(3, timestamp=101, channel_id=11))
    assert not late.high_confidence
    assert tuple(ref.message_id for ref in engine.recent_messages(1, 2, timestamp=200)) == (2,)
    engine.evaluate_join(JoinObservation(1, 10, 200, 200))
    late_join = engine.evaluate_join(JoinObservation(1, 11, 100, 100))
    assert late_join.unique_joins == 1


def test_malformed_url_does_not_crash_or_expose_clickable_domain() -> None:
    result = ShieldEngine().evaluate_message(message(1, content="Look at https://["))
    assert not result.high_confidence
    assert result.neutralized_domains == ()


def test_configurable_thresholds_control_detection() -> None:
    config = ShieldConfig(
        message_min_similar=4,
        raid_min_joins=6,
        raid_min_young=4,
        score_threshold=75,
    )
    engine = ShieldEngine(config)
    for index in range(1, 4):
        result = engine.evaluate_message(message(index, channel_id=index))
    assert not result.high_confidence
    result = engine.evaluate_message(message(4, channel_id=4))
    assert result.high_confidence
    for index in range(1, 6):
        raid = engine.evaluate_join(JoinObservation(1, index, 1_000_000 + index, 1_000_000))
    assert not raid.raid_detected
    raid = engine.evaluate_join(JoinObservation(1, 6, 1_000_006, 1_000_000))
    assert raid.raid_detected


def test_raid_messages_require_multiple_accounts_channels_and_suspicious_payload() -> None:
    engine = ShieldEngine()
    first = engine.evaluate_raid_message(message(1, user_id=101, channel_id=10))
    second = engine.evaluate_raid_message(message(2, user_id=102, channel_id=11))
    assert not first.raid_detected and not second.raid_detected
    third = engine.evaluate_raid_message(message(3, user_id=103, channel_id=10))
    assert third.raid_detected
    assert third.distinct_user_count == 3
    assert third.distinct_channel_count == 2
    assert third.recent_copies == ((101, 10, 1), (102, 11, 2), (103, 10, 3))
    assert third.neutralized_domains == ("example[.]com",)
    assert "https://" not in repr(third)

    same_user = ShieldEngine()
    for index in range(1, 6):
        result = same_user.evaluate_raid_message(message(index, user_id=101, channel_id=index))
    assert not result.raid_detected

    benign = ShieldEngine()
    for index in range(1, 5):
        result = benign.evaluate_raid_message(
            message(
                index,
                user_id=100 + index,
                channel_id=index % 2 + 10,
                content="A reunião começa hoje às vinte horas",
            )
        )
    assert not result.raid_detected


def test_raid_message_buffer_expires_and_deduplicates() -> None:
    engine = ShieldEngine(
        ShieldConfig(raid_message_window_seconds=5, max_raid_messages_per_guild=3)
    )
    engine.evaluate_raid_message(message(1, timestamp=100, user_id=101))
    retry = engine.evaluate_raid_message(message(1, timestamp=100, user_id=101))
    assert retry.similar_message_count == 1
    engine.evaluate_raid_message(message(2, timestamp=101, user_id=102, channel_id=11))
    expired = engine.evaluate_raid_message(message(3, timestamp=107, user_id=103, channel_id=10))
    assert not expired.raid_detected
    assert expired.similar_message_count == 1


def test_manual_raid_stop_forgets_prior_burst() -> None:
    engine = ShieldEngine()
    engine.evaluate_raid_message(message(1, user_id=101, channel_id=10))
    engine.evaluate_raid_message(message(2, user_id=102, channel_id=11))
    engine.evaluate_join(JoinObservation(1, 101, 100, 1))
    engine.clear_raid_observations(1)
    next_message = engine.evaluate_raid_message(
        message(3, user_id=103, channel_id=10, timestamp=102)
    )
    next_join = engine.evaluate_join(JoinObservation(1, 102, 101, 1))
    assert not next_message.raid_detected
    assert next_message.distinct_user_count == 1
    assert next_join.unique_joins == 1
