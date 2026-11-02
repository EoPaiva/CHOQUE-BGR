# PROJECT_STATE.md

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

> Correção02/11/2026: nome duplicado na condecoração removido. Anúncios agora
> mencionam Membro CHOQUE e recebem reação clapping/👏. Cartão200h corrigido e
> aviso único com cargo+link enviado, conferidos via REST.35 testes e revisão PASS.
> Online/API200/schema101;241 arquivos preservados. Evidência atual no topo de
> `docs/ACTIVITY_MILESTONES_1000H_EXECPLAN.md`; ciclo local/main/site separados.

> 02/11/2026: medalhas cumulativas200..1000h publicadas no ActivityCommands.
> Nove cargos reais criados sem permissões; um elegível200h recebeu o cargo e
> anúncio, receipt DELIVERED. Nenhum elegível300h+.100h preservado; fila2s e
> concessão futura automática. Online/API200/schema101;241 outros arquivos iguais.
> Evidência: `docs/ACTIVITY_MILESTONES_1000H_EXECPLAN.md`. Ciclo de horas local
> continua separado e não foi publicado; main/site/backlog não promovidos.

> Checkpoint 31/10/2026: recusa corrigida no fluxo **Solicitar TAG DC Orgs**.
> O ajuste de 26/10 atingira a Central de Tags MTA, não este fluxo. Orgs agora tem
> recusa com motivo, autorização REST, CAS e auditoria. Delta de cinco fontes em
> produção, schema101, Online/API200/dois heartbeats novos; 16 registros preservados
> e 237 outras fontes/assets/configurações iguais. Smoke humano pendente.
> Fontes reais de Orgs antes ausentes no Git recuperadas; continuidade em
> Desenvolvimento. Main/site/backlog não promovidos. `docs/ORG_TAG_REJECTION_20261031.md`.

> Checkpoint operacional mais recente (26/10/2026): Ranking Top50 e recusa de Tags
> publicados em duas fontes, schema100 preservado e runtime Online/API200/heartbeat
> novo. Código em Desenvolvimento; main e backlog não promovidos. Evidência e
> recuperação: `docs/RANKING_TAG_RELEASE_20261026.md`. Smoke humano pendente.

> Publicação completa 05/10 preparada no PR46; main/produção ainda não alteradas.
> Gate de dependências bloqueia um alerta dev sem patch, aguardando autorização específica.
> Estado operacional e evidências atuais: SESSION_HANDOFF.md e docs/FULL_RELEASE_20261005.md.

> 05/10/2026: proprietário autorizou publicar **toda Desenvolvimento**, incluindo backlog
> e UX de Invasões, através de PR/main e produção. Exceção operacional expressa ao
> SECURITY.md concedida; não significa que suas pendências foram resolvidas.
> Publicação/validação em andamento: `docs/FULL_RELEASE_20261005.md`.

> Corte local pronto de 01/10/2026: simplificação Invasões, fotos CDD/Jacaré e canais separados.
> Proprietário decidiu **deixar pronto em Desenvolvimento**, sem nova publicação/mutação remota.
> Agenda excluída; CoringasCDD50 confirmado. Plano: docs/INVASIONS_UX_CHANNELS_CONTINUATION.md.
> Validação fresca: 104 passed/1 skipped; Ruff/format/compileall aprovados. Ainda sem commit/push.

> Invasões/CERBERUS publicados em 30/09/2026 (01/10 UTC): PR #45 / main `262d4bc`,
> delta de 15 arquivos preservando drift, banco98 integrity=ok/fk=0, bot Online/API HTTP200.
> Central restrita publicada com 5 botões persistentes; CI: 1.170 testes backend, 192 Web,
> CodeQL e auditorias aprovados. Site preservado na base já publicada `2d71185f` com somente
> dependências corrigidas (Next16.3.8, npm audit zero). Backlog histórico excluído.
> Evidência/recuperação e parâmetros operacionais pendentes: `SESSION_HANDOFF.md`.

> Checkpoint operacional de 30/09/2026: entrada/saída e CHOQUE Security em produção, PR #44 / main `60d3511`, banco94 íntegro, API/bot operacionais. Detalhes atuais em `docs/CHOQUE_SECURITY_ENTRY_EXIT_EXECPLAN.md`. Runtime contém drift anterior não versionado; não substituir por pacote completo. Os cortes históricos de Desenvolvimento não foram promovidos junto.

> Memória estrutural permanente do CHOQUE BGR.
> Para estado operacional, branch, testes e próxima ação, use `SESSION_HANDOFF.md`.
> Em qualquer divergência, o código e o estado real do repositório prevalecem.

## 1. Identidade do projeto

**Nome:** CHOQUE BGR — Sistema de Gestão

**Objetivo principal:** operar cadastro, identidade funcional, ponto, solicitações, carreira,
disciplina, treinamentos, recrutamento, tickets, unidades e administração de uma organização no
Discord, com Centro de Comando Web sobre as mesmas regras de domínio.

**Resultado esperado:** membros usam painéis, botões, seletores e formulários; decisões sensíveis
continuam humanas; toda mutação relevante é autorizada no backend, persistida com auditoria e
sincronizada com o Discord de forma recuperável.

**Status geral:** sistema amplo já operado em produção, com evolução incremental. Produção foi
confirmada na migration 90 em 2026-09-14; novos cortes continuam exclusivamente na branch
`Desenvolvimento` até promoção explicitamente autorizada para `main`.

## 2. Stack

### Backend e bot

- Python 3.12.
- `discord.py` para Gateway, componentes persistentes e integração com a guild.
- FastAPI/Uvicorn em `command_center/` para a API do Centro de Comando.
- Serviços de domínio assíncronos em `choque/`; adaptadores Discord em `cogs/`.
- Configuração por variáveis de ambiente com `python-dotenv`; valores reais nunca são versionados.

### Banco de dados

- SQLite via `aiosqlite`, com WAL, foreign keys, `busy_timeout`, lock de escrita e transações
  `BEGIN IMMEDIATE`.
- Migrations versionadas e transacionais em `choque/database.py`, com backup pré-migration.
- Auditoria e outbox são persistidas no mesmo commit da ação de domínio.
- SQLite pressupõe um único escritor/uma única instância do bot.
- PostgreSQL/Supabase é direção futura documentada para um corte único, sem dual-write.

### Frontend

- Next.js 16 App Router, React 19 e TypeScript estrito em `web/`.
- Auth.js/Discord OAuth, Server Components e BFF; o navegador não acessa banco ou Discord
  diretamente.
- Tailwind CSS 4, Vitest/Testing Library e Playwright.
- Antes de alterar `web/`, ler `web/AGENTS.md` e a documentação local da versão instalada do Next.js.

### Infraestrutura documentada

- Frontend preparado para Vercel.
- Bot, worker e FastAPI documentados no runtime combinado Railway.
- Empacotamento Discloud existe, mas a publicação definitiva permanece uma etapa controlada.
- GitHub Actions executa gates de segurança e qualidade.
- O estado ao vivo desses serviços não deve ser presumido sem verificação autorizada.

## 3. Arquitetura atual

O projeto é um monólito modular. Regras vivem no núcleo Python e são compartilhadas pelos dois
adaptadores de entrada:

```text
Discord -> cogs/ -> serviços em choque/ -> SQLite + auditoria/outbox -> worker Discord

Browser -> Next.js/Auth.js/BFF -> FastAPI -> serviços em choque/ -> SQLite + outbox
```

Componentes principais:

- `ChoqueBot.setup_hook`: composição, migrations, serviços, cogs, jobs e views persistentes.
- `choque/`: configuração, segurança, RBAC, banco e domínios transacionais.
- `cogs/`: interface Discord; não é fonte de autoridade para regras ou permissões.
- `command_center/`: API autenticada, anti-replay, rate limit e revalidação server-side.
- `web/`: portal público e Centro de Comando autenticado.
- Outboxes: separam commit de domínio de efeitos no Discord e permitem retry idempotente.

## 4. Estrutura importante do repositório

```text
/
├── BOOTSTRAP_PROMPT.md       # protocolo para assumir uma sessão
├── PROJECT_STATE.md          # estado estrutural permanente
├── SESSION_HANDOFF.md        # checkpoint operacional atual
├── PROJECT_HANDOFF.md        # registro histórico acumulado anterior
├── main.py                   # execução e check local sem Gateway
├── choque/                   # núcleo e serviços de domínio
├── cogs/                     # componentes e eventos Discord
├── command_center/           # API FastAPI
├── web/                      # frontend Next.js/BFF
├── tests/                    # suíte Python
├── scripts/                  # operação, validação, backup e provisionamento
├── docs/                     # ADRs, fila, ledger, segurança e relatórios
├── deploy/                   # artefatos de implantação
├── legacy/                   # módulos antigos não carregados
└── data/                     # bancos/backups locais ignorados pelo Git
```

Fontes operacionais complementares:

- `docs/PHASE_QUEUE.md`: fila oficial e fases.
- `docs/REQUEST_LEDGER.md`: cobertura dos pedidos recebidos.
- `docs/IMPLEMENTATION_REPORT.md`: evidências de implementação.
- `SECURITY.md`: gate e restrições de segurança.
- `docs/adr/`: decisões arquiteturais aceitas.

## 5. Decisões consolidadas

### D001 — Monólito modular

Manter um processo Python com núcleo em `choque/`, Discord em `cogs/` e composição explícita. Não
criar serviços ou módulos paralelos que dupliquem identidade, RBAC, auditoria ou regras existentes.

### D002 — Fonte transacional única

SQLite é a fonte de verdade atual. A interface Web e o Discord chamam o mesmo domínio; efeitos no
Discord seguem por outbox. Uma migração futura para PostgreSQL deve ocorrer por corte único e
reversível, nunca por dual-write improvisado.

### D003 — Autorização no backend

RBAC é deny-by-default e sempre revalidado no serviço/API. Visibilidade de botão, nome de canal ou
cargo apresentado pela interface não constitui autorização.

### D004 — Decisão humana em fluxos sensíveis

Recrutamento, punições, promoções, transferências e avaliações assistidas não podem produzir decisão
administrativa automática. Análises e indicadores são apenas evidência para um responsável humano.

### D005 — Identidade por IDs estáveis

Canais, cargos, patentes, painéis e configurações são localizados por IDs/registro canônico. Nome
visual nunca é chave de negócio.

### D006 — Continuidade reproduzível

Novas sessões começam por `PROJECT_STATE.md` e `SESSION_HANDOFF.md`, validam o mínimo contra Git e
continuam da próxima ação exata. Informações permanentes ficam aqui; o delta temporário fica no
handoff.

## 6. Regras e invariantes

- Não publicar slash commands, prefix commands ou comandos de texto na guild; a operação é visual.
- Não apagar históricos; ajustes e eventos relevantes são append-only ou versionados.
- Não executar efeitos externos antes do commit transacional correspondente.
- Não rodar duas instâncias contra o mesmo SQLite.
- Não inferir permissão, patente ou identidade por texto/nome visual.
- Não reduzir patente automaticamente nem aplicar punição/desligamento por indicador.
- Não representar dados simulados como produção.
- Não remover funções existentes em reformulações visuais.
- Alterações de schema exigem migration segura, backup e teste sobre cópia antes do rollout.
- Transferência usa protocolo estável, teto por guild e duas decisões humanas: aprovação do ticket
  cria somente uma ficha pendente; aprovação cadastral posterior aplica exatamente a patente
  autorizada. Legado não recebe patente inferida.

## 7. Padrões de implementação

### Código e banco

- Reutilizar serviços canônicos antes de criar novas tabelas ou fluxos.
- Garantir idempotência, concorrência segura e recuperação após restart.
- Persistir ação, auditoria e pedido de efeito externo na mesma transação quando aplicável.
- Manter contratos públicos e consumidores sincronizados.

### Discord e UI

- Componentes persistentes precisam ser restauráveis sem duplicar mensagens.
- Respostas pessoais são ephemeral; superfícies administrativas respeitam RBAC no backend.
- UX segue `ver -> entender -> agir`, com uma hierarquia clara e sem remover capacidades.

### Testes e qualidade

- Preferir TDD para regras de domínio e regressões.
- Gates Python: Ruff, pytest, compileall e `python main.py --check`.
- Gates Web: audit, typecheck, lint, Vitest e build; E2E quando pertinente.
- Executar scanner de segredos e `git diff --check` antes de considerar um corte pronto.

### Segurança

- Segredos só em gerenciadores/arquivos locais ignorados; nunca imprimir, copiar ou versionar.
- Token Discord, cookies, chaves internas, dumps, logs e PII não entram em prompts ou artefatos.
- O token exposto historicamente continua considerado comprometido até rotação comprovada.

## 8. Sistemas e módulos

- **Identidade e efetivo:** cadastro, patentes, cargos, apelidos, sincronização, Portaria e controle
  proativo de membros com `AGUARDANDO SET` pela Central de Tags canônica.
- **Ponto e operações:** sessões de voz, segmentos, viaturas, patrulhas e PTR.
- **Solicitações, carreira e disciplina:** fluxos humanos, histórico, recuperação e boletim durável
  de desligamento com motivo público fechado pelo perfil canônico do responsável.
- **Treinamentos e cursos:** catálogo, inscrições, resultados, requisitos e qualificações.
- **Recrutamento e análise:** candidatura pública versionada sem OAuth obrigatório, ID Discord
  declarado, presença obrigatória no Discord oficial, posse anônima por cookie assinado, OAuth
  administrativo e análise automática somente consultiva. Dossiês Discord exigem
  `recruitment.read` efetivo por cargo e membro antes de enviar ou atualizar conteúdo reservado.
- **Tickets e transferências:** salas privadas, fila, protocolo, timeline e integração ao cadastro.
- **Unidades especiais:** candidaturas, vínculos e sincronização multi-servidor. O catálogo canônico
  usa `GRAER` no lugar do identificador legado `GOA` e inclui a `SPEED`; entradas persistidas e
  componentes antigos com `GOA` são normalizados para `GRAER` durante a transição.
- **Configuração, status e segurança:** painéis persistentes, módulos, auditoria e readiness.
- **Centro de Comando Web:** superfícies públicas e administrativas sobre a API canônica.
- **Módulos antigos:** Farm, Caixa, Resgate, RH e Ausência ficam em `legacy/` e não são carregados.

## 9. Integrações e dependências

- Discord Gateway/API: painéis, cargos, apelidos, canais e OAuth.
- Vercel: destino do frontend Next.js.
- Railway: runtime combinado documentado para bot/API/worker.
- Supabase/PostgreSQL: destino futuro, ainda sujeito a ensaio e corte controlado.
- Providers externos de análise: desativados por padrão e sem autoridade decisória.
- MTA: integração futura, ainda fora do runtime atual.

## 10. Restrições importantes

- Neste computador, não acessar nem alterar produção, Discord real, banco remoto, Vercel, Railway ou
  Discloud; não fazer push/merge/deploy sem nova autorização explícita do proprietário.
- O diretório `C:\Users\mateu\OneDrive\Imagens\env` contém variáveis locais e não deve ser lido,
  impresso, copiado para o projeto ou enviado ao Git.
- Antes de qualquer rollout, trabalhar na máquina principal, identificar o escritor único, gerar
  backup verificável e testar migrations numa cópia.
- Preservar alterações do usuário e evitar ações destrutivas no Git ou no banco.

## 11. Dívida técnica conhecida

- O gate de segurança permanece `FAIL` até rotação de credenciais expostas e conclusão dos controles
  operacionais listados em `SECURITY.md`.
- SQLite limita o runtime a uma instância; a migração futura para PostgreSQL ainda precisa de ensaio,
  checksum, contagem, rollback e janela de corte.
- MFA/branch protection, monitoramento externo, DAST controlado, menor privilégio no Discord e testes
  humanos de sessão ainda dependem de validação externa do proprietário.
- O registro histórico `PROJECT_HANDOFF.md` é extenso; deve permanecer como evidência, mas novas
  sessões usam estes três arquivos compactos para não reler todo o histórico.

## 12. Estado macro

### Concluído e documentado

- Núcleo modular, migrations, RBAC, auditoria, outboxes, backup e recuperação.
- Operação visual Discord e Centro de Comando Web com os principais domínios.
- Unidades Especiais até a migration 46, documentadas como publicadas.
- A migration 86 renomeou a unidade persistida `GOA` para `GRAER`, adicionou `SPEED` ao catálogo
  canônico e preservou dados, IDs de recursos e componentes persistentes legados. O corte foi
  publicado em produção em 2026-09-09 pela PR 37.
- Blocos locais ADV (migration 49), Cursos (migration 50), Transferências (migration 51) e Registro
  de Desligamentos (migration 52), sem rollout segundo o último checkpoint.

### Em desenvolvimento / validação

- Promoção de `Desenvolvimento` para `main` concluída no SHA `f3e955f` após gates verdes; a produção já
  recebeu o corte funcional equivalente.
- A fundação transversal da Fase 58 foi publicada, mas a auditoria integral dos Prompts Masters
  demonstrou que a fase permanece parcial: jornada pública, regressão visual autenticada e várias
  superfícies administrativas ainda precisam de redesign estrutural. A execução completa está em
  `docs/SITE_REFORMULATION_EXECPLAN.md`.

### Planejado

- Demais blocos do Prompt Master do ecossistema, respeitando a ordem de dependências da fila.
- Migração única e reversível de SQLite para PostgreSQL/Supabase quando operacionalmente aprovada.
- Empacotamento/publicação definitiva na Discloud somente no fim da fila autorizada.

## Regras para agentes

1. Ler `BOOTSTRAP_PROMPT.md` e executar a validação mínima descrita nele.
2. Não inventar estado de produção; diferenciar documentação histórica de verificação ao vivo.
3. Consultar código real quando um detalhe técnico for necessário.
4. Atualizar este arquivo só para mudanças duradouras de arquitetura, regra, stack ou estrutura.
5. Atualizar `SESSION_HANDOFF.md` nos checkpoints operacionais relevantes.
6. Não registrar raciocínio interno, conversa, secrets ou outputs extensos.
7. Quando a janela de contexto se aproximar de 10% restante, parar de abrir novos cortes e atualizar
   `PROJECT_STATE.md`, `PROJECT_HANDOFF.md`, `SESSION_HANDOFF.md`,
   `docs/SITE_REFORMULATION_EXECPLAN.md`, `docs/SITE_REFORMULATION_HANDOFF.md` e
   `docs/CROSS_MACHINE_CONTINUATION.md` com o estado corrente. Dos 10% aos 5% executar somente
   gates, revisão, reconciliação remota, correções do checkpoint, commit e push. Se a porcentagem não
   estiver disponível, antecipar por sinais conservadores. Enviar somente blocos íntegros e
   validados para `private/main`; o remoto público não é destino desta fila sem ordem explícita.
