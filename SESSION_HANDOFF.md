# SESSION_HANDOFF.md

## Próxima pendência — Neural Core demonstrativo — 2026-08-29

- Criar no site um menu visual 2D chamado **Neural Core**, inspirado em uma rede orgânica de nós,
  para demonstrar o fluxo entre domínio, Site, API, banco, outbox e Bot Discord.
- Primeiro corte: modo demonstração claramente identificado, eventos simulados, estados visuais,
  painel de detalhes, responsividade, teclado e `prefers-reduced-motion`.
- Não inventar telemetria real nem relações operacionais. A etapa posterior deverá definir DTO/API
  allowlisted, RBAC e sinais verificáveis antes de conectar produção.
- Estado: **parcial**. A rota e o grafo demonstrativo 2D já existem; este corte ajusta os seis
  componentes e a sequência visual simulada. Telemetria real, endpoint e publicação continuam
  pendentes e não devem alterar produção sem validação e gates.

## Central do Membro consolidada — implementação local — 2026-08-29

- O canal oficial `Central do Membro` (`1540546961114013706`) passa a receber os painéis gerais
  de ponto, efetivo, solicitações, carreira, disciplina, treinamentos, atividade e ranking. O
  cadastro continua público na Recepção e fica acessível por atalho.
- Canais legados mantêm mensagens e são movidos para Auditoria; não há exclusão. Os seis fluxos
  que continuam separados são Promoções, Progressão automática, Rebaixamentos, Upamentos,
  Desligamentos e ADVs ativas, expostos por atalhos na Central.
- Registry/layout, roteamento de configurações e painel de Operações foram atualizados. Ainda sem
  aplicação no Discord, commit, push, promoção para `main` ou deploy neste checkpoint.

## Política de desligamento do efetivo — implementação local — 2026-08-29

- Migration 59 cria a fila idempotente `personnel_automatic_dismissals`, registrando a regra,
  punição, auditoria e estado de sincronização Discord antes de efeitos externos.
- `ActivityService.enforce_dismissal_rules` aplica: membro registrado sem qualquer solicitação de
  tag após 2 dias; Recruta/Soldado sem ponto válido por 2 dias desde a entrada ou último ponto.
  Afastamento aprovado suspende a avaliação. Patentes superiores nunca são desligadas pela rotina.
- `scan_absence_alerts` passou a ancorar patentes conhecidas no último ponto válido e inclui no
  alerta patente, último ponto e última atividade. O botão existente continua exigindo confirmação
  autorizada do Comando.
- O cog de atividade repete `sync_member_status_roles` para cada desligamento automático pendente,
  removendo cargos gerenciados e restaurando o apelido pelo fluxo padrão; falhas permanecem na fila.
- Validação local: 15 testes de atividade, 69 testes relacionados (atividade, banco, rank sync e
  notificações) e Ruff passaram. Ainda não houve commit/push, migration real, deploy ou alteração
  no Discord. Promoção para `main` requer gates completos e autorização explícita.

## Promoção autorizada para main — 2026-08-28

O proprietário pediu subir para `main` se não houver problemas. O corte de Analytics abaixo será
commitado em `Desenvolvimento` e promovido por PR somente com Security gate e CodeQL aprovados.
Não inclui publicação manual da API/bot, migration ou alterações Discord. A Web trata HTTP 404 da
nova rota com aviso controlado e acesso aos relatórios existentes: suporta frontend publicado antes
do backend. Para ativar Analytics em produção, a API ainda precisa receber o mesmo código validado.
PR/SHA/resultados remotos serão registrados após a promoção, sem antecipar sucesso.

## Retomada do mestre integral — Analytics Global local — 2026-08-28

Branch `Desenvolvimento`, base `9c9025d`; este corte ainda sem commit, push, PR ou publicação.
Fonte reanexada conferida pelo SHA original e preservada em
`docs/source-prompts/19-ecosystem-master-original.md`. Diagnóstico de 20 pontos e matriz das
65 seções em `docs/PROMPT_MASTER_AUDIT_20260828.md` e `docs/PROMPT_MASTER_COVERAGE_20260828.md`.
O mestre integral **não está concluído**; não confundir módulos existentes com todos os requisitos.

Analytics Global: `/analytics` no menu Inteligência, API read-only `/v1/analytics/activity`,
permissão `reports.view`, filtros 24h/7d/30d/90d/180d/365d/tudo/personalizado, granularidade
hora/dia/semana/mês e comparação anterior. Gráfico interativo de horas/contagens distintas,
resumo com ajustes separados, tabela acessível e estados sem dados/erro. Sem migrations,
novos pacotes, dados pessoais no DTO ou consultas a bases reais.

Validação: suíte ampla 709 Python e 242 Web; regressões finais específicas após ajustes,
Ruff, compileall, Web lint/typecheck/build, npm audit (0), secret scan e startup sintético
aprovados. E2E autenticado local cobre 1440/390 px, menu móvel, filtros, teclado, hover/fixação
e tabela. Revisão independente corrigiu DST de meia hora e rótulos grandes no celular.
Comandos, fronteiras da evidência e recuperação: `docs/ANALYTICS_GLOBAL_EXECPLAN.md`.
Os diretórios preexistentes `web/.next-e2e/` e `web/.next-e2e-p39-final/` foram preservados;
builds deste corte estão sob `.next/`, ignorado. Não misturar build padrão com E2E isolado.

Próximo recorte local possível: Analytics de sessões (§19), definindo antes como tratar sessões
abertas, pausas e recorte. §§13/14 continuam parciais. Antes de transferência/S2, conciliar
divergências de regra com decisões registradas. QA/performance globais adiados, heatmap só
viabilidade, 3D/Neural condicionais e previsões/replay/DNA/capacidade excluídos conforme matriz.
Nenhum token, banco real ou configuração Discord foi lido/alterado. Promoção e deploy precisam
de autorização e gates próprios. As publicações abaixo são históricas, não deste novo Analytics.

## Refinamento visual do gráfico de relatórios — publicado em 2026-08-28

Commit `d0e6f6c` foi promovido pela PR 19 para `main` (`450329d`). O deployment Vercel
`dpl_AtWTw9XghiWW93yCcmzKywwRVDL8` está `READY` no alias `https://choquebgr.online`. Filtro e
gráfico agora são um bloco de largura total, com plotagem ampliada e acabamento visual mais
legível. Interatividade, filtros e fallback tabular foram preservados. Web 238/238, lint,
typecheck e build passaram.

## Correção da fila vinculada — 2026-08-28

PR 17 (`347c948`) foi mergeada em `main` como `02ba20f`. A fila administrativa agora consolida as
72 candidaturas da guilda de origem e as 53 do REC vinculado, resolvendo a guilda real também para
dossiês e ações. Não houve cópia, exclusão ou migração de dados; o cutover formal segue bloqueado
por atividade ainda existente na origem.

Backup pré-deploy: `C:\Users\mateu\discloud-backups\choque-bgr-v59-predeploy-20260828-174556\backup-choque-bgr-api.zip`,
SHA-256 `EA44D962DEB9A9E451547601326061B77C8962D9045883017567A078D9301705`. A API foi publicada
no app Discloud `choque-bgr-api`, está Online e `/health` respondeu HTTP 200. O frontend não foi
alterado; `/recruitment` continua HTTP 200. CI Security/CodeQL passou e o teste específico da fila
vinculada passou 2/2.

## Corte atual — Recrutamento e gráficos publicados — 2026-08-28

PR 15 promoveu o head `578f126` para `main` no merge `450e782`, com Security gate e CodeQL verdes.
Discloud `choque-bgr-api` recebeu o stage sanitizado após backup oficial e está Online; `/health`
responde 200. Vercel publicou `dpl_95p2mrn5u9gUWt6w5NLpGJcj3hzs`, `READY`, no alias
`https://choquebgr.online`; `/status`, `/reports`, `/recruitment` e `/recrutamento` responderam 200.
Relatórios têm série diária canônica mensal e gráfico SVG interativo; o Centro de Comando reutiliza
o mesmo componente. 701 testes Python, 238 testes Web, typecheck, build e Ruff passaram.
O fallback de guilda é reversível; o cutover formal continua pendente por dados ativos na origem.

## Checkpoint vigente — v58 publicada — 2026-08-28

Código `f3cd9e3` promovido para main `08104d7` via PR13, CI completo aprovado.
Discloud v57 íntegra, Online, bot/API/supervisor únicos; Web
`dpl_7QoeFGWRzRhfEcMSWM3RcZv6TgC5` READY no domínio principal. Backup frio v56 e restore
aprovados. 700 Python/236 Web, lint/typecheck/build e auditorias aprovados.
Plano, hashes, limites e recuperação em `docs/RELEASE_V57_20260828.md`.
Próximo depende do proprietário: reenviar mestre 65 para certificar a cobertura ou
reabrir fase adiada. Nenhuma funcionalidade adicional da fase 6 está autorizada.

## Checkpoint anterior — continuidade funcional local — 2026-08-28

Branch `Desenvolvimento`, base `6786c69`; alterações ainda não commitadas. Sem push/merge/deploy,
restart, dados reais ou migração oficial. Plano e evidências: `docs/CONTINUATION_20260828.md`.

Fase 1 excluída; 2/3 adiadas. F4 implementada e validada (sino, gráficos semanais, saúde composta,
ausências/avaliações). F5 com lacunas conhecidas corrigidas (metas financeiras e notificações/
revisões de carreira); não certifica o prompt mestre integral. F6 analisada, sem implementação
avançada: `docs/adr/013-advanced-charts-heatmap-feasibility.md`.

Validação: 698 pytest da suíte ampla + 12 regressões finais de carreira; 236 Vitest/55 arquivos;
lint/typecheck/build, E2E Chromium desktop/mobile, Ruff, compileall, secret scan e startup sintético
v57 passaram. Revisão independente sem bloqueador. Os dois builds não versionados foram preservados.

**Próximo limite:** revisão/commit local e autorização específica antes de promover/publicar v57.
Rollout deve considerar rebind de boletins antigos, backup/restauração e bloqueio de progressão
após correção/reversão. Não reabrir fases 1/2/3 nem declarar todas as 65 seções concluídas.

## Checkpoint anterior — visual administrativo publicado — 2026-08-28

- O dashboard `/dashboard` agora abre com um quadro operacional factual (snapshot, efetivo,
  patrulhas e pendências); `/inbox` ganhou resumo de triagem e sinalização do recorte. A fila
  `/recruitment` já tinha sido reformulada no corte anterior.
- Commits `d4790c3` e `0fe6752` foram publicados em `Desenvolvimento` e promovidos a `main`.
- Deployment Vercel `https://web-lsukow54x-eopaivas-projects.vercel.app` está `READY`, com alias
  `https://choquebgr.online`; build remoto e rotas principais passaram.
- Testes específicos: dashboard 9/9, Inbox 2/2; typecheck e build remoto verdes. O build local
  continua limitado pelo reparse point do OneDrive em `.next`, sem falha de compilação.

**Próxima ação exata:** auditar e atualizar visualmente Efetivo/Readiness mantendo os DTOs atuais;
não tocar no backend ou em dados até existir necessidade contratual.

> Checkpoint operacional atual. O código e o estado real do repositório prevalecem.
> Estado estrutural permanente: `PROJECT_STATE.md`.

## Rollout parcial confirmado — 2026-08-28

- `Desenvolvimento` está sincronizada no remoto em `27fda74`.
- Vercel publicou `dpl_3Pv16oP29uEUQERPPk8P5iYdmcvL` como `READY` e atualizou o alias
  `https://choquebgr.online`; `/status`, `/recrutamento` e `/login` responderam 200.
- Discloud foi autenticado e publicado após backup oficial; o container está `Online`, com
  `CHECK_OK`, `migration=56`, Gateway conectado e `/health` 200. O startup ainda registra a
  recusa segura do cargo `COMANDO • ROCAM` por permissões globais indevidas; remover essas
  permissões no Discord e reiniciar encerra a pendência de provisão.

## 0. Checkpoint mais recente — P8 backlog local e gates de rollout

### P8 — backlog implementado localmente em 2026-08-28

O backlog de atividade, ranking, ADVs, saída de membros e convites foi implementado no branch
`Desenvolvimento`. A migration 56 é aditiva; o ranking tem paginação/busca/posição global; atividade
registra call, ponto, mensagem, interação e relevância com classificação configurável; ADVs exibem
nick/menção/ID, sincronizam cargos 1/2/3 sem bloquear a gravação e mantêm mensagens individuais
atualizáveis; saídas geram ledger/auditoria sem apagar cadastro; dashboard e landing exibem convites
configuráveis. **667 pytest**, **222 Vitest/52 arquivos**, typecheck, build, ESLint em `src`, Ruff,
compileall e diff check passaram. Não houve deploy, migration oficial, restart, push ou segredo.
OAuth/Discord real, acessibilidade humana e autorização de publicação permanecem pendentes.

**Branch operacional:** `Desenvolvimento`. P7 local está validada e o checklist de rollout está
registrado; sem push, merge, deploy, migration oficial, restart ou acesso a segredos/produção.

**Entregue no corte anterior:** `/v1/tickets` fornece fila filtrável e `/v1/tickets/{id}` fornece dossiê read-only
com whitelist de formulário, sala, participantes ativos, transcript metadata, timeline e protocolo
de transferência. Discord IDs chegam como texto; payloads/JSON internos não chegam ao dashboard,
Inbox ou dossiê. Ações de sala continuam no controle privado Discord, agora com `expected_version`
transacional em claim, release, prioridade, participantes, decisão, encerramento e reabertura.
Reabertura de ticket aprovado foi bloqueada. Falha parcial de arquivamento ganha retry no restart;
transcript só publica em canal registrado dentro da categoria privada de arquivo.

**P4.5 entregue:** `/v1/inbox` agora tem tipo, limite, `has_more` e envelope estável; IDs Discord
chegam como texto, JSON interno fica fora do DTO e a fila encaminha tickets, transferências,
recrutamento e cursos aos módulos corretos. Ticket não aceita mais decisão duplicada pela Inbox;
decisão continua no controle privado Discord ou no dossiê especializado.

**P4.6 entregue:** ADV possui ações Web próprias para cumprir/revogar, com `expected_version`,
RBAC, confirmação, auditoria e `PANEL_REFRESH` transacional no outbox. Cursos expõem somente
inscrições pendentes a quem tem `training.manage` e aceitam decisão aprovar/recusar com token
estável, concorrência atômica, auditoria e contrato sem `eligibility_json`. O worker Discord agora
processa a atualização do painel disciplinar; nenhum progresso individual foi inferido da ocupação.

**P4.7 entregue:** filas Discord de Revisões da Portaria, cadastros legados, solicitações e
inscrições de cursos usam janelas de 25 itens, navegação anterior/próxima e pesquisa allowlisted
por nick/Discord (curso também por nome). Serviços aplicam `limit`/`offset` bounded, sem carregar
coleções inteiras; RBAC existente permanece nas operações. Nenhuma migration, endpoint novo, deploy
ou segredo foi adicionado.

**P4.8 entregue:** controles administrativos Web da Portaria e Configurações receberam nomes
acessíveis explícitos para teclado/leitor de tela, inclusive decisões em tabelas e valores de
registry. A consulta de recrutas ganhou teto server-side de 100 registros, preservando o DTO e a
leitura factual; nenhum dado novo foi inferido.

**P5.1 entregue:** `/v1/reports` agora retorna `generated_at`, fuso persistido e origem
`canonical.activity` junto dos agregados diário/semanal/mensal e pontos existentes. Relatórios Web
exibem essa proveniência antes das métricas, sem gráfico ou dimensão inventada; contrato legado foi
preservado. Testes cobrem metadados, períodos e autorização existente.

**P5.2 entregue:** Relatórios distinguem snapshot vazio e válido de snapshot parcial, preservando
`progress` 2D acessível somente sobre os agregados canônicos. Falha de carregamento agora tem
boundary explícito com retry e retorno ao Centro de Comando; períodos/pontos ausentes são tratados
como contrato parcial sem quebrar a tela. Nenhuma série, gráfico, heatmap ou exportação foi
inventada.

**P5.3 entregue:** o serviço de atividade agrega até oito semanas encerradas a partir de
`weekly_activity_snapshots`, com limite server-side 1–12, janela, totais, contagem de membros e
status preservados. `/v1/reports` entrega o histórico; Web mostra barras 2D acessíveis, datas e
legenda factual. Fixture autenticada e baselines Chromium cobrem desktop/mobile. Sem série,
comparação ou tendência inferida fora dos fechamentos canônicos.

**P5.4 entregue:** o recorte semanal aceita somente janelas bounded 4/8/12 no Web e 1–12 na API.
`/api/reports/export` gera CSV autenticado pelo BFF, somente com colunas allowlisted dos snapshots
canônicos, origem/fuso/snapshot e proteção contra fórmula CSV. Download E2E validado.

**P6 entregue:** ADR `docs/adr/012-neural-core-qg3d-data-boundary.md` registra que não existe
contrato canônico de grafo, dimensão espacial ou finalidade aprovada para Neural Core/QG 3D.
Nenhuma superfície avançada ou placeholder entrou em produção; fallback 2D, feature flag,
reduced motion e orçamento medido permanecem critérios obrigatórios para futuro corte.

**P7 local entregue:** a suíte completa foi revalidada sobre o HEAD com **664 pytest** e **221
Vitest em 52 arquivos**, além de typecheck, build, lint com os dois builds temporários excluídos,
Ruff, compileall, `SECRET_SCAN_OK` e `git diff --check`. O E2E Chromium autenticado confirmou o
download CSV bounded de Relatórios e as baselines mobile/desktop foram inspecionadas. A auditoria de
dependências `npm audit --omit=dev --audit-level=high` encontrou **0 vulnerabilidades**; o
`web/package-lock.json` versionado permaneceu sem alterações. Firefox segue bloqueado por
`spawn UNKNOWN`/SideBySide externo do Windows.

**Aceite humano registrado:** em 28/08/2026, o proprietário verificou a página pública de
Recrutamento no ambiente local e confirmou que o fluxo visual apresentado está correto. Isso não
substitui o smoke de OAuth real, pois o ambiente local permaneceu sem credenciais Discord.

**Gates:** **664 pytest completos**, **221 Vitest/52 arquivos**, typecheck, build, lint (com builds
temporários excluídos), Ruff,
compileall, `SECRET_SCAN_OK` e `git diff --check` verdes. E2E desktop Chromium: **14/14 aprovados**
(incluindo as baselines novas de Disciplina e Cursos). A matriz completa mantém Firefox bloqueado
por `spawn UNKNOWN` do binário SideBySide do Windows; esse bloqueio é externo. Avisos de
depreciação existentes permanecem.
Builds preexistentes `web/.next-e2e/` e `web/.next-e2e-p39-final/` continuam fora do Git. Os builds
desta retomada ficaram em `.next/p43`/`.next/p43-repeat` (ignorados); configurações temporárias
restauradas.

**Próxima ação exata:** obter os gates humanos e autorização explícita de publicação. Só então
preparar eventual push para `Desenvolvimento`; `main`, deploy, restart e smoke humano continuam
separados e não autorizados.

## Histórico — P3.9 carreira e fila de oficialato

**Branch operacional:** `Desenvolvimento`. API P3.9 em `eb1884d`; confirmar o checkpoint Web/documental
com `git log -1 --oneline`. A `main` permanece protegida; não houve push, merge, deploy, migration
oficial ou acesso a segredos.

**Entregue:** a auditoria confirmou `career.manage` em `/v1/career` e `officer.review` em
`/v1/officer-applications`. A fila de oficialato já emitia snowflakes lossless; o mesmo boundary foi
aplicado à carreira, incluindo `discord_id` dos membros e `actor_id` das movimentações. O RED API
cobre o snowflake `9_007_199_254_740_993`, acima de `Number.MAX_SAFE_INTEGER`, sem arredondamento.
Nenhuma decisão humana, ação ou schema foi alterado.

**Web entregue:** carreira mostra progresso factual de horas, sem arredondar para 100% antes da
meta, aviso persistente de que horas não provam elegibilidade e timeline de movimentações. A fila
de oficialato agrupa os estados reais, incluindo aprovação condicional, devolução e cancelamento;
explicita filtros e limite 100, sem tratar o recorte como total global. Decisões continuam no dossiê.
Revisão independente fechou os achados de arredondamento, legenda e aviso oculto no mobile.

O P3.8 anterior permanece entregue: `/members/[id]` usa DTO/whitelist server-side, sem notas técnicas,
hashes, evidências ou IDs internos de atores, e o frontend organiza o dossiê em seções progressivas.

**Gates locais:** 45 testes API focados e 637 Python completos; 173 Vitest em 43 arquivos; quatro
E2E Chromium autenticados repetidos sem atualização das baselines em 390/1440; typecheck e build
verdes. ESLint passou com `npm run lint -- --ignore-pattern '.next-e2e*/**'`: a execução simples
incluía os artefatos gerados de builds isolados. As quatro novas baselines foram inspecionadas;
o total versionado chega a 38. Scanner de segredos passou excluindo somente os builds temporários;
Ruff/compileall e audit sem vulnerabilidades já passaram neste corte;
`CHECK_OK` pertence ao gate anterior, sem alteração de schema. Firefox segue bloqueado por
SideBySide do Windows e leitor de tela continua gate humano.

**Estado local:** `web/.next-e2e/` e `web/.next-e2e-p39-final/` são builds temporários não versionados;
a limpeza foi bloqueada pela ferramenta e não foi contornada. Configurações temporárias de
Next/Playwright/TypeScript foram restauradas. Não incluir esses diretórios no próximo commit.

**Próxima ação exata:** P4.1 ADV/Disciplina. Auditoria read-only localizou `/v1/discipline`, protegido
por `discipline.manage`, com ocorrências abertas e até 100 medidas da guild. Antes da UI, escrever
contrato API para RBAC/guild, payload mínimo, gravidade, expiração e IDs lossless; depois RED Web
para os dados reais. A tela atual não mostra gravidade nem expiração. Nenhuma mutação nova está
autorizada por esse corte; ações só entram após contrato próprio. Preservar os itens parciais do P3.

## 0. Checkpoint mais recente — P3.7 roster factual de Membros

**Branch operacional:** `Desenvolvimento`. **Base da branch:** `d12e5dd`. **Destino canônico:**
`EoPaiva/CHOQUE-BGR:Desenvolvimento`. A `main` é protegida e só recebe promoção depois dos gates e
de autorização explícita do proprietário. Não criar branches por tarefa.

Uma auditoria aprofundada demonstrou que a Fase 58 publicou a fundação visual, mas não concluiu a
reformulação integral pedida. O plano completo e sem omissões foi persistido em
`docs/SITE_REFORMULATION_EXECPLAN.md`. Ele inclui a jornada pública completa, primitives e
regressão visual real, todas as superfícies administrativas, Analytics factual, Neural Core e QG 3D
condicionados a dados reais e fallback 2D, além dos gates e do rollout.
O retrato detalhado item a item e o ponto de retomada estão em
`docs/SITE_REFORMULATION_HANDOFF.md`.
O procedimento operacional para continuar em outro computador está em
`docs/CROSS_MACHINE_CONTINUATION.md`.

**Concluído neste corte:** o recrutamento não aceita mais Discord ID/username autodeclarados nem
cookie guest como autoridade. O candidato usa exclusivamente a sessão OAuth Discord; o BFF emite
prova HMAC específica vinculada a guild, Discord ID e emissão da sessão; a API exige a prova nas
rotas públicas. A migration 55 separa `account_ownership_verified_at` de
`guild_membership_verified_at`, sem retroatribuir posse. Candidato externo permanece permitido e
indicação direta não afirma posse nem membership. Candidaturas ativas legadas só são reconciliadas
quando guild e Discord ID comprovado coincidem, de forma idempotente.

**Evidência local:** contrato RED em `2f0b5f5`; testes negativos de prova ausente/adulterada e
vinculada a outra conta/sessão; request assinado e replay; candidato fora da guild; upgrade real
54→55; reconciliação exata; revisão de segurança e QA independentes. Build Web, typecheck, lint,
Vitest, Ruff, compileall, auditoria de dependências e suíte Python foram executados sem acessar os
arquivos de variáveis reais. O callback OAuth humano, migration em cópia oficial e smoke continuam
externos e não autorizam produção.

**Concluído P1.1:** a landing deixou de anunciar duração e quantidade de perguntas sem fonte. Uma
etapa própria de requisitos apresenta nome, idade mínima e encerramento da campanha, identidade
OAuth, dados necessários e a regra factual de que presença na guild não é obrigatória. O campo de
idade usa o mínimo canônico da campanha. O estado indisponível não inventa valores. Contrato RED em
`fb3ff10`; Vitest, typecheck, lint, build e E2E Chromium em 1440/390 passaram sem overflow.

**Concluído P1.2:** landing, avaliação e acompanhamento agora usam a jornada factual
`Identificação → Requisitos → Avaliação → Revisão → Envio`. O backend devolve total e quantidade
realmente concluída inclusive ao terminar a avaliação; o percentual não conta a questão atual antes
da confirmação. A avaliação exibe posição, total e percentual em todos os estados, e o stepper usa
`aria-current="step"` com composição compacta no mobile. Contrato RED em `0a5ecbb`; 75 testes
Python afetados, 109 testes Web, build, typecheck, lint, Ruff, compileall, auditoria e quatro E2E
desktop/mobile passaram.

**Concluído P1.3:** o candidato recebe um controle explícito de “Questão anterior” e uma explicação
do estado definida pelo backend. A API só reabre a resposta imediatamente anterior quando o
snapshot imutável permite `allow_back`, não há outra questão ativa e o prazo original ainda é
válido. A reabertura rotaciona o token, restaura a resposta como rascunho, preserva
`started_at`/`expires_at`, reduz o progresso factual e registra `QUESTION_REOPENED` no histórico;
questões bloqueadas, expiradas ou encerradas pelo tempo permanecem imutáveis. Contrato RED em
`6d8e833` e GREEN em `580777b`; 79 testes Python afetados, 111 testes Web, build, typecheck, lint,
Ruff, compileall, `SECRET_SCAN_OK`, auditoria sem vulnerabilidades e quatro E2E desktop/mobile
passaram. Não houve deploy, migration, restart, merge ou alteração em `main`.

**Concluído P1.4:** o rodapé da questão distingue `Alteração pendente`, `Salvando`, `Salvo` e
`Erro ao salvar`; falhas preservam o rascunho local e oferecem retry explícito. Alterações sujas são
persistidas imediatamente ao desfocar a janela ou ocultar a página, enquanto o debounce de três
segundos permanece. Uma alteração feita durante requisição em voo é enfileirada e salva em seguida;
o avanço aguarda o autosave, e beforeunload/navegação por link só alertam enquanto o valor atual
diverge do último rascunho confirmado pelo servidor. Contrato RED em `b083ae2` e GREEN em `32683a5`;
116 testes Web, lint, typecheck, build, auditoria sem vulnerabilidades, `SECRET_SCAN_OK` e quatro E2E
desktop/mobile passaram. Não houve alteração de backend/schema nem qualquer ação em produção.

**Concluído P1.5:** a conclusão da avaliação não envia mais a candidatura. A API privada entrega
uma revisão read-only pertencente ao candidato autenticado, com identificação, requisitos factuais
e todas as respostas finais, sem expor snapshot, token, integridade ou campos administrativos. A
única correção oferecida reutiliza a regra canônica de retorno à resposta imediatamente anterior;
questões bloqueadas continuam imutáveis. **Concluído P1.6:** o envio irreversível foi isolado em
uma segunda rota, com resumo factual, retorno à revisão, aceite explícito e versão esperada para
impedir submissão concorrente. Contrato RED em `8e6b04d` e GREEN em `bfb95cf`; 81 testes Python
afetados, 627 testes Python completos, 120 testes Web, lint, typecheck, build, Ruff, compileall,
`main.py --check`, `SECRET_SCAN_OK`, auditoria sem vulnerabilidades e quatro E2E desktop/mobile
passaram. Não houve deploy, migration, restart, merge, leitura de segredos ou alteração em `main`.

**Concluído P1.7:** após a confirmação separada, o candidato é encaminhado a uma rota de sucesso
que consulta novamente o backend. Um recibo privado e mínimo só existe quando a candidatura
pertencente à identidade autenticada está canonicamente em `SUBMITTED` e possui `submitted_at`;
tentativas antes do envio recebem conflito e outra identidade recebe 404. A tela mostra protocolo,
candidato, horário em São Paulo, análise humana como próxima etapa e CTAs para acompanhamento e
portal, sem botão de reenvio. Contrato RED em `28182a8` e GREEN em `1e48e83`; 83 testes Python
afetados, 121 testes Web, lint, typecheck, build, Ruff, compileall, `main.py --check`,
`SECRET_SCAN_OK`, auditoria sem vulnerabilidades e quatro E2E desktop/mobile passaram.

**Concluído P1.8:** `/minha-candidatura` agora inicia OAuth com retorno interno validado para a
própria página, orientando o candidato a usar a mesma conta Discord em qualquer dispositivo. Uma
nova sessão, com novo `sessionIssuedAt` e nova prova HMAC, recupera a candidatura pelo Discord ID
canônico; outra conta recebe `null`. Não existe formulário ou endpoint público de busca por
protocolo, e destinos externos de retorno são rejeitados. Contrato RED em `98e4813` e GREEN em
`bad909d`; 630 testes Python, 124 testes Web, lint, typecheck, build, Ruff, compileall,
`main.py --check`, `SECRET_SCAN_OK`, auditoria sem vulnerabilidades e quatro E2E desktop/mobile
passaram. Não houve deploy, migration, restart, merge, leitura de segredos ou alteração em `main`.

**Concluído P1.9:** o segmento público de recrutamento e o acompanhamento privado receberam
boundaries `error.tsx` sanitizados conforme Next.js 16, com `retry()`, retorno seguro ao portal e
garantia textual de que nenhuma resposta foi alterada. Mensagem ou digest internos não são
renderizados. Landing, avaliação, revisão, confirmação, sucesso e acompanhamento possuem seis
skeletons semânticos e visualmente específicos, anunciados por `role=status`, com formas decorativas
fora da árvore acessível e reduced motion preservado. Contrato RED em `4b7bf33` e GREEN em
`c454332`; 139 testes Web, lint, typecheck, build, auditoria sem vulnerabilidades,
`SECRET_SCAN_OK` e quatro E2E desktop/mobile passaram. Não houve alteração de backend/schema nem
ação em produção.

**Concluído P1.10 automatizado:** `/recrutamento` e `/minha-candidatura` agora possuem um gate E2E
reproduzível nas larguras 320, 390, 768, 1024, 1440 e 1920 px. A suíte verifica ausência de
overflow horizontal, `lang=pt-BR`, `main` único, título principal e nome acessível de todos os
controles visíveis. Em 320 px, percorre por teclado todos os links/botões e exige foco visível e
dentro do viewport. Também confirma que `prefers-reduced-motion` reduz animações e transições. O
viewport 1152x720 simula os CSS pixels disponíveis num display 1440x900 a 125%; zoom real e leitor
de tela continuam gates humanos externos. Commit de teste `5335a4d`; 4 E2E, 139 Vitest, ESLint,
typecheck, build, auditoria sem vulnerabilidades e `SECRET_SCAN_OK` passaram. Não houve alteração
funcional, backend/schema ou ação em produção.

**Concluído P2.1:** `docs/SITE_REFORMULATION_MAP.md` inventaria as 45 rotas `page.tsx` sem tratar
redirects como telas, organiza as superfícies por fase e pergunta operacional e define seis
wireframes canônicos. O documento registra as fronteiras atuais de shell, páginas, Server Actions,
API e componentes, além de critérios objetivos para `FilterBar`, `Timeline`, `DecisionPanel`,
feedback, tooltip e gráficos sem abstrações especulativas. A estratégia mobile, a migração por
cortes, o uso obrigatório de `toHaveScreenshot` e o checklist de contrato, semântica,
responsividade e entrega também ficaram persistidos. Uma verificação derivada da árvore confirmou
`PAGE_ROUTES=45` e `UNMAPPED=0`. Este corte é documental e não toca runtime ou produção.

**Concluído P2.2:** a captura avulsa foi substituída por `toHaveScreenshot` para login, acesso
negado, status e landing de recrutamento em 390, 768, 1440 e 1920 px. Os 16 PNGs versionados usam
CSS pixels, fontes carregadas, animações desabilitadas e comparação integral; somente o texto do
relógio de `/status` é mascarado. O contrato RED `43cea89` falhou pelos 16 baselines ausentes; o
GREEN `dff4217` versionou referências inspecionadas e uma segunda execução sem update passou 4/4.
Gates: 139 Vitest, ESLint, typecheck, build, audit sem vulnerabilidades, `SECRET_SCAN_OK` e 16 E2E
Chromium aprovados, com quatro duplicações visuais ignoradas no projeto mobile. O Firefox 153 do
Playwright foi instalado e reinstalado com `--force`, mas o loader do Windows falha antes da página
com SideBySide ID 33 (`mozglue`, versão 1.0.0.0); portanto Firefox permanece gate ambiental
pendente, não resultado aprovado. Nenhum runtime, schema ou produção foi alterado.

**Concluído P2.3:** o Playwright agora inicia uma API fixture somente local em `127.0.0.1`,
fail-closed e read-only, que valida HMAC, ator, guild e timestamp antes de responder com dados
determinísticos. Os testes geram um JWT criptografado pelo próprio `next-auth/jwt`, usam o cookie
Auth.js real e atravessam o BFF normal; não há flag ou bypass em `web/src`, e o cenário é ignorado
quando `PLAYWRIGHT_BASE_URL` aponta para ambiente externo. Chamadas diretas sem assinatura recebem
403. O probe do runner foi isolado em `/__fixture/health` para não falsificar a página pública de
status. Os contratos RED são `a0afa12` e `b7d3376`; o harness GREEN é `9d77ccf`, as seis baselines
administrativas inspecionadas estão em `b56e0a7` e o isolamento do probe em `f9ecf42`. Dashboard,
fila de recrutamento e dossiê possuem referências sem máscaras em 390 e 1440 px. Gates: 139 Vitest,
ESLint, typecheck, build, auditoria sem vulnerabilidades, `SECRET_SCAN_OK` e matriz Chromium com 20
aprovações e oito skips visuais intencionais no projeto mobile. Firefox continua bloqueado pelo
SideBySide ID 33 deste Windows. Nenhum segredo, backend/schema, deploy, restart, migration, merge ou
produção foi tocado.

**Concluído P2.4.1:** a primeira primitive comprovada, `FilterBar`, extrai somente a moldura GET,
o nome acessível e o botão de envio compartilhados por `/recruitment` e
`/officer-candidacies`. Cada página continua dona do parsing, fetch, labels, campos, opções e nomes
de query; não houve migração mecânica de outros formulários. O recrutamento ganhou nome acessível
para o formulário, e oficialato preservou seu contrato. RED `dce0ad0`; GREEN `4a922f1`. Gates: 141
Vitest, ESLint, typecheck, build, audit sem vulnerabilidades, `SECRET_SCAN_OK`, quatro baselines
autenticadas estáveis e matriz Chromium com 20 aprovações/oito skips visuais intencionais. Nenhum
backend/schema, deploy, restart, migration, merge, segredo, `main` ou produção foi tocado.

**Concluído P2.4.2:** candidatura pública e dossiê administrativo de recrutamento agora usam a
primitive semântica `Timeline`, com lista nomeada, horário legível e `dateTime` de máquina, marcador
decorativo e vazio anunciado. A página pública continua renderizando somente `public_message`; o
tipo administrativo do evento permanece restrito ao dossiê. O histórico de membros foi auditado e
deliberadamente excluído porque sua composição de carreira possui motivo/detalhe e eixo visual
próprios. RED `6d0bfc1`; GREEN `a8a5859`. O teste de foco foi estabilizado em `0b6099f` para aguardar
o término do loading assíncrono. Gates: 145 Vitest, ESLint, typecheck, build, audit sem
vulnerabilidades, `SECRET_SCAN_OK`, quatro baselines autenticadas estáveis e matriz Chromium com 20
aprovações/oito skips visuais intencionais. Nenhum backend/schema, deploy, restart, migration,
merge, segredo, `main` ou produção foi tocado.

**Concluído P2.4.3 sem extração:** recrutamento, oficialato e inbox não compartilham um
`DecisionPanel` seguro. Recrutamento exige versão otimista, feedback assíncrono e mensagem pública;
oficialato admite decisão condicional; inbox não exige versão/confirmação e varia por tipo. Os fluxos
permanecem separados para não apagar garantias de domínio.

**Concluído P2.4.4:** `DomainCard` compartilha somente código, status, título e slots semânticos entre
catálogo de cursos e prévia administrativa de questões. Requisitos do curso, grupo, descrição e
rodapé da questão continuam nos consumidores; fila operacional e requisitos públicos foram
excluídos por não serem cards equivalentes. RED `02a6ecd`; GREEN `f9d6294`.

**Concluído P2.4.5:** `FormFeedback` remove a duplicação entre assumir e decidir candidatura,
preservando mensagem, referência operacional, `role=alert/status` e região viva, agora atômica. As
Server Actions, versão, campos e loading continuam nos formulários. RED `e5a1bab`; GREEN `b1882e1`.
Tooltip e toast não foram criados porque não existe consumidor que os justifique; o único botão
icon-only já possui nome acessível explícito. `ChartFrame` permanece condicionado aos DTOs e ao
orçamento do P5. Gates consolidados: 149 Vitest, ESLint, typecheck, build, audit sem
vulnerabilidades, `SECRET_SCAN_OK` e matriz Chromium com 20 aprovações/oito skips visuais
intencionais. Nenhum backend/schema, deploy, restart, migration, merge, segredo, `main` ou produção
foi tocado.

**Concluído P3.1:** o dashboard passa a renderizar até seis eventos factuais de `changes.events`
como “Atividade recente”, somente quando o backend concede `view_changes`. Cada item exibe apenas
tipo, domínio, referência e horário semântico; `payload_json` e demais evidências internas não são
renderizados. O link encaminha ao histórico completo canônico. RED `bf95e5e`; GREEN `0da3e07`.
A fixture HMAC ganhou três eventos determinísticos, e somente as duas baselines do dashboard em
390/1440 foram atualizadas após inspeção; repetição sem update passou. Gates: 150 Vitest, ESLint,
typecheck, build, audit sem vulnerabilidades, `SECRET_SCAN_OK` e matriz Chromium com 20
aprovações/oito skips visuais intencionais. Uma corrida pré-existente do teste de autosave apareceu
sob execução paralela, mas o teste isolado e a suíte Web exclusiva passaram sem mudança. Nenhum
backend/schema, deploy, restart, migration, merge, segredo, `main` ou produção foi tocado.

**Concluído P3.2:** `/v1/dashboard` agora expõe `view_readiness` e `view_patrols` a partir das
permissões exatas `operations.view` e `patrol.view.all`, mantendo `view_inbox`, `view_changes` e a
compatibilidade de `view_all_operations`. O teste Python prova os perfis completo, reduzido e uma
concessão isolada somente de patrulhas. A página renderiza navegação rápida para prontidão,
patrulhas, inbox e mudanças apenas sob a capacidade da própria rota; o link interno de patrulhas
também deixou de vazar para perfis sem autorização. RED backend `6eb3846`, GREEN backend `9a00be3`;
RED Web `61ad650`, GREEN Web `b7ca051`; baselines/grade móvel `c536765`. Gates: 631 pytest, Ruff,
compileall, `CHECK_OK`, 152 Vitest, ESLint, typecheck, build, audit sem vulnerabilidades,
`SECRET_SCAN_OK`, quatro visuais autenticados repetidos sem update e matriz Chromium com 20
aprovações/oito skips intencionais. Nenhum deploy, restart, migration, merge, segredo, `main` ou
produção foi tocado.

**Concluído P3.3:** `/v1/readiness` agora inclui `generated_at` e o resumo `weekly` já produzido pelo
serviço de atividade. `ActivityService.weekly_report` aceita reutilizar o mesmo dashboard e período
dos militares, evitando repetir o cálculo por membro e mantendo os limites temporais idênticos.
A página mostra horário do snapshot, intervalo, quatro contagens semanais e somente alertas
`NEAR`/`NOT_MET`; `FULFILLED` e `EXEMPT` permanecem no resumo/tabela, sem falsa alegação de
tendência. Readiness entrou na fixture HMAC e ganhou baselines 390/1440 inspecionadas. RED backend
`019af5a`, GREEN `bc24b50`; RED Web `bcf9017`, GREEN `469d20f`. Gates: 632 pytest, Ruff,
compileall, `CHECK_OK`, 153 Vitest, ESLint, typecheck, build, audit sem vulnerabilidades,
`SECRET_SCAN_OK`, oito superfícies autenticadas estáveis e matriz Chromium com 20 aprovações/oito
skips intencionais. Nenhum deploy, restart, migration, merge, segredo, `main` ou produção foi tocado.

**Concluído P3.4:** `/changes` aceita somente os períodos 1/7/30 vindos de `searchParams`, encaminha
o valor canônico para `/v1/changes` e recua com segurança para sete dias diante de qualquer valor
ou formato não suportado. A tabela fixa foi substituída por `FilterBar` e `Timeline` factual com
horário semântico, evento, domínio e referência; `payload_json` permanece fora da árvore React. O
contrato direto confirmou que a API já aceitava 30 e rejeitava 90 com 422, portanto o backend não
recebeu mudança funcional. Teste de contrato `614f12d`, RED Web `299f52b`, GREEN `43b614e` e visuais
`1126d22`. Changes entrou na fixture HMAC read-only e ganhou baselines 390/1440 inspecionadas e
repetidas sem update. Gates: 633 pytest, Ruff, compileall, `CHECK_OK`, 153 Vitest, ESLint, typecheck,
build, audit sem vulnerabilidades, `SECRET_SCAN_OK`, 26 baselines e matriz Chromium com 20
aprovações/oito skips intencionais. Nenhum deploy, restart, migration, merge, segredo, `main` ou
produção foi tocado.

**Concluído P3.5:** `/audit` aceita no Web somente os limites 50/100/150/250 vindos de
`searchParams`, encaminha o valor canônico à API e recua com segurança para 150 diante de qualquer
valor ou formato não suportado. A tabela fixa foi substituída por `FilterBar` e `Timeline` factual;
cada evento preserva ação, responsável, alvo, motivo, entrega e correlação, com horário semântico,
enquanto `before_json` e `after_json` permanecem fora da árvore React. O contrato direto confirmou
que a API já aceitava 250, rejeitava 251 com 422 e exigia `decisions.view` para consultar auditoria,
portanto backend e schema não receberam mudança funcional. Contrato `c3b9b8a`, RED Web
`5ccdf93`, RED da primitive `08c7128` e GREEN `32c296d`. A inspeção visual revelou que a rota ativa
ficava encoberta no menu lateral; RED `6dfbca1` e GREEN `dead313` mantêm o link ativo visível sem
alterar RBAC. O commit visual `3a3cd7f` inclui Audit na fixture HMAC read-only, prova a ausência dos
JSONs internos e adiciona baselines 390/1440 inspecionadas e repetidas sem update. Gates: 634
pytest, Ruff, compileall, `CHECK_OK`, 156 Vitest, ESLint, typecheck, build, audit sem
vulnerabilidades, `SECRET_SCAN_OK`, 28 baselines e matriz Chromium com 20 aprovações/oito skips
intencionais. Nenhum deploy, restart, migration, merge, segredo, `main` ou produção foi tocado.

**Concluído P3.6:** o contrato `49dbefe` comprova que o militar autenticado pode consultar o próprio
`/v1/members/{discord_id}` sem `dossier.view`, enquanto outra identidade continua recebendo 403. O
Web obtém o Discord ID exclusivamente do contexto autenticado e `2127fac` compõe `/profile` com
identidade, funções/acesso, horas válidas, patrulhas, tempo na patente, situação, qualificações,
histórico funcional e disciplinar já autorizados pelo DTO existente. A tela permanece somente
leitura, sem ação administrativa, endpoint, schema ou avatar inventado. RED Web `91ec901`; contrato
visual `5ad305e`; correção responsiva da timeline `7b51445`; duas baselines 390/1440 inspecionadas e
repetidas sem update em `0fa92ad`. Gates: 635 pytest, Ruff, compileall, `CHECK_OK`, 157 Vitest,
ESLint, typecheck, build, audit sem vulnerabilidades, `SECRET_SCAN_OK`, 30 baselines e matriz
Chromium com 20 aprovações/oito skips intencionais. A revisão de segurança do diff
`736526a..0fa92ad` (`ceb88887-4626-4398-b36f-ca5cec43b257`) terminou com cobertura completa e
nenhum achado. Nenhum deploy, restart, migration, merge, segredo, `main` ou produção foi tocado.

**Concluído P3.7:** o contrato `4706570` comprova que `/v1/members` exige `member.view`, preserva o
escopo da guild, aceita busca por nick e `member_status=ACTIVE`, limita a consulta a 250 e rejeita
251 com 422. A API e o schema já estavam corretos e não receberam mudança funcional. O RED Web
`952eac2` exige filtros seguros, fallback canônico, hierarquia semântica e campos factuais; o GREEN
`9489224` entrega busca, filtro pelos seis estados suportados, agrupamento por nível/patente,
funções, situação, atividade e navegação para `/members/[id]`, sem mutação ou dado inventado. O
contrato visual `980cfcc` e `feb72fb` incluem Membros na fixture HMAC local read-only e adicionam
duas baselines 390/1440 inspecionadas e repetidas sem update. Gates: 636 pytest, Ruff, compileall,
`CHECK_OK`, 159 Vitest, ESLint, typecheck, build, audit sem vulnerabilidades, `SECRET_SCAN_OK`, 32
baselines e matriz Chromium com 20 aprovações/oito skips intencionais. A revisão de segurança do
diff `e08dd5c..feb72fb` (`289f7284-dea5-46c5-a7c8-29e8333f2326`) terminou com cobertura completa de
sete superfícies e nenhum achado. Nenhum deploy, restart, migration, merge, segredo, `main` ou
produção foi tocado.

**Regra de troca de máquina:** às 08:35 ou antes de sair, fechar em ponto seguro, testar, atualizar
`PROJECT_HANDOFF.md`, `PROJECT_STATE.md`, este handoff e o ExecPlan, commitar e enviar somente
blocos íntegros para `Desenvolvimento`. O mesmo vale quando restarem aproximadamente 10% da janela
de contexto; se o runtime não expuser a porcentagem, antecipar o checkpoint por sinais
conservadores. Código parcial não vai para `main` nem para produção; qualquer checkpoint necessário
permanece em `Desenvolvimento`, com retomada exata documentada.

**Próxima ação exata:** executar P3.8 em `/members/[id]`: auditar primeiro o contrato real do
dossiê, seu RBAC e os campos opcionais antes de escrever REDs. Reorganizar somente os dados factuais
existentes em seções progressivas/recolhíveis, preservando identidade, histórico, cursos,
disciplina e elegibilidade; avatar só poderá existir quando houver campo autorizado no DTO. Firefox
e leitor de tela permanecem gates externos.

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

**Branch deste checkpoint histórico:** `codex/phase-b-transfers`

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
