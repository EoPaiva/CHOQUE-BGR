from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import cogs.financial_aid_commands as ui
from choque.config import Branding
from choque.errors import ConflictError, NotFoundError, PermissionDenied, ValidationError

from .conftest import DISCORD_ID, GUILD_ID


async def _project(finance, *, guild_id=GUILD_ID, **kwargs):
    return await finance.create_project(
        guild_id, actor_id=900, name="Meta de infraestrutura",
        description="Melhoria comunitária de infraestrutura", category="SISTEMA",
        target_amount="100,00", **kwargs,
    )


@pytest.mark.asyncio
async def test_project_planning_is_versioned_guild_scoped_and_clearable(service_bundle):
    finance = service_bundle["financial_aid"]
    project = await _project(finance)
    deadline = service_bundle["clock"]() + 86_400_000
    updated = await finance.update_project(
        GUILD_ID, project["id"], actor_id=900, expected_version=project["version"],
        responsible_id=DISCORD_ID, deadline_at=deadline, reason="Definido planejamento",
    )
    assert updated["responsible_id"] == DISCORD_ID
    assert updated["deadline_at"] == deadline
    with pytest.raises(ConflictError):
        await finance.update_project(
            GUILD_ID, project["id"], actor_id=900, expected_version=project["version"],
            responsible_id=DISCORD_ID, reason="Tela desatualizada",
        )
    with pytest.raises(NotFoundError):
        await finance.update_project(
            GUILD_ID + 1, project["id"], actor_id=900, expected_version=updated["version"],
            clear_deadline=True, reason="Outra corporação",
        )
    unchanged = await finance.update_project(
        GUILD_ID, project["id"], actor_id=900, expected_version=updated["version"],
        name="Meta revisada", reason="Revisão do nome",
    )
    assert unchanged["responsible_id"] == DISCORD_ID
    assert unchanged["deadline_at"] == deadline
    cleared = await finance.update_project(
        GUILD_ID, project["id"], actor_id=900, expected_version=unchanged["version"],
        clear_deadline=True, clear_responsible=True, reason="Replanejamento registrado",
    )
    assert cleared["responsible_id"] is None and cleared["deadline_at"] is None
    row = await service_bundle["database"].fetchone(
        "SELECT before_json, after_json FROM financial_audit_events "
        "WHERE project_id=? ORDER BY id DESC LIMIT 1", (project["id"],),
    )
    assert json.loads(row["before_json"])["responsible_id"] == DISCORD_ID
    assert json.loads(row["after_json"])["responsible_id"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", [{"responsible_id": 999}, {"deadline_at": -1},
                                    {"deadline_at": True}, {"responsible_id": True}])
async def test_project_planning_rejects_invalid_values_before_mutation(service_bundle, invalid):
    finance = service_bundle["financial_aid"]
    project = await _project(finance)
    with pytest.raises(ValidationError):
        await finance.update_project(
            GUILD_ID, project["id"], actor_id=900, expected_version=project["version"],
            reason="Planejamento inválido", **invalid,
        )
    current = await finance.project_snapshot(GUILD_ID, project["id"])
    assert current["version"] == project["version"]


@pytest.mark.asyncio
async def test_project_page_reaches_older_than_25_and_keeps_guild_filter(service_bundle):
    finance = service_bundle["financial_aid"]
    first = await _project(finance)
    for _ in range(26):
        await _project(finance)
    foreign = await _project(finance, guild_id=GUILD_ID + 1)
    recent = await finance.project_page(GUILD_ID, limit=26)
    older = await finance.project_page(GUILD_ID, limit=26, offset=25)
    assert len(recent) == 26 and len(older) == 2
    assert older[-1]["id"] == first["id"]
    assert foreign["id"] not in {row["id"] for row in recent + older}
    assert not ({row["id"] for row in recent[:25]} & {row["id"] for row in older})


@pytest.mark.asyncio
async def test_project_timeline_is_allowlisted_and_guild_scoped(service_bundle):
    finance = service_bundle["financial_aid"]
    project = await _project(finance, notes="NOTA RESTRITA")
    await finance.update_project(
        GUILD_ID, project["id"], actor_id=900, expected_version=project["version"],
        status="SUSPENSA", reason="JUSTIFICATIVA ADMINISTRATIVA",
    )
    async with service_bundle["database"].transaction() as connection:
        await finance._audit_event(
            connection, guild_id=GUILD_ID, event_type="FINANCIAL_CONTRIBUTION_CONFIRMED",
            actor_id=987, project_id=project["id"], target_member_id=None,
            after={"private": "COMPROVANTE PRIVADO"}, reason="IDENTIDADE ANÔNIMA",
        )
    public = await finance.project_timeline(GUILD_ID, project["id"])
    assert len(public) == 2
    assert public[0]["status"] == "SUSPENSA"
    assert set(public[0]) == {"id", "event_type", "occurred_at", "status"}
    text = json.dumps(public)
    assert all(private not in text for private in ["NOTA RESTRITA", "JUSTIFICATIVA", "PRIVADO", "ANÔNIMA"])
    admin = await finance.project_timeline(GUILD_ID, project["id"], include_admin=True)
    assert admin[0]["reason"] == "JUSTIFICATIVA ADMINISTRATIVA"
    assert admin[0]["actor_id"] == 900
    assert not await finance.project_timeline(GUILD_ID, project["id"], offset=2)
    with pytest.raises(NotFoundError):
        await finance.project_timeline(GUILD_ID + 1, project["id"])


@pytest.mark.asyncio
async def test_automatic_completion_and_reopening_have_idempotent_safe_timeline(service_bundle):
    finance = service_bundle["financial_aid"]
    project = await _project(finance)
    contribution = await finance.declare_contribution(
        GUILD_ID, DISCORD_ID, amount="100,00", destination_kind="PROJETO",
        project_id=project["id"], visibility="ANONIMO", idempotency_key="project-timeline-test",
    )
    for _ in range(2):
        await finance.confirm_contribution(
            GUILD_ID, contribution["id"], actor_id=900,
            expected_version=contribution["version"], reason="DETALHE FINANCEIRO PRIVADO",
        )
    for _ in range(2):
        await finance.reverse_contribution(
            GUILD_ID, contribution["id"], actor_id=900, reason="DETALHE DE ESTORNO PRIVADO",
        )
    timeline = await finance.project_timeline(GUILD_ID, project["id"], include_admin=True)
    assert [row["event_type"] for row in timeline] == [
        "FINANCIAL_PROJECT_REOPENED", "FINANCIAL_PROJECT_COMPLETED", "FINANCIAL_PROJECT_CREATED",
    ]
    assert "PRIVADO" not in json.dumps(timeline)


@pytest.mark.asyncio
async def test_responsible_must_be_active_in_the_project_guild(service_bundle):
    finance = service_bundle["financial_aid"]
    with pytest.raises(ValidationError, match="membro ativo"):
        await _project(finance, guild_id=GUILD_ID + 1, responsible_id=DISCORD_ID)
    await service_bundle["database"].execute(
        "UPDATE members SET status='SUSPENDED' WHERE guild_id=? AND discord_id=?",
        (GUILD_ID, DISCORD_ID),
    )
    with pytest.raises(ValidationError, match="membro ativo"):
        await _project(finance, responsible_id=DISCORD_ID)


@pytest.mark.asyncio
async def test_planning_and_timeline_are_reachable_and_page_controls_work(monkeypatch):
    admin = SimpleNamespace(id=900, guild=SimpleNamespace(id=GUILD_ID))
    authorize = AsyncMock(return_value=admin)
    monkeypatch.setattr(ui, "require_financial_member", authorize)
    projects = [{"id": i, "public_code": f"META-{i}", "name": "Meta",
                 "status": "EM_ANDAMENTO", "percent": 0} for i in range(26)]
    finance = SimpleNamespace(project_page=AsyncMock(return_value=projects[:2]))
    response = SimpleNamespace(edit_message=AsyncMock())
    interaction = SimpleNamespace(response=response, client=SimpleNamespace(
        services=SimpleNamespace(financial_aid=finance)))
    view = ui.ProjectSelectView(projects, admin=True)
    controls = {item.label: item for item in view.children if hasattr(item, "label")}
    assert controls["Anterior"].disabled and not controls["Próxima"].disabled
    await controls["Próxima"].callback(interaction)
    authorize.assert_awaited_with(interaction, "financial.project.manage")
    assert finance.project_page.await_args.kwargs["offset"] == 25
    assert len(view.children[-1].options) == 25
    details = ui.FinancialProjectAdminView(1, 1, "EM_ANDAMENTO")
    labels = {item.label for item in details.children}
    assert {"Responsável e prazo", "Linha do tempo", "Voltar às metas"} <= labels


@pytest.mark.asyncio
async def test_page_navigation_rechecks_permission_before_reading(monkeypatch):
    monkeypatch.setattr(ui, "require_financial_member", AsyncMock(side_effect=PermissionDenied("Negado")))
    view = ui.ProjectSelectView([], admin=True, offset=25)
    finance = SimpleNamespace(project_page=AsyncMock())
    interaction = SimpleNamespace(client=SimpleNamespace(services=SimpleNamespace(financial_aid=finance)))
    with pytest.raises(PermissionDenied):
        await view.previous.callback(interaction)
    finance.project_page.assert_not_awaited()


@pytest.mark.asyncio
async def test_planning_modal_parses_guild_timezone_and_preserves_version(monkeypatch):
    project = {"id": 4, "version": 7, "deadline_at": None, "status": "EM_ANDAMENTO"}
    finance = SimpleNamespace(update_project=AsyncMock(return_value=project))
    admin = SimpleNamespace(id=900, guild=SimpleNamespace(id=GUILD_ID))
    authorize = AsyncMock(return_value=admin)
    monkeypatch.setattr(ui, "require_financial_member", authorize)
    monkeypatch.setattr(ui, "project_embed", lambda bot, row: None)
    monkeypatch.setattr(ui, "refresh_financial_panels", AsyncMock())
    interaction = SimpleNamespace(
        response=SimpleNamespace(send_message=AsyncMock()),
        client=SimpleNamespace(services=SimpleNamespace(financial_aid=finance)),
    )
    modal = ui.ProjectPlanningModal(project, "America/Sao_Paulo", responsible_id=DISCORD_ID)
    modal.deadline._value = "28/08/2026 21:00"
    modal.reason._value = "Prazo aprovado"
    await modal.on_submit(interaction)
    authorize.assert_awaited_with(interaction, "financial.project.manage")
    kwargs = finance.update_project.await_args.kwargs
    assert kwargs["expected_version"] == 7 and kwargs["responsible_id"] == DISCORD_ID
    assert kwargs["deadline_at"] == 1_787_961_600_000  # 29/08/2026 00:00 UTC
    assert kwargs["clear_deadline"] is False
    modal.deadline._value = ""
    await modal.on_submit(interaction)
    assert finance.update_project.await_args.kwargs["clear_deadline"] is True


@pytest.mark.asyncio
async def test_invalid_date_or_revoked_permission_never_updates_planning(monkeypatch):
    project = {"id": 4, "version": 7, "deadline_at": None}
    finance = SimpleNamespace(update_project=AsyncMock())
    authorize = AsyncMock(return_value=SimpleNamespace(id=900, guild=SimpleNamespace(id=GUILD_ID)))
    monkeypatch.setattr(ui, "require_financial_member", authorize)
    interaction = SimpleNamespace(client=SimpleNamespace(services=SimpleNamespace(financial_aid=finance)))
    modal = ui.ProjectPlanningModal(project, "America/Sao_Paulo")
    modal.deadline._value = "31/02/2026 21:00"
    with pytest.raises(ValidationError, match="prazo válido"):
        await modal.on_submit(interaction)
    authorize.side_effect = PermissionDenied("Permissão revogada")
    with pytest.raises(PermissionDenied):
        await modal.on_submit(interaction)
    finance.update_project.assert_not_awaited()


def test_project_embed_displays_responsible_without_private_fields():
    bot = SimpleNamespace(config=SimpleNamespace(branding=Branding()))
    embed = ui.project_embed(bot, {
        "id": 1, "name": "Meta", "description": "Descrição", "public_code": "META-1",
        "category": "SISTEMA", "status": "EM_ANDAMENTO", "target_cents": 1000,
        "collected_cents": 0, "remaining_cents": 1000, "percent": 0,
        "responsible_id": DISCORD_ID, "deadline_at": None, "notes": "NOTAS PRIVADAS",
    })
    fields = {field.name: field.value for field in embed.fields}
    assert fields["Responsável"] == f"<@{DISCORD_ID}>"
    assert fields["Prazo"] == "Não definido"
    assert "NOTAS PRIVADAS" not in json.dumps(embed.to_dict())
