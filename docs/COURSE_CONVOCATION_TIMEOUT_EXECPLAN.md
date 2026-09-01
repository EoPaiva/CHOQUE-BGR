# ExecPlan — timeout durável das convocações de cursos

## Objetivo

Garantir que cada convocação sequencial de instrutor principal ou auxiliar tenha prazo durável,
configurável e, por padrão, de duas horas. O prazo e a decisão ficam no SQLite; mensagens Discord
são apenas projeções recuperáveis desse estado.

## Estado inicial confirmado em 2026-09-01

- Branch de trabalho: `Desenvolvimento`, no commit `32395be`.
- Migração mais recente no código: 79.
- O fluxo sequencial de `7effa33` usa `guild_settings` para lembrar apenas candidato pendente,
  entregues e recusados; não há deadline, IDs de mensagens nem CAS da decisão.
- A tarefa não autoriza deploy, restart, migração em produção, alteração direta no Discord, push ou
  promoção para `main`.
- `uv.lock` e os diretórios temporários já presentes pertencem ao usuário e não entram neste trabalho.

## Desenho e decisões

1. A migração 80 cria uma tabela aditiva de convocações com função, candidato, versão da vaga,
   prazo, estado, motivo e IDs de canal/mensagem. Um índice parcial permite uma única convocação
   `PENDING` por turma/função.
2. Cada turma mantém filas independentes para `PRIMARY` e `AUXILIARY`. Um candidato não é repetido
   na mesma turma/função e uma convocação pendente na outra função também o reserva, impedindo que
   a mesma pessoa seja chamada simultaneamente como principal e auxiliar.
3. Aceite, recusa e expiração usam update condicional dentro da transação. Aceite também atribui a
   vaga na mesma transação, impedindo que timeout e clique vençam juntos.
4. O worker consulta convocações vencidas no banco a cada minuto. Primeiro confirma a expiração no
   banco, depois tenta atualizar a mensagem e convocar o próximo. Mensagem/canal ausente não desfaz
   nem corrompe a decisão.
5. `course_staff_invitation_timeout_minutes` fica configurável por guild, com padrão 120.
6. A mensagem usa timestamps nativos Discord relativos e completos. Nenhum `View(timeout=7200)` ou
   timer em memória define a regra de negócio.

## Etapas e progresso

- [x] Inventariar e ler documentação, handoffs, auditorias, planos e instruções aplicáveis.
- [x] Comparar branch, remoto, histórico, worktree, migrações, implementação e testes.
- [x] Implementar migração 80 e configuração padrão.
- [x] Implementar domínio transacional e CAS das convocações.
- [x] Integrar entrega, botões persistentes, worker de expiração e atualização de mensagens.
- [x] Adicionar testes obrigatórios de domínio, concorrência, restart e falha Discord.
- [x] Executar gates focados, relacionados e completos; corrigir apenas regressões da tarefa.
- [x] Atualizar estado, handoff, fila e operação com resultados e limites de publicação.
- [x] Revisar diff, criar commit local em `Desenvolvimento` e registrar o SHA (`dd04b72`).

## Evidências locais

- Testes focados: 20 aprovados.
- Testes relacionados: 70 aprovados.
- Suíte completa: 667 aprovados, com 21 avisos de depreciação preexistentes.
- Ruff, format-check, compileall, `main.py --check` (`migration=80`) e diff-check aprovados.

## Critérios observáveis de aceite

- Uma convocação recém-criada persiste `expires_at = created_at + duração configurada`.
- Antes do prazo, o worker não altera o estado; no prazo ou depois, apenas uma transição para
  `EXPIRED` ocorre e o candidato seguinte pode ser criado.
- Aceite antes do prazo atribui exatamente uma vez e impede expiração posterior.
- Clique e worker concorrentes deixam exatamente um resultado terminal.
- Recusa manual continua avançando a fila.
- Reiniciar o serviço e reabrir o mesmo banco preserva e processa convocações vencidas.
- Instrutor principal e auxiliar seguem as mesmas garantias, sem cancelar ou remover a turma.
- Falha ao buscar/editar mensagem não muda a decisão já confirmada no banco.

## Rollback e operação

O código pode ser revertido pelo commit da tarefa; a tabela aditiva deve permanecer para preservar
histórico.

## Rollout de produção — 2026-09-01

- `main` e `Desenvolvimento`: `2cbe3f3`.
- Backup pré-corte: migration 79, `integrity=ok`, FK=0, SHA-256
  `5c73d99d765c47cef1d80c3a10d496ddf701e19b5263ce9ae19054fa74ddb351`.
- Discloud `choque-bgr-api`: Online, `CHECK_OK`, migration 80, Gateway conectado e health HTTP 200.
- Backup pós-corte: migration 80, `integrity=ok`, FK=0, SHA-256
  `691d5e67c5036aed4ddf035b4934cc90a09aa135634ca62d07ba33e5756f2b94`.
- Vercel `/status`: HTTP 200; nenhum deploy Web foi necessário.
- Rollback preservado pelo backup v79 e pelo commit anterior `32395be`.
- Pendente somente o smoke humano no próximo convite real.

## Hotfix de reconhecimento da interação — 2026-09-01

- O primeiro smoke real revelou que o callback aguardava consultas e a atualização de todos os
  painéis antes de responder ao Discord. Sob respostas HTTP 429 da API do Discord, isso excedia a
  janela da interação e mostrava `CHOQUE não respondeu a tempo`.
- Aceite e recusa agora fazem `defer` efêmero como primeira operação, confirmam o resultado por
  `followup` e somente depois atualizam mensagem e painéis. A transação e as regras de fila não
  mudaram.
- A consulta operacional confirmou que a convocação de Dantas continuava `PENDING`; o clique com
  timeout não atribuiu a vaga nem gerou duplicidade.
- Regressão automatizada comprova a ordem `defer -> domínio -> followup -> refresh`. Suíte completa:
  668 testes aprovados; Ruff, format-check, compileall, `main.py --check`, secret scan e diff-check
  aprovados.
- Hotfix `3d2e7f9` promovido para `main` e `Desenvolvimento` e publicado na Discloud. O pacote foi
  gerado por `git archive` do commit, sem incluir o `uv.lock` ou diretórios temporários locais.
- Backup pré-publicação: `/home/user_discloud/data/security_backups/choque_bgr-20260901T214305Z.db`,
  migration 80, integridade `ok`, FK=0, SHA-256
  `2f47013c14bb72e601a2c537fc0cb8de116c96f42a0a7b4133a6913bfac490af`.
- A primeira inicialização ficou Offline durante a rajada de sincronizações, sem traceback; o app
  foi reativado e permaneceu Online por mais de três minutos, Gateway em duas guilds e health HTTP
  200. A inspeção no contêiner retornou `LIVE_HOTFIX_OK`.
- Backup pós-publicação: `/home/user_discloud/data/security_backups/choque_bgr-20260901T214859Z.db`,
  migration 80, integridade `ok`, FK=0, SHA-256
  `543225df2ec9e8a1f11f54e3309bf2cd8da9a6549fcd0e22927978184da7ccf8`.
