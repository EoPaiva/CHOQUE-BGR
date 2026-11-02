# Sistemas úteis para a CHOQUE — estudo de uso e prioridades

**Data:** 02/11/2026. **Natureza:** estudo; nenhuma implementação de produto ou
intervenção operacional foi executada. O proprietário reforçou a preservação do
sistema atual. Escrever este documento é a única alteração deste estudo.

## Base e limites

- Checkout privado CHOQUE-BGR, Desenvolvimento, base `97f127d`; AGENTS.md e handoffs.
- Dois levantamentos independentes somente leitura: inventário dos sistemas e
  observabilidade/qualificação das métricas.
- Produção consultada por agregações SQL com conexão `mode=ro` e `query_only=ON`.
  Sem exportar nomes, IDs de membros, respostas, mensagens, tokens ou erros brutos.
- Corte principal 02/11/2026 **04:14:18 BRT** (07:14:18 UTC). Últimos 28 dias:
  05/10–02/11, comparados com 07/09–05/10, sempre no mesmo horário, intervalos [start,end).
  Snapshot de membros/backlogs e verificações técnicas complementares são atuais,
  não populações históricas. Pequenas mudanças durante a coleta são esperadas.
- Horas válidas calculadas pelo **ShiftService real do runtime**, incluindo as
  projeções accounted_shift_*, e não por soma bruta de turnos do checkout.
- Auditoria mede fatos registrados, muitos automáticos. Não representa cliques,
  visitas ou usuários da interface. web_access_events também não mede navegação
  geral no código examinado; member_activity_events veio sem registros nessa janela.
- Funções presentes no código não são automaticamente funções publicadas. O ciclo
  de horas continua local; o handoff registra fluxo rápido de Invasões07/10 ainda
  não publicado. Não confundir isso com Orgs/medalhas, que têm releases documentados.

## O que os registros mostram

| Medida | Últimos 28 dias | 28 dias anteriores | Interpretação |
|---|---:|---:|---|
| Turnos iniciados |2.416 |1.890 |+27,8%; fato operacional, não cliques |
| Pessoas com início de turno |155 |146 |Inclui pessoas hoje desligadas; não comparar diretamente com efetivo atual |
| Horas válidas canônicas no intervalo |2.948,9h |1.725,1h |+70,9%; recortadas e ajustadas pelo serviço real |
| Pessoas com tempo válido |141 |125 |Métrica diferente de iniciar turno |
| Registros de patrulha criados |1.614 |847 |+90,6%; o ciclo automático pode criar registros, não prova missões distintas no jogo |
| Fichas de recrutamento submetidas |73 |71 |Coortes de submissão; não misturar com decisões do período |
| Decisões de aprovação no período |52 |39 |Tempo médio até aprovação8,76h versus3,45h; não é tempo de toda a fila |
| Solicitações de TAG MTA criadas |97 |36 |48 concluídas na coorte recente; outras em estados distintos |
| Solicitações TAG DC Orgs criadas |19 |0 |18COMPLETED e1PENDING na coorte recente |
| Transferências criadas |44 |22 |Coorte recente:41CANCELLED e3PENDING; causa dos cancelamentos não investigada |

O efetivo cadastrado atual tem **147 ACTIVE e 4 RESERVE**, além de 298 DISMISSED históricos.
Dos 147 ACTIVE atuais, 95 tiveram início de turno nos últimos 28 dias (**64,6%**); 52 não
tiveram. Isso não é classificação de inatividade: 84 dos atuais ACTIVE ingressaram
nessa mesma janela. A análise de acompanhamento deve usar coorte/tempo de ingresso,
ausências e a situação atual antes de qualquer ação administrativa.

### Recrutamento e atendimento

Há **53 fichas em estados de pendência**, em campanhas OPEN: 34 SUBMITTED e 19 UNDER_REVIEW.
**51 têm mais de sete dias** desde submissão (32 SUBMITTED e 19 UNDER_REVIEW).
É um estoque atual, sem corte de 28 dias, para não esconder itens antigos. Os 15 casos
ainda pendentes na coorte recente não são todo o backlog.

Não foram abertas fichas nem lidas respostas individuais. Não se conhece, por este
estudo, se cada caso aguarda documento, decisão humana, atualização de estado ou
regularização histórica. Isso exige triagem, não aprovação/cancelamento automático.

### Ponto

Dos 2.416 turnos iniciados, 1.736 estão VALID, 679 INVALIDATED e 1 REVIEW_REQUIRED.
Os 679 INVALIDATED (**28,1%**) têm código AUTO de mínimo de patrulha não atingido;
todos ficaram abaixo do mínimo registrado. Duração bruta média desse grupo: 3,9 min.
Esse resultado é compatível com a regra normal de validação. Não demonstra fraude
nem defeito. Sugere avaliar orientação/feedback para entradas curtas e explicação
clara do tempo que vale, mantendo o cálculo e as regras atuais. O código já contém
aviso de mínimo ao iniciar, progresso e confirmação de encerramento curto. Primeiro
verificar publicação, alcance e compreensão desses avisos nos caminhos realmente
usados, especialmente nas saídas automáticas por voz/timeout; não duplicar avisos.

### Cursos noDC2

A consulta inicial somente ao servidor principal encontrou zero turmas. A verificação
entre servidores corrigiu essa leitura: **8 turmas noDC2**, programadas na janela,
estãoWAITING_INSTRUCTOR. Há8 registros de matrícula associados,ENROLLED,
NOT_VERIFIED/PENDING. Também existem mudanças de qualificação nas duas guildas.

O proprietário informa que os cursos operam por mensagem noDC2. Esses estados não
provam que oito aulas deixaram de ocorrer: uma aula manual pode ter acontecido sem
fechamento no módulo. Oportunidade: facilitar designação de instrutor e fechamento
da turma/qualificação com o fluxo real, preservando o bridge entre servidores.

### Auditoria e filas técnicas

- **196.787TAG_WAITING_ROLE_SCAN_SKIPPED** nos28dias referem-se a **9 pessoas**:
  196.785 eventos sobre8 nãoACTIVE e2 eventos sobre1 sem cadastro aprovado.
  São sinais repetidos do scanner, não196mil solicitações de TAG.
- O código examinado grava skip por membro/varredura; o loop é periódico e também
  há gatilho por atualização de membro. O predicado de roteamento real do runtime
  retornaTrue para esse evento. Isso não prova que todos foram enviados ao Discord.
- No corte principal havia **603.478 auditoriasPENDING** na guilda principal.
  A verificação complementar encontrou os registros antigos sem tentativas e um
  timestamp anterior ao ano2000. Classificar legado/unidades antes de calcular idade.
  Registros posteriores ao primeiro corte, vistos na coleta complementar, não foram
  tratados como datas futuras inválidas.
- DELIVERED também pode significar supressão/coalescência por política. Foram vistos
  6.844 coalescidos e1.500 suprimidos, além de11.824DELIVERED com tentativa e sem erro.
  Não interpretar isso como quantidade de mensagens realmente publicadas.
- A configuração do destino de auditoria existe; disponibilidade e permissões do
  canal não foram testadas. Claims/CAS já existem: não propor outro mecanismo paralelo.
- O SQL do worker real seleciona pendências globalmente porID, com limite de lote.
  Na amostra dos20 primeiros candidatos, nenhum era da guilda principal;19 eram de
  uma guilda com heartbeat recente e1 de outra origem. Há hipótese de bloqueio por
  itens antigos/destinos indisponíveis. Para confirmá-la, observar avanço do lote,
  claims, configuração e permissões; não foi declarada causa definitiva.
- Web:42FAILED exauridos (>=10tentativas) e21PENDING com mais de24h. NotificaçõesREC:
  101FAILED exauridas. São estoques retidos, não143 falhas novas da última atualização.
  A janela/critério de replay do worker deve ser respeitada; não reenviar tudo.
- No corte consultado, carreira e medalhas não tinham pendências de entrega; as13
  condecorações estavamDELIVERED. A dúvida recente sobre cargo justifica melhorar
  a evidência visível, mas não prova falha atual de concessão.

## Sistemas recomendados

São extensões de serviços e painéis existentes. Esforço abaixo é estimativa relativa;
depende da investigação e do aceite de cada corte, não é prazo de entrega prometido.

| Ordem | Sistema/extensão | Entrega concreta | Base existente | Esforço |
|---|---|---|---|---|
|1 |**Central de pendências com prazo e responsável** |Fila por antiguidade/urgência, responsável, motivo da espera e ligação direta ao fluxo; começar peloREC |OperationsService.administrative_inbox e estatísticasREC |Médio |
|2 |**Gestão de instrutores e fechamento de cursos noDC2** |Turmas aguardando instrutor, disponibilidade/habilitação, confirmação humana e registro simplificado do resultado dado por mensagem |TrainingService, catálogo, matrículas, qualificações e CourseQualificationBridge |Médio |
|3 |**Orientação de ponto nas saídas automáticas** |Verificar alcance e compreensão dos avisos existentes, medir entradas curtas e melhorar somente os caminhos sem orientação; preservar mínimo e cálculo |ShiftService, ShiftValidation, confirmações e painel Minhas Horas |Pequeno/médio |
|4 |**Saúde e triagem unificada das entregas** |Separar aguardando, cooldown, exaurido, fora da janela, suprimido e destino indisponível; incluirREC, carreira, cursos, Orgs e medalhas |StatusService, outboxes, claims e reconciliações atuais |Médio |
|5 |**Comprovante de concessão no próprio atendimento** |Cargo esperado, confirmação real, horário, mensagem e próximo retry; mostrar diferença entre reconhecido, cargo aplicado e aviso publicado |Receipts de medalhas/Orgs e reconciliação de identidade |Médio |
|6 |**Escala por cobertura e demanda** |Usar heatmap/qualificações/disponibilidade para sugerir horários com pouca cobertura e pessoas habilitadas; decisão humana |ActivityAnalytics, disponibilidade, patrulhas e matriz de qualificações |Médio |
|7 |**Jornada única do integrante e briefing do comando** |Próximo passo de cadastro/TAG/curso/promoção com destinoDC1/DC2; resumo agregado de pendências e atividade |Onboarding, dossiê, carreira, inbox e analytics |Médio |

**Fundação transversal:** telemetria mínima de uso das jornadas. Contar início,
conclusão, erro e latência por módulo/ação/família do componente/versão. Rótulos sem
nomes, IDs de pessoas, payloads, tokens oucustom_id bruto. Isso permitirá priorizar
interfaces com dados reais de adoção, e não com contagem de auditorias automáticas.

Para o ruído do scanner, estudar coalescência por pessoa/motivo/estado: registrar
primeira ocorrência e mudança, contador/última ocorrência e resumo periódico.
Preservar histórico e detecção, com revisão da política de envio. Não retirar cargos,
desligar membros ou apagar auditorias como tratamento de ruído.

## Como medir o benefício

| Frente | Indicador observável |
|---|---|
|Pendências |Quantidade e idade por estado/campanha, responsável e tempo até decisão; separar bloqueios humanos de técnicos |
|Cursos |Tempo emWAITING_INSTRUCTOR, atribuição de instrutor, presença verificada e resultado registrado; não equiparar interesse a presença |
|Ponto |Motivos deINVALIDATED, turnos curtos, tempo válido por coorte e compreensão do mínimo; manter elegibilidade oficial |
|Entregas |Tempo até cargo confirmado/mensagem/reação, divergências reais e recuperação sem repetição |
|Cobertura |Efetivo habilitado por faixa horária e vagas/ausências comprovadas; não prever sem medir |
|Confiabilidade |Interações com resposta inicial no prazo, erro/latência por ação, filas elegíveis versus retidas e versão realmente executada |

## Recursos atuais pesquisados

O Discord exige uma resposta inicial à interação em até3segundos. Processamento
lento deve reconhecer a interação primeiro e concluir pelo fluxo apropriado; isso
é requisito para os gates dos botões, não uma métrica medida neste estudo.
[Documentação oficial de interações](https://docs.discord.com/developers/interactions/receiving-and-responding).

Filas devem combinar limitação de concorrência com o tratamento real de429 e
Retry-After/retry_after. Um delay fixo, sozinho, não garante ausência de rate limit.
[Documentação oficial de rate limits](https://docs.discord.com/developers/topics/rate-limits).

Uma agenda unificada pode integrar Eventos Agendados nativos, com inscrições e
notificações para interessados, preservando os registros e regras do bot. A API
oferece eventos e recorrência com limitações; interesse não confirma comparecimento.
Adotar apenas após verificar a necessidade de cursos/operações e as permissões.
[Eventos Agendados](https://support.discord.com/hc/en-us/articles/4409494125719-Scheduled-Events),
[recurso da API](https://docs.discord.com/developers/resources/guild-scheduled-event).

OpenTelemetry é uma opção para correlacionar métricas, traces e logs sanitizados
quando a instrumentação justificar isso. Começar pelos sinais necessários e pelos
painéis existentes; não há recomendação de contratar serviço neste estudo.
[Conceitos oficiais](https://opentelemetry.io/docs/concepts/signals/).

## Ordem segura para uma implementação futura

1. Confirmar política/legado/destinos e elegibilidade das filas; visualizar a triagem
   com consultas e preview. Não fazer replay de mensagens ou decisões antigas.
2. Ampliar o inbox para triagem humana das53 fichas e das turmas aguardando instrutor.
3. Verificar os avisos já existentes no ponto e melhorar somente lacunas comprovadas;
   ampliar comprovação de efeitos reaproveitando receipts; medir uso em paralelo.
4. Escolher agenda/cobertura/jornada com base nos resultados, uma frente por vez.

Cada corte exige autorização aplicável, contrato de aceitação, testes proporcionais,
revisão, ensaio isolado, backup/recuperação e publicação por delta/feature flag quando
adequado. Primeiro disponibilizar leitura/preview; mutações depois do aceite.
Nenhuma proposta autoriza alterar automaticamente patente, horas, disciplina,
condecoração, candidatura ou permissão. Preservar as preferências vigentes de
menção e reconhecimento e o trabalho local do ciclo de horas.

## Pontos de código para retomada

- `choque/operations.py`: administrative_inbox, qualification_matrix e dossiê.
- `choque/activity_analytics.py`: activity_analytics, summarize_new_members, heatmap/retention.
- `choque/recruitment.py`: statistics e regras da fila; `command_center/app.py`: analytics e health.
- `choque/training.py`, `choque/course_bridge.py`: catálogo, elegibilidade e qualificaçõesDC1/DC2.
- `choque/audit.py`: política, claims e deliver_pending; `choque/status.py`: delivery_health_metrics.
- `choque/web_outbox.py`, `choque/rank_sync.py`: verificar workers e filtros reais das notificaçõesREC.
- `choque/tags.py` e `cogs/tag_commands.py`: request_tag_from_waiting_role e scanner.
- `choque/activity.py`, `cogs/activity_commands.py`, `choque/org_tags.py`: receipts/entregas.
- `docs/SHIFT_HOUR_CYCLE_EXECPLAN.md`: trabalho local separado, ainda não publicado.

As referências de código são de inventário, não uma garantia de que toda a branch
esteja publicada. Consultas complementares e recomendações foram revisadas sem
instalar dependências, reiniciar serviços ou alterar Discord/banco/configurações.
