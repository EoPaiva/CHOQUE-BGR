# Concluir pedidos de 12/09/2026 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Encerrar com evidência fresca os pedidos do dia sobre valores financeiros, cursos e gestão do efetivo, mantendo produção inalterada até autorização explícita.

**Architecture:** Preservar `FinancialAidService`, `CourseManagementService` e `EffectiveManagementService` como autoridades separadas e integrar somente pelas projeções e serviços já existentes. O fechamento é orientado por testes e revisão dos commits implementados hoje; qualquer lacuna deve ser reproduzida antes da correção.

**Tech Stack:** Python 3.12, discord.py, SQLite/aiosqlite, pytest/pytest-asyncio, Ruff e Code Review Graph.

**Spec:** `docs/superpowers/specs/2026-09-12-conclusao-pedidos-do-dia-design.md`

## Global Constraints

- Trabalhar somente na branch `Desenvolvimento` e enviar somente para `private/Desenvolvimento`.
- Não publicar na Discloud, reiniciar produção ou alterar o Discord real sem autorização explícita posterior.
- Não versionar `.env`, bancos, backups, logs ou `.serena`.
- Não editar ou apagar lançamentos financeiros confirmados; correções usam estorno auditado.
- Não remover equipe de turmas já materializadas.
- Nenhum worker, recusa, liberação ou duplicação pode escalar equipe automaticamente.

---

### Task 1: Fechar a integridade monetária

**Files:**
- Modify if a reproduced gap exists: `choque/financial_aid.py`
- Modify if a reproduced gap exists: `cogs/financial_aid_commands.py`
- Test: `tests/test_financial_aid.py`
- Test: `tests/test_financial_presentation.py`

**Interfaces:**
- Consumes: `FinancialAidService.parse_amount_to_cents(value: str) -> int` e o fluxo administrativo de estorno.
- Produces: valores inteiros em centavos sem interpretação ambígua e correção append-only.

- [x] **Step 1: Executar os testes monetários de regressão**

Run: `python -m pytest -q tests/test_financial_aid.py::test_money_parser_rejects_ambiguous_large_unformatted_input tests/test_financial_aid.py::test_money_parser_rejects_values_outside_sqlite_signed_integer_range tests/test_financial_aid.py::test_ledger_is_append_only_and_reversal_never_deletes_history tests/test_financial_presentation.py::test_financial_admin_lists_confirmed_contributions_for_safe_reversal`

Expected: quatro testes aprovados; `50` é aceito como 5.000 centavos e `50000000` é rejeitado como entrada ambígua.

- [x] **Step 2: Inspecionar todos os pontos de entrada monetários**

Run: `rg -n "parse_amount_to_cents|amount_cents|confirm_contribution|reverse" choque/financial_aid.py cogs/financial_aid_commands.py`

Expected: todo texto monetário passa pelo parser canônico e toda correção confirmada usa lançamento de reversão.

- [x] **Step 3: Corrigir somente uma lacuna reproduzida**

Se o Step 1 ou 2 revelar um caminho divergente, adicionar primeiro um teste específico no arquivo correspondente, executar para observar a falha e então encaminhar o mesmo texto ao parser canônico ou ao método de estorno. Se nenhum caminho divergente existir, registrar o bloco como verificado sem alteração de código.

- [x] **Step 4: Executar o módulo financeiro completo**

Run: `python -m pytest -q tests/test_financial_aid.py tests/test_financial_presentation.py tests/test_financial_highlights.py tests/test_financial_provisioning.py tests/test_financial_update.py`

Expected: todos os testes aprovados.

### Task 2: Fechar interações administrativas de equipe sem timeout falso

**Files:**
- Modify if a reproduced gap exists: `cogs/training_commands.py`
- Test: `tests/test_training.py`

**Interfaces:**
- Consumes: `InstructorRegistrationSelect.callback()` e `InstructorDeactivationSelect.callback()`.
- Produces: reconhecimento imediato por `interaction.response.defer(...)` e resultado final por `interaction.followup.send(...)`.

- [x] **Step 1: Executar os testes de ordenação da interação**

Run: `python -m pytest -q tests/test_training.py::test_course_team_removal_acknowledges_before_mutation_and_refresh tests/test_training.py::test_course_team_registration_acknowledges_before_catalog_lookup tests/test_training.py::test_staff_replacement_acknowledges_before_database_and_surface_refresh`

Expected: três testes aprovados e o primeiro evento de cada callback é `defer`.

- [x] **Step 2: Auditar callbacks de equipe potencialmente lentos**

Run: `rg -n -C 8 "class InstructorRegistrationSelect|class InstructorCourseSelect|class InstructorDeactivationSelect|class AuxiliaryInstructorSelect" cogs/training_commands.py`

Expected: toda consulta, fetch de membro, mutação de cargo ou refresh ocorre depois do reconhecimento da interação.

- [x] **Step 3: Corrigir qualquer callback sem reconhecimento antecipado**

Adicionar um teste de sequência em `tests/test_training.py`, fazê-lo falhar, inserir `await interaction.response.defer(ephemeral=True, thinking=True)` antes da primeira operação lenta e trocar a resposta final por `interaction.followup.send`.

- [x] **Step 4: Reexecutar os testes de apresentação dos cursos**

Run: `python -m pytest -q tests/test_training.py tests/test_course_invitation_delivery.py`

Expected: todos os testes aprovados.

### Task 3: Confirmar o corte definitivo para mensagens individuais e equipe manual

**Files:**
- Modify if a reproduced gap exists: `choque/course_system.py`
- Modify if a reproduced gap exists: `choque/database.py`
- Modify if a reproduced gap exists: `cogs/training_commands.py`
- Verify: `scripts/provision_course_surfaces.py`
- Verify: `scripts/restyle_course_surfaces.py`
- Verify: `scripts/schedule_active_course_week.py`
- Test: `tests/test_course_system.py`
- Test: `tests/test_course_deadlines.py`
- Test: `tests/test_course_invitation_delivery.py`
- Test: `tests/test_course_schedule_plan.py`
- Test: `tests/test_training.py`

**Interfaces:**
- Consumes: `generate_classes`, `duplicate_class`, `claim_class_staff_role`, `retire_pending_staff_invitations` e `reconcile_course_class_messages`.
- Produces: uma projeção persistente por turma e assunção manual atômica.

- [x] **Step 1: Mapear disparadores com Code Review Graph**

Consultar chamadores e gatilhos de `dispatch_class_volunteers`, `dispatch_unfilled_course_volunteers`, `_send_volunteer_invite`, `generate_classes` e `publish_instructor_course_panel`.

Expected: nenhum caminho de worker/startup produz convite ou atribuição automática.

- [x] **Step 2: Executar os testes de contrato manual**

Run: `python -m pytest -q tests/test_course_system.py::test_course_system_generates_recurring_class_and_waitlist tests/test_course_system.py::test_duplicate_class_never_copies_existing_staff tests/test_course_system.py::test_concurrent_self_service_primary_claim_has_one_winner tests/test_course_system.py::test_pending_automatic_invitations_are_retired_idempotently tests/test_training.py::test_course_worker_never_dispatches_automatic_staffing tests/test_training.py::test_instructor_panel_is_a_clean_hub_for_individual_messages tests/test_training.py::test_operational_course_message_is_persistent_recreated_and_terminally_closed tests/test_course_schedule_plan.py`

Expected: todos aprovados; turmas novas ficam sem equipe, uma única pessoa vence a vaga e scripts antigos encerram sem mutar estado.

- [x] **Step 3: Auditar strings e scripts do fluxo antigo**

Run: `rg -n "próximo.*automatic|fila automática|CRONOGRAMA SEMANAL|primary_instructor_id.*rule|dispatch_unfilled_course_volunteers" cogs choque scripts`

Expected: ocorrências remanescentes pertencem somente a compatibilidade inerte, schema/histórico ou documentação; nenhuma publica painel agregado ou chama equipe.

- [x] **Step 4: Corrigir qualquer caminho ativo remanescente com TDD**

Criar teste de worker, startup ou callback que demonstre a chamada indevida, observar a falha, remover o gatilho e manter leitura do histórico legado sem novas escritas automáticas.

- [x] **Step 5: Executar todo o conjunto de cursos**

Run: `python -m pytest -q tests/test_training.py tests/test_course_system.py tests/test_course_deadlines.py tests/test_course_invitation_delivery.py tests/test_course_schedule_plan.py tests/test_course_reminders.py tests/test_course_bridge.py tests/test_course_catalog_replacement.py tests/test_restrict_rec_courses.py`

Expected: todos os testes aprovados.

### Task 4: Validar integralmente o Painel Geral de Horas e Gestão do Efetivo

**Files:**
- Verify/Modify if a reproduced gap exists: `choque/effective_management.py`
- Verify/Modify if a reproduced gap exists: `cogs/effective_management_commands.py`
- Verify: `choque/shifts.py`
- Verify: `choque/bot.py`
- Verify: `choque/services.py`
- Test: `tests/test_effective_management.py`
- Test: `tests/test_effective_management_ui.py`
- Spec: `docs/EFFECTIVE_MANAGEMENT_PANEL_EXECPLAN.md`

**Interfaces:**
- Consumes: dados canônicos de membros, turnos, patrulhas, cursos, ADV e RBAC existente.
- Produces: painel persistente consultivo com ranking, busca, filtros, detalhes, consistência, atenção e exportação.

- [x] **Step 1: Comparar implementação e critérios do ExecPlan**

Conferir cada item marcado em `docs/EFFECTIVE_MANAGEMENT_PANEL_EXECPLAN.md` contra símbolo, teste e comportamento observável. Uma caixa marcada sem evidência deve voltar a pendente.

- [x] **Step 2: Executar testes do domínio e da interface**

Run: `python -m pytest -q tests/test_effective_management.py tests/test_effective_management_ui.py tests/test_shifts.py tests/test_minimum_patrol.py tests/test_special_units.py`

Expected: todos aprovados, incluindo paginação, períodos, timezone, concorrência, cache, painel persistente, RBAC e listeners.

- [x] **Step 3: Auditar decisões automáticas proibidas**

Run: `rg -n "promov|rebaix|pun|deslig|delete|UPDATE members|set_rank" choque/effective_management.py cogs/effective_management_commands.py`

Expected: o domínio apenas agrega dados e as ações administrativas visíveis encaminham decisões humanas aos serviços canônicos.

- [x] **Step 4: Corrigir lacunas somente depois de teste vermelho**

Adicionar o cenário ausente em `tests/test_effective_management.py` ou `tests/test_effective_management_ui.py`, executar o teste isolado para observar a falha, implementar no menor módulo responsável e reexecutar o conjunto do Step 2.

### Task 5: Gate integrado, documentação e Git privado

**Files:**
- Modify: `docs/PHASE_QUEUE.md`
- Modify: `docs/REQUEST_LEDGER.md`
- Modify: `docs/IMPLEMENTATION_REPORT.md`
- Modify: `docs/COURSE_MANUAL_STAFFING_EXECPLAN.md`
- Modify: `docs/EFFECTIVE_MANAGEMENT_PANEL_EXECPLAN.md`
- Modify: `docs/superpowers/plans/2026-09-12-concluir-pedidos-do-dia.md`

**Interfaces:**
- Consumes: resultados dos Tasks 1–4.
- Produces: estado único e verificável da entrega, sem confundir Git com produção.

- [x] **Step 1: Executar gates estáticos**

Run: `python -m ruff check .`

Run: `python -m compileall -q choque cogs scripts tests`

Run: `python main.py --check`

Run: `git diff --check`

Expected: todos encerram com código zero e o check carrega os 23 cogs.

- [x] **Step 2: Executar a suíte completa**

Run: `python -m pytest -q`

Expected: suíte completa aprovada sem falha.

- [x] **Step 3: Reconciliar documentação**

Registrar contagens frescas, correções reais, commits e o estado `VALIDADO LOCALMENTE; SEM ROLLOUT`. Não marcar smoke humano nem produção como concluídos.

- [x] **Step 4: Verificar arquivos versionáveis**

Run: `git status --short`

Run: `git diff --name-only`

Expected: nenhum `.env`, `*.db*`, `*.zip`, backup, log ou `.serena` está preparado para commit.

- [x] **Step 5: Criar commit atômico**

Run: `git add -- <somente arquivos listados e revisados>`

Run: `git diff --cached --check`

Run: `git commit -m "chore: concluir validacao dos pedidos do dia"`

Expected: commit criado na branch `Desenvolvimento`.

- [x] **Step 6: Enviar ao repositório privado e confirmar sincronização**

Run: `git push private Desenvolvimento`

Run: `git rev-list --left-right --count HEAD...private/Desenvolvimento`

Expected: `0 0`.

- [x] **Step 7: Parar antes da produção**

Apresentar os resultados locais e do Git. Não executar pacote, backup remoto, deploy, migration de produção, restart, mutação Discord ou smoke real sem nova autorização explícita.
