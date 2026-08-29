# Continuidade selecionada em 28/08/2026

Esta fila corresponde à lista de seis fases apresentada na conversa, não às fases históricas
de mesmo número do bot. A decisão mais recente do proprietário prevalece.

Atualização operacional: fechamento/publicação autorizado em “faça ate terminar” e concluído.
Código `f3cd9e3` na main via PR13 (`08104d7`), API/bot v57 e Web publicados/verificados.
Ver `RELEASE_V57_20260828.md`. Os limites de não publicação abaixo são históricos da
implementação anterior; não descrevem o estado operacional atual.

| Fase | Decisão | Escopo |
| --- | --- | --- |
| 1 — Pós-produção | Excluída da fila | Não alterar cargo ROCAM, reiniciar serviços ou repetir testes humanos. Exclusão não elimina controles de segurança. |
| 2 — QA transversal | Adiada | Firefox, axe/contraste global, leitor de tela, zoom e expansão de baselines. |
| 3 — Performance | Adiada | Auditoria LCP/CLS, bundle global e revisão geral de polling. |
| 4 — Lacunas funcionais | Publicada e verificada | Sino factual, gráfico principal, saúde Bot/DB/API/Web, Readiness, filas e dossiê. |
| 5 — Prompts em execução | Lacunas conhecidas publicadas; cobertura integral aberta | Financeiro Discord e notificações de carreira corrigidos; os prompts mestres não foram certificados integralmente. |
| 6 — Visualizações | Heatmap temporal 2D implementado localmente | Heatmap factual e gráfico de linha interativo entregues; Neural Core/QG 3D continuam condicionados ao ADR 012. |

## Limites e aceite

- Desenvolvimento em `Desenvolvimento`, base `6786c69`, sem nova autorização de deploy ou promoção.
- Preservar os diretórios locais `.next-e2e/` e `.next-e2e-p39-final/`.
- Testes de regressão das alterações continuam obrigatórios apesar do adiamento do QA transversal.
- Nenhum dado real, segredo, migração oficial, envio Discord ou alteração de permissões reais nesta etapa.
- F4: contagem da Inbox pelo mesmo predicado canônico, sem carregar fichas para contar;
  gráfico somente de semanas fechadas, vazio distinto de zero; estados de saúde com fonte e instante;
  dossiê usa apenas os históricos já autorizados. Verificar RBAC, guild, erros e contratos Web.
- F5: não considerar um prompt concluído por haver apenas tabelas, testes ou um painel;
  mapear requisito, entrada alcançável, serviço, persistência e evidência.
- F6: registrar dimensões existentes, limites, privacidade e gates de entrada; heatmap temporal limitado a 31 dias implementado, sem mapa espacial.

## Direção visual

Preservar tokens existentes: fundo `#080f12`, superfície `#1a2126`, texto `#f6f6f6`,
muted `#a0a7b1`, ação `#2ecc71` e alerta `#d3a64d`. Manter as fontes de título, corpo e mono
já carregadas, sem novas fontes. Assinatura: painel semanal de barras discretas, como registro de
serviço, com números completos na tabela alternativa; saúde ao lado no desktop, abaixo no mobile.
Evitar curvas suavizadas, pontos interpolados, comparações entre coortes diferentes e animação.
Ausências/avaliações reutilizam as seções nativas recolhíveis do dossiê.

## Evidências e andamento

- [x] Git limpo, exceto os dois builds locais preservados; instruções e contratos lidos.
- [x] Fila original recuperada na conversa para eliminar ambiguidade de numeração.
- [x] Auditoria confirmou ausências/avaliações no DTO, mas ausentes na tela.
- [x] Central administrativa já tem busca/páginas no P4.7; Inbox já encaminha por domínio no P4.5.
- [x] F4 implementada e verificada.
- [x] F5 reconciliada no material disponível e lacunas demonstradas tratadas (não equivale ao encerramento integral).
- [x] F6 com parecer de viabilidade.
- [x] Gates finais e handoffs atualizados.

## F5 — corte de risco elevado, somente local

Auditoria independente encontrou lacunas de planejamento/timeline/paginação no financeiro Discord
e de revisão/publicação nas movimentações de carreira. O financeiro já possui jornada canônica;
não criar módulo financeiro Web paralelo. Ownership: worker financeiro nos dois módulos financeiros
e testes novos; agente principal em carreira, API/Web e integração. Sem alterações sobrepostas.

Carreira: manter a direção PROMOTION/DEMOTION compatível e adicionar natureza CORRECTION/REVERSAL
vinculada à ação original, por migration aditiva. Histórico nunca é apagado. Reversão exige ação
mais recente e patente ainda correspondente; revalidação no commit, autoalteração proibida.
Motivo interno não é motivo público: inclusão posterior requer permissão separada, CAS de versão,
auditoria e edição da mesma mensagem. Recovery adota mensagem pelo marcador; resultado ambíguo
não autoriza reenvio cego. Testar guild/RBAC, corrida, reinício, duplicidade e rollback de transação.
Alteração real DISCORD_ROLE_CHANGE difere de reconciliação técnica; preservar essa distinção.

Migration nova apenas em bancos temporários de teste. Produção exige backup/restauração ensaiados,
processo único, autorização específica e publicação posterior; não está incluída nesta execução.

## Entregas e como acessar

| Requisito | Entrada alcançável | Fonte e evidência |
| --- | --- | --- |
| Sino factual | Topbar para `admin.inbox.view` | GET `/v1/inbox/summary`, mesmo predicado da Inbox, COUNT sem fichas privadas; API/BFF/componentes e E2E |
| Gráfico principal | Dashboard, permissão `reports.view` | `weekly_activity_snapshots`, até 8 fechamentos, fuso da guild, SVG + tabela acessível |
| Saúde composta | Dashboard, `operations.view` | Bot: sinal recente de 120 s, inicialização não conta; DB/API: leituras desta requisição; Web: renderização, instante separado desconhecido. Não é monitor de uptime |
| Readiness | Prontidão | Mesmo componente semanal, período aberto separado, ausência diferente de zero |
| Dossiê completo | Efetivo → membro → Ausências/Avaliações | Seções recolhíveis, DTO já allowlisted; até 10 registros de cada tipo |
| Busca/paginação administrativa e Inbox por domínio | Centrais existentes | P4.7/P4.5 já implementados; não duplicados |
| Metas financeiras | Discord → Metas → páginas → ficha/Planejamento/Histórico | Responsável ativo da guild, prazo com fuso, motivo, CAS; timeline pública sem notas/valores/contribuintes; 14 testes novos |
| Revisões de carreira | Boletim Discord → Corrigir/Reverter → confirmação privada | `career.movement.revise`, ação original mais recente, mesma patente atual, histórico append-only e outbox; correção informa ID interno da patente cadastrado na Administração |
| Motivo público | Boletim Discord → Incluir motivo | `career.notification.reason`, edição na mesma mensagem, versão/autor/auditoria; justificativa interna nunca é publicada automaticamente |

As duas novas permissões são separadas e pertencem por padrão ao Alto Comando; o administrador
técnico mantém o comportamento `*` existente. Toda interação revalida guild, módulo e RBAC.
Revisão suspende progressão automática até uma nova movimentação humana canônica. Reversão para
uma patente inexistente/inativa ou sem patente anterior é recusada, exigindo conferência humana.
Recuperação pública e DM usa IDs/marcador; uma entrega ambígua fora das últimas 100 mensagens é
bloqueada para conferência, nunca reenviada cegamente. Motivo público aguarda estado de entrega
confirmada. Boletins legados ganham controles por edição do ID original, quando localizáveis;
boletins técnicos não recebem novos controles. Histórico financeiro antigo não é reconstruído.

## Validação fresca

- Suíte Python completa: **698 passaram**, 22 avisos, 273,96 s. Após o último bloqueio de
  notificação técnica legada, **12 regressões de carreira passaram**, incluindo dois casos novos
  posteriores à coleta da suíte completa; não somar contagens duplicadas como uma nova suíte.
- Web: **236 testes em 55 arquivos**, todos passaram. `npm run lint` e `npm run typecheck` passaram.
  O lint inicialmente varreu builds gerados preservados; os dois diretórios foram adicionados aos
  ignores do ESLint, sem remoção de arquivos. A chamada impura de relógio no render foi removida.
- `npm run test:e2e -- --project=desktop-chromium --grep "phase 4 functional evidence"`:
  **1 teste passou**, cobrindo 1440/390 px, Auth.js/BFF assinado, contador, gráfico/tabela, saúde,
  Readiness e dossiê. O comando reconstruiu o Next e iniciou os servidores apenas em localhost.
  Capturas em `web/test-results/`; revisão visual feita. Isso não substitui a fase 2 adiada.
- Ruff, compileall, scanner de segredos e diff-check passaram. Scanner excluiu somente builds
  `.next*`, mantendo fontes, testes e docs; nenhum valor de segredo foi consultado/exibido.
- Startup sintético com `run_check(AppConfig(...))`, sem `AppConfig.load()` nem `.env` real:
  `CHECK_OK`, migration 57, 21 cogs, 46 comandos, 35 views persistentes.
- Migração 56→57 em DB temporário preserva status e IDs público/DM, FK zero e quick_check ok;
  segundo open não reaplica migration. Revisão independente de segurança corrigiu três achados
  (reversão automática indevida, controles legados, colisão de IDs) e terminou sem bloqueador.

## Pendências registradas antes da publicação (histórico)

- Fases 2/3 continuam adiadas; fase 1 foi excluída da fila, não executada.
- Nenhum push, merge, commit, deploy, restart, migração oficial ou mensagem real neste corte.
  Mudanças locais não commitadas em `Desenvolvimento`, sobre `6786c69`.
- Os 65 blocos integrais do prompt de evolução não estão disponíveis nas fontes locais examinadas;
  não há certificação integral desse prompt. O site também não pode ser declarado integralmente
  encerrado enquanto os gates transversais estiverem adiados. O novo trabalho cobre as lacunas
  demonstradas, não inventa requisitos ausentes.
- Antes de publicar: autorização específica, checkpoint/backup verificável da v56, ensaio de
  restauração, promoção e rollout compatível Web/API/bot v57. Rebind altera boletins existentes;
  aprovar esse efeito no rollout. Não fazer rollback cego de código após novas revisões de patente,
  pois a versão anterior desconhece o bloqueio de progressão e a natureza das revisões.
## Heatmap temporal e gráficos operacionais — incremento local validado — 2026-08-28

- O endpoint de Analytics passou a entregar um heatmap factual de horas válidas por dia e hora,
  limitado aos últimos 31 dias, com fuso explícito, sinalização de truncamento e contagens agregadas
  de militares/sessões. Identificadores e eventos brutos não saem do serviço.
- A tela `/analytics` ganhou mapa interativo com intensidade, hover/foco, fixação por clique/toque,
  legenda e tabela acessível. O gráfico de desempenho em Relatórios e Centro de Comando passou de
  barras para linha/área com pontos, guia e rótulos espaçados, preservando filtros e fallback tabular.
- Validação: 735 testes Python, 253 testes Web, typecheck e build Next.js passaram; Ruff passou nos
  arquivos alterados. A suíte Ruff ampla ainda tem um aviso preexistente em `cogs/config_ui.py`
  (`MILITARY_RANK_PREFIXES` importado e não usado), fora deste corte.
- O recurso continua 2D e não reabre Neural Core/QG3D. Ainda não houve commit, promoção ou deploy.

## Neural Core e QG 3D demonstrativos — incremento local — 2026-08-28

- A navegação de Inteligência agora inclui `/neural-core` e `/qg3d`, ambos protegidos por
  `reports.view` e acessíveis somente no contexto autenticado do Centro de Comando.
- Neural Core usa SVG 2D com seis entidades e sete relações explicitamente documentadas entre
  módulos (Centro de Comando, Efetivo, Recrutamento, Patrulhas, Relatórios e Auditoria), filtro,
  seleção, descrição e tabela. O aviso de demonstração impede interpretar a topologia como dado
  individual ou decisão automática.
- QG 3D usa CSS 3D leve, com estações abstratas, perspectiva, piso em grade, seleção, controle de
  movimento reduzido e tabela 2D equivalente. Não representa coordenadas, geolocalização ou pessoas.
- Esses protótipos não criam endpoint nem persistência nova e não substituem um futuro DTO factual.
  Permanecem demonstrativos até aprovação de relações, finalidade, dados e revisão de segurança.
