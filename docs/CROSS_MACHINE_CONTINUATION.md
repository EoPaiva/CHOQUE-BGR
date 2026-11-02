# Como continuar o projeto em outro computador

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

Na outra máquina: conferir git status, branch e URLs. Com checkout limpo, executar
fetch do privado e pull --ff-only de Desenvolvimento; conferir SHA local/remoto.
Neste PC private é canônico e origin é público. Ler SESSION_HANDOFF e os planos das
centrais/tickets. Não repetir apply/restart; retomar pelo teste humano e indicação da
equipe. Não abrir segunda instância contra o mesmo SQLite. Autoridade é a URL privada
https://github.com/EoPaiva/CHOQUE-BGR.git, não o nome do remoto.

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

## Correção mais recente —02/11/2026

Condecorações já corrigidas em produção: nome único, menção Membro CHOQUE e reação.
Cartão200h editado e aviso único com cargo+link enviado; REST conferido. Não precisa
novo deploy, restart ou reparo. Sincronizar privado/Desenvolvimento com ff-only e
ler SESSION_HANDOFF e o topo de ACTIVITY_MILESTONES_1000H_EXECPLAN.md. Preservar as
alterações locais do ciclo de horas, que não fazem parte deste commit/publicação.

## Checkpoint mais recente — 02/11/2026

Medalhas200..1000h em produção: nove cargos sem permissões; um elegível200h recebeu
cargo/anúncio, ninguém300h+. Não precisa novo deploy/restart. Ler SESSION_HANDOFF
e ACTIVITY_MILESTONES_1000H_EXECPLAN.md após ff-only do privado/Desenvolvimento.
Trabalho local do ciclo de horas permanece fora deste checkpoint: preservar os
arquivos sujos identificados no handoff e validá-los separadamente antes de levar
à outra máquina. Nunca transferir bancos/backups/logs/credenciais nem .serena.
Main, site e backlog não foram promovidos. Conferir URLs: private é canônico,
origin neste PC é público.

## Checkpoint mais recente — 31/10/2026

Sincronizar o privado/Desenvolvimento por ff-only, preservando alterações locais.
Ler primeiro SESSION_HANDOFF e `ORG_TAG_REJECTION_20261031.md`. Recusa de TAG DC Orgs
agora publicada no fluxo correto; a de26/10 era de Tags MTA. Runtime schema101,
Online/API200, dois heartbeats novos e16 registros preservados. Smoke humano pendente.
Os sete módulos recuperados do runtime e a integração estão neste checkpoint;
outros deltas reais ainda impedem deploy completo cego. Não levar banco/backup,
logs, credenciais ou o diretório de staging no Git. Main/site/backlog não promovidos.
Neste PC, `private` é o repositório canônico; `origin` é público. Sempre conferir URL.

## Checkpoint mais recente — 26/10/2026

Sincronizar a branch Desenvolvimento do repositório privado canônico por ff-only,
preservando alterações locais, e ler o topo de SESSION_HANDOFF e
`RANKING_TAG_RELEASE_20261026.md`. Ranking Top50/recusa de Tags publicados como delta
de duas fontes, sem promover main/site/backlog. Runtime schema100, Online/API200,
dois heartbeats novos e 239 arquivos protegidos iguais. Smoke humano pendente.
Os nomes de remoto deste guia são exemplos: neste PC o privado é `private`,
enquanto `origin` aponta ao repositório público. Conferir URL antes de enviar código.

## Checkpoint remoto atual — 30/09/2026

Entrada/saída e CHOQUE Security estão em produção via PR #44, main `60d3511`. A continuidade e ferramentas do release estão na branch Desenvolvimento; confirmar seu SHA remoto sem sobrescrever mudanças locais. Leia `CHOQUE_SECURITY_ENTRY_EXIT_EXECPLAN.md` antes de qualquer operação: os 38 commits anteriores não foram promovidos e runtime possui alterações anteriores não versionadas. API/bot foram validados, banco94 íntegro, conta MateusNotazz restaurada e monitor antigo cancelado. Próxima ação separada: reconciliar drift operacional, não deploy completo automático.

Este runbook transporta o estado do projeto pelo Git e pelos documentos versionados. Ele não exige
o histórico desta conversa e não usa o repositório público como fonte da fila atual.

## Fonte canônica

- Repositório privado: `https://github.com/EoPaiva/CHOQUE-BGR.git`
- Branch de continuidade: `Desenvolvimento`
- Remoto usado neste checkout: `private`; conferir sempre a URL antes de operar
- `main` é a branch protegida de produção e não recebe commits diretos.

## Antes de sair do computador atual

O agente deve:

1. parar em um ponto seguro, sem transação, migration ou deploy pela metade;
2. executar os testes proporcionais ao último corte concluído;
3. aos aproximadamente 10% restantes, parar de abrir novos cortes e atualizar obrigatoriamente os
   seis documentos:
   - `PROJECT_HANDOFF.md`;
   - `PROJECT_STATE.md`;
   - `SESSION_HANDOFF.md`;
   - `docs/SITE_REFORMULATION_EXECPLAN.md`;
   - `docs/SITE_REFORMULATION_HANDOFF.md`;
   - `docs/CROSS_MACHINE_CONTINUATION.md`;
4. registrar alterações incompletas, testes, bloqueios e próxima ação exata;
5. fazer commit de todo arquivo necessário à retomada;
6. fazer push para `private/Desenvolvimento`;
7. confirmar que o SHA local e `private/Desenvolvimento` são iguais;
8. confirmar que `private/main` não mudou sem promoção explicitamente autorizada.

Dos 10% aos 5% restantes, executar apenas gates, revisão, reconciliação remota, correções do
checkpoint, commit e push. Esse fechamento também deve ocorrer antes da troca de máquina e às 08:35
quando aplicável. Se o runtime não mostrar a porcentagem, o agente deve antecipar o checkpoint usando
sinais conservadores.

## Opção A — o projeto já existe no outro computador

Abra PowerShell dentro do checkout do CHOQUE e faça primeiro somente verificações de leitura:

```powershell
git status --short
git branch --show-current
git remote -v
git log -1 --oneline
```

### Se `git status --short` mostrar qualquer arquivo

Não use `reset --hard`, `checkout --`, `clean` nem apague arquivos. O trabalho local pode pertencer a
outra sessão. Registre o diff e preserve-o antes de sincronizar:

```powershell
git diff --stat
git diff
```

Nesse caso, reconciliar o trabalho local é uma tarefa própria. Só fazer stash/commit depois de
entender a origem das alterações. Não puxar a `main` por cima de um checkout desconhecido.

### Se o checkout estiver limpo

Confirme que o remoto privado existe. Se já existir como `private`:

```powershell
git fetch private Desenvolvimento
git switch Desenvolvimento
git pull --ff-only private Desenvolvimento
```

Se o remoto canônico não existir, adicione-o como `private` e então sincronize:

```powershell
git remote add private https://github.com/EoPaiva/CHOQUE-BGR.git
git fetch private Desenvolvimento
git switch Desenvolvimento
git pull --ff-only private Desenvolvimento
```

O uso de `--ff-only` impede um merge automático inesperado. Se ele falhar, não force: compare as
branches e preserve os commits locais.

## Opção B — clone novo no outro computador

Escolha uma pasta vazia e clone diretamente o repositório privado:

```powershell
git clone https://github.com/EoPaiva/CHOQUE-BGR.git
Set-Location CHOQUE-BGR
git switch Desenvolvimento
git remote rename origin private
```

Nesse clone, o Git cria o remoto como `origin`; o exemplo o renomeia para `private` para
coincidir com os comandos deste guia e distingui-lo do repositório público no checkout antigo. A
autoridade é a URL `EoPaiva/CHOQUE-BGR`, não o nome local do remoto.

## Confirmação de que o transporte terminou

Depois da sincronização:

```powershell
git status --short
git log -1 --oneline
git rev-parse HEAD
git ls-remote private refs/heads/Desenvolvimento
```

Se o remoto tiver outro nome local, troque apenas `private` pelo nome confirmado em `git remote -v`.

Critérios:

- `git status --short` não produz saída;
- a branch atual é `Desenvolvimento`;
- o SHA de `HEAD` coincide com o SHA remoto de `Desenvolvimento`;
- os seis documentos de continuidade existem.

## Ordem de leitura para a nova sessão

Na outra máquina, envie ao Codex a instrução:

> Continue o CHOQUE-BGR a partir dos arquivos versionados. Leia primeiro
> `PROJECT_STATE.md`, depois `SESSION_HANDOFF.md`,
> `docs/SITE_REFORMULATION_HANDOFF.md` e somente a próxima seção aplicável de
> `docs/SITE_REFORMULATION_EXECPLAN.md`. Valide Git e execute a “Próxima ação exata”. Não reinicie
> a análise e não publique no repositório público.

O agente deve ler nesta ordem:

1. `PROJECT_STATE.md` — arquitetura, invariantes e regras permanentes;
2. `SESSION_HANDOFF.md` — checkpoint operacional mais recente;
3. `docs/SITE_REFORMULATION_HANDOFF.md` — item a item concluído/parcial/pendente e ponto exato;
4. `docs/SITE_REFORMULATION_EXECPLAN.md` — plano vivo e critérios do corte atual;
5. `PROJECT_HANDOFF.md` — somente quando um detalhe histórico for necessário;
6. `docs/PHASE_QUEUE.md` — para verificar a fila ampla depois do corte atual.

Não é necessário reler todo o repositório nem os prompts enormes para começar. O estado real do
código prevalece se algum documento estiver desatualizado; nesse caso, corrigir os documentos antes
de avançar.

## Como retomar o trabalho

1. executar `git status --short`, `git branch --show-current` e `git log -1 --oneline`;
2. localizar a seção **Ponto exato em que o trabalho parou** no handoff detalhado;
3. confirmar a existência dos arquivos citados;
4. iniciar pela **Próxima ação exata** do ExecPlan;
5. usar teste RED antes do GREEN em bugs/segurança;
6. atualizar o progresso ao fechar cada corte;
7. seguir automaticamente para o próximo item desbloqueado, sem omitir pendências.

## Segredos e ambiente local

O Git transporta código e documentação, não credenciais. No outro computador:

- nunca copiar `.env`, token Discord, banco de produção, cookie, dump ou log para o repositório;
- obter variáveis apenas pelo mecanismo seguro já usado naquele computador/provedor;
- não imprimir segredos no terminal ou no chat;
- não iniciar uma segunda instância do bot contra o mesmo SQLite;
- não rodar migration em produção antes de backup e ensaio em cópia;
- não presumir que um deploy web também reiniciou o bot.

Se o objetivo imediato for apenas desenvolvimento Web, não é necessário carregar segredos do bot.

## Se houver divergência entre computadores

Prioridade:

1. estado real do Git e do código;
2. `SESSION_HANDOFF.md`;
3. `docs/SITE_REFORMULATION_HANDOFF.md`;
4. `PROJECT_STATE.md`;
5. ExecPlan/fila;
6. histórico da conversa.

Nunca forçar o código a coincidir com um documento antigo. Investigar a divergência, preservar os
dois lados e atualizar o handoff com a resolução.

## Fechamento da sessão no outro computador

Repetir o mesmo protocolo:

```powershell
git status --short
git diff --check
git log -1 --oneline
```

Depois de testes e revisão, atualizar os documentos, fazer commit atômico, sincronizar com
`private/Desenvolvimento` usando `pull --ff-only` se necessário, fazer push e registrar o SHA.
Não criar branch auxiliar sem autorização; trabalho parcial não validado permanece sem commit e é
descrito no handoff. `main` continua reservada à promoção autorizada para produção.
