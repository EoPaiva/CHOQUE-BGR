# Cobertura verificável — 65 seções do Prompt Master

Data: 28/08/2026. Fonte: [mestre integral](source-prompts/19-ecosystem-master-original.md).
Complementa o [diagnóstico técnico em 20 pontos](PROMPT_MASTER_AUDIT_20260828.md).

## Como interpretar

- **Presente:** existe implementação local identificável; não significa requisito encerrado,
  testes frescos aprovados, fluxo humano validado ou recurso ativo/publicado em produção.
- **Parcial:** há fundamento ou parte alcançável, mas faltam requisitos, integração, evidência ou
  conciliação com uma decisão registrada. Implementações do corte atual permanecem nesta categoria.
- **Ausente:** a auditoria não encontrou a implementação pedida nos caminhos examinados; dados
  de origem ou um documento de intenção não substituem o recurso.
- **Condicional:** não implementar sem cumprir os gates/obter a decisão descrita; inclui o heatmap
  adiado, QG/Neural e capacidades dependentes de fonte factual.
- **Excluído:** removido da reformulação do site por decisão registrada, não uma tarefa autorizada.

Evidências abaixo são caminhos relativos à raiz do repositório e símbolos/entradas alcançáveis.
Esta revisão consultou apenas fontes e documentação; não abriu bancos, logs reais, segredos nem
sistemas de produção. Suites não foram executadas pelo auditor documental. Handoffs contêm
evidência histórica, que não foi revalidada ao vivo.

Complemento da integração: corte incremental de Analytics validado localmente, com resultados
frescos e limites em [ANALYTICS_GLOBAL_EXECPLAN.md](ANALYTICS_GLOBAL_EXECPLAN.md). Não publicado;
esta evidência não certifica recursos fora do corte nem altera exclusões/adiamentos anteriores.

## Matriz

| Seção | Requisito | Estado | Evidência local e pendência concreta |
| --- | --- | --- | --- |
| 1 | Interação do bot | Presente | `cogs/discipline_commands.py`, `cogs/training_commands.py`, `cogs/ticket_commands.py`: botões/selects/modais e verificação de acesso. Não equivale a smoke humano de todos os caminhos. |
| 2 | Sistema ADV | Parcial | `choque/discipline.py`: prazo, expiração transacional e histórico; `cogs/discipline_commands.py`: seleção e confirmação. `WARNING_TYPES` é fixo; catálogo configurável de gravidades e editor geral de campos não demonstrados. API/Web já permitem cumprir/revogar. |
| 3 | Painel global ADV | Presente | `build_adv_dashboard_embeds`, `publish_adv_dashboard`, `refresh_adv_dashboard` e `expire_adv_warnings` em `cogs/discipline_commands.py`: páginas, IDs duráveis e atualização; histórico preservado. Recursos Discord reais não inspecionados. |
| 4 | Cursos | Presente | `choque/training.py`: `course_eligibility`, requisitos, qualificações e conclusão; `cogs/training_commands.py`: `publish_course_panel` por curso. Setor pode depender de cargos configurados; inventário/configuração real por curso não revalidado. |
| 5 | Apelidos robustos | Parcial | `choque/rank_sync.py`, `choque/identity_queue.py`, `cogs/rank_sync_system.py`, `choque/web_outbox.py`: Discord ID, fetch fora do cache, locks, comparação e retries bounded. `_apply_discord_state` agrupa Forbidden/HTTPException como hierarquia; classificação fina das falhas não é uniforme. |
| 6 | Painel de sincronização | Parcial | `/identity/discord`, `command_center/app.py` (`/v1/discord/identity/reconciliation/*`): membro, preview/apply em lote e jobs. Não há equivalência completa às quatro ações pedidas, especialmente reenvio do registro S2. |
| 7 | Transferências | Parcial | `choque/tickets.py::decide_transfer`, `choque/members.py`, `cogs/ticket_commands.py`: protocolo, patente, CAS e ingresso posterior. Teto configurável e duas decisões divergem do mestre; modal decide sem confirmação final separada. Detalhes abaixo. |
| 8 | Rastreio das transferências | Parcial | `transfer_cases`/`transfer_case_events` em `choque/database.py`; `choque/tickets.py` gera TRF-guild-ticket e conecta candidatura/auditoria. Falta vínculo durável com registro no Servidor 2. |
| 9 | Registro no Servidor 2 | Ausente | `TicketCommands.after_decision` resolve `transfer_results_channel_id` via `guild.get_channel` e envia diretamente na mesma guild. Falta entrega S2 durável, status pendente, ID de mensagem e reenvio; outbox MEMBER_SYNC não substitui isso. |
| 10 | Cargos organizacionais | Parcial | `choque/settings.py`, `choque/rank_sync.py`, `cogs/member_sync.py`: IDs, mapeamentos RANK/POSITION/ACCESS e cargos de status. Não encontrado catálogo específico de separadores GLOBAIS/CONDICIONAIS e suas regras. |
| 11 | Sincronização de antigos | Parcial | `RankSyncService.reconcile_guild`/`process_reconciliation_job`, painel `/identity/discord`: preview/aplicação por membro e preservação de cargos não gerenciados. Backfill dos cargos organizacionais do §10 não demonstrado. |
| 12 | Novos cadastros | Parcial | `choque/members.py` reutiliza aprovação e enfileira MEMBER_SYNC; `cogs/member_sync.py`/`choque/rank_sync.py` aplicam identidade. Pipeline integral de tags organizacionais ainda depende do §10. |
| 13 | Analytics Global | Parcial | Base em `choque/activity.py` e `/reports`. Corte local validado: `choque/activity_analytics.py`, GET `/v1/analytics/activity`, `/analytics`, filtros/granularidade/comparação bounded. Evidências no ExecPlan; sem publicação, não certifica Analytics integral. |
| 14 | Horas globais de ponto | Parcial | Séries diária/semanal existentes; corte de horas em `choque/activity_analytics.py` e `web/src/components/activity-analytics-chart.tsx` validado localmente. Três métricas alternáveis, ajustes separados e contagens distintas. Ainda faltam as demais métricas, pico simultâneo e tooltip integral do mestre. |
| 15 | Heatmap de atividade | Condicional | `docs/CONTINUATION_20260828.md` e ADR 013: viabilidade analisada, implementação não autorizada neste corte. Não transformar frequência de eventos em duração de serviço. |
| 16 | Efetivo simultâneo | Parcial | `command_center/app.py` fornece estado atual de pontos/patrulhas. Série histórica de simultaneidade e recorde com instante não encontrados; contagem de membros no período não é simultaneidade. |
| 17 | Calendário de atividade | Ausente | `choque/activity.py` possui séries, mas não contribution graph/drill-down com todas as métricas diárias pedidas. |
| 18 | Atividade por patente/setor | Ausente | Fontes de membros/patentes existem; não encontrado contrato/UI agregado por essas dimensões com seleção como filtro global. `/reports` não entrega esse recorte. |
| 19 | Analytics de sessões | Parcial | `choque/activity.py`, endpoints de shifts/patrulhas em `command_center/app.py`: fatos e contagens. Mediana, maior sessão e distribuição nas seis faixas não demonstradas na área Analytics. |
| 20 | Novos membros x atividade | Ausente | Cadastro em `choque/members.py` e ponto em `choque/activity.py` não constituem o funil de conversão/continuidade solicitado. |
| 21 | Retenção | Ausente | `choque/activity.py` possui regras de atividade/inatividade, não coortes e retenção entre períodos. Critérios configuráveis sozinhos não entregam retenção. |
| 22 | Recordes globais | Ausente | Não encontrado cálculo/catálogo automático dos recordes institucionais em `choque/activity.py` ou `/reports`; máximos de um recorte não equivalem a recordes históricos. |
| 23 | Anomalias | Ausente | Alertas determinísticos de inatividade em `choque/activity.py` não são detecção estatística de desvios. Não autoriza punição automática. |
| 24 | Analytics administrativo | Parcial | `choque/audit.py::record` guarda ação, ator, alvo, instante, before/after e correlação. Origem/resultado não são dimensões uniformes de todos os eventos; falta contrato analítico transversal. |
| 25 | Quem mais aplica tags | Ausente | Auditoria e alterações de cargos existem em `choque/audit.py`/`choque/rank_sync.py`; ranking temporal, evolução e participação por executor não encontrados. |
| 26 | Quem processa formulários | Ausente | Decisões existem em `choque/tickets.py`, `choque/training.py` e cadastro/recrutamento; faltam rankings/estatísticas solicitados e controle de amostras pequenas. |
| 27 | Tempo de análise | Parcial | Timestamps de submissão/decisão nos serviços de tickets/cursos/cadastro permitem parte do cálculo. Não encontrado contrato/UI de média, mediana, extremos, prazo e executor. |
| 28 | Distribuição do trabalho | Ausente | `choque/audit.py` é fonte possível; cálculo de concentração administrativa e detalhamento não encontrados. |
| 29 | Perfil analítico administrativo | Ausente | Dossiê de membro e `/audit` não reúnem a evolução por executor das nove categorias do mestre. |
| 30 | Pulso da CHOQUE | Parcial | `/dashboard`, `choque/activity.py`, `command_center/health.py`: fatos atuais. Não há composição completa do pulso/comparação a padrão; previsão permanece excluída. |
| 31 | Previsão de efetivo | Excluído | `docs/ECOSYSTEM_SITE_AUDIT_20260826.md`, item 19: removido da reformulação do site. |
| 32 | Replay da corporação | Excluído | Mesma decisão de remoção de replay do site; não é próximo passo autorizado. |
| 33 | Máquina do tempo | Excluído | Item 19 da auditoria do site. Estados históricos não podem ser inventados a partir do estado atual. |
| 34 | DNA da corporação | Excluído | Item 19 da auditoria do site. Comparação de horas não reabre indicador DNA. |
| 35 | Capacidade operacional | Excluído | Item 19 da auditoria do site. Readiness existente não equivale ao novo indicador pedido. |
| 36 | CHOQUE Wrapped | Ausente | `choque/activity.py` contém relatórios mensais/diários, não retrospectiva automática visual com recordes, comparação e apresentação solicitados. |
| 37 | Conquistas institucionais | Ausente | Não encontrado catálogo/mecanismo de marcos coletivos em atividade/relatórios; metas individuais existentes não substituem conquistas institucionais. |
| 38 | QG 3D | Condicional | ADR 012: finalidade aprovada, DTO factual, paridade 2D, feature flag e orçamento de desempenho. Não encontrado módulo 3D; `web/package.json` não declara biblioteca 3D. |
| 39 | Digital Twin | Condicional | ADR 012: não existe contrato espacial/organizacional aprovado para ambiente funcional; não inferir topologia por proximidade de IDs. |
| 40 | Performance 3D | Condicional | ADR 012: níveis de qualidade/LOD/adaptação GPU ainda não implementados; manter 2D. Sem 3D, não há FPS medido para certificar. |
| 41 | Neural Core | Condicional | ADR 012: sem tela/grafo canônico; implementação depende de dados, finalidade, segurança e desempenho. |
| 42 | Arquitetura visual | Condicional | Serviços reais existem, mas não DTO/UI de grafo de dependências. ADR 012 proíbe relações inventadas. |
| 43 | Eventos vivos | Condicional | `choque/audit.py`/`choque/web_outbox.py` não são stream visual correlacionado; pulsos só poderão representar telemetria real após os gates. |
| 44 | Drill-down Neural | Condicional | `choque/status.py`/`command_center/health.py` não entregam métricas completas por nó e interface Neural. ADR 012. |
| 45 | Estado visual do cérebro | Condicional | Estados técnicos em `choque/status.py` não são visualização reativa de grafo. Acessibilidade e sinais reais exigidos pelo ADR 012. |
| 46 | Modo microscópio | Condicional | Navegação hierárquica da arquitetura e métricas por serviço não implementada; depende do mesmo contrato factual do ADR 012. |
| 47 | Live event stream | Condicional | Não encontrados SSE/WebSocket de stream técnico em `command_center/` ou `web/src/`. Exige DTO allowlisted, RBAC e vínculo factual com Neural. |
| 48 | Replay do sistema | Excluído do site | A decisão do item 19 exclui replay; a variante Neural também não fica autorizada implicitamente. Reabertura requer decisão explícita e cobertura histórica comprovada. |
| 49 | AI Core | Condicional | `choque/recruitment_analysis.py` possui `OpenAICompatibleRecruitmentAnalysisProvider`, provider desabilitado e análise local determinística. Uso real não inspecionado; nó visual/telemetria não implementados. Não representar raciocínio interno como observável. |
| 50 | Observabilidade | Parcial | `choque/audit.py`, `choque/web_outbox.py`, `choque/rank_sync.py`, `choque/status.py`: correlação/jobs/observações. Falta evento uniforme com origem, destino, duração e encadeamento completo entre módulos. |
| 51 | System Health | Parcial | `command_center/health.py` usa sinal recente do bot e leituras DB/API; `request-health.tsx` descreve Web. `choque/status.py` acompanha componentes/filas. Não cobre toda a lista por cache, servidor, jobs, latência e Neural. |
| 52 | Arquitetura orientada a eventos | Presente | Outbox transacional e workers em `choque/web_outbox.py` e serviços canônicos fornecem desacoplamento útil. O requisito manda avaliar benefício, não instalar event bus genérico ou reescrever o projeto. |
| 53 | Dados para analytics/replay | Parcial | `choque/database.py`, `choque/activity.py`: auditoria, eventos, snapshots, agregados e índices. Cobertura/retenção para todas as métricas não comprovadas; snapshots atuais não autorizam reconstrução histórica integral. |
| 54 | Performance | Parcial | Paginação/limites, índices e agregação backend presentes. Auditoria transversal LCP/CLS/bundle/polling adiada por `CONTINUATION_20260828.md`; limites/custo do corte atual ainda exigem evidência própria. |
| 55 | Segurança | Presente na base | `command_center/security.py`, `choque/security.py`, ações versionadas e outbox: RBAC server-side, HMAC, anti-replay, inputs e transações. Não é certificação global de funcionalidades futuras ou produção. |
| 56 | Auditoria | Parcial | `choque/audit.py`: ator/alvo, before/after, instante, motivo e correlação. Origem/resultado não uniformes; imutabilidade forte de alguns históricos não deve ser generalizada para todas as tabelas. |
| 57 | Idempotência/recuperação | Parcial | `choque/web_outbox.py`: claims/recovery e tentativas limitadas; `choque/members.py`/`choque/tickets.py`: transações e CAS. Resultado de transferência continua envio direto sem registro durável de recuperação. |
| 58 | Design system | Presente | `web/src/app/globals.css`, componentes compartilhados e direção visual da continuidade. Presença dos tokens não certifica contraste global nem autoriza nova estética 3D. |
| 59 | Acessibilidade | Parcial | Interface responsiva, estados textuais, foco/redução de movimento e tabela alternativa dos gráficos. Firefox/axe/contraste global/leitor de tela/zoom seguem adiados; testes do corte atual permanecem obrigatórios. |
| 60 | Mobile | Parcial | Shell/telas Web responsivas e evidência histórica nos handoffs; equivalência humana completa não certificada. 3D simplificado é condicionado e não implementado. |
| 61 | Testes | Parcial | `tests/test_transfer_lifecycle.py`, `test_training.py`, `test_discipline.py`, `test_identity_sync.py`, `test_identity_web_outbox.py`, testes API/Web. Não cobrem recursos ausentes nem comprovam teto absoluto Capitão; suites não executadas nesta revisão. |
| 62 | Monitoramento de qualidade | Parcial | `choque/status.py::delivery_health_metrics`, segurança e outbox: estados/backlog/falhas. Latência uniforme, queries lentas, eventos perdidos e carregamento não demonstrados; FPS depende de 3D futuro. |
| 63 | Estratégia de implementação | Parcial | Cortes e ADRs existem; esta revisão corrige a mistura entre sete fases do mestre, seis da continuidade e A–D do site. Matriz não autoriza executar o backlog inteiro. |
| 64 | Qualidade sem implementações fake | Presente como regra | ADR 012/013 recusam grafo/3D sem fonte; health possui frescor e gráficos indicam origem/ausência. Não extrapolar exemplos locais para certificar todo o produto. |
| 65 | Plataforma integrada final | Parcial | Discord, serviços, DB, API e Web compartilham contratos reais. Analytics integral falta; QG/Neural condicionados e experiências explicitamente excluídas não contam como entregues. |

## Divergências que exigem decisão antes de implementar

### Transferências: regra mestre versus fluxo preservado

- `choque/tickets.py::_transfer_max_rank_level` aceita inteiro positivo configurado; opções e
  confirmação usam esse limite, sem invariante absoluta de Capitão.
- `cogs/ticket_commands.py::TransferCapRankSelect` permite selecionar patente ativa para o teto.
  `tests/test_transfer_lifecycle.py::test_transfer_rank_cap_is_configurable_and_rejects_escalation`
  comprova o limite configurável, não o limite nominal absoluto do mestre.
- `PROJECT_HANDOFF.md`, checkpoint de transferências, documenta teto por guild, padrão conservador
  3 e duas decisões humanas. Aprovar transferência cria candidatura pendente; aprovação posterior
  do cadastro fixa a patente autorizada e enfileira sincronização. Não remover essa etapa silenciosamente.
- `TicketDecisionModal.on_submit` decide diretamente depois do modal; não há o resumo final separado
  CONFIRMAR/VOLTAR do mestre, nem campo separado de observação interna na negativa.
- `TicketCommands.after_decision` publica resultado no canal da mesma guild por envio direto. Falha
  de publicação não apaga a decisão persistida, mas não cria o registro S2 pendente/reprocessável pedido.

Essas diferenças não autorizam alterar transferência, permissões, Discord real ou dados no corte Analytics.

### Recrutamento: correção entregue não é cutover formal

Os handoffs mais recentes registram PR17 (`347c948`, merge `02ba20f`) para consolidar a fila entre
origem e REC e resolver a guilda real do dossiê/ação. Não há fundamento nesta auditoria para
reabrir recuperação/cópia de candidaturas como funcionalidade faltante. O cutover formal continua
separado, condicionado ao trabalho ativo na origem. Essas publicações são relatadas pelos handoffs;
nenhuma foi revalidada ao vivo nesta revisão.

## Ordem e autorização

O corte read-only de horas atende somente parte dos §§13/14 e da fase 4 sugerida no §63 do mestre.
Ele não conclui analytics administrativo, retenção, anomalias ou recordes e não implementa heatmap.

As fases 2/3 adiadas de `CONTINUATION_20260828.md` são QA/performance daquela fila, não Sistemas do
Bot/Sincronização do mestre. A fase 1 excluída da mesma fila é Pós-produção, não Fundação do mestre.
Previsão, replay, máquina do tempo, DNA e capacidade continuam excluídos do site; QG/Neural
dependem de finalidade, dados, segurança, paridade 2D e desempenho aprovados. Não interpretar
pendência documentada como autorização de implementação ou promoção.

Antes de qualquer alegação de conclusão do novo corte, registrar testes e revisão frescos nos
handoffs próprios. Esta matriz não substitui esses gates nem autoriza publicação externa.
