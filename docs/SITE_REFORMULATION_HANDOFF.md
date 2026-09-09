# Handoff detalhado — reformulação integral do portal CHOQUE

**Atualizado:** 27/08/2026, checkpoint anterior à troca de máquina.

**Branch:** `main`.

**Base funcional recebida:** `429e98c` (`docs: record phase 57 officer filter rollout`).

**Commit documental local deste checkpoint:** confirmar com `git log -1 --oneline`; ele contém o
ExecPlan, este handoff e a correção dos estados da fila.

**Remoto canônico:** `private/main` — `EoPaiva/CHOQUE-BGR`.

**Remoto que não deve ser atualizado:** `origin/main` — repositório público
`EoPaiva/BotDiscordOasisCustom`.

## Ponto exato em que o trabalho parou

Nenhum código funcional está parcialmente alterado. A auditoria dos dois Prompts Masters terminou,
a ordem completa foi persistida em `docs/SITE_REFORMULATION_EXECPLAN.md` e os documentos deixaram de
tratar a Fase 58 como integralmente concluída.

A próxima alteração deve começar por um teste RED que demonstre que o formulário público não pode
estabelecer identidade a partir de um Discord ID digitado. Depois, a implementação deve reutilizar o
OAuth Discord já existente, documentada no ADR 011, antes de qualquer novo redesign.

Arquivos do primeiro corte:

- `web/src/app/recrutamento/actions.ts`;
- `web/src/app/recrutamento/page.tsx`;
- `web/src/lib/identity.ts`;
- configuração Auth.js/login e testes correspondentes, a localizar pelo fluxo já existente;
- `command_center/app.py` e `choque/recruitment.py` se o contrato precisar separar posse de conta e
  membership da guild;
- `docs/adr/011-recruitment-discord-account-ownership.md`;
- testes Web/Python de identidade, retomada e compatibilidade.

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
| Requisitos como etapa própria | PENDENTE | Requisitos aparecem comprimidos no hero | Checklist e mínimo de idade vindo da campanha |
| Dados reais da campanha | PARCIAL | Status é real; contagem/duração têm valores fixos | DTO factual ou remoção dos números não comprovados |
| Stepper completo | PENDENTE | Avaliação só mostra posição da questão | Identificação, Requisitos, Avaliação, Revisão, Envio |
| Uma pergunta por vez | CONCLUÍDO | Componente focado e acessível existe | Preservar |
| Progresso visível | PARCIAL | Posição/barra existem; percentual é só acessível | Percentual e barra em todos os estados |
| Alternativas acessíveis | CONCLUÍDO | Radio/checkbox nativos e card clicável | Adicionar confirmação visual não baseada apenas em cor |
| Navegação anterior | PARCIAL | Só existe “Salvar e próxima” | Respeitar `allow_back`; explicar bloqueio quando proibido |
| Autosave server-side | CONCLUÍDO/PARCIAL | Draft persiste após debounce | Estados saving/saved/error, retry, blur/visibility e dirty guard |
| Erros orientados a ação | PARCIAL | Mensagens existem sem retry consistente | Feedback tipado, inline e sanitizado |
| Revisão de respostas | CONCLUÍDO/P1 | Rota read-only contém identificação, requisitos e todas as respostas | Smoke OAuth humano antes do rollout |
| Confirmação final | CONCLUÍDO/P1 | Aceite explícito e envio irreversível em componente separado | Smoke OAuth humano antes do rollout |
| Tela de sucesso | CONCLUÍDO/P1 | Estado persistido, protocolo, data, próxima etapa e CTAs | Smoke OAuth humano antes do rollout |
| Retomada em outro dispositivo | LIMITADA/EXPLÍCITA | Guest retoma no mesmo navegador; protocolo permanece visível, mas não concede posse sozinho | Definir recuperação segura sem reintroduzir OAuth obrigatório |
| Status/timeline | PARCIAL | Estados reais e stepper básico existem | Linguagem pública, próxima etapa e semântica `aria-current` |
| Mobile público | PARCIAL | 390 px e overflow básico testados | 320/tablet/ultrawide/zoom/safe-area |

## Fila integral — fundação visual e qualidade transversal

| Item | Estado | Evidência atual | Trabalho restante |
| --- | --- | --- | --- |
| Tokens de cor/tipo/espaço | CONCLUÍDO | `globals.css` e fontes centralizadas | Remover duplicações conforme cortes reais |
| Estados de controles | CONCLUÍDO | focus, disabled, loading, reduced motion | Preservar e expandir somente onde faltar |
| Primitives de domínio | PARCIAL | Há UI genérica compartilhada | Filtros, decisão, timeline, charts, feedback, toast e tooltip |
| Mapa/wireframes/arquitetura | PENDENTE | Não foram entregues antes da implementação inicial | Registrar por superfície antes do respectivo corte |
| Regressão visual por baseline | PENDENTE | Teste apenas captura screenshots | `toHaveScreenshot`, máscaras mínimas e baselines versionados |
| Rotas autenticadas no visual gate | PENDENTE | Só login/recrutamento/acesso negado | Dashboard e todos os módulos administrativos |
| Matriz de viewports | PARCIAL | 1440 e 390 | 320, 768, 1024, ultrawide e zoom 125% |
| Auditoria a11y automática | PENDENTE | Há testes semânticos pontuais | axe, contraste, teclado, leitor de tela e reduced motion |
| Orçamento de performance | PENDENTE | Sem limite comprovado | LCP, CLS, JS inicial, polling, charts e 3D |

## Fila integral — superfícies administrativas

| Superfície | Estado | O que já existe | O que falta obrigatoriamente |
| --- | --- | --- | --- |
| Topbar | PARCIAL | Estado e usuário | Contexto da página, notificações reais, data/hora factual |
| Dashboard | PARCIAL | KPIs, patrulhas, fila, pendências e briefing | Gráfico dominante, ações rápidas, atividade e saúde Bot/DB/API/Web |
| Readiness | PARCIAL | Métricas e tabela | Tendências, alertas e composição operacional própria |
| Changes | PARCIAL | Métricas e tabela | Timeline, filtros, busca e detalhe |
| Audit | PARCIAL | Tabela | Filtros, busca, detalhe e visual temporal |
| Perfil | PARCIAL | Identidade, funções e acesso | Avatar factual, cursos, atividade, ADVs e timeline |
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
| Testes focados | PENDENTE para o P0 | RED antes do GREEN; regressões de compatibilidade |
| Typecheck/lint/build Web | Último checkpoint antigo verde | Repetir após cada corte Web |
| Python/Ruff/compileall | Último checkpoint antigo verde | Repetir quando API/domínio/schema mudarem |
| Segurança | PENDENTE para identidade | Reviewer independente e testes negativos |
| QA/a11y/visual | PENDENTE para nova fila | Matriz autenticada e pública |
| Push privado | PENDENTE neste documento | Confirmar `private/main` no SHA do checkpoint |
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
