import ast
import textwrap

import pytest

from scripts.admin_centers_release import changes, fingerprint, nodes, patch_source


def payload(old, new):
    result = changes(old, new)
    for entry in result:
        entry["source"] = textwrap.dedent(entry["source"])
    return {"changes": result, "imports": []}


def test_nested_overlay_keeps_unrelated_runtime_drift_and_decorators():
    old = "class Example:\n    @staticmethod\n    def changed():\n        return 1\n    def preserved(self):\n        return 'base'\n"
    new = old.replace("return 1", "return 2")
    actual = old.replace("return 'base'", "return 'runtime'")
    output = patch_source(actual.encode(), payload(old, new)).decode()
    tree = nodes(ast.parse(output))["Example"]
    methods = nodes(tree)
    assert fingerprint(methods["changed"]) == fingerprint(
        nodes(nodes(ast.parse(new))["Example"])["changed"]
    )
    assert "return 'runtime'" in output
    assert methods["changed"].decorator_list
    assert patch_source(output.encode(), payload(old, new)).decode() == output


def test_target_drift_is_rejected_before_install():
    old = "def f():\n    return 1\n"
    new = old.replace("1", "2")
    with pytest.raises(RuntimeError, match="drift"):
        patch_source(old.replace("1", "3").encode(), payload(old, new))


def test_added_symbol_and_import_do_not_replace_existing_runtime_symbols():
    old = "import os\ndef f():\n    return 1\n"
    new = old + "def extra():\n    return 2\n"
    patch = payload(old, new)
    patch["imports"] = ["import json"]
    output = patch_source(old.encode(), patch).decode()
    assert {"f", "extra"} <= nodes(ast.parse(output)).keys()
    assert "import json" in output
    assert patch_source(output.encode(), patch).decode() == output
    with pytest.raises(RuntimeError, match="Unexpected existing symbol"):
        patch_source((old + "def extra():\n    return 9\n").encode(), patch)


def test_nested_overlay_keeps_multiline_sql_literals_and_is_idempotent():
    old = (
        'class Example:\n    def query(self):\n        return """\n        SELECT 1\n        """\n'
    )
    new = old.replace("SELECT 1", "SELECT 2")
    p = payload(old, new)
    first = patch_source(old.encode(), p)
    actual = nodes(nodes(ast.parse(first.decode()))["Example"])["query"]
    expected = nodes(nodes(ast.parse(new))["Example"])["query"]
    assert fingerprint(actual) == fingerprint(expected)
    assert patch_source(first, p) == first


def test_additive_migration_preserves_known_omitted_93_without_running_it():
    before = "MIGRATIONS = ((92, MIGRATION_092),(93,MIGRATION_093),(94,MIGRATION_094),(101,MIGRATION_101))\n"
    raw = before.replace("(93,MIGRATION_093),", "")
    p = {
        "imports": ["from .admin_center_schema import MIGRATION_103"],
        "changes": [
            {
                "path": "MIGRATIONS",
                "operation": "append_migration_103",
                "catalog_before": [
                    [92, "MIGRATION_092"],
                    [93, "MIGRATION_093"],
                    [94, "MIGRATION_094"],
                    [101, "MIGRATION_101"],
                ],
            }
        ],
    }
    output = patch_source(("import os\n" + raw).encode(), p).decode()
    n = nodes(ast.parse(output))["MIGRATIONS"]
    assert [e.elts[0].value for e in n.value.elts] == [92, 94, 101, 103]
    with pytest.raises(RuntimeError, match="Unrecognized migration catalog"):
        patch_source(("import os\n" + raw.replace("101", "102")).encode(), p)


def test_only_reviewed_concrete_runtime_preimage_is_accepted():
    old = "def f():\n    return 1\n"
    runtime = old.replace("return 1", "return 3")
    new = old.replace("return 1", "return 4")
    p = payload(old, new)
    p["changes"][0]["before_alternatives"] = [fingerprint(ast.parse(runtime).body[0])]
    assert b"return 4" in patch_source(runtime.encode(), p)
    with pytest.raises(RuntimeError, match="drift"):
        patch_source(runtime.replace("3", "5").encode(), p)


def test_cli_resolves_stage_before_rehearsal_changes_working_directory(tmp_path, monkeypatch):
    from scripts import admin_centers_release as module

    captured = []
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(module, "prepare", lambda root, stage: captured.append((root, stage)))
    monkeypatch.setattr("sys.argv", ["release.py", "prepare", "--stage", "relative-stage"])
    module.main()
    assert captured == [(tmp_path, (tmp_path / "relative-stage").resolve())]
