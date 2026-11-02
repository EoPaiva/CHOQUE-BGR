# ExecPlan — Módulo de Invasão

**Estado:** corte operacional Invasões/CERBERUS pronto/ensaiado; PR #45 bloqueado pelo npm audit
do site em 30/09/2026. Não aplicado ao runtime. Próxima ação requer escopo autorizado para Web.

**Fonte de requisitos:** `PROMPT_COMPLETO_MODULO_INVASAO_CHOQUE.md`, fornecido pelo proprietário
em 30/09/2026. Este plano registra decisões executáveis e deve ser mantido atualizado durante toda
a entrega.

**Branch:** `Desenvolvimento`.

**Limite operacional atual:** release isolado autorizado somente Invasões/CERBERUS. Preservar
drift real e backlog fora da main; não contornar os gates. A auditoria Web exige escopo adicional.

## Resultado esperado

Entregar um módulo de organização de invasões integrado ao bot existente. O membro vê somente a
próxima ação e seus próprios dados; responsáveis e lideranças recebem superfícies progressivas. O
estado completo — candidatura, regularização, escala, reservas, sucessão, posições, check-in,
substituições, mídia, kills, ocorrências, relatório e histórico — permanece durável, auditado,
recuperável após restart e protegido por RBAC e concorrência server-side.

## Decisões fechadas pelo proprietário

- Templates iniciais: Jacaré e CDD, extensíveis e configuráveis.
- Jacaré: P1 10/60, P2 10/61, Parkour 6/62, Tronco 15/63.
- CDD: P1 10/60, P2 12/61, P3 14/62, Coringas configurável/63.
- Liderança de esquadrão: Líder, Vice-líder e 2º Vice, nessa ordem de sucessão.
- Duas reservas por esquadrão por padrão; funções especiais podem ter reservas próprias.
- Helicóptero: piloto + dois atiradores, capacidade três.
- Blindado: motorista, passageiro dianteiro, traseiro esquerdo e traseiro direito, capacidade quatro.
- Check-in: abre 30 minutos antes e fecha 10 minutos antes.
- Frequências começam em 60, são fixas no template e não colidem na mesma operação.
- Setagem no Discord de Organizações precede a candidatura; responsáveis possuem os cargos
  `1544463608535056485` ou `1146622063004635306`, sem DM duplicada quando possuem ambos.
- IA nunca inventa posições; renderer local é o fallback obrigatório e o cache só invalida por
  mudança operacional relevante.
- Decisão humana permanece final para escala, substituições, validações e overrides.

## Arquitetura verificada

- Python 3.12, discord.py 2.7.1, SQLite/aiosqlite, FastAPI e processo combinado Bot/API.
- Serviços de domínio vivem em `choque/`; adaptadores Discord em `cogs/`; `ChoqueBot.setup_hook`
  compõe os serviços e carrega cogs.
- `Database.transaction()` usa `BEGIN IMMEDIATE`, lock por conexão, nested rollback-only e callbacks
  pós-commit. Alterações concorrentes devem usar compare-and-set/versionamento dentro da transação.
- Migrations aditivas ficam em `choque/database.py`; a próxima versão disponível no checkout é 95.
- `PermissionService` é a autoridade RBAC para Discord/API/site e respeita DENY sobre wildcard.
- `SettingsService` centraliza configuração por guild; `ModuleFlagService` controla feature flags e
  manutenção com auditoria.
- `AuditService.record(..., connection=...)` permite auditoria no mesmo commit da mutação.
- Painéis persistentes usam `timeout=None`, `custom_id` estável e restauração em `cog_load`/startup.
- Não há scheduler central genérico confirmado. Workers atuais usam `tasks.loop` com estado,
  timestamps, leases e deduplicação persistidos; `CourseStartReminders` é a principal referência.
- `Database.after_commit()` é o ponto de extensão para projetar painéis/notificações somente depois
  de a mutação durável vencer. Nenhum efeito Discord deve estender a transação SQLite.
- O runtime combinado pode ter bot e API em processos separados. Locks Python servem apenas para
  reduzir trabalho; constraints, `BEGIN IMMEDIATE`, CAS e leases no banco são a autoridade.
- `TagService`/`TagCommands` já implementam solicitação, claim CAS, estados, eventos, DMs/outbox,
  retry e confirmação para setagem de tag. A integração sem duplicar esse domínio ainda está em
  análise: setagem externa da operação não deve corromper o estado funcional da tag BGR.
- `CourseManagementService.assign_substitute` e seus índices/locks são referência para reservas e
  substituições; `training_commands.py` é referência para painéis progressivos e views restauráveis.
- Dependências já incluem Pillow por `qrcode[pil]`; uso direto e contrato de armazenamento ainda
  precisam ser validados antes do renderer.

## Sistemas a reaproveitar

| Necessidade | Base existente | Regra de integração |
|---|---|---|
| Identidade do membro | `MemberService` / tabela `members` | Referenciar `member_id`; não criar cadastro paralelo. |
| Autorização | `PermissionService` | Novas permissões granulares; validar novamente em cada clique/modal. |
| Configuração | `SettingsService` | Canais, cargos, janelas e limites centralizados por guild. |
| Feature flag | `ModuleFlagService` | Módulo `INVASIONS`, seguro e desabilitável. |
| Auditoria | `AuditService` | Mutação e auditoria no mesmo commit/correlation ID. |
| Setagem | `TagService` + outbox/padrões de DM | Reutilizar infraestrutura; não misturar estados semanticamente distintos sem adaptador. |
| Concorrência | `Database.transaction`, versão/CAS e UNIQUE | Nenhuma autoridade baseada apenas na view Discord. |
| Jobs | `tasks.loop` + leases duráveis | Restart e execução duplicada não podem duplicar alertas/efeitos. |
| UX Discord | views persistentes e submenus existentes | Painel principal curto; detalhes sempre ephemerais/progressivos. |
| Substituições | cursos/equipe e convocações | Sugestão separada da confirmação humana e atualização atômica. |
| Horário | `SettingsService.timezone` + `time_utils` | Persistir epoch UTC; exibir no fuso configurado. |

## Arquivos previstos

### Criar

- `choque/invasions.py` — serviço de domínio, máquinas de estado, regras e transações.
- `choque/invasion_scheduler.py` — seleção/claim/finalização de jobs duráveis, sem I/O em transação.
- `choque/invasion_renderer.py` — renderer determinístico e cache de artefatos.
- `cogs/invasion_commands.py` — painel, submenus, modals, DMs e workers Discord.
- `tests/test_invasions.py` — domínio, constraints, concorrência, restart e histórico.
- `tests/test_invasion_scheduler.py` — janelas, retry, idempotência e recuperação.
- `tests/test_invasion_commands.py` — autorização server-side, persistência e UX.
- `tests/test_invasion_renderer.py` — proporção, limites, cache e fallback.
- `docs/INVASION_MODULE.md` — operação, configuração, troubleshooting e recuperação.

### Alterar

- `choque/database.py` — migration 095 exclusivamente aditiva.
- `choque/services.py` e `choque/bot.py` — composição do serviço/cog.
- `choque/settings.py` e `choque/module_flags.py` — defaults/flag centralizados.
- `choque/rbac.py` — permissões de membro, líder, responsável e Alto Comando.
- `requirements.txt` somente se o renderer não puder usar de forma confiável a dependência Pillow
  já instalada; nenhuma dependência nova sem evidência.

## Modelo durável proposto

Os nomes finais serão fechados após o diagnóstico, mas o domínio precisa separar:

- templates, esquadrões, posições, pontos de referência, regras e assets;
- invasão e snapshots do template aplicados à operação;
- candidaturas e declaração/pendência de setagem;
- vagas, assignments, reservas e cadeia de liderança;
- veículos e assentos;
- check-ins e overrides;
- substituições com antes/depois/motivo;
- mídias, kills, ocorrências e validações;
- visuais/cache por revisão da escala;
- jobs/notificações com lease, tentativas e identidade idempotente.

Constraints mínimas: membro não ocupa duas vagas incompatíveis; posição exclusiva e assento possuem
um ocupante; liderança pertence ao esquadrão; reserva não é titular; frequência não colide; função
especial respeita capacidade; candidatura/assignment usa versão ou revisão; histórico nunca é
reescrito por edição posterior do template.

## Máquina de estados externa

Estados técnicos permanecem internos. A primeira proposta é:

`AGUARDANDO_SETAGEM → CANDIDATO → CONFIRMADO → ESCALADO|RESERVA → CHECKIN_PENDENTE → PRESENTE|AUSENTE`

Terminais adicionais: `SUBSTITUIDO`, `DESISTENTE`, `REJEITADO`. Transições são allowlist explícita,
auditadas e compare-and-set; views antigas recebem conflito natural e não repetem efeito.

## DAG de execução

```yaml
- id: I1
  objective: Fechar diagnóstico, decisões e itens A CONFIRMAR
  depends_on: []
  mode: read-only
  ownership: arquitetura inteira
  capability_tier: STRONG
  outputs: mapa verificado e plano atualizado
  acceptance_criteria: nenhuma arquitetura paralela ou requisito inventado
  verification: graph Verify + leitura de fonte + coverage

- id: I2
  objective: Migration 095 e núcleo de templates/invasão/candidatura
  depends_on: [I1]
  mode: write
  ownership: choque/database.py, choque/invasions.py, testes de domínio
  capability_tier: STRONG
  outputs: schema aditivo e serviço transacional
  acceptance_criteria: defaults Jacaré/CDD idempotentes e constraints provadas
  verification: banco novo, upgrade 94→95, FK/quick_check e testes de race

- id: I3
  objective: RBAC, setagem e notificações duráveis
  depends_on: [I2]
  mode: write
  ownership: rbac/settings/integração Tags/scheduler
  capability_tier: STRONG
  outputs: permissões e pipeline de regularização/check-in
  acceptance_criteria: nenhuma DM duplicada e autoridade sempre server-side
  verification: concorrência, falha Discord, retry e restart

- id: I4
  objective: Escala, liderança, reservas, veículos e substituição
  depends_on: [I2]
  mode: write
  ownership: domínio de assignments
  capability_tier: STRONG
  outputs: sugestão editável e mutações atômicas
  acceptance_criteria: todas as constraints e sucessão comprovadas
  verification: casos 6–19 da especificação

- id: I5
  objective: Painéis progressivos e views persistentes
  depends_on: [I3, I4]
  mode: write
  ownership: cogs/invasion_commands.py
  capability_tier: BALANCED
  outputs: membro, líder e responsável
  acceptance_criteria: painel principal simples e RBAC revalidado
  verification: testes de interação, restart e mensagens deletadas

- id: I6
  objective: Renderer/cache, mídia, kills, relatório e histórico
  depends_on: [I4]
  mode: write
  ownership: renderer e projeções finais
  capability_tier: STRONG
  outputs: visão determinística e encerramento durável
  acceptance_criteria: sem posição inventada; fallback local sempre disponível
  verification: imagem, cache, falhas e snapshot final

- id: I7
  objective: Integração, validação independente e handoff
  depends_on: [I3, I5, I6]
  mode: write
  ownership: wiring, docs e gates
  capability_tier: STRONG
  outputs: candidato de release na Desenvolvimento
  acceptance_criteria: requisitos rastreados e nenhuma regressão relevante
  verification: testes focados→relacionados→amplos, check, lint e Hardness
```

## Itens A CONFIRMAR

1. “Até 00:00 do dia anterior”: confirmar se uma invasão na sexta exige conclusão no início da
   quinta (quinta 00:00) ou na virada quinta→sexta (sexta 00:00).
2. Imagens reais, formato e vínculo/marker das posições. Sem coordenadas aprovadas, nenhum overlay
   será gerado e pontos de referência não virarão vagas.
3. Capacidade dos Coringas da CDD.
4. Quais permissões/cargos representam “Responsável de Invasão” e “Líder” fora do escopo da própria
   operação. Alto Comando será resolvido pelo RBAC existente, não por texto de cargo.
5. Canais de painel, logs, mídia e briefing; se devem ser criados pelo bot ou selecionados.
6. Se a regularização externa deve abrir uma solicitação na Central de Tags existente ou uma
   solicitação de operação separada que apenas reutiliza seu pipeline de claim/DM.
7. Regras de comprovação/validação de kills e limites/formato de mídias.
8. Storage persistente disponível para imagens e visuais. URLs temporárias do Discord não serão a
   única fonte.
9. Se templates podem ter membros fixos já no primeiro corte e quais são eles.

### Isolamento aplicado enquanto aguardam decisão

- Prazos de setagem/candidatura são campos opcionais no núcleo; nenhuma interpretação de
  “00:00 do dia anterior” foi codificada.
- O template CDD nasce `DRAFT`, com Coringas/frequência 63 e capacidade nula. Só pode gerar uma
  operação depois que um responsável configurar essa capacidade; Jacaré nasce `ACTIVE`.
- Canais, cargos, integração com Tags, assets, mídia, kills e storage não fazem parte do primeiro
  corte transacional e não receberam defaults especulativos.
- O primeiro corte persiste check-in em `scheduled_at - 30 min` e `scheduled_at - 10 min`, pois
  essas janelas foram definidas explicitamente na especificação.

## Gates e recuperação

- Nenhum I/O Discord dentro de transação SQLite.
- Toda entrega externa é precedida por estado durável e seguida por confirmação/retry limitado.
- Migration aditiva; rollback de código tolera tabelas novas. Antes de qualquer produção: backup
  consistente verificado, migration atual conhecida e plano de restauração real.
- Não usar usuários reais para testes destrutivos, faltas, kills, bans ou substituições fictícias.
- Fase atual encerra quando diagnóstico e itens A CONFIRMAR estiverem registrados. Implementação I2
  só começa depois de o desenho não depender de suposição operacional perigosa.

## Progresso

- [x] Requisitos recebidos e decisões fechadas extraídas.
- [x] Commit independente do painel `ᴄᴇʀʙᴇʀᴜꜱ`: `9b4c4b5`.
- [x] Grafo reindexado na branch Desenvolvimento em 30/09/2026; 12.518 nós/59.330 arestas.
- [x] Trilha de persistência/concorrência/restart consolidada com referências exatas.
- [x] Lacunas de identidade/RBAC e UX/mídia fechadas pela leitura direta já registrada; duas
  execuções auxiliares não produziram resultado por limite externo e não alteraram arquivos.
- [x] Itens A CONFIRMAR isolados para não bloquear o núcleo nem gerar regra inventada.
- [x] Migration 095 criada de forma aditiva para templates, snapshots, operações, candidaturas e
  eventos imutáveis.
- [x] `InvasionService` iniciado com defaults idempotentes, configuração CAS, criação/snapshot,
  abertura de candidatura e fluxo interesse → setagem confirmada → candidato.
- [x] Revisão independente encontrou dois bloqueadores altos: identidade obsoleta após rebind e
  relações cross-guild/cross-operation aceitas pelo schema. Ambos foram corrigidos com revalidação
  canônica dentro da transação, `ON UPDATE CASCADE` e FKs compostas; a reverificação encerrou os
  dois achados sem bloqueador residual.
- [x] Testes focados: 10 aprovados; regressão relacionada banco/membros/auditoria/identidade:
  66 aprovados; Ruff, `compileall` e `git diff --check` aprovados no ambiente `.venv`.
- [x] I4 iniciado em migration 096: posições de liderança, assentos de helicóptero/blindado,
  assignments exclusivos, limite titular/reserva, decisão humana e substituição atômica com
  histórico imutável.
- [x] Concorrência de capacidade provada com um único vencedor; FKs compostas vinculam
  candidatura↔membro, posição↔esquadrão e tipo↔posição, inclusive contra inserts diretos.
- [x] Segunda revisão independente encontrou corrida de bootstrap 95→96 entre Bot/API. O migrador
  central agora adquire `BEGIN IMMEDIATE`, relê o marker sob lock cross-process e executa scripts
  por statements completos na mesma transação; seis upgrades concorrentes encerraram o achado.
- [x] Validação atual: 16 testes do módulo, 43 testes focados de migration/banco, Ruff,
  `compileall` e `git diff --check`. Suíte ampla: 1.239 aprovados e uma divergência isolada de
  fingerprint do release CERBERUS; hashes legítimos atualizados e os 2 testes específicos passaram.
- [x] Runtime integrado: serviços, permissões, módulo INVASIONS, cog, publicação pelo painel de
  configuração e confirmações de setagem reidratadas após restart.
- [x] Migrations 097/098 aditivas: preferências, presença, mídia/resultados, checklist, snapshot
  imutável, solicitações distintas de setagem da organização e notificações duráveis.
- [x] Check-in, substituição de reserva/sucessão humana atômica, saída do servidor, validação de
  resultados, revisão, encerramento, relatório e estatísticas individuais implementados.
- [x] Renderer local/caching e importação de fotos reais; projeção filtrada antes de renderizar.
- [x] 54 testes focados/relacionados passaram (núcleo, runtime, config, banco); 5 testes dos
  instaladores passaram (preservação de drift, adulteração, compensação e idempotência).
- [x] Ensaio sobre cópia consistente, banco98 integrity=ok/fk=0 e bootstrap sem Gateway.
- [x] Release isolado enviado ao GitHub; PR #45; nenhuma promoção do backlog antigo.
- [x] CI backend: 1.170 testes, Ruff, pip audit, compilação/bootstrap e CodeQL aprovados.
- [x] Gate Web reparado com autorização expressa: Next/eslint-config-next16.3.8 e patches
  transitivos; npm audit zero, 192 testes/typecheck/lint/build aprovados.
- [x] PR #45 integrado à main `262d4bc`; CI completo `36794311878` e CodeQL verdes.
- [x] Delta aplicado/restart, banco98 íntegro, API HTTP200 e bot Online com heartbeat recente.
- [x] Central restrita ativada: canal1555011347287384166/mensagem1555011349065498786,
  cinco botões persistentes e ACL canônica verificados sem operações fictícias.
- [x] Site corrigido preservando base de produção2d71185f, somente dependências; Vercel
  dpl_3xQvmfoSBSmKmJUUi8Vz7UW6SvDB promovido, domínio oficial e recrutamento HTTP200.

## Autorização atual e fronteira do release — 30/09/2026

O proprietário pediu concluir pendências e enviar GitHub/produção; autorizou expressamente uma
branch temporária **somente invasões e CERBERUS**, excluindo os 40 commits históricos fora da main.
As restrições de publicação antigas acima são checkpoints históricos, não bloqueiam este release.
Não há autorização para promover o backlog anterior ou sobrescrever drift de produção.

Auxiliares iniciais atingiram limite externo antes de concluir a implementação operacional. O
integrador implementou/validou o corte; uma revisão independente posterior identificou riscos no
escopo do manifesto, vínculo do backup e DENY de notificações. Correções e regressões específicas
foram adicionadas: allowlist exata/containment, SHA do backup obrigatório e DENY revalidado antes
da entrega. Validação fresca: 22 aprovados; 1 symlink ignorado por restrição do Windows (Linux CI
executou esse caso). Reverificações independentes aprovaram o instalador e ativação: esta calcula
ACL canônica em toda execução, busca o canal novamente e rejeita grants extras sem sobrescrever
ACL desconhecida. O bootstrap de teste passou a ocorrer em subprocesso para não invalidar mocks
de cogs coletados pela suíte. Bloqueio Web encerrado pelo reparo autorizado; release publicado.
Referência de uso/limites reais: `INVASIONS_OPERATIONS.md`.

## Encerramento operacional — 30/09/2026 (01/10 UTC)

Evidências, backups, recuperação, versão do site e próximos parâmetros estão no checkpoint atual
de `SESSION_HANDOFF.md`. Primeiro auxiliar de ativação teve timeout524; retry limitado e
instrumentado da mesma fonte concluiu. Revisão registrou um achado não bloqueador de cleanup
no bootstrap parcial do ChoqueBot, para corte separado. Não afirmar que o gatilho transitório
original foi identificado. Nenhum restart adicional ou operação real de invasão foi necessário.
Operador ainda deve configurar fotos/posições reais e capacidade de Coringas/CDD; sem defaults
especulativos. A suíte/boot/REST não substituem validação humana de uma operação real.
