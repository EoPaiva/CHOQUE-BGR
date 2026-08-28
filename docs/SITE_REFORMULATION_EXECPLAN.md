# ExecPlan — reformulação integral do portal CHOQUE

**Status:** ativo.

**Início:** 27/08/2026.

**Fonte operacional:** este plano, `docs/SITE_REFORMULATION_HANDOFF.md`, `SESSION_HANDOFF.md` e o
estado real do Git.
**Destino Git canônico de desenvolvimento:** branch `Desenvolvimento` em
`EoPaiva/CHOQUE-BGR`. A `main` é protegida: não recebe commits, pushes ou merges diretos e só pode
receber promoção após gates verdes e autorização explícita do proprietário.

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

Às 08:35 (America/Sao_Paulo), ou antes de qualquer troca de máquina/sessão:

1. parar em fronteira transacional segura;
2. executar os gates proporcionais ao corte concluído;
3. atualizar este plano e `SESSION_HANDOFF.md` com último passo, próxima ação, arquivos, testes,
   riscos e pendências externas;
4. fazer commit atômico somente do bloco íntegro;
5. fazer push para `Desenvolvimento` e confirmar o SHA remoto;
6. nunca enviar código quebrado ou parcialmente implementado apenas para transportar trabalho;
7. se houver trabalho parcial inevitável, preservá-lo em `Desenvolvimento` com um checkpoint
   explicitamente documentado; não criar outra branch nem promovê-lo para `main` ou produção.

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

### ADR a produzir no primeiro corte funcional

Documentar em `docs/adr/011-recruitment-discord-account-ownership.md`:

- opção rejeitada: ID Discord digitado + cookie assinado;
- opção escolhida: Auth.js Discord OAuth reutilizado para candidatos e administradores, com
  autorização administrativa ainda revalidada separadamente;
- compatibilidade com candidaturas ativas e cookies guest;
- reconciliação segura apenas quando o Discord ID comprovado coincide;
- ausência de exigência automática de membership na guild;
- rollback e revogação dos cookies guest não comprovados.

## Fases e critérios de aceite

### P0 — identidade Discord e compatibilidade

- [x] Reproduzir por teste a criação de identidade arbitrária atual.
- [x] Fazer o início/retomada usar o Discord ID retornado pelo OAuth, sem campo editável de ID ou
  username como autoridade.
- [x] Separar `account_ownership_verified_at` de `guild_membership_verified_at` no contrato e na
  persistência; nunca gravar membership como verificada sem evidência.
- [x] Preservar candidatura ativa somente quando a identidade comprovada corresponder ao dono.
- [x] Invalidar/recusar cookie guest incompatível sem apagar candidatura ou histórico.
- [ ] Cobrir CSRF/state/return URL segura, sessão expirada, conta trocada e candidato fora da guild.
- [x] Revisão de segurança independente antes do merge.

### P1 — jornada pública completa de recrutamento

- [ ] Landing com dados reais, CTA de retomada e progresso factual; remover números hard-coded que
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
- [x] Retomada em outro dispositivo via OAuth, sem busca pública por protocolo.
- [x] Erros inline orientados a ação e skeletons específicos de cada rota.
- [x] Matriz automatizada 320/390/768/1024/1440/ultrawide, viewport CSS equivalente a 125%,
  teclado, nomes acessíveis e reduced motion.
- [ ] Aceite humano com zoom 125% real e leitor de tela antes de promover a jornada pública.

### P2 — design system executável e regressão visual real

- [x] Consolidar primitives comprovadas de página, filtros, timeline, cards e feedback; rejeitar
  painel de decisão, toast e tooltip sem contrato real e manter gráficos condicionados ao P5.
- [x] Registrar mapa de telas, wireframes, arquitetura de componentes, estratégia mobile, plano de
  migração visual e checklist de regressão em `docs/SITE_REFORMULATION_MAP.md`.
- [x] Adotar `toHaveScreenshot` com 16 baselines públicos estáveis; somente o relógio factual de
  `/status` é mascarado.
- [ ] Cobrir rotas públicas e administrativas autenticadas em desktop/mobile/tablet/ultrawide.
- [ ] Executar axe/contraste, navegação por teclado, reduced motion e verificação de overflow.
- [ ] Definir orçamento de LCP, CLS, JS inicial e polling antes de introduzir charts ou 3D.

### P3 — comando, prontidão, efetivo e carreira

- [ ] Dashboard: contexto da página, data real, notificações reais, ações rápidas autorizadas,
  gráfico operacional principal, atividade recente e estado Bot/DB/API/Web.
- [ ] Readiness: leitura operacional, alertas e tendências reais, não apenas tabela.
- [ ] Changes e Audit: filtros e timelines factuais concluídos; busca e detalhe aguardam contrato
  próprio de API.
- [x] Perfil factual: identidade, funções/acesso, horas válidas, patrulhas, tempo na patente,
  situação, qualificações e históricos funcional/disciplinar. Avatar permanece condicionado a um
  campo factual autorizado no DTO.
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
- [ ] Push apenas para `Desenvolvimento`; confirmar que `main` não mudou.
- [ ] Confirmar deploy Vercel pelo SHA, HTTP/CSP/logs e páginas públicas.
- [ ] Confirmar runtime Discloud separado, migration/health/Gateway quando o backend mudar.
- [ ] Registrar smokes humanos pendentes sem chamá-los de concluídos.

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
- [x] P0 identidade implementada e validada localmente; callback OAuth humano permanece gate externo
  antes de qualquer promoção.
- [x] P1.1 remove números não comprovados da landing e entrega requisitos factuais da campanha.
- [x] P1.2 unifica a jornada de cinco etapas e calcula progresso por questões concluídas.
- [x] P1.3 reabre somente a questão anterior permitida, preserva o prazo original, rotaciona o
  token e explica estados bloqueados.
- [x] P1.4 torna o autosave observável, recuperável e seguro contra saída suja ou edição durante
  requisição em voo.
- [x] P1.5 entrega revisão privada e read-only com dados públicos mínimos e correção somente pela
  regra canônica da questão imediatamente anterior.
- [x] P1.6 separa a confirmação irreversível, exige aceite explícito e protege o envio por versão.
- [x] P1.7 comprova `SUBMITTED` por recibo privado mínimo e entrega sucesso com protocolo, data,
  próxima etapa humana e CTAs sem reenvio.
- [x] P1.8 retoma pelo Discord ID da mesma conta em nova sessão OAuth, rejeita retorno externo e
  não oferece busca pública por protocolo.
- [x] P1.9 instala recuperação sanitizada com `retry()` e seis skeletons específicos, sem expor
  erro interno ou poluir a árvore acessível.
- [x] P1.10 automatiza a matriz pública em seis larguras, viewport CSS equivalente a 125%,
  landmarks, nomes acessíveis, teclado/foco visível e reduced motion. Zoom real e leitor de tela
  permanecem gates humanos pré-promoção.
- [x] P2.1 registra o mapa executável de telas, seis wireframes, fronteiras de componentes,
  estratégia mobile, migração incremental e checklist por corte.
- [x] P2.2 versiona baselines reais de login, acesso negado, status e recrutamento em
  390/768/1440/1920, com RED por snapshots ausentes e GREEN repetido sem update.
- [x] P2.3 cria sessão Auth.js e API fixture HMAC somente locais, sem bypass no app, e versiona seis
  baselines administrativas sem máscaras para dashboard, fila e dossiê em 390/1440.
- [x] P2.4.1 extrai `FilterBar` entre recrutamento e oficialato, preservando em cada consumidor
  parsing, query, opções, labels e fetch; RED `dce0ad0`, GREEN `4a922f1`.
- [x] P2.4.2 extrai `Timeline` somente entre candidatura pública e dossiê de recrutamento, com lista
  nomeada, horário semântico, marcador e vazio; o histórico de membros permanece próprio. RED
  `6d0bfc1`, GREEN `a8a5859`.
- [x] P2.4.3 rejeita `DecisionPanel`: recrutamento, oficialato e inbox divergem em versão,
  confirmação, feedback e decisões possíveis; cada fluxo mantém sua Server Action.
- [x] P2.4.4 extrai `DomainCard` entre catálogo de cursos e prévia de questões, preservando o
  conteúdo do domínio; RED `02a6ecd`, GREEN `f9d6294`.
- [x] P2.4.5 extrai `FormFeedback` entre assumir e decidir candidatura, com região viva, referência
  e erro/sucesso sem mover estado ou ação; RED `e5a1bab`, GREEN `b1882e1`.
- [x] Tooltip/toast ficam ausentes por falta de consumidor; `ChartFrame` permanece adiado ao P5.
- [x] P3.1 renderiza atividade recente factual do dashboard a partir de `changes.events`, sem
  payload interno, e atualiza somente as duas baselines afetadas; RED `bf95e5e`, GREEN `0da3e07`.
- [x] P3.2 deriva capacidades de ações rápidas das permissões exatas das quatro rotas, cobre perfil
  reduzido e impede links sem autorização; REDs `6eb3846`/`61ad650`, GREENs `9a00be3`/`b7ca051`.
- [x] P3.3 expõe snapshot/resumo semanal factual em Readiness, reutiliza o mesmo período/membros e
  renderiza somente alertas `NEAR`/`NOT_MET`; REDs `019af5a`/`bcf9017`, GREENs `bc24b50`/`469d20f`.
- [x] P3.4 filtra Changes por 1/7/30 e renderiza timeline factual sem payload interno; contrato
  `614f12d`, RED Web `299f52b`, GREEN `43b614e` e visuais `1126d22`.
- [x] P3.5 filtra Audit por 50/100/150/250 e renderiza cronologia factual sem JSON interno;
  contrato `c3b9b8a`, REDs `5ccdf93`/`08c7128`, GREEN `32c296d`, correção visual do link ativo
  `6dfbca1`/`dead313` e baselines `3a3cd7f`.
- [x] P3.6 comprova o dossiê self-service, usa o Discord ID autenticado e compõe Perfil factual
  read-only sem endpoint/avatar inventado; contrato `49dbefe`, RED `91ec901`, GREEN `2127fac`,
  visual `5ad305e`, correção responsiva `7b51445` e baselines `0fa92ad`.
- [x] P3.7 comprova `member.view`, escopo da guild, busca/status e limite 250, e compõe o roster
  pesquisável com hierarquia por patente, funções, situação, atividade e links de dossiê; contrato
  `4706570`, RED `952eac2`, GREEN `9489224`, visual `980cfcc` e baselines `feb72fb`.
- [x] P3.8 audita o RBAC/contrato real de `/members/[id]`, remove campos internos do payload com
  DTO server-side, preserva snowflakes Discord como texto e reorganiza identidade, carreira,
  qualificações, disciplina e elegibilidade em seções progressivas/recolhíveis; implementação
  `e8cd0b0`, baselines `5c389f6`. Histórico de ausências/avaliações ainda aguarda consumidor visual.
- [x] P3.9 audita os contratos reais de Carreira/Oficialato, confirma `career.manage` e
  `officer.review`, mantém a fila lossless e aplica o mesmo boundary de snowflakes ao `/v1/career`;
  o RED API cobre `9_007_199_254_740_993` sem arredondamento; commit `eb1884d`.
- [x] P3.9 Web entrega progresso factual de horas (100% somente ao atingir a meta), aviso de
  elegibilidade persistente em mobile, timeline de movimentações e cinco grupos dos estados reais
  da fila de oficialato. Contagens representam o recorte filtrado de até 100, não o total global;
  decisão permanece humana no dossiê. 173 Vitest, typecheck/build/lint e quatro E2E autenticados
  verdes; quatro novas baselines 390/1440 inspecionadas e repetidas sem update (38 no total).
  Revisão independente fechou os achados; dossiê de oficialato e demais lacunas P3 seguem parciais.
- [x] P4.1 auditoria read-only inicial: `/v1/discipline` exige `discipline.manage`, consulta a guild
  e limita medidas a 100. Gravidade/expiração existem no domínio, mas ainda não são exibidas.
- [x] P4.1 painel read-only: contrato `acee147`, DTO mínimo `4950f32`, RED Web `4e307ca` e
  implementação/baselines `215803e`. Quatro gravidades, nulos honestos, limites 25/100, detalhes
  nativos, histórico persistido e prazo referenciado ao snapshot; não dar baixa a ACTIVE vencida.
- [x] P4.2 contrato Cursos/Treinamentos `c8b8eb7`/`0b66de1`, RED Web `80d761d`, descrição/regras,
  cargos exigidos reais, ocupação inscritos/capacidade e histórico concluído/cancelado renderizado.
  Gate administrativo + `training.view.self` preservado; 73 testes API/domínios, 641 Python
  completos e 190 Web verdes; implementação `5da9b60`.
  Duas baselines novas inspecionadas e repetidas sem update, elevando o total a 42.
- [x] P4.6 fecha ações Web de ADV e inscrições/decisões de Cursos com contratos próprios,
  `expected_version`, RBAC, confirmação, auditoria e outbox para `PANEL_REFRESH` disciplinar;
  IDs permanecem lossless e `eligibility_json` não sai no DTO. Progresso individual de Cursos não
  foi inferido a partir da ocupação. Gates: 655 pytest, 215 Vitest/49 arquivos, typecheck/build/
  lint, Ruff/compileall, scanner, diff check e Chromium autenticado aprovados; Firefox segue
  bloqueado por `spawn UNKNOWN` externo.

## Próxima ação exata

### Corte validado — P4.1 ADV/Disciplina read-only

- Escopo: projeção read-only mínima em `/v1/discipline`, painel de gravidades, detalhe nativo,
  histórico derivado apenas de timestamps persistidos e expiração referenciada ao snapshot.
- Risco: dados disciplinares restritos. Preservar `discipline.manage`, guild, decisão humana e
  contratos consumidos pela tela atual; remover somente campos internos sem consumidor Web.
  Nenhuma escrita no domínio, migration ou operação externa neste corte.
- DAG: contrato API RED → DTO GREEN → contrato Web RED → painel GREEN → visual/QA → checkpoint.
  Escrita exclusiva: agente principal. Uma revisão independente read-only no candidato final;
  ECONOMY, teto um worker, ciclo de reparo 0/3. API+domínio: 57 testes; Web: 185/44 arquivos;
  lint/typecheck/build e quatro E2E autenticados verdes, repetidos sem update. Duas baselines
  inspecionadas em 390/1440 (40 totais). Revisão independente sem achados; visual aceito localmente.
- Aceite: 403 sem permissão, ausência de dados de outra guild/campos internos, IDs lossless,
  limites explícitos 25/100; UI cobre quatro gravidades, nulos, estados, vencimento sem afirmar
  baixa automática, detalhe/cronologia acessíveis em 390/1440. Decisões Web aguardam corte próprio.
- Recuperação: diff/commits locais em `Desenvolvimento`; rollback por reversão do corte, sem
  alterar dados. Builds temporários preexistentes ficam preservados fora do Git.

### Corte validado — P4.2 Cursos/Treinamentos read-only

- Principal é único escritor; ECONOMY, um revisor independente reutilizado, reparo 0/3.
- Whitelist preserva campos consumidos e remove notas/fonte/IDs administrativos; requisitos de
  cargo vêm de uma consulta agregada com guild/active/ordem, sem N+1. Limites 25/25 preservados.
- UI não deduz elegibilidade individual, não confunde capacidade com vagas nem ocupação com
  progresso. Datas ausentes de encerramento não são substituídas pela programação da turma.
- 190 Vitest, lint/typecheck/build e quatro E2E autenticados verdes (repetição 27.0 s); inspeção
  390/1440 e revisão independente sem achados. Suíte Python completa: 641 aprovados, 21 avisos
  de depreciação preexistentes; Ruff/compileall, scanner e diff check verdes. Hardness PASS.

### Corte validado — P4.3 Transferências

- Escopo L3: fila/dossiê próprios e duas decisões explícitas, com `ticket.review` na
  transferência e `recruitment.review` no cadastro. Sem push, deploy ou dados reais.
- Base de recuperação: commit local `7d58a88`; alterações aditivas na branch
  `Desenvolvimento`, transações existentes e nenhuma migração prevista. Não apagar
  os builds não versionados já presentes. Um único responsável pelas escritas (agente principal).
- [x] RED/GREEN: contrato mínimo, isolamento de guild, permissões, teto de patente, sessão
  recente/replay, concorrência e formulário antigo após reabertura cobertos por testes.
- [x] API: projeção limitada e decisões com versão validada dentro da transação; vínculo de
  cadastro derivado do protocolo, nunca de IDs fornecidos pelo navegador. Sem migração/schema.
- [x] Web: fila, dossiê, histórico factual, formulários separados com confirmação e atualização
  explícita; navegação e Inbox encaminhados ao dossiê.
- [x] Gates: **649 pytest**, **207 Vitest/47 arquivos**, typecheck/build/lint, Ruff/compileall,
  diff check e E2E autenticado aprovados. Seis baselines novas 390/1440 inspecionadas (**48 total**).
  Revisão Web independente sem achados e revisão de segurança backend com **97 testes/probes**.
- Riscos: formulário obsoleto em protocolo reaberto; confundir aprovação da
  transferência com ingresso; vazamento de snapshots; elevar patente na segunda
  decisão. Verificação no domínio e DTOs por whitelist são critérios de aceite.
- Revisores somente leitura, contexto delimitado; reparos 0/3. Falha de gate impede
  conclusão, e publicação continua exigindo autorização separada.

### Próximo corte — P4.4 Tickets

Auditar os contratos existentes de fila, sala, participantes, transcript/histórico, encerramento e
reabertura. Separar a Inbox por fluxo especializado sem duplicar decisões, preservar versionamento,
guild/RBAC e evitar payloads internos. Manter ações Web de ADV/Cursos e suporte de versão no modal
Discord como pendências explícitas; não iniciar deploy, push ou migração sem autorização.

### Corte validado — P4.4 Tickets

- [x] Contrato read-only `/v1/tickets` e `/v1/tickets/{id}` com fila filtrável, sala, participantes,
  transcript metadata, histórico, formulário allowlisted e protocolo de transferência encaminhado
  ao dossiê especializado.
- [x] Segurança: guild/RBAC no backend, Discord IDs lossless, nenhum `payload_json`, `metadata_json`
  ou hash interno nos DTOs; dashboard de operações e Inbox usam projeções limitadas.
- [x] Concorrência: `expected_version` aplicado dentro das transações de claim/release, prioridade,
  participantes, decisão, encerramento/reabertura; ticket aprovado não retorna a `IN_REVIEW`.
  Modais Discord carregam a versão observada antes de abrir confirmação.
- [x] Recuperação: arquivamento parcial é reenfileirado no restart; transcript só é publicado quando
  canal está registrado e dentro da categoria privada de arquivo.
- [x] Web: `/tickets` liga cada item ao dossiê/Transferências; `/tickets/[id]` mostra estado factual,
  dados mínimos, sala, acessos, transcript metadata e timeline sem duplicar mutações Discord.
- [x] Repetir E2E autenticado, scanner/segredos, diff check e suíte Python completa após o último
  reparo: 652 pytest, 20 E2E Chromium aprovados, 9 skips previstos, 13 Firefox bloqueados por
  `spawn UNKNOWN` externo do Windows; ações Web de ADV/Cursos continuam pendentes.

### Próxima fase — P4.5 Inbox

Separar visão unificada em filtros e encaminhamento por fluxo especializado, usando DTOs já
allowlisted, limites explícitos e nenhuma decisão duplicada. Preservar `/v1/inbox` e cada RBAC;
adicionar testes de tipo, guild, redaction, limite, roteamento para Tickets/Transferências,
Recrutamento e Cursos. Sem migração ou publicação.

### Corte validado — P4.5 Inbox

- [x] `/v1/inbox` mantém RBAC/guild e passa a aceitar `item_type` allowlisted e `limit` 1–100,
  devolvendo `items`, `limit`, `has_more` e filtro aplicado. IDs Discord são strings e JSON/hash
  internos não entram no envelope.
- [x] A fila Web mostra o recorte e filtros nomeados, encaminha ticket comum ao dossiê de Tickets,
  transferência ao protocolo TRF, candidatura ao dossiê de Recrutamento e curso ao módulo de
  Treinamentos; tickets não duplicam decisão no formulário genérico.
- [x] Testes: **653 pytest**, **213 Vitest/49 arquivos**, typecheck/build/lint, Ruff/compileall,
  scanner e diff check verdes. Firefox continua bloqueado por `spawn UNKNOWN` externo já registrado.

### Próxima fase — P4.6 Ações Web de ADV e Cursos

Implementar somente contratos próprios para mutações autorizadas de ADV e Cursos, com
`expected_version`, RBAC por operação, outbox quando houver efeito Discord e auditoria factual.
Preservar o fluxo Discord, não inferir progresso individual de ocupação e não iniciar migração,
deploy ou publicação.

### Corte validado — P4.6 Ações Web de ADV e Cursos

- [x] `/v1/discipline/measures/{id}/fulfill|revoke` exige `discipline.manage`, motivo, confirmação
  no Web, `expected_version` validado dentro da transação e resposta com nova versão. Cumprimento
  e revogação de ADV registram auditoria e enfileiram `PANEL_REFRESH` de forma atômica; medidas
  funcionais preservam `MEMBER_SYNC` quando o domínio realmente altera o status.
- [x] `/v1/trainings/applications/{id}/decision` exige `training.manage`, mantém a transição
  PENDING→terminal atômica, expõe token estável compatível com o schema legado e nunca devolve
  `eligibility_json`. O GET só projeta inscrições pendentes para gestores de cursos.
- [x] Web mostra os formulários somente com a permissão correspondente, exige justificativa e
  `CONFIRMAR`, revalida filas após sucesso/conflito e mantém Discord IDs como texto. Baselines
  autenticadas de Disciplina/Cursos foram inspecionadas e atualizadas; 14 Chromium passaram.
- [x] Sem migration, deploy, push, merge, segredo ou alteração de `main`. Builds temporários
  `.next-e2e/` e `.next-e2e-p39-final/` continuam preservados fora do Git.

### Próxima fase — P4.7 Central administrativa

Auditar e reformular as superfícies administrativas remanescentes que ainda carregam coleções
inteiras ou seletores genéricos. Entregar somente contratos já sustentados pelo banco canônico:
pesquisa por nome/nick, filtros allowlisted, paginação bounded, labels acessíveis e RBAC por
operação. Reutilizar a Inbox especializada e os dossiês existentes; não criar dashboard paralelo,
não inferir estados ausentes e não iniciar analytics/3D enquanto os DTOs factuais não existirem.

Firefox continua bloqueado pelo SideBySide do Windows; leitor de tela permanece gate humano.

Nota operacional: builds isolados `.next-e2e/` e `.next-e2e-p39-final/` ficaram não versionados
após bloqueio da limpeza. Excluí-los explicitamente do lint local (`--ignore-pattern
'.next-e2e*/**'`); não versionar. Configurações temporárias de build foram restauradas.

### Corte validado — P4.7 Central administrativa

- [x] Filas Discord de Revisões da Portaria, cadastros legados, solicitações administrativas e
  inscrições de cursos usam páginas de 25 itens, botões Anterior/Próxima com estado desabilitado
  e pesquisa por nome/nick/Discord (curso também por nome do curso).
- [x] Serviços `MemberService`, `TrainingService`, `RequestService` e `RegistrationGateService`
  aplicam `limit`/`offset` bounded e retornam somente a janela necessária; o merge de solicitações
  limita cada fonte ao recorte necessário antes da ordenação. Nenhum payload interno ou estado
  inferido foi adicionado; RBAC existente permanece aplicado nas callbacks.
- [x] Testes focados cobrem limite Discord, navegação, busca e offsets; **662 pytest completos**,
  **215 Vitest/49 arquivos**, typecheck/build/lint, Ruff/compileall e diff check passaram.
- [x] Sem migration, deploy, push, merge ou segredo. Builds temporários `.next-e2e/` e
  `.next-e2e-p39-final/` permanecem fora do Git. Firefox segue bloqueado por `spawn UNKNOWN` externo;
  leitor de tela continua gate humano.

### Corte validado — P4.8 Acessibilidade e escala Web autenticada

- [x] Portaria e Configurações Web passaram a nomear explicitamente selects, inputs e textareas que
  antes dependiam só de contexto visual; decisões por linha mantêm nome único e foco nativo.
- [x] Consulta de recrutas ganhou teto server-side de 100 registros, sem alterar o DTO factual nem
  permitir coleção ilimitada no navegador. Nenhum endpoint, migration, ação ou dado inferido novo.
- [x] RED/GREEN: teste Web de acessibilidade da Portaria; **662 pytest completos**, **216 Vitest/50
  arquivos**, typecheck/build/lint, Ruff/compileall, scanner de segredos e diff check passaram.
- [x] Sem migration, deploy, push, merge ou segredo. Firefox continua bloqueado pelo SideBySide do
  Windows (`spawn UNKNOWN`); leitor de tela e zoom real continuam gates humanos.

### Próxima fase — P5.1 Contrato de Analytics factual

Definir primeiro DTO agregado somente sobre dimensões já persistidas, com origem, período, timezone,
`generated_at`, cardinalidade e autorização. Implementar leitura server-side e estados vazio/parcial/
indisponível antes de qualquer gráfico, heatmap ou exportação; sem mocks de produção e sem 3D.

### Corte validado — P5.1 Contrato de Analytics factual

- [x] `/v1/reports` preserva os agregados existentes e adiciona envelope factual com `generated_at`,
  timezone persistido e origem allowlisted `canonical.activity`; períodos continuam delimitados pelo
  serviço de atividade e pela configuração da guild.
- [x] Relatórios Web mostram fonte, fuso e snapshot antes das métricas, tratando origem desconhecida
  como não informada; nenhuma série, dimensão ou gráfico foi inventado.
- [x] Teste API cobre proveniência, limites temporais, pontos e permissão; teste Web cobre renderização
  dos metadados. **663 pytest completos**, **217 Vitest/51 arquivos**, typecheck/build/lint, Ruff,
  compileall, scanner e diff check verdes.
- [x] Sem migration, deploy, push, merge ou segredo. Firefox continua bloqueado por `spawn UNKNOWN`
  externo; leitor de tela e zoom real permanecem gates humanos.

### Corte validado — P5.2 Estados e visualização acessível

- [x] Relatórios distinguem snapshot vazio e válido de snapshot parcial, com indicação explícita de
  metadados de período/origem ausentes; períodos e pontos ausentes recebem fallback seguro sem quebrar
  a renderização.
- [x] Falha de carregamento tem boundary próprio com retry e retorno ao Centro de Comando; nenhuma
  resposta parcial é apresentada como disponibilidade plena.
- [x] A visualização permanece limitada às barras `progress` 2D acessíveis e aos agregados canônicos;
  não foram inventados charts, heatmap, exportações ou séries sem fonte.
- [x] RED/GREEN Web cobre snapshot vazio válido e contrato parcial; **663 pytest completos**, **218
  Vitest/51 arquivos**, typecheck, build, lint (com builds temporários excluídos), Ruff, compileall,
  scanner de segredos e diff check verdes.
- [x] Sem migration, deploy, push, merge ou segredo. Firefox continua bloqueado pelo SideBySide do
  Windows (`spawn UNKNOWN`); leitor de tela e zoom real continuam gates humanos.

### Corte validado — P5.3 Tendência semanal factual

- [x] `ActivityService.weekly_history` agrega somente `weekly_activity_snapshots` fechados, com limite
  server-side 1–12, janela, totais, membros e estados canônicos preservados por semana.
- [x] `/v1/reports` entrega oito fechamentos por padrão e aceita até doze via filtro bounded; Web
  renderiza datas, totais e barras `progress` 2D acessíveis, sem comparação percentual ou tendência
  inferida fora dos snapshots.
- [x] RED/GREEN cobre agregação multi-membro, ordenação, limite, endpoint e visualização; **664
  pytest completos**, **219 Vitest/51 arquivos**, typecheck, build, lint, Ruff, compileall, scanner,
  diff check e E2E Chromium autenticado 4/4 verdes.
- [x] Baselines novas `reports-mobile-390` e `reports-desktop-1440` foram inspecionadas; texto de
  metadados não sobrepõe barras em mobile. Firefox continua bloqueado por `spawn UNKNOWN` externo.
- [x] Sem migration, deploy, push, merge ou segredo.

### Corte validado — P5.4 Filtros e exportação factual

- [x] `/v1/reports` aceita somente janelas `weeks` 1–12, com opções Web 4/8/12 e default 8; o
  histórico continua limitado no serviço e escopado por guild.
- [x] `/api/reports/export` usa a sessão Discord/BFF assinado, exporta CSV somente dos fechamentos
  semanais canônicos e inclui origem, fuso, snapshot, janela, totais, membros e estados allowlisted.
  Não inclui `payload_json`, hashes, atores ou metadados internos; valores textuais têm escaping e
  proteção contra fórmula CSV.
- [x] RED/GREEN cobre filtro, headers de download, fallback bounded, erro de API e conteúdo sem
  campos internos; **664 pytest completos**, **221 Vitest/52 arquivos**, typecheck, build, lint,
  Ruff, compileall, scanner e diff check verdes. E2E Chromium autenticado validou download CSV.
- [x] Sem migration, deploy, push, merge ou segredo. Firefox continua bloqueado por `spawn UNKNOWN`
  externo; leitor de tela e zoom real permanecem gates humanos.

### Corte validado — P6 Limite Neural Core e QG 3D

- [x] ADR `012-neural-core-qg3d-data-boundary.md` registra finalidade, origem, cardinalidade,
  sensibilidade e critérios de entrada antes de qualquer UI avançada.
- [x] Auditoria confirmou que os contratos existentes são fatos separados de membros, carreira,
  cursos, atividade, transferências e disciplina; não há DTO de grafo nem dimensão espacial canônica.
  Nenhuma aresta, ranking, inferência psicológica ou decisão automática foi inventada.
- [x] Neural Core e QG 3D permanecem fora de produção. Entrada futura exige fallback 2D com paridade,
  feature flag reversível, reduced motion, pausa fora da viewport, limite de memória/GPU e bundle
  medido.
- [x] Sem código de placeholder, migration, deploy, push, merge ou segredo. P5.4 mantém os únicos
  dados avançados ativos: agregados de Relatórios com filtro e CSV bounded.

### Corte validado — P7 Gates locais e checklist de rollout

- [x] Revalidação sobre o HEAD: **664 pytest completos**, **221 testes Web/52 arquivos**,
  typecheck, build, lint (excluindo somente os builds temporários), Ruff, compileall, scanner de
  segredos e `git diff --check` verdes. Os avisos Python são as 21 depreciações preexistentes.
- [x] QA factual do recorte de Relatórios: filtro bounded, estados vazio/parcial, histórico semanal,
  CSV allowlisted e proteção contra fórmula cobertos por testes; E2E Chromium autenticado confirmou
  o download e as baselines mobile/desktop foram inspecionadas.
- [x] Revisão local do diff confirmou que o browser continua sem acesso direto ao banco/Discord,
  a exportação permanece atrás do BFF autenticado e Neural Core/QG 3D não possuem superfície de
  produção ou placeholder. O ADR 012 continua sendo o gate de entrada para qualquer contrato futuro.
- [x] Aceite humano do fluxo visual público de Recrutamento no ambiente local, confirmado pelo
  proprietário em 28/08/2026. O aviso de OAuth local é esperado sem credenciais e não foi tratado
  como validação de login real.
- [x] Auditoria de dependências executada com `npm audit --omit=dev --audit-level=high`: **0
  vulnerabilidades**; `web/package-lock.json` permanece versionado e sem alterações.
- [ ] QA humano de leitor de tela, zoom 125%, axe/contraste e matriz Firefox. Firefox está bloqueado
  por `spawn UNKNOWN`/SideBySide externo do Windows; registrar o desbloqueio antes da promoção.
- [ ] Push para `Desenvolvimento`, promoção para `main`, deploy Vercel, restart Discloud e smoke
  humano: ações externas separadas, ainda sem autorização. Nenhuma foi executada neste corte.

O trabalho local está pronto para revisão/autorização de publicação. Até que os gates humanos e a
autorização externa existam, manter a branch `Desenvolvimento` sem push e não declarar produção
publicada.
