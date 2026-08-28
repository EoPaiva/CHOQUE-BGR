# Auditoria técnica — Prompt Master: Evolução Completa do Ecossistema CHOQUE

**Data:** 2026-08-28

**Fonte canônica:** [19-ecosystem-master-original.md](source-prompts/19-ecosystem-master-original.md)

**SHA-256 do arquivo canônico nesta revisão:** `D2E3DDD9E21798B7E629D7848E20A2D6F5278F2F593062E8DDA8DEEF3161EC80`

**Escopo:** diagnóstico técnico e [matriz de cobertura das 65 seções](PROMPT_MASTER_COVERAGE_20260828.md).

Esta revisão confronta código local, fonte integral e decisões registradas. Presença de código não
significa encerramento do requisito, validação recente, ativação em produção ou publicação. Os
resultados de testes/deploy mencionados nos handoffs são evidência histórica atribuída àqueles
cortes, não verificações ao vivo feitas nesta auditoria. O novo corte de Analytics Global foi
implementado e validado localmente: [plano e evidências](ANALYTICS_GLOBAL_EXECPLAN.md). Continua
parcial em relação ao mestre integral e ainda não foi commitado ou publicado.

A versão anterior usava o anexo temporário como fonte e registrava o SHA-256
`797967256032CBA953CC3493D745E4706AD5EDC506EAF2D2AE68444B170B44A6` para aquele anexo. Esse valor não
deve ser apresentado como hash do arquivo canônico acima.

## Diagnóstico solicitado pelo prompt

| Item | Estado encontrado | Evidência / decisão |
|---|---|---|
| 1. Arquitetura atual | Bot Python/discord.py, API FastAPI, Web Next.js/React, SQLite WAL e jobs no processo do bot | `README.md`, `choque/`, `command_center/`, `web/` |
| 2. Tecnologias e versões | README requer Python 3.12 e CI usa 3.13; dependências declaradas: discord.py 2.7.1, FastAPI 0.141.1, Next 16.3.2, React 19.2.8 e TypeScript 5. Runtime implantado não inspecionado | `README.md`, `.github/workflows/security-gate.yml`, `requirements.txt`, `web/package.json` |
| 3. Sistemas existentes | Cadastro, RBAC, ponto, recrutamento, cursos, qualificações, transferências, disciplina/ADV, carreira, tickets, inbox, relatórios e auditoria | `README.md`, `PROJECT_HANDOFF.md` |
| 4. Banco e schemas | Código define migrations até 57, FK/WAL, outbox, snapshots, candidaturas, cursos, transferências e auditoria; versão de release v58/v59 não deve ser confundida com versão de migration. Nenhum banco real foi aberto | `choque/database.py`, `docs/REQUEST_LEDGER.md` |
| 5. Fluxos atuais | Ações Discord usam componentes; ações Web passam pelo BFF assinado e RBAC server-side | `cogs/`, `command_center/`, `web/src/app/(command)/actions.ts` |
| 6. Problemas confirmados | Transferências têm teto configurável e duas decisões, divergindo do texto mestre; entrega durável do registro S2 e classificação completa de cargos organizacionais não demonstradas. ADV Web já permite cumprir/revogar; cursos Web já permite aprovar/rejeitar inscrições | `choque/tickets.py`, `cogs/ticket_commands.py`, `command_center/discipline.py`, `command_center/training_actions.py`, matriz §§2–12 |
| 7. Código reutilizável | Serviços de atividade, intervalos/validação de ponto, outbox, sincronização, auditoria, RBAC e componentes de tabela/gráfico. Reutilizar diário e semanal já existentes | `choque/activity.py`, `choque/shift_validation.py`, `choque/web_outbox.py`, `web/src/components/operational-performance-chart.tsx` |
| 8. Refatoração necessária | Separação incremental de agregação factual bounded e apresentação implementada; não duplicar fontes nem migrar toda a arquitetura para eventos. Divergências de transferências exigem conciliar decisões antes de alterar o fluxo | `choque/activity_analytics.py`, `PROJECT_HANDOFF.md`, ADR 012/013 e §52 do mestre |
| 9. Componentes novos | Corte atual: agregação read-only de horas e área Analytics Global. Heatmap não está autorizado neste corte; telemetria central, Neural Core e QG 3D permanecem condicionados | `choque/activity_analytics.py`, `command_center/app.py`, `web/src/app/(command)/analytics/page.tsx`, ADR 012/013 |
| 10. Migrações | Analytics atual parte de tabelas existentes, sem autorizar migration. Índice/agregação extra somente após necessidade medida e aprovação proporcional; não inferir necessidade de schema a partir de um gráfico | `choque/database.py`, `choque/activity_analytics.py`, ADR 013 |
| 11. Telemetria | Auditoria, outbox, correlações e observações de saúde existem; falta contrato uniforme de origem/destino/duração e stream técnico de ponta a ponta | `choque/audit.py`, `choque/web_outbox.py`, `choque/status.py`, §§47–53 do mestre |
| 12. Analytics | Código já possui séries diária/semanal, filtros locais e CSV. Novo `/v1/analytics/activity` e `/analytics` implementam recorte incremental de horas, filtros/granularidade e comparação; corte validado localmente conforme ExecPlan, §§13/14 continuam parciais | `choque/activity.py`, `choque/activity_analytics.py`, `command_center/app.py`, `web/src/app/(command)/reports/page.tsx`, `web/src/app/(command)/analytics/page.tsx` |
| 13. QG 3D | Não implementado; requer finalidade operacional, dados reais, orçamento de desempenho e fallback 2D | ADR 012 |
| 14. Neural Core | Não implementado; não há grafo de relações/telemetria canônico suficiente | ADR 012 |
| 15. Performance | Limites, paginação e agregação backend já existem. Auditoria transversal LCP/CLS/bundle/polling está adiada; isso não dispensa validar limites e custo do corte atual. Orçamento 3D é gate futuro | `docs/CONTINUATION_20260828.md`, ADR 012/013 |
| 16. Mobile | Shell e telas administrativas possuem adaptação responsiva; equivalência humana em zoom/leitor de tela ainda é gate | `docs/SITE_REFORMULATION_HANDOFF.md` |
| 17. Segurança | Evidência local de RBAC server-side, HMAC/anti-replay, auditoria e idempotência. O corte read-only exige guild/RBAC, limites e DTO sem dados pessoais; não certifica OAuth/Discord/produção ao vivo | `command_center/security.py`, `SECURITY.md`, `docs/SECURITY_CONTROL_MATRIX.md` |
| 18. Testes | Auditoria documental independente não executou suites; integração executou 709 Python e 242 Web, regressões finais e E2E desktop/mobile. Evidências e limites no ExecPlan. QA transversal continua adiado | `docs/ANALYTICS_GLOBAL_EXECPLAN.md`, `PROJECT_HANDOFF.md`, `docs/CONTINUATION_20260828.md` |
| 19. Plano por fases | As sete fases sugeridas no §63 do mestre são distintas da fila de seis fases de 28/08 e das fases A–D da reformulação. O corte atual atende parcialmente Analytics, sem reabrir QA/performance/heatmap nem fases avançadas | seção de fases abaixo, matriz de cobertura, `docs/CONTINUATION_20260828.md` |
| 20. Riscos e dependências | Cobertura histórica e limites de consulta; divergências de requisitos do bot; autorização externa para promoção. Fila vinculada do recrutamento já corrigida segundo handoff da PR17; cutover formal continua decisão separada por atividade na origem | `PROJECT_HANDOFF.md` (PR17, `347c948`/`02ba20f`), `SESSION_HANDOFF.md`, `docs/PHASE_QUEUE.md` |

## Execução incremental e limites da decisão atual

1. **Corte atual — Analytics de horas:** implementar contrato read-only bounded em
   `choque/activity_analytics.py`, `GET /v1/analytics/activity` e `/analytics`, reutilizando fatos de
   ponto. Validar limites, guild/RBAC, intervalos, ajustes, fuso, ausência e comparação. Não inclui
   heatmap, ranking de pessoas, replay, 3D ou decisões administrativas automáticas.
2. **Evidência de aceite:** registrar resultados frescos de testes, lint/typecheck/build aplicáveis,
   revisão e comportamento Web. A matriz de 65 itens não converte presença de código em aceite.
3. **Pendências registradas, não executadas:** QA transversal e performance geral seguem adiados;
   heatmap exige nova decisão. Divergências de transferência/cargos não autorizam mudanças neste corte.
4. **Recrutamento:** preservar a correção da fila vinculada registrada na PR17 (`347c948`); não
   reinserir recuperação/cópia de candidaturas como tarefa faltante sem nova evidência. O cutover
   formal continua separado e condicionado ao tratamento do trabalho ativo na origem.
5. **Publicação:** nenhum commit, push, promoção, migration, deploy, restart ou envio Discord é
   autorizado por esta auditoria. Uma promoção futura exige autorização específica e gates aplicáveis.

## Numerações de fases — não intercambiáveis

| Origem | Significado |
| --- | --- |
| Mestre, §63 | 1 Fundação; 2 Sistemas do bot; 3 Sincronização; 4 Analytics; 5 Experiências avançadas; 6 QG 3D; 7 Neural Core. São sugestões ajustáveis, não sete entregas já certificadas. |
| `CONTINUATION_20260828.md` | Fila de seis fases de outra conversa: 1 Pós-produção excluída da fila; 2 QA e 3 Performance adiadas; 4 Lacunas e 5 Prompts com recortes registrados; 6 somente análise de visualizações. |
| `ECOSYSTEM_SITE_AUDIT_20260826.md` | A Recrutamento/visual; B Administração; C Analytics factuais; D Visualizações condicionadas. |

O novo corte corresponde a uma parte da **fase 4 sugerida pelo mestre**, não reabre as fases 2/3
adiadas da fila de continuidade e não encerra a fase 4 integral. Previsão, replay, máquina do tempo,
DNA e capacidade operacional continuam excluídos da reformulação do site. QG 3D/Neural Core
continuam condicionados aos ADRs; AI Core visual exige IA real e telemetria legítima.

## Correções da auditoria anterior

- ADV Web: cumprir/revogar medidas já estão implementados em `command_center/discipline.py` e na
  página/Server Actions de `/discipline`; isso não equivale a um editor completo de ADVs.
- Cursos Web: aprovar/rejeitar inscrições já estão implementados em
  `command_center/training_actions.py` e `/trainings`; catálogo e painéis Discord não devem ser recriados.
- Analytics existente inclui série diária canônica (`ActivityService.daily_history`), além da semanal,
  e filtros locais no `OperationalPerformanceChart`; não confundir esses filtros com agregação global.
- O código possui `OpenAICompatibleRecruitmentAnalysisProvider`; não afirmar ausência de capacidade
  de IA. Ativação/uso real não foram consultados, e Neural/AI Core visuais não estão implementados.
- A nota histórica de que os 65 blocos não estavam disponíveis foi superada pela fonte canônica
  agora versionável. A fonte existe; cobertura integral implementada continua não demonstrada.

## Limites explícitos

- Não serão criados dados fictícios para Analytics, heatmap, previsão, Neural Core ou QG 3D.
- Não serão recriados cursos, cargos, serviços ou históricos já existentes.
- Ações sensíveis continuam server-side, auditadas, idempotentes e sujeitas a RBAC.
- Este diagnóstico revisa a base e delimita o corte atual. A matriz de 65 itens registra lacunas e
  decisões; cada implementação futura precisa de evidência observável própria, sem certificação global implícita.
