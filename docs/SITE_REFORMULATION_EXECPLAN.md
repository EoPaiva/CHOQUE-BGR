# ExecPlan — reformulação integral do portal CHOQUE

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

Nenhum item da fila Web deste plano foi promovido por este lote Discord.

> Correção02/11: condecorações com nome único, menção Membro CHOQUE e clapping/👏;
> cartão200h reparado e aviso único com cargo+link enviado.35 testes/revisão PASS;
> Online/API200/schema101. Evidência no topo de ACTIVITY_MILESTONES_1000H_EXECPLAN.md.
> Não promove a fila deste site/main nem o ciclo de horas local.

> 02/11/2026: nove medalhas200..1000h criadas; um elegível200h recebeu cargo/anúncio,
> nenhum300h+. Apenas ActivityCommands publicado,241 outros arquivos e schema101
> preservados; Online/API200. `ACTIVITY_MILESTONES_1000H_EXECPLAN.md`. Fila do site,
> main e trabalho local do ciclo de horas permanecem separados.

> 31/10/2026: corrigida a recusa para **Solicitar TAG DC Orgs**; o corte26/10 era de
> Tags MTA. Orgs publicado por delta de cinco fontes, schema101, Online/API200 e
> dois heartbeats novos. Histórico16 e 237 outros arquivos preservados; smoke humano
> pendente. `ORG_TAG_REJECTION_20261031.md`. Este corte não promove a fila do site/main.

> 26/10/2026: apenas Ranking Top50 e recusa administrativa de Tags foram publicados
> por overlay de duas fontes. Site/fila deste plano e main não foram promovidos.
> Runtime schema100, Online/API200/heartbeat novo. Evidência operacional atual:
> `RANKING_TAG_RELEASE_20261026.md`; seguir SESSION_HANDOFF para retomada.

> Checkpoint 30/09/2026: somente entrada/saída e CHOQUE Security foram promovidos à main/produção (PR #44, `60d3511`). A fila do site permanece separada. Leia `CHOQUE_SECURITY_ENTRY_EXIT_EXECPLAN.md` antes de publicar qualquer pacote: há divergência preexistente entre runtime e Git.

**Status:** ativo.

**Início:** 27/08/2026.

**Fonte operacional:** este plano, `docs/SITE_REFORMULATION_HANDOFF.md`, `SESSION_HANDOFF.md` e o
estado real do Git.
**Destino Git de desenvolvimento:** `private/Desenvolvimento` (`EoPaiva/CHOQUE-BGR`). A branch
`main` é protegida e só recebe promoção após gates e autorização explícita. O remoto público
`origin` (`EoPaiva/BotDiscordOasisCustom`) não recebe estes cortes sem uma ordem explícita que
reverta esta decisão.

## Objetivo

Entregar tudo o que ficou incompleto nos Prompts Masters de reformulação visual e identidade do
portal, sem perder funções, regras, histórico, RBAC ou contratos existentes. A execução não pode
reduzir o trabalho a troca de cores: cada superfície deve ter arquitetura de informação própria,
fluxo completo, dados canônicos, acessibilidade, responsividade, performance e regressão visual.

Os arquivos-fonte auditados são:

- Prompt de reformulação completa, SHA-256
  `808436337D493D5548FF12696DEC465A2DC6BF6B6A983FF191861D6AD25D3B45`;
- Prompt de identidade/design system, SHA-256
  `78C71E32434F0B6B1DC711B51E2BC872A5406B47E043817BD7624038ADFA5221`.

O segundo arquivo termina incompleto após `Status com:`. Nenhum conteúdo posterior será inventado.

## Regras invariantes

- Segurança, integridade de dados e decisão humana têm precedência sobre aparência.
- A posse da conta Discord deve ser comprovada por OAuth; ID e nome digitados não constituem
  identidade.
- Posse da conta e presença na guild são fatos diferentes. Candidato externo pode não estar na
  guild, mas precisa provar a conta usada.
- Navegador não acessa banco ou Discord diretamente; mutações continuam na API/serviços canônicos.
- Nenhuma métrica, topologia, mapa, alerta, relação ou estado pode ser simulado como produção.
- Neural Core e QG 3D só entram sobre contratos reais, com orçamento medido e alternativa 2D
  acessível com paridade funcional.
- Não remover URLs, ações, RBAC, auditoria, protocolos ou recursos existentes durante o redesign.
- Local verde, deploy técnico, restart do bot e smoke humano são evidências distintas.
- Cada corte deve ser reversível, testado, revisado e pequeno o bastante para retomada segura.

## Regra permanente de continuidade e publicação

Às 08:35 (America/Sao_Paulo), antes de qualquer troca de máquina/sessão ou quando a janela de
contexto atingir aproximadamente 10% restante:

1. parar em fronteira transacional segura;
2. executar os gates proporcionais ao corte concluído;
3. parar de abrir novos cortes e atualizar os seis documentos: `PROJECT_STATE.md`,
   `PROJECT_HANDOFF.md`, `SESSION_HANDOFF.md`, este ExecPlan,
   `docs/SITE_REFORMULATION_HANDOFF.md` e `docs/CROSS_MACHINE_CONTINUATION.md`;
4. reservar a faixa entre aproximadamente 10% e 5% somente para gates, revisão, reconciliação
   remota, correções do checkpoint, commit e push;
5. fazer commit atômico somente do bloco íntegro;
6. fazer push para `private/Desenvolvimento` e confirmar o SHA remoto;
7. nunca enviar código quebrado ou parcialmente implementado apenas para transportar trabalho;
8. se houver trabalho parcial inevitável, preservá-lo no checkout e descrevê-lo no handoff,
   sem criar branch auxiliar sem autorização, sem commit de código incompleto e sem promoção.

## Estado inicial comprovado

- `main` em `429e98c`, worktree limpo no início deste plano.
- A landing pública de recrutamento, avaliação de uma pergunta por vez, status da candidatura,
  design tokens e base responsiva existem.
- O redesign administrativo é parcial; várias páginas ainda são composições genéricas de
  `PageHeader + MetricStrip + DataTable`.
- Não existem superfícies dedicadas para Analytics, Transferências, Neural Core ou QG 3D.
- O teste visual atual captura poucas rotas e não possui comparação por baseline.
- A identidade pública do recrutamento aceita ID/usuário Discord autodeclarados e assina cookie
  para esse valor. Esse é o primeiro bloqueio de segurança.
- O status anterior de “Fase 58 concluída” descreve apenas fundação transversal; não representa o
  cumprimento integral das superfícies e jornadas dos prompts.

## Arquitetura da entrega

```text
P0 identidade OAuth comprovada
  -> jornada pública completa
  -> primitives + regressão visual
  -> comando e efetivo
  -> administração especializada
  -> analytics factual
  -> Neural Core/QG 3D factuais + fallback 2D
  -> revisão independente + rollout
```

### ADR de identidade revisado

`docs/adr/011-recruitment-discord-identity.md` registra a decisão vigente:

- opções rejeitadas: Discord ID autodeclarado como prova e OAuth obrigatório para candidatura;
- opção escolhida: cookie guest opaco e assinado para posse da ficha pública, mantendo Auth.js
  Discord para administração;
- candidatura, revisão e envio permitidos sem Discord; vínculo administrativo exigido somente
  antes da aprovação que cria o membro e aciona integrações Discord;
- compatibilidade com candidaturas antigas e sessões OAuth existentes;
- rollback sem apagar cookies, candidaturas ou histórico.

## Fases e critérios de aceite

### P0 — identidade da candidatura e compatibilidade

- [x] Reproduzir por teste a regressão que obrigava OAuth.
- [x] Fazer início/retomada sem sessão usar identidade guest aleatória e assinada, sem campo
  editável de Discord ID ou username como autoridade.
- [x] Manter `discord_account_verified_at` e `guild_membership_verified_at` nulos para guest;
  nunca gravar account ownership ou membership sem evidência.
- [x] Preservar candidatura ativa somente quando a sessão ou o cookie assinado corresponder ao
  dono técnico da ficha.
- [x] Impedir que a identidade guest seja promovida a membro Discord durante a aprovação.
- [x] Invalidar/recusar cookie guest incompatível sem apagar candidatura ou histórico.
- [x] Cobrir CSRF/state/return URL segura, sessão expirada, conta trocada e candidato fora da guild.
- [x] Revisão de segurança independente antes do merge.

### P1 — jornada pública completa de recrutamento

- [x] Landing com dados reais, CTA de retomada e progresso factual; remover números hard-coded que
  possam divergir da campanha.
- [x] Etapa própria de requisitos, mínimo de idade vindo da campanha e checklist explícito.
- [x] Stepper `Identificação -> Requisitos -> Avaliação -> Revisão -> Envio` em desktop e mobile.
- [x] Avaliação com posição, total e percentual visíveis; estado selecionado não apenas por cor.
- [x] Navegação anterior explícita: habilitada somente quando a regra `allow_back` permitir;
  desabilitada com explicação nos demais casos.
- [x] Autosave com `Salvando`, `Salvo`, `Erro`, retry, blur/visibility e proteção apenas enquanto
  houver alteração não confirmada.
- [x] Revisão read-only de identificação, requisitos e todas as respostas; correção somente onde o
  domínio permitir.
- [x] Confirmação final separada com resumo, voltar e envio irreversível.
- [x] Sucesso comprovado pelo estado `SUBMITTED`, com protocolo, data, próxima etapa e CTAs.
- [ ] Retomada em outro dispositivo via OAuth, sem busca pública por protocolo.
- [x] Erros inline orientados a ação e skeletons identificados por etapa, sem presumir sucesso.
- [ ] Matriz 320/390/768/1024/1440/ultrawide, 125% zoom, teclado e leitor de tela.

### P2 — design system executável e regressão visual real

- [ ] Consolidar primitives reutilizáveis de página, filtros, painel de decisão, timeline, cards,
  gráficos, feedback, toast e tooltip sem criar abstrações especulativas.
- [ ] Registrar mapa de telas, wireframes, arquitetura de componentes, estratégia mobile, plano de
  migração visual e checklist de regressão que faltaram antes do código inicial.
- [x] Adotar `toHaveScreenshot` com baselines estáveis nas superfícies públicas, sem mascarar
  conteúdo factual; ampliar a mesma proteção para superfícies administrativas no corte autenticado.
- [ ] Cobrir rotas públicas e administrativas autenticadas em desktop/mobile/tablet/ultrawide.
- [ ] Executar axe/contraste, navegação por teclado, reduced motion e verificação de overflow.
- [x] Definir orçamento de LCP, CLS, JS inicial e polling antes de introduzir charts ou 3D.

### P3 — comando, prontidão, efetivo e carreira

- [x] Dashboard: contexto da página, data real, notificações reais, ações rápidas autorizadas,
  gráfico operacional principal, atividade recente e estado Bot/DB/API/Web.
- [x] Readiness: leitura operacional, alertas e tendências reais, não apenas tabela.
- [x] Changes: filtros, busca, detalhe e timeline factual sem payload interno.
- [x] Audit: filtros, busca, detalhe e visual temporal com projeção segura.
- [x] Perfil: identidade, avatar factual quando disponível, funções, cursos, atividade, ADVs e
  timeline.
- [ ] Membros/dossiê: roster pesquisável, hierarquia visual, avatar opcional, seções recolhíveis e
  histórico completo.
- [ ] Carreira/Oficialato: progressão, elegibilidade, movimentações e filas com composição própria,
  preservando decisão humana.

### P4 — administração especializada

- [ ] ADV: painel dedicado, gravidades `LEVE/MODERADA/GRAVE/GRAVISSIMA`, detalhe, timeline,
  expiração e ações autorizadas sobre o domínio canônico.
- [ ] Cursos: catálogo, descrição, requisitos, inscrição/decisão, progresso e histórico realmente
  renderizado.
- [ ] Transferências: rota própria, protocolo TRF-ID, solicitante, origem, patente anterior,
  responsável, timeline e as duas decisões humanas existentes.
- [ ] Tickets: fila, sala, participantes, transcript/histórico, encerramento e reabertura conforme
  contratos existentes.
- [ ] Inbox: manter visão unificada, mas encaminhar cada tipo ao fluxo especializado.
- [ ] Central administrativa: pesquisa por nome em seletores longos, labels acessíveis, RBAC e
  paginação/filtro sem carregar coleções ilimitadas no navegador.

### P5 — Analytics factual

- [ ] Definir DTOs agregados no backend com origem e `generated_at`; sem consulta direta do browser.
- [ ] Filtros temporais, gráfico dominante, tooltips acessíveis, granularidade, exportação e
  heatmap somente para dimensões que existam no banco canônico.
- [ ] Estados vazio/parcial/indisponível distinguem ausência de dados de falha.
- [ ] Testar autorização, cardinalidade, timezone, períodos vazios, performance e exportação.

### P6 — Neural Core e QG 3D

- [ ] Antes da UI, escrever contrato de dados, finalidade operacional e critérios de utilidade.
- [ ] Neural Core só representa relações comprovadas; nenhuma inferência psicológica, decisão
  automática ou topologia inventada.
- [ ] QG 3D só entra se o mesmo dado tiver visualização 2D completa e acessível.
- [ ] Carregamento dinâmico, pausa fora de viewport, reduced motion, limite de memória/GPU e
  fallback por capacidade.
- [ ] Se os contratos/dados reais não existirem, entregar a infraestrutura documental/API
  necessária e manter a tela fora de produção, sem placeholder enganoso.

### P7 — gates finais e rollout

- [ ] Testes focados, suites Web/Python afetadas, lint, typecheck, build, Ruff/compileall quando
  aplicável, auditoria de dependências, scanner de segredos e `git diff --check`.
- [ ] QA independente de fluxos, acessibilidade, compatibilidade, segurança e performance.
- [ ] Review independente por corte crítico; achados corrigidos e revalidados.
- [ ] Push de desenvolvimento apenas para `private/Desenvolvimento`; confirmar que `origin/main`
  não mudou. Promoção para `main` exige autorização explícita.
- [ ] Confirmar deploy Vercel pelo SHA, HTTP/CSP/logs e páginas públicas.
- [ ] Confirmar runtime Discloud separado, migration/health/Gateway quando o backend mudar.
- [ ] Registrar smokes humanos pendentes sem chamá-los de concluídos.

### Evidência local do corte P1 de resiliência e navegação — 2026-09-13

- O retorno de questão respeita `allow_back`, posse, estado e vencimento no serviço canônico; ao
  reabrir, preserva o cronômetro original e o rascunho, invalida o token anterior e não permite duas
  questões ativas.
- A identidade OAuth do recrutamento verifica a guild REC configurada e retém apenas os IDs das
  guilds relevantes; presença apenas no servidor principal não prova ingresso no REC.
- Cada etapa pública possui loading nomeado e progresso coerente. O ícone decorativo do loading não
  usa `next/image`, evitando o chunk sem nonce que a matriz reproduziu e que a CSP bloqueava.
- A matriz automatizada cobre 320, 390, 768, 1024, 1440 e 1920 px nas superfícies públicas, sem
  overflow, controles sem nome, heading inválido, erro de console, erro de página ou request real
  falho. Axe WCAG 2 A/AA e navegação por teclado também passaram.
- Evidência fresca: 1.025 testes Python passaram e 1 foi pulado; 167 testes Web e 23 E2E passaram,
  com 9 skips intencionais porque os 3 gates da matriz rodam uma única vez no Chromium. Ruff,
  compileall, `main.py --check`, ESLint, typecheck, build, auditoria npm e `git diff --check`
  passaram.
- Não houve deploy, restart, migration ou alteração no Discord. Zoom 125%, leitor de tela manual,
  autenticação visual administrativa e baselines continuam pendentes para o próximo corte.

### Evidência local do corte P0/P2 de identidade e regressão visual — 2026-09-13

- O OAuth Discord declara explicitamente `pkce` e `state`; a configuração não desativa a proteção
  CSRF do Auth.js. O timestamp de autenticação recente só é renovado em callback OAuth real e uma
  conta Discord trocada substitui a identidade anterior sem conservar a associação de guilds.
- O destino pós-login aceita apenas caminhos internos. Formas externas, protocol-relative,
  backslashes, separadores codificados, caracteres de controle e percent-encoding inválido caem em
  `/dashboard`. A tela `reauth=1` sempre exige novo login, mesmo se o cookie antigo ainda existir.
- Cookie guest válido, expirado, emitido no futuro ou adulterado; troca posterior de conta; e
  presença apenas no servidor principal ou no REC possuem testes separados. A candidatura guest
  continua pertencendo ao navegador original e não é silenciosamente vinculada a outra conta.
- As três superfícies públicas possuem baselines `toHaveScreenshot` revisados em Chromium desktop
  e mobile. A matriz também valida reflow em escala de layout 125%, axe WCAG 2 A/AA, teclado e a
  árvore de acessibilidade exposta pelo Chromium. Teste manual em leitor de tela permanece pendente.
- Portaria, Tickets e Configurações compartilham um primitive de seleção do registry Discord. Os
  controles antes renderizados sem associação programática agora têm `label`/`htmlFor`, preservando
  os nomes enviados pelas Server Actions e os IDs como texto lossless.
- Evidência fresca: 179 testes Web, typecheck, ESLint e build passaram; 27 E2E passaram e 17 foram
  pulados intencionalmente por matriz de projeto. Nenhum deploy, restart, migration ou Discord real
  foi alterado.

### Evidência local do primeiro corte administrativo autenticado — 2026-09-13

- Um servidor Next de desenvolvimento isolado usa identidade administrativa e API inteiramente
  sintéticas nos testes. O mecanismo existente `WEB_DEV_DISCORD_ID` continua bloqueado em
  `NODE_ENV=production`; não foi criada rota, cookie ou bypass de autenticação para produção.
- Portaria, Atendimentos e Configurações foram exercitados em 1440 px, 820 px, mobile e ultrawide,
  além do equivalente de browser zoom 125%. A matriz falha por erro de console, erro de página,
  request falho, overflow raiz ou controle sem nome.
- Os seis baselines `toHaveScreenshot` de desktop/mobile foram revisados com fixtures estáveis. O
  badge de ferramentas do próprio Next em desenvolvimento é excluído da comparação, sem mascarar
  nenhum elemento da aplicação.
- Axe WCAG 2 A/AA, contraste, reduced motion e abertura/fechamento do drawer por teclado passaram.
  O gate encontrou e corrigiu quatro controles de decisão sem nome programático na Portaria e o
  contraste limítrofe dos cabeçalhos de tabela.
- Evidência fresca: 10 verificações administrativas passaram e 15 foram puladas intencionalmente
  conforme o escopo de cada projeto da matriz.
- Nenhuma Server Action foi executada, nenhum dado real foi lido e nenhum deploy, restart, migration
  ou alteração no Discord foi realizado.

### Evidência local do segundo corte administrativo autenticado — 2026-09-13

- A matriz administrativa passou a cobrir Perfil, Central de Patrulhas e Efetivo, além das sete
  superfícies anteriores. As fixtures sintéticas seguem os DTOs reais de `/v1/members/:discord_id`,
  `/v1/patrols` e `/v1/members`; nenhum navegador acessa produção durante esses testes.
- Perfil exercita identidade, atividade, qualificações e timeline. Patrulhas exercita operação ativa,
  duração, call e fila FIFO. Efetivo exercita filtros, estados funcionais e vínculo de identidade.
- As novas baselines desktop/mobile foram inspecionadas: reflow, contraste, hierarquia, rótulos e
  navegação lateral permanecem íntegros, sem overflow horizontal.
- A matriz completa terminou com 10 cenários aprovados e 15 skips intencionais. Axe WCAG A/AA,
  escala equivalente a 125% e reduced motion também passaram.
- Não houve Server Action, dado real, deploy, restart, migration ou alteração no Discord.

### Evidência local do corte P1 — recrutamento UXLAB e dossiê reservado — 2026-09-14

- O formulário público usa o contrato real, exige o ID Discord declarado e informa que presença no
  Discord oficial é obrigatória, sem transformar OAuth em requisito da candidatura.
- O canal do dossiê falha fechado quando `@everyone`, cargo ou membro sem `recruitment.read` possui
  visão efetiva. A verificação por membro usa o resolvedor RBAC completo, incluindo cargos
  combinados, `DENY` e overrides individuais, e ocorre também antes de editar cartões existentes.
- A auditoria Discord registra exposição não autorizada. A revisão independente terminou sem P1/P2.
- Gates frescos: 68 testes Python afetados, 3 testes Web, E2E Chromium, Ruff, compileall,
  `main.py --check`, ESLint, typecheck, build, scanner de segredos e diff-check.
- O corte permanece somente em `Desenvolvimento`, sem deploy, migration, restart ou Discord real.

### Evidência local do primeiro corte P3 — dashboard UXLAB real — 2026-09-14

- `/v1/dashboard` informa `view_analytics` conforme `reports.view`; nenhum dado analítico é incluído
  no contrato de capacidade.
- A página consulta `/v1/analytics/activity` somente quando autorizada e mostra métricas, comparação
  e série factual dos últimos sete dias. Erro ou período vazio não substitui valores por fixtures e
  não interrompe prontidão, patrulhas ou fila.
- A matriz E2E cobriu desktop, tablet, mobile, ultrawide e escala 125%; unit/API, ESLint, typecheck e
  build passaram. Os dados sintéticos permanecem exclusivos do mock E2E.
- A projeção analítica usa cache limitado de cinco minutos e lock por chave, preservando o refresh
  operacional de dez segundos sem repetir o cálculo global nem criar rajadas concorrentes.
- Atalhos são renderizados somente quando a capacidade correspondente foi concedida pelo backend;
  `changes.events` alimenta a atividade recente sem expor o payload interno do evento.
- Web/API/Banco são afirmados somente após a resposta autenticada atual; o Bot usa o heartbeat
  persistido por minuto e distingue `OPERATIONAL`, `STALE`, `STOPPED` e `NO_SIGNAL`.
- O item Dashboard da P3 está concluído localmente; Readiness é a próxima superfície da fila.

### Evidência local do corte P3 — Readiness operacional — 2026-09-14

- `/v1/readiness` agrega progresso semanal, meta elegível e ritmo relativo ao tempo transcorrido no
  fuso configurado, reutilizando a projeção canônica atual sem importar dados demonstrativos.
- Isentos ficam fora de horas e meta; alertas operacionais têm precedência e são deduplicados antes
  dos estados `NEAR` e `NOT_MET`.
- Contrato API, 2 testes Web e 5 viewports E2E passaram, junto com Ruff, ESLint, typecheck e build.
  O item Readiness está concluído localmente; Changes é a próxima superfície da fila.

### Evidência local do corte P3 — Changes seguro e pesquisável — 2026-09-14

- `/v1/changes` consulta `domain_events` com filtros parametrizados de período, tipo, domínio e
  busca textual; a projeção pública omite `payload_json` e `event_key`.
- A página preserva filtros ao alternar 1/7/30 dias e apresenta timeline com detalhe expansível
  limitado a evento, domínio, referência e horário.
- Contrato API, 2 testes Web e 5 viewports E2E passaram, junto com Ruff, ESLint, typecheck e build.
  O item Changes está concluído localmente; Audit é a próxima superfície da fila.

### Evidência local do corte P3 — Audit filtrável e lossless — 2026-09-14

- `/v1/audit` ganhou recorte temporal e filtros parametrizados por ação, responsável, alvo,
  situação de entrega e busca textual.
- O contrato Web serializa IDs Discord como strings e omite snapshots antes/depois, contagem de
  tentativas e erro interno de entrega; a página apresenta timeline e detalhe operacional.
- Contrato API, 2 testes Web e 5 viewports E2E passaram, junto com Ruff, ESLint, typecheck e build.
  O item Audit está concluído localmente; Perfil é a próxima superfície da fila.

### Evidência local do corte P3 — Perfil funcional factual — 2026-09-14

- `/profile` mantém o contexto funcional canônico e o dossiê autorizado do próprio militar para
  exibir identidade, funções, atividade, patrulhas, cursos, medidas disciplinares e movimentações.
- O avatar é aceito somente da sessão Discord autenticada correspondente; os hosts e caminhos de
  imagem ficam limitados ao CDN oficial e a ausência de avatar usa fallback neutro.
- Dois testes Web, 5 viewports E2E, baselines desktop/mobile, ESLint, typecheck e build passaram.
  O item Perfil está concluído localmente; Membros e dossiê são a próxima superfície da fila.

### Evidência local do corte P2 — página pública importada da UXLAB — 2026-09-14

- A página inicial pública de `private/UXLAB` foi portada seletivamente para `/`; os históricos Git
  não possuem base comum, portanto não houve merge de branches nem importação do dashboard de
  demonstração.
- A composição visual mantém a referência UXLAB — navegação institucional, hero tático, indicadores,
  pilares, requisitos, processo e canais oficiais — usando o brasão já aprovado do portal e os tokens
  canônicos. `/dashboard` continua sendo a Central de Comando autenticada, sem alteração.
- Os quatro indicadores vêm de `/v1/public/landing`, chamado somente pelo servidor Next com a
  credencial interna. O contrato devolve exclusivamente agregados canônicos de horas, efetivo,
  entradas recentes e formações; indisponibilidade produz travessões e estado degradado, nunca dados
  inventados nem identidades pessoais.
- A soma de horas usa segmentos válidos e ajustes canônicos com clamp por membro, sem executar toda a
  análise administrativa a cada visita pública. A cobertura confirma o agregado ajustado e também a
  ausência de `discord_id` e listas de membros no payload.
- A matriz visual cobre a nova raiz em 320, 390, 768, 1024, 1440 e 1920 px, além de escala 125%, Axe
  WCAG A/AA, erros de console/rede, controles nomeados e overflow. Baselines desktop/mobile foram
  geradas e revisadas localmente. O orçamento medido da raiz ficou em LCP 504 ms, CLS 0, 146.326
  bytes de JavaScript inicial e 468.190 bytes transferidos.
- Evidência fresca: 181 testes Web, 44 testes da API do Centro de Comando, 28 E2E aprovados com 20
  skips intencionais da matriz, lint, typecheck, build, Ruff, compileall, scanner de segredos e
  `git diff --check`. Nenhum deploy, restart, migration ou alteração no Discord ocorreu.

## Sequência de commits prevista

1. `docs: define full site reformulation recovery plan`
2. `test: require verified recruitment identity`
3. `fix: bind recruitment identity to Discord OAuth`
4. `feat: complete recruitment requirements and progress`
5. `feat: add recruitment review confirmation and success`
6. `fix: harden recruitment autosave and recovery`
7. `test: establish authenticated visual regression matrix`
8. cortes independentes por superfície administrativa, sem commit gigante
9. `feat: add factual command analytics`
10. cortes Neural Core/QG 3D somente após contratos e gates

## Rollback

- Todo schema novo é aditivo e migrado com backup/ensaio em cópia.
- Feature flags mantêm nova jornada e visualizações avançadas desligáveis sem apagar estado.
- A identidade antiga não volta a ser autoridade; rollback de UI mantém OAuth e pode desabilitar
  novas etapas sem reabrir impersonação.
- Deploy web é revertido por SHA; backend/bot só é promovido após backup e confirmação de escritor
  único.

## Progresso

- [x] Auditoria profunda dos dois prompts e do código atual.
- [x] Identificação das lacunas públicas, administrativas, visuais e de segurança.
- [x] Ordem de retomada e critérios completos persistidos neste ExecPlan.
- [x] P0 revisado: candidatura sem OAuth obrigatório, posse guest assinada e aprovação protegida.
- [x] Primeiro corte P1: landing factual, etapa dedicada de requisitos e trilho acessível de cinco
  etapas implementados e validados localmente em Chromium/Firefox, desktop/mobile.
- [x] Segundo corte P1: revisão read-only, confirmação explícita e tela de envio separada, com
  endpoint candidato limitado à ficha própria e sem critérios internos de avaliação.
- [x] Terceiro corte P1 local: CSP estrita ajustada pelos hashes exatos emitidos pelo `next/image`,
  snowflakes preservados como strings na fronteira do navegador, autosave recuperável e falhas de
  carregamento/ações públicas contidas na própria jornada com referência de suporte.
- [x] Identidade visual visível atualizada para o escudo dourado fornecido, preservando o favicon
  leve anterior e sem introduzir recurso remoto.
- [x] Quarto corte P1 local: retorno à última resposta implementado com posse server-side,
  `allow_back` do snapshot, token renovado, rascunho preservado, tempo original sem reinício,
  bloqueio de questão expirada/ativa e reavaliação segura das condicionais ainda não iniciadas.
- [x] A sessão OAuth agora conserva somente os IDs dos servidores operacionais relevantes e a
  evidência de ingresso é calculada contra o servidor REC configurado, sem reutilizar por engano
  o booleano do servidor principal.
- [x] Orçamento público automatizado para LCP, CLS, JavaScript inicial, bytes, recursos e polling;
  o skeleton passou a otimizar a mesma marca visual sem introduzir componente cliente.
- [x] Segundo corte da matriz autenticada: Centro de Comando, Prontidão, Mudanças e Auditoria
  adicionados às três superfícies administrativas já cobertas.
- [x] Terceiro corte da matriz autenticada: Carreira, Qualificações e Treinamentos adicionados com
  fixtures contratuais sintéticas, incluindo elegibilidade, matriz de cursos e agenda semanal.
- [x] Quarto corte da matriz autenticada: Caixa de entrada e Disciplina adicionadas com pendências,
  ocorrências e medidas sintéticas, preservando as decisões como Server Actions não executadas.

## Próxima ação exata

Próximo: ampliar a matriz autenticada para os fluxos administrativos restantes que possuem páginas
dedicadas (Oficialato e Central de solicitações), sempre com fixtures contratuais e sem executar
Server Actions. Depois vêm a revisão independente de segurança e o smoke humano do fluxo público. A
retomada em outro dispositivo permanece como decisão de produto pendente porque o modelo guest
deliberadamente não oferece busca pública por protocolo. Nenhum rollout é autorizado por este plano;
publicação continua condicionada à autorização explícita do proprietário.

### Orçamento público de performance — 2026-09-13

- O gate de produção local cobre `/login`, `/recrutamento` e `/access-denied` com limites de LCP,
  CLS, JavaScript inicial, bytes codificados, quantidade de recursos e polling após estabilização.
- O skeleton de recrutamento carregava o PNG bruto de aproximadamente 2,10 MB por CSS. A mesma
  marca agora usa diretamente o otimizador interno de imagens do Next; a transferência observada da
  rota caiu de aproximadamente 2,40 MB para cerca de 314 KB incluindo o documento HTML, sem trocar
  o arquivo visual fornecido nem introduzir chunk cliente incompatível com a CSP.
- Os limites, método, baseline e pré-condições para charts/3D estão em
  `docs/SITE_PERFORMANCE_BUDGET.md`. O gate de laboratório não substitui p75 de campo após rollout.
- Evidência fresca: 179 testes Web, typecheck, ESLint e build passaram; a matriz pública completa
  fechou com 28 E2E aprovados e 20 skips intencionais por projeto.

### Segundo corte administrativo autenticado — 2026-09-13

- Centro de Comando, Prontidão, Mudanças e Auditoria agora usam fixtures contratuais sintéticas e
  entram nos mesmos gates de desktop, tablet, mobile, ultrawide, escala 125%, reduced motion, axe,
  nomes acessíveis, overflow, console e rede.
- A revisão dos oito novos baselines encontrou uma colisão visual entre status e nome na composição
  da Prontidão, além de alerta executivo sem espaçamento. O layout foi corrigido e os baselines foram
  regenerados e revistos em desktop/mobile.
- A matriz autenticada agora protege sete superfícies com 14 baselines revisados. A execução final
  teve 10 verificações aprovadas e 15 skips intencionais de projeto; nenhum dado real ou ação
  administrativa entrou no harness.

### Terceiro corte administrativo autenticado — 2026-09-14

- Carreira, Qualificações e Treinamentos agora possuem fixtures sintéticas alinhadas aos contratos
  de `/v1/career`, `/v1/qualifications`, `/v1/course-system` e `/v1/trainings`. A matriz não usa
  respostas genéricas nem acessa produção.
- Carreira cobre efetivo, elegibilidade, objetivo de progressão e movimentação aprovada; a matriz de
  qualificação cobre concessão e ausência de cursos; treinamentos cobre catálogo, agenda e pendência
  administrativa. Nenhuma fixture permite escalonamento automático de instrutor.
- Seis baselines adicionais, em desktop e mobile, foram regenerados e revistos. Não houve overflow,
  perda de hierarquia, contraste insuficiente ou falha de navegação lateral nos três módulos.
- A verificação dirigida de reflow passou após a criação dos contratos. Acessibilidade (axe WCAG A/AA),
  escala equivalente a 125% e reduced motion também passaram, sem executar Server Action, mutation,
  deploy, restart ou alteração no Discord.

### Quarto corte administrativo autenticado — 2026-09-14

- Caixa de entrada e Disciplina entraram na matriz por meio dos contratos de `/v1/inbox` e
  `/v1/discipline`. As pendências incluem revisão de jornada e registro de portaria; a disciplina
  inclui uma ocorrência aberta e uma medida ativa para exercitar tabelas e estados sem dado real.
- Os formulários de decisão aparecem somente como interface: nenhum Server Action é chamado no
  Playwright. Isso protege o gate de que testes de visualização jamais alterem cadastro, jornada,
  ocorrência ou medida disciplinar.
- Quatro baselines adicionais, em desktop e mobile, foram regenerados e revistos. Caixa de entrada
  mantém a lista e o painel de decisão legíveis; Disciplina preserva tabela, métricas e estados sem
  overflow horizontal.
