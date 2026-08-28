# Handoff detalhado — reformulação integral do portal CHOQUE

**Atualizado:** 28/08/2026, P7 gates locais validados.

**Branch operacional:** `Desenvolvimento`, criada a partir de `d12e5dd`.

**Base funcional recebida:** `429e98c` (`docs: record phase 57 officer filter rollout`).

**Base funcional deste checkpoint:** `ea43d2a` (`feat: expand command center operations`); este corte
adiciona observabilidade, atividade/ranking, detalhes allowlisted e ações Web versionadas.

**Destino canônico de desenvolvimento:** `EoPaiva/CHOQUE-BGR:Desenvolvimento`.

## Continuação do Prompt Master — corte funcional 2026-08-28

Após o corte visual administrativo, o Centro de Comando ganhou uma nova camada de acesso e
observabilidade. O dashboard agora recebe o snapshot factual de saúde dos componentes; Prontidão
expõe histórico semanal comparável; Mudanças e Auditoria aceitam pesquisa bounded e links para
dossiês detalhados com payloads internos mantidos no servidor. A fila de Atendimentos passou a
oferecer, quando o estado permite, assumir/devolver, alterar prioridade, encerrar e reabrir com
versão otimista, justificativa e auditoria. Os dossiês `/changes/:id` e `/audit/:id` têm regras
RBAC explícitas. Este corte permanece somente em `Desenvolvimento`; ainda não houve promoção para
`main`, deploy ou smoke OAuth.

Validação recente do corte: **671 pytest**, **222 Vitest em 52 arquivos**, typecheck, build, ESLint,
Ruff, compileall e `git diff --check` verdes. O frontend ainda não foi publicado e os diretórios
`.next-e2e/` e `.next-e2e-p39-final/` permanecem fora do Git.
O commit seguinte `8fff2a2` complementa o topbar com contexto da rota, relógio local e atalho para a
Caixa de Entrada, sem fabricar contagens de notificações.

## Rollout autorizado — 2026-08-28

O backup oficial da Discloud foi salvo em `C:\Users\mateu\discloud-backups\choque-bgr-api-20260828-100628`
e validado com `quick_check=ok`, zero violações de FK e migration máxima 56. O stage sanitizado do
backend foi publicado no app `choque-bgr-api`, que permaneceu Online com `/health` HTTP 200. O
frontend foi publicado na Vercel em `dpl_4J1W5JWgTTjLxjLJ7v8j2Nrzv76N` (`READY`) e alias
`https://choquebgr.online`; os smokes HTTP públicos passaram antes da promoção protegida e do
smoke OAuth/Discord humano.

O proprietário confirmou o smoke OAuth/Discord humano. Em seguida, o corte foi promovido para
`main` em `57edd0d`, mantendo `origin/main` e `origin/Desenvolvimento` sincronizadas. A checagem
pós-promoção confirmou a aplicação Discloud Online, API `/health` HTTP 200 e site `/status` HTTP 200.

**Branch protegida:** `main`; não commitar, fazer push ou merge diretamente nela. A promoção exige
gates verdes e autorização explícita do proprietário.

## Ponto exato em que o trabalho parou

O corte P0 removeu a identidade autodeclarada, vinculou candidatos ao OAuth Discord, adicionou prova
HMAC BFF→API, migration 55 e reconciliação segura de candidaturas legadas. Segurança e QA
independentes não encontraram bloqueador após as correções. Não houve deploy, migration oficial,
merge ou alteração em `main`.

O primeiro corte P1 removeu duração/quantidade de perguntas não comprovadas, criou uma seção de
requisitos alimentada pela campanha e alinhou o mínimo do campo de idade à regra canônica. O corte
seguinte entregou o stepper completo e o progresso visível/factual. O P1.3 adicionou retorno à
resposta imediatamente anterior governado pelo snapshot `allow_back`, com prazo original, token
rotacionado, exclusão mútua de questão ativa e histórico. O P1.4 adicionou estados observáveis,
retry, flush em blur/visibility, fila para alteração concorrente e dirty guard. O P1.5 criou a
revisão privada/read-only com DTO mínimo e correção pela mesma regra canônica. O P1.6 isolou a
confirmação irreversível, com aceite explícito e controle de versão. O P1.7 adicionou um recibo
privado mínimo comprovado pelo estado `SUBMITTED` e a tela com protocolo, data, próxima etapa
humana e acompanhamento. O P1.8 fecha a retomada em outro dispositivo pela mesma conta OAuth,
sem busca pública por protocolo, usando nova sessão/prova HMAC, isolamento entre contas e retorno
interno validado. O P1.9 entregou boundaries sanitizados e seis skeletons semânticos específicos.
O P1.10 automatizado fechou a matriz pública de viewports, semântica, teclado e reduced motion;
zoom real e leitor de tela permanecem validações humanas externas. O P2.1 mapeou todas as 45 rotas
de página e fixou wireframes, arquitetura, mobile, migração e regressão. O P2.2 versionou 16
baselines públicos reais com `toHaveScreenshot`. O P2.3 adicionou uma sessão Auth.js real e API
fixture HMAC somente locais, sem bypass no app, mais seis baselines para dashboard, fila e dossiê em
390/1440. O P2.4.1 extraiu somente a moldura GET acessível `FilterBar` entre recrutamento e oficialato,
preservando os contratos de domínio nas páginas. O P2.4.2 extraiu `Timeline` entre candidatura
pública e dossiê de recrutamento, mantendo a mensagem pública separada do tipo administrativo; o
histórico de membros permaneceu próprio. O P2.4.3 rejeitou `DecisionPanel` por incompatibilidade
entre domínios. P2.4.4 adicionou `DomainCard` ao catálogo de cursos e prévia de questões; P2.4.5
adicionou `FormFeedback` aos dois formulários transacionais de recrutamento. Tooltip/toast não têm
consumidor e `ChartFrame` aguarda P5. O P3.1 adicionou atividade recente factual ao dashboard,
protegida por `view_changes`, sem payload interno. O P3.2 adicionou capacidades explícitas e ações
rápidas para as quatro rotas, incluindo bloqueio do link interno de patrulhas. O P3.3 adicionou
snapshot, resumo e alertas semanais factuais a Readiness, sem alegar tendência. O P3.4 adicionou
filtro canônico 1/7/30 e timeline factual a Changes, sem payload interno. O P3.5 adicionou filtro
50/100/150/250 e cronologia factual a Audit, preservando seus campos públicos e omitindo JSON
interno; a inspeção visual também corrigiu a rota ativa encoberta no menu. O P3.6 compôs o Perfil
factual do próprio militar com o dossiê self-service já autorizado, sem endpoint, schema, ação
administrativa ou avatar inventado. O P3.7 comprovou `member.view`, guild, busca/status e limite 250
antes de compor Membros com filtros canônicos, hierarquia por patente, funções, situação, atividade
e navegação para o dossiê. O P3.8 auditou o contrato/RBAC real de `/members/[id]`, removeu campos
internos do payload por DTO server-side, preservou snowflakes Discord como texto e reorganizou o
dossiê em seções nativas progressivas/recolhíveis. Audit, Perfil, Membros e o dossiê possuem
baselines 390/1440 inspecionadas. P3.9 corrige snowflakes de carreira (`eb1884d`) e entrega
progresso factual de horas, sem afirmar elegibilidade, timeline e estados reais do oficialato.
Contagens da fila explicitam o recorte filtrado/limite 100, inclusive no mobile. P4.1 (`215803e`)
entrega DTO disciplinar mínimo, gravidades, prazo, detalhes nativos e histórico factual. P4.2
(`5da9b60`) entrega DTO mínimo de Cursos/Treinamentos, descrição/regras/cargos, ocupação e histórico
de turmas. P4.3 adiciona o contrato de Transferências com TRF-ID, fila/dossiê mínimo, histórico
filtrado, DTO sem JSON interno, teto de patente e duas decisões separadas. A decisão de transferência
é versionada e autorizada por `ticket.review`; o cadastro posterior exige `recruitment.review`, usa
o vínculo canônico do caso e fixa a patente aprovada. O Inbox genérico encaminha ambos os tipos.
Nenhuma migração/schema foi adicionada; a proteção de versão do modal Discord legado segue pendente.

P5.4 entregou o filtro semanal bounded e a exportação CSV autenticada por BFF, com colunas allowlisted
e proteção contra fórmula CSV. P6 documentou o limite de entrada do Neural Core/QG 3D no ADR 012:
sem contrato canônico de grafo, dimensão espacial ou finalidade operacional aprovada, nenhuma UI ou
placeholder avançado entra em produção. O P7 local foi revalidado sobre o corte funcional `8e73688`:
664 testes Python,
221 testes Web em 52 arquivos, typecheck, build, lint, Ruff, compileall, scanner de segredos e
`git diff --check` passaram; o E2E Chromium autenticado confirmou o download CSV. Firefox continua
bloqueado pelo `spawn UNKNOWN` do binário SideBySide do Windows e leitor de tela/zoom real continuam
gates humanos. Não houve push, deploy, restart, migration oficial ou acesso a segredos.

Arquivos principais do corte concluído:

- `web/playwright.config.ts`;
- `web/e2e/authenticated-visual.spec.ts` e suas vinte e seis baselines;
- `web/e2e/fixtures/command-center-api.mjs`;
- `web/src/components/ui.tsx` e `web/src/components/ui.test.tsx`;
- filas `web/src/app/(command)/recruitment/` e `officer-candidacies/`;
- `choque/recruitment.py` e `command_center/app.py`;
- `web/src/components/candidate-review.tsx`;
- `web/src/components/candidate-confirmation.tsx`;
- `web/src/app/recrutamento/revisao/page.tsx`;
- `web/src/app/recrutamento/confirmacao/page.tsx`;
- `web/src/components/candidate-submission-success.tsx`;
- `web/src/app/recrutamento/sucesso/page.tsx`;
- `web/src/app/login/actions.ts`;
- `web/src/app/minha-candidatura/page.tsx`;
- `web/src/components/candidate-route-error.tsx`;
- `web/src/components/candidate-route-loading.tsx`;
- `web/src/app/recrutamento/error.tsx` e `web/src/app/minha-candidatura/error.tsx`;
- seis arquivos `loading.tsx` nas rotas candidatas;
- `web/src/app/globals.css`.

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
| Posse da conta Discord | CONCLUÍDO | OAuth read-only e prova HMAC específica; testes negativos | Smoke humano do callback antes de promoção |
| Posse x membership | CONCLUÍDO | Migration 55 e contratos distintos; candidato externo testado | Migration somente em cópia após autorização |
| Compatibilidade de candidaturas ativas | CONCLUÍDO | Reconciliação exact-match, idempotente e sem apagar histórico | Smoke controlado com sessão real antes de promoção |
| Requisitos como etapa própria | CONCLUÍDO | Seção dedicada, idade mínima e encerramento da campanha | Preservar no stepper completo |
| Dados reais da campanha | PARCIAL | Status, nome, idade e encerramento são reais; números inventados removidos | Progresso/contagens somente quando houver DTO factual |
| Stepper completo | CONCLUÍDO | Cinco etapas compartilhadas, `aria-current` e mobile compacto | Preservar nas próximas rotas |
| Uma pergunta por vez | CONCLUÍDO | Componente focado e acessível existe | Preservar |
| Progresso visível | CONCLUÍDO | Backend expõe completed/total; posição e percentual visíveis | Preservar sem contar questão não confirmada |
| Alternativas acessíveis | CONCLUÍDO | Radio/checkbox nativos e card clicável | Adicionar confirmação visual não baseada apenas em cor |
| Navegação anterior | CONCLUÍDO | Backend aplica `allow_back`, prazo e exclusão mútua; UI explica bloqueios | Preservar na revisão completa |
| Autosave server-side | CONCLUÍDO | Debounce, estados, retry, blur/visibility, fila e dirty guard testados | Preservar na revisão e troca de rota |
| Erros orientados a ação | CONCLUÍDO | Ações esperadas retornam estado; boundaries sanitizados oferecem retry | Preservar mensagens públicas sem detalhes internos |
| Revisão de respostas | CONCLUÍDO | Rota privada, DTO mínimo, checklist e respostas read-only | Preservar ownership e correção canônica |
| Confirmação final | CONCLUÍDO | Rota separada, resumo, voltar, aceite e CAS por versão | Preservar separação do envio irreversível |
| Tela de sucesso | CONCLUÍDO | Recibo canônico `SUBMITTED`, protocolo, data, próxima etapa e CTAs | Preservar prova server-side e ausência de reenvio |
| Retomada em outro dispositivo | CONCLUÍDO | Nova sessão OAuth da mesma conta retoma por Discord ID | Smoke OAuth humano antes de promoção |
| Status/timeline | PARCIAL | Estados reais e stepper básico existem | Linguagem pública, próxima etapa e semântica `aria-current` |
| Mobile público | CONCLUÍDO local | 320/390/tablet/desktop/ultrawide sem overflow | Zoom real e smoke humano antes de promoção |

## Fila integral — fundação visual e qualidade transversal

| Item | Estado | Evidência atual | Trabalho restante |
| --- | --- | --- | --- |
| Tokens de cor/tipo/espaço | CONCLUÍDO | `globals.css` e fontes centralizadas | Remover duplicações conforme cortes reais |
| Estados de controles | CONCLUÍDO | focus, disabled, loading, reduced motion | Preservar e expandir somente onde faltar |
| Primitives de domínio | CONCLUÍDO no P2.4 | `FilterBar`, `Timeline`, `DomainCard` e `FormFeedback`; rejeições documentadas | Reauditar somente com novo consumidor; charts no P5 |
| Mapa/wireframes/arquitetura | CONCLUÍDO | `docs/SITE_REFORMULATION_MAP.md`; 45/45 rotas mapeadas | Manter atualizado por corte de domínio |
| Regressão visual por baseline | PARCIAL | 16 públicas + 26 autenticadas; máscara só no relógio de status | Expandir demais rotas administrativas e viewports |
| Rotas autenticadas no visual gate | PARCIAL | Dashboard, Readiness, Changes, Audit, Perfil, Membros, dossiê, Carreira, filas, Disciplina e Treinamentos em 390/1440 via Auth.js+BFF reais | Demais módulos, tablet e ultrawide |
| Matriz de viewports | CONCLUÍDO local | 320, 390, 768, 1024, 1440, 1920 e viewport CSS 1152x720 | Confirmar zoom 125% real antes de promoção |
| Auditoria a11y automática | PARCIAL | Landmarks, nomes, teclado/foco e reduced motion | axe/contraste no P2; leitor de tela é gate humano |
| Orçamento de performance | PENDENTE | Sem limite comprovado | LCP, CLS, JS inicial, polling, charts e 3D |

## Fila integral — superfícies administrativas

| Superfície | Estado | O que já existe | O que falta obrigatoriamente |
| --- | --- | --- | --- |
| Topbar | PARCIAL | Estado e usuário | Contexto da página, notificações reais, data/hora factual |
| Dashboard | PARCIAL | KPIs, patrulhas, fila, pendências, briefing, atividade factual e ações rápidas autorizadas | Gráfico dominante e saúde Bot/DB/API/Web |
| Readiness | PARCIAL | Snapshot, métricas operacionais, resumo/alertas semanais e tabela por militar | Tendências com período comparável e composição própria |
| Changes | PARCIAL | Métricas, filtro 1/7/30 e timeline factual | Busca e detalhe após contrato próprio |
| Audit | PARCIAL | Filtro 50/100/150/250 e cronologia factual | Busca e detalhe após contrato próprio |
| Perfil | CONCLUÍDO/PARCIAL | Identidade, funções/acesso, horas válidas, patrulhas, tempo na patente, situação, qualificações e históricos funcional/disciplinar | Avatar somente quando surgir campo factual autorizado no DTO |
| Membros | CONCLUÍDO/PARCIAL | Busca/status canônicos, hierarquia por patente, funções, situação, atividade, tabela e links de dossiê | Paginação somente quando existir contrato factual acima do limite 250 |
| Dossiê de membro | CONCLUÍDO/PARCIAL | DTO seguro, identidade, timeline, cursos, disciplina, elegibilidade e seções progressivas/recolhíveis | Histórico de ausências/avaliações ainda não renderizado; avatar somente com campo factual autorizado |
| Carreira | CONCLUÍDO/PARCIAL | Quadro, progresso factual de horas, aviso de elegibilidade, timeline e IDs lossless; baselines 390/1440 | Expandir a11y, tablet e ultrawide; preservar decisão humana |
| Fila de oficialato | CONCLUÍDO/PARCIAL | Filtros, cinco grupos de estados, recorte explícito até 100 e links para decisão no dossiê; baselines 390/1440 | Expandir a11y, tablet e ultrawide |
| Dossiê de oficialato | CONCLUÍDO/PARCIAL | Respostas, notas, entrevista e decisão | Regressão visual/a11y autenticada |
| Recrutamento admin | PARCIAL | Fila e `FilterBar` acessível com contrato preservado | Sair do CRUD genérico, preservar filtros/RBAC |
| Dossiê de recrutamento | CONCLUÍDO/PARCIAL | Identificação, respostas, integridade, histórico, ações e baseline 390/1440 | Expandir a11y, tablet e ultrawide |
| ADV | PARCIAL | DTO mínimo, quatro gravidades, detalhes nativos, histórico, expiração no snapshot e baselines | Ações Web autorizadas com contrato próprio; ampliar viewports/a11y |
| Cursos | PARCIAL | DTO mínimo, catálogo/descrição/requisitos/cargos, ocupação de turmas, histórico agregado e baselines | Inscrição/decisão Web, progresso individual e histórico individual com contrato próprio |
| Transferências | PENDENTE | Fluxo aparece genericamente no inbox | Rota própria, TRF-ID, origem, patente, responsável, timeline e duas decisões |
| Tickets | PARCIAL | Fila e configuração Discord | Detalhe, participantes, transcript/histórico, encerrar/reabrir |
| Inbox | PARCIAL | Lista e decisão genérica | Links/ações especializadas por tipo |
| Central administrativa | PARCIAL | Seletores funcionais | Pesquisa por nome, paginação/filtro, labels e escala segura |

## Fila integral — inteligência e visualizações avançadas

| Item | Estado | Dependência | Critério de entrada |
| --- | --- | --- | --- |
| Analytics | CONCLUÍDO/PARCIAL | `/v1/reports` com origem, períodos, timezone, `generated_at`, estados e histórico semanal bounded | Expandir filtros somente com novas dimensões canônicas; manter 2D acessível |
| Gráfico principal | PENDENTE | Analytics | Biblioteca/primitive escolhida com a11y e bundle medido |
| Heatmap | PENDENTE | Dimensões canônicas | Não criar se o banco não possuir dimensão espacial/temporal válida |
| Exportação | CONCLUÍDO/PARCIAL | CSV semanal autenticado pelo BFF, colunas allowlisted, limite 4/8/12 e proteção contra CSV injection | Auditoria de formato/uso e novos formatos somente com contrato explícito |
| Neural Core | CONDICIONADO/DOCUMENTADO | ADR 012; contrato de relações reais ainda inexistente | Finalidade operacional e dados comprovados antes de qualquer UI |
| QG 3D | CONDICIONADO/DOCUMENTADO | ADR 012; mesmo contrato do fallback 2D ainda inexistente | Paridade 2D, orçamento GPU/JS, reduced motion e fallback |

## Fila integral — revisão, publicação e produção

| Gate | Estado atual | Exigência por corte |
| --- | --- | --- |
| Testes focados e suites | VERDE local no P7 | 664 pytest completos; 221 testes Web em 52 arquivos; filtros, estados, histórico, exportação e erros cobertos |
| Typecheck/lint/build Web | VERDE local no P7 | typecheck e build válidos; lint válido excluindo somente `.next-e2e*/**` temporários |
| Python/Ruff/compileall | VERDE local no P7 | 664 completos; 21 avisos de depreciação preexistentes; Ruff e compileall verdes |
| Segurança | VERDE local no P7 | `SECRET_SCAN_OK`, `npm audit --omit=dev --audit-level=high` com 0 vulnerabilidades, diff check, DTOs allowlisted, RBAC/guild e proteção contra CSV injection |
| QA/a11y/visual | PARCIAL | E2E Chromium autenticado e download CSV aprovados; baselines de Relatórios inspecionadas | Firefox, axe/contraste, leitor de tela, zoom real e smoke humano permanecem gates |
| Push de desenvolvimento | NÃO EXECUTADO | Confirmar `Desenvolvimento` no SHA após autorização e push |
| `main` protegida | OBRIGATÓRIO | Permanecer no SHA anterior até promoção explicitamente autorizada |
| Deploy Vercel | NÃO APLICÁVEL ao checkpoint documental | Só após corte funcional verde e SHA confirmado |
| Restart Discloud | NÃO APLICÁVEL ao checkpoint documental | Só se backend/bot mudar |
| Smoke humano | PENDENTE por natureza | Nunca substituir por smoke HTTP automatizado |

## Comandos mínimos para retomar na outra máquina

Neste checkout há dois builds locais não versionados: `web/.next-e2e/` e
`web/.next-e2e-p39-final/`. A limpeza foi bloqueada; não contornar nem incluir em commits.
Next/Playwright/TypeScript não mantêm alterações temporárias de configuração. Os gates Python,
Ruff/compileall e audit são desta retomada. Scanner de segredos verde após o diff final, excluindo
somente os builds temporários; `CHECK_OK` é evidência anterior, sem mudança de schema neste corte.

```powershell
git fetch origin Desenvolvimento
git switch Desenvolvimento
git pull --ff-only origin Desenvolvimento
git status --short
git log -1 --oneline
```

Se o remoto canônico tiver outro nome local, substituir somente `origin` por esse nome após confirmar
que sua URL é `https://github.com/EoPaiva/CHOQUE-BGR.git`.

Depois, ler nesta ordem:

1. `docs/CROSS_MACHINE_CONTINUATION.md` para sincronizar o checkout;
2. `PROJECT_STATE.md`;
3. `SESSION_HANDOFF.md`;
4. `docs/SITE_REFORMULATION_HANDOFF.md`;
5. a seção `Próxima ação exata` de `docs/SITE_REFORMULATION_EXECPLAN.md`.

Não é necessário reler os prompts de 1.092/1.552 linhas para retomar o P2.4; seus requisitos já
estão decompostos nos dois documentos da reformulação.

## Critério para atualizar este handoff

Ao concluir cada corte:

1. mover o item correspondente para CONCLUÍDO somente com evidência recente;
2. registrar SHA, arquivos e testes;
3. atualizar o ponto exato e a próxima ação;
4. listar alterações não commitadas, se houver;
5. distinguir push, deploy, restart e smoke humano;
6. manter pendências e bloqueios explícitos, sem apagar itens da fila.
