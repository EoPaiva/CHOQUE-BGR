# ADR 013 — Viabilidade de gráficos avançados e heatmap

Status: análise concluída em 28/08/2026; implementação avançada não autorizada neste corte.
Complementa o ADR 012, sem reabrir Neural Core ou QG 3D.

## Parecer

| Visualização | Viabilidade atual | Limite |
| --- | --- | --- |
| Série semanal de horas válidas e composição da meta | Alta: `ActivityService.weekly_history` agrega snapshots canônicos | Até 12 semanas na API; 8 nas telas atuais. Sem semana aberta, previsão, interpolação ou percentual entre efetivos diferentes. |
| Comparativo semanal avançado por status/meta | Viável com recorte e denominadores explícitos | Metas individuais podem variar. Não usar `MAX(goal_minutes)` como meta coletiva. Separar isentos; publicar regra de composição. |
| Heatmap temporal dia × hora de sinais | Viável tecnicamente, exige novo DTO e decisão de produto | `member_activity_events` tem `occurred_at`, guild e tipo, mas evento não é hora válida de serviço. Frequência de coleta e retenção precisam ser comprovadas. |
| Heatmap temporal de horas válidas de patrulha | Viável com processamento adicional | Distribuir intervalos válidos entre células respeitando fuso, virada de dia, pausas e ajustes; não somar timestamps de eventos como duração. |
| Heatmap espacial/mapa do jogo | Não viável com o contrato atual | Não há coordenadas/localização canônicas. Canal de voz, patente e proximidade temporal não substituem coordenadas. |
| Grafo Neural Core ou QG 3D | Continua condicionado | O ADR 012 exige finalidade aprovada, arestas factuais, paridade 2D e orçamento medido. |

## Dados e segurança

- Fonte semanal: `weekly_activity_snapshots` e `ActivityService.weekly_history`; fechamentos agrupados
  por início/fim, contagem de membros, duração e estados. Um intervalo ausente é desconhecido, não zero.
- Fonte de sinais: migration 56 em `choque/database.py`, tabela `member_activity_events`;
  tipos VOICE/POINT/MESSAGE/INTERACTION/RELEVANT. Não usar `metadata_json`, texto de mensagens,
  identificadores pessoais ou perfis individuais em um mapa agregado público.
- Horas: reutilizar as regras de validade de ponto, segmentos e ajustes dos serviços atuais.
  Um mapa de sinais deve se chamar sinais, não produtividade, prontidão nem presença comprovada.
- Autorização server-side por guild e finalidade. Proposta inicial restrita a `reports.view`;
  política de células pequenas/supressão e possibilidade de reidentificação precisam ser aprovadas.

## Menor próximo experimento, quando autorizado

1. Escolher uma pergunta operacional: por exemplo, distribuição de horas válidas por dia/horário.
2. Prototipar somente em fixtures, janela máxima de 8 semanas e 168 células (7 × 24), fuso explícito,
   período `[início,fim)`, origem, instante de geração e cobertura de dados. Não criar endpoint público.
3. Testar guild/RBAC, limites, dados ausentes, duplicidade, ajustes, virada de semana e horário de verão.
4. Medir query plan/tempo em base sintética representativa. O índice atual dos sinais começa por
   guild/discord_id/tipo; uma consulta por janela global pode exigir índice guild/occurred_at, somente
   após medição. Agregação no servidor; nunca transferir eventos brutos ao navegador.
5. Começar com tabela e CSS/SVG, sem biblioteca nova. Só aceitar biblioteca se interação necessária
   não for atendida pelo básico e houver orçamento de bundle/memória medido.
6. Aplicar feature flag desligada, revisão de segurança e validação acessível. A auditoria global
   de performance/QA continua adiada; deverá ser reaberta antes de publicar este recurso avançado.

Não há estimativa de ganho, custo ou latência comprovada: nenhuma medição em produção foi feita.
Este documento analisa viabilidade; não entrega heatmap, grafo ou 3D.
