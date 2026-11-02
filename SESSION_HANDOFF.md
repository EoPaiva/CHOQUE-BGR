# SESSION_HANDOFF.md

## Checkpoint de abreviações — 02/11/2026

Correção CMD-G/DEV publicada, limitada a duas fontes e um prefixo no cadastro:
Comandante-Geral usa `[CMD-G] Nome [ID]`; cargo `1165150967608660008` usa
`[DEV] Nome`, sem ID visível, preservando ID cadastrado, patente e permissões.
Ausente/Reserva e o prefixo real `[S-CMD]` foram preservados. Backup e ensaio no
provedor, revisão independente, 79 testes, API200/schema103/dois heartbeats novos;
247 arquivos protegidos conferidos. Restart já concluído; não repetir instalação.

Paiva possui DEV, mas é dono do servidor. Discord impede o bot de renomeá-lo:
**definir manualmente `[DEV] Paiva`**. REST ainda mostrou `[CMD-G] Paiva [95]`.
Código/checkpoint somente no privado/Desenvolvimento; main e público preservados.
Recuperação e detalhes: `docs/NICKNAME_PREFIX_RELEASE_20261102.md`.

Ciclo de horas/102 e `.serena` continuam locais e não foram publicados neste corte.
O ciclo recebeu correção contra confirmação de encerramento obsoleta e testes;
retomar pelo seu ExecPlan, sem misturar com este deploy. Centrais/tickets do
checkpoint anterior permanecem publicados; indicação de atendentes e smoke humano
continuam pendentes. A fila do site não foi promovida.

### Histórico anterior preservado

## Checkpoint atual — 02/11/2026, 15:24 BRT

Centrais de Pendências e Entregas publicadas na Central Administrativa > Processos;
Pendências também disponível em Operações. Tudo por botões, seletores e formulários.
Cargo **🎫 Equipe de Tickets**, ID **1566877379215757563**, criado/configurado sem
permissões globais e sem atribuição automática. O autor mantém acesso ao próprio
ticket aberto; equipe depende do cargo. Fechamento e retenção anteriores preservados.
Dono e Administrador Discord mantêm a exceção da plataforma nos canais.

**Produção verificada:** delta de 14 fontes, 235 outros arquivos preservados,
restart em 02/11/2026 15:06:25 BRT, bot Online, API200, schema 103, integrity/FK e dois
heartbeats novos. Ensaio preservou todas as linhas antigas. Cinco salas atuais e
mais dois recursos privados têm ACLs verificadas; outras 116 ACLs permaneceram iguais.
Categorias compartilhadas mantidas. Registro antigo de painel aponta a canal ausente,
confirmado por REST; não houve recriação de canal/mensagem ou aviso em massa.
Smoke técnico somente leitura passou nas 13 fontes de Pendências e oito fluxos de Entregas.

**Git:** código ec7f44da309d796f36665f745eee2dcd7979d77d no privado/Desenvolvimento;
o checkpoint posterior contém os refinamentos operacionais e estes documentos.
Main 262d4bc e remoto público preservados. Ciclo local/102 e .serena não foram enviados.
217 testes amplos e 116 finais isolados passaram, além dos gates focais e revisão
independente. Suíte integral: 1.603 passed, 1 skipped e uma falha histórica do
fingerprint Security em choque/bot.py; a guarda não foi relaxada.

**Próximo passo:** proprietário indicar/atribuir atendentes; executar clique humano
nas centrais e comparar acesso ao próprio ticket vs sala alheia com membro comum
sem cargo. Teste humano ainda pendente; deploy e restart já concluídos, não repetir.
Planos completos: docs/ADMIN_CENTERS_EXECPLAN_20261102.md e
 docs/TICKET_ROLE_ACCESS_EXECPLAN_20261102.md. As seções abaixo são históricas.

Pendências: 13 fontes autorizadas, busca, filtros, paginação, responsável e prazo do
acompanhamento, confirmação/CAS/auditoria. Assumir acompanhamento não assume/aprova o
processo original. Curso/troca abrem o item exato além dos primeiros 100 resultados.
Revisão de ponto usa ShiftService.review_shift. REGISTRATION_ACCESS e
PATROL_COMMANDER_FLAG não têm decisão nativa nesta central; acompanhamento disponível,
abertura desabilitada com explicação. Sessão encerrada não é tratada como retomável.

Entregas mostra estados reais das filas e comprovantes por membro. Conferir no
Discord é somente leitura; não envia avisos, reage ou concede cargo. O item 5 do
estudo, escala por cobertura, foi apenas explicado. Fila Web e smoke humano anterior
de Orgs continuam separados; não foram concluídos ou promovidos por este lote.

Trabalho local não transportado: README.md, choque/bot.py, choque/database.py
(somente diferença 102), choque/rbac.py (hours.cycle.manage),
choque/effective_management.py, choque/shift_accounting_schema.py, choque/shifts.py,
cogs/effective_management_commands.py, cogs/shift_commands.py, tests/conftest.py,
tests/test_effective_management_ui.py, tests/test_shift_hour_cycles.py,
docs/SHIFT_HOUR_CYCLE_EXECPLAN.md e .serena. Preservar e validar o ciclo em corte
próprio antes de transportá-lo. Nunca usar git add indiscriminado, reset, clean ou force.

Stage interno: /home/user_discloud/_admin_centers_release_20261102_v1. Backups,
ZIP de código anterior e snapshot de ACLs ficam no provedor. Não transferir banco,
.env, tokens, backups ou logs. Não publicar pacote completo do checkout: runtime
contém deltas preservados. Migração 103 não depende da 102; omissão histórica 93 do
catálogo real foi preservada. Hashes AST conferiram no Python 3.14 remoto; build
usou 3.13, e 3.12 gera formato diferente. Não ignorar guardas para contornar drift.

Na outra máquina: conferir git status, branch e URLs. Com checkout limpo, executar
fetch do privado e pull --ff-only de Desenvolvimento; conferir SHA local/remoto.
Neste PC private é canônico e origin é público. Ler SESSION_HANDOFF e os planos das
centrais/tickets. Não repetir apply/restart; retomar pelo teste humano e indicação da
equipe. Não abrir segunda instância contra o mesmo SQLite. Autoridade é a URL privada
https://github.com/EoPaiva/CHOQUE-BGR.git, não o nome do remoto.

## Atual — menção, nome e reação das condecorações —02/11/2026

Pedido por screenshot200h: nome repetido, mencionar sempre o cargo Membro CHOQUE
e reagir clapping. Embed agora usa apenas a menção ao condecorado; content inclui
member_role_id canônico, allowed_mentions somente esse cargo. Verifica permissão
para ping; custom clapping disponível ou👏 antes de DELIVERED, retry no mesmo cartão.

35 testes relacionados passaram, Ruff e ensaio SDK aprovados; revisão independente
PASS. Builder aceita bases anteriores/posteriores às constantes existentes, com
guard contra alterações ignoradas. Apenas ActivityCommands publicado, schema101
e241 outras fontes/assets/config preservados. Restart03:56:18 BRT, Online/API200
e dois heartbeats novos. Backups e hashes no topo do plano das medalhas.

O cartão200h original1566701243425099839 foi editado, mantendo receipt e total, e
recebeu reação. Como editar não notifica o cargo, um único aviso com role+link foi
enviado:1566707557039472722, também com👏. REST confirmou conteúdo/reação após reparo.
O script repair_milestone_announcement.py é dry-run por padrão e deduplica o aviso
por histórico completo; não executar --apply novamente sem necessidade concreta.
Próxima ação: acompanhar concessões naturais; correção técnica e reparo real feitos.
Não precisa outro deploy/restart. Ciclo de horas local, main/site/backlog preservados.

## Atual — medalhas de bate-ponto200..1000h — 02/11/2026

Pedido explicitou criar cargos, consultar horas reais e entregar retroativamente.
Publicado apenas ActivityCommands por overlay de dois símbolos, preservando outros
241 arquivos e schema101. Nove cargos criados no servidor principal; um elegível200h
recebeu cargo (REST) e anúncio (DELIVERED). Nenhum elegível300h+.100h preservado:
12 receipts históricos e nove elegíveis atuais com cargo. Novas faixas cumulativas,
sem permissões, checagem REST por concessão e fila serial com2s de intervalo.

43 testes relacionados passaram; Ruff e ensaio SDK aprovados; revisão independente
PASS após corrigir revalidação do cargo durante fila, guard do DC2 no fechamento de
turno e isolamento do instalador. Não repetida suíte integral nem sanada a falha
preexistente de fingerprint Security. Runtime reiniciado03:30:35 BRT, Online/API200,
dois heartbeats novos; entrega200h comprovada. Não precisa novo deploy/restart.
Evidência/manifest/recuperação: `docs/ACTIVITY_MILESTONES_1000H_EXECPLAN.md`.

Próxima ação: acompanhar concessões naturais ao atingir marcos. Não simular horas
nem revogar condecorações antigas. A fila anterior do site e smoke humano de Orgs
continuam separados. Checkout tem trabalho local de ciclo de horas em README,
bot/database/effective_management/rbac/shift_accounting_schema/shifts, adaptadores,
fixtures/testes e docs/SHIFT_HOUR_CYCLE_EXECPLAN.md; preservado e excluído deste corte.
Reavaliar seus gates antes de commit/publicação próprios. .serena preservada.
Checkpoint somente privado/Desenvolvimento; main/público/backlog não promovidos.

## Atual — recusa no fluxo correto de TAG DC Orgs — 31/10/2026

O proprietário corrigiu o alvo pelo painel **Solicitar TAG DC Orgs**. A recusa
publicada em26/10 pertencia à Central de Tags MTA e não atendia a este pedido.
O fluxo real de Orgs existia somente no runtime: recuperados cinco módulos de Orgs,
registration_roles e migration99, com integração mínima em bot/services/database.
Não substituir o runtime pelo checkout: persistem outros deltas preexistentes.

Implementado: Recusar solicitação ao lado de TAG Aplicada no cartão específico;
motivo3–500, cargo aprovador REST revalidado, origem/mensagem/autoria canônicas,
PENDING com versão esperada e um único vencedor entre aprovação/recusa. REJECTED
libera novo pedido, não muda cargos nem envia DM; motivo fica no registro/auditoria.
Cartão sem ações após decisão, reparo visual durável e retry com backoff para cartões antigos.

Produção: overlay de cinco fontes aplicado após backup e ensaio da cópia real;
restart31/10/2026 12:39:54 BRT, schema101, Online/API200, dois heartbeats novos.
16 registros antigos preservados em todas as colunas originais; integrity/FK ok;
237 outros arquivos protegidos iguais. Evidência, hashes, recuperação e ponto exato:
`docs/ORG_TAG_REJECTION_20261031.md`.

Gates: 75 testes relacionados passaram; Ruff lint aprovado; revisão independente
do fluxo e do instalador aprovada. Suíte ampla anterior:1499 passed/1 skipped/2 failed;
um erro era fixture legada incompleta de shift_segments, corrigida e revalidada no
lote75; permanece a falha preexistente de fingerprint do instalador Security.
Não declarar a suíte inteira verde. Formatação herdada dos três módulos recuperados
foi preservada; não reformatar fontes de produção de carona.

Próxima ação: membro real solicita pelo painel; administrador abre Recusar, informa
motivo e confirma a decisão. Conferir cartão encerrado, auditoria e nova solicitação.
Não criar membros/decisões fictícios nem atribuir cargo para simular aceite humano.
Nenhum pedido estava pendente no preflight; não houve teste humano real nesta sessão.
Main/PR46/site/backlog não promovidos. Continuar pelo privado/Desenvolvimento e
conferir o SHA do checkpoint com git log/ls-remote. `.serena/` local preexistente preservada.

## Atual — ranking Top 50 e recusa administrativa de Tags — 26/10/2026

Escopo confirmado pelo proprietário: até 50 membros no Ranking de Horas, em páginas
de dez; administrador recusa solicitação de tag de organizações. Recusar direto no
cartão abre o formulário existente com motivo obrigatório e `tag.reject`, sem ampliar
permissões. Preservados cálculos, CAS, auditoria, notificação e sincronização de cargos.

22 testes focados passaram; Ruff/diff-check verdes. Revisão independente sem achados.
Suíte completa: 1.478 passaram, 1 ignorado, 1 falhou no ensaio antigo de release
`test_security_release_delta.py::test_idempotent_delta_still_verifies_payloads`.
Falha de fingerprint reproduzida isoladamente com teste/instalador/fontes idênticos
à base `eef2782`; não causada por este corte e não corrigida de carona.
Plano/evidência e comportamento de cartões antigos:
`docs/RANKING_TAG_REJECTION_20261026.md`. Após autorização "sobe", delta publicado
em duas fontes, preservando 239 outros arquivos: restart26/10 19:20:44 local,
Online/API200, dois heartbeats novos, schema100 íntegro e backup consistente.
Instalador/recuperação com revisão independente e 30 testes focados aprovados.
Evidência, hashes e rollback: `docs/RANKING_TAG_RELEASE_20261026.md`.
Smoke humano de paginação e recusa permanece pendente. Main/site/backlog não promovidos.
O checkout foi sincronizado antes deste trabalho com `private/Desenvolvimento` em
`eef2782`; o corte anterior de Invasões abaixo continua pendente de publicação.

## Atual — Invasões: Agendar e Participar — 07/10/2026

Novo pedido substitui a aprovação/setagem manual no fluxo principal. Painel admin:
Agendar operação, Ver operações, Mais opções. Agendar abre um formulário único de
favela/dia/horário e nome opcional; cria snapshots e inscrições abertas atomicamente,
importa o catálogo existente e publica todas as equipes/fotos no canal1557086496157077617.
O canal de membros recebe cartão persistente Participar por operação.

Participar aloca automaticamente MEMBER em equipe com vaga, informa equipe/frequência
e link das posições. Sem formulário, setagem ou aprovação humana fictícia. Cliques
repetidos são idempotentes; lotação não cria candidatura/posição. Permissões atuais,
cadastro canônico ACTIVE, recusas/retiradas e capacidade continuam protegidos.

Iniciar nas novas operações fecha inscrições e inicia em uma transação, exigindo
participante e todas as identidades válidas, sem checklist/lotação/posições especiais.
Marcador auditado INVASION_QUICK_SCHEDULED separa o início rápido do legado. Reabrir
inscrições só de CLOSED; CAS e escala preservados. Avançados/IDs legados continuam
disponíveis, sem voltar ao fluxo técnico como requisito para participar.

155 testes relacionados passaram; Ruff/diff-check e revisão independente PASS.
Evidência/plano: docs/INVASIONS_QUICK_FLOW_20261007.md. Quatro fontes do delta:
choque/invasion_operations.py, cogs/invasion_commands.py, cogs/invasion_ui.py,
cogs/invasion_publication.py. Sem schema/dependências/ACLs; preservar hotfix view=None,
tickets e scripts/full_release.py (artefato antigo não versionado).

Este corte está pronto em Desenvolvimento, mas NÃO foi implantado em produção.
Não promover backlog/main/PR46 nem alterar credenciais/serviços sem autorização própria.

## Atual — aprovação automática da escala / fotos — 07/10/2026

Implementação pronta em Desenvolvimento, validada; ainda sem deploy deste corte.
Candidaturas CANDIDATE recebem card no canal administrativo privado já configurado,
com Aprovar e escalar / Recusar persistentes. Aprovação humana e alocação MEMBER
livre são atômicas, com CAS, identidade canônica, preferências e capacidade. Sem
vaga: CONFIRMED aguardando vaga, sem promover líder/reserva nem substituir membros.
O menu anterior de aprovação usa o mesmo fluxo.

Briefing solicitado: 1557086496157077617 no guild1146622062895579186.
Cada equipe tem lista de titulares/reservas/lideranças e fotos reais do catálogo;
veículos e fotos gerais ficam em Apoio. Posições sem foto são explicitadas.
Atualização imediata após submissão/decisão e reconciliação30s, receipts persistidos,
recuperação de envio incerto pelo histórico completo, retry CAS após5min somente
com ausência comprovada e permissões REST atuais para ler histórico.

103 testes relacionados distintos passaram (42 domínio/runtime +61 publicação/UX/SDK),
Ruff/diff-check e revisão independente PASS. Fixtures sintéticas; sem Gateway real.
Plano/evidência: docs/INVASIONS_APPROVAL_SCALE_20261006.md.
Quatro fontes do corte: choque/invasion_operations.py, cogs/invasion_commands.py,
cogs/invasion_ui.py, cogs/invasion_publication.py. Não alterar schema/dependências/ACLs.
Preservar hotfix de view=None, tickets e scripts/full_release.py (não versionado).
Produção continua no checkpoint anterior até publicar este delta; não inferir nova
versão implantada a partir de health200 nem promover backlog/main/PR46.

## Hotfix atual — Enviar foto real / respostas sem botões — 06/10/2026

Proprietário autorizou corrigir/publicar o TypeError do SDK ao receber `view=None`.
Delta de uma fonte: `send_text` omite esse argumento quando não há view; mantém
respostas privadas/sem menções e views existentes. 54 testes relacionados passaram,
com oito regressões usando Webhook verdadeiro e só o transporte HTTP interceptado.
Ruff/revisão independente/ensaio remoto SDK2.7.1/cogs26/schema98 passaram.
Hotfix publicado; hash5c45c9c72a00e2324d48ed4fd8818a1262b0c3debf4c470991bba6ef4c4eb4a9.
36 fontes/config/fotos protegidos, ACLs/painéis/templates/tickets preservados.
Online/health200/heartbeat fresco após restart15:38:05 local (18:38:05UTC).
Evidência e backups: `docs/INVASIONS_TEXT_HOTFIX_20261006.md`.
Reabrir painel para interação humana; não promover backlog/main/PR46.

## Checkpoint atual — Invasões simplificadas publicadas — 06/10/2026

Publicação limitada explicitamente autorizada: simplificação de Invasões do commit
2797a53, oito fontes (incluindo utilitário de ACL) e 21 fotos. Não incluir backlog
de PR46, site ou dependências. Hotfix de tickets/transcrições preservado por hashes.
Ensaio isolado +96 testes focados +Ruff +revisão independente; produção Online,
health200, heartbeat avançando, schema98/integridadeok/FK0, dois painéis reais,
ACLs conferidas, CDD/JACARE ACTIVE e CoringasCDD50.

Categoria1557086487248502855; administração1555011347287384166;
participação1557086491329429564. Detalhes de canais, precondição do cargo de patente
apagado, backups e recuperação em `docs/INVASIONS_UX_RELEASE_20261006.md`.
Último restart17:46:23UTC. Main/PR46 não promovidos. Preservar o arquivo não
versionado `scripts/full_release.py`; não usar esse artefato incompleto para deploy.
Os checkpoints abaixo são históricos e não representam o estado deste corte.

> Checkpoint de publicação completa 05/10: alterações comitadas/enviadas em Desenvolvimento,
> PR46 aberto e mergeável. **Não houve merge/deploy**: npm audit bloqueia GHSA-vfj7-8cjw-p6xm
> (braces, somente ferramentas dev, sem patch); exceção específica solicitada e ainda pendente.
> Correções de promoção Web/cargos espelho e cleanup parcial do bot validadas e revisadas.
> Backend1328/1skip antes dos fixes finais; API63/lifecycle7/incremental22; Web192/navegador14;
> build/typecheck/lint/check/secret-scan/pip-audit aprovados. Plano/evidência: docs/FULL_RELEASE_20261005.md.
> Runtime existente preservado: Online/API200/heartbeats recentes, banco98 íntegro, backup fresco.

> Atualização de autoridade em 05/10/2026: publicar toda Desenvolvimento e mudanças
> locais, com verificação de erros; exceção expressa ao gate operacional autorizada.
> Plano vigente: `docs/FULL_RELEASE_20261005.md`. As restrições históricas abaixo de
> não publicar backlog foram substituídas somente para este corte.

## Invasões simplificadas — pronto localmente em Desenvolvimento — 01/10/2026

Última autorização: **deixar pronto em Desenvolvimento**. Não criar branch/PR, fazer push,
promover main, deploy ou alterar canais do Discord real neste corte. Agenda cancelada e excluída.
Plano vivo: `docs/INVASIONS_UX_CHANNELS_CONTINUATION.md`.
CDD: Coringas50 confirmado pelo proprietário; fotos originais21 catalogadas em assets/invasions.
Menus por nomes, wizard multi-favela, painéis separados e provisionador de canais/ACL preparados.
Validação final: 104 testes passaram, 1 skip de symlink Windows e 9 avisos de depreciação;
Ruff/format/compileall passaram. Evidência/revisão/limitações registradas no plano.
Alterações ainda sem commit/push; nenhum banco/canal real ou serviço foi alterado neste corte.
Checkout: CHOQUE-BGR-Desenvolvimento, branch Desenvolvimento. Produção abaixo é a release anterior,
não evidência da publicação da nova simplificação.

## Invasões + CERBERUS — produção publicada — 30/09/2026 (01/10 UTC)

PR #45 integrado por squash à main `262d4bc8b199bb9468072fb5546f8e2c934ff249`.
Somente Invasões/CERBERUS e reparo mínimo de dependências Web; 40 commits históricos excluídos.
Next/eslint-config-next16.3.8 e patches brace-expansion/undici; auditoria npm zero.
Security gate `36794311878` completo e CodeQL `36794311872` aprovados: 1.170 backend,
192 Web; typecheck/lint/build/bootstrap e auditorias verdes. Revisão independente PASS.

Discloud: delta aprovado de 15 arquivos aplicado por manifesto/preimagens/proof; nenhum pacote
completo sobre o runtime divergente. Reinício observado `2026-10-01T00:14:29.429493773Z`;
Online, API HTTP200, banco98 quick_check=ok/fk=0 e heartbeat recente nas duas guilds.
Central restrita: canal `1555011347287384166`, mensagem `1555011349065498786`, cinco botões
persistentes conferidos por fetch; ACL exata antes da ativação. Sem operações/membros fictícios.

Site: Vercel `dpl_3xQvmfoSBSmKmJUUi8Vz7UW6SvDB` promovido no projeto web da conta EoPaiva;
`choquebgr.online` e `/recrutamento` HTTP200. Fontes preservadas na base que já estava publicada
`2d71185f44aa8f547d4fd98d6ad0837835817217`, alterando somente package.json/lock do reparo
`2464c73` (Desenvolvimento `a81f8e5`); não publicar telas extra da main/backlog por acidente.
Rollback Web: deployment anterior `dpl_4Y3dFhptk2YxEXT8faNWLamiS5KF` (reintroduz dependências
vulneráveis; somente para recuperação emergencial autorizada).

Recuperação: backup SQLite fresco `data/security_backups/choque_bgr-before-invasions-20261001T000656Z.db`,
schema94 íntegro; backup do código `data/invasion-code-backup-20261001T001348967663Z`.
Proof original usa `choque_bgr-20260930T230536Z.db`, SHA256
`613550ca66732a67b91824c01aad2c05b5c75346015ead2fe18eba0b89a07b27`.
Rollback de código tolera tabelas novas; não restaurar DB antigo cegamente após novas gravações.

Primeira ativação sofreu timeout524 do console; somente PID do auxiliar foi identificado/encerrado.
Retry limitado da mesma fonte concluiu login/bootstrap/REST/ACL/publicação, sem Gateway adicional.
Achado não bloqueador para próximo corte: bootstrap parcial do ChoqueBot pode deixar thread
aiosqlite aberta se setup_hook falhar antes de `_initialized=True`; tornar cleanup exception-safe.
O gatilho original da primeira falha não foi determinado; bot/API permaneceram operacionais.

Próximo: operador fornecer fotos/posições aprovadas e capacidade de Coringas/CDD; CDD continua
DRAFT até configuração, sem regra inventada para prazo ambíguo. A publicação não equivale a E2E
de todas as operações humanas. Drift preexistente ainda precisa de reconciliação separada.

### Checkpoint anterior (histórico, superado)

Núcleo 95/96 e integração operacional 97/98 preparados em Desenvolvimento; usuário autorizou
GitHub/produção e branch temporária somente para Invasões + CERBERUS, sem os 40 commits anteriores.
PR #45 aberto: `codex/invasion-release-20260930`, head `72e4ed7`, main continua `60d3511`.
Revisões independentes aprovaram domínio/instalador e ativador com ACL exata/revalidação.
Ensaio em cópia consistente verificou migrations95–98, integrity=ok/fk=0 e bootstrap sem Gateway.
CI final: 1.170 testes backend, Ruff, pip audit, compile/bootstrap e CodeQL passaram. O gate
falhou no npm audit do site (brace-expansion high, undici high, Next critical), fora deste corte;
nenhum arquivo Web foi modificado. Não ignorar, desabilitar ou rebaixar a auditoria.

Próxima ação: obter autorização para corrigir **apenas as dependências Web vulneráveis** em corte
isolado; não incluir o backlog de 40 commits. Depois verificar Web audit/type/lint/test/build e
retomar PR #45/delta. Execução CI bloqueadora: GitHub Actions `36791787407`.

Produção permanece na versão anterior: banco94, Online, API HTTP200, heartbeat recente. Só os
helpers foram enviados para `_invasion_release`; cada commit Discloud reiniciou o app anterior
normalmente. **Não houve apply, migration no banco ativo, merge main ou criação de canal.**
Último startup observado `2026-09-30T23:26:06.812964155Z`; verificação final 23:46Z.
Backup consistente: `data/security_backups/choque_bgr-20260930T230536Z.db`, SHA256
`613550ca66732a67b91824c01aad2c05b5c75346015ead2fe18eba0b89a07b27`.
O proof/manifest/planned preservado em `_invasion_release` confere os 15 arquivos aprovados;
apply revalida todas as preimagens e mantém backup/compensação. Não usar pacote completo.
Dados do operador ainda necessários: fotos/posições aprovadas e capacidade de Coringas/CDD.

## Produção — entrada/saída e CHOQUE Security — 30/09/2026

PR #44 integrado à main em `60d3511`; novos módulos publicados/ativados isoladamente, sem os 38 commits anteriores de Desenvolvimento. API HTTP200, Discloud Online, heartbeat do bot avançando e banco94 integrity=ok/fk=0. Account/Raid Shield habilitados, Gateway/Message Content e Central privada conferidos. Conta GitHub MateusNotazz restaurada; monitor antigo cancelado.

Evidência, backups, divergência preexistente de runtime, recuperação e próxima ação exata: `docs/CHOQUE_SECURITY_ENTRY_EXIT_EXECPLAN.md`. Não fazer deploy completo da main: as fontes reais já tinham alterações não versionadas. Próximo corte separado é reconciliar esse drift; os checkpoints do site abaixo continuam históricos/locais.

## Checkpoint local — Perfil funcional concluído — 2026-09-14

- `/profile` reúne identidade, patente, funções, acesso, sincronização, atividade, patrulhas, cursos,
  qualificações, medidas disciplinares e movimentações usando os contratos canônicos existentes.
- O avatar é mostrado somente quando vem da sessão Discord autenticada e o ID coincide com o membro
  do contexto; sem imagem factual, a interface usa um ícone neutro.
- Evidência fresca: 2 testes Web, 5 viewports E2E, baselines desktop/mobile, ESLint, typecheck e
  build verdes.
- O corte permanece somente em `Desenvolvimento`; próxima superfície da fila: Membros e dossiê.

## Checkpoint local — Audit filtrável e lossless concluído — 2026-09-14

- `/audit` agora possui períodos de 1/7/30/90 dias, busca, filtros por ação, responsável, alvo e
  entrega, timeline factual e detalhe expansível.
- A resposta Web converte IDs Discord em strings lossless e limita a projeção a dados operacionais.
  Snapshots `before_json`/`after_json`, tentativas e erro interno de entrega não chegam ao navegador.
- Evidência fresca: contrato API focado, 2 testes Web, 5 viewports E2E, Ruff, ESLint, typecheck e
  build verdes.
- O corte permanece somente em `Desenvolvimento`; próxima superfície da fila: Perfil.

## Checkpoint local — Changes seguro e pesquisável concluído — 2026-09-14

- `/changes` agora oferece períodos de 1/7/30 dias, busca por evento/domínio/referência, filtros por
  tipo e domínio, timeline factual e detalhe expansível.
- O backend consulta `domain_events` com parâmetros SQL e devolve somente `id`, tipo, domínio,
  referência e horário. `payload_json` e `event_key` permanecem internos e não chegam ao navegador.
- Evidência fresca: contrato API focado, 2 testes Web, 5 viewports E2E, Ruff, ESLint, typecheck e
  build verdes.
- O corte permanece somente em `Desenvolvimento`; próxima superfície da fila: Audit.

## Checkpoint local — Readiness operacional concluído — 2026-09-14

- `/readiness` agora apresenta ritmo semanal factual, progresso da meta agregada, tempo transcorrido,
  estados de atividade, alertas deduplicados, tabela e composição operacional.
- Isentos são retirados tanto das horas quanto da meta agregada. O ritmo compara o percentual
  concluído com o percentual real da semana no fuso configurado; não usa previsão simulada.
- Alertas priorizam suspensão, afastamento e indisponibilidade e depois incluem `NEAR`/`NOT_MET`
  sem duplicar a mesma pessoa.
- Evidência fresca: contrato API focado, 2 testes Web, 5 viewports E2E, Ruff, ESLint, typecheck e
  build verdes. O primeiro build após E2E encontrou lock transitório do Windows em `.next`; a
  repetição limpa passou sem alteração de código.
- O corte permanece somente em `Desenvolvimento`; próxima superfície da fila: Changes.

## Checkpoint local — dashboard UXLAB P3 concluído localmente — 2026-09-14

- A saúde de Web, API, Banco e Bot agora usa sinais factuais. O Bot deriva de `bot_runtime`, cujo
  heartbeat é renovado a cada 60 segundos; ausência, atraso e parada limpa são estados distintos.
- O segundo corte acrescenta atalhos derivados de capacidades do backend e uma linha de atividade
  recente baseada em `changes.events`; nenhum link para patrulhas é mostrado sem `patrol.view.all`.
- `/dashboard` preserva prontidão, patrulhas, fila, pendências e mudanças de `/v1/dashboard` e agora
  acrescenta a visão UXLAB de atividade dos últimos sete dias com `/v1/analytics/activity`.
- O backend publica somente a capacidade booleana `view_analytics`; a consulta e a renderização de
  métricas/gráfico só ocorrem para `reports.view`. Falha ou ausência de dados não fabrica números e
  não derruba a visão operacional.
- Horas totais, militares ativos, média diária, pico simultâneo, comparação e série temporal vêm
  do DTO canônico. Fixtures existem apenas no mock E2E isolado.
- A projeção analítica pesada usa snapshot de cinco minutos e coalescência por chave; o refresh
  operacional de dez segundos continua ativo sem repetir a análise completa a cada ciclo.
- Evidência fresca: 7 testes do dashboard Web, 4 testes API relacionados, 3 regressões do cache,
  5 viewports E2E incluindo escala 125%, ESLint, typecheck e build verdes.
- O item Dashboard da P3 está concluído localmente. Nada foi enviado a `main` ou produção; a fila
  segue para Readiness.

## Checkpoint local — recrutamento UXLAB e privacidade do dossiê — 2026-09-14

- A landing e a jornada pública UXLAB continuam ligadas ao recrutamento real. O formulário exige
  `ID Discord`, informa que a presença no Discord oficial é obrigatória e esclarece que OAuth não é
  obrigatório para candidatar-se.
- O canal privado do dossiê agora é validado contra `recruitment.read` para cargos e para cada
  membro que efetivamente consegue visualizá-lo. Combinações de cargos, `DENY`, overrides
  individuais, outro servidor e cache incompleto falham fechados.
- A mesma proteção é aplicada antes do primeiro envio, do fallback de DM e de toda edição do cartão
  existente. A auditoria periódica também registra cargos/membros não autorizados.
- Evidência fresca: 68 testes Python afetados, 3 testes Web, E2E Chromium, Ruff, compileall,
  `main.py --check`, ESLint, typecheck, build, scanner de segredos e diff-check verdes. Revisão
  independente terminou sem P1/P2.
- Este corte está somente em `Desenvolvimento`; não houve deploy, migration, restart ou alteração
  no Discord real. Próxima tarefa: integrar o visual UXLAB ao dashboard real, começando pelo mapa de
  contratos/dados e sem importar fixtures ou números simulados.

## Rollout integrado — pendências e página pública UXLAB — 2026-09-14

- O proprietário autorizou explicitamente a publicação de todo o conjunto pendente. A PR `#39`
  promoveu os 12 commits de `Desenvolvimento` para `main` no merge `e8d631a` depois de CodeQL e
  Security gate verdes.
- O backup remoto pré-corte confirmou migration 89, `integrity=ok` e FK=0. O stage Discloud não
  continha `.env`, bancos, backups ou logs; o app combinado aplicou migration 90 e estabilizou Online
  por mais de 50 segundos com `CHECK_OK`, health 200 e um Gateway.
- O backup pós-corte confirmou migration 90, `integrity=ok` e FK=0. O deployment Vercel
  `dpl_4e16DpDPwFmSHVvPwoWNQWBY32zu` ficou `READY` e recebeu os aliases oficiais.
- No domínio real, `/`, `/recrutamento`, `/login` e `/status` responderam 200 com CSP. A raiz mostrou
  o hero novo, link correto e indicadores oficiais, sem estado degradado. A matriz remota 320–1920,
  Axe A/AA e escala 125% passou; o timeout inicial de 30 segundos foi apenas insuficiente para as 24
  navegações remotas e a repetição com 120 segundos passou.
- Os logs mantêm um erro de dados anterior à publicação para registros processados pela carreira sem
  membro/patente válidos. Ele não derruba o serviço e não foi causado por este corte, mas permanece
  como dívida operacional separada.

## Checkpoint local — página pública importada da UXLAB — 2026-09-14

- A raiz `/` deixou de redirecionar diretamente ao login e recebeu a página pública institucional da
  UXLAB. `/dashboard` permanece separado, autenticado e sem dados simulados.
- O servidor Next consulta `/v1/public/landing` com credencial interna; a API devolve somente horas
  válidas ajustadas, efetivo ativo, novos membros em 30 dias e formações registradas. Falha da API
  exibe estado indisponível sem fabricar números.
- A raiz passou em 320, 390, 768, 1024, 1440 e 1920 px, Axe A/AA, escala 125%, baselines e orçamento
  (LCP 504 ms, CLS 0). Gates: 181 testes Web, 44 testes da API, 28 E2E, lint, typecheck, build, Ruff,
  compileall, scanner de segredos e diff.
- Não houve deploy, restart, migration nem alteração no Discord. Publicação externa exige autorização
  explícita separada; o checkpoint segue somente para `private/Desenvolvimento`.

## Checkpoint local — grade semanal e equipe de cursos — 2026-09-10

- Trabalho na branch `Desenvolvimento`, sobre `c65745d`; nenhuma alteração deste checkpoint foi
  enviada para `main`, produção, banco real ou Discord real.
- A migration 87 converte exclusivamente as sete turmas da grade inicial de 2026-08-31 a
  2026-09-06 em regras semanais, preservando horários, capacidade, equipe e canais. Turmas extras
  alheias à grade continuam avulsas. O worker materializa a semana atual e a seguinte e não encerra
  caso apenas uma guild falhe.
- A saída do Discord continua removendo o instrutor imediatamente. Além disso, startup e worker
  reconciliam perfis que saíram enquanto o bot estava offline, mas somente após confirmar cache
  completo de membros; cache incompleto nunca autoriza remoção em massa.
- Substituições de instrutor e auxiliar reconhecem a interação antes do trabalho demorado, evitando
  o timeout do Discord. A ação administrativa de auxiliar agora substitui o anterior de fato e
  preserva confirmação histórica como `SUBSTITUTED`.
- Evidência final após os últimos reparos: **137 testes focais aprovados**; Ruff, compileall,
  `main.py --check` isolado na migration 87, scanner de segredos e `git diff --check` aprovados.
  Revisão independente encerrada sem achados P1/P2.
- Próxima ação após publicar este checkpoint em `Desenvolvimento`: promover para `main`, executar a
  migration e fazer deploy somente mediante autorização explícita separada e backup verificável.

## Checkpoint de produção — SPEED e migração GOA para GRAER — 2026-09-09

- Commit funcional `ee96c29` publicado em `Desenvolvimento`; PR `#37` promovida para `main` no merge
  `63788af` após CodeQL e Security gate integral aprovados.
- Backup consistente pré-corte preservado no volume persistente com migration 85, `integrity=ok` e
  `fk=0`. Após o start, a migration 86 foi confirmada com novo backup consistente, `integrity=ok` e
  `fk=0`.
- O deploy staged preservou dependências remotas e foi aceito pela Discloud. O primeiro processo
  encerrou após o start automático; uma reativação controlada voltou `Online`, manteve exit code 0,
  `/health` 200 e permaneceu estável por mais de três minutos.
- O `on_ready` reprovisiona catálogo, cargos, categorias e painéis das unidades. Compatibilidade dos
  botões GOA antigos e reutilização de IDs foram mantidas; smoke humano no Discord ainda é uma
  verificação externa recomendada.
- Próxima ação autorizada: corrigir limpeza de instrutores ausentes do Discord, timeout ao substituir
  equipe e avanço semanal automático das datas de cursos, novamente em `Desenvolvimento`.

## Checkpoint local — SPEED e migração GOA para GRAER — 2026-09-09

- Trabalho exclusivamente local na branch `Desenvolvimento`, sobre `e99a5e53`; sem commit, push,
  deploy, migration em banco real, restart ou alteração no Discord.
- O catálogo de unidades especiais foi centralizado: `GRAER` substitui `GOA` e `SPEED` foi incluída
  com os cargos fixos de comando `1547345142967566438`, auxiliar `1547345391295533196` e membro
  `1547345684074598441`. O prefixo de comando da SPEED é `[CMD-S]`.
- A migration 86 move referências persistidas de `GOA` para `GRAER`, mescla recursos sem perda,
  renomeia chaves de painel e adiciona `SPEED`. Ela aceita snapshots legados sem projeções opcionais,
  é idempotente e mantém integridade referencial.
- Botões persistentes antigos e entradas `GOA` continuam aceitos, mas toda operação e apresentação
  nova usa `GRAER`. IDs de recursos já persistidos são reutilizados para não duplicar cargos ou
  categorias durante o futuro rollout.
- Evidência fresca: suíte integral com **953 testes aprovados**; repetição focada final com **97
  testes aprovados**; Ruff, compileall, `main.py --check` isolado na migration 86, scanner de segredos
  e `git diff --check` aprovados.
- Próxima ação: revisar o diff final e, somente após autorização, criar um commit de teste na branch
  `Desenvolvimento`. O rollout exige máquina principal, backup verificável, ensaio da migration em
  cópia, aplicação com escritor único e smoke humano das unidades. Não promover para `main` nem
  alterar produção sem autorização explícita separada.

## Checkpoint local — simplificação, cursos e candidatura pública — 2026-09-09

- Trabalho isolado na branch `Desenvolvimento`, iniciado da base limpa `1ef700c6`; o checkout
  original `CHOQUE-BGR` permaneceu intocado. O topo do Git após este checkpoint é o corte a usar.
- `Gerenciar Curso` abre pelo catálogo mesmo sem turma; saída da guild desativa instrutor e atualiza
  superfícies; a Central do Instrutor foi reduzida a uma ação principal e um seletor contextual.
- Vagas principal/auxiliar podem ser assumidas por perfil habilitado com transação e CAS; corrida
  simultânea tem um vencedor e a função pode ser liberada pelo próprio responsável.
- O bypass de `395061579101503491` foi centralizado no RBAC, sem vencer identidade ausente,
  suspensão/desligamento nem a proibição de atuar como equipe de curso.
- Blacklist ganhou revogação transacional, confirmação, idempotência, preservação histórica e
  remoção do cargo atual quando possível.
- Recrutamento público não exige sessão, OAuth ou Discord ID. O commit `3da71a5` foi a origem da
  regressão. O cookie guest assinado mantém a posse da ficha; a candidatura chega ao administrativo,
  mas a aprovação de ingresso exige vínculo Discord feito pelo Comando para não criar membro falso.
- Evidência do checkpoint: 160 testes Python consolidados e 130 Web; Ruff, compileall,
  `main.py --check`, typecheck, ESLint, audit com zero vulnerabilidades e build Next 16.3.4
  aprovados. `ruff format --check` acusa formatação ampla já existente e não foi aplicado para não
  misturar centenas de mudanças mecânicas ao corte funcional.
- Dependências Web: Next 16.3.2 → 16.3.4 e Sharp transitivo → 0.35.4 após alerta crítico/alto do
  audit; quatro páginas antigas tiveram apenas a assinatura `PageProps` alinhada ao Next atual.
- Nenhum deploy, migration em produção, chamada ao Discord real, merge ou push foi executado.
- Próxima ação: cenários restantes de blacklist (cancelar/inexistente), expiração/acesso direto da
  candidatura e inventário seguro do legado conforme `docs/CHOQUE_SIMPLIFICATION_EXECPLAN.md`.

## Checkpoint operacional — API recuperada, corte parcial — 2026-09-02

- Main8291f95 (PR36, hotfix95fdc55) publicado na Discloud após CI aprovado; schema85
  confirmado no startup real. Migração ADV legada preserva IDs/tabela histórica;
  Database.open fecha conexão em erro para precheck não ficar preso.
- Backup consistente anterior ao corte verificado (schema83/integrity ok/FK0).
  Sem restore sobre banco ativo ou reset real. Frontend Vercel não foi publicado.
- Houve137 também com código anterior; ramKilled=false e nenhuma exceção fatal no
  recorte sanitizado. Causa ainda indeterminada. Start17:49:49UTC voltou health200;
  navegador confirmou formulário público com campanha aberta e10 questões.
- Prioridade: observar sem intervenções remotas; se cair novamente, eventos do
  container/provedor. Depois concluir Vercel. Não repetir deploy/main691d6d4 semhotfix
  nem rollback82f368c ignorando schema85. Detalhes no ExecPlan de release.
- Preservar uv.lock/.tmp-routing-log/discloud/caches.next e trabalhar em Desenvolvimento.

## Checkpoint atual — reset da ficha para novo cadastro — 2026-09-02

- Usuário esclareceu a antiga exclusão: zerar só o cadastro para permitir preencher
  novamente. Implementado Zerar cadastro na ficha da Portaria, com Alto Comando,
  confirmação ZERAR, motivo, guild e versão; não confundir com desativar/reativar.
- Preserve member_id e todos os históricos/cargos. Nick/ID antigos ficam no membro
  até aprovação humana da nova ficha; unicidade, blacklist e desligamento prevalecem.
- Migration 85 com last_reset_at; reconcile e importações REC antigas não anulam reset.
  Decisão nova após encerramento pode ser importada. Sem novos prazos de 72h/revogação
  por ficha resetada; operações de entrega/compliance em voo bloqueiam o reset.
- Revisores Discord e Web/API recebem versão da ficha exibida; ações antigas/sem
  versão não decidem registro que passou por reset. Aprovação da inbox preserva vínculo.
- 74 testes reset/REC, seis API, 121 Web e lint/typecheck/build passaram. Ruff/compileall,
  scan de segredos focado e check isolado passaram (85/22/46/37). Revisão independente OK.
- Python geral concluído em lotes: 683 + 204 = 887 cenários aprovados. Corrigidos apenas
  isolamento do rate limiter nas fixtures e mock legado sem método de reset. Nenhum
  limite de produção alterado. Gate PASS_WITH_NOTES: sem execução real no Discord.
- Nenhuma mutação remota, commit/push/merge/deploy. Somam-se alterações locais de ADVs,
  Oficialato e menções anteriores. uv.lock e temporários alheios preservados.
- Plano/evidências: docs/REGISTRATION_RESET_EXECPLAN.md e PROJECT_HANDOFF.md.

## Checkpoint atual — menções dos instrutores nos avisos — 2026-09-02

- Ajustados choque/course_reminders.py e tests/test_course_reminders.py: instrutor e
  auxiliares por discord_id, com menção no content/embed e lista explícita de usuários
  permitidos. Boletim diário + lembretes 60/30/5; cargo Membro CHOQUE mantido.
- Retry diário conserva IDs no snapshot, sem duplicar entrega; snapshots legados
  continuam compatíveis. Perfis de outra guild são ignorados. Troca de equipe durante
  preparação do lembrete adia a tentativa em vez de marcar o instrutor anterior.
- 39 testes passaram; Ruff/compile/diff-check/check isolado 84 passaram. Sem teste
  com pessoas reais, edição de mensagem existente ou publicação. Código anterior de
  Oficialato e ADVs preservado; uv.lock e temporários desconhecidos não alterados.

## Checkpoint anterior — requisitos de Oficialato — 2026-09-02

- Implementados em choque/officer_requirements.py e integrados a personnel.py,
  career.py, operations.py e web/src/app/candidatura-oficial/page.tsx.
- Vínculo ativo em unidade + sete cursos atuais são obrigatórios para Oficialato e
  progressão a partir de Cadete (não para chegar a Cadete). Sem rebaixamentos retroativos.
- Testes novos: tests/test_officer_requirements.py (32 cenários), helper de formação,
  cinco cenários Web e expansão do fluxo API para negativa e revalidação na decisão.
- 112 testes Web/lint/typecheck/build e check Python isolado passaram. Domínio e
  isolamento main/REC2 revisados; sem P1/P2 remanescente. Suíte Python geral: 845 passaram
  em 691,64s, 233 avisos de depreciação; focada 52 passaram. Ruff/compileall/secret scan
  e diff-check passaram. Sem jornada real no Discord/site de produção.
- Fonte de detalhe/evidência: docs/OFFICER_REQUIREMENTS_EXECPLAN.md.
- Sem publicação, commit ou push. ADVs abaixo também continuam locais. Não alterar
  uv.lock, temporários desconhecidos nem a exclusão de cadastro ainda não especificada.

## Checkpoint anterior — ADVs individuais prontas localmente — 2026-09-02

- Arquivos: novo cogs/adv_publication.py; integração no DisciplineCommands; migration 84;
  tests/test_adv_publication.py (21 testes) e ajuste do teste de apresentação disciplinar.
- Cada ADV ativa recebe mensagem própria, menção no content e nome cadastrado. Embed militar
  inclui número, situação, patente, gravidade, motivo, aplicação, vigência e encerramento.
- Projeção guarda tentativa antes do envio; falhas de leitura não autorizam recriação.
  Retomada recupera marcador sem corte last-100; edição exige autor bot. Estado terminal
  mantém a mesma mensagem. Páginas legadas viram índice, sem apagar mensagens/punições.
- 811 testes passaram em 256,94s (233 avisos de depreciação); duas regressões acrescentadas
  depois da coleta geral também passaram na suíte focada de 21 testes. Ruff/compileall,
  secret scan/diff-check OK. Check isolado: migration 84, 22 cogs, 46 comandos, 37 views.
- Revisão independente: sem P1/P2; pressupõe instância Gateway única + lock do cog.
  Não houve acesso/mutação de produção, commit, push, merge ou deploy deste novo recurso.
- Pendência operacional: promover/publicar mediante autorização, backup e validação do
  catálogo de mensagens reais. Não reabrir a exclusão de cadastro até o usuário definir
  se também pretende remover horas/cursos/punições; nenhum código dessa exclusão foi alterado.
- Preservados uv.lock e diretórios locais alheios. ExecPlan: docs/ADV_MESSAGES_EXECPLAN.md.

## Checkpoint atual — ponte de conclusões publicada e ativa — 2026-09-02

- Código `aec0dca66a6149c412d7028a7a9e55cc90090a94`, PR34, main `82f368c41d64cccc3f40b59f55c11420ae72575e`.
- CI Security gate 33621902431 e CodeQL 33621902425 aprovados; 792 Python/107 Web,
  lint/typecheck/build, security/dependency scans/check passaram; revisão independente aprovada.
- Discloud upload 200 e Online desde 11:02:41.752 UTC, health 200. Requisitos remotos preservados.
  Hashes do runtime iguais ao pacote limpo. Sem publicação manual de frontend.
- Pré-backup `choque_bgr-20260902T105833Z.db`, v83/integrityok/FK0,
  SHA256 `6653b8fc5650d1f855e3298647c794be57c624754bae67ed2bd87ea2e7e11514`.
- Pós-backup `choque_bgr-20260902T110800Z.db`, v83/integrityok/FK0,
  SHA256 `5cceb18826a88bda862399b068e22dd2f5734af30eea6709d76c5764d10d2cfb`.
- Flag true no principal, target REC2 `1541908574463070311`, reverse identity principal.
  Backfill_done=true; 7 cursos/cargos válidos em cada guild, audit legível, zero filas/estados.
  Não há atuais titulares a reconciliar. Testes simulam concessão/revogação/falhas/retorno;
  não foi executada aprovação fictícia nem alteração de cargo pessoal em produção.
- Inspeção mostrou catálogo apontando para canal removido (404/listagem de canais).
  Setting course_catalog_channel_id reparado com auditoria para `1544556877004939354`.
  Método refresh_catalog_message executado via REST, sem segundo Gateway/restart;
  mensagem `1544665006245941249` confirmada com 7 cursos, convite presente e zero botões.
  Nove referências antigas ficaram preservadas no banco; o canal antigo não existe.
- Rollback: desativar course_qualification_bridge_enabled no principal; não restaurar banco
  por cima de dados vivos. Histórico/patentes/staff preservados. uv.lock/caches alheios intocados.

## Checkpoint atual — ponte de conclusões validada localmente — 2026-09-02

- Escopo: pedido de catálogo atual no principal e conclusão de cursos nos dois servidores.
  Desenvolvimento recebeu main via ff-only após PR documental32 aprovada/mesclada.
- Código/testes no módulo course_bridge, cog dedicado, migration83, intake Gateway/outbox,
  catálogo público e Meus Cursos. Histórico, patentes, apelidos, staff e agendas preservados.
- 35 testes específicos + revisão independente sem P1/P2; check83/22cogs/46comandos/37views,
  Ruff/compileall/secret scan aprovados. Ainda aguardando suíte completa, CI e deploy.
- Pré-flight somente leitura confirmou sete cargos válidos e acesso à auditoria nos dois
  servidores, zero titulares dos novos cargos. Bootstrap também recupera conclusões históricas.
- Source inválido na conclusão gerava perda silenciosa do ledger/outbox (INSERT OR IGNORE).
  Corrigido para TRAINING e teste aprovando aluno com100% de presença cobre o caminho real.
- Plano e rollback: docs/COURSE_BRIDGE_EXECPLAN.md. uv.lock e diretórios alheios intocados.

## Checkpoint atual — ordem diária publicada e primeiro envio confirmado — 2026-09-02

- Substitui o checkpoint local abaixo: código `5353af0`, PR #31 mesclada em `d3446bc`.
  Security Gate e CodeQL aprovados; 746 testes Python, 106 Web e revisão independente.
- Pacote limpo do commit publicado; hashes de course_reminders, database e settings iguais ao
  runtime. Migration 82 ativa. O app estava Offline após upload e foi iniciado às 05:10:46 UTC;
  permaneceu Online por mais de três minutos e o health na porta 8080 respondeu HTTP 200.
- Flag diária habilitada somente na origem REC2 `1541908574463070311`. Fuso efetivo
  America/Sao_Paulo; destino principal `1146622062895579186`, canal `1544556877004939354`.
- Worker recuperou o boletim de 02/09: SENT, tentativa 1, sem erro, uma página/um curso,
  convite presente. Mensagem real `1544575824634585149`; não foi enviado teste fictício.
- Backup pré-corte: `choque_bgr-20260902T050751Z.db`, migration 81, integridade ok, FK0,
  SHA256 `a1425abc66776270583cb01297cbfbba7c0d6edcff3d4df35c416b13ff502b4b`.
- Backup pós-corte: `choque_bgr-20260902T051319Z.db`, migration 82, integridade ok, FK0,
  SHA256 `a0adb1c9b6f22e73350007058180d2338ef73e4598da75b8832c541e64551e261`.
- Frontend não mudou nem recebeu deploy manual. uv.lock e diretórios locais alheios preservados.

## Checkpoint atual — ordem diária de cursos validada localmente — 2026-09-02

- Implementado boletim diário a partir de 00:01 no fuso da origem, com recuperação no mesmo dia e
  deduplicação por origem+destino+data local. Migration 82 guarda snapshot e IDs por página.
- Todas as turmas ativas do dia são listadas com horário, aplicador, auxiliar e sala disponível.
  O convite `https://discord.gg/KxjZ5agWak` também entrou em cada página e nos avisos 60/30/5.
- Paginação de cinco cursos respeita 6.000 caracteres por embed; 51 turmas/11 páginas foram
  simuladas. Lease renovado, CAS, restart, envio antes do commit, falha parcial e troca segura de
  canal impedem duplicação. Uma falha diária não para as convocações ou os avisos próximos.
- Flag `course_daily_announcements_enabled` permanece false por padrão e deve ser habilitada somente
  na origem REC2 durante a publicação. Nenhuma mensagem real foi enviada neste checkpoint.
- Gates: 33 focados, 82 relacionados, 746 Python e 106 Web; migration 82 em banco novo, check,
  Ruff, compilação, lint, typecheck, build, diff-check e revisão independente aprovados.
- Produção ainda não foi alterada por esta extensão. `uv.lock` e diretórios temporários locais
  continuam preservados fora do corte.

## Checkpoint atual — prazo de cursos e avisos publicados — 2026-09-02

- PR `#29` promovida; `main` e `Desenvolvimento` em `697fdec`, código em `4e94519`.
- Prazo explícito de convocação no servidor de cursos: 30 minutos, sempre limitado ao scheduled_at.
  Convites antigos, aceite/recusa após espera pelo banco e curso cancelado seguem o mesmo limite.
- Fila não avança após o início. Auditoria de produção: `pending total=0`, `pending passado=0`.
- Migration 81 ativa. Lembretes 60/30/5 usam fonte REC2 e destino principal, com CAS, lease,
  cinco tentativas por janela e dedupe por turma+horário. Reinício não dispara janelas antigas.
- Canal principal confirmado: `avisos-de-cursos`, ID `1544556877004939354`. Flag habilitada na
  origem; somente Membro CHOQUE `1146622062924943461` é mencionável pelo envio. Sem ping de teste.
- Existem 20 turmas futuras. Nenhuma estava dentro das três janelas durante o smoke; zero registros
  de lembrete era o resultado esperado. O próximo aviso real será a comprovação humana de entrega.
- Validação: 56 relacionados, 734 Python/106 Web no CI, CodeQL, Ruff, compilação, check migration81,
  secret scan, lint/typecheck/build e revisão independente aprovados.
- Backup pré-corte íntegro: `choque_bgr-20260902T034250Z.db`, migration80, FK0,
  SHA-256 `42dfe464e47ccd5e9caddba5f9f4c1d6afa186d4d9db5a55dd8d7c8fbc3546c7a`.
- Discloud precisou ser iniciada após uma falha HTTP 500 do console. Fechamento: Online e health
  HTTP 200 por mais de sete minutos. Não usar comandos longos no console para novas verificações.
- `uv.lock` e diretórios temporários locais permanecem preservados fora do commit. Não houve
  mudança no site, cargos, recrutamento ou desligamento automático.

## Checkpoint atual — rebaixamento corrigido em produção e membro reparado — 2026-09-01

Este registro substitui as afirmações de "produção não alterada" e "reparo pendente" abaixo.

- Runtime publicado: `920c07a`, incluindo a correção REC2 de `7cf7cd0`. Pacote limpo do Git;
  hashes remotos de recruitment, rank_sync, web_outbox, cog de sincronização e launcher conferidos.
- Causa complementar confirmada: a limpeza passiva de patentes antigas estava desativada por
  padrão. Agora PROMOTION/DEMOTION substituem as patentes mapeadas pela patente canônica atual.
  Proteção também cobre outbox pendente, decisão mais recente durante I/O e eco do próprio bot.
- Membro autorizado `333414633471737868`: ação `37`, correlação do reparo
  `repair-rank-333414633471737868-20260902-v2`, sincronização
  `721af687-fe34-4ebd-89b2-063628748281` em `COMPLETED`, uma tentativa.
  Banco `Recruta/SYNCED`; Discord confirmou Recruta, sem Capitão, apelido `[REC] Eduarda [118]`.
- Gates: 134 testes relacionados, 699 completos (21 avisos de depreciação existentes), Ruff,
  compileall, check isolado migration 80, diff-check e revisão independente sem bloqueadores.
- Discloud Online, API HTTP 200. Backup íntegro `choque_bgr-20260902T020222Z.db`, FK 0,
  SHA-256 `557c66096393e5bcd64960697d67a94c240464c4a96ff646476bb4dd6da1fe19`.
- Não repetir o reparo nem usar o executor temporário: ele foi removido. Consultas/execuções
  multiline do console falharam com HTTP 500; a execução final em uma linha funcionou.
- Sem alteração no REC2, desligamento automático ou frontend. `uv.lock` e diretórios locais
  alheios continuam preservados fora dos commits. Promoção Git deve ocorrer por PR, nunca push
  direto na main; o runtime já corresponde ao commit validado acima.

## Checkpoint atual — patente canônica protegida contra reimportação do REC2 — 2026-09-01

- Corrigida a causa que restaurava cargos depois de rebaixamentos: para membro já existente no
  servidor principal, a patente canônica atual passa a ser sempre preservada, independentemente de
  ser maior ou menor que a patente ainda registrada no REC2.
- A patente do REC2 continua mapeada por nível somente ao criar o cadastro canônico pela primeira
  vez. Conflitos de Discord/ID BGR continuam indo para revisão humana.
- Regressão coberta em `tests/test_recruitment.py` pelo cenário `Capitão -> Recruta -> reentrada`.
- Validação: 105 testes relacionados e suíte completa com 669 testes; Ruff,
  compileall, `main.py --check` em migration 80 e `git diff --check` passaram.
- Produção não foi alterada. O membro diagnosticado ainda requer reparo operacional separado após
  eventual publicação do código, sem inferir automaticamente qual patente final deve permanecer.
- Arquivos locais alheios (`uv.lock` e diretórios temporários) permanecem fora do corte.

## Checkpoint atual — timeout durável das convocações de cursos — 2026-09-01

- Branches `main` e `Desenvolvimento` alinhadas no remoto em `2cbe3f3`; implementação em `dd04b72`.
- A migration 80 cria `course_staff_invitations`, com uma convocação pendente por turma/função,
  prazo, decisão, motivo e IDs da projeção Discord.
- Instrutor principal e auxiliar possuem filas independentes. Cada convocado tem 120 minutos por
  padrão; o prazo é configurável por `course_staff_invitation_timeout_minutes`.
- A mensagem mostra timestamps Discord relativo e completo. Sem resposta, o worker de um minuto
  confirma `EXPIRED` no banco, desativa os controles possíveis e chama o próximo elegível.
- Aceite, recusa e expiração usam transições condicionais. Aceite e preenchimento da vaga ocorrem
  na mesma transação; restart não perde prazo nem decisão.
- Validação: 20 testes focados, 70 relacionados e suíte completa com **667 testes**; Ruff,
  formatação, compileall, `main.py --check` em migration 80 e `git diff --check` passaram.
- Arquivos locais alheios (`uv.lock` e diretórios temporários) permanecem fora do corte.
- Produção: pacote sanitizado construído do commit `2cbe3f3`, Discloud `choque-bgr-api` Online,
  `CHECK_OK`, migration 80, Gateway conectado e `/health` HTTP 200. O status público da Vercel
  respondeu 200; o frontend não mudou e não recebeu novo deploy.
- Backup pré-corte: `/home/user_discloud/data/security_backups/choque_bgr-20260901T194643Z.db`,
  migration 79, `integrity=ok`, FK=0, SHA-256
  `5c73d99d765c47cef1d80c3a10d496ddf701e19b5263ce9ae19054fa74ddb351`.
- Backup pós-corte: `/home/user_discloud/data/security_backups/choque_bgr-20260901T194903Z.db`,
  migration 80, `integrity=ok`, FK=0, SHA-256
  `691d5e67c5036aed4ddf035b4934cc90a09aa135634ca62d07ba33e5756f2b94`.
- A aplicação permaneceu Online por mais de dois minutos, com healthchecks contínuos. Falta somente
  smoke humano de uma convocação real com espera/aceite ou recusa; não fabricar turma para o teste.

## Checkpoint atual — produção REC2 reparada e gates verdes — 2026-08-31

- Branch de trabalho: `Desenvolvimento`, commit `f3e955f`; `origin/main` foi promovida para o mesmo SHA.
- Correção de produção: migration 75 recriou `recruitment_practical_assessments`; Discloud Online,
  Vercel `dpl_2m84PGuGXsxdN5Cv4EQ91aaaFYxX` READY e REC2 com outbox configurado.
- Validação local atual: **642 testes Python**, **104 testes Web**, lint, typecheck e build aprovados.
- Promoção para `main` concluída após os gates; não fazer novo merge sem mudança funcional validada.
- Pendências externas separadas: smoke humano de nova candidatura REC2, cinco eventos históricos do
  servidor principal com `Unknown Channel` e decisão de Supabase/PostgreSQL.
- Decisão do proprietário: não rotacionar credenciais nesta etapa; não solicitar novamente. A integração
  MTA está fora do escopo e não deve ser reaberta.

## Trabalho preservado deste PC — Neural Core demonstrativo — 2026-08-31

- O grafo 2D demonstrativo foi preservado durante a atualização para a `origin/main` mais recente.
- Mantém os componentes Domínio, Site, API, Banco, Outbox e Bot Discord, com eventos simulados e
  aviso explícito de demonstração.
- Telemetria real, endpoint e publicação continuam pendentes.

> Checkpoint operacional atual. O código e o estado real do repositório prevalecem.
> Estado estrutural permanente: `PROJECT_STATE.md`.

## Checkpoint — saída do servidor principal e blacklist — 2026-09-01

- Implementada na branch `Desenvolvimento` a migration 79, tabela `member_blacklists`,
  outbox `BLACKLIST`, cargo/canal idempotentes e reconciliação somente no servidor principal.
- Snapshot Discord precisa estar completo; se incompleto, nenhuma exoneração é aplicada.
- Saída de membro cadastrado grava exoneração `DISMISSED`, punição, blacklist, auditoria e avisos
  duráveis. Entrada posterior recebe cargo `Blacklist` e Portaria/Recrutamento recusam novo ingresso.
- Desligamento automático por inatividade não foi alterado.
- Validação: 3 testes novos, 28 testes focados, suíte completa com 658 testes, Ruff, compileall e
  `uv run python main.py --check` passaram. Produção ainda não executada neste checkpoint; exige runtime com `DISCORD_TOKEN`, guild
  principal e banco canônico configurados, além de backup verificável antes da varredura.

### Rollout concluído

- `main` e `Desenvolvimento` receberam o corte final `a7c3bc6`; a suíte final passou com 659 testes
  e o lote focado posterior passou com 81 testes.
- Backup pré-corte preservado em
  `/home/user_discloud/data/security_backups/choque_bgr-20260901T171418Z.db`, migration 78,
  `quick_check=ok`, zero violações FK e SHA-256
  `3ad50b211795c3ef205748f021e3387e3b4418ed43341c373e5a671bfbce0e5d`.
- A primeira reconciliação identificou e processou 14 membros cadastrados ausentes. Os 14 registros
  estão `ACTIVE` na blacklist e os 14 avisos estão `DELIVERED`.
- Cargo `Blacklist`: `1544396738247262340`. Canal de avisos:
  `1544396739870597221` no servidor principal.
- Dois starts com a varredura integral ligada terminaram com exit 137. O código estável foi
  restaurado entre as tentativas; depois, `blacklist_auto_scan_enabled=false` foi persistido e o
  corte final foi republicado. O runtime permaneceu Online por mais de dois minutos, `/health`
  interno e `/status` público responderam 200, banco está na migration 79, `quick_check=ok` e FK=0.
- Proteção contínua permanece ativa por `on_member_remove`: cada nova saída do servidor principal
  gera exoneração, blacklist, auditoria e outbox. Reentrada recebe o cargo Blacklist e Portaria/
  Recrutamento recusam novo ingresso. A varredura integral de startup ficou desativada até análise
  isolada do exit 137; não afeta os 14 casos já processados nem novas saídas observadas pelo Gateway.

## 0.-2. Superfícies de Cursos provisionadas — 2026-08-30

Por solicitação do proprietário, foram criados na categoria `𝟶𝟹・𝙲𝚄𝚁𝚂𝙾𝚂` do REC CHOQUE os
dois canais previstos no Prompt Master de Cursos:

- Cronograma público: `📅・ᴄʀᴏɴᴏɢʀᴀᴍᴀ-ᴄᴜʀꜱᴏꜱ` (`1543694594443714610`), mensagem fixa
  `1543694598386483434`;
- Painel privado de instrutores: `🧑‍🏫・ᴘᴀɪɴᴇʟ-ɪɴꜱᴛʀᴜᴛᴏʀᴇꜱ` (`1543694595819311234`), mensagem fixa
  `1543694605139050498`, com os cinco botões da Central do Instrutor.

As mensagens foram fixadas e a verificação ao vivo confirmou uma mensagem de conteúdo em cada
canal. O código local também recebeu confirmação de presença, visualização de candidatos, alteração
de auxiliar e descoberta automática dos canais por nome quando os IDs ainda não estiverem gravados.
Ainda falta publicar/reiniciar o app com este corte para que a sincronização semanal passe a editar
essas mensagens automaticamente; nenhum cargo foi reordenado.

Na sequência, os oito instrutores do Prompt Master foram cadastrados no banco oficial do app
`choque-bgr-api`: Miguel, Arthur, Garcia, Dantas, Samuel, Diego, Soares e Aizen. Diego ficou com
`reserve_mode=1` e sem agenda fixa; os demais foram salvos como ativos, principais e auxiliares,
com suas disponibilidades e prioridades nas observações. A grade de 31/08/2026 a 06/09/2026 foi
publicada nas duas mensagens fixas com os horários fornecidos no prompt e estado `AGUARDANDO
CONFIRMAÇÃO`. O backup pré-cadastro foi criado no runtime como
`data/course-seed-pre-20260830T191225Z.db`.

As regras recorrentes ainda não foram criadas: o prompt fornece exemplos de horários, não uma
autorização inequívoca para transformar todos eles em agenda permanente, e a rotina de geração
atual usa UTC. A grade publicada é, portanto, uma proposta operacional inicial; antes de ativar a
recorrência é necessário confirmar os horários/duração/capacidade e corrigir a conversão para
`America/Sao_Paulo`. O código local com as interfaces adicionais continua na branch de
desenvolvimento e não foi publicado neste passo.

## 0.-1. Checkpoint — Central do membro consolidada

Em 2026-08-29, os painéis de Solicitações, Carreira, Disciplina, Atividade semanal e Ranking foram
republicados em `member.central` (`1540546961114013706`). Os cinco canais antigos foram excluídos
após snapshot; as mensagens novas e os botões foram conferidos ao vivo. O backup está em
`data/server_layout_backups/member_central_consolidation_20260829T204930Z` e os registros locais de
`panels`/`guild_settings` apontam para o canal unificado. `scripts/remodel_discord_layout.py`,
`scripts/provision_discord_layout.py` e os links da Central foram ajustados para não recriar nem
referenciar os canais removidos. Esta alteração foi operacional; ainda requer restart/smoke do bot
que usa o banco oficial antes de ser considerada validada em produção.

## 0. Checkpoint mais recente — retomada integral dos Prompts Masters

**Branch:** `main`. **Base:** `429e98c`. **Destino canônico:** somente `private/main`
(`EoPaiva/CHOQUE-BGR`); não enviar esta fila ao remoto público `origin`.

Uma auditoria aprofundada demonstrou que a Fase 58 publicou a fundação visual, mas não concluiu a
reformulação integral pedida. O plano completo e sem omissões foi persistido em
`docs/SITE_REFORMULATION_EXECPLAN.md`. Ele inclui a jornada pública completa, primitives e
regressão visual real, todas as superfícies administrativas, Analytics factual, Neural Core e QG 3D
condicionados a dados reais e fallback 2D, além dos gates e do rollout.
O retrato detalhado item a item e o ponto de retomada estão em
`docs/SITE_REFORMULATION_HANDOFF.md`.
O procedimento operacional para continuar em outro computador está em
`docs/CROSS_MACHINE_CONTINUATION.md`.

**Bloqueio P0 descoberto:** o início público aceita Discord ID/username autodeclarados e cria cookie
assinado para o valor informado; a posse da conta não é provada. O primeiro corte funcional deve
reutilizar o OAuth Discord existente, separar posse da conta de membership na guild e preservar
candidaturas ativas sem permitir impersonação.

**Regra de troca de máquina:** às 08:35 ou antes de sair, fechar em ponto seguro. Aos
aproximadamente 10% restantes, parar novos cortes e atualizar `PROJECT_STATE.md`,
`PROJECT_HANDOFF.md`, este arquivo, `docs/SITE_REFORMULATION_EXECPLAN.md`,
`docs/SITE_REFORMULATION_HANDOFF.md` e `docs/CROSS_MACHINE_CONTINUATION.md`. Dos 10% aos 5%, fazer
somente gates, revisão, correções, commit e push para `private/main`. Se o runtime não expuser a
porcentagem, antecipar por sinais conservadores. Código parcial não vai para produção; fica em
branch `codex/*` com retomada exata documentada.

**Próxima ação exata:** criar testes RED contra identidade autodeclarada e implementar o vínculo do
candidato ao Discord OAuth conforme o ADR 011 previsto no ExecPlan. Depois seguir automaticamente
P1, P2, P3, P4, P5, P6 e P7 na ordem documentada.

## 0.1 Checkpoint anterior — corte 25 da Fase 57 publicado

**Branch:** `main`. **TDD:** `057f3b1` registra o contrato RED e `8347a0f` entrega o GREEN. Ambos
foram enviados para `origin/main` e `private/main`.

**Entregue:** o formulário e os dois controles de filtro de `/officer-candidacies` agora possuem
nomes acessíveis. Parâmetros, busca, regex, URLs, APIs, RBAC, layout e regras permanecem iguais.

**Gates locais:** 1 teste focado; 100 testes em 26 arquivos; lint; typecheck; build;
`npm audit` sem vulnerabilidades; 8 E2E aprovados e 1 cenário visual Firefox intencionalmente
ignorado.

**Produção técnica:** deploy Vercel `dpl_GzivhujHQhE3YfMeczQQmawfUsDU`, `READY` em 2026-08-27,
com alias `choquebgr.online`. `/login` e `/status` responderam HTTP 200 e o CSP estrito permaneceu
ativo. Isso é smoke técnico; sessão autenticada e leitor de tela real continuam validações humanas
distintas.

**Próxima ação exata:** selecionar e executar o próximo corte incompleto da Fase 57 e, depois,
retomar a Fase 56. Não avançar para a seção “após os Prompts Masters” antes de encerrar os dois.

## 0.2 Checkpoint anterior — fundação da Fase 58 publicada

**Branch:** `main`. **TDD:** `2f284ba` registra os contratos RED e `c704553` entrega o GREEN.
Ambos foram enviados para `origin/main` e `private/main`.

**Entregue:** estados compartilhados de erro, vazio e carregamento; mensagens públicas sem detalhes
internos; classificação de status sem falso positivo; 25 tabelas com captions contextuais únicos;
feedback de botões/formulários; contraste e responsividade; anúncios assistivos focados; e CSP por
nonce compatível com Next.js 16, sem liberar `unsafe-inline`/`unsafe-eval` em produção. O hash de
estilo autoriza somente `color:transparent`, valor fixo emitido pelo `next/image`.

**Gates locais:** 91 testes em 20 arquivos, lint, typecheck, build, `npm audit --omit=dev` com zero
vulnerabilidades, 8 E2E aprovados e 1 cenário visual Firefox intencionalmente ignorado. Login,
recrutamento e acesso negado foram capturados em 1440 e 390 px; as seis medições deram
`scrollWidth - clientWidth = 0`. QA visual e revisão de código independentes passaram; os três
achados do reviewer foram corrigidos e revalidados.

**Produção técnica:** deploy Vercel `dpl_DPCNG8jUHVzxVzFjncvqzF5CK9Js`, `READY` em 2026-08-27,
com aliases `choquebgr.online`, `www.choquebgr.online` e `web-plum-tau-82.vercel.app`. `/login` e
`/status` responderam 200; o header CSP contém nonce, `strict-dynamic` e o hash estreito, sem
`unsafe-inline`/`unsafe-eval`. O gate visual 1440/390 passou novamente no domínio público e não
foram encontrados logs de erro no deploy. Isso é smoke técnico; login humano real e uso assistivo
com leitor de tela continuam validações externas distintas.

**Próxima ação exata:** voltar aos Prompts Masters ainda ativos, começando pelo próximo corte
incompleto da Fase 57 e depois da Fase 56. Não avançar para a seção “após os Prompts Masters” antes
de encerrar esses dois prompts. O limite incompleto da fonte da Fase 58 após `Status com:` permanece
registrado e não pode ser inventado.

## 0.3 Checkpoint anterior — aviso privado da Central de Tags

O proprietário pediu que todos os membros CHOQUE já aprovados no cadastro recebam o mesmo aviso
privado da Central de Tags, em fila lenta. Antes da fila geral, o Discord ID
`395061579101503491` precisa receber uma prévia exatamente igual e o proprietário precisa liberar a
continuação.

**Concluído localmente:** migration 54; fila durável e idempotente por campanha; seleção de membros
`ACTIVE`, `AWAY`, `RESERVE` e `SUSPENDED`; exclusão de candidatos `PENDING` e desligados
`DISMISSED`; envio de no máximo uma DM a cada cinco segundos; retry exponencial de falhas
transitórias; bloqueio terminal para DM proibida ou membro ausente; recuperação de claim após
reinício; auditoria; link para o painel oficial; e ausência de menções coletivas. O aviso não cria
solicitação de tag nem concede cargo.

**Trava de segurança:** `tag_outreach_preview_discord_id=395061579101503491` e
`tag_outreach_rollout_approved=false`. A fila geral não é sequer criada antes de a prévia ficar
marcada como entregue e a segunda trava receber aprovação explícita. Prévia e lote usam o mesmo
conteúdo, embed, rodapé e botão.

**Validação concluída:** 595 testes Python verdes, 1 pulado e avisos de depreciação conhecidos;
Ruff, compileall, `main.py --check` com migration 54, scanner de segredos e `git diff --check`
verdes. A suíte foi executada integralmente em cinco blocos temporários no disco D devido ao espaço
insuficiente no disco C.

**Estado externo:** os blocos ADV, Cursos, Transferências, Registro de Desligamentos, controle de
`AGUARDANDO SET` e aviso privado foram publicados no app único `choque-bgr-api` em 2026-08-26
19:49 -03:00. O runtime aplicou migrations 49–54, terminou `CHECK_OK`, respondeu health 200 e
conectou um Gateway; o standalone `1787438463932` permanece Offline. O banco pós-corte passou
`quick_check=ok` e FK=0, preservando 171 membros e 22 solicitações de tag abertas.

A prévia `1542302969305890930` foi reconhecida sem duplicação e consta `DELIVERED`. A tabela possui
somente essa linha; `tag_outreach_rollout_approved` não tem override e continua no padrão `false`,
portanto nenhum outro membro recebeu o aviso. O backup frio v48 e o backup pós-v54 estão preservados
em `artifacts/pre-tags-v54-production-cold-20260826T1951` e
`artifacts/post-tags-v54-production-20260826T1953`.

**Alerta operacional separado:** o startup registrou falha no provisionamento automático de
Unidades Especiais porque o cargo `COMANDO • ROCAM` possui permissões globais indevidas. O arquivo
responsável é byte a byte igual ao anterior ao deploy; o app, API, Gateway e demais módulos seguem
online. Não alterar permissões do cargo sem autorização específica.

## 0.4 Checkpoint anterior — Controle de Tags

Esta seção supersede temporariamente a missão e a próxima ação antigas abaixo. O proprietário pediu
pausa imediata para trocar de computador; por isso o corte foi fechado em commits locais, sem push,
merge, deploy ou Discord real.

**Branch:** `codex/phase-b-transfers`

**Commits do corte e da auditoria:**

- `8757005` — `test: define waiting-role tag control` (contratos RED);
- `c29a726` — `feat: automate waiting-role tag control` (implementação GREEN);
- `2a6db1d` — `fix: reconcile externally assigned tag role` (convergência auditada).

**Concluído localmente:** migration 53; detecção periódica e por `on_member_update` do cargo
configurado `AGUARDANDO SET`; DM persistente e idempotente com respostas positiva/negativa;
encaminhamento à ficha única da Central; fallback para contato manual quando a DM é proibida;
assunção concorrente; aviso durável do responsável; finalização direta pelo responsável; cargos por
outbox; auditoria; arquivamento ao sair do servidor; e entrada `🏷️ Tags` na Central Administrativa.
O caso de `TAG SETADA` adicionada fora do fluxo agora conclui primeiro o agregado durável, registra
ator nulo/auditoria/outbox versionada e só então remove `AGUARDANDO SET`. A lista acionável continua
sem quem ainda não respondeu à DM; a visão `Todos` já inclui essas solicitações.

**Validação concluída:** 586 testes Python verdes, 1 pulado e 21 avisos conhecidos; Ruff do recorte,
compileall, `main.py --check` com migration 53, scanner de segredos, `git diff --check` e revisão
independente verdes. A primeira tentativa completa ficou sem espaço temporário; o lixo exclusivo do
pytest foi removido e a repetição com `--basetemp` dedicado passou integralmente.

**Próxima ação exata:** o corte de Tags está fechado localmente. Não tocar produção. O rollout
continua dependendo de auditoria na máquina principal, backup e migration em cópia, smoke humano e
nova autorização explícita. Até isso acontecer, a tarefa `AGORA` abaixo permanece válida.

## Handoff

**Última atualização:** 2026-08-26 19:53 -03:00

**Branch atual:** `codex/phase-b-transfers`

**Último commit funcional:**
`2a6db1d` — `fix: reconcile externally assigned tag role`

**Commit do protocolo:** este arquivo pertence ao commit de documentação imediatamente posterior;
confirmar seu hash com `git log -1 --oneline` em vez de manter uma autorreferência impossível.

**Estado esperado do repositório:** limpo após o commit deste checkpoint, sem push, merge ou deploy.

## 1. Missão atual

### Objetivo imediato

Na máquina principal, auditar os blocos locais ADV, Cursos, Transferências e Registro de
Desligamentos contra o checkout que opera o projeto, validar migrations 49–52 numa cópia do banco e
preparar um rollout controlado. As implementações locais estão concluídas. Enquanto essa etapa externa permanece
bloqueada, a Fase 57 pode avançar localmente em cortes pequenos e fecháveis; vinte e cinco cortes do Centro
de Comando estão concluídos e não há código parcial neste computador.

### Critério de conclusão

- [ ] O checkout da máquina principal contém exatamente os commits locais esperados.
- [ ] O teto de patente de transferência foi confirmado explicitamente para cada guild aplicável.
- [ ] Backup íntegro foi criado e validado com `quick_check` e foreign keys antes da migration.
- [ ] Migrations 49–52 e gates completos passaram primeiro numa cópia do banco.
- [ ] Smoke humano validou protocolo, duas decisões, outbox, recuperação e rollback.
- [ ] O proprietário concedeu nova autorização explícita antes de merge, push ou deploy.

## 2. Ponto exato de continuação

### Última ação concluída

O protocolo de continuidade foi instalado na raiz. Depois, a Fase 57 avançou em vinte e cinco cortes do
Centro de Comando: `2ca8770`/`20d4153` entregam o drawer móvel acessível;
`5e36506`/`098fea0` fazem o cabeçalho usar o `generated_at` real da API em um elemento `<time>`, em
vez do relógio do render; `093a1cf`/`d0eecb6` expõem todas as faixas de métricas como pares
semânticos `<dt>/<dd>`, preservando visual e conteúdo; `03b2bd6`/`ff86f4e` tornam a fila FIFO uma
lista ordenada acessível; `b52379c`/`d0681c6` expõem as pendências administrativas recentes como
lista semântica nomeada; `6de2297`/`b3db98c` fazem o mesmo com o briefing de mudanças dos últimos
sete dias; `c38d050`/`2fab9ce` expõem as patrulhas ativas como lista nomeada, preservando cada registro
como `<article>`; `d6fd37c`/`93bc047` substituem o padrão incompleto `listbox/option` da caixa
administrativa por lista nativa com botões de seleção e estado atual explícito; `2d1f744`/`e351128`
ligam esses botões ao painel de decisão nomeado com IDs únicos por instância; `94b53ca`/`39e5a7c`
adicionam ISO legível por máquina somente aos horários administrativos válidos; `0a45900`/`f13d2b0`
formatam também os campos detalhados `_at`/`_time` em `<time dateTime>` e eliminam o timestamp bruto;
`c5f7e2c`/`88dde3a` aplicam o mesmo contrato temporal às pendências recentes do dashboard e extraem
o formatador ISO seguro compartilhado; `9baa176`/`78c63d4` tornam a duração de patrulha legível por
máquina; `e6b26ae`/`2216250` fazem o mesmo com a espera da fila FIFO; e `d4829d9`/`4b08fb1`
expõem a coleção ativa da Central de Patrulhas como lista nomeada; e `2a227e6`/`b5f45bc` tornam a
duração das fichas legível por máquina; `4a42580`/`74bf8c7` fazem o mesmo com o instante “desde”; e
`c8ebb65`/`5703f8b` cobrem a coluna `ENTRADA` da fila FIFO; `85dd140`/`07880c4` marcam o início do
briefing de mudanças; `425a69f`/`8200b63` fazem o mesmo com a data de cada evento;
`c15202b`/`e019266` cobrem o início de manutenção; e `34843f8`/`756371d` cobrem o último sync do
perfil; `32b4bbf`/`a7314c6` cobrem o início do lockdown e as datas dos eventos de segurança; e
`057f3b1`/`8347a0f` nomeiam o formulário e os controles de filtro das candidaturas ao Oficialato.
Nenhum contrato, URL, RBAC, API ou regra de negócio foi alterado.

Em seguida, o Registro de Desligamento de Efetivo foi concluído localmente. `25c593c` e `8d7a323`
preservam os contratos RED; `1526e03` entrega migration 52, política fechada pelo perfil
`ALTO_COMANDO`, quatro origens transacionais, outbox durável, embed formal e canal privado
declarativo. Nenhum Discord real ou produção foi tocado.

### Ação em andamento

Nenhuma alteração está em andamento. Transferências, os vinte e cinco cortes acessíveis da Fase 57 e o
Registro de Desligamentos terminaram em pontos seguros e commitados.

### PRÓXIMA AÇÃO EXATA

Na máquina principal, abrir o checkout oficial e executar primeiro, sem iniciar o bot nem carregar
segredos:

```powershell
git branch --show-current
git status --short
git log -1 --oneline
git log --oneline main..codex/phase-b-transfers
```

Comparar a lista obtida com os commits locais registrados abaixo e confirmar que não
há mudanças locais desconhecidas. Em seguida, reler somente:

- `choque/database.py`, migrations 49–52;
- `choque/tickets.py` e `choque/members.py`, fluxo de Transferências;
- `cogs/ticket_commands.py`, alcançabilidade visual;
- `tests/test_transfer_lifecycle.py`;
- `docs/testing/phase-b-transfers-tdd.md`;
- `choque/dismissals.py`, `choque/personnel.py`, `choque/requests.py` e `choque/activity.py`;
- `cogs/career_commands.py`, `scripts/remodel_discord_layout.py` e
  `tests/test_dismissal_notifications.py`;
- `docs/DISMISSAL_RECORDS_SPEC.md`;
- runbooks de backup/deploy pertinentes.

Não ler nem imprimir valores de ambiente durante essa auditoria. Antes de qualquer mutação, parar e
identificar o escritor único, gerar backup verificável e testar a migration numa cópia. Produção só
pode ser alterada depois dos gates e de nova autorização explícita do proprietário.

### Resultado esperado

Um relatório curto de compatibilidade entre esta branch e a máquina principal, com diferenças,
backup/migration em cópia, gates e smoke. Se tudo estiver verde, pedir autorização para o rollout;
se houver divergência, corrigir localmente e atualizar este handoff sem forçar o código a coincidir
com documentação antiga.

## 3. Estado dos arquivos

### Criados neste checkpoint

- `BOOTSTRAP_PROMPT.md`: protocolo permanente de inicialização e migração de sessão.
- `PROJECT_STATE.md`: estado estrutural consolidado.
- `SESSION_HANDOFF.md`: checkpoint operacional atual.
- `choque/dismissals.py`: política e persistência do boletim público.
- `docs/DISMISSAL_RECORDS_SPEC.md` e `docs/source-prompts/17-dismissal-records-original.md`.

### Modificado neste checkpoint

- `README.md`: a seção de continuidade agora aponta primeiro para o novo protocolo e mantém
  `PROJECT_HANDOFF.md` explicitamente como registro histórico.

### Código funcional alterado neste checkpoint

Migration 52, política de motivo, quatro integrações transacionais, entrega do embed, configuração do
canal privado e auditoria de exposição pública. Ver commits `25c593c`, `8d7a323` e `1526e03`.

### Arquivos que não devem ser alterados nesta etapa

- Qualquer `.env`, banco, backup ou log real.
- `C:\Users\mateu\OneDrive\Imagens\env` e todo o seu conteúdo.
- Configuração ou estado remoto de Discord, Railway, Vercel e Discloud.
- Mudanças não relacionadas que já existam no checkout da máquina principal.

## 4. Alterações não finalizadas

Não existe implementação parcial na branch. O canal de desligamentos existe somente no layout
declarativo; sua criação real é parte do rollout controlado. O trabalho pendente depende da máquina
principal: validar o delta contra o banco/runtime oficial e, depois de autorização, publicar.

## 5. Decisões que afetam a continuação

### S001 — Protocolo permanente

Novas sessões leem `PROJECT_STATE.md` e `SESSION_HANDOFF.md`, validam Git e continuam da próxima ação
exata. `PROJECT_HANDOFF.md` permanece como registro histórico, não como primeiro arquivo de leitura.

### S002 — Sem produção neste computador

Este computador é apenas para desenvolvimento e validação local. Não usar Discord real, banco
remoto, Vercel, Railway/Discloud, push ou deploy aqui.

### S003 — Transferência exige duas decisões humanas

Aprovar o ticket cria uma ficha pendente; somente a análise cadastral posterior aplica exatamente a
patente autorizada e enfileira `MEMBER_SYNC`. Não reativar/criar vínculo na primeira decisão.

### S004 — Teto por guild e legado conservador

`transfer_max_rank_level` tem padrão 3, mas deve ser confirmado na máquina principal. Casos legados
aprovados são `LEGACY_APPROVED` e não recebem patente inferida ou retroativa.

### S005 — Motivo público de desligamento não é entrada humana

Texto livre permanece privado na auditoria/decisão. O boletim usa somente as duas frases fixas,
selecionadas pelo snapshot canônico `ALTO_COMANDO`; não adicionar seletor ou campo de motivo público.

## 6. Bugs e problemas abertos

- Nenhum bug funcional conhecido no corte de Transferências após os gates finais.
- Há 21 avisos conhecidos de depreciação de `label` no `discord.py`; não falham a suíte atual.
- O gate público de segurança continua `FAIL` pelas pendências externas descritas em `SECURITY.md`.
- Estado ao vivo de produção não foi consultado nesta sessão e não deve ser presumido.

## 7. Testes

### Gate funcional do Registro de Desligamentos

- 7 testes focados do novo módulo passaram.
- 575 testes Python passaram; 21 avisos conhecidos de depreciação, sem falha.
- Ruff, compileall, `python main.py --check` e `git diff --check` passaram.
- `main.py --check` confirmou migration 52, 20 cogs, 46 comandos internos e 34 views persistentes.

Esses resultados pertencem ao checkpoint local anterior; devem ser repetidos na máquina principal
antes de qualquer rollout.

### Gate atual da Fase 57

- 1 teste focado dos filtros de candidaturas ao Oficialato passou.
- 100 testes Web passaram em 26 arquivos.
- Typecheck, ESLint e build Next.js passaram.
- `npm audit` encontrou 0 vulnerabilidades.
- 8 E2E passaram; 1 cenário visual Firefox foi intencionalmente ignorado.
- `git diff --check` passou antes dos commits.

### Validação deste checkpoint documental

- Confirmar que os três arquivos existem na raiz e não contêm placeholders de template.
- Executar `git diff --check`.
- Confirmar `git status` limpo após o commit.

## 8. Comandos úteis

### Check local sem Discord

```powershell
.\.venv\Scripts\python.exe main.py --check
```

### Gates Python

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall -q choque cogs main.py
```

### Gates Web

```powershell
Set-Location web
npm audit
npm run typecheck
npm run lint
npm test
npm run build
```

## 9. Fila de execução

### AGORA — auditoria na máquina principal

- [ ] Validar branch, commits, banco em cópia, teto de patente, gates e smoke das migrations 49–52,
  sem mutar produção.

### DEPOIS

- [ ] Com gates verdes e autorização nova, executar merge/push/deploy controlado, validar health,
  migration, Gateway único, duas decisões, outbox e rollback.
- [x] Fase 57 no dashboard: duração de patrulha publicada em `<time dateTime="PT…">`, preservando
  texto, cálculo, efetivo, ordem e dados. TDD `9baa176`/`78c63d4`; 82 testes web, lint, typecheck e
  build verdes; deploy `dpl_eZ6MKwqMesq5YDYQbK743DbC7iys` `READY` em 2026-08-27.
- [x] Fase 57 no dashboard: espera da fila FIFO publicada em `<time dateTime="PT…">`, preservando
  texto, cálculo e ordenação. TDD `e6b26ae`/`2216250`; 91 testes web e gates completos verdes;
  deploy `dpl_8ZDW7nFBeN8FAXcWVpDjnPhpRMtW` `READY` em 2026-08-27.
- [x] Fase 57 na Central de Patrulhas: coleção ativa publicada como lista nomeada, preservando cada
  cartão `<article>`. TDD `d4829d9`/`4b08fb1`; 92 testes web e gates completos verdes; deploy
  `dpl_5LmpUcqayK3kNBg9VePNNRE5nVZt` `READY` em 2026-08-27.
- [x] Fase 57 na Central de Patrulhas: duração operacional publicada em `<time dateTime="PT…">`.
  TDD `2a227e6`/`b5f45bc`; 92 testes web e gates completos verdes; deploy
  `dpl_HjGzeCa13MLxChutQDKMVHSTnnF5` `READY` em 2026-08-27.
- [x] Fase 57 na Central de Patrulhas: instante “desde” e entrada FIFO publicados em `<time
  dateTime>`. TDD `4a42580`/`74bf8c7` e `c8ebb65`/`5703f8b`; 93 testes web e gates completos
  verdes; deploy agrupado `dpl_HqFuYxqJM1LeocWRFDtDfR5rr68s` `READY` em 2026-08-27.
- [x] Fase 57 na Linha de mudanças: início do briefing e data dos eventos publicados em `<time
  dateTime>`. TDD `85dd140`/`07880c4` e `425a69f`/`8200b63`; 95 testes web e gates completos verdes;
  deploy agrupado `dpl_8DtbyzAS5p83KmJSwPWwMV24dtF4` `READY` em 2026-08-27.
- [x] Fase 57 em manutenção e perfil: `Desde` e `Último sync` publicados em `<time dateTime>`. TDD
  `c15202b`/`e019266` e `34843f8`/`756371d`; 97 testes web e gates completos verdes; deploy agrupado
  `dpl_Cmxd8P8muVj3Nc2U3CmnQsHHHwjC` `READY` em 2026-08-27.
- [x] Fase 57 em segurança: início do lockdown e datas dos eventos publicados em `<time dateTime>`.
  TDD `32b4bbf`/`a7314c6`; 99 testes web e gates completos verdes; deploy
  `dpl_BkSZCWmRcqrW4xvgVgea9vaqqgZW` `READY` em 2026-08-27.
- [x] Fase 57 em candidaturas ao Oficialato: formulário, seletor de status e campo de responsável
  publicados com nomes acessíveis. TDD `057f3b1`/`8347a0f`; 100 testes web e gates completos verdes;
  deploy `dpl_GzivhujHQhE3YfMeczQQmawfUsDU` `READY` em 2026-08-27.
- [x] Fase 58 consolidada e publicada em `2f284ba`/`c704553`, sem inventar o trecho ausente do
  prompt original; deploy `dpl_DPCNG8jUHVzxVzFjncvqzF5CK9Js` `READY`.
- [ ] Continuar os blocos restantes do Prompt Master do ecossistema pela ordem da fila oficial.

### BACKLOG

- [ ] Migração única para PostgreSQL/Supabase após ensaio e autorização.
- [ ] Empacotamento/publicação definitiva na Discloud por último.
- [ ] Integração MTA futura.

## 10. Bloqueios

### Máquina e autorização

O próximo passo exige a máquina principal e acesso controlado ao checkout/banco oficial. Esta sessão
não possui autorização para tocar produção. Trocar de máquina não autoriza deploy automaticamente;
o rollout depende de gates verdes e de um novo “pode publicar” explícito.

## 11. Contexto temporário essencial

- `main` e `origin/main` apontavam para `152a397` nesta inicialização.
- A branch de Transferências tinha 13 commits acima de `main` antes do commit documental:
  `8c20229`, `422e213`, `b989588`, `d18e739`, `06ae652`, `7e498b4`, `63da5fa`, `9b654d9`,
  `9a71063`, `0c3a989`, `305888c`, `fab9bbb`, `447ce5e`.
- A branch estava limpa antes da criação destes três documentos.
- Nenhuma variável local foi lida, impressa ou copiada.
- O protocolo e os cortes da Fase 57 acrescentaram `4a5faba`, `2ca8770`, `20d4153`, `5e36506`,
  `098fea0`, `093a1cf` e `d0eecb6`; confirmar o hash do commit documental final com
  `git log -1 --oneline`. O corte FIFO acrescentou `03b2bd6` e `ff86f4e`.
- Um cache antigo de build foi movido para `web/.next-stale-20260826-1542`. A exclusão autorizada
  removeu seu conteúdo comum, mas o Windows/OneDrive reteve cinco diretórios vazios/reparse por ACL;
  eles não aparecem no Git e não afetam build. Não alterar ACL do workspace para removê-los.
- O Registro de Desligamentos acrescentou `25c593c`, `8d7a323` e `1526e03`. O canal ainda não existe
  no Discord real; criar somente no rollout autorizado da máquina principal.

## 12. Não fazer

- Não recomeçar Transferências nem criar outro sistema de tickets/cadastro.
- Não aplicar migrations, inclusive a 52, diretamente no banco oficial antes do teste em cópia e
  backup íntegro.
- Não iniciar uma segunda instância do bot contra o mesmo SQLite.
- Não inferir patente por cargo Discord, nome ou dado legado.
- Não avançar para produção por considerar “deploy” implícito na troca de máquina.
- Não reler o histórico inteiro se estes arquivos e os trechos indicados forem suficientes.

## 13. Verificação de continuidade

Ao assumir:

- [ ] ler `PROJECT_STATE.md` e este arquivo;
- [ ] conferir branch, `git status` e último commit;
- [ ] confirmar que os arquivos citados existem;
- [ ] comparar os 13 commits funcionais;
- [ ] manter a tarefa AGORA;
- [ ] executar a próxima ação exata.
## Checkpoint atual — OAuth de recrutamento e agenda protegida — 2026-09-01

- Novas candidaturas usam Discord OAuth/Auth.js; ID e username editáveis foram removidos da criação.
  Sessão autenticada tem prioridade sobre cookie guest; guest continua somente para legado.
- Agenda não materializa novas turmas para cursos inativos; classes históricas seguem preservadas.
- Validação local: Web typecheck/lint e 10 testes focados; Python 11 testes de cursos, Ruff,
  compileall e diff-check aprovados.
- Ainda pendente: revisão de segurança independente, smoke humano OAuth e publicação Vercel deste
  corte. Não houve deploy externo nesta etapa.
- Últimos commits do corte: `3da71a5` e `65eec7b` em `Desenvolvimento`; `origin/main` não foi
  alterada. O backend grava `discord_account_verified_at` para novas fichas OAuth.

## Checkpoint — hotfix da interação de convocação — 2026-09-01

- Causa confirmada nos logs: atualizações de mensagens/painéis sofreram HTTP 429 e bloqueavam a
  resposta do botão até ultrapassar a janela do Discord.
- Aceite e recusa passam a executar `defer` efêmero imediatamente, enviam o resultado via followup e
  atualizam as superfícies somente depois.
- A convocação de Dantas permanece `PENDING` em produção; o clique com erro não foi persistido.
- Gates locais: `668 passed`, Ruff, format-check, compileall, `CHECK_OK` migration 80, secret scan e
  diff-check.
- Hotfix `3d2e7f9` publicado em `main`/`Desenvolvimento` e na Discloud. Backups íntegros pré/pós:
  `choque_bgr-20260901T214305Z.db` e `choque_bgr-20260901T214859Z.db` (migration 80, FK=0).
- O primeiro start caiu sem traceback durante a rajada de sincronizações; a reativação permaneceu
  Online por mais de três minutos, Gateway em duas guilds, health HTTP 200 e código carregado
  confirmado por `LIVE_HOTFIX_OK`. Pendente somente Dantas repetir o clique real.

## Checkpoint — jornada pública de recrutamento P1 — 2026-09-04

- O corte local ativo acrescenta `DESIGN.md`, a rota `/recrutamento/requisitos` e o componente
  compartilhado `RecruitmentProgress` com cinco etapas acessíveis.
- A criação e a retomada de candidatura `DRAFT` passam por Requisitos antes da avaliação; idade
  mínima e total de questões são lidos da campanha, sem estimativas hard-coded.
- A landing e a avaliação exibem o mesmo trilho operacional, alinhado à referência visual tática.
- Gates: 6 testes focados, typecheck, ESLint, build e 8 E2E aprovados, 1 Firefox visual já marcado
  como skip pelo projeto. A primeira execução E2E reutilizou indevidamente o servidor dev; após
  encerrá-lo, a execução isolada de produção ficou verde.
- A auditoria premium estrita ainda acusa 132 dívidas preexistentes fora deste corte, principalmente
  ownership de selects/datas e formulários antigos sem contrato de validação. Não foram corrigidas
  de carona.
- Não houve deploy externo. Próxima ação: revisão read-only, confirmação final separada e depois
  autosave/retomada resiliente.

## Checkpoint — revisão e envio do recrutamento P1 — 2026-09-04

- `/recrutamento/revisao` apresenta a ficha própria em modo somente leitura, incluindo identidade,
  requisitos e todas as respostas; a API rejeita ficha incompleta e não revela critérios internos.
- A confirmação irreversível foi separada da avaliação e exige aceite explícito. O envio bem-sucedido
  abre `/recrutamento/enviado` com protocolo, data, próximos passos e acesso ao acompanhamento.
- O estado de avaliação concluída agora encaminha à revisão em vez de executar o submit diretamente.
- Evidência fresca: 88 testes Python afetados, 127 testes Web, Ruff, typecheck, ESLint, build,
  8 E2E aprovados (1 skip preexistente), compileall, `main.py --check`, scanner de segredos e
  `git diff --check` verdes.
- Não houve deploy externo. Próxima ação: finalizar gates, commit/push privado em `Desenvolvimento`
  e seguir para autosave/retomada resiliente.
