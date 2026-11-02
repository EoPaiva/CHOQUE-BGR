import importlib
from copy import deepcopy
from pathlib import Path

import pytest

from scripts import ranking_tag_release


def test_medal_installer_does_not_mutate_other_installer_on_import():
    targets = deepcopy(ranking_tag_release.TARGETS)
    rehearse = ranking_tag_release.rehearse
    module = importlib.import_module("scripts.activity_milestone_release")
    importlib.reload(module)
    assert ranking_tag_release.TARGETS == targets
    assert ranking_tag_release.rehearse is rehearse


@pytest.mark.parametrize("base", ["72d8097", "1640c4d"])
def test_medal_bundle_contains_only_scoped_source_and_code_artifacts(tmp_path, base):
    import json

    from scripts import activity_milestone_release as module

    module.build(Path(__file__).resolve().parents[1], tmp_path / "stage", base)
    payload = json.loads((tmp_path / "stage/payload.json").read_text(encoding="utf-8"))
    assert set(payload["targets"]) == {"cogs/activity_commands.py"}
    assert set(payload["targets"][module.TARGET]) == {"ActivityCommands", "MILESTONE_FOOTER"}
    assert {p.name for p in (tmp_path / "stage").iterdir()} == {
        "release.py",
        "payload.json",
        "_support.py",
    }
