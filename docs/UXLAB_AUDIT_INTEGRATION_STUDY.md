# Audit UXLAB — integração factual e lossless

## Fonte canônica

A trilha deriva exclusivamente de `audit_logs`. O recorte temporal e os filtros por ação,
responsável, alvo, situação de entrega e busca são aplicados no servidor com parâmetros SQL.

## Contrato do navegador

A projeção contém `id`, correlação, ação, responsável, alvo, motivo, criação, situação e horário de
entrega. Snapshots `before_json`/`after_json`, tentativas e `last_error` continuam internos. IDs
Discord são serializados como strings para preservar todos os dígitos no JavaScript.

## Composição

A página permite alternar 1, 7, 30 e 90 dias sem perder filtros. Os registros aparecem em uma
timeline e podem ser expandidos para conferir os campos operacionais sem executar qualquer mutação.

## Evidência local

- teste de contrato API para filtros, projeção segura e IDs lossless;
- dois testes Web para filtros, detalhe e estado vazio;
- cinco viewports E2E, incluindo escala equivalente a 125%;
- Ruff, ESLint, typecheck e build aprovados.

Este corte permanece em `Desenvolvimento`. Não houve promoção para `main` nem publicação.
