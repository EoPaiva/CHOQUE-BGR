# Mapeamento profundo e plano técnico — módulos e desligamento seguro

Data da auditoria: 2026-09-04

Checkout: `C:\Users\mateu\OneDrive\Documentos\ChatGPT\Discord\CHOQUE-BGR`

Branch base auditada: `Desenvolvimento`; branch de publicação: `codex/module-flags`
Escopo desta etapa: investigação, evidência e plano. Nenhuma implementação funcional nova foi feita nesta etapa.

## 0. Veredito da auditoria

O projeto é um monólito modular Python/Discord com um Command Center FastAPI e um frontend Next.js que atua como BFF. O estado durável está em SQLite; integrações Discord são executadas pelo processo do bot e, quando apropriado, por outboxes recuperáveis. O Web não acessa o banco diretamente.

Foram identificadas:

- 18 módulos funcionais de negócio;
- 8 camadas transversais de plataforma;
- 22 cogs carregados pelo bot;
- 46 comandos internos no check local;
- 37 views persistentes no check local;
- 85 migrations registradas em `choque/database.py`;
- rotas públicas, autenticadas, administrativas, internas e de saúde no Command Center;
- workers de outbox, análise, auditoria, sincronização Discord, notificações e vários loops de cog;
- código legado em `legacy/` e scripts operacionais que não fazem parte do caminho normal de inicialização.

O mapeamento encontrou uma implementação local anterior de feature flags em `choque/module_flags.py`, já com registro, dependências, auditoria, cache curto, API e painel. Portanto, o plano abaixo audita essa implementação existente e aponta os limites que ainda precisam ser tratados antes de considerá-la uma solução absoluta. Não houve nova alteração de código funcional nesta rodada.

## 1. Estado do Git e fonte usada

- Branch base da auditoria: `Desenvolvimento`; branch separada criada para publicação:
  `codex/module-flags`.
- HEAD local: `ae3f2c0 docs: registrar recuperacao da API e pendencia do encerramento 137`.
- O checkout está sujo antes desta documentação: há mudanças locais funcionais relacionadas às flags, alteração pré-existente em `uv.lock` e diretórios temporários/desconhecidos.
- O remoto local é `https://github.com/EoPaiva/CHOQUE-BGR.git`.
- `fetch --prune` foi tentado sem escrita e retornou `Repository not found`/404. Não foi possível confirmar o estado remoto atual.
- Não foi feito `pull`, porque o remoto não estava acessível e havia mudanças locais desconhecidas.
- Não foi feito commit, push, merge, deploy, migration de produção, restart ou alteração em Discord real.
- `.env`, banco real, backups, cookies, tokens e logs reais não foram lidos nem impressos.

A base efetivamente auditada é o checkout local. Qualquer afirmação sobre produção, Vercel, Discloud, Discord real ou banco remoto está fora da evidência desta etapa.

## 2. Arquitetura atual

```text
Discord Gateway / interações / eventos
                |
                v
main.py -> ChoqueBot -> cogs/* -> choque/* services -> Database(SQLite)
                                      |                 |
                                      |                 +--> audit_logs / domain_events
                                      +--> web_action_outbox / recruitment_notification_outbox
                                                        |
                                                        v
                                             WebActionWorker / Discord API

Browser -> Next.js App Router/BFF -> assinatura e headers de contexto
                                  -> Command Center FastAPI
                                  -> Services -> SQLite
```

### Componentes e fronteiras

| Camada | Entrada | Responsabilidade | Saída/efeito |
| --- | --- | --- | --- |
| `main.py` | CLI/check/start | carrega configuração, abre bot ou valida runtime | processo Discord ou `CHECK_OK` |
| `choque/bot.py` | Gateway Discord, eventos | compõe `Services`, carrega cogs e workers | ações Discord e jobs |
| `cogs/` | botões, modais, selects, listeners | adaptadores de interação e painéis | chamadas de domínio e respostas efêmeras |
| `choque/` | serviços Python | regras transacionais, validações e projeções | SQLite, auditoria e outbox |
| `command_center/app.py` | HTTP | autenticação, RBAC, serialização e chamadas de serviço | JSON/HTTP |
| `command_center/security.py` | sessão/header interno | identidade, guild, assinatura, rate limit e gate de módulo | actor autorizado ou erro |
| `web/src/app` | browser/Auth.js | páginas, Server Actions e navegação | chamadas autenticadas ao BFF |
| `choque/database.py` | conexão SQLite | migrations, transações, WAL/FK e acesso | tabelas, índices e locks |
| workers/outboxes | tarefas assíncronas | retry, lease, idempotência e efeitos Discord | mensagens, cargos e sincronizações |
| `scripts/` | execução manual | provisionamento, auditoria, migração e validação | efeitos externos quando explicitamente executados |
| `legacy/` | nenhum caminho no launcher atual | compatibilidade/histórico | não presumir alcançabilidade |

### Dependências externas declaradas

- Python: `discord.py`, `FastAPI`, `aiosqlite`, `pydantic`, `httpx`, `cryptography`, `python-dotenv`, `pytest`, `ruff`.
- Web: Next.js 16, React 19, Auth.js, Zod, Vitest, Playwright e Vercel config.
- Discord Gateway/REST e OAuth Discord são integrações externas.
- SQLite é o armazenamento único local; Railway/Discloud/Vercel aparecem em configuração/runbooks, mas não foram acionados nesta auditoria.
- O provedor de IA de recrutamento é opcional e controlado por configuração; não foi chamado.

## 3. Inventário dos pontos de entrada

### Bot e Discord

`choque/bot.py` carrega, nesta ordem funcional, os cogs de ponto, membros, portaria, configuração, pessoal, solicitações, carreira, disciplina, treinamento, ponte de cursos, atividade, tickets, tags, status, auxílio financeiro, unidades especiais, operações, hierarquia, sincronização de patentes, blacklist, utilidades e segurança.

Além dos callbacks, os pontos de entrada indiretos são:

- `on_ready`, `on_member_join`, `on_member_remove`, `on_voice_state_update` e listeners de mensagens;
- views persistentes, botões, modais e selects reconstruídos após restart;
- loops `tasks.loop` dos cogs;
- `WebActionWorker` e `RecruitmentAnalysisWorker` iniciados no `on_ready`;
- tarefas pontuais de graça do ponto, retry, reconciliação, notificação e entrega.

### Command Center

As famílias de rota encontradas em `command_center/app.py` são:

- `/health`, `/v1/me`, `/v1/context`, `/v1/dashboard`, `/v1/inbox`, `/v1/changes`, `/v1/reports`, `/v1/analytics/activity`;
- segurança, lockdown, revogação de sessões, auditoria e integridade;
- prontidão, patrulhas, shifts, membros, carreira e movimentação de patente;
- oficialato: questionário, elegibilidade, candidatura, respostas, submissão e revisão;
- identidade Discord, permissões, role mappings, sync e reconciliação;
- qualificações, recrutas, treinamentos e todo o `course-system`;
- portaria/cadastro, tickets/operations, requests e decisões do inbox;
- disciplina, settings, voz, RBAC, geral, canais, patentes e manutenção;
- recrutamento público e administrativo, campanhas, blocks, formulário, AI, entrevistas, avaliações e outbox.

### Web

O App Router possui páginas de dashboard, prontidão, patrulhas, shifts, membros, carreira, oficialato, qualificações, treinamentos, cursos, portaria, recrutamento público/admin, recrutas, tickets, requests, analytics, reports, audit, security, identity, inbox, status, neural core, profile e settings. O shell navega por permissão; o item `Configurações` exige `settings.manage`.

Há também rotas Next para Auth.js, contexto de acesso, reconciliação Discord, candidatura pública, recrutamento público, status e redirecionamentos.

## 4. Módulos funcionais — fichas técnicas

As fichas abaixo consideram páginas, adaptadores Discord, serviços, dados, automações, integrações e efeitos. A ausência de uma página ou rota em uma ficha significa que o módulo é Discord-only ou suporte interno, não que ele seja inexistente.

### 4.1 Ponto, jornada e marcações — `POINT`

- **Finalidade:** abrir/fechar shifts, registrar presença por voz, calcular duração, progresso de patrulha e ajustes/revisões.
- **Frontend:** `/shifts`, `/patrols`, `/readiness`, dashboard; Server Actions e leituras das famílias `/v1/shifts`, `/v1/patrols`, `/v1/readiness`.
- **Discord/backend:** `cogs/shift_commands.py`, `choque/shifts.py`, `choque/shift_validation.py`; `on_voice_state_update`, heartbeat, start/stop, ajuste, revisão e recuperação.
- **Banco:** `shifts`, `shift_segments`, `voice_events`, `shift_adjustments`, `shift_validation_overrides`, `authorized_voice_channels`, `patrol_voice_presence`.
- **Automação:** heartbeat de shift a cada 60s, expiração de graça e painel; as transições de voz alimentam o serviço diretamente.
- **Dependências:** guild/configuração de canais; compartilha progresso com patrulhas, atividade, carreira e operações.
- **Integrações:** Gateway de voz e notificações Discord.
- **Efeitos:** altera horas, elegibilidade, progresso de patrulha, métricas e possíveis decisões de carreira.

### 4.2 Patrulhas e operações — `PATROLS`

- **Finalidade:** organizar patrulhas, composição, comandante, tempo mínimo, ocorrências, evidências, feedback e inteligência operacional.
- **Frontend:** `/patrols`, `/readiness`, dashboard, `/reports`; `/v1/patrols`, `/v1/readiness`, `/v1/reports`.
- **Discord/backend:** `cogs/operations_commands.py`, `choque/operations.py`, `choque/duty_patrols.py`; painéis e runners por guild.
- **Banco:** `patrols`, `patrol_members`, `patrols`/`patrol_composition_events`, `patrol_commander_history`, `patrol_articles`, `patrol_reports`, `patrol_report_members`, `patrol_report_occurrences`, `patrol_report_evidence`, `patrol_feedback`, `patrol_queue_entries`, `patrol_channels`, `patrol_operational_flags`, `patrol_admin_adjustments`, `operational_flags`.
- **Automação:** refresh de painel a cada 5min, inteligência a cada 1min, reconciliação do comandante a cada hora e tarefas de composição.
- **Dependências:** `POINT` é obrigatória na implementação atual; pessoal, membros e RBAC são compartilhados.
- **Integrações:** Discord, voz e dados de shifts.
- **Efeitos:** cria fila, escala membros, atualiza prontidão, agenda mensagens e altera relatórios operacionais.

### 4.3 Atividade, ausência e desligamento automático — `ACTIVITY`

- **Finalidade:** observar atividade, ausências justificadas, alertas, fechamento semanal e decisões de inatividade.
- **Frontend:** `/analytics`, `/reports`, dashboard; `/v1/analytics/activity` e relatórios.
- **Discord/backend:** `cogs/activity_commands.py`, `choque/activity.py`, `choque/activity_analytics.py`; painéis, modais e fechamento semanal.
- **Banco:** `activity_absence_alerts`, `activity_absence_controls`, `activity_absence_dismissals`, `activity_swap_requests`, `weekly_activity_snapshots`, `absence_requests`, `personnel_actions`.
- **Automação:** fechamento semanal a cada 30min; notificações e projeções podem gerar efeitos no pessoal.
- **Dependências:** usa shifts/ponto e status do membro; conversa com personnel, career e audit.
- **Integrações:** Discord para alertas/decisões; nenhum webhook externo encontrado.
- **Efeitos:** snapshots, alertas, pendências e eventualmente desligamento automático persistido antes dos efeitos Discord.

### 4.4 Membros, pessoal e diretório — `MEMBERS`

- **Finalidade:** manter identidade canônica, perfil, estado operacional, posições, cargos lógicos e histórico do efetivo.
- **Frontend:** `/members`, `/members/[id]`, `/profile`, partes de `/registration`, `/recruits` e `/identity`.
- **Discord/backend:** `cogs/member_commands.py`, `cogs/personnel_commands.py`, `choque/members.py`, `choque/personnel.py`.
- **Banco:** `members`, `member_operational_status`, `member_positions`, `member_access_profiles`, `member_permission_overrides`, `personnel_actions`, `functional_positions`, `functional_position_permissions`.
- **Automação:** expiração de estados a cada 1min; callbacks de entrada/saída e reconciliação.
- **Dependências:** identidade/RBAC, portaria, rank sync e blacklist; é fonte compartilhada por quase todos os módulos.
- **Integrações:** Discord roles/nickname via outbox.
- **Efeitos:** altera elegibilidade, permissões, cargos, relatórios e encaminhamentos.

### 4.5 Portaria, registro e cadastro — `REGISTRATION`

- **Finalidade:** submissão, revisão, aprovação, rejeição, reativação, reset de ficha, compliance de patente e diretório.
- **Frontend:** `/registration`, `/recruits`, `/members`; `/v1/registration-gate`, `/v1/recruits`, decisões e configuração.
- **Discord/backend:** `cogs/registration_gate_system.py`, `choque/registration_gate.py`; notificações de revisão, limpeza, sync e rejoin.
- **Banco:** `registration_gate_records`, `registration_gate_events`, `registration_delivery_claims`, `registration_permission_snapshots`, `registration_access_classifications`, `registration_access_findings`, `member_applications`, `members`, `rank_registration_compliance`.
- **Automação:** retry de sync pendente a cada 2min, entregas com claim/lease e reconciliação de identidade.
- **Dependências:** identidade, RBAC, blacklist, personnel, rank sync e guild de dados/autorização.
- **Integrações:** Discord e, para origem vinculada, recrutamento/REC.
- **Efeitos:** cria/atualiza membro, enfileira cargo, auditoria e notificações; reset preserva histórico e acesso conforme contrato.

### 4.6 Blacklist — `BLACKLIST`

- **Finalidade:** impedir ou sinalizar identidade/membro bloqueado em cadastro e recrutamento.
- **Frontend:** visualizações de identidade, recrutamento e membros; não existe página isolada obrigatória.
- **Discord/backend:** `cogs/blacklist_system.py`, `choque/blacklist.py`; listeners de entrada/saída e verificações de serviço.
- **Banco:** `member_blacklists`, `recruitment_integrity_events` e snapshots/identidade relacionados.
- **Automação:** listeners `on_member_join`, `on_member_remove` e verificações durante decisões.
- **Dependências:** members, registration e recruitment; é um controle de segurança compartilhado, não uma dependência opcional simples.
- **Integrações:** Discord para observar membros e aplicar efeitos.
- **Efeitos:** bloqueia aprovação/entrada, registra finding e pode disparar sincronização/alerta.

### 4.7 Recrutamento — `RECRUITMENT`

- **Finalidade:** campanha, formulário, candidatura pública, triagem, entrevistas, avaliações, identidade, decisão e onboarding.
- **Frontend:** público `/recrutamento`, `/minha-candidatura`, `/candidatura-oficial`; admin `/recruitment`, `[id]`, `/blocks`, `/campaign`, `/form`, `/recruits`.
- **Discord/backend:** `cogs/ticket_commands.py` e utilidades de recrutamento; `choque/recruitment.py`, `choque/recruitment_analysis.py`, `choque/web_outbox.py`; API pública/admin de `/v1/recruitment*`.
- **Banco:** `recruitment_campaigns`, `recruitment_blocks`, `recruitment_questions`, `recruitment_question_groups`, `recruitment_form_versions`, `recruitment_form_version_questions`, `recruitment_applications`, `recruitment_application_questions`, `recruitment_evaluations`, `recruitment_reviews`, `recruitment_history`, `recruitment_interviews`, `recruitment_internal_notes`, `recruitment_notification_outbox`, `recruit_followups`, `recruit_onboarding_checklists`, tabelas de integridade e avaliação.
- **Automação:** outbox de notificação, refresh de cards, status público, retry de sync e entrega de DM/canal.
- **Dependências:** identidade, blacklist, registration, tickets e opcionalmente `RECRUITMENT_AI`; linked-guild/source cutover altera o destino.
- **Integrações:** OAuth Discord, Discord REST, Command Center e eventualmente provedor IA.
- **Efeitos:** cria candidaturas, decisões, tickets, cards, DMs, cargos e fichas de membro; aprovação pode alimentar portaria.

### 4.8 Análise assistida de recrutamento — `RECRUITMENT_AI`

- **Finalidade:** contexto, rubric, análise, qualidade, feedback e reanálise assistida; não é autoridade final.
- **Frontend:** `/recruitment/ai` e subseções administrativas.
- **Discord/backend:** `choque/recruitment_analysis.py` e `RecruitmentAnalysisWorker`; endpoints `/v1/admin/recruitment/ai/*` e reanálise/feedback.
- **Banco:** `recruitment_analysis_jobs`, `recruitment_analysis_results`, `recruitment_analysis_feedback`, `recruitment_adaptations`, `recruitment_rubric_versions`, `recruitment_rubric_criteria`, `recruitment_evaluation_context_versions`.
- **Automação:** worker com polling de 2s quando há trabalho e 15s quando ocioso.
- **Dependências:** `RECRUITMENT` e configuração/credencial do provedor.
- **Integrações:** HTTP com provedor IA, quando habilitado; nenhuma chamada foi executada.
- **Efeitos:** grava jobs/resultados/feedback; decisão oficial continua no fluxo humano de recrutamento.

### 4.9 Carreira, ranking, patentes e oficialato — `CAREER` / `RANKING`

- **Finalidade:** progressão por horas/mérito, movimentação, histórico, requisitos de oficialato e ranking.
- **Frontend:** `/career`, `/officer-candidacies`, `/qualifications`, `/members/[id]`; `/v1/career`, `/v1/officer-candidacy*`, `/v1/officer-applications*`, rank e qualifications.
- **Discord/backend:** `cogs/career_commands.py`, `cogs/personnel_commands.py`, `cogs/hierarchy_system.py`, `choque/career.py`, `choque/officer_requirements.py`, `choque/rank_sync.py`.
- **Banco:** `ranks`, `rank_permissions`, `career_progression_rules`, `career_progression_events`, `career_merits`, `career_notifications`, `officer_questionnaire_versions`, `officer_questions`, `officer_conditions`, `officer_applications`, `officer_answers`, `officer_application_events`, `officer_interviews`, `officer_question_scores`, `qualification_changes`, `member_qualifications`.
- **Automação:** progressão a cada 60s, notificações a cada 5s, tarefas de debounce/retry/audit do rank sync e entrega de mudanças por outbox.
- **Dependências:** members, shifts, training/qualifications e RBAC; `RANKING` também depende de `POINT` no registro atual.
- **Integrações:** Discord roles/nicknames, outbox e site administrativo.
- **Efeitos:** altera patente lógica, elegibilidade, cargos desejados e notificações; movimentos são transacionais e versionados.

### 4.10 Disciplina e ADVs — `DISCIPLINE`

- **Finalidade:** punições, advertências, expiração, revogação/cumprimento e publicação pública controlada.
- **Frontend:** `/discipline`; `/v1/discipline`.
- **Discord/backend:** `cogs/discipline_commands.py`, `cogs/career_commands.py`, `cogs/adv_publication.py`, `choque/discipline.py`, `choque/dismissals.py`.
- **Banco:** `disciplinary_occurrences`, `punishments`, `discipline_adv_panel_pages`, `discipline_adv_messages`, `personnel_actions`, `audit_logs`.
- **Automação:** expiração de ADV a cada 60s e publicação/reconciliação de mensagens.
- **Dependências:** members, career/personnel, audit e Discord; não depende do ponto para registrar punição.
- **Integrações:** Discord messages/roles e auditoria.
- **Efeitos:** altera estado disciplinar, cargos e mensagens públicas; falha de uma ADV não deve bloquear as demais.

### 4.11 Formação, cursos e qualificações — `TRAINING`

- **Finalidade:** catálogo, cursos, inscrições, presença, conclusão, avaliações, requisitos, agenda e promoção por formação.
- **Frontend:** `/trainings`, `/course-system`, `/qualifications`; `/v1/trainings`, `/v1/qualifications`, `/v1/course-system/*`.
- **Discord/backend:** `cogs/training_commands.py`, `choque/training.py`, `choque/course_system.py`, `choque/course_catalog_seed.py`, `choque/course_reminders.py`.
- **Banco:** `course_catalog`, `course_categories`, `course_requirements`, `course_classes`, `course_class_enrollments`, `course_attendance_events`, `course_class_history`, `course_applications`, `training_enrollments`, `training_evaluations`, `training_events`, `course_qualifications`, `course_instructor_profiles`, `course_instructor_habilitations`, `course_schedule_rules`, `course_blackout_dates`, `course_schedule_suspensions`, `course_panel_messages`, `course_panel_sync`, `course_booster_config`, `course_booster_rewards`, `course_promotion_rules`.
- **Automação:** refresh de agenda/painel a cada 1min; lembretes e anúncios têm tabelas duráveis; convocações usam worker/lease.
- **Dependências:** members, RBAC, career/officer requirements; `COURSE_BRIDGE` é uma extensão dependente.
- **Integrações:** Discord, canais, cargos e servidor REC2 pela ponte.
- **Efeitos:** cria inscrições, chamadas, qualificações, cargos derivados, lembretes e regras de progressão.

### 4.12 Ponte de cursos, lembretes e anúncios — `COURSE_BRIDGE`

- **Finalidade:** replicar qualificações e eventos entre guilds vinculadas e publicar agenda/lembretes duráveis.
- **Frontend:** projeções em `/qualifications` e `/course-system`; não possui tela independente.
- **Discord/backend:** `cogs/course_bridge_system.py`, `choque/course_bridge.py`, `choque/course_reminders.py`, `choque/web_outbox.py`.
- **Banco:** `course_shared_qualifications`, `course_qualification_deliveries`, `course_start_reminders`, `course_daily_announcements`, `course_class_auxiliaries`, `course_class_notifications`.
- **Automação:** listener de entrada, reconciliação a cada 5s e entregas/retries com marcadores.
- **Dependências:** `TRAINING`, source cutover, identidade vinculada e outbox.
- **Integrações:** dois servidores Discord; cargos históricos, patentes e staff não devem ser copiados.
- **Efeitos:** concessão/revogação de qualificação/cargo no destino e avisos; eco não deve gerar evento duplicado.

### 4.13 Solicitações administrativas — `REQUESTS`

- **Finalidade:** criar, revisar, aprovar, cancelar e aplicar pedidos administrativos.
- **Frontend:** `/requests`, `/inbox`; `/v1/requests/{id}/decision` e decisões de inbox.
- **Discord/backend:** `cogs/request_commands.py`, `choque/requests.py`.
- **Banco:** `administrative_requests`, `domain_events`, `audit_logs`, referências a members/shifts.
- **Automação:** fechamento de shift ativo ao aplicar alguns pedidos; entrega de avisos segue mecanismos de auditoria/outbox.
- **Dependências:** members, RBAC e audit; pode compartilhar efeitos com shifts/personnel.
- **Integrações:** Discord e Web.
- **Efeitos:** altera estado do membro ou jornada depois de revisão, podendo fechar turno ativo.

### 4.14 Tickets, salas e transferências — `TICKETS`

- **Finalidade:** tickets operacionais, salas Discord, participantes, transcript, prioridade, lifecycle e transferência de membros.
- **Frontend:** `/tickets`, `/inbox`, `/recruitment`; `/v1/tickets/operations`, configuração e decisões.
- **Discord/backend:** `cogs/ticket_commands.py`, `choque/tickets.py`; criação de salas e cards.
- **Banco:** `service_tickets`, `service_tickets_v9`, `ticket_operation_events`, `ticket_participants`, `ticket_rooms`, `ticket_transcripts`, `transfer_cases`, `transfer_case_events`.
- **Automação:** refresh de painéis, criação/fechamento/arquivamento de sala e avisos de responsável.
- **Dependências:** RBAC, members, recruitment e requests; recrutamento usa tickets como canal de operação em vários caminhos.
- **Integrações:** Discord channels/messages e Web.
- **Efeitos:** cria salas, menciona responsáveis, grava transcript e pode alterar cadastro/patente via transferência.

### 4.15 Tags e confirmação de identidade — `TAGS`

- **Finalidade:** solicitar/setar tag, confirmar membro, tratar falha de DM, fila de responsáveis e outreach.
- **Frontend:** principalmente Central Administrativa Discord; projeções e testes de apresentação, sem página Web própria encontrada.
- **Discord/backend:** `cogs/tag_commands.py`, `choque/tags.py`, `choque/web_outbox.py`.
- **Banco:** `tag_requests`, `tag_request_events`, `tag_member_outreach`, `tag_role_sync_state`, `domain_events`, `audit_logs`.
- **Automação:** outreach e notificações de confirmação em loops de segundos/minutos; recuperação de claims e retry.
- **Dependências:** members/registration, roles Discord e outbox; usa identidade canônica.
- **Integrações:** Discord DM, roles e mensagens.
- **Efeitos:** muda estado da solicitação, fila, tag/cargo e avisos; conclusão deve persistir antes da remoção da tag de espera.

### 4.16 Unidades especiais — `SPECIAL_UNITS`

- **Finalidade:** catálogo, candidaturas, membership, regras de patente mínima, recursos de guild e saída.
- **Frontend:** não há página Web dedicada; Central/painéis Discord.
- **Discord/backend:** `cogs/special_unit_commands.py`, `choque/special_units.py`, `choque/web_outbox.py`.
- **Banco:** `special_units`, `special_unit_applications`, `special_unit_memberships`, `special_unit_events`, `special_unit_guild_resources`, `discord_resource_registry`.
- **Automação:** entrada de membro e sincronização de roles pelo WebActionWorker.
- **Dependências:** members, ranks, RBAC e linked guilds.
- **Integrações:** Discord roles/channels.
- **Efeitos:** membership, cargo, auditoria e sincronização de recursos.

### 4.17 Auxílio financeiro — `FINANCIAL`

- **Finalidade:** contribuições, despesas, projetos, sponsors, ledger, certificados, honras e destaques.
- **Frontend:** não há página Web dedicada identificada; painéis/scripts Discord.
- **Discord/backend:** `cogs/financial_aid_commands.py`, `choque/financial_aid.py` e scripts `provision_financial_aid.py`/`publish_financial_update.py`.
- **Banco:** `financial_contributions`, `financial_contribution_events`, `financial_expenses`, `financial_projects`, `financial_project_sponsors`, `financial_ledger_entries`, `financial_certificates`, `financial_audit_events`, `financial_notifications`, `financial_honor_definitions`, `financial_member_honors`, `financial_achievement_definitions`, `financial_member_achievements`, `financial_suggestions`.
- **Automação:** reconciliação de honras a cada 5min e notificações a cada 2s.
- **Dependências:** members, audit e roles/canais Discord.
- **Integrações:** Discord; nenhuma instituição financeira externa foi encontrada no caminho atual.
- **Efeitos:** ledger, certificados, notificações e cargos/destaques financeiros.

### 4.18 Status operacional — `STATUS`

- **Finalidade:** componentes de status, overrides temporários, observações, eventos e notificações operacionais.
- **Frontend:** `/status`; painéis Discord.
- **Discord/backend:** `cogs/status_commands.py`, `choque/status.py`.
- **Banco:** `system_status_components`, `system_status_events`, `operational_flags` e `audit_logs`.
- **Automação:** monitor a cada 30s, expiração de override e notificações com claims/recovery.
- **Dependências:** audit e Discord; é amplamente independente, mas dashboards podem exibir dados incompletos.
- **Integrações:** Discord e Web.
- **Efeitos:** estado visível, alertas e histórico de incidentes.

## 5. Camadas transversais

### 5.1 Configuração e módulo flags

`choque/settings.py` mantém defaults, configuração geral, voz, canais, ranks e RBAC. `choque/module_flags.py` mantém o catálogo atual, lê/escreve `guild_settings.module_flags`, registra auditoria, aplica cache TTL de 2s e valida dependências. A configuração Discord está em `cogs/config_ui.py`; a API expõe `/v1/settings` e `PATCH /v1/settings/modules/{module_key}`; o Web altera via Server Action em `web/src/app/(command)/actions.ts`.

Persistência atual: JSON em `guild_settings`, não uma tabela normalizada de módulos. Isso preserva compatibilidade e defaults antigos, mas limita consultas, versionamento e invalidação entre processos.

### 5.2 RBAC e identidade

`choque/rbac.py`, `choque/identity.py`, `choque/identity_queue.py`, `command_center/security.py` e páginas `identity/*` implementam perfis, permissões, OAuth, identidade canônica, headers de guild e reconciliação. Tabelas principais: `rbac_bindings`, `access_profiles`, `access_profile_permissions`, `member_access_profiles`, `member_permission_overrides`, `member_identity_events`, `identity_reconciliation_jobs`, `identity_reconciliation_job_items`, `web_access_events`.

### 5.3 Segurança, auditoria e retenção

`choque/security.py`, `choque/audit.py`, `cogs/security_system.py`, `SECURITY.md` e páginas `security/audit` tratam lockdown, sessões, retenção, auditoria Discord, claims e hash. Tabelas: `audit_logs`, `audit_delivery_claims`, `security_events`, `security_session_revocations`, `security_discord_audit_snapshots`, `internal_request_nonces`, `integrity_findings`.

### 5.4 Sincronização Discord e outboxes

`choque/rank_sync.py`, `choque/web_outbox.py`, `cogs/rank_sync_system.py`, `cogs/member_sync.py` e `cogs/adv_publication.py` tratam efeitos externos. A tabela `web_action_outbox` contém estado/lease/tentativas e a sincronização deve ser idempotente. O worker continua sendo um ponto de atenção: ele reconcilia cargos, tags, unidades, qualificações, registro e recrutamento, inclusive estados criados por decisões Web.

### 5.5 Command Center e BFF

`command_center/app.py` é um arquivo grande que combina modelos de request, rotas, RBAC e serialização. `command_center/services.py` recebe o mesmo grafo de services do bot. O Web usa `web/src/lib/api.ts`, `access.ts`, `identity.ts`, Auth.js e Server Actions. A regra arquitetural documentada é Web -> API -> banco; não há acesso Web direto ao SQLite.

### 5.6 Source cutover, guild vinculada e visitor access

`choque/source_cutover.py` impõe read-only/writable e resolve guild canônica/destino; `choque/visitor_access.py` define visibilidade. Esse controle é uma dependência indireta de recrutamento e ponte de cursos. O contrato de guild de dados e guild de autorização precisa permanecer separado.

### 5.7 Banco, migrations e backup

`choque/database.py` contém `MIGRATION_001` até `MIGRATION_085`, abre SQLite com WAL/foreign keys, usa transações e `BEGIN IMMEDIATE` em trechos críticos e registra `schema_migrations`. `choque/backups.py`, `scripts/backup_database.py` e `docs/BACKUP_RESTORE_RUNBOOK.md` definem backup/restore. Não há trigger/procedure SQL externo relevante no checkout; regras são aplicadas pelos services e constraints/índices.

### 5.8 Scripts e legado

`scripts/` contém provisionamento, layout, imports, backfills, auditorias, validações live e deploy helpers. Esses scripts podem chamar serviços ou Discord diretamente e não são automaticamente protegidos pelo guard do FastAPI/cog. `legacy/` contém cogs e banco antigos, mas não aparece na tupla `COGS` atual nem no caminho padrão de inicialização.

## 6. Árvore de dependências real

```text
Database / Settings / Audit / RBAC / Identity / Security
             |
             +--> Members / Personnel / Blacklist
             |       |
             |       +--> Registration
             |       +--> Career / Ranking / Officer requirements
             |       +--> Tags / Special units
             |
             +--> POINT (shifts, voice, hours)
             |       +--> Activity
             |       +--> Patrols / Operations
             |       +--> Ranking (flag dependency atual)
             |
             +--> Training / Course system
             |       +--> Course bridge / reminders / announcements
             |       +--> Officer requirements
             |
             +--> Recruitment
             |       +--> Recruitment AI
             |       +--> Tickets / onboarding / Registration
             |
             +--> Requests
             +--> Tickets / Transfers
             +--> Discipline / ADV
             +--> Financial
             +--> Status

Discord effects <--- Rank sync / WebActionWorker / audit delivery / notification outboxes
```

Classificação:

- **Obrigatória:** Database, settings, audit e RBAC para praticamente todo service; POINT para PATROLS/ACTIVITY/RANKING conforme regra de negócio; TRAINING para COURSE_BRIDGE; RECRUITMENT para RECRUITMENT_AI.
- **Opcional:** AI, ponte entre guilds, auxílio financeiro, status e unidades especiais para o núcleo de cadastro.
- **Indireta:** members/identity são compartilhados por quase todos; rank sync é efeito externo compartilhado e não deveria ser desligado junto com um domínio sem política explícita.
- **Compartilhamento de tabela:** members, audit_logs, guild_settings, ranks, personnel_actions, outboxes e domain_events.
- **Compartilhamento de service:** audit, settings, members, rank sync, outbox e RBAC aparecem em múltiplos módulos.

## 7. Estado atual das flags e lacunas

O registro local atual contém 17 flags:

| Flag | Dependência declarada | Tipo | Impacto principal |
| --- | --- | --- | --- |
| `REGISTRATION` | — | funcional | portaria/cadastro |
| `POINT` | — | funcional | shift/ponto |
| `REQUESTS` | — | funcional | solicitações |
| `CAREER` | — | funcional | carreira/oficialato |
| `DISCIPLINE` | — | funcional | disciplina/ADV |
| `TRAINING` | — | funcional | formação/cursos |
| `ACTIVITY` | `POINT` | funcional | atividade/ausência |
| `RANKING` | `POINT` | funcional | ranking |
| `RECRUITMENT` | — | funcional | recrutamento |
| `TICKETS` | — | funcional | tickets |
| `PATROLS` | `POINT` | funcional | patrulhas |
| `FINANCIAL` | — | funcional | financeiro |
| `TAGS` | — | funcional | tags |
| `SPECIAL_UNITS` | — | funcional | unidades especiais |
| `STATUS` | — | funcional | status |
| `RECRUITMENT_AI` | `RECRUITMENT` | opcional | análise IA |
| `COURSE_BRIDGE` | `TRAINING` | integração | ponte de qualificações |

Lacunas identificadas:

1. O registro de flags não cobre separadamente `PERSONNEL`, `IDENTITY`, `RANK_SYNC`, `NOTIFICATIONS`, `COURSE_REMINDERS`, `DISMISSALS`, `SECURITY`, `AUDIT`, `WEB_OUTBOX` ou `SOURCE_CUTOVER`; esses são serviços transversais e não podem ser desligados como se fossem telas.
2. Nem todo endpoint foi mapeado para uma flag. Dashboard, settings, identity, security, audit e inbox agregador continuam acessíveis mesmo que uma fonte esteja OFF; isso precisa ser uma decisão de contrato, não um efeito acidental.
3. Alguns jobs de recuperação/outbox continuam processando estados persistidos quando o domínio está OFF. Isso evita perda de efeitos já confirmados, mas não é equivalente a desligamento absoluto.
4. Scripts operacionais podem chamar services diretamente e não passam pelo guard de API ou Discord.
5. Cache é local ao processo e tem TTL curto; dois processos podem observar estados diferentes por até a janela de cache.
6. A sidebar Web é permission-based e não é automaticamente flag-based.
7. A flag é JSON em `guild_settings`, sem histórico próprio de versão/alteração além de `audit_logs`.

## 8. Fluxos críticos e caminhos alternativos

### Cadastro/recrutamento

```text
Web público/OAuth ou painel Discord
 -> recruitment/registration service
 -> valida identidade, blacklist, guild e versão
 -> transaction SQLite
 -> audit + member_application/recruitment history
 -> web_action_outbox ou recruitment_notification_outbox
 -> worker
 -> cargo, mensagem, DM, card ou sala Discord
```

Alternativas encontradas: submissão Web, callback Discord, decisões administrativas Web, listeners de entrada/saída, retry de outbox e scripts de requeue/backfill.

### Ponto/patrulha

```text
entrada/saída de voz ou botão de painel
 -> ShiftService com lock por membro
 -> shifts/segments/voice_events
 -> validação de jornada e progresso
 -> Activity/Operations/Career leem o estado
 -> painel, relatório, notificação ou progressão
```

O caminho de voz é independente da rota HTTP. Desligar somente a API não desliga o listener do Gateway.

### Curso/qualificação

```text
admin cria catálogo/regra/agenda
 -> classe/inscrição/presença/avaliação
 -> conclusão e qualification_changes
 -> qualification role/outbox
 -> Course Bridge opcional entre guilds
 -> lembrete/anúncio com snapshot e retry
```

### Decisão com efeito Discord

```text
callback Web/Discord
 -> valida RBAC + expected_version
 -> transaction e auditoria
 -> outbox durável
 -> claim/lease/retry
 -> efeito REST Discord
 -> marcador de conclusão
```

Esse padrão significa que uma flag desligada depois do commit não deve desfazer automaticamente o efeito externo já confirmado.

## 9. Impacto, bugs de desligamento e reativação

| Módulo | Impacto OFF | Possíveis bugs ao desativar | Possíveis bugs ao reativar |
| --- | --- | --- | --- |
| POINT | novas marcações/consultas falham; horas deixam de atualizar | shifts ativos ficam abertos; progresso e carreira ficam defasados; listener pode ignorar flag | fechamento tardio, dupla contagem, grace expirado e backlog sem política |
| PATROLS | prontidão/composição/ocorrências indisponíveis | filas e patrulhas ficam em estado intermediário; jobs de comandante podem continuar | recomposição duplicada, tempo mínimo inconsistente, mensagens obsoletas |
| ACTIVITY | analytics e fechamento suspensos | snapshots faltantes e desligamentos pendentes | lote antigo pode desligar membro depois de mudança de status |
| MEMBERS | diretório e mutações de efetivo indisponíveis | quase todos os módulos perdem fonte canônica | conflitos de identidade e reconciliação atrasada |
| REGISTRATION | novas fichas/decisões bloqueadas | candidatura aguardando, cargos/outbox já confirmados continuam | reaplicação de decisão antiga ou sobrescrita de reset se não houver versão |
| BLACKLIST | risco de aceitar identidade bloqueada | entradas não avaliadas e findings atrasados | aprovação posterior sem rechecagem atômica |
| RECRUITMENT | campanha e candidaturas não avançam | formulário aberto com API bloqueada; tickets/DMs acumulam | reprocessamento de notificações e decisões vencidas |
| RECRUITMENT_AI | análises novas param; avaliação humana continua | jobs em execução e resultados parciais | reanálise duplicada ou contexto/rubric diferente |
| CAREER/RANKING | progressão, oficialato e ranking param | mudança de patente aguardando, cargo externo divergente | progressão retroativa ou dupla notificação |
| DISCIPLINE | novas decisões/consultas bloqueiam | expirações e publicações atrasam; punição não deve ser apagada | mensagens duplicadas/ADV fora de ordem sem marcador |
| TRAINING | inscrições, conclusão e agenda bloqueiam | presença/conclusão parcialmente registrada; curso iniciado segue | backlog de presença/retry, qualificação duplicada |
| COURSE_BRIDGE | propagação entre guilds para | fonte e destino divergem; deliveries acumulam | eco de evento, concessão repetida ou revogação fora de ordem |
| REQUESTS | novas decisões bloqueiam | solicitação aprovada pode já ter aplicado efeitos; fila parada | aplicação repetida se não houver idempotência |
| TICKETS | criação/decisão/salas param | sala aberta sem projeção, transferência aguardando | ticket antigo reaberto ou decisão repetida |
| TAGS | novas solicitações/confirmations param | DM/outreach e cargo podem ficar divergentes | tag histórica reaplicada ou responsável duplicado |
| SPECIAL_UNITS | candidaturas/membership param | membership e cargo podem divergir | role sync atrasado e rank floor reaplicado |
| FINANCIAL | novos lançamentos/notificações param | ledger e destaques ficam congelados | reconciliação de honras duplicada |
| STATUS | status visível e notificações congelam | dashboard pode mostrar estado obsoleto | override vencido ou alerta antigo reenviado |

### Transições e concorrência

- Uma operação que passou pelo guard antes do toggle pode terminar; o toggle não cancela automaticamente coroutine, transação SQLite ou chamada REST em andamento.
- Uma operação que chega depois do toggle deve falhar antes de tocar a regra de negócio; nos endpoints protegidos, o guard está centralizado na autenticação.
- Não há mecanismo geral de generation token por módulo. Para operações longas, o plano precisa decidir entre permitir conclusão atômica, abortar em pontos seguros ou concluir e deixar o efeito em outbox.
- O `BEGIN IMMEDIATE`/locks protegem transações, não cancelam jobs já executando.
- O cache local de 2s pode permitir uma janela de decisão com estado antigo; invalidação cross-process não está implementada.

## 10. Matriz de compatibilidade

| Combinação | Política planejada |
| --- | --- |
| `POINT=OFF` e `ACTIVITY=ON` | bloquear: atividade não tem fonte nova confiável |
| `POINT=OFF` e `PATROLS=ON` | bloquear: patrulha depende de presença/progresso |
| `POINT=OFF` e `RANKING=ON` | bloquear por dependência declarada; permitir somente leitura histórica se explicitamente suportado |
| `TRAINING=OFF` e `COURSE_BRIDGE=ON` | bloquear: não criar novos eventos de ponte |
| `RECRUITMENT=OFF` e `RECRUITMENT_AI=ON` | bloquear: AI não possui fluxo primário válido |
| `RECRUITMENT=OFF` e `TICKETS=ON` | permitir tickets gerais, mas bloquear operações de recrutamento e mostrar aviso |
| `REGISTRATION=OFF` e `CAREER=ON` | permitir leitura/histórico; bloquear mutações que exigem identidade/cadastro atual |
| `TRAINING=OFF` e `CAREER=ON` | permitir carreira até onde não depende de curso; revalidar requisitos de oficialato |
| `STATUS=OFF` com qualquer módulo | permitir, com dashboards marcados como dados congelados |
| `SECURITY/AUDIT/RBAC=OFF` | nunca permitir; são controles transversais obrigatórios |

Dependências de flag devem ser declaradas no registro, mas dependências de dados compartilhados precisam de validação de domínio. Uma flag não deve ser usada para mascarar falha de RBAC ou segurança.

## 11. Plano técnico recomendado antes de nova implementação

### Arquitetura de flags

1. Manter um catálogo único tipado, com chave estável, nome, descrição, categoria, dependências, classificação e política de desligamento.
2. Separar `toggleable domain module` de `mandatory platform capability`.
3. Expor `is_enabled`, `require_enabled`, `catalog` e uma operação transacional de alteração; nenhum cog/route deve consultar JSON diretamente.
4. Centralizar o guard de API no ponto de autenticação, mas manter guard explícito em callbacks Discord, listeners e workers.
5. Mapear cada rota, listener, job, script e outbox para uma política: `BLOCK_NEW`, `DRAIN_EXISTING`, `CONTINUE_RECOVERY` ou `ALWAYS_ON`.

### Backend

- Retornar erro estável `503 MODULE_DISABLED` para mutação/consulta operacional bloqueada, sem vazar dados sensíveis.
- Executar a checagem depois de resolver guild/identidade/RBAC e antes da regra de negócio.
- Revalidar a flag dentro da transação para operações de alto risco e incluir `expected_version` quando houver edição concorrente.
- Nunca confiar apenas no frontend ou no menu escondido.
- Dar tratamento específico aos endpoints agregadores: dados parciais devem indicar a origem OFF.

### Frontend

- O settings deve mostrar estado, descrição, dependências, último ator/horário e impacto resumido.
- Menus, páginas e botões devem ser ocultados/desabilitados apenas como UX; a API continua sendo a autoridade.
- Tratar `503 MODULE_DISABLED` com mensagem clara, estado de retry e revalidação de catálogo.
- Não renderizar dados como ativos se o endpoint retornou módulo desabilitado.

### Jobs, workers e webhooks

- Cada loop deve declarar se pausa geração nova, drena filas já confirmadas ou continua recuperação.
- Workers devem verificar flag antes de criar novo trabalho e novamente antes de dispatch externo.
- Não descartar outbox já commitada sem política de cancelamento auditada.
- Usar idempotência, lease, marcador de conclusão e backoff; o toggle não pode gerar duplicidade ao reativar.
- Scripts manuais precisam de uma função de guard compartilhada ou de uma política explícita de bypass administrativo.

### Banco, cache, permissões e auditoria

- A solução compatível atual usa `guild_settings.module_flags`; uma tabela dedicada só deve ser criada se forem necessários histórico próprio, consulta relacional ou atualização concorrente mais forte.
- Toda mudança deve ser transacional, idempotente e auditada com antes/depois, ator, guild, motivo, dependências e correlation id.
- Cache local pode permanecer curto, mas o plano final deve escolher invalidação por processo, versão na linha de configuração ou TTL assumido formalmente.
- Somente `settings.manage`/perfil administrativo deve alterar flags; leitura pode depender do contexto da guild.
- Auditoria e segurança são sempre-on e não podem depender da flag que estão registrando.

### Desligamento

- Bloquear novas entradas primeiro.
- Permitir conclusão atômica de transação já iniciada, salvo domínio que exija abort seguro.
- Marcar filas existentes como `DRAINING`/`PAUSED` conforme a política.
- Não apagar registros, mensagens, históricos ou cargos já confirmados.
- Exibir impacto e dependentes antes da confirmação.

### Reativação

- Reativar não deve presumir que todo o passado será recalculado.
- Cada módulo precisa declarar se há backfill, replay de outbox, reconciliação limitada ou somente processamento novo.
- Revalidar identidade, status, blacklist, versão e dependências antes de aplicar dados antigos.
- Registrar a janela OFF e a política usada para o backlog.

### Rollback

- Preservar o diff local e criar um patch reversível antes de qualquer integração.
- Preferir desligar a flag problemática e pausar efeitos externos a restaurar banco destrutivamente.
- Não usar `git reset --hard`, `clean` ou sobrescrita de arquivos locais desconhecidos.
- Se houver migration futura, testar backup/restore e migration reversa em cópia; não executar em produção sem autorização.
- Em regressão de runtime, restaurar somente o arquivo/feature afetado, manter schema compatível e validar `main.py --check`, suíte focada e outbox.

## 12. Plano de implementação em fases

1. **Fase A — contrato:** fechar catálogo, classificação, dependências, códigos HTTP, política por job e comportamento dos agregadores.
2. **Fase B — serviço central:** consolidar registry/service/cache/auditoria e testes unitários/concor­rência.
3. **Fase C — guards:** cobrir APIs, callbacks Discord, listeners, workers, outboxes e scripts autorizados.
4. **Fase D — painel:** settings Discord e Web, UX de dependência, impacto, confirmação e erro 503.
5. **Fase E — jobs/backlog:** implementar pausa/drenagem/recovery por módulo, com leases e idempotência.
6. **Fase F — ensaio:** todas ativas, cada flag OFF individualmente, combinações inválidas, restart, backlog e reativação.
7. **Fase G — revisão:** busca reversa final, diff, segurança, testes completos e aprovação explícita antes de qualquer promoção.

Nesta rodada, as fases não foram iniciadas como implementação. O código local de flags existente deve ser tratado como protótipo avançado até que as lacunas acima sejam fechadas.

## 13. Plano detalhado de testes

### Unitários

- catálogo: chaves únicas, defaults true, dependências acíclicas rejeitadas;
- enable/disable idempotente, normalização de chave e erro para módulo desconhecido;
- dependente ativo impede desligamento do pai;
- dependência OFF impede ativação do filho;
- auditoria contém ator, guild, antes/depois, motivo e correlation id;
- cache retorna cópia, expira e invalida após escrita.

### API e RBAC

- cada rota de cada família mapeada retorna `503 MODULE_DISABLED` quando apropriado;
- dashboard/aggregators têm contrato explícito para fonte OFF;
- usuário sem `settings.manage` não altera flag;
- guild de dados e guild de autorização continuam separadas;
- corrida toggle/request não permite mutação após a barreira definida;
- erro não expõe segredo, token, SQL ou stack trace.

### Discord

- cada botão/modal/select dos 22 cogs relevantes é bloqueado;
- listeners de join/remove/voice obedecem política declarada;
- views antigas exibem estado seguro após restart;
- resposta é efêmera e não duplica interação;
- toggling durante callback não deixa estado parcial não auditado.

### Jobs/outbox

- loop OFF não cria novo trabalho;
- trabalho já commitado drena ou pausa conforme contrato;
- restart recupera lease sem duplicar efeito;
- falha parcial em uma unidade/mensagem não bloqueia as demais;
- reativação processa somente a janela/backlog previsto;
- scripts manuais respeitam guard ou registram bypass.

### Banco e integração

- `quick_check`, foreign keys e migration 85 em cópia;
- concorrência com `BEGIN IMMEDIATE` e expected version;
- mensagens/cargos simulados confirmam idempotência;
- curso/recrutamento linked-guild confirma não haver eco;
- backup/restore e rollback do patch local.

### Gates finais

```text
pytest -q
ruff check .
compileall -q choque cogs command_center main.py
python main.py --check
cd web; npm test; npm run typecheck; npm run lint; npm run build
git diff --check
segunda varredura rg de entradas, flags, jobs, outboxes e chamadas diretas
```

## 14. Revisão crítica do próprio plano

- **Módulos esquecidos:** encontrados e separados em 18 funcionais + 8 transversais; `legacy/` e scripts foram incluídos como caminhos especiais.
- **Bypass de flag:** listeners, workers, outboxes e scripts não podem ser considerados cobertos apenas pelo guard FastAPI.
- **Dependência circular:** não foi observada no registry atual; dependências de dados como members/identity são compartilhadas e não devem ser convertidas automaticamente em flags filhas.
- **Cache antigo:** existe janela cross-process de TTL; precisa de decisão formal antes de operação crítica.
- **Jobs contínuos:** existem e precisam de política por tipo; recuperação de outbox deve continuar quando o efeito já foi confirmado.
- **Webhook/integração:** não foi encontrada família de webhook externa autônoma; OAuth/Discord/IA e scripts são os caminhos externos relevantes.
- **Corrida/transação:** locks e versões protegem várias operações, mas toggle não cancela coroutine em andamento.
- **Duplicidade/backlog:** risco real em tags, cargos, qualificações, mensagens, progressão, lembretes e análise IA; exigir idempotência e marcadores.
- **Todas ativas:** defaults permanecem true e os gates existentes passaram nas validações locais já registradas, mas o comportamento live não foi executado.

## 15. Evidências e arquivos-chave

- Composição dos serviços: `choque/services.py`, `choque/bot.py`.
- Persistência/migrations: `choque/database.py`.
- Flags: `choque/settings.py`, `choque/module_flags.py`, `cogs/config_ui.py`.
- Gate de API: `command_center/security.py`; rotas: `command_center/app.py`.
- Web: `web/src/components/app-shell.tsx`, `web/src/lib/api.ts`, `web/src/app/(command)/settings/page.tsx`, `web/src/app/(command)/actions.ts`.
- Workers: `choque/web_outbox.py`, `choque/recruitment_analysis.py`, `choque/audit.py`.
- Regras operacionais: `AGENTS.md`, `PROJECT_STATE.md`, `SESSION_HANDOFF.md`, `docs/adr/`, `docs/BACKUP_RESTORE_RUNBOOK.md`, `SECURITY.md`.
- Implementação de flags já existente e seus limites: `docs/MODULE_FLAGS_ARCHITECTURE.md`.

## 16. Critério para sair da análise

A análise está suficientemente fechada para planejar, mas a implementação futura só deve começar depois de:

1. resolver o remoto 404 ou aceitar formalmente a base local;
2. separar/identificar todos os diffs locais, incluindo os que não pertencem às flags;
3. aprovar as políticas `BLOCK_NEW`, `DRAIN_EXISTING`, `CONTINUE_RECOVERY` e `ALWAYS_ON` por módulo/job;
4. decidir se os 18 módulos funcionais serão todos toggleáveis ou se alguns permanecerão sempre ativos;
5. fechar contrato de agregadores, cache cross-process e reativação/backfill;
6. executar a segunda varredura após qualquer implementação;
7. obter autorização separada para commit, push, deploy, migration, restart ou produção.

Até lá, o estado seguro é manter tudo local, defaults ativos e nenhum efeito externo.
