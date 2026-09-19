from __future__ import annotations

from dataclasses import dataclass

HIGH_COMMAND_BYPASS_ROLE_ID = 1146632112787693670


@dataclass(frozen=True, slots=True)
class ProgressionDefinition:
    from_rank: str
    to_rank: str
    total_hours: int
    tenure_hours: int
    required_course_role_id: int
    automatic_enabled: bool = True


# Canonical enlisted progression.  Hours and tenure intentionally preserve the
# historical rules; only the course requirement is added here.
DEFAULT_PROGRESSION: tuple[ProgressionDefinition, ...] = (
    ProgressionDefinition("RECRUTA", "SOLDADO", 8, 0, 1543832446938652714),
    ProgressionDefinition("SOLDADO", "CABO", 16, 4, 1543832429473833011),
    ProgressionDefinition("CABO", "3º SARGENTO", 26, 6, 1543832442081640448),
    ProgressionDefinition("3º SARGENTO", "2º SARGENTO", 38, 8, 1543832439384834048),
    ProgressionDefinition("2º SARGENTO", "1º SARGENTO", 52, 10, 1543832436121804831),
    ProgressionDefinition("1º SARGENTO", "SUBTENENTE", 66, 10, 1543832432770420807),
    ProgressionDefinition("SUBTENENTE", "CADETE", 80, 12, 1543832444371869837),
)
