# Handoff detalhado — reformulação integral do portal CHOQUE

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

A fila Web detalhada abaixo permanece separada e inalterada por este lote.

> Correção02/11: apresentação das medalhas corrigida; Membro CHOQUE mencionado e
> reação aplicada no cartão200h, com aviso novo deduplicado. Runtime Online/API200,
> schema101. Plano das medalhas e SESSION_HANDOFF têm a evidência atual. Nenhuma
> etapa desta fila foi promovida; trabalho local do ciclo de horas separado.

> 02/11/2026: medalhas200..1000h publicadas isoladamente; nove cargos reais e
> entrega200h confirmada ao único elegível. Nenhum300h+. Online/API200/schema101.
> Nenhuma etapa do site/main/ciclo de horas foi promovida por este corte.
> Retomada: `ACTIVITY_MILESTONES_1000H_EXECPLAN.md` e topo do SESSION_HANDOFF.

> 31/10/2026: recusa corrigida no pedido de **TAG DC Orgs**, publicado isoladamente
> com schema101. A recusa de26/10 era da Central MTA. Online/API200/heartbeats novos;
> 16 registros e 237 outros arquivos preservados. Smoke humano pendente. Retomar
> por `ORG_TAG_REJECTION_20261031.md`; nenhuma etapa da fila do site foi promovida.

> 26/10/2026: Ranking Top50 e recusa administrativa de Tags publicados isoladamente;
> a fila do site deste documento permanece inalterada. Main/backlog não promovidos.
> Evidência atual, hashes e recuperação: `RANKING_TAG_RELEASE_20261026.md`.
> Runtime schema100/Online/API200/heartbeat novo; smoke humano dos ajustes pendente.

> 30/09/2026: release isolado de entrada/saída e CHOQUE Security em produção via PR #44 / main `60d3511`. Isso não promove a fila do site nem os 38 commits anteriores de Desenvolvimento. Checkpoint operacional atual, recuperação e drift: `CHOQUE_SECURITY_ENTRY_EXIT_EXECPLAN.md`. As referências de remotos abaixo são históricas; conferir `git remote -v` antes de operar.

**Atualizado:** 14/09/2026, Dashboard, Readiness, Changes, Audit e Perfil validados localmente.

**Branch:** `Desenvolvimento`.

**Base funcional recebida:** `429e98c` (`docs: record phase 57 officer filter rollout`).

**Commit do checkpoint:** confirmar com `git log -1 --oneline`; ele contém implementação, testes,
ExecPlan e este handoff.

**Remoto canônico de desenvolvimento:** `private/Desenvolvimento` — `EoPaiva/CHOQUE-BGR`.

**Remoto que não deve ser atualizado:** `origin/main` — repositório público
`EoPaiva/BotDiscordOasisCustom`.

## Ponto exato em que o trabalho parou

Os cortes P1/P2 de recuperação, navegação anterior, serialização lossless, identificação OAuth do
REC, loadings por etapa, matriz visual/a11y pública e lotes administrativos autenticados estão
implementados e validados. A página principal da branch independente `private/UXLAB` foi portada
seletivamente para `/`, sem trazer seu dashboard fictício: o dashboard real permanece em
`/dashboard` e os indicadores públicos usam o novo agregado interno `/v1/public/landing`.

A raiz passou na matriz 320–1920 px, Axe, escala 125%, baselines desktop/mobile e orçamento de
performance. A jornada real de recrutamento também foi portada, mantendo ID Discord informado sem
OAuth obrigatório e protegendo o dossiê por acesso efetivo `recruitment.read`. Nada deste corte foi
publicado em produção. A revisão independente do corte terminou sem P1/P2. O próximo trabalho é o
dashboard real na fila P3; leitor de tela manual permanece pendente.

## Legenda da fila

- **CONCLUÍDO:** existe implementação e evidência suficiente para este requisito.
- **PARCIAL:** existe base útil, mas o requisito completo ainda não foi atingido.
- **PENDENTE:** a superfície/fluxo requerido ainda não existe.
- **CONDICIONADO:** só pode avançar depois de contrato/dados/gates reais; não pode usar mock como
  produção.

## Fila integral — segurança e recrutamento público

| Item | Estado | Evidência atual | Trabalho restante |
| --- | --- | --- | --- |
| Identidade visual pública | CONCLUÍDO | Landing militar escura, brasão, tipografia e CTA existem | Preservar por baseline visual |
| Posse da candidatura | IMPLEMENTADO/P0 | Novas fichas sem sessão usam cookie guest aleatório, `httpOnly` e assinado; ID/username Discord não são solicitados | Revisão independente e smoke público |
| Posse x membership | IMPLEMENTADO/P0 | Guest mantém verificação de conta e guild nulas; sessão OAuth preserva `guildVerified` separado | Validar expiração e conta fora da guild |
| Compatibilidade de candidaturas ativas | IMPLEMENTADO/P0 | Sessão OAuth e cookie guest continuam retomando suas respectivas fichas sem troca de dono | Testar cookie expirado sem apagar histórico |
| Requisitos como etapa própria | CONCLUÍDO/P1 | Rota dedicada usa mínimo de idade e quantidade de questões da campanha | Smoke OAuth humano antes do rollout |
| Dados reais da campanha | CONCLUÍDO/P1 | Status, nome e quantidade de questões vêm do contrato público | Preservar em regressão |
| Stepper completo | CONCLUÍDO/P1 | Identificação, Requisitos, Avaliação, Revisão e Envio usam `aria-current` | Preservar em regressão |
| Uma pergunta por vez | CONCLUÍDO | Componente focado e acessível existe | Preservar |
| Progresso visível | CONCLUÍDO | Posição, total, percentual e barra estão visíveis na avaliação | Preservar |
| Alternativas acessíveis | CONCLUÍDO | Radio/checkbox nativos e card clicável | Adicionar confirmação visual não baseada apenas em cor |
| Navegação anterior | CONCLUÍDO | Retorno server-side respeita `allow_back`, posse, estado e tempo original | Preservar testes de concorrência e expiração |
| Autosave server-side | CONCLUÍDO | Draft persiste com saving/saved/error, retry, blur/visibility e dirty guard | Preservar |
| Erros orientados a ação | CONCLUÍDO/P1 | Falhas de carga/mutação ficam na jornada com próxima ação e referência sanitizada | Smoke humano antes do rollout |
| Revisão de respostas | CONCLUÍDO/P1 | Rota read-only contém identificação, requisitos e todas as respostas | Smoke OAuth humano antes do rollout |
| Confirmação final | CONCLUÍDO/P1 | Aceite explícito e envio irreversível em componente separado | Smoke OAuth humano antes do rollout |
| Tela de sucesso | CONCLUÍDO/P1 | Estado persistido, protocolo, data, próxima etapa e CTAs | Smoke OAuth humano antes do rollout |
| Retomada em outro dispositivo | LIMITADA/EXPLÍCITA | Guest retoma no mesmo navegador; protocolo permanece visível, mas não concede posse sozinho | Definir recuperação segura sem reintroduzir OAuth obrigatório |
| Status/timeline | PARCIAL | Estados reais e stepper básico existem | Linguagem pública, próxima etapa e semântica `aria-current` |
| Mobile público | PARCIAL | 320/390/768/1024/1440/1920 sem overflow em matriz automatizada | Zoom 125% e safe-area real |

## Fila integral — fundação visual e qualidade transversal

| Item | Estado | Evidência atual | Trabalho restante |
| --- | --- | --- | --- |
| Tokens de cor/tipo/espaço | CONCLUÍDO | `globals.css` e fontes centralizadas | Remover duplicações conforme cortes reais |
| Estados de controles | CONCLUÍDO | focus, disabled, loading, reduced motion | Preservar e expandir somente onde faltar |
| Primitives de domínio | PARCIAL | Registry Discord compartilhado por Portaria, Tickets e Configurações | Filtros, decisão, timeline, charts, feedback, toast e tooltip |
| Mapa/wireframes/arquitetura | PENDENTE | Não foram entregues antes da implementação inicial | Registrar por superfície antes do respectivo corte |
| Regressão visual por baseline | PARCIAL | Login, recrutamento, acesso negado, Portaria, Tickets e Configurações usam `toHaveScreenshot` | Expandir por corte sem mascarar dados factuais |
| Rotas autenticadas no visual gate | PARCIAL | Portaria, Tickets, Configurações, Dashboard, Prontidão, Mudanças e Auditoria usam identidade/API sintéticas isoladas | Demais módulos administrativos |
| Matriz de viewports | CONCLUÍDO/PÚBLICO | 320, 390, 768, 1024, 1440 e 1920 com capturas e overflow medido | Adicionar rotas autenticadas e zoom 125% |
| Auditoria a11y automática | PARCIAL | Público e primeiro lote administrativo passam Axe; admin cobre contraste, reduced motion e drawer por teclado | Leitor de tela manual e demais rotas autenticadas |
| Orçamento de performance | IMPLEMENTADO/P2 | Gate público local mede LCP, CLS, JS, bytes, recursos e polling | Acrescentar p75 de campo e orçamento GPU antes de charts/3D |

## Fila integral — superfícies administrativas

| Superfície | Estado | O que já existe | O que falta obrigatoriamente |
| --- | --- | --- | --- |
| Topbar | PARCIAL | Estado e usuário | Contexto da página, notificações reais, data/hora factual |
| Dashboard | CONCLUÍDO/LOCAL | KPIs, gráfico canônico de 7 dias, ações rápidas com RBAC, atividade recente, saúde Web/API/Banco/Bot, patrulhas, fila, pendências e briefing | Promoção depende de autorização e gates de produção |
| Readiness | CONCLUÍDO/LOCAL | Ritmo semanal canônico, alertas deduplicados, estados de atividade, tabela e composição operacional | Promoção depende de autorização e gates de produção |
| Changes | CONCLUÍDO/LOCAL | Métricas, filtros parametrizados, busca, timeline factual e detalhe seguro | Promoção depende de autorização e gates de produção |
| Audit | CONCLUÍDO/LOCAL | Períodos, filtros, busca, timeline e detalhe seguro com IDs lossless | Promoção depende de autorização e gates de produção |
| Perfil | CONCLUÍDO/LOCAL | Avatar factual opcional, identidade, funções, acesso, atividade, cursos, ADVs e timeline | Promoção depende de autorização e gates de produção |
| Membros | PARCIAL | Métricas e tabela | Roster pesquisável e hierarquia visual |
| Dossiê de membro | PARCIAL | Identidade, timeline, cursos, disciplina e elegibilidade | Avatar opcional e seções progressivas/recolhíveis |
| Carreira | PARCIAL | Quadro, elegibilidade e movimentações | Composição menos tabular e progressão mais clara |
| Fila de oficialato | PARCIAL | Filtros e tabela | Cards/estados/ações com arquitetura própria |
| Dossiê de oficialato | CONCLUÍDO/PARCIAL | Respostas, notas, entrevista e decisão | Regressão visual/a11y autenticada |
| Recrutamento admin | PARCIAL | Fila e filtros | Sair do CRUD genérico, preservar filtros/RBAC |
| Dossiê de recrutamento | CONCLUÍDO/PARCIAL | Identificação, respostas, integridade, histórico e ações | Regressão visual/a11y autenticada |
| ADV | PARCIAL | KPIs e tabelas disciplinares | Painel dedicado, gravidade, detalhe, timeline, expiração e ações |
| Cursos | PARCIAL | Cards de catálogo | Descrição, requisitos, ações, progresso e histórico renderizado |
| Transferências | PENDENTE | Fluxo aparece genericamente no inbox | Rota própria, TRF-ID, origem, patente, responsável, timeline e duas decisões |
| Tickets | PARCIAL | Fila e configuração Discord | Detalhe, participantes, transcript/histórico, encerrar/reabrir |
| Inbox | PARCIAL | Lista e decisão genérica | Links/ações especializadas por tipo |
| Central administrativa | PARCIAL | Seletores funcionais | Pesquisa por nome, paginação/filtro, labels e escala segura |

## Fila integral — inteligência e visualizações avançadas

| Item | Estado | Dependência | Critério de entrada |
| --- | --- | --- | --- |
| Analytics | PENDENTE | DTOs agregados reais | Origem, período, timezone e `generated_at` definidos |
| Gráfico principal | PENDENTE | Analytics | Biblioteca/primitive escolhida com a11y e bundle medido |
| Heatmap | PENDENTE | Dimensões canônicas | Não criar se o banco não possuir dimensão espacial/temporal válida |
| Exportação | PENDENTE | Autorização e agregação | Formato, limite, auditoria e proteção contra CSV injection |
| Neural Core | CONDICIONADO | Contrato de relações reais | Finalidade operacional e dados comprovados |
| QG 3D | CONDICIONADO | Mesmo contrato do fallback 2D | Paridade 2D, orçamento GPU/JS, reduced motion e fallback |

## Fila integral — revisão, publicação e produção

| Gate | Estado atual | Exigência por corte |
| --- | --- | --- |
| Testes focados | VERDE NO CORTE P1 | Repetir regressões de compatibilidade por corte |
| Typecheck/lint/build Web | VERDE EM 13/09/2026 | Repetir após cada corte Web |
| Python/Ruff/compileall | VERDE EM 13/09/2026 | Repetir quando API/domínio/schema mudarem |
| Segurança | VERDE NO CORTE ATUAL | Reviewer independente sem P1/P2 e testes negativos de acesso ao dossiê |
| QA/a11y/visual | PARCIAL VERDE | Matriz pública verde; autenticada e manual pendentes |
| Push privado | CONCLUÍDO NO CHECKPOINT | Confirmar `private/Desenvolvimento` com `git log` |
| Remoto público intacto | PENDENTE de confirmação pós-push | `origin/main` deve permanecer no SHA anterior |
| Deploy Vercel | NÃO APLICÁVEL ao checkpoint documental | Só após corte funcional verde e SHA confirmado |
| Restart Discloud | NÃO APLICÁVEL ao checkpoint documental | Só se backend/bot mudar |
| Smoke humano | PENDENTE por natureza | Nunca substituir por smoke HTTP automatizado |

## Comandos mínimos para retomar na outra máquina

```powershell
git fetch private main
git switch main
git pull --ff-only private main
git status --short
git log -1 --oneline
```

Depois, ler nesta ordem:

1. `docs/CROSS_MACHINE_CONTINUATION.md` para sincronizar o checkout;
2. `PROJECT_STATE.md`;
3. `SESSION_HANDOFF.md`;
4. `docs/SITE_REFORMULATION_HANDOFF.md`;
5. a seção `Próxima ação exata` de `docs/SITE_REFORMULATION_EXECPLAN.md`.

Não é necessário reler os prompts de 1.092/1.552 linhas para iniciar o P0; seus requisitos já estão
decompostos nos dois documentos da reformulação.

## Critério para atualizar este handoff

Ao concluir cada corte:

1. mover o item correspondente para CONCLUÍDO somente com evidência recente;
2. registrar SHA, arquivos e testes;
3. atualizar o ponto exato e a próxima ação;
4. listar alterações não commitadas, se houver;
5. distinguir push, deploy, restart e smoke humano;
6. manter pendências e bloqueios explícitos, sem apagar itens da fila.

Quando a sessão atingir aproximadamente 10% restante, atualizar também
`docs/CROSS_MACHINE_CONTINUATION.md`, mesmo que apenas para confirmar que a fonte canônica, os
comandos e a ordem de leitura continuam corretos. Não iniciar novo corte nessa faixa; usar os 5%
seguintes para gates, revisão, correções finais, commit e push.

## Checkpoint P1 — requisitos e progresso público — 2026-09-04

- A landing deixou de exibir duração e contagem de etapas divergentes da campanha; quantidade de
  questões vem do contrato público e candidaturas `DRAFT` retomam pela etapa de requisitos.
- A nova rota `/recrutamento/requisitos` mostra idade mínima, quantidade de questões, identidade
  Discord comprovada e protocolo, sem duplicar nem alterar a candidatura.
- O trilho compartilhado `Identificação -> Requisitos -> Avaliação -> Revisão -> Envio` usa texto,
  número e `aria-current`, funciona por teclado e preserva leitura no mobile.
- `DESIGN.md` formaliza a linguagem visual já aprovada e declara `globals.css` como fonte canônica
  dos tokens em runtime.
- Gates locais deste corte: 6 testes focados, typecheck, ESLint, build e Playwright em Chromium e
  Firefox, desktop/mobile. A auditoria premium encontrou dívida preexistente nas demais telas;
  nenhuma ocorrência nova foi introduzida pela rota de requisitos.
- Não houve deploy, migration, restart ou alteração no Discord. Próximo corte: revisão read-only e
  confirmação final separada antes do envio.

## Checkpoint P1 — revisão, confirmação e envio — 2026-09-04

- A nova rota `/recrutamento/revisao` só carrega candidatura `DRAFT` pertencente à identidade
  autenticada, exige todas as questões encerradas e exibe identificação, requisitos e respostas em
  modo somente leitura.
- O endpoint candidato de revisão não retorna resposta esperada, critérios de avaliação ou dados de
  outra pessoa; pedidos incompletos geram conflito e pedidos de outro candidato não são encontrados.
- O envio definitivo exige confirmação explícita, reaproveita o controle de versão existente e
  redireciona para `/recrutamento/enviado`, que exibe protocolo, data e próximos passos.
- O fim da avaliação não envia mais diretamente: ele encaminha à revisão, preservando as respostas.
- Gates locais deste checkpoint: 88 testes Python afetados, 127 testes Web, Ruff, typecheck,
  ESLint, build, 8 E2E aprovados (1 skip preexistente), compileall, `main.py --check`, scanner de
  segredos e `git diff --check` verdes.
- Não houve deploy, migration, restart nem alteração no Discord. Próximo corte: autosave resiliente,
  navegação anterior conforme a regra canônica e revisão de segurança OAuth.

## Checkpoint P1 — resiliência, CSP e identidade visual — 2026-09-13

- O hash exato do estilo de layout emitido pelo `next/image` foi acrescentado à CSP estrita sem
  liberar `unsafe-inline`; o teste de navegador falha se qualquer violação CSP reaparecer.
- Discord IDs, guild IDs, cargos, canais, categorias e mensagens usados pelos painéis Web são
  serializados como strings na fronteira HTTP. O banco e os serviços internos continuam usando
  inteiros, evitando arredondamento por `Number` no navegador.
- O autosave da avaliação diferencia alteração, salvamento, sucesso e erro; salva também em blur e
  `visibilitychange`, protege saída apenas quando há alteração pendente e oferece retry local.
- Recrutamento, acompanhamento e Oficialato contêm falhas de carregamento/mutação na própria
  jornada, com próxima ação e referência, sem presumir que uma operação falha foi concluída.
- A marca visível usa o novo escudo dourado local fornecido pelo proprietário. O favicon leve foi
  preservado para não aumentar desnecessariamente o custo de todas as requisições.
- Gates deste corte local: 1.021 testes Python, 156 testes Web, 23 E2E aprovados com 1 skip esperado,
  typecheck, ESLint, Ruff, compileall e `git diff --check` verdes. O teste de borda para configuração
  vazia foi escrito vermelho antes da correção e o arquivo completo da API passou com 42 testes.
- Não houve deploy, restart, migration, alteração no Discord, commit ou push neste checkpoint.
  Próximo corte: navegação anterior conforme `allow_back` e revisão da posse guest.

## Checkpoint P1 — retorno seguro e servidor OAuth correto — 2026-09-13

- A API candidata ganhou `POST /v1/recruitment/applications/{id}/previous-question`. O serviço
  reabre somente a última resposta cujo snapshot permite retorno, somente sem questão seguinte
  ativa e nunca depois do vencimento; mantém `started_at`, `expires_at` e rascunho, invalida o token
  anterior, limpa a resposta final enquanto ela volta a ser editável e restaura questões
  condicionais apenas puladas para nova avaliação.
- A UI apresenta posição, total e percentual visíveis. O controle “Voltar à questão anterior” é
  habilitado pelo contrato server-side; quando proibido permanece desabilitado com a justificativa
  factual. Falhas de transporte ficam locais e não simulam sucesso.
- A sessão OAuth passa a guardar somente os servidores relevantes e a identidade de recrutamento
  verifica presença contra o REC CHOQUE configurado. A presença no servidor principal não é mais
  reutilizada como prova de ingresso no servidor de recrutamento.
- Evidência fresca: 100 testes de recrutamento/API, 162 testes Web, lint, typecheck, build, Ruff,
  compileall e 23 Playwright passaram; existe 1 skip visual esperado no Firefox. O fluxo E2E guest
  completo continua passando em desktop, tablet, mobile e Firefox.
- Não houve deploy, restart, migration, alteração no Discord, commit ou push. O próximo corte é
  loading específico por etapa e expansão da matriz visual/a11y; publicação segue proibida até
  autorização explícita do proprietário.

## Checkpoint P1 — loading por etapa e matriz pública — 2026-09-13

- Identificação, Requisitos, Avaliação, Revisão, Envio e Acompanhamento possuem estados de loading
  nomeados, com o passo correto em `aria-current`; a administração também possui loading próprio.
- A matriz reproduziu um bloqueio CSP introduzido pelo `next/image` dentro do loading. O ícone
  decorativo foi migrado para um asset CSS local, removendo o chunk sem nonce sem relaxar a CSP.
- As superfícies públicas `/login`, `/recrutamento` e `/access-denied` passaram em 320, 390, 768,
  1024, 1440 e 1920 px, com overflow, nomes acessíveis, headings, console, page errors, requests,
  screenshots, axe WCAG 2 A/AA e foco por teclado verificados.
- Evidência fresca: 1.025 testes Python passaram e 1 foi pulado; 167 testes Web e 23 E2E passaram.
  Os 9 skips E2E são intencionais: três gates da matriz executam somente no projeto Chromium
  desktop. Ruff, compileall, `main.py --check`, ESLint, typecheck, build, `npm audit --omit=dev` e
  diff-check passaram.
- Nenhum deploy, restart, migration ou alteração no Discord foi realizado. Permanecem pendentes
  zoom 125%, leitor de tela manual, matriz autenticada e baselines visuais estáveis.

## Checkpoint P0/P2 — OAuth, retorno seguro e baselines públicos — 2026-09-13

- Auth.js mantém CSRF ativo e o Discord usa explicitamente PKCE + state. A renovação do timestamp
  recente só ocorre no callback OAuth; refresh comum não amplia a sessão de oito horas.
- Retorno pós-login aceita somente caminhos internos, inclusive após decodificar separadores e
  rejeitar controles/percent-encoding inválido. Sessão expirada abre renovação explícita e troca de
  conta substitui a identidade e as guilds anteriores.
- Baselines visuais revisados cobrem Login, Recrutamento e Acesso negado em desktop/mobile. A matriz
  pública inclui 320–1920 px, escala 125%, axe, teclado, CSP e árvore de acessibilidade Chromium.
- Um único `RegistryResourceSetting` substituiu duplicações em Portaria, Tickets e Configurações;
  seus seletores agora têm nomes acessíveis e mantêm o contrato original das Server Actions.
- Gates locais: 179 testes Web, typecheck, ESLint e build; 27 E2E aprovados e 17 skips esperados por
  projeto. Nada foi publicado. Próximo corte: matriz administrativa autenticada com fixtures
  sintéticas e consolidação dos primitives restantes.

## Primeiro corte administrativo autenticado — 2026-09-13

- O harness usa `next dev` em portas isoladas com `WEB_DEV_DISCORD_ID` e uma API sintética; a própria
  proteção de ambiente impede essa identidade em produção.
- Portaria, Atendimentos e Configurações possuem fixtures contratuais próprias e foram validadas em
  desktop, tablet, mobile, ultrawide e equivalente de zoom 125%, sem acessar Discord ou dados reais.
- Seis baselines desktop/mobile foram revisados. Axe A/AA, contraste, reduced motion, nomes de
  controles, ausência de overflow e o foco do drawer mobile passaram.
- A execução final teve 10 verificações aprovadas e 15 skips esperados pela matriz de projetos.
- A execução encontrou e corrigiu controles de decisão sem nome na Portaria e contraste insuficiente
  nos cabeçalhos das tabelas. O próximo corte é orçamento de performance e expansão gradual para as
  demais rotas administrativas. Nenhum rollout foi autorizado.

## Orçamento público de performance — 2026-09-13

- `/login`, `/recrutamento` e `/access-denied` possuem um gate Chromium contra build de produção
  local para LCP `<= 2.500 ms`, CLS `<= 0,10`, JS inicial `<= 250 KiB`, carga inicial `<= 750 KiB`,
  no máximo 32 sub-recursos e zero `fetch`/`xhr` nos 5,5 s posteriores a `networkidle`.
- O gate revelou que o skeleton baixava a imagem original de 2,10 MB por CSS. Ele agora usa o
  otimizador interno `/_next/image` sem componente cliente; `/recrutamento` caiu de aproximadamente
  2,40 MB para 314 KB incluindo o documento HTML no baseline local, mantendo a CSP estrita.
- Método e baseline estão em `docs/SITE_PERFORMANCE_BUDGET.md`. Medição p75 real continua bloqueada
  até rollout autorizado; nenhum deploy foi realizado.
- Gates: 179 testes Web, typecheck, ESLint, build e 28 E2E passaram; os 20 skips são esperados pela
  divisão dos testes entre Chromium desktop/mobile/tablet e Firefox.

## Segundo corte administrativo autenticado — 2026-09-13

- Centro de Comando, Prontidão, Mudanças e Auditoria foram incluídos com payloads sintéticos
  específicos, sem conexão com produção, banco ou Discord.
- As sete superfícies autenticadas passam reflow, axe, reduced motion, escala 125%, erros de
  console/rede, nomes de controles e 14 baselines desktop/mobile revisados.
- A revisão visual revelou sobreposição entre status e nome nas faixas de Prontidão e falta de
  espaçamento no alerta executivo. Ambos foram corrigidos antes de aceitar os baselines.
- Evidência: 10 verificações administrativas aprovadas e 15 skips intencionais por projeto. Nenhum
  rollout foi executado.
