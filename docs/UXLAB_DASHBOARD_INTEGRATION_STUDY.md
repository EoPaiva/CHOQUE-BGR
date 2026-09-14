# UX Lab → dashboard oficial: estudo e primeiro corte (2026-09-14)

## Primeiro corte implementado

- `view_analytics` foi acrescentado ao contrato de capacidades de `/v1/dashboard` sem expor dados.
- Atores com `reports.view` recebem no dashboard métricas, comparação e série dos últimos sete dias
  diretamente de `/v1/analytics/activity`; os demais preservam apenas a visão autorizada atual.
- Estados indisponível e vazio não fabricam valores nem bloqueiam prontidão, patrulhas ou fila.
- A matriz E2E passou em desktop, tablet, mobile, ultrawide e escala 125%. Fixtures continuam
  confinadas ao servidor mock de testes.
- A projeção canônica completa compartilha um snapshot de cinco minutos, com coalescência por
  chave, para não acompanhar o refresh operacional de dez segundos com um recálculo pesado.
- Ações rápidas são filtradas por capacidades reais; a linha recente usa `changes.events` e omite
  detalhes internos do payload dos eventos.
- Saúde Web/API/Banco/Bot foi integrada sem sondagem fictícia: a resposta atual prova Web/API/Banco
  e `bot_runtime.last_heartbeat_at` classifica o processo Discord.

## Estado verificado

- O frontend de referência está em `private/UXLAB`, sobretudo `src/components/AdminSurfaces.tsx` (`AdminOverview`) e `src/styles.css` (`analytics-*`). Seus indicadores, gráfico, distribuição e eventos usam `analyticsFixtures`; botões de atualizar, exportar e abrir detalhes operam sobre esses dados locais. Não são dados de produção.
- O dashboard oficial é `web/src/app/(command)/dashboard/page.tsx`. É uma página de servidor que consome `/v1/dashboard`, atualiza a cada 10 s e mostra prontidão, patrulhas, fila, caixa administrativa e mudanças conforme `capabilities`.
- O backend de `/v1/dashboard` permite `operations.view` ou `patrol.view.self` e restringe prontidão, patrulhas e fila para este último. `/v1/analytics/activity` exige `reports.view` e já fornece `summary`, `periods`, `comparison`, `records`, `pulse` e `dimensions.rank` tipados em `web/src/lib/activity-analytics.ts`.

## Mapeamento de implementação

| Elemento do UX Lab | Fonte oficial / tratamento necessário |
| --- | --- |
| Horas totais, militares ativos, média diária | `/v1/analytics/activity`: `summary.total_ms`, `summary.member_count`, total dividido pelos dias cobertos. O período deve ser explícito. |
| Pico simultâneo | `records.max_simultaneous_members`; exibir ausência de dados quando indisponível. |
| Série temporal e comparação | `periods` e `comparison`, convertendo ms para horas somente na apresentação. |
| Distribuição por patente | `dimensions.rank`; definir se a visualização representa efetivo ou horas antes de rotular o gráfico. |
| Patrulhas, fila, pendências e mudanças | Preservar `/v1/dashboard` e seus recortes por permissão, mesmo ao renovar o visual. |
| Atividade recente, exportação, drill-downs | Não portar os fixtures nem os botões simulados. Vincular a endpoints reais autorizados ou manter o controle ausente/desabilitado com explicação clara. |

## Sequência segura

1. [x] Extrair componentes visuais responsivos do UX Lab sem copiar `analyticsFixtures` nem substituir as regras de acesso do dashboard atual.
2. [x] Montar adaptadores tipados para os dois endpoints existentes; dados analíticos só para quem tem `reports.view`, mantendo a visão operacional de quem possui apenas `patrol.view.self`.
3. [x] Definir estados vazio, erro e sem permissão; o carregamento permanece coberto pelo shell/streaming atual e não preenche lacunas com números demonstrativos.
4. [x] Cobrir testes de permissões, valores/unidades, navegação e responsividade desktop/mobile antes de qualquer publicação.

Este documento registra o estudo e a implementação local concluída; não autoriza deploy.
