# ADR 012 — Limite de dados para Neural Core e QG 3D

Status: aceito como gate de entrada em 2026-08-28.

## Contexto

Os prompts de reformulação pedem Neural Core e um QG 3D, mas o repositório não possui contrato
canônico de grafo, finalidade operacional aprovada, orçamento de performance ou visualização 2D
equivalente. Existem fatos separados em serviços de membros, carreira, treinamentos, atividade,
transferências e disciplina; a existência de duas linhas relacionadas não autoriza inferir uma
relação operacional nova.

## Decisão

- Nenhuma tela Neural Core, grafo, mapa de calor ou QG 3D entra em produção neste corte.
- Relações futuras devem nascer de um DTO server-side allowlisted, escopado por guild e permissão,
  com `generated_at`, origem, cardinalidade bounded e classificação de sensibilidade. O navegador
  nunca consulta SQLite nem Discord diretamente.
- Cada relação precisa declarar origem factual, finalidade operacional, janela temporal e regra de
  ausência. Membro, patente, função, qualificação, snapshot de atividade e evento histórico não
  viram arestas entre si por coincidência de IDs ou proximidade temporal.
- O fallback 2D acessível é obrigatório e deve ter paridade funcional antes de qualquer 3D. A
  implementação avançada exigirá carregamento dinâmico, pausa fora da viewport, `prefers-reduced-motion`,
  limite de memória/GPU, teste de bundle e um desligamento reversível por feature flag.
- Inferência psicológica, ranking automático, decisão disciplinar/recrutamento e topologia inventada
  ficam explicitamente fora do produto.

## Consequências

O trabalho de P6 termina como contrato e gate, não como placeholder visual. Analytics e relatórios
continuam usando os agregados canônicos já comprovados, com visualização 2D e exportação bounded.
Para reabrir P6, primeiro é necessário um caso de uso aprovado, DTO RED/GREEN, revisão de segurança,
paridade 2D e medição de performance; sem isso, a ausência de uma tela é o estado correto.

## Evidência atual

`ActivityService.weekly_history` e `/v1/reports` são os únicos contratos novos desta retomada e
fornecem agregados temporais, não um grafo. A busca no código não encontrou módulo Neural Core,
topologia relacional ou dimensão espacial canônica. Nenhuma decisão de produção, migration, deploy,
push ou segredo é necessária para este ADR.
