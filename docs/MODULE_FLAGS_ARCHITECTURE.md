# Mapa e arquitetura de módulos — Feature Flags

## Estado do checkout auditado

O checkout está na branch `Desenvolvimento`, no commit local `ae3f2c0`, com o
ref local `origin/Desenvolvimento` no mesmo SHA. O `git fetch origin --prune`
falhou com `Repository not found`; portanto a versão atual do GitHub não pôde
ser confirmada. Nenhum pull, commit, push, merge, deploy, migration de produção
ou alteração no Discord foi executado.

Existiam alterações locais não relacionadas em `uv.lock` e artefatos de log/build;
elas foram preservadas. O banco, `.env`, tokens e logs reais não foram lidos.

## Arquitetura encontrada

O projeto é um monólito modular com uma fonte transacional única:

| Camada | Local | Responsabilidade |
| --- | --- | --- |
| Composição/runtime | `main.py`, `choque/bot.py` | Carrega SQLite, serviços, cogs, workers e sincronização Discord. |
| Domínio | `choque/*.py` | Regras transacionais, validações, outbox e consultas. |
| Adaptador Discord | `cogs/*.py` | Painéis persistentes, botões, selects, modais e loops `discord.py`. |
| API | `command_center/app.py`, `command_center/security.py` | FastAPI, autenticação assinada, RBAC, rate limit e DTOs. |
| Web/BFF | `web/src/app`, `web/src/lib/api.ts` | Next.js Server Components/Actions; nunca acessa banco ou Discord diretamente. |
| Persistência | `choque/database.py` | SQLite WAL, foreign keys, `BEGIN IMMEDIATE`, lock de escrita e 85 migrations versionadas. |

O fluxo normal é `painel Web/Discord → API ou callback → serviço de domínio →
transação SQLite → auditoria/outbox → worker Discord`. A autorização é derivada
do RBAC no banco em cada requisição Web; esconder menu nunca é uma barreira de
segurança.

## Módulos funcionais identificados

| Módulo | Código principal | Persistência/efeitos |
| --- | --- | --- |
| Cadastros/Portaria | `members.py`, `registration_gate.py`, `member_commands.py` | `members`, `member_applications`, `registration_gate_*`, cargos/apelido e auditoria. |
| Bate-ponto | `shifts.py`, `shift_commands.py` | `shifts`, `shift_segments`, `voice_events`, ajustes e painéis. |
| Solicitações | `requests.py`, `request_commands.py` | `administrative_requests`, decisões, encerramento de ponto e outbox. |
| Carreira/Oficialato | `career.py`, `career_commands.py`, `officer_requirements.py` | `ranks`, `personnel_actions`, regras/eventos de progressão, candidaturas e notificações. |
| Disciplina/ADV | `discipline.py`, `discipline_commands.py`, `adv_publication.py` | ocorrências, punições, ADVs, suspensão, projeções de mensagens e auditoria. |
| Treinamentos/Cursos | `training.py`, `course_system.py`, `training_commands.py` | catálogo, turmas, inscrições, presença, avaliações, qualificações e lembretes. |
| Atividade/Relatórios | `activity.py`, `activity_analytics.py`, `activity_commands.py` | snapshots, ausência, metas, analytics e consultas de relatório. |
| Ranking | `operations.py`, `personnel_commands.py` | consultas de horas/pontos e ranking apresentado nos painéis. |
| Recrutamento | `recruitment.py`, `ticket_commands.py`, `command_center/app.py` | campanhas, formulários versionados, respostas, integridade, decisões e histórico. |
| Atendimento/Tickets | `tickets.py`, `ticket_commands.py` | salas privadas, participantes, eventos, transcritos e outbox. |
| Patrulhas | `duty_patrols.py`, `operations.py`, `operations_commands.py` | fila, composição, presença, viaturas, comandante e flags operacionais. |
| Auxílio financeiro | `financial_aid.py`, `financial_aid_commands.py` | projetos, contribuições, despesas, honras, certificados, notificações e PIX mascarado. |
| Central de Tags | `tags.py`, `tag_commands.py` | solicitações, fila, confirmação, cargos, outreach e notificações. |
| Unidades Especiais | `special_units.py`, `special_unit_commands.py` | recursos, candidaturas, membros, cargos e eventos. |
| Status operacional | `status.py`, `status_commands.py` | componentes, overrides, eventos e notificações. |
| Análise IA | `recruitment_analysis.py`, telas de IA de recrutamento | jobs/resultados/feedback versionados; provider opcional e desativado por padrão. |
| Ponte de qualificações | `course_bridge.py`, `course_bridge_system.py` | ledger, entregas entre guilds, auditoria e cargos; opt-in separado. |

Infraestrutura que não é desligável por essas flags: configuração/RBAC,
identidade, segurança, auditoria, migrações, recuperação da outbox e conclusão
de estados já persistidos. Isso evita deixar dados em estado intermediário.

## Pontos de execução e automações

- Discord: callbacks dos cogs são a entrada de cadastros, ponto, solicitações,
  carreira, disciplina, cursos, atividade, tickets, recrutamento, tags,
  patrulhas, finanças, status e unidades.
- Web: as páginas em `web/src/app/(command)` chamam endpoints `/v1/*` por
  Server Actions; recrutamento público usa endpoints `/v1/recruitment/*` com
  identidade de candidato.
- API: `command_center/security.py` autentica a chamada, resolve RBAC e aplica
  o gate de módulo antes do handler para rotas de ponto, patrulha, carreira,
  disciplina, treinamento, atividade, recrutamento, portaria, tickets e
  solicitações.
- Workers duráveis: `web_outbox.py`, `recruitment_analysis.py`, entrega de
  auditoria, sincronização de identidade/cargos, loops de cursos, carreira,
  atividade, operações, tags, status, finanças e segurança.
- Recuperação: `ChoqueBot.setup_hook`, listeners `on_ready`, claims/leases e
  migrations reconstroem painéis e continuam tarefas necessárias a registros
  já existentes.

## Arquitetura da flag

`choque/settings.py` mantém o registry `MODULE_REGISTRY`, com chave estável,
nome, descrição, categoria e dependências. `MODULE_DEFAULTS` deriva desse
registry e mantém todos os módulos ativos quando não há configuração gravada.

`ModuleFlagService` é a única porta para consultar/alterar flags. O estado é
persistido como JSON em `guild_settings.setting_key='module_flags'`, escolha
compatível com o schema atual e sem migration destrutiva. A alteração é
transacional, auditada como `MODULE_ENABLED`/`MODULE_DISABLED` e idempotente.

O cache é por processo, tem TTL de dois segundos e é invalidado imediatamente
após escrita. Assim, o bot e a API podem compartilhar o SQLite sem consulta a
cada linha de negócio, mantendo uma janela máxima curta para alterações feitas
por outro processo.

Dependências atuais: `PATROLS`, `ACTIVITY` e `RANKING` dependem de `POINT`;
`RECRUITMENT_AI` depende de `RECRUITMENT`; `COURSE_BRIDGE` depende de
`TRAINING`. O serviço recusa desligar um módulo que ainda tenha dependentes
ativos e recusa reativar dependente cujo pai esteja desligado.

## Interfaces administrativas

- Discord: `Configurações → Módulos` no painel persistente existente, com estado,
  descrição e dependências; somente `settings.manage` altera.
- Web: `Configurações → Módulos do sistema`, servido por `GET /v1/settings` e
  alterado por `PATCH /v1/settings/modules/{module_key}`. O endpoint reutiliza
  o OAuth/BFF, assinatura interna, RBAC, step-up/lockdown e auditoria existentes.
- API: rotas autenticadas de domínio são bloqueadas com `503` quando o módulo
  está inativo ou em manutenção. Endpoints de segurança, identidade,
  configuração e auditoria continuam acessíveis para recuperação administrativa.

## Resultado da implementação local

Arquivos funcionais alterados: `choque/settings.py`, `choque/module_flags.py`,
`command_center/security.py`, `command_center/app.py`, `web/src/app/(command)/actions.ts`,
`web/src/app/(command)/settings/page.tsx` e os cogs de atividade, carreira,
configuração, ponte, unidades especiais, status e tags.

Testes acrescentados/corrigidos cobrem defaults ativos, persistência,
idempotência, auditoria, dependências, catálogo, painel Web e bloqueio de rota
API. A documentação da Fase 10 anterior continua válida como histórico, mas
este documento registra o registry expandido e a integração atual.

## Limitações e atenção futura

1. O remote GitHub está indisponível neste checkout (`404`), portanto a análise
   de atualidade ficou limitada ao commit local e aos refs locais.
2. O schema continua usando JSON em `guild_settings`, não uma tabela
   `system_modules`; uma tabela dedicada só é justificável se forem necessários
   rollout por ambiente, targeting, percentual ou histórico próprio.
3. O Web não remove automaticamente todos os links da sidebar por flag; a API é
   a barreira efetiva e a tela recebe indisponibilidade. A ocultação visual pode
   ser adicionada depois sem tratá-la como autorização.
4. Workers de recuperação e outbox deliberadamente continuam concluindo ações
   já persistidas. Desligar uma flag impede novas entradas/processamento novo,
   mas não abandona uma transação ou notificação já aceita.
5. Scripts operacionais executados manualmente continuam exigindo controle
   próprio; não devem ser usados como bypass da aplicação sem uma flag/guard
   explícita adicional.

## Como adicionar um módulo

Adicionar uma entrada a `MODULE_REGISTRY`, declarar dependências reais, definir
o dono dos callbacks/rotas e adicionar o prefixo no mapeamento de
`module_for_api_path`. Em seguida, colocar `require_enabled` no helper de entrada
Discord correspondente, decidir quais workers tratam apenas registros novos e
adicionar testes ativo/inativo, dependência, persistência, permissão e restart.
O painel Discord e o painel Web passam a listar o módulo automaticamente.
