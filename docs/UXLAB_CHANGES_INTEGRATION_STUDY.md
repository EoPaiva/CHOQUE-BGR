# Changes UXLAB — integração factual e segura

## Fonte canônica

O briefing de mudanças deriva exclusivamente de `domain_events`. O endpoint aceita períodos de
1, 7 ou 30 dias e filtros opcionais por tipo do evento, domínio e busca por tipo/domínio/referência.
As consultas usam parâmetros SQL; nenhum valor do navegador é interpolado no comando.

## Limite de exposição

A projeção entregue ao portal contém somente `id`, `event_type`, `aggregate_type`, `aggregate_id` e
`created_at`. `payload_json` e `event_key` continuam reservados ao backend, pois podem carregar
contexto interno que não é necessário para o briefing visual.

## Composição

A página mantém as métricas existentes, preserva os filtros ao alternar o período e organiza os
eventos em uma timeline. Cada registro pode ser expandido para conferir evento, domínio, referência
e horário, sem executar mutação ou reconstruir conteúdo demonstrativo.

## Evidência local

- teste de contrato API para filtros e projeção segura;
- dois testes Web para filtros, detalhe e estado vazio;
- cinco viewports E2E, incluindo escala equivalente a 125%;
- Ruff, ESLint, typecheck e build aprovados.

Este corte permanece em `Desenvolvimento`. Não houve promoção para `main` nem publicação.
