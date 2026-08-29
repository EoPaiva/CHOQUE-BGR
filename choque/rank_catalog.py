"""Canonical military-rank names and nickname prefixes."""

import re
import unicodedata

SMALL_CAPS_TRANSLATION = {
    **str.maketrans(
        "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘꞯʀꜱᴛᴜᴠᴡxʏᴢ",
        "abcdefghijklmnopqrstuvwxyz",
    ),
    ord("ғ"): "f",
}

MILITARY_RANK_PREFIXES = {
    "recruta": "[REC]",
    "soldado": "[SD]",
    "cabo": "[CB]",
    "3 sargento": "[3SGT]",
    "2 sargento": "[2SGT]",
    "1 sargento": "[1SGT]",
    "sargento": "[SGT]",
    "sub tenente": "[ST]",
    "cadete": "[CAD]",
    "aspirante": "[ASP]",
    "2 tenente": "[2TEN]",
    "1 tenente": "[1TEN]",
    "tenente": "[TEN]",
    "capitao": "[CAP]",
    "major": "[MAJ]",
    "tenente coronel": "[TC]",
    "coronel": "[CEL]",
    "sub comandante": "[SCMD]",
    "comandante": "[CMD]",
    "comandante geral": "[CMDG]",
}

# Exact aliases used by Discord servers. No fuzzy matching is performed, so
# functional roles such as "Recrutador" cannot be mistaken for a rank.
MILITARY_RANK_ALIASES = {
    "3 sgt": "3 sargento", "2 sgt": "2 sargento", "1 sgt": "1 sargento",
    "3 sgto": "3 sargento", "2 sgto": "2 sargento", "1 sgto": "1 sargento",
    "3 sarg": "3 sargento", "2 sarg": "2 sargento", "1 sarg": "1 sargento",
    "subtenente": "sub tenente", "subcomandante": "sub comandante",
    "comandantegeral": "comandante geral", "tenentecoronel": "tenente coronel",
    "rec": "recruta", "sd": "soldado", "cb": "cabo", "sgt": "sargento",
    "st": "sub tenente", "cad": "cadete", "asp": "aspirante",
    "2 ten": "2 tenente", "1 ten": "1 tenente", "2ten": "2 tenente",
    "1ten": "1 tenente", "ten": "tenente", "cap": "capitao", "maj": "major",
    "tc": "tenente coronel", "cel": "coronel", "scmd": "sub comandante",
    "cmd": "comandante", "cmdg": "comandante geral",
}

# Group roles are not ranks and must never enter career ordering. They can,
# however, provide a visible prefix when a member has no individual rank yet.
FUNCTIONAL_NICKNAME_PREFIXES = {
    "praca": "[PR]",
    "pracas": "[PR]",
    "praca graduado": "[PG]",
    "praca graduados": "[PG]",
    "pracas graduado": "[PG]",
    "pracas graduados": "[PG]",
    "oficial": "[OF]",
    "oficiais": "[OF]",
}

FUNCTIONAL_NICKNAME_PREFIX_PRIORITIES = {
    "praca": 100,
    "pracas": 100,
    "praca graduado": 200,
    "praca graduados": 200,
    "pracas graduado": 200,
    "pracas graduados": 200,
    "oficial": 300,
    "oficiais": 300,
}


def normalize_rank_name(name: str) -> str:
    """Normalize human, accented and Discord small-caps rank labels."""

    normalized = name.casefold().translate(SMALL_CAPS_TRANSLATION)
    normalized = unicodedata.normalize("NFKD", normalized)
    normalized = "".join(
        character for character in normalized if not unicodedata.combining(character)
    )
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized)
    normalized = re.sub(r"\b(\d+)o\b", r"\1", normalized)
    return " ".join(normalized.split())


def rank_prefix_for_name(name: str) -> str | None:
    """Return the canonical nickname prefix for an exact rank label/alias."""

    normalized = normalize_rank_name(name)
    if not normalized:
        return None
    canonical = MILITARY_RANK_ALIASES.get(normalized, normalized)
    if canonical in MILITARY_RANK_PREFIXES:
        return MILITARY_RANK_PREFIXES[canonical]
    compact = normalized.replace(" ", "")
    canonical = MILITARY_RANK_ALIASES.get(compact, compact)
    return MILITARY_RANK_PREFIXES.get(canonical)


def functional_nickname_prefix_for_name(name: str) -> str | None:
    """Return a prefix for a non-rank grouping role, if explicitly known."""

    normalized = normalize_rank_name(name)
    if not normalized:
        return None
    return FUNCTIONAL_NICKNAME_PREFIXES.get(normalized)


def functional_nickname_prefix_priority_for_name(name: str) -> int:
    """Return deterministic precedence among overlapping grouping roles."""

    return FUNCTIONAL_NICKNAME_PREFIX_PRIORITIES.get(normalize_rank_name(name), 0)
