# Como continuar o projeto em outro computador

> Evidência mais recente deste lote: ensaio remoto APROVADO, schema103 e linhas
> anteriores preservadas; bootstrap sem Gateway aprovado. Delta de14 fontes com
>235 arquivos protegidos. Backup consistente interno preparado. Apply/restart e
>cargo/ACL real ainda pendentes neste checkpoint; próxima ação é aplicar o stage
>`_admin_centers_release_20261102_v1`, verificar saúde e executar o rollout de tickets.

## Estado de publicação do lote atual

O proprietário autorizou publicar centrais/cargo de tickets quando prontos. O ensaio
remoto está em andamento; não presumir deploy/restart concluído pelo push Git.
Ler TICKET_ROLE_ACCESS_EXECPLAN_20261102.md: contém diferenças de runtime preservadas,
ACLs, painel compartilhado e retomada exata. Gate final isolado116 passed; um teste
histórico Security falha por fingerprint, sem alteração dele neste lote. Preservar
trabalho do ciclo local/102; nenhuma atribuição automática do cargo foi autorizada.


## Checkpoint local mais recente — Centrais administrativas — 02/11/2026

Ler primeiro o topo de SESSION_HANDOFF e `ADMIN_CENTERS_EXECPLAN_20261102.md`.
Pendências e Entregas estão implementadas no Discord e passaram no gate focal
isolado de 179 testes. O fechamento integral/Git é registrado no plano. Produção
não foi alterada: publicação, migration 103, restart e smoke humano ainda pendentes.
Escala por cobertura foi apenas explicada; não iniciar sua implementação por engano.

Sincronizar apenas a branch Desenvolvimento do privado `EoPaiva/CHOQUE-BGR` por
ff-only e conferir SHA. Neste PC `private` é canônico; `origin` é público e não deve
receber push. Trabalho local do ciclo de horas/102 e .serena foi preservado e não
integra este corte; não pode ser retomado no outro PC como se estivesse versionado.
Não usar o worktree temporário de QA como checkout de desenvolvimento. A migração 103
foi desenhada para funcionar sem 102, e o transporte inclui somente suas fontes/testes
mais os documentos de continuidade. As evidências de runtime abaixo são históricas.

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
