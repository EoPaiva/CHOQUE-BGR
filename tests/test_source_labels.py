from choque.source_labels import source_label


def test_discord_role_change_source_is_human_readable():
    assert source_label("DISCORD_ROLE_CHANGE") == "Alteração direta de cargo no Discord"


def test_unknown_source_is_preserved_for_audit_traceability():
    assert source_label("LEGACY_IMPORT") == "LEGACY_IMPORT"


def test_empty_source_has_safe_fallback():
    assert source_label(None) == "Não informada"
