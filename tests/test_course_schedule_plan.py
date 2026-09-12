import pytest

from scripts.restyle_course_surfaces import main as restyle_main
from scripts.schedule_active_course_week import main as schedule_main


def test_legacy_fixed_staff_schedule_script_is_retired():
    with pytest.raises(SystemExit, match="assumir cada turma manualmente"):
        schedule_main()


def test_legacy_aggregate_panel_script_is_retired():
    with pytest.raises(SystemExit, match="mensagens individuais"):
        restyle_main()
