# Mapa executável de telas e componentes

**Status:** referência arquitetural ativa do P2.

**Leitura-base:** código da branch `Desenvolvimento` em 27/08/2026, sem consulta a produção.

Este documento transforma o inventário real do portal em uma ordem de migração visual. Ele não
autoriza criar dados, rotas, permissões ou ações. O contrato da API, o RBAC, a auditoria e a decisão
humana continuam prevalecendo sobre a composição visual.

## 1. Princípios de arquitetura da informação

1. Cada tela responde primeiro a uma pergunta operacional; métricas e efeitos visuais só entram se
   ajudarem essa resposta.
2. Listas levam ao detalhe canônico. Ações irreversíveis ficam no detalhe, com contexto, permissão,
   confirmação e versão esperada.
3. Estado vazio, indisponível, bloqueado, carregando e concluído são estados distintos.
4. A navegação mostra somente superfícies autorizadas, mas a API continua revalidando toda leitura
   e mutação.
5. Mobile não é uma versão amputada: preserva conteúdo, ordem, status e ações, mudando apenas a
   composição.
6. Componentes são extraídos depois de repetição comprovada. Toast, tooltip, gráfico, heatmap e 3D
   não serão criados sem um consumidor e contrato factual.

## 2. Arquitetura atual comprovada

```text
RootLayout (fontes, metadata, globals.css)
├─ superfícies públicas/isoladas
│  ├─ login, acesso negado e status
│  ├─ recrutamento público
│  │  └─ landing -> avaliação -> revisão -> confirmação -> sucesso
│  └─ acompanhamento OAuth da candidatura
└─ (command)/layout
   ├─ exige identidade Discord
   ├─ carrega/revalida AccessContext e RBAC
   └─ AppShell
      ├─ sidebar/topbar responsivas
      └─ página Server Component
         ├─ leitura por lib/api
         ├─ composição por components/ui e componentes de domínio
         └─ mutação por Server Action -> API canônica
```

Fronteiras obrigatórias:

- `web/src/app/**/page.tsx`: orquestra rota, leitura e composição; não duplica regra de domínio.
- `web/src/app/**/actions.ts`: recebe formulário, valida entrada/retorno e chama a API.
- `web/src/lib/api.ts`: fronteira HTTP/BFF; o navegador não fala com banco ou Discord.
- `web/src/components/ui.tsx`: primitives já comprovadas e sem semântica de negócio específica.
- `web/src/components/candidate-*.tsx`: jornada pública e estados próprios do candidato.
- `web/src/components/app-shell.tsx`: navegação, foco do drawer e revalidação periódica de acesso.

## 3. Mapa de telas

### 3.1 Públicas e isoladas

| Rotas | Objetivo atual | Arquétipo | Próximo tratamento |
| --- | --- | --- | --- |
| `/login` | Entrada e autenticação Discord | W1 entrada institucional | Baseline público; preservar retorno interno seguro |
| `/access-denied`, `not-found`, erros globais | Explicar bloqueio/falha e orientar | W2 estado orientado a ação | Unificar apenas o contrato visual já repetido |
| `/status` | Saúde pública sem dados sensíveis | W3 leitura operacional | Baseline e orçamento de polling/JS |
| `/recrutamento` | Campanha, requisitos e início | W4 jornada pública editorial | Preservar P1 e adicionar baseline factual |
| `/recrutamento/avaliacao` | Uma questão por vez e autosave | W5 transação focada | Baselines para ready/pergunta/erro/concluído |
| `/recrutamento/revisao` | Conferência read-only | W5 transação focada | Baseline com respostas determinísticas |
| `/recrutamento/confirmacao` | Confirmação irreversível separada | W5 transação focada | Baseline e teclado |
| `/recrutamento/sucesso` | Recibo canônico `SUBMITTED` | W2 estado orientado a ação | Baseline sem mascarar protocolo fixo de fixture |
| `/minha-candidatura` | Retomada e timeline privada | W6 acompanhamento | Estados sem sessão/sem ficha/com ficha |
| `/candidatura-oficial` | Jornada autenticada do oficialato fora do shell | W5 transação focada | Alinhar sem misturar domínios ou remover sua sessão obrigatória |

`/`, `/requests`, `/settings/[section]`, `/discord` e `/central-upamentos` são entradas de
redirect/compatibilidade, não telas. Rotas técnicas de OAuth e API também não recebem redesign.

### 3.2 Centro de Comando

| Grupo | Rotas | Pergunta principal | Forma atual | Fase dona |
| --- | --- | --- | --- | --- |
| Visão geral | `/dashboard`, `/profile` | O que exige atenção e qual é meu acesso? | KPIs, painéis, atividade factual, ações autorizadas e perfil factual read-only | P3 |
| Operação | `/readiness`, `/patrols`, `/shifts` | Quem está pronto, empregado ou em turno? | Snapshot, métricas, resumo/alertas semanais, listas e tabelas | P3 |
| Efetivo | `/members`, `/members/[id]` | Quem compõe o efetivo e qual seu histórico? | Roster pesquisável por status, hierarquia por patente e dossiê | P3 |
| Recrutamento | `/recruitment`, `/recruitment/[id]` | Qual candidatura deve ser analisada e por quê? | Fila, dossiê e decisão | P3 |
| Configuração do recrutamento | `/recruitment/campaign`, `/recruitment/form`, `/recruitment/form/preview`, `/recruitment/blocks`, `/recruitment/ai` | Qual contrato vale para novas candidaturas? | Editores versionados | P3/P4 |
| Formação/carreira | `/recruits`, `/career`, `/officer-candidacies`, `/officer-candidacies/[id]`, `/qualifications`, `/trainings` | Quem pode progredir e com qual evidência? | Filas, matriz, cards e dossiês | P3/P4 |
| Administração | `/inbox`, `/registration`, `/tickets`, `/discipline` | Qual processo precisa de decisão humana? | Workspace e tabelas | P4 |
| Inteligência | `/changes`, `/reports`, `/audit`, `/identity` | O que mudou, por qual origem e quando? | Changes e Audit possuem filtros e timelines factuais | P3/P5 |
| Discord/identidade | `/identity/discord` | Como recursos, permissões e reconciliação estão configurados? | Editor/matriz/job | P4 |
| Sistema | `/settings`, `/maintenance`, `/security` | Qual configuração ou contenção está vigente? | Formulários, tabelas e estados | P4 |

`AppShell` é o único shell administrativo. Uma rota nova deve entrar no grupo correto, declarar a
permissão de navegação e continuar protegida pela API; esconder um link nunca substitui autorização.

## 4. Wireframes canônicos

Os wireframes abaixo definem hierarquia, não pixels finais.

### W1 — entrada institucional

```text
[assinatura/brasão] | [objetivo da entrada]
                    | [estado de segurança]
                    | [ação OAuth]
                    | [ajuda/retorno]
```

### W2 — estado orientado a ação

```text
[código + ícone]
[título do estado]
[o que aconteceu] [próxima ação]
[referência, quando pública] [ações seguras]
```

### W3 — leitura operacional

```text
[identidade + atualizado em + estado]
[métrica] [métrica] [métrica]
[painel primário] [painel secundário]
[proveniência/limites]
```

### W4 — jornada pública editorial

```text
[masthead + consulta]
[promessa/CTA] [requisitos factuais]
[requisitos da campanha]
[cinco etapas]
[identificação ou retomada]
[garantia de decisão humana + rodapé]
```

### W5 — transação focada ou decisão

```text
[identidade da jornada + saída segura]
[stepper + progresso factual]
[contexto/instrução]
[campo, resposta ou evidência principal]
[estado de persistência/versão]
[voltar permitido] [ação primária]
```

### W6 — fila e dossiê administrativo

```text
[PageHeader + ações autorizadas]
[filtros/busca] [métricas factuais]
[fila/lista] -> [identidade + status + versão]
                 [evidências/timeline]
                 [painel de decisão humana]
```

No mobile, fila e dossiê nunca permanecem lado a lado: a fila navega para o detalhe, e ações não
devem cobrir conteúdo nem depender de hover.

## 5. Arquitetura de componentes

### 5.1 Manter e endurecer

| Componente | Uso comprovado | Regra |
| --- | --- | --- |
| `AppShell` | Todas as rotas `(command)` | Único dono de navegação, drawer, topbar e revalidação de acesso |
| `PageHeader`, `SectionHeader` | Composição administrativa recorrente | Títulos e ordem semântica; não embutir dados ou fetch |
| `MetricStrip` | Dashboard e múltiplos módulos | Apenas números factuais com rótulo e origem conhecida |
| `Status`, `StatusLabel` | Estados em tabelas/cards | Preferir `tone` explícito em decisão sensível; inferência só para apresentação neutra |
| `EmptyState`, `CommandState`, `LoadingState` | Estados transversais | Não misturar vazio, erro, bloqueio e loading |
| `DataTable` | Listas tabulares reais | Caption obrigatório; trocar por card somente quando a tarefa deixar de ser tabular |
| `CandidateJourney` e `candidate-*` | P1 pública | Permanecem componentes de domínio, não primitives administrativas genéricas |
| `InboxWorkspace` | Decisão unificada | Preservar foco, seleção e encaminhamento para fluxo especializado |

### 5.2 Extração permitida somente com consumidores reais

| Candidato a primitive | Repetição a comprovar | Primeiro corte possível |
| --- | --- | --- |
| `FilterBar` | Recrutamento e oficialato compartilham moldura GET, status, responsável e envio; busca/opções são próprias | Primeiro par concluído; só adicionar consumidor após auditoria equivalente |
| `Timeline` | Candidatura pública e dossiê de recrutamento compartilham evento/horário; membros têm motivo/detalhe/eixo próprios | Primeiro par concluído; auditar audit/changes antes de ampliar |
| `DecisionPanel` | Recrutamento, oficialato e inbox divergem em versão, confirmação, feedback e decisões | Não extraído; reauditar somente após surgir outro contrato compatível |
| `DomainCard` | Catálogo de cursos e prévia de questões compartilham código, status, título e corpo próprio | Primeiro par concluído; fila/requisitos públicos ficam fora |
| `FormFeedback` | Assumir e decidir candidatura compartilham estado, mensagem e referência | Primeiro par concluído com região viva; toast não é necessário |
| `Tooltip` | Único botão icon-only já possui nome acessível e contexto suficiente | Não criado sem consumidor que precise explicação adicional |
| `ChartFrame` | P5 possuir DTO, série, tabela equivalente e orçamento | Gráfico nunca nasce no P2 sem dados reais |

## 6. Estratégia mobile e responsiva

Matriz obrigatória de comportamento:

| Faixa | Composição esperada |
| --- | --- |
| 320–390 | Uma coluna, ações em largura útil, stepper compacto, cards/tabelas sem corte |
| 768 | Tablet em uma ou duas colunas conforme prioridade; nenhum hover obrigatório |
| 1024 | Drawer ou sidebar conforme espaço real; formulários densos podem usar duas colunas |
| 1440 | Composição desktop canônica e largura de leitura limitada |
| 1920 | Conteúdo não estica indefinidamente; espaço extra melhora contexto, não densidade |
| CSS 1152x720 | Gate automatizado equivalente ao viewport de 1440x900 a 125% |

Regras:

- respeitar safe areas no shell e em ações fixas;
- permitir scroll horizontal apenas em região tabular nomeada e focável, nunca na página inteira;
- manter alvo interativo mínimo e indicador `:focus-visible`;
- não ocultar ação essencial para caber; reorganizar ou mover ao detalhe;
- reduzir animações/transições com `prefers-reduced-motion` e não usar movimento como estado;
- validar teclado em 320 e desktop; zoom real e leitor de tela são gates humanos pré-promoção.

## 7. Plano de migração visual

1. **P2.1 — mapa:** versionar este documento e vinculá-lo ao ExecPlan.
2. **P2.2 — baseline público:** substituir captura simples por `toHaveScreenshot` em estados
   determinísticos de login, acesso negado, status e recrutamento.
3. **P2.3 — harness autenticado (concluído):** sessão Auth.js e API HMAC locais determinísticas,
   sem credenciais, dados de produção ou bypass no app; seis baselines cobrem `AppShell`, dashboard,
   fila e dossiê em 390/1440.
4. **P2.4 — primitives comprovadas (concluído):** `FilterBar`, `Timeline`, `DomainCard` e
   `FormFeedback` possuem pares reais e testes. `DecisionPanel`, tooltip e toast foram rejeitados
   sem consumidor compatível; `ChartFrame` aguarda P5. Não houve migração global mecânica.
5. **P3/P4 — por domínio:** redesenhar lista e detalhe juntos, preservando URL, query, RBAC,
   Server Actions, auditoria e estados.
6. **P5/P6 — visualização:** só após DTO e orçamento; toda visualização possui tabela/2D acessível.
7. **P7 — promoção:** comparar baselines, executar gates automáticos e humanos e só então solicitar
   autorização para promover.

Rollback de cada corte: reverter o commit de composição sem reverter OAuth, schema, estado,
auditoria ou contratos da API.

## 8. Estratégia de regressão visual

- Usar `expect(page).toHaveScreenshot()`; screenshot sem comparação não é gate.
- Aguardar fontes e estado determinístico; desabilitar animações na captura.
- Baselines públicos iniciais: 390, 768, 1440 e 1920 em Chromium.
- Manter 320 e viewport CSS 1152x720 como gates de overflow/teclado, mesmo quando não gerarem toda
  a matriz de imagens.
- Fixar relógio, IDs e fixtures no harness. Mascarar somente conteúdo inevitavelmente dinâmico e
  documentar cada máscara ao lado do teste.
- Não atualizar snapshots automaticamente para “fazer passar”; revisar diff, causa e requisito.
- Firefox permanece gate funcional; baseline visual inicial usa um único motor para evitar ruído.
- Rotas autenticadas exigem fixture local e sessão de teste; produção e segredos não participam.

## 9. Checklist por corte

### Contrato e dados

- [ ] A pergunta operacional e a fase dona estão identificadas.
- [ ] Endpoint/DTO, `generated_at`, timezone e estado vazio são factuais.
- [ ] URL, query, RBAC, auditoria, versão e ações existentes foram preservados.
- [ ] Nenhum valor, relação, alerta ou saúde foi simulado como produção.

### Semântica e interação

- [ ] Um `h1`, landmarks, captions/labels e nomes acessíveis estão corretos.
- [ ] Teclado, foco, Escape, retorno de foco e confirmação funcionam.
- [ ] Estado não depende apenas de cor, hover, animação ou toast.
- [ ] Loading, vazio, parcial, indisponível, erro e sucesso são distinguíveis.

### Responsividade e visual

- [ ] 320/390/768/1024/1440/1920 e viewport CSS equivalente a 125% não têm overflow de página.
- [ ] Safe area, conteúdo longo, zoom e reduced motion foram considerados.
- [ ] Baseline aprovado sem máscara ampla ou atualização cega.
- [ ] Contraste/axe automatizados passaram; leitor de tela e zoom real estão registrados.

### Engenharia e entrega

- [ ] Testes focados e suites afetadas passaram.
- [ ] Lint, typecheck, build, auditoria, secret scan e diff check passaram.
- [ ] Mudança é pequena, reversível e documentada no handoff.
- [ ] Push foi somente para `Desenvolvimento`; `main` e produção não mudaram.

## 10. Critério de conclusão do P2.1

P2.1 termina quando este mapa estiver versionado, ligado ao ExecPlan e validado contra as rotas e
componentes existentes. Ele não conclui primitives, regressão visual ou acessibilidade automática;
esses itens permanecem cortes próprios com evidência executável.
