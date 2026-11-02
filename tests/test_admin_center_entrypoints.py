from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from cogs.personnel_commands import PersonnelProcessesView


async def test_processes_menu_keeps_original_flows_and_exposes_both_centers():
    view = PersonnelProcessesView()
    labels = {item.label for item in view.children}
    assert {
        "Pendências",
        "Entregas",
        "Solicitações",
        "Treinamentos",
        "Atendimentos",
        "Voltar ao início",
    } <= labels
    assert len(view.children) <= 25
    assert all(sum(item.row == row for item in view.children) <= 5 for row in range(5))
    assert [len(row["components"]) for row in view.to_components()] == [2, 3, 1]


@pytest.mark.parametrize(
    "label,module_name,function_name",
    [
        ("Pendências", "cogs.pending_center", "open_pending_center"),
        ("Entregas", "cogs.delivery_center", "open_delivery_center"),
    ],
)
async def test_processes_shortcuts_open_button_based_center(
    monkeypatch, label, module_name, function_name
):
    import importlib

    module = importlib.import_module(module_name)
    callback = AsyncMock()
    monkeypatch.setattr(module, function_name, callback)
    view = PersonnelProcessesView()
    interaction = SimpleNamespace()
    await next(item for item in view.children if item.label == label).callback(interaction)
    callback.assert_awaited_once_with(interaction)
