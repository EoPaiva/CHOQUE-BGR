"""Human-readable labels for technical event sources."""

SOURCE_LABELS = {
    "DISCORD_ROLE_CHANGE": "Alteração direta de cargo no Discord",
    "DISCORD_NICKNAME_CHANGE": "Alteração de apelido no Discord",
    "DISCORD_MEMBER_UPDATE": "Atualização recebida do Discord",
    "STARTUP_RECONCILIATION": "Reconciliação ao iniciar o bot",
    "MANUAL_RECONCILIATION": "Reconciliação manual",
    "FORMAL_CAREER_ACTION": "Movimentação formal de carreira",
}


def source_label(source: object) -> str:
    """Render a source safely while preserving unknown legacy values."""

    value = str(source or "").strip()
    return SOURCE_LABELS.get(value, value or "Não informada")
